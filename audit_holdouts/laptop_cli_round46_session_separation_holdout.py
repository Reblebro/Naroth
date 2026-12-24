#!/usr/bin/env python3
"""Holdout for the CLI session-separation fix (round 46).

Written before the landing target checkout was opened. Cases:
- S1_session2_isolated: session 2 after session 1 shows no session 1 prompt or
  reply in its saved history, CLI output, transcript file, or --continue 2.
- S2_continue_n_and_last: --continue 3/1/2 restores only that session's own
  level, repo and 1-turn history; --continue with no number lands on session 3.
- S3_legacy_session_import_once: legacy ~/.naroth/session.json imports into
  session 1 once; a second start creates no second copy and does not attach it
  to session 2.
- S4_fresh_home_empty: fresh home starts with history 0 turns, empty prompt
  list and no error.
- S5_sessions_list_remove_cap_index: /sessions list cap/order, remove refusal
  for in-use session, normal remove, 20-session cap, slot reuse, index keys
  and bounds, and session file bounds still match batch 34.

Run from the audit workspace:
    python3 -B audit_holdouts/laptop_cli_round46_session_separation_holdout.py --checkout <path> [--only PREFIX]
"""
from __future__ import annotations

import argparse
import json
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import laptop_cli_next_holdouts as base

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
MAX_SESSION_BYTES = 16 * 1024
MAX_INDEX_BYTES = 4 * 1024


def workspace(tmp: Path):
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir(parents=True, exist_ok=True)
    cwd.mkdir(parents=True, exist_ok=True)
    repo = tmp / "work" / "repo"
    repo.parent.mkdir(parents=True, exist_ok=True)
    base.init_repo(
        repo,
        {
            "calc.py": ORIGINAL_CALC.decode("utf-8"),
            "test_calc.py": TASK_TEST,
            ".naroth.json": base.TEST_CONFIG,
        },
        base.chat_env(tmp),
    )
    return home, cwd, repo


def run_cli(checkout: Path, home: Path, cwd: Path, input_text: str, args):
    return subprocess.run(
        [str(checkout / "bin" / "naroth"), *args],
        cwd=str(cwd),
        env=base.chat_env(home),
        input=input_text,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=180,
        check=False,
    )


def check_clean(proc, label: str, expected_rc: int | None = 0):
    combined = proc.stdout + proc.stderr
    base.need("Traceback" not in combined, f"{label}: output contains Traceback: {combined[-900:]!r}")
    base.need("\x1b" not in combined, f"{label}: plain output contains ANSI escape")
    base.need("\r" not in proc.stdout, f"{label}: plain stdout contains carriage return")
    if expected_rc is not None:
        base.need(
            proc.returncode == expected_rc,
            f"{label}: rc={proc.returncode}, expected {expected_rc}; "
            f"stdout={proc.stdout[-700:]!r} stderr={proc.stderr[-700:]!r}",
        )
    return proc.stdout, proc.stderr, combined


def sessions_dir(home: Path) -> Path:
    return home / "Naroth" / "sessions"


def session_file(home: Path, number: int) -> Path:
    return sessions_dir(home) / f"session-{number}.json"


def index_file(home: Path) -> Path:
    return home / "Naroth" / ".naroth-sessions.json"


def legacy_session_file(home: Path) -> Path:
    return home / ".naroth" / "session.json"


def count_sessions(home: Path) -> list[int]:
    folder = sessions_dir(home)
    if not folder.is_dir():
        return []
    numbers = []
    for item in folder.iterdir():
        match = __import__("re").fullmatch(r"session-([1-9][0-9]*)\.json", item.name)
        if match:
            numbers.append(int(match.group(1)))
    return sorted(numbers)


