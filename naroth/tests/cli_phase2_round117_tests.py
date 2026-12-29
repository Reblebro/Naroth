"""Round 117 tests: failing-test discovery for plain free-text prompts."""
from __future__ import annotations

import ast
import json
from pathlib import Path
import subprocess
import sys

from naroth_cli import gap_discovery, native_planner, repo as repo_mod, runner
from tests.cli_phase2_round116_tests import R116Mixin

_MISSING_IMAGE = "naroth-test-image-not-present:0"

_DISCOVERY_REPOS = [
    {
        "name": "r117-wrong-operator",
        "file": "cart.py",
        "module": "cart",
        "old": "def line_total(quantity, price):\n    return quantity + price\n",
        "new": "def line_total(quantity, price):\n    return quantity * price\n",
        "test": (
            "import unittest\nfrom cart import line_total\n\nclass CartTests(unittest.TestCase):\n"
            "    def test_line_total(self):\n"
            "        self.assertEqual(line_total(3, 4), 12)\n"
            "        self.assertEqual(line_total(2, 5), 10)\n"
        ),
    },
    {
        "name": "r117-off-by-one",
        "file": "paging.py",
        "module": "paging",
        "old": "def page_items(items, size):\n    return items[:size + 1]\n",
        "new": "def page_items(items, size):\n    return items[:size + 0]\n",
        "test": (
            "import unittest\nfrom paging import page_items\n\nclass PageTests(unittest.TestCase):\n"
            "    def test_page_items(self):\n"
            "        self.assertEqual(page_items([1, 2, 3, 4], 2), [1, 2])\n"
            "        self.assertEqual(page_items([1, 2, 3], 1), [1])\n"
        ),
    },
    {
        "name": "r117-wrong-default",
        "file": "shipping.py",
        "module": "shipping",
        "old": "def shipping_cost(weight, base=20):\n    return weight + base\n",
        "new": "def shipping_cost(weight, base=10):\n    return weight + base\n",
        "test": (
            "import unittest\nfrom shipping import shipping_cost\n\nclass ShippingTests(unittest.TestCase):\n"
            "    def test_shipping_cost(self):\n"
            "        self.assertEqual(shipping_cost(5, 10), 15)\n"
            "        self.assertEqual(shipping_cost(5), 15)\n"
            "        self.assertEqual(shipping_cost(3), 13)\n"
        ),
    },
    {
        "name": "r117-missing-guard",
        "file": "ratio.py",
        "module": "ratio",
        "old": "def ratio(total, count):\n    return total // count\n",
        "new": "def ratio(total, count):\n    if count == 0:\n        return 0\n    return total // count\n",
        "test": (
            "import unittest\nfrom ratio import ratio\n\nclass RatioTests(unittest.TestCase):\n"
            "    def test_ratio(self):\n"
            "        self.assertEqual(ratio(10, 2), 5)\n"
            "        self.assertEqual(ratio(10, 0), 0)\n"
        ),
    },
    {
        "name": "r117-wrong-key",
        "file": "stock.py",
        "module": "stock",
        "old": "def stock_count(row):\n    return row[\"qty\"]\n",
        "new": "def stock_count(row):\n    return row['units']\n",
        "test": (
            "import unittest\nfrom stock import stock_count\n\nclass StockTests(unittest.TestCase):\n"
            "    def test_stock_count(self):\n"
            "        self.assertEqual(stock_count({\"units\": 4}), 4)\n"
            "        self.assertEqual(stock_count({\"units\": 9}), 9)\n"
        ),
    },
    {
        "name": "r117-wrong-order",
        "file": "scores.py",
        "module": "scores",
        "old": "def score_gap(first, second):\n    return second - first\n",
        "new": "def score_gap(first, second):\n    return first - second\n",
        "test": (
            "import unittest\nfrom scores import score_gap\n\nclass ScoreTests(unittest.TestCase):\n"
            "    def test_score_gap(self):\n"
            "        self.assertEqual(score_gap(10, 3), 7)\n"
            "        self.assertEqual(score_gap(5, 2), 3)\n"
        ),
    },
    {
        "name": "r117-empty-input",
        "file": "stats.py",
        "module": "stats",
        "old": "def average(values):\n    total = sum(values)\n    return total // len(values)\n",
        "new": "def average(values):\n    if not values:\n        return 0\n    total = sum(values)\n    return total // len(values)\n",
        "test": (
            "import unittest\nfrom stats import average\n\nclass StatsTests(unittest.TestCase):\n"
            "    def test_average(self):\n"
            "        self.assertEqual(average([2, 4]), 3)\n"
            "        self.assertEqual(average([]), 0)\n"
        ),
    },
    {
        "name": "r117-helper-two-calls",
        "file": "units.py",
        "module": "units",
        "old": (
            "def parse_total(rows):\n    return sum_units(rows)\n\n"
            "def sum_units(rows):\n    return rows[1][\"units\"]\n"
        ),
        "new": (
            "def parse_total(rows):\n    return sum_units(rows)\n\n"
            "def sum_units(rows):\n    return rows[0]['units']\n"
        ),
        "test": (
            "import unittest\nfrom units import parse_total\n\nclass UnitTests(unittest.TestCase):\n"
            "    def test_parse_total(self):\n"
            "        self.assertEqual(parse_total([{\"units\": 4}]), 4)\n"
        ),
    },
]


