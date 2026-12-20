#!/usr/bin/env python3
"""Baseline probes for the three open CLI issues (round 46).

Written before the landing target checkout was opened. Only synthetic fake
tokens are used. Printed evidence redacts any token to its first six chars.

Run:
    python3 -B audit_holdouts/laptop_cli_round46_baseline_probe.py --checkout <path>
"""
from __future__ import annotations

import argparse
import json
import os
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
FAKE_GH = "ghp_" + "A1" * 18
FAKE_CLEAN = "ghp_" + "C1" * 18
PEM_BEGIN = "-----BEGIN PRIVATE KEY-----"
PEM_BODY = "MIIHOLDOUTfakeKEYmaterial" + "0" * 40
PEM_END = "-----END PRIVATE KEY-----"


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


def iter_files(root: Path):
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        rel = path.relative_to(root)
        if ".git" in rel.parts:
            continue
        yield path, rel.as_posix()


def redact(text: str, token: str) -> str:
    return text.replace(token, token[:6] + "[redacted]")


def probe_pem(checkout: Path, tmp: Path):
    home, cwd, repo = workspace(tmp)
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
    base.need(proc.returncode == 0 and "Traceback" not in proc.stdout + proc.stderr,
              f"PEM probe failed rc={proc.returncode} err={proc.stderr[-500:]!r}")
    hits = []
    for path, rel in iter_files(tmp):
        raw = path.read_bytes()
        body_off = raw.find(PEM_BODY.encode("utf-8"))
        end_off = raw.find(PEM_END.encode("utf-8"))
        if body_off >= 0 or end_off >= 0:
            hits.append({
                "file": rel,
                "size": len(raw),
                "mode": oct(path.stat().st_mode & 0o777),
                "body_offset": body_off,
                "end_offset": end_off,
            })
    return {"open": bool(hits), "hits": hits}


def probe_goal(checkout: Path, tmp: Path):
    home, cwd, repo = workspace(tmp)
    prompt = f"Please fix add in calc.py. Use token {FAKE_GH} for the request."
    proc = run_cli(
        checkout, home, cwd, prompt + "\n/exit\n",
        ["--plain", "--level", "Smart", "--repo", str(repo)],
    )
    combined = proc.stdout + proc.stderr
    base.need(proc.returncode == 0 and "Traceback" not in combined,
              f"goal probe failed rc={proc.returncode} err={proc.stderr[-500:]!r}")
    found = FAKE_GH in combined
    screen_text = None
    line_number = None
    token_offset = combined.find(FAKE_GH)
    for index, line in enumerate(combined.splitlines(), 1):
        if FAKE_GH in line:
            line_number = index
            start = line.find("goal:")
            snippet = line[start:].rstrip(" │") if start >= 0 else line.strip()
            screen_text = redact(snippet, FAKE_GH)
            break
    saved_hits = []
    for path, rel in iter_files(tmp):
        if FAKE_GH.encode("utf-8") in path.read_bytes():
            saved_hits.append(rel)
    return {
        "open": bool(found),
        "token_reached_screen": found,
        "line_number": line_number,
        "token_offset_in_output": token_offset,
        "screen_text_redacted": screen_text,
        "files_with_token": saved_hits,
        "exit_code": proc.returncode,
    }


def probe_bak_old_session(checkout: Path, tmp: Path):
    home, cwd, _repo = workspace(tmp)
    old = home / ".naroth" / "session.json"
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
            {"kind": "chat", "text": f"old prompt with {FAKE_CLEAN}", "reply": f"old reply with {FAKE_CLEAN}"},
        ],
    }
    old.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    os.chmod(old, 0o600)
    original = old.read_bytes()
    proc = run_cli(checkout, home, cwd, "/exit\n", ["--plain"])
    base.need(proc.returncode == 0 and "Traceback" not in proc.stdout + proc.stderr,
              f"old-session backup probe failed rc={proc.returncode} err={proc.stderr[-500:]!r}")
    backup = old.with_name(old.name + ".bak")
    out = {"open": False, "backup_exists": backup.is_file(), "file": ".naroth/session.json.bak"}
    if backup.is_file():
        raw = backup.read_bytes()
        out.update({
            "size": len(raw),
            "mode": oct(backup.stat().st_mode & 0o777),
            "equals_original": raw == original,
            "token_offset": raw.find(FAKE_CLEAN.encode("utf-8")),
            "open": raw.find(FAKE_CLEAN.encode("utf-8")) >= 0,
        })
    out["old_file_token_offset_after"] = old.read_bytes().find(FAKE_CLEAN.encode("utf-8")) if old.is_file() else None
    return out


def probe_bak_legacy_resume(checkout: Path, tmp: Path):
    home, cwd, repo = workspace(tmp)
    legacy = home / "Naroth" / ".naroth-session.json"
    legacy.parent.mkdir(parents=True, exist_ok=True)
    document = {
        "version": 1,
        "level": "Ultra",
        "repo": str(repo.resolve()),
        "undo_journal": str((home / ".naroth" / "undo.json").resolve()),
        "undo": 0,
        "redo": 0,
        "history": [
            {"prompt": f"legacy prompt with {FAKE_CLEAN}", "reply": "legacy reply normal"},
        ],
    }
    legacy.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.chmod(legacy, 0o600)
    original = legacy.read_bytes()
    proc = run_cli(checkout, home, cwd, "/exit\n", ["--plain", "--repo", str(repo)])
    base.need(proc.returncode == 0 and "Traceback" not in proc.stdout + proc.stderr,
              f"legacy backup probe failed rc={proc.returncode} err={proc.stderr[-500:]!r}")
    backup = legacy.with_name(legacy.name + ".bak")
    out = {"open": False, "backup_exists": backup.is_file(), "file": "Naroth/.naroth-session.json.bak"}
    if backup.is_file():
        raw = backup.read_bytes()
        out.update({
            "size": len(raw),
            "mode": oct(backup.stat().st_mode & 0o777),
            "equals_original": raw == original,
            "token_offset": raw.find(FAKE_CLEAN.encode("utf-8")),
            "open": raw.find(FAKE_CLEAN.encode("utf-8")) >= 0,
        })
    out["legacy_file_token_offset_after"] = legacy.read_bytes().find(FAKE_CLEAN.encode("utf-8")) if legacy.is_file() else None
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", required=True)
    args = parser.parse_args()
    checkout = Path(args.checkout).resolve()
    results = {}
    with tempfile.TemporaryDirectory(prefix="cli-r46-base-") as temp:
        root = Path(temp)
        for name, func in (
            ("pem_three_line", probe_pem),
            ("goal_box_token", probe_goal),
            ("bak_old_session", probe_bak_old_session),
            ("bak_legacy_resume", probe_bak_legacy_resume),
        ):
            case_tmp = root / name
            case_tmp.mkdir()
            try:
                results[name] = func(checkout, case_tmp)
            except Exception as exc:
                results[name] = {"error": repr(exc)}
    print(json.dumps(results, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
