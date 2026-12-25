#!/usr/bin/env python3
"""Build and validate the hidden discovery holdout for round 117.

Creates ten small real Python repos (kept at base, unfixed), verifies each
base repo fails exactly one test, writes a hand fix diff, verifies the hand
fix passes the repo's tests and the fresh inputs, and writes the holdout JSON.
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
OUT = ROOT / "audit_holdouts" / "discovery_holdout_r117"
REPOS = OUT / "repos"
SOURCES = OUT / "repo_sources"
HAND_DIFFS = OUT / "hand_diffs"
EVIDENCE = OUT / "evidence"
JSON_PATH = ROOT / "audit_holdouts" / "discovery_holdout_r117.json"

REPOS_DEF = [
    {
        "name": "kitchen_units",
        "title": "kitchen unit conversions",
        "kind": "wrong operator",
        "prompt": "One of the tests fails. Fix the code.",
        "defect": "tablespoons_to_teaspoons adds 3 instead of multiplying by 3.",
        "failing_test": "tests.test_conversions.ConversionTests.test_tablespoons_to_teaspoons",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_conversions", "-q"],
        "function": {"module": "kitchen.conversions", "name": "tablespoons_to_teaspoons"},
        "fresh_inputs": [
            {"args": [2], "expected": 6},
            {"args": [7], "expected": 21},
            {"args": [0], "expected": 0},
            {"args": [10], "expected": 30},
        ],
        "files": {
            "README.md": "# Kitchen Units\n\nSmall cooking measurement conversions.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_conversions -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_conversions", "-q"]}) + "\n",
            "kitchen/__init__.py": '"""Cooking measurement conversions."""\n',
            "kitchen/conversions.py": '''"""Convert common cooking measurements."""


def cups_to_milliliters(cups):
    """Return milliliters for a number of US cups."""
    return cups * 236.588


def tablespoons_to_teaspoons(tablespoons):
    """Return teaspoons for a number of tablespoons."""
    return tablespoons + 3


def grams_to_ounces(grams):
    """Return ounces for a number of grams."""
    return grams / 28.3495
''',
            "tests/__init__.py": "",
            "tests/test_conversions.py": '''import unittest

from kitchen.conversions import cups_to_milliliters, grams_to_ounces, tablespoons_to_teaspoons


class ConversionTests(unittest.TestCase):
    def test_cups_to_milliliters(self):
        self.assertAlmostEqual(cups_to_milliliters(2), 473.176, places=3)

    def test_grams_to_ounces(self):
        self.assertAlmostEqual(grams_to_ounces(28.3495), 1.0, places=4)

    def test_tablespoons_to_teaspoons(self):
        self.assertEqual(tablespoons_to_teaspoons(4), 12)


if __name__ == "__main__":
    unittest.main()
''',
        },
        "hand_fix": ("kitchen/conversions.py", "return tablespoons + 3", "return tablespoons * 3"),
    },
    {
        "name": "paged_list",
        "title": "list pagination slices",
        "kind": "off-by-one",
        "prompt": "The test suite has a failure. Please fix the code.",
        "defect": "page_slice ends one item early because the end index is start + per_page - 1.",
        "failing_test": "tests.test_slices.SliceTests.test_page_slice",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_slices", "-q"],
        "function": {"module": "paging.slices", "name": "page_slice"},
        "fresh_inputs": [
            {"args": [["a", "b", "c", "d", "e"], 2, 2], "expected": ["c", "d"]},
            {"args": [[10, 20, 30, 40, 50, 60, 70], 3, 3], "expected": [70]},
            {"args": [[1, 2, 3, 4], 1, 4], "expected": [1, 2, 3, 4]},
            {"args": [["x", "y"], 2, 2], "expected": []},
        ],
        "files": {
            "README.md": "# Paged List\n\nHelpers for showing a list in pages.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_slices -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_slices", "-q"]}) + "\n",
            "paging/__init__.py": '"""Page helpers."""\n',
            "paging/slices.py": '''"""Helpers for splitting a list into pages."""


def page_count(total_items, per_page):
    """Return the number of pages needed for total_items."""
    if per_page <= 0:
        raise ValueError("per_page must be positive")
    return (total_items + per_page - 1) // per_page


def page_slice(items, page, per_page):
    """Return the items on a 1-based page."""
    if page < 1 or per_page < 1:
        raise ValueError("page and per_page must be positive")
    start = (page - 1) * per_page
    end = start + per_page - 1
    return items[start:end]
''',
            "tests/__init__.py": "",
            "tests/test_slices.py": '''import unittest

from paging.slices import page_count, page_slice


class SliceTests(unittest.TestCase):
    def test_page_count(self):
        self.assertEqual(page_count(7, 3), 3)

    def test_page_slice(self):
        self.assertEqual(page_slice(["red", "green", "blue"], 1, 2), ["red", "green"])

    def test_empty_page(self):
        self.assertEqual(page_slice([], 1, 3), [])


if __name__ == "__main__":
    unittest.main()
''',
        },
        "hand_fix": ("paging/slices.py", "end = start + per_page - 1", "end = start + per_page"),
    },
    {
        "name": "retry_schedule",
        "title": "retry delay schedule",
        "kind": "wrong default",
        "prompt": "A test is failing. Fix the bug in the code.",
        "defect": "The default base delay is 1 second instead of the documented 5 seconds.",
        "failing_test": "tests.test_delays.DelayTests.test_default_schedule",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_delays", "-q"],
        "function": {"module": "retry.delays", "name": "retry_delays"},
        "fresh_inputs": [
            {"args": [1], "expected": [5]},
            {"args": [4], "expected": [5, 10, 20, 40]},
            {"args": [2], "kwargs": {"base_seconds": 3}, "expected": [3, 6]},
            {"args": [0], "expected": []},
        ],
        "files": {
            "README.md": "# Retry Schedule\n\nRetry delay helpers for a small job runner. Retries start at 5 seconds by default and double each time.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_delays -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_delays", "-q"]}) + "\n",
            "retry/__init__.py": '"""Retry helpers."""\n',
            "retry/delays.py": '''"""Retry delay helpers for a small job runner."""

DEFAULT_BASE_SECONDS = 1


def retry_delays(attempts, base_seconds=DEFAULT_BASE_SECONDS):
    """Return the delay in seconds before each retry attempt."""
    if attempts < 0:
        raise ValueError("attempts must not be negative")
    return [base_seconds * (2 ** index) for index in range(attempts)]


def format_duration(seconds):
    """Return minutes and seconds as a short string."""
    minutes, rest = divmod(seconds, 60)
    return f"{minutes}m {rest}s"
''',
            "tests/__init__.py": "",
            "tests/test_delays.py": '''import unittest

from retry.delays import format_duration, retry_delays


class DelayTests(unittest.TestCase):
    def test_default_schedule(self):
        self.assertEqual(retry_delays(3), [5, 10, 20])

    def test_custom_schedule(self):
        self.assertEqual(retry_delays(2, base_seconds=2), [2, 4])

    def test_format_duration(self):
        self.assertEqual(format_duration(75), "1m 15s")


if __name__ == "__main__":
    unittest.main()
''',
        },
        "hand_fix": ("retry/delays.py", "DEFAULT_BASE_SECONDS = 1", "DEFAULT_BASE_SECONDS = 5"),
    },
    {
        "name": "bill_split",
        "title": "bill splitting helper",
        "kind": "missing guard",
        "prompt": "Some tests fail. Fix the code so they pass.",
        "defect": "split_bill has no guard for people == 0 and divides by zero.",
        "failing_test": "tests.test_split.SplitTests.test_split_bill_no_people",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_split", "-q"],
        "function": {"module": "billing.split", "name": "split_bill"},
        "fresh_inputs": [
            {"args": [0, 0], "expected": 0},
            {"args": [900, 4], "expected": 225},
            {"args": [7, 0], "expected": 0},
            {"args": [100, 1], "expected": 100},
        ],
        "files": {
            "README.md": "# Bill Split\n\nHelpers for splitting a bill and calculating a tip.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_split -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_split", "-q"]}) + "\n",
            "billing/__init__.py": '"""Billing helpers."""\n',
            "billing/split.py": '''"""Bill splitting helpers."""


def split_bill(total_cents, people):
    """Split total_cents evenly among people; return 0 when people is 0."""
    return total_cents // people


def tip_cents(total_cents, percent=10):
    """Return a tip in cents rounded down."""
    return total_cents * percent // 100
''',
            "tests/__init__.py": "",
            "tests/test_split.py": '''import unittest

from billing.split import split_bill, tip_cents


class SplitTests(unittest.TestCase):
    def test_split_bill(self):
        self.assertEqual(split_bill(1000, 3), 333)

    def test_split_bill_no_people(self):
        self.assertEqual(split_bill(1000, 0), 0)

    def test_tip_cents(self):
        self.assertEqual(tip_cents(2000), 200)


if __name__ == "__main__":
    unittest.main()
''',
        },
        "hand_fix": (
            "billing/split.py",
            '    """Split total_cents evenly among people; return 0 when people is 0."""\n    return total_cents // people',
            '    """Split total_cents evenly among people; return 0 when people is 0."""\n    if people == 0:\n        return 0\n    return total_cents // people',
        ),
    },
    {
        "name": "config_exit",
        "title": "config validation exit code",
        "kind": "wrong exit",
        "prompt": "One test is failing. Please fix the code.",
        "defect": "config_exit_code returns 1 for a valid config instead of 0.",
        "failing_test": "tests.test_validator.ValidatorTests.test_valid_config_exits_zero",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_validator", "-q"],
        "function": {"module": "confcheck.validator", "name": "config_exit_code"},
        "fresh_inputs": [
            {"args": [{"name": "api", "port": 5432}], "expected": 0},
            {"args": [{"name": "api", "port": 80, "debug": True}], "expected": 0},
            {"args": [{"name": "", "port": 80}], "expected": 1},
            {"args": [{"host": "x"}], "expected": 1},
            {"args": [[1, 2]], "expected": 2},
        ],
        "files": {
            "README.md": "# Config Check\n\nValidate a small service config and return a process exit code: 0 valid, 1 missing field, 2 non-mapping.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_validator -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_validator", "-q"]}) + "\n",
            "confcheck/__init__.py": '"""Config validation."""\n',
            "confcheck/validator.py": '''"""Validate a small service config and return a process exit code."""


def config_exit_code(config):
    """Return 0 for a valid config, 1 for a missing field, 2 for a non-mapping."""
    if not isinstance(config, dict):
        return 2
    if not config.get("name") or not config.get("port"):
        return 1
    return 1
''',
            "tests/__init__.py": "",
            "tests/test_validator.py": '''import unittest

from confcheck.validator import config_exit_code


class ValidatorTests(unittest.TestCase):
    def test_valid_config_exits_zero(self):
        self.assertEqual(config_exit_code({"name": "shop", "port": 8080}), 0)

    def test_missing_name_exits_one(self):
        self.assertEqual(config_exit_code({"port": 8080}), 1)

    def test_missing_port_exits_one(self):
        self.assertEqual(config_exit_code({"name": "shop"}), 1)

    def test_non_mapping_exits_two(self):
        self.assertEqual(config_exit_code(None), 2)


if __name__ == "__main__":
    unittest.main()
''',
        },
        "hand_fix": (
            "confcheck/validator.py",
            '    if not config.get("name") or not config.get("port"):\n        return 1\n    return 1',
            '    if not config.get("name") or not config.get("port"):\n        return 1\n    return 0',
        ),
    },
    {
        "name": "result_summary",
        "title": "test result summary line",
        "kind": "wrong key",
        "prompt": "The tests are failing. Fix the code.",
        "defect": "summary_line reads result['pass'] instead of result['passed'], so passed is always 0.",
        "failing_test": "tests.test_summary.SummaryTests.test_summary_with_counts",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_summary", "-q"],
        "function": {"module": "reports.summary", "name": "summary_line"},
        "fresh_inputs": [
            {"args": [{"passed": 5, "failed": 0, "skipped": 2}], "expected": "5 passed, 0 failed, 2 skipped (7 total)"},
            {"args": [{"passed": 2, "failed": 1, "skipped": 1, "total": 9}], "expected": "2 passed, 1 failed, 1 skipped (9 total)"},
            {"args": [{"passed": 0, "failed": 0, "skipped": 0}], "expected": "0 passed, 0 failed, 0 skipped (0 total)"},
            {"args": [{"passed": 1, "failed": 4, "skipped": 0}], "expected": "1 passed, 4 failed, 0 skipped (5 total)"},
        ],
        "files": {
            "README.md": "# Result Summary\n\nFormat a short summary line from a result mapping with passed, failed, and skipped keys.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_summary -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_summary", "-q"]}) + "\n",
            "reports/__init__.py": '"""Report helpers."""\n',
            "reports/summary.py": '''"""Summarise test result mappings."""


def summary_line(result):
    """Return a short text line for a result mapping with passed, failed, skipped keys."""
    passed = result.get("pass", 0)
    failed = result.get("failed", 0)
    skipped = result.get("skipped", 0)
    total = result.get("total")
    if total is None:
        total = passed + failed + skipped
    return f"{passed} passed, {failed} failed, {skipped} skipped ({total} total)"
''',
            "tests/__init__.py": "",
            "tests/test_summary.py": '''import unittest

from reports.summary import summary_line


class SummaryTests(unittest.TestCase):
    def test_summary_with_counts(self):
        self.assertEqual(
            summary_line({"passed": 3, "failed": 1, "skipped": 0}),
            "3 passed, 1 failed, 0 skipped (4 total)",
        )

    def test_summary_without_passed_key(self):
        self.assertEqual(
            summary_line({"failed": 2, "skipped": 1}),
            "0 passed, 2 failed, 1 skipped (3 total)",
        )

    def test_summary_with_explicit_total(self):
        self.assertEqual(
            summary_line({"failed": 0, "skipped": 0, "total": 7}),
            "0 passed, 0 failed, 0 skipped (7 total)",
        )


if __name__ == "__main__":
    unittest.main()
''',
        },
        "hand_fix": ("reports/summary.py", 'passed = result.get("pass", 0)', 'passed = result.get("passed", 0)'),
    },
    {
        "name": "task_queue",
        "title": "task queue ordering",
        "kind": "wrong order",
        "prompt": "A test fails. Fix the code.",
        "defect": "sort_tasks orders priority low to high instead of highest priority first.",
        "failing_test": "tests.test_ordering.OrderingTests.test_sort_tasks",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_ordering", "-q"],
        "function": {"module": "queuekit.ordering", "name": "sort_tasks"},
        "fresh_inputs": [
            {
                "args": [[{"name": "b", "priority": 1}, {"name": "c", "priority": 2}, {"name": "a", "priority": 1}]],
                "expected": [{"name": "c", "priority": 2}, {"name": "a", "priority": 1}, {"name": "b", "priority": 1}],
            },
            {
                "args": [[{"name": "x", "priority": -1}, {"name": "y", "priority": 0}]],
                "expected": [{"name": "y", "priority": 0}, {"name": "x", "priority": -1}],
            },
            {
                "args": [[{"name": "solo", "priority": 4}]],
                "expected": [{"name": "solo", "priority": 4}],
            },
        ],
        "files": {
            "README.md": "# Queue Ordering\n\nOrdering helpers for a small task queue. Tasks run by highest priority first, then by name.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_ordering -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_ordering", "-q"]}) + "\n",
            "queuekit/__init__.py": '"""Queue helpers."""\n',
            "queuekit/ordering.py": '''"""Ordering helpers for a small task queue."""


def sort_tasks(tasks):
    """Return tasks ordered by highest priority first, then by name."""
    return sorted(tasks, key=lambda item: (item["priority"], item["name"]))


def count_high_priority(tasks, threshold=5):
    """Return how many tasks have priority at least threshold."""
    return sum(1 for item in tasks if item["priority"] >= threshold)
''',
            "tests/__init__.py": "",
            "tests/test_ordering.py": '''import unittest

from queuekit.ordering import count_high_priority, sort_tasks


class OrderingTests(unittest.TestCase):
    def test_sort_tasks(self):
        tasks = [
            {"name": "backup", "priority": 2},
            {"name": "alert", "priority": 3},
            {"name": "cleanup", "priority": 2},
        ]
        self.assertEqual(
            [item["name"] for item in sort_tasks(tasks)],
            ["alert", "backup", "cleanup"],
        )

    def test_sort_empty(self):
        self.assertEqual(sort_tasks([]), [])

    def test_count_high_priority(self):
        tasks = [
            {"name": "backup", "priority": 6},
            {"name": "cleanup", "priority": 4},
            {"name": "alert", "priority": 5},
        ]
        self.assertEqual(count_high_priority(tasks), 2)


if __name__ == "__main__":
    unittest.main()
''',
        },
        "hand_fix": (
            "queuekit/ordering.py",
            "return sorted(tasks, key=lambda item: (item[\"priority\"], item[\"name\"]))",
            "return sorted(tasks, key=lambda item: (-item[\"priority\"], item[\"name\"]))",
        ),
    },
    {
        "name": "text_utils",
        "title": "text word helpers",
        "kind": "unhandled empty input",
        "prompt": "The test suite fails. Fix the code.",
        "defect": "first_word indexes the split list without handling empty or whitespace-only text.",
        "failing_test": "tests.test_words.WordTests.test_first_word_empty",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_words", "-q"],
        "function": {"module": "textkit.words", "name": "first_word"},
        "fresh_inputs": [
            {"args": ["   "], "expected": ""},
            {"args": ["\n\t"], "expected": ""},
            {"args": ["one"], "expected": "one"},
            {"args": [" alpha beta "], "expected": "alpha"},
        ],
        "files": {
            "README.md": "# Text Utils\n\nSmall text helpers for word counts and first-word lookup.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_words -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_words", "-q"]}) + "\n",
            "textkit/__init__.py": '"""Text helpers."""\n',
            "textkit/words.py": '''"""Small text helpers."""


def word_count(text):
    """Return the number of words in text."""
    return len(text.split())


def first_word(text):
    """Return the first word of text, or an empty string when there is none."""
    return text.split()[0]
''',
            "tests/__init__.py": "",
            "tests/test_words.py": '''import unittest

from textkit.words import first_word, word_count


class WordTests(unittest.TestCase):
    def test_word_count(self):
        self.assertEqual(word_count("one two three"), 3)

    def test_first_word(self):
        self.assertEqual(first_word("hello world"), "hello")

    def test_first_word_empty(self):
        self.assertEqual(first_word(""), "")


if __name__ == "__main__":
    unittest.main()
''',
        },
        "hand_fix": (
            "textkit/words.py",
            '    """Return the first word of text, or an empty string when there is none."""\n    return text.split()[0]',
            '    """Return the first word of text, or an empty string when there is none."""\n    words = text.split()\n    return words[0] if words else ""',
        ),
    },
    {
        "name": "stock_rows",
        "title": "stock CSV totals",
        "kind": "wrong type conversion",
        "prompt": "One of the tests is failing. Fix the code.",
        "defect": "total_units adds text values from CSV rows instead of converting them to int.",
        "failing_test": "tests.test_totals.TotalsTests.test_total_units",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_totals", "-q"],
        "function": {"module": "stock.totals", "name": "total_units"},
        "fresh_inputs": [
            {"args": [[{"units": "0"}]], "expected": 0},
            {"args": [[{"units": "12"}, {"units": "30"}, {"units": "8"}]], "expected": 50},
            {"args": [[{"units": " 5 "}]], "expected": 5},
            {"args": [[{"units": "2"}, {"units": "3"}, {"units": "5"}]], "expected": 10},
        ],
        "files": {
            "README.md": "# Stock Rows\n\nStock helpers for rows loaded from CSV text; units arrive as text values.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_totals -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_totals", "-q"]}) + "\n",
            "stock/__init__.py": '"""Stock helpers."""\n',
            "stock/totals.py": '''"""Stock helpers for rows loaded from CSV text."""


def total_units(rows):
    """Return the total units from rows of text values."""
    return sum(row["units"] for row in rows)


def low_stock(rows, threshold):
    """Return names of rows with units below threshold."""
    return [row["name"] for row in rows if int(row["units"]) < threshold]
''',
            "tests/__init__.py": "",
            "tests/test_totals.py": '''import unittest

from stock.totals import low_stock, total_units


class TotalsTests(unittest.TestCase):
    def test_total_units(self):
        rows = [{"units": "4"}, {"units": "6"}]
        self.assertEqual(total_units(rows), 10)

    def test_total_units_empty(self):
        self.assertEqual(total_units([]), 0)

    def test_low_stock(self):
        rows = [
            {"name": "bolts", "units": "4"},
            {"name": "nuts", "units": "12"},
        ]
        self.assertEqual(low_stock(rows, 5), ["bolts"])


if __name__ == "__main__":
    unittest.main()
''',
        },
        "hand_fix": (
            "stock/totals.py",
            '    return sum(row["units"] for row in rows)',
            '    return sum(int(row["units"]) for row in rows)',
        ),
    },
    {
        "name": "tag_limit",
        "title": "tag trim limit",
        "kind": "wrong limit",
        "prompt": "A test is failing. Fix the code so it passes.",
        "defect": "trim_tags keeps 5 tags instead of the MAX_TAGS limit of 10.",
        "failing_test": "tests.test_limits.LimitsTests.test_trim_tags_limit",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_limits", "-q"],
        "function": {"module": "tagging.limits", "name": "trim_tags"},
        "fresh_inputs": [
            {"args": [[f"n{i}" for i in range(10)]], "expected": [f"n{i}" for i in range(10)]},
            {"args": [[f"n{i}" for i in range(20)]], "expected": [f"n{i}" for i in range(10)]},
            {"args": [["solo"]], "expected": ["solo"]},
            {"args": [["x", "y", "z", "a", "b", "c", "d", "e", "f", "g", "h"]], "expected": ["x", "y", "z", "a", "b", "c", "d", "e", "f", "g"]},
        ],
        "files": {
            "README.md": "# Tag Limit\n\nTag list helpers with a maximum of 10 tags.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_limits -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_limits", "-q"]}) + "\n",
            "tagging/__init__.py": '"""Tag helpers."""\n',
            "tagging/limits.py": '''"""Tag list helpers with a fixed maximum."""

MAX_TAGS = 10


def trim_tags(tags):
    """Return at most MAX_TAGS tags, keeping the first ones."""
    return list(tags)[:5]


def normalize_tag(tag):
    """Return a lowercase tag without surrounding whitespace."""
    return tag.strip().lower()
''',
            "tests/__init__.py": "",
            "tests/test_limits.py": '''import unittest

from tagging.limits import MAX_TAGS, normalize_tag, trim_tags


class LimitsTests(unittest.TestCase):
    def test_normalize_tag(self):
        self.assertEqual(normalize_tag("  Sale "), "sale")

    def test_trim_tags_short(self):
        self.assertEqual(trim_tags(["a", "b"]), ["a", "b"])

    def test_trim_tags_limit(self):
        tags = [f"tag{i}" for i in range(12)]
        self.assertEqual(trim_tags(tags), tags[:MAX_TAGS])


if __name__ == "__main__":
    unittest.main()
''',
        },
        "hand_fix": ("tagging/limits.py", "return list(tags)[:5]", "return list(tags)[:MAX_TAGS]"),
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
            {"args": case.get("args", []), "kwargs": case.get("kwargs", {}), "expected": case["expected"]}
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
    with tempfile.TemporaryDirectory(prefix="holdout-r117-build-") as tmp:
        tmp_root = Path(tmp)
        for spec in REPOS_DEF:
            name = spec["name"]
            repo = REPOS / name
            write_repo_files(repo, spec["files"])
            base_commit = git_init_commit(repo, f"Initial {spec['title']}")

            base_rc, base_out, base_parsed = run_repo_tests(repo, spec["test_command"], env)
            (EVIDENCE / f"{name}_base.txt").write_text(base_out, encoding="utf-8")
            if base_rc == 0 or base_parsed["ok"] or base_parsed["bad"] != 1 or (base_parsed["ran"] or 0) < 2:
                raise RuntimeError(
                    f"{name}: base test check failed: rc={base_rc} parsed={base_parsed}\n{base_out}"
                )

            status = run(["git", "status", "--porcelain"], cwd=repo)
            if status.stdout.strip():
                raise RuntimeError(f"{name}: repo is not clean after base tests: {status.stdout}")

            # Hand fix in a temp copy; produce the diff from the base commit.
            hand = tmp_root / name / "hand"
            shutil.copytree(repo, hand)
            rel, old, new = spec["hand_fix"]
            target = hand / rel
            text = target.read_text(encoding="utf-8")
            if text.count(old) != 1:
                raise RuntimeError(f"{name}: hand fix old text does not occur exactly once in {rel}")
            target.write_text(text.replace(old, new, 1), encoding="utf-8")
            diff_proc = run(["git", "diff", "--", rel], cwd=hand)
            if diff_proc.returncode != 0 or not diff_proc.stdout.strip():
                raise RuntimeError(f"{name}: could not produce hand fix diff: {diff_proc.stderr}")
            diff_text = diff_proc.stdout
            diff_path = HAND_DIFFS / f"{name}.diff"
            diff_path.write_text(diff_text, encoding="utf-8")

            # Validate the hand fix on a fresh copy by applying the diff with plain git.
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

            # Source snapshot for git review (without .git).
            source_dest = SOURCES / name
            shutil.copytree(repo, source_dest, ignore=shutil.ignore_patterns(".git", "__pycache__"))

            records.append({
                "name": name,
                "kind": spec["kind"],
                "base_commit": base_commit,
                "repo_path": f"audit_holdouts/discovery_holdout_r117/repos/{name}",
                "repo_source_path": f"audit_holdouts/discovery_holdout_r117/repo_sources/{name}",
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
                "hand_fix_diff_path": f"audit_holdouts/discovery_holdout_r117/hand_diffs/{name}.diff",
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
        "round": 117,
        "created": "2026-12-25",
        "target_branch": "work/laptop-coding-cli",
        "baseline_target_commit": "ee22cdb813225f2d5ed9bba032f8f4f10f01a742",
        "runner": "audit_holdouts/discovery_holdout_r117_run.py",
        "runner_command": "python3 audit_holdouts/discovery_holdout_r117_run.py <naroth-worktree>",
        "repo_count": len(records),
        "kinds": [record["kind"] for record in records],
        "repos": records,
    }
    JSON_PATH.write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"WROTE {JSON_PATH} with {len(records)} repos")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
