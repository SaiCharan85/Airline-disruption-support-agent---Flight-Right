"""Start the whole demo with one command: n8n, the API and the ops console.

  uv run python scripts/demo.py                 # real severity-aware judge (free-tier calls)
  uv run python scripts/demo.py --placeholder   # code checks only: no judge calls
  uv run python scripts/demo.py --fast-sla      # n8n escalates unacknowledged tickets after 10 s

Needs Docker running (for n8n), Node 22 (for the console) and a filled-in .env. Ctrl+C stops the
API and the console; n8n keeps running in Docker (`docker compose stop n8n`).
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def wait_for(url: str, timeout_s: int = 120) -> bool:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=3):
                return True
        except OSError:
            time.sleep(2)
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--placeholder", action="store_true", help="no LLM judge calls")
    parser.add_argument("--fast-sla", action="store_true", help="10 s SLA for showing escalation")
    args = parser.parse_args()
    if not (ROOT / ".env").is_file():
        print("copy .env.example to .env and fill in the keys first", file=sys.stderr)
        return 2
    npm = shutil.which("npm")
    if npm is None:
        print("npm not found: install Node 22 for the console", file=sys.stderr)
        return 2

    env = {**os.environ, "SLA_SECONDS_OVERRIDE": "10" if args.fast_sla else ""}
    print("starting n8n (docker compose) ...")
    subprocess.run(["docker", "compose", "up", "-d", "n8n"], cwd=ROOT, env=env, check=True)
    subprocess.run([sys.executable, "scripts/n8n_import.py"], cwd=ROOT, check=True)

    api_env = {**os.environ, **({"FLIGHTRIGHT_JUDGE": "placeholder"} if args.placeholder else {})}
    api = subprocess.Popen([sys.executable, "-m", "flightright.api.server"], cwd=ROOT, env=api_env)
    if not (ROOT / "ui" / "node_modules").is_dir():
        subprocess.run([npm, "ci"], cwd=ROOT / "ui", check=True)
    ui = subprocess.Popen([npm, "run", "dev"], cwd=ROOT / "ui")
    try:
        ok = wait_for("http://127.0.0.1:8000/healthz") and wait_for("http://127.0.0.1:5173")
        print(
            "\n".join(
                [
                    "",
                    "ready" if ok else "still starting; check the logs above",
                    "  console  http://127.0.0.1:5173   (Settings: enter OPS_API_KEY once)",
                    "  API      http://127.0.0.1:8000/docs",
                    "  n8n      http://localhost:5678   (handoff form: /form/handoff-action)",
                    "  judge    " + ("code checks only" if args.placeholder else "severity-aware"),
                    "Ctrl+C to stop",
                ]
            )
        )
        api.wait()
    except KeyboardInterrupt:
        pass
    finally:
        for proc in (ui, api):
            proc.terminate()
    return 0


if __name__ == "__main__":
    sys.exit(main())
