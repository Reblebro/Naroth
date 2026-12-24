#!/usr/bin/env python3
"""Compare `_symbol_answer` output text between old 5ebace5 and new 8fbbac3.

Runs the exact 27 defined / 11 missing / 8 ambiguous prompt list plus the
zzzz and is-there controls through the API on both trees and diffs the
returned text (not only exit codes) in Simple and MAX.
Read-only against the worktrees. Writes round107_symbol_compare.json.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
OLD_WT = Path("/tmp/naroth-cli-o5-r107-24405f95")
NEW_WT = Path("/tmp/naroth-cli-head-r107-24405f95")
OLD_HEAD = "5ebace512489819ea5cdf1a6fc6b254e5bce1abc"
NEW_HEAD = "8fbbac3ac1d5a25d8124875ed5fcf6f7e058dd93"

BASE_FILES = {
    ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "-q"],
                                "docker_image": "naroth-test-image-not-present:0"}) + "\n",
    "tools.py": (
        '"""Tool helpers."""\n\n\n'
        "def profile(x):\n    return x\n\n\n"
        "def benchmark(x):\n    return x\n\n\n"
        "def runtime(x):\n    return x\n"
    ),
    "pricing.py": '"""Price helpers."""\n\n\ndef line_total(price, qty):\n    return price * qty\n',
    "memory.py": '"""Memory helpers."""\n\n\ndef keep_alive(x):\n    return x\n',
}

AMBIG_FILES = {
    ".naroth.json": BASE_FILES[".naroth.json"],
    "one.py": "def ember():\n    return 1\n",
    "two.py": "def ember():\n    return 2\n",
    "helpers.py": "def helper(x):\n    return x\n",
    "call_one.py": "from one import ember\n\n\ndef call_one():\n    return ember()\n",
    "call_two.py": "from two import ember\n\n\ndef call_two():\n    return ember()\n",
}

GROUPS = {
    "defined": [
        "What does profile do?",
        "What does profile mean?",
        "What does benchmark do?",
        "What does benchmark mean?",
        "What does runtime do?",
        "What does runtime mean?",
        "Where is profile defined?",
        "Where is benchmark defined?",
        "Where is runtime defined?",
        "Which file defines profile?",
        "Which file defines benchmark?",
        "Which file defines runtime?",
        "Which file contains profile?",
        "Which module has runtime?",
        "Which function is profile in?",
        "Which method is benchmark in?",
        "Is profile defined in this repo?",
        "Is runtime defined in tools.py?",
        "Is benchmark defined?",
        "What is profile?",
        "What is benchmark?",
        "Describe profile.",
        "Explain benchmark.",
        "Define runtime.",
        "What does profile return?",
        "What are the arguments of profile?",
        "What is the signature of benchmark?",
    ],
    "missing": [
        "Which file defines zzzz?",
        "Where is zzzz defined?",
        "Is zzzz defined in tools.py?",
        "Is zzzz defined in this repo?",
        "What does zzzz do?",
        "What does zzzz mean?",
        "Which function is zzzz in?",
        "Which file contains zzzz?",
        "Describe zzzz.",
        "Explain zzzz.",
        "What is zzzz?",
    ],
    "ambiguous": [
        "Which file defines ember?",
        "Where is ember defined?",
        "What does ember do?",
        "What does ember mean?",
        "Which function is ember in?",
        "Describe ember.",
        "Is ember defined?",
        "Is there an ember function?",
    ],
    "ambiguous_extra": [
        "Is there a helper function?",
        "Which file defines zzzz?",
        "Is there a zzzz function?",
    ],
    "zzzz_control": [
        "Is there a profile function?",
        "Is there a zzzz function?",
        "Is there a function called zzzz?",
        "Is there any zzzz method?",
        "Is there a profile method?",
        "Is there a benchmark class?",
        "Is there a runtime function?",
        "Is there a function named profile?",
        "Is there a function called profile?",
    ],
    "is_there_extra": [
        "Is there a function in tools.py?",
        "Is there any function in tools.py?",
        "Is there a function that profiles?",
        "Is there a method in tools.py?",
        "Is there a function to profile?",
        "Is there a function for pricing?",
        "Is there a class in tools.py?",
    ],
}

PROBE_CODE = r'''
import json, subprocess, sys, tempfile
from pathlib import Path
from naroth_cli import repo_answers, talk

payload = json.load(sys.stdin)
out = {}
with tempfile.TemporaryDirectory() as td:
    base = Path(td)
    repos = {}
    for name, files in payload["fixtures"].items():
        repo = base / ("repo_" + name)
        repo.mkdir()
        for rel, text in files.items():
            (repo / rel).write_text(text, encoding="utf-8")
        for args in (["init", "-q"], ["add", "."],
                     ["-c", "user.name=T", "-c", "user.email=t@example.invalid",
                      "commit", "-qm", "init"]):
            subprocess.run(["git", "-c", "safe.directory=*", "-C", str(repo), *args],
                           check=True, capture_output=True, text=True)
        repos[name] = repo
    for group, spec in payload["groups"].items():
        repo = repos[spec["fixture"]]
        rows = {}
        for prompt in spec["prompts"]:
            rec = {}
            for level in ("Simple", "MAX"):
                try:
                    answer = repo_answers.answer_question(repo, prompt, level)
                except Exception as exc:
                    answer = "ERR:" + type(exc).__name__ + ":" + str(exc)
                try:
                    intent = talk.classify_intent(prompt, repo=repo)
                except Exception as exc:
                    intent = "ERR:" + str(exc)
                try:
                    is_repo = repo_answers.is_repo_question(prompt, repo=repo)
                except Exception as exc:
                    is_repo = "ERR:" + str(exc)
                rec[level] = {"answer": answer.replace(str(repo), "<REPO>"),
                              "intent": intent, "is_repo_question": is_repo}
            rows[prompt] = rec
        out[group] = rows
print(json.dumps(out))
'''


def run(tree: Path) -> dict:
    spec = {
        "fixtures": {"base": BASE_FILES, "ambig": AMBIG_FILES},
        "groups": {
            group: {"fixture": "ambig" if group in ("ambiguous", "ambiguous_extra") else "base",
                    "prompts": prompts}
            for group, prompts in GROUPS.items()
        },
    }
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
           "PYTHONPATH": str(tree / "naroth")}
    proc = subprocess.run(
        [sys.executable, "-B", "-c", PROBE_CODE],
        input=json.dumps(spec), cwd=str(tree / "naroth"), env=env,
        capture_output=True, text=True, timeout=300, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr[-3000:])
    return json.loads(proc.stdout)


def main() -> int:
    old = run(OLD_WT)
    new = run(NEW_WT)
    out = {"old_head": OLD_HEAD, "new_head": NEW_HEAD, "groups": {}}
    for group, prompts in GROUPS.items():
        rows = {}
        changed = []
        unchanged = []
        for prompt in prompts:
            o = old[group][prompt]
            n = new[group][prompt]
            same_simple = o["Simple"]["answer"] == n["Simple"]["answer"]
            same_max = o["MAX"]["answer"] == n["MAX"]["answer"]
            row = {
                "old_simple": o["Simple"]["answer"],
                "new_simple": n["Simple"]["answer"],
                "old_max": o["MAX"]["answer"],
                "new_max": n["MAX"]["answer"],
                "same_simple": same_simple,
                "same_max": same_max,
                "old_intent": o["Simple"]["intent"],
                "new_intent": n["Simple"]["intent"],
                "old_is_repo": o["Simple"]["is_repo_question"],
                "new_is_repo": n["Simple"]["is_repo_question"],
            }
            rows[prompt] = row
            (unchanged if same_simple else changed).append(prompt)
        out["groups"][group] = {
            "rows": rows,
            "changed": changed,
            "unchanged_count": len(unchanged),
            "changed_count": len(changed),
        }
    # Aggregate safety checks for the condensed label branch.
    non_is_there_diffs = []
    for group, data in out["groups"].items():
        for prompt in data["changed"]:
            if not any(word in prompt.lower() for word in ("is there",)):
                non_is_there_diffs.append(prompt)
    out["non_is_there_changed"] = non_is_there_diffs
    zz = out["groups"]["zzzz_control"]["rows"]
    out["zzzz_control_summary"] = {
        "profile_new": zz["Is there a profile function?"]["new_simple"],
        "zzzz_new": zz["Is there a zzzz function?"]["new_simple"],
        "profile_zzzz_different_new": (
            zz["Is there a profile function?"]["new_simple"]
            != zz["Is there a zzzz function?"]["new_simple"]),
        "profile_old": zz["Is there a profile function?"]["old_simple"],
        "zzzz_old": zz["Is there a zzzz function?"]["old_simple"],
        "zzzz_new_named": "named 'zzzz'" in zz["Is there a zzzz function?"]["new_simple"].lower(),
        "zzzz_new_generic_listing": (
            "top-level entries" in zz["Is there a zzzz function?"]["new_simple"].lower()
            or "top-level python function" in zz["Is there a zzzz function?"]["new_simple"].lower()),
    }
    out["worktrees_clean_after"] = {
        "old": subprocess.run(["git", "-c", "safe.directory=*", "-C", str(OLD_WT),
                               "status", "--porcelain"], capture_output=True,
                              text=True).stdout == "",
        "new": subprocess.run(["git", "-c", "safe.directory=*", "-C", str(NEW_WT),
                               "status", "--porcelain"], capture_output=True,
                              text=True).stdout == "",
    }
    (HERE / "round107_symbol_compare.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for group, data in out["groups"].items():
        print(f"GROUP {group}: {data['unchanged_count']} same, "
              f"{data['changed_count']} changed")
        for prompt in data["changed"]:
            row = data["rows"][prompt]
            print(f"  CHANGED: {prompt}")
            print(f"    old: {row['old_simple'][:220]}")
            print(f"    new: {row['new_simple'][:220]}")
    print("NON-IS-THERE CHANGED:", out["non_is_there_changed"])
    print("ZZZZ CONTROL:", json.dumps(out["zzzz_control_summary"], indent=1))
    print("WORKTREES", out["worktrees_clean_after"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
