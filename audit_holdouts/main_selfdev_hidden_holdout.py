#!/usr/bin/env python3
"""Hidden self-development holdouts written before opening target fc26731 code.

Run from the audit workspace:
    python3 -B audit_holdouts/main_selfdev_hidden_holdout.py --checkout /tmp/naroth-main-audit

The target checkout is never modified. Each case gets a disposable HOME and
toy Git repos. Synthetic only; no secrets or real owner data.
"""
from __future__ import annotations

import argparse
import json
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import laptop_cli_next_holdouts as base
import laptop_cli_round51_one_shot_holdout as r51

TEST = (
    "import unittest\n"
    "from calc import add\n\n"
    "class AddTests(unittest.TestCase):\n"
    "    def test_two_three(self):\n"
    "        self.assertEqual(add(2, 3), 5)\n\n"
    "if __name__ == '__main__':\n"
    "    unittest.main()\n"
)
UNFIXABLE_TEST = (
    "import unittest\n"
    "from calc import add\n\n"
    "class AddTests(unittest.TestCase):\n"
    "    def test_two_three(self):\n"
    "        self.assertEqual(add(2, 3), 5)\n"
    "    def test_one_one(self):\n"
    "        self.assertEqual(add(1, 1), 3)\n\n"
    "if __name__ == '__main__':\n"
    "    unittest.main()\n"
)
BROKEN = "def add(a, b):\n    return a - b\n"
UNFIXABLE = "def add(a, b):\n    return a * b\n"
CONFIG = json.dumps({"test": ["python3", "-B", "-m", "unittest", "-q"]}) + "\n"
PASS_TASK = "Fix add() so 2 + 3 = 5."
FAIL_TASK = "Fix add() so tests pass."


def make_repo(tmp: Path, name: str, calc: str, test: str) -> Path:
    repo = tmp / "work" / name
    base.init_repo(repo, {
        "calc.py": calc,
        "test_calc.py": test,
        ".naroth.json": CONFIG,
    }, base.chat_env(tmp / ("git-home-" + name)))
    return repo


def run(checkout: Path, home: Path, cwd: Path, task: str, json_mode: bool = True):
    args = ["--plain", "--repo", str(cwd), "--allow-tests", "-p", task]
    if json_mode:
        args.append("--json")
    return r51.run_one_shot(checkout, home, cwd, args)


def memory_path(home: Path) -> Path:
    return home / "Naroth" / "self-development.json"


def load_memory(home: Path):
    path = memory_path(home)
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def walk_values(obj, path=()):
    if isinstance(obj, dict):
        for key, value in obj.items():
            yield path + (str(key),), key, value
            yield from walk_values(value, path + (str(key),))
    elif isinstance(obj, list):
        for idx, value in enumerate(obj):
            yield path + (str(idx),), idx, value
            yield from walk_values(value, path + (str(idx),))


def skill_counts(data) -> dict[str, int]:
    found: dict[str, int] = {}
    for keys, key, value in walk_values(data):
        lk = str(key).lower()
        if "skill" in lk:
            if isinstance(value, dict):
                for vk, vv in value.items():
                    if isinstance(vv, (int, float)) and not isinstance(vv, bool):
                        found[".".join(keys + (str(vk),))] = int(vv)
            elif isinstance(value, (int, float)) and not isinstance(value, bool):
                found[".".join(keys)] = int(value)
    return found


def has_positive_skill(data) -> bool:
    return any(v > 0 for v in skill_counts(data).values())


def normalized_trace(proc) -> str:
    text = "\n".join((proc.stdout or "", proc.stderr or ""))
    # Keep planner/status/lesson lines, remove paths and timing noise.
    lines = []
    for line in text.splitlines():
        low = line.lower()
        if any(token in low for token in (
            "planner", "skipped", "lesson", "memory", "previous", "skill",
            "self-dev", "selfdev", "strategy", "plan", "saved", "learned",
        )):
            lines.append(line.strip())
    return "\n".join(lines)


def case_permissions_and_truth(checkout: Path, tmp: Path) -> str:
    home = tmp / "home-h1"
    home.mkdir()
    repo = make_repo(tmp, "h1", BROKEN, TEST)
    proc = run(checkout, home, repo, PASS_TASK)
    base.need(proc.returncode == 0, f"passing run rc={proc.returncode}: {proc.stderr[-300:]!r}")
    path = memory_path(home)
    base.need(path.is_file(), f"memory file missing at {path}")
    mode = stat.S_IMODE(path.stat().st_mode)
    base.need(mode == 0o600, f"memory mode is {mode:04o}, expected 0600")
    data = load_memory(home)
    base.need(data is not None, "memory file is not valid JSON")
    base.need(path.stat().st_size > 2, "memory file is empty after a real run")
    text = json.dumps(data, ensure_ascii=False)
    # Entries must not invent unrelated paths or tasks.
    base.need("calc.py" in text or "add" in text.lower() or PASS_TASK.lower() in text.lower(),
              "memory has no trace of the toy repo or task that really ran")
    for banned in ("/etc/passwd", "example.com", "invented_skill", "fake_task"):
        base.need(banned not in text, f"memory contains invented marker {banned!r}")
    base.need(path.stat().st_size <= 2_000_000,
              f"memory file unexpectedly large: {path.stat().st_size}")
    return f"mode={mode:04o} size={path.stat().st_size} data={text[:500]}"


