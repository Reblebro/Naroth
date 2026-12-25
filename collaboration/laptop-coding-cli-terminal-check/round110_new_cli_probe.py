#!/usr/bin/env python3
"""Round 110 focused CLI/API probe on the user's 7 prompts and explain prose.

Compares 720d775e, 4b9dc244 and 4b9d253d in API Simple+MAX, intent and real CLI.
Writes round110_new_cli_probe.json.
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
TREES = {
    "old": (Path("/tmp/naroth-cli-r109base-24405f95"), "720d775e7045d62a554b61f2cdf63dd725de1d2d"),
    "mid": (Path("/tmp/naroth-cli-old-r110-24405f95"), "4b9dc2447c504f8b43a32d56aed8c31e8ab84952"),
    "new": (Path("/tmp/naroth-cli-head-r110-24405f95"), "4b9d253d553b912af5d7fb52e3ea4e32272279ad"),
}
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
_STOP = ('"""Stopword names."""\n\n\ndef function(x):\n    return x\n\n\n'
         'def method(x):\n    return x\n\n\n'
         'def defined(x):\n    return x\n\n\n'
         'def named(x):\n    return x\n\n\n'
         'def any(x):\n    return x\n\n\n'
         'def called(x):\n    return x\n')
_WORDS = ('"""Stopword symbols."""\n\n\ndef any(x):\n    return x\n\n\n'
          'def called(x):\n    return x\n\n\n'
          'def named(x):\n    return x\n\n\n'
          'def function(x):\n    return x\n\n\n'
          'def method(x):\n    return x\n\n\n'
          'def defined(x):\n    return x\n')
_LETTERS = ('"""Letter symbols."""\n\n\ndef a(x):\n    return x\n\n\n'
            'def f(x):\n    return x\n\n\n'
            'def z(x):\n    return x\n')
_B3 = ('"""Any class."""\n\n\nclass any:\n    def method(self):\n        return 1\n\n'
       '    def run(self):\n        return 2\n')
FIXTURES = {
    "H1": {".naroth.json": _NAROTH, "tools.py": _TOOLS, "speedbox.py": _SPEED, "extra.py": _EXTRA},
    "H2": {".naroth.json": _NAROTH, "tools.py": _TOOLS, "speedbox.py": _SPEED, "stop.py": _STOP},
    "B1": {".naroth.json": _NAROTH, "tools.py": _TOOLS, "speedbox.py": _SPEED, "words.py": _WORDS},
    "B2": {".naroth.json": _NAROTH, "letters.py": _LETTERS},
    "B3": {".naroth.json": _NAROTH, "b3.py": _B3},
}
PROMPTS = [
    "Define the.",
    "What does it do?",
    "Where is it defined?",
    "Is there a class named any?",
    "Which function is called q?",
    "Define a method.",
    "Explain the method.",
    "Where is the method defined?",
    "Is the method defined?",
    "What does the method do?",
    "Describe the method.",
    "Explain method",
    "Explain method.",
    "Explain the method",
    "Explain the code.",
    "Explain this code.",
    "Explain recursion.",
    "Explain how tests work.",
    "Explain a method.",
    "Explain a function.",
    "Describe a method.",
    "Define a class.",
    "Explain a class.",
    "What does the function method do?",
    "Describe the function method.",
]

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
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(tree / "naroth")}
    proc = subprocess.run([sys.executable, "-B", "-c", PROBE_CODE],
                          input=json.dumps({"fixtures": FIXTURES, "prompts": {k: PROMPTS for k in FIXTURES}}),
                          cwd=str(tree / "naroth"), env=env,
                          capture_output=True, text=True, timeout=420, check=False)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr[-3000:])
    return json.loads(proc.stdout)


def run_cli(tree: Path, files: dict, prompt: str, home: Path) -> dict:
    with tempfile.TemporaryDirectory(prefix="naroth-r110-cli2-") as td:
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
        proc = subprocess.run([sys.executable, "-B", "-m", "naroth_cli", "--plain",
                               "--level", "Simple", "-p", prompt],
                              cwd=str(repo), env=env, capture_output=True, text=True,
                              timeout=180, check=False)
        raw = proc.stdout.replace(str(repo), "<REPO>")
        return {"returncode": proc.returncode, "traceback": "Traceback" in (proc.stderr or "") or "Traceback" in raw,
                "stdout_flat": " ".join(raw.split()), "stderr": (proc.stderr or "")[-500:]}


def main() -> int:
    api = {tag: run_api(tree) for tag, (tree, _head) in TREES.items()}
    out = {"heads": {tag: head for tag, (_t, head) in TREES.items()},
           "rows": {}, "cli": {}, "summary": {}}
    with tempfile.TemporaryDirectory(prefix="naroth-r110-cli2-home-") as hd:
        home = Path(hd)
        for fx in FIXTURES:
            out["rows"][fx] = {}
            out["cli"][fx] = {}
            for prompt in PROMPTS:
                row = {}
                for tag in TREES:
                    rec = api[tag][fx][prompt]
                    row[tag] = {"simple": rec["Simple"], "max": rec["MAX"],
                                "intent": rec["intent"], "repo_q": rec["is_repo_question"]}
                row["changed_mid_vs_old"] = row["mid"]["simple"] != row["old"]["simple"]
                row["changed_new_vs_mid"] = row["new"]["simple"] != row["mid"]["simple"]
                row["changed_new_vs_old"] = row["new"]["simple"] != row["old"]["simple"]
                out["rows"][fx][prompt] = row
                if prompt in ("Define the.", "Explain the method.", "Explain method",
                              "Explain method.", "Explain the code.", "Explain recursion.",
                              "Explain how tests work.", "Define a method.", "Define a class."):
                    out["cli"][fx][prompt] = {}
                    for i, tag in enumerate(TREES):
                        out["cli"][fx][prompt][tag] = run_cli(
                            TREES[tag][0], FIXTURES[fx], prompt,
                            home / fx / str(PROMPTS.index(prompt)) / tag)
    changes = []
    for fx, rows in out["rows"].items():
        for prompt, r in rows.items():
            if r["changed_new_vs_old"] or r["changed_new_vs_mid"]:
                changes.append({"fx": fx, "prompt": prompt,
                                "mid_vs_old": r["changed_mid_vs_old"],
                                "new_vs_mid": r["changed_new_vs_mid"],
                                "old": r["old"]["simple"],
                                "mid": r["mid"]["simple"],
                                "new": r["new"]["simple"],
                                "old_intent": r["old"]["intent"],
                                "mid_intent": r["mid"]["intent"],
                                "new_intent": r["new"]["intent"],
                                "old_repo_q": r["old"]["repo_q"],
                                "mid_repo_q": r["mid"]["repo_q"],
                                "new_repo_q": r["new"]["repo_q"]})
    out["summary"] = {"changes": changes,
                      "worktrees_clean_after": {
                          tag: subprocess.run(["git", "-c", "safe.directory=*", "-C", str(tree),
                                               "status", "--porcelain"],
                                              capture_output=True, text=True).stdout == ""
                          for tag, (tree, _head) in TREES.items()}}
    (HERE / "round110_new_cli_probe.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("CHANGES", len(changes))
    for ch in changes:
        print(f"[{ch['fx']}] {ch['prompt']} mid_vs_old={ch['mid_vs_old']} new_vs_mid={ch['new_vs_mid']}")
        print("  old:", ch["old"])
        print("  mid:", ch["mid"])
        print("  new:", ch["new"])
        print(f"  intent old/mid/new: {ch['old_intent']}/{ch['mid_intent']}/{ch['new_intent']} repo_q {ch['old_repo_q']}/{ch['mid_repo_q']}/{ch['new_repo_q']}")
    print("CLI KEY")
    for fx, rows in out["cli"].items():
        for prompt, tags in rows.items():
            print(f"[{fx}] {prompt}")
            for tag in ("old", "mid", "new"):
                r = tags[tag]
                print(f"  {tag}: rc={r['returncode']} {r['stdout_flat'][:180]}")
    print("CLEAN", out["summary"]["worktrees_clean_after"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
