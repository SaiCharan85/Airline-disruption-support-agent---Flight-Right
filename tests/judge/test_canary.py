"""Daily canary (FR-17.4): a fixed set of planted-error drafts judged by the live judge."""

from pathlib import Path

from flightright.agent.judging import JudgeVerdict
from flightright.agent.testing import ScriptedJudge
from flightright.judge import canary


def test_FR_17_4_the_committed_set_has_20_judge_only_errors() -> None:
    items = canary.load()
    assert len(items) == 20
    assert len({i.error_type for i in items}) >= 10
    assert all(
        all(c["passed"] for c in i.checks) for i in items
    )  # code checks would not catch them


def test_FR_17_4_catch_rate_counts_judged_drafts_not_approved(tmp_path: Path) -> None:
    items = canary.load()[:4]
    judge = ScriptedJudge(
        [
            JudgeVerdict(decision="revise"),
            JudgeVerdict(decision="handoff"),
            JudgeVerdict(decision="approve"),
            JudgeVerdict(decision="revise", judgement={"error": "x", "models": {"m": "f"}}),
        ]
    )
    result = canary.run(judge, items)
    # the unavailable verdict is neither caught nor missed: 2 of the 3 judged drafts were caught
    assert result["n"] == 4 and result["judged"] == 3 and result["caught"] == 2
    assert abs(result["catch_rate"] - 2 / 3) < 1e-9
    assert result["unavailable"] == 1 and result["models"] == ["m"]
    assert [o["unavailable"] for o in result["items"]] == [False, False, False, True]
    canary.save(result, tmp_path)
    canary.save(result, tmp_path)
    assert len(canary.history(tmp_path)) == 2
    assert (tmp_path / "canary.json").is_file()


def test_missing_set_loads_nothing(tmp_path: Path) -> None:
    assert canary.load(tmp_path / "none.jsonl") == []
