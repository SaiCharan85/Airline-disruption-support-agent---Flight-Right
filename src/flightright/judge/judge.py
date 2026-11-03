"""The severity-aware, context-reading judge (FR-8) on JudgeKit scored rubrics.

Per draft: pick the profile from the triage tier (S1-S3 replies; S4 for holding messages and handoff
summaries), run one judge or a two-judge panel (S3), and decide by code (SPEC §6.3):

1. a failed code check -> revise          (the LLM judge can never override it)
2. no trustworthy verdict -> handoff      (judge unavailable or invented evidence, after one retry)
3. must-pass check failed / score below the tier's bar -> revise
4. S3 panel members disagree on pass/fail -> handoff
5. otherwise -> approve

The judge's label (good / acceptable / bad) is reported but never decides.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from judgekit import (
    Decision,
    Exemplar,
    ScoredLLMJudge,
    ScoredPanel,
    ScoredRubric,
    ScoredVerdict,
    decide,
    evidence_in_text,
    load_scored_rubric,
)

from flightright.agent.judging import JudgeVerdict
from flightright.config import ROOT
from flightright.judge.adapter import ClientJudgeLLM
from flightright.judge.claims import audit as audit_claims
from flightright.judge.claims import extract as extract_claims
from flightright.llm.client import LLMClient
from flightright.models import CheckResult, Entitlement, TriageResult

Target = Literal["reply", "holding_message", "handoff_summary"]
PROMPT_VERSION = "judge-prompt-1"
ExemplarProvider = Callable[[str, str], Sequence[Exemplar]]  # (tier, target) -> exemplars


def load_airline_rubric(path: Path | None = None) -> ScoredRubric:
    return load_scored_rubric(path or ROOT / "config" / "rubrics" / "airline_v1.yaml")


def render_case(
    *,
    transcript: list[dict[str, str]],
    triage: TriageResult,
    entitlement: Entitlement | None,
    checks: list[CheckResult],
    target: Target,
    triage_context: bool = True,
) -> str:
    """Everything the judge reads besides the draft itself (FR-8.2). `triage_context=False` drops
    the severity lines (the fixed-strictness baseline of the headline experiment, SPEC §10.3)."""
    e = entitlement
    lines = [f"What is being judged: {target.replace('_', ' ')}"]
    if triage_context:
        lines += [
            f"Severity: {triage.tier}; urgency: {triage.urgency}; "
            f"frustration {triage.frustration}/5; "
            f"special needs: {', '.join(triage.vulnerability_flags) or 'none'}; "
            f"earlier contacts about this booking: {triage.repeat_contact_count}",
            f"Triage reasons: {'; '.join(triage.reasons[:6]) or 'none'}",
        ]
    if e is not None:
        comp = (
            f"EUR {e.compensation_eur}"
            + (f" (may be reduced to EUR {e.may_reduce_to_eur})" if e.may_reduce_to_eur else "")
            if e.compensation_eur and e.confidence == "verified"
            else "needs review (no amount may be stated)"
            if e.confidence == "unverified"
            else "none"
        )
        lines += [
            "What the passenger is owed (rules engine; correct by definition):",
            f"- regime {e.regime}; in scope: {e.in_scope}; "
            f"compensation: {comp} ({e.compensation_reason})",
            "- care: " + ("; ".join(f"{c.item} ({c.detail})" for c in e.care) or "none"),
            "- refund/rerouting: "
            + (
                ", ".join(e.refund_or_rerouting.options)
                if e.refund_or_rerouting
                else "not applicable"
            ),
            "- travel vouchers only with consent and only alongside the cash/refund right",
        ]
    failed = [c for c in checks if not c.passed]
    lines.append(
        "Automatic fact checks: "
        + (
            "all passed"
            if not failed
            else "FAILED: " + "; ".join(f"{c.check_id} ({c.detail})" for c in failed)
        )
    )
    lines.append("Conversation so far:")
    lines += [f"{t['role'].upper()}: {t['text']}" for t in transcript[-8:]]
    return "\n".join(lines)


def require_urgency_evidence(
    verdict: ScoredVerdict, draft: str, triage: TriageResult
) -> ScoredVerdict:
    """Rubric 1.1: urgency may pass without a quote only when triage urgency is "none". When it
    matters, a pass whose quote is not in the draft counts as a fail (fail-safe: revise)."""
    if triage.urgency == "none" or not verdict.available:
        return verdict
    results = []
    changed = False
    for r in verdict.results:
        if r.id == "urgency" and r.passed and not evidence_in_text(r.evidence, draft):
            r = r.model_copy(
                update={
                    "passed": False,
                    "rationale": "urgency passed without a quote from the reply; put the "
                    "time-critical help first and make it visible",
                }
            )
            changed = True
        results.append(r)
    return verdict.model_copy(update={"results": tuple(results)}) if changed else verdict


def near_tie(
    verdict: ScoredVerdict, decisions: Sequence[Decision], rubric: ScoredRubric, min_gap: int
) -> bool:
    """True when a split panel vote comes only from scale scores closer than `min_gap` points.

    The members then agree on the substance and straddle the tier's bar by a point; the combined
    (minimum) verdict decides, so the reply is revised with guidance instead of handed off. A split
    on a must-pass check, or on a dimension a member could not score, is real disagreement."""
    members = [m for m in verdict.members if m.available]
    if len(members) != 2 or len(decisions) != 2:
        return False
    failing = {f.dimension for d in decisions for f in d.failures}
    kinds = {d.id: d.kind for d in rubric.dimensions}
    for dim in failing:
        if kinds.get(dim) != "scale":
            return False
        a, b = (m.result(dim).score for m in members)
        if a is None or b is None or abs(a - b) >= min_gap:
            return False
    return bool(failing)


class SeverityAwareJudge:
    """Implements the graph's `Judge` protocol (flightright.agent.judging)."""

    def __init__(
        self,
        client: LLMClient,
        rubric: ScoredRubric | None = None,
        *,
        author_families: frozenset[str] = frozenset(),
        exemplars: ExemplarProvider | None = None,
        use_cache: bool = True,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        fixed_profile: str | None = None,
        triage_context: bool = True,
        panel_min_gap: int = 2,
        claim_audit: bool | None = None,
    ) -> None:
        """`fixed_profile` + `triage_context=False` give the fixed-strictness baseline: one bar
        for every reply, no panel unless that profile has one, no severity context."""
        self.rubric = rubric or load_airline_rubric()
        self.fixed_profile = fixed_profile
        self.triage_context = triage_context
        # S3 panel: a split vote counts as disagreement (-> handoff) only when the judges are at
        # least this many points apart on a failing scale dimension, or split on a must-pass check.
        self.panel_min_gap = panel_min_gap
        # Claim audit (judge/claims.py): on whenever a `claims` role is configured.
        self.client = client
        self.use_cache = use_cache
        self.claim_audit = ("claims" in client.cfg.roles) if claim_audit is None else claim_audit
        self.author_families = (
            author_families  # FR-8.8: never judged by the agent's own model family
        )
        self.exemplars = exemplars
        self.clock = clock
        self.judge_a = ScoredLLMJudge(
            ClientJudgeLLM(client, "judge_a", use_cache), self.rubric, name="judge_a"
        )
        self.judge_b = ScoredLLMJudge(
            ClientJudgeLLM(client, "judge_b", use_cache), self.rubric, name="judge_b"
        )
        self.panel = ScoredPanel(
            [self.judge_a, self.judge_b], self.rubric, combine="min", name="panel_s3"
        )

    @classmethod
    def for_client(cls, client: LLMClient, **kw: Any) -> SeverityAwareJudge:
        """Author families = the families in the agent role's chain."""
        families = frozenset(client.family_of(k) for k in client.cfg.roles["agent"].chain)
        return cls(client, author_families=families, **kw)

    def profile_for(self, triage: TriageResult, target: Target) -> str:
        if target != "reply":
            return "S4"
        if self.fixed_profile is not None:
            return self.fixed_profile
        return "S4" if triage.tier == "S4" else triage.tier

    def evaluate(
        self,
        *,
        draft: str,
        transcript: list[dict[str, str]],
        triage: TriageResult,
        entitlement: Entitlement | None,
        checks: list[CheckResult],
        target: Target,
    ) -> JudgeVerdict:
        start = time.perf_counter()
        profile = self.profile_for(triage, target)
        failed_checks = [c for c in checks if not c.passed]
        reason = "code check failed (judge not called)"
        if not failed_checks and target == "reply" and self.claim_audit and entitlement:
            claims = extract_claims(self.client, draft, self.use_cache)
            failed_checks = audit_claims(claims, entitlement) if claims else []
            reason = "claim audit failed (judge not called)"
        if failed_checks and target == "reply":
            # The outcome is "revise" whatever the model says: skip the call (free-tier frugality).
            return JudgeVerdict(
                decision="revise",
                verdict="bad",
                revision_guidance=[f"{c.check_id}: {c.detail}" for c in failed_checks],
                judgement={
                    "judgement_id": "J-" + uuid.uuid4().hex[:12],
                    "target": target,
                    "severity_tier": profile,
                    "verdict": "bad",
                    "decision": "revise",
                    "decision_reason": reason,
                    "scores": [],
                    "failures": [
                        {"dimension": "correctness", "reason": c.check_id} for c in failed_checks
                    ],
                    "rubric_id": f"{self.rubric.name}@{self.rubric.version}",
                    "prompt_version": PROMPT_VERSION,
                    "cost_usd": 0.0,
                    "latency_ms": 0,
                    "created_at": self.clock().isoformat(),
                },
            )
        case = render_case(
            transcript=transcript,
            triage=triage,
            entitlement=entitlement,
            checks=checks,
            target=target,
            triage_context=self.triage_context,
        )
        exemplars = list(self.exemplars(profile, target)) if self.exemplars else []
        panel_size = self.rubric.profile(profile).panel
        disagreement = False
        tie = False
        decisions: tuple[Decision, ...] = ()
        if panel_size >= 2:
            outcome = self.panel.run(
                case,
                draft,
                profile=profile,
                avoid_families=self.author_families,
                exemplars=exemplars,
            )
            verdict, disagreement, decisions = (
                outcome.verdict,
                outcome.disagreement,
                outcome.decisions,
            )
            if disagreement and near_tie(verdict, decisions, self.rubric, self.panel_min_gap):
                disagreement, tie = False, True  # a point either side of the bar: revise
        else:
            verdict = self.judge_a.evaluate(
                case, draft, avoid_families=self.author_families, exemplars=exemplars
            )
        verdict = require_urgency_evidence(verdict, draft, triage)
        decision = decide(verdict, self.rubric, profile)

        if failed_checks:  # holding messages / summaries with a failed check
            route, why = "revise", "code check failed"
        elif not verdict.available:
            route, why = "handoff", f"no trustworthy verdict: {verdict.error}"
        elif disagreement:
            route, why = "handoff", "panel disagreement"
        elif not decision.passed:
            route, why = "revise", "below the tier's bar" + (" (panel near-tie)" if tie else "")
        else:
            route, why = "approve", "meets the tier's bar"

        guidance = [f"{f.dimension}: {f.reason}" for f in decision.failures if f.dimension != "*"]
        if verdict.revision_guidance:
            guidance.append(verdict.revision_guidance)
        record = self._judgement(
            verdict,
            decision,
            profile,
            target,
            route,
            why,
            disagreement,
            decisions,
            exemplars,
            time.perf_counter() - start,
        )
        return JudgeVerdict(
            decision=route,  # type: ignore[arg-type]
            verdict=verdict.label,
            revision_guidance=guidance if route == "revise" else [],
            judgement=record,
        )

    def _judgement(
        self,
        verdict: ScoredVerdict,
        decision: Decision,
        profile: str,
        target: Target,
        route: str,
        why: str,
        disagreement: bool,
        member_decisions: tuple[Decision, ...],
        exemplars: Sequence[Exemplar],
        latency_s: float,
    ) -> dict[str, Any]:
        """The Judgement record (SPEC §5), JSON-ready for state, ops API and Judge Monitor."""
        return {
            "judgement_id": "J-" + uuid.uuid4().hex[:12],
            "target": target,
            "severity_tier": profile,
            "verdict": verdict.label,
            "decision": route,
            "decision_reason": why,
            "failures": [f.model_dump() for f in decision.failures],
            "scores": [r.model_dump() for r in verdict.results],
            "analysis": verdict.analysis,
            "revision_guidance": verdict.revision_guidance or None,
            "panel": {
                "members": [m.judge_id for m in verdict.members],
                "disagreement": disagreement,
                "member_passed": [d.passed for d in member_decisions],
                "member_scores": [[r.model_dump() for r in m.results] for m in verdict.members],
            }
            if verdict.members
            else None,
            "models": {c.model: c.family for c in verdict.calls},
            "model_calls": len(verdict.calls),
            "error": verdict.error or None,
            "rubric_id": f"{self.rubric.name}@{self.rubric.version}",
            "prompt_version": PROMPT_VERSION,
            "exemplar_count": len(exemplars),
            "cost_usd": 0.0,
            "latency_ms": int(latency_s * 1000),
            "created_at": self.clock().isoformat(),
        }
