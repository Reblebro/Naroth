"""Round 103 tests: file callers, dead code, test coverage, and runtime honesty."""
from __future__ import annotations

from naroth_cli import repo_answers, talk
from tests.cli_phase2_round102_tests import R102Mixin

_R103_PRICING = (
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
)
_R103_STORAGE = (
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
)
_R103_REPORT = (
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
)
_R103_CLI = (
    '"""Command line entry point."""\n'
    "\n"
    "import report\n"
    "\n"
    "\n"
    "def main(items):\n"
    "    return report.build_report(items)\n"
)
_R103_UTILS = (
    '"""Small text helpers."""\n'
    "\n"
    "\n"
    "def slugify(name):\n"
    '    return name.strip().lower().replace(" ", "-")\n'
    "\n"
    "\n"
    "def unused_helper(value):\n"
    "    return value * 2\n"
)
_R103_TEST_PRICING = (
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
)
_R103_FILES = {
    "pricing.py": _R103_PRICING,
    "storage.py": _R103_STORAGE,
    "report.py": _R103_REPORT,
    "cli.py": _R103_CLI,
    "utils.py": _R103_UTILS,
    "test_pricing.py": _R103_TEST_PRICING,
}


class R103Mixin(R102Mixin):
    def _r103_repo(self, name: str):
        return self.make_repo(name=name, files=_R103_FILES)

    def _r103_assert_facts(self, repo, prompt: str, level: str, facts):
        self.assertEqual(talk.classify_intent(prompt, repo=repo), "repo_question")
        answer = repo_answers.answer_question(repo, prompt, level)
        lower = answer.lower()
        for fact in facts:
            self.assertIn(fact.lower(), lower, answer)
        if level == "MAX":
            self.assertEqual(answer, answer.upper(), answer)
        return answer

    def test_round103_file_callers_answers_calling_files_simple_and_max(self):
        repo = self._r103_repo("r103-file-callers")
        self._r103_assert_facts(
            repo, "Which files call storage.py?", "Simple",
            ["report.py", "summarize", "calls storage.load_items"],
        )
        self._r103_assert_facts(
            repo, "Which files call report.py?", "MAX",
            ["cli.py", "main", "calls report.build_report"],
        )

    def test_round103_dead_code_names_zero_caller_functions_simple_and_max(self):
        repo = self._r103_repo("r103-dead-code")
        self.assertTrue(repo_answers.is_repo_question(
            "Is unused_helper dead code?", repo=repo,
        ))
        self._r103_assert_facts(
            repo, "Is unused_helper dead code?", "Simple",
            ["unused_helper", "utils.py", "zero callers", "never called", "dead code"],
        )
        answer = self._r103_assert_facts(
            repo, "Which function in pricing.py is never called?", "MAX",
            ["legacy_price", "pricing.py", "zero callers", "never called"],
        )
        self.assertNotIn("tax_for", answer.lower())

    def test_round103_test_coverage_reports_tested_and_untested_functions(self):
        repo = self._r103_repo("r103-test-coverage")
        self._r103_assert_facts(
            repo, "Which functions in pricing.py have no tests?", "Simple",
            ["pricing.py", "tax_for", "legacy_price", "no tests"],
        )
        self._r103_assert_facts(
            repo, "Which functions in utils.py have tests?", "MAX",
            ["utils.py", "none", "not tested", "slugify", "unused_helper"],
        )

    def test_round103_runtime_questions_say_cannot_tell_without_profiling(self):
        repo = self._r103_repo("r103-runtime-cannot-tell")
        for prompt in (
            "Which function in pricing.py is the slowest at runtime?",
            "Which function in pricing.py is the fastest?",
            "Which function in pricing.py uses the most memory?",
            "How long does line_total in pricing.py take?",
        ):
            for level in ("Simple", "MAX"):
                with self.subTest(prompt=prompt, level=level):
                    self._r103_assert_facts(
                        repo, prompt, level,
                        ["cannot tell", "profiling"],
                    )
