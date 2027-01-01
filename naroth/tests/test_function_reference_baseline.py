import contextlib
import io
import os
import unittest
from unittest import mock

from tests.cli_memory_fixtures import CliMemoryFixturesMixin
from naroth_cli import core, runner

CALC = "def f(item):\n    params = item.get('args', [])\n    noun = \"arguments\"\n    body = f\"takes {len(params)} {noun}\"\n    return body\n"
TEST_FAILING = (
    "import unittest\n"
    "from calc import f\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_f(self):\n"
    "        body = f({'args': ['x']})\n"
    "        self.assertEqual(body, 'takes 1 argument')\n"
)
TEST_PASSING = (
    "import unittest\n"
    "from calc import f\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_f(self):\n"
    "        body = f({'args': ['x', 'y']})\n"
    "        self.assertEqual(body, 'takes 2 arguments')\n"
)


class TestFunctionReferenceBaseline(CliMemoryFixturesMixin, unittest.TestCase):
    def _run(self, calc, test):
        repo = self.make_repo(calc=calc, test=test)
        with mock.patch.object(runner, "docker_image_id", side_effect=self.unavailable), \
                mock.patch.dict(os.environ, {"NAROTH_DISABLE_ISOLATION": "1"}), \
                contextlib.redirect_stderr(io.StringIO()):
            return core.run_task(repo, task="calc.f", level="Smart", allow_tests=True)

    def test_failing_function_reference_carries_failure_text(self):
        result = self._run(CALC, TEST_FAILING)
        planner = result.get("planner", {})
        self.assertEqual(planner.get("strategy"), "singular-plural-noun", result)
        self.assertEqual(planner.get("status"), "applied", result)
        bt = result.get("tests", {}).get("baseline_test", {})
        self.assertTrue(bt.get("ran"))
        self.assertEqual(bt.get("status"), "failed")

    def test_passing_function_reference_does_not_carry_failure_text(self):
        result = self._run(CALC, TEST_PASSING)
        self.assertIn(result.get("status"), ("refused", "planner_failed"), result)
        planner = result.get("planner", {})
        self.assertNotEqual(planner.get("strategy"), "singular-plural-noun")
        bt = result.get("tests", {}).get("baseline_test", {})
        self.assertTrue(bt.get("ran"))
        # status may be "passed" (PASS_STATUSES) 
        self.assertNotEqual(bt.get("status"), "failed")


if __name__ == "__main__":
    unittest.main()
