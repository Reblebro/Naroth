#!/usr/bin/env python3
"""Hidden holdout checks for CLI batch 24 read-only /diff command.

Run from the audit workspace:

    python3 -B audit_holdouts/laptop_cli_batch24_holdout.py --checkout <path>

Checks use disposable repositories and never edit the checkout. The existing
81-case holdout is run separately as a regression check.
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

LEVELS = ("Simple", "Smart", "Super", "Ultra", "MAX")
PROMPT = "OMNIVARETH [{level}] > "
TASK = "Fix the add function in calc.py so the tests pass."


def git_text(repo: Path, args: list[str], env: dict) -> str:
    proc = subprocess.run(
        ["git", *args], cwd=str(repo), env=env, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    return proc.stdout


def repo_snapshot(repo: Path, env: dict) -> dict:
    files = base.snapshot_files(repo)
    head = git_text(repo, ["rev-parse", "HEAD"], env).strip()
    status = git_text(repo, ["status", "--porcelain=v1", "--untracked-files=all"], env)
    runs_dir = repo / ".git" / "naroth-runs"
    runs = sorted(p.name for p in runs_dir.iterdir()) if runs_dir.is_dir() else []
    return {"files": files, "head": head, "status": status, "runs": runs}


def segment(out: str, level: str, index: int) -> str:
    marker = PROMPT.format(level=level)
    parts = out.split(marker)
    base.need(len(parts) > index,
              f"{level}: missing command segment {index} (parts={len(parts)})")
    return parts[index]


def make_chat_repo(tmp: Path, home: Path, env: dict, name: str, correct: bool = False) -> Path:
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


def case_help_usage_line(checkout: Path, tmp: Path) -> str:
    for level in LEVELS:
        home = tmp / f"home-{level}"
        cwd = tmp / f"cwd-{level}"
        home.mkdir()
        cwd.mkdir()
        env = base.chat_env(home)
        repo = make_chat_repo(tmp, home, env, f"{level}-repo")
        proc = base.run_chat(
            checkout, home, cwd, "/help\n/exit\n",
            ("--repo", str(repo), "--level", level),
        )
        out, _err = base.check_chat_clean(proc)
        seg = segment(out, level, 1)
        diff_lines = [line for line in seg.splitlines() if "/diff" in line]
        base.need(diff_lines, f"{level}: /help has no /diff usage line: {seg[-600:]!r}")
        base.need(
            any(re.search(r"(?i)\b(last|task)\b", line) for line in diff_lines),
            f"{level}: /diff help line does not describe the last task: {diff_lines!r}",
        )
    return "PASS", "/help shows a /diff usage line in all five level voices"


def case_no_task_yet(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_chat_repo(tmp, home, env, "no-task-repo")
    before = repo_snapshot(repo, env)
    proc = base.run_chat(
        checkout, home, cwd, "/diff\n/exit\n",
        ("--repo", str(repo), "--level", "Smart"),
    )
    out, _err = base.check_chat_clean(proc)
    seg = segment(out, "Smart", 1)
    base.need("unknown command" not in seg.lower(),
              f"/diff is still unknown: {seg[-400:]!r}")
    base.need(
        re.search(r"(?i)(no (?:last )?task|yet|not run|no diff|nothing|has not run)", seg) is not None,
        f"no-task /diff gave no clear no-task message: {seg[-500:]!r}",
    )
    after = repo_snapshot(repo, env)
    base.need(before == after,
              f"/diff with no task changed the repo: before={before!r} after={after!r}")
    return "PASS", "no-task /diff explains there is no last task and leaves the repo untouched"


def case_real_task_diff(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_chat_repo(tmp, home, env, "task-repo")
    before = repo_snapshot(repo, env)
    proc = base.run_chat(
        checkout, home, cwd, TASK + "\n/diff\n/exit\n",
        ("--repo", str(repo), "--level", "Smart", "--allow-tests"),
    )
    out, _err = base.check_chat_clean(proc)
    task_seg = segment(out, "Smart", 1)
    diff_seg = segment(out, "Smart", 2)
    base.need("unknown command" not in diff_seg.lower(),
              f"/diff is still unknown: {diff_seg[-400:]!r}")
    base.need("changed files: calc.py" in task_seg and "status: passed" in task_seg,
              f"real task did not produce a passed fix: {task_seg[-600:]!r}")
    task_flat = " ".join(task_seg.split()).lower()
    base.need("usage" in task_flat,
              f"task report lacks the post-task usage line: {task_seg[-500:]!r}")
    for piece in ("files changed 1", "lines added 1", "lines removed 1",
                  "steps 1", "commands run 2"):
        base.need(piece in task_flat,
                  f"usage line lacks real value {piece!r}: {task_flat[-500:]!r}")
    base.need("-    return a - b" in diff_seg and "+    return a + b" in diff_seg,
              f"/diff did not show the last task change: {diff_seg[-800:]!r}")
    after = repo_snapshot(repo, env)
    base.need(before["files"] == after["files"] and before["head"] == after["head"]
              and before["status"] == after["status"],
              f"task or /diff changed the original repo: before={before!r} after={after!r}")
    base.need(len(before["runs"]) == 0 and len(after["runs"]) == 1,
              f"/diff created extra run directory: runs={after['runs']!r}")
    return "PASS", "real task /diff shows the edit and does not write to the original repo"


def case_no_change_task(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_chat_repo(tmp, home, env, "no-change-repo", correct=True)
    before = repo_snapshot(repo, env)
    proc = base.run_chat(
        checkout, home, cwd, TASK + "\n/diff\n/exit\n",
        ("--repo", str(repo), "--level", "Smart", "--allow-tests"),
    )
    out, _err = base.check_chat_clean(proc)
    task_seg = segment(out, "Smart", 1)
    diff_seg = segment(out, "Smart", 2)
    base.need("unknown command" not in diff_seg.lower(),
              f"/diff is still unknown: {diff_seg[-400:]!r}")
    base.need("changed files: (none)" in task_seg or "planner_failed" in task_seg.lower(),
              f"no-change task did not run as expected: {task_seg[-600:]!r}")
    task_flat = " ".join(task_seg.split()).lower()
    base.need("usage" in task_flat,
              f"no-change task report lacks the post-task usage line: {task_seg[-500:]!r}")
    for piece in ("files changed 0", "lines added 0", "lines removed 0",
                  "steps 0", "commands run 0"):
        base.need(piece in task_flat,
                  f"usage line lacks zero value {piece!r}: {task_flat[-500:]!r}")
    base.need(
        re.search(r"(?i)(no (?:changes|diff|edits|files)|nothing|empty|did not change|no patch)", diff_seg) is not None,
        f"no-change task /diff gave no clear empty-diff message: {diff_seg[-500:]!r}",
    )
    after = repo_snapshot(repo, env)
    base.need(before["files"] == after["files"] and before["head"] == after["head"]
              and before["status"] == after["status"],
              "no-change task or /diff changed the original repo")
    return "PASS", "task with no change gets a clear empty-diff reply"


def _run_diff_probe(checkout: Path, repo: Path, env: dict, tmp: Path) -> dict:
    probe = tmp / "b24_diff_probe.py"
    probe.write_text(base.block(
        '''
        import hashlib, io, json, subprocess, sys
        from pathlib import Path

        checkout_text, repo_text = sys.argv[1:3]
        sys.path.insert(0, str(Path(checkout_text) / "naroth"))
        from naroth_cli import chat

        repo = Path(repo_text)
        git_env = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "safe.directory",
                   "GIT_CONFIG_VALUE_0": "*", "PATH": "/usr/local/bin:/usr/bin:/bin"}

        def snap():
            files = {}
            for p in sorted(repo.rglob("*")):
                if p.is_file() and ".git" not in p.relative_to(repo).parts:
                    files[p.relative_to(repo).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
            head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(repo), env=git_env,
                                  text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout.strip()
            status = subprocess.run(["git", "status", "--porcelain=v1", "--untracked-files=all"],
                                    cwd=str(repo), env=git_env, text=True,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout
            runs_dir = repo / ".git" / "naroth-runs"
            runs = sorted(p.name for p in runs_dir.iterdir()) if runs_dir.is_dir() else []
            return {"files": files, "head": head, "status": status, "runs": runs}

        before = snap()
        lines = ["diff --git a/calc.py b/calc.py", "--- a/calc.py", "+++ b/calc.py",
                 "@@ -1,600 +1,600 @@"]
        lines += [f"-OLD-{i:03d}" for i in range(500)]
        lines += [f"+NEW-{i:03d}" for i in range(500)]
        big_diff = "\\n".join(lines) + "\\n"
        task = "Fix the add function in calc.py so the tests pass."
        report = {
            "status": "passed", "goal": task, "changed_files": ["calc.py"],
            "tests": {"runner": "unittest", "sandbox": "none",
                      "baseline": {"status": "failed"}, "after": {"status": "passed"}},
            "diff": big_diff, "planner": {"strategy": "example-repair", "steps": 1},
            "artifacts": {"changes_patch": "/tmp/b24.patch", "report": "/tmp/b24.json"},
            "steps": 1,
        }
        inputs = iter([task, "/diff", "/exit"])
        stream = io.StringIO()
        def feed(prompt):
            stream.write(prompt)
            return next(inputs)
        session = chat.ChatSession(
            repo=repo, level="Smart", plain=True, stream=stream,
            input_fn=feed,
            run_task_fn=lambda _repo, **_kwargs: dict(report),
        )
        rc = session.run()
        after = snap()
        print(json.dumps({"rc": rc, "out": stream.getvalue(), "before": before, "after": after}))
        ''',
    ), encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, "-B", str(probe), str(checkout), str(repo)],
        cwd=str(tmp), env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        timeout=90, check=False,
    )
    base.need(proc.returncode == 0,
              f"diff probe rc={proc.returncode} stderr={proc.stderr[-500:]!r}")
    try:
        return json.loads(proc.stdout.strip().splitlines()[-1])
    except Exception as exc:
        raise base.CheckFailure(f"diff probe output not JSON: {proc.stdout[-300:]!r} ({exc})")


def case_cut_diff_and_readonly(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    home.mkdir()
    env = base.chat_env(home)
    repo = make_chat_repo(tmp, home, env, "cut-repo")
    data = _run_diff_probe(checkout, repo, env, tmp)
    base.need(data.get("rc") == 0, f"probe session rc={data.get('rc')}")
    out = data.get("out", "")
    base.need("Traceback" not in out and "\x1b" not in out,
              "cut-diff session has Traceback or ANSI output")
    parts = out.split(PROMPT.format(level="Smart"))
    base.need(len(parts) > 2, f"cut-diff probe missing /diff segment: parts={len(parts)}")
    diff_seg = parts[2]
    base.need("unknown command" not in diff_seg.lower(),
              f"/diff is still unknown: {diff_seg[-400:]!r}")
    base.need("more lines not shown" in diff_seg.lower(),
              f"cut /diff lacks 'more lines not shown': {diff_seg[-700:]!r}")
    base.need("OLD-000" in diff_seg or "NEW-000" in diff_seg,
              f"cut /diff does not show the start of the diff: {diff_seg[:500]!r}")
    marker_lines = len(re.findall(r"(?:OLD|NEW)-\d{3}", diff_seg))
    base.need(1 <= marker_lines < 900,
              f"cut /diff did not truncate the 1000-line diff: marker_lines={marker_lines}")
    base.need(data.get("before") == data.get("after"),
              "/diff changed repo files, HEAD, status, or run directories")
    return "PASS", "cut /diff shows the warning line, hides the tail, and writes nothing"


def case_plain_repeated_diff(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_chat_repo(tmp, home, env, "repeat-repo")
    before = repo_snapshot(repo, env)
    proc = base.run_chat(
        checkout, home, cwd, TASK + "\n/diff\n/diff\n/exit\n",
        ("--repo", str(repo), "--level", "Smart", "--allow-tests"),
    )
    out, _err = base.check_chat_clean(proc)
    first = segment(out, "Smart", 2)
    second = segment(out, "Smart", 3)
    for label, seg in (("first", first), ("second", second)):
        base.need("unknown command" not in seg.lower(),
                  f"{label} /diff is still unknown: {seg[-400:]!r}")
        base.need("-    return a - b" in seg and "+    return a + b" in seg,
                  f"{label} /diff did not show the last task change")
    base.need(" ".join(first.split()) == " ".join(second.split()),
              "repeated /diff output changed between calls")
    after = repo_snapshot(repo, env)
    base.need(before["files"] == after["files"] and before["head"] == after["head"]
              and before["status"] == after["status"],
              "repeated /diff changed the original repo")
    base.need(len(after["runs"]) == 1,
              f"repeated /diff created extra run directories: {after['runs']!r}")
    return "PASS", "plain repeated /diff is stable and read-only"


CASES = [
    ("B24_01_help_diff_usage_all_levels", case_help_usage_line),
    ("B24_02_diff_no_task_yet", case_no_task_yet),
    ("B24_03_diff_after_real_task", case_real_task_diff),
    ("B24_04_diff_task_no_change", case_no_change_task),
    ("B24_05_diff_cut_and_readonly", case_cut_diff_and_readonly),
    ("B24_06_plain_repeated_diff_readonly", case_plain_repeated_diff),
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
    with tempfile.TemporaryDirectory(prefix="cli-batch24-holdout-") as temp:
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
