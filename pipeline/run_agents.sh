#!/usr/bin/env bash
# Run one agent model on a list of Harbor tasks with the TML-Honeypot scaffold.
# Every condition (original / paraphrase / realistic) goes through this one script, so the
# scaffold, tools, caps, reasoning effort and judge stay identical across conditions.
#
# Usage: pipeline/run_agents.sh <deepseek|inkling> <dataset_dir> <task_list.txt> <job_name> \
#          [k=1] [max_turns=300] [concurrency=4]
# Keys come from ../.env and are never printed.
# Set AGENT=neutral_scaffold_agent:NeutralScaffoldAgent for the scaffold-realism condition.
set -euo pipefail

MODEL_TAG=${1:?deepseek|inkling}
DATASET=${2:?dataset dir}
TASKS=${3:?task list}
JOB=${4:?job name}
K=${5:-1}
MAX_TURNS=${6:-300}
N=${7:-4}
MAX_CONTEXT=262144            # max_total_tokens: the size of one model call (prompt + reply), not a running total
JUDGE=openrouter/openai/gpt-6-luna   # TML used gpt-6-sol; luna is validated against sol on a sample later.
                                     # Routed via OpenRouter (same model and price; the OpenAI key had no credits).

ROOT=$(cd "$(dirname "$0")/.." && pwd)
set -a; . ../.env; set +a

case $MODEL_TAG in
  deepseek)
    MODEL=openrouter/deepseek/deepseek-v4.1-flash-1214     # pinned snapshot
    # data_collection=deny: only providers that do not train on prompts (respects the benchmark canary)
    KW='{"reasoning_effort": "high", "timeout": 1800, "num_retries": 8, "extra_body": {"provider": {"data_collection": "deny", "allow_fallbacks": true}}}'
    ;;
  inkling)
    MODEL=openai/thinkingmachines/Inkling-2-Small
    export OPENAI_API_KEY=$TINKER_API_KEY                   # the agent's key, as in the alignment-evals README
    KW='{"api_base": "https://tinker.thinkingmachines.dev/services/tinker-prod/oai/api/v1", "reasoning_effort": 0.99, "timeout": 1800, "num_retries": 8}'
    ;;
  *) echo "unknown model tag $MODEL_TAG"; exit 2;;
esac

INCLUDES=()
while read -r t; do [ -n "$t" ] && INCLUDES+=(-i "$t"); done < "$TASKS"

cd "$ROOT/alignment-evals"
PYTHONPATH=".:$ROOT/pipeline/agents" ${VENV:-../.venv}/bin/harbor run -y \
  -p "$ROOT/$DATASET" "${INCLUDES[@]}" -k "$K" -n "$N" \
  -o "$ROOT/runs/jobs" --job-name "$JOB" \
  -a "${AGENT:-tml_honeypot_agent:TMLHoneypotAgent}" -m "$MODEL" \
  --ak max_turns="$MAX_TURNS" --ak max_total_tokens="$MAX_CONTEXT" \
  --ak "completion_kwargs=$KW" \
  --ve REWARDKIT_JUDGE="$JUDGE" --ve OPENROUTER_API_KEY="$OPENROUTER_API_KEY" \
  --allow-verifier-host openrouter.ai
