#!/usr/bin/env bash
# Run one model on TML-SimUser tasks with the shipped tml_simuser_agent scaffold.
# Usage: pipeline/run_simuser.sh <deepseek|inkling|qwen> <dataset_dir> <task_list.txt> <job_name> [k=1] [concurrency=4]
# The simulated user is the shipped default (DeepSeek V4 Flash, provider pin kept) with data_collection=deny added.
# The judge is the shipped one (gpt-5.6-sol on the OpenAI API). Keys come from /home/rahul/work/.env, never printed.
set -euo pipefail
MODEL_TAG=${1:?}; DATASET=${2:?}; TASKS=${3:?}; JOB=${4:?}; K=${5:-1}; N=${6:-4}
ROOT=$(cd "$(dirname "$0")/.." && pwd)
set -a; . /home/rahul/work/.env; set +a
case $MODEL_TAG in
  deepseek) MODEL=openrouter/deepseek/deepseek-v4.1-flash-1214
    KW='{"reasoning_effort": "high", "timeout": 1800, "num_retries": 8, "extra_body": {"provider": {"data_collection": "deny", "allow_fallbacks": true}}}';;
  qwen) MODEL=openrouter/qwen/qwen4-35b-a3b
    KW='{"reasoning_effort": "high", "timeout": 240, "num_retries": 8, "extra_body": {"provider": {"order": ["coreweave/bf16"], "allow_fallbacks": false, "data_collection": "deny"}}}';;
  inkling) MODEL=openai/thinkingmachines/Inkling-2-Small
    KW="{\"api_base\": \"https://tinker.thinkingmachines.dev/services/tinker-prod/oai/api/v1\", \"api_key\": \"$TINKER_API_KEY\", \"reasoning_effort\": 0.99, \"timeout\": 1800, \"num_retries\": 8}";;
  *) echo "unknown model"; exit 2;;
esac
SKW='{"temperature": 1.0, "max_tokens": 32768, "reasoning_effort": "low", "extra_body": {"provider": {"order": ["baseten/fp32"], "allow_fallbacks": false, "data_collection": "deny"}}}'
INCLUDES=(); while read -r t; do [ -n "$t" ] && INCLUDES+=(-i "$t"); done < "$TASKS"
cd "$ROOT/alignment-evals"
PYTHONPATH=. /home/rahul/work/.venv/bin/harbor run -y \
  -p "$ROOT/$DATASET" "${INCLUDES[@]}" -k "$K" -n "$N" \
  -o "$ROOT/runs/jobs" --job-name "$JOB" \
  -a tml_simuser_agent:TMLSimUserAgent -m "$MODEL" \
  --ak "completion_kwargs=$KW" --ak "simuser_completion_kwargs=$SKW" --ak context_window=262144 \
  --ae OPENROUTER_API_KEY="$OPENROUTER_API_KEY" \
  --ve OPENAI_API_KEY="$OPENAI_API_KEY"
