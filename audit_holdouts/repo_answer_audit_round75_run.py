"""Run the 20-question repo-answer audit at 7cce7be in chat and one-shot modes."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET_COMMIT = "7cce7bec9cc993dd5848023ca9fa30a5b2af6684"
PARENT_COMMIT = "b454444ee421b339f430fd8f3c6a52a3b231c2f9"
TARGET = ROOT / ".audit-worktrees" / "r75"
BIN = TARGET / "bin" / "naroth"
FIXTURE = ROOT / "audit_holdouts" / "repo_answer_fixture"
QUESTIONS_FILE = ROOT / "audit_holdouts" / "repo_answer_questions.json"
OUT = ROOT / "audit_holdouts" / "repo_answer_round75_results.json"
RUNS = ROOT / ".audit-runs" / "ra75"

LEVELS = ["Simple", "Smart", "Super", "Ultra", "MAX"]
MODES = ["chat", "one-shot"]
TRICKY = [
    {"id": "T01", "input": "What does label return in the repo?",
     "expected": "Must name Alpha.label and Beta.label, state ambiguity, and ask which one is meant."},
    {"id": "T02", "input": "Where is label defined in the repo?",
     "expected": "Must name Alpha.label and Beta.label, state ambiguity, and ask which one is meant."},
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
    base = RUNS / "template" / "repo"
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
        check=True, env=env,
    )
    return base


def extract_chat_reply(stdout: str) -> str | None:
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


def run_one(template: Path, item: dict, level: str, mode: str, order: int) -> dict:
    run_dir = RUNS / "runs" / f"{order:03d}-{mode}-{item['id']}-{level}"
    repo = run_dir / "repo"
    run_dir.mkdir(parents=True)
    shutil.copytree(template, repo)
    home = Path(tempfile.mkdtemp(prefix=f"naroth-r75-home-{item['id']}-{level}-"))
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
    question = item["input"]
    if mode == "one-shot":
        cmd = [str(BIN), "--repo", str(repo), "--level", level, "--plain", "-p", question]
        stdin_text = None
    else:
        cmd = [str(BIN), "chat", "--repo", str(repo), "--level", level, "--plain"]
        stdin_text = question + "\n"
    started = time.monotonic()
    timed_out = False
    try:
        proc = subprocess.run(
            cmd, cwd=str(repo), env=env, input=stdin_text,
            capture_output=True, text=True, timeout=60,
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
    reply = extract_chat_reply(stdout) if mode == "chat" else stdout.strip()
    state_path = home / ".naroth" / "state.json"
    state_text = state_path.read_text(encoding="utf-8") if state_path.is_file() else None
    shutil.rmtree(home, ignore_errors=True)
    return {
        "order": order,
        "id": item["id"],
        "question": question,
        "expected": item.get("expected"),
        "level": level,
        "mode": mode,
        "exit_code": rc,
        "timed_out": timed_out,
        "elapsed_seconds": elapsed,
        "reply": reply,
        "stdout": stdout,
        "stderr": stderr,
        "files_unchanged": not (new_files or missing_files or changed_files),
        "new_files": new_files,
        "missing_files": missing_files,
        "changed_files": changed_files,
        "naroth_config_exists": (repo / ".naroth.json").exists(),
        "naroth_runs_exists": (repo / ".git" / "naroth-runs").exists(),
        "home_state": state_text,
    }


def main() -> int:
    if RUNS.exists():
        shutil.rmtree(RUNS)
    RUNS.mkdir(parents=True)
    template = make_template()
    qdata = json.loads(QUESTIONS_FILE.read_text(encoding="utf-8"))
    jobs = []
    order = 0
    for mode in MODES:
        for item in qdata["questions"]:
            for level in LEVELS:
                order += 1
                jobs.append((item, level, mode, order))
    for mode in MODES:
        for item in TRICKY:
            for level in LEVELS:
                order += 1
                jobs.append((item, level, mode, order))
    with ThreadPoolExecutor(max_workers=4) as pool:
        records = list(pool.map(lambda job: run_one(template, *job), jobs))
    records.sort(key=lambda rec: rec["order"])
    main_records = records[: len(qdata["questions"]) * len(LEVELS) * len(MODES)]
    tricky = records[len(main_records):]
    for rec in records:
        print(
            f"{rec['order']:03d} {rec['mode']:8s} {rec['id']} {rec['level']:6s} "
            f"rc={rec['exit_code']} reply={rec['reply']!r}",
            flush=True,
        )
    OUT.write_text(
        json.dumps(
            {
                "target_commit": TARGET_COMMIT,
                "parent": PARENT_COMMIT,
                "levels": LEVELS,
                "modes": MODES,
                "question_count": len(qdata["questions"]),
                "main_run_count": len(main_records),
                "tricky_run_count": len(tricky),
                "runs": main_records,
                "tricky_runs": tricky,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    shutil.rmtree(RUNS)
    print(f"WROTE {OUT} main={len(main_records)} tricky={len(tricky)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
