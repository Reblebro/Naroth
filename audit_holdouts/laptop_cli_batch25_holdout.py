#!/usr/bin/env python3
"""Hidden holdout checks for CLI batch 25 opt-in /approve on|off.

Run from the audit workspace:

    python3 -B audit_holdouts/laptop_cli_batch25_holdout.py --checkout <path>

Checks use disposable repositories and never edit the checkout. The existing
81-case holdout is run separately as a regression check.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import laptop_cli_next_holdouts as base

TASK = "Fix the add function in calc.py so the tests pass."


def git_text(repo: Path, args: list[str], env: dict) -> str:
    proc = subprocess.run(
        ["git", *args], cwd=str(repo), env=env, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    return proc.stdout


def repo_state(repo: Path, env: dict) -> dict:
    return {
        "files": base.snapshot_files(repo),
        "head": git_text(repo, ["rev-parse", "HEAD"], env).strip(),
        "status": git_text(repo, ["status", "--porcelain=v1", "--untracked-files=all"], env),
    }


def make_repo(tmp: Path, home: Path, env: dict, name: str, correct: bool = False) -> Path:
    repo = home / name
    home.mkdir(parents=True, exist_ok=True)
    calc = "def add(a, b):\n    return a + b\n" if correct else "def add(a, b):\n    return a - b\n"
    test = (
        "import unittest\n"
        "from calc import add\n\n"
        "class AddTests(unittest.TestCase):\n"
        "    def test_two_three(self):\n"
        "        self.assertEqual(add(2, 3), 5)\n"
        "    def test_four_one(self):\n"
        "        self.assertEqual(add(4, 1), 5)\n\n"
        "if __name__ == '__main__':\n"
        "    unittest.main()\n"
    )
    base.init_repo(repo, base.fixture(calc, test), env)
    return repo


def approval_questions(out: str) -> list[str]:
    lines = []
    for line in out.splitlines():
        if "?" in line and re.search(
                r"(?i)(apply|approve|accept|use|change|patch|write|yes|no|repo)", line):
            lines.append(line)
    return lines


def check_clean(proc, label: str) -> str:
    out, _err = base.check_chat_clean(proc)
    base.need("\r" not in out, f"{label}: plain output contains carriage return")
    return out


def case_approve_yes_applies(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_repo(tmp, home, env, "approve-yes-repo")
    before = repo_state(repo, env)
    proc = base.run_chat(
        checkout, home, cwd,
        "/approve on\n" + TASK + "\ny\n/exit\n",
        ("--repo", str(repo), "--level", "Smart", "--allow-tests", "--apply-patch"),
    )
    out = check_clean(proc, "approve yes")
    base.need("unknown command" not in out.lower(), "/approve is still unknown")
    base.need(re.search(r"(?i)\bapprov", out) is not None,
              "/approve on gave no approval confirmation")
    qs = approval_questions(out)
    base.need(qs, f"approve-on task gave no yes/no approval question: {out[-800:]!r}")
    base.need("diff --git a/calc.py b/calc.py" in out,
              "approve prompt/preview lacks a unified diff header")
    base.need("-    return a - b" in out and "+    return a + b" in out,
              "approve preview lacks the task diff lines")
    calc = (repo / "calc.py").read_text(encoding="utf-8")
    after = repo_state(repo, env)
    base.need("return a + b" in calc and "return a - b" not in calc,
              f"approve yes did not apply the fix: {calc!r}")
    base.need(after["head"] == before["head"], "approve yes changed HEAD")
    base.need("calc.py" in after["status"] and after["status"].strip().startswith("M"),
              f"approve yes left unexpected git status: {after['status']!r}")
    return "PASS", "approve on shows preview/question and yes applies the patch"


def _cancel_case(checkout: Path, tmp: Path, label: str, inputs: str) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_repo(tmp, home, env, f"cancel-{label}-repo")
    before = repo_state(repo, env)
    proc = base.run_chat(
        checkout, home, cwd, inputs,
        ("--repo", str(repo), "--level", "Smart", "--allow-tests", "--apply-patch"),
    )
    out = check_clean(proc, f"cancel {label}")
    base.need("unknown command" not in out.lower(), f"{label}: /approve is still unknown")
    qs = approval_questions(out)
    base.need(qs, f"{label}: approve-on task gave no approval question: {out[-800:]!r}")
    after = repo_state(repo, env)
    base.need(before == after,
              f"{label}: cancelled task changed repo: before={before!r} after={after!r}")
    runs = repo / ".git" / "naroth-runs"
    leftovers = sorted(p.name for p in runs.iterdir()) if runs.is_dir() else []
    base.need(not leftovers,
              f"{label}: cancelled task left run directories behind: {leftovers!r}")
    return out, repo, env


def case_cancel_no(checkout: Path, tmp: Path) -> str:
    out, repo, _env = _cancel_case(
        checkout, tmp, "no", "/approve on\n" + TASK + "\nno\n/exit\n")
    base.need(re.search(r"(?i)(cancel|not applied|declin|skip|no\b)", out) is not None,
              "cancel-no gave no cancel/decline message")
    return "PASS", "approve on plus no cancels with no repo write"


def case_cancel_empty(checkout: Path, tmp: Path) -> str:
    _cancel_case(checkout, tmp, "empty", "/approve on\n" + TASK + "\n\n/exit\n")
    return "PASS", "approve on plus empty input cancels with no repo write"


def case_cancel_eof(checkout: Path, tmp: Path) -> str:
    _cancel_case(checkout, tmp, "eof", "/approve on\n" + TASK + "\n")
    return "PASS", "approve on plus end of input cancels with no repo write"


def case_no_edit_no_prompt(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_repo(tmp, home, env, "no-edit-repo", correct=True)
    before = repo_state(repo, env)
    proc = base.run_chat(
        checkout, home, cwd,
        "/approve on\n" + TASK + "\n/exit\n",
        ("--repo", str(repo), "--level", "Smart", "--allow-tests", "--apply-patch"),
    )
    out = check_clean(proc, "no-edit")
    base.need("unknown command" not in out.lower(), "/approve is still unknown")
    base.need("planner_failed" in out.lower() or "changed files: (none)" in out,
              f"no-edit task did not run as expected: {out[-800:]!r}")
    base.need(not approval_questions(out),
              f"no-edit task printed an approval prompt: {approval_questions(out)!r}")
    base.need("goodbye" in out.lower(),
              "no-edit session consumed /exit instead of running without a prompt")
    after = repo_state(repo, env)
    base.need(before == after, "no-edit task or approval path changed the repo")
    return "PASS", "no-edit task with approval on runs without a prompt or write"


def case_saved_restored_and_off(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo1 = make_repo(tmp, home, env, "restore-on-repo")
    proc1 = base.run_chat(
        checkout, home, cwd, "/help\n/approve on\n/exit\n",
        ("--repo", str(repo1), "--level", "Smart"),
    )
    out1 = check_clean(proc1, "approve on save")
    base.need("/approve" in out1, "/help does not list /approve")
    base.need("unknown command" not in out1.lower(), "/approve is still unknown")
    base.need(approval_questions(out1) == [], "setting approve on should not question")

    # New launch must restore approve on without sending the command again.
    proc2 = base.run_chat(
        checkout, home, cwd, TASK + "\ny\n/exit\n",
        ("--repo", str(repo1), "--level", "Smart", "--allow-tests", "--apply-patch"),
    )
    out2 = check_clean(proc2, "restore on")
    base.need(approval_questions(out2), "approval setting was not restored across launch")
    base.need("return a + b" in (repo1 / "calc.py").read_text(encoding="utf-8"),
              "restored approve on did not apply on yes")

    repo2 = make_repo(tmp, home, env, "restore-off-repo")
    proc3 = base.run_chat(
        checkout, home, cwd, "/approve off\n/exit\n",
        ("--repo", str(repo2), "--level", "Smart"),
    )
    out3 = check_clean(proc3, "approve off save")
    base.need("unknown command" not in out3.lower(), "/approve off is still unknown")
    before = repo_state(repo2, env)
    proc4 = base.run_chat(
        checkout, home, cwd, TASK + "\ny\n/exit\n",
        ("--repo", str(repo2), "--level", "Smart", "--allow-tests"),
    )
    out4 = check_clean(proc4, "restore off")
    base.need(not approval_questions(out4), "approve off was not restored across launch")
    after = repo_state(repo2, env)
    base.need(before == after, "approve off restored session wrote to the repo")
    return "PASS", "approve on/off saves and restores across launches"


def case_default_off(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_repo(tmp, home, env, "default-off-repo")
    before = repo_state(repo, env)
    proc = base.run_chat(
        checkout, home, cwd, TASK + "\n/exit\n",
        ("--repo", str(repo), "--level", "Smart", "--allow-tests"),
    )
    out = check_clean(proc, "default off")
    base.need(not approval_questions(out),
              f"default-off task printed an approval prompt: {approval_questions(out)!r}")
    base.need("goodbye" in out.lower(), "default-off session did not reach /exit normally")
    after = repo_state(repo, env)
    base.need(before == after, "default-off task wrote to the original repo")
    return "PASS", "approve defaults off and runs tasks without a prompt or write"


CASES = [
    ("B25_01_approve_yes_applies", case_approve_yes_applies),
    ("B25_02_approve_no_cancels", case_cancel_no),
    ("B25_03_approve_empty_cancels", case_cancel_empty),
    ("B25_04_approve_eof_cancels", case_cancel_eof),
    ("B25_05_no_edit_no_prompt", case_no_edit_no_prompt),
    ("B25_06_setting_saved_restored_off", case_saved_restored_and_off),
    ("B25_07_default_off", case_default_off),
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
    with tempfile.TemporaryDirectory(prefix="cli-batch25-holdout-") as temp:
        root = Path(temp)
        for index, (cid, func) in enumerate(CASES, 1):
            case_tmp = root / f"{index:02d}-{cid}"
            case_tmp.mkdir()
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
