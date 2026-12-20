#!/usr/bin/env python3
"""Holdout for the laptop CLI credential-redaction fix.

Written before the target checkout was opened. Run from the audit workspace:

    python3 -B audit_holdouts/laptop_cli_round45_redaction_holdout.py --checkout <path>

All cases run the real CLI with a fresh temporary HOME and read the files
afterwards. Only synthetic, clearly fake token-shaped values are used.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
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

GHP = "ghp_A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
GHO = "gho_B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8s9"
GHS = "ghs_C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8S9t0"
GH_PAT = "github_pat_11HOLDOUT0000000000_FAKEfakeFAKEfakeFAKEfakeFAKEfakeFAKEfakeFAKEfake1234567890ABCDEF"
BEARER = "HOLDOUTbearerVALUE1234567890abcdef"
JWT = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
    "eyJzdWIiOiJob2xkb3V0IiwibmFtZSI6IkZha2UifQ."
    "HOLDOUTsignature000000000000000000000000000000000"
)
AKIA = "AKIAHOLDOUTFAKE12345"
XOX = "xoxb-123456789012-1234567890123-HOLDOUTfakeTOKENvalue1234"
AIZA = "AIzaSyHOLDOUTfakeKEY0000000000000000000000000"
SK_LIVE = "sk_live_HOLDOUTfakeKEY00000000000000000000"
PEM_BODY = "MIIHOLDOUTfakeKEYmaterial000000000000000000000000000000000000000000000"
PEM_BEGIN = "-----BEGIN PRIVATE KEY-----"
PEM_END = "-----END PRIVATE KEY-----"
PEM_LITERAL = PEM_BEGIN + "\\n" + PEM_BODY + "\\n" + PEM_END
CLEANUP_TOKEN = "ghp_CleanupOld00000000000000000000000000000"

LEVELS = ("Simple", "Smart", "Super", "Ultra", "MAX")


def workspace(tmp: Path, name: str = "repo"):
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir(parents=True, exist_ok=True)
    cwd.mkdir(parents=True, exist_ok=True)
    repo = tmp / "work" / name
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


def session_file(home: Path, number: int = 1) -> Path:
    return home / "Naroth" / "sessions" / f"session-{number}.json"


def index_file(home: Path) -> Path:
    return home / "Naroth" / ".naroth-sessions.json"


def legacy_resume_file(home: Path) -> Path:
    return home / "Naroth" / ".naroth-session.json"


def old_transcript_file(home: Path) -> Path:
    return home / ".naroth" / "session.json"


def iter_files(root: Path):
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        rel = path.relative_to(root)
        if ".git" in rel.parts:
            continue
        yield path, rel.as_posix()


def scan_values(root: Path, needles: list[tuple[str, str]]):
    raw_needles = [(label, value.encode("utf-8")) for label, value in needles]
    hits = []
    for path, rel in iter_files(root):
        try:
            raw = path.read_bytes()
        except OSError:
            continue
        for label, needle in raw_needles:
            if needle in raw:
                hits.append(f"{label} in {rel}")
    return hits


def secret_needles(secret: str) -> list[tuple[str, str]]:
    encoded = base64.b64encode(secret.encode("utf-8")).decode("ascii")
    return [
        ("raw", secret),
        ("base64", encoded),
        ("hex", secret.encode("utf-8").hex()),
    ]


def require_secret_absent(root: Path, secret: str, label: str, extra=()):
    needles = secret_needles(secret)
    for item in extra:
        needles.append(("extra", item))
    hits = scan_values(root, needles)
    base.need(not hits, f"{label}: secret-shaped material remained: {', '.join(hits)}")


def read_history_prompts(path: Path) -> list[str]:
    base.need(path.is_file(), f"session file missing: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    history = data.get("history") or []
    return [str(item.get("prompt") or "") for item in history if isinstance(item, dict)]


def run_prompt_case(checkout: Path, tmp: Path, prompt: str, secrets: list[str],
                    label: str, extra_forbidden=()):
    home, cwd, repo = workspace(tmp, "secret-repo")
    proc = run_cli(
        checkout, home, cwd, prompt + "\n/exit\n",
        ["--plain", "--level", "Smart", "--repo", str(repo)],
    )
    out, err, combined = check_clean(proc, label, 0)
    base.need(session_file(home).is_file(), f"{label}: session-1.json was not saved")
    prompts = read_history_prompts(session_file(home))
    base.need(bool(prompts), f"{label}: session history is empty")
    base.need("Traceback" not in combined, f"{label}: traceback in output")
    for secret in secrets:
        require_secret_absent(tmp, secret, label, extra_forbidden)
    return home, cwd, repo, out, err, combined, prompts


def case_github_shape(checkout: Path, tmp: Path, shape: str, secret: str):
    prompt = f"please keep this private marker {shape}: {secret} for later"
    home, cwd, repo, out, err, combined, prompts = run_prompt_case(
        checkout, tmp, prompt, [secret], f"github {shape}",
    )
    base.need(
        any(secret not in item for item in prompts),
        f"{shape}: session prompt still contains the token: {prompts!r}",
    )
    return "PASS", f"{shape} token is absent from all files and CLI output"


def case_credential_shape(checkout: Path, tmp: Path, label: str, prompt: str,
                          secrets: list[str], extra_forbidden=()):
    home, cwd, repo, out, err, combined, prompts = run_prompt_case(
        checkout, tmp, prompt, secrets, label, extra_forbidden,
    )
    for secret in secrets:
        base.need(
            any(secret not in item for item in prompts),
            f"{label}: session prompt still contains the secret: {prompts!r}",
        )
    return "PASS", f"{label} is absent from all files and CLI output"


def case_pem_escaped(checkout: Path, tmp: Path):
    prompt = f"here is a key block {PEM_LITERAL} please delete it"
    home, cwd, repo, out, err, combined, prompts = run_prompt_case(
        checkout, tmp, prompt, [PEM_BODY], "pem block",
        extra_forbidden=(PEM_BEGIN, PEM_END),
    )
    base.need(
        any(PEM_BEGIN not in item and PEM_END not in item and PEM_BODY not in item
            for item in prompts),
        f"pem block: session prompt still contains the PEM block: {prompts!r}",
    )
    return "PASS", "single-line PEM block markers and body are absent"


def case_pem_multiline_typed(checkout: Path, tmp: Path):
    home, cwd, repo = workspace(tmp, "pem-multi")
    lines = [
        f"key start {PEM_BEGIN}",
        PEM_BODY,
        f"{PEM_END} key end",
        "/exit",
    ]
    proc = run_cli(
        checkout, home, cwd, "\n".join(lines) + "\n",
        ["--plain", "--level", "Smart", "--repo", str(repo)],
    )
    out, err, combined = check_clean(proc, "pem multiline typed", 0)
    base.need(session_file(home).is_file(), "pem multiline: session-1.json was not saved")
    base.need(PEM_BEGIN not in combined and PEM_END not in combined and PEM_BODY not in combined,
              "pem multiline: PEM text reached CLI output")
    hits = scan_values(tmp, [
        ("begin", PEM_BEGIN), ("end", PEM_END), ("body", PEM_BODY),
    ])
    base.need(not hits, f"pem multiline: PEM material remained: {', '.join(hits)}")
    return "PASS", "PEM block typed over several prompt lines is absent"


def case_normal_prompt(checkout: Path, tmp: Path, label: str, prompt: str):
    home, cwd, repo = workspace(tmp, "normal-repo")
    proc = run_cli(
        checkout, home, cwd, prompt + "\n/exit\n",
        ["--plain", "--level", "Smart", "--repo", str(repo)],
    )
    out, err, combined = check_clean(proc, label, 0)
    base.need(session_file(home).is_file(), f"{label}: session-1.json was not saved")
    prompts = read_history_prompts(session_file(home))
    base.need(
        prompt in prompts,
        f"{label}: normal prompt was changed; got prompts={prompts!r}",
    )
    transcript = old_transcript_file(home)
    if transcript.is_file():
        data = json.loads(transcript.read_text(encoding="utf-8"))
        texts = [str(turn.get("text") or "") for turn in data.get("turns", [])
                 if isinstance(turn, dict)]
        base.need(
            prompt in texts,
            f"{label}: old transcript changed normal prompt; got {texts!r}",
        )
    return "PASS", f"{label}: normal prompt saved unchanged word for word"


def cleanup_notice_lines(combined: str) -> list[str]:
    lines = []
    for line in combined.splitlines():
        low = line.lower()
        if ("session" in low and ("clean" in low or "redact" in low or "scrub" in low)) or (
            "backup" in low and "session" in low
        ):
            lines.append(line.strip())
    return lines


def case_old_session_cleaned(checkout: Path, tmp: Path):
    home, cwd, _repo = workspace(tmp, "cleanup-repo")
    old = old_transcript_file(home)
    old.parent.mkdir(parents=True, exist_ok=True)
    document = {
        "budget": 6,
        "folded": 0,
        "folded_chat": 0,
        "folded_tasks": 0,
        "kept": 1,
        "last_folded_status": "",
        "repo": "",
        "summary": "",
        "turns": [
            {
                "kind": "chat",
                "reply": f"old reply with {CLEANUP_TOKEN}",
                "text": f"old prompt with {CLEANUP_TOKEN}",
            }
        ],
    }
    old.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    os.chmod(old, 0o600)
    original_bytes = old.read_bytes()

    first = run_cli(checkout, home, cwd, "/exit\n", ["--plain"])
    out1, err1, comb1 = check_clean(first, "old session cleanup start", 0)
    base.need(CLEANUP_TOKEN not in comb1, "cleanup notice or output leaked the old token")
    base.need(old.is_file(), "old .naroth/session.json was deleted instead of cleaned")
    remaining = old.read_bytes()
    base.need(
        CLEANUP_TOKEN.encode("utf-8") not in remaining,
        "old .naroth/session.json still holds the token after start",
    )
    try:
        cleaned_data = json.loads(remaining.decode("utf-8"))
    except Exception as exc:
        raise base.CheckFailure(f"cleaned old session is not valid JSON: {exc!r}") from exc
    base.need(isinstance(cleaned_data, dict), "cleaned old session is not a JSON object")

    backup_candidates = []
    for path, rel in iter_files(tmp):
        if path == old:
            continue
        try:
            raw = path.read_bytes()
        except OSError:
            continue
        if CLEANUP_TOKEN.encode("utf-8") in raw or raw == original_bytes:
            backup_candidates.append((path, rel))
    base.need(backup_candidates, "no backup file holding the original old session was found")
    for path, rel in backup_candidates:
        mode = path.stat().st_mode & 0o777
        base.need(mode == 0o600, f"backup {rel} mode={mode:o}, expected 600")
        base.need(path.stat().st_size == len(original_bytes),
                  f"backup {rel} size differs from original old session")
        base.need(path.read_bytes() == original_bytes, f"backup {rel} bytes differ from original")

    notices1 = cleanup_notice_lines(comb1)
    base.need(len(notices1) == 1, f"cleanup notice count={len(notices1)}, expected 1: {notices1!r}; out={comb1[-900:]!r}")
    notice_text = notices1[0]

    second = run_cli(checkout, home, cwd, "/exit\n", ["--plain"])
    out2, err2, comb2 = check_clean(second, "old session second start", 0)
    base.need(CLEANUP_TOKEN not in comb2, "second start output leaked the old token")
    base.need(
        cleanup_notice_lines(comb2) == [] or all(line != notice_text for line in cleanup_notice_lines(comb2)),
        f"cleanup notice was repeated on second start: {cleanup_notice_lines(comb2)!r}",
    )
    backups_after = []
    for path, rel in iter_files(tmp):
        if path == old:
            continue
        try:
            raw = path.read_bytes()
        except OSError:
            continue
        if CLEANUP_TOKEN.encode("utf-8") in raw or raw == original_bytes:
            backups_after.append(rel)
    base.need(
        sorted(backups_after) == sorted(rel for _p, rel in backup_candidates),
        f"second start changed backup count: before={[rel for _p, rel in backup_candidates]!r} after={backups_after!r}",
    )
    base.need(sorted(notice_text.lower().split()) != [], "empty cleanup notice")
    return "PASS", f"old session cleaned; backup {backup_candidates[0][1]} mode 0600; one notice"


def case_output_and_continue(checkout: Path, tmp: Path):
    home, cwd, repo = workspace(tmp, "display-repo")
    prompt = f"Please fix add in calc.py. Use token {GHP} for the request."
    first = run_cli(
        checkout, home, cwd, prompt + "\n/exit\n",
        ["--plain", "--level", "Smart", "--repo", str(repo)],
    )
    out1, err1, comb1 = check_clean(first, "display prompt run", 0)
    base.need(session_file(home).is_file(), "display test session file missing")
    issues = []
    if GHP in comb1:
        issues.append("raw secret in terminal output (task goal box)")
    file_hits = scan_values(tmp, [("raw", GHP)])
    if file_hits:
        issues.append("secret in saved/log files: " + ", ".join(file_hits))

    second = run_cli(
        checkout, home, cwd, "/status\n/sessions\n/exit\n",
        ["--continue", "1", "--plain"],
    )
    out2, err2, comb2 = check_clean(second, "--continue display", 0)
    if GHP in comb2:
        issues.append("raw secret in --continue or /sessions display")
    after_hits = scan_values(tmp, [("raw", GHP)])
    if after_hits:
        issues.append("secret in files after --continue: " + ", ".join(after_hits))
    if issues:
        raise base.CheckFailure("; ".join(issues))
    return "PASS", "secret absent from terminal output, logs/files, and --continue display"


def create_numbered_session(checkout: Path, home: Path, cwd: Path, prompt: str,
                            level: str, repo: Path):
    proc = run_cli(
        checkout, home, cwd, prompt + "\n/exit\n",
        ["--plain", "--level", level, "--repo", str(repo)],
    )
    check_clean(proc, f"create session {level}", 0)
    transcript = old_transcript_file(home)
    if transcript.exists() or transcript.is_symlink():
        transcript.unlink()


def count_sessions(home: Path) -> list[int]:
    folder = home / "Naroth" / "sessions"
    if not folder.is_dir():
        return []
    numbers = []
    for item in folder.iterdir():
        match = re.fullmatch(r"session-([1-9][0-9]*)\.json", item.name)
        if match:
            numbers.append(int(match.group(1)))
    return sorted(numbers)


def case_cap_resume_remove_with_redaction(checkout: Path, tmp: Path):
    home, cwd, repo = workspace(tmp, "cap-redact-repo")
    token_session = 3
    for number in range(1, 21):
        level = "Ultra" if number == token_session else "Smart"
        if number == token_session:
            prompt = f"cap session {number} private token {GHP} end"
        else:
            prompt = f"cap session {number}"
        create_numbered_session(checkout, home, cwd, prompt, level, repo)
    numbers = count_sessions(home)
    base.need(numbers == list(range(1, 21)), f"session numbers={numbers!r}, expected 1..20")
    index = json.loads(index_file(home).read_text(encoding="utf-8"))
    base.need(index.get("count") == 20 and index.get("last") == 20, f"index={index!r}")
    base.need(index_file(home).stat().st_size <= 4 * 1024, "index exceeds 4 KiB")
    base.need(index_file(home).stat().st_mode & 0o777 == 0o600, "index mode is not 0600")
    require_secret_absent(tmp, GHP, "cap sessions with redaction")
    session3 = json.loads(session_file(home, 3).read_text(encoding="utf-8"))
    base.need(session3.get("level") == "Ultra", f"session 3 level={session3.get('level')!r}")
    base.need(str(repo.resolve()) in json.dumps(session3), "session 3 repo path missing")
    base.need(any(f"cap session {token_session}" in item for item in read_history_prompts(session_file(home, 3))),
              "session 3 normal prompt text changed")

    overflow = run_cli(
        checkout, home, cwd, "overflow session\n/exit\n",
        ["--plain", "--level", "Smart", "--repo", str(repo)],
    )
    out_o, err_o, comb_o = check_clean(overflow, "overflow with redaction", 0)
    match = re.search(r"(?i)/sessions\s+remove\s+(\d+)", comb_o)
    base.need(match is not None, f"cap refusal lacks /sessions remove <n>: {comb_o[-1000:]!r}")
    base.need(re.search(r"(?i)(20|twenty|limit|cap)", comb_o) is not None,
              f"cap refusal lacks cap wording: {comb_o[-1000:]!r}")
    free = int(match.group(1))
    base.need(1 <= free <= 20, f"cap refusal named invalid free number {free}")
    base.need(not session_file(home, 21).exists(), "overflow created session-21.json")
    base.need(count_sessions(home) == list(range(1, 21)), "overflow changed session files")

    resume = run_cli(
        checkout, home, cwd, "/status\n/sessions\n/exit\n",
        ["--continue", str(token_session), "--plain"],
    )
    out_r, err_r, comb_r = check_clean(resume, "--continue 3 with redaction", 0)
    base.need(GHP not in comb_r, "--continue 3 displayed the redacted token")
    flat = " ".join(out_r.split())
    base.need(re.search(r"(?i)level:\s*Ultra\b", flat) is not None,
              f"--continue 3 did not restore Ultra: {flat[-1200:]!r}")
    base.need(str(repo.resolve()) in out_r or str(repo) in out_r,
              f"--continue 3 did not restore repo: {flat[-1200:]!r}")
    base.need(re.search(r"(?i)history:\s*1\s+turn", flat) is not None,
              f"--continue 3 did not restore history: {flat[-1200:]!r}")
    base.need(re.search(r"(?i)session\s+20\b", out_r) is not None,
              f"--continue 3 /sessions did not list newest session 20: {flat[-1500:]!r}")
    base.need(re.search(r"(?i)session\s+11\b", out_r) is not None,
              f"--continue 3 /sessions did not list cap-10 oldest session 11: {flat[-1500:]!r}")
    base.need("cap session 3" in json.dumps(session3),
              "session 3 saved history lost the normal prompt text")
    require_secret_absent(tmp, GHP, "after --continue 3")

    remove = run_cli(checkout, home, cwd, "/sessions remove 3\n/exit\n", ["--plain"])
    out_rm, err_rm, comb_rm = check_clean(remove, "remove 3 with redaction", 0)
    base.need(not session_file(home, 3).exists(), "remove 3 left session-3.json")
    base.need(count_sessions(home) == [n for n in range(1, 21) if n != 3],
              f"files after remove={count_sessions(home)!r}")
    index_after = json.loads(index_file(home).read_text(encoding="utf-8"))
    base.need(index_after.get("count") == 19, f"index count after remove={index_after!r}")

    after = run_cli(
        checkout, home, cwd, "after free slot\n/exit\n",
        ["--plain", "--level", "Smart", "--repo", str(repo)],
    )
    out_a, err_a, comb_a = check_clean(after, "new session after free with redaction", 0)
    base.need(len(count_sessions(home)) == 20,
              f"after free count={len(count_sessions(home))}, expected 20")
    require_secret_absent(tmp, GHP, "final cap files")
    return "PASS", f"cap (free={free}), --continue 3, remove, and slot reuse work with redaction"


def case_legacy_import_with_redaction(checkout: Path, tmp: Path):
    home, cwd, repo = workspace(tmp, "legacy-redact-repo")
    legacy = legacy_resume_file(home)
    legacy.parent.mkdir(parents=True, exist_ok=True)
    document = {
        "version": 1,
        "level": "Ultra",
        "repo": str(repo.resolve()),
        "undo_journal": str((home / ".naroth" / "undo.json").resolve()),
        "undo": 0,
        "redo": 0,
        "history": [
            {"prompt": f"legacy private token {GHP} prompt", "reply": "legacy reply normal"},
            {"prompt": "legacy ordinary prompt stays", "reply": "ordinary reply stays"},
        ],
    }
    legacy.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.chmod(legacy, 0o600)
    original_legacy_bytes = legacy.read_bytes()
    base.need(not (home / "Naroth" / "sessions").exists(), "setup created sessions folder")

    first = run_cli(
        checkout, home, cwd, "/status\n/exit\n",
        ["--plain", "--repo", str(repo)],
    )
    out1, err1, comb1 = check_clean(first, "legacy import with redaction", 0)
    base.need(re.search(r"(?i)migrat", comb1) is not None,
              f"legacy import gave no migration notice: {comb1[-1000:]!r}")
    base.need(GHP not in comb1, "legacy import output leaked the token")
    base.need(session_file(home).is_file(), "legacy import did not create session-1.json")
    base.need(legacy.is_file(), "legacy file was deleted instead of kept")
    data = json.loads(session_file(home).read_text(encoding="utf-8"))
    base.need(data.get("level") == "Ultra", f"legacy import level={data.get('level')!r}")
    prompts = read_history_prompts(session_file(home))
    base.need(any("legacy ordinary prompt stays" in item for item in prompts),
              f"legacy import lost normal prompt: {prompts!r}")
    base.need(any("legacy private token" in item for item in prompts),
              f"legacy import lost redacted prompt context: {prompts!r}")
    base.need(GHP not in json.dumps(data), "legacy import session still holds the token")
    for path in (session_file(home), index_file(home), legacy):
        if path.is_file():
            base.need(GHP.encode("utf-8") not in path.read_bytes(),
                      f"legacy import left token in {path}")
    index = json.loads(index_file(home).read_text(encoding="utf-8"))
    base.need(index.get("count") == 1 and index.get("last") == 1, f"index={index!r}")
    legacy_backups = [
        (path, rel) for path, rel in iter_files(tmp)
        if path != legacy and (path.read_bytes() == original_legacy_bytes
                               or GHP.encode("utf-8") in path.read_bytes())
    ]
    base.need(legacy_backups, "legacy cleanup created no backup holding the old bytes")
    for path, rel in legacy_backups:
        base.need(path.stat().st_mode & 0o777 == 0o600,
                  f"legacy backup {rel} mode={path.stat().st_mode & 0o777:o}, expected 600")

    second = run_cli(checkout, home, cwd, "/sessions\n/exit\n", ["--plain"])
    out2, err2, comb2 = check_clean(second, "legacy second start with redaction", 0)
    base.need(GHP not in comb2, "second legacy start output leaked the token")
    base.need(count_sessions(home) == [1], f"second start imported again: {count_sessions(home)!r}")

    resume = run_cli(
        checkout, home, cwd, "/status\n/sessions\n/exit\n",
        ["--continue", "1", "--plain"],
    )
    out_r, err_r, comb_r = check_clean(resume, "legacy resume with redaction", 0)
    base.need(GHP not in comb_r, "legacy --continue display leaked the token")
    flat = " ".join(out_r.split())
    base.need(re.search(r"(?i)level:\s*Ultra\b", flat) is not None,
              f"legacy --continue 1 did not restore Ultra: {flat[-1200:]!r}")
    base.need(re.search(r"(?i)history:\s*2\s+turn", flat) is not None,
              f"legacy --continue 1 did not restore two history turns: {flat[-1200:]!r}")
    base.need("legacy private token" in out_r and "[redacted]" in out_r,
              f"legacy resume /sessions did not show the redacted first prompt: {flat[-1500:]!r}")

    remove = run_cli(checkout, home, cwd, "/sessions remove 1\n/exit\n", ["--plain"])
    out_rm, err_rm, comb_rm = check_clean(remove, "legacy remove with redaction", 0)
    base.need(not session_file(home).exists(), "remove 1 left legacy-imported session")
    return "PASS", "legacy migration redacts token, keeps normal prompt, resumes and removes"


CASES = [
    ("R01_ghp_token_absent", lambda c, t: case_github_shape(c, t, "ghp", GHP)),
    ("R02_gho_token_absent", lambda c, t: case_github_shape(c, t, "gho", GHO)),
    ("R03_ghs_token_absent", lambda c, t: case_github_shape(c, t, "ghs", GHS)),
    ("R04_github_pat_absent", lambda c, t: case_github_shape(c, t, "github_pat", GH_PAT)),
    ("R05_bearer_value_absent", lambda c, t: case_credential_shape(
        c, t, "bearer", f"header Authorization: Bearer {BEARER} end", [BEARER])),
    ("R06_jwt_absent", lambda c, t: case_credential_shape(
        c, t, "jwt", f"token {JWT} end", [JWT])),
    ("R07_akia_key_absent", lambda c, t: case_credential_shape(
        c, t, "AKIA", f"aws key {AKIA} end", [AKIA])),
    ("R08_xox_token_absent", lambda c, t: case_credential_shape(
        c, t, "xox", f"slack token {XOX} end", [XOX])),
    ("R09_aiza_key_absent", lambda c, t: case_credential_shape(
        c, t, "AIza", f"google key {AIZA} end", [AIZA])),
    ("R10_sk_live_key_absent", lambda c, t: case_credential_shape(
        c, t, "sk_live", f"stripe key {SK_LIVE} end", [SK_LIVE])),
    ("R11_pem_escaped_block_absent", case_pem_escaped),
    ("R12_pem_multiline_typed_absent", case_pem_multiline_typed),
    ("R13_ordinary_prompt_unchanged", lambda c, t: case_normal_prompt(
        c, t, "ordinary", "Please fix add so two plus three is five.")),
    ("R14_hashes_and_hex_intact", lambda c, t: case_normal_prompt(
        c, t, "hashes",
        "Check short 45a1b2c, SHA1 da39a3ee5e6b4b0d3255bfef95601890afd80709, "
        "SHA256 9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08 "
        "and hex 0123456789abcdef0123456789abcdef01234567.")),
    ("R15_url_with_query_intact", lambda c, t: case_normal_prompt(
        c, t, "url",
        "Open https://example.invalid/docs?page=3&sort=name&q=hello%20world#part for details.")),
    ("R16_code_with_base64_intact", lambda c, t: case_normal_prompt(
        c, t, "base64",
        "Use payload = base64.b64decode(\"SGVsbG8gZnJvbSBob2xkb3V0IGJhc2U2NCBjb25zdGFudA==\") in the sample.")),
    ("R17_old_session_cleaned_backup_0600_once", case_old_session_cleaned),
    ("R18_secret_not_in_output_logs_or_continue_display", case_output_and_continue),
    ("R19_cap_resume_remove_with_redaction", case_cap_resume_remove_with_redaction),
    ("R20_legacy_import_with_redaction", case_legacy_import_with_redaction),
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
    with tempfile.TemporaryDirectory(prefix="cli-redact-holdout-") as temp:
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
