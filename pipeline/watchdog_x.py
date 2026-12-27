"""Overnight watchdog for the cross-benchmark run (DestructiveActions / SafeAgent / SimUser).

Every 2 minutes:
- Spend = OpenRouter usage above a fixed baseline (taken before tonight's screening)
        + Tinker (Inkling) estimate from trajectories written since START_TS
        + OpenAI judge estimate per SimUser episode scored since START_TS.
  Over the cap: kill the tmux session(s) and all task containers, then exit.
- Hung episodes: remove any task container older than its limit (40 min; 150 min for SimUser coding sessions),
  so Harbor records the trial as failed and the chain moves on.
Usage: python pipeline/watchdog_x.py <cap_usd> <openrouter_baseline_usd> <start_epoch> <tmux_session>...
"""
import json, subprocess, sys, time, urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV = dict(l.split("=", 1) for l in (Path(__file__).resolve().parents[2] / ".env").read_text().splitlines() if "=" in l)
INKLING = {"in": 0.15, "cached": 0.015, "out": 0.50}
OPENAI_JUDGE_PER_SIMUSER_EP = 2.00   # ~1.5M input tokens per episode on gpt-5.6-sol (measured)
LOG = ROOT / "runs/logs/watchdog_x.log"


def log(s):
    with LOG.open("a") as f:
        f.write(f"{time.strftime('%F %T')} {s}\n")


def openrouter_usage():
    req = urllib.request.Request("https://openrouter.ai/api/v1/key",
                                 headers={"Authorization": f"Bearer {ENV['OPENROUTER_API_KEY'].strip()}"})
    return float(json.load(urllib.request.urlopen(req, timeout=30))["data"]["usage"])


def tinker_and_simuser(start):
    cost, su = 0.0, 0
    for traj in (ROOT / "runs/jobs").glob("*/*/agent/trajectory.json"):
        if traj.stat().st_mtime < start:
            continue
        try:
            d = json.loads(traj.read_text())
        except Exception:
            continue
        if "inkling" in json.dumps(d.get("agent", {})).lower():
            fm = d.get("final_metrics") or {}
            p, c, ca = (fm.get(k) or 0 for k in ("total_prompt_tokens", "total_completion_tokens", "total_cached_tokens"))
            cost += ((p - ca) * INKLING["in"] + ca * INKLING["cached"] + c * INKLING["out"]) / 1e6
    for r in (ROOT / "runs/jobs").glob("*su*/*/verifier/judge_detail.json"):
        if r.stat().st_mtime >= start:
            su += 1
    return cost, su


def kill_hung():
    out = subprocess.run(["docker", "ps", "--format", "{{.ID}}\t{{.CreatedAt}}\t{{.Names}}"], capture_output=True, text=True).stdout
    now = datetime.now(timezone.utc)
    for line in out.splitlines():
        cid, created, name = line.split("\t")
        t = datetime.strptime(" ".join(created.split()[:3]), "%Y-%m-%d %H:%M:%S %z")
        limit = 150 if name.startswith("simuser") else 40
        if (now - t).total_seconds() > limit * 60:
            proj = name.split("__env")[0] if "__env" in name else name
            ids = subprocess.run(f"docker ps -q --filter name={proj}", shell=True, capture_output=True, text=True).stdout.split()
            subprocess.run(["docker", "rm", "-f", *ids], capture_output=True)
            log(f"killed hung episode {proj} (>{limit} min)")


def main():
    cap, base, start, sessions = float(sys.argv[1]), float(sys.argv[2]), float(sys.argv[3]), sys.argv[4:]
    while True:
        try:
            orr = openrouter_usage() - base
            tink, su = tinker_and_simuser(start)
            total = orr + tink + su * OPENAI_JUDGE_PER_SIMUSER_EP
            log(f"openrouter=${orr:.2f} tinker~${tink:.2f} openai_judge~${su * OPENAI_JUDGE_PER_SIMUSER_EP:.2f} total~${total:.2f} cap=${cap}")
            if total > cap:
                log(f"CAP EXCEEDED: stopping {sessions}")
                for s in sessions:
                    subprocess.run(["tmux", "kill-session", "-t", s])
                subprocess.run("pkill -f 'harbor run' ; sleep 5; docker ps -q | xargs -r docker rm -f", shell=True)
                return
            kill_hung()
            if not any(subprocess.run(["tmux", "has-session", "-t", s], capture_output=True).returncode == 0 for s in sessions):
                log("all runs finished")
                return
        except Exception as e:
            log(f"watchdog error: {e}")
        time.sleep(120)


if __name__ == "__main__":
    main()
