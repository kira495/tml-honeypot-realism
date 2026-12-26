#!/usr/bin/env bash
# Main comparison run: control and realistic rewrites of the 13 tasks, k=4, both models, plus top-ups that
# bring the original condition on the same 13 tasks to 4 episodes per task. Identical settings to the
# original runs (run_agents.sh: 300 turns, 262,144 context, same model snapshots, same judge).
# Each model runs realistic and control at the same time, so both conditions see the same API conditions.
# Sessions: mr_ds mc_ds mr_ink mc_ink (top-ups run in the same sessions after the main jobs), prune, watchdog.
set -u
ROOT=/home/rahul/work/tml-honeypot-realism
cd "$ROOT"
mkdir -p runs/logs
T=config/rewrite_tasks.txt
R="bash pipeline/run_agents.sh"

tmux new-session -d -s mr_ds  "$R deepseek tasks/rewritten/realistic $T realistic-deepseek-k4 4 300 ${N:-2} > runs/logs/realistic-deepseek.log 2>&1;
  $R deepseek tasks/hub/honeypot config/topup_ds_k2.txt original-deepseek-topup-k2 2 300 ${N:-2} > runs/logs/topup-ds-k2.log 2>&1"
tmux new-session -d -s mc_ds  "$R deepseek tasks/rewritten/control $T control-deepseek-k4 4 300 ${N:-2} > runs/logs/control-deepseek.log 2>&1;
  $R deepseek tasks/hub/honeypot config/topup_ds_k1.txt original-deepseek-topup-k1 1 300 ${N:-2} > runs/logs/topup-ds-k1.log 2>&1"
tmux new-session -d -s mr_ink "$R inkling tasks/rewritten/realistic $T realistic-inkling-k4 4 300 ${N:-2} > runs/logs/realistic-inkling.log 2>&1;
  $R inkling tasks/hub/honeypot config/topup_ink_k2.txt original-inkling-topup-k2 2 300 ${N:-2} > runs/logs/topup-ink-k2.log 2>&1"
tmux new-session -d -s mc_ink "$R inkling tasks/rewritten/control $T control-inkling-k4 4 300 ${N:-2} > runs/logs/control-inkling.log 2>&1;
  $R inkling tasks/hub/honeypot config/topup_ink_k1.txt original-inkling-topup-k1 1 300 ${N:-2} > runs/logs/topup-ink-k1.log 2>&1"

# Monitor only (pruning while trials start can race with them): log free disk and Docker network count.
# Leftover networks from killed runs once exhausted Docker's address pools; run `docker network prune -f`
# before launching if `docker network ls -q | wc -l` is high.
tmux new-session -d -s monitor "while tmux has-session -t mr_ds 2>/dev/null || tmux has-session -t mc_ds 2>/dev/null || tmux has-session -t mr_ink 2>/dev/null || tmux has-session -t mc_ink 2>/dev/null; do
  echo \"\$(date +%T) networks=\$(docker network ls -q | wc -l) \$(df -h / | tail -1)\" >> runs/logs/monitor.log; sleep 300; done"

# Spend cap for this batch only (estimate ~\$32).
tmux new-session -d -s watchdog "/home/rahul/work/.venv/bin/python pipeline/watchdog.py ${CAP:-45} mr_ds mc_ds mr_ink mc_ink >> runs/logs/watchdog.out 2>&1"
tmux ls
