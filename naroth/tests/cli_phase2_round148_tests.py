"""Round 148 tests: repository examples bind implicit self for methods."""
from __future__ import annotations

import unittest
from pathlib import Path

from tests.cli_memory_fixtures import CliMemoryFixturesMixin

_CALC = (
    "class Foo:\n"
    "    def check(self, x, flag):\n"
    "        if x > 0:\n"
    "            return x\n"
    "        return 0\n"
)

_TEST = (
    "import unittest\n"
    "from calc import Foo\n\n"
    "class FooTests(unittest.TestCase):\n"
    "    def test_check(self):\n"
    "        self.assertEqual(Foo().check(5, True), 5)\n"
    "        self.assertEqual(Foo().check(5, False), 0)\n"
)


class TestRound148MethodConditionNarrowing(CliMemoryFixturesMixin, unittest.TestCase):
    def test_method_condition_narrowing(self):
        repo = self.make_repo(calc=_CALC, test=_TEST, name="r148-method-cond")
        report = self.run_task_direct(
            repo, "Fix Foo.check; when flag is false it must not return x.", level="Smart",
        )
        self.assertEqual(report["status"], "passed_unverified", report.get("error"))
        self.assertEqual(report["changed_files"], ["calc.py"])
        work_text = (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8")
        self.assertIn("if x > 0 and flag:", work_text)


if __name__ == "__main__":
    unittest.main()
