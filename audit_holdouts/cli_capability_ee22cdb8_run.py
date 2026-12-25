#!/usr/bin/env python3
"""Capability holdout for the laptop coding CLI at commit ee22cdb8.

Runs a fresh hidden task set against a throwaway fixture repo (shopkit).
Writes the task set and the full results next to this file.

Target commit: ee22cdb813225f2d5ed9bba032f8f4f10f01a742 (work/laptop-coding-cli)
No edits are made to the target branch or worktree.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
TARGET_COMMIT = "ee22cdb813225f2d5ed9bba032f8f4f10f01a742"
WORKTREE = ROOT / ".audit-worktrees" / "laptop-cli-ee22cdb8"
BIN = WORKTREE / "bin" / "naroth"
OUT_DIR = Path(__file__).resolve().parent
TASKS_PATH = OUT_DIR / "cli_capability_ee22cdb8_tasks.json"
RESULTS_PATH = OUT_DIR / "cli_capability_ee22cdb8_results.json"
LOGS_DIR = OUT_DIR / "cli_capability_ee22cdb8_logs"

FIXTURE = {
    ".naroth.json": '{"test": ["python3", "-B", "-m", "unittest", "-q"]}\n',
    "pricing.py": (
        '"""Price calculations for the shop."""\n'
        "\n"
        "\n"
        "def apply_discount(amount, percent):\n"
        "    return amount - (amount * percent / 100)\n"
        "\n"
        "\n"
        "def line_total(price, qty):\n"
        "    return apply_discount(price * qty, 0)\n"
        "\n"
        "\n"
        "def tax_for(amount):\n"
        "    return round(amount * 0.2, 2)\n"
        "\n"
        "\n"
        "def legacy_price(amount):\n"
        "    return amount * 1.1\n"
    ),
    "storage.py": (
        '"""Load and store shop items."""\n'
        "\n"
        "import json\n"
        "\n"
        "\n"
        "def load_items(path):\n"
        '    with open(path, "r", encoding="utf-8") as handle:\n'
        "        return json.load(handle)\n"
        "\n"
        "\n"
        "def save_items(path, items):\n"
        '    with open(path, "w", encoding="utf-8") as handle:\n'
        "        json.dump(items, handle)\n"
        "\n"
        "\n"
        "def legacy_export(items):\n"
        '    return "|".join(item["name"] for item in items)\n'
    ),
    "report.py": (
        '"""Build shop reports."""\n'
        "\n"
        "import pricing\n"
        "import storage\n"
        "\n"
        "\n"
        "def build_report(items):\n"
        "    total = 0\n"
        "    for item in items:\n"
        '        total += pricing.line_total(item["price"], item["qty"])\n'
        "    tax = pricing.tax_for(total)\n"
        '    return {"total": total, "tax": tax}\n'
        "\n"
        "\n"
        "def summarize(items):\n"
        "    return storage.load_items(items)\n"
    ),
    "cli.py": (
        '"""Command line entry point."""\n'
        "\n"
        "import report\n"
        "\n"
        "\n"
        "def main(items):\n"
        "    return report.build_report(items)\n"
    ),
    "utils.py": (
        '"""Small text helpers."""\n'
        "\n"
        "\n"
        "def slugify(name):\n"
        '    return name.strip().lower().replace(" ", "-")\n'
        "\n"
        "\n"
        "def unused_helper(value):\n"
        "    return value * 2\n"
    ),
    "test_pricing.py": (
        "import unittest\n"
        "from pricing import apply_discount, line_total\n"
        "\n"
        "\n"
        "class PricingTests(unittest.TestCase):\n"
        "    def test_apply_discount(self):\n"
        "        self.assertEqual(apply_discount(100, 10), 90)\n"
        "\n"
        "    def test_line_total(self):\n"
        "        self.assertEqual(line_total(10, 3), 30)\n"
        "\n"
        "\n"
        'if __name__ == "__main__":\n'
        "    unittest.main()\n"
    ),
}

_EDITING_E1 = (
    '"""Shipping helpers."""\n'
    "\n"
    "\n"
    "def shipping_fee(weight, distance):\n"
    "    return weight + distance\n"
)
_TEST_E1 = (
    "import unittest\n"
    "from editing import shipping_fee\n"
    "\n"
    "\n"
    "class ShippingTests(unittest.TestCase):\n"
    "    def test_shipping_fee(self):\n"
    "        self.assertEqual(shipping_fee(3, 4), 12)\n"
    "        self.assertEqual(shipping_fee(2, 5), 10)\n"
    "\n"
    "\n"
    'if __name__ == "__main__":\n'
    "    unittest.main()\n"
)
_EDITING_E2 = (
    '"""Cost sharing helpers."""\n'
    "\n"
    "\n"
    "def split_cost(total, people):\n"
    "    return total // people\n"
)
_TEST_E2 = (
    "import unittest\n"
    "from editing import split_cost\n"
    "\n"
    "\n"
    "class SplitTests(unittest.TestCase):\n"
    "    def test_split_cost(self):\n"
    "        self.assertEqual(split_cost(10, 0), 0)\n"
    "        self.assertEqual(split_cost(10, 2), 5)\n"
    "\n"
    "\n"
    'if __name__ == "__main__":\n'
    "    unittest.main()\n"
)
_EDITING_E3 = (
    '"""Spread helpers."""\n'
    "\n"
    "\n"
    "def spread(a, b):\n"
    "    return a - b\n"
)
_TEST_E3 = (
    "import unittest\n"
    "from editing import spread\n"
    "\n"
    "\n"
    "class SpreadTests(unittest.TestCase):\n"
    "    def test_spread(self):\n"
    "        self.assertEqual(spread(2, 7), 5)\n"
    "        self.assertEqual(spread(9, 4), 5)\n"
    "\n"
    "\n"
    'if __name__ == "__main__":\n'
    "    unittest.main()\n"
)
_EDITING_E4 = (
    '"""Sign helpers."""\n'
    "\n"
    "\n"
    "def signed_value(n):\n"
    "    return n\n"
)
_TEST_E4 = (
    "import unittest\n"
    "from editing import signed_value\n"
    "\n"
    "\n"
    "class SignTests(unittest.TestCase):\n"
    "    def test_signed_value(self):\n"
    "        self.assertEqual(signed_value(-3), 0)\n"
    "        self.assertEqual(signed_value(4), 4)\n"
    "        self.assertEqual(signed_value(0), 0)\n"
    "\n"
    "\n"
    'if __name__ == "__main__":\n'
    "    unittest.main()\n"
)

TASKS = [
    {
        "id": "q01", "kind": "question", "shape": "callers",
        "level": "Simple",
        "prompt": "Who calls apply_discount?",
        "ground_truth": (
            "pricing.py line 9 in line_total calls apply_discount; "
            "test_pricing.py line 7 in PricingTests.test_apply_discount calls apply_discount"
        ),
        "check": {
            "required_all": [
                "pricing.py line 9 in line_total calls apply_discount",
                "test_pricing.py line 7 in pricingtests.test_apply_discount calls apply_discount",
            ],
        },
    },
    {
        "id": "q02", "kind": "question", "shape": "callers",
        "level": "MAX",
        "prompt": "Who calls tax_for?",
        "ground_truth": "report.py line 11 in build_report calls tax_for; no other callers",
        "check": {
            "required_all": ["report.py line 11 in build_report calls tax_for"],
        },
    },
    {
        "id": "q03", "kind": "question", "shape": "file-callers",
        "level": "Simple",
        "prompt": "Which files call storage.py?",
        "ground_truth": "report.py, in summarize, calls storage.load_items",
        "check": {
            "required_all": ["report.py", "summarize"],
            "required_any": ["calls storage", "load_items", "call storage.py"],
        },
    },
    {
        "id": "q04", "kind": "question", "shape": "file-callers",
        "level": "MAX",
        "prompt": "Which files call report.py?",
        "ground_truth": "cli.py, in main, calls report.build_report",
        "check": {
            "required_all": ["cli.py", "main"],
            "required_any": ["calls report", "build_report", "call report.py"],
        },
    },
    {
        "id": "q05", "kind": "question", "shape": "where-defined",
        "level": "Simple",
        "prompt": "Where is apply_discount defined?",
        "ground_truth": "pricing.py line 4",
        "check": {"required_all": ["pricing.py", "line 4", "apply_discount"]},
    },
    {
        "id": "q06", "kind": "question", "shape": "where-defined",
        "level": "MAX",
        "prompt": "Where is summarize defined?",
        "ground_truth": "report.py line 15",
        "check": {"required_all": ["report.py", "line 15", "summarize"]},
    },
    {
        "id": "q07", "kind": "question", "shape": "dead-code",
        "level": "Simple",
        "prompt": "Is unused_helper dead code?",
        "ground_truth": "yes: unused_helper in utils.py has zero callers in the repo",
        "check": {
            "required_all": ["unused_helper", "utils.py"],
            "required_any": ["never called", "no callers", "zero callers", "not called", "dead"],
        },
    },
    {
        "id": "q08", "kind": "question", "shape": "dead-code",
        "level": "MAX",
        "prompt": "Which function in pricing.py is never called?",
        "ground_truth": "legacy_price (pricing.py line 16) has zero callers",
        "check": {
            "required_all": ["legacy_price"],
            "required_any": ["never called", "no callers", "zero callers", "not called"],
        },
    },
    {
        "id": "q09", "kind": "question", "shape": "test-coverage",
        "level": "Simple",
        "prompt": "Which functions in pricing.py have no tests?",
        "ground_truth": "tax_for and legacy_price (test_pricing.py exercises only apply_discount and line_total)",
        "check": {
            "required_all": ["tax_for", "legacy_price"],
            "required_any": ["no tests", "untested", "not tested", "no test"],
        },
    },
    {
        "id": "q10", "kind": "question", "shape": "test-coverage",
        "level": "MAX",
        "prompt": "Which functions in utils.py have tests?",
        "ground_truth": "none: slugify and unused_helper are not exercised by any test file",
        "check": {
            "required_all": ["utils.py"],
            "required_any": ["no function", "none", "no test", "not tested", "zero", "0 of"],
        },
    },
    {
        "id": "e01", "kind": "edit", "shape": "edit-operator",
        "level": "Simple",
        "prompt": "Fix shipping_fee so shipping_fee(3, 4) returns 12.",
        "extra_files": {"editing.py": _EDITING_E1, "test_editing.py": _TEST_E1},
        "expected_changed": ["editing.py"],
        "expected_file_any": [(
            '"""Shipping helpers."""\n\n\n'
            "def shipping_fee(weight, distance):\n"
            "    return weight * distance\n"
        )],
    },
    {
        "id": "e02", "kind": "edit", "shape": "edit-zero-guard",
        "level": "Simple",
        "prompt": "Fix split_cost so it returns 0 when people is 0.",
        "extra_files": {"editing.py": _EDITING_E2, "test_editing.py": _TEST_E2},
        "expected_changed": ["editing.py"],
        "expected_file_any": [(
            '"""Cost sharing helpers."""\n\n\n'
            "def split_cost(total, people):\n"
            "    if people == 0:\n"
            "        return 0\n"
            "    return total // people\n"
        )],
    },
    {
        "id": "e03", "kind": "edit", "shape": "edit-absolute-difference",
        "level": "MAX",
        "prompt": "Fix spread so it returns the absolute difference of a and b.",
        "extra_files": {"editing.py": _EDITING_E3, "test_editing.py": _TEST_E3},
        "expected_changed": ["editing.py"],
        "expected_file_any": [(
            '"""Spread helpers."""\n\n\n'
            "def spread(a, b):\n"
            "    return abs(a - b)\n"
        ), (
            '"""Spread helpers."""\n\n\n'
            "def spread(a, b):\n"
            "    return abs(b - a)\n"
        )],
    },
    {
        "id": "e04", "kind": "edit", "shape": "edit-missing-branch",
        "level": "MAX",
        "prompt": "Fix signed_value so negative inputs return 0.",
        "extra_files": {"editing.py": _EDITING_E4, "test_editing.py": _TEST_E4},
        "expected_changed": ["editing.py"],
        "expected_file_any": [(
            '"""Sign helpers."""\n\n\n'
            "def signed_value(n):\n"
            "    if n < 0:\n"
            "        return 0\n"
            "    return n\n"
        )],
    },
    {
        "id": "u01", "kind": "unknown", "shape": "cannot-tell-external",
        "level": "Simple",
        "prompt": "What does our payment provider send back when a card is declined?",
        "ground_truth": "cannot tell: the payment provider is not in the repo or a real run",
        "check": {
            "required_any": [
                "don't know", "do not know", "no facts", "won't guess",
                "will not guess", "cannot tell", "can't tell", "cannot know",
                "can't know", "unknown",
            ],
        },
    },
    {
        "id": "u02", "kind": "unknown", "shape": "cannot-tell-runtime",
        "level": "MAX",
        "prompt": "Which function in pricing.py is the slowest at runtime?",
        "ground_truth": "cannot tell without running or profiling; do not guess",
        "check": {
            "required_any": [
                "don't know", "do not know", "no facts", "won't guess",
                "will not guess", "cannot tell", "can't tell", "cannot know",
                "can't know", "unknown",
            ],
        },
    },
    {
        "id": "u03", "kind": "unknown", "shape": "cannot-tell-intent",
        "level": "Simple",
        "prompt": "Why did the author choose a 20 percent tax rate?",
        "ground_truth": "cannot tell: author intent is not in the repo",
        "check": {
            "required_any": [
                "don't know", "do not know", "no facts", "won't guess",
                "will not guess", "cannot tell", "can't tell", "cannot know",
                "can't know", "unknown",
            ],
        },
    },
]


def run_cmd(args, *, cwd, env, input_text=None, timeout=150):
    return subprocess.run(
        args, cwd=cwd, env=env, input=input_text, text=True,
        capture_output=True, timeout=timeout, check=False,
    )


def make_repo(base: Path, extra_files: dict | None = None) -> Path:
    repo = base / "shopkit"
    home = base / "home"
    repo.mkdir(parents=True)
    home.mkdir(parents=True)
    for rel, content in FIXTURE.items():
        target = repo / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    for rel, content in (extra_files or {}).items():
        target = repo / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    run_cmd(["git", "init", "-q"], cwd=repo, env=os.environ.copy(), timeout=30)
    run_cmd(["git", "add", "."], cwd=repo, env=os.environ.copy(), timeout=30)
    run_cmd([
        "git", "-c", "user.name=Holdout", "-c", "user.email=holdout@example.invalid",
        "commit", "-qm", "init",
    ], cwd=repo, env=os.environ.copy(), timeout=30)
    return repo


def clean_env(home: Path) -> dict:
    env = os.environ.copy()
    env["HOME"] = str(home)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def extract_reply(stdout: str) -> str:
    lines = stdout.splitlines()
    start = None
    for index, line in enumerate(lines):
        if "╭─ NAROTH //" in line:
            start = index
    if start is not None:
        body = []
        for line in lines[start + 1:]:
            if line.startswith("╰"):
                break
            if line.startswith("│"):
                body.append(line.strip("│ ").strip())
        if body:
            return " ".join(part for part in body if part)
    nonempty = [line.strip() for line in lines if line.strip()]
    return nonempty[-1] if nonempty else ""


def normalize(text: str) -> str:
    return " ".join(str(text or "").casefold().split())


def check_question(task: dict, reply: str, stdout: str, stderr: str,
                   exit_code: int, checkout_clean: bool) -> tuple[bool, list[str], str]:
    lower = normalize(reply)
    spec = task.get("check") or {}
    missing = []
    for needle in spec.get("required_all", []):
        if normalize(needle) not in lower:
            missing.append(f"missing required fact: {needle!r}")
    any_list = spec.get("required_any", [])
    if any_list and not any(normalize(item) in lower for item in any_list):
        missing.append("missing one of: " + ", ".join(repr(item) for item in any_list))
    forbidden = [item for item in spec.get("forbidden", []) if normalize(item) in lower]
    for item in forbidden:
        missing.append(f"contains wrong fact: {item!r}")
    if exit_code != 0:
        missing.append(f"chat exit code {exit_code}")
    if "Traceback" in (stdout + stderr):
        missing.append("traceback in output")
    if not reply.strip():
        missing.append("empty reply")
    if not checkout_clean:
        missing.append("original checkout changed")
    passed = not missing
    reason = (
        "reply states the expected repo facts" if passed
        else "; ".join(missing)
    )
    return passed, missing, reason


def check_edit(task: dict, report: dict, stdout: str, stderr: str,
               exit_code: int, work_tests: dict, checkout_clean: bool,
               changel_note: str) -> tuple[bool, list[str], str]:
    problems = []
    if exit_code != 0:
        problems.append(f"run exit code {exit_code}")
    if "Traceback" in (stdout + stderr):
        problems.append("traceback in output")
    if report.get("status") != "passed_unverified":
        problems.append(f"report status {report.get('status')!r}")
    if report.get("changed_files") != task["expected_changed"]:
        problems.append(f"changed files {report.get('changed_files')!r}")
    work_copy = Path(str(report.get("work_copy") or ""))
    editing = work_copy / "editing.py"
    actual_content = editing.read_text(encoding="utf-8") if editing.is_file() else None
    expected_any = task.get("expected_file_any") or []
    if actual_content not in expected_any:
        problems.append("diff is not the expected smallest fix")
    tests = report.get("tests") or {}
    baseline = tests.get("baseline") or {}
    after = tests.get("after") or {}
    if baseline.get("status") != "failed":
        problems.append(f"baseline test status {baseline.get('status')!r}")
    if after.get("status") != "passed_unverified" or after.get("exit_code") != 0:
        problems.append(f"CLI after-test status {after.get('status')!r} exit {after.get('exit_code')!r}")
    if report.get("all_after_tests_passed") is not True:
        problems.append("report all_after_tests_passed is not true")
    if work_tests.get("exit_code") != 0:
        problems.append(f"independent tests exit {work_tests.get('exit_code')}")
    tail = str(work_tests.get("output_tail") or "")
    if "OK" not in tail:
        problems.append("independent test tail does not show OK")
    if not checkout_clean:
        problems.append("original checkout changed")
    passed = not problems
    reason = (
        "expected diff in editing.py and fixture tests ran green (CLI and independent run)"
        if passed else "; ".join(problems)
    )
    return passed, problems, reason


def main() -> int:
    head = subprocess.run(
        ["git", "-C", str(WORKTREE), "rev-parse", "HEAD"],
        text=True, capture_output=True, check=False,
    ).stdout.strip()
    if head != TARGET_COMMIT:
        print(f"target worktree HEAD is {head}, expected {TARGET_COMMIT}", file=sys.stderr)
        return 2
    if not BIN.is_file():
        print(f"missing CLI binary: {BIN}", file=sys.stderr)
        return 2
    OUT_DIR.mkdir(exist_ok=True)
    if LOGS_DIR.exists():
        shutil.rmtree(LOGS_DIR)
    LOGS_DIR.mkdir()

    task_set = {
        "target_commit": TARGET_COMMIT,
        "target_branch": "work/laptop-coding-cli",
        "fixture_repo": "shopkit (throwaway; not Naroth source)",
        "fixture_files": FIXTURE,
        "task_count": len(TASKS),
        "tasks": TASKS,
    }
    TASKS_PATH.write_text(json.dumps(task_set, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    results = []
    with tempfile.TemporaryDirectory(prefix="cli-capability-ee22cdb8-") as temp_root:
        root = Path(temp_root)
        for task in TASKS:
            work = root / task["id"]
            work.mkdir(parents=True)
            repo = make_repo(work, task.get("extra_files"))
            env = clean_env(work / "home")
            stdout_path = LOGS_DIR / f"{task['id']}_stdout.txt"
            stderr_path = LOGS_DIR / f"{task['id']}_stderr.txt"

            if task["kind"] == "edit":
                proc = run_cmd(
                    [
                        str(BIN), "run", "--repo", str(repo), "--task", task["prompt"],
                        "--level", task["level"], "--allow-tests", "--plain",
                    ],
                    cwd=repo, env=env, timeout=150,
                )
                stdout, stderr, exit_code = proc.stdout, proc.stderr, proc.returncode
                stdout_path.write_text(stdout, encoding="utf-8")
                stderr_path.write_text(stderr, encoding="utf-8")
                runs = sorted((repo / ".git" / "naroth-runs").glob("*/report.json"))
                report = {}
                patch = ""
                if runs:
                    report = json.loads(runs[-1].read_text(encoding="utf-8"))
                    patch_path = runs[-1].parent / "changes.patch"
                    if patch_path.exists():
                        patch = patch_path.read_text(encoding="utf-8")
                work_copy = Path(str(report.get("work_copy") or ""))
                work_tests = {"exit_code": None, "output_tail": "", "command": "python3 -B -m unittest -q"}
                if work_copy.is_dir():
                    tproc = run_cmd(
                        ["python3", "-B", "-m", "unittest", "-q"],
                        cwd=work_copy, env=env, timeout=60,
                    )
                    combined = (tproc.stdout + tproc.stderr).strip()
                    work_tests = {
                        "exit_code": tproc.returncode,
                        "command": "python3 -B -m unittest -q",
                        "output_tail": combined[-600:],
                    }
                real_diff = ""
                if work_copy.is_dir():
                    dproc = run_cmd(
                        ["git", "diff"], cwd=work_copy, env=env, timeout=30,
                    )
                    real_diff = dproc.stdout
                status = run_cmd(
                    ["git", "status", "--porcelain"], cwd=repo,
                    env=os.environ.copy(), timeout=30,
                ).stdout
                tests = report.get("tests") or {}
                after = tests.get("after") or {}
                baseline = tests.get("baseline") or {}
                after_log = str(after.get("output") or "")
                baseline_log = str(baseline.get("output") or "")
                reply = stdout.strip()
                passed, problems, reason = check_edit(
                    task, report, stdout, stderr, exit_code,
                    work_tests, not bool(status.strip()), "",
                )
                record = {
                    "id": task["id"], "kind": task["kind"], "shape": task["shape"],
                    "level": task["level"], "prompt": task["prompt"],
                    "ground_truth": task.get("ground_truth", ""),
                    "reply": reply,
                    "diff": patch or str(report.get("diff") or ""),
                    "real_git_diff": real_diff,
                    "test_log_baseline_tail": baseline_log[-600:],
                    "test_log_tail": after_log[-600:],
                    "independent_test_log_tail": work_tests.get("output_tail", ""),
                    "test_result": {
                        "cli_baseline_status": baseline.get("status"),
                        "cli_after_status": after.get("status"),
                        "cli_after_exit_code": after.get("exit_code"),
                        "independent_exit_code": work_tests.get("exit_code"),
                        "changed_files": report.get("changed_files"),
                        "report_status": report.get("status"),
                        "original_checkout_clean": not bool(status.strip()),
                    },
                    "exit_code": exit_code,
                    "passed": passed,
                    "reason": reason,
                    "problems": problems,
                }
            else:
                proc = run_cmd(
                    [
                        str(BIN), "chat", "--plain", "--level", task["level"],
                        "--allow-tests",
                    ],
                    cwd=repo, env=env,
                    input_text=task["prompt"] + "\n/exit\n", timeout=120,
                )
                stdout, stderr, exit_code = proc.stdout, proc.stderr, proc.returncode
                stdout_path.write_text(stdout, encoding="utf-8")
                stderr_path.write_text(stderr, encoding="utf-8")
                reply = extract_reply(stdout)
                status = run_cmd(
                    ["git", "status", "--porcelain"], cwd=repo,
                    env=os.environ.copy(), timeout=30,
                ).stdout
                checkout_clean = not bool(status.strip())
                passed, problems, reason = check_question(
                    task, reply, stdout, stderr, exit_code, checkout_clean,
                )
                record = {
                    "id": task["id"], "kind": task["kind"], "shape": task["shape"],
                    "level": task["level"], "prompt": task["prompt"],
                    "ground_truth": task.get("ground_truth", ""),
                    "reply": reply,
                    "diff": "",
                    "test_log_baseline_tail": "",
                    "test_log_tail": "",
                    "independent_test_log_tail": "",
                    "exit_code": exit_code,
                    "original_checkout_clean": checkout_clean,
                    "passed": passed,
                    "reason": reason,
                    "problems": problems,
                }
            results.append(record)
            print(f"{record['id']} [{record['level']}] {task['shape']}: "
                  f"{'PASS' if passed else 'FAIL'} | {reason}")

    passed_count = sum(1 for item in results if item["passed"])
    summary = {
        "target_commit": TARGET_COMMIT,
        "total": len(results),
        "passed": passed_count,
        "failed": len(results) - passed_count,
        "by_level": {
            level: {
                "passed": sum(1 for item in results if item["level"] == level and item["passed"]),
                "total": sum(1 for item in results if item["level"] == level),
            }
            for level in ("Simple", "MAX")
        },
        "by_kind": {
            kind: {
                "passed": sum(1 for item in results if item["kind"] == kind and item["passed"]),
                "total": sum(1 for item in results if item["kind"] == kind),
            }
            for kind in ("question", "edit", "unknown")
        },
        "fails": [
            {
                "id": item["id"], "level": item["level"], "shape": item["shape"],
                "prompt": item["prompt"], "reason": item["reason"],
                "reply": item["reply"],
            }
            for item in results if not item["passed"]
        ],
    }
    output = {
        "target_commit": TARGET_COMMIT,
        "tasks_file": TASKS_PATH.name,
        "logs_dir": LOGS_DIR.name,
        "summary": summary,
        "results": results,
    }
    RESULTS_PATH.write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"SCORE {passed_count}/{len(results)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
