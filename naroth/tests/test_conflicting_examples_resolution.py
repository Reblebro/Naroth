"""Tests for conflict resolution in the native planner's example gathering."""
import unittest
from pathlib import Path

from tests.cli_memory_fixtures import CliMemoryFixturesMixin


class ConflictingExamplesResolutionTests(CliMemoryFixturesMixin, unittest.TestCase):
    def test_conflicting_example_set_resolves_to_matching_examples(self):
        calc = "def foo(x):\n    return x - 1\n"
        test = (
            "import unittest\n"
            "from calc import foo\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_foo(self):\n"
            "        y = foo(2)\n"
            "        self.assertEqual(foo(2), 3)\n"
        )
        repo = self.make_repo(calc=calc, test=test, name="conflict-resolve-repo")
        report = self.run_task_direct(repo, "Fix foo() so it returns x + 1.")
        self.assertEqual(report["status"], "passed_unverified")
        self.assertIn("return x + 1",
                      (Path(report["work_copy"]) / "calc.py").read_text(encoding="utf-8"))

    def test_no_matching_example_is_still_refused(self):
        calc = "def foo(x):\n    return x - 1\n"
        test = (
            "import unittest\n"
            "from calc import foo\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_foo(self):\n"
            "        self.assertEqual(foo(2), 3)\n"
            "        self.assertEqual(foo(2), 4)\n"
        )
        repo = self.make_repo(calc=calc, test=test, name="no-match-refused-repo")
        report = self.run_task_direct(repo, "Fix foo() so it returns x + 1.")
        self.assertEqual(report["status"], "planner_failed")
        self.assertIn("conflicting examples", report["error"])
