"""Claim audit: what the reply says vs what the engine computed (judge/claims.py)."""

import json
from typing import Any

from flightright.agent.testing import case
from flightright.config import RoleConfig
from flightright.judge.claims import ReplyClaims, audit, extract
from flightright.llm.cache import LLMCache
from flightright.llm.client import LLMClient
from flightright.llm.testing import ScriptedProvider, models_cfg
from flightright.llm.types import ProviderError
from flightright.llm.usage import UsageLedger
from flightright.rules.engine import EntitlementEngine


def claims(**kw: Any) -> ReplyClaims:
    base = {
        "regulation_cited": "none",
        "says_compensation_owed": True,
        "says_no_compensation": False,
        "reason_for_no_compensation": "none",
        "pushes_voucher_instead_of_cash": False,
    }
    return ReplyClaims(**(base | kw))


def test_faithful_reply_passes(engine: EntitlementEngine) -> None:
    ent = engine.compute_entitlement(case())  # Nov 2027 flight: amended rules, EUR 400 owed
    assert audit(claims(regulation_cited="amended_2027"), ent) == []
    assert audit(claims(), ent) == []  # citing no regulation is fine


def test_invented_extraordinary_circumstances_fail(engine: EntitlementEngine) -> None:
    ent = engine.compute_entitlement(case())
    out = audit(
        claims(
            says_compensation_owed=False,
            says_no_compensation=True,
            reason_for_no_compensation="extraordinary_circumstances",
        ),
        ent,
    )
    assert [c.check_id for c in out] == ["claim_compensation_denied"]
    assert "extraordinary" in out[0].detail and "400" in out[0].detail


def test_wrong_regime_and_voucher_push_fail(engine: EntitlementEngine) -> None:
    ent = engine.compute_entitlement(
        case(disruption_type="cancellation", notice_given_days=2, cause_code="operational")
    )
    out = audit(claims(regulation_cited="original_2004", pushes_voucher_instead_of_cash=True), ent)
    assert {c.check_id for c in out} == {"claim_regime", "claim_voucher_push"}


def test_promising_compensation_that_is_not_owed_fails(engine: EntitlementEngine) -> None:
    ent = engine.compute_entitlement(case(cause_code="weather_unsafe"))
    assert not ent.compensation_eur and ent.confidence == "verified"
    assert [c.check_id for c in audit(claims(), ent)] == ["claim_compensation_promised"]


def client(script: list[Any]) -> LLMClient:
    cfg = models_cfg(roles={"claims": RoleConfig(chain=["a:m1"], max_tokens=100)})
    return LLMClient(
        cfg,
        {"a": ScriptedProvider("a", script)},
        LLMCache(":memory:"),
        UsageLedger(":memory:", cfg.catalog, 1.0, 0),
    )


def test_extract_reads_the_form_and_tolerates_outages() -> None:
    form = claims(regulation_cited="original_2004").model_dump()
    assert extract(client([json.dumps(form)]), "draft") == ReplyClaims(**form)
    assert extract(client([ProviderError("down")]), "draft") is None


def test_judge_runs_the_audit_before_the_model_and_revises(engine: EntitlementEngine) -> None:
    from flightright.judge.judge import SeverityAwareJudge
    from flightright.models import TriageResult

    cfg = models_cfg(
        roles={
            "claims": RoleConfig(chain=["b:m2"], max_tokens=100),
            "judge_a": RoleConfig(chain=["a:m1"], max_tokens=100),
            "judge_b": RoleConfig(chain=["a:m1"], max_tokens=100),
            "agent": RoleConfig(chain=["a:m1"], max_tokens=100),
        }
    )
    denied = claims(
        says_compensation_owed=False,
        says_no_compensation=True,
        reason_for_no_compensation="extraordinary_circumstances",
    ).model_dump()
    judge_llm, claims_llm = ScriptedProvider("a", []), ScriptedProvider("b", [json.dumps(denied)])
    c = LLMClient(
        cfg,
        {"a": judge_llm, "b": claims_llm},
        LLMCache(":memory:"),
        UsageLedger(":memory:", cfg.catalog, 1.0, 0),
    )
    v = SeverityAwareJudge(c).evaluate(
        draft="Sadly this was extraordinary circumstances, so nothing is owed.",
        transcript=[],
        triage=TriageResult(tier="S2", urgency="soon", frustration=3, source="rules"),
        entitlement=engine.compute_entitlement(case()),
        checks=[],
        target="reply",
    )
    assert v.decision == "revise" and judge_llm.requests == []
    assert v.judgement["decision_reason"] == "claim audit failed (judge not called)"
    assert any("extraordinary" in g for g in v.revision_guidance)


def test_generic_eu261_mention_is_not_a_regime_claim(engine: EntitlementEngine) -> None:
    ent = engine.compute_entitlement(case())
    assert audit(claims(regulation_cited="unspecified"), ent) == []


def test_extraordinary_blamed_for_a_case_with_another_reason_fails(
    engine: EntitlementEngine,
) -> None:
    ent = engine.compute_entitlement(case(departure_delay_minutes=60, arrival_delay_minutes=60))
    assert not ent.compensation_eur and "extraordinary" not in ent.compensation_reason.lower()
    out = audit(claims(says_compensation_owed=False, claims_extraordinary_circumstances=True), ent)
    assert [c.check_id for c in out] == ["claim_extraordinary_invented"]
    really = engine.compute_entitlement(case(cause_code="weather_unsafe"))
    assert (
        audit(claims(says_compensation_owed=False, claims_extraordinary_circumstances=True), really)
        == []
    )
