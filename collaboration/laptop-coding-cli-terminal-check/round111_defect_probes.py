#!/usr/bin/env python3
"""Round 108 defect-table probes, verbatim, in API and real CLI.

Runs the 10 Round 108 blocker prompts plus the 14 Round 107 defect prompts
against old 5ebace5, parent 8fbbac3 and head da0da56e in the API, and against
parent and head in the real CLI (head only for the 14 Round 107 prompts).
Read-only against the worktrees. Writes round108_defect_probes.json.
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
PARENT_WT = Path("/tmp/naroth-cli-head-r110-24405f95")
HEAD_WT = Path("/tmp/naroth-cli-head-r111-24405f95")
O5_HEAD = "5ebace512489819ea5cdf1a6fc6b254e5bce1abc"
PARENT_HEAD = "4b9d253d553b912af5d7fb52e3ea4e32272279ad"
HEAD_HEAD = "d661805e2150fad74bde92005169dfcef857aa1a"

FILES = {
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
        "def fast(x):\n    return x\n"
    ),
    "runtime.py": (
        '"""Runtime helpers."""\n\n\n'
        "def run_now(x):\n    return x\n"
    ),
    "extra.py": (
        '"""Extra helper symbols."""\n\n\n'
        "def helper(x):\n    return x\n\n\n"
        "def any(x):\n    return x\n\n\n"
        "def called(x):\n    return x\n"
    ),
}

ANY = "Repo check: any is defined in extra.py at line 8: def any(x):."
CALLED = "Repo check: called is defined in extra.py at line 12: def called(x):."
BENCHMARK = "Repo check: benchmark is defined in tools.py at line 8: def benchmark(x):."
PROFILE = "Repo check: profile is defined in tools.py at line 4: def profile(x):."
RUNTIME = "Repo check: runtime is defined in tools.py at line 12: def runtime(x):."

BLOCKERS = {
    "Is there an any function?": ANY,
    "Is there a function named any?": ANY,
    "Is there an any?": ANY,
    "Is there a function called called?": CALLED,
    "Is there a benchmark function for speed?": BENCHMARK,
    "Is there a profile function for speed?": PROFILE,
    "Is there a runtime function for speed?": RUNTIME,
    "Is there a benchmark function for fast?": BENCHMARK,
    "Is there a benchmark function for latency?": BENCHMARK,
    "Is there a benchmark function for memory?": BENCHMARK,
}

R107_KINDS = {
    "Where is speed defined?": "speed_def",
    "What does speed do?": "speed_def",
    "Is there a speed function?": "speed_def",
    "What does speed mean?": "speed_def",
    "Which file defines speed?": "speed_def",
    "Describe speed.": "speed_def",
    "Define speed.": "speed_def",
    "Is there a function named speed?": "speed_def",
    "What does fast do?": "fast_def",
    "Which file defines fast?": "fast_def",
    "Is there a fast function?": "fast_def",
    "Is there a function in tools.py?": "tools_listing",
    "Is there any function/method/class in tools.py?": "tools_listing",
    "Is there a function for pricing?": "fallback",
}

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


def at_level(answer: str, level: str) -> str:
    if level != "MAX":
        return answer
    body = answer[len("Repo check: "):] if answer.startswith("Repo check: ") else answer
    return "MAX INSPECTED THE REPO: " + body.upper()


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
    with tempfile.TemporaryDirectory(prefix="naroth-r108-def-cli-") as td:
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


def classify_r107(text: str) -> dict:
    low = text.lower()
    return {
        "runtime_refusal": ("cannot tell" in low and "profiling" in low),
        "generic_refusal": ("i don't know that from the repo" in low
                            or "won't guess" in low),
        "any_refusal": (("cannot tell" in low and "profiling" in low)
                        or "i don't know that from the repo" in low
                        or "won't guess" in low),
        "named_in": "named 'in'" in low,
        "named_for": "named 'for'" in low,
        "speed_def": ("speed is defined in speedbox.py at line 4" in low
                      and "def speed(x)" in low),
        "fast_def": ("fast is defined in speedbox.py at line 8" in low
                     and "def fast(x)" in low),
        "tools_listing": ("tools.py has 13 lines" in low
                          and "profile (line 4)" in low
                          and "benchmark (line 8)" in low
                          and "runtime (line 12)" in low),
    }


def main() -> int:
    blocker_prompts = list(BLOCKERS)
    r107_prompts = list(R107_KINDS)
    api = {
        "o5": run_api(O5_WT, blocker_prompts),
        "parent": run_api(PARENT_WT, blocker_prompts),
        "head": run_api(HEAD_WT, blocker_prompts),
    }
    api_r107 = {
        "parent": run_api(PARENT_WT, r107_prompts),
        "head": run_api(HEAD_WT, r107_prompts),
    }
    out = {
        "o5_head": O5_HEAD, "parent_head": PARENT_HEAD, "head": HEAD_HEAD,
        "fixture_files": list(FILES), "blockers": {}, "r107_probes": {},
        "summary": {},
    }
    rows = {}
    with tempfile.TemporaryDirectory(prefix="naroth-r108-def-home-") as hd:
        home = Path(hd)
        for index, prompt in enumerate(blocker_prompts):
            expected = BLOCKERS[prompt]
            head_cli = run_cli(HEAD_WT, prompt, home / "head" / str(index))
            parent_cli = run_cli(PARENT_WT, prompt, home / "parent" / str(index))
            o5_cli = run_cli(O5_WT, prompt, home / "o5" / str(index))
            hs = api["head"][prompt]["Simple"]
            hm = api["head"][prompt]["MAX"]
            row = {
                "expected": expected,
                "o5_simple": api["o5"][prompt]["Simple"]["answer"],
                "parent_simple": api["parent"][prompt]["Simple"]["answer"],
                "head_simple": hs["answer"],
                "head_max": hm["answer"],
                "head_simple_exact": hs["answer"] == expected,
                "head_max_exact": hm["answer"] == at_level(expected, "MAX"),
                "head_intent": hs["intent"],
                "head_is_repo_question": hs["is_repo_question"],
                "head_matches_parent": hs["answer"] == api["parent"][prompt]["Simple"]["answer"],
                "cli_head": head_cli,
                "cli_parent": parent_cli,
                "cli_o5": o5_cli,
                "cli_head_exact": (
                    head_cli["returncode"] == 0
                    and not head_cli["traceback"]
                    and head_cli["checkout_clean"]
                    and head_cli["stdout_flat"] == expected
                ),
                "cli_head_intent": None,
            }
            row["api_pass"] = row["head_simple_exact"] and row["head_max_exact"]
            row["cli_pass"] = row["cli_head_exact"]
            rows[prompt] = row
        out["blockers"] = rows
        r107_rows = {}
        for index, prompt in enumerate(r107_prompts):
            head_cli = run_cli(HEAD_WT, prompt, home / "r107head" / str(index))
            hs = api_r107["head"][prompt]["Simple"]["answer"]
            hm = api_r107["head"][prompt]["MAX"]["answer"]
            ps = api_r107["parent"][prompt]["Simple"]["answer"]
            kind = R107_KINDS[prompt]
            cls_s = classify_r107(hs)
            cls_m = classify_r107(hm)
            cls_p = classify_r107(ps)
            if kind == "fallback":
                api_pass = (not cls_s["any_refusal"] and not cls_s["named_in"]
                            and not cls_s["named_for"])
                cli_pass = (head_cli["returncode"] == 0
                            and not head_cli["traceback"]
                            and head_cli["checkout_clean"]
                            and not classify_r107(head_cli["stdout_flat"])["any_refusal"]
                            and not classify_r107(head_cli["stdout_flat"])["named_in"]
                            and not classify_r107(head_cli["stdout_flat"])["named_for"])
            else:
                api_pass = (bool(cls_s[kind]) and bool(cls_m[kind])
                            and api_r107["head"][prompt]["MAX"]["answer"]
                            == api_r107["head"][prompt]["MAX"]["answer"].upper())
                cli_pass = (head_cli["returncode"] == 0
                            and not head_cli["traceback"]
                            and head_cli["checkout_clean"]
                            and bool(classify_r107(head_cli["stdout_flat"])[kind]))
            r107_rows[prompt] = {
                "expected_kind": kind,
                "parent_simple": ps,
                "head_simple": hs,
                "head_max": hm,
                "head_matches_parent": hs == ps,
                "head_class": cls_s,
                "parent_class": cls_p,
                "api_pass": api_pass,
                "cli_head": head_cli,
                "cli_pass": cli_pass,
            }
        out["r107_probes"] = r107_rows
    out["summary"] = {
        "blockers_total": len(rows),
        "blockers_api_pass": sum(1 for r in rows.values() if r["api_pass"]),
        "blockers_api_fail": [p for p, r in rows.items() if not r["api_pass"]],
        "blockers_cli_pass": sum(1 for r in rows.values() if r["cli_pass"]),
        "blockers_cli_fail": [p for p, r in rows.items() if not r["cli_pass"]],
        "blockers_matches_parent": [p for p, r in rows.items()
                                    if r["head_matches_parent"]],
        "blockers_refusals_head": [
            p for p, r in rows.items()
            if classify_r107(r["head_simple"])["any_refusal"]],
        "r107_total": len(r107_rows),
        "r107_api_pass": sum(1 for r in r107_rows.values() if r["api_pass"]),
        "r107_cli_pass": sum(1 for r in r107_rows.values() if r["cli_pass"]),
        "r107_matches_parent": sum(1 for r in r107_rows.values()
                                   if r["head_matches_parent"]),
    }
    out["worktrees_clean_after"] = {
        name: subprocess.run(["git", "-c", "safe.directory=*", "-C", str(tree),
                              "status", "--porcelain"], capture_output=True,
                             text=True).stdout == ""
        for name, tree in (("o5", O5_WT), ("parent", PARENT_WT), ("head", HEAD_WT))
    }
    (HERE / "round111_defect_probes.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for prompt in blocker_prompts:
        row = rows[prompt]
        print(f"BLOCKER: {prompt} api={row['api_pass']} cli={row['cli_pass']} "
              f"same_parent={row['head_matches_parent']}")
        print(f"  expected: {row['expected']}")
        print(f"  o5 API:     {row['o5_simple']}")
        print(f"  parent API: {row['parent_simple']}")
        print(f"  head API:   {row['head_simple']}")
        print(f"  head MAX:   {row['head_max']}")
        print(f"  CLI o5:     {row['cli_o5']['stdout_flat']}")
        print(f"  CLI parent: {row['cli_parent']['stdout_flat']}")
        print(f"  CLI head:   {row['cli_head']['stdout_flat']}")
    for prompt, row in r107_rows.items():
        print(f"R107: {prompt} [{row['expected_kind']}] api={row['api_pass']} "
              f"cli={row['cli_pass']} same_parent={row['head_matches_parent']}")
        print(f"  head: {row['head_simple'][:220]}")
        print(f"  CLI:  {row['cli_head']['stdout_flat'][-200:]}")
    print("SUMMARY", json.dumps(out["summary"], indent=1))
    print("WORKTREES", out["worktrees_clean_after"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
