#!/usr/bin/env python3
"""Holdout for the three remaining exception-swallow fixes at 3db6e76b.

Written before the target checkout was run. Run from the audit workspace:

    python3 -B audit_holdouts/selfdev_round44_swallow_holdout.py --checkout <path>

Cases:
- Primary self-test report parse: invalid primary JSON must raise a coded
  CliError naming the report-parse step, JSONDecodeError and the original text.
  The self-test must not print NAROTH SELF-TEST PASSED when the step raises.
- Off-by-one candidate parse: a raising _parse_func must raise a coded CliError
  naming the candidate-parse step, exception type and original text.
- Work-branch path resolution: a raising Path.resolve must raise a coded
  CliError naming the path-resolution step, exception type and original text.
- Mutation record: the validator passes with the three new caught rows (1089
  rows claimed) and each row names its test.
- The three named tests actually run and pass on the target.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import laptop_cli_next_holdouts as base

PRIMARY_STEP = "selftest step report-parse failed"
OFF_BY_ONE_STEP = "off-by-one repair step candidate-parse failed"
WORK_BRANCH_STEP = "selfdev work-branch step path-resolution failed"
ROW_NAMES = (
    "exception-swallow-work-branch-resolve",
    "exception-swallow-off-by-one-candidate-parse",
    "exception-swallow-selftest-report-parse",
)
TEST_NAMES = (
    "test_selfdev_work_branch_reports_path_resolution_errors",
    "test_off_by_one_candidate_parse_reports_errors",
    "test_self_test_reports_primary_report_parse_errors",
)


def run_probe(checkout: Path, code: str, home: Path, extra_env=None, timeout: int = 90):
    env = os.environ.copy()
    env["PYTHONPATH"] = str((checkout / "naroth").resolve())
    env["HOME"] = str(home)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        [sys.executable, "-B", "-c", code],
        cwd=str(checkout / "naroth"),
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        check=False,
    )


def probe_json(checkout: Path, code: str, home: Path, extra_env=None):
    proc = run_probe(checkout, code, home, extra_env)
    base.need(
        proc.returncode == 0 and "Traceback" not in proc.stderr,
        f"probe failed: rc={proc.returncode} stderr={proc.stderr[-900:]!r} stdout={proc.stdout[-500:]!r}",
    )
    try:
        return json.loads(proc.stdout.strip().splitlines()[-1])
    except Exception as exc:
        raise base.CheckFailure(
            f"probe did not print JSON: {exc!r}; stdout={proc.stdout[-900:]!r}"
        ) from exc


SW1_PROBE = r'''
import contextlib, io, json, subprocess, sys
from unittest import mock
from naroth_cli import selftest, config
import naroth_cli.__main__ as cli_main

original_run = subprocess.run
calls = []

def fake_run(args, *pos, **kwargs):
    if args[0] != sys.executable or "naroth_cli" not in args:
        return original_run(args, *pos, **kwargs)
    calls.append(list(args))
    if "--task-file" in args:
        return subprocess.CompletedProcess(
            args, 0, "primary report probe is not JSON\n",
            "WARNING unittest WITHOUT a sandbox\n",
        )
    return subprocess.CompletedProcess(
        args, 0,
        json.dumps({"status": "passed", "planner": {"kind": "native-naroth-planner"}}),
        "WARNING unittest WITHOUT a sandbox\n",
    )

out = {"calls": 0}
try:
    with mock.patch.object(selftest.subprocess, "run", side_effect=fake_run):
        try:
            out["run_rc"] = selftest.run_self_test()
            out["run_raised"] = None
        except config.CliError as exc:
            out["run_raised"] = "CliError"
            out["message"] = str(exc)
            cause = exc.__cause__
            out["cause_type"] = type(cause).__name__ if cause is not None else None
            out["cause_text"] = str(cause) if cause is not None else None
        except Exception as exc:
            out["run_raised"] = type(exc).__name__
            out["message"] = str(exc)
except Exception as exc:
    out["probe_error"] = repr(exc)

stdout = io.StringIO()
stderr = io.StringIO()
with mock.patch.object(selftest.subprocess, "run", side_effect=fake_run), \
        contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
    out["cli_rc"] = cli_main.main(["self-test"])
out["cli_out"] = stdout.getvalue()
out["cli_err"] = stderr.getvalue()
out["calls"] = len(calls)
print(json.dumps(out))
'''

SW2_PROBE = r'''
import json
from unittest import mock
from naroth_cli import native_planner, config

out = {"raised": None}
try:
    with mock.patch.object(
        native_planner._off_by_one,
        "_parse_func",
        side_effect=RuntimeError("synthetic candidate parse probe"),
    ):
        result = native_planner._off_by_one._candidate(
            {"path": "calc.py"},
            "guard-boundary",
            "def f(values, i):\n    return values[i]\n",
            "i <= len(values)",
            "i < len(values)",
        )
    out["returned_type"] = type(result).__name__
    out["returned_parsed"] = (result or {}).get("parsed") if isinstance(result, dict) else None
except config.CliError as exc:
    out["raised"] = "CliError"
    out["message"] = str(exc)
    cause = exc.__cause__
    out["cause_type"] = type(cause).__name__ if cause is not None else None
    out["cause_text"] = str(cause) if cause is not None else None
except Exception as exc:
    out["raised"] = type(exc).__name__
    out["message"] = str(exc)
print(json.dumps(out))
'''

SW3_PROBE = r'''
import json, os, tempfile
from pathlib import Path
from unittest import mock
from naroth_cli import selfdev, config

out = {"raised": None}
with tempfile.TemporaryDirectory() as temp:
    repo = Path(temp)
    report = {
        "run_id": "run123",
        "work_branch": "naroth/run123",
        "work_copy": str(repo / ".git" / "naroth-runs" / "run123" / "work"),
    }
    try:
        with mock.patch.object(
            selfdev.Path, "resolve",
            side_effect=OSError("work path probe unavailable"),
        ):
            result = selfdev._work_branch_ok(repo, report)
        out["returned"] = result
    except config.CliError as exc:
        out["raised"] = "CliError"
        out["message"] = str(exc)
        cause = exc.__cause__
        out["cause_type"] = type(cause).__name__ if cause is not None else None
        out["cause_text"] = str(cause) if cause is not None else None
    except Exception as exc:
        out["raised"] = type(exc).__name__
        out["message"] = str(exc)
print(json.dumps(out))
'''


def case_primary_report_parse(checkout: Path, tmp: Path):
    home = tmp / "home"
    home.mkdir(exist_ok=True)
    data = probe_json(checkout, SW1_PROBE, home)
    base.need(data.get("probe_error") is None, f"probe error: {data.get('probe_error')}")
    base.need(
        data.get("run_raised") == "CliError",
        f"run_self_test did not raise CliError: {data!r}",
    )
    message = str(data.get("message") or "")
    base.need(PRIMARY_STEP in message, f"message lacks step {PRIMARY_STEP!r}: {message!r}")
    base.need("JSONDecodeError" in message, f"message lacks JSONDecodeError: {message!r}")
    base.need("Expecting value" in message, f"message lacks original JSON text: {message!r}")
    base.need(
        data.get("cause_type") == "JSONDecodeError",
        f"cause is not JSONDecodeError: {data.get('cause_type')!r}",
    )
    base.need(
        data.get("cli_rc") == 1,
        f"CLI self-test rc={data.get('cli_rc')}, expected 1",
    )
    cli_out = str(data.get("cli_out") or "")
    cli_err = str(data.get("cli_err") or "")
    base.need(
        "NAROTH SELF-TEST PASSED" not in cli_out and "NAROTH SELF-TEST PASSED" not in cli_err,
        f"self-test printed PASSED while report-parse raised: {cli_out[-500:]!r}",
    )
    base.need("naroth: error:" in cli_err, f"CLI error missing naroth: error:: {cli_err[-500:]!r}")
    base.need(PRIMARY_STEP in cli_err, f"CLI error lacks step: {cli_err[-500:]!r}")
    base.need("JSONDecodeError" in cli_err, f"CLI error lacks exception type: {cli_err[-500:]!r}")
    base.need("Expecting value" in cli_err, f"CLI error lacks original text: {cli_err[-500:]!r}")
    base.need("Traceback" not in cli_err + cli_out, "CLI error output contains Traceback")
    return "PASS", "primary report parse raises coded CliError and self-test cannot print PASSED"


def case_off_by_one_candidate_parse(checkout: Path, tmp: Path):
    home = tmp / "home"
    home.mkdir(exist_ok=True)
    data = probe_json(checkout, SW2_PROBE, home)
    base.need(
        data.get("raised") == "CliError",
        f"_candidate did not raise CliError: {data!r}",
    )
    message = str(data.get("message") or "")
    base.need(OFF_BY_ONE_STEP in message, f"message lacks step {OFF_BY_ONE_STEP!r}: {message!r}")
    base.need("RuntimeError" in message, f"message lacks RuntimeError: {message!r}")
    base.need(
        "synthetic candidate parse probe" in message,
        f"message lacks original text: {message!r}",
    )
    base.need(data.get("cause_type") == "RuntimeError", f"cause is not RuntimeError: {data!r}")
    return "PASS", "off-by-one candidate parse raises coded CliError with step, type and text"


def case_work_branch_path_resolution(checkout: Path, tmp: Path):
    home = tmp / "home"
    home.mkdir(exist_ok=True)
    data = probe_json(checkout, SW3_PROBE, home)
    base.need(
        data.get("raised") == "CliError",
        f"_work_branch_ok did not raise CliError: {data!r}",
    )
    message = str(data.get("message") or "")
    base.need(WORK_BRANCH_STEP in message, f"message lacks step {WORK_BRANCH_STEP!r}: {message!r}")
    base.need("OSError" in message, f"message lacks OSError: {message!r}")
    base.need(
        "work path probe unavailable" in message,
        f"message lacks original text: {message!r}",
    )
    base.need(data.get("cause_type") == "OSError", f"cause is not OSError: {data!r}")
    return "PASS", "work-branch resolve raises coded CliError with step, type and text"


def case_record_validator_and_rows(checkout: Path, tmp: Path):
    proc = subprocess.run(
        [sys.executable, "-B", "collaboration/validate_mutations.py"],
        cwd=str(checkout),
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=120,
        check=False,
    )
    base.need(
        proc.returncode == 0,
        f"validator rc={proc.returncode}; stderr={proc.stderr[-800:]!r}",
    )
    base.need("mutation record OK" in proc.stdout, f"validator stdout: {proc.stdout[-800:]!r}")
    match = re.search(r"mutation record OK: (\d+) rows", proc.stdout)
    base.need(match is not None, f"validator did not print row count: {proc.stdout[-500:]!r}")
    rows = int(match.group(1))
    base.need(rows == 1089, f"validator rows={rows}, expected 1089")
    base.need(
        "caught=1020, errored=69, survived=0, skipped=0" in proc.stdout,
        f"validator outcome counts differ: {proc.stdout[-500:]!r}",
    )
    record = (checkout / "collaboration" / "selfdev-mutations.md").read_text(encoding="utf-8")
    for name in ROW_NAMES:
        lines = [line for line in record.splitlines() if line.startswith("| " + name + " |")]
        base.need(len(lines) == 1, f"mutation row {name!r} count={len(lines)}, expected 1")
        base.need("| Caught | caught |" in lines[0], f"row {name!r} is not caught: {lines[0][:200]!r}")
        base.need(
            any(test in lines[0] for test in TEST_NAMES),
            f"row {name!r} lacks its named test: {lines[0][-240:]!r}",
        )
    return "PASS", "validator passes 1089 rows and all three coded-error rows are caught"


def case_named_tests_run(checkout: Path, tmp: Path):
    targets = [
        "tests.test_naroth_cli.NarothCliTests." + name for name in TEST_NAMES
    ]
    proc = subprocess.run(
        [sys.executable, "-B", "-m", "unittest", "-v", *targets],
        cwd=str(checkout / "naroth"),
        env={
            **os.environ,
            "HOME": str(tmp / "home"),
            "PYTHONDONTWRITEBYTECODE": "1",
        },
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=180,
        check=False,
    )
    combined = proc.stdout + proc.stderr
    base.need(
        proc.returncode == 0,
        f"named tests rc={proc.returncode}; output={combined[-1400:]!r}",
    )
    base.need("Ran 3 tests" in combined, f"did not run 3 tests: {combined[-1000:]!r}")
    base.need(re.search(r"(?m)^OK\s*$", combined) is not None, f"tests not OK: {combined[-1000:]!r}")
    for name in TEST_NAMES:
        base.need(name in combined, f"named test output lacks {name}: {combined[-1200:]!r}")
    return "PASS", "all three named tests exist and pass on the target"


CASES = [
    ("SW1_primary_report_parse_error", case_primary_report_parse),
    ("SW2_off_by_one_candidate_parse_error", case_off_by_one_candidate_parse),
    ("SW3_work_branch_path_resolution_error", case_work_branch_path_resolution),
    ("SW4_record_validator_and_rows", case_record_validator_and_rows),
    ("SW5_named_tests_run", case_named_tests_run),
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", required=True)
    args = parser.parse_args()
    checkout = Path(args.checkout).resolve()
    os.environ.setdefault("GIT_CONFIG_COUNT", "1")
    os.environ.setdefault("GIT_CONFIG_KEY_0", "safe.directory")
    os.environ.setdefault("GIT_CONFIG_VALUE_0", "*")
    results = []
    with tempfile.TemporaryDirectory(prefix="selfdev-r44-holdout-") as temp:
        root = Path(temp)
        for index, (cid, func) in enumerate(CASES, 1):
            case_tmp = root / f"case-{index:02d}"
            case_tmp.mkdir()
            (case_tmp / "home").mkdir()
            try:
                status, detail = func(checkout, case_tmp)
            except base.CheckFailure as exc:
                status, detail = "FAIL", str(exc)
            except Exception as exc:
                status, detail = "FAIL", f"unexpected holdout error: {exc!r}"
            results.append((cid, status == "PASS", detail))
    failed = [item for item in results if not item[1]]
    for cid, ok, detail in results:
        print(("PASS " if ok else "FAIL ") + cid + (f": {detail}" if not ok else ""))
    print(f"SUMMARY: cases={len(results)} pass={len(results) - len(failed)} fail={len(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
