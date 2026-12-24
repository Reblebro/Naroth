#!/usr/bin/env python3
"""Round 107 border probes: symbols that collide with stopwords and perf words.

Eight prompts from the Round 107 brief, on a superset fixture where speed.py,
latency.py, time, memory, speed and fast all exist. API runs Simple and MAX on
parent 21bd513b and head 8fbbac3; real CLI runs Simple on the head.
Also runs API on a minimal fixture (speedbox with speed and fast only).
Read-only against the worktrees. Writes round107_border_probes.json.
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
PARENT_WT = Path("/tmp/naroth-cli-old-r107-24405f95")
HEAD_WT = Path("/tmp/naroth-cli-head-r107-24405f95")
PARENT_HEAD = "21bd513bd84176dbe0b35283f46c9bc2f3a82911"
HEAD_HEAD = "8fbbac3ac1d5a25d8124875ed5fcf6f7e058dd93"

BASE = {
    ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "-q"],
                                "docker_image": "naroth-test-image-not-present:0"}) + "\n",
    "tools.py": (
        '"""Tool helpers."""\n\n\n'
        "def profile(x):\n    return x\n\n\n"
        "def benchmark(x):\n    return x\n\n\n"
        "def runtime(x):\n    return x\n"
    ),
    "pricing.py": (
        '"""Price helpers."""\n\n\n'
        "def line_total(price, qty):\n    return price * qty\n"
    ),
    "memory.py": (
        '"""Memory helpers."""\n\n\n'
        "def keep_alive(x):\n    return x\n"
    ),
    "speedbox.py": (
        '"""Speed helpers."""\n\n\n'
        "def speed(x):\n    return x\n\n\n"
        "def fast(x):\n    return x\n\n\n"
        "def latency(x):\n    return x\n\n\n"
        "def memory(x):\n    return x\n\n\n"
        "def time(x):\n    return x\n"
    ),
    "speed.py": (
        '"""Speed file."""\n\n\n'
        "def run_fast(x):\n    return x\n"
    ),
    "latency.py": (
        '"""Latency file."""\n\n\n'
        "def measure(x):\n    return x\n"
    ),
}

MINIMAL = {
    ".naroth.json": BASE[".naroth.json"],
    "tools.py": BASE["tools.py"],
    "pricing.py": BASE["pricing.py"],
    "memory.py": BASE["memory.py"],
    "speedbox.py": (
        '"""Speed helpers."""\n\n\n'
        "def speed(x):\n    return x\n\n\n"
        "def fast(x):\n    return x\n"
    ),
}

PROMPTS = [
    "Is there a function in speed.py?",
    "Where is fast defined in speedbox.py?",
    "Is there a named function?",
    "Is there a function called time?",
    "What does the function speed do?",
    "Which file defines latency?",
    "Is there a benchmark function for speed?",
    "Describe the memory function.",
]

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


def run_api(tree: Path, files: dict) -> dict:
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
           "PYTHONPATH": str(tree / "naroth")}
    proc = subprocess.run(
        [sys.executable, "-B", "-c", PROBE_CODE],
        input=json.dumps({"files": files, "prompts": PROMPTS}),
        cwd=str(tree / "naroth"), env=env,
        capture_output=True, text=True, timeout=420, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr[-3000:])
    return json.loads(proc.stdout)


def run_cli(tree: Path, prompt: str, home: Path) -> dict:
    with tempfile.TemporaryDirectory(prefix="naroth-r107-brd-cli-") as td:
        root = Path(td)
        repo = root / "fixture_repo"
        home.mkdir(parents=True, exist_ok=True)
        repo.mkdir()
        for rel, text in BASE.items():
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


def flags(text: str) -> dict:
    low = text.lower()
    return {
        "runtime_refusal": "cannot tell" in low and "profiling" in low,
        "generic_refusal": ("i don't know that from the repo" in low
                            or "won't guess" in low),
        "any_refusal": (("cannot tell" in low and "profiling" in low)
                        or "i don't know that from the repo" in low
                        or "won't guess" in low),
        "named_in": "named 'in'" in low,
        "named_for": "named 'for'" in low,
        "named_named": "named 'named'" in low,
        "named_any": "was not found in" in low and "named '" in low,
        "speed_def": "speed is defined in speedbox.py at line 4" in low,
        "fast_def": "fast is defined in speedbox.py at line 8" in low,
        "latency_def": "latency is defined in speedbox.py at line 12" in low,
        "memory_def": "memory is defined in speedbox.py at line 16" in low,
        "time_def": "time is defined in speedbox.py at line 20" in low,
        "benchmark_def": "benchmark is defined in tools.py at line 8" in low,
        "speed_py_listing": ("speed.py has 5 lines" in low
                             and "run_fast (line 4)" in low),
        "tools_listing": ("tools.py has 13 lines" in low
                          and "benchmark (line 8)" in low),
        "repo_summary": "top-level entries" in low,
        "ambiguity": ("matches 2 symbols" in low
                      or "which one do you mean" in low),
    }


def main() -> int:
    api_parent = run_api(PARENT_WT, BASE)
    api_head = run_api(HEAD_WT, BASE)
    api_head_min = run_api(HEAD_WT, MINIMAL)
    out = {
        "parent_head": PARENT_HEAD, "head": HEAD_HEAD,
        "fixture_files": list(BASE), "minimal_files": list(MINIMAL),
        "prompts": PROMPTS, "rows": {}, "minimal": {}, "cli_head": {},
    }
    with tempfile.TemporaryDirectory(prefix="naroth-r107-brd-home-") as hd:
        home = Path(hd)
        for index, prompt in enumerate(PROMPTS):
            cli = run_cli(HEAD_WT, prompt, home / str(index))
            cli.update(flags(cli["stdout_flat"]))
            out["cli_head"][prompt] = cli
    for prompt in PROMPTS:
        p_s = api_parent[prompt]["Simple"]["answer"]
        p_m = api_parent[prompt]["MAX"]["answer"]
        h_s = api_head[prompt]["Simple"]["answer"]
        h_m = api_head[prompt]["MAX"]["answer"]
        m_s = api_head_min[prompt]["Simple"]["answer"]
        out["minimal"][prompt] = {
            "simple": m_s, "max": api_head_min[prompt]["MAX"]["answer"],
            "flags": flags(m_s),
        }
        out["rows"][prompt] = {
            "parent_simple": p_s, "parent_max": p_m,
            "head_simple": h_s, "head_max": h_m,
            "parent_flags": flags(p_s),
            "head_flags": flags(h_s),
            "head_max_flags": flags(h_m),
            "simple_changed": p_s != h_s,
            "max_changed": p_m != h_m,
            "cli": out["cli_head"][prompt],
        }
    (HERE / "round107_border_probes.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for prompt in PROMPTS:
        row = out["rows"][prompt]
        print(f"PROMPT: {prompt}")
        print(f"  parent API: {row['parent_simple'][:240]}")
        print(f"  head   API: {row['head_simple'][:240]}")
        print(f"  head  MAX:  {row['head_max'][:200]}")
        print(f"  minimal API: {out['minimal'][prompt]['simple'][:200]}")
        print(f"  CLI head:   {row['cli']['stdout_flat'][-240:]}")
        print(f"  head flags: {json.dumps({k: v for k, v in row['head_flags'].items() if v})} "
              f"cli_flags: {json.dumps({k: v for k, v in row['cli'].items() if k in ('runtime_refusal','generic_refusal','named_in','named_for','named_named','named_any','speed_def','fast_def','latency_def','memory_def','time_def','benchmark_def','speed_py_listing','repo_summary','ambiguity') and v})}")
    out["worktrees_clean_after"] = {
        name: subprocess.run(["git", "-c", "safe.directory=*", "-C", str(tree),
                              "status", "--porcelain"], capture_output=True,
                             text=True).stdout == ""
        for name, tree in (("parent", PARENT_WT), ("head", HEAD_WT))
    }
    print("WORKTREES", out["worktrees_clean_after"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
