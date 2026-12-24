#!/usr/bin/env python3
"""Run the 7 Round 100 tests and 3 Round 101 tests on old/new heads.

Round 100 tests: old 1c64efd, new a33dec39.
Round 101 tests: old 392c1e5, new a33dec39.
Each old checkout gets a temporary copy with the test file copied in, so no
git worktree is changed. Writes round101_new_tests.json.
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
NEW_HEAD = "a33dec3927a8c30896c397029fea4cc7c12b9838"
OLD100_HEAD = "1c64efd22d09567d406cbcfe2d991a13e36972be"
OLD101_HEAD = "392c1e5b57b62da18eedd8ca432e52113e33901c"
NEW_TARGET = Path("/tmp/naroth-cli-head-r101-24405f95")
OLD100_TARGET = Path("/tmp/naroth-cli-old-r100-24405f95")
OLD101_TARGET = Path("/tmp/naroth-cli-head-r100-24405f95")

ROUND100_METHODS = [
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
ROUND101_METHODS = [
    ("R101Mixin", "cli_phase2_round101_tests.py",
     "test_round101_level_round_trip_clears_pronoun_topic"),
    ("R101Mixin", "cli_phase2_round101_tests.py",
     "test_round101_same_repo_twice_clears_pronoun_topic"),
    ("R101Mixin", "cli_phase2_round101_tests.py",
     "test_round101_repo_round_trip_clears_pronoun_topic"),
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


def run_method_set(label: str, methods: list[tuple[str, str, str]],
                   new_root: Path, old_root: Path, root: Path,
                   old_copy: Path) -> dict:
    out = {"new": {}, "old": {}}
    for index, (mixin, test_file, method) in enumerate(methods):
        home_new = root / f"home-{label}-new-{index}"
        home_new.mkdir(parents=True, exist_ok=True)
        env_new = {
            **os.environ,
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONPATH": str(new_root / "naroth"),
            "HOME": str(home_new),
        }
        out["new"][method] = run_one(
            [sys.executable, "-B", "-c", NEW_CODE, method],
            new_root / "naroth", env_new, method,
        )
        print(
            f"{label} NEW {'PASS' if out['new'][method]['passed'] else 'FAIL'} "
            f"{method} {out['new'][method]['seconds']}s",
            flush=True,
        )
        home_old = root / f"home-{label}-old-{index}"
        home_old.mkdir(parents=True, exist_ok=True)
        env_old = {
            **os.environ,
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONPATH": str(old_copy / "naroth"),
            "HOME": str(home_old),
        }
        out["old"][method] = run_one(
            [sys.executable, "-B", "-c", OLD_CODE,
             str(old_copy / "naroth" / "tests" / test_file), mixin, method],
            old_copy / "naroth", env_old, method,
        )
        print(
            f"{label} OLD {'PASS' if out['old'][method]['passed'] else 'FAIL'} "
            f"{method} {out['old'][method]['seconds']}s",
            flush=True,
        )
    out["summary"] = {
        "new_pass": sum(1 for item in out["new"].values() if item["passed"]),
        "new_fail": sum(1 for item in out["new"].values() if not item["passed"]),
        "old_pass": sum(1 for item in out["old"].values() if item["passed"]),
        "old_fail": sum(1 for item in out["old"].values() if not item["passed"]),
    }
    return out


def main() -> int:
    out: dict = {
        "new_head": git(["rev-parse", "HEAD"], NEW_TARGET),
        "expected_new_head": NEW_HEAD,
        "old100_head": git(["rev-parse", "HEAD"], OLD100_TARGET),
        "expected_old100_head": OLD100_HEAD,
        "old101_head": git(["rev-parse", "HEAD"], OLD101_TARGET),
        "expected_old101_head": OLD101_HEAD,
        "new_worktree_clean": git(["status", "--porcelain"], NEW_TARGET) == "",
        "old100_worktree_clean": git(["status", "--porcelain"], OLD100_TARGET) == "",
        "old101_worktree_clean": git(["status", "--porcelain"], OLD101_TARGET) == "",
    }
    with tempfile.TemporaryDirectory(prefix="naroth-r101-newtests-") as temp_name:
        root = Path(temp_name)

        old100_run = root / "old100"
        shutil.copytree(
            OLD100_TARGET, old100_run,
            ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc"),
        )
        shutil.copy2(
            NEW_TARGET / "naroth" / "tests" / "cli_phase2_round100_tests.py",
            old100_run / "naroth" / "tests" / "cli_phase2_round100_tests.py",
        )
        old101_run = root / "old101"
        shutil.copytree(
            OLD101_TARGET, old101_run,
            ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc"),
        )
        shutil.copy2(
            NEW_TARGET / "naroth" / "tests" / "cli_phase2_round101_tests.py",
            old101_run / "naroth" / "tests" / "cli_phase2_round101_tests.py",
        )

        out["loader_new"] = loader_info(NEW_TARGET, root / "home-loader-new")
        out["loader_old100"] = loader_info(old100_run, root / "home-loader-old100")
        out["loader_old101"] = loader_info(OLD101_TARGET, root / "home-loader-old101")
        new_ids = set(out["loader_new"].get("ids", []))
        old100_ids = set(out["loader_old100"].get("ids", []))
        old101_ids = set(out["loader_old101"].get("ids", []))
        out["loader_diff_old100"] = {
            "added": sorted(new_ids - old100_ids),
            "removed": sorted(old100_ids - new_ids),
        }
        out["loader_diff_old101"] = {
            "added": sorted(new_ids - old101_ids),
            "removed": sorted(old101_ids - new_ids),
        }

        out["round100"] = run_method_set(
            "R100", ROUND100_METHODS, NEW_TARGET, OLD100_TARGET, root, old100_run,
        )
        out["round101"] = run_method_set(
            "R101", ROUND101_METHODS, NEW_TARGET, OLD101_TARGET, root, old101_run,
        )
        out["new_worktree_clean_after"] = git(["status", "--porcelain"], NEW_TARGET) == ""
        out["old100_worktree_clean_after"] = git(["status", "--porcelain"], OLD100_TARGET) == ""
        out["old101_worktree_clean_after"] = git(["status", "--porcelain"], OLD101_TARGET) == ""
        out["old_copies_used"] = {"old100": str(old100_run), "old101": str(old101_run)}
    (HERE / "round101_new_tests.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("R100 SUMMARY", json.dumps(out["round100"]["summary"]))
    print("R101 SUMMARY", json.dumps(out["round101"]["summary"]))
    print("LOADER new", out["loader_new"].get("count"),
          "old100", out["loader_old100"].get("count"),
          "old101", out["loader_old101"].get("count"))
    print("LOADER DIFF old100", len(out["loader_diff_old100"]["added"]),
          "added", len(out["loader_diff_old100"]["removed"]), "removed")
    print("LOADER DIFF old101", len(out["loader_diff_old101"]["added"]),
          "added", len(out["loader_diff_old101"]["removed"]), "removed")
    print("MRO", out["loader_new"].get("mro"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
