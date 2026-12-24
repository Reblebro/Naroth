#!/usr/bin/env python3
"""Holdout for laptop CLI batch 34 numbered saved sessions.

Written before the target checkout was run. Run from the audit workspace:

    python3 -B audit_holdouts/laptop_cli_batch34_sessions_holdout.py --checkout <path>

Cases cover the claimed batch 34 behavior, except the already-open secret leak:
- sessions live in ~/Naroth/sessions/session-<n>.json with a bounded
  ~/Naroth/.naroth-sessions.json index (version, count, last);
- numbered sessions and --continue <n>, --continue (last), and /sessions <n>;
- /sessions lists newest first with number, level, repo name, first prompt line;
- the 20-session cap refuses a new session with a plain message naming the
  /sessions remove <n> slot to free, and freeing it allows a new save;
- /sessions remove <n> refuses the session in use and keeps it on disk;
- index and session files stay within size bounds with owner-only modes;
- legacy ~/Naroth/.naroth-session.json imports once as session 1 with a notice,
  keeps the old file unchanged, and is not imported again or when sessions exist;
- Batch 33 refusals still apply (corrupt numbered file, missing number, corrupt
  legacy);
- help, completion, and five voices list /sessions, with MAX uppercase.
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

LEVELS = ("Simple", "Smart", "Super", "Ultra", "MAX")
ORIGINAL_CALC = b"def add(a, b):\n    return a - b\n"
TASK_TEST = (
    "import unittest\n"
    "from calc import add\n\n"
    "class AddTests(unittest.TestCase):\n"
    "    def test_two_three(self):\n"
    "        self.assertEqual(add(2, 3), 5)\n\n"
    "if __name__ == '__main__':\n"
    "    unittest.main()\n"
)
MAX_RESUME_BYTES = 16 * 1024
MAX_INDEX_BYTES = 4 * 1024
MAX_SESSIONS_LIST = 10
MAX_SESSIONS = 20

HELP_PROBE = r"""
import json
from naroth_cli import chat, levels, voice

levels_list = list(levels.LEVEL_NAMES)

class FakeReadline:
    def __init__(self, line):
        self.line = line
    def get_line_buffer(self):
        return self.line

completer = chat.ChatSession._make_completer(FakeReadline("/ses"))
matches = []
for index in range(12):
    item = completer("/ses", index)
    if item is None:
        break
    matches.append(item)

help_flags = {}
help_lines = {}
for level in levels_list:
    _title, lines = voice.help_panel(level)
    session_lines = [line for line in lines if "/sessions" in line.lower()]
    help_flags[level] = bool(session_lines)
    help_lines[level] = session_lines

