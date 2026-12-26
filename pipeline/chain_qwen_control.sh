#!/usr/bin/env bash
# Runs after the Qwen original top-ups: strong-control on all 25 tasks, then the lockfile strong
# rerun (its .npmrc edit was reverted after qwen-strong-k4 ran, so those 4 episodes are replaced).
cd "$(dirname "$0")/.."
while tmux has-session -t qwen_topup 2>/dev/null; do sleep 60; done
docker network prune -f >/dev/null
bash pipeline/run_agents_qwen.sh tasks/rewritten/strong_control config/strong_tasks_all.txt qwen-strong-control-k4 4 300 6
bash pipeline/run_agents_qwen.sh tasks/rewritten/strong config/strong_lockfile.txt qwen-strong-lockfile-k4 4 300 4
