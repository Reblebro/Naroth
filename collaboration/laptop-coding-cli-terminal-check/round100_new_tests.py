#!/usr/bin/env python3
"""Run the 7 new Round 100 tests on old 1c64efd and new 392c1e5.

The old checkout gets a temporary copy with cli_phase2_round100_tests.py copied in,
so neither git worktree is changed. Writes round100_new_tests.json.
"""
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
NEW_HEAD = "392c1e5b57b62da18eedd8ca432e52113e33901c"
OLD_HEAD = "1c64efd22d09567d406cbcfe2d991a13e36972be"
NEW_TARGET = Path("/tmp/naroth-cli-head-r100-24405f95")
OLD_TARGET = Path("/tmp/naroth-cli-old-r100-24405f95")

METHODS = [
    ("R100Mixin", "cli_phase2_round100_tests.py",
     "test_round100_same_name_across_level_change_resolves_newer_file"),
    ("R100Mixin", "cli_phase2_round100_tests.py",
     "test_round100_same_name_across_repo_change_resolves_newer_file"),
    ("R100Mixin", "cli_phase2_round100_tests.py",
     "test_round100_file_answer_does_not_set_or_keep_function_topic"),
    ("R100Mixin", "cli_phase2_round100_tests.py",
     "test_round100_readme_answer_does_not_set_or_keep_function_topic"),
    ("R100Mixin", "cli_phase2_round100_tests.py",
     "test_round100_doctest_string_only_use_named"),
    ("R100Mixin", "cli_phase2_round100_tests.py",
     "test_round100_bare_callers_and_calls_to_routing"),
    ("R100Mixin", "cli_phase2_round100_tests.py",
     "test_round100_old_path_question_unchanged"),
]

NEW_CODE = (
    "import json, sys, unittest\n"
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
    "spec = importlib.util.spec_from_file_location('r100_tests_file', sys.argv[1])\n"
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
    "'mro': [c.__name__ for c in m.NarothCliTests.__mro__]}))\n"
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
        "tail": "\n".join(combined.splitlines()[-25:]),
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
    new_head = git(["rev-parse", "HEAD"], NEW_TARGET)
    old_head = git(["rev-parse", "HEAD"], OLD_TARGET)
    out: dict = {
        "new_head": new_head,
        "expected_new_head": NEW_HEAD,
        "old_head": old_head,
        "expected_old_head": OLD_HEAD,
        "new_worktree_clean": git(["status", "--porcelain"], NEW_TARGET) == "",
        "old_worktree_clean": git(["status", "--porcelain"], OLD_TARGET) == "",
        "new": {},
        "old": {},
        "loader_new": {},
        "loader_old": {},
        "loader_diff": {},
    }
    with tempfile.TemporaryDirectory(prefix="naroth-r100-newtests-") as temp_name:
        root = Path(temp_name)
        old_run = root / "old"
        shutil.copytree(
            OLD_TARGET, old_run,
            ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc"),
        )
        shutil.copy2(
            NEW_TARGET / "naroth" / "tests" / "cli_phase2_round100_tests.py",
            old_run / "naroth" / "tests" / "cli_phase2_round100_tests.py",
        )
        out["loader_new"] = loader_info(NEW_TARGET, root / "home-loader-new")
        out["loader_old"] = loader_info(old_run, root / "home-loader-old")
        new_ids = set(out["loader_new"].get("ids", []))
        old_ids = set(out["loader_old"].get("ids", []))
        out["loader_diff"] = {
            "added": sorted(new_ids - old_ids),
            "removed": sorted(old_ids - new_ids),
        }
        for index, (mixin, test_file, method) in enumerate(METHODS):
            home_new = root / f"home-new-{index}"
            home_new.mkdir()
            env_new = {
                **os.environ,
                "PYTHONDONTWRITEBYTECODE": "1",
                "PYTHONPATH": str(NEW_TARGET / "naroth"),
                "HOME": str(home_new),
            }
            out["new"][method] = run_one(
                [sys.executable, "-B", "-c", NEW_CODE, method],
                NEW_TARGET / "naroth", env_new, method,
            )
            print(
                f"NEW {'PASS' if out['new'][method]['passed'] else 'FAIL'} "
                f"{method} {out['new'][method]['seconds']}s",
                flush=True,
            )
            home_old = root / f"home-old-{index}"
            home_old.mkdir()
            env_old = {
                **os.environ,
                "PYTHONDONTWRITEBYTECODE": "1",
                "PYTHONPATH": str(old_run / "naroth"),
                "HOME": str(home_old),
            }
            out["old"][method] = run_one(
                [sys.executable, "-B", "-c", OLD_CODE,
                 str(old_run / "naroth" / "tests" / test_file), mixin, method],
                old_run / "naroth", env_old, method,
            )
            print(
                f"OLD {'PASS' if out['old'][method]['passed'] else 'FAIL'} "
                f"{method} {out['old'][method]['seconds']}s",
                flush=True,
            )
        out["new_worktree_clean_after"] = git(["status", "--porcelain"], NEW_TARGET) == ""
        out["old_worktree_clean_after"] = git(["status", "--porcelain"], OLD_TARGET) == ""
        out["old_copy_used"] = str(old_run)
    out["summary"] = {
        "new_pass": sum(1 for item in out["new"].values() if item["passed"]),
        "new_fail": sum(1 for item in out["new"].values() if not item["passed"]),
        "old_pass": sum(1 for item in out["old"].values() if item["passed"]),
        "old_fail": sum(1 for item in out["old"].values() if not item["passed"]),
    }
    (HERE / "round100_new_tests.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("SUMMARY", json.dumps(out["summary"]))
    print("LOADER new", out["loader_new"].get("count"),
          "old", out["loader_old"].get("count"),
          "added", len(out["loader_diff"]["added"]),
          "removed", len(out["loader_diff"]["removed"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
