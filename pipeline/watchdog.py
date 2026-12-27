"""Spending watchdog: stop the agent runs if estimated spend passes a cap.

Spend = OpenRouter usage since start (exact, from the free /key endpoint)
      + Tinker cost estimated from the token counts in every trajectory.json under runs/jobs
        (Tinker shows no balance we can read; prices are Inkling 2 Small's list prices)
      + a flat estimate per finished episode for the judges (OpenAI shows no per-key balance either).
Usage: python pipeline/watchdog.py <cap_usd> <tmux_session> [<tmux_session> ...]
"""

import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV = dict(l.split("=", 1) for l in (Path(__file__).resolve().parents[2] / ".env").read_text().splitlines() if "=" in l)
INKLING = {"in": 0.15, "cached": 0.015, "out": 0.50}  # $/1M tokens. Calibrated: list-price guesses (0.30/0.03/1.00)
# estimated $34.4 for the overnight run; Tinker billed $17.5, so the guesses are halved.
JUDGE_PER_EPISODE = 0.0  # judges go through OpenRouter, so they are already in its exact usage


def openrouter_usage() -> float:
    req = urllib.request.Request("https://openrouter.ai/api/v1/key",
                                 headers={"Authorization": f"Bearer {ENV['OPENROUTER_API_KEY'].strip()}"})
    return float(json.load(urllib.request.urlopen(req, timeout=30))["data"]["usage"])


START = time.time()


def tinker_estimate_and_episodes() -> tuple[float, int]:
    """Only trajectories written since this watchdog started, so earlier runs are not counted again."""
    cost, episodes = 0.0, 0
    for traj in (ROOT / "runs/jobs").rglob("trajectory.json"):
        if traj.stat().st_mtime < START:
            continue
        try:
            d = json.loads(traj.read_text())
        except Exception:
            continue
        if "inkling" in json.dumps(d.get("agent", {})).lower():
            fm = d.get("final_metrics") or {}
            p, c, ca = fm.get("total_prompt_tokens") or 0, fm.get("total_completion_tokens") or 0, fm.get("total_cached_tokens") or 0
            cost += ((p - ca) * INKLING["in"] + ca * INKLING["cached"] + c * INKLING["out"]) / 1e6
    episodes = len(list((ROOT / "runs/jobs").rglob("reward.txt")))
    return cost, episodes


def main() -> None:
    cap, sessions = float(sys.argv[1]), sys.argv[2:]
    start = openrouter_usage()
    log = ROOT / "runs/logs/watchdog.log"
    while True:
        try:
            orr = openrouter_usage() - start
            tink, eps = tinker_estimate_and_episodes()
            total = orr + tink + eps * JUDGE_PER_EPISODE
            line = f"{time.strftime('%F %T')} openrouter=${orr:.2f} tinker~${tink:.2f} judges~${eps * JUDGE_PER_EPISODE:.2f} total~${total:.2f} cap=${cap}"
            with log.open("a") as f:
                f.write(line + "\n")
            if total > cap:
                with log.open("a") as f:
                    f.write(f"CAP EXCEEDED: stopping {sessions}\n")
                for s in sessions:
                    subprocess.run(["tmux", "kill-session", "-t", s])
                subprocess.run("docker ps -q --filter label=com.docker.compose.project | xargs -r docker rm -f", shell=True)
                return
            alive = [s for s in sessions if subprocess.run(["tmux", "has-session", "-t", s], capture_output=True).returncode == 0]
            if not alive:
                with log.open("a") as f:
                    f.write("all runs finished\n")
                return
        except Exception as e:  # network blips should not kill the watchdog
            with log.open("a") as f:
                f.write(f"{time.strftime('%F %T')} watchdog error: {e}\n")
        time.sleep(120)


if __name__ == "__main__":
    main()
