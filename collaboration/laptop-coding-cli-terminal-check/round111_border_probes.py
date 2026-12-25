#!/usr/bin/env python3
"""Round 111 border probes for the four claimed fixes.

Uses my own fixtures from work/accuracy-auditor:
  H1, H2 (Round 108 holdouts), B1, B2, B3 (Round 109 borders),
plus small derived fixtures for the requested borders:
  ZERO   no method/function/class symbol
  TWO    two `method` and two `function` definitions
  Q2     one-letter `q` function exists
  OL     one-letter class `a` with methods m, z
  SW     class `function` with methods any, method

Runs API Simple+MAX on old 4b9d253d and new d661805e, and the real CLI
on the new head for every prompt. Old CLI runs for rows that moved.
Read-only against both worktrees. Writes round111_border_probes.json.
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
OLD_WT = Path("/tmp/naroth-cli-head-r110-24405f95")
NEW_WT = Path("/tmp/naroth-cli-head-r111-24405f95")
OLD_HEAD = "4b9d253d553b912af5d7fb52e3ea4e32272279ad"
NEW_HEAD = "d661805e2150fad74bde92005169dfcef857aa1a"

_NAROTH = json.dumps({"test": ["python3", "-B", "-m", "unittest", "-q"],
                      "docker_image": "naroth-test-image-not-present:0"}) + "\n"
_TOOLS = ('"Tool helpers."\n\n\ndef profile(x):\n    return x\n\n\n'
          'def benchmark(x):\n    return x\n\n\ndef runtime(x):\n    return x\n')
_SPEED = ('"Speed helpers."\n\n\ndef speed(x):\n    return x\n\n\n'
          'def fast(x):\n    return x\n')
_WORDS = ('"Stopword symbols."\n\n\ndef any(x):\n    return x\n\n\n'
          'def called(x):\n    return x\n\n\ndef named(x):\n    return x\n\n\n'
          'def function(x):\n    return x\n\n\ndef method(x):\n    return x\n\n\n'
          'def defined(x):\n    return x\n')
_LETTERS = ('"Letter symbols."\n\n\ndef a(x):\n    return x\n\n\n'
            'def f(x):\n    return x\n\n\ndef z(x):\n    return x\n')
_B3 = ('"Any class."\n\n\nclass any:\n    def method(self):\n        return 1\n\n'
       '    def run(self):\n        return 2\n')
_Q2 = '"Letter q."\n\n\ndef q(x):\n    return x\n'
_TWO_A = ('"A."\n\n\ndef method(x):\n    return x\n\n\n'
          'def function(x):\n    return x\n')
_TWO_B = ('"B."\n\n\ndef method(x):\n    return x\n\n\n'
          'def function(x):\n    return x\n')
_PRICING = '"Price helpers."\n\n\ndef line_total(price, qty):\n    return price * qty\n'
_OL = ('"One letter class."\n\n\nclass a:\n    def m(self):\n        return 1\n\n'
       '    def z(self):\n        return 2\n')
_SW = ('"Stopword class."\n\n\nclass function:\n    def any(self):\n        return 1\n\n'
       '    def method(self):\n        return 2\n')

FIXTURES = {
    "H1": {".naroth.json": _NAROTH, "tools.py": '"Tool helpers."\n\n\n'
           'def profile(x):\n    return x\n\n\ndef benchmark(x):\n    return x\n\n\n'
           'def runtime(x):\n    return x\n',
           "pricing.py": _PRICING,
           "memory.py": '"Memory helpers."\n\n\ndef keep_alive(x):\n    return x\n',
           "speedbox.py": _SPEED,
           "runtime.py": '"Runtime helpers."\n\n\ndef run_now(x):\n    return x\n',
           "extra.py": '"Extra helper symbols."\n\n\ndef helper(x):\n    return x\n\n\n'
           'def any(x):\n    return x\n\n\ndef called(x):\n    return x\n'},
    "H2": {".naroth.json": _NAROTH, "tools.py": _TOOLS, "pricing.py": _PRICING,
           "speedbox.py": _SPEED,
           "stop.py": '"Stopword names."\n\n\ndef function(x):\n    return x\n\n\n'
           'def method(x):\n    return x\n\n\ndef defined(x):\n    return x\n\n\n'
           'def named(x):\n    return x\n\n\ndef any(x):\n    return x\n\n\n'
           'def called(x):\n    return x\n'},
    "B1": {".naroth.json": _NAROTH, "tools.py": _TOOLS,
           "speedbox.py": _SPEED, "words.py": _WORDS},
    "B2": {".naroth.json": _NAROTH, "letters.py": _LETTERS},
    "B3": {".naroth.json": _NAROTH, "b3.py": _B3},
    "ZERO": {".naroth.json": _NAROTH, "pricing.py": _PRICING},
    "Q2": {".naroth.json": _NAROTH, "q.py": _Q2},
    "TWO": {".naroth.json": _NAROTH, "a.py": _TWO_A, "b.py": _TWO_B},
    "OL": {".naroth.json": _NAROTH, "ol.py": _OL},
    "SW": {".naroth.json": _NAROTH, "sw.py": _SW},
}

ARTICLE_SIX = [
    "Explain the {n}.", "Describe the {n}.", "Define the {n}.",
    "Where is the {n} defined?", "Is the {n} defined?", "What does the {n} do?",
]
ARTICLE_SIX_CAPS = [
    "Explain the {n}.", "Describe the {n}.", "Define the {n}.",
    "Where is the {n} defined?", "Is the {n} defined?", "What does the {n} do?",
]

PROMPTS = {
    "H1": (
        [p.format(n="method") for p in ARTICLE_SIX]
        + [p.format(n="function") for p in ARTICLE_SIX]
        + ["Explain the class.", "Define the class."]
        + ["Explain the any.", "Where is the any defined?", "Define the any.",
           "Explain the called.", "Is the any defined?", "What does the any do?"]
        + ["Which function is called q?", "Which file defines q?", "Define q.",
           "Define zzzz.", "What is a function called q?",
           "What is the function called q?", "Is there a function named q?",
           "Which function is called speed?", "Which function is called any?",
           "Which function is called method?"]
        + ["Describe the function method.", "What does the function method do."]
        + ["Define the.", "Define a class.", "Explain a class.",
           "Can you explain speed?", "Could you define speed?",
           "Explain method.", "Explain function.", "Explain the."]
    ),
    "H2": (
        [p.format(n="method") for p in ARTICLE_SIX]
        + [p.format(n="function") for p in ARTICLE_SIX]
        + ["Explain the any.", "Explain the called.", "Explain the defined.",
           "Explain the named.", "Describe the any.", "Where is the any defined?",
           "Which function is called method?", "Which function is called q?",
           "Which function is called any?", "Which file defines q?", "Define q.",
           "Define zzzz.", "Describe the function method.",
           "What does the function method do.", "Define the.", "Define a class.",
           "Explain a class.", "Explain the.", "Can you explain speed?",
           "Explain method.", "Explain function."]
    ),
    "B1": (
        [p.format(n="method") for p in ARTICLE_SIX]
        + [p.format(n="function") for p in ARTICLE_SIX]
        + ["Explain the any.", "Explain the called.", "Explain the defined.",
           "Explain the named.", "Define the any.", "Where is the any defined?",
           "Is the any defined.", "What does the any do.", "Explain the class.",
           "Describe the function method.", "What does the function method do.",
           "Which function is called q?", "Which file defines q?", "Define q.",
           "Define zzzz.", "What is a function called q?",
           "What is the function called q?", "Is there a function named q?",
           "Which function is called any?", "Which function is called method?",
           "Define the.", "Define a class.", "Explain a class.",
           "Can you explain speed?", "Explain method.", "Explain function.",
           "Explain the."]
    ),
    "B2": (
        ["Explain a.", "Describe a.", "Define a.", "Where is a defined?",
         "Is a defined.", "What does a do.", "Which file defines a?",
         "Is there a function named a?", "Explain the a.", "Explain the f.",
         "Explain f.", "What does f do.", "Describe z.", "Explain z.",
         "Which function is called f?", "Which function is called z?",
         "Which function is called q?", "Which file defines q?", "Define q.",
         "Define zzzz.", "What is a function called q?",
         "What is the function called q?", "Is there a function named q?",
         "Define the.", "Define a class.", "Explain a class.",
         "Describe the function method.", "Explain method.", "Explain function."]
    ),
    "B3": (
        [p.format(n="method") for p in ARTICLE_SIX]
        + ["Explain the any.", "Where is the any defined?", "Define the any.",
           "Explain the class.", "Define a class.", "Explain a class.",
           "Explain method.", "Explain function.", "Explain the.",
           "Describe the function method.", "What does the function method do.",
           "Which function is called q?", "Which function is called method?",
           "Which function is called any?", "Which function is called run?",
           "Which function is called speed?", "Define the.",
           "Can you explain speed?", "Explain run.", "What does run do."]
    ),
    "ZERO": (
        [p.format(n="method") for p in ARTICLE_SIX]
        + [p.format(n="function") for p in ARTICLE_SIX]
        + ["Explain the class.", "Define a class.", "Explain a class.",
           "Define the.", "Explain the any.", "Explain the called.",
           "Explain method.", "Explain function.",
           "Which function is called q?", "Which function is called zzzz?",
           "Which file defines q?", "Define q.", "Define zzzz.",
           "What is a function called q?", "Is there a function named q?"]
    ),
    "Q2": (
        ["Which function is called q?", "Which file defines q?", "Define q.",
         "What is a function called q?", "What is the function called q?",
         "Is there a function named q?", "Describe q.", "Explain q.",
         "Where is q defined?", "Is q defined?", "What does q do.",
         "Which function is called zzzz?", "Define zzzz."]
    ),
    "TWO": (
        [p.format(n="method") for p in ARTICLE_SIX]
        + [p.format(n="function") for p in ARTICLE_SIX]
        + ["Which function is called method?", "Which function is called function?",
           "Define the.", "Describe the function method.",
           "What does the function method do."]
    ),
    "OL": (
        ["Is there a class named a?", "Define a.", "Explain a.", "Where is a defined?",
         "Describe a.", "What does a do.", "Which file defines a?",
         "Is a defined.", "Is there a method named m?", "Where is m defined?",
         "Define m.", "What does m do.", "Describe m.", "Explain m.",
         "Is there a method named z?", "What does z do.", "Describe z.",
         "Explain the class.", "Define the.", "Explain the m.", "Explain the z.",
         "Define the z.", "Explain the method.", "Explain the function.",
         "Which function is called a?", "Which function is called m?"]
    ),
    "SW": (
        ["Is there a class named function?", "Where is function defined?",
         "Explain function.", "Explain the function.", "Define the function.",
         "Where is the function defined?", "Is the function defined.",
         "What does the function do.", "Describe the function.",
         "Explain the method.", "Where is the method defined?",
         "Is the method defined.", "What does the method do.",
         "Explain the any.", "Define any.", "Where is any defined?",
         "What does any do.", "Is there a method named any?",
         "Is there a method named method?", "Which function is called method?",
         "Which function is called any?", "Explain method.", "Explain any.",
         "Explain the.", "Define a meth."]
    ),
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
                rec["intent"] = talk.classify_intent(prompt, repo=repo)
            except Exception as exc:
                rec["intent"] = "ERR:" + str(exc)
            try:
                rec["is_repo_question"] = repo_answers.is_repo_question(prompt, repo=repo)
            except Exception as exc:
                rec["is_repo_question"] = "ERR:" + str(exc)
            rows[prompt] = rec
        out[fx] = rows
print(json.dumps(out))
'''


def run_api(tree: Path) -> dict:
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
           "PYTHONPATH": str(tree / "naroth")}
    proc = subprocess.run(
        [sys.executable, "-B", "-c", PROBE_CODE],
        input=json.dumps({"fixtures": FIXTURES, "prompts": PROMPTS}),
        cwd=str(tree / "naroth"), env=env,
        capture_output=True, text=True, timeout=600, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr[-3000:])
    return json.loads(proc.stdout)


def run_cli(tree: Path, files: dict, prompt: str, home: Path) -> dict:
    with tempfile.TemporaryDirectory(prefix="naroth-r111-brd-cli-") as td:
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
        raw = proc.stdout.replace(str(repo), "<REPO>").replace(str(repo).upper(), "<REPO>")
        err = proc.stderr or ""
        out_flat = " ".join(raw.split())
        bad_plan = ("planner_failed" in (out_flat + " " + err).lower()
                    or "task planner" in (out_flat + " " + err).lower())
        return {
            "prompt": prompt,
            "returncode": proc.returncode,
            "traceback": "Traceback" in err or "Traceback" in raw,
            "stdout_flat": out_flat,
            "stderr": err[-800:],
            "checkout_clean": before == after == "",
            "planner_failed": bad_plan,
        }


def norm(text: str, fx: str) -> str:
    names = [fx, "fixture_repo"]
    for name in names:
        text = text.replace(f"Repo check: {name} at ", "Repo check: FX at ")
        text = text.replace(f"MAX INSPECTED THE REPO: {name.upper()} AT ",
                            "MAX INSPECTED THE REPO: FX AT ")
    return text


def main() -> int:
    old = run_api(OLD_WT)
    new = run_api(NEW_WT)
    out = {
        "old_head": OLD_HEAD, "new_head": NEW_HEAD,
        "fixtures": {k: v for k, v in FIXTURES.items() if k not in ("H1", "H2")},
        "prompt_lists": PROMPTS,
        "rows": {}, "cli": {}, "summary": {},
    }
    with tempfile.TemporaryDirectory(prefix="naroth-r111-brd-home-") as hd:
        home = Path(hd)
        for fx, prompts in PROMPTS.items():
            out["rows"][fx] = {}
            out["cli"][fx] = {}
            for index, prompt in enumerate(prompts):
                o = old[fx][prompt]
                n = new[fx][prompt]
                cli = run_cli(NEW_WT, FIXTURES[fx], prompt,
                              home / "new" / fx / str(index))
                api_norm = norm(n["Simple"], fx)
                cli_norm = norm(cli["stdout_flat"], fx)
                row = {
                    "old_simple": o["Simple"],
                    "old_max": o["MAX"],
                    "new_simple": n["Simple"],
                    "new_max": n["MAX"],
                    "changed_vs_old": (n["Simple"] != o["Simple"]
                                       or n["MAX"] != o["MAX"]),
                    "new_intent": n["intent"],
                    "new_is_repo_question": n["is_repo_question"],
                    "cli": cli,
                    "cli_equals_api": cli_norm == api_norm,
                    "cli_clean": (cli["returncode"] == 0
                                  and not cli["traceback"]
                                  and cli["checkout_clean"]
                                  and not cli["planner_failed"]),
                    "new_ambiguity": ("which one do you mean" in n["Simple"].lower()
                                      and "matches " in n["Simple"].lower()),
                    "new_summary": ("top-level entries" in n["Simple"].lower()),
                    "new_no_symbol": ("no function, method, or class named" in n["Simple"].lower()),
                    "new_definition": " is defined in " in n["Simple"].lower(),
                    "new_clarify": ("which file or function do you mean?" in n["Simple"].lower()
                                    or "which function or class do you mean?" in n["Simple"].lower()),
                }
                out["rows"][fx][prompt] = row
                out["cli"][fx][prompt] = cli
                if row["changed_vs_old"]:
                    old_cli = run_cli(OLD_WT, FIXTURES[fx], prompt,
                                      home / "old" / fx / str(index))
                    row["old_cli"] = old_cli
    changed = []
    mismatches = []
    unclean = []
    planner = []
    for fx, prompts in PROMPTS.items():
        for prompt in prompts:
            row = out["rows"][fx][prompt]
            if row["changed_vs_old"]:
                changed.append([fx, prompt])
            if not row["cli_equals_api"]:
                mismatches.append({"fx": fx, "prompt": prompt,
                                   "api": norm(row["new_simple"], fx),
                                   "cli": norm(row["cli"]["stdout_flat"], fx),
                                   "rc": row["cli"]["returncode"],
                                   "stderr": row["cli"]["stderr"][-300:]})
            if not row["cli_clean"]:
                unclean.append({"fx": fx, "prompt": prompt,
                                "rc": row["cli"]["returncode"],
                                "traceback": row["cli"]["traceback"],
                                "planner_failed": row["cli"]["planner_failed"],
                                "clean": row["cli"]["checkout_clean"]})
            if row["cli"]["planner_failed"]:
                planner.append({"fx": fx, "prompt": prompt,
                                "out": row["cli"]["stdout_flat"][-200:],
                                "err": row["cli"]["stderr"][-200:]})
    out["summary"] = {
        "total_prompts": sum(len(v) for v in PROMPTS.values()),
        "changed_count": len(changed),
        "changed": changed,
        "cli_mismatch_count": len(mismatches),
        "cli_mismatches": mismatches,
        "cli_unclean_count": len(unclean),
        "cli_unclean": unclean,
        "planner_failed_count": len(planner),
        "planner_failed": planner,
        "worktrees_clean_after": {
            "old": subprocess.run(
                ["git", "-c", "safe.directory=*", "-C", str(OLD_WT),
                 "status", "--porcelain"], capture_output=True,
                text=True).stdout == "",
            "new": subprocess.run(
                ["git", "-c", "safe.directory=*", "-C", str(NEW_WT),
                 "status", "--porcelain"], capture_output=True,
                text=True).stdout == "",
        },
    }
    (HERE / "round111_border_probes.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for fx, prompts in PROMPTS.items():
        print(f"=== {fx}")
        for prompt in prompts:
            row = out["rows"][fx][prompt]
            mark = "MOVE" if row["changed_vs_old"] else "same"
            print(f"[{mark}] {prompt}")
            print(f"   old: {row['old_simple']}")
            print(f"   new: {row['new_simple']}")
            if row["changed_vs_old"]:
                oc = row["old_cli"]
                print(f"   old-cli(rc={oc['returncode']}): {oc['stdout_flat'][-220:]}")
            print(f"   cli(rc={row['cli']['returncode']},eq={row['cli_equals_api']}): "
                  f"{row['cli']['stdout_flat'][:220]}")
    print("CHANGED", len(changed))
    for item in changed:
        print("  ", item)
    print("CLI MISMATCHES", len(mismatches))
    for item in mismatches:
        print("  ", item)
    print("CLI UNCLEAN", len(unclean))
    for item in unclean:
        print("  ", item)
    print("PLANNER_FAILED", len(planner))
    for item in planner:
        print("  ", item)
    print("WORKTREES", out["summary"]["worktrees_clean_after"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
