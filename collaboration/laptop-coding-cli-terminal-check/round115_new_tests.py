#!/usr/bin/env python3
"""Run the 9 new Round 115 tests on old dcaf3369 and new c672b845."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
NEW_HEAD = "ee22cdb813225f2d5ed9bba032f8f4f10f01a742"
OLD_HEAD = "c672b845e50b3c347a6a1fcdc33c2607e794d77e"
NEW_TARGET = Path("/tmp/naroth-cli-audit-r115-24405f95")
OLD_TARGET = Path("/tmp/naroth-cli-head-r114-24405f95")
METHODS = [
    "test_round115_n10_probe_text_mimic_forgery_fails",
    "test_round115_n11_harness_aware_clip_forgery_fails",
    "test_round115_n12_extra_file_same_suffix_forgery_fails",
    "test_round115_n13_count_stored_ran_output_fields_rejected",
    "test_round115_own_argv_keyed_clip_forgery_fails",
    "test_round115_own_bounded_domain_clip_forgery_fails",
    "test_round115_own_probe_source_aware_control_difference_fails",
    "test_round115_own_symlink_extra_path_rejected",
    "test_round115_probe_seed_and_generated_cases_are_reported_and_deterministic",
]

NEW_CODE = (
    "import sys, unittest\n"
    "import tests.test_naroth_cli as m\n"
    "suite = unittest.TestLoader().loadTestsFromName("
    "'tests.test_naroth_cli.NarothCliTests.' + sys.argv[1])\n"
    "res = unittest.TextTestRunner(stream=sys.stderr, verbosity=2).run(suite)\n"
    "print('RESULT', res.testsRun, len(res.failures), len(res.errors), res.wasSuccessful())\n"
    "sys.exit(0 if res.wasSuccessful() else 1)\n"
)

OLD_CODE = (
    "import importlib.util, sys, unittest\n"
    "from tests.test_naroth_cli import NarothCliTests\n"
    "spec = importlib.util.spec_from_file_location('new_tests_file', sys.argv[1])\n"
    "mod = importlib.util.module_from_spec(spec)\n"
    "spec.loader.exec_module(mod)\n"
    "mixin = getattr(mod, sys.argv[2])\n"
    "class OldHeadNewTests(mixin, NarothCliTests):\n"
    "    pass\n"
    "suite = unittest.TestLoader().loadTestsFromName("
    "'__main__.OldHeadNewTests.' + sys.argv[3])\n"
    "res = unittest.TextTestRunner(stream=sys.stderr, verbosity=2).run(suite)\n"
    "print('RESULT', res.testsRun, len(res.failures), len(res.errors), res.wasSuccessful())\n"
    "sys.exit(0 if res.wasSuccessful() else 1)\n"
)

LOADER_CODE = (
    "import json, unittest\n"
    "import tests.test_naroth_cli as m\n"
    "suite = unittest.TestLoader().loadTestsFromModule(m)\n"
    "def ids(s):\n"
    "    out = []\n"
    "    for t in s:\n"
    "        if isinstance(t, unittest.TestSuite):\n"
    "            out.extend(ids(t))\n"
    "        else:\n"
    "            out.append(t.id())\n"
    "    return out\n"
    "print(json.dumps({'count': len(ids(suite)), 'ids': sorted(ids(suite)), "
    "'mro': [c.__name__ for c in m.NarothCliTests.__mro__], "
    "'expected_count': getattr(m, 'EXPECTED_CLI_TEST_COUNT', None)}))\n"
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
    ran = failures = errors = None
    if result_line:
        bits = result_line.split()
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


def loader_info(target: Path, home: Path) -> dict:
    env = {
        **os.environ,
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": str(target / "naroth"),
        "HOME": str(home),
    }
    home.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [sys.executable, "-B", "-c", LOADER_CODE],
        cwd=str(target / "naroth"), env=env,
        capture_output=True, text=True, timeout=180, check=False,
    )
    if proc.returncode != 0:
        return {"error": proc.stderr[-1000:]}
    return json.loads(proc.stdout)


def main() -> int:
    out: dict = {
        "new_head": git(["rev-parse", "HEAD"], NEW_TARGET),
        "expected_new_head": NEW_HEAD,
        "old_head": git(["rev-parse", "HEAD"], OLD_TARGET),
        "expected_old_head": OLD_HEAD,
        "new_worktree_clean": git(["status", "--porcelain"], NEW_TARGET) == "",
        "old_worktree_clean": git(["status", "--porcelain"], OLD_TARGET) == "",
        "methods": METHODS,
    }
    out["new"] = {}
    out["old"] = {}
    with tempfile.TemporaryDirectory(prefix="naroth-r114-newtests-") as temp_name:
        root = Path(temp_name)

        old_run = root / "old"
        shutil.copytree(
            OLD_TARGET, old_run,
            ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc"),
        )
        shutil.copy2(
            NEW_TARGET / "naroth" / "tests" / "cli_phase2_round115_tests.py",
            old_run / "naroth" / "tests" / "cli_phase2_round115_tests.py",
        )

        for index, method in enumerate(METHODS):
            home_new = root / f"home-new-{index}"
            home_new.mkdir()
            env_new = {
                **os.environ,
                "PYTHONDONTWRITEBYTECODE": "1",
                "PYTHONPATH": str(NEW_TARGET / "naroth"),
                "HOME": str(home_new),
            }
            res_new = run_one(
                [sys.executable, "-B", "-c", NEW_CODE, method],
                NEW_TARGET / "naroth", env_new, method,
            )
            out["new"][method] = res_new
            print("R115 NEW", method, "PASS" if res_new["passed"] else "FAIL",
                  res_new["seconds"], "s", res_new["result_line"], flush=True)

            home_old = root / f"home-old-{index}"
            home_old.mkdir()
            env_old = {
                **os.environ,
                "PYTHONDONTWRITEBYTECODE": "1",
                "PYTHONPATH": str(old_run / "naroth"),
                "HOME": str(home_old),
            }
            res_old = run_one(
                [sys.executable, "-B", "-c", OLD_CODE,
                 str(old_run / "naroth" / "tests" / "cli_phase2_round115_tests.py"),
                 "R115Mixin", method],
                old_run / "naroth", env_old, method,
            )
            out["old"][method] = res_old
            print("R115 OLD", method, "PASS" if res_old["passed"] else "FAIL",
                  res_old["seconds"], "s", res_old["result_line"], flush=True)

        out["loader_new"] = loader_info(NEW_TARGET, root / "home-loader-new")
        out["loader_old"] = loader_info(OLD_TARGET, root / "home-loader-old")
        new_ids = set(out["loader_new"].get("ids", []))
        old_ids = set(out["loader_old"].get("ids", []))
        out["loader_diff"] = {
            "added": sorted(new_ids - old_ids),
            "removed": sorted(old_ids - new_ids),
        }
        out["suite_summary"] = {
            "new_passed": all(item["passed"] for item in out["new"].values()),
            "new_count": len(out["new"]),
            "old_failed": all(not item["passed"] for item in out["old"].values()),
            "old_count": len(out["old"]),
            "old_total_failures": sum(item["failures"] or 0 for item in out["old"].values()),
            "old_total_errors": sum(item["errors"] or 0 for item in out["old"].values()),
        }
        out["new_worktree_clean_after"] = git(["status", "--porcelain"], NEW_TARGET) == ""
        out["old_worktree_clean_after"] = git(["status", "--porcelain"], OLD_TARGET) == ""
    (HERE / "round115_new_tests.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("R115 SUMMARY new_all_pass", out["suite_summary"]["new_passed"],
          "old_all_fail", out["suite_summary"]["old_failed"],
          "old_failures", out["suite_summary"]["old_total_failures"],
          "old_errors", out["suite_summary"]["old_total_errors"])
    print("LOADER new", out["loader_new"].get("count"),
          "old", out["loader_old"].get("count"),
          "expected_new", out["loader_new"].get("expected_count"),
          "expected_old", out["loader_old"].get("expected_count"))
    print("LOADER DIFF added", out["loader_diff"]["added"],
          "removed", out["loader_diff"]["removed"])
    print("MRO", out["loader_new"].get("mro"))
    print("CLEAN new", out["new_worktree_clean_after"],
          "old", out["old_worktree_clean_after"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
