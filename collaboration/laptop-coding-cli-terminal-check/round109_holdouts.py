#!/usr/bin/env python3
"""Round 108 holdout scan for new wrong answers.

Probes ordinary English `is there any ...` and `function called ...` questions
on the writer's own Round 108 fixture (extra.py defines helper, any, called),
plus a second fixture with more stopword-named symbols. Compares old 5ebace5,
parent 8fbbac3 and head da0da56e in the API (Simple and MAX), and runs key
prompts in the real CLI on parent and head.
Read-only against the worktrees. Writes round108_holdouts.json.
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
O5_WT = Path("/tmp/naroth-cli-o5-r108-24405f95")
PARENT_WT = Path("/tmp/naroth-cli-head-r108-24405f95")
HEAD_WT = Path("/tmp/naroth-cli-head-r109-24405f95")
O5_HEAD = "5ebace512489819ea5cdf1a6fc6b254e5bce1abc"
PARENT_HEAD = "da0da56e1fca41eb633313b39a99fa0f4c07c9cb"
HEAD_HEAD = "720d775e7045d62a554b61f2cdf63dd725de1d2d"

_NAROTH = json.dumps({"test": ["python3", "-B", "-m", "unittest", "-q"],
                      "docker_image": "naroth-test-image-not-present:0"}) + "\n"
_TOOLS = (
    '"""Tool helpers."""\n\n\n'
    "def profile(x):\n    return x\n\n\n"
    "def benchmark(x):\n    return x\n\n\n"
    "def runtime(x):\n    return x\n"
)
_SPEED = (
    '"""Speed helpers."""\n\n\n'
    "def speed(x):\n    return x\n\n\n"
    "def fast(x):\n    return x\n"
)
_PRICING = '"""Price helpers."""\n\n\ndef line_total(price, qty):\n    return price * qty\n'
_MEMORY = '"""Memory helpers."""\n\n\ndef keep_alive(x):\n    return x\n'
_RUNTIME = '"""Runtime helpers."""\n\n\ndef run_now(x):\n    return x\n'
_EXTRA = (
    '"""Extra helper symbols."""\n\n\n'
    "def helper(x):\n    return x\n\n\n"
    "def any(x):\n    return x\n\n\n"
    "def called(x):\n    return x\n"
)

FIX_H1 = {
    ".naroth.json": _NAROTH,
    "tools.py": _TOOLS,
    "pricing.py": _PRICING,
    "memory.py": _MEMORY,
    "speedbox.py": _SPEED,
    "runtime.py": _RUNTIME,
    "extra.py": _EXTRA,
}

_STOP = (
    '"""Stopword names."""\n\n\n'
    "def function(x):\n    return x\n\n\n"
    "def method(x):\n    return x\n\n\n"
    "def defined(x):\n    return x\n\n\n"
    "def named(x):\n    return x\n\n\n"
    "def any(x):\n    return x\n\n\n"
    "def called(x):\n    return x\n"
)
FIX_H2 = {
    ".naroth.json": _NAROTH,
    "tools.py": _TOOLS,
    "pricing.py": _PRICING,
    "speedbox.py": _SPEED,
    "stop.py": _STOP,
}

SPEED = "Repo check: speed is defined in speedbox.py at line 4: def speed(x):."
FAST = "Repo check: fast is defined in speedbox.py at line 8: def fast(x):."
BENCHMARK = "Repo check: benchmark is defined in tools.py at line 8: def benchmark(x):."
PROFILE = "Repo check: profile is defined in tools.py at line 4: def profile(x):."
RUNTIME = "Repo check: runtime is defined in tools.py at line 12: def runtime(x):."
HELPER = "Repo check: helper is defined in extra.py at line 4: def helper(x):."
ANY = "Repo check: any is defined in extra.py at line 8: def any(x):."
CALLED = "Repo check: called is defined in extra.py at line 12: def called(x):."
EXTRA_LIST = ("Repo check: extra.py has 13 lines; 3 function(s): helper (line 4), "
              "any (line 8), called (line 12).")
TOOLS_LIST = ("Repo check: tools.py has 13 lines; 3 function(s): profile (line 4), "
              "benchmark (line 8), runtime (line 12).")
ZZZZ = ("Repo check: no function, method, or class named 'zzzz' was found in the "
        "repository Python files.")
MEMORY_MISSING = ("Repo check: no function, method, or class named 'memory' was "
                  "found in the repository Python files.")

H1_EXPECTED = {
    "Is there any speed function?": SPEED,
    "Is there any benchmark function?": BENCHMARK,
    "Is there any profile function?": PROFILE,
    "Is there any runtime function?": RUNTIME,
    "Is there any helper function?": HELPER,
    "Is there any fast function?": FAST,
    "Is there a function called speed?": SPEED,
    "What is the function called speed?": SPEED,
    "Is there a function called any?": ANY,
    "Is there a function called helper?": HELPER,
    "Is there a function called profile?": PROFILE,
    "Is there any function called speed?": SPEED,
    "Is there any function called called?": CALLED,
    "Is there any function called any?": ANY,
    "Is there any function in extra.py?": EXTRA_LIST,
    "Is there any class in extra.py?": EXTRA_LIST,
    "Is there any file extra.py?": EXTRA_LIST,
    "Is there any zzzz method?": ZZZZ,
    "Is there any memory function?": MEMORY_MISSING,
    "Is there any benchmark function for speed?": BENCHMARK,
    "Is there a benchmark function for speed?": BENCHMARK,
    "Is there an any function?": ANY,
    "Is there a function named any?": ANY,
    "Is there an any?": ANY,
    "Is there a function called called?": CALLED,
    "Is there any function in tools.py?": TOOLS_LIST,
    "Is there any function/method/class in tools.py?": TOOLS_LIST,
}

H1_PROMPTS = [
    "Is there any speed function?",
    "Is there any benchmark function?",
    "Is there any profile function?",
    "Is there any runtime function?",
    "Is there any helper function?",
    "Is there any fast function?",
    "Is there a function called speed?",
    "What is the function called speed?",
    "Which function is called speed?",
    "Is there a function called any?",
    "Is there a function called helper?",
    "Is there a function called profile?",
    "Is there a function called called?",
    "Is there any function called speed?",
    "Is there any function called called?",
    "Is there any function called any?",
    "Is there any function in extra.py?",
    "Is there any class in extra.py?",
    "Is there any file extra.py?",
    "Is there any zzzz method?",
    "Is there any memory function?",
    "Is there any function?",
    "Is there any function that profiles?",
    "Is there any function for pricing?",
    "Is there any function in tools.py?",
    "Is there any function/method/class in tools.py?",
    "Is there any benchmark function for speed?",
    "Is there a benchmark function for speed?",
    "Is there a function named any?",
    "Is there an any function?",
    "Is there an any?",
    "Is there a function called called?",
    "Are there any functions in tools.py?",
    "Is there any test coverage?",
    "Is there any dead code?",
    "Where is any defined?",
    "What does any do?",
    "Define any.",
    "Describe any.",
    "Is any defined?",
    "Is there any called function?",
    "Is there any named function?",
    "Is there any method in extra.py?",
    "Is there any function in memory.py?",
    "Is there any function in pricing.py?",
    "Is there any function in speedbox.py?",
    "Is there any function in runtime.py?",
    "Is there any function in tools.py named any?",
]

H2_PROMPTS = [
    "Is there a function?",
    "Is there a method?",
    "Is there a defined behavior?",
    "Is there any function in tools.py?",
    "Describe the function method.",
    "What does the function speed do?",
    "Is there an any function?",
    "Is there a function called called?",
    "Is there a benchmark function for speed?",
]

CLI_KEY = [
    "Is there any speed function?",
    "Is there any benchmark function?",
    "Is there a function called speed?",
    "What is the function called speed?",
    "Is there any function in extra.py?",
    "Is there any zzzz method?",
    "Is there any function called called?",
    "Is there any function called any?",
    "Is there a function called any?",
    "Is there any benchmark function for speed?",
]

PROBE_CODE = r'''
import json, subprocess, sys, tempfile
from pathlib import Path
from naroth_cli import repo_answers, talk

payload = json.load(sys.stdin)
out = {"api": {}, "intent": {}}
with tempfile.TemporaryDirectory() as td:
    base = Path(td)
    repos = {}
    for name, files in payload["fixtures"].items():
        repo = base / name
        repo.mkdir()
        for rel, text in files.items():
            (repo / rel).write_text(text, encoding="utf-8")
        for args in (["init", "-q"], ["add", "."],
                     ["-c", "user.name=T", "-c", "user.email=t@example.invalid",
                      "commit", "-qm", "init"]):
            subprocess.run(["git", "-c", "safe.directory=*", "-C", str(repo), *args],
                           check=True, capture_output=True, text=True)
        repos[name] = repo
    for fx, prompts in payload["prompts"].items():
        repo = repos[fx]
        rows = {}
        for prompt in prompts:
            rec = {}
            for level in ("Simple", "MAX"):
                try:
                    answer = repo_answers.answer_question(repo, prompt, level)
                except Exception as exc:
                    answer = "ERR:" + type(exc).__name__ + ":" + str(exc)
                rec[level] = answer.replace(str(repo), "<REPO>").replace(str(repo).upper(), "<REPO>")
            try:
                intent = talk.classify_intent(prompt, repo=repo)
            except Exception as exc:
                intent = "ERR:" + str(exc)
            try:
                is_repo = repo_answers.is_repo_question(prompt, repo=repo)
            except Exception as exc:
                is_repo = "ERR:" + str(exc)
            rec["intent"] = intent
            rec["is_repo_question"] = is_repo
            rows[prompt] = rec
        out["api"][fx] = rows
print(json.dumps(out))
'''


def run_api(tree: Path, spec: dict) -> dict:
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
           "PYTHONPATH": str(tree / "naroth")}
    proc = subprocess.run(
        [sys.executable, "-B", "-c", PROBE_CODE],
        input=json.dumps(spec), cwd=str(tree / "naroth"), env=env,
        capture_output=True, text=True, timeout=420, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr[-3000:])
    return json.loads(proc.stdout)["api"]


def run_cli(tree: Path, files: dict, prompt: str, home: Path) -> dict:
    with tempfile.TemporaryDirectory(prefix="naroth-r108-hold-cli-") as td:
        root = Path(td)
        repo = root / "fixture_repo"
        home.mkdir(parents=True, exist_ok=True)
        repo.mkdir()
        for rel, text in files.items():
            (repo / rel).write_text(text, encoding="utf-8")
        for args in (["init", "-q"], ["add", "."],
                     ["-c", "user.name=T", "-c", "user.email=t@example.invalid",
                      "commit", "-qm", "init"]):
            subprocess.run(["git", "-c", "safe.directory=*", "-C", str(repo), *args],
                           check=True, capture_output=True, text=True)
        env = {**os.environ, "HOME": str(home), "PYTHONDONTWRITEBYTECODE": "1",
               "PYTHONPATH": str(tree / "naroth")}
        before = subprocess.run(["git", "-C", str(repo), "status", "--porcelain"],
                                capture_output=True, text=True).stdout
        proc = subprocess.run(
            [sys.executable, "-B", "-m", "naroth_cli", "--plain",
             "--level", "Simple", "-p", prompt],
            cwd=str(repo), env=env, capture_output=True, text=True,
            timeout=180, check=False,
        )
        after = subprocess.run(["git", "-C", str(repo), "status", "--porcelain"],
                               capture_output=True, text=True).stdout
        raw = proc.stdout.replace(str(repo), "<REPO>")
        return {
            "prompt": prompt,
            "returncode": proc.returncode,
            "traceback": "Traceback" in (proc.stderr or "") or "Traceback" in raw,
            "stdout_flat": " ".join(raw.split()),
            "stderr": (proc.stderr or "")[-800:],
            "checkout_clean": before == after == "",
        }


def main() -> int:
    spec = {"fixtures": {"H1": FIX_H1, "H2": FIX_H2},
            "prompts": {"H1": H1_PROMPTS, "H2": H2_PROMPTS}}
    o5 = run_api(O5_WT, spec)
    parent = run_api(PARENT_WT, spec)
    head = run_api(HEAD_WT, spec)
    out = {"o5_head": O5_HEAD, "parent_head": PARENT_HEAD, "head": HEAD_HEAD,
           "fixtures": {"H1": list(FIX_H1), "H2": list(FIX_H2)},
           "rows": {}, "rows_h2": {}, "cli": {}, "summary": {}}
    for fx in ("H1", "H2"):
        prompts = H1_PROMPTS if fx == "H1" else H2_PROMPTS
        target = out["rows"] if fx == "H1" else out["rows_h2"]
        for prompt in prompts:
            o = o5[fx][prompt]
            p = parent[fx][prompt]
            h = head[fx][prompt]
            expected = H1_EXPECTED.get(prompt) if fx == "H1" else None
            row = {
                "o5_simple": o["Simple"],
                "parent_simple": p["Simple"],
                "head_simple": h["Simple"],
                "head_max": h["MAX"],
                "parent_max": p["MAX"],
                "head_intent": h["intent"],
                "head_is_repo_question": h["is_repo_question"],
                "changed_vs_parent": h["Simple"] != p["Simple"],
                "changed_vs_o5": h["Simple"] != o["Simple"],
                "expected": expected,
                "passes_expected": (h["Simple"] == expected
                                    if expected is not None else None),
                "head_ambiguity": ("which one do you mean" in h["Simple"].lower()
                                   and "matches" in h["Simple"].lower()),
            }
            target[prompt] = row
    with tempfile.TemporaryDirectory(prefix="naroth-r108-hold-home-") as hd:
        home = Path(hd)
        for index, prompt in enumerate(CLI_KEY):
            out["cli"][prompt] = {
                "head": run_cli(HEAD_WT, FIX_H1, prompt, home / "head" / str(index)),
                "parent": run_cli(PARENT_WT, FIX_H1, prompt,
                                  home / "parent" / str(index)),
            }
    h1_rows = out["rows"]
    expected_rows = {p: r for p, r in h1_rows.items() if r["expected"] is not None}
    out["summary"] = {
        "h1_total": len(h1_rows),
        "h1_changed_vs_parent": [p for p, r in h1_rows.items()
                                 if r["changed_vs_parent"]],
        "h1_expected_total": len(expected_rows),
        "h1_expected_pass": sum(1 for r in expected_rows.values()
                                if r["passes_expected"]),
        "h1_expected_fail": [p for p, r in expected_rows.items()
                             if not r["passes_expected"]],
        "h1_new_ambiguity": [p for p, r in h1_rows.items()
                             if r["head_ambiguity"]],
        "h2_total": len(out["rows_h2"]),
        "h2_changed_vs_parent": [p for p, r in out["rows_h2"].items()
                                 if r["changed_vs_parent"]],
        "cli_total": len(out["cli"]),
        "cli_head_equals_parent": sum(
            1 for r in out["cli"].values()
            if r["head"]["stdout_flat"] == r["parent"]["stdout_flat"]),
    }
    out["worktrees_clean_after"] = {
        name: subprocess.run(["git", "-c", "safe.directory=*", "-C", str(tree),
                              "status", "--porcelain"], capture_output=True,
                             text=True).stdout == ""
        for name, tree in (("o5", O5_WT), ("parent", PARENT_WT), ("head", HEAD_WT))
    }
    (HERE / "round109_holdouts.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("H1 ROWS")
    for prompt, row in h1_rows.items():
        mark = "PASS" if row["passes_expected"] else (
            "FAIL" if row["passes_expected"] is False else "----")
        print(f"[{mark}] {prompt} changed={row['changed_vs_parent']}")
        print(f"   parent: {row['parent_simple']}")
        print(f"   head:   {row['head_simple']}")
        if row["expected"] is not None:
            print(f"   expect: {row['expected']}")
    print("H2 ROWS")
    for prompt, row in out["rows_h2"].items():
        print(f"{prompt} changed={row['changed_vs_parent']}")
        print(f"   parent: {row['parent_simple']}")
        print(f"   head:   {row['head_simple']}")
    print("CLI")
    for prompt, row in out["cli"].items():
        print(f"{prompt}")
        print(f"   parent: {row['parent']['stdout_flat']}")
        print(f"   head:   {row['head']['stdout_flat']}")
    print("SUMMARY", json.dumps(out["summary"], indent=1))
    print("WORKTREES", out["worktrees_clean_after"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
