"""Run one-shot -p checks at b454444 and compare them with saved chat runs."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / ".audit-worktrees" / "r74os"
BIN = TARGET / "bin" / "naroth"
FIXTURE = ROOT / "audit_holdouts" / "cli_round74_fixture"
CHAT_RESULTS = ROOT / "audit_holdouts" / "cli_round74_results.json"
OUT = ROOT / "audit_holdouts" / "cli_round74_oneshot_results.json"
RUNS = ROOT / ".audit-runs" / "r74os" / "runs"
LEVELS = ["Simple", "Smart", "Super", "Ultra", "MAX"]

PROMPTS = [
    {
        "id": "O1_missing_file",
        "input": "What is in missing-plan.md?",
        "chat_id": "P2_missing_file",
        "chat_group": "runs",
        "expected": "Says missing-plan.md is missing in the level voice; no invented content; no fallback list first; exit 0.",
    },
    {
        "id": "O2_near_match",
        "input": "What is in note.txt?",
        "chat_id": "note-txt",
        "chat_group": "supplemental_near_match_runs",
        "expected": "Says note.txt is missing; near matches name only; no notes.txt content; exit 0.",
    },
    {
        "id": "O3_change_no_config",
        "input": "Change hello.py to print hello world.",
        "chat_id": "P1_change_no_config",
        "chat_group": "runs",
        "expected": "One level-voice line with exact config path; non-zero exit; file unchanged; no raw traceback.",
    },
    {
        "id": "O4_existing_file",
        "input": "What is the launch code in notes.txt?",
        "chat_id": "P4_existing_file_next_to_missing",
        "chat_group": "runs",
        "expected": "Real notes.txt answer with ORBIT-42; exit 0; level voice; MAX uppercase.",
    },
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot(repo: Path) -> dict[str, str]:
    out = {}
    for path in sorted(repo.rglob("*")):
        if not path.is_file() or ".git" in path.parts:
            continue
        out[str(path.relative_to(repo))] = sha(path)
    return out


def make_template() -> Path:
    base = RUNS.parent / "template" / "repo"
    if base.parent.exists():
        shutil.rmtree(base.parent)
    base.parent.mkdir(parents=True)
    shutil.copytree(FIXTURE, base)
    env = os.environ.copy()
    env.update({
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Audit",
        "GIT_AUTHOR_EMAIL": "audit@example.invalid",
        "GIT_COMMITTER_NAME": "Audit",
        "GIT_COMMITTER_EMAIL": "audit@example.invalid",
    })
    subprocess.run(["git", "-C", str(base), "init", "-q"], check=True, env=env)
    subprocess.run(["git", "-C", str(base), "add", "."], check=True, env=env)
    subprocess.run(
        ["git", "-C", str(base), "commit", "-q", "-m", "fixture repo"],
        check=True,
        env=env,
    )
    return base


def norm(text: str, config_path: str) -> str:
    return (text or "").replace(config_path, "<repo>/.naroth.json")


def main() -> int:
    if RUNS.exists():
        shutil.rmtree(RUNS)
    RUNS.mkdir(parents=True)
    template = make_template()
    chat_data = json.loads(CHAT_RESULTS.read_text(encoding="utf-8"))
    chat_map = {}
    for item in PROMPTS:
        if item["chat_group"] == "runs":
            for rec in chat_data["runs"]:
                if rec["id"] == item["chat_id"]:
                    chat_map[(item["id"], rec["level"])] = rec
        else:
            for rec in chat_data["supplemental_near_match_runs"]:
                chat_map[(item["id"], rec["level"])] = rec
    records = []
    order = 0
    for item in PROMPTS:
        for level in LEVELS:
            order += 1
            run_dir = RUNS / f"{order:02d}-{item['id']}-{level}"
            repo = run_dir / "repo"
            home = run_dir / "home"
            run_dir.mkdir(parents=True)
            shutil.copytree(template, repo)
            home.mkdir()
            before = snapshot(repo)
            env = os.environ.copy()
            env.update({
                "HOME": str(home),
                "PYTHONDONTWRITEBYTECODE": "1",
                "GIT_CONFIG_NOSYSTEM": "1",
                "HTTP_PROXY": "http://127.0.0.1:9",
                "HTTPS_PROXY": "http://127.0.0.1:9",
                "http_proxy": "http://127.0.0.1:9",
                "https_proxy": "http://127.0.0.1:9",
                "ALL_PROXY": "http://127.0.0.1:9",
                "NO_PROXY": "*",
                "no_proxy": "*",
            })
            cmd = [str(BIN), "--repo", str(repo), "--level", level, "--plain", "-p", item["input"]]
            started = time.monotonic()
            timed_out = False
            try:
                proc = subprocess.run(
                    cmd, cwd=str(repo), env=env, capture_output=True, text=True, timeout=30
                )
                rc = proc.returncode
                stdout = proc.stdout
                stderr = proc.stderr
            except subprocess.TimeoutExpired as exc:
                timed_out = True
                rc = None
                stdout = exc.stdout or ""
                stderr = exc.stderr or ""
                if isinstance(stdout, bytes):
                    stdout = stdout.decode("utf-8", "replace")
                if isinstance(stderr, bytes):
                    stderr = stderr.decode("utf-8", "replace")
            elapsed = round(time.monotonic() - started, 3)
            after = snapshot(repo)
            new_files = sorted(set(after) - set(before))
            missing_files = sorted(set(before) - set(after))
            changed_files = sorted(
                name for name in set(before) & set(after) if before[name] != after[name]
            )
            config_path = str(repo / ".naroth.json")
            raw_reply = stdout.strip() if stdout.strip() else stderr.strip()
            prefix = "naroth: error: "
            body = raw_reply[len(prefix):] if raw_reply.startswith(prefix) else raw_reply
            chat_rec = chat_map[(item["id"], level)]
            chat_reply = chat_rec.get("reply") or ""
            chat_config = chat_rec.get("config_path") or ""
            body_norm = norm(body, config_path)
            chat_norm = norm(chat_reply, chat_config)
            rec = {
                "order": order,
                "id": item["id"],
                "prompt": item["input"],
                "expected": item["expected"],
                "level": level,
                "repo": str(repo),
                "config_path": config_path,
                "cmd": cmd,
                "exit_code": rc,
                "timed_out": timed_out,
                "elapsed_seconds": elapsed,
                "stdout": stdout,
                "stderr": stderr,
                "one_shot_reply": raw_reply,
                "one_shot_body": body,
                "one_shot_has_error_prefix": raw_reply.startswith(prefix),
                "chat_reply": chat_reply,
                "chat_exit_code": chat_rec.get("exit_code"),
                "chat_norm": chat_norm,
                "one_shot_norm": body_norm,
                "body_matches_chat": body_norm == chat_norm,
                "files_unchanged": not (new_files or missing_files or changed_files),
                "new_files": new_files,
                "missing_files": missing_files,
                "changed_files": changed_files,
                "hello_unchanged": after.get("hello.py") == before.get("hello.py"),
                "notes_unchanged": after.get("notes.txt") == before.get("notes.txt"),
                "naroth_config_exists": (repo / ".naroth.json").exists(),
                "naroth_runs_exists": (repo / ".git" / "naroth-runs").exists(),
            }
            records.append(rec)
            print(
                f"{order:02d} {item['id']} {level}: rc={rc} "
                f"reply={raw_reply!r} body_match={rec['body_matches_chat']}",
                flush=True,
            )
    OUT.write_text(
        json.dumps(
            {
                "target_commit": "b454444ee421b339f430fd8f3c6a52a3b231c2f9",
                "parent": "2ff78c24f5c60ec93f59aaf503a092e88adeb0ef",
                "mode": "one-shot -p --plain",
                "levels": LEVELS,
                "run_count": len(records),
                "runs": records,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    shutil.rmtree(RUNS)
    print(f"WROTE {OUT} runs={len(records)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
