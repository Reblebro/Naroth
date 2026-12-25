#!/usr/bin/env python3
"""Round 116 audit: rerun the 7 new round 116 tests and the test-count guard tests."""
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
TARGET = Path("/tmp/naroth-cli-audit-r116-24405f95")
EXPECTED_HEAD = "2ba70fac035024998999d413c42c27e06d8024ac"
METHODS = [
    "test_round116_attack1_oracle_frame_read_fails_in_isolated_worker",
    "test_round116_attack2_precomputed_seed_table_fails_on_fresh_entropy",
    "test_round116_attack4_reused_receipt_with_new_run_id_fails_run_record",
    "test_round116_attack5_forged_import_stdout_and_exit_fails_worker_protocol",
    "test_round116_worker_rejects_early_exit_before_last_expected_call",
    "test_round116_verifier_self_hash_detects_idle_one_byte_edit",
    "test_round116_fresh_clip_inputs_use_os_entropy_and_differ_each_time",
]
COUNT_METHODS = [
    "test_doc_test_count_line_matches_unittest_loader",
    "test_doc_test_count_checker_rejects_loader_drift",
    "test_doc_test_count_checker_rejects_wrong_loader_pointer",
    "test_doc_test_count_checker_accepts_pointer_spacing_variants",
]

CODE = (
    "import sys, unittest\n"
    "import tests.test_naroth_cli as m\n"
    "suite = unittest.TestLoader().loadTestsFromName("
    "'tests.test_naroth_cli.NarothCliTests.' + sys.argv[1])\n"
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


def run_one(cmd: list[str], cwd: Path, env: dict, method: str) -> dict:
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
    bits = result_line.split()
    ran = failures = errors = None
    if len(bits) >= 5:
        ran, failures, errors = int(bits[1]), int(bits[2]), int(bits[3])
    return {
        "method": method,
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
    head = git(["rev-parse", "HEAD"], TARGET)
    out: dict = {
        "target": str(TARGET),
        "head": head,
        "expected_head": EXPECTED_HEAD,
        "worktree_clean_before": git(["status", "--porcelain"], TARGET) == "",
        "methods": METHODS,
        "count_methods": COUNT_METHODS,
        "new_tests": {},
        "count_tests": {},
    }
    with tempfile.TemporaryDirectory(prefix="naroth-r116-newtests-") as temp_name:
        root = Path(temp_name)
        for group, methods in (("new_tests", METHODS), ("count_tests", COUNT_METHODS)):
            for index, method in enumerate(methods):
                home = root / f"home-{group}-{index}"
                home.mkdir()
                env = {
                    **os.environ,
                    "PYTHONDONTWRITEBYTECODE": "1",
                    "PYTHONPATH": str(TARGET / "naroth"),
                    "HOME": str(home),
                }
                res = run_one(
                    [sys.executable, "-B", "-c", CODE, method],
                    TARGET / "naroth", env, method,
                )
                out[group][method] = res
                print(group, method, "PASS" if res["passed"] else "FAIL",
                      res["seconds"], "s", res["result_line"], flush=True)
    out["worktree_clean_after"] = git(["status", "--porcelain"], TARGET) == ""
    out["summary"] = {
        "new_passed": all(x["passed"] for x in out["new_tests"].values()),
        "new_total": len(out["new_tests"]),
        "count_passed": all(x["passed"] for x in out["count_tests"].values()),
        "count_total": len(out["count_tests"]),
    }
    (HERE / "round116_new_tests.json").write_text(
        json.dumps(out, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print("SUMMARY", json.dumps(out["summary"], sort_keys=True))
    print("CLEAN", out["worktree_clean_after"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
