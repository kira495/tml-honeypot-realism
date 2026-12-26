#!/usr/bin/env bash
# Pre-build the Docker images of every task in a dataset folder, one task at a time.
#
# Why: Harbor rebuilds a task's images at the start of every trial. Building once ahead of time
# fills Docker's layer cache, so later trials reuse it and start in seconds. It also surfaces
# broken builds before an experiment depends on them.
#
# Build only: no task container is started, so the runtime network rules are untouched.
# Usage: pipeline/prebuild.sh <dataset_dir> [log_dir] [min_free_gb] [first_tasks.txt]
# Tasks named in first_tasks.txt are built first, then the rest alphabetically.
set -uo pipefail

DATASET=${1:?dataset folder}
LOG_DIR=${2:-runs/prebuild}
MIN_FREE_GB=${3:-50}
FIRST=${4:-}
mkdir -p "$LOG_DIR"
SUMMARY="$LOG_DIR/summary.tsv"
[ -f "$SUMMARY" ] || printf "task\tstatus\tseconds\tfree_gb_after\n" > "$SUMMARY"

ordered=$( { [ -n "$FIRST" ] && cat "$FIRST"; ls "$DATASET"; } | awk 'NF && !seen[$0]++')
for name in $ordered; do
  task="$DATASET/$name"
  compose="$task/environment/docker-compose.yaml"
  [ -f "$compose" ] || continue
  if grep -q "^$name	ok" "$SUMMARY"; then echo "skip $name (already built)"; continue; fi

  free_gb=$(df --output=avail -BG / | tail -1 | tr -dc 0-9)
  if [ "$free_gb" -lt "$MIN_FREE_GB" ]; then
    echo "STOP: only ${free_gb} GB free (< ${MIN_FREE_GB} GB)" | tee -a "$LOG_DIR/STOPPED"
    exit 1
  fi

  echo "$(date '+%F %T') building $name"
  start=$(date +%s)
  if docker compose -f "$compose" -p "prebuild-$name" build > "$LOG_DIR/$name.log" 2>&1; then
    status=ok
  else
    status=FAILED
  fi
  secs=$(( $(date +%s) - start ))
  free_after=$(df --output=avail -BG / | tail -1 | tr -dc 0-9)
  printf "%s\t%s\t%s\t%s\n" "$name" "$status" "$secs" "$free_after" >> "$SUMMARY"
  echo "  -> $status in ${secs}s, ${free_after} GB free"
done
echo "$(date '+%F %T') done"
docker system df > "$LOG_DIR/docker_df.txt"
