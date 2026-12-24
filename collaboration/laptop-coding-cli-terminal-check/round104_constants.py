#!/usr/bin/env python3
"""Prove the two compacted constants keep the exact same values in Round 104.

Loads repo_answers in isolated old (b2138d2) and new (aa76423) subprocesses and
compares the runtime values of _TYPO_REPLACEMENTS and _CALL_SITE_TARGET_STOP.
Writes round104_constants.json. Read-only against the worktrees.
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
OLD_HEAD = "b2138d2bbab29ef20005490c2385e18dee0b719f"
NEW_HEAD = "aa76423ef3b06ee30e5a5461af2f9b40adb95f70"
OLD_WT = Path("/tmp/naroth-cli-old-r104-24405f95")
NEW_WT = Path("/tmp/naroth-cli-head-r104-24405f95")

CODE = r'''
import json
from naroth_cli import repo_answers as ra
typo = ra._TYPO_REPLACEMENTS
stop = ra._CALL_SITE_TARGET_STOP
print(json.dumps({
    "typo_type": type(typo).__name__,
    "typo_len": len(typo),
    "typo": sorted([list(pair) for pair in typo.items()]),
    "stop_type": type(stop).__name__,
    "stop_len": len(stop),
    "stop": sorted(stop),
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


def compare(old: dict, new: dict, key: str) -> dict:
    old_pairs = old[key] if key == "typo" else old["stop"]
    new_pairs = new[key] if key == "typo" else new["stop"]
    if key == "typo":
        old_dict = dict(old_pairs)
        new_dict = dict(new_pairs)
        old_keys, new_keys = set(old_dict), set(new_dict)
        only_old = sorted(old_keys - new_keys)
        only_new = sorted(new_keys - old_keys)
        value_diffs = [
            {"key": name, "old": old_dict[name], "new": new_dict[name]}
            for name in sorted(old_keys & new_keys)
            if old_dict[name] != new_dict[name]
        ]
        equal = old_dict == new_dict
        extra_ok = old["typo_type"] == new["typo_type"] == "dict"
    else:
        old_set, new_set = set(old_pairs), set(new_pairs)
        only_old = sorted(old_set - new_set)
        only_new = sorted(new_set - old_set)
        value_diffs = []
        equal = old_set == new_set
        extra_ok = old["stop_type"] == new["stop_type"] == "frozenset"
    return {
        "types": [old[f"{key}_type"], new[f"{key}_type"]],
        "lengths": [old[f"{key}_len"], new[f"{key}_len"]],
        "equal": equal and extra_ok,
        "exact_values_equal": equal and extra_ok,
        "only_old": only_old,
        "only_new": only_new,
        "value_diffs": value_diffs,
        "canonical_sha256_old": canonical_sha(old_pairs),
        "canonical_sha256_new": canonical_sha(new_pairs),
        "old_values": old_pairs,
        "new_values": new_pairs,
    }


def main() -> int:
    old = values(OLD_WT)
    new = values(NEW_WT)
    typo = compare(old, new, "typo")
    stop = compare(old, new, "stop")
    out = {
        "old_head": OLD_HEAD,
        "new_head": NEW_HEAD,
        "typo_replacements": typo,
        "call_site_target_stop": stop,
        "both_equal": typo["equal"] and stop["equal"],
    }
    (HERE / "round104_constants.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("TYPO", typo["lengths"], "equal", typo["equal"],
          "only_old", typo["only_old"], "only_new", typo["only_new"],
          "value_diffs", typo["value_diffs"])
    print("STOP", stop["lengths"], "equal", stop["equal"],
          "only_old", stop["only_old"], "only_new", stop["only_new"])
    print("CANONICAL SHA typo", typo["canonical_sha256_old"],
          typo["canonical_sha256_new"])
    print("CANONICAL SHA stop", stop["canonical_sha256_old"],
          stop["canonical_sha256_new"])
    print("BOTH EQUAL", out["both_equal"])
    return 0 if out["both_equal"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
