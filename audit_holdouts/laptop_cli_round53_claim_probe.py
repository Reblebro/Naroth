#!/usr/bin/env python3
"""Round 53 claim probe: print target diff stat, message, and doc pointer lines.

Run with --checkout <worktree>. No target edits.
"""
from __future__ import annotations

import argparse
import re
import subprocess
from pathlib import Path


def git(repo: Path, args: list[str]) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        env={"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "safe.directory",
             "GIT_CONFIG_VALUE_0": "*", "PATH": "/usr/local/bin:/usr/bin:/bin"},
        text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    return proc.stdout + proc.stderr


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkout", required=True, type=Path)
    args = parser.parse_args()
    checkout = args.checkout.resolve()
    print("HEAD:", git(checkout, ["rev-parse", "HEAD"]).strip())
    print("SUBJECT:", git(checkout, ["log", "-1", "--pretty=%s"]).strip())
    print("BODY:")
    print(git(checkout, ["log", "-1", "--pretty=%b"]))
    print("DIFFSTAT:")
    print(git(checkout, ["diff", "--stat", "HEAD^", "HEAD"]))
    doc = checkout / "collaboration" / "laptop-coding-cli.md"
    lines = doc.read_text(encoding="utf-8").splitlines()
    print(f"DOC_LINES: {len(lines)}")
    pointer = "(test count: see the loader)"
    print("POINTER_LINE_COUNT:", sum(pointer in line for line in lines))
    for number, line in enumerate(lines, 1):
        if "test count" in line.lower():
            print(f"DOC_LINE {number}: {line[:200]}")
    test_file = checkout / "naroth" / "tests" / "test_naroth_cli.py"
    test_lines = test_file.read_text(encoding="utf-8").splitlines()
    print("CHECKER_LINES:")
    for number, line in enumerate(test_lines, 1):
        low = line.lower()
        if any(token in low for token in ("expected_cli_test_count", "pointer", "doc_test_count",
                                          "line {", "found:", "test count")):
            print(f"TEST_LINE {number}: {line[:220]}")
    print("FORBIDDEN_NUMERIC_DOC_HITS:")
    for number, line in enumerate(lines, 1):
        if re.search(r"\(\s*\d+\s+CLI tests total\s*\)|test count\s*:\s*\d+|\b\d+\s+CLI tests\b",
                     line, re.I):
            print(f"DOC_LINE {number}: {line[:200]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
