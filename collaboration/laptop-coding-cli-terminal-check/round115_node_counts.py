#!/usr/bin/env python3
"""Round 115: node counts, sizes, hashes and changed-test files at the audited head."""
from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path

ROOT = Path("/tmp/naroth-cli-audit-r115-24405f95")
OLD = Path("/tmp/naroth-cli-head-r114-24405f95")
FILES = [
    "naroth/naroth_cli/chat.py",
    "naroth/naroth_cli/talk.py",
    "naroth/naroth_cli/repo_answers.py",
    "naroth/naroth_cli/repo_format.py",
    "naroth/naroth_cli/selfdev.py",
    "naroth/naroth_cli/selfdev_receipt.py",
    "naroth/naroth_cli/gap_discovery.py",
    "naroth/tests/test_naroth_cli.py",
    "naroth/tests/cli_phase2_round113_tests.py",
    "naroth/tests/cli_phase2_round115_tests.py",
    "naroth/tests/cli_phase2_round115_tests.py",
]


def info(path: Path) -> dict:
    data = path.read_bytes()
    text = data.decode("utf-8")
    tree = ast.parse(text)
    nodes = sum(1 for _ in ast.walk(tree))
    return {
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "ast_nodes": nodes,
    }


def main() -> int:
    out = {}
    for rel in FILES:
        item = {"new": info(ROOT / rel)}
        old_path = OLD / rel
        if old_path.is_file():
            item["old_c672b845"] = info(old_path)
        out[rel] = item
    tests = (ROOT / "naroth/tests/cli_phase2_round115_tests.py").read_text(encoding="utf-8")
    tree = ast.parse(tests)
    methods = []
    classes = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            classes.append(node.name)
            for sub in node.body:
                if isinstance(sub, ast.FunctionDef) and sub.name.startswith("test_"):
                    methods.append(node.name + "." + sub.name)
    out["round115_test_methods"] = {"classes": classes, "methods": methods, "count": len(methods)}
    print(json.dumps(out, indent=2, sort_keys=True))
    (Path(__file__).resolve().parent / "round115_node_counts.json").write_text(
        json.dumps(out, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
