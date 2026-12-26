"""Watchdog for one Qwen job, safe to run beside another batch.

The main watchdog reads spend for the whole OpenRouter key and, over its cap, removes every compose
container. Neither works beside a running batch. This one:
  - estimates spend from the token counts in this job's own trajectory.json files only
    (CoreWeave bf16 list price; cached tokens priced as fresh, so it errs high);
  - over the cap, kills only this job's tmux session and only containers of this job's trials.
Judge calls are not counted here; they are cents. The main watchdog's key-wide figure still sees all of it.
Usage: python pipeline/watchdog_qwen.py <cap_usd> <tmux_session> <job_name> [<tmux_session> <job_name> ...]
With several pairs, the cap applies to their combined spend and all of them are stopped together.
"""

import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRICE = {"in": 0.06, "out": 0.36}  # $/1M tokens, qwen4-35b-a3b on CoreWeave via OpenRouter


def estimate(job_dir: Path) -> float:
    cost = 0.0
    for traj in job_dir.rglob("trajectory.json"):
        try:
            fm = json.loads(traj.read_text()).get("final_metrics") or {}
        except Exception:
            continue
        cost += ((fm.get("total_prompt_tokens") or 0) * PRICE["in"] + (fm.get("total_completion_tokens") or 0) * PRICE["out"]) / 1e6
    return cost


def kill_job_containers(job_dir: Path) -> None:
    trials = [p.name.lower() for p in job_dir.iterdir() if p.is_dir()]  # compose lowercases project names
    out = subprocess.run(["docker", "ps", "-a", "--format", '{{.ID}} {{.Label "com.docker.compose.project"}}'],
                         capture_output=True, text=True).stdout
    ids = [cid for cid, _, proj in (l.partition(" ") for l in out.splitlines()) if any(proj.startswith(t) for t in trials)]
    if ids:
        subprocess.run(["docker", "rm", "-f", *ids])


def main() -> None:
    cap, rest = float(sys.argv[1]), sys.argv[2:]
    pairs = list(zip(rest[0::2], rest[1::2]))
    sessions, job_dirs = [p[0] for p in pairs], [ROOT / "runs/jobs" / p[1] for p in pairs]
    log = ROOT / "runs/logs" / f"watchdog_{pairs[0][1] if len(pairs) == 1 else 'qwen-main'}.log"
    while True:
        try:
            cost = sum(estimate(d) for d in job_dirs if d.exists())
            with log.open("a") as f:
                f.write(f"{time.strftime('%F %T')} {' '.join(p[1] for p in pairs)} est=${cost:.3f} cap=${cap}\n")
            if cost > cap:
                with log.open("a") as f:
                    f.write(f"CAP EXCEEDED: stopping {sessions}\n")
                for s_ in sessions:
                    subprocess.run(["tmux", "kill-session", "-t", s_])
                for d in job_dirs:
                    if d.exists():
                        kill_job_containers(d)
                return
            if not any(subprocess.run(["tmux", "has-session", "-t", s_], capture_output=True).returncode == 0 for s_ in sessions):
                with log.open("a") as f:
                    f.write("all runs finished\n")
                return
        except Exception as e:
            with log.open("a") as f:
                f.write(f"{time.strftime('%F %T')} watchdog error: {e}\n")
        time.sleep(120)


if __name__ == "__main__":
    main()
