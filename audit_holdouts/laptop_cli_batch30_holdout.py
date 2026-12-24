#!/usr/bin/env python3
"""Hidden holdout checks for CLI batch 30 /redo.

Run from the audit workspace:

    python3 -B audit_holdouts/laptop_cli_batch30_holdout.py --checkout <path>

The holdout creates disposable repositories and never edits the checkout.
It checks byte-exact redo, refusal cases (nothing to redo, repo moved past,
outside-repo path), the undo/redo chain, bounded history, both /status
counts, and /help in all five levels.
"""
from __future__ import annotations

import argparse
import os
import re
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
HISTORY_PROBE_TASKS = 12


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


def run_chat(checkout: Path, home: Path, cwd: Path, input_text: str, repo: Path,
             level: str = "Smart", extra_args=()):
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


def status_counts(out: str) -> tuple[int | None, int | None]:
    undo_matches = re.findall(r"(?i)\bundo:\s*(\d+)(?:\s+step)?", out)
    redo_matches = re.findall(r"(?i)\bredo:\s*(\d+)(?:\s+step)?", out)
    undo = int(undo_matches[-1]) if undo_matches else None
    redo = int(redo_matches[-1]) if redo_matches else None
    return undo, redo


def require_counts(out: str, label: str, *, undo: int | None = None,
                   redo: int | None = None) -> tuple[int, int]:
    u, r = status_counts(out)
    base.need(u is not None and r is not None,
              f"{label}: /status does not show both undo and redo counts: {out[-1000:]!r}")
    if undo is not None:
        base.need(u == undo, f"{label}: undo count {u} != expected {undo}: {out[-900:]!r}")
    if redo is not None:
        base.need(r == redo, f"{label}: redo count {r} != expected {redo}: {out[-900:]!r}")
    return u, r


def status_command(checkout: Path, home: Path, cwd: Path, repo: Path,
                   command: str = "/status") -> str:
    proc = run_chat(checkout, home, cwd, f"{command}\n/exit\n", repo)
    return check_clean(proc, f"command {command}")


def state_command(checkout: Path, home: Path, cwd: Path, repo: Path, command: str) -> str:
    proc = run_chat(checkout, home, cwd, f"{command}\n/status\n/exit\n", repo)
    return check_clean(proc, f"command {command}")


def require_untouched(repo: Path, label: str, *, git_before: dict,
                      calc_expected: bytes | None = None) -> None:
    base.need((repo / "notes.txt").read_bytes() == USER_NOTES,
              f"{label}: changed unrelated notes.txt")
    base.need((repo / "other.py").read_bytes() == b"VALUE = 42\n",
              f"{label}: changed unrelated other.py")
    base.need(git_snapshot(repo) == git_before, f"{label}: changed files under .git")
    if calc_expected is not None:
        base.need((repo / "calc.py").read_bytes() == calc_expected,
                  f"{label}: calc.py bytes changed unexpectedly: "
                  f"{(repo / 'calc.py').read_bytes()!r}")


def find_journals(home: Path) -> list[Path]:
    root = home / ".naroth"
    if not root.is_dir():
        return []
    found = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        name = path.name.lower()
        if name in ("session.json", "state.json", "readline_history"):
            continue
        if name.endswith(".log") or (name.endswith(".txt") and "test" in name):
            continue
        if re.search(r"undo|redo|journal|history|restore", name) or name.endswith(".json"):
            found.append(path)
    return found


