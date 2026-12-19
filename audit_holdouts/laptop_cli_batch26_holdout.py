#!/usr/bin/env python3
"""Hidden holdout checks for CLI batch 26 /compact.

Run from the audit workspace:

    python3 -B audit_holdouts/laptop_cli_batch26_holdout.py --checkout <path>

Checks use disposable repositories and never edit the checkout. All runs use
plain mode and piped stdin.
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
TASKS = "\n".join([TASK] * 8)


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


def make_repo(tmp: Path, home: Path, env: dict, name: str) -> Path:
    repo = home / name
    home.mkdir(parents=True, exist_ok=True)
    calc = "def add(a, b):\n    return a - b\n"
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


def check_clean(proc, label: str) -> str:
    out, _err = base.check_chat_clean(proc)
    base.need("\r" not in out, f"{label}: plain output contains carriage return")
    return out


def compact_lines(out: str) -> list[str]:
    lines = []
    for line in out.splitlines():
        if re.search(r"(?i)\b(compact|compacted|compaction|fold|folded|turns?|newest|kept)\b", line):
            lines.append(line)
    return lines


def compact_numbers(out: str) -> set[int]:
    nums: set[int] = set()
    for line in compact_lines(out):
        for match in re.findall(r"\b\d+\b", line):
            nums.add(int(match))
    return nums


def nothing_to_fold(out: str) -> bool:
    return bool(re.search(
        r"(?i)(nothing\s+to\s+(?:fold|compact)|no\s+(?:old\s+|older\s+)?turns|"
        r"no\s+older\s+turns|already\s+compact|not\s+enough\s+turns|no\s+turns\s+to)",
        out,
    ))


def case_help_status_and_nothing(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_repo(tmp, home, env, "compact-help-repo")
    before = repo_state(repo, env)
    proc = base.run_chat(
        checkout, home, cwd, "/help\n/status\n/compact\n/exit\n",
        ("--repo", str(repo), "--level", "Smart"),
    )
    out = check_clean(proc, "compact help/status/nothing")
    base.need("unknown command" not in out.lower(), "/compact is still unknown")
    base.need("/compact" in out, "/help does not list /compact")
    base.need(re.search(r"(?i)\b(turn|turns|compact|fold)\b", out) is not None,
              "/status or output has no turn/compact line")
    base.need(nothing_to_fold(out),
              f"fresh /compact gave no nothing-to-fold reply: {out[-800:]!r}")
    after = repo_state(repo, env)
    base.need(before == after, "fresh /compact changed the repo")
    runs = repo / ".git" / "naroth-runs"
    base.need(not runs.exists(), "fresh /compact created run storage")
    return "PASS", "/help lists /compact and fresh /compact gives nothing-to-fold without repo writes"


def case_compact_folds_and_keeps_newest(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_repo(tmp, home, env, "compact-fold-repo")
    before = repo_state(repo, env)
    proc = base.run_chat(
        checkout, home, cwd,
        TASKS + "\n/compact\n/status\n/exit\n",
        ("--repo", str(repo), "--level", "Smart", "--allow-tests"),
    )
    out = check_clean(proc, "compact fold")
    base.need("unknown command" not in out.lower(), "/compact is still unknown")
    lines = compact_lines(out)
    base.need(lines, f"compact/status produced no compact/turn lines: {out[-800:]!r}")
    nums = compact_numbers(out)
    base.need(2 in nums and 6 in nums,
              f"eight turns did not report 2 folded and 6 kept; numbers={sorted(nums)} lines={lines[:10]!r}")
    # Eight turns exceed the six-turn budget: two old turns fold, newest six stay whole.
    base.need(re.search(r"(?i)folded\s+2\s+(?:older\s+)?turns|folded\s+2\b", out),
              f"compact output has no folded-2 count: {lines[:10]!r}")
    base.need(re.search(r"(?i)(kept\s+(?:the\s+)?newest\s+6|newest\s+6\s+kept|kept\s+6\b)", out),
              f"compact output does not say the newest 6 turns are kept: {lines[:10]!r}")
    base.need(re.search(r"(?i)Summary:\s*folded\s+2\s+turns", out),
              f"compact output has no folded summary line: {lines[:12]!r}")
    base.need(re.search(r"(?i)context:\s*2\s+folded,\s*6\s+kept", out),
              f"compact output has no 2 folded / 6 kept context line: {lines[:12]!r}")
    base.need("turn budget target" in out.lower(),
              "compact output has no explicit six-turn budget target line")
    after = repo_state(repo, env)
    base.need(before == after, "compact changed repo files/HEAD/status")
    return "PASS", "eight turns fold two old turns with a count and keep the newest six whole"


def case_one_turn_nothing_to_fold(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_repo(tmp, home, env, "compact-one-repo")
    before = repo_state(repo, env)
    proc = base.run_chat(
        checkout, home, cwd,
        TASK + "\n/compact\n/exit\n",
        ("--repo", str(repo), "--level", "Smart", "--allow-tests"),
    )
    out = check_clean(proc, "compact one turn")
    base.need("unknown command" not in out.lower(), "/compact is still unknown")
    base.need(nothing_to_fold(out),
              f"one-turn /compact gave no nothing-to-fold reply: {out[-800:]!r}")
    after = repo_state(repo, env)
    base.need(before == after, "one-turn /compact changed the repo")
    return "PASS", "one-turn /compact takes the nothing-to-fold path"


def case_persists_across_relaunch(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_repo(tmp, home, env, "compact-persist-repo")
    before = repo_state(repo, env)
    proc1 = base.run_chat(
        checkout, home, cwd,
        TASKS + "\n/compact\n/status\n/exit\n",
        ("--repo", str(repo), "--level", "Smart", "--allow-tests"),
    )
    out1 = check_clean(proc1, "compact persist session 1")
    base.need(re.search(r"(?i)context:\s*2\s+folded,\s*6\s+kept", out1),
              f"session 1 compact/status lacks 2 folded, 6 kept: {compact_lines(out1)[:8]!r}")
    proc2 = base.run_chat(
        checkout, home, cwd,
        "/status\n/compact\n/status\n/exit\n",
        ("--repo", str(repo), "--level", "Smart"),
    )
    out2 = check_clean(proc2, "compact persist session 2")
    base.need("unknown command" not in out2.lower(), "/compact is still unknown")
    lines2 = compact_lines(out2)
    base.need(lines2, f"relaunch /status has no compact/turn line: {out2[-800:]!r}")
    base.need(re.search(r"(?i)Summary:\s*folded\s+2\s+turns", out2),
              f"relaunch did not restore the folded summary: {lines2[:10]!r}")
    base.need(re.search(r"(?i)context:\s*2\s+folded,\s*6\s+kept", out2),
              f"relaunch did not restore 2 folded / 6 kept counts: {lines2[:10]!r}")
    base.need(nothing_to_fold(out2),
              f"relaunch /compact with six kept turns did not say nothing to fold: {out2[-800:]!r}")
    after = repo_state(repo, env)
    base.need(before == after, "compact persistence changed the repo")
    return "PASS", "compact counts restore across relaunch, startup, and /status"


CASES = [
    ("B26_01_help_status_nothing", case_help_status_and_nothing),
    ("B26_02_compact_folds_newest", case_compact_folds_and_keeps_newest),
    ("B26_03_one_turn_nothing", case_one_turn_nothing_to_fold),
    ("B26_04_persists_relaunch", case_persists_across_relaunch),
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
    with tempfile.TemporaryDirectory(prefix="cli-batch26-holdout-") as temp:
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
