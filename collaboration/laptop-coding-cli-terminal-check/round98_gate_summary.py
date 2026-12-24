#!/usr/bin/env python3
"""Build gate_r98.json from gate_r98.log after the exact-head gate finishes.

Does not change product code.
"""
from __future__ import annotations

import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
LOG = HERE / "gate_r98.log"
EXPECTED_HEAD = "1c64efd22d09567d406cbcfe2d991a13e36972be"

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
        ("PASS full-cli-tests", "FAIL full-cli-tests", "TIMEOUT full-cli-tests"))),
        "")
    full_detail = checks.get("full-cli-tests", {}).get("detail", "")
    suite_match = SUITE_RE.search(full_detail)
    suite_count = int(suite_match.group(1)) if suite_match else None
    suite_seconds = float(suite_match.group(2)) if suite_match else None
    suite_limit = int(suite_match.group(3)) if suite_match else None
    overall_raw = next((line for line in reversed(lines)
                        if line.startswith("OVERALL: ")), "")
    overall_value = overall_raw.replace("OVERALL: ", "", 1)
    exit_code = next((int(line.split(":", 1)[1].strip()) for line in reversed(lines)
                      if line.startswith("exit code:")), None)
    failed = [name for name, item in checks.items() if item["result"] != "PASS"]
    if overall_value == "PASS":
        detail = (f"{len(checks)}/{len(checks)} checks PASS; full-cli-tests "
                  f"{suite_count} tests in {suite_seconds}s (limit {suite_limit}s).")
    else:
        detail = f"{len(checks)} checks; failed={failed}; overall={overall_value}."
    start = end = None
    for line in lines:
        if line.startswith("START ") and line[6:].isdigit():
            start = int(line[6:])
        if line.startswith("END ") and line[4:].isdigit():
            end = int(line[4:])
    meta_time = Path("/tmp/r98-gate-24405f95.meta")
    meta_exit = Path("/tmp/r98-gate-24405f95.exit")
    if (start is None or end is None) and meta_time.exists():
        stamps = []
        for line in meta_time.read_text().splitlines():
            line = line.strip()
            if line.isdigit():
                stamps.append(int(line))
            elif line.startswith(("start=", "end=")) and line.split("=", 1)[1].isdigit():
                stamps.append(int(line.split("=", 1)[1]))
        if len(stamps) >= 2:
            start, end = stamps[0], stamps[-1]
    elapsed = max(0, end - start) if start is not None and end is not None else 0
    log_exit = None
    for line in lines:
        if line.startswith("EXIT ") and line[5:].isdigit():
            log_exit = int(line[5:])
    if log_exit is None and meta_exit.exists():
        try:
            log_exit = int(meta_exit.read_text().strip())
        except ValueError:
            log_exit = None
    payload = {
        "checked_head": EXPECTED_HEAD,
        "command": ("cd /tmp/naroth-cli-head-r98-24405f95/naroth-cli && "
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
        "gate_checks": checks,
        "gate_failed_checks": failed,
        "overall": overall_value,
        "exit_code": exit_code,
        "wrapper_exit": log_exit,
        "start_epoch": start,
        "end_epoch": end,
        "elapsed_seconds": elapsed,
        "detail": detail,
        "log_file": "gate_r98.log",
    }
    (HERE / "gate_r98.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("checks", len(checks), "failed", failed, "overall", overall_value,
          "exit", exit_code, "elapsed", elapsed)
    print("full line:", full_line)
    for name, item in checks.items():
        if name == "while-loop-probe-4" or not name.startswith(("real-function-families", "full-cli")):
            print(f"{item['result']} {name}: {item['detail'][:200]}")
    return 0 if overall_value == "PASS" and exit_code == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