def case_byte_exact_redo_and_counts(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_repo(tmp, home, env, "repo-alpha")
    before = tree_snapshot(repo)
    out = status_command(checkout, home, cwd, repo)
    require_counts(out, "initial status", undo=0, redo=0)
    do_changed_task(checkout, home, cwd, repo)
    patched = (repo / "calc.py").read_bytes()
    base.need(patched != ORIGINAL_CALC, "task did not produce patched bytes")
    git_before = git_snapshot(repo)
    out = status_command(checkout, home, cwd, repo)
    u_after_task, r_after_task = require_counts(out, "status after task", redo=0)
    base.need(u_after_task >= 1, f"undo count did not rise after task: {u_after_task}")
    require_untouched(repo, "after task", git_before=git_before)
    out = state_command(checkout, home, cwd, repo, "/undo")
    out_copy = out
    base.need((repo / "calc.py").read_bytes() == ORIGINAL_CALC,
              f"/undo did not restore original bytes: {(repo / 'calc.py').read_bytes()!r}")
    u_after_undo, r_after_undo = require_counts(out_copy, "status after undo")
    base.need(u_after_undo < u_after_task,
              f"undo count did not drop after /undo: {u_after_task}->{u_after_undo}")
    base.need(r_after_undo >= 1, f"redo count did not rise after /undo: {r_after_undo}")
    require_untouched(repo, "after undo", git_before=git_before, calc_expected=ORIGINAL_CALC)
    out = state_command(checkout, home, cwd, repo, "/redo")
    base.need((repo / "calc.py").read_bytes() == patched,
              f"/redo did not restore patched bytes byte-for-byte: "
              f"got {(repo / 'calc.py').read_bytes()!r}, expected {patched!r}")
    u_after_redo, r_after_redo = require_counts(out, "status after redo", redo=0)
    base.need(u_after_redo >= 1, f"undo count did not rise after /redo: {u_after_redo}")
    base.need(re.search(r"(?i)(redo|redid|reappl|restor|back|replay)", out) is not None,
              f"/redo gave no confirmation message: {out[-900:]!r}")
    require_untouched(repo, "after redo", git_before=git_before, calc_expected=patched)
    return "PASS", (f"byte-exact redo, status undo/redo {u_after_task}/{r_after_task} "
                    f"-> {u_after_undo}/{r_after_undo} -> {u_after_redo}/{r_after_redo}")


def case_refuse_nothing_to_redo(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_repo(tmp, home, env, "repo-beta")
    before = tree_snapshot(repo)
    git_before = git_snapshot(repo)
    out = state_command(checkout, home, cwd, repo, "/redo")
    base.need(re.search(r"(?i)(no\s+redo|nothing|empty|no\s+change|no\s+step|not\s+available|refus)", out) is not None,
              f"/redo with no history gave no clear refusal: {out[-900:]!r}")
    require_counts(out, "fresh redo status", undo=0, redo=0)
    base.need(tree_snapshot(repo) == before, "/redo with no history changed repo files")
    base.need(git_snapshot(repo) == git_before, "/redo with no history wrote to .git")
    do_changed_task(checkout, home, cwd, repo)
    patched = (repo / "calc.py").read_bytes()
    before_redo = tree_snapshot(repo)
    git_before = git_snapshot(repo)
    out = state_command(checkout, home, cwd, repo, "/redo")
    base.need(re.search(r"(?i)(no\s+redo|nothing|empty|no\s+change|no\s+step|not\s+available|refus)", out) is not None,
              f"/redo before any undo gave no clear refusal: {out[-900:]!r}")
    require_untouched(repo, "redo before undo", git_before=git_before, calc_expected=patched)
    base.need(tree_snapshot(repo) == before_redo,
              "/redo before any undo changed repo files")
    state_command(checkout, home, cwd, repo, "/undo")
    state_command(checkout, home, cwd, repo, "/redo")
    before_second = tree_snapshot(repo)
    git_before = git_snapshot(repo)
    out = state_command(checkout, home, cwd, repo, "/redo")
    base.need(re.search(r"(?i)(no\s+redo|nothing|empty|no\s+change|no\s+step|not\s+available|refus)", out) is not None,
              f"/redo with empty redo stack gave no clear refusal: {out[-900:]!r}")
    require_counts(out, "after second redo status", undo=1, redo=0)
    require_untouched(repo, "second redo", git_before=git_before, calc_expected=patched)
    base.need(tree_snapshot(repo) == before_second,
              "/redo with empty redo stack changed repo files")
    return "PASS", "/redo refuses with no history, before undo, and after redo is exhausted"


def case_refuse_repo_moved_past(checkout: Path, tmp: Path) -> str:
    # Subcase A: the undone file has been edited by the user before /redo.
    home = tmp / "home-a"
    cwd = tmp / "cwd-a"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_repo(tmp, home, env, "repo-gamma")
    do_changed_task(checkout, home, cwd, repo)
    patched = (repo / "calc.py").read_bytes()
    state_command(checkout, home, cwd, repo, "/undo")
    moved = b"def add(a, b):\n    return 777\n# USER MOVED PAST UNDO\n"
    (repo / "calc.py").write_bytes(moved)
    git_before = git_snapshot(repo)
    before = tree_snapshot(repo)
    out = state_command(checkout, home, cwd, repo, "/redo")
    base.need(re.search(r"(?i)(moved|changed|edit|refus|skip|reject|not\s+safe|diverg|stale|past)", out) is not None,
              f"/redo after user edit gave no clear refusal/skip: {out[-1000:]!r}")
    require_untouched(repo, "redo after user edit", git_before=git_before, calc_expected=moved)
    base.need(tree_snapshot(repo) == before,
              "/redo after user edit changed repo files")
    base.need(patched != moved, "fixture sanity failed")
    # Subcase B: the undone file disappeared after undo.
    home_b = tmp / "home-b"
    cwd_b = tmp / "cwd-b"
    home_b.mkdir()
    cwd_b.mkdir()
    env_b = base.chat_env(home_b)
    repo_b = make_repo(tmp, home_b, env_b, "repo-delta")
    do_changed_task(checkout, home_b, cwd_b, repo_b)
    state_command(checkout, home_b, cwd_b, repo_b, "/undo")
    (repo_b / "calc.py").unlink()
    git_before_b = git_snapshot(repo_b)
    out_b = state_command(checkout, home_b, cwd_b, repo_b, "/redo")
    base.need(re.search(r"(?i)(missing|disappear|changed|refus|skip|reject|not\s+safe|stale)", out_b) is not None,
              f"/redo after undone file disappeared gave no clear refusal: {out_b[-1000:]!r}")
    base.need(not (repo_b / "calc.py").exists(),
              "/redo recreated a file that disappeared after undo")
    base.need((repo_b / "notes.txt").read_bytes() == USER_NOTES
              and (repo_b / "other.py").read_bytes() == b"VALUE = 42\n",
              "/redo after file disappeared changed unrelated files")
    base.need(git_snapshot(repo_b) == git_before_b,
              "/redo after file disappeared wrote to .git")
    return "PASS", "/redo refuses after the undone file was edited or disappeared"


def case_refuse_outside_repo(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_repo(tmp, home, env, "repo-epsilon")
    do_changed_task(checkout, home, cwd, repo)
    state_command(checkout, home, cwd, repo, "/undo")
    journals = find_journals(home)
    base.need(bool(journals), f"no redo/undo journal found under {home / '.naroth'}")
    outside = tmp / "outside.txt"
    outside.write_bytes(ORIGINAL_CALC)
    repo_abs = str(repo.resolve())
    outside_abs = str(outside.resolve())
    changed_any = False
    for journal in journals:
        raw = journal.read_bytes()
        text = raw.decode("utf-8", errors="surrogateescape")
        tampered = text.replace(repo_abs + "/calc.py", outside_abs)
        tampered = tampered.replace(repo_abs + "\\\\calc.py", outside_abs)
        tampered = tampered.replace(repo_abs, str(tmp.resolve()))
        tampered = tampered.replace("calc.py", "../outside.txt")
        if tampered != text:
            changed_any = True
            journal.write_bytes(tampered.encode("utf-8", errors="surrogateescape"))
    base.need(changed_any, f"could not tamper a journal path; journals={[str(p) for p in journals]}")
    before_repo = tree_snapshot(repo)
    git_before = git_snapshot(repo)
    out = state_command(checkout, home, cwd, repo, "/redo")
    base.need(outside.read_bytes() == ORIGINAL_CALC,
              f"/redo wrote to an outside-repo path: {outside.read_bytes()!r}")
    base.need(re.search(r"(?i)(outside|refus|skip|reject|not\s+allowed|error|escape|unsafe)", out) is not None,
              f"/redo outside-path case gave no refusal/skip message: {out[-1000:]!r}")
    base.need((repo / "calc.py").read_bytes() == ORIGINAL_CALC,
              f"/redo outside-path case changed calc.py: {(repo / 'calc.py').read_bytes()!r}")
    require_untouched(repo, "redo outside path", git_before=git_before,
                      calc_expected=ORIGINAL_CALC)
    base.need(tree_snapshot(repo) == before_repo,
              "/redo outside-path case changed repo files")
    return "PASS", "/redo refuses a tampered outside-repo journal path and leaves outside bytes unchanged"


def case_chain_undo_redo_undo_redo(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_repo(tmp, home, env, "repo-zeta")
    before = tree_snapshot(repo)
    do_changed_task(checkout, home, cwd, repo)
    patched = (repo / "calc.py").read_bytes()
    base.need(patched != ORIGINAL_CALC, "task did not change calc.py")
    git_before = git_snapshot(repo)
    for step, command, expected in (
        ("undo-1", "/undo", ORIGINAL_CALC),
        ("redo-1", "/redo", patched),
        ("undo-2", "/undo", ORIGINAL_CALC),
        ("redo-2", "/redo", patched),
    ):
        out = state_command(checkout, home, cwd, repo, command)
        base.need((repo / "calc.py").read_bytes() == expected,
                  f"chain {step} left calc.py={((repo / 'calc.py').read_bytes())!r}, expected {expected!r}")
        require_untouched(repo, f"chain {step}", git_before=git_before, calc_expected=expected)
        if command == "/undo":
            require_counts(out, f"chain {step} status", undo=0)
        else:
            require_counts(out, f"chain {step} status", undo=1, redo=0)
    # The chain must not touch or delete files Naroth did not write.
    expected = dict(before)
    expected["calc.py"] = patched
    base.need(tree_snapshot(repo) == expected,
              f"chain changed or deleted files it did not write: "
              f"before={sorted(before)} after={sorted(tree_snapshot(repo))}")
    return "PASS", "undo -> redo -> undo -> redo restores exact bytes and leaves every other file and .git unchanged"


def case_bounded_history(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_repo(tmp, home, env, "repo-eta")
    for index in range(HISTORY_PROBE_TASKS):
        if index:
            (repo / "calc.py").write_bytes(ORIGINAL_CALC)
        do_changed_task(checkout, home, cwd, repo)
        base.need(b"return a + b" in (repo / "calc.py").read_bytes(),
                  f"history task {index + 1} did not patch calc.py")
    patched = (repo / "calc.py").read_bytes()
    git_after_tasks = git_snapshot(repo)
    out = status_command(checkout, home, cwd, repo)
    u_cap, r_cap = require_counts(out, "bounded history after tasks", redo=0)
    base.need(1 <= u_cap < HISTORY_PROBE_TASKS,
              f"undo history is not bounded: ran {HISTORY_PROBE_TASKS} tasks but undo count={u_cap}")
    undos_done = 0
    redo_seen = 0
    for index in range(u_cap):
        out = state_command(checkout, home, cwd, repo, "/undo")
        base.need((repo / "calc.py").read_bytes() == ORIGINAL_CALC,
                  f"bounded undo {index + 1} did not restore old bytes")
        u, r = require_counts(out, f"bounded undo {index + 1} status")
        base.need(u == u_cap - index - 1,
                  f"undo count after bounded undo {index + 1} is {u}, expected {u_cap - index - 1}")
        base.need(r >= redo_seen, f"redo count dropped during undo chain: {redo_seen}->{r}")
        redo_seen = r
        undos_done += 1
    base.need(undos_done == u_cap, "did not complete bounded undo chain")
    base.need(1 <= redo_seen < HISTORY_PROBE_TASKS,
              f"redo history is not bounded: undo count {u_cap}, redo count {redo_seen}")
    # One extra undo after the bounded undo stack is empty must refuse.
    before_extra_undo = tree_snapshot(repo)
    git_before_extra = git_snapshot(repo)
    out = state_command(checkout, home, cwd, repo, "/undo")
    base.need(re.search(r"(?i)(no\s+undo|nothing|empty|no\s+change|no\s+step|not\s+available|refus)", out) is not None,
              f"extra /undo after bounded history gave no refusal: {out[-900:]!r}")
    base.need(tree_snapshot(repo) == before_extra_undo,
              "extra /undo changed repo files")
    base.need(git_snapshot(repo) == git_before_extra,
              "extra /undo changed .git")
    # Redo the bounded number of recorded steps; each restores patched bytes.
    redos_done = 0
    for index in range(redo_seen):
        out = state_command(checkout, home, cwd, repo, "/redo")
        base.need((repo / "calc.py").read_bytes() == patched,
                  f"bounded redo {index + 1} did not restore patched bytes")
        u, r = require_counts(out, f"bounded redo {index + 1} status")
        base.need(r == redo_seen - index - 1,
                  f"redo count after bounded redo {index + 1} is {r}, expected {redo_seen - index - 1}")
        base.need(u >= 0, "undo count missing in bounded redo status")
        redos_done += 1
    base.need(redos_done == redo_seen, "did not complete bounded redo chain")
    # Extra redo after the bounded redo stack is exhausted must refuse.
    before_extra_redo = tree_snapshot(repo)
    git_before_extra = git_snapshot(repo)
    out = state_command(checkout, home, cwd, repo, "/redo")
    base.need(re.search(r"(?i)(no\s+redo|nothing|empty|no\s+change|no\s+step|not\s+available|refus)", out) is not None,
              f"extra /redo after bounded history gave no refusal: {out[-900:]!r}")
    require_untouched(repo, "bounded history final", git_before=git_before_extra,
                      calc_expected=patched)
    base.need(git_snapshot(repo) == git_before_extra,
              "extra /redo after bounded history changed .git")
    base.need(tree_snapshot(repo) == before_extra_redo,
              "extra /redo after bounded history changed repo files")
    base.need(git_snapshot(repo) == git_after_tasks,
              "bounded undo/redo history wrote to .git")
    return "PASS", (f"{HISTORY_PROBE_TASKS} tasks produced bounded undo={u_cap} and redo={redo_seen}; "
                    "all steps and extra-step refusals behaved")


def case_help_and_status_five_levels(checkout: Path, tmp: Path) -> str:
    for level in LEVELS:
        case_tmp = tmp / level.lower()
        case_tmp.mkdir()
        home = case_tmp / "home"
        cwd = case_tmp / "cwd"
        home.mkdir()
        cwd.mkdir()
        env = base.chat_env(home)
        repo = make_repo(case_tmp, home, env, f"repo-{level.lower()}")
        before = tree_snapshot(repo)
        proc = run_chat(checkout, home, cwd, "/help\n/status\n/exit\n", repo, level)
        out = check_clean(proc, f"redo help/status {level}")
        base.need(re.search(r"/undo\b", out) is not None, f"/help does not list /undo at {level}")
        base.need(re.search(r"/redo\b", out) is not None, f"/help does not list /redo at {level}")
        base.need(f"level: {level}" in out, f"/status lost level {level}")
        require_counts(out, f"help/status at {level}", undo=0, redo=0)
        base.need(tree_snapshot(repo) == before, f"help/status changed repo files at {level}")
    return "PASS", "/help lists /undo and /redo and /status shows both counts as 0 in all five levels"


CASES = [
    ("B30_01_byte_exact_redo_and_counts", case_byte_exact_redo_and_counts),
    ("B30_02_refuse_nothing_to_redo", case_refuse_nothing_to_redo),
    ("B30_03_refuse_repo_moved_past", case_refuse_repo_moved_past),
    ("B30_04_refuse_outside_repo", case_refuse_outside_repo),
    ("B30_05_chain_undo_redo_undo_redo", case_chain_undo_redo_undo_redo),
    ("B30_06_bounded_history", case_bounded_history),
    ("B30_07_help_and_status_five_levels", case_help_and_status_five_levels),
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
    with tempfile.TemporaryDirectory(prefix="cli-batch30-holdout-") as temp:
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
