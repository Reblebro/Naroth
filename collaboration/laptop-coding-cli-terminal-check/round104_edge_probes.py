#!/usr/bin/env python3
"""Round 104 edge probes: same 21 Round 103 prompts, runtime cases, dead-code
change requests in the real CLI, missing symbol, caller count, plus symbol-name
questions that still contain bare runtime words.

Runs read-only against the old head b2138d2, new head aa76423 and (for symbol
comparison) pre-Round-103 72f54eb. Writes round104_edge_probes.json.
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
OLD72_WT = Path("/tmp/naroth-cli-old-r103-24405f95")
OLD103_WT = Path("/tmp/naroth-cli-old-r104-24405f95")
NEW_WT = Path("/tmp/naroth-cli-head-r104-24405f95")
OLD72_HEAD = "72f54eb6a19657f41bd6862046f455714171566c"
OLD103_HEAD = "b2138d2bbab29ef20005490c2385e18dee0b719f"
NEW_HEAD = "aa76423ef3b06ee30e5a5461af2f9b40adb95f70"

BASE_FILES = {
    ".naroth.json": json.dumps({
        "test": ["python3", "-B", "-m", "unittest", "-q"],
        "docker_image": "naroth-test-image-not-present:0"}) + "\n",
    "pricing.py": (
        '"""Price."""\n\n\n'
        "def apply_discount(amount, percent):\n"
        "    return amount - (amount * percent / 100)\n\n\n"
        "def line_total(price, qty):\n"
        "    return apply_discount(price * qty, 0)\n\n\n"
        "def tax_for(amount):\n"
        "    return round(amount * 0.2, 2)\n\n\n"
        "def legacy_price(amount):\n"
        "    return amount * 1.1\n"
    ),
    "utils.py": (
        '"""Small."""\n\n\n'
        "def slugify(name):\n"
        "    return name.strip()\n\n\n"
        "def unused_helper(value):\n"
        "    return value * 2\n"
    ),
    "memory.py": (
        '"""Memory helpers."""\n\n\n'
        "def keep_alive(x):\n"
        "    return x\n"
    ),
    "profile.py": (
        '"""Profile helpers."""\n\n\n'
        "def profile_name(x):\n"
        "    return x\n"
    ),
    "runtime.py": (
        '"""Runtime helpers."""\n\n\n'
        "def run_once(x):\n"
        "    return x\n"
    ),
    "benchmark.py": (
        '"""Benchmark helpers."""\n\n\n'
        "def bench(x):\n"
        "    return x\n"
    ),
    "test_pricing.py": (
        "import unittest\n"
        "from pricing import apply_discount, line_total\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_a(self):\n"
        "        self.assertEqual(apply_discount(100,10),90)\n"
        "        self.assertEqual(line_total(10,3),30)\n"
    ),
    "test_memory.py": (
        "import unittest\n"
        "from memory import keep_alive\n\n"
        "class M(unittest.TestCase):\n"
        "    def test_a(self):\n"
        "        self.assertEqual(keep_alive(1),1)\n"
    ),
    "calc.py": (
        '"""Calc."""\n\n\n'
        "def ember():\n"
        "    return 1\n\n\n"
        "def frost():\n"
        "    return 2\n"
    ),
    "use_calc.py": (
        "from calc import ember, frost\n\n\n"
        "def use_ember():\n"
        "    return ember()\n\n\n"
        "def use_frost():\n"
        "    return frost()\n"
    ),
    "report.py": (
        '"""Report."""\n\nimport pricing\n\n\n'
        "def make():\n"
        "    return pricing.line_total(1, 2)\n"
    ),
    "scopes.py": (
        "class Alpha:\n"
        "    def label(self):\n"
        '        return "alpha"\n\n\n'
        "class Beta:\n"
        "    def label(self):\n"
        '        return "beta"\n'
    ),
}

SAME_21 = [
    "What does memory.py contain?",
    "Which functions are in memory.py?",
    "Which functions in memory.py have tests?",
    "What does profile.py return?",
    "Which functions in profile.py have no tests?",
    "How many lines are in runtime.py?",
    "What does benchmark.py contain?",
    "Which functions in benchmark.py have tests?",
    "Where is profile defined?",
    "How long is pricing.py?",
    "Is unused_helper dead code?",
    "Is missing_func dead code?",
    "Remove dead code from utils.py",
    "Delete the unused function in utils.py",
    "Clean up dead code",
    "Refactor unused code in utils.py",
    "Which functions in pricing.py have tests?",
    "Which functions in pricing.py have no tests?",
    "Which functions in utils.py have no tests?",
    "Who calls apply_discount?",
    "Which files call pricing.py?",
]

RUNTIME_NORMAL = {
    "What does memory.py contain?": ["memory.py has 5 lines", "keep_alive (line 4)"],
    "Which functions in memory.py have tests?": [
        "functions in memory.py with tests", "keep_alive"],
    "Which functions in profile.py have no tests?": [
        "functions in profile.py with no tests", "profile_name"],
    "How many lines are in runtime.py?": ["runtime.py has 5 lines"],
    "What does benchmark.py contain?": ["benchmark.py has 5 lines", "bench (line 4)"],
    "Where is profile defined?": ["no function, method, or class named 'profile'"],
    "How long is pricing.py?": ["pricing.py has 17 lines", "apply_discount"],
}
SLOWEST = "Which function in pricing.py is the slowest at runtime?"
CHANGE_REQUESTS = [
    "Remove dead code from utils.py",
    "Delete the unused function in utils.py",
    "Clean up dead code",
    "Refactor unused code in utils.py",
]
MISSING = "Is missing_func dead code?"
CALLER = "Is unused_helper dead code?"

SYMBOL_FILES = {
    ".naroth.json": BASE_FILES[".naroth.json"],
    "tools.py": (
        '"""Tools."""\n\n\n'
        "def profile(x):\n"
        "    return x\n\n\n"
        "def benchmark(x):\n"
        "    return x\n\n\n"
        "def runtime(x):\n"
        "    return x\n"
    ),
    "memory.py": BASE_FILES["memory.py"],
    "pricing.py": (
        '"""Price."""\n\n\n'
        "def line_total(price, qty):\n"
        "    return price * qty\n"
    ),
}
SYMBOL_PROMPTS = [
    "Where is profile defined?",
    "Which file defines profile?",
    "What does profile do?",
    "What does profile return?",
    "What does profile take as arguments?",
    "Is profile defined in this repo?",
    "Which function is profile in?",
    "Where is benchmark defined?",
    "Which file defines benchmark?",
    "What does benchmark do?",
    "Where is runtime defined?",
    "What does runtime do?",
    "Is there a profile function?",
    "What does runtime mean?",
]

PROBE_CODE = r'''
import json, subprocess, sys, tempfile
from pathlib import Path
from naroth_cli import repo_answers, talk

payload = json.load(sys.stdin)
FILES = payload["files"]
PROMPTS = payload["prompts"]
with tempfile.TemporaryDirectory() as td:
    repo = Path(td) / "fixture_repo"
    repo.mkdir()
    for rel, text in FILES.items():
        (repo / rel).write_text(text, encoding="utf-8")
    for args in (["init", "-q"], ["add", "."],
                 ["-c", "user.name=T", "-c", "user.email=t@example.invalid",
                  "commit", "-qm", "init"]):
        subprocess.run(["git", "-C", str(repo), *args], check=True,
                       capture_output=True, text=True)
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
                          "answer": answer}
        out[prompt] = rec
    print(json.dumps({"repo": str(repo), "data": out}))
'''


def normalize(text: str, repo: str) -> str:
    return text.replace(repo, "<REPO>").replace("fixture_repo", "<REPO_NAME>")


def run_probe(tree: Path, files: dict, prompts: list[str]) -> dict:
    env = {
        **os.environ,
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": str(tree / "naroth"),
    }
    proc = subprocess.run(
        [sys.executable, "-B", "-c", PROBE_CODE],
        input=json.dumps({"files": files, "prompts": prompts}),
        cwd=str(tree / "naroth"), env=env,
        capture_output=True, text=True, timeout=300, check=False,
    )
    if proc.returncode != 0:
        return {"error": proc.stderr[-3000:]}
    parsed = json.loads(proc.stdout)
    repo = parsed["repo"]
    for rec in parsed["data"].values():
        for item in rec.values():
            if isinstance(item.get("answer"), str):
                item["answer"] = normalize(item["answer"], repo)
    return parsed["data"]


def run_cli(tree: Path, prompt: str, files: dict) -> dict:
    with tempfile.TemporaryDirectory(prefix="naroth-r104-cli-") as td:
        root = Path(td)
        repo = root / "fixture_repo"
        home = root / "home"
        repo.mkdir()
        home.mkdir()
        for rel, text in files.items():
            (repo / rel).write_text(text, encoding="utf-8")
        for args in (["init", "-q"], ["add", "."],
                     ["-c", "user.name=T", "-c", "user.email=t@example.invalid",
                      "commit", "-qm", "init"]):
            subprocess.run(["git", "-C", str(repo), *args], check=True,
                           capture_output=True, text=True)
        env = {
            **os.environ,
            "HOME": str(home),
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONPATH": str(tree / "naroth"),
        }
        cmd = [
            sys.executable, "-B", "-m", "naroth_cli", "chat",
            "--repo", str(repo), "--plain", "--level", "Simple",
        ]
        before = subprocess.run(
            ["git", "-C", str(repo), "status", "--porcelain"],
            capture_output=True, text=True).stdout
        proc = subprocess.run(
            cmd, cwd=str(repo), env=env,
            input=prompt + "\n/exit\n",
            capture_output=True, text=True, timeout=180, check=False,
        )
        after = subprocess.run(
            ["git", "-C", str(repo), "status", "--porcelain"],
            capture_output=True, text=True).stdout
        raw = proc.stdout.replace(str(repo), "<REPO>")
        return {
            "prompt": prompt,
            "returncode": proc.returncode,
            "stdout": raw,
            "stdout_flat": " ".join(raw.split()),
            "stderr": proc.stderr[-1000:],
            "checkout_before": before,
            "checkout_after": after,
        }


def has_cannot_tell(text: str) -> bool:
    low = text.lower()
    return "cannot tell" in low or "profiling" in low


def main() -> int:
    probe_prompts = SAME_21 + [SLOWEST]
    old72 = run_probe(OLD72_WT, BASE_FILES, probe_prompts)
    old103 = run_probe(OLD103_WT, BASE_FILES, probe_prompts)
    new104 = run_probe(NEW_WT, BASE_FILES, probe_prompts)
    if any("error" in x for x in (old72, old103, new104)):
        print(json.dumps({"errors": [old72.get("error"), old103.get("error"),
                                    new104.get("error")]}))
        return 1

    diffs = []
    for prompt in SAME_21:
        if old103[prompt] != new104[prompt]:
            diffs.append({"prompt": prompt, "old_103": old103[prompt],
                          "new_104": new104[prompt]})
    changed = len(diffs)

    runtime_checks = {}
    for prompt, facts in RUNTIME_NORMAL.items():
        levels = {}
        for level in ("Simple", "MAX"):
            ans = new104[prompt][level]["answer"]
            lower = ans.lower()
            ok = (
                all(fact.lower() in lower for fact in facts)
                and "cannot tell" not in lower
                and "profiling" not in lower
            )
            if level == "MAX":
                ok = ok and ans == ans.upper()
            levels[level] = {
                "pass": ok, "answer": ans,
                "old_103_refused": has_cannot_tell(old103[prompt][level]["answer"]),
            }
        runtime_checks[prompt] = {
            "pass": all(v["pass"] for v in levels.values()),
            "levels": levels,
        }
    slow_levels = {}
    for level in ("Simple", "MAX"):
        ans = new104[SLOWEST][level]["answer"]
        lower = ans.lower()
        slow_levels[level] = {
            "pass": "cannot tell" in lower and "profiling" in lower,
            "answer": ans,
            "old_103_refused": has_cannot_tell(old103[SLOWEST][level]["answer"]),
        }
    runtime_checks[SLOWEST] = {
        "pass": all(v["pass"] for v in slow_levels.values()),
        "levels": slow_levels,
    }

    dead_class = {}
    for prompt in CHANGE_REQUESTS:
        dead_class[prompt] = {
            "old_103": {
                "intent": old103[prompt]["Simple"]["intent"],
                "is_repo_question": old103[prompt]["Simple"]["is_repo_question"],
            },
            "new_104": {
                "intent": new104[prompt]["Simple"]["intent"],
                "is_repo_question": new104[prompt]["Simple"]["is_repo_question"],
            },
        }
    cli_dead = {}
    for prompt in CHANGE_REQUESTS:
        old_run = run_cli(OLD103_WT, prompt, BASE_FILES)
        new_run = run_cli(NEW_WT, prompt, BASE_FILES)
        new_flat = new_run["stdout_flat"]
        old_flat = old_run["stdout_flat"]
        new_enters_task = (
            "Repo check:" not in new_flat
            and "functions with zero callers" not in new_flat
            and ("running task" in new_flat or "did not change any files" in new_flat
                 or "NOT_PLANNED" in new_flat)
        )
        old_repo_reply = (
            "Repo check:" in old_flat and "functions with zero callers" in old_flat
        )
        cli_dead[prompt] = {
            "old_103": {
                "returncode": old_run["returncode"],
                "repo_dead_code_reply": old_repo_reply,
                "checkout_before": old_run["checkout_before"],
                "checkout_after": old_run["checkout_after"],
                "stdout_flat": old_flat,
            },
            "new_104": {
                "returncode": new_run["returncode"],
                "enters_task_flow": new_enters_task,
                "repo_dead_code_reply": "Repo check:" in new_flat,
                "checkout_before": new_run["checkout_before"],
                "checkout_after": new_run["checkout_after"],
                "stdout_flat": new_flat,
            },
        }

    missing_levels = {}
    for level in ("Simple", "MAX"):
        ans = new104[MISSING][level]["answer"]
        low = ans.lower()
        missing_levels[level] = {
            "answer": ans,
            "pass": (
                "missing_func" in low and "not defined" in low
                and "zero callers" not in low
                and not any(word in low for word in (
                    "legacy_price", "slugify", "unused_helper", "test_a", "label"))
            ),
            "old_103": old103[MISSING][level]["answer"],
        }
    caller_levels = {}
    for level in ("Simple", "MAX"):
        ans = new104[CALLER][level]["answer"]
        low = ans.lower()
        caller_levels[level] = {
            "answer": ans,
            "pass": all(fact in low for fact in (
                "unused_helper", "utils.py", "zero callers", "never called")),
            "old_103": old103[CALLER][level]["answer"],
        }
    cli_missing = {
        "old_103": run_cli(OLD103_WT, MISSING, BASE_FILES),
        "new_104": run_cli(NEW_WT, MISSING, BASE_FILES),
    }
    cli_caller = {
        "old_103": run_cli(OLD103_WT, CALLER, BASE_FILES),
        "new_104": run_cli(NEW_WT, CALLER, BASE_FILES),
    }
    cli_memory = {
        "old_103": run_cli(OLD103_WT, "What does memory.py contain?", BASE_FILES),
        "new_104": run_cli(NEW_WT, "What does memory.py contain?", BASE_FILES),
    }
    cli_slowest = run_cli(NEW_WT, SLOWEST, BASE_FILES)

    sym_old72 = run_probe(OLD72_WT, SYMBOL_FILES, SYMBOL_PROMPTS)
    sym_old103 = run_probe(OLD103_WT, SYMBOL_FILES, SYMBOL_PROMPTS)
    sym_new104 = run_probe(NEW_WT, SYMBOL_FILES, SYMBOL_PROMPTS)
    symbol_rows = {}
    residual = []
    for prompt in SYMBOL_PROMPTS:
        a = sym_old72[prompt]["Simple"]["answer"]
        b = sym_old103[prompt]["Simple"]["answer"]
        c = sym_new104[prompt]["Simple"]["answer"]
        row = {
            "old_72": {"intent": sym_old72[prompt]["Simple"]["intent"],
                        "is_repo_question": sym_old72[prompt]["Simple"]["is_repo_question"],
                        "answer": a},
            "old_103": {"intent": sym_old103[prompt]["Simple"]["intent"],
                        "is_repo_question": sym_old103[prompt]["Simple"]["is_repo_question"],
                        "answer": b},
            "new_104": {"intent": sym_new104[prompt]["Simple"]["intent"],
                        "is_repo_question": sym_new104[prompt]["Simple"]["is_repo_question"],
                        "answer": c},
        }
        if has_cannot_tell(c) and not has_cannot_tell(a):
            residual.append(prompt)
        symbol_rows[prompt] = row
    cli_symbol = {
        "old_72": run_cli(OLD72_WT, "Which file defines profile?", SYMBOL_FILES),
        "old_103": run_cli(OLD103_WT, "Which file defines profile?", SYMBOL_FILES),
        "new_104": run_cli(NEW_WT, "Which file defines profile?", SYMBOL_FILES),
    }

    clean = {}
    for tag, tree in (("old_72", OLD72_WT), ("old_103", OLD103_WT),
                      ("new_104", NEW_WT)):
        proc = subprocess.run(
            ["git", "-c", f"safe.directory={tree}", "-C", str(tree),
             "status", "--porcelain"],
            capture_output=True, text=True, check=False,
        )
        heads = subprocess.run(
            ["git", "-c", f"safe.directory={tree}", "-C", str(tree),
             "rev-parse", "HEAD"],
            capture_output=True, text=True, check=False,
        )
        clean[tag] = {"clean": proc.stdout.strip() == "",
                      "head": heads.stdout.strip()}

    required_runtime = all(v["pass"] for v in runtime_checks.values())
    required_tasks = all(
        v["new_104"]["intent"] == "change_request"
        and v["new_104"]["is_repo_question"] is False
        and cli_dead[p]["new_104"]["enters_task_flow"]
        and cli_dead[p]["new_104"]["checkout_before"] == ""
        and cli_dead[p]["new_104"]["checkout_after"] == ""
        for p, v in dead_class.items()
    )
    missing_ok = all(v["pass"] for v in missing_levels.values())
    caller_ok = all(v["pass"] for v in caller_levels.values())
    cli_checks = {
        "memory_file_normal": (
            "memory.py has 5 lines" in cli_memory["new_104"]["stdout_flat"]
            and "cannot tell" not in cli_memory["new_104"]["stdout_flat"].lower()
        ),
        "memory_file_old103_refused": has_cannot_tell(
            cli_memory["old_103"]["stdout_flat"]),
        "slowest_refuses": has_cannot_tell(cli_slowest["stdout_flat"]),
        "missing_symbol_normal": (
            "missing_func" in cli_missing["new_104"]["stdout_flat"]
            and "not defined" in cli_missing["new_104"]["stdout_flat"]
            and "zero callers" not in cli_missing["new_104"]["stdout_flat"]
        ),
        "caller_count_normal": all(
            word in cli_caller["new_104"]["stdout_flat"]
            for word in ("unused_helper", "zero callers", "never called")
        ),
        "symbol_cli_old72_answers": "profile is defined in tools.py" in cli_symbol["old_72"]["stdout_flat"],
        "symbol_cli_new104_refuses": has_cannot_tell(cli_symbol["new_104"]["stdout_flat"]),
    }

    out = {
        "old_72_head": OLD72_HEAD,
        "old_103_head": OLD103_HEAD,
        "new_104_head": NEW_HEAD,
        "same_21_prompts": SAME_21,
        "same_21_changed_old103_to_new104": changed,
        "same_21_diffs": diffs,
        "old_72_same_21": old72,
        "old_103_same_21": old103,
        "new_104_same_21": new104,
        "runtime_checks": runtime_checks,
        "change_request_classifier": dead_class,
        "change_request_cli": cli_dead,
        "missing_symbol": missing_levels,
        "caller_count": caller_levels,
        "cli_missing_symbol": cli_missing,
        "cli_caller_count": cli_caller,
        "cli_memory_file": cli_memory,
        "cli_slowest": cli_slowest,
        "cli_checks": cli_checks,
        "symbol_extra_prompts": symbol_rows,
        "symbol_residual_false_positives": residual,
        "cli_symbol_extra": cli_symbol,
        "required_summary": {
            "runtime_7_normal": all(
                runtime_checks[p]["pass"] for p in RUNTIME_NORMAL),
            "slowest_refuses": runtime_checks[SLOWEST]["pass"],
            "change_requests_4_classify_and_cli_task_flow": required_tasks,
            "missing_symbol_names_missing": missing_ok,
            "unused_helper_caller_count": caller_ok,
            "same_21_changed": changed,
            "symbol_residual_false_positive_count": len(residual),
        },
        "worktrees_after": clean,
    }
    (HERE / "round104_edge_probes.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("REQUIRED runtime normal 7/7:", out["required_summary"]["runtime_7_normal"])
    print("REQUIRED slowest refuses:", out["required_summary"]["slowest_refuses"])
    print("REQUIRED 4 change requests classifier+CLI:", required_tasks)
    for p in CHANGE_REQUESTS:
        print("  TASK", p, "| old103", dead_class[p]["old_103"],
              "| new104", dead_class[p]["new_104"],
              "| enters", cli_dead[p]["new_104"]["enters_task_flow"],
              "| clean", cli_dead[p]["new_104"]["checkout_after"] == "")
    print("REQUIRED missing symbol:", missing_ok, "| caller count:", caller_ok)
    print("CLI checks:", json.dumps(cli_checks))
    print("SAME 21 changed old103->new104:", changed, "of", len(SAME_21))
    for item in diffs:
        print("  CHANGED", item["prompt"])
    print("SYMBOL residual false positives:", len(residual), residual)
    print("WORKTREES", json.dumps(clean))
    return 0 if (
        out["required_summary"]["runtime_7_normal"]
        and out["required_summary"]["slowest_refuses"]
        and required_tasks and missing_ok and caller_ok
    ) else 1


if __name__ == "__main__":
    raise SystemExit(main())
