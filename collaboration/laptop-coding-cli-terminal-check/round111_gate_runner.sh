#!/usr/bin/env bash
set -u
HERE=/workspace/chats/24405f955b5fb00969b70bc2/collaboration/laptop-coding-cli-terminal-check
LOG="$HERE/gate_r111.log"
META=/tmp/r111-gate-24405f95.meta
EXIT=/tmp/r111-gate-24405f95.exit
rm -f "$EXIT" "$EXIT.tmp"
echo "start=$(date +%s)" > "$META"
cd /tmp/naroth-cli-head-r111-24405f95/naroth-cli || exit 90
GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='*' \
PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py \
  --expect-commit d661805e2150fad74bde92005169dfcef857aa1a > "$LOG" 2>&1
rc=$?
echo "$rc" > "$EXIT.tmp"
echo "EXIT $rc" >> "$LOG"
echo "end=$(date +%s)" >> "$META"
mv "$EXIT.tmp" "$EXIT"
