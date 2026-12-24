#!/usr/bin/env python3
"""Round 52 claim probe: print the commit reply and doc/checker claims."""
from __future__ import annotations

import argparse
import re
import subprocess
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", required=True, type=Path)
    parser.add_argument("--commit", default="d0e6af4f24e1859c8374b06c2d3ddf32285f3867")
    args = parser.parse_args()
    checkout = args.checkout.resolve()
    proc = subprocess.run(
        ["git", "log", "-1", "--format=%H%n%B", args.commit],
        cwd=str(checkout), text=True, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, check=False,
    )
    print("=== COMMIT MESSAGE ===")
    print(proc.stdout.strip() or proc.stderr.strip())
    doc = checkout / "collaboration" / "laptop-coding-cli.md"
    lines = doc.read_text(encoding="utf-8").splitlines()
    print(f"\n=== DOC POINTER/COUNT LINES (total lines={len(lines)}) ===")
    pointer = "(test count: see the loader)"
    count = 0
    for number, line in enumerate(lines, 1):
        if pointer in line or re.search(r"\d+\s+CLI tests|test count", line, re.I):
            count += line.count(pointer)
            print(f"{number}: {line}")
    print(f"pointer occurrences={count}")
    test_file = checkout / "naroth" / "tests" / "test_naroth_cli.py"
    text = test_file.read_text(encoding="utf-8")
    print("\n=== CHECKER CONSTANT / DOC-POINTER TEST LINES ===")
    for number, line in enumerate(text.splitlines(), 1):
        if (re.search(r"TEST_COUNT|COUNT\s*=", line)
                or "see the loader" in line
                or "test count" in line.lower()
                or re.match(r"\s*def test_.*(doc|count|loader)", line)):
            print(f"{number}: {line}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
