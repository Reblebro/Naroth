#!/usr/bin/env python3
"""Compare `_symbol_answer` text for old 5ebace5, parent 8fbbac3 and head da0da56e.

Runs the exact 27 defined / 11 missing / 8 ambiguous prompt list plus the
zzzz and is-there controls through the API on all three trees and diffs the
returned text (not only exit codes) in Simple and MAX. Also checks that the
reverse probes `Define runtime.` and `Is there an ember function?` stay at
their Round 107 answers.
Read-only against the worktrees. Writes round108_symbol_compare.json.
"""
from __future__ import annotations

import difflib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
O5_WT = Path("/tmp/naroth-cli-o5-r108-24405f95")
PARENT_WT = Path("/tmp/naroth-cli-head-r108-24405f95")
HEAD_WT = Path("/tmp/naroth-cli-head-r109-24405f95")
O5_HEAD = "5ebace512489819ea5cdf1a6fc6b254e5bce1abc"
PARENT_HEAD = "da0da56e1fca41eb633313b39a99fa0f4c07c9cb"
HEAD_HEAD = "720d775e7045d62a554b61f2cdf63dd725de1d2d"
REVERSE_PROBES = ["Define runtime.", "Is there an ember function?"]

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
                rec[level] = {"answer": answer.replace(str(repo), "<REPO>").replace(str(repo).upper(), "<REPO>"),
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
    old = run(O5_WT)
    parent = run(PARENT_WT)
    new = run(HEAD_WT)
    out = {"old_head": O5_HEAD, "parent_head": PARENT_HEAD,
           "new_head": HEAD_HEAD, "groups": {}, "reverse_probes": {}}
    for group, prompts in GROUPS.items():
        rows = {}
        changed_vs_old = []
        changed_vs_parent = []
        unchanged_vs_old = []
        for prompt in prompts:
            o = old[group][prompt]
            p = parent[group][prompt]
            n = new[group][prompt]
            same_old_simple = o["Simple"]["answer"] == n["Simple"]["answer"]
            same_old_max = o["MAX"]["answer"] == n["MAX"]["answer"]
            same_parent_simple = p["Simple"]["answer"] == n["Simple"]["answer"]
            same_parent_max = p["MAX"]["answer"] == n["MAX"]["answer"]
            diff_simple = "\n".join(difflib.unified_diff(
                o["Simple"]["answer"].splitlines(), n["Simple"]["answer"].splitlines(),
                fromfile="5ebace5", tofile="720d775e", lineterm="")) if not same_old_simple else ""
            diff_max = "\n".join(difflib.unified_diff(
                o["MAX"]["answer"].splitlines(), n["MAX"]["answer"].splitlines(),
                fromfile="5ebace5", tofile="720d775e", lineterm="")) if not same_old_max else ""
            row = {
                "old_simple": o["Simple"]["answer"],
                "parent_simple": p["Simple"]["answer"],
                "new_simple": n["Simple"]["answer"],
                "old_max": o["MAX"]["answer"],
                "parent_max": p["MAX"]["answer"],
                "new_max": n["MAX"]["answer"],
                "line_diff_simple_vs_old": diff_simple.splitlines(),
                "line_diff_max_vs_old": diff_max.splitlines(),
                "same_simple_vs_old": same_old_simple,
                "same_max_vs_old": same_old_max,
                "same_simple_vs_parent": same_parent_simple,
                "same_max_vs_parent": same_parent_max,
                "old_intent": o["Simple"]["intent"],
                "new_intent": n["Simple"]["intent"],
                "old_is_repo": o["Simple"]["is_repo_question"],
                "new_is_repo": n["Simple"]["is_repo_question"],
            }
            rows[prompt] = row
            (unchanged_vs_old if same_old_simple else changed_vs_old).append(prompt)
            if not same_parent_simple or not same_parent_max:
                changed_vs_parent.append(prompt)
        out["groups"][group] = {
            "rows": rows,
            "changed_vs_old": changed_vs_old,
            "unchanged_vs_old_count": len(unchanged_vs_old),
            "changed_vs_old_count": len(changed_vs_old),
            "changed_vs_parent": changed_vs_parent,
        }
    for group in ("defined", "ambiguous"):
        for prompt in REVERSE_PROBES:
            if prompt in out["groups"][group]["rows"]:
                row = out["groups"][group]["rows"][prompt]
                out["reverse_probes"][prompt] = {
                    "round107_parent_simple": row["parent_simple"],
                    "head_simple": row["new_simple"],
                    "round107_parent_max": row["parent_max"],
                    "head_max": row["new_max"],
                    "same_simple_as_r107": row["same_simple_vs_parent"],
                    "same_max_as_r107": row["same_max_vs_parent"],
                }
    out["non_is_there_changed_vs_old"] = [
        prompt
        for group, data in out["groups"].items()
        for prompt in data["changed_vs_old"]
        if "is there" not in prompt.lower()
    ]
    out["changed_vs_parent"] = {
        group: data["changed_vs_parent"]
        for group, data in out["groups"].items()
        if data["changed_vs_parent"]
    }
    out["worktrees_clean_after"] = {
        name: subprocess.run(["git", "-c", "safe.directory=*", "-C", str(tree),
                              "status", "--porcelain"], capture_output=True,
                             text=True).stdout == ""
        for name, tree in (("o5", O5_WT), ("parent", PARENT_WT), ("head", HEAD_WT))
    }
    (HERE / "round109_symbol_compare.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for group, data in out["groups"].items():
        print(f"GROUP {group}: vs o5 {data['unchanged_vs_old_count']} same, "
              f"{data['changed_vs_old_count']} changed; vs parent changed "
              f"{data['changed_vs_parent']}")
        for prompt in data["changed_vs_old"]:
            row = data["rows"][prompt]
            print(f"  CHANGED vs o5: {prompt}")
            print(f"    old: {row['old_simple'][:220]}")
            print(f"    new: {row['new_simple'][:220]}")
            for line in row["line_diff_simple_vs_old"]:
                print("    DIFF " + line)
            for line in row["line_diff_max_vs_old"]:
                print("    DIFFMAX " + line)
        for prompt in data["changed_vs_parent"]:
            row = data["rows"][prompt]
            print(f"  CHANGED vs parent: {prompt}")
            print(f"    parent: {row['parent_simple'][:220]}")
            print(f"    new:    {row['new_simple'][:220]}")
    print("REVERSE PROBES", json.dumps(out["reverse_probes"], indent=1))
    print("NON-IS-THERE CHANGED vs o5:", out["non_is_there_changed_vs_old"])
    print("WORKTREES", out["worktrees_clean_after"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
