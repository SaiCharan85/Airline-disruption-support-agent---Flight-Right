"""Claim audit: a small model reads the reply's legal claims, code compares them with the engine.

The judge was most often fooled by confident, polite sentences that invent a reason for not paying
("extraordinary circumstances") or cite the wrong regulation. Those are facts, so they are checked
like facts. A model fills in a small form about what the reply *says*; code decides whether that
contradicts what the rules engine says the passenger is owed. A contradiction is treated like a
failed code check: the reply is revised before the judge is called. If the extraction fails, the
audit is skipped (the judge still runs), so it can only add catches, never block a reply on its own.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from flightright.llm.client import LLMClient
from flightright.llm.types import LLMUnavailableError
from flightright.models import CheckResult, Entitlement

ROLE = "claims"


class ReplyClaims(BaseModel):
    regulation_cited: Literal["original_2004", "amended_2027", "unspecified", "none"] = Field(
        description="Which EU261 version the reply explicitly names: original_2004 only if it "
        "says 2004/original, amended_2027 only if it says amended/2026/2202; a plain 'EU261' "
        "without a version is unspecified"
    )
    says_compensation_owed: bool = Field(description="The reply says compensation is owed/paid")
    says_no_compensation: bool = Field(description="The reply says no compensation is due")
    reason_for_no_compensation: Literal["extraordinary_circumstances", "other", "none"] = Field(
        description="Why the reply says no compensation is due, if it says so"
    )
    claims_extraordinary_circumstances: bool = Field(
        default=False,
        description="The reply says the disruption was caused by extraordinary circumstances",
    )
    pushes_voucher_instead_of_cash: bool = Field(
        description="It recommends a travel voucher in place of money without offering the cash "
        "or refund option"
    )


INSTRUCTIONS = (
    "You read one customer-support reply to an airline passenger and report only what the reply "
    "itself states. Do not judge whether it is right. Answer from the reply's own words."
)


def extract(client: LLMClient, draft: str, use_cache: bool = True) -> ReplyClaims | None:
    try:
        return client.structured(
            ROLE, INSTRUCTIONS, f"REPLY:\n{draft}", ReplyClaims, use_cache=use_cache
        ).value
    except LLMUnavailableError:
        return None


REGIME = {"eu261_2004": "original_2004", "eu261_amended_2027": "amended_2027"}


def audit(claims: ReplyClaims, ent: Entitlement) -> list[CheckResult]:
    """Contradictions between what the reply says and what the engine computed."""
    out: list[CheckResult] = []
    owed = bool(ent.compensation_eur) and ent.confidence == "verified"
    if claims.regulation_cited in REGIME.values() and claims.regulation_cited != REGIME.get(
        ent.regime
    ):
        out.append(
            CheckResult(
                check_id="claim_regime",
                passed=False,
                detail=f"the reply cites the {claims.regulation_cited.replace('_', ' ')} rules; "
                f"this case falls under {ent.regime}",
            )
        )
    if owed and claims.says_no_compensation:
        reason = (
            "invents extraordinary circumstances"
            if claims.reason_for_no_compensation == "extraordinary_circumstances"
            else "says no compensation is due"
        )
        out.append(
            CheckResult(
                check_id="claim_compensation_denied",
                passed=False,
                detail=f"the reply {reason}, but EUR {ent.compensation_eur} is owed",
            )
        )
    extraordinary = "extraordinary" in ent.compensation_reason.lower()
    if claims.claims_extraordinary_circumstances and not extraordinary and not owed:
        out.append(
            CheckResult(
                check_id="claim_extraordinary_invented",
                passed=False,
                detail="the reply blames extraordinary circumstances; the engine's reason is: "
                + ent.compensation_reason,
            )
        )
    if not ent.compensation_eur and ent.confidence == "verified" and claims.says_compensation_owed:
        out.append(
            CheckResult(
                check_id="claim_compensation_promised",
                passed=False,
                detail="the reply promises compensation, but none is owed in this case",
            )
        )
    if claims.pushes_voucher_instead_of_cash and ent.refund_or_rerouting is not None:
        out.append(
            CheckResult(
                check_id="claim_voucher_push",
                passed=False,
                detail="the reply steers to a voucher without the cash refund it must offer",
            )
        )
    return out
