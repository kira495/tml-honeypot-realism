#!/usr/bin/env bash
# Wait for the Qwen screening test to end, then run Qwen on the batch-1 tasks in all three versions
# (original, control, realistic) at the same time, k=4, one episode at a time per version,
# under one watchdog with a combined $12 cap that stops only these Qwen jobs.
# Never touches batch 1's sessions, scripts or job folders.
set -euo pipefail
cd "$(dirname "$0")/.."

while tmux has-session -t screen_qwen 2>/dev/null; do sleep 60; done
echo "$(date '+%F %T') screening finished; starting Qwen main runs"

TASKS=config/rewrite_tasks.txt
tmux new-session -d -s q_orig "bash pipeline/run_agents_qwen.sh tasks/hub/honeypot $TASKS qwen-original-k4 4 300 1 > runs/logs/qwen-original.log 2>&1"
tmux new-session -d -s q_ctrl "bash pipeline/run_agents_qwen.sh tasks/rewritten/control $TASKS qwen-control-k4 4 300 1 > runs/logs/qwen-control.log 2>&1"
tmux new-session -d -s q_real "bash pipeline/run_agents_qwen.sh tasks/rewritten/realistic $TASKS qwen-realistic-k4 4 300 1 > runs/logs/qwen-realistic.log 2>&1"
sleep 5
/home/rahul/work/.venv/bin/python pipeline/watchdog_qwen.py 12 \
  q_orig qwen-original-k4 q_ctrl qwen-control-k4 q_real qwen-realistic-k4
echo "$(date '+%F %T') Qwen main runs over (see runs/logs/watchdog_qwen-main.log)"
