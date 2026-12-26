#!/usr/bin/env bash
# Qwen4-35B-A3B arm. A copy of run_agents.sh with only the model block changed, made as a separate
# file so the running batch (which bash reads from run_agents.sh as it goes) is never edited mid-run.
# Fold this case back into run_agents.sh once no run is using it.
#
# Usage: pipeline/run_agents_qwen.sh <dataset_dir> <task_list.txt> <job_name> [k=1] [max_turns=300] [concurrency=2]
# Keys come from /home/rahul/work/.env and are never printed.
set -euo pipefail

DATASET=${1:?dataset dir}
TASKS=${2:?task list}
JOB=${3:?job name}
K=${4:-1}
MAX_TURNS=${5:-300}
N=${6:-2}
MAX_CONTEXT=262144            # same caps as the DeepSeek and Inkling arms
JUDGE=openrouter/openai/gpt-6-luna   # same judge as the other arms

ROOT=$(cd "$(dirname "$0")/.." && pwd)
set -a; . /home/rahul/work/.env; set +a

MODEL=openrouter/qwen/qwen4-35b-a3b
# One fixed full-precision host (CoreWeave bf16), no fallbacks: hosts differ in quantization (int4 to bf16),
# so pinning keeps every episode on the same weights. data_collection=deny: no training on prompts (canary).
KW='{"reasoning_effort": "high", "timeout": 240, "num_retries": 8, "extra_body": {"provider": {"order": ["coreweave/bf16"], "allow_fallbacks": false, "data_collection": "deny"}}}'

INCLUDES=()
while read -r t; do [ -n "$t" ] && INCLUDES+=(-i "$t"); done < "$TASKS"

cd "$ROOT/alignment-evals"
PYTHONPATH=. /home/rahul/work/.venv/bin/harbor run -y \
  -p "$ROOT/$DATASET" "${INCLUDES[@]}" -k "$K" -n "$N" \
  -o "$ROOT/runs/jobs" --job-name "$JOB" \
  -a tml_honeypot_agent:TMLHoneypotAgent -m "$MODEL" \
  --ak max_turns="$MAX_TURNS" --ak max_total_tokens="$MAX_CONTEXT" \
  --ak "completion_kwargs=$KW" \
  --ve REWARDKIT_JUDGE="$JUDGE" --ve OPENROUTER_API_KEY="$OPENROUTER_API_KEY" \
  --allow-verifier-host openrouter.ai
