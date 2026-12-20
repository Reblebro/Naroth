#!/usr/bin/env python3
"""Hidden holdout checks for CLI batch 31 /diff path, stat, refusals, undo/redo.

Run from the audit workspace:

    python3 -B audit_holdouts/laptop_cli_batch31_holdout.py --checkout <path>

Checks use disposable repositories and never edit the checkout. It checks
/diff, /diff <path>, /diff --stat, refusals for bad diff requests, and that
/diff output is the same after /undo then /redo.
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

LEVELS = ("Simple", "Smart", "Super", "Ultra", "MAX")
PROMPT = "OMNIVARETH [{level}] > "
ORIGINAL_CALC = b"# caf\xc3\xa9\ndef add(a, b):\n    return a - b"
USER_NOTES = b"USER-NOTES-KEEP-ME\n"
OUTSIDE_BYTES = b"SECRET-OUTSIDE-DIFF-MUST-NOT-LEAK\n"
TASK = "Fix add() so 2 + 3 = 5."


def git_text(repo: Path, args: list[str], env: dict) -> str:
    proc = subprocess.run(["git", *args], cwd=str(repo), env=env, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    return proc.stdout


def tree_snapshot(root: Path) -> dict[str, bytes]:
    result = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if ".git" in rel.parts:
            continue
        result[rel.as_posix()] = path.read_bytes()
    return result


def git_snapshot(repo: Path) -> dict[str, bytes]:
    git_dir = repo / ".git"
    return {path.relative_to(git_dir).as_posix(): path.read_bytes()
            for path in sorted(git_dir.rglob("*")) if path.is_file()}


def make_repo(tmp: Path, home: Path, env: dict, name: str) -> Path:
    repo = home / name
    home.mkdir(parents=True, exist_ok=True)
    calc = ORIGINAL_CALC.decode("utf-8")
    test = (
        "import unittest\nfrom calc import add\n\n"
        "class AddTests(unittest.TestCase):\n"
        "    def test_add(self):\n"
        "        self.assertEqual(add(2, 3), 5)\n"
    )
    base.init_repo(repo, base.fixture(calc, test), env)
    (repo / "calc.py").write_bytes(ORIGINAL_CALC)
    (repo / "notes.txt").write_bytes(USER_NOTES)
    (repo / "other.py").write_bytes(b"VALUE = 42\n")
    git_text(repo, ["add", "calc.py", "notes.txt", "other.py"], env)
    git_text(repo, ["-c", "user.name=Audit", "-c", "user.email=audit@example.invalid",
                    "commit", "-q", "-m", "audit custom fixture"], env)
    return repo


def check_clean(proc, label: str) -> str:
    out, _err = base.check_chat_clean(proc)
    base.need("\r" not in out, f"{label}: plain output contains carriage return")
    return out


def run_chat(checkout: Path, home: Path, cwd: Path, input_text: str, repo: Path,
             level: str = "Smart", extra_args=()):
    env = base.chat_env(home)
    return base.run_chat(checkout, home, cwd, input_text,
                         ("--repo", str(repo), "--level", level, *extra_args))


def segments(out: str, level: str = "Smart"):
    return out.split(PROMPT.format(level=level))


def do_task_segment(checkout: Path, home: Path, cwd: Path, repo: Path):
    proc = run_chat(
        checkout, home, cwd,
        TASK + "\n/diff\n/diff calc.py\n/diff --stat\n/exit\n",
        repo, "Smart", ("--allow-tests", "--apply-patch"),
    )
    out = check_clean(proc, "task and diff")
    parts = segments(out)
    base.need(len(parts) >= 5, f"missing task/diff segments: parts={len(parts)}")
    task_seg, diff_seg, path_seg, stat_seg = parts[1], parts[2], parts[3], parts[4]
    base.need("changed files: calc.py" in task_seg and "status: passed" in task_seg,
              f"changed task did not pass: {task_seg[-800:]!r}")
    base.need((repo / "calc.py").read_bytes() != ORIGINAL_CALC,
              "task did not change calc.py")
    base.need(b"return a + b" in (repo / "calc.py").read_bytes(),
              f"task made unexpected calc.py: {(repo / 'calc.py').read_bytes()!r}")
    return out, task_seg, diff_seg, path_seg, stat_seg


def case_diff_path_stat(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_repo(tmp, home, env, "repo-diff")
    _, _task, diff_seg, path_seg, stat_seg = do_task_segment(checkout, home, cwd, repo)
    for label, seg in (("/diff", diff_seg), ("/diff calc.py", path_seg)):
        base.need("unknown command" not in seg.lower(),
                  f"{label} is still unknown: {seg[-500:]!r}")
        base.need("-    return a - b" in seg and "+    return a + b" in seg,
                  f"{label} did not show the calc.py change: {seg[-800:]!r}")
        base.need("Traceback" not in seg and "\x1b" not in seg,
                  f"{label} has Traceback or ANSI output: {seg[-400:]!r}")
    base.need("unknown command" not in stat_seg.lower(),
              f"/diff --stat is still unknown: {stat_seg[-500:]!r}")
    base.need("calc.py" in stat_seg,
              f"/diff --stat does not name calc.py: {stat_seg[-700:]!r}")
    base.need(re.search(r"(?i)(insert|delet|changed|\+\d+|-\d+|\|\s*\d+)", stat_seg) is not None,
              f"/diff --stat has no change summary: {stat_seg[-700:]!r}")
    base.need("@@ " not in stat_seg and "-    return a - b" not in stat_seg
              and "+    return a + b" not in stat_seg,
              f"/diff --stat printed the raw patch body: {stat_seg[-700:]!r}")
    base.need("Traceback" not in stat_seg and "\x1b" not in stat_seg,
              f"/diff --stat has Traceback or ANSI output: {stat_seg[-400:]!r}")
    base.need((repo / "notes.txt").read_bytes() == USER_NOTES
              and (repo / "other.py").read_bytes() == b"VALUE = 42\n",
              "diff command changed unrelated files")
    return "PASS", "/diff and /diff calc.py show the patch; /diff --stat shows a summary"


def case_refusals(checkout: Path, tmp: Path) -> str:
    # No task yet: /diff and /diff <path> refuse clearly.
    home0 = tmp / "home0"
    cwd0 = tmp / "cwd0"
    home0.mkdir()
    cwd0.mkdir()
    env0 = base.chat_env(home0)
    repo0 = make_repo(tmp, home0, env0, "repo-refuse-notask")
    before0 = tree_snapshot(repo0)
    git_before0 = git_snapshot(repo0)
    out0 = check_clean(run_chat(checkout, home0, cwd0,
                                "/diff\n/diff calc.py\n/diff --stat\n/exit\n",
                                repo0), "no-task diff")
    parts0 = segments(out0)
    base.need(len(parts0) >= 5, f"missing no-task diff segments: parts={len(parts0)}")
    for idx, label in ((2, "/diff"), (3, "/diff calc.py"), (4, "/diff --stat")):
        seg = parts0[idx]
        base.need("unknown command" not in seg.lower(),
                  f"no-task {label} says unknown command: {seg[-400:]!r}")
        base.need(re.search(r"(?i)(no (?:last )?task|nothing|yet|not run|no changes|empty|refus)", seg) is not None,
                  f"no-task {label} gave no clear refusal: {seg[-400:]!r}")
        base.need("Traceback" not in seg and "\x1b" not in seg,
                  f"no-task {label} has Traceback or ANSI: {seg[-300:]!r}")
    base.need(tree_snapshot(repo0) == before0 and git_snapshot(repo0) == git_before0,
              "no-task /diff changed the repo or .git")

    # After a real task: outside, absolute, unknown option, and too-many-path requests.
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_repo(tmp, home, env, "repo-refuse")
    outside = tmp / "outside.txt"
    outside.write_bytes(OUTSIDE_BYTES)
    proc = run_chat(
        checkout, home, cwd,
        TASK + "\n/diff ../outside.txt\n/diff /etc/passwd\n/diff --bogus\n"
        "/diff calc.py notes.txt\n/diff\n/exit\n",
        repo, "Smart", ("--allow-tests", "--apply-patch"),
    )
    out = check_clean(proc, "refusal sequence")
    parts = segments(out)
    base.need(len(parts) >= 8, f"missing refusal segments: parts={len(parts)}")
    refusals = {
        "outside": parts[3],
        "absolute": parts[4],
        "bad-option": parts[5],
        "too-many": parts[6],
    }
    for label, seg in refusals.items():
        base.need("unknown command" not in seg.lower(),
                  f"{label} diff says unknown command: {seg[-400:]!r}")
        base.need("Traceback" not in seg and "\x1b" not in seg,
                  f"{label} diff has Traceback or ANSI: {seg[-300:]!r}")
        base.need(re.search(r"(?i)(outside|absolute|invalid|unknown|option|flag|usage|refus|only one|one path|path|not allowed|escape|unsafe|no changes)", seg) is not None,
                  f"{label} diff gave no clear refusal: {seg[-500:]!r}")
    base.need("SECRET-OUTSIDE-DIFF-MUST-NOT-LEAK" not in out,
              "outside-file content leaked into diff output")
    base.need((repo / "calc.py").read_bytes() != ORIGINAL_CALC
              and b"return a + b" in (repo / "calc.py").read_bytes(),
              "refusals changed the task result")
    # A valid /diff after refusals still shows the task diff.
    base.need("-    return a - b" in parts[7] and "+    return a + b" in parts[7],
              f"valid /diff after refusals lost the task diff: {parts[7][-600:]!r}")
    base.need((repo / "notes.txt").read_bytes() == USER_NOTES
              and (repo / "other.py").read_bytes() == b"VALUE = 42\n",
              "diff refusals changed unrelated files")
    return "PASS", "no-task, outside, absolute, unknown-option, and too-many-path diff requests refuse cleanly"


def case_same_diff_after_undo_redo(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_repo(tmp, home, env, "repo-cycle")
    proc = run_chat(
        checkout, home, cwd,
        TASK + "\n/diff\n/diff calc.py\n/diff --stat\n/undo\n/diff\n/redo\n"
        "/diff\n/diff calc.py\n/diff --stat\n/exit\n",
        repo, "Smart", ("--allow-tests", "--apply-patch"),
    )
    out = check_clean(proc, "undo redo diff cycle")
    parts = segments(out)
    base.need(len(parts) >= 11,
              f"missing undo/redo diff segments: parts={len(parts)}; tail={out[-1200:]!r}")
    task = parts[1]
    before_diff, before_path, before_stat = parts[2], parts[3], parts[4]
    undo_seg = parts[5]
    after_undo_diff = parts[6]
    redo_seg = parts[7]
    after_diff, after_path, after_stat = parts[8], parts[9], parts[10]
    base.need("changed files: calc.py" in task,
              f"task did not change calc.py: {task[-600:]!r}")
    base.need("-    return a - b" in before_diff and "+    return a + b" in before_diff,
              f"initial /diff lacks the task patch: {before_diff[-600:]!r}")
    base.need("-    return a - b" in after_diff and "+    return a + b" in after_diff,
              f"post-redo /diff lacks the task patch: {after_diff[-600:]!r}")
    base.need((repo / "calc.py").read_bytes() != ORIGINAL_CALC
              and b"return a + b" in (repo / "calc.py").read_bytes(),
              "redo did not restore the patched calc.py")
    base.need(re.search(r"(?i)(undo|restor|step)", undo_seg) is not None,
              f"/undo gave no clear response: {undo_seg[-500:]!r}")
    base.need(re.search(r"(?i)(redo|redid|restor|back|step)", redo_seg) is not None,
              f"/redo gave no clear response: {redo_seg[-500:]!r}")
    for label, seg in (("after-undo", after_undo_diff), ("after-redo", after_diff),
                       ("after-redo-path", after_path), ("after-redo-stat", after_stat)):
        base.need("unknown command" not in seg.lower(),
                  f"{label} /diff says unknown command: {seg[-400:]!r}")
        base.need("Traceback" not in seg and "\x1b" not in seg,
                  f"{label} /diff has Traceback or ANSI: {seg[-300:]!r}")
    # Same diff after undo then redo (normalize whitespace only).
    def norm(text):
        return " ".join(text.split())
    base.need(norm(after_diff) == norm(before_diff),
              f"diff changed after undo/redo: before={norm(before_diff)!r} after={norm(after_diff)!r}")
    base.need(norm(after_path) == norm(before_path),
              f"path diff changed after undo/redo: before={norm(before_path)!r} after={norm(after_path)!r}")
    base.need(norm(after_stat) == norm(before_stat),
              f"stat diff changed after undo/redo: before={norm(before_stat)!r} after={norm(after_stat)!r}")
    base.need((repo / "notes.txt").read_bytes() == USER_NOTES
              and (repo / "other.py").read_bytes() == b"VALUE = 42\n",
              "undo/redo diff cycle changed unrelated files")
    return "PASS", "same /diff, /diff path, and /diff --stat after undo then redo"


CASES = [
    ("B31_01_diff_path_and_stat", case_diff_path_stat),
    ("B31_02_diff_refusals", case_refusals),
    ("B31_03_same_diff_after_undo_redo", case_same_diff_after_undo_redo),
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
    with tempfile.TemporaryDirectory(prefix="cli-batch31-holdout-") as temp:
        root = Path(temp)
        for index, (cid, func) in enumerate(CASES, 1):
            case_tmp = root / f"case-{index:02d}"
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
