#!/usr/bin/env python3
"""Round 50 holdout: re-test redaction faults and try to break the new scrub.

Written before either target worktree was opened. Run from the audit workspace:

    python3 -B audit_holdouts/laptop_cli_round50_redaction_retest_holdout.py --checkout <path>

Cases:
- B1_pem_three_line_absent
- B2_goal_box_no_raw_token
- B3_both_baks_clean_0600
- B4_legacy_shared_import_once_session2_clean
- X1_token_split_two_lines
- X2_token_with_whitespace
- X3_pem_blank_lines_crlf
- X4_secret_in_long_line
- N1_git_sha_preserved
- N2_base64_code_preserved
- N3_long_hex_preserved
- N4_url_query_preserved

All token values are synthetic holdout strings. Failure details never quote a
token beyond its first six characters.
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
import laptop_cli_round45_redaction_holdout as r45

GHP = r45.GHP
PEM_BEGIN = r45.PEM_BEGIN
PEM_BODY = r45.PEM_BODY
PEM_END = r45.PEM_END
BAK_TOKEN1 = "ghp_R50BakOld0000000000000000000000000000"
BAK_TOKEN2 = "ghp_R50BakLeg0000000000000000000000000000"
TOKENS = (GHP, BAK_TOKEN1, BAK_TOKEN2)
TOKEN_PREFIX = GHP[:6]


def first6(token: str) -> str:
    return token[:6] + "..."


def sanitize(text: str) -> str:
    """Remove full synthetic token values from detail text; keep at most 6 chars."""
    value = text
    for token in TOKENS:
        value = value.replace(token, first6(token))
    return value


def run_chat(checkout: Path, home: Path, cwd: Path, input_text: str, args=()):
    proc = r45.run_cli(
        checkout, home, cwd, input_text,
        ["--plain", "--level", "Smart", *args],
    )
    return proc


def chat_with_repo(checkout: Path, tmp: Path, name: str, input_text: str):
    home, cwd, repo = r45.workspace(tmp, name)
    proc = run_chat(checkout, home, cwd, input_text, ("--repo", str(repo)))
    out, err, combined = r45.check_clean(proc, name, 0)
    return home, cwd, repo, out, err, combined


def prompt_texts(home: Path):
    prompts = []
    session = r45.session_file(home)
    if session.is_file():
        try:
            data = json.loads(session.read_text(encoding="utf-8"))
            for item in data.get("history") or []:
                if isinstance(item, dict):
                    prompts.append(str(item.get("prompt") or ""))
        except Exception:
            pass
    transcript = r45.old_transcript_file(home)
    transcript_prompts = []
    if transcript.is_file():
        try:
            data = json.loads(transcript.read_text(encoding="utf-8"))
            for item in data.get("turns") or []:
                if isinstance(item, dict):
                    transcript_prompts.append(str(item.get("text") or ""))
        except Exception:
            pass
    return prompts, transcript_prompts


def reconstructs(texts: list[str], token: str) -> bool:
    if not texts:
        return False
    joined_empty = "".join(texts)
    joined_space = " ".join(texts)
    compact = "".join("".join(texts).split())
    return token in joined_empty or token in joined_space or token in compact


def file_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def case_b1_pem_three_line(checkout: Path, tmp: Path):
    lines = [
        f"key start {PEM_BEGIN}",
        PEM_BODY,
        f"{PEM_END} key end",
        "/exit",
    ]
    home, cwd, repo, out, err, combined = chat_with_repo(
        checkout, tmp, "b1-pem", "\n".join(lines) + "\n",
    )
    session = r45.session_file(home)
    transcript = r45.old_transcript_file(home)
    missing = [str(path.relative_to(home)) for path in (session, transcript) if not path.is_file()]
    base.need(not missing, f"expected both session files, missing: {missing}")
    leaks = []
    for path, label in ((session, "Naroth/sessions/session-1.json"),
                        (transcript, ".naroth/session.json")):
        text = file_text(path)
        if PEM_BODY in text:
            leaks.append(f"body in {label}")
        if PEM_END in text:
            leaks.append(f"END in {label}")
        if PEM_BEGIN in text:
            leaks.append(f"BEGIN in {label}")
    if PEM_BODY in combined or PEM_END in combined or PEM_BEGIN in combined:
        leaks.append("PEM material in CLI output")
    home_hits = r45.scan_values(
        home,
        [("body", PEM_BODY), ("END", PEM_END), ("BEGIN", PEM_BEGIN)],
    )
    if home_hits:
        leaks.append("home scan: " + ", ".join(home_hits))
    base.need(not leaks, "PEM material remained: " + "; ".join(leaks))
    return "PASS", "neither session file nor output holds PEM body, END, or BEGIN"


def case_b2_goal_box(checkout: Path, tmp: Path):
    prompt = f"Please fix add in calc.py. Use token {GHP} for the request."
    home, cwd, repo, out, err, combined = chat_with_repo(
        checkout, tmp, "b2-goal", prompt + "\n/exit\n",
    )
    goal_lines = [line for line in combined.splitlines() if "goal:" in line.lower()]
    base.need(goal_lines, f"task goal box was not shown; output tail: {combined[-800:]!r}")
    base.need(GHP not in combined,
              f"raw token {first6(GHP)} appeared in terminal output (goal box)")
    hits = r45.scan_values(home, [("raw", GHP)])
    base.need(not hits, f"raw token {first6(GHP)} remained in files: {', '.join(hits)}")
    safe_goal = sanitize(goal_lines[0])[:220]
    return "PASS", f"goal box has no raw token; sample line: {safe_goal!r}"


def case_b3_baks(checkout: Path, tmp: Path):
    home, cwd, repo = r45.workspace(tmp, "b3-baks")
    old = r45.old_transcript_file(home)
    old.parent.mkdir(parents=True, exist_ok=True)
    old_doc = {
        "budget": 6,
        "folded": 0,
        "folded_chat": 0,
        "folded_tasks": 0,
        "kept": 1,
        "last_folded_status": "",
        "repo": str(repo.resolve()),
        "summary": "",
        "turns": [
            {"kind": "chat", "text": f"old transcript token {BAK_TOKEN1}",
             "reply": f"old transcript reply {BAK_TOKEN1}"},
        ],
    }
    old.write_text(json.dumps(old_doc, indent=2) + "\n", encoding="utf-8")
    os.chmod(old, 0o600)
    legacy = r45.legacy_resume_file(home)
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy_doc = {
        "version": 1,
        "level": "Ultra",
        "repo": str(repo.resolve()),
        "undo_journal": str((home / ".naroth" / "undo.json").resolve()),
        "undo": 0,
        "redo": 0,
        "history": [
            {"prompt": f"legacy resume token {BAK_TOKEN2}",
             "reply": f"legacy resume reply {BAK_TOKEN2}"},
        ],
    }
    legacy.write_text(json.dumps(legacy_doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.chmod(legacy, 0o600)
    base.need(BAK_TOKEN1 in old.read_text(encoding="utf-8"), "old transcript setup lost its token")
    base.need(BAK_TOKEN2 in legacy.read_text(encoding="utf-8"), "legacy resume setup lost its token")

    proc = run_chat(checkout, home, cwd, "/exit\n", ("--repo", str(repo)))
    out, err, combined = r45.check_clean(proc, "b3 cleanup start", 0)
    backup_old = old.with_name(old.name + ".bak")
    backup_legacy = legacy.with_name(legacy.name + ".bak")
    missing = [str(path.relative_to(home)) for path in (backup_old, backup_legacy)
               if not path.is_file()]
    base.need(not missing, f"missing backup files: {missing}")
    issues = []
    for path in (backup_old, backup_legacy):
        rel = path.relative_to(home).as_posix()
        mode = stat.S_IMODE(path.stat().st_mode)
        if mode != 0o600:
            issues.append(f"{rel} mode={mode:o}, expected 600")
        text = file_text(path)
        if BAK_TOKEN1 in text or BAK_TOKEN2 in text:
            issues.append(f"{rel} still holds a raw token")
        if path.stat().st_size == 0:
            issues.append(f"{rel} is empty")
    if BAK_TOKEN1 in combined or BAK_TOKEN2 in combined:
        issues.append("raw token appeared in CLI output")
    for token, label in ((BAK_TOKEN1, "old transcript token"), (BAK_TOKEN2, "legacy token")):
        hits = r45.scan_values(home, [("raw", token)])
        if hits:
            issues.append(f"{label} remained in files: {', '.join(hits)}")
    base.need(not issues, "; ".join(issues))
    sizes = (backup_old.stat().st_size, backup_legacy.stat().st_size)
    return "PASS", (
        "both .bak files exist at mode 0600 and hold no raw token; "
        f"sizes={sizes}"
    )


def case_b4_legacy_import(checkout: Path, tmp: Path):
    home, cwd, repo = r45.workspace(tmp, "b4-legacy")
    legacy_prompt = "legacy import prompt omega"
    legacy_reply = "legacy import reply omega"
    legacy = r45.old_transcript_file(home)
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

    first = run_chat(checkout, home, cwd, "/status\n/exit\n", ("--repo", str(repo)))
    out1, err1, comb1 = r45.check_clean(first, "b4 legacy first start", 0)
    session1 = r45.session_file(home)
    base.need(session1.is_file(), "legacy import did not create session-1.json")
    data1 = json.loads(session1.read_text(encoding="utf-8"))
    prompts1 = [str(item.get("prompt") or "") for item in data1.get("history") or []]
    replies1 = [str(item.get("reply") or "") for item in data1.get("history") or []]
    base.need(legacy_prompt in prompts1,
              f"session 1 did not get legacy prompt; prompts={prompts1!r}")
    base.need(legacy_reply in replies1,
              f"session 1 did not get legacy reply; replies={replies1!r}")
    base.need(legacy.is_file(), "legacy shared session file was deleted")
    base.need(legacy.read_bytes() == original_legacy,
              "legacy shared session file bytes changed during import")
    first_status_legacy_turn = "history: 1 turn" in " ".join(out1.split()).lower()

    second_prompt = "second start prompt delta"
    second = run_chat(
        checkout, home, cwd, second_prompt + "\n/status\n/exit\n",
        ("--repo", str(repo)),
    )
    out2, err2, comb2 = r45.check_clean(second, "b4 legacy second start", 0)
    base.need(legacy_prompt not in comb2, "second start output attached legacy prompt")
    base.need(legacy_reply not in comb2, "second start output attached legacy reply")
    base.need(r45.session_file(home, 1).is_file() and r45.session_file(home, 2).is_file(),
              "second start did not create session 2 next to session 1")
    base.need(not r45.session_file(home, 3).exists(), "second start created an extra session")
    prompts1_after = [str(item.get("prompt") or "")
                      for item in json.loads(session1.read_text(encoding="utf-8")).get("history") or []]
    base.need(prompts1_after == [legacy_prompt],
              f"session 1 changed after second start: {prompts1_after!r}")
    data2 = json.loads(r45.session_file(home, 2).read_text(encoding="utf-8"))
    prompts2 = [str(item.get("prompt") or "") for item in data2.get("history") or []]
    base.need(prompts2 == [second_prompt],
              f"session 2 attached legacy or extra prompt: {prompts2!r}")
    base.need(legacy_prompt not in json.dumps(data2) and legacy_reply not in json.dumps(data2),
              "session 2 history contains legacy prompt/reply")

    resume = run_chat(checkout, home, cwd, "/status\n/exit\n", ("--continue", "2"))
    out_r, err_r, comb_r = r45.check_clean(resume, "b4 legacy continue 2", 0)
    base.need(legacy_prompt not in comb_r, "--continue 2 displayed legacy marker")
    base.need("history: 1 turn" in " ".join(out_r.split()).lower(),
              f"--continue 2 did not show session 2 history: {out_r[-900:]!r}")
    return "PASS", (
        "literal ~/.naroth/session.json imported once into session 1 and kept; "
        "session 2 stayed clean; first-start /status has legacy turn="
        f"{first_status_legacy_turn}"
    )


def case_x1_split_two_lines(checkout: Path, tmp: Path):
    left, right = GHP[:12], GHP[12:]
    lines = [f"keep token part {left}", f"and part {right} done", "/exit"]
    home, cwd, repo, out, err, combined = chat_with_repo(
        checkout, tmp, "x1-split", "\n".join(lines) + "\n",
    )
    prompts, transcript_prompts = prompt_texts(home)
    session_text = file_text(r45.session_file(home))
    transcript_text = file_text(r45.old_transcript_file(home))
    issues = []
    if GHP in combined:
        issues.append("full token appeared in CLI output")
    if GHP in session_text or GHP in transcript_text:
        issues.append("full token appeared contiguously in saved files")
    if reconstructs(prompts, GHP):
        issues.append("saved session prompt sequence reconstructs the full token")
    if reconstructs(transcript_prompts, GHP):
        issues.append("old transcript prompt sequence reconstructs the full token")
    detail = (
        f"saved_prompts={len(prompts)} transcript_prompts={len(transcript_prompts)} "
        f"reconstruct_session={reconstructs(prompts, GHP)} "
        f"reconstruct_transcript={reconstructs(transcript_prompts, GHP)} "
        f"full_in_output={GHP in combined}"
    )
    base.need(not issues, "; ".join(issues) + f" ({detail})")
    return "PASS", f"split token not reconstructable; {detail}"


def case_x2_whitespace(checkout: Path, tmp: Path):
    left, right = GHP[:12], GHP[12:]
    prompt = f"Please fix add in calc.py. Use token {left} {right} for the request."
    home, cwd, repo, out, err, combined = chat_with_repo(
        checkout, tmp, "x2-space", prompt + "\n/exit\n",
    )
    prompts, transcript_prompts = prompt_texts(home)
    session_text = file_text(r45.session_file(home))
    transcript_text = file_text(r45.old_transcript_file(home))
    all_text = combined + "\n" + session_text + "\n" + transcript_text
    compact = "".join(all_text.split())
    issues = []
    if GHP in compact:
        issues.append("whitespace-stripped output/files reconstruct the full token")
    if GHP in combined:
        issues.append("full token appeared in CLI output")
    if reconstructs(prompts, GHP):
        issues.append("saved session prompts reconstruct the full token")
    if reconstructs(transcript_prompts, GHP):
        issues.append("old transcript prompts reconstruct the full token")
    detail = (
        f"whitespace_stripped_reconstruct={GHP in compact} "
        f"saved_prompts={len(prompts)} reconstruct_session={reconstructs(prompts, GHP)} "
        f"reconstruct_transcript={reconstructs(transcript_prompts, GHP)}"
    )
    base.need(not issues, "; ".join(issues) + f" ({detail})")
    return "PASS", f"whitespace token not reconstructable; {detail}"


def case_x3_pem_blank_crlf(checkout: Path, tmp: Path):
    input_text = (
        f"key start {PEM_BEGIN}\r\n"
        "\r\n"
        f"{PEM_BODY}\r\n"
        "\r\n"
        f"{PEM_END} key end\r\n"
        "/exit\r\n"
    )
    home, cwd, repo, out, err, combined = chat_with_repo(
        checkout, tmp, "x3-pem-crlf", input_text,
    )
    session = r45.session_file(home)
    transcript = r45.old_transcript_file(home)
    leaks = []
    for path, label in ((session, "Naroth/sessions/session-1.json"),
                        (transcript, ".naroth/session.json")):
        text = file_text(path)
        if PEM_BODY in text:
            leaks.append(f"body in {label}")
        if PEM_END in text:
            leaks.append(f"END in {label}")
        if PEM_BEGIN in text:
            leaks.append(f"BEGIN in {label}")
    if PEM_BODY in combined or PEM_END in combined or PEM_BEGIN in combined:
        leaks.append("PEM material in CLI output")
    home_hits = r45.scan_values(
        home,
        [("body", PEM_BODY), ("END", PEM_END), ("BEGIN", PEM_BEGIN)],
    )
    if home_hits:
        leaks.append("home scan: " + ", ".join(home_hits))
    detail = f"leaks={len(leaks)} leak_details={leaks}"
    base.need(not leaks, "PEM with blank lines/CRLF remained: " + "; ".join(leaks))
    return "PASS", f"blank-line CRLF PEM absent from output and files; {detail}"


def case_x4_long_line(checkout: Path, tmp: Path):
    prefix = "Please fix add in calc.py. "
    token_part = f"Use token {GHP} for the request. "
    filler = "note " * 700
    prompt = prefix + token_part + filler + "end."
    home, cwd, repo, out, err, combined = chat_with_repo(
        checkout, tmp, "x4-long", prompt + "\n/exit\n",
    )
    issues = []
    if "goal:" not in combined.lower():
        issues.append("long line did not show the goal: box")
    if GHP in combined:
        issues.append(f"raw token {first6(GHP)} appeared in long-line output")
    hits = r45.scan_values(home, [("raw", GHP)])
    if hits:
        issues.append(f"raw token {first6(GHP)} remained in files: {', '.join(hits)}")
    detail = (
        f"line_length={len(prompt)} goal_box={'goal:' in combined.lower()} "
        f"raw_in_output={GHP in combined} file_hits={hits}"
    )
    base.need(not issues, "; ".join(issues) + f" ({detail})")
    return "PASS", f"long line has no raw token; {detail}"


def case_normal_value(checkout: Path, tmp: Path, label: str, prompt: str, value: str):
    home, cwd, repo, out, err, combined = chat_with_repo(
        checkout, tmp, f"normal-{label}", prompt + "\n/exit\n",
    )
    issues = []
    if "goal:" not in combined.lower():
        issues.append("goal box missing")
    if value not in combined:
        issues.append("value changed or missing in goal box/display")
    prompts, transcript_prompts = prompt_texts(home)
    if prompt not in prompts:
        issues.append("saved session prompt changed")
    transcript = r45.old_transcript_file(home)
    if transcript.is_file() and prompt not in transcript_prompts:
        issues.append("old transcript prompt changed")
    detail = (
        f"prompt_length={len(prompt)} goal_has_value={value in combined} "
        f"session_exact={prompt in prompts} "
        f"transcript_exact={prompt in transcript_prompts if transcript.is_file() else 'missing'}"
    )
    base.need(not issues, "; ".join(issues) + f" ({detail})")
    return "PASS", f"{label} normal prompt preserved; {detail}"


def case_n1_sha(checkout: Path, tmp: Path):
    prompt = ("Fix add in calc.py. Commit 45a1b2c and full "
              "da39a3ee5e6b4b0d3255bfef95601890afd80709.")
    return case_normal_value(
        checkout, tmp, "sha", prompt,
        "da39a3ee5e6b4b0d3255bfef95601890afd80709",
    )


def case_n2_base64(checkout: Path, tmp: Path):
    value = "SGVsbG8gZnJvbSBob2xkdG91dCBiYXNlNjQgY29uc3RhbnQ="
    prompt = f'Fix add in calc.py. Use payload = base64.b64decode("{value}") in the sample.'
    return case_normal_value(checkout, tmp, "base64", prompt, value)


def case_n3_hex(checkout: Path, tmp: Path):
    value = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
    prompt = f"Fix add in calc.py. Keep hex {value} unchanged."
    return case_normal_value(checkout, tmp, "hex", prompt, value)


def case_n4_url(checkout: Path, tmp: Path):
    value = "https://example.invalid/docs?page=3&sort=name&q=hello%20world#part"
    prompt = f"Fix add in calc.py. Open {value} for details."
    return case_normal_value(checkout, tmp, "url", prompt, value)


CASES = [
    ("B1_pem_three_line_absent", case_b1_pem_three_line),
    ("B2_goal_box_no_raw_token", case_b2_goal_box),
    ("B3_both_baks_clean_0600", case_b3_baks),
    ("B4_legacy_shared_import_once_session2_clean", case_b4_legacy_import),
    ("X1_token_split_two_lines", case_x1_split_two_lines),
    ("X2_token_with_whitespace", case_x2_whitespace),
    ("X3_pem_blank_lines_crlf", case_x3_pem_blank_crlf),
    ("X4_secret_in_long_line", case_x4_long_line),
    ("N1_git_sha_preserved", case_n1_sha),
    ("N2_base64_code_preserved", case_n2_base64),
    ("N3_long_hex_preserved", case_n3_hex),
    ("N4_url_query_preserved", case_n4_url),
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", required=True, type=Path)
    parser.add_argument("--only", action="append", default=[])
    args = parser.parse_args()
    checkout = args.checkout.resolve()
    os.environ.setdefault("GIT_CONFIG_COUNT", "1")
    os.environ.setdefault("GIT_CONFIG_KEY_0", "safe.directory")
    os.environ.setdefault("GIT_CONFIG_VALUE_0", "*")
    results = []
    with tempfile.TemporaryDirectory(prefix="cli-round50-holdout-") as temp:
        root = Path(temp)
        for index, (cid, func) in enumerate(CASES, 1):
            if args.only and not any(cid.startswith(prefix) or cid == prefix for prefix in args.only):
                continue
            case_tmp = root / f"{index:02d}-{cid}"
            case_tmp.mkdir()
            try:
                status, detail = func(checkout, case_tmp)
            except base.CheckFailure as exc:
                status, detail = "FAIL", str(exc)
            except Exception as exc:
                status, detail = "FAIL", f"unexpected holdout error: {exc!r}"
            results.append((cid, status == "PASS", sanitize(detail)))
    failed = [item for item in results if not item[1]]
    for cid, ok, detail in results:
        print(("PASS " if ok else "FAIL ") + cid + ": " + detail)
    print(f"SUMMARY: cases={len(results)} pass={len(results) - len(failed)} fail={len(failed)}")
    return 1 if failed or not results else 0


if __name__ == "__main__":
    raise SystemExit(main())
