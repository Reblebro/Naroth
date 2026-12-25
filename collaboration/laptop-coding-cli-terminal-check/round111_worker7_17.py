#!/usr/bin/env python3
"""Re-run Worker 7's 17-row task set from work/accuracy-auditor (b410caaa) on Round 108.

The set lives in audit_holdouts/cli_capability_72f54eb_tasks.json and its
runner in audit_holdouts/cli_capability_72f54eb_run.py. This script imports the
runner without editing it or the task files, points its tree/output paths at
the exact old (8fbbac3) or new (da0da56e) worktree, and runs all 17 tasks.

Usage: round111_worker7_17.py old|head
Writes round111_worker7_<tag>_results.json plus a task snapshot and logs.
Does not edit the branch's task set, runner, results, logs, or any worktree.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parent.parent
RUNNER = WORKSPACE / "audit_holdouts" / "cli_capability_72f54eb_run.py"
TASKS_JSON = WORKSPACE / "audit_holdouts" / "cli_capability_72f54eb_tasks.json"
TREES = {
    "old": (
        Path("/tmp/naroth-cli-head-r110-24405f95"),
        "4b9d253d553b912af5d7fb52e3ea4e32272279ad",
    ),
    "head": (
        Path("/tmp/naroth-cli-head-r111-24405f95"),
        "d661805e2150fad74bde92005169dfcef857aa1a",
    ),
}


def git(args: list[str], target: Path) -> str:
    proc = subprocess.run(
        ["git", "-c", f"safe.directory={target}", "-C", str(target), *args],
        capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip())
    return proc.stdout.strip()


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in TREES:
        print("usage: round111_worker7_17.py old|head", file=sys.stderr)
        return 2
    tag = sys.argv[1]
    tree, head = TREES[tag]
    if git(["rev-parse", "HEAD"], tree) != head:
        print(f"wrong tree head for {tag}", file=sys.stderr)
        return 2
    spec = importlib.util.spec_from_file_location("worker7_run", RUNNER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    branch_tasks = json.loads(TASKS_JSON.read_text(encoding="utf-8"))

    mod.TARGET_COMMIT = head
    mod.WORKTREE = tree
    mod.BIN = tree / "bin" / "naroth"
    mod.OUT_DIR = HERE
    mod.TASKS_PATH = HERE / f"round111_worker7_{tag}_tasks_snapshot.json"
    mod.RESULTS_PATH = HERE / f"round111_worker7_{tag}_results.json"
    mod.LOGS_DIR = HERE / f"round111_worker7_{tag}_logs"
    mod.TASKS = branch_tasks["tasks"]

    captured = io.StringIO()
    with contextlib.redirect_stdout(captured):
        rc = mod.main()
    lines = captured.getvalue().splitlines()
    for line in lines:
        print(line, flush=True)
    payload = {
        "tree": str(tree),
        "head": head,
        "branch_task_commit": "b410caaabcbeaae7aa158ab1fb4831ab5a9335a3",
        "runner_files_untouched": True,
        "runner_tasks_equal_json": mod.TASKS == branch_tasks["tasks"],
        "fixture_equal_json": mod.FIXTURE == branch_tasks["fixture_files"],
        "runner_returncode": rc,
        "stdout_lines": lines,
        "worktree_clean_after": git(["status", "--porcelain"], tree) == "",
        "results_file": mod.RESULTS_PATH.name,
    }
    results = json.loads(mod.RESULTS_PATH.read_text(encoding="utf-8"))
    payload["summary"] = results.get("summary")
    rows = [
        {
            "id": item["id"],
            "level": item["level"],
            "kind": item["kind"],
            "shape": item["shape"],
            "prompt": item["prompt"],
            "passed": item["passed"],
            "reason": item["reason"],
            "reply": item.get("reply", ""),
        }
        for item in results.get("results", [])
    ]
    payload["rows"] = rows
    out_path = HERE / f"round111_worker7_{tag}.json"
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
                        encoding="utf-8")
    passed = sum(1 for row in rows if row["passed"])
    print(f"WORKER7 {tag.upper()} SCORE {passed}/{len(rows)} "
          f"rc={rc} clean={payload['worktree_clean_after']}")
    for row in rows:
        print(f"  {row['id']} {row['level']} {row['shape']}: "
              f"{'PASS' if row['passed'] else 'FAIL'} | {row['reason']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
