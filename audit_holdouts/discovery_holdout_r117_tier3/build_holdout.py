#!/usr/bin/env python3
"""Build and validate tier 3 of the hidden discovery holdout for round 117.

Creates six new small real Python repos (kept at base, unfixed), verifies each
base repo fails exactly one test, writes a hand fix diff, verifies the hand
fix passes the repo tests and the fresh inputs, and writes the holdout JSON.

Tier 3 covers defects the CLI worker has not seen before:
  * a defect behind a helper the failing test calls twice,
  * a defect in a default argument,
  * a defect that only shows on empty input,
  * a defect in a comparison with a boundary value,
  * a defect in a dict key,
  * a defect that needs two source edits.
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
OUT = ROOT / "audit_holdouts" / "discovery_holdout_r117_tier3"
REPOS = OUT / "repos"
SOURCES = OUT / "repo_sources"
HAND_DIFFS = OUT / "hand_diffs"
EVIDENCE = OUT / "evidence"
JSON_PATH = ROOT / "audit_holdouts" / "discovery_holdout_r117_tier3.json"
PROMPT = "One test fails. Fix the code."

REPOS_DEF = [
    {
        "name": "two_calls",
        "kind": "defect behind a helper called twice",
        "difficulty": "the failing test calls item_label twice; the defect is in the pluralize helper behind it",
        "prompt": PROMPT,
        "defect": "pluralize returns the singular unit when count != 1 and plural when count == 1.",
        "failing_test": "tests.test_items.ItemTests.test_two_labels",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_items", "-q"],
        "function": {"module": "labels.items", "name": "item_label"},
        "fresh_inputs": [
            {"args": [3, "item"], "expected": "3 items"},
            {"args": [1, "item"], "expected": "1 item"},
            {"args": [0, "item"], "expected": "0 items"},
            {"args": [5, "widget"], "expected": "5 widgets"},
        ],
        "files": {
            "README.md": "# Item Labels\n\nSmall item label helpers. A label is the count and plural unit, such as `3 items`.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_items -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_items", "-q"]}) + "\n",
            "labels/__init__.py": '"""Item label helpers."""\n',
            "labels/plural.py": '''"""Plural helpers."""


def pluralize(unit, count):
    """Return the unit word for a count; 1 is singular, all other counts are plural."""
    return unit if count != 1 else unit + "s"
''',
            "labels/items.py": '''"""Item label helpers."""

from labels.plural import pluralize


def item_label(count, unit):
    """Return a label like '3 items' or '1 item'."""
    return f"{count} {pluralize(unit, count)}"


def item_code(unit):
    """Return a short code for a unit name."""
    return unit.upper()[:3]
''',
            "tests/__init__.py": "",
            "tests/test_items.py": '''import unittest

from labels.items import item_code, item_label


class ItemTests(unittest.TestCase):
    def test_two_labels(self):
        self.assertEqual(
            [item_label(3, "item"), item_label(1, "item")],
            ["3 items", "1 item"],
        )

    def test_item_code(self):
        self.assertEqual(item_code("widget"), "WID")

    def test_single_label_shape(self):
        self.assertEqual(item_label(1, "item").split()[0], "1")


if __name__ == "__main__":
    unittest.main()
''',
        },
        "hand_fixes": [
            ("labels/plural.py", "    return unit if count != 1 else unit + \"s\"",
             "    return unit if count == 1 else unit + \"s\""),
        ],
    },
    {
        "name": "default_delay",
        "kind": "defect in a default argument",
        "difficulty": "the documented default base delay is 5 seconds, but the function signature uses 1",
        "prompt": PROMPT,
        "defect": "wait_seconds has base_seconds=1 instead of the documented default 5.",
        "failing_test": "tests.test_delay.DelayTests.test_default_base",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_delay", "-q"],
        "function": {"module": "scheduler.delay", "name": "wait_seconds"},
        "fresh_inputs": [
            {"args": [0], "expected": 5},
            {"args": [1], "expected": 10},
            {"args": [2], "kwargs": {"base_seconds": 3}, "expected": 12},
            {"args": [3], "expected": 40},
        ],
        "files": {
            "README.md": "# Retry Delay\n\nRetry delay helper. The default base delay is 5 seconds and doubles each attempt.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_delay -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_delay", "-q"]}) + "\n",
            "scheduler/__init__.py": '"""Retry helpers."""\n',
            "scheduler/delay.py": '''"""Retry delay helpers."""


def wait_seconds(attempt, base_seconds=1):
    """Return wait seconds for a zero-based attempt; default base is 5 seconds."""
    return base_seconds * (2 ** attempt)


def describe(attempt):
    """Return a short description text."""
    return f"attempt {attempt}"
''',
            "tests/__init__.py": "",
            "tests/test_delay.py": '''import unittest

from scheduler.delay import describe, wait_seconds


class DelayTests(unittest.TestCase):
    def test_default_base(self):
        self.assertEqual(wait_seconds(2), 20)

    def test_custom_base(self):
        self.assertEqual(wait_seconds(2, 3), 12)

    def test_first_attempt_custom(self):
        self.assertEqual(wait_seconds(0, 4), 4)

    def test_describe(self):
        self.assertEqual(describe(2), "attempt 2")


if __name__ == "__main__":
    unittest.main()
''',
        },
        "hand_fixes": [
            ("scheduler/delay.py", "def wait_seconds(attempt, base_seconds=1):",
             "def wait_seconds(attempt, base_seconds=5):"),
        ],
    },
    {
        "name": "empty_input",
        "kind": "defect that only shows on empty input",
        "difficulty": "average raises on an empty list although the docstring says it returns 0",
        "prompt": PROMPT,
        "defect": "average raises ValueError for an empty list instead of returning 0.",
        "failing_test": "tests.test_stats.StatsTests.test_average_empty",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_stats", "-q"],
        "function": {"module": "stats.aggregate", "name": "average"},
        "fresh_inputs": [
            {"args": [[]], "expected": 0},
            {"args": [[2, 4]], "expected": 3.0},
            {"args": [[10, 20, 30]], "expected": 20.0},
            {"args": [[7]], "expected": 7.0},
        ],
        "files": {
            "README.md": "# Stats Aggregate\n\nSmall statistics helpers. The average of an empty list is 0.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_stats -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_stats", "-q"]}) + "\n",
            "stats/__init__.py": '"""Stats helpers."""\n',
            "stats/aggregate.py": '''"""Small statistics helpers."""


def average(values):
    """Return the average of values, or 0 for an empty list."""
    if not values:
        raise ValueError("values must not be empty")
    return sum(values) / len(values)


def spread(values):
    """Return the difference between max and min, or 0 when empty."""
    if not values:
        return 0
    return max(values) - min(values)
''',
            "tests/__init__.py": "",
            "tests/test_stats.py": '''import unittest

from stats.aggregate import average, spread


class StatsTests(unittest.TestCase):
    def test_average_empty(self):
        self.assertEqual(average([]), 0)

    def test_average_values(self):
        self.assertEqual(average([2, 4]), 3)

    def test_average_single(self):
        self.assertEqual(average([5]), 5)

    def test_spread(self):
        self.assertEqual(spread([1, 4, 9]), 8)


if __name__ == "__main__":
    unittest.main()
''',
        },
        "hand_fixes": [
            ("stats/aggregate.py",
             '    if not values:\n        raise ValueError("values must not be empty")',
             "    if not values:\n        return 0"),
        ],
    },
    {
        "name": "boundary_limit",
        "kind": "defect in a comparison at a boundary",
        "difficulty": "the docstring says the limit is inclusive, but the comparison is strict less-than",
        "prompt": PROMPT,
        "defect": "is_within uses hours < limit instead of hours <= limit, so hours == limit is rejected.",
        "failing_test": "tests.test_window.WindowTests.test_at_limit_allowed",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_window", "-q"],
        "function": {"module": "limits.window", "name": "is_within"},
        "fresh_inputs": [
            {"args": [8], "expected": True},
            {"args": [7], "expected": True},
            {"args": [9], "expected": False},
            {"args": [8, 8], "expected": True},
            {"args": [0, 0], "expected": True},
        ],
        "files": {
            "README.md": "# Opening Limits\n\nOpening hour helpers. A value is allowed when it is at most the limit.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_window -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_window", "-q"]}) + "\n",
            "limits/__init__.py": '"""Limit helpers."""\n',
            "limits/window.py": '''"""Opening hour helpers."""

DEFAULT_LIMIT = 8


def is_within(hours, limit=DEFAULT_LIMIT):
    """Return True when hours is at most limit (the limit is inclusive)."""
    return hours < limit


def describe(hours):
    """Return a short text summary."""
    return f"{hours}h"
''',
            "tests/__init__.py": "",
            "tests/test_window.py": '''import unittest

from limits.window import describe, is_within


class WindowTests(unittest.TestCase):
    def test_at_limit_allowed(self):
        self.assertEqual(is_within(8, 8), True)

    def test_below_limit_allowed(self):
        self.assertTrue(is_within(7, 8))

    def test_above_limit_blocked(self):
        self.assertFalse(is_within(9, 8))

    def test_default_limit(self):
        self.assertTrue(is_within(7))

    def test_describe(self):
        self.assertEqual(describe(8), "8h")


if __name__ == "__main__":
    unittest.main()
''',
        },
        "hand_fixes": [
            ("limits/window.py", "    return hours < limit", "    return hours <= limit"),
        ],
    },
    {
        "name": "dict_key",
        "kind": "defect in a dict key",
        "difficulty": "stock_total reads the key 'storage' instead of the documented key 'store'",
        "prompt": PROMPT,
        "defect": "stock_total reads record.get('storage', 0) instead of record.get('store', 0).",
        "failing_test": "tests.test_summary.SummaryTests.test_total_with_store",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_summary", "-q"],
        "function": {"module": "inventory.summary", "name": "stock_total"},
        "fresh_inputs": [
            {"args": [{"warehouse": 4, "store": 6}], "expected": 10},
            {"args": [{"warehouse": 1, "store": 0}], "expected": 1},
            {"args": [{"warehouse": 0, "store": 3}], "expected": 3},
            {"args": [{"store": 2}], "expected": 2},
        ],
        "files": {
            "README.md": "# Inventory Summary\n\nInventory helpers. A record has warehouse and store unit counts.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_summary -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_summary", "-q"]}) + "\n",
            "inventory/__init__.py": '"""Inventory helpers."""\n',
            "inventory/summary.py": '''"""Inventory summary helpers."""


def stock_total(record):
    """Return total units from a record with warehouse and store keys."""
    return record.get("warehouse", 0) + record.get("storage", 0)


def has_stock(record):
    """Return True when the record has any units."""
    return stock_total(record) > 0
''',
            "tests/__init__.py": "",
            "tests/test_summary.py": '''import unittest

from inventory.summary import has_stock, stock_total


class SummaryTests(unittest.TestCase):
    def test_total_with_store(self):
        self.assertEqual(stock_total({"warehouse": 4, "store": 6}), 10)

    def test_warehouse_only(self):
        self.assertEqual(stock_total({"warehouse": 5}), 5)

    def test_empty(self):
        self.assertEqual(stock_total({}), 0)

    def test_has_stock_warehouse(self):
        self.assertTrue(has_stock({"warehouse": 1}))


if __name__ == "__main__":
    unittest.main()
''',
        },
        "hand_fixes": [
            ("inventory/summary.py", 'record.get("storage", 0)', 'record.get("store", 0)'),
        ],
    },
    {
        "name": "two_edits",
        "kind": "defect that needs two source edits",
        "difficulty": "fixing the failing test needs both parse_price to use 100 cents per dollar and discounted_total to subtract the discount",
        "prompt": PROMPT,
        "defect": "parse_price multiplies by 10 instead of 100, and discounted_total adds the discount percent instead of subtracting it.",
        "failing_test": "tests.test_pricing.PricingTests.test_discounted_total",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_pricing", "-q"],
        "function": {"module": "pricing.discount", "name": "discounted_total"},
        "fresh_inputs": [
            {"args": ["$50", 20], "expected": 4000},
            {"args": ["$100", 10], "expected": 9000},
            {"args": ["$0", 50], "expected": 0},
            {"args": ["$25", 0], "expected": 2500},
        ],
        "files": {
            "README.md": "# Pricing Discount\n\nPrice helpers. Dollar text such as `$50` becomes cents, and a percent discount is subtracted.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_pricing -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_pricing", "-q"]}) + "\n",
            "pricing/__init__.py": '"""Pricing helpers."""\n',
            "pricing/parse.py": '''"""Price text parsing helpers."""


def parse_price(text):
    """Return cents from a dollar text such as '$12'."""
    return int(text.lstrip("$")) * 10
''',
            "pricing/discount.py": '''"""Discount helpers."""

from pricing.parse import parse_price


def discounted_total(price_text, percent):
    """Return total cents after a percent discount."""
    return parse_price(price_text) + parse_price(price_text) * percent // 100


def label(price_text):
    """Return a display label for the price text."""
    return f"price {price_text}"
''',
            "tests/__init__.py": "",
            "tests/test_pricing.py": '''import unittest

from pricing.discount import discounted_total, label
from pricing.parse import parse_price


class PricingTests(unittest.TestCase):
    def test_discounted_total(self):
        self.assertEqual(discounted_total("$50", 20), 4000)

    def test_zero_price(self):
        self.assertEqual(parse_price("$0"), 0)

    def test_zero_discounted(self):
        self.assertEqual(discounted_total("$0", 50), 0)

    def test_label(self):
        self.assertEqual(label("$5"), "price $5")


if __name__ == "__main__":
    unittest.main()
''',
        },
        "hand_fixes": [
            ("pricing/parse.py", '    return int(text.lstrip("$")) * 10',
             '    return int(text.lstrip("$")) * 100'),
            ("pricing/discount.py",
             "    return parse_price(price_text) + parse_price(price_text) * percent // 100",
             "    return parse_price(price_text) - parse_price(price_text) * percent // 100"),
        ],
    },
]


def run(cmd, *, cwd, env=None, input_text=None, timeout=60):
    return subprocess.run(
        cmd, cwd=cwd, text=True, input=input_text, capture_output=True,
        timeout=timeout, check=False, env=env,
    )


def write_repo_files(root: Path, files: dict):
    root.mkdir(parents=True, exist_ok=True)
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def git_init_commit(root: Path, message: str) -> str:
    run(["git", "init", "-q"], cwd=root)
    run(["git", "add", "."], cwd=root)
    proc = run(
        ["git", "-c", "user.name=Holdout Owner", "-c", "user.email=owner@example.invalid",
         "commit", "-qm", message],
        cwd=root,
    )
    if proc.returncode != 0:
        raise RuntimeError("git commit failed: " + proc.stderr)
    head = run(["git", "rev-parse", "HEAD"], cwd=root)
    if head.returncode != 0:
        raise RuntimeError("git rev-parse failed: " + head.stderr)
    return head.stdout.strip()


_UNITTEST_RAN = re.compile(r"(?m)^Ran (\d+) tests? in [0-9.]+s")
_UNITTEST_SUMMARY = re.compile(r"(?m)^(OK|FAILED)(?: \(([^)\n]*)\))?[ \t]*\r?$")


def parse_test_output(output: str) -> dict:
    ran = _UNITTEST_RAN.search(output)
    summary = _UNITTEST_SUMMARY.search(output)
    total_bad = None
    detail = ""
    if summary:
        detail = summary.group(2) or ""
        counts = dict(re.findall(r"([a-z]+)=(\d+)", detail))
        total_bad = sum(int(v) for k, v in counts.items() if k in ("failures", "errors"))
    return {
        "ran": int(ran.group(1)) if ran else None,
        "ok": bool(summary and summary.group(1) == "OK"),
        "detail": detail,
        "bad": total_bad,
    }


def run_repo_tests(root: Path, argv: list[str], env: dict):
    proc = run(argv, cwd=root, env=env, timeout=60)
    output = proc.stdout + proc.stderr
    parsed = parse_test_output(output)
    return proc.returncode, output, parsed


FRESH_SCRIPT = r'''
import importlib
import json
import sys

spec = json.loads(sys.stdin.read())
sys.path.insert(0, sys.argv[1])
module = importlib.import_module(spec["module"])
function = getattr(module, spec["name"])
results = []
for case in spec["cases"]:
    try:
        got = function(*case.get("args", []), **case.get("kwargs", {}))
        ok = json.dumps(got, sort_keys=True) == json.dumps(case["expected"], sort_keys=True)
        results.append({"ok": ok, "got": got, "error": None})
    except Exception as exc:
        results.append({"ok": False, "got": None, "error": type(exc).__name__ + ": " + str(exc)})
print(json.dumps(results, sort_keys=True))
'''


def run_fresh_inputs(root: Path, function: dict, cases: list[dict], env: dict) -> list[dict]:
    payload = {
        "module": function["module"],
        "name": function["name"],
        "cases": [
            {"args": case.get("args", []), "kwargs": case.get("kwargs", {}),
             "expected": case["expected"]}
            for case in cases
        ],
    }
    proc = run(["python3", "-B", "-c", FRESH_SCRIPT, str(root)], cwd=root, env=env,
               input_text=json.dumps(payload), timeout=60)
    if proc.returncode != 0:
        raise RuntimeError("fresh input runner failed: " + proc.stderr)
    return json.loads(proc.stdout)


def clean_env() -> dict:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def main() -> int:
    for path in (REPOS, SOURCES, HAND_DIFFS, EVIDENCE):
        if path.exists():
            shutil.rmtree(path)
        path.mkdir(parents=True, exist_ok=True)
    env = clean_env()
    records = []
    with tempfile.TemporaryDirectory(prefix="holdout-r117-tier3-build-") as tmp:
        tmp_root = Path(tmp)
        for spec in REPOS_DEF:
            name = spec["name"]
            repo = REPOS / name
            write_repo_files(repo, spec["files"])
            base_commit = git_init_commit(repo, f"Initial {spec['name']}")

            base_rc, base_out, base_parsed = run_repo_tests(repo, spec["test_command"], env)
            (EVIDENCE / f"{name}_base.txt").write_text(base_out, encoding="utf-8")
            if base_rc == 0 or base_parsed["ok"] or base_parsed["bad"] != 1 or (base_parsed["ran"] or 0) < 2:
                raise RuntimeError(
                    f"{name}: base test check failed: rc={base_rc} parsed={base_parsed}\n{base_out}"
                )
            status = run(["git", "status", "--porcelain"], cwd=repo)
            if status.stdout.strip():
                raise RuntimeError(f"{name}: repo is not clean after base tests: {status.stdout}")

            hand = tmp_root / name / "hand"
            shutil.copytree(repo, hand)
            for rel, old, new in spec["hand_fixes"]:
                target = hand / rel
                text = target.read_text(encoding="utf-8")
                if text.count(old) != 1:
                    raise RuntimeError(f"{name}: hand fix old text does not occur exactly once in {rel}")
                target.write_text(text.replace(old, new, 1), encoding="utf-8")
            diff_proc = run(["git", "diff"], cwd=hand)
            if diff_proc.returncode != 0 or not diff_proc.stdout.strip():
                raise RuntimeError(f"{name}: could not produce hand fix diff: {diff_proc.stderr}")
            diff_text = diff_proc.stdout
            diff_path = HAND_DIFFS / f"{name}.diff"
            diff_path.write_text(diff_text, encoding="utf-8")

            fixed = tmp_root / name / "fixed"
            shutil.copytree(repo, fixed)
            apply_check = run(["git", "apply", "--check", str(diff_path)], cwd=fixed)
            if apply_check.returncode != 0:
                raise RuntimeError(f"{name}: hand diff does not apply: {apply_check.stderr}")
            apply_proc = run(["git", "apply", str(diff_path)], cwd=fixed)
            if apply_proc.returncode != 0:
                raise RuntimeError(f"{name}: git apply failed: {apply_proc.stderr}")

            fixed_rc, fixed_out, fixed_parsed = run_repo_tests(fixed, spec["test_command"], env)
            (EVIDENCE / f"{name}_fixed.txt").write_text(fixed_out, encoding="utf-8")
            if fixed_rc != 0 or not fixed_parsed["ok"] or fixed_parsed["ran"] != base_parsed["ran"]:
                raise RuntimeError(
                    f"{name}: fixed test check failed: rc={fixed_rc} parsed={fixed_parsed}\n{fixed_out}"
                )

            base_fresh = run_fresh_inputs(repo, spec["function"], spec["fresh_inputs"], env)
            fixed_fresh = run_fresh_inputs(fixed, spec["function"], spec["fresh_inputs"], env)
            (EVIDENCE / f"{name}_base_fresh.json").write_text(
                json.dumps(base_fresh, indent=2) + "\n", encoding="utf-8")
            (EVIDENCE / f"{name}_fixed_fresh.json").write_text(
                json.dumps(fixed_fresh, indent=2) + "\n", encoding="utf-8")
            if not all(item["ok"] for item in fixed_fresh):
                raise RuntimeError(f"{name}: fresh inputs failed on fixed copy: {fixed_fresh}")
            if all(item["ok"] for item in base_fresh):
                raise RuntimeError(f"{name}: fresh inputs also pass at base; holdout is weak")

            source_dest = SOURCES / name
            shutil.copytree(repo, source_dest, ignore=shutil.ignore_patterns(".git", "__pycache__"))

            records.append({
                "name": name,
                "kind": spec["kind"],
                "difficulty": spec["difficulty"],
                "base_commit": base_commit,
                "repo_path": f"audit_holdouts/discovery_holdout_r117_tier3/repos/{name}",
                "repo_source_path": f"audit_holdouts/discovery_holdout_r117_tier3/repo_sources/{name}",
                "test_command": spec["test_command"],
                "prompt": spec["prompt"],
                "defect": spec["defect"],
                "failing_test": spec["failing_test"],
                "base_test_result": {
                    "exit_code": base_rc,
                    "ran": base_parsed["ran"],
                    "failures_or_errors": base_parsed["bad"],
                    "detail": base_parsed["detail"],
                },
                "hand_fix_diff_path": f"audit_holdouts/discovery_holdout_r117_tier3/hand_diffs/{name}.diff",
                "hand_fix_diff": diff_text,
                "fixed_test_result": {
                    "exit_code": fixed_rc,
                    "ran": fixed_parsed["ran"],
                    "ok": fixed_parsed["ok"],
                },
                "function": spec["function"],
                "fresh_inputs": [
                    {**({"args": case["args"]} if "args" in case else {}),
                     **({"kwargs": case["kwargs"]} if "kwargs" in case else {}),
                     "expected": case["expected"]}
                    for case in spec["fresh_inputs"]
                ],
                "fresh_validation": {
                    "base_all_passed": all(item["ok"] for item in base_fresh),
                    "fixed_all_passed": all(item["ok"] for item in fixed_fresh),
                },
            })
            print(f"OK {name}: base {base_parsed['ran']} tests, 1 bad; fixed {fixed_parsed['ran']} OK; "
                  f"fresh {sum(1 for item in fixed_fresh if item['ok'])}/{len(fixed_fresh)} fixed, "
                  f"{sum(1 for item in base_fresh if item['ok'])}/{len(base_fresh)} base")

    document = {
        "schema": "naroth-discovery-holdout-v1",
        "tier": 3,
        "round": 117,
        "created": "2026-12-26",
        "target_branch": "work/laptop-coding-cli",
        "baseline_target_commit": "2ba70fac035024998999d413c42c27e06d8024ac",
        "runner": "audit_holdouts/discovery_holdout_score.py",
        "runner_command": "python3 audit_holdouts/discovery_holdout_score.py <head-commit>",
        "repo_count": len(records),
        "kinds": [record["kind"] for record in records],
        "difficulties": [record["difficulty"] for record in records],
        "prompt": PROMPT,
        "repos": records,
    }
    JSON_PATH.write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"WROTE {JSON_PATH} with {len(records)} repos")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
