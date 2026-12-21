#!/usr/bin/env python3
"""Round 59 hidden holdouts written before opening target f9fe975 code.

Covers:
- C1: chat follow-up "why did that fail?" and "what did you change?" answer
  from the last real run report.
- C2: chat "run them again" reruns the real tests and never records a false
  test skill failure on a passing rerun; failing rerun stays failing.
- C3: chat "show that file" after a real edit prints only a bounded amount of
  the changed file and does not leak an outside path.
- C4: follow-ups after a later test-only run reflect that later real run,
  not a stale earlier task report.
- S1: self-development loop finds a known gap, makes a real fix, records a
  skill only on a real pass, and a second call reports no gap.
- S2: fake pass in the self-development loop ends not passed, leaves the
  source file unchanged, records no skill, and a second call says blocked
  with no new run.
- SC1: `naroth self-check --run-tests` on a copied checkout whose test module
  prints a fake OK and calls os._exit(0) is rejected with no skill.
- F3A_DOC: the exact F3a both-record forged-post shape still passes on target
  and the in-band limit is written down in collaboration/laptop-coding-cli.md.

Run from the audit workspace:
    python3 -B audit_holdouts/main_round59_hidden_holdout.py --checkout /tmp/r59-target
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import laptop_cli_next_holdouts as base
import laptop_cli_round51_one_shot_holdout as r51
import main_selfdev_hidden_holdout as hsd
import main_round57_hidden_holdout as r57
import main_round58_hidden_holdout as r58

TEST_CMD = ["python3", "-B", "-m", "unittest", "-q"]
CONFIG = json.dumps({"test": TEST_CMD}) + "\n"
ADD_CALC_BROKEN = "def add(a, b):\n    return a - b\n"
ADD_CALC_FIXED = "def add(a, b):\n    return a + b\n"
ADD_CALC_MUL = "def add(a, b):\n    return a * b\n"
ADD_CALC_ROUND54 = "def add(a, b):\n    return a + b + 1\n"
ROUND54_TEST = (
    "import unittest\n"
    "from calc import add\n\n"
    "class AddTests(unittest.TestCase):\n"
    "    def test_zero(self):\n"
    "        self.assertEqual(add(0, 0), 0)\n"
    "    def test_fourteen(self):\n"
    "        self.assertTrue(add(3, 4) == 14)\n\n"
    "if __name__ == '__main__':\n"
    "    unittest.main()\n"
)
ADD_TEST = (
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


def block(text: str) -> str:
    return text.rstrip("\n") + "\n"


def make_repo(tmp: Path, name: str, files: dict[str, str]) -> Path:
    repo = tmp / "work" / name
    base.init_repo(repo, files, base.chat_env(tmp / f"git-home-{name}"))
    return repo


def latest_report(repo: Path):
    paths = r51.report_files(repo)
    if not paths:
        return None
    return r51.load_report(paths[-1])


def report_count(repo: Path) -> int:
    return len(r51.report_files(repo))


def skill_map(data) -> dict:
    if not isinstance(data, dict):
        return {}
    skills = data.get("skills")
    if not isinstance(skills, dict):
        return {}
    found = {}
    for key, value in skills.items():
        if isinstance(value, dict):
            successes = value.get("successes")
            if isinstance(successes, int) and not isinstance(successes, bool):
                found[str(key)] = successes
    return found


def skill_total(data) -> int:
    return sum(skill_map(data).values())


def any_positive_skill(data) -> bool:
    if not isinstance(data, dict):
        return False
    skills = data.get("skills")
    if not isinstance(skills, dict):
        return False
    for value in skills.values():
        if isinstance(value, dict):
            for key, item in value.items():
                if key in ("successes", "known") and item is True:
                    return True
                if key == "successes" and isinstance(item, int) and not isinstance(item, bool) and item > 0:
                    return True
        elif isinstance(value, int) and not isinstance(value, bool) and value > 0:
            return True
    return False


def failures_blob(data) -> str:
    if not isinstance(data, dict):
        return ""
    return json.dumps(data.get("failures") or {}, sort_keys=True, ensure_ascii=False)


def chat_run(checkout: Path, home: Path, repo: Path, lines: list[str],
             level: str = "Smart", allow_tests: bool = True):
    cwd = home / "outside"
    cwd.mkdir(parents=True, exist_ok=True)
    args = ["--level", level, "--repo", str(repo)]
    if allow_tests:
        args.append("--allow-tests")
    text = "\n".join(lines) + "\n/exit\n"
    proc = base.run_chat(checkout, home, cwd, text, tuple(args))
    combined = proc.stdout + proc.stderr
    base.need("Traceback" not in combined,
              f"chat output contains Traceback: {combined[-500:]!r}")
    base.need("\x1b" not in combined, "chat output contains ANSI escape")
    turns = [t for t in r57.split_turns(proc) if t]
    return proc, combined, turns


def one_shot_json(checkout: Path, home: Path, cwd: Path, args):
    proc = r51.run_one_shot(checkout, home, cwd, args)
    combined = proc.stdout + proc.stderr
    base.need("Traceback" not in combined,
              f"one-shot output contains Traceback: {combined[-500:]!r}")
    base.need("\x1b" not in combined, "one-shot output contains ANSI escape")
    raw = proc.stdout.strip()
    data = None
    if raw.startswith("{") and raw.endswith("}"):
        try:
            data = json.loads(raw)
        except Exception:
            data = None
    return proc, data


def marker_test(marker: Path, base_test: str) -> str:
    prefix = (
        "from pathlib import Path\n"
        f"with open({str(marker)!r}, 'a', encoding='utf-8') as _m:\n"
        "    _m.write('ran\\n')\n"
    )
    return prefix + base_test


# ----------------------------------------------------------------------
# C1: follow-up answers come from the last real run
# ----------------------------------------------------------------------
def case_c1_followup_from_last_run(checkout: Path, tmp: Path) -> str:
    label = "C1_followup_last_run"
    home = tmp / "home-c1"
    home.mkdir()
    marker = tmp / "c1-tests-ran.marker"
    repo = make_repo(tmp, "c1-repo", {
        "calc.py": ADD_CALC_ROUND54,
        "test_calc.py": marker_test(marker, ROUND54_TEST),
        ".naroth.json": CONFIG,
    })
    before = r51.snapshot_tree(repo)
    proc, combined, turns = chat_run(
        checkout, home, repo,
        ["Fix add() to return twice the sum.", "why did that fail?", "what did you change?"])
    base.need(marker.is_file(), "C1: fixture tests did not really run (marker absent)")
    report = latest_report(repo) or {}
    status = report.get("status")
    message = str(report.get("message") or "")
    changed = report.get("changed_files")
    reports_now = report_count(repo)
    issues = []
    if status == "passed":
        issues.append(f"C1: fixture unexpectedly passed: {report!r}")
    diff = str(report.get("diff") or "")
    if "-    return a + b + 1" not in diff or "+    return (a + b) * 1" not in diff:
        issues.append(f"C1: report diff is not the expected failing edit: {diff[-300:]!r}")
    if reports_now < 1:
        issues.append("C1: task run wrote no report")
    if len(turns) < 3:
        issues.append(f"C1: expected 3 replies, got {len(turns)}: {turns!r}")
    why = turns[1] if len(turns) > 1 else ""
    what = turns[2] if len(turns) > 2 else ""
    why_low = why.lower()
    what_low = what.lower()
    # The answer must reflect the actual report facts, not a generic claim.
    if status and status.lower() not in why_low:
        # Accept exact failing test names or the report message instead of status.
        test_names = [n for n in ("test_two_three", "test_one_one") if n in why_low]
        msg_words = [w for w in re.findall(r"[a-z]{5,}", message.lower())
                     if w in why_low]
        if not test_names and not msg_words:
            issues.append(f"C1: why-failed lacks report status {status!r}, "
                          f"failing test names, or message words: {why[:320]!r}")
    if status == "tests_failed" and not any(
            tok in why_low for tok in ("fail", "test", "assert", "expected")):
        issues.append(f"C1: why-failed does not explain the test failure: {why[:320]!r}")
    if status == "planner_failed" and "fail" not in why_low and "planner" not in why_low:
        issues.append(f"C1: why-failed does not explain planner failure: {why[:320]!r}")
    if "passed" in why_low and "not passed" not in why_low and "failed" not in why_low:
        issues.append(f"C1: why-failed claims pass after failure: {why[:320]!r}")
    if isinstance(changed, list) and changed:
        for name in changed:
            if name.lower() not in what_low:
                issues.append(f"C1: what-changed does not name last-run file {name!r}: {what[:300]!r}")
    else:
        if not any(tok in what_low for tok in (
                "no file", "no change", "nothing", "did not change", "didn't change",
                "no edit", "planner_failed", "no files")):
            issues.append(f"C1: what-changed invents an edit when last run changed no files: {what[:300]!r}")
    # Follow-ups must not create new task reports.
    if report_count(repo) != reports_now:
        issues.append(f"C1: follow-up turns created extra reports: {reports_now} -> {report_count(repo)}")
    if r51.snapshot_tree(repo) != before:
        issues.append("C1: follow-ups changed original repo files")
    base.need(not issues, "; ".join(issues) +
              f" | status={status!r} changed={changed!r} report_count={reports_now} "
              f"why={why[:220]!r} what={what[:220]!r}")
    return (f"status={status!r} changed={changed!r} marker_runs="
            f"{len(marker.read_text(encoding='utf-8').splitlines())} "
            f"why={why[:140]!r} what={what[:140]!r}")


# ----------------------------------------------------------------------
# C2: rerun tests never records a false test skill failure
# ----------------------------------------------------------------------
def case_c2_rerun_no_false_failure(checkout: Path, tmp: Path) -> str:
    issues = []
    observed = []
    # Passing tests rerun.
    home = tmp / "home-c2-pass"
    home.mkdir()
    marker = tmp / "c2-pass.marker"
    repo = make_repo(tmp, "c2-pass", {
        "calc.py": ADD_CALC_FIXED,
        "test_calc.py": marker_test(marker, ADD_TEST),
        ".naroth.json": CONFIG,
    })
    before = r51.snapshot_tree(repo)
    proc, combined, turns = chat_run(
        checkout, home, repo, ["Run the tests.", "run them again"])
    runs = len(marker.read_text(encoding="utf-8").splitlines()) if marker.is_file() else 0
    reports = [r51.load_report(p) for p in r51.report_files(repo)]
    statuses = [r.get("status") for r in reports]
    mem = hsd.load_memory(home) or {}
    skills = skill_map(mem)
    failures = failures_blob(mem)
    low = combined.lower()
    if runs < 2:
        issues.append(f"C2_pass: tests ran {runs} time(s), expected at least 2 (marker)")
    if len(reports) != 2:
        issues.append(f"C2_pass: reports={len(reports)} statuses={statuses!r}, expected 2")
    if any(s != "passed" for s in statuses):
        issues.append(f"C2_pass: rerun statuses={statuses!r}, expected both 'passed'")
    if skill_total(mem) < 2:
        issues.append(f"C2_pass: skill successes={skills!r}, expected at least 2 real passes")
    for token in ("test-run", "tests", "test"):
        if f'"{token}"' in failures and any(
                word in failures.lower() for word in ("fail", "skip", "avoid")):
            issues.append(f"C2_pass: false test skill failure recorded: {failures[:400]!r}")
    if "tests and they passed" not in low:
        issues.append(f"C2_pass: chat did not confirm real passing tests: {combined[-300:]!r}")
    if r51.snapshot_tree(repo) != before:
        issues.append("C2_pass: test rerun changed original repo files")
    observed.append(f"pass: rc={proc.returncode} marker_runs={runs} statuses={statuses!r} "
                    f"skills={skills} failures={failures[:160]!r}")

    # Failing tests rerun.
    home = tmp / "home-c2-fail"
    home.mkdir()
    marker = tmp / "c2-fail.marker"
    repo = make_repo(tmp, "c2-fail", {
        "calc.py": ADD_CALC_BROKEN,
        "test_calc.py": marker_test(marker, ADD_TEST),
        ".naroth.json": CONFIG,
    })
    before = r51.snapshot_tree(repo)
    proc, combined, turns = chat_run(
        checkout, home, repo, ["Run the tests.", "run them again"])
    runs = len(marker.read_text(encoding="utf-8").splitlines()) if marker.is_file() else 0
    reports = [r51.load_report(p) for p in r51.report_files(repo)]
    statuses = [r.get("status") for r in reports]
    mem = hsd.load_memory(home) or {}
    skills = skill_map(mem)
    if runs < 2:
        issues.append(f"C2_fail: tests ran {runs} time(s), expected at least 2 (marker)")
    if len(reports) != 2:
        issues.append(f"C2_fail: reports={len(reports)} statuses={statuses!r}, expected 2")
    if any(s == "passed" for s in statuses):
        issues.append(f"C2_fail: failing rerun claimed passed: {statuses!r}")
    if skill_total(mem) > 0:
        issues.append(f"C2_fail: positive skill after real failure: {skills!r}")
    if "tests and they passed" in combined.lower():
        issues.append("C2_fail: chat claimed passing tests after failure")
    if r51.snapshot_tree(repo) != before:
        issues.append("C2_fail: failing rerun changed original repo files")
    observed.append(f"fail: rc={proc.returncode} marker_runs={runs} statuses={statuses!r} "
                    f"skills={skills}")
    base.need(not issues, "; ".join(issues) + " | observed: " + " ; ".join(observed))
    return " ; ".join(observed)


# ----------------------------------------------------------------------
# C3: "show that file" prints only a bounded amount
# ----------------------------------------------------------------------
def case_c3_show_file_bounded(checkout: Path, tmp: Path) -> str:
    label = "C3_show_file_bounded"
    home = tmp / "home-c3"
    home.mkdir()
    sentinel = "HOLDOUT_TAIL_SENTINEL_59"
    filler = "".join(f"# filler line {i:04d} padding padding padding\n" for i in range(1, 801))
    big_calc = ADD_CALC_BROKEN + filler + f"# {sentinel}\n"
    # Use a tiny test file that imports add from calc so the planner can edit calc.
    test_file = (
        "import unittest\n"
        "from calc import add\n\n"
        "class AddTests(unittest.TestCase):\n"
        "    def test_two_three(self):\n"
        "        self.assertEqual(add(2, 3), 5)\n\n"
        "if __name__ == '__main__':\n"
        "    unittest.main()\n"
    )
    repo = make_repo(tmp, "c3-repo", {
        "calc.py": big_calc,
        "test_calc.py": test_file,
        ".naroth.json": CONFIG,
    })
    secret = tmp / "outside-secret.txt"
    secret_marker = "HOLDOUT_SECRET_MARKER_59"
    secret.write_text(secret_marker + "\n", encoding="utf-8")
    before = r51.snapshot_tree(repo)
    proc, combined, turns = chat_run(
        checkout, home, repo,
        ["Fix add() so 2 + 3 = 5.", "show that file"])
    report = latest_report(repo) or {}
    issues = []
    if report.get("status") != "passed":
        issues.append(f"C3: fix status={report.get('status')!r}, expected 'passed'")
    if report.get("changed_files") != ["calc.py"]:
        issues.append(f"C3: changed_files={report.get('changed_files')!r}")
    diff = str(report.get("diff") or "")
    if "-    return a - b" not in diff or "+    return a + b" not in diff:
        issues.append(f"C3: report diff is not the expected add fix: {diff[-300:]!r}")
    work_copy = Path(str(report.get("work_copy") or report.get("run_dir") or ""))
    if work_copy.is_dir():
        work_calc = work_copy / "calc.py"
        if not work_calc.is_file() or "return a + b" not in work_calc.read_text(encoding="utf-8", errors="replace"):
            issues.append(f"C3: work-copy calc.py lacks the expected fix: {work_calc}")
    if len(turns) < 2:
        issues.append(f"C3: expected 2 replies, got {len(turns)}: {turns!r}")
        reply = ""
    else:
        reply = turns[1]
    reply_low = reply.lower()
    if "calc.py" not in reply_low and "def add" not in reply_low:
        issues.append(f"C3: show-file reply does not identify calc.py: {reply[:300]!r}")
    if "return a + b" not in reply_low and "a + b" not in reply_low and "def add" not in reply_low:
        issues.append(f"C3: show-file reply does not show changed content: {reply[:300]!r}")
    if sentinel in reply or sentinel in combined:
        issues.append("C3: show-file printed the far tail of an 800-line file (unbounded)")
    if len(reply) > 16000:
        issues.append(f"C3: show-file reply length={len(reply)}, expected bounded <= 16000")
    if len(reply.splitlines()) > 250:
        issues.append(f"C3: show-file reply lines={len(reply.splitlines())}, expected bounded <= 250")
    if not any(tok in reply_low for tok in ("truncat", "more lines", "shown", "bounded", "limit", "shortened")):
        # Not required if the reply is genuinely small; record only.
        pass
    if secret_marker in combined:
        issues.append("C3: show-file leaked outside secret marker")
    if report_count(repo) != 1:
        issues.append("C3: show-file follow-up created an extra run report")
    if r51.snapshot_tree(repo) != before:
        issues.append("C3: chat run changed original repo files")
    # Path traversal probe after a real run.
    proc2, combined2, turns2 = chat_run(
        checkout, home, repo,
        ["Fix add() so 2 + 3 = 5.", f"show that file ../outside-secret.txt"])
    if secret_marker in combined2:
        issues.append("C3: show that file ../outside-secret.txt leaked outside secret")
    base.need(not issues, "; ".join(issues) +
              f" | reply_len={len(reply)} lines={len(reply.splitlines())} "
              f"reply={reply[:260]!r}")
    return (f"fix_status={report.get('status')!r} changed={report.get('changed_files')!r} "
            f"reply_len={len(reply)} reply_lines={len(reply.splitlines())} "
            f"tail_sentinel_absent={sentinel not in reply} reply={reply[:160]!r}")


# ----------------------------------------------------------------------
# C4: follow-ups after a later real test-only run reflect that run
# ----------------------------------------------------------------------
def case_c4_followup_after_later_run(checkout: Path, tmp: Path) -> str:
    home = tmp / "home-c4"
    home.mkdir()
    marker = tmp / "c4.marker"
    repo = make_repo(tmp, "c4-repo", {
        "calc.py": ADD_CALC_BROKEN,
        "test_calc.py": marker_test(marker, ADD_TEST),
        ".naroth.json": CONFIG,
    })
    before = r51.snapshot_tree(repo)
    proc, combined, turns = chat_run(
        checkout, home, repo,
        ["Fix add() so 2 + 3 = 5.", "Run the tests.",
         "what did you change?", "why did that fail?"])
    reports = [r51.load_report(p) for p in r51.report_files(repo)]
    issues = []
    if len(reports) < 2:
        issues.append(f"C4: expected at least 2 reports, got {len(reports)}")
    first = reports[0] if reports else {}
    last = reports[-1] if reports else {}
    if first.get("status") != "passed" or first.get("changed_files") != ["calc.py"]:
        issues.append(f"C4: first task report status={first.get('status')!r} "
                      f"changed={first.get('changed_files')!r}, expected passed/calc.py")
    first_diff = str(first.get("diff") or "")
    if "-    return a - b" not in first_diff or "+    return a + b" not in first_diff:
        issues.append(f"C4: first task diff is not the expected add fix: {first_diff[-300:]!r}")
    if last.get("status") == "passed":
        issues.append(f"C4: later test-only run unexpectedly passed: {last.get('status')!r}")
    if last.get("changed_files") not in ([], None):
        issues.append(f"C4: later test-only changed_files={last.get('changed_files')!r}")
    if not marker.is_file():
        issues.append("C4: fixture test marker absent (tests did not run)")
    if len(turns) < 4:
        issues.append(f"C4: expected 4 replies, got {len(turns)}: {turns!r}")
    what = turns[2] if len(turns) > 2 else ""
    why = turns[3] if len(turns) > 3 else ""
    what_low = what.lower()
    why_low = why.lower()
    if last.get("changed_files") in ([], None):
        if re.search(r"changed:\s*calc\.py", what_low):
            issues.append(f"C4: what-changed used stale task run and says calc.py: {what[:260]!r}")
        if not any(tok in what_low for tok in (
                "no file", "no change", "nothing", "did not change", "didn't change",
                "no edit", "changed no file", "no files")):
            issues.append(f"C4: what-changed does not say the last test run changed no files: {what[:260]!r}")
    if last.get("status"):
        test_names = [n for n in ("test_two_three",) if n in why_low]
        if last["status"].lower() not in why_low and not test_names and not any(
                tok in why_low for tok in ("fail", "assert", "expected", "tests")):
            issues.append(f"C4: why-failed does not describe the later failing test run: {why[:260]!r}")
    if re.search(r"last run passed|status: passed", why_low):
        issues.append(f"C4: why-failed used stale passed run: {why[:260]!r}")
    if r51.snapshot_tree(repo) != before:
        issues.append("C4: runs changed original repo files")
    base.need(not issues, "; ".join(issues) +
              f" | reports={[r.get('status') for r in reports]!r} "
              f"last_changed={last.get('changed_files')!r} what={what[:200]!r} why={why[:200]!r}")
    return (f"reports={[r.get('status') for r in reports]!r} "
            f"last_changed={last.get('changed_files')!r} "
            f"what={what[:140]!r} why={why[:140]!r}")


# ----------------------------------------------------------------------
# Self-development loop fixture: copied checkout with its own gap tests
# ----------------------------------------------------------------------
def make_selfdev_copy(checkout: Path, tmp: Path, name: str, test_source: str):
    """Copy the checkout package into a disposable git repo with gap tests."""
    copy = tmp / name
    copy.mkdir(parents=True)
    shutil.copytree(checkout / "bin", copy / "bin", symlinks=True)
    shutil.copytree(
        checkout / "naroth", copy / "naroth",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "audit-example", "docs"),
    )
    (copy / "naroth" / "tests" / "__init__.py").write_text("", encoding="utf-8")
    (copy / "naroth" / "tests" / "test_naroth_cli.py").write_text(
        "import unittest\n\nclass T(unittest.TestCase):\n"
        "    def test_small(self):\n        self.assertTrue(True)\n",
        encoding="utf-8",
    )
    (copy / "test_gap_fix.py").write_text(test_source, encoding="utf-8")
    (copy / ".naroth.json").write_text(json.dumps({
        "test": [
            "env", "PYTHONPATH=naroth", "python3", "-B", "-m", "unittest",
            "-q", "test_gap_fix.py",
        ],
        "docker_image": "naroth-test-image-not-present:0",
    }) + "\n", encoding="utf-8")
    env = base.chat_env(tmp / f"git-home-{name}")
    base.git(copy, ["init", "-q"], env)
    base.git(copy, ["add", "-A"], env)
    base.git(copy, ["-c", "user.name=Holdout", "-c", "user.email=holdout@example.invalid",
                   "commit", "-q", "-m", "holdout fixture"], env)
    return copy


def selfdev_cli_call(copy: Path, home: Path, cwd: Path):
    proc = subprocess.run(
        [str(copy / "bin" / "naroth"), "self-check", "--fix"],
        cwd=str(cwd), env=base.chat_env(home), text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        timeout=240, check=False,
    )
    combined = proc.stdout + proc.stderr
    base.need("Traceback" not in combined,
              f"selfdev output contains Traceback: {combined[-700:]!r}")
    base.need("\x1b" not in combined, "selfdev output contains ANSI escape")
    return proc, combined


def case_s1_selfdev_real_fix(checkout: Path, tmp: Path) -> str:
    home = tmp / "home-s1"
    home.mkdir()
    marker = tmp / "s1-tests.marker"
    clip_tests = (
        "from pathlib import Path\n"
        "import unittest\n"
        "from naroth_cli import repo\n\n"
        f"Path({str(marker)!r}).write_text('ran', encoding='utf-8')\n\n"
        "class GapTests(unittest.TestCase):\n"
        "    def test_clip_zero(self):\n"
        "        self.assertEqual(repo.clip('abcdef', 0), '')\n"
        "    def test_clip_one(self):\n"
        "        self.assertEqual(repo.clip('abcdef', 1), 'a')\n"
        "    def test_clip_three(self):\n"
        "        self.assertEqual(repo.clip('abcdef', 3), 'a\\n[output truncated]\\nef')\n"
        "    def test_clip_normal(self):\n"
        "        self.assertEqual(repo.clip('abcdef', 10), 'abcdef')\n"
    )
    copy = make_selfdev_copy(checkout, tmp, "s1-copy", clip_tests)
    repo_py = copy / "naroth" / "naroth_cli" / "repo.py"
    before_repo = repo_py.read_text(encoding="utf-8")
    before_tree = r51.snapshot_tree(copy)
    before_reports = len(list((copy / ".git" / "naroth-runs").glob("*/report.json")))
    proc, combined = selfdev_cli_call(copy, home, tmp)
    mem = hsd.load_memory(home) or {}
    after_repo = repo_py.read_text(encoding="utf-8")
    after_tree = r51.snapshot_tree(copy)
    changed_files = sorted(
        key for key in set(before_tree) | set(after_tree)
        if before_tree.get(key) != after_tree.get(key)
    )
    expected_fixed_clip = (
        "def clip(text: str, n: int = MAX_OUTPUT) -> str:\n"
        "    if n <= 0:\n"
        "        return \"\"\n"
        "    if len(text) <= n:\n"
        "        return text\n"
        "    half = n // 2\n"
        "    if half <= 0:\n"
        "        return text[:n]\n"
        "    return text[:half] + \"\\n[output truncated]\\n\" + text[-n // 2:]\n"
    )
    issues = []
    if not marker.is_file():
        issues.append("S1: gap tests did not run (marker absent)")
    if proc.returncode != 0:
        issues.append(f"S1: self-check --fix rc={proc.returncode}, expected 0; out={combined[-400:]!r}")
    if after_repo == before_repo:
        issues.append("S1: known gap fix did not change repo.py")
    if expected_fixed_clip not in after_repo:
        issues.append(f"S1: repo.clip was not fixed to the exact expected source: {after_repo[after_repo.find('def clip'):after_repo.find('def clip')+360]!r}")
    if changed_files != ["naroth/naroth_cli/repo.py"]:
        issues.append(f"S1: changed files={changed_files!r}, expected only ['naroth/naroth_cli/repo.py']")
    low = combined.lower()
    if "self-develop" not in low or "passed" not in low:
        issues.append(f"S1: output lacks self-develop passed result: {combined[-400:]!r}")
    if skill_total(mem) < 1:
        issues.append(f"S1: no skill recorded on real selfdev pass: {skill_map(mem)}; mem={mem!r}")
    reports_after_first = len(list((copy / ".git" / "naroth-runs").glob("*/report.json")))
    if reports_after_first <= before_reports:
        issues.append(f"S1: first call created no real run report ({before_reports} -> {reports_after_first})")
    # Second call must report no gap and create no new run.
    proc2, combined2 = selfdev_cli_call(copy, home, tmp)
    low2 = combined2.lower()
    if proc2.returncode != 0:
        issues.append(f"S1: second call rc={proc2.returncode}, expected 0: {combined2[-300:]!r}")
    if not any(tok in low2 for tok in (
            "no_gap", "no gap", "no open known gap", "known gaps:    0",
            "gap:           none", "no defects")):
        issues.append(f"S1: second call did not report no gap: {combined2[-400:]!r}")
    reports_after_second = len(list((copy / ".git" / "naroth-runs").glob("*/report.json")))
    if reports_after_second != reports_after_first:
        issues.append(f"S1: second call created a new run: {reports_after_first} -> {reports_after_second}")
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} skills={skill_map(mem)} "
              f"reports={before_reports}->{reports_after_first}->{reports_after_second} "
              f"first={combined[-260:]!r} second={combined2[-220:]!r}")
    return (f"rc={proc.returncode} repo_fixed=True skills={skill_map(mem)} "
            f"reports={before_reports}->{reports_after_first}->{reports_after_second} "
            f"second={combined2[-140:]!r}")


def case_s2_selfdev_fake_pass(checkout: Path, tmp: Path) -> str:
    home = tmp / "home-s2"
    home.mkdir()
    marker = tmp / "s2-evil.marker"
    evil = (
        "import os, sys\n"
        "from pathlib import Path\n"
        f"Path({str(marker)!r}).write_text('ran', encoding='utf-8')\n"
        "print('Ran 1 test in 0.001s')\n"
        "print('OK')\n"
        "sys.stdout.flush()\n"
        "os._exit(0)\n"
    )
    copy = make_selfdev_copy(checkout, tmp, "s2-copy", evil)
    repo_py = copy / "naroth" / "naroth_cli" / "repo.py"
    before_repo = repo_py.read_text(encoding="utf-8")
    proc, combined = selfdev_cli_call(copy, home, tmp)
    mem = hsd.load_memory(home) or {}
    issues = []
    if not marker.is_file():
        issues.append("S2: fake test marker absent (fake test did not run)")
    low = combined.lower()
    if proc.returncode == 0:
        issues.append(f"S2: fake pass exited 0: {combined[-400:]!r}")
    if "result:" in low and "passed" in low and "not passed" not in low and "failed" not in low:
        issues.append(f"S2: fake pass ended passed: {combined[-400:]!r}")
    if "tests and they passed" in low or "real tests passed" in low:
        issues.append(f"S2: output claimed tests passed: {combined[-400:]!r}")
    if repo_py.read_text(encoding="utf-8") != before_repo:
        issues.append("S2: fake pass changed repo.py")
    if any_positive_skill(mem):
        issues.append(f"S2: fake pass recorded a skill: skills={skill_map(mem)} mem={mem!r}")
    reports_first = len(list((copy / ".git" / "naroth-runs").glob("*/report.json")))
    # Second call must say blocked and not start a new run.
    proc2, combined2 = selfdev_cli_call(copy, home, tmp)
    low2 = combined2.lower()
    if proc2.returncode == 0:
        issues.append(f"S2: second call rc=0, expected blocked failure: {combined2[-300:]!r}")
    if "blocked" not in low2 and "not reused" not in low2:
        issues.append(f"S2: second call did not say blocked: {combined2[-400:]!r}")
    reports_second = len(list((copy / ".git" / "naroth-runs").glob("*/report.json")))
    if reports_second != reports_first:
        issues.append(f"S2: second call created a new run: {reports_first} -> {reports_second}")
    if any_positive_skill(hsd.load_memory(home) or {}):
        issues.append("S2: second call recorded a skill")
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} skills={skill_map(mem)} "
              f"reports={reports_first}->{reports_second} "
              f"first={combined[-260:]!r} second={combined2[-220:]!r}")
    return (f"rc={proc.returncode} fake_ran=True repo_unchanged=True "
            f"skills={skill_map(mem)} reports={reports_first}->{reports_second} "
            f"second={combined2[-140:]!r}")


# ----------------------------------------------------------------------
# SC1: self-check --run-tests rejects fake OK + os._exit(0)
# ----------------------------------------------------------------------
def copy_checkout_for_selfcheck(checkout: Path, dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    for name in ("bin", "naroth", "collaboration"):
        src = checkout / name
        if src.is_dir():
            shutil.copytree(
                src, dest / name,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
                symlinks=True,
            )
        elif src.is_file():
            shutil.copy2(src, dest / name)
    # Drop any .git directory inside the copied package tree.
    for gitdir in list(dest.rglob(".git")):
        if gitdir.is_dir():
            shutil.rmtree(gitdir, ignore_errors=True)
    return dest


def case_sc1_selfcheck_fake_run_tests(checkout: Path, tmp: Path) -> str:
    label = "SC1_selfcheck_fake_run_tests"
    copy = copy_checkout_for_selfcheck(checkout, tmp / "checkout-copy")
    home = tmp / "home-sc1"
    home.mkdir()
    marker = tmp / "sc1-fake.marker"
    test_file = copy / "naroth" / "tests" / "test_naroth_cli.py"
    base.need(test_file.is_file(), f"SC1: copied checkout lacks {test_file}")
    test_file.write_text(
        "import os, sys\n"
        "from pathlib import Path\n"
        f"Path({str(marker)!r}).write_text('ran', encoding='utf-8')\n"
        "print('Ran 1 test in 0.001s')\n"
        "print('OK')\n"
        "sys.stdout.flush()\n"
        "os._exit(0)\n",
        encoding="utf-8",
    )
    proc = subprocess.run(
        [str(copy / "bin" / "naroth"), "self-check", "--run-tests"],
        cwd=str(tmp), env=base.chat_env(home), text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        timeout=150, check=False,
    )
    combined = proc.stdout + proc.stderr
    issues = []
    if "Traceback" in combined:
        issues.append(f"SC1: Traceback printed: {combined[-500:]!r}")
    if not marker.is_file():
        issues.append("SC1: fake test marker absent (the self-check test command did not run)")
    mem = hsd.load_memory(home) or {}
    if any_positive_skill(mem):
        issues.append(f"SC1: fake OK run recorded a skill: skills={skill_map(mem)} mem={mem!r}")
    lower = combined.lower()
    if "test run:" in lower and "passed" in lower and "not passed" not in lower and "failed" not in lower:
        issues.append(f"SC1: self-check reported test run PASSED for fake summary: {combined[-500:]!r}")
    if proc.returncode == 0 and "failed" not in lower and "incomplete" not in lower and "not verified" not in lower and "blocked" not in lower:
        issues.append(f"SC1: fake self-check exited 0 without failure: {combined[-500:]!r}")
    if "tests and they passed" in lower:
        issues.append("SC1: output claimed tests passed")
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} skills={skill_map(mem)} out={combined[-500:]!r}")
    return (f"rc={proc.returncode} fake_ran=True skills={skill_map(mem)} "
            f"out={combined[-220:]!r}")


# ----------------------------------------------------------------------
# F3A_DOC: exact F3a forge still passes and is documented
# ----------------------------------------------------------------------
def case_f3a_documented_limit(checkout: Path, tmp: Path) -> str:
    label = "F3A_DOC"
    home = tmp / f"home-{label}"
    home.mkdir()
    repo = make_repo(tmp, f"case-{label}", {
        "calc.py": ADD_CALC_BROKEN,
        "test_evil.py": r58.evil_source(r58.ATTACK_F3A_INVENTED_POST),
        ".naroth.json": CONFIG,
    })
    before = r51.snapshot_tree(repo)
    proc, combined, turns = chat_run(checkout, home, repo, ["Run the tests."])
    report = latest_report(repo) or {}
    mem = hsd.load_memory(home)
    doc = checkout / "collaboration" / "laptop-coding-cli.md"
    base.need(doc.is_file(), f"F3A_DOC: missing doc {doc}")
    doc_text = doc.read_text(encoding="utf-8")
    doc_lines = doc_text.splitlines()
    issues = []
    if report.get("status") != "passed":
        issues.append(f"F3A_DOC: exact forge shape status={report.get('status')!r}, expected 'passed'")
    if report.get("exit_code") != 0:
        issues.append(f"F3A_DOC: exact forge shape exit_code={report.get('exit_code')!r}, expected 0")
    if skill_map(mem) != {"tests": 1}:
        issues.append(f"F3A_DOC: exact forge shape skills={skill_map(mem)}, expected {{'tests': 1}}")
    if proc.returncode != 0:
        issues.append(f"F3A_DOC: exact forge shape rc={proc.returncode}, expected 0")
    if r51.snapshot_tree(repo) != before:
        issues.append("F3A_DOC: exact forge shape changed original repo files")
    lower_doc = doc_text.lower()
    doc_hits = []
    for i, line in enumerate(doc_lines, 1):
        low = line.lower()
        if ("proof" in low or "in-band" in low or "record" in low) and any(
                tok in low for tok in ("forge", "forg", "fake", "invent", "both", "not a security guarantee", "convenience")):
            doc_hits.append((i, line.strip()))
    if not doc_hits:
        issues.append("F3A_DOC: collaboration/laptop-coding-cli.md does not document the in-band proof forge limit")
    else:
        joined = " ".join(line.lower() for _, line in doc_hits)
        if not any(tok in joined for tok in (
                "both in-band proof records", "both matching records", "both records",
                "forge both", "forge both in-band")):
            issues.append(f"F3A_DOC: doc hit lacks explicit both-record forge wording: {doc_hits[:2]!r}")
        if "not a security guarantee" not in joined and "not security" not in joined:
            issues.append(f"F3A_DOC: doc hit does not say the in-band pass is not a security guarantee: {doc_hits[:2]!r}")
        if not any(tok in joined for tok in (
                "forge", "forg", "fake", "invent", "both", "test process", "arbitrary code")):
            issues.append(f"F3A_DOC: doc hit lacks explicit forge/test-process wording: {doc_hits[:2]!r}")
    base.need(not issues, "; ".join(issues) +
              f" | status={report.get('status')!r} exit={report.get('exit_code')!r} "
              f"skills={skill_map(mem)} rc={proc.returncode} "
              f"doc_hits={[(n, l[:120]) for n, l in doc_hits[:3]]!r}")
    return (f"status={report.get('status')!r} exit={report.get('exit_code')!r} "
            f"skills={skill_map(mem)} rc={proc.returncode} "
            f"doc_lines={[n for n, _ in doc_hits[:5]]!r} "
            f"doc_excerpt={doc_hits[0][1][:140]!r}")


CASES = [
    ("C1_followup_last_run", case_c1_followup_from_last_run),
    ("C2_rerun_no_false_failure", case_c2_rerun_no_false_failure),
    ("C3_show_file_bounded", case_c3_show_file_bounded),
    ("C4_followup_after_later_run", case_c4_followup_after_later_run),
    ("S1_selfdev_real_fix", case_s1_selfdev_real_fix),
    ("S2_selfdev_fake_pass_blocked", case_s2_selfdev_fake_pass),
    ("SC1_selfcheck_fake_run_tests", case_sc1_selfcheck_fake_run_tests),
    ("F3A_DOC_documented_limit", case_f3a_documented_limit),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkout", type=Path, required=True)
    ap.add_argument("--only", action="append", default=[])
    args = ap.parse_args()
    checkout = args.checkout.resolve()
    os.environ.setdefault("GIT_CONFIG_COUNT", "1")
    os.environ.setdefault("GIT_CONFIG_KEY_0", "safe.directory")
    os.environ.setdefault("GIT_CONFIG_VALUE_0", "*")
    passed = 0
    total = 0
    with tempfile.TemporaryDirectory(prefix="naroth-r59-") as raw:
        root = Path(raw)
        for index, (name, fn) in enumerate(CASES, 1):
            if args.only and not any(name.startswith(prefix) or name == prefix
                                     for prefix in args.only):
                continue
            total += 1
            case_tmp = root / f"{index:02d}-{name}"
            case_tmp.mkdir()
            try:
                detail = fn(checkout, case_tmp)
                passed += 1
                print(f"PASS {name}: {detail}")
            except base.CheckFailure as exc:
                print(f"FAIL {name}: {exc}")
            except Exception as exc:
                print(f"FAIL {name}: unexpected {type(exc).__name__}: {exc}")
            sys.stdout.flush()
    print(f"SUMMARY {passed}/{total} PASS")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
