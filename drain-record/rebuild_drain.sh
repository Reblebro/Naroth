#!/usr/bin/env bash
# Rebuild the 200-entry drain proof from a clean checkout of this branch.
# Usage: drain-record/rebuild_drain.sh <output-dir> [python]
# The output directory must not exist. This runs the real local service from a
# temporary candidate repo pinned to base e41b9a96 plus the strict signing policy
# commit 0e6c655; it does not push, merge, deploy or touch owner data.
set -euo pipefail

OUT="${1:?usage: drain-record/rebuild_drain.sh <output-dir> [python]}"
PYTHON="${2:-python3}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
REPO_SOURCE="${REPO_SOURCE:-$ROOT}"
BASE_COMMIT="e41b9a962728d8f4f545d0514a38ae68c9e14ddb"
POLICY_COMMIT="0e6c655df9dff8fd26f422521bb2812f69620d07"
if [ -e "$OUT" ]; then
  echo "output directory already exists: $OUT" >&2
  exit 2
fi
mkdir -p "$OUT"

git -c safe.directory='*' clone --quiet --no-hardlinks "$REPO_SOURCE" "$OUT/repo"
git -C "$OUT/repo" checkout --quiet "$BASE_COMMIT"
printf '%s\n' '{"format":"seth-signing-policy-v1","require_signed":true}' > "$OUT/repo/.naroth-signing-policy.json"
git -C "$OUT/repo" add -- .naroth-signing-policy.json
GIT_AUTHOR_NAME='Naroth Worker' GIT_AUTHOR_EMAIL='worker@invalid' \
GIT_COMMITTER_NAME='Naroth Worker' GIT_COMMITTER_EMAIL='worker@invalid' \
GIT_AUTHOR_DATE='Fri Dec 18 01:04:23 2026 +0000' \
GIT_COMMITTER_DATE='Fri Dec 18 01:04:23 2026 +0000' \
  git -C "$OUT/repo" commit --quiet -m 'Temporary strict signing policy for drain proof'
ACTUAL="$(git -C "$OUT/repo" rev-parse HEAD)"
if [ "$ACTUAL" != "$POLICY_COMMIT" ]; then
  echo "candidate policy commit mismatch: $ACTUAL != $POLICY_COMMIT" >&2
  exit 1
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
"$PYTHON" -B "$ROOT/naroth/selfdev_queue100.py" init --state "$OUT/state"

if [ "${DRAIN_SETUP_ONLY:-0}" = "1" ]; then
  echo "REBUILD_SETUP_OK candidate_commit=$POLICY_COMMIT state=$OUT/state"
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
candidate_commit=$POLICY_COMMIT
state=$OUT/state
service_pid=$(cat "$OUT/service.pid")
service_log=$OUT/service.log
Verify with: python3 -B "$ROOT/drain-record/verify_drain.py" --state "$OUT/state"
Note: this fresh run has a new Ed25519 key and therefore different evidence hashes;
verify_drain.py for a fresh rebuild checks its own committed record, not the fresh state.
EOF
