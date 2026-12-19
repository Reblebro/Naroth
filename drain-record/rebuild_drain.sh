#!/usr/bin/env bash
# Rebuild the 200-entry drain proof from a clean checkout of this branch.
# Usage: drain-record/rebuild_drain.sh <output-dir> [python]
# The output directory must not exist. This runs the real local service from a
# fresh candidate checkout at the current source tip (or
# REBUILD_CANDIDATE_COMMIT) plus a temporary strict signing policy commit; it
# does not push, merge, deploy or touch owner data.
set -euo pipefail

OUT="${1:?usage: drain-record/rebuild_drain.sh <output-dir> [python]}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

if [ -n "${2:-}" ]; then
  PYTHON_CANDIDATE="$2"
elif [ -x "$ROOT/naroth-test-venv/bin/python" ]; then
  PYTHON_CANDIDATE="$ROOT/naroth-test-venv/bin/python"
elif [ -x "$ROOT/../naroth-test-venv/bin/python" ]; then
  PYTHON_CANDIDATE="$ROOT/../naroth-test-venv/bin/python"
else
  PYTHON_CANDIDATE=python3
fi
if [[ "$PYTHON_CANDIDATE" == */* ]]; then
  if [[ "$PYTHON_CANDIDATE" != /* ]]; then
    PYTHON_CANDIDATE="$(cd "$(dirname "$PYTHON_CANDIDATE")" && pwd)/$(basename "$PYTHON_CANDIDATE")"
  fi
else
  RESOLVED="$(command -v -- "$PYTHON_CANDIDATE" 2>/dev/null || true)"
  if [ -z "$RESOLVED" ]; then
    echo "error: Python interpreter not found: $PYTHON_CANDIDATE" >&2
    exit 2
  fi
  PYTHON_CANDIDATE="$RESOLVED"
  if [[ "$PYTHON_CANDIDATE" != /* ]]; then
    PYTHON_CANDIDATE="$(cd "$(dirname "$PYTHON_CANDIDATE")" && pwd)/$(basename "$PYTHON_CANDIDATE")"
  fi
fi
PYTHON="$PYTHON_CANDIDATE"
if [ ! -x "$PYTHON" ]; then
  echo "error: Python interpreter is not executable: $PYTHON" >&2
  exit 2
fi

REPO_SOURCE="${REPO_SOURCE:-$ROOT}"
CANDIDATE_COMMIT="${REBUILD_CANDIDATE_COMMIT:-$(git -c safe.directory='*' -C "$REPO_SOURCE" rev-parse HEAD)}"
STAGE_INDEX="${REBUILD_STAGE_INDEX:-}"
STAGE_COUNT="${REBUILD_STAGE_COUNT:-1}"
if [ -e "$OUT" ]; then
  echo "output directory already exists: $OUT" >&2
  exit 2
fi
if ! "$PYTHON" -c 'import torch' >/dev/null 2>&1; then
  echo "error: $PYTHON cannot import torch; pass a Python with torch as arg 2 or set up naroth-test-venv" >&2
  exit 2
fi
if [ -n "$STAGE_INDEX" ]; then
  case "$STAGE_INDEX" in
    ''|*[!0-9]*) echo "error: REBUILD_STAGE_INDEX must be a positive integer" >&2; exit 2 ;;
  esac
else
  STAGE_INDEX=1
fi
case "$STAGE_COUNT" in
  ''|*[!0-9]*) echo "error: REBUILD_STAGE_COUNT must be a positive integer" >&2; exit 2 ;;
esac
if [ "$STAGE_INDEX" -lt 1 ] || [ "$STAGE_INDEX" -gt "$STAGE_COUNT" ]; then
  echo "error: stage index must be between 1 and stage count" >&2; exit 2
fi
mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd)"

git -c safe.directory='*' clone --quiet --no-hardlinks "$REPO_SOURCE" "$OUT/repo"
git -C "$OUT/repo" checkout --quiet "$CANDIDATE_COMMIT"
printf '%s\n' '{"format":"seth-signing-policy-v1","require_signed":true}' > "$OUT/repo/.naroth-signing-policy.json"
git -C "$OUT/repo" add -- .naroth-signing-policy.json
if ! git -C "$OUT/repo" diff --cached --quiet; then
  GIT_AUTHOR_NAME='Naroth Worker' GIT_AUTHOR_EMAIL='worker@invalid' \
  GIT_COMMITTER_NAME='Naroth Worker' GIT_COMMITTER_EMAIL='worker@invalid' \
  GIT_AUTHOR_DATE='Fri Dec 18 01:04:23 2026 +0000' \
  GIT_COMMITTER_DATE='Fri Dec 18 01:04:23 2026 +0000' \
    git -C "$OUT/repo" commit --quiet -m 'Temporary strict signing policy for drain proof'
fi
ACTUAL="$(git -C "$OUT/repo" rev-parse HEAD)"
if [ "$ACTUAL" != "$CANDIDATE_COMMIT" ]; then
  PARENT="$(git -C "$OUT/repo" rev-parse HEAD^)"
  if [ "$PARENT" != "$CANDIDATE_COMMIT" ]; then
    echo "candidate policy commit parent mismatch: $PARENT != $CANDIDATE_COMMIT" >&2
    exit 1
  fi
fi
if [ -n "$(git -C "$OUT/repo" status --porcelain)" ]; then
  echo "candidate repo is not clean" >&2
  exit 1
fi

mkdir -p "$OUT/state"
cat > "$OUT/supervisor.json" <<EOF
{"format":"seth-development-supervisor-v1","enabled":true,"repo":"$OUT/repo","state":"$OUT/state","profile":"desktop","session_seconds":60,"daily_seconds":18000,"cycles":1}
EOF
chmod 600 "$OUT/supervisor.json"
"$PYTHON" -B "$ROOT/naroth/ed25519_98.py" keygen --private-key "$OUT/review.key"
chmod 600 "$OUT/review.key"
# The committed drain queue was created by discovery on an empty queue (200 entries).
# Do not seed the six fixed entries here: they would cap discovery at 194 findings.
"$PYTHON" -B "$ROOT/naroth/selfdev_queue100.py" discover \
  --state "$OUT/state" --config "$OUT/supervisor.json" --local-runner \
  --limit 200 --tests --test-module test_selfdev_import97 > "$OUT/discover.log" 2>&1
if [ -n "${REBUILD_STAGE_COUNT:-}" ]; then
  "$PYTHON" -B "$ROOT/drain-record/rebuild_support.py" slice \
    --queue "$OUT/state/work-queue.json" --index "$STAGE_INDEX" --count "$STAGE_COUNT" \
    > "$OUT/stage-slice.json"
fi
ENTRY_COUNT="$("$PYTHON" -B "$ROOT/drain-record/rebuild_support.py" count --queue "$OUT/state/work-queue.json")"

if [ "${DRAIN_SETUP_ONLY:-0}" = "1" ]; then
  echo "REBUILD_SETUP_OK candidate_base_commit=$CANDIDATE_COMMIT candidate_commit=$ACTUAL entries=$ENTRY_COUNT stage_index=$STAGE_INDEX stage_count=$STAGE_COUNT python=$PYTHON state=$OUT/state"
  exit 0
fi
cd "$ROOT/naroth"
nohup "$PYTHON" -B selfdev_queue100.py service \
  --state "$OUT/state" --config "$OUT/supervisor.json" \
  --review-key "$OUT/review.key" --local-runner \
  --discover --discover-limit 200 --discover-tests \
  --discover-test-module test_selfdev_import97 \
  --max-runs 400 --daily-limit 1000 --cooldown-seconds 0 --refusal-wait 0 \
  > "$OUT/service.log" 2>&1 &
echo $! > "$OUT/service.pid"

cat <<EOF
REBUILD_STARTED
candidate_repo=$OUT/repo
candidate_base_commit=$CANDIDATE_COMMIT
candidate_commit=$ACTUAL
python=$PYTHON
state=$OUT/state
entries=$ENTRY_COUNT
stage_index=$STAGE_INDEX
stage_count=$STAGE_COUNT
service_pid=$(cat "$OUT/service.pid")
service_log=$OUT/service.log
EOF
