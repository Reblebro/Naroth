#!/usr/bin/env bash
set -u
HERE=/workspace/chats/24405f955b5fb00969b70bc2/collaboration/laptop-coding-cli-terminal-check
cd "$HERE" || exit 90
STATUS="$HERE/round111_harness_status.txt"
: > "$STATUS"
run() {
  name="$1"; shift
  echo "START $(date +%s) $name" >> "$STATUS"
  PYTHONDONTWRITEBYTECODE=1 python3 -B "$@" > "$HERE/${name}.log" 2>&1
  rc=$?
  echo "END $(date +%s) $name rc=$rc" >> "$STATUS"
}
run round111_hygiene round111_hygiene.py
run round111_holdouts round111_holdouts.py
run round111_borders round111_borders.py
run round111_perf_lookups round111_perf_lookups.py
run round111_defect_probes round111_defect_probes.py
run round111_edge_probes round111_edge_probes.py
run round111_worker7_old round111_worker7_17.py old
run round111_worker7_head round111_worker7_17.py head
run round111_new_tests round111_new_tests.py
run round111_border_probes round111_border_probes.py
run round111_rechecks_r101 round111_rechecks_r101.py
echo "ALL_DONE $(date +%s)" >> "$STATUS"
