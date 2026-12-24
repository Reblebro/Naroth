#!/usr/bin/env python3
"""Round 50 claim probe: print the target's session-redaction claim lines.

Written before either target worktree was opened. Reads only the target
worktree's collaboration/laptop-coding-cli.md and prints matching claim lines.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", required=True, type=Path)
    args = parser.parse_args()
    checkout = args.checkout.resolve()
    doc = checkout / "collaboration" / "laptop-coding-cli.md"
    if not doc.is_file():
        print(json.dumps({"found": False, "path": str(doc)}))
        return 1
    lines = doc.read_text(encoding="utf-8").splitlines()
    patterns = [
        r"No environment values",
        r"credential shapes",
        r"private-key blocks",
        r"\[redacted\]",
        r"session file",
        r"\.bak",
        r"backup",
    ]
    matched = []
    seen = set()
    for number, line in enumerate(lines, 1):
        if any(re.search(pattern, line, flags=re.I) for pattern in patterns):
            if number not in seen:
                seen.add(number)
                matched.append({"line": number, "text": line})
    print(json.dumps({"found": True, "path": str(doc), "lines": matched}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
