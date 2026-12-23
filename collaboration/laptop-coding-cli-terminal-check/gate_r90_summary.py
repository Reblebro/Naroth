#!/usr/bin/env python3
"""Build gate_r90.json and copy the gate log into this folder.

Reads /tmp/r90-gate-24405f95.log after the Round 90 regression gate finishes.
Does not change product code.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
LOG = Path("/tmp/r90-gate-24405f95.log")
EXPECTED_HEAD = "5bdd28a4adc3b55b184a178eaaabf8bb926a642c"

LINE_RE = re.compile(r"^(PASS|FAIL|TIMEOUT) ([^:]+)(?:: (.*))?$")
SUITE_RE = re.compile(r"(\d+) tests in ([0-9.]+)s; limit (\d+)s")


def main() -> int:
    text = LOG.read_text(encoding="utf-8", errors="replace")
    lines = [line.rstrip("\n") for line in text.splitlines() if line.strip()]
    check_lines = [line for line in lines if LINE_RE.match(line)]
    checks: dict[str, dict] = {}
    for line in check_lines:
        match = LINE_RE.match(line)
        status, name, detail = match.group(1), match.group(2), match.group(3) or ""
        checks[name] = {"result": status, "detail": detail}
    full_line = next((line for line in check_lines if line.startswith(
        ("PASS full-cli-tests", "FAIL full-cli-tests", "TIMEOUT full-cli-tests"))), "")
    full_detail = checks.get("full-cli-tests", {}).get("detail", "")
    suite_match = SUITE_RE.search(full_detail)
    suite_count = int(suite_match.group(1)) if suite_match else None
    suite_seconds = float(suite_match.group(2)) if suite_match else None
    suite_limit = int(suite_match.group(3)) if suite_match else None
    overall_raw = next((line for line in reversed(lines) if line.startswith("OVERALL: ")), "")
    overall_value = overall_raw.replace("OVERALL: ", "", 1)
    exit_code = next((int(line.split(":", 1)[1].strip()) for line in reversed(lines)
                      if line.startswith("exit code:")), None)
    failed = [name for name, item in checks.items() if item["result"] != "PASS"]
    if overall_value == "PASS":
        detail = (f"{len(checks)}/{len(checks)} checks PASS; full-cli-tests {suite_count} "
                  f"tests in {suite_seconds}s (limit {suite_limit}s).")
    else:
        detail = f"{len(checks)} checks; failed={failed}; overall={overall_value}."
    elapsed = 0
    try:
        birth_text = subprocess.run(
            ["stat", "-c", "%W", str(LOG)], capture_output=True, text=True, check=True
        ).stdout.strip()
        birth = int(birth_text)
        if birth > 0:
            elapsed = int(round(max(0.0, LOG.stat().st_mtime - birth)))
    except (OSError, ValueError, subprocess.SubprocessError):
        elapsed = 0
    env_elapsed = os.environ.get("GATE_ELAPSED_SECONDS")
    if env_elapsed and env_elapsed.isdigit():
        elapsed = int(env_elapsed)
    payload = {
        "checked_head": EXPECTED_HEAD,
        "command": ("cd /tmp/naroth-cli-head-r90-24405f95/naroth-cli && "
                    "PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py "
                    "--expect-commit " + EXPECTED_HEAD),
        "suite_command": "python3 -B -m unittest -q tests.test_naroth_cli (inside gate, timeout 1800s)",
        "suite_status": checks.get("full-cli-tests", {}).get("result"),
        "suite_line": full_line,
        "full_cli_line": full_line,
        "suite_detail": full_detail,
        "suite_count": suite_count,
        "suite_seconds": suite_seconds,
        "suite_limit": suite_limit,
        "claimed_seconds": 589.860,
        "gate_checks": checks,
        "gate_failed_checks": failed,
        "overall": overall_value,
        "exit_code": exit_code,
        "detail": detail,
        "elapsed_seconds": elapsed,
        "log_file": "gate_r90.log",
    }
    shutil.copyfile(LOG, HERE / "gate_r90.log")
    (HERE / "gate_r90.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("checks", len(checks), "failed", failed, "overall", overall_value, "exit", exit_code)
    print("full line:", full_line)
    return 0 if overall_value == "PASS" and exit_code == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
