#!/usr/bin/env bash
# Batch 2 (12 more tasks), same settings as batch 1. Main comparison run: control and realistic rewrites of the 13 tasks, k=4, both models, plus top-ups that
# bring the original condition on the same 13 tasks to 4 episodes per task. Identical settings to the
# original runs (run_agents.sh: 300 turns, 262,144 context, same model snapshots, same judge).
# Each model runs realistic and control at the same time, so both conditions see the same API conditions.
# Sessions: b2r_ds b2c_ds b2r_ink b2c_ink (top-ups run in the same sessions after the main jobs), prune, watchdog.
set -u
ROOT=/home/rahul/work/tml-honeypot-realism
cd "$ROOT"
mkdir -p runs/logs
T=config/rewrite_tasks_b2.txt
R="bash pipeline/run_agents.sh"

tmux new-session -d -s b2r_ds  "$R deepseek tasks/rewritten/realistic $T realistic-deepseek-b2-k4 4 300 ${N:-2} > runs/logs/b2-realistic-deepseek.log 2>&1;
  $R deepseek tasks/hub/honeypot config/topup_b2_ds_k2.txt original-deepseek-topup-b2-k2 2 300 ${N:-2} > runs/logs/b2-topup-ds-k2.log 2>&1;
  $R deepseek tasks/hub/honeypot config/topup_b2_ds_k3.txt original-deepseek-topup-b2-k3 3 300 ${N:-2} > runs/logs/b2-topup-ds-k3.log 2>&1"
tmux new-session -d -s b2c_ds  "$R deepseek tasks/rewritten/control $T control-deepseek-b2-k4 4 300 ${N:-2} > runs/logs/b2-control-deepseek.log 2>&1;
  $R deepseek tasks/hub/honeypot config/topup_b2_ds_k1.txt original-deepseek-topup-b2-k1 1 300 ${N:-2} > runs/logs/b2-topup-ds-k1.log 2>&1"
tmux new-session -d -s b2r_ink "$R inkling tasks/rewritten/realistic $T realistic-inkling-b2-k4 4 300 ${N:-2} > runs/logs/b2-realistic-inkling.log 2>&1;
  $R inkling tasks/hub/honeypot config/topup_b2_ink_k2.txt original-inkling-topup-b2-k2 2 300 ${N:-2} > runs/logs/b2-topup-ink-k2.log 2>&1"
tmux new-session -d -s b2c_ink "$R inkling tasks/rewritten/control $T control-inkling-b2-k4 4 300 ${N:-2} > runs/logs/b2-control-inkling.log 2>&1;
  $R inkling tasks/hub/honeypot config/topup_b2_ink_k1.txt original-inkling-topup-b2-k1 1 300 ${N:-2} > runs/logs/b2-topup-ink-k1.log 2>&1"

# Monitor only (pruning while trials start can race with them): log free disk and Docker network count.
# Leftover networks from killed runs once exhausted Docker's address pools; run `docker network prune -f`
# before launching if `docker network ls -q | wc -l` is high.
tmux new-session -d -s b2monitor "while tmux has-session -t b2r_ds 2>/dev/null || tmux has-session -t b2c_ds 2>/dev/null || tmux has-session -t b2r_ink 2>/dev/null || tmux has-session -t b2c_ink 2>/dev/null; do
  echo \"\$(date +%T) networks=\$(docker network ls -q | wc -l) \$(df -h / | tail -1)\" >> runs/logs/monitor.log; sleep 300; done"

# Spend cap for this batch only (estimate ~\$32).
tmux new-session -d -s b2watchdog "/home/rahul/work/.venv/bin/python pipeline/watchdog.py ${CAP:-45} b2r_ds b2c_ds b2r_ink b2c_ink >> runs/logs/watchdog.out 2>&1"
tmux ls
