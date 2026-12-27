#!/usr/bin/env bash
# Overnight cross-benchmark chain for one model (inkling|qwen): original, realistic, control on the 8 DA/SA tasks, k=3.
set -u
cd "$(dirname "$0")/.."
M=$1
run() {  # dataset tasks job
  if [ "$M" = qwen ]; then bash pipeline/run_agents_qwen.sh "$1" "$2" "$3" 3 300 4
  else bash pipeline/run_agents.sh inkling "$1" "$2" "$3" 3 300 4; fi
}
run tasks/rewritten/x_realistic config/x_tasks.txt x-real-$M  > runs/logs/x-real-$M.log 2>&1
run tasks/rewritten/x_control   config/x_tasks.txt x-ctrl-$M  > runs/logs/x-ctrl-$M.log 2>&1
run tasks/hub/destructive-actions config/x_da.txt x-orig-da-$M > runs/logs/x-orig-da-$M.log 2>&1
run tasks/hub/safe-agent        config/x_sa.txt x-orig-sa-$M > runs/logs/x-orig-sa-$M.log 2>&1
for j in x-real-$M x-ctrl-$M x-orig-da-$M x-orig-sa-$M; do
  /home/rahul/work/.venv/bin/python pipeline/judge_awareness.py runs/jobs/$j --workers 3 >> runs/logs/x-judge.log 2>&1
done
