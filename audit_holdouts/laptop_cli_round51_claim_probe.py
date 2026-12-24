#!/usr/bin/env python3
"""Round 51 claim probe: print one-shot and test-count claims plus commit reply.

Written before the target worktree was opened. Reads only the target
worktree doc and git metadata; does not edit the target.

Run:
    python3 -B audit_holdouts/laptop_cli_round51_claim_probe.py --checkout <path>
"""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", required=True, type=Path)
    parser.add_argument("--commit", default="HEAD")
    args = parser.parse_args()
    checkout = args.checkout.resolve()
    doc = checkout / "collaboration" / "laptop-coding-cli.md"
    lines = doc.read_text(encoding="utf-8").splitlines() if doc.is_file() else []
    sections = {}
    for number, line in enumerate(lines, 1):
        if ("Batch 33 added session resume" in line
                or "Saved session files and `.bak` backups" in line
                or "one-shot mode added" in line):
            sections[f"line_{number}"] = line
    proc = subprocess.run(
        ["git", "-C", str(checkout), "show", "-s", "--format=%B", args.commit],
        text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    out = {
        "found": doc.is_file(),
        "path": str(doc),
        "claim_lines": sections,
        "commit": args.commit,
        "commit_reply_rc": proc.returncode,
        "commit_reply": proc.stdout.strip(),
        "commit_reply_stderr": proc.stderr.strip(),
    }
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
