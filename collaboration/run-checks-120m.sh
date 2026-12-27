#!/usr/bin/env bash
set -u
ROOT="/workspace/chats/147123c55f72b1ba486b61d2"
cd "$ROOT/naroth"
python3 -B -m unittest -q tests.test_naroth_cli > "$ROOT/collaboration/full-suite-120m.log" 2>&1
python3 "$ROOT/collaboration/tools/gate_run.py" > "$ROOT/collaboration/gate-120m.log" 2>&1
