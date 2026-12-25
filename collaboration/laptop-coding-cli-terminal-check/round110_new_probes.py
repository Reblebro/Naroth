#!/usr/bin/env python3
"""Round 110 new border probes near the explicit-name parser.

Runs the 7 prompts named by the user plus a wider adversarial set on my own
H1, H2, B1, B2 and B3 fixtures in API Simple+MAX and the real CLI, comparing
720d775e (Round 109 head) with 4b9d253d (Round 110 head).
Writes round110_new_probes.json.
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
OLD_WT = Path("/tmp/naroth-cli-r109base-24405f95")
NEW_WT = Path("/tmp/naroth-cli-head-r110-24405f95")
OLD_HEAD = "720d775e7045d62a554b61f2cdf63dd725de1d2d"
NEW_HEAD = "4b9d253d553b912af5d7fb52e3ea4e32272279ad"

_NAROTH = json.dumps({"test": ["python3", "-B", "-m", "unittest", "-q"],
                      "docker_image": "naroth-test-image-not-present:0"}) + "\n"
_TOOLS = ('"""Tool helpers."""\n\n\ndef profile(x):\n    return x\n\n\n'
          'def benchmark(x):\n    return x\n\n\n'
          'def runtime(x):\n    return x\n')
_SPEED = ('"""Speed helpers."""\n\n\ndef speed(x):\n    return x\n\n\n'
          'def fast(x):\n    return x\n')
_EXTRA = ('"""Extra helper symbols."""\n\n\ndef helper(x):\n    return x\n\n\n'
          'def any(x):\n    return x\n\n\n'
          'def called(x):\n    return x\n')
_H1 = {".naroth.json": _NAROTH, "tools.py": _TOOLS, "speedbox.py": _SPEED,
       "extra.py": _EXTRA}
_STOP = ('"""Stopword names."""\n\n\ndef function(x):\n    return x\n\n\n'
         'def method(x):\n    return x\n\n\n'
         'def defined(x):\n    return x\n\n\n'
         'def named(x):\n    return x\n\n\n'
         'def any(x):\n    return x\n\n\n'
         'def called(x):\n    return x\n')
_H2 = {".naroth.json": _NAROTH, "tools.py": _TOOLS, "speedbox.py": _SPEED,
       "stop.py": _STOP}
_WORDS = ('"""Stopword symbols."""\n\n\ndef any(x):\n    return x\n\n\n'
          'def called(x):\n    return x\n\n\n'
          'def named(x):\n    return x\n\n\n'
          'def function(x):\n    return x\n\n\n'
          'def method(x):\n    return x\n\n\n'
          'def defined(x):\n    return x\n')
_B1 = {".naroth.json": _NAROTH, "tools.py": _TOOLS, "speedbox.py": _SPEED,
       "words.py": _WORDS}
_LETTERS = ('"""Letter symbols."""\n\n\ndef a(x):\n    return x\n\n\n'
            'def f(x):\n    return x\n\n\n'
            'def z(x):\n    return x\n')
_B2 = {".naroth.json": _NAROTH, "letters.py": _LETTERS}
_B3 = ('"""Any class."""\n\n\nclass any:\n    def method(self):\n        return 1\n\n'
       '    def run(self):\n        return 2\n')
_B3F = {".naroth.json": _NAROTH, "b3.py": _B3}

FIXTURES = {"H1": _H1, "H2": _H2, "B1": _B1, "B2": _B2, "B3": _B3F}

USER_PROBES = [
    "Define the.",
    "What does it do?",
    "Where is it defined?",
    "Is there a class named any?",
    "Which function is called q?",
    "Define a method.",
    "Explain the method.",
]

EXTRA = [
    "Describe the function method.",
    "What does the function method do?",
    "Explain method",
    "Explain method.",
    "Explain the method",
    "Explain this method.",
    "Explain this function.",
    "Explain the code.",
    "Can you explain speed?",
    "Could you define speed?",
    "Define speed",
    "Define the function speed.",
    "Define the function.",
    "Describe the function.",
    "Describe the method.",
    "What does the function do?",
    "What does the method do?",
    "Where is the function defined?",
    "Where is the method defined?",
    "Is the method defined?",
    "Is the function defined?",
    "Is there a function named the?",
    "Which function is called speed?",
    "Which function is called method?",
    "Is there a function named q?",
    "Which file defines q?",
    "Which file defines the?",
    "What does the function speed mean?",
    "What is a function called q?",
    "What is the function called q?",
    "Is there a method named method?",
    "Is there a class named function?",
    "Define a class.",
    "Explain a class.",
    "Describe a method.",
    "Where is a method defined?",
    "What does a method do?",
    "What does method mean?",
    "Is method defined?",
    "Is there any method?",
    "Is there a method?",
    "Define q.",
    "Define zzzz.",
    "Describe zzzz.",
    "Explain zzzz.",
    "Where is zzzz defined?",
    "What does zzzz do?",
    "Which file defines zzzz?",
]

PROMPTS = {fx: list(dict.fromkeys(USER_PROBES + EXTRA)) for fx in FIXTURES}

CLI_PROMPTS = {
    "H1": USER_PROBES + [
        "Describe the function method.", "Explain method", "Explain method.",
        "Explain the method", "Can you explain speed?", "Could you define speed?",
        "Define the function.", "Where is the method defined?",
        "Is the method defined?", "Which function is called q?",
    ],
    "B1": USER_PROBES + ["Describe the function method.", "Define a class.",
                         "Where is the method defined?", "Is method defined?",
                         "What does method mean?"],
    "B2": USER_PROBES + ["Is there a function named q?"],
    "B3": USER_PROBES + ["Which function is called method?",
                         "Describe the function method.",
                         "Define a class.", "Explain a class.",
                         "Is there a method named method?"],
    "H2": USER_PROBES + ["Describe the function method.",
                         "Where is the method defined?", "Is the method defined?",
                         "Describe the method.", "What does method mean?"],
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
    with tempfile.TemporaryDirectory(prefix="naroth-r110-new-cli-") as td:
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
            "stdout_flat": " ".join(raw.split()).replace("fixture_repo at", "FX at"),
            "stderr": (proc.stderr or "")[-800:],
            "checkout_clean": before == after == "",
        }


def norm(text: str) -> str:
    for name in ("H1", "H2", "B1", "B2", "B3", "fixture_repo"):
        text = text.replace(f"Repo check: {name} at ", "Repo check: FX at ")
        text = text.replace(f"MAX INSPECTED THE REPO: {name.upper()} AT ",
                            "MAX INSPECTED THE REPO: FX AT ")
    return text


def main() -> int:
    old = run_api(OLD_WT)
    new = run_api(NEW_WT)
    out = {"old_head": OLD_HEAD, "new_head": NEW_HEAD,
           "fixtures": {k: list(v) for k, v in FIXTURES.items()},
           "user_probes": USER_PROBES, "extra_probes": EXTRA,
           "prompt_lists": PROMPTS, "rows": {}, "cli": {}, "summary": {}}
    with tempfile.TemporaryDirectory(prefix="naroth-r110-new-home-") as hd:
        home = Path(hd)
        for fx, prompts in CLI_PROMPTS.items():
            out["cli"][fx] = {}
            for index, prompt in enumerate(prompts):
                out["cli"][fx][prompt] = run_cli(
                    NEW_WT, FIXTURES[fx], prompt, home / fx / str(index))
    changed = []
    for fx, prompts in PROMPTS.items():
        out["rows"][fx] = {}
        for prompt in prompts:
            o = old[fx][prompt]
            n = new[fx][prompt]
            row = {
                "old_simple": o["Simple"],
                "old_max": o["MAX"],
                "new_simple": n["Simple"],
                "new_max": n["MAX"],
                "changed_vs_old": n["Simple"] != o["Simple"] or n["MAX"] != o["MAX"],
                "new_intent": n["intent"],
                "new_is_repo_question": n["is_repo_question"],
            }
            out["rows"][fx][prompt] = row
            if row["changed_vs_old"]:
                changed.append([fx, prompt])
    cli_bad = []
    for fx, rows in out["cli"].items():
        for prompt, r in rows.items():
            api = norm(out["rows"][fx][prompt]["new_simple"])
            if (r["returncode"] != 0 or r["traceback"] or not r["checkout_clean"]
                    or r["stdout_flat"] != api):
                cli_bad.append({"fx": fx, "prompt": prompt, "api": api,
                                "cli": r["stdout_flat"], "rc": r["returncode"]})
    out["summary"] = {"changed_count": len(changed), "changed": changed,
                      "cli_total": sum(len(v) for v in out["cli"].values()),
                      "cli_mismatch_count": len(cli_bad), "cli_mismatches": cli_bad,
                      "worktrees_clean_after": {
                          "old": subprocess.run(
                              ["git", "-c", "safe.directory=*", "-C", str(OLD_WT),
                               "status", "--porcelain"],
                              capture_output=True, text=True).stdout == "",
                          "new": subprocess.run(
                              ["git", "-c", "safe.directory=*", "-C", str(NEW_WT),
                               "status", "--porcelain"],
                              capture_output=True, text=True).stdout == "",
                      }}
    (HERE / "round110_new_probes.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("USER PROBES ON H1 AND B3")
    for prompt in USER_PROBES:
        for fx in ("H1", "B3", "B1", "B2", "H2"):
            row = out["rows"][fx][prompt]
            print(f"[{fx}] {prompt}")
            print(f"   old: {row['old_simple']}")
            print(f"   new: {row['new_simple']}")
            print(f"   max: {row['new_max']}")
            print(f"   intent={row['new_intent']} repo_q={row['new_is_repo_question']}")
    print("CHANGED ROWS")
    for fx, prompt in changed:
        row = out["rows"][fx][prompt]
        print(f"[{fx}] {prompt}")
        print(f"   old: {row['old_simple']}")
        print(f"   new: {row['new_simple']}")
    print("CLI MISMATCHES", len(cli_bad))
    for item in cli_bad:
        print(item)
    print("SUMMARY", json.dumps({k: v for k, v in out["summary"].items()
                                 if k != "changed"}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
