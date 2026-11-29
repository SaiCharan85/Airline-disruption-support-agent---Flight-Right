"""Run the daily judge canary once from the command line (FR-17.4).

  uv run python scripts/run_canary.py

The same run n8n starts every day through POST /ops/canary/run: the live severity-aware judge
judges the 20 fixed planted-error drafts in config/canary/canary_v1.jsonl, and the result is
saved for the monitor (data/eval/canary.json, data/eval/canary_history.jsonl).
"""

from __future__ import annotations

import sys

from flightright.config import load_config, load_env
from flightright.judge import SeverityAwareJudge, canary
from flightright.llm.client import LLMClient


def main() -> int:
    items = canary.load()
    if not items:
        print("no canary set: run scripts/build_canary.py first", file=sys.stderr)
        return 1
    load_env()
    client = LLMClient.from_config(load_config().models)
    result = canary.run(SeverityAwareJudge.for_client(client, use_cache=False), items)
    canary.save(result)
    print(
        f"canary: caught {result['caught']} of {result['judged']} judged planted errors "
        f"({100 * (result['catch_rate'] or 0):.0f} %), no verdict {result['unavailable']}, "
        f"models {', '.join(result['models'])}"
    )
    for error_type, rate in result["by_error_type"].items():
        print(f"  {error_type:22} {100 * rate:.0f} %")
    return 0


if __name__ == "__main__":
    sys.exit(main())
