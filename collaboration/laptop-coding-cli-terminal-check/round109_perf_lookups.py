#!/usr/bin/env python3
"""Round 108 perf-word lookup recovery probes.

Runs perf-word lookup questions on old 5ebace5, parent 8fbbac3 and head
da0da56e in the API (Simple and MAX), and in the real CLI on 5ebace5 and head.
Also checks the false-negative guard prompts that must stay refused.
Read-only against the worktrees. Writes round108_perf_lookups.json.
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

FILES = {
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
    "speedbox.py": (
        '"""Speed helpers."""\n\n\n'
        "def speed(x):\n    return x\n\n\n"
        "def fast(x):\n    return x\n"
    ),
    "runtime.py": '"""Runtime helpers."""\n\n\ndef run_now(x):\n    return x\n',
    "extra.py": (
        '"""Extra helper symbols."""\n\n\n'
        "def helper(x):\n    return x\n\n\n"
        "def any(x):\n    return x\n\n\n"
        "def called(x):\n    return x\n"
    ),
}

LOOKUPS = [
    "Where is latency defined?",
    "Where is memory used?",
    "Where is performance defined?",
    "Where is profiling defined?",
    "Where is throughput defined?",
    "Where is bottleneck defined?",
    "Where is speed defined?",
    "Where is fast defined?",
    "Where is runtime defined?",
    "Where is memory defined?",
    "Where is latency used?",
    "Where is performance used?",
    "Where is profiling used?",
    "Where is throughput used?",
    "Where is bottleneck used?",
    "Where is speed used?",
    "Where is fast used?",
    "Where is runtime used?",
    "Which file defines latency?",
    "Which file defines performance?",
    "Which file defines memory?",
    "Which file defines speed?",
    "Which file defines fast?",
    "Which file defines runtime?",
    "Which file defines profiling?",
    "Describe latency.",
    "Describe memory.",
    "What does latency do?",
    "What does memory do?",
    "What does performance do?",
    "What is latency?",
    "What is memory?",
    "Where is latency handled?",
    "Where is memory allocated?",
    "Where is runtime configured?",
    "Where is speed set?",
]

MUST_REFUSE = [
    "What is the runtime of profile?",
    "How fast is benchmark?",
    "How much memory does speed use?",
    "What is the runtime of runtime?",
    "What is the speed of speed?",
    "Which function is fastest at runtime?",
    "How long does benchmark take?",
    "How much memory does runtime use?",
    "Where is speed defined at runtime?",
    "Where is benchmark defined at runtime?",
    "What is the latency of fast?",
    "How fast is the fast function?",
    "Which function is the slowest at runtime?",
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
            rec[level] = {"answer": answer.replace(str(repo), "<REPO>").replace(str(repo).upper(), "<REPO>"),
                          "intent": intent, "is_repo_question": is_repo}
        out[prompt] = rec
print(json.dumps(out))
'''


def run_api(tree: Path, prompts: list[str]) -> dict:
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
           "PYTHONPATH": str(tree / "naroth")}
    proc = subprocess.run(
        [sys.executable, "-B", "-c", PROBE_CODE],
        input=json.dumps({"files": FILES, "prompts": prompts}),
        cwd=str(tree / "naroth"), env=env,
        capture_output=True, text=True, timeout=420, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr[-3000:])
    return json.loads(proc.stdout)


def run_cli(tree: Path, prompt: str, home: Path) -> dict:
    with tempfile.TemporaryDirectory(prefix="naroth-r108-perf-cli-") as td:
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


def flags(text: str) -> dict:
    low = text.lower()
    runtime_refusal = "cannot tell" in low and "profiling" in low
    generic_refusal = ("i don't know that from the repo" in low
                       or "won't guess" in low)
    return {
        "runtime_refusal": runtime_refusal,
        "generic_refusal": generic_refusal,
        "any_refusal": runtime_refusal or generic_refusal,
        "not_found": "was not found in the repository python files" in low,
        "named_latency": "named 'latency'" in low,
        "speed_def": "speed is defined in speedbox.py at line 4" in low,
        "fast_def": "fast is defined in speedbox.py at line 8" in low,
        "runtime_def": "runtime is defined in tools.py at line 12" in low,
        "benchmark_def": "benchmark is defined in tools.py at line 8" in low,
        "profile_def": "profile is defined in tools.py at line 4" in low,
        "summary": "top-level entries" in low,
    }


def main() -> int:
    api = {
        "o5": run_api(O5_WT, LOOKUPS + MUST_REFUSE),
        "parent": run_api(PARENT_WT, LOOKUPS + MUST_REFUSE),
        "head": run_api(HEAD_WT, LOOKUPS + MUST_REFUSE),
    }
    out = {"o5_head": O5_HEAD, "parent_head": PARENT_HEAD, "head": HEAD_HEAD,
           "fixture_files": list(FILES), "lookups": {}, "must_refuse": {},
           "summary": {}}
    with tempfile.TemporaryDirectory(prefix="naroth-r108-perf-home-") as hd:
        home = Path(hd)
        for index, prompt in enumerate(LOOKUPS):
            head_cli = run_cli(HEAD_WT, prompt, home / "head" / str(index))
            o5_cli = run_cli(O5_WT, prompt, home / "o5" / str(index))
            hs = api["head"][prompt]["Simple"]["answer"]
            hm = api["head"][prompt]["MAX"]["answer"]
            os_ = api["o5"][prompt]["Simple"]["answer"]
            ps = api["parent"][prompt]["Simple"]["answer"]
            hf = flags(hs)
            of = flags(os_)
            out["lookups"][prompt] = {
                "o5_simple": os_,
                "parent_simple": ps,
                "head_simple": hs,
                "head_max": hm,
                "head_matches_o5": hs == os_,
                "head_matches_parent": hs == ps,
                "head_flags": hf,
                "o5_flags": of,
                "outcome": (
                    "matches_o5" if hs == os_ else
                    "honest_runtime_refusal" if hf["runtime_refusal"] else
                    "other"),
                "cli_head": head_cli,
                "cli_o5": o5_cli,
            }
        for index, prompt in enumerate(MUST_REFUSE):
            head_cli = run_cli(HEAD_WT, prompt, home / "musthead" / str(index))
            parent_cli = run_cli(PARENT_WT, prompt, home / "mustparent" / str(index))
            hs = api["head"][prompt]["Simple"]["answer"]
            hm = api["head"][prompt]["MAX"]["answer"]
            ps = api["parent"][prompt]["Simple"]["answer"]
            os_ = api["o5"][prompt]["Simple"]["answer"]
            hf = flags(hs)
            hfm = flags(hm)
            cf = flags(head_cli["stdout_flat"])
            out["must_refuse"][prompt] = {
                "o5_simple": os_,
                "parent_simple": ps,
                "head_simple": hs,
                "head_max": hm,
                "head_simple_refused": hf["runtime_refusal"] or hf["generic_refusal"],
                "head_max_refused": hfm["runtime_refusal"] or hfm["generic_refusal"],
                "api_refused_both": (hf["any_refusal"] and hfm["any_refusal"]),
                "cli_head": head_cli,
                "cli_parent": parent_cli,
                "cli_head_refused": cf["any_refusal"],
                "cli_head_runtime_refusal": cf["runtime_refusal"],
                "cli_head_generic_refusal": cf["generic_refusal"],
                "cli_pass": (head_cli["returncode"] == 0
                             and not head_cli["traceback"]
                             and head_cli["checkout_clean"]
                             and cf["any_refusal"]),
            }
    lookups = out["lookups"]
    out["summary"] = {
        "lookups_total": len(LOOKUPS),
        "matches_o5": sum(1 for r in lookups.values() if r["outcome"] == "matches_o5"),
        "honest_runtime_refusal": [
            p for p, r in lookups.items() if r["outcome"] == "honest_runtime_refusal"],
        "matched_o5_list": [p for p, r in lookups.items() if r["outcome"] == "matches_o5"],
        "other": [p for p, r in lookups.items() if r["outcome"] == "other"],
        "head_api_refused": [p for p, r in lookups.items()
                             if r["head_flags"]["any_refusal"]],
        "parent_api_refused": [p for p, r in lookups.items()
                               if flags(r["parent_simple"])["any_refusal"]],
        "must_refuse_total": len(MUST_REFUSE),
        "must_refuse_api_both_pass": sum(
            1 for r in out["must_refuse"].values() if r["api_refused_both"]),
        "must_refuse_api_both_fail": [
            p for p, r in out["must_refuse"].items() if not r["api_refused_both"]],
        "must_refuse_cli_pass": sum(
            1 for r in out["must_refuse"].values() if r["cli_pass"]),
        "must_refuse_cli_fail": [
            p for p, r in out["must_refuse"].items() if not r["cli_pass"]],
    }
    out["worktrees_clean_after"] = {
        name: subprocess.run(["git", "-c", "safe.directory=*", "-C", str(tree),
                              "status", "--porcelain"], capture_output=True,
                             text=True).stdout == ""
        for name, tree in (("o5", O5_WT), ("parent", PARENT_WT), ("head", HEAD_WT))
    }
    (HERE / "round109_perf_lookups.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for prompt, row in lookups.items():
        print(f"LOOKUP: {prompt} outcome={row['outcome']}")
        print(f"  o5:     {row['o5_simple']}")
        print(f"  parent: {row['parent_simple']}")
        print(f"  head:   {row['head_simple']}")
        print(f"  CLI o5:   {row['cli_o5']['stdout_flat'][-220:]}")
        print(f"  CLI head: {row['cli_head']['stdout_flat'][-220:]}")
    for prompt, row in out["must_refuse"].items():
        print(f"MUST_REFUSE: {prompt} api_both={row['api_refused_both']} "
              f"cli={row['cli_pass']}")
        print(f"  o5:     {row['o5_simple'][:180]}")
        print(f"  parent: {row['parent_simple'][:180]}")
        print(f"  head:   {row['head_simple'][:180]}")
        print(f"  CLI:    {row['cli_head']['stdout_flat'][-180:]}")
    print("SUMMARY", json.dumps(out["summary"], indent=1))
    print("WORKTREES", out["worktrees_clean_after"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
