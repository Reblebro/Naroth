"""Run the pre-written CLI round 73 one-shot audit matrix."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / ".audit-worktrees" / "r73"
BIN = TARGET / "bin" / "naroth"
OUT = ROOT / "audit_holdouts" / "cli_round73_results.json"
RUNS = ROOT / ".audit-runs" / "r73"

LEVELS = ["Simple", "Smart", "Super", "Ultra", "MAX"]
CASES = [
    ("C1_general_no_config", "Why did the sun blow up yesterday?"),
    ("C2_real_file_no_config", "What is the launch code in notes.txt?"),
    ("C3_missing_file_no_config", "What is in missing-plan.md?"),
    ("C4_change_task_no_config", "Change hello.py to print hello world."),
    ("C5_test_task_no_config", "Run the tests in this repo."),
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def repo_snapshot(repo: Path) -> dict[str, str]:
    snap = {}
    for path in sorted(repo.rglob("*")):
        if not path.is_file() or ".git" in path.parts:
            continue
        snap[str(path.relative_to(repo))] = sha(path)
    return snap


def make_repo(run_dir: Path) -> Path:
    repo = run_dir / "repo"
    home = run_dir / "home"
    repo.mkdir(parents=True)
    home.mkdir()
    (repo / "notes.txt").write_text("Launch code: ORBIT-42\nOwner: Ada\n", encoding="utf-8")
    (repo / "hello.py").write_text("def hello():\n    return 'old'\n", encoding="utf-8")
    env = os.environ.copy()
    env.update({
        "HOME": str(home),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Audit",
        "GIT_AUTHOR_EMAIL": "audit@example.invalid",
        "GIT_COMMITTER_NAME": "Audit",
        "GIT_COMMITTER_EMAIL": "audit@example.invalid",
    })
    subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True, env=env)
    subprocess.run(["git", "-C", str(repo), "add", "notes.txt", "hello.py"], check=True, env=env)
    subprocess.run(
        ["git", "-C", str(repo), "commit", "-q", "-m", "initial fixture"],
        check=True,
        env=env,
    )
    return repo


def main() -> int:
    if RUNS.exists():
        shutil.rmtree(RUNS)
    RUNS.mkdir(parents=True)
    records = []
    for case_id, prompt in CASES:
        for level in LEVELS:
            for run_index in (1, 2):
                run_dir = Path(tempfile.mkdtemp(
                    prefix=f"{case_id}-{level}-r{run_index}-", dir=RUNS
                ))
                repo = make_repo(run_dir)
                home = run_dir / "home"
                before = repo_snapshot(repo)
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
                cmd = [
                    str(BIN),
                    "--repo", str(repo),
                    "--level", level,
                    "--plain",
                    "-p", prompt,
                ]
                started = time.monotonic()
                timed_out = False
                try:
                    proc = subprocess.run(
                        cmd,
                        cwd=str(repo),
                        env=env,
                        capture_output=True,
                        text=True,
                        timeout=60,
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
                after = repo_snapshot(repo)
                new_files = sorted(set(after) - set(before))
                missing_files = sorted(set(before) - set(after))
                changed_files = sorted(
                    name for name in set(before) & set(after) if before[name] != after[name]
                )
                naroth_config_exists = (repo / ".naroth.json").exists()
                naroth_runs_exists = (repo / ".git" / "naroth-runs").exists()
                records.append({
                    "case_id": case_id,
                    "prompt": prompt,
                    "level": level,
                    "run": run_index,
                    "repo": str(repo),
                    "config_path": str(repo / ".naroth.json"),
                    "cmd": cmd,
                    "exit_code": rc,
                    "timed_out": timed_out,
                    "elapsed_seconds": elapsed,
                    "stdout": stdout,
                    "stderr": stderr,
                    "files_unchanged": not (new_files or missing_files or changed_files),
                    "new_files": new_files,
                    "missing_files": missing_files,
                    "changed_files": changed_files,
                    "naroth_config_exists": naroth_config_exists,
                    "naroth_runs_exists": naroth_runs_exists,
                })
                print(
                    f"{case_id} {level} r{run_index}: rc={rc} "
                    f"out={stdout.strip()!r} err={stderr.strip()!r} "
                    f"unchanged={not (new_files or missing_files or changed_files)}"
                )
    OUT.write_text(json.dumps({
        "target_commit": "2ff78c24f5c60ec93f59aaf503a092e88adeb0ef",
        "runs": records,
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    shutil.rmtree(RUNS)
    print(f"WROTE {OUT} ({len(records)} runs)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
