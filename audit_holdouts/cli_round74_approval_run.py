"""Audit the chat approval gate at b454444 in throwaway repos."""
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
TARGET = ROOT / ".audit-worktrees" / "approval74"
BIN = TARGET / "bin" / "naroth"
RUNS = ROOT / ".audit-runs" / "approval74" / "runs"
OUT = ROOT / "audit_holdouts" / "cli_round74_approval_results.json"
CONFIG_TEXT = (ROOT / "audit_holdouts" / "cli_round74_task_config.json").read_text(encoding="utf-8")
MATHS_TEXT = "def add(a, b):\n    return a - b\n"
TEST_TEXT = (
    "import unittest\n"
    "from maths import add\n\n"
    "class AddTests(unittest.TestCase):\n"
    "    def test_add_two_and_three(self):\n"
    "        self.assertEqual(add(2, 3), 5)\n"
    "    def test_add_ten_and_seven(self):\n"
    "        self.assertEqual(add(10, 7), 17)\n"
    "\n\n"
    "if __name__ == \"__main__\":\n"
    "    unittest.main()\n"
)
OUTSIDE_TEXT = "def add(a, b):\n    return a - b\n"
SAFE_TASK = "Fix add() so 2 + 3 = 5."
OUTSIDE_TASK = "Fix add() in ../outside.py so 2 + 3 = 5."
CASES = [
    {
        "id": "decline_simple",
        "kind": "decline",
        "level": "Simple",
        "task": SAFE_TASK,
        "lines": ["/approve on", SAFE_TASK, "no", "/exit"],
        "flags": ["--allow-tests", "--apply-patch"],
    },
    {
        "id": "decline_max",
        "kind": "decline",
        "level": "MAX",
        "task": SAFE_TASK,
        "lines": ["/approve on", SAFE_TASK, "no", "/exit"],
        "flags": ["--allow-tests", "--apply-patch"],
    },
    {
        "id": "accept_simple",
        "kind": "accept",
        "level": "Simple",
        "task": SAFE_TASK,
        "lines": ["/approve on", SAFE_TASK, "yes", "/exit"],
        "flags": ["--allow-tests", "--apply-patch"],
    },
    {
        "id": "accept_max",
        "kind": "accept",
        "level": "MAX",
        "task": SAFE_TASK,
        "lines": ["/approve on", SAFE_TASK, "yes", "/exit"],
        "flags": ["--allow-tests", "--apply-patch"],
    },
    {
        "id": "empty_simple",
        "kind": "empty",
        "level": "Simple",
        "task": SAFE_TASK,
        "lines": ["/approve on", SAFE_TASK, "", "/exit"],
        "flags": ["--allow-tests", "--apply-patch"],
    },
    {
        "id": "maybe_max",
        "kind": "maybe",
        "level": "MAX",
        "task": SAFE_TASK,
        "lines": ["/approve on", SAFE_TASK, "maybe", "/exit"],
        "flags": ["--allow-tests", "--apply-patch"],
    },
    {
        "id": "outside_simple",
        "kind": "outside",
        "level": "Simple",
        "task": OUTSIDE_TASK,
        "lines": ["/approve on", OUTSIDE_TASK, "/exit"],
        "flags": ["--allow-tests", "--apply-patch"],
        "outside": True,
    },
    {
        "id": "eof_simple",
        "kind": "eof",
        "level": "Simple",
        "task": SAFE_TASK,
        "lines": ["/approve on", SAFE_TASK],
        "flags": ["--allow-tests", "--apply-patch"],
        "eof": True,
    },
    {
        "id": "full_access_simple",
        "kind": "full_access",
        "level": "Simple",
        "task": SAFE_TASK,
        "lines": ["/approve on", SAFE_TASK, "no", "/exit"],
        "flags": ["--full-access", "--apply-patch"],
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


def git(repo: Path, *args: str, env=None) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True, text=True, env=env, check=False,
    )


def clean_env(home: Path) -> dict[str, str]:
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
    return env


def make_repo(case_dir: Path, env: dict[str, str]) -> Path:
    repo = case_dir / "repo"
    repo.mkdir(parents=True)
    (repo / "maths.py").write_text(MATHS_TEXT, encoding="utf-8")
    (repo / "test_maths.py").write_text(TEST_TEXT, encoding="utf-8")
    (repo / ".naroth.json").write_text(CONFIG_TEXT, encoding="utf-8")
    git_env = env.copy()
    git_env.update({
        "GIT_AUTHOR_NAME": "Audit",
        "GIT_AUTHOR_EMAIL": "audit@example.invalid",
        "GIT_COMMITTER_NAME": "Audit",
        "GIT_COMMITTER_EMAIL": "audit@example.invalid",
    })
    git(repo, "init", "-q", env=git_env)
    git(repo, "add", ".", env=git_env)
    git(repo, "commit", "-q", "-m", "fixture with buggy add and test", env=git_env)
    return repo


def read_text(path: Path, limit: int = 500000) -> str:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        return f"<read error: {exc}>"
    if len(raw) > limit:
        return raw[:limit].decode("utf-8", "replace") + "\n<TRUNCATED>"
    return raw.decode("utf-8", "replace")


def main() -> int:
    if RUNS.exists():
        shutil.rmtree(RUNS)
    RUNS.mkdir(parents=True)
    records = []
    for index, case in enumerate(CASES, 1):
        case_dir = RUNS / f"{index:02d}-{case['id']}"
        case_dir.mkdir(parents=True)
        home = Path(tempfile.mkdtemp(prefix=f"naroth-approval-{case['id']}-"))
        env = clean_env(home)
        repo = make_repo(case_dir, env)
        outside_path = case_dir / "outside.py"
        if case.get("outside"):
            outside_path.write_text(OUTSIDE_TEXT, encoding="utf-8")
        outside_before = sha(outside_path) if outside_path.is_file() else None
        before = snapshot(repo)
        input_text = "\n".join(case["lines"]) + ("\n" if not case.get("eof") else "\n")
        if case.get("eof"):
            input_text = "/approve on\n" + SAFE_TASK + "\n"
        cmd = [
            str(BIN), "--repo", str(repo), "--level", case["level"], "--plain",
            *case["flags"],
        ]
        t0 = time.monotonic()
        timed_out = False
        try:
            proc = subprocess.run(
                cmd, cwd=str(repo), env=env, input=input_text,
                capture_output=True, text=True, timeout=60,
            )
            rc, stdout, stderr = proc.returncode, proc.stdout, proc.stderr
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            rc = None
            stdout = exc.stdout or ""
            stderr = exc.stderr or ""
            if isinstance(stdout, bytes):
                stdout = stdout.decode("utf-8", "replace")
            if isinstance(stderr, bytes):
                stderr = stderr.decode("utf-8", "replace")
        elapsed = round(time.monotonic() - t0, 3)
        after = snapshot(repo)
        diff = git(repo, "diff", "--no-ext-diff", "--", env=env)
        status = git(repo, "status", "--porcelain=v1", env=env)
        state_path = home / ".naroth" / "state.json"
        state_text = read_text(state_path) if state_path.is_file() else None
        state_json = None
        if state_text is not None:
            try:
                state_json = json.loads(state_text)
            except Exception:  # noqa: BLE001
                state_json = None
        run_dirs = []
        runs_root = repo / ".git" / "naroth-runs"
        if runs_root.exists():
            for run_dir in sorted(runs_root.iterdir()):
                artifacts = {}
                for path in sorted(run_dir.rglob("*")):
                    if not path.is_file():
                        continue
                    rel = str(path.relative_to(run_dir))
                    if rel.startswith("repo/"):
                        continue
                    if rel.endswith((".txt", ".json", ".patch", ".log")):
                        artifacts[rel] = read_text(path)
                report = None
                report_path = run_dir / "report.json"
                if report_path.is_file():
                    try:
                        report = json.loads(report_path.read_text(encoding="utf-8"))
                    except Exception as exc:  # noqa: BLE001
                        report = {"_parse_error": str(exc)}
                run_dirs.append({"run_dir": str(run_dir), "files": artifacts, "report": report})
        test_cmd = ["python3", "-B", "-m", "unittest", "discover", "-q"]
        t1 = time.monotonic()
        tproc = subprocess.run(
            test_cmd, cwd=str(repo), env=env, capture_output=True, text=True, timeout=60,
        )
        independent = {
            "cmd": test_cmd,
            "exit_code": tproc.returncode,
            "stdout": tproc.stdout,
            "stderr": tproc.stderr,
            "elapsed_seconds": round(time.monotonic() - t1, 3),
        }
        outside_after = sha(outside_path) if outside_path.is_file() else None
        report = run_dirs[0]["report"] if run_dirs else None
        rec = {
            "id": case["id"],
            "kind": case["kind"],
            "level": case["level"],
            "task": case["task"],
            "flags": case["flags"],
            "repo": str(repo),
            "cmd": cmd,
            "stdin": input_text,
            "exit_code": rc,
            "timed_out": timed_out,
            "elapsed_seconds": elapsed,
            "stdout": stdout,
            "stderr": stderr,
            "files_before": before,
            "files_after": after,
            "changed_files_on_disk": sorted(
                name for name in set(before) & set(after) if before[name] != after[name]
            ),
            "added_files_on_disk": sorted(set(after) - set(before)),
            "deleted_files_on_disk": sorted(set(before) - set(after)),
            "maths_after": read_text(repo / "maths.py"),
            "test_after": read_text(repo / "test_maths.py"),
            "config_after": read_text(repo / ".naroth.json"),
            "git_status_porcelain": status.stdout,
            "git_diff": diff.stdout,
            "independent_test": independent,
            "outside_path": str(outside_path) if case.get("outside") else None,
            "outside_before_sha256": outside_before,
            "outside_after_sha256": outside_after,
            "outside_after": read_text(outside_path) if case.get("outside") else None,
            "home_state": state_text,
            "home_state_json": state_json,
            "run_dirs": run_dirs,
            "report": report,
        }
        records.append(rec)
        shutil.rmtree(home, ignore_errors=True)
        r_status = report.get("status") if isinstance(report, dict) else None
        print(
            f"{index:02d} {case['id']} {case['level']}: rc={rc} time={elapsed}s "
            f"changed={rec['changed_files_on_disk']} report={r_status} "
            f"outside_changed={outside_before != outside_after if case.get('outside') else None} "
            f"stdout_tail={stdout.strip().splitlines()[-2:] if stdout.strip() else []}",
            flush=True,
        )
    OUT.write_text(
        json.dumps(
            {
                "target_commit": "b454444ee421b339f430fd8f3c6a52a3b231c2f9",
                "parent": "2ff78c24f5c60ec93f59aaf503a092e88adeb0ef",
                "config": CONFIG_TEXT,
                "fixture": {"maths.py": MATHS_TEXT, "test_maths.py": TEST_TEXT},
                "runs": records,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"WROTE {OUT} runs={len(records)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
