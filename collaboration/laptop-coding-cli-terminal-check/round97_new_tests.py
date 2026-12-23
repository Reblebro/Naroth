#!/usr/bin/env python3
"""Run the six Round 97 tests on both the parent 5a0784cd and head 2ceb8aef.

The old head has no round97 test file. The driver loads the new test mixin from
the new checkout and mixes it into the old NarothCliTests class, without
touching either git worktree. Writes round97_new_tests.json.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
NEW_HEAD = "2ceb8aefaccc010dc16660b45298a90bf93007c4"
OLD_HEAD = "5a0784cd844321ac2d0064843155ae84214dd4dc"
NEW_TARGET = Path("/tmp/naroth-cli-head-r97-24405f95")
OLD_TARGET = Path("/tmp/naroth-cli-head-r96-24405f95")
TEST_FILE = NEW_TARGET / "naroth" / "tests" / "cli_phase2_round97_tests.py"

METHODS = [
    "test_round97_nested_tree_below_outer_tests_keeps_live_key_after_outer_scan",
    "test_round97_symbol_graph_retargeted_symlink_drops_old_external_key",
    "test_round97_call_count_gate_runs_every_caller_and_names_all",
    "test_round97_call_count_gate_names_not_reached_after_hard_error",
    "test_round97_call_count_gate_runs_after_pass_and_keeps_open_without_pass",
    "test_round97_symbol_graph_docstring_names_prune_rules_and_limit",
]

NEW_CODE = (
    "import sys, unittest\n"
    "name = sys.argv[1]\n"
    "suite = unittest.TestLoader().loadTestsFromName(name)\n"
    "res = unittest.TextTestRunner(stream=sys.stderr, verbosity=2).run(suite)\n"
    "print('RESULT', res.testsRun, len(res.failures), len(res.errors), res.wasSuccessful())\n"
    "sys.exit(0 if res.wasSuccessful() else 1)\n"
)

OLD_CODE = (
    "import importlib.util, sys, unittest\n"
    "from tests.test_naroth_cli import NarothCliTests\n"
    "spec = importlib.util.spec_from_file_location('r97_tests_file', sys.argv[1])\n"
    "mod = importlib.util.module_from_spec(spec)\n"
    "spec.loader.exec_module(mod)\n"
    "class OldHeadR97(mod.R97Mixin, NarothCliTests):\n"
    "    pass\n"
    "name = sys.argv[2]\n"
    "suite = unittest.TestLoader().loadTestsFromName('__main__.OldHeadR97.' + name)\n"
    "res = unittest.TextTestRunner(stream=sys.stderr, verbosity=2).run(suite)\n"
    "print('RESULT', res.testsRun, len(res.failures), len(res.errors), res.wasSuccessful())\n"
    "sys.exit(0 if res.wasSuccessful() else 1)\n"
)


def git(args: list[str], target: Path) -> str:
    proc = subprocess.run(
        ["git", "-c", f"safe.directory={target}", "-C", str(target), *args],
        capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip())
    return proc.stdout.strip()


def run_case(target: Path, method: str, old: bool, home: Path) -> dict:
    env = {
        **os.environ,
        "PYTHONDONTWRITEBYTECODE": "1",
        "HOME": str(home),
        "PYTHONPATH": str(target / "naroth"),
    }
    cwd = target / "naroth"
    if old:
        cmd = [sys.executable, "-B", "-c", OLD_CODE, str(TEST_FILE), method]
    else:
        cmd = [sys.executable, "-B", "-c", NEW_CODE,
               f"tests.test_naroth_cli.NarothCliTests.{method}"]
    started = time.perf_counter()
    proc = subprocess.run(
        cmd, cwd=str(cwd), env=env, capture_output=True, text=True,
        timeout=600, check=False,
    )
    elapsed = time.perf_counter() - started
    combined = (proc.stdout or "") + (proc.stderr or "")
    result_line = next(
        (line for line in reversed(combined.splitlines()) if line.startswith("RESULT ")),
        "",
    )
    ran = failures = errors = None
    if result_line:
        bits = result_line.split()
        if len(bits) >= 5:
            ran, failures, errors = int(bits[1]), int(bits[2]), int(bits[3])
    return {
        "method": method,
        "target": str(target),
        "exit_code": proc.returncode,
        "passed": proc.returncode == 0,
        "seconds": round(elapsed, 2),
        "ran": ran,
        "failures": failures,
        "errors": errors,
        "result_line": result_line,
        "tail": "\n".join(combined.splitlines()[-30:]),
    }


def main() -> int:
    new_head = git(["rev-parse", "HEAD"], NEW_TARGET)
    old_head = git(["rev-parse", "HEAD"], OLD_TARGET)
    new_status = git(["status", "--porcelain"], NEW_TARGET)
    old_status = git(["status", "--porcelain"], OLD_TARGET)
    out: dict = {
        "new_head": new_head,
        "expected_new_head": NEW_HEAD,
        "old_head": old_head,
        "expected_old_head": OLD_HEAD,
        "new_worktree_clean": new_status == "",
        "old_worktree_clean": old_status == "",
        "test_file": str(TEST_FILE),
        "methods": {},
    }
    with tempfile.TemporaryDirectory(prefix="naroth-r97-newtests-") as temp_name:
        root = Path(temp_name)
        for method in METHODS:
            home_new = root / ("new-" + method)
            home_old = root / ("old-" + method)
            home_new.mkdir()
            home_old.mkdir()
            new_res = run_case(NEW_TARGET, method, False, home_new)
            old_res = run_case(OLD_TARGET, method, True, home_old)
            out["methods"][method] = {"new": new_res, "old": old_res}
            print(
                f"{method}: new={'PASS' if new_res['passed'] else 'FAIL'}"
                f" ({new_res['seconds']}s) old={'PASS' if old_res['passed'] else 'FAIL'}"
                f" ({old_res['seconds']}s) old_result={old_res['result_line']}",
                flush=True,
            )
    new_passed = sum(1 for m in out["methods"].values() if m["new"]["passed"])
    old_failed = sum(1 for m in out["methods"].values() if not m["old"]["passed"])
    old_errors = sum(
        1 for m in out["methods"].values()
        if m["old"]["errors"] and not m["old"]["passed"]
    )
    old_failures_only = sum(
        1 for m in out["methods"].values()
        if m["old"]["failures"] and not m["old"]["errors"] and not m["old"]["passed"]
    )
    out["summary"] = {
        "total": len(METHODS),
        "new_passed": new_passed,
        "old_failed": old_failed,
        "old_passed": len(METHODS) - old_failed,
        "old_errors": old_errors,
        "old_failures_only": old_failures_only,
    }
    out["all_new_pass"] = new_passed == len(METHODS)
    out["all_old_fail"] = old_failed == len(METHODS)
    out["old_worktree_clean_after"] = git(["status", "--porcelain"], OLD_TARGET) == ""
    out["new_worktree_clean_after"] = git(["status", "--porcelain"], NEW_TARGET) == ""
    (HERE / "round97_new_tests.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8",
    )
    print("SUMMARY", out["summary"], "ALL_NEW_PASS", out["all_new_pass"],
          "ALL_OLD_FAIL", out["all_old_fail"], flush=True)
    return 0 if (
        out["all_new_pass"] and out["all_old_fail"]
        and out["old_worktree_clean_after"] and out["new_worktree_clean_after"]
    ) else 1


if __name__ == "__main__":
    raise SystemExit(main())
