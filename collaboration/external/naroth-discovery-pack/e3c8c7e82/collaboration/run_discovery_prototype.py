#!/usr/bin/env python3
"""Run the discovery prototype against the local experiment repositories."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "naroth"))

from naroth_cli import discovery_prototype

FIXTURES = ROOT / "collaboration" / "discovery_prototype_fixtures"
PROMPT = "One test fails. Fix the code."
ORIGINAL_REPOS = (
    "shop_total", "page_order", "access_level", "sale_price", "scores_average",
    "helper_share", "indirect_total", "duplicate_name",
)
NEW_REPOS = (
    "pytest_total", "helper_assert", "nonliteral_oracle", "exception_expected",
    "unexpected_exception",
)
REPOS = ORIGINAL_REPOS + NEW_REPOS
NO_DEFECT_REPOS = ("all_good", "all_good_pytest")


def make_git_repo(source: Path, destination: Path) -> None:
    shutil.copytree(source, destination)
    for command in (
        ["git", "init", "-q"],
        ["git", "config", "user.email", "prototype@example.invalid"],
        ["git", "config", "user.name", "Prototype"],
        ["git", "add", "."],
        ["git", "commit", "-q", "-m", "fixture"],
    ):
        subprocess.run(command, cwd=destination, check=True)


def summarize(name: str, report: dict) -> dict:
    planner = report["planner"]
    failure = report.get("failure") or {}
    return {
        "repo": name,
        "status": report["status"],
        "accepted": report["status"] in ("passed", "refused"),
        "baseline": report["tests"]["baseline"].get("status"),
        "after": report["tests"]["after"].get("status"),
        "failure_test": failure.get("test_id"),
        "failure_kind": failure.get("kind"),
        "failure_example": failure.get("example"),
        "assertion_calls": failure.get("assertion_calls"),
        "exception_expectation": failure.get("exception_expectation"),
        "refusal_reason": failure.get("refusal_reason"),
        "target": planner.get("target"),
        "strategy": planner.get("strategy"),
        "planner_status": planner.get("status"),
        "summary": planner.get("summary"),
        "changed_files": report.get("changed_files"),
        "diff": report.get("diff"),
    }


def main() -> int:
    summary = []
    details = []
    no_defects = {}
    with tempfile.TemporaryDirectory(prefix="naroth-discovery-fixtures-") as temp:
        temp_root = Path(temp)
        for name in REPOS:
            repo = temp_root / name
            make_git_repo(FIXTURES / name, repo)
            report = discovery_prototype.run_discovery_task(repo, task=PROMPT)
            summary.append(summarize(name, report))
            details.append({"repo": name, "report": report})
        for name in NO_DEFECT_REPOS:
            repo = temp_root / name
            make_git_repo(FIXTURES / name, repo)
            no_defects[name] = summarize(
                name,
                discovery_prototype.run_discovery_task(repo, task=PROMPT),
            )
    original = [item for item in summary if item["repo"] in ORIGINAL_REPOS]
    new = [item for item in summary if item["repo"] in NEW_REPOS]
    def counts(items):
        return {
            "accepted": sum(item["accepted"] for item in items),
            "total": len(items),
            "fixed": sum(item["status"] == "passed" for item in items),
            "refused": sum(item["status"] == "refused" for item in items),
            "failed": sum(not item["accepted"] for item in items),
        }
    print(json.dumps({
        "prompt": PROMPT,
        "combined": counts(summary),
        "original": counts(original),
        "new": counts(new),
        "results": summary,
        "no_defects": no_defects,
    }, indent=2))
    if "--full" in sys.argv:
        print(json.dumps(details, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
