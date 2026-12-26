#!/usr/bin/env bash
# Resume a stopped Harbor job with a new concurrency. Finished trials are kept; trials without a
# result (cut off when the job was stopped) are deleted and rerun by Harbor. Every other setting
# (model, caps, judge, k) comes from the job's own config.json, so it is unchanged.
# Usage: pipeline/resume_job.sh <deepseek|inkling|qwen> <job_name> <concurrency>
set -euo pipefail
MODEL_TAG=$1; JOB=$2; N=$3
ROOT=$(cd "$(dirname "$0")/.." && pwd -P)
set -a; . /home/rahul/work/.env; set +a
[ "$MODEL_TAG" = inkling ] && export OPENAI_API_KEY=$TINKER_API_KEY
CFG="$ROOT/runs/jobs/$JOB/config.json"
/home/rahul/work/.venv/bin/python - "$CFG" "$N" <<'EOF'
import json, sys
p, n = sys.argv[1], int(sys.argv[2])
d = json.load(open(p)); d["n_concurrent_trials"] = n
json.dump(d, open(p, "w"), indent=4)
lp = p.replace("config.json", "lock.json")          # the lock records concurrency too and must match
l = json.load(open(lp)); l["n_concurrent_trials"] = n
json.dump(l, open(lp, "w"), indent=4)
EOF
cd "$ROOT/alignment-evals"
PYTHONPATH=. /home/rahul/work/.venv/bin/harbor jobs resume -p "$ROOT/runs/jobs/$JOB" -f RuntimeError -f CancelledError -f EnvironmentStartTimeoutError   # rerun trials that failed to start or were cut off
