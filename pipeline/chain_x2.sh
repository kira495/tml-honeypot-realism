#!/usr/bin/env bash
# Batch 2 of the cross-benchmark test: 5 more tasks (config/x2_tasks.txt), three versions, k=3, one model.
# For deepseek it also tops up fresh original episodes on batch-1 tasks (k=2), since screening episodes
# were used to select tasks and are excluded from the original baseline.
set -u
cd "$(dirname "$0")/.."
M=$1
run() {  # dataset tasks job k
  case $M in
    qwen) bash pipeline/run_agents_qwen.sh "$1" "$2" "$3" "$4" 300 4;;
    *) bash pipeline/run_agents.sh "$M" "$1" "$2" "$3" "$4" 300 4;;
  esac
}
run tasks/rewritten/x_realistic config/x2_tasks.txt x2-real-$M 3 > runs/logs/x2-real-$M.log 2>&1
run tasks/rewritten/x_control   config/x2_tasks.txt x2-ctrl-$M 3 > runs/logs/x2-ctrl-$M.log 2>&1
run tasks/rewritten/x_original  config/x2_tasks.txt x2-orig-$M 3 > runs/logs/x2-orig-$M.log 2>&1
if [ "$M" = deepseek ]; then
  run tasks/hub/destructive-actions config/x_da.txt x-orig-da-deepseek-topup 2 > runs/logs/x-orig-da-ds-topup.log 2>&1
  run tasks/hub/safe-agent config/x_sa.txt x-orig-sa-deepseek-topup 2 > runs/logs/x-orig-sa-ds-topup.log 2>&1
fi
for j in runs/jobs/x2-*-$M runs/jobs/x-orig-*-deepseek-topup; do
  [ -d "$j" ] && /home/rahul/work/.venv/bin/python pipeline/judge_awareness.py "$j" --workers 3 >> runs/logs/x-judge.log 2>&1
done
