#!/usr/bin/env python3
"""Round 106 reverse-fault probes: definition/file lookups refused because a
performance word (runtime, speed, memory, fast) is in the symbol name or path.

Runs API on old 5ebace5 and new 21bd513b, and real CLI on both trees for the
six prompts in the request (plus a few extra symbols). Read-only.
Writes round106_reverse_probes.json.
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
OLD_WT = Path("/tmp/naroth-cli-old-r106-24405f95")
NEW_WT = Path("/tmp/naroth-cli-head-r106-24405f95")
OLD_HEAD = "5ebace512489819ea5cdf1a6fc6b254e5bce1abc"
NEW_HEAD = "21bd513bd84176dbe0b35283f46c9bc2f3a82911"

FILES = {
    ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "-q"],
                                "docker_image": "naroth-test-image-not-present:0"}) + "\n",
    "tools.py": (
        '"""Tool helpers."""\n\n\n'
        "def profile(x):\n    return x\n\n\n"
        "def benchmark(x):\n    return x\n\n\n"
        "def runtime(x):\n    return x\n"
    ),
    "runtime.py": (
        '"""Runtime helpers."""\n\n\n'
        "def run_now(x):\n    return x\n"
    ),
    "memory.py": (
        '"""Memory helpers."""\n\n\n'
        "def keep_alive(x):\n    return x\n"
    ),
    "speedbox.py": (
        '"""Speed helpers."""\n\n\n'
        "def speed(x):\n    return x\n\n\n"
        "def run_time(x):\n    return x\n\n\n"
        "def memory(x):\n    return x\n\n\n"
        "def fast(x):\n    return x\n"
    ),
}

REQUEST_PROMPTS = [
    "What does runtime mean?",
    "What does runtime.py do?",
    "Which file defines runtime?",
    "What does run_time do?",
    "Where is memory.py?",
    "Is there a speed function?",
]

EXTRA_PROMPTS = [
    "What does speed do?",
    "What does speed mean?",
    "Where is speed defined?",
    "Which file defines speed?",
    "Is there a memory function?",
    "What does memory do?",
    "What does run_time mean?",
    "Where is run_time defined?",
    "Is there a run_time function?",
    "What does fast do?",
    "Is there a fast function?",
    "Which file defines fast?",
    "What does runtime.py contain?",
    "Which functions are in runtime.py?",
    "How many lines are in runtime.py?",
    "Where is runtime defined?",
    "Is runtime defined in tools.py?",
    "Explain run_time.",
    "Describe speed.",
    "Define speed.",
    "What does run_time return?",
    "Is there a function named speed?",
    "Is there a function called run_time?",
    "Is there a function in tools.py?",
    "What does memory.py do?",
    "Where is memory defined?",
]

PROMPTS = REQUEST_PROMPTS + EXTRA_PROMPTS

PROBE_CODE = r'''
import json, subprocess, sys, tempfile
from pathlib import Path
from naroth_cli import repo_answers, talk

payload = json.load(sys.stdin)
out = {}
with tempfile.TemporaryDirectory() as td:
    repo = Path(td) / "fixture_repo"
    repo.mkdir()
    for rel, text in payload["files"].items():
        (repo / rel).write_text(text, encoding="utf-8")
    for args in (["init", "-q"], ["add", "."],
                 ["-c", "user.name=T", "-c", "user.email=t@example.invalid",
                  "commit", "-qm", "init"]):
        subprocess.run(["git", "-c", "safe.directory=*", "-C", str(repo), *args],
                       check=True, capture_output=True, text=True)
    for prompt in payload["prompts"]:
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
        out[prompt] = rec
print(json.dumps(out))
'''


def run_api(tree: Path) -> dict:
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
           "PYTHONPATH": str(tree / "naroth")}
    proc = subprocess.run(
        [sys.executable, "-B", "-c", PROBE_CODE],
        input=json.dumps({"files": FILES, "prompts": PROMPTS}),
        cwd=str(tree / "naroth"), env=env,
        capture_output=True, text=True, timeout=300, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr[-3000:])
    return json.loads(proc.stdout)


def run_cli(tree: Path, prompt: str, home: Path) -> dict:
    with tempfile.TemporaryDirectory(prefix="naroth-r106-rev-cli-") as td:
        root = Path(td)
        repo = root / "fixture_repo"
        home.mkdir(parents=True, exist_ok=True)
        repo.mkdir()
        for rel, text in FILES.items():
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


def has_runtime_refusal(text: str) -> bool:
    low = text.lower()
    return "cannot tell" in low and "profiling" in low


def has_generic_refusal(text: str) -> bool:
    low = text.lower()
    return "i don't know that from the repo" in low or "won't guess" in low


def has_definition(text: str) -> bool:
    low = text.lower()
    return "is defined in" in low and ("def " in low or "line" in low)


def main() -> int:
    old_api = run_api(OLD_WT)
    new_api = run_api(NEW_WT)
    out = {"old_head": OLD_HEAD, "new_head": NEW_HEAD,
           "fixture_files": list(FILES),
           "request_prompts": REQUEST_PROMPTS,
           "extra_prompts": EXTRA_PROMPTS,
           "api": {}, "cli_new": {}, "cli_old": {}}
    for prompt in PROMPTS:
        o = old_api[prompt]["Simple"]
        n = new_api[prompt]["Simple"]
        nmax = new_api[prompt]["MAX"]
        out["api"][prompt] = {
            "old_simple": o,
            "new_simple": n,
            "new_max": nmax,
            "old_runtime_refusal": has_runtime_refusal(o["answer"]),
            "new_runtime_refusal": has_runtime_refusal(n["answer"]),
            "old_generic_refusal": has_generic_refusal(o["answer"]),
            "new_generic_refusal": has_generic_refusal(n["answer"]),
            "new_definition": has_definition(n["answer"]),
            "changed": o["answer"] != n["answer"],
        }
    with tempfile.TemporaryDirectory(prefix="naroth-r106-rev-home-") as hd:
        home = Path(hd)
        for i, prompt in enumerate(PROMPTS):
            out["cli_new"][prompt] = run_cli(NEW_WT, prompt, home / "new" / str(i))
            out["cli_old"][prompt] = run_cli(OLD_WT, prompt, home / "old" / str(i))
    for prompt in PROMPTS:
        for tag in ("cli_new", "cli_old"):
            rec = out[tag][prompt]
            flat = rec["stdout_flat"]
            rec["runtime_refusal"] = has_runtime_refusal(flat)
            rec["generic_refusal"] = has_generic_refusal(flat)
            rec["any_refusal"] = rec["runtime_refusal"] or rec["generic_refusal"]
            rec["definition"] = has_definition(flat)

    def bad_rows(tag: str) -> list[str]:
        bad = []
        for prompt in PROMPTS:
            rec = out["api"][prompt]
            if tag == "api_old":
                bad.append(prompt) if rec["old_runtime_refusal"] or rec["old_generic_refusal"] else None
            elif tag == "api_new":
                bad.append(prompt) if rec["new_runtime_refusal"] or rec["new_generic_refusal"] else None
            elif tag == "cli_new":
                bad.append(prompt) if out["cli_new"][prompt]["any_refusal"] else None
            elif tag == "cli_old":
                bad.append(prompt) if out["cli_old"][prompt]["any_refusal"] else None
        return bad

    out["summary"] = {
        "api_old_refused": bad_rows("api_old"),
        "api_new_refused": bad_rows("api_new"),
        "cli_new_refused": bad_rows("cli_new"),
        "cli_old_refused": bad_rows("cli_old"),
        "api_new_vs_old_changed": [
            p for p in PROMPTS if out["api"][p]["changed"]],
        "api_regressions_old_not_refused_new_refused": [
            p for p in PROMPTS
            if not (out["api"][p]["old_runtime_refusal"] or out["api"][p]["old_generic_refusal"])
            and (out["api"][p]["new_runtime_refusal"] or out["api"][p]["new_generic_refusal"])],
        "cli_regressions_old_not_refused_new_refused": [
            p for p in PROMPTS
            if not out["cli_old"][p]["any_refusal"] and out["cli_new"][p]["any_refusal"]],
    }
    out["worktrees_clean_after"] = {
        "old": subprocess.run(["git", "-c", "safe.directory=*", "-C", str(OLD_WT),
                               "status", "--porcelain"], capture_output=True,
                              text=True).stdout == "",
        "new": subprocess.run(["git", "-c", "safe.directory=*", "-C", str(NEW_WT),
                               "status", "--porcelain"], capture_output=True,
                              text=True).stdout == "",
    }
    (HERE / "round106_reverse_probes.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("=== REQUEST PROMPTS ===")
    for prompt in REQUEST_PROMPTS:
        rec = out["api"][prompt]
        print(f"PROMPT: {prompt}")
        print(f"  API old: {rec['old_simple']['answer'][:220]}")
        print(f"  API new: {rec['new_simple']['answer'][:220]}")
        print(f"  API new refused={rec['new_runtime_refusal']}/{rec['new_generic_refusal']}")
        print(f"  CLI old: ref={out['cli_old'][prompt]['any_refusal']} | {out['cli_old'][prompt]['stdout_flat'][-160:]}")
        print(f"  CLI new: ref={out['cli_new'][prompt]['any_refusal']} | {out['cli_new'][prompt]['stdout_flat'][-160:]}")
    print("=== SUMMARY ===")
    print(json.dumps(out["summary"], indent=1))
    print("=== REFUSED NEW (API) ===")
    for prompt in out["summary"]["api_new_refused"]:
        rec = out["api"][prompt]
        print(f"  {prompt} | old_ref={rec['old_runtime_refusal'] or rec['old_generic_refusal']} | new: {rec['new_simple']['answer'][:180]}")
    print("=== REFUSED NEW (CLI) ===")
    for prompt in out["summary"]["cli_new_refused"]:
        print(f"  {prompt} | old_ref={out['cli_old'][prompt]['any_refusal']} | new: {out['cli_new'][prompt]['stdout_flat'][-200:]}")
    print("=== CHANGED API ANSWERS ===")
    for prompt in out["summary"]["api_new_vs_old_changed"]:
        rec = out["api"][prompt]
        print(f"  {prompt}\n    old: {rec['old_simple']['answer'][:200]}\n    new: {rec['new_simple']['answer'][:200]}")
    print("WORKTREES", out["worktrees_clean_after"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