def _r117_make_repo(test_case, files, name):
    repo = test_case.root / name
    for relative, content in files.items():
        target = repo / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    (repo / ".naroth.json").write_text(
        json.dumps({"test": ["python3", "-B", "-m", "unittest", "-q"], "docker_image": _MISSING_IMAGE}, indent=2) + "\n",
        encoding="utf-8",
    )
    repo_mod.git(repo, "init")
    repo_mod.git(repo, "add", ".")
    repo_mod.git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "commit", "-m", "fixture")
    return repo


def _r117_base_failure(test_case, repo):
    proc = subprocess.run(
        [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-t", "."],
        cwd=str(repo), capture_output=True, text=True, timeout=60,
    )
    test_case.assertEqual(proc.returncode, 1, proc.stderr)
    test_case.assertIn("FAILED (", proc.stderr)


class R117Mixin(R116Mixin):
    def test_round117_plain_prompt_fixes_eight_discovery_repos_end_to_end(self):
        for case in _DISCOVERY_REPOS:
            with self.subTest(repo=case["name"]):
                repo = _r117_make_repo(
                    self,
                    {
                        case["file"]: case["old"],
                        "tests/__init__.py": "",
                        f"tests/test_{case['module']}.py": case["test"],
                    },
                    case["name"],
                )
                _r117_base_failure(self, repo)
                report = self.run_task_direct(
                    repo, "One test fails. Fix the code.", level="MAX",
                )
                self.assertIn(report["status"], runner.PASS_STATUSES, report.get("error"))
                self.assertEqual(report["exit_code"], 0)
                self.assertEqual(report["changed_files"], [case["file"]])
                self.assertEqual(report["tests"]["baseline"]["status"], "failed")
                self.assertIn(report["tests"]["after"]["status"], runner.PASS_STATUSES)
                self.assertFalse(report["all_after_tests_passed"])
                work_file = Path(report["work_copy"]) / case["file"]
                self.assertEqual(work_file.read_text(encoding="utf-8"), case["new"])

    def test_round117_no_defect_passing_repo_exits_zero_and_edits_nothing(self):
        repo = _r117_make_repo(
            self,
            {
                "calc.py": "def add(a, b):\n    return a + b\n",
                "tests/__init__.py": "",
                "tests/test_calc.py": (
                    "import unittest\nfrom calc import add\n\nclass CalcTests(unittest.TestCase):\n"
                    "    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n"
                ),
            },
            "r117-no-defect",
        )
        report = self.run_task_direct(repo, "One test fails. Fix the code.", level="MAX")
        self.assertEqual(report["status"], "no_defect")
        self.assertEqual(report["exit_code"], 0)
        self.assertEqual(report["changed_files"], [])
        self.assertEqual(report["diff"], "")
        self.assertIsNone(report["error"])
        self.assertIn(report["tests"]["baseline"]["status"], runner.PASS_STATUSES)
        self.assertEqual(report["tests"]["after"]["status"], "not_run")
        self.assertIn("nothing needs to change", report["planner"]["summary"])
        self.assertEqual((repo / "calc.py").read_text(encoding="utf-8"),
                         "def add(a, b):\n    return a + b\n")

    def test_round117_refuses_computed_expected_value_without_editing(self):
        computed = (
            "def discounted_total(prices, percent):\n    return sum(prices) + percent\n"
        )
        repo = _r117_make_repo(
            self,
            {
                "sale.py": computed,
                "tests/__init__.py": "",
                "tests/test_sale.py": (
                    "import unittest\nfrom sale import discounted_total\n\n"
                    "class SaleTests(unittest.TestCase):\n"
                    "    def test_discounted_total(self):\n"
                    "        prices = [10, 20]\n"
                    "        percent = 10\n"
                    "        expected = sum(prices) - percent\n"
                    "        self.assertEqual(discounted_total(prices, percent), expected)\n"
                ),
            },
            "r117-computed",
        )
        _r117_base_failure(self, repo)
        # Round 138 resolves computed expectations such as sum(prices) - percent,
        # so this case is now repairable instead of being refused.
        report = self.run_task_direct(repo, "One test fails. Fix the code.", level="MAX")
        self.assertEqual(report["status"], "passed_unverified")
        self.assertEqual(report["exit_code"], 0)
        self.assertEqual(report["changed_files"], ["sale.py"])
        self.assertIn("sum(prices) - percent", report["diff"])
        self.assertEqual(report["tests"]["baseline"]["status"], "failed")
        self.assertEqual(report["tests"]["after"]["status"], "passed_unverified")
        self.assertEqual(report["error"], "Tests reported success, but this run is not verified.")
        self.assertEqual((repo / "sale.py").read_text(encoding="utf-8"), computed)

    def test_round117_refuses_expected_exception_not_raised_without_editing(self):
        source = "def require_positive(value):\n    return value\n"
        repo = _r117_make_repo(
            self,
            {
                "positive.py": source,
                "tests/__init__.py": "",
                "tests/test_positive.py": (
                    "import unittest\nfrom positive import require_positive\n\n"
                    "class PositiveTests(unittest.TestCase):\n"
                    "    def test_require_positive(self):\n"
                    "        with self.assertRaises(ValueError):\n"
                    "            require_positive(-1)\n"
                ),
            },
            "r117-exception",
        )
        _r117_base_failure(self, repo)
        report = self.run_task_direct(repo, "One test fails. Fix the code.", level="MAX")
        self.assertEqual(report["status"], "refused")
        self.assertEqual(report["exit_code"], 1)
        self.assertEqual(report["changed_files"], [])
        self.assertEqual(report["diff"], "")
        self.assertIn("expects ValueError", report["error"])
        self.assertIn("no supported raise/exception edit strategy", report["error"])
        self.assertEqual((repo / "positive.py").read_text(encoding="utf-8"), source)

    def test_round117_parses_pytest_style_output_and_traces_check_helper(self):
        root = self.root / "r117-parser"
        (root / "tests").mkdir(parents=True)
        (root / "cart.py").write_text(
            "def line_total(quantity, price):\n    return quantity + price\n", encoding="utf-8",
        )
        pytest_file = (
            "import unittest\nfrom cart import line_total\n\n\n"
            "class CartTests(unittest.TestCase):\n"
            "    def test_line_total(self):\n"
            "        assert line_total(3, 4) == 12\n"
        )
        pytest_path = root / "tests" / "test_cart_style.py"
        pytest_path.write_text(pytest_file, encoding="utf-8")
        assert_line = next(
            index for index, line in enumerate(pytest_file.splitlines(), 1)
            if "assert line_total" in line
        )
        output = (
            "============================= test session starts ==============================\n"
            "______________________________ test_line_total ______________________________\n"
            f"tests/test_cart_style.py:{assert_line}: in test_line_total\n"
            "    assert line_total(3, 4) == 12\n"
            "E   AssertionError: 7 != 12\n"
            "FAILED tests/test_cart_style.py::test_line_total - AssertionError: 7 != 12\n"
        )
        parsed = gap_discovery.parse_failing_test_context(output, root)
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["kind"], "FAIL")
        self.assertEqual(parsed["test_method"], "test_line_total")
        self.assertEqual(parsed["test_id"], "tests/test_cart_style.py::test_line_total")
        self.assertEqual(parsed["error_line"], "AssertionError: 7 != 12")
        self.assertIn("assert line_total(3, 4) == 12", parsed["failing_assertion"])
        self.assertEqual(parsed["frames"][-1]["path"], "tests/test_cart_style.py")
        self.assertTrue(parsed["frames"][-1]["test"])
        self.assertEqual(parsed["example"]["function"], "line_total")
        self.assertEqual(parsed["example"]["args"], [3, 4])
        self.assertEqual(parsed["example"]["expected"], 12)
        self.assertEqual(parsed["example"]["module_path"], "cart.py")
        self.assertIsNone(parsed["refusal_reason"])

        helper_file = (
            "import unittest\nfrom cart import line_total\n\n"
            "def check(actual, expected):\n"
            "    if actual != expected:\n"
            "        raise AssertionError(f\"{actual} != {expected}\")\n\n"
            "class CartTests(unittest.TestCase):\n"
            "    def test_line_total(self):\n"
            "        check(line_total(3, 4), 12)\n"
        )
        helper_path = root / "tests" / "test_cart_helper.py"
        helper_path.write_text(helper_file, encoding="utf-8")
        helper_line = next(
            index for index, line in enumerate(helper_file.splitlines(), 1)
            if "check(line_total" in line
        )
        helper_output = (
            "======================================================================\n"
            "FAIL: test_line_total (tests.test_cart_helper.CartTests)\n"
            "----------------------------------------------------------------------\n"
            "Traceback (most recent call last):\n"
            f"  File \"{helper_path}\", line {helper_line}, in test_line_total\n"
            "    check(line_total(3, 4), 12)\n"
            "AssertionError: 7 != 12\n"
        )
        helper = gap_discovery.parse_failing_test_context(helper_output, root)
        self.assertIsNotNone(helper)
        self.assertEqual(helper["example"]["function"], "line_total")
        self.assertEqual(helper["example"]["args"], [3, 4])
        self.assertEqual(helper["example"]["expected"], 12)
        self.assertNotIn("check", [item["function"] for item in helper["assertion_calls"]])
        self.assertIsNone(helper["refusal_reason"])

    def test_round117_duplicate_name_uses_test_import_path_and_refuses_ambiguity(self):
        repo = _r117_make_repo(
            self,
            {
                "pricing/__init__.py": "",
                "pricing/base.py": "def total_price(items):\n    return sum(items)\n",
                "pricing/promo.py": "def total_price(items):\n    return sum(items) + 1\n",
                "tests/__init__.py": "",
                "tests/test_promo.py": (
                    "import unittest\nfrom pricing.promo import total_price\n\n"
                    "class PromoTests(unittest.TestCase):\n"
                    "    def test_total_price(self):\n"
                    "        self.assertEqual(total_price([10, 20]), 30)\n"
                ),
            },
            "r117-duplicate",
        )
        _r117_base_failure(self, repo)
        report = self.run_task_direct(repo, "One test fails. Fix the code.", level="MAX")
        self.assertIn(report["status"], runner.PASS_STATUSES, report.get("error"))
        self.assertEqual(report["changed_files"], ["pricing/promo.py"])
        work = Path(report["work_copy"])
        self.assertEqual(
            (work / "pricing" / "base.py").read_text(encoding="utf-8"),
            "def total_price(items):\n    return sum(items)\n",
        )
        self.assertNotEqual(
            (work / "pricing" / "promo.py").read_text(encoding="utf-8"),
            "def total_price(items):\n    return sum(items) + 1\n",
        )
        functions = {
            "total_price": [
                {"path": "pricing/base.py", "node": ast.parse("def total_price(x):\n    return x\n").body[0]},
                {"path": "pricing/promo.py", "node": ast.parse("def total_price(x):\n    return x\n").body[0]},
            ]
        }
        context = {
            "target_candidates": [],
            "assertion_calls": [],
            "example": {"function": "total_price", "args": [1], "expected": 1, "module_path": None},
        }
        name, reason, target = native_planner._find_target_from_failure(functions, context)
        self.assertIsNone(name)
        self.assertIsNone(target)
        self.assertIn("defined more than once", reason)

    def test_round117_named_prompt_precedence_stays_first_with_failing_test(self):
        self.assertTrue(callable(getattr(gap_discovery, "parse_failing_test_context", None)))
        repo = _r117_make_repo(
            self,
            {
                "app.py": (
                    "def alpha(x):\n    return x + 1\n\n"
                    "def beta(x):\n    return x + 3\n"
                ),
                "tests/__init__.py": "",
                "tests/test_app.py": (
                    "import unittest\nfrom app import beta\n\nclass AppTests(unittest.TestCase):\n"
                    "    def test_beta(self):\n        self.assertEqual(beta(3), 5)\n"
                ),
            },
            "r117-named",
        )
        _r117_base_failure(self, repo)
        report = self.run_task_direct(
            repo,
            "Fix alpha. alpha(2) should return 4.",
            level="MAX",
        )
        self.assertEqual(report["planner"]["target"]["function"], "alpha")
        self.assertEqual(report["changed_files"], ["app.py"])
        self.assertIn("+    return x + 2", report["diff"])
        self.assertEqual(report["status"], "tests_failed")
        work_text = (Path(report["work_copy"]) / "app.py").read_text(encoding="utf-8")
        self.assertIn("def alpha(x):\n    return x + 2", work_text)
        self.assertIn("def beta(x):\n    return x + 3", work_text)
