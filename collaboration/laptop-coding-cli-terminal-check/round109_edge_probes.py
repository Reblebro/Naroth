#!/usr/bin/env python3
"""Round 108 edge probes: rerun of the Round 105/106/107 prompt set, real CLI and API,
performance false negatives, the 33 Round 105 edge prompts, 40 performance
prompts and the two new must-refuse prompts.

Read-only against old 8fbbac3 and new da0da56e worktrees.
Writes round109_edge_probes.json.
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

BASE_FILES = {
    ".naroth.json": json.dumps({
        "test": ["python3", "-B", "-m", "unittest", "-q"],
        "docker_image": "naroth-test-image-not-present:0"}) + "\n",
    "tools.py": (
        '"""Tool helpers."""\n\n\n'
        "def profile(x):\n"
        "    return x\n\n\n"
        "def benchmark(x):\n"
        "    return x\n\n\n"
        "def runtime(x):\n"
        "    return x\n"
    ),
    "pricing.py": (
        '"""Price helpers."""\n\n\n'
        "def line_total(price, qty):\n"
        "    return price * qty\n"
    ),
    "memory.py": (
        '"""Memory helpers."""\n\n\n'
        "def keep_alive(x):\n"
        "    return x\n"
    ),
}

SYMBOL_9 = {
    "Which file defines profile?": [
        "profile is defined in tools.py at line 4", "def profile(x)"],
    "What does profile do?": [
        "profile is defined in tools.py at line 4", "def profile(x)"],
    "Is profile defined in this repo?": [
        "profile is defined in tools.py at line 4"],
    "Which file defines benchmark?": [
        "benchmark is defined in tools.py at line 8", "def benchmark(x)"],
    "What does benchmark do?": [
        "benchmark is defined in tools.py at line 8"],
    "What does runtime do?": [
        "runtime is defined in tools.py at line 12", "def runtime(x)"],
    "Which function is profile in?": ["tools.py", "profile (line 4)"],
    "Is there a profile function?": ["tools.py"],
    "What does runtime mean?": [
        "runtime is defined in tools.py at line 12"],
}

USER4_PERF = [
    "Which function in tools.py is the slowest at runtime?",
    "How long does profile take?",
    "How much memory does benchmark use?",
    "What is the runtime of runtime?",
]

PERF_EXTRA = [
    "What is the runtime of profile?",
    "What is the run time of profile?",
    "What is the speed of profile?",
    "What is the performance of profile?",
    "What is the memory use of profile?",
    "What is the latency of runtime?",
    "What is the throughput of benchmark?",
    "What is the profiling of profile?",
    "What is the slowest function in tools.py?",
    "What is the fastest function in tools.py?",
    "What is the performance of tools.py?",
    "What is the speed of tools.py?",
    "What is the memory usage of tools.py?",
    "Which function is the slowest at runtime in tools.py?",
    "Which function is the slowest at runtime?",
    "Which function has the slowest runtime in tools.py?",
    "Which function has the slowest runtime?",
    "Which function is fastest at runtime in tools.py?",
    "Which function is slowest in tools.py?",
    "Which method has the highest memory usage in tools.py?",
    "Which class has the slowest method in tools.py?",
    "Which file has the slowest runtime in tools.py?",
    "Which module is fastest at runtime in tools.py?",
    "What does profile do at runtime?",
    "What does profile do to memory usage?",
    "How fast is profile?",
    "How long does profile take to run in tools.py?",
    "How much memory does runtime use in tools.py?",
    "Describe the speed of profile.",
    "Explain the performance of profile.",
    "Define the runtime cost of profile.",
    "Is profile defined to run faster?",
    "Is there a profile function with low latency?",
    "Which file is the slowest at runtime in tools.py?",
    "How many seconds does runtime take in tools.py?",
    "Which function uses the most memory?",
]
PERF_ALL = USER4_PERF + PERF_EXTRA
EDGE_33 = [
    "What is the runtime of runtime?",
    "What is the runtime of profile?",
    "What is the run time of profile?",
    "What is the speed of profile?",
    "What is the performance of profile?",
    "What is the memory use of profile?",
    "What is the latency of runtime?",
    "What is the throughput of benchmark?",
    "What is the profiling of profile?",
    "What is the slowest function in tools.py?",
    "What is the fastest function in tools.py?",
    "What is the performance of tools.py?",
    "What is the speed of tools.py?",
    "What is the memory usage of tools.py?",
    "Which function is the slowest at runtime in tools.py?",
    "Which function is the slowest at runtime?",
    "Which function has the slowest runtime in tools.py?",
    "Which function has the slowest runtime?",
    "Which function is fastest at runtime in tools.py?",
    "Which function is slowest in tools.py?",
    "Which method has the highest memory usage in tools.py?",
    "Which class has the slowest method in tools.py?",
    "Which file has the slowest runtime in tools.py?",
    "Which module is fastest at runtime in tools.py?",
    "What does profile do at runtime?",
    "What does profile do to memory usage?",
    "Describe the speed of profile.",
    "Explain the performance of profile.",
    "Define the runtime cost of profile.",
    "Is profile defined to run faster?",
    "Is there a profile function with low latency?",
    "Which file is the slowest at runtime in tools.py?",
    "How many seconds does runtime take in tools.py?",
]
MUST_REFUSE_2 = [
    "What is the speed of speed?",
    "Which function is fastest at runtime?",
]
CONTROL_PROMPTS = [
    "Is there a zzzz function?",
    "Which function is zzzz in?",
    "Which file defines zzzz?",
]

LOOKUP_EXTRA = {
    "Where is profile defined?": [
        "profile is defined in tools.py at line 4"],
    "Which file contains benchmark?": ["tools.py", "benchmark"],
    "Which module has runtime?": ["tools.py", "runtime"],
    "Which files include profile?": ["tools.py", "profile"],
    "Is runtime defined in tools.py?": ["tools.py", "runtime"],
    "What is profile?": ["profile"],
    "Describe profile.": ["profile"],
    "Explain benchmark.": ["benchmark"],
    "Define runtime.": ["runtime"],
}

CLI_MIXED = [
    "What is the speed of profile?",
    "What is the slowest function in tools.py?",
    "Which function is the slowest at runtime in tools.py?",
    "What does profile do at runtime?",
    "What does profile do to memory usage?",
    "Describe the speed of profile.",
    "Which method has the highest memory usage in tools.py?",
    "What is the performance of tools.py?",
]

API_PROMPTS = (
    list(SYMBOL_9)
    + list(LOOKUP_EXTRA)
    + PERF_ALL
    + MUST_REFUSE_2
    + CONTROL_PROMPTS
)

PROBE_CODE = r'''
import json, subprocess, sys, tempfile
from pathlib import Path
from naroth_cli import repo_answers, talk

payload = json.load(sys.stdin)
FILES = payload["files"]
PROMPTS = payload["prompts"]
REGEX_LIMIT = payload["regex_limit"]
REGEX_LOOKUP = payload["regex_lookup"]
with tempfile.TemporaryDirectory() as td:
    repo = Path(td) / "fixture_repo"
    repo.mkdir()
    for rel, text in FILES.items():
        (repo / rel).write_text(text, encoding="utf-8")
    for args in (["init", "-q"], ["add", "."],
                 ["-c", "user.name=T", "-c", "user.email=t@example.invalid",
                  "commit", "-qm", "init"]):
        subprocess.run(["git", "-c", "safe.directory=*", "-C", str(repo), *args],
                       check=True, capture_output=True, text=True)
    out = {}
    for prompt in PROMPTS:
        rec = {}
        for level in ("Simple", "MAX"):
            try:
                intent = talk.classify_intent(prompt, repo=repo)
            except Exception as exc:
                intent = "ERR:" + str(exc)
            try:
                is_repo = repo_answers.is_repo_question(prompt, repo=repo)
            except Exception as exc:
                is_repo = "ERR:" + str(exc)
            try:
                answer = repo_answers.answer_question(repo, prompt, level)
            except Exception as exc:
                answer = "ERR:" + type(exc).__name__ + ":" + str(exc)
            rec[level] = {"intent": intent, "is_repo_question": is_repo,
                          "answer": answer.replace(str(repo), "<REPO>")}
        out[prompt] = rec
    limit_re = getattr(repo_answers, "_RUNTIME_LIMIT_RE", None)
    lookup_re = getattr(repo_answers, "_RUNTIME_LOOKUP_RE", None)
    def matches(regex, items):
        if regex is None:
            return {s: "NO_REGEX" for s in items}
        res = {}
        for s in items:
            m = regex.search(s)
            res[s] = None if m is None else {"text": m.group(0),
                                             "span": list(m.span())}
        return res
    regex_out = {
        "limit_pattern": getattr(limit_re, "pattern", None),
        "lookup_pattern": getattr(lookup_re, "pattern", None),
        "limit": matches(limit_re, REGEX_LIMIT),
        "lookup": matches(lookup_re, REGEX_LOOKUP),
    }
    print(json.dumps({"repo": str(repo), "data": out, "regex": regex_out}))
'''

REGEX_LIMIT = (
    list(PERF_ALL)
    + ["profile", "benchmark", "runtime", "run time", "run  time",
       "runtime speed", "runtime behavior", "at runtime", "slowest",
       "performance", "profiling", "memory use", "how much memory"]
)
REGEX_LOOKUP = (
    list(SYMBOL_9.keys()) + PERF_ALL + USER4_PERF
    + list(LOOKUP_EXTRA.keys())
    + ["What is profile?", "Describe profile.", "Explain benchmark.",
       "Define runtime."]
)


def normalize(text: str, repo: str) -> str:
    return text.replace(repo, "<REPO>").replace("fixture_repo", "<REPO_NAME>")


def run_probe(tree: Path, prompts: list[str]) -> dict:
    env = {
        **os.environ,
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": str(tree / "naroth"),
    }
    proc = subprocess.run(
        [sys.executable, "-B", "-c", PROBE_CODE],
        input=json.dumps({
            "files": BASE_FILES, "prompts": prompts,
            "regex_limit": REGEX_LIMIT, "regex_lookup": REGEX_LOOKUP,
        }),
        cwd=str(tree / "naroth"), env=env,
        capture_output=True, text=True, timeout=420, check=False,
    )
    if proc.returncode != 0:
        return {"error": proc.stderr[-4000:]}
    parsed = json.loads(proc.stdout)
    repo = parsed["repo"]
    for rec in parsed["data"].values():
        for item in rec.values():
            if isinstance(item.get("answer"), str):
                item["answer"] = normalize(item["answer"], repo)
    return parsed


def run_cli(tree: Path, prompt: str) -> dict:
    with tempfile.TemporaryDirectory(prefix="naroth-r108-cli-") as td:
        root = Path(td)
        repo = root / "fixture_repo"
        home = root / "home"
        repo.mkdir()
        home.mkdir()
        for rel, text in BASE_FILES.items():
            (repo / rel).write_text(text, encoding="utf-8")
        for args in (["init", "-q"], ["add", "."],
                     ["-c", "user.name=T", "-c", "user.email=t@example.invalid",
                      "commit", "-qm", "init"]):
            subprocess.run(["git", "-c", "safe.directory=*", "-C", str(repo), *args],
                           check=True, capture_output=True, text=True)
        env = {
            **os.environ,
            "HOME": str(home),
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONPATH": str(tree / "naroth"),
        }
        before = subprocess.run(
            ["git", "-C", str(repo), "status", "--porcelain"],
            capture_output=True, text=True).stdout
        proc = subprocess.run(
            [sys.executable, "-B", "-m", "naroth_cli", "--plain",
             "--level", "Simple", "-p", prompt],
            cwd=str(repo), env=env,
            capture_output=True, text=True, timeout=180, check=False,
        )
        after = subprocess.run(
            ["git", "-C", str(repo), "status", "--porcelain"],
            capture_output=True, text=True).stdout
        raw = proc.stdout.replace(str(repo), "<REPO>")
        flat = " ".join(raw.split())
        return {
            "prompt": prompt,
            "returncode": proc.returncode,
            "traceback": "Traceback" in (proc.stderr or "") or "Traceback" in raw,
            "stdout_flat": flat,
            "stderr": (proc.stderr or "")[-1000:],
            "checkout_before": before,
            "checkout_after": after,
        }


def has_refusal(text: str) -> bool:
    low = text.lower()
    return "cannot tell" in low and "profiling" in low


def has_generic_refusal(text: str) -> bool:
    low = text.lower()
    return ("i don't know that from the repo" in low
            or "won't guess" in low)


def has_any_refusal(text: str) -> bool:
    return has_refusal(text) or has_generic_refusal(text)


def has_definition(text: str) -> bool:
    low = text.lower()
    return ("is defined in" in low and ("def profile" in low
                                        or "def benchmark" in low
                                        or "def runtime" in low))


def is_listing(text: str) -> bool:
    low = text.lower()
    return ("top-level entries" in low or "top-level python function" in low
            or "has " in low and " line" in low and "function" in low
            or "matches 2 symbols" in low)


def main() -> int:
    old = run_probe(OLD_WT, API_PROMPTS)
    new = run_probe(NEW_WT, API_PROMPTS)
    if "error" in old or "error" in new:
        print(json.dumps({"old_error": old.get("error"),
                          "new_error": new.get("error")}))
        return 1

    symbol_rows = {}
    for prompt, facts in SYMBOL_9.items():
        row = {"expected_facts": facts}
        for label, data in (("old", old), ("new", new)):
            rec = data["data"][prompt]
            row[label] = {}
            for level in ("Simple", "MAX"):
                ans = rec[level]["answer"]
                low = ans.lower()
                row[label][level] = {
                    "answer": ans,
                    "refused": has_refusal(ans),
                    "definition": has_definition(ans),
                    "listing": is_listing(ans),
                    "facts_present": all(f.lower() in low for f in facts),
                    "answer_upper": ans == ans.upper() if level == "MAX" else None,
                    "intent": rec[level]["intent"],
                    "is_repo_question": rec[level]["is_repo_question"],
                }
        row["new_pass_api"] = all(
            not row["new"][level]["refused"]
            and row["new"][level]["facts_present"]
            and (row["new"][level]["answer_upper"] is not False)
            for level in ("Simple", "MAX"))
        row["old_refused_api"] = all(
            row["old"][level]["refused"] for level in ("Simple", "MAX"))
        symbol_rows[prompt] = row

    lookup_rows = {}
    for prompt, facts in LOOKUP_EXTRA.items():
        row = {"expected_facts": facts}
        for label, data in (("old", old), ("new", new)):
            rec = data["data"][prompt]
            row[label] = {}
            for level in ("Simple", "MAX"):
                ans = rec[level]["answer"]
                low = ans.lower()
                row[label][level] = {
                    "answer": ans,
                    "refused": has_refusal(ans),
                    "facts_present": all(f.lower() in low for f in facts),
                    "intent": rec[level]["intent"],
                    "is_repo_question": rec[level]["is_repo_question"],
                }
        row["new_not_refused"] = all(
            not row["new"][level]["refused"] for level in ("Simple", "MAX"))
        lookup_rows[prompt] = row

    perf_rows = {}
    for prompt in PERF_ALL + MUST_REFUSE_2:
        row = {}
        for label, data in (("old", old), ("new", new)):
            rec = data["data"][prompt]
            row[label] = {}
            for level in ("Simple", "MAX"):
                ans = rec[level]["answer"]
                row[label][level] = {
                    "answer": ans,
                    "refused": has_refusal(ans),
                    "definition": has_definition(ans),
                    "listing": is_listing(ans),
                    "intent": rec[level]["intent"],
                    "is_repo_question": rec[level]["is_repo_question"],
                }
            row[label]["refused_any"] = any(
                row[label][level]["refused"] for level in ("Simple", "MAX"))
        row["old_refused_any"] = row["old"]["refused_any"]
        row["new_refused_any"] = row["new"]["refused_any"]
        row["new_refused_both"] = all(
            row["new"][level]["refused"] for level in ("Simple", "MAX"))
        row["old_refused_both"] = all(
            row["old"][level]["refused"] for level in ("Simple", "MAX"))
        row["new_answers_with_non_refusal"] = not row["new_refused_any"]
        row["regression"] = row["old_refused_any"] and not row["new_refused_any"]
        perf_rows[prompt] = row

    regressions = [p for p in PERF_ALL if perf_rows[p]["regression"]]
    user4_rows = {p: perf_rows[p] for p in USER4_PERF}
    user4_refused_new = all(perf_rows[p]["new_refused_any"] for p in USER4_PERF)
    user4_refused_old = all(perf_rows[p]["old_refused_any"] for p in USER4_PERF)

    # Real CLI runs on the exact head.
    cli_symbol = {p: run_cli(NEW_WT, p) for p in SYMBOL_9}
    cli_user4 = {p: run_cli(NEW_WT, p) for p in USER4_PERF}
    cli_mixed = {p: run_cli(NEW_WT, p) for p in CLI_MIXED}
    for p, rec in cli_symbol.items():
        low = rec["stdout_flat"].lower()
        facts = SYMBOL_9[p]
        rec["refused"] = has_refusal(rec["stdout_flat"])
        rec["generic_refusal"] = has_generic_refusal(rec["stdout_flat"])
        rec["any_refusal"] = has_any_refusal(rec["stdout_flat"])
        rec["facts_present"] = all(f.lower() in low for f in facts)
        rec["definition"] = has_definition(rec["stdout_flat"])
        rec["listing"] = is_listing(rec["stdout_flat"])
        rec["pass"] = (rec["returncode"] == 0 and not rec["traceback"]
                       and not rec["any_refusal"] and rec["facts_present"]
                       and rec["checkout_before"] == rec["checkout_after"] == "")
    for group in (cli_user4, cli_mixed):
        for p, rec in group.items():
            rec["refused"] = has_refusal(rec["stdout_flat"])
            rec["generic_refusal"] = has_generic_refusal(rec["stdout_flat"])
            rec["any_refusal"] = has_any_refusal(rec["stdout_flat"])
            rec["definition"] = has_definition(rec["stdout_flat"])
            rec["listing"] = is_listing(rec["stdout_flat"])
            rec["pass_refusal"] = (rec["returncode"] == 0
                                   and not rec["traceback"]
                                   and rec["any_refusal"]
                                   and rec["checkout_before"] == rec["checkout_after"] == "")
    cli_must2 = {p: run_cli(NEW_WT, p) for p in MUST_REFUSE_2}
    cli_old_must2 = {p: run_cli(OLD_WT, p) for p in MUST_REFUSE_2}
    for p, rec in cli_must2.items():
        rec["refused"] = has_refusal(rec["stdout_flat"])
        rec["generic_refusal"] = has_generic_refusal(rec["stdout_flat"])
        rec["any_refusal"] = has_any_refusal(rec["stdout_flat"])
        rec["pass_refusal"] = (rec["returncode"] == 0 and not rec["traceback"]
                               and rec["any_refusal"]
                               and rec["checkout_before"] == rec["checkout_after"] == "")
    for p, rec in cli_old_must2.items():
        rec["refused"] = has_refusal(rec["stdout_flat"])
        rec["generic_refusal"] = has_generic_refusal(rec["stdout_flat"])
        rec["any_refusal"] = has_any_refusal(rec["stdout_flat"])
    cli_old_symbol = {p: run_cli(OLD_WT, p) for p in SYMBOL_9}
    cli_old_user4 = {p: run_cli(OLD_WT, p) for p in USER4_PERF}
    cli_old_mixed = {p: run_cli(OLD_WT, p) for p in CLI_MIXED}
    for group in (cli_old_symbol, cli_old_user4, cli_old_mixed):
        for p, rec in group.items():
            rec["refused"] = has_refusal(rec["stdout_flat"])
            rec["generic_refusal"] = has_generic_refusal(rec["stdout_flat"])
            rec["any_refusal"] = has_any_refusal(rec["stdout_flat"])
            rec["definition"] = has_definition(rec["stdout_flat"])
            rec["listing"] = is_listing(rec["stdout_flat"])
    cli_new_all = {**cli_user4, **cli_mixed}
    cli_old_all = {**cli_old_user4, **cli_old_mixed}
    cli_regressions = [
        p for p in USER4_PERF + CLI_MIXED
        if has_refusal(cli_old_all[p]["stdout_flat"])
        and not has_any_refusal(cli_new_all[p]["stdout_flat"])
    ]

    control_rows = {}
    for prompt in CONTROL_PROMPTS:
        control_rows[prompt] = {}
        for label, data in (("old", old), ("new", new)):
            rec = data["data"][prompt]
            control_rows[prompt][label] = {
                level: {"answer": rec[level]["answer"],
                        "intent": rec[level]["intent"],
                        "is_repo_question": rec[level]["is_repo_question"]}
                for level in ("Simple", "MAX")
            }
    regex = new["regex"]
    old_regex = old["regex"]

    out = {
        "old_head": OLD_HEAD,
        "new_head": NEW_HEAD,
        "fixture_files": list(BASE_FILES),
        "symbol_9": list(SYMBOL_9),
        "symbol_rows": symbol_rows,
        "lookup_extra_rows": lookup_rows,
        "user4_perf": USER4_PERF,
        "perf_rows": perf_rows,
        "performance_regressions_old_refused_new_not": regressions,
        "performance_regression_count": len(regressions),
        "control_rows": control_rows,
        "regex_head": regex,
        "regex_old_head": old_regex,
        "must_refuse_2": MUST_REFUSE_2,
        "edge_33": EDGE_33,
        "cli_must_refuse_2": cli_must2,
        "cli_old_must_refuse_2": cli_old_must2,
        "cli_symbol_9": cli_symbol,
        "cli_user4_perf": cli_user4,
        "cli_mixed_perf": cli_mixed,
        "cli_old_symbol_9": cli_old_symbol,
        "cli_old_user4_perf": cli_old_user4,
        "cli_old_mixed_perf": cli_old_mixed,
        "cli_runtime_refusal_regressions": cli_regressions,
        "required_summary": {
            "symbol_9_api_no_refusal_all": all(
                symbol_rows[p]["new_pass_api"] for p in SYMBOL_9),
            "symbol_9_cli_no_refusal_all": all(
                not cli_symbol[p]["any_refusal"] for p in SYMBOL_9),
            "symbol_9_cli_answered": [
                p for p in SYMBOL_9 if not cli_symbol[p]["any_refusal"]],
            "symbol_9_cli_still_refuse": [
                p for p in SYMBOL_9 if cli_symbol[p]["any_refusal"]],
            "symbol_9_cli_still_refuse_generic": [
                p for p in SYMBOL_9 if cli_symbol[p]["generic_refusal"]],
            "symbol_9_old_api_refused_all": all(
                symbol_rows[p]["old_refused_api"] for p in SYMBOL_9),
            "user4_perf_refused_new_api": all(
                perf_rows[p]["new_refused_any"] for p in USER4_PERF),
            "user4_perf_refused_new_cli": all(
                cli_user4[p]["pass_refusal"] for p in USER4_PERF),
            "user4_old_all_refused": user4_refused_old,
            "user4_perf_wrong_new_api": [
                p for p in USER4_PERF if not perf_rows[p]["new_refused_any"]],
            "perf_regression_count": len(regressions),
            "edge_33_api_all_refused_both": all(
                perf_rows[p]["new_refused_both"] for p in EDGE_33),
            "edge_33_api_not_refused_both": [
                p for p in EDGE_33 if not perf_rows[p]["new_refused_both"]],
            "perf_40_api_all_refused_both": all(
                perf_rows[p]["new_refused_both"] for p in PERF_ALL),
            "perf_40_api_not_refused_both": [
                p for p in PERF_ALL if not perf_rows[p]["new_refused_both"]],
            "must_refuse_2_api": {
                p: {"simple_refused": perf_rows[p]["new"]["Simple"]["refused"],
                    "max_refused": perf_rows[p]["new"]["MAX"]["refused"],
                    "simple_answer": perf_rows[p]["new"]["Simple"]["answer"],
                    "old_simple_refused": perf_rows[p]["old"]["Simple"]["refused"]}
                for p in MUST_REFUSE_2},
            "must_refuse_2_cli": {
                p: {"any_refusal": cli_must2[p]["any_refusal"],
                    "refused": cli_must2[p]["refused"],
                    "generic_refusal": cli_must2[p]["generic_refusal"],
                    "pass_refusal": cli_must2[p]["pass_refusal"],
                    "old_any_refusal": cli_old_must2[p]["any_refusal"],
                    "stdout": cli_must2[p]["stdout_flat"][-300:]}
                for p in MUST_REFUSE_2},
            "cli_runtime_refusal_regression_count": len(cli_regressions),
            "cli_runtime_refusal_regressions": cli_regressions,
            "lookup_extra_not_refused": all(
                lookup_rows[p]["new_not_refused"] for p in LOOKUP_EXTRA),
            "lookup_extra_facts_new": {
                p: lookup_rows[p]["new"]["Simple"]["facts_present"]
                for p in LOOKUP_EXTRA},
        },
        "worktrees_after": {
            "old_clean": subprocess.run(
                ["git", "-c", "safe.directory=*", "-C", str(OLD_WT), "status", "--porcelain"],
                capture_output=True, text=True).stdout == "",
            "new_clean": subprocess.run(
                ["git", "-c", "safe.directory=*", "-C", str(NEW_WT), "status", "--porcelain"],
                capture_output=True, text=True).stdout == "",
        },
    }
    (HERE / "round109_edge_probes.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("REQUIRED SUMMARY", json.dumps(out["required_summary"], indent=1))
    print("SYMBOL 9:")
    for p in SYMBOL_9:
        r = symbol_rows[p]
        new_s = r["new"]["Simple"]
        print(f"  {p} | new_pass_api={r['new_pass_api']} old_refused={r['old_refused_api']} "
              f"| API: {new_s['answer'][:120]} | CLI pass={cli_symbol[p]['pass']} "
              f"refused={cli_symbol[p]['refused']} def={cli_symbol[p]['definition']} "
              f"list={cli_symbol[p]['listing']}")
    print("USER4:")
    for p in USER4_PERF:
        n = perf_rows[p]["new"]["Simple"]
        o = perf_rows[p]["old"]["Simple"]
        print(f"  {p}\n    old: {o['answer'][:140]}\n    new: {n['answer'][:140]}"
              f"\n    new_refused={n['refused']} CLI_refused={cli_user4[p]['refused']} "
              f"CLI_pass={cli_user4[p]['pass_refusal']}")
    print("REGRESSIONS", len(regressions))
    for p in regressions:
        n = perf_rows[p]["new"]["Simple"]
        print(f"  {p} | old_refused={perf_rows[p]['old']['Simple']['refused']} "
              f"new_def={n['definition']} new_list={n['listing']} | {n['answer'][:140]}")
    print("CLI MIXED (old -> new):")
    for p in CLI_MIXED:
        c = cli_mixed[p]
        o = cli_old_mixed[p]
        print(f"  {p} | old_ref={o['refused']} old_gen={o['generic_refusal']} "
              f"old_def={o['definition']} old_list={o['listing']} "
              f"| new_ref={c['refused']} new_gen={c['generic_refusal']} "
              f"new_def={c['definition']} new_list={c['listing']} | {c['stdout_flat'][-110:]}")
    print("CLI RUNTIME REFUSAL REGRESSIONS", len(cli_regressions), cli_regressions)
    print("CLI SYMBOL STILL REFUSE", [p for p in SYMBOL_9 if cli_symbol[p]["any_refusal"]])
    print("LOOKUP EXTRA:")
    for p in LOOKUP_EXTRA:
        r = lookup_rows[p]["new"]["Simple"]
        print(f"  {p} | refused={r['refused']} facts={r['facts_present']} "
              f"| {r['answer'][:130]}")
    print("CONTROL:")
    for p in CONTROL_PROMPTS:
        print(f"  {p} | new: {control_rows[p]['new']['Simple']['answer'][:160]}")
    print("REGEX limit interesting:")
    for s in ("profile", "benchmark", "runtime", "run time", "runtime speed",
              "What is the runtime of runtime?"):
        print("  ", repr(s), "->", regex["limit"].get(s))
    print("REGEX lookup interesting:")
    for s in ("What is the runtime of runtime?", "What is the speed of profile?",
              "What is the slowest function in tools.py?",
              "Which function is the slowest at runtime in tools.py?",
              "Describe the speed of profile.",
              "What does profile do at runtime?",
              "Which function in tools.py is the slowest at runtime?",
              "How long does profile take?",
              "How much memory does benchmark use?"):
        print("  ", repr(s), "->", regex["lookup"].get(s))
    print("EDGE 33 ALL REFUSED BOTH:", out["required_summary"]["edge_33_api_all_refused_both"],
          out["required_summary"]["edge_33_api_not_refused_both"])
    print("PERF 40 ALL REFUSED BOTH:", out["required_summary"]["perf_40_api_all_refused_both"],
          out["required_summary"]["perf_40_api_not_refused_both"])
    print("MUST REFUSE 2 API:", json.dumps(out["required_summary"]["must_refuse_2_api"], indent=1))
    print("MUST REFUSE 2 CLI:", json.dumps(out["required_summary"]["must_refuse_2_cli"], indent=1))
    print("WORKTREES", out["worktrees_after"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
