#!/usr/bin/env python3
"""Run the 10-row change-task holdout at Simple and MAX.

Read-only CLI source: extracted from the exact commit with `git archive`.
Each row runs in a throwaway sandbox Git repo with a fresh HOME.
Rows pass only when the expected source file is the only changed file,
the row's own test command really ran, and the patched repo passes its tests.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CASES = ROOT / "collaboration" / "laptop-cli-change-holdout-10.json"


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def extract_source(commit: str, dest: Path) -> tuple[Path, str]:
    archive = subprocess.run(
        ["git", "-c", f"safe.directory={ROOT}", "-C", str(ROOT), "archive", commit, "naroth"],
        check=True, capture_output=True,
    ).stdout
    archive_sha = hashlib.sha256(archive).hexdigest()
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as bundle:
        bundle.extractall(dest, filter="data")
    cli_root = dest / "naroth"
    if not (cli_root / "naroth_cli" / "__main__.py").is_file():
        raise RuntimeError("extracted tree has no naroth_cli package")
    return cli_root, archive_sha


def make_repo(repo: Path, files: dict[str, str]) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    for rel, content in sorted(files.items()):
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
    subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
    ident = ["-c", "user.name=Holdout Fixture", "-c", "user.email=holdout@example.invalid"]
    subprocess.run(["git", "-C", str(repo), *ident, "add", "."], check=True)
    subprocess.run(["git", "-C", str(repo), *ident, "commit", "-qm", "holdout change fixture"], check=True)


def run_argv(argv: list[str], cwd: Path, env: dict, timeout: int) -> dict:
    try:
        proc = subprocess.run(argv, cwd=str(cwd), env=env, capture_output=True, text=True, timeout=timeout)
        return {
            "argv": argv, "exit_code": proc.returncode,
            "stdout": proc.stdout, "stderr": proc.stderr, "timeout": False,
        }
    except subprocess.TimeoutExpired as exc:
        return {
            "argv": argv, "exit_code": None,
            "stdout": exc.stdout if isinstance(exc.stdout, str) else "",
            "stderr": exc.stderr if isinstance(exc.stderr, str) else "",
            "timeout": True,
        }


def git_out(repo: Path, args: list[str]) -> str:
    proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True)
    return proc.stdout


def find_report(repo: Path) -> Path | None:
    runs = repo / ".git" / "naroth-runs"
    if not runs.is_dir():
        return None
    reports = sorted(runs.glob("*/report.json"), key=lambda p: p.stat().st_mtime)
    return reports[-1] if reports else None


def run_row(cli_root: Path, row: dict, level: str, prompt: str, temp: Path, timeout: int) -> dict:
    sandbox = temp / "rows" / f"{row['id']}-{level}"
    repo = sandbox / "repo"
    home = sandbox / "home"
    home.mkdir(parents=True, exist_ok=True)
    make_repo(repo, row["files"])
    test_argv = list(row["test_argv"])
    env_base = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": str(home),
        "PYTHONPATH": str(cli_root),
        "PYTHONNOUSERSITE": "1",
        "TERM": "dumb",
        "NO_COLOR": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "COLUMNS": "240",
        "LINES": "50",
    }
    before_test_path = repo / row["test_file"]
    config_path = repo / ".naroth.json"
    before_hashes = {
        row["test_file"]: _sha256_text(before_test_path.read_text(encoding="utf-8")),
        ".naroth.json": _sha256_text(config_path.read_text(encoding="utf-8")),
    }
    baseline = run_argv(test_argv, repo, env_base, 60)
    baseline_text = baseline["stdout"] + baseline["stderr"]
    precondition_ok = (
        baseline["exit_code"] not in (0, None)
        and "FAILED (failures=1)" in baseline_text
        and "Ran 1 test" in baseline_text
    )
    cli_argv = [
        sys.executable, "-B", "-m", "naroth_cli", "--plain", "--level", level,
        "--repo", str(repo), "--allow-tests", "--apply-patch", "--json",
        "-p", prompt,
    ]
    cli_run = run_argv(cli_argv, repo, env_base, timeout)
    cli_json = None
    try:
        cli_json = json.loads(cli_run["stdout"])
    except Exception:
        cli_json = None
    report_path = find_report(repo)
    report = None
    if report_path is not None:
        try:
            report = json.loads(report_path.read_text(encoding="utf-8"))
        except Exception:
            report = None
    after_hashes = {
        row["test_file"]: _sha256_text(before_test_path.read_text(encoding="utf-8")) if before_test_path.exists() else None,
        ".naroth.json": _sha256_text(config_path.read_text(encoding="utf-8")) if config_path.exists() else None,
    }
    test_source_unchanged = before_hashes == after_hashes
    changed_out = subprocess.run(
        ["git", "-C", str(repo), "diff", "--name-only"], capture_output=True, text=True, check=True
    ).stdout
    changed_files = [line.strip() for line in changed_out.splitlines() if line.strip()]
    status_out = subprocess.run(
        ["git", "-C", str(repo), "status", "--porcelain"], capture_output=True, text=True, check=True
    ).stdout
    untracked = [line[3:].strip() for line in status_out.splitlines() if line.startswith("??")]
    diff_out = subprocess.run(
        ["git", "-C", str(repo), "diff"], capture_output=True, text=True, check=True
    ).stdout
    post_test = run_argv(test_argv, repo, env_base, 60)
    post_text = post_test["stdout"] + post_test["stderr"]
    post_tests_ran = "Ran 1 test" in post_text and post_test["exit_code"] == 0 and "OK" in post_text
    report_tests = (report or {}).get("tests") if isinstance(report, dict) else None
    after_info = report_tests.get("after") if isinstance(report_tests, dict) else None
    baseline_info = report_tests.get("baseline") if isinstance(report_tests, dict) else None
    after_output = str((after_info or {}).get("output") or "")
    report_tests_ran = "Ran 1 test" in after_output and "OK" in after_output
    report_status = (report or {}).get("status") if isinstance(report, dict) else None
    report_pass = report_status in ("passed_verified", "passed_unverified")
    apply_status = ((report or {}).get("apply") or {}).get("status") if isinstance(report, dict) else None
    fixed = bool(
        precondition_ok
        and test_source_unchanged
        and changed_files == [row["module"]]
        and not untracked
        and post_tests_ran
        and report_tests_ran
        and report_pass
        and apply_status == "applied"
    )
    record = {
        "row_id": row["id"],
        "name": row["name"],
        "shape": row["shape"],
        "level": level,
        "module": row["module"],
        "test_file": row["test_file"],
        "prompt": prompt,
        "fixture_files": row["files"],
        "precondition": {
            "baseline_test_argv": test_argv,
            "baseline_exit_code": baseline["exit_code"],
            "baseline_one_failure": precondition_ok,
            "baseline_output": baseline_text,
        },
        "cli": {
            "argv": cli_argv,
            "exit_code": cli_run["exit_code"],
            "timeout": cli_run["timeout"],
            "stdout": cli_run["stdout"],
            "stderr": cli_run["stderr"],
            "json": cli_json,
        },
        "report_path": str(report_path) if report_path else None,
        "report": report,
        "post_cli": {
            "changed_files": changed_files,
            "untracked": untracked,
            "diff": diff_out,
            "test_source_unchanged": test_source_unchanged,
            "before_hashes": before_hashes,
            "after_hashes": after_hashes,
            "post_test_exit_code": post_test["exit_code"],
            "post_test_output": post_text,
            "post_tests_ran_and_passed": post_tests_ran,
            "report_status": report_status,
            "report_after_test_status": (after_info or {}).get("status") if isinstance(after_info, dict) else None,
            "report_baseline_test_status": (baseline_info or {}).get("status") if isinstance(baseline_info, dict) else None,
            "report_tests_ran_and_passed": report_tests_ran,
            "apply_status": apply_status,
        },
        "fixed": fixed,
        "outcome": "fixed" if fixed else "fail",
    }
    return record


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args()
    data = json.loads(args.cases.read_text(encoding="utf-8"))
    out_path = args.out or (ROOT / "collaboration" / f"laptop-cli-change-holdout-{args.commit[:8]}-results.json")
    temp = Path(tempfile.mkdtemp(prefix="naroth-cli-change-holdout-"))
    runs: list[dict] = []
    try:
        cli_root, archive_sha = extract_source(args.commit, temp / "source")
        for level in data["levels"]:
            for row in data["rows"]:
                rec = run_row(cli_root, row, level, data["prompt"], temp, args.timeout)
                runs.append(rec)
                p = rec["post_cli"]
                print(
                    f"{row['id']} {level}: fixed={rec['fixed']} cli_exit={rec['cli']['exit_code']} "
                    f"cli_status={p['report_status']} changed={p['changed_files']} "
                    f"after={p['report_after_test_status']} post_ok={p['post_tests_ran_and_passed']}"
                )
        summary = {
            "rows": len(data["rows"]),
            "total_runs": len(runs),
            "by_level": {
                level: {
                    "fixed": sum(1 for r in runs if r["level"] == level and r["fixed"]),
                    "not_fixed": sum(1 for r in runs if r["level"] == level and not r["fixed"]),
                    "total": sum(1 for r in runs if r["level"] == level),
                }
                for level in data["levels"]
            },
            "rows_fixed_both": [
                row["id"] for row in data["rows"]
                if all(r["fixed"] for r in runs if r["row_id"] == row["id"])
            ],
            "rows_not_fixed_both": [
                row["id"] for row in data["rows"]
                if not all(r["fixed"] for r in runs if r["row_id"] == row["id"])
            ],
        }
        payload = {
            "schema": "naroth-laptop-cli-change-holdout-v1",
            "commit": args.commit,
            "cases_file": args.cases.name,
            "prompt": data["prompt"],
            "levels": data["levels"],
            "row_count": len(data["rows"]),
            "runner": "collaboration/run_laptop_cli_change_holdout.py",
            "source": {"mode": "git_archive_commit", "commit": args.commit, "archive_sha256": archive_sha},
            "summary": summary,
            "runs": runs,
        }
        out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"wrote {len(runs)} runs to {out_path}")
        for level in data["levels"]:
            e = summary["by_level"][level]
            print(f"{level}: {e['fixed']}/{e['total']} fixed")
        print("fixed both:", summary["rows_fixed_both"])
        print("not fixed both:", summary["rows_not_fixed_both"])
        return 0
    finally:
        shutil.rmtree(temp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
