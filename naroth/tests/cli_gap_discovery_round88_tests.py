"""Round 88 honest untested-function probe and gate timeout tests."""
from __future__ import annotations

import importlib.util
import subprocess
from types import SimpleNamespace
from unittest import mock

from naroth_cli import gap_discovery, selfdev
from tests.cli_memory_fixtures import NAROTH_DIR


class R88Mixin:
    def _r88_write_fixture(self, name, module_source, test_source, extra_tests=None):
        repo = self.root / name
        base = repo / "naroth"
        (base / "naroth_cli").mkdir(parents=True)
        (base / "naroth_cli" / "__init__.py").write_text("", encoding="utf-8")
        (base / "naroth_cli" / "samplemod.py").write_text(module_source, encoding="utf-8")
        (base / "tests").mkdir()
        (base / "tests" / "__init__.py").write_text("", encoding="utf-8")
        (base / "tests" / "test_naroth_cli.py").write_text(test_source, encoding="utf-8")
        for rel, text in (extra_tests or {}).items():
            target = base / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        return base

    def _r88_sample_names(self, inspect):
        return {
            label.rsplit(".", 1)[1] for label in inspect["untested"]
            if label.startswith("samplemod.py.")
        }

    def _r88_load_gate(self, name):
        gate_path = NAROTH_DIR.parent / "naroth-cli" / "regression_gate.py"
        spec = importlib.util.spec_from_file_location(name, gate_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_round88_comment_string_and_import_mentions_keep_gap_open(self):
        module_source = (
            "def add_numbers(a, b):\n"
            "    raise RuntimeError('never called')\n"
        )
        test_source = (
            "import unittest\n"
            "from naroth_cli.samplemod import add_numbers\n\n"
            "class SampleTests(unittest.TestCase):\n"
            "    def test_add_numbers_docs(self):\n"
            "        \"\"\"add_numbers should be tested later.\"\"\"\n"
            "        # add_numbers(2, 3) would fail here.\n"
            "        note = 'add_numbers is only a string'\n"
            "        self.assertEqual(note, 'add_numbers is only a string')\n"
            "        self.assertTrue(callable(add_numbers))\n"
        )
        base = self._r88_write_fixture("r88-mentions", module_source, test_source)
        inspect = selfdev._inspect_code(base)
        self.assertIn("samplemod.py.add_numbers", inspect["untested"])
        gaps = gap_discovery.scan_untested_functions(inspect, base.parent)
        self.assertEqual([gap["function_name"] for gap in gaps], ["add_numbers"])
        still_open, detail = gaps[0]["probe"](base)
        self.assertTrue(still_open, detail)
        self.assertIn("does not name", detail)
        self.assertIn("test call", detail)

    def test_round88_real_calls_close_gap_and_remove_untested(self):
        module_source = (
            "def add_numbers(a, b):\n"
            "    return a + b\n\n"
            "def subtract_numbers(a, b):\n"
            "    return a - b\n\n"
            "def double_number(n):\n"
            "    return n * 2\n"
        )
        placeholder = (
            "import unittest\n\nclass T(unittest.TestCase):\n"
            "    def test_small(self):\n        self.assertTrue(True)\n"
        )
        base = self._r88_write_fixture("r88-real-calls", module_source, placeholder)
        inspect = selfdev._inspect_code(base)
        names = self._r88_sample_names(inspect)
        self.assertTrue({"add_numbers", "subtract_numbers", "double_number"}.issubset(names))
        gaps = {
            gap["function_name"]: gap
            for gap in gap_discovery.scan_untested_functions(inspect, base.parent)
        }
        self.assertEqual(sorted(gaps), ["add_numbers", "double_number", "subtract_numbers"])
        for gap in gaps.values():
            self.assertTrue(gap["probe"](base)[0])

        (base / "tests" / "test_naroth_cli.py").write_text(
            "import unittest\n\n"
            "from naroth_cli import samplemod\n"
            "from naroth_cli.samplemod import subtract_numbers\n\n"
            "class SampleTests(unittest.TestCase):\n"
            "    def test_attribute_call(self):\n"
            "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n\n"
            "    def test_bare_call(self):\n"
            "        self.assertEqual(subtract_numbers(5, 2), 3)\n",
            encoding="utf-8",
        )
        (base / "tests" / "test_extra.py").write_text(
            "import unittest\n\n"
            "from naroth_cli import samplemod\n\n"
            "class ExtraTests(unittest.TestCase):\n"
            "    def test_double(self):\n"
            "        self.assertEqual(samplemod.double_number(4), 8)\n",
            encoding="utf-8",
        )
        inspect = selfdev._inspect_code(base)
        names = self._r88_sample_names(inspect)
        self.assertFalse({"add_numbers", "subtract_numbers", "double_number"} & names)

        closed, detail = gaps["add_numbers"]["probe"](base)
        self.assertFalse(closed, detail)
        self.assertIn("tests/test_naroth_cli.py:", detail)
        self.assertIn("tests.test_naroth_cli.SampleTests.test_attribute_call", detail)
        self.assertIn("pass", detail)
        closed, detail = gaps["subtract_numbers"]["probe"](base)
        self.assertFalse(closed, detail)
        self.assertIn("tests.test_naroth_cli.SampleTests.test_bare_call", detail)
        closed, detail = gaps["double_number"]["probe"](base)
        self.assertFalse(closed, detail)
        self.assertIn("tests/test_extra.py:", detail)
        self.assertIn("tests.test_extra.ExtraTests.test_double", detail)
        self.assertIn("pass", detail)

    def test_round88_failing_call_leaves_gap_open(self):
        module_source = (
            "def add_numbers(a, b):\n"
            "    raise RuntimeError('broken')\n"
        )
        placeholder = (
            "import unittest\n\nclass T(unittest.TestCase):\n"
            "    def test_small(self):\n        self.assertTrue(True)\n"
        )
        base = self._r88_write_fixture("r88-failing-call", module_source, placeholder)
        inspect = selfdev._inspect_code(base)
        gap = gap_discovery.scan_untested_functions(inspect, base.parent)[0]
        self.assertEqual(gap["function_name"], "add_numbers")
        self.assertTrue(gap["probe"](base)[0])
        (base / "tests" / "test_naroth_cli.py").write_text(
            "import unittest\n\n"
            "from naroth_cli import samplemod\n\n"
            "class SampleTests(unittest.TestCase):\n"
            "    def test_add_numbers(self):\n"
            "        self.assertEqual(samplemod.add_numbers(2, 3), 5)\n",
            encoding="utf-8",
        )
        inspect = selfdev._inspect_code(base)
        self.assertNotIn("samplemod.py.add_numbers", inspect["untested"])
        still_open, detail = gap["probe"](base)
        self.assertTrue(still_open, detail)
        self.assertIn("tests/test_naroth_cli.py:", detail)
        self.assertIn("tests.test_naroth_cli.SampleTests.test_add_numbers", detail)
        self.assertIn("did not pass", detail)
        self.assertIn("ERROR: test_add_numbers", detail)

    def test_round88_gate_timeout_is_separate_and_overall_says_so(self):
        gate = self._r88_load_gate("regression_gate_round88_timeout_test")
        self.assertGreaterEqual(gate.FULL_CLI_TEST_TIMEOUT, 1800)
        self.assertEqual(gate.FULL_CLI_TEST_TIMEOUT, 1800)

        def raiser():
            raise subprocess.TimeoutExpired(["python3", "-m", "unittest"], gate.FULL_CLI_TEST_TIMEOUT)

        status, detail = gate._result_from_callback("full-cli-tests", raiser)
        self.assertEqual(status, "TIMEOUT")
        self.assertIn("limit 1800s", detail)
        line = gate._result_line(status, "full-cli-tests", detail)
        self.assertTrue(line.startswith("TIMEOUT full-cli-tests: "), line)
        self.assertNotIn("FAIL", line)
        overall = gate._overall_line([("self-test", "PASS"), ("full-cli-tests", "TIMEOUT")])
        self.assertEqual(overall, "OVERALL: FAIL (TIMEOUT)")

        status, detail = gate._result_from_callback(
            "full-cli-tests", lambda: (False, "1 test; exit=1; FAILED")
        )
        self.assertEqual(status, "FAIL")
        line = gate._result_line(status, "full-cli-tests", detail)
        self.assertTrue(line.startswith("FAIL full-cli-tests: "), line)
        self.assertNotIn("TIMEOUT", line)
        self.assertEqual(gate._overall_line([("full-cli-tests", "FAIL")]), "OVERALL: FAIL")
        self.assertEqual(gate._overall_line([("full-cli-tests", "PASS")]), "OVERALL: PASS")

        timeout = subprocess.TimeoutExpired(["unittest"], gate.FULL_CLI_TEST_TIMEOUT)
        with mock.patch.object(gate, "_run", side_effect=timeout):
            status, detail = gate._result_from_callback(
                "full-cli-tests", lambda: gate._check_full_cli_tests({})
            )
        self.assertEqual(status, "TIMEOUT")
        self.assertIn("limit 1800s", detail)

    def test_round88_gate_full_cli_tests_line_has_count_time_and_limit(self):
        gate = self._r88_load_gate("regression_gate_round88_line_test")
        seen = {}

        def fake_run(argv, *, cwd, env, input_text=None, timeout=600):
            seen["timeout"] = timeout
            return SimpleNamespace(
                returncode=0, stdout="Ran 512 tests in 912.345s\n\nOK\n", stderr=""
            )

        with mock.patch.object(gate, "_run", side_effect=fake_run):
            status, detail = gate._result_from_callback(
                "full-cli-tests", lambda: gate._check_full_cli_tests({})
            )
        self.assertEqual(status, "PASS")
        self.assertEqual(seen["timeout"], gate.FULL_CLI_TEST_TIMEOUT)
        self.assertIn("512 tests in 912.345s", detail)
        self.assertIn("limit 1800s", detail)
        line = gate._result_line(status, "full-cli-tests", detail)
        self.assertTrue(line.startswith("PASS full-cli-tests: "), line)
        self.assertIn("limit 1800s", line)
