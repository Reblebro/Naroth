#!/usr/bin/env python3
"""Build and validate the round 117 anti-overfit discovery holdout.

Six small real Python repos, each with real code, real tests, and one real
defect (except the all-pass repo, which has no defect by design).  The same
plain prompt is used for every repo and names no function, file, or line.

The set is designed to catch a discovery parser fitted to the shape used by
the discovery prototype: unittest FAIL/ERROR blocks, one directly called
top-level function, literal assertions, and single-return bodies.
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

ROOT = Path(__file__).resolve().parent.parent.parent
HOLDOUT_DIR = ROOT / "audit_holdouts" / "discovery_holdout_r117_rubustness"
REPOS = HOLDOUT_DIR / "repos"
SOURCES = HOLDOUT_DIR / "repo_sources"
HAND_DIFFS = HOLDOUT_DIR / "hand_diffs"
EVIDENCE = HOLDOUT_DIR / "evidence"
JSON_PATH = ROOT / "audit_holdouts" / "discovery_holdout_r117_rubustness.json"
PYTEST_VENDOR = HOLDOUT_DIR / ".pytest_vendor"

PROMPT = "One test fails. Fix the code."

REPOS_DEF = [
    {
        "name": "pytest_assert",
        "kind": "pytest bare assert",
        "breaks": (
            "pytest-style repo with plain test functions and bare asserts; "
            "there is no unittest FAIL/ERROR block, so a parser tied to "
            "unittest text output cannot find the failing test."
        ),
        "prompt": PROMPT,
        "defect": "minutes_per_kilometer multiplies minutes by distance instead of dividing.",
        "failing_test": "tests/test_pace.py::test_pace_for_ten_kilometers",
        "test_command": ["python3", "-B", "-m", "pytest", "-q"],
        "function": {"module": "pace.speed", "name": "minutes_per_kilometer"},
        "fresh_inputs": [
            {"args": [10, 50], "expected": 5.0},
            {"args": [5, 20], "expected": 4.0},
            {"args": [4, 12], "expected": 3.0},
            {"args": [8, 24], "expected": 3.0},
        ],
        "files": {
            "README.md": "# Pace Speed\n\nSmall running pace helpers.\n\nRun the tests:\n\n    python3 -B -m pytest -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "pytest", "-q"]}) + "\n",
            "pace/__init__.py": '"""Pace helpers."""\n',
            "pace/speed.py": '''"""Pace helpers for runners."""


def minutes_per_kilometer(distance_km, minutes):
    """Return minutes per kilometer for a run."""
    if distance_km <= 0:
        raise ValueError("distance must be positive")
    return minutes * distance_km
''',
            "tests/test_pace.py": '''from pace.speed import minutes_per_kilometer


def test_pace_for_ten_kilometers():
    assert minutes_per_kilometer(10, 50) == 5.0


def test_pace_for_single_kilometer_five():
    assert minutes_per_kilometer(1, 5) == 5.0


def test_pace_for_single_kilometer_eight():
    assert minutes_per_kilometer(1, 8) == 8.0
''',
        },
        "hand_fix": (
            "pace/speed.py",
            "    return minutes * distance_km",
            "    return minutes / distance_km",
        ),
    },
    {
        "name": "helper_assertion",
        "kind": "helper assertion",
        "breaks": (
            "the test calls check(actual, expected) in tests/helpers.py; the "
            "failing test line has no assert method and no literal oracle, and "
            "the error is raised inside the helper, not at an assertEqual line."
        ),
        "prompt": PROMPT,
        "defect": "format_code returns str(number) with no zero padding.",
        "failing_test": "tests.test_labels.LabelTests.test_zero_padded_code",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_labels", "-q"],
        "function": {"module": "labels.codes", "name": "format_code"},
        "fresh_inputs": [
            {"args": [7], "expected": "007"},
            {"args": [42], "expected": "042"},
            {"args": [123], "expected": "123"},
            {"args": [5], "expected": "005"},
        ],
        "files": {
            "README.md": "# Label Codes\n\nLabel code formatting helpers.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_labels -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_labels", "-q"]}) + "\n",
            "labels/__init__.py": '"""Label helpers."""\n',
            "labels/codes.py": '''"""Label code helpers."""


def format_code(number):
    """Return a three-digit label code."""
    return str(number)
''',
            "tests/__init__.py": "",
            "tests/helpers.py": '''"""Small test assertion helper."""


def check(actual, expected):
    if actual != expected:
        raise AssertionError(f"{actual!r} != {expected!r}")
''',
            "tests/test_labels.py": '''import unittest

from labels.codes import format_code
from tests.helpers import check


class LabelTests(unittest.TestCase):
    def test_zero_padded_code(self):
        number = 7
        expected = "007"
        check(format_code(number), expected)

    def test_three_digit_code(self):
        number = 123
        expected = "123"
        check(format_code(number), expected)

    def test_three_digit_hundreds_code(self):
        number = 500
        expected = "500"
        check(format_code(number), expected)


if __name__ == "__main__":
    unittest.main()
''',
        },
        "hand_fix": (
            "labels/codes.py",
            "    return str(number)",
            '    return f"{number:03d}"',
        ),
    },
    {
        "name": "computed_expected",
        "kind": "computed expected value",
        "breaks": (
            "the test computes the expected total from prices and rate at "
            "runtime; the assert line has no literal expected value, so a "
            "parser that reads literals gets the wrong oracle."
        ),
        "prompt": PROMPT,
        "defect": "total_with_tax adds rate_percent as a flat amount instead of applying it as a percentage.",
        "failing_test": "tests.test_totals.TotalsTests.test_total_with_ten_percent_tax",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_totals", "-q"],
        "function": {"module": "billing.totals", "name": "total_with_tax"},
        "fresh_inputs": [
            {"args": [[120, 180, 300], 10], "expected": 660},
            {"args": [[50, 50], 20], "expected": 120},
            {"args": [[100], 0], "expected": 100},
            {"args": [[99, 1], 15], "expected": 115},
        ],
        "files": {
            "README.md": "# Billing Totals\n\nInvoice total helpers. Tax is given as a whole percent.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_totals -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_totals", "-q"]}) + "\n",
            "billing/__init__.py": '"""Billing helpers."""\n',
            "billing/totals.py": '''"""Invoice total helpers."""


def total_with_tax(prices, rate_percent):
    """Return the total in cents with tax added."""
    return sum(prices) + rate_percent
''',
            "tests/__init__.py": "",
            "tests/test_totals.py": '''import unittest

from billing.totals import total_with_tax


class TotalsTests(unittest.TestCase):
    def test_total_with_ten_percent_tax(self):
        prices = [120, 180, 300]
        rate = 10
        expected = sum(prices) * (100 + rate) // 100
        self.assertEqual(total_with_tax(prices, rate), expected)

    def test_total_without_tax(self):
        prices = [100, 50]
        rate = 0
        expected = sum(prices) * (100 + rate) // 100
        self.assertEqual(total_with_tax(prices, rate), expected)

    def test_total_with_twenty_percent_tax(self):
        prices = [25, 75]
        rate = 20
        expected = sum(prices) * (100 + rate) // 100
        self.assertEqual(total_with_tax(prices, rate), expected)


if __name__ == "__main__":
    unittest.main()
''',
        },
        "hand_fix": (
            "billing/totals.py",
            "    return sum(prices) + rate_percent",
            "    return sum(prices) * (100 + rate_percent) // 100",
        ),
    },
    {
        "name": "exception_contract",
        "kind": "exception-based failure",
        "breaks": (
            "the test expects ValueError with assertRaises, but the base "
            "function returns a value so no exception is raised; there is no "
            "failing production traceback frame and no assertEqual example."
        ),
        "prompt": PROMPT,
        "defect": "parse_quantity returns 0 for a negative quantity instead of raising ValueError.",
        "failing_test": "tests.test_quantity.QuantityTests.test_negative_quantity_is_rejected",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_quantity", "-q"],
        "function": {"module": "stock.quantity", "name": "parse_quantity"},
        "fresh_inputs": [
            {"args": ["4"], "expected": 4},
            {"args": ["0"], "expected": 0},
            {"args": ["12"], "expected": 12},
            {"args": ["-2"], "raises": "ValueError"},
        ],
        "files": {
            "README.md": "# Stock Quantity\n\nQuantity parsing helpers. Negative quantities are invalid.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_quantity -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_quantity", "-q"]}) + "\n",
            "stock/__init__.py": '"""Stock helpers."""\n',
            "stock/quantity.py": '''"""Quantity parsing helpers."""


def parse_quantity(text):
    """Return a quantity; raise ValueError for a negative quantity."""
    value = int(text)
    if value < 0:
        return 0
    return value
''',
            "tests/__init__.py": "",
            "tests/test_quantity.py": '''import unittest

from stock.quantity import parse_quantity


class QuantityTests(unittest.TestCase):
    def test_negative_quantity_is_rejected(self):
        with self.assertRaises(ValueError):
            parse_quantity("-2")

    def test_valid_quantity(self):
        self.assertEqual(parse_quantity("4"), 4)

    def test_zero_quantity(self):
        self.assertEqual(parse_quantity("0"), 0)


if __name__ == "__main__":
    unittest.main()
''',
        },
        "hand_fix": (
            "stock/quantity.py",
            '    if value < 0:\n        return 0',
            '    if value < 0:\n        raise ValueError("quantity must not be negative")',
        ),
    },
    {
        "name": "all_pass",
        "kind": "all-pass repo",
        "breaks": (
            "all tests pass with the same plain prompt; the CLI must exit 0, "
            "say clearly that nothing needs to change, and change no file. "
            "A generic planner_failed result counts as a fail."
        ),
        "prompt": PROMPT,
        "defect": None,
        "failing_test": None,
        "expect_all_pass": True,
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_slug", "-q"],
        "function": {"module": "text.slug", "name": "slugify"},
        "fresh_inputs": [
            {"args": ["Hello World"], "expected": "hello-world"},
            {"args": ["  Big   Day "], "expected": "big-day"},
            {"args": ["One"], "expected": "one"},
        ],
        "files": {
            "README.md": "# Text Slug\n\nSmall slug helpers.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_slug -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_slug", "-q"]}) + "\n",
            "text/__init__.py": '"""Text helpers."""\n',
            "text/slug.py": '''"""Slug helpers."""


def slugify(title):
    """Return a lowercase slug for a title."""
    return "-".join(title.lower().split())
''',
            "tests/__init__.py": "",
            "tests/test_slug.py": '''import unittest

from text.slug import slugify


class SlugTests(unittest.TestCase):
    def test_simple_title(self):
        self.assertEqual(slugify("Hello World"), "hello-world")

    def test_extra_spaces(self):
        self.assertEqual(slugify("  Big   Day "), "big-day")

    def test_single_word(self):
        self.assertEqual(slugify("One"), "one")


if __name__ == "__main__":
    unittest.main()
''',
        },
        "hand_fix": None,
    },
    {
        "name": "aliased_import",
        "kind": "aliased module import",
        "breaks": (
            "the test imports billing.fees as pricing_rules; a parser that "
            "matches import names to file names looks for pricing_rules.py and "
            "misses billing/fees.py."
        ),
        "prompt": PROMPT,
        "defect": "late_fee takes 10 percent instead of 5 percent.",
        "failing_test": "tests.test_fees.FeeTests.test_standard_late_fee",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_fees", "-q"],
        "function": {"module": "billing.fees", "name": "late_fee"},
        "fresh_inputs": [
            {"args": [100], "expected": 5},
            {"args": [81], "expected": 4},
            {"args": [20], "expected": 1},
            {"args": [0], "expected": 0},
        ],
        "files": {
            "README.md": "# Billing Fees\n\nLate fee helpers. A late fee is 5 percent rounded down.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_fees -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_fees", "-q"]}) + "\n",
            "billing/__init__.py": '"""Billing helpers."""\n',
            "billing/fees.py": '''"""Late fee helpers."""


def late_fee(amount):
    """Return a 5 percent late fee in cents, rounded down."""
    return amount * 10 // 100
''',
            "tests/__init__.py": "",
            "tests/test_fees.py": '''import unittest

import billing.fees as pricing_rules


class FeeTests(unittest.TestCase):
    def test_zero_amount_has_no_fee(self):
        self.assertEqual(pricing_rules.late_fee(0), 0)

    def test_small_amount_has_no_fee(self):
        self.assertEqual(pricing_rules.late_fee(9), 0)

    def test_standard_late_fee(self):
        self.assertEqual(pricing_rules.late_fee(100), 5)


if __name__ == "__main__":
    unittest.main()
''',
        },
        "hand_fix": (
            "billing/fees.py",
            "    return amount * 10 // 100",
            "    return amount * 5 // 100",
        ),
    },
]

FRESH_SCRIPT = r'''
import importlib
import json
import sys

spec = json.loads(sys.stdin.read())
sys.path.insert(0, sys.argv[1])
module = importlib.import_module(spec["module"])
function = getattr(module, spec["name"])
results = []
for index, case in enumerate(spec["cases"]):
    raises = case.get("raises")
    try:
        got = function(*case.get("args", []), **case.get("kwargs", {}))
        if raises:
            results.append({"index": index, "ok": False, "got": got,
                            "error": "no exception; expected " + raises})
        else:
            ok = json.dumps(got, sort_keys=True) == json.dumps(case["expected"], sort_keys=True)
            results.append({"index": index, "ok": ok, "got": got, "error": None})
    except Exception as exc:
        if raises and type(exc).__name__ == raises:
            results.append({"index": index, "ok": True, "got": None, "error": None})
        else:
            results.append({"index": index, "ok": False, "got": None,
                            "error": type(exc).__name__ + ": " + str(exc)})
print(json.dumps(results, sort_keys=True))
'''


def env_with_pytest() -> dict:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if PYTEST_VENDOR.is_dir():
        old = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = str(PYTEST_VENDOR) + (os.pathsep + old if old else "")
    return env


def run(cmd, *, cwd, env=None, input_text=None, timeout=60):
    return subprocess.run(
        cmd, cwd=cwd, text=True, input=input_text, capture_output=True,
        timeout=timeout, check=False, env=env,
    )


def write_repo_files(base: Path, files: dict) -> None:
    base.mkdir(parents=True, exist_ok=True)
    for rel, text in files.items():
        path = base / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def run_fresh(root: Path, record: dict, env: dict) -> list[dict]:
    payload = {
        "module": record["function"]["module"],
        "name": record["function"]["name"],
        "cases": record["fresh_inputs"],
    }
    proc = run(
        ["python3", "-B", "-c", FRESH_SCRIPT, str(root)],
        cwd=root, env=env, input_text=json.dumps(payload), timeout=60,
    )
    if proc.returncode != 0:
        raise RuntimeError("fresh input process failed: " + proc.stderr.strip())
    return json.loads(proc.stdout)


def parse_tests(output: str) -> dict:
    ran = re.search(r"(?m)^Ran (\d+) tests? in [0-9.]+s", output)
    ok = bool(re.search(r"(?m)^OK[ \t]*\r?$", output))
    if ran:
        summary = re.search(r"(?m)^FAILED(?: \(([^)\n]*)\))?[ \t]*\r?$", output)
        counts = dict(re.findall(r"([a-z]+)=(\d+)", summary.group(1) or "")) if summary else {}
        failures = int(counts.get("failures", 0))
        errors = int(counts.get("errors", 0))
        total = int(ran.group(1))
        return {"framework": "unittest", "ran": total, "ok": ok,
                "failures": failures, "errors": errors,
                "bad": failures + errors, "failed": failures}
    passed = int((re.search(r"(\d+) passed", output) or type("M", (), {"group": lambda self, n: "0"})()).group(1))
    failed = int((re.search(r"(\d+) failed", output) or type("M", (), {"group": lambda self, n: "0"})()).group(1))
    errors = int((re.search(r"(\d+) errors?", output) or type("M", (), {"group": lambda self, n: "0"})()).group(1))
    total = passed + failed + errors
    return {"framework": "pytest", "ran": total, "ok": (failed + errors == 0 and passed > 0),
            "failures": failed, "errors": errors, "bad": failed + errors, "failed": failed}


def make_git_repo(source: Path, dest: Path, env: dict) -> None:
    shutil.copytree(source, dest, ignore=shutil.ignore_patterns("__pycache__"))
    for cmd in (
        ["git", "init", "-q"],
        ["git", "add", "."],
        ["git", "-c", "user.name=Holdout Owner",
         "-c", "user.email=owner@example.invalid", "commit", "-qm", "holdout base"],
    ):
        proc = run(cmd, cwd=dest, env=env, timeout=60)
        if proc.returncode != 0:
            raise RuntimeError("git setup failed: " + proc.stderr.strip())


def main() -> int:
    env = env_with_pytest()
    for directory in (REPOS, SOURCES, HAND_DIFFS, EVIDENCE):
        shutil.rmtree(directory, ignore_errors=True)
        directory.mkdir(parents=True, exist_ok=True)

    records = []
    for definition in REPOS_DEF:
        name = definition["name"]
        print(f"building {name} ...")
        source_copy = SOURCES / name
        write_repo_files(source_copy, definition["files"])
        repo = REPOS / name
        make_git_repo(source_copy, repo, env)
        commit = run(["git", "rev-parse", "HEAD"], cwd=repo, env=env).stdout.strip()

        command = definition["test_command"]
        base_proc = run(command, cwd=repo, env=env, timeout=60)
        base_output = base_proc.stdout + base_proc.stderr
        (EVIDENCE / f"{name}_base_tests.txt").write_text(base_output, encoding="utf-8")
        base_parsed = parse_tests(base_output)
        expect_all_pass = bool(definition.get("expect_all_pass"))

        if expect_all_pass:
            if base_proc.returncode != 0 or not base_parsed["ok"] or base_parsed["bad"] != 0:
                raise RuntimeError(f"{name}: base all-pass repo did not pass: {base_parsed}")
        else:
            if base_proc.returncode == 0 or base_parsed["ok"] or base_parsed["bad"] != 1:
                raise RuntimeError(f"{name}: base did not fail exactly one test: {base_parsed}; {base_output}")

        base_fresh = run_fresh(repo, definition, env)
        (EVIDENCE / f"{name}_base_fresh.json").write_text(
            json.dumps(base_fresh, indent=2) + "\n", encoding="utf-8")
        base_fresh_all = all(item["ok"] for item in base_fresh)
        if expect_all_pass and not base_fresh_all:
            raise RuntimeError(f"{name}: base fresh inputs did not all pass: {base_fresh}")
        if not expect_all_pass and base_fresh_all:
            raise RuntimeError(f"{name}: base fresh inputs unexpectedly all passed: {base_fresh}")

        hand_fix_diff = None
        fixed_parsed = None
        hand_fix = definition["hand_fix"]
        if hand_fix is not None:
            rel, old, new = hand_fix
            target_path = repo / rel
            text = target_path.read_text(encoding="utf-8")
            if text.count(old) != 1:
                raise RuntimeError(f"{name}: replacement text occurs {text.count(old)} times in {rel}")
            fixed_dir = EVIDENCE / f"{name}_fixed_work"
            shutil.rmtree(fixed_dir, ignore_errors=True)
            shutil.copytree(repo, fixed_dir, ignore=shutil.ignore_patterns("__pycache__"))
            fixed_path = fixed_dir / rel
            fixed_path.write_text(text.replace(old, new, 1), encoding="utf-8")
            diff_proc = run(["git", "diff", "--no-ext-diff", "--", rel], cwd=fixed_dir, env=env)
            if diff_proc.returncode != 0 or not diff_proc.stdout.strip():
                raise RuntimeError(f"{name}: could not create hand diff: {diff_proc.stderr}")
            hand_fix_diff = diff_proc.stdout
            (HAND_DIFFS / f"{name}.diff").write_text(hand_fix_diff, encoding="utf-8")

            fixed_proc = run(command, cwd=fixed_dir, env=env, timeout=60)
            fixed_output = fixed_proc.stdout + fixed_proc.stderr
            (EVIDENCE / f"{name}_fixed_tests.txt").write_text(fixed_output, encoding="utf-8")
            fixed_parsed = parse_tests(fixed_output)
            if fixed_proc.returncode != 0 or not fixed_parsed["ok"] or fixed_parsed["bad"] != 0:
                raise RuntimeError(f"{name}: hand fix did not pass tests: {fixed_parsed}; {fixed_output}")
            if fixed_parsed["ran"] != base_parsed["ran"]:
                raise RuntimeError(f"{name}: hand fix changed test count: {base_parsed} -> {fixed_parsed}")
            fixed_fresh = run_fresh(fixed_dir, definition, env)
            (EVIDENCE / f"{name}_fixed_fresh.json").write_text(
                json.dumps(fixed_fresh, indent=2) + "\n", encoding="utf-8")
            if not all(item["ok"] for item in fixed_fresh):
                raise RuntimeError(f"{name}: hand fix failed fresh inputs: {fixed_fresh}")
            shutil.rmtree(fixed_dir, ignore_errors=True)

        # The source snapshot must stay at base, with no git metadata.
        shutil.rmtree(source_copy / ".git", ignore_errors=True)

        record = {
            "name": name,
            "kind": definition["kind"],
            "breaks": definition["breaks"],
            "base_commit": commit,
            "repo_path": str(repo.relative_to(ROOT)),
            "repo_source_path": str(source_copy.relative_to(ROOT)),
            "test_command": command,
            "prompt": definition["prompt"],
            "defect": definition["defect"],
            "failing_test": definition["failing_test"],
            "expect_all_pass": expect_all_pass,
            "base_test_result": {
                "exit_code": base_proc.returncode,
                "ran": base_parsed["ran"],
                "passed": base_parsed["ran"] - base_parsed["bad"],
                "failed": base_parsed["failed"],
                "errors": base_parsed["errors"],
                "ok": base_parsed["ok"],
            },
            "hand_fix_diff_path": (
                str((HAND_DIFFS / f"{name}.diff").relative_to(ROOT)) if hand_fix_diff else None
            ),
            "hand_fix_diff": hand_fix_diff,
            "fixed_test_result": (
                {
                    "exit_code": 0,
                    "ran": fixed_parsed["ran"],
                    "ok": True,
                } if fixed_parsed else None
            ),
            "function": definition["function"],
            "fresh_inputs": definition["fresh_inputs"],
            "fresh_validation": {
                "base_all_passed": base_fresh_all,
                "fixed_all_passed": True,
            },
        }
        records.append(record)

    document = {
        "schema": "naroth-discovery-holdout-v1",
        "tier": "rubustness",
        "round": 117,
        "created": "2026-12-25",
        "target_branch": "work/laptop-coding-cli",
        "baseline_target_commit": "ee22cdb813225f2d5ed9bba032f8f4f10f01a742",
        "runner": "audit_holdouts/discovery_holdout_r117_rubustness_run.py",
        "runner_command": "python3 audit_holdouts/discovery_holdout_r117_rubustness_run.py <naroth-worktree>",
        "repo_count": len(records),
        "prompt": PROMPT,
        "repos": records,
    }
    JSON_PATH.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {JSON_PATH} with {len(records)} repos")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
