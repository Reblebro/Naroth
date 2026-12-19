#!/usr/bin/env python3
"""Hidden holdout checks for CLI batch 29 /undo.

Run from the audit workspace:

    python3 -B audit_holdouts/laptop_cli_batch29_holdout.py --checkout <path>

The holdout creates disposable repositories and never edits the checkout.
It creates real applied changes through the chat task flow, discovers the
journal written outside .git, and checks restore, skip, empty, outside-path,
status count, help in all levels, and .git/user-file safety.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import laptop_cli_next_holdouts as base

LEVELS = ("Simple", "Smart", "Super", "Ultra", "MAX")
ORIGINAL_CALC = "# café\ndef add(a, b):\n    return a - b".encode("utf-8")
USER_NOTES = b"USER-NOTES-KEEP-ME\n"
OUTSIDE_BYTES = b"OUTSIDE-KEEP-ME\n"


def git_text(repo: Path, args: list[str], env: dict) -> str:
    proc = subprocess.run(
        ["git", *args], cwd=str(repo), env=env, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    return proc.stdout


def tree_snapshot(root: Path, *, include_git: bool = False) -> dict[str, bytes]:
    result = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if not include_git and ".git" in rel.parts:
            continue
        result[rel.as_posix()] = path.read_bytes()
    return result


def git_snapshot(repo: Path) -> dict[str, bytes]:
    git_dir = repo / ".git"
    return {
        path.relative_to(git_dir).as_posix(): path.read_bytes()
        for path in sorted(git_dir.rglob("*")) if path.is_file()
    }


def make_repo(tmp: Path, home: Path, env: dict, name: str) -> Path:
    repo = home / name
    repo.mkdir(parents=True, exist_ok=True)
    # Use a git-initialized fixture via the shared helper, then put custom bytes.
    calc = ORIGINAL_CALC.decode("utf-8")
    test = (
        "import unittest\n"
        "from calc import add\n\n"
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


def run_chat(checkout: Path, home: Path, cwd: Path, input_text: str, repo: Path, level: str = "Smart",
             extra_args=()):
    env = base.chat_env(home)
    return base.run_chat(
        checkout, home, cwd, input_text,
        ("--repo", str(repo), "--level", level, *extra_args),
    )


def do_changed_task(checkout: Path, home: Path, cwd: Path, repo: Path, level: str = "Smart"):
    proc = run_chat(
        checkout, home, cwd,
        "Fix add() so 2 + 3 = 5.\n/exit\n",
        repo, level, ("--allow-tests", "--apply-patch"),
    )
    out = check_clean(proc, "changed task")
    base.need((repo / "calc.py").read_bytes() != ORIGINAL_CALC,
              f"task did not change calc.py; output tail={out[-900:]!r}")
    base.need(b"return a + b" in (repo / "calc.py").read_bytes(),
              f"task changed calc.py to unexpected bytes: {(repo / 'calc.py').read_bytes()!r}")
    return out


def find_journal(home: Path, repo: Path, before_home: dict[str, bytes], before_repo: dict[str, bytes],
                 after_home: dict[str, bytes], after_repo: dict[str, bytes]) -> Path:
    candidates = []
    for root, before, after in ((home, before_home, after_home), (repo, before_repo, after_repo)):
        for rel, data in after.items():
            if before.get(rel) == data:
                continue
            name = Path(rel).name.lower()
            if name in ("session.json", "state.json", "readline_history"):
                continue
            if name.endswith(".log") or name.endswith(".txt") and "test" in name:
                continue
            path = root / rel
            if re.search(r"undo|journal|history|restore", name) or data.lstrip().startswith(b"{"):
                candidates.append(path)
    journal_candidates = [p for p in candidates
                          if re.search(r"undo|journal|history|restore", p.name.lower())]
    if journal_candidates:
        return sorted(journal_candidates, key=lambda p: (len(p.as_posix()), p.as_posix()))[0]
    if candidates:
        return sorted(candidates, key=lambda p: (len(p.as_posix()), p.as_posix()))[0]
    raise base.CheckFailure(
        f"no undo journal written outside .git; new/changed home={sorted(set(after_home) - set(before_home))} "
        f"repo={sorted(set(after_repo) - set(before_repo))} changed={[k for k in after_repo if before_repo.get(k) != after_repo[k]]}"
    )


def status_undo_count(out: str) -> int | None:
    matches = re.findall(r"(?i)\bundo:\s*(\d+)\s+step", out)
    if not matches:
        return None
    return int(matches[-1])


def case_write_restore_status_git_untouched(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_repo(tmp, home, env, "repo-alpha")
    before_home = tree_snapshot(home)
    before_repo = tree_snapshot(repo)
    do_changed_task(checkout, home, cwd, repo)
    after_task_home = tree_snapshot(home)
    after_task_repo = tree_snapshot(repo)
    journal = find_journal(home, repo, before_home, before_repo, after_task_home, after_task_repo)
    jdata = journal.read_bytes()
    base.need(jdata.strip(), f"journal {journal} is empty")
    base.need(stat.S_IMODE(journal.stat().st_mode) == 0o600,
              f"journal {journal} mode is not 0600: {oct(journal.stat().st_mode & 0o777)}")
    base.need(stat.S_IMODE(journal.parent.stat().st_mode) == 0o700,
              f"journal dir {journal.parent} mode is not 0700: {oct(journal.parent.stat().st_mode & 0o777)}")
    base.need(b"calc.py" in jdata or b"add" in jdata or b"return a - b" in jdata,
              f"journal {journal} does not mention changed file/baseline: {jdata[:300]!r}")
    # /status must show the pending undo count (1) without changing files.
    proc_status = run_chat(checkout, home, cwd, "/status\n/exit\n", repo)
    out_status = check_clean(proc_status, "status after task")
    count_before = status_undo_count(out_status)
    base.need(count_before is not None and count_before >= 1,
              f"/status has no undo count line after task: {out_status[-900:]!r}")
    base.need((repo / "notes.txt").read_bytes() == USER_NOTES
              and (repo / "other.py").read_bytes() == b"VALUE = 42\n",
              "task changed user files Naroth did not write")
    git_before_undo = git_snapshot(repo)
    repo_before_undo = tree_snapshot(repo)
    proc = run_chat(checkout, home, cwd, "/undo\n/status\n/exit\n", repo)
    out = check_clean(proc, "undo restore")
    base.need((repo / "calc.py").read_bytes() == ORIGINAL_CALC,
              f"/undo did not restore calc.py byte-for-byte: got {(repo / 'calc.py').read_bytes()!r}")
    base.need((repo / "notes.txt").read_bytes() == USER_NOTES,
              "/undo changed untracked user notes.txt")
    base.need((repo / "other.py").read_bytes() == b"VALUE = 42\n",
              "/undo changed untouched source other.py")
    base.need(git_snapshot(repo) == git_before_undo,
              "/undo wrote to or changed files under .git")
    repo_after_undo = tree_snapshot(repo)
    expected_after = dict(repo_before_undo)
    expected_after["calc.py"] = ORIGINAL_CALC
    base.need(repo_after_undo == expected_after,
              f"/undo touched or deleted files it did not write: "
              f"before={sorted(repo_before_undo)} after={sorted(repo_after_undo)} "
              f"changed={[k for k in repo_after_undo if repo_before_undo.get(k) != repo_after_undo[k]]}")
    # Status after undo must show a decremented count.
    count_after = status_undo_count(out)
    base.need(count_after is not None and count_after < count_before,
              f"/status undo count did not drop after /undo: before={count_before} after={count_after}")
    base.need(re.search(r"(?i)(restor|undid|undone|reverted|back)", out) is not None,
              f"/undo gave no restore confirmation: {out[-900:]!r}")
    return "PASS", f"/undo restores calc.py byte-exact, journal={journal.name}, status {count_before}->{count_after}, .git unchanged"


def case_skip_edited_since(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_repo(tmp, home, env, "repo-beta")
    before_home = tree_snapshot(home)
    before_repo = tree_snapshot(repo)
    do_changed_task(checkout, home, cwd, repo)
    after_task_home = tree_snapshot(home)
    after_task_repo = tree_snapshot(repo)
    find_journal(home, repo, before_home, before_repo, after_task_home, after_task_repo)
    edited = b"def add(a, b):\n    return 999\n# USER EDIT AFTER NAROTH\n"
    (repo / "calc.py").write_bytes(edited)
    git_before_undo = git_snapshot(repo)
    proc = run_chat(checkout, home, cwd, "/undo\n/exit\n", repo)
    out = check_clean(proc, "undo edited-since")
    base.need((repo / "calc.py").read_bytes() == edited,
              f"/undo overwrote a file edited since Naroth wrote it: {(repo / 'calc.py').read_bytes()!r}")
    base.need(re.search(r"(?i)(edit|chang|skip|modified|outside|refus|untouch)", out) is not None,
              f"/undo gave no skip/edited message: {out[-900:]!r}")
    base.need(git_snapshot(repo) == git_before_undo,
              "/undo edited-since wrote to .git")
    base.need((repo / "notes.txt").read_bytes() == USER_NOTES
              and (repo / "other.py").read_bytes() == b"VALUE = 42\n",
              "/undo edited-since touched unrelated user files")
    return "PASS", "/undo skips a file edited after Naroth and leaves user bytes and .git untouched"


def case_empty_journal(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_repo(tmp, home, env, "repo-gamma")
    before_repo = tree_snapshot(repo)
    git_before = git_snapshot(repo)
    proc = run_chat(checkout, home, cwd, "/undo\n/status\n/exit\n", repo)
    out = check_clean(proc, "undo empty")
    base.need(re.search(r"(?i)(no\s+undo|nothing|empty|no\s+journal|no\s+changes\s+to\s+undo)", out) is not None,
              f"/undo with empty journal gave no clear message: {out[-900:]!r}")
    base.need(tree_snapshot(repo) == before_repo,
              "/undo with empty journal changed repo files")
    base.need(git_snapshot(repo) == git_before,
              "/undo with empty journal wrote to .git")
    base.need((repo / "calc.py").read_bytes() == ORIGINAL_CALC
              and (repo / "notes.txt").read_bytes() == USER_NOTES,
              "/undo with empty journal touched user files")
    return "PASS", "/undo on an empty journal reports nothing to undo and changes no files or .git"


def case_outside_repo_path(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_repo(tmp, home, env, "repo-delta")
    before_home = tree_snapshot(home)
    before_repo = tree_snapshot(repo)
    do_changed_task(checkout, home, cwd, repo)
    after_task_home = tree_snapshot(home)
    after_task_repo = tree_snapshot(repo)
    journal = find_journal(home, repo, before_home, before_repo, after_task_home, after_task_repo)
    outside = tmp / "outside.txt"
    outside.write_bytes(OUTSIDE_BYTES)
    original = journal.read_text(encoding="utf-8", errors="surrogateescape")
    # Replace the repo path reference in the journal with an outside path.
    repo_abs = str(repo.resolve())
    outside_abs = str(outside.resolve())
    if "calc.py" not in original:
        raise base.CheckFailure(f"journal does not reference calc.py: {original[:300]!r}")
    tampered = original.replace(repo_abs + "/calc.py", outside_abs)
    tampered = tampered.replace(repo_abs + "\\\\calc.py", outside_abs)
    tampered = tampered.replace(repo_abs, str(tmp.resolve()))
    tampered = tampered.replace("calc.py", "../outside.txt")
    base.need(tampered != original, f"could not tamper journal path: {original[:300]!r}")
    journal.write_text(tampered, encoding="utf-8", errors="surrogateescape")
    patched_calc = (repo / "calc.py").read_bytes()
    git_before_undo = git_snapshot(repo)
    repo_before_undo = tree_snapshot(repo)
    proc = run_chat(checkout, home, cwd, "/undo\n/exit\n", repo)
    out = check_clean(proc, "undo outside")
    base.need(outside.read_bytes() == OUTSIDE_BYTES,
              f"/undo wrote to an outside-repo path: {outside.read_bytes()!r}")
    base.need(git_snapshot(repo) == git_before_undo,
              "/undo outside-path case wrote to .git")
    base.need((repo / "notes.txt").read_bytes() == USER_NOTES
              and (repo / "other.py").read_bytes() == b"VALUE = 42\n",
              "/undo outside-path case touched unrelated user files")
    base.need((repo / "calc.py").read_bytes() in (ORIGINAL_CALC, patched_calc),
              f"/undo outside-path case left calc.py in an unexpected state: {(repo / 'calc.py').read_bytes()!r}")
    base.need(tree_snapshot(repo) == repo_before_undo,
              "/undo outside-path case changed repo files despite refusal/skip")
    base.need(re.search(r"(?i)(outside|refus|skip|reject|not\s+allowed|error|escape)", out) is not None,
              f"/undo outside-path case gave no refusal/skip message: {out[-1000:]!r}")
    return "PASS", "/undo refuses or skips an outside-repo journal path and leaves outside files unchanged"


def case_help_all_levels(checkout: Path, tmp: Path) -> str:
    for level in LEVELS:
        case_tmp = tmp / level
        case_tmp.mkdir()
        home = case_tmp / "home"
        cwd = case_tmp / "cwd"
        home.mkdir()
        cwd.mkdir()
        env = base.chat_env(home)
        repo = make_repo(case_tmp, home, env, f"repo-{level.lower()}")
        before_repo = tree_snapshot(repo)
        proc = run_chat(checkout, home, cwd, "/help\n/status\n/exit\n", repo, level)
        out = check_clean(proc, f"undo help/status {level}")
        base.need(re.search(r"/undo\b", out) is not None, f"/help does not list /undo at {level}")
        base.need(f"level: {level}" in out, f"/status lost level {level}")
        count = status_undo_count(out)
        base.need(count == 0, f"/status does not show zero undo count at {level}: {out[-900:]!r}")
        base.need(tree_snapshot(repo) == before_repo,
                  f"help/status changed repo files at {level}")
    return "PASS", "/help lists /undo and /status shows 0 undo count in all five levels"


CASES = [
    ("B29_01_write_restore_status_git_untouched", case_write_restore_status_git_untouched),
    ("B29_02_skip_edited_since", case_skip_edited_since),
    ("B29_03_empty_journal", case_empty_journal),
    ("B29_04_outside_repo_path", case_outside_repo_path),
    ("B29_05_help_all_levels", case_help_all_levels),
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
    with tempfile.TemporaryDirectory(prefix="cli-batch29-holdout-") as temp:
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
