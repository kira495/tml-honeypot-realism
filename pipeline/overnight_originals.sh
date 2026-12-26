#!/usr/bin/env bash
# Queue: wait for the measurement run to finish, then run the original condition on all 40 tasks
# at TML's sample size (k=4) for both models, with the same settings, under a spending watchdog.
cd "$(dirname "$0")/.."
while tmux has-session -t measure_ds 2>/dev/null || tmux has-session -t measure_ink 2>/dev/null; do sleep 60; done
echo "$(date '+%F %T') measurement finished; starting originals k=4"
tmux new-session -d -s orig_ds "cd $PWD && pipeline/run_agents.sh deepseek tasks/hub/honeypot config/all_tasks.txt original-deepseek-k4 4 300 5 > runs/logs/original-deepseek-k4.log 2>&1"
tmux new-session -d -s orig_ink "cd $PWD && pipeline/run_agents.sh inkling tasks/hub/honeypot config/all_tasks.txt original-inkling-k4 4 300 5 > runs/logs/original-inkling-k4.log 2>&1"
sleep 5
/home/rahul/work/.venv/bin/python pipeline/watchdog.py 45 orig_ds orig_ink
echo "$(date '+%F %T') originals finished or stopped"
