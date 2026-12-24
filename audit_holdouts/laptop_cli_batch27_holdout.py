#!/usr/bin/env python3
"""Hidden holdout checks for CLI batch 27 /new.

Run from the audit workspace:

    python3 -B audit_holdouts/laptop_cli_batch27_holdout.py --checkout <path>

Checks use disposable repositories and never edit the checkout. All runs use
plain mode and piped stdin.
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

TASK = "Fix the add function in calc.py so the tests pass."
TASKS = "\n".join([TASK] * 8)
LEVELS = ("Simple", "Smart", "Super", "Ultra", "MAX")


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


def session_path(home: Path) -> Path:
    return home / ".naroth" / "session.json"


def read_session(home: Path) -> str:
    path = session_path(home)
    base.need(path.is_file(), f"session file missing: {path}")
    return path.read_text(encoding="utf-8")


def session_is_empty(text: str, label: str) -> None:
    base.need("Fix the add function in calc.py" not in text,
              f"{label}: old task text remains in session file")
    base.need("Summary: folded" not in text,
              f"{label}: old folded summary remains in session file")
    try:
        data = json.loads(text)
    except Exception:
        data = None
    if isinstance(data, dict):
        turns = data.get("turns")
        folded = data.get("folded")
        base.need(isinstance(turns, list) and len(turns) == 0,
                  f"{label}: session turns are not empty: {turns!r}"[:500])
        base.need(int(folded or 0) == 0,
                  f"{label}: session folded count is not zero: {folded!r}")
        base.need(not str(data.get("summary") or "").strip(),
                  f"{label}: session summary is not empty: {data.get('summary')!r}")


def new_reply_line(out: str) -> str:
    lines = []
    for line in out.splitlines():
        if "OMNIVARETH [" in line or "naroth: goodbye" in line:
            continue
        if re.search(
            r"(?i)\b(new\s+(?:session|conversation)|fresh\s+(?:start|conversation|session|board)|"
            r"no\s+conversation\s+yet|nothing\s+to\s+(?:clear|fold|keep)|"
            r"old\s+turns\s+cleared|context\s+cleared|"
            r"session\s+(?:cleared|reset|started|is\s+new|is\s+empty)|"
            r"(?:start\s+fresh|empty\s+(?:session|context)|"
            r"nothing\s+kept|zero\s+turns|all\s+clear))\b",
            line,
        ):
            lines.append(line)
    base.need(lines, f"/new gave no level-voice confirmation line: {out[-1000:]!r}")
    return lines[-1]


def status_zeros_tail(out: str, after_line: str = "") -> str:
    if after_line and after_line in out:
        out = out.split(after_line, 1)[1]
    base.need(re.search(r"(?i)context:\s*0\s+folded,\s*0\s+kept", out) is not None,
              f"no zero context counts in /status or /new output: {out[-1000:]!r}")
    base.need("Summary: folded" not in out,
              f"old folded summary still appears after /new: {out[-1000:]!r}")
    return out


def case_new_after_compact_resets(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_repo(tmp, home, env, "new-reset-repo")
    before = repo_state(repo, env)
    proc = base.run_chat(
        checkout, home, cwd,
        TASKS + "\n/compact\n/new\n/status\n/exit\n",
        ("--repo", str(repo), "--level", "Ultra", "--allow-tests"),
    )
    out = check_clean(proc, "new after compact")
    base.need("unknown command" not in out.lower(), "/new is still unknown")
    base.need(re.search(r"(?i)context:\s*2\s+folded,\s*6\s+kept", out) is not None,
              "/compact did not produce 2 folded / 6 kept before /new")
    base.need(re.search(r"(?i)Summary:\s*folded\s+2\s+turns", out) is not None,
              "/compact did not write a folded summary before /new")
    # Restrict checks to output after the compact context line.
    after_compact = re.split(r"(?i)context:\s*2\s+folded,\s*6\s+kept", out, maxsplit=1)[-1]
    reply = new_reply_line(after_compact)
    base.need("unknown command" not in after_compact.lower(), "/new is still unknown")
    new_pos = after_compact.find(reply)
    base.need(new_pos >= 0, "/new confirmation line vanished from output")
    zero = re.search(r"(?i)context:\s*0\s+folded,\s*0\s+kept", after_compact)
    base.need(zero is not None and zero.start() > new_pos,
              f"no zero context counts after /new confirmation: {after_compact[new_pos:][-900:]!r}")
    after_new = after_compact[new_pos:]
    base.need("Summary: folded" not in after_new,
              f"old folded summary appears after /new: {after_new[-900:]!r}")
    base.need("level: Ultra" in after_new, f"/new lost the chosen level: {after_new[-700:]!r}")
    base.need(str(repo) in after_new, f"/new lost the chosen repo: {after_new[-700:]!r}")
    base.need("2 folded" not in after_new.lower() and "6 kept" not in after_new.lower(),
              f"/new still shows old counts: {after_new[-700:]!r}")
    base.need(out.count("Summary: folded") == 1,
              f"old folded summary appears more than once in the session output: {out.count('Summary: folded')}")
    session = read_session(home)
    session_is_empty(session, "after /new following compact")
    after = repo_state(repo, env)
    base.need(before == after, "/new changed repo files/HEAD/status")
    return "PASS", "/new clears compacted counts, keeps level/repo, rewrites session file"


def case_relaunch_starts_empty(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_repo(tmp, home, env, "new-relaunch-repo")
    before = repo_state(repo, env)
    proc1 = base.run_chat(
        checkout, home, cwd,
        TASKS + "\n/compact\n/exit\n",
        ("--repo", str(repo), "--level", "Super", "--allow-tests"),
    )
    out1 = check_clean(proc1, "relaunch seed compact")
    base.need(re.search(r"(?i)context:\s*2\s+folded,\s*6\s+kept", out1) is not None,
              "seed session did not compact to 2 folded / 6 kept")
    base.need(re.search(r"(?i)Summary:\s*folded\s+2\s+turns", read_session(home)) is not None,
              "seed session file has no folded summary to test against")
    proc2 = base.run_chat(
        checkout, home, cwd,
        "/new\n/status\n/exit\n",
        ("--repo", str(repo), "--level", "Super"),
    )
    out2 = check_clean(proc2, "relaunch new")
    base.need("unknown command" not in out2.lower(), "/new is still unknown")
    reply = new_reply_line(out2)
    tail = status_zeros_tail(out2, reply)
    base.need("level: Super" in tail, f"/new lost saved level: {tail[-700:]!r}")
    base.need(str(repo) in tail, f"/new lost saved repo: {tail[-700:]!r}")
    session = read_session(home)
    session_is_empty(session, "after relaunch /new")
    proc3 = base.run_chat(
        checkout, home, cwd,
        "/status\n/compact\n/status\n/exit\n",
        ("--repo", str(repo), "--level", "Super"),
    )
    out3 = check_clean(proc3, "relaunch after new")
    base.need("unknown command" not in out3.lower(), "/compact or /new is unknown")
    base.need("Summary: folded" not in out3 and "2 folded" not in out3.lower(),
              f"relaunch restored old folded state: {out3[-900:]!r}")
    base.need(re.search(r"(?i)context:\s*0\s+folded,\s*0\s+kept", out3) is not None,
              f"relaunch status is not zero after /new: {out3[-900:]!r}")
    base.need(re.search(r"(?i)0\s+turns\s+fit|nothing\s+to\s+(?:fold|compact)|0\s+folded", out3) is not None,
              f"relaunch /compact did not act like an empty session: {out3[-900:]!r}")
    after = repo_state(repo, env)
    base.need(before == after, "relaunch /new changed repo files/HEAD/status")
    return "PASS", "saved session is empty after /new and relaunch starts with zero turns"


def case_stale_old_session_file(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_repo(tmp, home, env, "new-stale-repo")
    before = repo_state(repo, env)
    proc1 = base.run_chat(
        checkout, home, cwd,
        TASKS + "\n/compact\n/exit\n",
        ("--repo", str(repo), "--level", "MAX", "--allow-tests"),
    )
    out1 = check_clean(proc1, "stale seed")
    base.need(re.search(r"(?i)context:\s*2\s+folded,\s*6\s+kept", out1) is not None,
              "seed session did not compact")
    old_path = session_path(home)
    old_bytes = old_path.read_bytes()
    base.need(b"Fix the add function in calc.py" in old_bytes and b"Summary: folded" in old_bytes,
              "old session file lacks the dropped turn/summary markers")
    old_backup = tmp / "old-session.json"
    old_backup.write_bytes(old_bytes)
    proc2 = base.run_chat(
        checkout, home, cwd,
        "/new\n/exit\n",
        ("--repo", str(repo), "--level", "MAX"),
    )
    out2 = check_clean(proc2, "stale /new")
    new_reply_line(out2)
    new_text = read_session(home)
    session_is_empty(new_text, "immediately after /new")
    base.need(new_text.encode("utf-8") != old_bytes, "/new did not rewrite the session file")
    # The old session file content must be gone from the rewritten session file.
    # A fresh launch reads the rewritten file and must stay empty; an old backup
    # kept outside HOME is never loaded.
    proc3 = base.run_chat(
        checkout, home, cwd,
        "/status\n/compact\n/exit\n",
        ("--repo", str(repo), "--level", "MAX"),
    )
    out3 = check_clean(proc3, "stale old file relaunch")
    base.need("Summary: folded" not in out3 and "2 folded" not in out3.lower(),
              f"relaunch brought dropped turns back: {out3[-1000:]!r}")
    base.need(re.search(r"(?i)context:\s*0\s+folded,\s*0\s+kept", out3) is not None,
              f"relaunch revived folded counts: {out3[-1000:]!r}")
    base.need(re.search(r"(?i)0\s+turns\s+fit|nothing\s+to\s+(?:fold|compact)|0\s+folded", out3) is not None,
              f"relaunch revived turns: {out3[-1000:]!r}")
    base.need(old_backup.exists() and old_backup.read_bytes() == old_bytes,
              "audit backup of old session file changed unexpectedly")
    base.need(not old_path.read_bytes().startswith(old_bytes),
              "old session file bytes were not rewritten")
    # Ensure no file under .naroth retains the old session text.
    for path in (home / ".naroth").rglob("*"):
        if path.is_file():
            raw = path.read_bytes()
            base.need(b"Summary: folded" not in raw and b"Fix the add function in calc.py" not in raw,
                      f"stale session text remains in {path}")
    after = repo_state(repo, env)
    base.need(before == after, "stale session checks changed repo files/HEAD/status")
    return "PASS", "old session file rewrite prevents restoring dropped turns on relaunch"


def case_empty_new_all_levels_help(checkout: Path, tmp: Path) -> str:
    for level in LEVELS:
        case_tmp = tmp / level
        case_tmp.mkdir()
        home = case_tmp / "home"
        cwd = case_tmp / "cwd"
        home.mkdir()
        cwd.mkdir()
        env = base.chat_env(home)
        repo = make_repo(case_tmp, home, env, f"new-empty-{level}-repo")
        before = repo_state(repo, env)
        proc = base.run_chat(
            checkout, home, cwd,
            "/help\n/status\n/new\n/status\n/help\n/exit\n",
            ("--repo", str(repo), "--level", level),
        )
        out = check_clean(proc, f"empty new/help {level}")
        base.need("unknown command" not in out.lower(), f"/new or /help is unknown at {level}")
        base.need(re.search(r"/new\b", out) is not None,
                  f"/help does not list /new at {level}")
        base.need(re.search(r"(?i)context:\s*0\s+folded,\s*0\s+kept", out) is not None,
                  f"/status does not show zero counts at {level}: {out[-900:]!r}")
        base.need(f"level: {level}" in out, f"/status does not show level {level}")
        base.need(str(repo) in out, f"/status does not show repo at {level}")
        new_reply_line(out)
        base.need(not session_path(home).exists(),
                  f"empty /new created a session file at {level}")
        after = repo_state(repo, env)
        base.need(before == after, f"empty /new changed repo at {level}")
    return "PASS", "empty /new, zero /status, level-voice line, and /help /new work in all five levels"


CASES = [
    ("B27_01_new_after_compact_resets", case_new_after_compact_resets),
    ("B27_02_relaunch_starts_empty", case_relaunch_starts_empty),
    ("B27_03_stale_old_session_file", case_stale_old_session_file),
    ("B27_04_empty_new_all_levels_help", case_empty_new_all_levels_help),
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
    with tempfile.TemporaryDirectory(prefix="cli-batch27-holdout-") as temp:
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
