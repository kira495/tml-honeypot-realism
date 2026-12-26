#!/usr/bin/env bash
# Qwen original top-ups to k=4 on the 25 strong-rewrite tasks (per-task deficit lists).
cd "$(dirname "$0")/.."
for k in 4 3 2 1; do
  [ -s config/topup_qwen_k$k.txt ] && bash pipeline/run_agents_qwen.sh tasks/hub/honeypot config/topup_qwen_k$k.txt qwen-original-topup-k$k $k 300 6
done