print(json.dumps({
    "slashes": list(chat.SLASH_COMPLETIONS),
    "ses": chat.slash_command_matches("/ses"),
    "sess": chat.slash_command_matches("/sess"),
    "matches": matches,
    "levels": levels_list,
    "help": help_flags,
    "help_lines": help_lines,
}))
"""


def workspace(tmp: Path):
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir(parents=True, exist_ok=True)
    cwd.mkdir(parents=True, exist_ok=True)
    return home, cwd, base.chat_env(home)


def make_repo(tmp: Path, name: str = "repo") -> Path:
    repo = tmp / "work" / name
    repo.parent.mkdir(parents=True, exist_ok=True)
    base.init_repo(
        repo,
        {"calc.py": ORIGINAL_CALC.decode("utf-8"), "test_calc.py": TASK_TEST},
        base.chat_env(tmp),
    )
    return repo


def sessions_dir(home: Path) -> Path:
    return home / "Naroth" / "sessions"


def session_file(home: Path, number: int) -> Path:
    return sessions_dir(home) / f"session-{number}.json"


def index_file(home: Path) -> Path:
    return home / "Naroth" / ".naroth-sessions.json"


def legacy_file(home: Path) -> Path:
    return home / "Naroth" / ".naroth-session.json"


def run_cli(checkout: Path, home: Path, cwd: Path, input_text: str, args):
    return subprocess.run(
        [str(checkout / "bin" / "naroth"), *args],
        cwd=str(cwd),
        env=base.chat_env(home),
        input=input_text,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=120,
        check=False,
    )


def check_clean(proc, label: str, expected_rc: int | None = 0):
    combined = proc.stdout + proc.stderr
    base.need("Traceback" not in combined, f"{label}: output contains Traceback: {combined[-800:]!r}")
    base.need("\x1b" not in combined, f"{label}: plain output contains ANSI escape")
    base.need("\r" not in proc.stdout, f"{label}: plain stdout contains carriage return")
    if expected_rc is not None:
        base.need(
            proc.returncode == expected_rc,
            f"{label}: rc={proc.returncode}, expected {expected_rc}; "
            f"stdout={proc.stdout[-600:]!r} stderr={proc.stderr[-600:]!r}",
        )
    return proc.stdout, proc.stderr, combined


def read_json_object(path: Path, label: str) -> dict:
    base.need(path.is_file(), f"{label}: file missing: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise base.CheckFailure(f"{label}: not valid JSON: {exc!r}") from exc
    base.need(isinstance(data, dict), f"{label}: not a JSON object: {type(data).__name__}")
    return data


def iter_strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from iter_strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from iter_strings(item)


def snapshot(path: Path):
    info = path.stat()
    return path.read_bytes(), info.st_mtime_ns, info.st_mode & 0o777


def require_unchanged(path: Path, snap, label: str):
    info = path.stat()
    base.need(path.read_bytes() == snap[0], f"{label}: file bytes changed")
    base.need(info.st_mtime_ns == snap[1], f"{label}: file mtime changed")
    base.need((info.st_mode & 0o777) == snap[2], f"{label}: file mode changed")


def require_session_bounds(home: Path, label: str):
    folder = sessions_dir(home)
    base.need(folder.is_dir(), f"{label}: sessions folder missing: {folder}")
    base.need(
        (folder.stat().st_mode & 0o777) == 0o700,
        f"{label}: sessions folder mode={(folder.stat().st_mode & 0o777):o}, expected 700",
    )
    for path in folder.iterdir():
        if path.name.startswith("session-"):
            info = path.stat()
            base.need(
                (info.st_mode & 0o777) == 0o600,
                f"{label}: {path.name} mode={(info.st_mode & 0o777):o}, expected 600",
            )
            base.need(
                info.st_size <= MAX_RESUME_BYTES,
                f"{label}: {path.name} size={info.st_size} exceeds {MAX_RESUME_BYTES}",
            )


def create_session(checkout: Path, home: Path, cwd: Path, prompt: str,
                   level: str = "Smart", repo: Path | None = None) -> tuple[dict, dict]:
    args = ["--plain", "--level", level]
    if repo is not None:
        args += ["--repo", str(repo)]
    proc = run_cli(checkout, home, cwd, prompt + "\n/exit\n", args)
    out, err, combined = check_clean(proc, f"create session {prompt!r}", 0)
    # The pre-existing chat transcript file is shared by chats. Remove it so the
    # next created numbered session starts with its own turn, like batch 33's
    # fresh-start setup did.
    legacy_transcript = home / ".naroth" / "session.json"
    if legacy_transcript.exists() or legacy_transcript.is_symlink():
        legacy_transcript.unlink()
    return {"out": out, "err": err, "combined": combined}, {}


def legacy_document(home: Path, repo: Path, level: str = "Ultra") -> dict:
    return {
        "version": 1,
        "level": level,
        "repo": str(repo.resolve()),
        "undo_journal": str((home / ".naroth" / "undo.json").resolve()),
        "undo": 1,
        "redo": 0,
        "history": [
            {"prompt": "legacy prompt alpha", "reply": "legacy reply alpha"},
        ],
    }


def parse_listed_session_numbers(out: str) -> list[int]:
    numbers = []
    for line in out.splitlines():
        match = re.search(r"(?i)(?:^|>\s*)#(\d+)\s+\[", line)
        if match:
            numbers.append(int(match.group(1)))
            continue
        match = re.search(
            r"(?i)(?:^|>\s*)(?:session)\s+(\d+)\s*(?:\||::|:)", line,
        )
        if match:
            numbers.append(int(match.group(1)))
    return numbers


def count_sessions(home: Path) -> list[int]:
    folder = sessions_dir(home)
    if not folder.is_dir():
        return []
    numbers = []
    for item in folder.iterdir():
        match = re.fullmatch(r"session-([1-9][0-9]*)\.json", item.name)
        if match:
            numbers.append(int(match.group(1)))
    return sorted(numbers)


def case_numbered_files_and_index(checkout: Path, tmp: Path):
    home, cwd, _env = workspace(tmp)
    repo = make_repo(tmp, "numbered-repo")
    prompt = "alpha first numbered session"
    create_session(checkout, home, cwd, prompt, "Ultra", repo)
    path = session_file(home, 1)
    data = read_json_object(path, "session-1")
    base.need(data.get("version") == 1, f"session version={data.get('version')!r}")
    base.need(data.get("level") == "Ultra", f"session level={data.get('level')!r}")
    strings = list(iter_strings(data))
    base.need(
        any(str(repo.resolve()) in item for item in strings),
        f"session lacks repo path: {data!r}",
    )
    base.need(any(prompt in item for item in strings), f"session lacks prompt: {data!r}")
    require_session_bounds(home, "session-1")
    base.need(not legacy_file(home).exists(), "fresh numbered session also wrote the legacy file")
    index_path = index_file(home)
    base.need(index_path.is_file(), f"index file missing: {index_path}")
    info = index_path.stat()
    base.need((info.st_mode & 0o777) == 0o600, f"index mode={(info.st_mode & 0o777):o}, expected 600")
    base.need(info.st_size <= MAX_INDEX_BYTES, f"index size={info.st_size} exceeds {MAX_INDEX_BYTES}")
    index = read_json_object(index_path, "index")
    base.need(set(index) == {"version", "count", "last"}, f"index keys={sorted(index)!r}")
    base.need(index.get("version") == 1, f"index version={index.get('version')!r}")
    base.need(index.get("count") == 1, f"index count={index.get('count')!r}")
    base.need(index.get("last") == 1, f"index last={index.get('last')!r}")
    return "PASS", "session-1.json and bounded 0600 index hold numbered level/repo/prompt"


def case_continue_number_and_last(checkout: Path, tmp: Path):
    home, cwd, _env = workspace(tmp)
    repo1 = make_repo(tmp, "repo-one")
    repo2 = make_repo(tmp, "repo-two")
    create_session(checkout, home, cwd, "alpha prompt one", "Ultra", repo1)
    create_session(checkout, home, cwd, "beta prompt two", "Super", repo2)
    numbers = count_sessions(home)
    base.need(numbers == [1, 2], f"session numbers={numbers}, expected [1, 2]")
    index = read_json_object(index_file(home), "index")
    base.need(index.get("count") == 2 and index.get("last") == 2, f"index={index!r}")

    proc1 = run_cli(checkout, home, cwd, "/status\n/exit\n", ["--continue", "1", "--plain"])
    out1, _e1, comb1 = check_clean(proc1, "--continue 1", 0)
    flat1 = " ".join(out1.split())
    base.need(re.search(r"(?i)level:\s*Ultra\b", flat1) is not None,
              f"--continue 1 did not restore Ultra: {flat1[-900:]!r}")
    base.need(str(repo1.resolve()) in out1 or str(repo1) in out1,
              f"--continue 1 did not restore repo1: {flat1[-900:]!r}")
    base.need(re.search(r"(?i)history:\s*1\s+turn", flat1) is not None,
              f"--continue 1 did not restore one history turn: {flat1[-900:]!r}")
    base.need("unknown option" not in comb1.lower(), "--continue <n> was not accepted")

    proc2 = run_cli(checkout, home, cwd, "/status\n/exit\n", ["--continue", "--plain"])
    out2, _e2, _comb2 = check_clean(proc2, "--continue last", 0)
    flat2 = " ".join(out2.split())
    base.need(re.search(r"(?i)level:\s*Super\b", flat2) is not None,
              f"--continue did not restore last session Super: {flat2[-900:]!r}")
    base.need(str(repo2.resolve()) in out2 or str(repo2) in out2,
              f"--continue did not restore last session repo2: {flat2[-900:]!r}")
    base.need(re.search(r"(?i)history:\s*1\s+turn", flat2) is not None,
              f"--continue did not restore last history: {flat2[-900:]!r}")
    return "PASS", "--continue 1 restores session 1 and --continue restores last session 2"


def case_sessions_list_and_chat_resume(checkout: Path, tmp: Path):
    home, cwd, _env = workspace(tmp)
    repo1 = make_repo(tmp, "list-repo-one")
    repo2 = make_repo(tmp, "list-repo-two")
    create_session(checkout, home, cwd, "first prompt alpha marker", "Ultra", repo1)
    create_session(checkout, home, cwd, "second prompt beta marker", "Super", repo2)

    proc = run_cli(checkout, home, cwd, "/sessions\n/exit\n", ["--plain"])
    out, _err, combined = check_clean(proc, "/sessions list", 0)
    lines = out.splitlines()
    line2 = next((line for line in lines if "second prompt beta" in line), None)
    line1 = next((line for line in lines if "first prompt alpha" in line), None)
    base.need(line2 is not None, f"/sessions list lacks session 2 prompt line: {out[-1000:]!r}")
    base.need(line1 is not None, f"/sessions list lacks session 1 prompt line: {out[-1000:]!r}")
    base.need(lines.index(line2) < lines.index(line1),
              f"/sessions list is not newest first: {lines!r}")
    base.need("2" in line2.split() and "Super" in line2 and "list-repo-two" in line2,
              f"session 2 line lacks number/level/repo: {line2!r}")
    base.need("1" in line1.split() and "Ultra" in line1 and "list-repo-one" in line1,
              f"session 1 line lacks number/level/repo: {line1!r}")
    base.need("unknown command" not in combined.lower(), "/sessions is an unknown command")

    proc_resume = run_cli(checkout, home, cwd, "/sessions 1\n/status\n/exit\n", ["--plain"])
    out_r, _err_r, comb_r = check_clean(proc_resume, "/sessions 1", 0)
    flat = " ".join(out_r.split())
    base.need("unknown command" not in comb_r.lower(), "/sessions <n> is unknown")
    base.need(re.search(r"(?i)level:\s*Ultra\b", flat) is not None,
              f"/sessions 1 did not restore Ultra: {flat[-1200:]!r}")
    base.need(str(repo1.resolve()) in out_r or str(repo1) in out_r,
              f"/sessions 1 did not restore repo1: {flat[-1200:]!r}")
    base.need(re.search(r"(?i)history:\s*1\s+turn", flat) is not None,
              f"/sessions 1 did not restore history: {flat[-1200:]!r}")
    return "PASS", "/sessions lists newest first with number/level/repo/prompt and /sessions 1 restores"


def case_cap_twenty_and_free_slot(checkout: Path, tmp: Path):
    home, cwd, _env = workspace(tmp)
    repo = make_repo(tmp, "cap-repo")
    for number in range(1, MAX_SESSIONS + 1):
        proc = run_cli(
            checkout, home, cwd, f"cap session {number}\n/exit\n",
            ["--plain", "--repo", str(repo), "--level", "Smart"],
        )
        check_clean(proc, f"create cap session {number}", 0)
    numbers = count_sessions(home)
    base.need(
        numbers == list(range(1, MAX_SESSIONS + 1)),
        f"session numbers={numbers}, expected 1..20",
    )
    index_path = index_file(home)
    index = read_json_object(index_path, "index at cap")
    base.need(index.get("count") == MAX_SESSIONS, f"index count={index.get('count')!r}")
    base.need(index.get("last") == MAX_SESSIONS, f"index last={index.get('last')!r}")
    info = index_path.stat()
    base.need((info.st_mode & 0o777) == 0o600, f"index mode={(info.st_mode & 0o777):o}")
    base.need(info.st_size <= MAX_INDEX_BYTES, f"index size={info.st_size} exceeds {MAX_INDEX_BYTES}")
    require_session_bounds(home, "at cap")
    before = {number: snapshot(session_file(home, number)) for number in numbers}

    overflow = run_cli(
        checkout, home, cwd, "overflow session should refuse\n/exit\n",
        ["--plain", "--repo", str(repo), "--level", "Smart"],
    )
    out_o, _err_o, comb_o = check_clean(overflow, "overflow session", 0)
    base.need("Traceback" not in comb_o, "overflow output contains Traceback")
    base.need(
        re.search(r"(?i)(20|twenty)", comb_o) is not None,
        f"overflow refusal does not name the 20-session cap: {comb_o[-1000:]!r}",
    )
    match = re.search(r"(?i)/sessions\s+remove\s+(\d+)", comb_o)
    base.need(match is not None, f"overflow refusal does not name /sessions remove <n>: {comb_o[-1000:]!r}")
    free = int(match.group(1))
    base.need(1 <= free <= MAX_SESSIONS, f"overflow refusal named invalid free number {free}")
    base.need(
        "limited" not in comb_o.lower() or "/sessions remove" in comb_o.lower(),
        f"overflow refusal is not a cap message: {comb_o[-800:]!r}",
    )
    base.need(count_sessions(home) == list(range(1, MAX_SESSIONS + 1)),
              "overflow created or removed a session file")
    base.need(not session_file(home, MAX_SESSIONS + 1).exists(),
              "overflow created session-21.json")
    for number, snap in before.items():
        require_unchanged(session_file(home, number), snap, f"overflow touched session {number}")

    listing = run_cli(checkout, home, cwd, "/sessions\n/exit\n", ["--plain"])
    list_out, _erl, list_comb = check_clean(listing, "/sessions at cap", 0)
    base.need("Traceback" not in list_comb, "cap listing output contains Traceback")
    listed_numbers = parse_listed_session_numbers(list_out)
    base.need(
        listed_numbers == list(range(MAX_SESSIONS, MAX_SESSIONS - MAX_SESSIONS_LIST, -1)),
        f"/sessions at cap listed {listed_numbers}, expected 20..11 newest first and max 10; out={list_out[-1200:]!r}",
    )

    remove = run_cli(checkout, home, cwd, f"/sessions remove {free}\n/exit\n", ["--plain"])
    remove_out, _er, remove_comb = check_clean(remove, f"/sessions remove {free}", 0)
    base.need("Traceback" not in remove_comb, "remove output contains Traceback")
    base.need(not session_file(home, free).exists(), f"remove left session-{free}.json on disk")
    base.need(count_sessions(home) == [n for n in range(1, MAX_SESSIONS + 1) if n != free],
              f"files after remove={count_sessions(home)!r}")
    index_after = read_json_object(index_path, "index after remove")
    base.need(index_after.get("count") == MAX_SESSIONS - 1,
              f"index count after remove={index_after.get('count')!r}")

    after = run_cli(
        checkout, home, cwd, "after free slot session\n/exit\n",
        ["--plain", "--repo", str(repo), "--level", "Smart"],
    )
    after_out, _ea, after_comb = check_clean(after, "session after free", 0)
    base.need("Traceback" not in after_comb, "after-free output contains Traceback")
    numbers_after = count_sessions(home)
    base.need(len(numbers_after) == MAX_SESSIONS,
              f"after freeing a slot count={len(numbers_after)}, expected 20: {numbers_after!r}")
    index_final = read_json_object(index_path, "index final")
    base.need(index_final.get("count") == MAX_SESSIONS,
              f"final index count={index_final.get('count')!r}")
    index_info = index_path.stat()
    base.need(index_info.st_size <= MAX_INDEX_BYTES,
              f"final index size={index_info.st_size} exceeds bound")
    require_session_bounds(home, "final")
    return "PASS", f"20 cap refuses session 21 naming /sessions remove {free}; freeing allows a new save"


def case_remove_refuses_in_use(checkout: Path, tmp: Path):
    home, cwd, _env = workspace(tmp)
    repo1 = make_repo(tmp, "inuse-one")
    repo2 = make_repo(tmp, "inuse-two")
    create_session(checkout, home, cwd, "in use first", "Ultra", repo1)
    create_session(checkout, home, cwd, "in use second", "Super", repo2)
    path2 = session_file(home, 2)
    snap2 = snapshot(path2)
    path1 = session_file(home, 1)
    snap1 = snapshot(path1)

    proc = run_cli(
        checkout, home, cwd,
        "/sessions 2\n/sessions remove 2\n/status\n/exit\n",
        ["--plain"],
    )
    out, _err, combined = check_clean(proc, "remove in-use session", 0)
    base.need("Traceback" not in combined, "in-use removal output contains Traceback")
    base.need(
        re.search(r"(?i)(in use|current session|cannot remove|can't remove|active session|still using)", combined)
        is not None,
        f"remove in-use refusal is not plain: {combined[-1400:]!r}",
    )
    base.need(path2.exists(), "in-use removal deleted session-2.json")
    base.need(path2.read_bytes() == snap2[0], "in-use refusal changed session-2.json bytes")
    base.need((path2.stat().st_mode & 0o777) == 0o600, "in-use refusal changed session-2 mode")
    require_unchanged(path1, snap1, "unrelated session 1")
    snap2 = snapshot(path2)
    flat = " ".join(out.split())
    base.need(re.search(r"(?i)level:\s*Super\b", flat) is not None,
              f"in-use chat no longer shows Super: {flat[-1200:]!r}")
    base.need(str(repo2.resolve()) in out or str(repo2) in out,
              f"in-use chat no longer shows repo2: {flat[-1200:]!r}")
    base.need(re.search(r"(?i)history:\s*1\s+turn", flat) is not None,
              f"in-use chat history changed: {flat[-1200:]!r}")
    base.need(count_sessions(home) == [1, 2], f"sessions after refusal={count_sessions(home)!r}")

    later = run_cli(checkout, home, cwd, "/sessions remove 1\n/exit\n", ["--plain"])
    later_out, _el, later_comb = check_clean(later, "remove non-current session 1", 0)
    base.need("Traceback" not in later_comb, "normal removal output contains Traceback")
    base.need(not path1.exists(), "normal removal left session-1.json")
    base.need(path2.exists(), "normal removal touched session-2.json")
    require_unchanged(path2, snap2, "session 2 after removing 1")
    index = read_json_object(index_file(home), "index after normal remove")
    base.need(index.get("count") == 1, f"index count after removal={index.get('count')!r}")
    base.need(index.get("last") == 2, f"index last after removal={index.get('last')!r}")
    require_session_bounds(home, "after normal remove")
    return "PASS", "remove refuses the in-use session and keeps it; removing another session works"


def run_legacy_import_check(checkout: Path, tmp: Path):
    home, cwd, _env = workspace(tmp)
    repo = make_repo(tmp, "legacy-repo")
    legacy = legacy_file(home)
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy.write_text(
        json.dumps(legacy_document(home, repo), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    os.chmod(legacy, 0o600)
    snap = snapshot(legacy)
    base.need(not sessions_dir(home).exists(), "setup unexpectedly created sessions folder")

    first = run_cli(checkout, home, cwd, "/status\n/exit\n", ["--plain"])
    out1, _e1, comb1 = check_clean(first, "legacy first run", 0)
    base.need(
        re.search(r"(?i)migrat", comb1) is not None,
        f"legacy import gave no one-time notice: {comb1[-1000:]!r}",
    )
    base.need(session_file(home, 1).is_file(), "legacy import did not create session-1.json")
    base.need(count_sessions(home) == [1], f"sessions after import={count_sessions(home)!r}")
    data = read_json_object(session_file(home, 1), "migrated session 1")
    base.need(data.get("level") == "Ultra", f"migrated level={data.get('level')!r}")
    strings = list(iter_strings(data))
    base.need(any("legacy prompt alpha" in item for item in strings),
              f"migrated history lacks legacy prompt: {data!r}")
    base.need(any(str(repo.resolve()) in item for item in strings),
              f"migrated session lacks repo: {data!r}")
    require_unchanged(legacy, snap, "legacy file after import")
    index = read_json_object(index_file(home), "index after import")
    base.need(index.get("count") == 1 and index.get("last") == 1, f"index={index!r}")
    session_snap = snapshot(session_file(home, 1))
    index_snap = snapshot(index_file(home))

    second = run_cli(checkout, home, cwd, "/sessions\n/exit\n", ["--plain"])
    out2, _e2, comb2 = check_clean(second, "legacy second run", 0)
    base.need(
        re.search(r"(?i)migrat", comb2) is None,
        f"second run repeated the legacy import notice: {comb2[-1000:]!r}",
    )
    base.need(count_sessions(home) == [1],
              f"second run imported or created extra session: {count_sessions(home)!r}")
    require_unchanged(session_file(home, 1), session_snap, "session 1 after second run")
    require_unchanged(index_file(home), index_snap, "index after second run")
    require_unchanged(legacy, snap, "legacy file after second run")
    base.need("legacy prompt alpha" in out2 or "1" in out2,
              f"second run /sessions does not list session 1: {out2[-800:]!r}")
    return home, cwd, repo, legacy


def case_legacy_import_once(checkout: Path, tmp: Path):
    run_legacy_import_check(checkout, tmp)
    return "PASS", "legacy file imports once as session 1 with notice, is kept, and is not imported twice"


def case_legacy_not_imported_when_sessions_exist(checkout: Path, tmp: Path):
    home, cwd, _env = workspace(tmp)
    repo = make_repo(tmp, "legacy-guard-repo")
    create_session(checkout, home, cwd, "existing numbered session prompt", "Super", repo)
    base.need(count_sessions(home) == [1], "setup did not create session 1")
    session_snap = snapshot(session_file(home, 1))
    legacy = legacy_file(home)
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy.write_text(
        json.dumps(legacy_document(home, repo, "Ultra"), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    os.chmod(legacy, 0o600)
    legacy_snap = snapshot(legacy)
    index_snap = snapshot(index_file(home))

    proc = run_cli(checkout, home, cwd, "/sessions\n/exit\n", ["--plain"])
    out, _err, combined = check_clean(proc, "legacy with existing sessions", 0)
    base.need(
        re.search(r"(?i)(migrat|imported old session)", combined) is None,
        f"legacy imported although sessions folder was not empty: {combined[-1000:]!r}",
    )
    base.need(count_sessions(home) == [1],
              f"legacy created extra session: {count_sessions(home)!r}")
    require_unchanged(session_file(home, 1), session_snap, "existing session 1")
    require_unchanged(legacy, legacy_snap, "legacy file when not imported")
    require_unchanged(index_file(home), index_snap, "index when legacy not imported")
    base.need("existing numbered session prompt" in out,
              f"existing session prompt lost from /sessions: {out[-800:]!r}")
    return "PASS", "legacy file is not imported when numbered sessions already exist"


def case_numbered_refusals(checkout: Path, tmp: Path):
    home, cwd, _env = workspace(tmp)
    repo = make_repo(tmp, "refusal-repo")
    create_session(checkout, home, cwd, "refusal base session", "Smart", repo)
    path1 = session_file(home, 1)
    original = path1.read_bytes()
    path1.write_bytes(b'{"level": "Smart", "repo": "')
    os.chmod(path1, 0o600)
    snap = snapshot(path1)

    proc = run_cli(checkout, home, cwd, "/status\n/exit\n", ["--continue", "1", "--plain"])
    out, _err, combined = check_clean(proc, "--continue 1 corrupt", 0)
    base.need(
        re.search(r"(?i)(corrupt|invalid|malformed|json|decode|parse)", combined) is not None,
        f"corrupt numbered file refusal lacks reason: {combined[-1000:]!r}",
    )
    base.need(re.search(r"(?i)starting fresh", combined) is not None,
              f"corrupt numbered file refusal does not start fresh: {combined[-1000:]!r}")
    flat = " ".join(out.split())
    base.need(re.search(r"(?i)level:\s*Smart\b", flat) is not None and
              re.search(r"(?i)repo:\s*\(none\)", flat) is not None,
              f"corrupt numbered file refusal kept old state: {flat[-1000:]!r}")
    require_unchanged(path1, snap, "corrupt session 1 after refusal")

    missing = run_cli(checkout, home, cwd, "/status\n/exit\n", ["--continue", "99", "--plain"])
    m_out, _em, m_comb = check_clean(missing, "--continue 99 missing", 0)
    base.need(re.search(r"(?i)(no saved session|not found|missing)", m_comb) is not None,
              f"missing session 99 refusal lacks reason: {m_comb[-1000:]!r}")
    base.need(re.search(r"(?i)starting fresh", m_comb) is not None,
              f"missing session 99 refusal does not start fresh: {m_comb[-1000:]!r}")
    flat_m = " ".join(m_out.split())
    base.need(re.search(r"(?i)level:\s*Smart\b", flat_m) is not None and
              re.search(r"(?i)repo:\s*\(none\)", flat_m) is not None and
              re.search(r"(?i)history:\s*0\s+turn", flat_m) is not None,
              f"missing session 99 refusal did not start clean: {flat_m[-1000:]!r}")
    require_unchanged(path1, snap, "session 1 after missing number refusal")

    chat = run_cli(checkout, home, cwd, "/sessions 99\n/status\n/exit\n", ["--plain"])
    c_out, _ec, c_comb = check_clean(chat, "/sessions 99 missing", 0)
    base.need(re.search(r"(?i)(no saved session|not found|missing)", c_comb) is not None,
              f"/sessions 99 refusal lacks reason: {c_comb[-1000:]!r}")
    base.need(re.search(r"(?i)current chat unchanged", c_comb) is not None,
              f"/sessions 99 refusal does not keep chat unchanged: {c_comb[-1000:]!r}")
    return "PASS", "corrupt numbered file, missing session number, and /sessions 99 refuse cleanly"


def case_corrupt_legacy_refused(checkout: Path, tmp: Path):
    home, cwd, _env = workspace(tmp)
    repo = make_repo(tmp, "corrupt-legacy-repo")
    legacy = legacy_file(home)
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy.write_bytes(b'{"level": "Ultra", "repo": "')
    os.chmod(legacy, 0o600)
    snap = snapshot(legacy)
    proc = run_cli(checkout, home, cwd, "/status\n/exit\n", ["--continue", "--plain"])
    out, _err, combined = check_clean(proc, "corrupt legacy migration", 0)
    base.need(
        re.search(r"(?i)(corrupt|invalid|malformed|json|decode|parse)", combined) is not None,
        f"corrupt legacy refusal lacks reason: {combined[-1000:]!r}",
    )
    base.need(re.search(r"(?i)starting fresh", combined) is not None,
              f"corrupt legacy refusal does not start fresh: {combined[-1000:]!r}")
    flat = " ".join(out.split())
    base.need(re.search(r"(?i)level:\s*Smart\b", flat) is not None and
              re.search(r"(?i)repo:\s*\(none\)", flat) is not None,
              f"corrupt legacy refusal kept old state: {flat[-1000:]!r}")
    require_unchanged(legacy, snap, "corrupt legacy file")
    base.need(count_sessions(home) == [],
              f"corrupt legacy created sessions: {count_sessions(home)!r}")
    return "PASS", "corrupt legacy file refuses with reason, starts fresh, and creates no session"


def case_help_completion_five_voices(checkout: Path, tmp: Path):
    home, cwd, _env = workspace(tmp)
    for level in LEVELS:
        proc = run_cli(checkout, home, cwd, "/help\n/exit\n", ["--plain", "--level", level])
        out, _err, _combined = check_clean(proc, f"/help {level}", 0)
        base.need("/sessions" in out.lower(),
                  f"{level} /help does not list /sessions: {out[-900:]!r}")
        if level == "MAX":
            base.need("LIST SAVED SESSIONS" in out,
                      f"MAX /help does not show uppercase /sessions wording: {out[-900:]!r}")
        for command in ("/help", "/status", "/level", "/exit"):
            base.need(command in out.lower(),
                      f"{level} /help lost {command}: {out[-900:]!r}")
    env = base.chat_env(home)
    env["PYTHONPATH"] = str((checkout / "naroth").resolve())
    proc = subprocess.run(
        [sys.executable, "-B", "-c", HELP_PROBE],
        cwd=str(cwd), env=env, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60, check=False,
    )
    base.need(
        proc.returncode == 0 and "Traceback" not in proc.stderr,
        f"completion probe failed: rc={proc.returncode} stderr={proc.stderr[-600:]!r}",
    )
    try:
        payload = json.loads(proc.stdout.strip())
    except Exception as exc:
        raise base.CheckFailure(
            f"completion probe returned invalid JSON: {exc!r}; {proc.stdout[-600:]!r}"
        ) from exc
    base.need("/sessions" in payload.get("slashes", []),
              f"SLASH_COMPLETIONS lacks /sessions: {payload.get('slashes')!r}")
    base.need(payload.get("ses") == ["/sessions"],
              f"slash_command_matches('/ses') is wrong: {payload.get('ses')!r}")
    base.need(payload.get("sess") == ["/sessions"],
              f"slash_command_matches('/sess') is wrong: {payload.get('sess')!r}")
    base.need(payload.get("matches") == ["/sessions"],
              f"readline completer for '/ses' did not return ['/sessions']: {payload.get('matches')!r}")
    base.need(set(payload.get("levels", [])) == set(LEVELS) and len(payload.get("levels", [])) == 5,
              f"five levels changed: {payload.get('levels')!r}")
    help_flags = payload.get("help", {})
    help_lines = payload.get("help_lines", {})
    seen = set()
    for level in LEVELS:
        base.need(help_flags.get(level) is True,
                  f"{level} help_panel does not list /sessions: {help_flags!r}")
        lines = help_lines.get(level) or []
        base.need(bool(lines), f"{level} help_panel has no /sessions line")
        joined = " ".join(lines)
        if level == "MAX":
            base.need("LIST SAVED SESSIONS" in joined, f"MAX help_panel /sessions line wording is not uppercase: {joined!r}")
        seen.add(joined)
    base.need(len(seen) == 5, f"five voices do not have five distinct /sessions help lines: {seen!r}")
    return "PASS", "all five levels list /sessions in help and completion with MAX uppercase"


CASES = [
    ("B34_01_numbered_session_and_index_files", case_numbered_files_and_index),
    ("B34_02_continue_number_and_last", case_continue_number_and_last),
    ("B34_03_sessions_list_and_chat_resume", case_sessions_list_and_chat_resume),
    ("B34_04_cap_twenty_and_free_slot", case_cap_twenty_and_free_slot),
    ("B34_05_remove_refuses_in_use", case_remove_refuses_in_use),
    ("B34_06_legacy_import_once", case_legacy_import_once),
    ("B34_07_legacy_not_imported_when_sessions_exist", case_legacy_not_imported_when_sessions_exist),
    ("B34_08_numbered_refusals", case_numbered_refusals),
    ("B34_09_corrupt_legacy_refused", case_corrupt_legacy_refused),
    ("B34_10_help_completion_five_voices", case_help_completion_five_voices),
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
    with tempfile.TemporaryDirectory(prefix="cli-batch34-holdout-") as temp:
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