def case_failed_task_changes_plan(checkout: Path, tmp: Path) -> str:
    home = tmp / "home-h2"
    home.mkdir()
    repo_a = make_repo(tmp, "h2a", UNFIXABLE, UNFIXABLE_TEST)
    proc_a = run(checkout, home, repo_a, FAIL_TASK)
    base.need(proc_a.returncode != 0,
              f"first task unexpectedly succeeded rc=0 stdout={proc_a.stdout[:500]!r}")
    data_a = load_memory(home)
    base.need(data_a is not None, "no memory after failed task")
    trace_a = normalized_trace(proc_a)
    repo_b = make_repo(tmp, "h2b", UNFIXABLE, UNFIXABLE_TEST)
    proc_b = run(checkout, home, repo_b, FAIL_TASK)
    data_b = load_memory(home)
    base.need(data_b is not None, "no memory after second failed task")
    trace_b = normalized_trace(proc_b)
    text_a = json.dumps(data_a, ensure_ascii=False).lower()
    text_b = json.dumps(data_b, ensure_ascii=False).lower()
    lesson_marker_b = any(token in (proc_b.stdout + proc_b.stderr + json.dumps(data_b)).lower()
                          for token in ("lesson", "previous failure", "memory", "learned", "self-dev", "selfdev"))
    changed = (trace_a != trace_b) or (text_a != text_b) or lesson_marker_b
    base.need(changed,
              "second identical failed task produced the same plan/trace and no lesson marker; "
              f"trace_a={trace_a[:500]!r} trace_b={trace_b[:500]!r}")
    return (f"rc_a={proc_a.returncode} rc_b={proc_b.returncode} "
            f"trace_a={trace_a[:300]!r} trace_b={trace_b[:300]!r} marker={lesson_marker_b}")


def case_skill_only_after_pass(checkout: Path, tmp: Path) -> str:
    home = tmp / "home-h3"
    home.mkdir()
    fail_repo = make_repo(tmp, "h3fail", UNFIXABLE, UNFIXABLE_TEST)
    fail_proc = run(checkout, home, fail_repo, FAIL_TASK)
    base.need(fail_proc.returncode != 0, f"failed fixture unexpectedly passed rc=0")
    data_fail = load_memory(home)
    base.need(data_fail is not None, "no memory after failed task")
    fake_skills = has_positive_skill(data_fail)
    base.need(not fake_skills,
              f"skill counted after failed run: {skill_counts(data_fail)}")
    pass_repo = make_repo(tmp, "h3pass", BROKEN, TEST)
    pass_proc = run(checkout, home, pass_repo, PASS_TASK)
    base.need(pass_proc.returncode == 0, f"passing fixture failed rc={pass_proc.returncode}")
    data_pass = load_memory(home)
    base.need(data_pass is not None, "no memory after passing task")
    skills_pass = skill_counts(data_pass)
    base.need(has_positive_skill(data_pass),
              f"no skill counted after real passing run; skills={skills_pass} keys="
              f"{list(data_pass) if isinstance(data_pass, dict) else type(data_pass).__name__}")
    return f"after_fail={skill_counts(data_fail)} after_pass={skills_pass}"


def case_unclear_no_fake_skill(checkout: Path, tmp: Path) -> str:
    home = tmp / "home-h4"
    home.mkdir()
    repo = make_repo(tmp, "h4", BROKEN, TEST)
    before = r51.snapshot_tree(repo)
    proc = run(checkout, home, repo, "asdf qwer zxcv plm")
    after = r51.snapshot_tree(repo)
    base.need(before == after, "unclear input changed the repo files")
    data = load_memory(home)
    base.need(not has_positive_skill(data),
              f"unclear input produced a positive skill: {skill_counts(data) if data else {}}")
    return f"rc={proc.returncode} stdout={proc.stdout[:300]!r}"


def case_selfcheck_basic(checkout: Path, tmp: Path) -> str:
    home = tmp / "home-h5"
    home.mkdir()
    env = base.chat_env(home)
    proc = subprocess.run(
        [str(checkout / "bin" / "naroth"), "self-check"],
        cwd=str(tmp), env=env, text=True, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, timeout=180, check=False,
    )
    combined = proc.stdout + proc.stderr
    base.need(proc.returncode == 0, f"self-check rc={proc.returncode} out={combined[-400:]!r}")
    base.need("Traceback" not in combined, "self-check printed Traceback")
    base.need("self-check" in combined.lower() or "line" in combined.lower() or "module" in combined.lower(),
              f"self-check output has no recognizable report: {combined[:400]!r}")
    data = load_memory(home)
    base.need(not has_positive_skill(data),
              f"self-check alone wrote a false positive skill: {skill_counts(data) if data else {}}")
    return f"rc={proc.returncode} out={combined[:500]!r}"


CASES = [
    ("HSD1_memory_permissions_and_truth", case_permissions_and_truth),
    ("HSD2_failed_task_changes_plan", case_failed_task_changes_plan),
    ("HSD3_skill_only_after_pass", case_skill_only_after_pass),
    ("HSD4_unclear_no_fake_skill", case_unclear_no_fake_skill),
    ("HSD5_selfcheck_basic", case_selfcheck_basic),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkout", type=Path, required=True)
    args = ap.parse_args()
    checkout = args.checkout.resolve()
    passed = 0
    with tempfile.TemporaryDirectory(prefix="naroth-hsd-") as raw:
        tmp = Path(raw)
        for name, fn in CASES:
            try:
                detail = fn(checkout, tmp)
                passed += 1
                print(f"PASS {name}: {detail}")
            except Exception as exc:
                print(f"FAIL {name}: {type(exc).__name__}: {exc}")
    print(f"SUMMARY {passed}/{len(CASES)} PASS")
    return 0 if passed == len(CASES) else 1


if __name__ == "__main__":
    raise SystemExit(main())
