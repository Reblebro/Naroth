#!/usr/bin/env python3
"""Holdout for the silent-pass batch at 6bd34ba4.

Written before the target checkout was run. Run from the audit workspace:

    python3 -B audit_holdouts/selfdev_silent_pass_holdout.py --checkout <path>

Each case tries to make a silent pass path pass again:
- SP1 None-as-pass: missing or None baseline must not be fixed_verified.
- SP2 None-as-pass: non-object native report (null/list/string) must fail
  the self-test instead of skipping native checks and printing PASSED.
- SP3 empty loop: an empty or rowless mutation record must fail validation.
- SP4 log-then-pass: an unparsed corpus row recorded in a row must make the
  corpus main return 1 with stderr INVALID counts.
- SP5 empty-vs-empty: an empty CASES list (0 clean == 0) must return 1.
- SP6 missing file: a missing test log after a zero-exit command must be a
  runner_error, never passed.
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


def probe_json(checkout: Path, code: str, home: Path, extra_env=None):
    env = os.environ.copy()
    env["PYTHONPATH"] = str((checkout / "naroth").resolve())
    env["HOME"] = str(home)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    if extra_env:
        env.update(extra_env)
    proc = subprocess.run(
        [sys.executable, "-B", "-c", code],
        cwd=str(checkout / "naroth"),
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=120,
        check=False,
    )
    base.need(
        proc.returncode == 0 and "Traceback" not in proc.stderr,
        f"probe failed: rc={proc.returncode} stderr={proc.stderr[-900:]!r}",
    )
    try:
        return json.loads(proc.stdout.strip().splitlines()[-1])
    except Exception as exc:
        raise base.CheckFailure(
            f"probe did not print JSON: {exc!r}; stdout={proc.stdout[-900:]!r}"
        ) from exc


SP1_PROBE = r'''
import json
from naroth_cli import selfdev

def report(tests):
    return {
        "status": "passed",
        "changed_files": ["calc.py"],
        "error": None,
        "tests": tests,
    }

out = {
    "none_baseline": selfdev._classify(
        report({"baseline": {"status": None}, "after": {"status": "passed"}}),
        original_unchanged=True, work_branch_ok=True,
    ),
    "missing_baseline": selfdev._classify(
        report({"after": {"status": "passed"}}),
        original_unchanged=True, work_branch_ok=True,
    ),
    "failed_baseline_control": selfdev._classify(
        report({"baseline": {"status": "failed"}, "after": {"status": "passed"}}),
        original_unchanged=True, work_branch_ok=True,
    ),
    "passed_baseline_control": selfdev._classify(
        report({"baseline": {"status": "passed"}, "after": {"status": "passed"}}),
        original_unchanged=True, work_branch_ok=True,
    ),
}
print(json.dumps(out))
'''

SP2_PROBE = r'''
import contextlib, io, json, subprocess, sys
from unittest import mock
from naroth_cli import selftest

original_run = subprocess.run

def make_fake(payload):
    def fake_run(args, *pos, **kwargs):
        if args[0] != sys.executable or "naroth_cli" not in args:
            return original_run(args, *pos, **kwargs)
        if "--task-file" in args:
            return subprocess.CompletedProcess(
                args, 0,
                json.dumps({"status": "passed", "planner": {"kind": "native-naroth-planner"}}),
                "WARNING unittest WITHOUT a sandbox\n",
            )
        return subprocess.CompletedProcess(
            args, 0, payload, "WARNING unittest WITHOUT a sandbox\n",
        )
    return fake_run

out = {}
for label, payload in (("null", "null\n"), ("list", "[]\n"), ("string", "\"probe\"\n")):
    stdout = io.StringIO()
    stderr = io.StringIO()
    try:
        with mock.patch.object(selftest.subprocess, "run", side_effect=make_fake(payload)), \
                contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            rc = selftest.run_self_test()
        out[label] = {"rc": rc, "out": stdout.getvalue(), "err": stderr.getvalue()}
    except Exception as exc:
        out[label] = {"error": type(exc).__name__ + ": " + str(exc)}
print(json.dumps(out))
'''

SP4_PROBE = r'''
import contextlib, importlib.util, io, json, os, sys
from unittest import mock

path = os.environ["CORPUS_PATH"]
spec = importlib.util.spec_from_file_location("selfdev_corpus_probe", path)
corpus = importlib.util.module_from_spec(spec)
spec.loader.exec_module(corpus)

def run_main(cases, *, return_value=None, side_effect=None):
    stdout = io.StringIO()
    stderr = io.StringIO()
    if return_value is not None:
        patcher = mock.patch.object(corpus, "run_case", return_value=return_value)
    else:
        patcher = mock.patch.object(corpus, "run_case", side_effect=side_effect)
    with mock.patch.object(sys, "argv", ["selfdev_corpus.py"]), \
            mock.patch.object(corpus, "CASES", cases), patcher, \
            contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        rc = corpus.main()
    return {"rc": rc, "out": stdout.getvalue(), "err": stderr.getvalue()}

bad_row = {
    "direct": "unparsed",
    "selfdev": "not_discovered",
    "selfdev_attempted": 0,
    "selfdev_fixed_verified": 0,
    "selfdev_honest_abstain": 0,
    "selfdev_wrong_edits": 0,
    "direct_original_clean": True,
    "selfdev_original_clean": True,
}
out = {
    "unparsed": run_main([{"name": "bad"}], return_value=bad_row),
    "empty_cases": run_main([], side_effect=AssertionError("no case expected")),
}
print(json.dumps(out))
'''

SP6_PROBE = r'''
import json, os, tempfile
from pathlib import Path
from unittest import mock
from naroth_cli import runner

out = {}
with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    work = root / "work"
    work.mkdir()
    run_dir = root / "run"
    run_dir.mkdir()
    selection = {
        "name": "direct-unsandboxed",
        "sandbox": "none",
        "docker": None,
    }
    with mock.patch.object(runner, "_run_process", return_value=(0, False, None)):
        result = runner.run_test_command(
            argv=["python3", "check.py"],
            work=work,
            run_dir=run_dir,
            selection=selection,
            timeout=10,
            phase="after",
            run_id="0" * 32,
        )
    out["status"] = result.get("status")
    out["reason"] = result.get("reason") or ""
    out["output"] = result.get("output") or ""
    out["log_exists"] = (run_dir / "after-tests.txt").exists()
print(json.dumps(out))
'''


def case_missing_baseline(checkout: Path, tmp: Path):
    data = probe_json(checkout, SP1_PROBE, tmp / "home")
    base.need(
        data.get("none_baseline") == "blocked",
        f"None baseline classified as {data.get('none_baseline')!r}, expected blocked",
    )
    base.need(
        data.get("missing_baseline") == "blocked",
        f"missing baseline classified as {data.get('missing_baseline')!r}, expected blocked",
    )
    base.need(
        data.get("failed_baseline_control") == "fixed_verified",
        f"failed baseline control changed: {data.get('failed_baseline_control')!r}",
    )
    base.need(
        data.get("passed_baseline_control") == "not_reproduced",
        f"passed baseline control changed: {data.get('passed_baseline_control')!r}",
    )
    return "PASS", "missing or None baseline is blocked; failed-baseline control still fixed_verified"


def case_non_object_native_report(checkout: Path, tmp: Path):
    data = probe_json(checkout, SP2_PROBE, tmp / "home")
    for label, type_name in (("null", "NoneType"), ("list", "list"), ("string", "str")):
        item = data.get(label) or {}
        base.need("error" not in item, f"{label} probe error: {item!r}")
        base.need(
            item.get("rc") == 1,
            f"{label} native report made self-test rc={item.get('rc')}, expected 1",
        )
        out = str(item.get("out") or "")
        base.need("NAROTH SELF-TEST FAILED" in out, f"{label} did not print FAILED: {out[-600:]!r}")
        base.need("NAROTH SELF-TEST PASSED" not in out, f"{label} still printed PASSED: {out[-600:]!r}")
        base.need(
            "native planner report is a JSON object" in out,
            f"{label} lacks explicit JSON-object check: {out[-600:]!r}",
        )
        base.need(type_name in out, f"{label} check lacks type {type_name!r}: {out[-600:]!r}")
    return "PASS", "null/list/string native reports fail the self-test with their type"


def case_empty_mutation_record(checkout: Path, tmp: Path):
    empty = tmp / "empty-mutations.md"
    empty.write_text("# empty record\n", encoding="utf-8")
    header_out = tmp / "header-mutations.md"
    header_out.write_text(
        "# header\n\n| Name | File | Old text | New text | Targeted test | Result | Outcome | Target function |\n"
        "| --- | --- | --- | --- | --- | --- | --- | --- |\n",
        encoding="utf-8",
    )
    tests = checkout / "naroth" / "tests" / "test_naroth_cli.py"
    for label, path in (("empty", empty), ("rowless", header_out)):
        proc = subprocess.run(
            [
                sys.executable, "-B", "collaboration/validate_mutations.py",
                "--mutations", str(path), "--tests", str(tests),
            ],
            cwd=str(checkout),
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=120,
            check=False,
        )
        combined = proc.stdout + proc.stderr
        base.need(
            proc.returncode == 1,
            f"{label} record validator rc={proc.returncode}, expected 1; out={combined[-700:]!r}",
        )
        base.need(
            "mutation record has no rows" in proc.stderr,
            f"{label} record lacks no-rows error: {proc.stderr[-700:]!r}",
        )
        base.need(
            "mutation record INVALID" in proc.stderr,
            f"{label} record lacks INVALID line: {proc.stderr[-700:]!r}",
        )
        base.need(
            "mutation record OK" not in proc.stdout,
            f"{label} record still printed OK: {proc.stdout[-700:]!r}",
        )
    return "PASS", "empty and rowless mutation records fail validation with INVALID stderr"


def case_corpus_unparsed_row(checkout: Path, tmp: Path):
    data = probe_json(
        checkout, SP4_PROBE, tmp / "home",
        extra_env={"CORPUS_PATH": str(checkout / "collaboration" / "selfdev_corpus.py")},
    )
    item = data.get("unparsed") or {}
    base.need(item.get("rc") == 1, f"unparsed row main rc={item.get('rc')}, expected 1; {item!r}")
    err = str(item.get("err") or "")
    out = str(item.get("out") or "")
    base.need("selfdev corpus INVALID" in err, f"unparsed row lacks INVALID stderr: {err[-600:]!r}")
    base.need("cases=1" in err, f"unparsed row lacks cases=1: {err[-600:]!r}")
    base.need("direct_other=1" in err, f"unparsed row lacks direct_other=1: {err[-600:]!r}")
    base.need("selfdev_not_discovered=1" in err, f"unparsed row lacks not_discovered=1: {err[-600:]!r}")
    base.need("unparsed" in out, f"summary row does not show unparsed result: {out[-600:]!r}")
    return "PASS", "unparsed corpus row prints INVALID counts on stderr and exits 1"


def case_corpus_empty_cases(checkout: Path, tmp: Path):
    data = probe_json(
        checkout, SP4_PROBE, tmp / "home",
        extra_env={"CORPUS_PATH": str(checkout / "collaboration" / "selfdev_corpus.py")},
    )
    item = data.get("empty_cases") or {}
    base.need(item.get("rc") == 1, f"empty CASES main rc={item.get('rc')}, expected 1; {item!r}")
    err = str(item.get("err") or "")
    base.need("selfdev corpus INVALID" in err, f"empty CASES lacks INVALID stderr: {err[-600:]!r}")
    base.need("cases=0" in err, f"empty CASES lacks cases=0: {err[-600:]!r}")
    base.need(
        "original_checkouts_clean=0" in err,
        f"empty CASES lacks clean=0: {err[-600:]!r}",
    )
    return "PASS", "empty CASES list exits 1 with INVALID cases=0"


def case_missing_test_log(checkout: Path, tmp: Path):
    data = probe_json(checkout, SP6_PROBE, tmp / "home")
    status = data.get("status")
    base.need(status != "passed", f"missing test log was classified {status!r}")
    base.need(
        status == "runner_error",
        f"missing test log status={status!r}, expected runner_error; {data!r}",
    )
    text = str(data.get("reason") or "") + " " + str(data.get("output") or "")
    base.need("test log could not be read" in text, f"missing log error text absent: {text!r}")
    base.need("FileNotFoundError" in text, f"missing log lacks FileNotFoundError: {text!r}")
    base.need(data.get("log_exists") is False, "setup unexpectedly created a test log")
    return "PASS", "missing log with rc 0 is runner_error naming FileNotFoundError"


CASES = [
    ("SP1_missing_baseline_not_fixed_verified", case_missing_baseline),
    ("SP2_non_object_native_report_fails_selftest", case_non_object_native_report),
    ("SP3_empty_mutation_record_rejected", case_empty_mutation_record),
    ("SP4_corpus_unparsed_row_fails_main", case_corpus_unparsed_row),
    ("SP5_corpus_empty_cases_fails_main", case_corpus_empty_cases),
    ("SP6_missing_test_log_is_runner_error", case_missing_test_log),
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
    with tempfile.TemporaryDirectory(prefix="selfdev-sp-holdout-") as temp:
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