def read_json(path: Path, label: str) -> dict:
    base.need(path.is_file(), f"{label}: missing {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise base.CheckFailure(f"{label}: bad JSON in {path}: {exc!r}") from exc
    base.need(isinstance(data, dict), f"{label}: not a JSON object: {type(data).__name__}")
    return data


def history_turns(path: Path, label: str) -> list[dict]:
    data = read_json(path, label)
    history = data.get("history") or []
    base.need(isinstance(history, list), f"{label}: history is not a list")
    turns = []
    for item in history:
        if isinstance(item, dict):
            turns.append(item)
    return turns


def prompts_of(path: Path, label: str) -> list[str]:
    return [str(item.get("prompt") or "") for item in history_turns(path, label)]


def replies_of(path: Path, label: str) -> list[str]:
    return [str(item.get("reply") or "") for item in history_turns(path, label)]


def transcript_text(home: Path) -> str:
    path = legacy_session_file(home)
    if not path.is_file():
        return ""
    try:
        return json.dumps(json.loads(path.read_text(encoding="utf-8")), sort_keys=True)
    except Exception:
        return path.read_text(encoding="utf-8", errors="replace")


def create_session(checkout: Path, home: Path, cwd: Path, prompt: str,
                   level: str = "Smart", repo: Path | None = None) -> tuple[str, str, str]:
    args = ["--plain", "--level", level]
    if repo is not None:
        args += ["--repo", str(repo)]
    proc = run_cli(checkout, home, cwd, prompt + "\n/status\n/exit\n", args)
    out, err, combined = check_clean(proc, f"create session {prompt!r}")
    return out, err, combined


def parse_listed_session_numbers(out: str) -> list[int]:
    numbers = []
    for line in out.splitlines():
        match = __import__("re").search(r"(?i)(?:^|>\s*)#(\d+)\s+\[", line)
        if match:
            numbers.append(int(match.group(1)))
            continue
        match = __import__("re").search(
            r"(?i)(?:^|>\s*)(?:session)\s+(\d+)\s*(?:\||::|:)", line,
        )
        if match:
            numbers.append(int(match.group(1)))
    return numbers


def status_line_value(flat: str, label: str):
    import re

    match = re.search(r"(?i)\b" + re.escape(label) + r":\s*([^|│]+)", flat)
    return match.group(1).strip() if match else ""


def case_s1_isolated(checkout: Path, tmp: Path):
    home, cwd, repo = workspace(tmp)
    p1 = "alpha session one marker"
    create_session(checkout, home, cwd, p1, "Smart", repo)
    base.need(count_sessions(home) == [1], f"after session 1 files={count_sessions(home)!r}")
    s1_prompts_before = prompts_of(session_file(home, 1), "session 1 before")
    base.need(s1_prompts_before == [p1], f"session 1 prompts={s1_prompts_before!r}")

    p2 = "beta session two marker"
    proc = run_cli(
        checkout, home, cwd, p2 + "\n/status\n/exit\n",
        ["--plain", "--level", "Smart", "--repo", str(repo)],
    )
    out2, err2, comb2 = check_clean(proc, "session 2 start")
    base.need(count_sessions(home) == [1, 2],
              f"after session 2 files={count_sessions(home)!r}, expected [1, 2]")
    base.need(p1 not in comb2, "session 2 output shows session 1 prompt")
    base.need("history: 1 turn" in " ".join(out2.split()).lower(),
              f"session 2 /status did not show 1 turn: {out2[-1000:]!r}")
    turns2 = history_turns(session_file(home, 2), "session 2")
    base.need(len(turns2) == 1, f"session 2 has {len(turns2)} turns, expected 1: {turns2!r}")
    prompts2 = [str(t.get("prompt") or "") for t in turns2]
    base.need(prompts2 == [p2], f"session 2 prompts={prompts2!r}, expected [{p2!r}]")
    base.need(p1 not in json.dumps(turns2), "session 2 saved history contains session 1 prompt/reply marker")
    s1_prompts_after = prompts_of(session_file(home, 1), "session 1 after")
    base.need(s1_prompts_after == [p1], f"session 1 changed after session 2: {s1_prompts_after!r}")

    transcript = transcript_text(home)
    base.need(p1 not in transcript,
              f"transcript file still shows session 1 marker after session 2: {transcript[-900:]!r}")
    base.need(p2 in transcript or transcript == "",
              "transcript file exists without session 2 marker")

    resume = run_cli(checkout, home, cwd, "/status\n/exit\n", ["--continue", "2", "--plain"])
    outr, errr, combr = check_clean(resume, "--continue 2 display")
    base.need(p1 not in combr, "--continue 2 display shows session 1 prompt")
    base.need("history: 1 turn" in " ".join(outr.split()).lower(),
              f"--continue 2 did not show 1 turn: {outr[-1000:]!r}")
    base.need(prompts_of(session_file(home, 2), "session 2 after resume") == [p2],
              "session 2 history changed after resume")
    return "PASS", "session 2 shows no session 1 prompt or reply in history, transcript, output, or resume"


def case_s2_continue(checkout: Path, tmp: Path):
    home, cwd, repo = workspace(tmp)
    specs = [
        (1, "Smart", "resume one marker prompt"),
        (2, "Ultra", "resume two marker prompt"),
        (3, "Super", "resume three marker prompt"),
    ]
    for number, level, prompt in specs:
        create_session(checkout, home, cwd, prompt, level, repo)
    base.need(count_sessions(home) == [1, 2, 3],
              f"sessions before resume={count_sessions(home)!r}")

    last = run_cli(checkout, home, cwd, "/status\n/exit\n", ["--continue", "--plain"])
    out_last, err_last, comb_last = check_clean(last, "--continue no number")
    flat_last = " ".join(out_last.split())
    base.need("level: Super" in flat_last, f"--continue no number did not land on session 3: {flat_last[-1000:]!r}")
    base.need("history: 1 turn" in flat_last, f"--continue no number history: {flat_last[-1000:]!r}")
    base.need(str(repo.resolve()) in out_last or str(repo) in out_last,
              f"--continue no number lost repo: {flat_last[-1000:]!r}")
    for other in ("resume one marker prompt", "resume two marker prompt"):
        base.need(other not in comb_last, f"--continue no number showed another session marker {other!r}")

    for number, level, prompt in specs:
        proc = run_cli(checkout, home, cwd, "/status\n/exit\n", ["--continue", str(number), "--plain"])
        out, err, comb = check_clean(proc, f"--continue {number}")
        flat = " ".join(out.split())
        base.need(f"level: {level}" in flat,
                  f"--continue {number} did not restore level {level}: {flat[-1000:]!r}")
        base.need("history: 1 turn" in flat,
                  f"--continue {number} did not show 1 turn: {flat[-1000:]!r}")
        base.need(str(repo.resolve()) in out or str(repo) in out,
                  f"--continue {number} lost repo: {flat[-1000:]!r}")
        for other_number, _other_level, other_prompt in specs:
            if other_number == number:
                continue
            base.need(other_prompt not in comb,
                      f"--continue {number} showed session {other_number} marker")
        base.need(prompts_of(session_file(home, number), f"session {number}") == [prompt],
                  f"session {number} history changed after resume")
    return "PASS", "--continue n shows only session n; --continue lands on last saved session 3"


def case_s3_legacy_import(checkout: Path, tmp: Path):
    home, cwd, repo = workspace(tmp)
    legacy_prompt = "legacy import prompt omega"
    legacy_reply = "legacy import reply omega"
    legacy = legacy_session_file(home)
    legacy.parent.mkdir(parents=True, exist_ok=True)
    document = {
        "budget": 6,
        "folded": 0,
        "folded_chat": 0,
        "folded_tasks": 0,
        "kept": 1,
        "last_folded_status": "",
        "repo": str(repo.resolve()),
        "summary": "",
        "turns": [
            {"kind": "chat", "text": legacy_prompt, "reply": legacy_reply},
        ],
    }
    legacy.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    os.chmod(legacy, 0o600)
    original_legacy = legacy.read_bytes()

    first = run_cli(
        checkout, home, cwd, "/status\n/exit\n",
        ["--plain", "--level", "Smart", "--repo", str(repo)],
    )
    out1, err1, comb1 = check_clean(first, "legacy transcript first start")
    base.need(count_sessions(home) == [1],
              f"legacy first start sessions={count_sessions(home)!r}, expected [1]")
    s1 = session_file(home, 1)
    base.need(legacy_prompt in prompts_of(s1, "session 1 legacy import"),
              f"session 1 did not get legacy prompt: {history_turns(s1, 's1')!r}")
    base.need(legacy_reply in replies_of(s1, "session 1 legacy import"),
              f"session 1 did not get legacy reply: {history_turns(s1, 's1')!r}")
    base.need("history: 1 turn" in " ".join(out1.split()).lower(),
              f"first start /status did not show 1 turn: {out1[-900:]!r}")
    base.need(legacy.is_file(), "legacy session file was removed instead of kept")
    base.need(legacy.read_bytes() == original_legacy,
              "legacy session file bytes changed during first import")

    second_prompt = "second start prompt delta"
    second = run_cli(
        checkout, home, cwd, second_prompt + "\n/status\n/exit\n",
        ["--plain", "--level", "Smart", "--repo", str(repo)],
    )
    out2, err2, comb2 = check_clean(second, "second start after legacy import")
    base.need(legacy_prompt not in comb2, "second start output attached legacy prompt")
    base.need(legacy_reply not in comb2, "second start output attached legacy reply")
    base.need(count_sessions(home) == [1, 2],
              f"second start sessions={count_sessions(home)!r}, expected [1, 2]")
    base.need(prompts_of(s1, "session 1 after second start") == [legacy_prompt],
              f"session 1 changed or duplicated: {prompts_of(s1, 's1')!r}")
    s2_prompts = prompts_of(session_file(home, 2), "session 2")
    base.need(s2_prompts == [second_prompt],
              f"session 2 attached legacy or extra prompt: {s2_prompts!r}")
    base.need(legacy_prompt not in json.dumps(history_turns(session_file(home, 2), "s2")),
              "session 2 history contains legacy prompt/reply")

    resume = run_cli(checkout, home, cwd, "/status\n/exit\n", ["--continue", "2", "--plain"])
    out_r, err_r, comb_r = check_clean(resume, "--continue 2 after legacy")
    base.need(legacy_prompt not in comb_r, "--continue 2 displayed legacy marker from another session")
    base.need("history: 1 turn" in " ".join(out_r.split()).lower(),
              f"--continue 2 after legacy did not show 1 turn: {out_r[-900:]!r}")
    return "PASS", "legacy transcript imported into session 1 once and not attached to session 2"


def case_s4_fresh(checkout: Path, tmp: Path):
    home, cwd, _repo = workspace(tmp)
    proc = run_cli(checkout, home, cwd, "/status\n/sessions\n/exit\n", ["--plain"])
    out, err, combined = check_clean(proc, "fresh home")
    flat = " ".join(out.split())
    base.need("naroth: error:" not in combined.lower(), f"fresh home printed an error: {combined[-900:]!r}")
    base.need("history: 0 turn" in flat.lower(),
              f"fresh home did not start with 0 turns: {out[-1000:]!r}")
    listed = parse_listed_session_numbers(out)
    base.need(listed == [], f"fresh home /sessions listed sessions={listed!r}")
    for number in count_sessions(home):
        turns = history_turns(session_file(home, number), f"fresh session {number}")
        base.need(turns == [], f"fresh home session {number} has turns={turns!r}")
    transcript = transcript_text(home)
    if transcript:
        try:
            data = json.loads(transcript)
            turns = data.get("turns") if isinstance(data, dict) else None
            base.need(not turns, f"fresh home transcript has turns={turns!r}")
        except Exception:
            pass
    return "PASS", "fresh home starts with history 0, empty prompt list, and no error"


def case_s5_cap_list_remove(checkout: Path, tmp: Path):
    home, cwd, repo = workspace(tmp)
    for number in range(1, 21):
        create_session(checkout, home, cwd, f"cap session {number}", "Smart", repo)
    base.need(count_sessions(home) == list(range(1, 21)),
              f"cap sessions={count_sessions(home)!r}")
    index = read_json(index_file(home), "index at cap")
    base.need(set(index) == {"version", "count", "last"},
              f"index keys={sorted(index)!r}")
    base.need(index.get("version") == 1 and index.get("count") == 20 and index.get("last") == 20,
              f"index at cap={index!r}")
    base.need(index_file(home).stat().st_size <= MAX_INDEX_BYTES,
              f"index size={index_file(home).stat().st_size} over {MAX_INDEX_BYTES}")
    base.need(index_file(home).stat().st_mode & 0o777 == 0o600, "index mode is not 0600")
    base.need(sessions_dir(home).stat().st_mode & 0o777 == 0o700, "sessions mode is not 0700")
    for number in range(1, 21):
        path = session_file(home, number)
        base.need(path.stat().st_size <= MAX_SESSION_BYTES,
                  f"{path.name} size={path.stat().st_size} over {MAX_SESSION_BYTES}")
        base.need(path.stat().st_mode & 0o777 == 0o600, f"{path.name} mode is not 0600")

    listed_proc = run_cli(checkout, home, cwd, "/sessions\n/exit\n", ["--continue", "20", "--plain"])
    listed_out, _le, _lc = check_clean(listed_proc, "sessions list at cap")
    listed = parse_listed_session_numbers(listed_out)
    base.need(listed == list(range(20, 10, -1)),
              f"/sessions list order={listed!r}, expected 20..11")

    overflow = run_cli(
        checkout, home, cwd, "overflow new session\n/exit\n",
        ["--plain", "--level", "Smart", "--repo", str(repo)],
    )
    out_o, err_o, comb_o = check_clean(overflow, "cap refusal")
    match = __import__("re").search(r"(?i)/sessions\s+remove\s+(\d+)", comb_o)
    base.need(match is not None, f"cap refusal lacks /sessions remove <n>: {comb_o[-1000:]!r}")
    free = int(match.group(1))
    base.need(1 <= free <= 20, f"cap refusal free number={free}")
    base.need(__import__("re").search(r"(?i)(20|limit|cap|full)", comb_o) is not None,
              f"cap refusal lacks cap wording: {comb_o[-1000:]!r}")
    base.need(not session_file(home, 21).exists(), "overflow created session-21")
    base.need(count_sessions(home) == list(range(1, 21)), "overflow changed session files")

    in_use = run_cli(checkout, home, cwd, "/sessions remove 20\n/exit\n", ["--continue", "20", "--plain"])
    out_u, err_u, comb_u = check_clean(in_use, "remove in-use session 20")
    base.need(__import__("re").search(r"(?i)in use", comb_u) is not None,
              f"remove in-use refusal lacks 'in use': {comb_u[-1000:]!r}")
    base.need(session_file(home, 20).is_file(), "remove in-use deleted session 20")
    base.need(read_json(index_file(home), "index after in-use") == index,
              "remove in-use changed index")

    normal = run_cli(checkout, home, cwd, "/sessions remove 1\n/exit\n", ["--plain"])
    out_n, err_n, comb_n = check_clean(normal, "normal remove 1")
    base.need(not session_file(home, 1).exists(), "remove 1 left session-1")
    base.need(count_sessions(home) == list(range(2, 21)),
              f"files after remove={count_sessions(home)!r}")
    index_after = read_json(index_file(home), "index after remove 1")
    base.need(index_after.get("count") == 19 and index_after.get("last") == 20,
              f"index after remove 1={index_after!r}")

    reuse_prompt = "slot reuse session marker"
    create_session(checkout, home, cwd, reuse_prompt, "Smart", repo)
    base.need(count_sessions(home) == list(range(2, 22)),
              f"files after slot reuse={count_sessions(home)!r}")
    base.need(prompts_of(session_file(home, 21), "reused session 21") == [reuse_prompt],
              "reused session 21 has wrong prompt history")
    index_reuse = read_json(index_file(home), "index after reuse")
    base.need(index_reuse.get("count") == 20 and index_reuse.get("last") == 21,
              f"index after reuse={index_reuse!r}")
    base.need(index_file(home).stat().st_size <= MAX_INDEX_BYTES, "index after reuse over bound")
    base.need(session_file(home, 21).stat().st_size <= MAX_SESSION_BYTES,
              "session 21 over size bound")
    return "PASS", f"/sessions cap/order, in-use and normal remove, 20 cap, slot reuse, index bound hold (free={free})"


CASES = [
    ("S1_session2_isolated", case_s1_isolated),
    ("S2_continue_n_and_last", case_s2_continue),
    ("S3_legacy_session_import_once", case_s3_legacy_import),
    ("S4_fresh_home_empty", case_s4_fresh),
    ("S5_sessions_list_remove_cap_index", case_s5_cap_list_remove),
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", required=True)
    parser.add_argument("--only", action="append", default=[])
    args = parser.parse_args()
    checkout = Path(args.checkout).resolve()
    selected = [
        (cid, func) for cid, func in CASES
        if not args.only or any(cid.startswith(prefix) or prefix in cid for prefix in args.only)
    ]
    results = []
    with tempfile.TemporaryDirectory(prefix="cli-r46-sep-") as temp:
        root = Path(temp)
        for index, (cid, func) in enumerate(selected, 1):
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
