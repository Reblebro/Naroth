#!/usr/bin/env python3
"""Hidden holdout checks for CLI batch 32 /clear.

Run from the audit workspace:

    python3 -B audit_holdouts/laptop_cli_batch32_holdout.py --checkout <path>

Checks use disposable repositories and never edit the checkout. They verify
that /clear clears conversation history, keeps level and repo, keeps undo/redo
history, refuses extra arguments, refuses while approval is pending, refuses
while a task is running, and never changes the repository.
"""
from __future__ import annotations

import argparse
import io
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
ORIGINAL_CALC = b"# caf\xc3\xa9\ndef add(a, b):\n    return a - b"
USER_NOTES = b"USER-NOTES-KEEP-ME\n"
OUTSIDE_BYTES = b"OUTSIDE-KEEP-ME\n"
TASK = "Fix add() so 2 + 3 = 5."


def git_text(repo: Path, args: list[str], env: dict) -> str:
    proc = subprocess.run(
        ["git", *args], cwd=str(repo), env=env, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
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
    return {
        path.relative_to(git_dir).as_posix(): path.read_bytes()
        for path in sorted(git_dir.rglob("*")) if path.is_file()
    }


def make_repo(tmp: Path, home: Path, env: dict, name: str) -> Path:
    repo = home / name
    home.mkdir(parents=True, exist_ok=True)
    calc = ORIGINAL_CALC.decode("utf-8")
    test = (
        "import unittest\n"
        "from calc import add\n\n"
        "class AddTests(unittest.TestCase):\n"
        "    def test_two_three(self):\n"
        "        self.assertEqual(add(2, 3), 5)\n"
        "    def test_four_one(self):\n"
        "        self.assertEqual(add(4, 1), 5)\n"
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


def segments(out: str, level: str = "Smart"):
    return out.split(PROMPT.format(level=level))


def session_path(home: Path) -> Path:
    return home / ".naroth" / "session.json"


def read_session(home: Path) -> dict:
    path = session_path(home)
    base.need(path.is_file(), f"session file missing: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise base.CheckFailure(f"session file is not valid JSON: {exc!r}") from exc
    base.need(isinstance(data, dict), f"session file is not an object: {data!r}")
    return data


def session_turns(home: Path) -> list:
    data = read_session(home)
    turns = data.get("turns")
    base.need(isinstance(turns, list), f"session turns are not a list: {turns!r}")
    return turns


def session_text(home: Path) -> str:
    return session_path(home).read_text(encoding="utf-8")


def clear_word(text: str) -> None:
    base.need(
        re.search(r"(?i)(clear|fresh|new (?:session|conversation|context)|reset|old turns)", text)
        is not None,
        f"no clear/fresh confirmation line: {text[-900:]!r}",
    )


def refusal_word(text: str, label: str) -> None:
    base.need(
        re.search(
            r"(?i)(refus|cannot|can't|not (?:allowed|possible)|blocked|pending|"
            r"running|busy|active|takes no|no arguments|usage|extra|unexpected|ignored|"
            r"still (?:open|pending|running)|finish|approval)",
            text,
        ) is not None,
        f"{label}: no clear refusal wording: {text[-900:]!r}",
    )


def case_clear_history_keeps_level_repo(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_repo(tmp, home, env, "repo-clear")
    before = tree_snapshot(repo)
    git_before = git_snapshot(repo)
    proc = run_chat(
        checkout, home, cwd,
        "note alpha one\nnote beta two\n/clear\n/status\n/help\n/exit\n",
        repo, "Ultra",
    )
    out = check_clean(proc, "clear history")
    parts = segments(out, "Ultra")
    base.need(len(parts) >= 7, f"missing clear segments: parts={len(parts)}")
    clear_seg, status_seg, help_seg = parts[3], parts[4], parts[5]
    base.need("unknown command" not in clear_seg.lower(),
              f"/clear is still unknown: {clear_seg[-500:]!r}")
    base.need("Traceback" not in clear_seg and "\x1b" not in clear_seg,
              f"/clear printed Traceback or ANSI: {clear_seg[-400:]!r}")
    clear_word(clear_seg)
    base.need("unknown command" not in status_seg.lower(),
              f"/status says unknown command: {status_seg[-500:]!r}")
    base.need("level: Ultra" in status_seg,
              f"/clear lost the chosen level: {status_seg[-700:]!r}")
    base.need(str(repo.resolve()) in status_seg or str(repo) in status_seg,
              f"/clear lost the chosen repo: {status_seg[-700:]!r}")
    base.need(re.search(r"(?i)context:\s*0\s+folded,\s*0\s+kept", status_seg) is not None,
              f"/clear did not reset context counts: {status_seg[-700:]!r}")
    base.need("Summary: folded" not in status_seg,
              f"old folded summary survives /clear: {status_seg[-700:]!r}")
    base.need(re.search(r"/clear\b", help_seg) is not None,
              f"/help does not list /clear: {help_seg[-700:]!r}")
    raw = session_text(home)
    base.need("note alpha one" not in raw and "note beta two" not in raw,
              "old chat turns remain in the session file after /clear")
    data = read_session(home)
    base.need(data.get("turns") == [], f"session turns are not empty after /clear: {data.get('turns')!r}")
    base.need(int(data.get("folded") or 0) == 0,
              f"session folded count is not zero after /clear: {data.get('folded')!r}")
    base.need(not str(data.get("summary") or "").strip(),
              f"session summary is not empty after /clear: {data.get('summary')!r}")
    base.need(tree_snapshot(repo) == before,
              "/clear changed repository files")
    base.need(git_snapshot(repo) == git_before,
              "/clear changed files under .git")
    return "PASS", "/clear clears turns and counts, keeps level/repo, lists /clear, repo unchanged"


def case_clear_keeps_undo_redo(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_repo(tmp, home, env, "repo-history")
    notes_before = (repo / "notes.txt").read_bytes()
    other_before = (repo / "other.py").read_bytes()
    git_before = git_snapshot(repo)

    # Run the task in its own session so run artifacts under .git are excluded
    # from the snapshot used to judge /clear and undo/redo writes.
    proc0 = run_chat(
        checkout, home, cwd,
        TASK + "\n/exit\n",
        repo, "Smart", ("--allow-tests", "--apply-patch"),
    )
    out0 = check_clean(proc0, "setup task")
    parts0 = segments(out0)
    base.need(len(parts0) >= 2, f"missing setup task segment: parts={len(parts0)}")
    base.need("changed files: calc.py" in parts0[1] and "status: passed" in parts0[1],
              f"setup task did not pass: {parts0[1][-800:]!r}")
    git_after_task = git_snapshot(repo)

    # Task turn exists; undo creates a redo step; /clear must keep it; redo reapplies.
    proc1 = run_chat(
        checkout, home, cwd,
        "/undo\n/clear\n/redo\n/status\n/exit\n",
        repo, "Smart",
    )
    out1 = check_clean(proc1, "clear keeps undo redo")
    parts1 = segments(out1)
    base.need(len(parts1) >= 6, f"missing undo/clear/redo segments: parts={len(parts1)}")
    undo_seg, clear_seg, redo_seg, status_seg = (
        parts1[1], parts1[2], parts1[3], parts1[4],
    )
    base.need(re.search(r"(?i)(undo|restor|back|step)", undo_seg) is not None,
              f"/undo gave no clear response: {undo_seg[-500:]!r}")
    base.need("unknown command" not in clear_seg.lower(),
              f"/clear is still unknown: {clear_seg[-500:]!r}")
    clear_word(clear_seg)
    base.need("unknown command" not in redo_seg.lower(),
              f"/redo is still unknown after /clear: {redo_seg[-500:]!r}")
    base.need(re.search(r"(?i)(redo|redid|restor|back|step)", redo_seg) is not None,
              f"/redo after /clear gave no clear response: {redo_seg[-600:]!r}")
    base.need((repo / "calc.py").read_bytes() != ORIGINAL_CALC
              and b"return a + b" in (repo / "calc.py").read_bytes(),
              "/clear lost the redo stack: /redo did not reapply the task fix")
    base.need("unknown command" not in status_seg.lower(),
              f"/status after redo says unknown command: {status_seg[-500:]!r}")
    base.need("level: Smart" in status_seg,
              f"/clear lost level after undo/redo: {status_seg[-700:]!r}")
    base.need(str(repo.resolve()) in status_seg or str(repo) in status_seg,
              f"/clear lost repo after undo/redo: {status_seg[-700:]!r}")
    base.need(re.search(r"(?i)\bundo:\s*[1-9]\d*", status_seg) is not None,
              f"/status after /clear + /redo lost the undo stack count: {status_seg[-700:]!r}")
    base.need(re.search(r"(?i)\bredo:\s*0\b", status_seg) is not None,
              f"/status after /redo did not consume the redo step: {status_seg[-700:]!r}")

    # A relaunch must still keep the undo step created before /clear.
    proc2 = run_chat(checkout, home, cwd, "/undo\n/exit\n", repo, "Smart")
    out2 = check_clean(proc2, "undo after clear relaunch")
    base.need(re.search(r"(?i)(undo|restor|back|step)", out2) is not None,
              f"/undo after /clear relaunch gave no clear response: {out2[-600:]!r}")
    base.need((repo / "calc.py").read_bytes() == ORIGINAL_CALC,
              "/clear lost the undo stack: /undo after relaunch did not restore calc.py")
    base.need((repo / "notes.txt").read_bytes() == notes_before
              and (repo / "other.py").read_bytes() == other_before,
              "/clear undo/redo cycle changed unrelated files")
    base.need(git_snapshot(repo) == git_after_task,
              "/clear undo/redo cycle wrote to .git after the task setup")
    return "PASS", "/clear keeps undo and redo stacks and scheduled steps still restore bytes"


def case_clear_extra_args_refused(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_repo(tmp, home, env, "repo-extra")
    before = tree_snapshot(repo)
    git_before = git_snapshot(repo)
    proc = run_chat(
        checkout, home, cwd,
        "note keep one\n/clear now\nnote keep two\n/clear --all\n/status\n/exit\n",
        repo, "Smart",
    )
    out = check_clean(proc, "clear extra args")
    parts = segments(out)
    base.need(len(parts) >= 7, f"missing extra-arg segments: parts={len(parts)}")
    note1_seg, extra1, note2_seg, extra2, status_seg = (
        parts[1], parts[2], parts[3], parts[4], parts[5],
    )
    base.need("note keep one" in note1_seg or "alpha" not in note1_seg,
              "first note turn did not complete")
    base.need("note keep two" in note2_seg or len(note2_seg) > 0,
              "second note turn did not complete")
    for label, seg in (("/clear now", extra1), ("/clear --all", extra2)):
        base.need("unknown command" not in seg.lower(),
                  f"{label} says unknown command instead of argument refusal: {seg[-500:]!r}")
        refusal_word(seg, label)
        base.need("Traceback" not in seg and "\x1b" not in seg,
                  f"{label} printed Traceback or ANSI: {seg[-300:]!r}")
        base.need(
            re.search(
                r"(?i)(argument|takes no|no arguments|usage|extra|unexpected|"
                r"only [^\n]*clear|clear [^\n]*(?:alone|only|no arg)|refus|cannot)",
                seg,
            ) is not None,
            f"{label} did not explain that /clear takes no arguments: {seg[-700:]!r}",
        )
    raw = session_text(home)
    base.need("note keep one" in raw and "note keep two" in raw,
              "rejected /clear extra arguments erased session history")
    turns = session_turns(home)
    base.need(len(turns) >= 2,
              f"rejected /clear extra arguments changed turn count: {len(turns)}")
    base.need(re.search(r"(?i)context:\s*0\s+folded,\s*2\s+kept", status_seg) is not None,
              f"/status lost turns after rejected /clear arguments: {status_seg[-700:]!r}")
    base.need(tree_snapshot(repo) == before,
              "rejected /clear arguments changed repo files")
    base.need(git_snapshot(repo) == git_before,
              "rejected /clear arguments changed files under .git")
    return "PASS", "/clear with extra arguments refuses twice and keeps the history"


def case_clear_pending_approval_refused(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_repo(tmp, home, env, "repo-approval")
    before = tree_snapshot(repo)
    git_before = git_snapshot(repo)
    proc = run_chat(
        checkout, home, cwd,
        "note keep before approval\n/approve on\n" + TASK + "\n/clear\nno\n/status\n/exit\n",
        repo, "Smart", ("--allow-tests", "--apply-patch"),
    )
    out = check_clean(proc, "clear pending approval")
    base.need("unknown command" not in out.lower(),
              f"/clear or /approve is unknown: {out[-800:]!r}")
    base.need(re.search(r"(?i)\bapprov", out) is not None,
              "/approve on gave no confirmation")
    base.need(re.search(r"(?i)(\?|yes|no|apply|patch|accept|proceed)", out) is not None,
              "task did not show an approval question")
    # The pending-approval /clear must be refused, not treated as a successful clear.
    base.need("old turns cleared" not in out.lower()
              and "conversation cleared" not in out.lower()
              and "context cleared" not in out.lower(),
              f"/clear succeeded during pending approval: {out[-900:]!r}")
    base.need("clear" in out.lower(),
              f"pending-approval refusal did not mention /clear: {out[-900:]!r}")
    base.need(
        re.search(
            r"(?i)(pending|approval|refus|blocked|cannot|can't|not (?:allowed|possible)|"
            r"finish|cancel|answer|yes or no|still open|waiting)",
            out.lower(),
        ) is not None,
        f"pending-approval refusal gave no clear wording: {out[-900:]!r}",
    )
    raw = session_text(home)
    base.need("note keep before approval" in raw,
              "/clear during pending approval erased the earlier history")
    turns = session_turns(home)
    base.need(len(turns) >= 1,
              f"/clear during pending approval emptied turns: {turns!r}")
    base.need((repo / "calc.py").read_bytes() == ORIGINAL_CALC,
              "pending approval /clear or no answer wrote calc.py")
    base.need(tree_snapshot(repo) == before,
              "/clear during pending approval changed repo files")
    base.need(git_snapshot(repo) == git_before,
              "/clear during pending approval changed files under .git")
    return "PASS", "/clear refuses during pending approval, keeps history, and changes no repo files"


def case_clear_running_command_refused(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_repo(tmp, home, env, "repo-running")
    before = tree_snapshot(repo)
    git_before = git_snapshot(repo)
    sys.path.insert(0, str((checkout / "naroth").resolve()))
    from naroth_cli import chat  # type: ignore

    class FakeWriter:
        def __init__(self):
            self.chunks = []

        def write(self, text):
            self.chunks.append(str(text))

        def flush(self):
            pass

        def text(self):
            return "".join(self.chunks)

    writer = FakeWriter()
    stream = io.StringIO()
    inputs = iter(["note keep while running", TASK, "/exit"])
    captured = {}

    def fake_input(_prompt):
        try:
            return next(inputs)
        except StopIteration as exc:
            raise EOFError from exc

    def fake_run(_repo, **kwargs):
        # Simulate a second input arriving while the task is running.
        captured["during"] = writer.text()
        session._command("/clear")
        captured["after"] = writer.text()
        return {
            "level": "Smart", "status": "failed", "goal": kwargs.get("task", TASK),
            "repo": str(repo.resolve()), "run_dir": str(tmp / "run-1"),
            "work_copy": str(tmp / "run-1" / "repo"), "work_branch": "naroth/1",
            "planner": {"kind": "native"}, "changed_files": [], "diff": "",
            "tests": {"runner": "direct-unsandboxed", "sandbox": "none",
                      "baseline": {"status": "failed"}, "after": {"status": "failed"},
                      "warning": "audit fake"},
            "full_access": {"enabled": False, "run_as_root": False, "outside_edits": []},
            "apply": {"requested": False, "status": "not_requested"},
            "artifacts": {"changes_patch": "", "outside_patch": "", "report": ""},
        }

    session = chat.ChatSession(
        repo=repo, level="Smart", allow_tests=True, plain=True,
        stream=stream, writer=writer, env=env, width=80,
        input_fn=fake_input, run_task_fn=fake_run, home=home,
    )
    rc = session.run()
    base.need(rc == 0, f"running-command session returned rc={rc}")
    out = writer.text()
    base.need("\r" not in out and "\x1b" not in out,
              "running-command output contains CR or ANSI")
    base.need("unknown command" not in out.lower(),
              f"/clear is still unknown while running: {out[-700:]!r}")
    delta = out[len(captured.get("during", "")):]
    base.need("clear" in delta.lower(),
              f"running-command /clear gave no clear response: {delta[-700:]!r}")
    base.need(
        re.search(
            r"(?i)(running|busy|active|in progress|task|command|refus|blocked|"
            r"cannot|can't|not (?:allowed|possible)|wait|finish|pending)",
            delta,
        ) is not None,
        f"running-command /clear gave no clear refusal wording: {delta[-700:]!r}",
    )
    base.need("old turns cleared" not in delta.lower()
              and "conversation cleared" not in delta.lower()
              and "context cleared" not in delta.lower(),
              f"/clear succeeded while task was running: {delta[-700:]!r}")
    raw = session_text(home)
    base.need("note keep while running" in raw,
              "/clear while running erased the earlier history")
    base.need(len(session_turns(home)) >= 1,
              "session turns are empty after running-command /clear refusal")
    base.need(tree_snapshot(repo) == before,
              "/clear while running changed repo files")
    base.need(git_snapshot(repo) == git_before,
              "/clear while running changed files under .git")
    return "PASS", "/clear refuses while a task is running, keeps history, and changes no repo files"


CASES = [
    ("B32_01_clear_history_keeps_level_repo", case_clear_history_keeps_level_repo),
    ("B32_02_clear_keeps_undo_redo", case_clear_keeps_undo_redo),
    ("B32_03_clear_extra_args_refused", case_clear_extra_args_refused),
    ("B32_04_clear_pending_approval_refused", case_clear_pending_approval_refused),
    ("B32_05_clear_running_command_refused", case_clear_running_command_refused),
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
    with tempfile.TemporaryDirectory(prefix="cli-batch32-holdout-") as temp:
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
