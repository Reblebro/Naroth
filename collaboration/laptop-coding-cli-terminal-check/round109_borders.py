#!/usr/bin/env python3
"""Round 109 border probes with my own fixtures.

Fixtures:
  B1: words.py defines any, called, named, function, method, defined;
      tools.py and speedbox.py hold perf helpers.
  B2: letters.py defines one-letter functions a, f, z.
  B3: b3.py defines class any with method method.

Runs old da0da56e and new 720d775e in API Simple + MAX, and real CLI on new
(and old for every prompt) on the exact fixtures. Writes round109_borders.json.
Read-only against the worktrees.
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
OLD_WT = Path("/tmp/naroth-cli-head-r108-24405f95")
NEW_WT = Path("/tmp/naroth-cli-head-r109-24405f95")
OLD_HEAD = "da0da56e1fca41eb633313b39a99fa0f4c07c9cb"
NEW_HEAD = "720d775e7045d62a554b61f2cdf63dd725de1d2d"

_NAROTH = json.dumps({"test": ["python3", "-B", "-m", "unittest", "-q"],
                      "docker_image": "naroth-test-image-not-present:0"}) + "\n"
_TOOLS = ('"Tool helpers."\n\n\ndef profile(x):\n    return x\n\n\n'
          'def benchmark(x):\n    return x\n\n\ndef runtime(x):\n    return x\n')
_SPEED = ('"Speed helpers."\n\n\ndef speed(x):\n    return x\n\n\n'
          'def fast(x):\n    return x\n')
_WORDS = ('"Stopword symbols."\n\n\n'
          'def any(x):\n    return x\n\n\n'
          'def called(x):\n    return x\n\n\n'
          'def named(x):\n    return x\n\n\n'
          'def function(x):\n    return x\n\n\n'
          'def method(x):\n    return x\n\n\n'
          'def defined(x):\n    return x\n')
_LETTERS = ('"Letter symbols."\n\n\ndef a(x):\n    return x\n\n\n'
            'def f(x):\n    return x\n\n\n'
            'def z(x):\n    return x\n')
_B3 = ('"Any class."\n\n\nclass any:\n    def method(self):\n        return 1\n\n'
       '    def run(self):\n        return 2\n')

FIXTURES = {
    "B1": {".naroth.json": _NAROTH, "tools.py": _TOOLS,
           "speedbox.py": _SPEED, "words.py": _WORDS},
    "B2": {".naroth.json": _NAROTH, "letters.py": _LETTERS},
    "B3": {".naroth.json": _NAROTH, "b3.py": _B3},
}

WORDS = [("any", 4), ("called", 8), ("named", 12),
         ("function", 16), ("method", 20), ("defined", 24)]

B1 = [
    # fixed Round 108/109 subject and syntax cases
    "Is there any speed function?",
    "Is there a function called speed?",
    "What is the function called speed?",
    "Is there any function called speed?",
    "Is there any benchmark function?",
    "Is there any benchmark function for speed?",
    "Is there a benchmark function for speed?",
    "Is there any profile function?",
    "Is there any runtime function?",
    "Is there any function in words.py?",
    "Is there any zzzz method?",
    "Is there any function?",
    "Is there a function?",
    "Is there a method?",
    "Describe the function method.",
    "What does the function speed do?",
    "Is there any function that profiles?",
    # explicit names
    "Is there an any function?",
    "Is there an any?",
    "Is there a function called called?",
    "Is there a function named any?",
    "Is there a function called any?",
    "Is there a function named called?",
    "Is there any function called called?",
    "Is there any function called any?",
    "Is there a function named function?",
    "Is there a function called method?",
    "Is there a function named defined?",
    "Is there a function named named?",
    # syntax-word capture risks
    "Is there a defined behavior?",
    "Is there any defined function?",
    "Is there any named function?",
    "Is there any called function?",
    "Is there a called function?",
    "Is there a named function?",
]
for word, _line in WORDS:
    B1 += [
        f"Define {word}.",
        f"Describe {word}.",
        f"Explain {word}.",
        f"Where is {word} defined?",
        f"Is {word} defined?",
        f"What does {word} do?",
        f"What does {word} mean?",
        f"Which file defines {word}?",
        f"Is there a function named {word}?",
    ]

B2 = [
    "Is there a function named a?",
    "Is there a function called f?",
    "Is there a function named z?",
    "Is there a z function?",
    "Where is a defined?",
    "Where is f defined?",
    "Where is z defined?",
    "What does a do?",
    "What does f do?",
    "What does z do?",
    "Describe a.",
    "Describe f.",
    "Define a.",
    "Define f.",
    "Define z.",
    "Which file defines a?",
    "Is a defined?",
    "Is f defined?",
    "Is there a function named q?",
]

B3 = [
    "Is there an any class?",
    "Is there a class named any?",
    "Where is any defined?",
    "What does any do?",
    "Describe any.",
    "Define any.",
    "Where is method defined?",
    "Which file defines method?",
    "Is method defined?",
    "Is there a method named method?",
    "Is there a method called method?",
    "What does method do?",
    "Describe method.",
    "Where is run defined?",
    "What does run do?",
    "Is there a method in b3.py?",
]

PROMPTS = {"B1": B1, "B2": B2, "B3": B3}
OLD_CLI_KEYS = {
    "Define any.", "Where is any defined?", "Is there a function named a?",
    "Is there a defined behavior?", "Is there any defined function?",
    "Is there any speed function?", "Is there a function?", "Is there a method?",
    "Where is method defined?", "Is there an any class?",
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
        capture_output=True, text=True, timeout=420, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr[-3000:])
    return json.loads(proc.stdout)


def run_cli(tree: Path, files: dict, prompt: str, home: Path) -> dict:
    with tempfile.TemporaryDirectory(prefix="naroth-r109-border-cli-") as td:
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


def at_level(answer: str, level: str) -> str:
    if level != "MAX":
        return answer
    body = answer[len("Repo check: "):] if answer.startswith("Repo check: ") else answer
    return "MAX INSPECTED THE REPO: " + body.upper()


SPEED = "Repo check: speed is defined in speedbox.py at line 4: def speed(x):."
BENCHMARK = "Repo check: benchmark is defined in tools.py at line 8: def benchmark(x):."
PROFILE = "Repo check: profile is defined in tools.py at line 4: def profile(x):."
RUNTIME = "Repo check: runtime is defined in tools.py at line 12: def runtime(x):."
WORDS_LIST = ("Repo check: words.py has 25 lines; 6 function(s): any (line 4), "
              "called (line 8), named (line 12), function (line 16), "
              "method (line 20), defined (line 24).")
ZZZZ = ("Repo check: no function, method, or class named 'zzzz' was found in the "
        "repository Python files.")


def word_answer(word: str, line: int) -> str:
    return f"Repo check: {word} is defined in words.py at line {line}: def {word}(x):."


EXACT = {
    "Is there any speed function?": SPEED,
    "Is there a function called speed?": SPEED,
    "What is the function called speed?": SPEED,
    "Is there any function called speed?": SPEED,
    "Is there any benchmark function?": BENCHMARK,
    "Is there any benchmark function for speed?": BENCHMARK,
    "Is there a benchmark function for speed?": BENCHMARK,
    "Is there any profile function?": PROFILE,
    "Is there any runtime function?": RUNTIME,
    "Is there any function in words.py?": WORDS_LIST,
    "Is there any zzzz method?": ZZZZ,
    "Is there an any function?": word_answer("any", 4),
    "Is there an any?": word_answer("any", 4),
    "Is there a function called called?": word_answer("called", 8),
    "Is there a function named any?": word_answer("any", 4),
    "Is there a function called any?": word_answer("any", 4),
    "Is there a function named called?": word_answer("called", 8),
    "Is there any function called called?": word_answer("called", 8),
    "Is there any function called any?": word_answer("any", 4),
    "Is there a function named function?": word_answer("function", 16),
    "Is there a function called method?": word_answer("method", 20),
    "Is there a function named defined?": word_answer("defined", 24),
    "Is there a function named named?": word_answer("named", 12),
}
for word, line in WORDS:
    EXACT[f"Is there a function named {word}?"] = word_answer(word, line)
    for pattern in ("Define {}.", "Describe {}.", "Explain {}.",
                    "Where is {} defined?", "Is {} defined?",
                    "What does {} do?", "What does {} mean?",
                    "Which file defines {}?"):
        EXACT[pattern.format(word)] = word_answer(word, line)

B2_EXPECTED_FACTS = {
    "Is there a function named a?": ["a", "letters.py at line 4", "def a(x)"],
    "Is there a function called f?": ["f", "letters.py at line 8", "def f(x)"],
    "Is there a function named z?": ["z", "letters.py at line 12", "def z(x)"],
    "Is there a z function?": ["z", "letters.py at line 12", "def z(x)"],
    "Where is a defined?": ["a", "letters.py at line 4", "def a(x)"],
    "Where is f defined?": ["f", "letters.py at line 8", "def f(x)"],
    "Where is z defined?": ["z", "letters.py at line 12", "def z(x)"],
    "What does a do?": ["a", "letters.py at line 4", "def a(x)"],
    "What does f do?": ["f", "letters.py at line 8", "def f(x)"],
    "What does z do?": ["z", "letters.py at line 12", "def z(x)"],
    "Describe a.": ["a", "letters.py at line 4", "def a(x)"],
    "Describe f.": ["f", "letters.py at line 8", "def f(x)"],
    "Define a.": ["a", "letters.py at line 4", "def a(x)"],
    "Define f.": ["f", "letters.py at line 8", "def f(x)"],
    "Define z.": ["z", "letters.py at line 12", "def z(x)"],
    "Which file defines a?": ["a", "letters.py at line 4", "def a(x)"],
    "Is a defined?": ["a", "letters.py at line 4", "def a(x)"],
    "Is f defined?": ["f", "letters.py at line 8", "def f(x)"],
    "Is there a function named q?": ["named 'q'"],
}

B3_EXPECTED_FACTS = {
    "Is there an any class?": ["any", "b3.py at line 4"],
    "Is there a class named any?": ["any", "b3.py at line 4"],
    "Where is any defined?": ["any", "b3.py at line 4"],
    "What does any do?": ["any", "b3.py at line 4"],
    "Describe any.": ["any", "b3.py at line 4"],
    "Define any.": ["any", "b3.py at line 4"],
    "Where is method defined?": ["method", "b3.py at line 5"],
    "Which file defines method?": ["method", "b3.py at line 5"],
    "Is method defined?": ["method", "b3.py at line 5"],
    "Is there a method named method?": ["method", "b3.py at line 5"],
    "Is there a method called method?": ["method", "b3.py at line 5"],
    "What does method do?": ["method", "b3.py at line 5"],
    "Describe method.": ["method", "b3.py at line 5"],
    "Where is run defined?": ["run", "b3.py at line 8"],
    "What does run do?": ["run", "b3.py at line 8"],
    "Is there a method in b3.py?": ["b3.py", "method"],
}


def judge_exact(prompt: str) -> dict:
    return {"kind": "exact", "expected": EXACT[prompt]}


def judge_fact(prompt: str, facts: list[str]) -> dict:
    return {"kind": "facts", "facts": facts}


def is_noncapture(answer: str) -> bool:
    low = answer.lower()
    definition_capture = ("is defined in words.py at line 16" in low
                          or "def function(x)" in low
                          or "is defined in words.py at line 20" in low
                          or "def method(x)" in low
                          or "is defined in words.py at line 24" in low
                          or "def defined(x)" in low)
    return not (definition_capture or "matches " in low
                or "which one do you mean" in low)


def main() -> int:
    if "--rejudge" in sys.argv:
        out = json.loads((HERE / "round109_borders.json").read_text(encoding="utf-8"))
        for prompt, r in out["rows"]["B1"].items():
            if r.get("judge", {}).get("kind") == "noncapture":
                r["pass_new"] = is_noncapture(r["new_simple"])
                r["pass_old"] = is_noncapture(r["old_simple"])
        summary = {}
        for fx, rows in out["rows"].items():
            judged = {p: r for p, r in rows.items() if "pass_new" in r}
            summary[fx] = {
                "total": len(rows),
                "judged": len(judged),
                "new_pass": sum(1 for r in judged.values() if r["pass_new"]),
                "new_fail": [p for p, r in judged.items() if not r["pass_new"]],
                "old_pass": sum(1 for r in judged.values() if r["pass_old"]),
                "old_fail": [p for p, r in judged.items() if not r["pass_old"]],
                "changed_vs_old": [p for p, r in rows.items() if r["changed_vs_old"]],
            }
        out["summary"] = summary
        (HERE / "round109_borders.json").write_text(
            json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        for fx, s in summary.items():
            print(fx, "judged", s["judged"], "new_pass", s["new_pass"],
                  "old_pass", s["old_pass"], "new_fail", len(s["new_fail"]),
                  "old_fail", len(s["old_fail"]))
        print("CLEAN", out.get("worktrees_clean_after"))
        return 0
    old = run_api(OLD_WT)
    new = run_api(NEW_WT)
    out = {"old_head": OLD_HEAD, "new_head": NEW_HEAD,
           "fixtures": {k: v for k, v in FIXTURES.items() if k != "B1"},
           "prompt_lists": PROMPTS, "rows": {}, "cli": {}, "summary": {}}
    with tempfile.TemporaryDirectory(prefix="naroth-r109-border-home-") as hd:
        home = Path(hd)
        for fx, prompts in PROMPTS.items():
            out["rows"][fx] = {}
            out["cli"][fx] = {}
            for index, prompt in enumerate(prompts):
                o = old[fx][prompt]
                n = new[fx][prompt]
                row = {
                    "old_simple": o["Simple"],
                    "old_max": o["MAX"],
                    "new_simple": n["Simple"],
                    "new_max": n["MAX"],
                    "changed_vs_old": n["Simple"] != o["Simple"],
                    "new_intent": n["intent"],
                    "new_is_repo_question": n["is_repo_question"],
                }
                if fx == "B1" and prompt in EXACT:
                    exp = EXACT[prompt]
                    row["judge"] = judge_exact(prompt)
                    row["pass_new"] = (n["Simple"] == exp
                                       and n["MAX"] == at_level(exp, "MAX"))
                    row["pass_old"] = (o["Simple"] == exp
                                       and o["MAX"] == at_level(exp, "MAX"))
                elif fx == "B2":
                    facts = B2_EXPECTED_FACTS[prompt]
                    row["judge"] = judge_fact(prompt, facts)
                    low = n["Simple"].lower()
                    row["pass_new"] = all(f.lower() in low for f in facts)
                    low_old = o["Simple"].lower()
                    row["pass_old"] = all(f.lower() in low_old for f in facts)
                elif fx == "B3":
                    facts = B3_EXPECTED_FACTS[prompt]
                    row["judge"] = judge_fact(prompt, facts)
                    low = n["Simple"].lower()
                    row["pass_new"] = all(f.lower() in low for f in facts)
                    low_old = o["Simple"].lower()
                    row["pass_old"] = all(f.lower() in low_old for f in facts)
                elif fx == "B1":
                    row["judge"] = {"kind": "noncapture"}
                    row["pass_new"] = is_noncapture(n["Simple"])
                    row["pass_old"] = is_noncapture(o["Simple"])
                out["rows"][fx][prompt] = row
                old_cli = None
                if prompt in OLD_CLI_KEYS:
                    old_cli = run_cli(OLD_WT, FIXTURES[fx], prompt,
                                      home / "old" / fx / str(index))
                out["cli"][fx][prompt] = {
                    "old": old_cli,
                    "new": run_cli(NEW_WT, FIXTURES[fx], prompt, home / "new" / fx / str(index)),
                }
    summary = {}
    for fx, rows in out["rows"].items():
        judged = {p: r for p, r in rows.items() if "pass_new" in r}
        summary[fx] = {
            "total": len(rows),
            "judged": len(judged),
            "new_pass": sum(1 for r in judged.values() if r["pass_new"]),
            "new_fail": [p for p, r in judged.items() if not r["pass_new"]],
            "old_pass": sum(1 for r in judged.values() if r["pass_old"]),
            "old_fail": [p for p, r in judged.items() if not r["pass_old"]],
            "changed_vs_old": [p for p, r in rows.items() if r["changed_vs_old"]],
        }
    out["summary"] = summary
    out["worktrees_clean_after"] = {
        name: subprocess.run(["git", "-c", "safe.directory=*", "-C", str(tree),
                              "status", "--porcelain"], capture_output=True,
                             text=True).stdout == ""
        for name, tree in (("old", OLD_WT), ("new", NEW_WT))
    }
    (HERE / "round109_borders.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for fx, rows in out["rows"].items():
        print(f"=== {fx}")
        for prompt, r in rows.items():
            mark = "PASS" if r.get("pass_new") else ("FAIL" if r.get("pass_new") is False else "INFO")
            print(f"[{mark}] {prompt} changed={r['changed_vs_old']}")
            print(f"   old: {r['old_simple']}")
            print(f"   new: {r['new_simple']}")
    print("SUMMARY", json.dumps(out["summary"], indent=1))
    print("CLEAN", out["worktrees_clean_after"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
