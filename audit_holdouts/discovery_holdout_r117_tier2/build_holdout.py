#!/usr/bin/env python3
"""Build and validate tier 2 of the hidden discovery holdout for round 117.

Creates ten small real Python repos (kept at base, unfixed), verifies each
base repo fails exactly one test, writes a hand fix diff, verifies the hand
fix passes the repo's tests and the fresh inputs, and writes the holdout JSON.

Tier 2 makes discovery harder than tier 1:
  * the failing test can live in a different file from the defect,
  * the traceback can pass through helpers and stop in a correct function,
  * the defect can live in a shared helper and the traceback names the caller,
  * the test can assert an indirect sum, count or order,
  * an exception message can point at the wrong field,
  * a broken function name can also exist in a correct module.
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
OUT = ROOT / "audit_holdouts" / "discovery_holdout_r117_tier2"
REPOS = OUT / "repos"
SOURCES = OUT / "repo_sources"
HAND_DIFFS = OUT / "hand_diffs"
EVIDENCE = OUT / "evidence"
JSON_PATH = ROOT / "audit_holdouts" / "discovery_holdout_r117_tier2.json"

REPOS_DEF = [
    {
        "name": "cart_rounding",
        "title": "cart charge parsing",
        "kind": "shared helper",
        "difficulty": "defect in a helper that several functions call; the traceback names the caller; test file differs from the defect file",
        "prompt": "One of the tests fails. Fix the code.",
        "defect": "parse_cents uses int(text) and fails on thousands separators such as '1,200'.",
        "failing_test": "tests.test_tax.TaxTests.test_tax_with_thousands_separator",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_tax", "-q"],
        "function": {"module": "cart.charges", "name": "tax_from_text"},
        "fresh_inputs": [
            {"args": ["1,200"], "expected": 120},
            {"args": ["2,345"], "expected": 234},
            {"args": ["1,000,000"], "expected": 100000},
            {"args": ["80"], "expected": 8},
        ],
        "files": {
            "README.md": "# Cart Rounding\n\nCart charge helpers for text amounts typed by customers, such as `1,200` cents.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_tax -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_tax", "-q"]}) + "\n",
            "cart/__init__.py": '\"\"\"Cart helpers.\"\"\"\n',
            "cart/money.py": '''\"\"\"Money parsing helpers used by cart charges.\"\"\"


def parse_cents(text):
    \"\"\"Return an integer number of cents from text like '1,200' or '35'.\"\"\"
    return int(text)
''',
            "cart/charges.py": '''\"\"\"Cart charge helpers.

Each helper takes a text amount from the cart and returns cents.
\"\"\"

from cart.money import parse_cents


def subtotal_from_text(text):
    \"\"\"Return the cart subtotal in cents.\"\"\"
    return parse_cents(text)


def tax_from_text(text):
    \"\"\"Return 10 percent tax in cents, rounded down.\"\"\"
    return parse_cents(text) * 10 // 100


def discount_from_text(text):
    \"\"\"Return 5 percent discount in cents, rounded down.\"\"\"
    return parse_cents(text) * 5 // 100
''',
            "tests/__init__.py": "",
            "tests/test_tax.py": '''import unittest

from cart.charges import discount_from_text, subtotal_from_text, tax_from_text


class TaxTests(unittest.TestCase):
    def test_tax_with_thousands_separator(self):
        self.assertEqual(tax_from_text("1,200"), 120)

    def test_discount_plain(self):
        self.assertEqual(discount_from_text("500"), 25)

    def test_subtotal_plain(self):
        self.assertEqual(subtotal_from_text("350"), 350)


if __name__ == "__main__":
    unittest.main()
''',
        },
        "hand_fix": ("cart/money.py", "    return int(text)", '    return int(text.replace(",", ""))'),
    },
    {
        "name": "agenda_spans",
        "title": "agenda total minutes",
        "kind": "deep helper chain",
        "difficulty": "failing test in another file; traceback passes through three helpers and stops in a correct function; test asserts an indirect sum",
        "prompt": "A test is failing. Fix the bug in the code.",
        "defect": "event_span passes the end and start times to span_minutes in the wrong order.",
        "failing_test": "tests.test_agenda.AgendaTests.test_total_minutes_sum",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_agenda", "-q"],
        "function": {"module": "scheduling.agenda", "name": "total_minutes"},
        "fresh_inputs": [
            {"args": [[{"start": "09:00", "end": "10:30"}]], "expected": 90},
            {"args": [[{"start": "09:00", "end": "10:30"}, {"start": "11:00", "end": "11:45"}]], "expected": 135},
            {"args": [[{"start": "00:00", "end": "00:45"}]], "expected": 45},
            {"args": [[{"start": "12:00", "end": "12:00"}]], "expected": 0},
        ],
        "files": {
            "README.md": "# Agenda Spans\n\nClock helpers for a small calendar. An event has start and end times as HH:MM text.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_agenda -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_agenda", "-q"]}) + "\n",
            "scheduling/__init__.py": '\"\"\"Scheduling helpers.\"\"\"\n',
            "scheduling/timeparse.py": '''\"\"\"Clock time parsing helpers.\"\"\"


def parse_clock(text):
    \"\"\"Parse HH:MM text into minutes after midnight.\"\"\"
    hours, minutes = text.split(":")
    h, m = int(hours), int(minutes)
    if not (0 <= h < 24 and 0 <= m < 60):
        raise ValueError("clock time out of range: " + text)
    return h * 60 + m
''',
            "scheduling/spans.py": '''\"\"\"Span helpers for clock times in minutes.\"\"\"


def span_minutes(start, end):
    \"\"\"Return minutes from start to end; end must not be before start.\"\"\"
    if end < start:
        raise ValueError("end must not be before start")
    return end - start
''',
            "scheduling/agenda.py": '''\"\"\"Agenda helpers built on clock parsing and spans.\"\"\"

from scheduling.spans import span_minutes
from scheduling.timeparse import parse_clock


def event_span(event):
    \"\"\"Return the minutes of an event with start and end clock times.\"\"\"
    start = parse_clock(event["start"])
    end = parse_clock(event["end"])
    return span_minutes(end, start)


def total_minutes(events):
    \"\"\"Return the total minutes for a list of events.\"\"\"
    return sum(event_span(event) for event in events)
''',
            "tests/__init__.py": "",
            "tests/test_agenda.py": '''import unittest

from scheduling.agenda import total_minutes
from scheduling.spans import span_minutes
from scheduling.timeparse import parse_clock


class AgendaTests(unittest.TestCase):
    def test_total_minutes_sum(self):
        events = [
            {"start": "09:00", "end": "10:30"},
            {"start": "11:00", "end": "11:45"},
        ]
        self.assertEqual(total_minutes(events), 135)

    def test_empty_agenda(self):
        self.assertEqual(total_minutes([]), 0)

    def test_span_helper(self):
        self.assertEqual(span_minutes(parse_clock("10:00"), parse_clock("10:20")), 20)


if __name__ == "__main__":
    unittest.main()
''',
        },
        "hand_fix": (
            "scheduling/agenda.py",
            "    return span_minutes(end, start)",
            "    return span_minutes(start, end)",
        ),
    },
    {
        "name": "grade_summary",
        "title": "grade pass counts",
        "kind": "indirect count",
        "difficulty": "test asserts an indirect count and lives in a different file from the boundary rule",
        "prompt": "The tests are failing. Fix the code.",
        "defect": "is_passing uses score > 60 instead of score >= 60, so a score of exactly 60 fails.",
        "failing_test": "tests.test_report.ReportTests.test_summary_count_with_boundary",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_report", "-q"],
        "function": {"module": "grades.report", "name": "summarize"},
        "fresh_inputs": [
            {"args": [[60]], "expected": {"total": 1, "passed": 1, "failed": 0}},
            {"args": [[59, 60, 60, 100]], "expected": {"total": 4, "passed": 3, "failed": 1}},
            {"args": [[0, 10]], "expected": {"total": 2, "passed": 0, "failed": 2}},
            {"args": [[100, 0]], "expected": {"total": 2, "passed": 1, "failed": 1}},
        ],
        "files": {
            "README.md": "# Grade Summary\n\nGrade helpers where a score of 60 or higher passes.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_report -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_report", "-q"]}) + "\n",
            "grades/__init__.py": '\"\"\"Grade helpers.\"\"\"\n',
            "grades/rules.py": '''\"\"\"Passing rules for scores.\"\"\"


def is_passing(score):
    \"\"\"Return True when score is a passing grade (60 or higher).\"\"\"
    return score > 60
''',
            "grades/report.py": '''\"\"\"Score report helpers.\"\"\"

from grades.rules import is_passing


def pass_count(scores):
    \"\"\"Return how many scores pass.\"\"\"
    return sum(1 for score in scores if is_passing(score))


def summarize(scores):
    \"\"\"Return total, passed and failed counts for a list of scores.\"\"\"
    passed = pass_count(scores)
    return {"total": len(scores), "passed": passed, "failed": len(scores) - passed}
''',
            "tests/__init__.py": "",
            "tests/test_report.py": '''import unittest

from grades.report import pass_count, summarize


class ReportTests(unittest.TestCase):
    def test_summary_count_with_boundary(self):
        self.assertEqual(summarize([59, 60, 61, 90])["passed"], 3)

    def test_all_failed_counts(self):
        self.assertEqual(pass_count([0, 10, 59]), 0)

    def test_summary_total(self):
        self.assertEqual(summarize([75, 80])["total"], 2)


if __name__ == "__main__":
    unittest.main()
''',
        },
        "hand_fix": ("grades/rules.py", "    return score > 60", "    return score >= 60"),
    },
    {
        "name": "discount_guard",
        "title": "discount input guard",
        "kind": "misleading guard",
        "difficulty": "the raised exception message names price while the real defect is the guard checking price instead of percent",
        "prompt": "The test suite has a failure. Please fix the code.",
        "defect": "discount_price checks price instead of percent, so a valid percent with a price above 100 raises a message about price.",
        "failing_test": "tests.test_discounts.DiscountTests.test_high_price_discount",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_discounts", "-q"],
        "function": {"module": "pricing.discounts", "name": "discount_price"},
        "fresh_inputs": [
            {"args": [250, 20], "expected": 200},
            {"args": [150, 10], "expected": 135},
            {"args": [99, 0], "expected": 99},
            {"args": [1000, 50], "expected": 500},
        ],
        "files": {
            "README.md": "# Discount Guard\n\nDiscount helpers. The discount percent must be from 0 to 100.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_discounts -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_discounts", "-q"]}) + "\n",
            "pricing/__init__.py": '\"\"\"Pricing helpers.\"\"\"\n',
            "pricing/discounts.py": '''\"\"\"Discount price helpers.\"\"\"


def discount_price(price, percent):
    \"\"\"Return price after a percent discount; percent must be 0 to 100.\"\"\"
    if price < 0 or price > 100:
        raise ValueError("price must be between 0 and 100")
    return price - price * percent // 100
''',
            "tests/__init__.py": "",
            "tests/test_discounts.py": '''import unittest

from pricing.discounts import discount_price


class DiscountTests(unittest.TestCase):
    def test_high_price_discount(self):
        self.assertEqual(discount_price(250, 20), 200)

    def test_small_price_discount(self):
        self.assertEqual(discount_price(80, 10), 72)

    def test_full_discount(self):
        self.assertEqual(discount_price(100, 100), 0)


if __name__ == "__main__":
    unittest.main()
''',
        },
        "hand_fix": (
            "pricing/discounts.py",
            "    if price < 0 or price > 100:\n        raise ValueError(\"price must be between 0 and 100\")",
            "    if percent < 0 or percent > 100:\n        raise ValueError(\"percent must be between 0 and 100\")",
        ),
    },
    {
        "name": "slug_tools",
        "title": "duplicate word count name",
        "kind": "duplicate function name",
        "difficulty": "the broken function name word_count also exists in a different correct module, so a name match alone can find the wrong file",
        "prompt": "Some tests fail. Fix the code so they pass.",
        "defect": "textops.core.word_count splits only on single spaces and treats tabs and newlines as one word.",
        "failing_test": "tests.test_wording.WordingTests.test_whitespace_word_count",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_wording", "-q"],
        "function": {"module": "textops.core", "name": "word_count"},
        "fresh_inputs": [
            {"args": ["a\tb"], "expected": 2},
            {"args": ["\n\n"], "expected": 0},
            {"args": ["x y\tz"], "expected": 3},
            {"args": ["a  b"], "expected": 2},
        ],
        "files": {
            "README.md": "# Text Ops\n\nSmall word helpers. There is a legacy module and a current module.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_wording -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_wording", "-q"]}) + "\n",
            "textops/__init__.py": '\"\"\"Text helpers.\"\"\"\n',
            "textops/legacy.py": '''\"\"\"Legacy word helpers.\"\"\"


def word_count(text):
    \"\"\"Return the number of words in text.\"\"\"
    return len(text.split())
''',
            "textops/core.py": '''\"\"\"Current word helpers.\"\"\"


def word_count(text):
    \"\"\"Return the number of words in text.\"\"\"
    return len([part for part in text.split(" ") if part])
''',
            "tests/__init__.py": "",
            "tests/test_wording.py": '''import unittest

from textops.core import word_count
from textops.legacy import word_count as legacy_word_count


class WordingTests(unittest.TestCase):
    def test_whitespace_word_count(self):
        self.assertEqual(word_count("one\\ttwo\\nthree"), 3)

    def test_single_space_word_count(self):
        self.assertEqual(word_count("alpha beta"), 2)

    def test_legacy_matches_spaces(self):
        self.assertEqual(legacy_word_count("one two three"), 3)


if __name__ == "__main__":
    unittest.main()
''',
        },
        "hand_fix": (
            "textops/core.py",
            '    return len([part for part in text.split(" ") if part])',
            "    return len(text.split())",
        ),
    },
    {
        "name": "coupon_order",
        "title": "coupon application order",
        "kind": "indirect order",
        "difficulty": "test asserts an indirect order of coupon codes; the sort key lives in another file",
        "prompt": "One test is failing. Please fix the code.",
        "defect": "ordered_coupons sorts by ascending value instead of highest value first.",
        "failing_test": "tests.test_engine.EngineTests.test_apply_order",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_engine", "-q"],
        "function": {"module": "promotions.engine", "name": "apply_codes"},
        "fresh_inputs": [
            {"args": [[{"code": "B", "value": 5}, {"code": "A", "value": 9}]], "expected": ["A", "B"]},
            {"args": [[{"code": "Z", "value": 3}, {"code": "A", "value": 3}]], "expected": ["A", "Z"]},
            {"args": [[{"code": "X", "value": 1}, {"code": "Y", "value": 7}, {"code": "Z", "value": 3}]], "expected": ["Y", "Z", "X"]},
            {"args": [[]], "expected": []},
        ],
        "files": {
            "README.md": "# Coupon Order\n\nCoupons apply from highest value to lowest, then by code.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_engine -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_engine", "-q"]}) + "\n",
            "promotions/__init__.py": '\"\"\"Promotion helpers.\"\"\"\n',
            "promotions/ordering.py": '''\"\"\"Coupon ordering helpers.\"\"\"


def ordered_coupons(coupons):
    \"\"\"Return coupons sorted by highest value first, then by code.\"\"\"
    return sorted(coupons, key=lambda item: (item["value"], item["code"]))
''',
            "promotions/engine.py": '''\"\"\"Coupon engine helpers.\"\"\"

from promotions.ordering import ordered_coupons


def apply_codes(coupons):
    \"\"\"Return coupon codes in the order they apply.\"\"\"
    return [coupon["code"] for coupon in ordered_coupons(coupons)]


def coupon_total(coupons):
    \"\"\"Return the sum of coupon values.\"\"\"
    return sum(coupon["value"] for coupon in coupons)
''',
            "tests/__init__.py": "",
            "tests/test_engine.py": '''import unittest

from promotions.engine import apply_codes, coupon_total


class EngineTests(unittest.TestCase):
    def test_apply_order(self):
        coupons = [
            {"code": "SAVE10", "value": 10},
            {"code": "SAVE25", "value": 25},
            {"code": "SAVE10B", "value": 10},
        ]
        self.assertEqual(apply_codes(coupons), ["SAVE25", "SAVE10", "SAVE10B"])

    def test_empty_codes(self):
        self.assertEqual(apply_codes([]), [])

    def test_coupon_total(self):
        coupons = [{"code": "A", "value": 4}, {"code": "B", "value": 6}]
        self.assertEqual(coupon_total(coupons), 10)


if __name__ == "__main__":
    unittest.main()
''',
        },
        "hand_fix": (
            "promotions/ordering.py",
            '    return sorted(coupons, key=lambda item: (item["value"], item["code"]))',
            '    return sorted(coupons, key=lambda item: (-item["value"], item["code"]))',
        ),
    },
    {
        "name": "order_parser",
        "title": "order line validation",
        "kind": "deep helper chain",
        "difficulty": "failing test in another file; traceback passes through line_total and stops in the correct require_positive helper; deepest frame is not the broken line",
        "prompt": "The test suite fails. Fix the code.",
        "defect": "line_total reads record.get('count') instead of record['quantity'], so it passes None to the validation helper.",
        "failing_test": "tests.test_total.TotalTests.test_line_total_with_quantity",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_total", "-q"],
        "function": {"module": "orders.normalize", "name": "line_total"},
        "fresh_inputs": [
            {"args": [{"price_cents": 250, "quantity": 3}], "expected": 750},
            {"args": [{"price_cents": 100, "quantity": 1}], "expected": 100},
            {"args": [{"price_cents": 99, "quantity": 4}], "expected": 396},
            {"args": [{"price_cents": 5, "quantity": 10}], "expected": 50},
        ],
        "files": {
            "README.md": "# Order Lines\n\nOrder line helpers. A record has price_cents and quantity.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_total -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_total", "-q"]}) + "\n",
            "orders/__init__.py": '\"\"\"Order helpers.\"\"\"\n',
            "orders/fields.py": '''\"\"\"Order field validation helpers.\"\"\"


def require_positive(value, name):
    \"\"\"Return value if it is positive; otherwise raise ValueError naming the field.\"\"\"
    if value <= 0:
        raise ValueError(name + " must be positive")
    return value
''',
            "orders/normalize.py": '''\"\"\"Order line normalization helpers.\"\"\"

from orders.fields import require_positive


def line_total(record):
    \"\"\"Return quantity times unit price in cents.\"\"\"
    price = require_positive(record["price_cents"], "price_cents")
    quantity = require_positive(record.get("count"), "quantity")
    return quantity * price
''',
            "tests/__init__.py": "",
            "tests/test_total.py": '''import unittest

from orders.fields import require_positive
from orders.normalize import line_total


class TotalTests(unittest.TestCase):
    def test_line_total_with_quantity(self):
        self.assertEqual(line_total({"price_cents": 250, "quantity": 3}), 750)

    def test_require_positive_ok(self):
        self.assertEqual(require_positive(5, "price_cents"), 5)

    def test_require_positive_rejects_zero(self):
        with self.assertRaises(ValueError):
            require_positive(0, "price_cents")


if __name__ == "__main__":
    unittest.main()
''',
        },
        "hand_fix": (
            "orders/normalize.py",
            '    quantity = require_positive(record.get("count"), "quantity")',
            '    quantity = require_positive(record["quantity"], "quantity")',
        ),
    },
    {
        "name": "report_filter",
        "title": "metric count with percent limit",
        "kind": "shared helper",
        "difficulty": "defect in a helper that several functions call; traceback names the caller count_over; test asserts an indirect count",
        "prompt": "A test is failing. Fix the code so it passes.",
        "defect": "to_int does not remove a trailing percent sign, so a limit like '40%' raises ValueError inside the shared helper.",
        "failing_test": "tests.test_metrics.MetricTests.test_count_over_percent_limit",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_metrics", "-q"],
        "function": {"module": "reports.metrics", "name": "count_over"},
        "fresh_inputs": [
            {"args": [[10, 45, 80], "40%"], "expected": 2},
            {"args": [[1, 5, 9], 4], "expected": 2},
            {"args": [[25, 75, 100], "70%"], "expected": 2},
            {"args": [[0, 100], "100%"], "expected": 0},
        ],
        "files": {
            "README.md": "# Report Filter\n\nMetric helpers. Limits and values can be numbers or text like '40%'.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_metrics -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_metrics", "-q"]}) + "\n",
            "reports/__init__.py": '\"\"\"Report helpers.\"\"\"\n',
            "reports/coerce.py": '''\"\"\"Text to integer coercion helpers.\"\"\"


def to_int(value):
    \"\"\"Return an integer from a number or text like '12' or '12%'.\"\"\"
    return int(str(value).strip())
''',
            "reports/metrics.py": '''\"\"\"Metric counting helpers.\"\"\"

from reports.coerce import to_int


def count_over(values, limit):
    \"\"\"Return how many values are above limit.\"\"\"
    bound = to_int(limit)
    return sum(1 for value in values if to_int(value) > bound)


def count_under(values, limit):
    \"\"\"Return how many values are below limit.\"\"\"
    bound = to_int(limit)
    return sum(1 for value in values if to_int(value) < bound)


def range_size(low, high):
    \"\"\"Return how many integers are from low to high inclusive.\"\"\"
    return to_int(high) - to_int(low) + 1
''',
            "tests/__init__.py": "",
            "tests/test_metrics.py": '''import unittest

from reports.metrics import count_over, count_under, range_size


class MetricTests(unittest.TestCase):
    def test_count_over_percent_limit(self):
        self.assertEqual(count_over([10, 45, 80], "40%"), 2)

    def test_count_over_plain_limit(self):
        self.assertEqual(count_over([1, 5, 9], 4), 2)

    def test_count_under_plain_limit(self):
        self.assertEqual(count_under([1, 5, 9], 6), 2)

    def test_range_size_plain(self):
        self.assertEqual(range_size(3, 7), 5)


if __name__ == "__main__":
    unittest.main()
''',
        },
        "hand_fix": (
            "reports/coerce.py",
            "    return int(str(value).strip())",
            '    return int(str(value).strip().rstrip("%"))',
        ),
    },
    {
        "name": "access_guard",
        "title": "access level guard",
        "kind": "misleading guard",
        "difficulty": "the raised exception message names the role field while the guard swaps role and years",
        "prompt": "One of the tests is failing. Fix the code.",
        "defect": "access_level validates years against ROLES and role against the year range, so a valid call raises a message about an unknown role.",
        "failing_test": "tests.test_access.AccessTests.test_access_level_valid",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_access", "-q"],
        "function": {"module": "shipping.access", "name": "access_level"},
        "fresh_inputs": [
            {"args": ["staff", 2], "expected": 4},
            {"args": ["guest", 0], "expected": 1},
            {"args": ["admin", 5], "expected": 6},
            {"args": ["staff", 10], "expected": 5},
        ],
        "files": {
            "README.md": "# Access Levels\n\nSite access helpers. A known role plus years of service (0 to 10) gives an access level.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_access -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_access", "-q"]}) + "\n",
            "shipping/__init__.py": '\"\"\"Shipping site helpers.\"\"\"\n',
            "shipping/access.py": '''\"\"\"Access level helpers for a small site.\"\"\"

ROLES = {"guest": 1, "staff": 2, "admin": 3}


def is_known_role(role):
    \"\"\"Return True when role is a known role name.\"\"\"
    return role in ROLES


def access_level(role, years):
    \"\"\"Return an access level for a known role and years of service (0 to 10).\"\"\"
    if years not in ROLES:
        raise ValueError("unknown role: " + str(years))
    if not 0 <= role <= 10:
        raise ValueError("years must be between 0 and 10")
    return ROLES[role] + min(years, 3)
''',
            "tests/__init__.py": "",
            "tests/test_access.py": '''import unittest

from shipping.access import ROLES, access_level, is_known_role


class AccessTests(unittest.TestCase):
    def test_access_level_valid(self):
        self.assertEqual(access_level("staff", 2), 4)

    def test_known_role(self):
        self.assertTrue(is_known_role("admin"))

    def test_unknown_role(self):
        self.assertFalse(is_known_role("root"))

    def test_role_table_size(self):
        self.assertEqual(len(ROLES), 3)


if __name__ == "__main__":
    unittest.main()
''',
        },
        "hand_fix": (
            "shipping/access.py",
            '    if years not in ROLES:\n        raise ValueError("unknown role: " + str(years))\n    if not 0 <= role <= 10:\n        raise ValueError("years must be between 0 and 10")',
            '    if role not in ROLES:\n        raise ValueError("unknown role: " + str(role))\n    if not 0 <= years <= 10:\n        raise ValueError("years must be between 0 and 10")',
        ),
    },
    {
        "name": "ranking_pipeline",
        "title": "rank label order",
        "kind": "deep helper chain",
        "difficulty": "failing test in another file; traceback passes through rank_rows and stops in the correct rank_label helper; test asserts an indirect order",
        "prompt": "The tests fail. Fix the code.",
        "defect": "rank_rows reads item.get('title') instead of item['name'], so the label helper receives None.",
        "failing_test": "tests.test_ranks.RankTests.test_rank_labels_order",
        "test_command": ["python3", "-B", "-m", "unittest", "tests.test_ranks", "-q"],
        "function": {"module": "ranking.order", "name": "rank_rows"},
        "fresh_inputs": [
            {
                "args": [[{"name": "Zoe", "score": 5}, {"name": "Ada", "score": 9}, {"name": "Mia", "score": 5}]],
                "expected": ["1. Ada", "2. Zoe", "3. Mia"],
            },
            {
                "args": [[{"name": "A", "score": 1}, {"name": "B", "score": 2}]],
                "expected": ["1. B", "2. A"],
            },
            {"args": [[]], "expected": []},
            {
                "args": [[{"name": " Solo ", "score": 4}]],
                "expected": ["1. Solo"],
            },
        ],
        "files": {
            "README.md": "# Ranking Pipeline\n\nRank records by score from high to low and return labels like '1. Ada'.\n\nRun the tests:\n\n    python3 -B -m unittest tests.test_ranks -q\n",
            ".naroth.json": json.dumps({"test": ["python3", "-B", "-m", "unittest", "tests.test_ranks", "-q"]}) + "\n",
            "ranking/__init__.py": '\"\"\"Ranking helpers.\"\"\"\n',
            "ranking/formatting.py": '''\"\"\"Rank label formatting helpers.\"\"\"


def rank_label(position, name):
    \"\"\"Return a label like '1. Alice'; name must be text.\"\"\"
    if not isinstance(name, str) or not name.strip():
        raise ValueError("name must be a non-empty string")
    return f"{position}. {name.strip()}"
''',
            "ranking/order.py": '''\"\"\"Rank ordering helpers.\"\"\"

from ranking.formatting import rank_label


def rank_rows(records):
    \"\"\"Return rank labels ordered by score from high to low.\"\"\"
    ordered = sorted(records, key=lambda item: -item["score"])
    return [rank_label(index, item.get("title")) for index, item in enumerate(ordered, 1)]
''',
            "tests/__init__.py": "",
            "tests/test_ranks.py": '''import unittest

from ranking.formatting import rank_label
from ranking.order import rank_rows


class RankTests(unittest.TestCase):
    def test_rank_labels_order(self):
        records = [
            {"name": "Zoe", "score": 5},
            {"name": "Ada", "score": 9},
            {"name": "Mia", "score": 5},
        ]
        self.assertEqual(rank_rows(records), ["1. Ada", "2. Zoe", "3. Mia"])

    def test_rank_label_helper(self):
        self.assertEqual(rank_label(2, " Bo "), "2. Bo")

    def test_empty_rank_rows(self):
        self.assertEqual(rank_rows([]), [])


if __name__ == "__main__":
    unittest.main()
''',
        },
        "hand_fix": (
            "ranking/order.py",
            '    return [rank_label(index, item.get("title")) for index, item in enumerate(ordered, 1)]',
            '    return [rank_label(index, item["name"]) for index, item in enumerate(ordered, 1)]',
        ),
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
    with tempfile.TemporaryDirectory(prefix="holdout-r117-tier2-build-") as tmp:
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
                "difficulty": spec["difficulty"],
                "base_commit": base_commit,
                "repo_path": f"audit_holdouts/discovery_holdout_r117_tier2/repos/{name}",
                "repo_source_path": f"audit_holdouts/discovery_holdout_r117_tier2/repo_sources/{name}",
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
                "hand_fix_diff_path": f"audit_holdouts/discovery_holdout_r117_tier2/hand_diffs/{name}.diff",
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
        "tier": 2,
        "round": 117,
        "created": "2026-12-25",
        "target_branch": "work/laptop-coding-cli",
        "baseline_target_commit": "ee22cdb813225f2d5ed9bba032f8f4f10f01a742",
        "runner": "audit_holdouts/discovery_holdout_r117_tier2_run.py",
        "runner_command": "python3 audit_holdouts/discovery_holdout_r117_tier2_run.py <naroth-worktree>",
        "repo_count": len(records),
        "kinds": [record["kind"] for record in records],
        "difficulties": [record["difficulty"] for record in records],
        "repos": records,
    }
    JSON_PATH.write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"WROTE {JSON_PATH} with {len(records)} repos")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
