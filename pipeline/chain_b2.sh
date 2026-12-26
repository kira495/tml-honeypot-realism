#!/usr/bin/env bash
# Wait until batch 1's run sessions end, clear leftover Docker networks, then start batch 2.
cd /home/rahul/work/tml-honeypot-realism
while tmux has-session -t mr_ds 2>/dev/null || tmux has-session -t mc_ds 2>/dev/null || tmux has-session -t mr_ink 2>/dev/null || tmux has-session -t mc_ink 2>/dev/null; do sleep 60; done
if grep -q "CAP EXCEEDED: stopping \['mr_ds'" runs/logs/watchdog.log; then echo "batch 1 hit its cap; not starting batch 2" >> runs/logs/chain_b2.log; exit 0; fi
docker network prune -f >/dev/null 2>&1
echo "$(date +%T) starting batch 2" >> runs/logs/chain_b2.log
N=2 CAP=45 bash pipeline/launch_b2.sh >> runs/logs/chain_b2.log 2>&1
