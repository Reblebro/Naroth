#!/usr/bin/env python3
"""Compare Round 101 probe outputs on old 72f54eb and new b2138d2.

Loads round103_rechecks_r101_oldtree.json and round103_rechecks_r101.json,
normalizes the random temp fixture root, and classifies every raw-key
difference as answer or metadata. Writes round103_rechecks_compare.json.
"""
from __future__ import annotations

import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
OLD = HERE / "round103_rechecks_r101_oldtree.json"
NEW = HERE / "round103_rechecks_r101.json"
OUT = HERE / "round103_rechecks_compare.json"
TMP = re.compile(r"/tmp/naroth-r103-recheck-[A-Za-z0-9_]+")
METADATA = {"heads", "heads_after", "node_counts", "ast_nodes_top",
            "project_structure_inventory"}


def norm(value):
    if isinstance(value, str):
        return TMP.sub("<TMP>", value)
    if isinstance(value, list):
        return [norm(item) for item in value]
    if isinstance(value, dict):
        return {key: norm(item) for key, item in value.items()}
    return value


def main() -> int:
    old_raw = json.loads(OLD.read_text(encoding="utf-8"))["raw"]
    new_raw = json.loads(NEW.read_text(encoding="utf-8"))["raw"]
    changed = []
    answer_diffs = []
    metadata_details = {}
    for key in sorted(set(old_raw) | set(new_raw)):
        old_value = norm(old_raw.get(key))
        new_value = norm(new_raw.get(key))
        if old_value == new_value:
            continue
        changed.append(key)
        if key in METADATA:
            metadata_details[key] = {"old": old_value, "new": new_value}
        else:
            answer_diffs.append({"key": key, "old": old_value, "new": new_value})
    payload = {
        "old_head": "72f54eb6a19657f41bd6862046f455714171566c",
        "new_head": "b2138d2bbab29ef20005490c2385e18dee0b719f",
        "prompts_in_suite": 37,
        "raw_keys": len(new_raw),
        "changed_raw_keys": changed,
        "metadata_keys_changed": [key for key in changed if key in METADATA],
        "answer_diffs": answer_diffs,
        "answer_diff_count": len(answer_diffs),
        "metadata_diff_summary": {
            "heads": {
                "old": {"new": old_raw["heads"]["new"]},
                "new": {"new": new_raw["heads"]["new"]},
            },
            "node_counts": {
                "old": {"chat": old_raw["node_counts"]["chat"]["nodes"],
                        "repo_answers": old_raw["node_counts"]["repo_answers"]["nodes"],
                        "repo_delta": old_raw["node_counts"]["repo_delta"]},
                "new": {"chat": new_raw["node_counts"]["chat"]["nodes"],
                        "repo_answers": new_raw["node_counts"]["repo_answers"]["nodes"],
                        "repo_delta": new_raw["node_counts"]["repo_delta"]},
            },
        },
        "conclusion": (
            "All 37 probe answers are unchanged from 72f54eb to b2138d2; "
            "only head SHAs, node counts, bytes and the top-25 node list changed."
            if not answer_diffs else
            "Some probe answers changed; see answer_diffs."
        ),
    }
    OUT.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    print("changed keys", changed)
    print("answer diff count", len(answer_diffs))
    print(payload["conclusion"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
