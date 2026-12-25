#!/usr/bin/env python3
"""Round 107 defect-table probes, verbatim, in API and real CLI.

Runs the 14 prompts from the Round 106 blocker tables against old 5ebace5,
parent 21bd513b and head 8fbbac3. API runs Simple and MAX; real CLI runs Simple
on all three trees. Read-only against the worktrees.
Writes round107_defect_probes.json.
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
O5_WT = Path("/tmp/naroth-cli-o5-r107-24405f95")
PARENT_WT = Path("/tmp/naroth-cli-old-r107-24405f95")
HEAD_WT = Path("/tmp/naroth-cli-head-r107-24405f95")
O5_HEAD = "5ebace512489819ea5cdf1a6fc6b254e5bce1abc"
PARENT_HEAD = "21bd513bd84176dbe0b35283f46c9bc2f3a82911"
HEAD_HEAD = "8fbbac3ac1d5a25d8124875ed5fcf6f7e058dd93"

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
}

PROMPTS = [
    "Where is speed defined?",
    "What does speed do?",
    "Is there a speed function?",
    "What does speed mean?",
    "Which file defines speed?",
    "Describe speed.",
    "Define speed.",
    "Is there a function named speed?",
    "What does fast do?",
    "Which file defines fast?",
    "Is there a fast function?",
    "Is there a function in tools.py?",
    "Is there any function/method/class in tools.py?",
    "Is there a function for pricing?",
]

EXPECTED_KIND = {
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
        capture_output=True, text=True, timeout=420, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr[-3000:])
    return json.loads(proc.stdout)


def run_cli(tree: Path, prompt: str, home: Path) -> dict:
    with tempfile.TemporaryDirectory(prefix="naroth-r107-def-cli-") as td:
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


def classify(text: str) -> dict:
    low = text.lower()
    return {
        "runtime_refusal": has_runtime_refusal(text),
        "generic_refusal": has_generic_refusal(text),
        "any_refusal": has_runtime_refusal(text) or has_generic_refusal(text),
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
        "named_named": "named 'named'" in low,
    }


def main() -> int:
    api = {
        "o5": run_api(O5_WT),
        "parent": run_api(PARENT_WT),
        "head": run_api(HEAD_WT),
    }
    out = {
        "o5_head": O5_HEAD, "parent_head": PARENT_HEAD, "head": HEAD_HEAD,
        "fixture_files": list(FILES), "prompts": PROMPTS,
        "expected_kind": EXPECTED_KIND, "api": {}, "cli": {},
        "cli_old_o5": {}, "cli_parent": {},
    }
    rows = {}
    with tempfile.TemporaryDirectory(prefix="naroth-r107-def-home-") as hd:
        home = Path(hd)
        for index, prompt in enumerate(PROMPTS):
            cli = {}
            for label, tree in (("head", HEAD_WT), ("parent", PARENT_WT),
                                ("o5", O5_WT)):
                cli[label] = run_cli(tree, prompt, home / label / str(index))
            out["cli"][prompt] = cli["head"]
            out["cli_parent"][prompt] = cli["parent"]
            out["cli_old_o5"][prompt] = cli["o5"]
            for rec in cli.values():
                rec.update(classify(rec["stdout_flat"]))
            api_head_s = api["head"][prompt]["Simple"]
            api_head_m = api["head"][prompt]["MAX"]
            api_parent_s = api["parent"][prompt]["Simple"]
            api_o5_s = api["o5"][prompt]["Simple"]
            head_cls_s = classify(api_head_s["answer"])
            head_cls_m = classify(api_head_m["answer"])
            old_cls = classify(api_o5_s["answer"])
            expected = EXPECTED_KIND[prompt]
            if expected == "fallback":
                api_pass = (not head_cls_s["any_refusal"]
                            and not head_cls_s["named_in"]
                            and not head_cls_s["named_for"]
                            and not head_cls_s["named_named"])
                cli_pass = (not cli["head"]["any_refusal"]
                            and not cli["head"]["named_in"]
                            and not cli["head"]["named_for"]
                            and not cli["head"]["named_named"])
            else:
                api_pass = bool(head_cls_s[expected])
                cli_pass = (cli["head"]["returncode"] == 0
                            and not cli["head"]["traceback"]
                            and cli["head"]["checkout_clean"]
                            and bool(cli["head"][expected]))
            rows[prompt] = {
                "expected_kind": expected,
                "o5_simple": api_o5_s["answer"],
                "parent_simple": api_parent_s["answer"],
                "head_simple": api_head_s["answer"],
                "head_max": api_head_m["answer"],
                "head_simple_class": head_cls_s,
                "head_max_class": head_cls_m,
                "o5_class": old_cls,
                "api_head_max_upper": api_head_m["answer"] == api_head_m["answer"].upper(),
                "api_pass": api_pass,
                "api_same_as_o5": api_head_s["answer"] == api_o5_s["answer"],
                "cli_head": cli["head"],
                "cli_parent": cli["parent"],
                "cli_o5": cli["o5"],
                "cli_pass": cli_pass,
            }
    out["api"] = rows
    out["summary"] = {
        "total": len(PROMPTS),
        "api_pass": sum(1 for row in rows.values() if row["api_pass"]),
        "api_fail": [p for p, row in rows.items() if not row["api_pass"]],
        "cli_pass": sum(1 for row in rows.values() if row["cli_pass"]),
        "cli_fail": [p for p, row in rows.items() if not row["cli_pass"]],
        "api_head_equals_o5": [p for p, row in rows.items() if row["api_same_as_o5"]],
        "api_head_not_equal_o5": [p for p, row in rows.items()
                                  if not row["api_same_as_o5"]],
        "api_refused_head": [p for p, row in rows.items()
                             if row["head_simple_class"]["any_refusal"]],
        "cli_refused_head": [p for p, row in rows.items()
                             if row["cli_head"]["any_refusal"]],
        "named_in_head": [p for p, row in rows.items()
                          if row["head_simple_class"]["named_in"]],
        "named_for_head": [p for p, row in rows.items()
                           if row["head_simple_class"]["named_for"]],
        "api_refused_parent": [p for p, row in rows.items()
                               if classify(row["parent_simple"])["any_refusal"]],
        "api_refused_o5": [p for p, row in rows.items()
                           if row["o5_class"]["any_refusal"]],
    }
    out["worktrees_clean_after"] = {
        name: subprocess.run(["git", "-c", "safe.directory=*", "-C", str(tree),
                              "status", "--porcelain"], capture_output=True,
                             text=True).stdout == ""
        for name, tree in (("o5", O5_WT), ("parent", PARENT_WT), ("head", HEAD_WT))
    }
    (HERE / "round107_defect_probes.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for prompt in PROMPTS:
        row = rows[prompt]
        print(f"PROMPT: {prompt} [{row['expected_kind']}] "
              f"api_pass={row['api_pass']} cli_pass={row['cli_pass']} "
              f"same_as_o5={row['api_same_as_o5']}")
        print(f"  o5:     {row['o5_simple'][:220]}")
        print(f"  parent: {row['parent_simple'][:220]}")
        print(f"  head:   {row['head_simple'][:220]}")
        print(f"  CLI o5:     {row['cli_o5']['stdout_flat'][-180:]}")
        print(f"  CLI parent: {row['cli_parent']['stdout_flat'][-180:]}")
        print(f"  CLI head:   {row['cli_head']['stdout_flat'][-180:]}")
    print("SUMMARY", json.dumps(out["summary"], indent=1))
    print("WORKTREES", out["worktrees_clean_after"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
