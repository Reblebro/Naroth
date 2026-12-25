#!/usr/bin/env python3
"""Prove the three constants keep the exact same values in Round 106.

Loads repo_answers in isolated old (5ebace5) and new (21bd513b) subprocesses and
compares _TYPO_REPLACEMENTS, _CALL_SITE_TARGET_STOP and _DEAD_WORDS.
Writes round106_constants.json. Read-only against the worktrees.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
OLD_HEAD = "5ebace512489819ea5cdf1a6fc6b254e5bce1abc"
NEW_HEAD = "21bd513bd84176dbe0b35283f46c9bc2f3a82911"
OLD_WT = Path("/tmp/naroth-cli-old-r106-24405f95")
NEW_WT = Path("/tmp/naroth-cli-head-r106-24405f95")

CODE = r'''
import json
from naroth_cli import repo_answers as ra
typo = ra._TYPO_REPLACEMENTS
stop = ra._CALL_SITE_TARGET_STOP
dead = ra._DEAD_WORDS
print(json.dumps({
    "typo_type": type(typo).__name__, "typo_len": len(typo),
    "typo": sorted([list(pair) for pair in typo.items()]),
    "stop_type": type(stop).__name__, "stop_len": len(stop),
    "stop": sorted(stop),
    "dead_type": type(dead).__name__, "dead_len": len(dead),
    "dead": sorted(dead),
}))
'''


def values(tree: Path) -> dict:
    env = {
        **os.environ,
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": str(tree / "naroth"),
    }
    proc = subprocess.run(
        [sys.executable, "-B", "-c", CODE],
        cwd=str(tree / "naroth"), env=env,
        capture_output=True, text=True, timeout=120, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr[-2000:])
    return json.loads(proc.stdout)


def canonical_sha(value: list) -> str:
    blob = json.dumps(value, separators=(",", ":"), sort_keys=True).encode()
    return hashlib.sha256(blob).hexdigest()


def main() -> int:
    old = values(OLD_WT)
    new = values(NEW_WT)
    out = {"old_head": OLD_HEAD, "new_head": NEW_HEAD}
    all_equal = True
    for name, key in (("typo_replacements", "typo"),
                      ("call_site_target_stop", "stop"),
                      ("dead_words", "dead")):
        old_pairs = old[key]
        new_pairs = new[key]
        if name == "typo_replacements":
            old_map, new_map = dict(old_pairs), dict(new_pairs)
            only_old = sorted(set(old_map) - set(new_map))
            only_new = sorted(set(new_map) - set(old_map))
            value_diffs = [
                {"key": k, "old": old_map[k], "new": new_map[k]}
                for k in sorted(set(old_map) & set(new_map))
                if old_map[k] != new_map[k]
            ]
            equal = old_map == new_map
        else:
            old_set, new_set = set(old_pairs), set(new_pairs)
            only_old = sorted(old_set - new_set)
            only_new = sorted(new_set - old_set)
            value_diffs = []
            equal = old_set == new_set
        type_ok = old[f"{key}_type"] == new[f"{key}_type"]
        row = {
            "types": [old[f"{key}_type"], new[f"{key}_type"]],
            "lengths": [old[f"{key}_len"], new[f"{key}_len"]],
            "equal": equal and type_ok,
            "only_old": only_old,
            "only_new": only_new,
            "value_diffs": value_diffs,
            "canonical_sha256_old": canonical_sha(old_pairs),
            "canonical_sha256_new": canonical_sha(new_pairs),
            "old_values": old_pairs,
            "new_values": new_pairs,
        }
        out[name] = row
        all_equal = all_equal and row["equal"]
        print(name.upper(), row["lengths"], "equal", row["equal"],
              "only_old", only_old, "only_new", only_new)
        print("  SHA old", row["canonical_sha256_old"])
        print("  SHA new", row["canonical_sha256_new"])
    out["all_equal"] = all_equal
    (HERE / "round106_constants.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("ALL EQUAL", all_equal)
    return 0 if all_equal else 1


if __name__ == "__main__":
    raise SystemExit(main())
