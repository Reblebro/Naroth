"""Run the round 74 chat-mode prompt matrix at all five levels."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / ".audit-worktrees" / "r74"
BIN = TARGET / "bin" / "naroth"
FIXTURE = ROOT / "audit_holdouts" / "cli_round74_fixture"
PROMPTS_FILE = ROOT / "audit_holdouts" / "cli_round74_prompts.json"
OUT = ROOT / "audit_holdouts" / "cli_round74_results.json"
RUNS = ROOT / ".audit-runs" / "r74" / "runs"
LEVELS = ["Simple", "Smart", "Super", "Ultra", "MAX"]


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


def extract_chat_reply(stdout: str, level: str | None = None,
                      config_path: str | None = None) -> str | None:
    if level:
        prompt_marker = f"OMNIVARETH [{level}] > "
        positions = []
        search_from = 0
        while True:
            found = stdout.find(prompt_marker, search_from)
            if found < 0:
                break
            positions.append(found)
            search_from = found + len(prompt_marker)
        if positions:
            pindex = positions[-2] if len(positions) >= 2 else positions[-1]
            tail = stdout[pindex + len(prompt_marker):]
            if tail.startswith("╭─ NAROTH // "):
                newline = tail.find("\n")
                body = []
                for line in tail[newline + 1:].splitlines():
                    if line.startswith("╰"):
                        break
                    if line.startswith("│"):
                        text = line[1:]
                        if text.endswith("│"):
                            text = text[:-1]
                        body.append(text.strip())
                text = " ".join(part for part in body if part)
                text = " ".join(text.split())
                if config_path and "/workspace/" in text:
                    start = text.find("/workspace/")
                    end = text.find(".naroth.json", start)
                    if end >= 0:
                        end += len(".naroth.json")
                        segment = text[start:end]
                        if segment.replace(" ", "") == config_path:
                            text = text[:start] + config_path + text[end:]
                return text
            first_line = tail.splitlines()[0].strip() if tail.splitlines() else ""
            if first_line:
                return first_line
    marker = "╭─ NAROTH // "
    index = stdout.rfind(marker)
    if index < 0:
        return None
    tail = stdout[index:]
    newline = tail.find("\n")
    if newline < 0:
        return None
    body = []
    for line in tail[newline + 1:].splitlines():
        if line.startswith("╰"):
            break
        if line.startswith("│"):
            text = line[1:]
            if text.endswith("│"):
                text = text[:-1]
            body.append(text.strip())
    text = " ".join(part for part in body if part)
    return " ".join(text.split())


def main() -> int:
    if RUNS.exists():
        shutil.rmtree(RUNS)
    RUNS.mkdir(parents=True)
    template = make_template()
    pdata = json.loads(PROMPTS_FILE.read_text(encoding="utf-8"))
    records = []
    order = 0
    for item in pdata["prompts"]:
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
            cmd = [str(BIN), "chat", "--repo", str(repo), "--level", level, "--plain"]
            started = time.monotonic()
            timed_out = False
            try:
                proc = subprocess.run(
                    cmd,
                    cwd=str(repo),
                    env=env,
                    input=item["input"] + "\n",
                    capture_output=True,
                    text=True,
                    timeout=30,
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
            rec = {
                "order": order,
                "id": item["id"],
                "prompt": item["input"],
                "expected": item["expected"],
                "level": level,
                "repo": str(repo),
                "config_path": str(repo / ".naroth.json"),
                "exit_code": rc,
                "timed_out": timed_out,
                "elapsed_seconds": elapsed,
                "reply": extract_chat_reply(stdout, level, str(repo / ".naroth.json")),
                "stdout": stdout,
                "stderr": stderr,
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
                f"{order:02d} {item['id']} {level}: rc={rc} reply={rec['reply']!r} "
                f"unchanged={rec['files_unchanged']}",
                flush=True,
            )
    OUT.write_text(
        json.dumps(
            {
                "target_commit": "b454444ee421b339f430fd8f3c6a52a3b231c2f9",
                "parent": "2ff78c24f5c60ec93f59aaf503a092e88adeb0ef",
                "mode": "chat --plain",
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
