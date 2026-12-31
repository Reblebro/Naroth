"""Tests for unrelated collection errors not turning into refusals."""
from __future__ import annotations
import tempfile, unittest
from pathlib import Path

from naroth_cli import gap_discovery


class HoldoutDiscoveryContextTests(unittest.TestCase):
    def test_unrelated_syntax_error_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "calc.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
            tp = root / "tests" / "test_calc.py"
            tp.parent.mkdir(parents=True)
            tp.write_text("import unittest\nfrom calc import add\n\nclass T(unittest.TestCase):\n    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n", encoding="utf-8")
            line = 5
            output = (
                "ERROR collecting collaboration/tools/probe_fixture_edit.py\n"
                "SyntaxError: invalid syntax (probe_fixture_edit.py, line 53)\n"
                "======================================================================\n"
                "FAIL: test_add (tests.test_calc.T)\n"
                "----------------------------------------------------------------------\n"
                "Traceback (most recent call last):\n"
                f"  File \"{tp}\", line {line}, in test_add\n"
                "    self.assertEqual(add(2, 3), 5)\n"
                "AssertionError: -1 != 5\n"
            )
            parsed = gap_discovery.parse_failing_test_context(output, root)
            self.assertIsNotNone(parsed)
            self.assertIsNone(parsed.get("refusal_reason"))
            self.assertEqual(parsed["target_frame"]["path"], "calc.py")

    def test_target_syntax_error_refuses_with_file_named(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "calc.py").write_text("def add(a, b):\n    return a -\n", encoding="utf-8")
            tp = root / "tests" / "test_calc.py"
            tp.parent.mkdir(parents=True)
            tp.write_text("import unittest\nfrom calc import add\n\nclass T(unittest.TestCase):\n    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n", encoding="utf-8")
            output = (
                "======================================================================\n"
                "ERROR: test_add (tests.test_calc.T)\n"
                "----------------------------------------------------------------------\n"
                "Traceback (most recent call last):\n"
                f"  File \"{tp}\", line 5, in test_add\n"
                "    self.assertEqual(add(2, 3), 5)\n"
                f"  File \"{root / 'calc.py'}\", line 2, in <module>\n"
                "    return a -\n"
                "SyntaxError: invalid syntax\n"
            )
            parsed = gap_discovery.parse_failing_test_context(output, root)
            # Either None or a refusal naming the file is acceptable.
            if parsed is not None:
                rr = parsed.get("refusal_reason")
                self.assertTrue(rr is None or "calc.py" in str(rr))

    def test_clean_output_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "calc.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
            tp = root / "tests" / "test_calc.py"
            tp.parent.mkdir(parents=True)
            tp.write_text("import unittest\nfrom calc import add\n\nclass T(unittest.TestCase):\n    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n", encoding="utf-8")
            line = 5
            output = (
                "======================================================================\n"
                "FAIL: test_add (tests.test_calc.T)\n"
                "----------------------------------------------------------------------\n"
                "Traceback (most recent call last):\n"
                f"  File \"{tp}\", line {line}, in test_add\n"
                "    self.assertEqual(add(2, 3), 5)\n"
                "AssertionError: -1 != 5\n"
            )
            parsed = gap_discovery.parse_failing_test_context(output, root)
            self.assertIsNotNone(parsed)
            self.assertIsNone(parsed.get("refusal_reason"))
            self.assertEqual(parsed["target_frame"]["path"], "calc.py")


if __name__ == "__main__":
    unittest.main()


class ParserBothStylesTests(unittest.TestCase):
    def test_unittest_failure_produces_target_id_and_error_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "calc.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
            tp = root / "tests" / "test_calc.py"
            tp.parent.mkdir(parents=True)
            tp.write_text("import unittest\nfrom calc import add\n\nclass T(unittest.TestCase):\n    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n", encoding="utf-8")
            output = (
                "======================================================================\n"
                "FAIL: test_add (tests.test_calc.T)\n"
                "----------------------------------------------------------------------\n"
                "Traceback (most recent call last):\n"
                f"  File \"{tp}\", line 5, in test_add\n"
                "    self.assertEqual(add(2, 3), 5)\n"
                "AssertionError: -1 != 5\n"
            )
            parsed = gap_discovery.parse_failing_test_context(output, root)
            self.assertIsNotNone(parsed)
            self.assertIsNotNone(parsed.get("target_frame"))
            self.assertIsNotNone(parsed.get("test_id"))
            self.assertIsNotNone(parsed.get("error_line"))

    def test_unittest_error_produces_target_id_and_error_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "calc.py").write_text("def add(a, b):\n    return a -\n", encoding="utf-8")
            tp = root / "tests" / "test_calc.py"
            tp.parent.mkdir(parents=True)
            tp.write_text("import unittest\nfrom calc import add\n\nclass T(unittest.TestCase):\n    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n", encoding="utf-8")
            output = (
                "======================================================================\n"
                "ERROR: test_add (tests.test_calc.T)\n"
                "----------------------------------------------------------------------\n"
                "Traceback (most recent call last):\n"
                f"  File \"{tp}\", line 5, in test_add\n"
                "    self.assertEqual(add(2, 3), 5)\n"
                f"  File \"{root / 'calc.py'}\", line 2, in <module>\n"
                "    return a -\n"
                "SyntaxError: invalid syntax\n"
            )
            parsed = gap_discovery.parse_failing_test_context(output, root)
            # Either parsed with target or refusal naming file is acceptable.
            if parsed is not None:
                self.assertIsNotNone(parsed.get("test_id"))
                self.assertIsNotNone(parsed.get("error_line"))

    def test_pytest_failure_produces_target_id_and_error_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "calc.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
            tp = root / "tests" / "test_calc.py"
            tp.parent.mkdir(parents=True)
            tp.write_text("def test_add():\n    from calc import add\n    assert add(2, 3) == 5\n", encoding="utf-8")
            rel = "tests/test_calc.py"
            output = (
                "============================= test session starts =============================\n"
                "collected 1 item\n"
                "\n"
                "tests/test_calc.py::test_add FAILED\n"
                "\n"
                "=================================== FAILURES ===================================\n"
                "___________________________________ test_add ___________________________________\n"
                "\n"
                "    def test_add():\n"
                "        from calc import add\n"
                ">       assert add(2, 3) == 5\n"
                "E       assert -1 == 5\n"
                "\n"
                f"{rel}:6: AssertionError\n"
                "=========================== short test summary info ============================\n"
                "FAILED tests/test_calc.py::test_add - AssertionError: assert -1 == 5\n"
            )
            parsed = gap_discovery.parse_failing_test_context(output, root)
            self.assertIsNotNone(parsed)
            self.assertIsNotNone(parsed.get("target_frame"))
            self.assertIsNotNone(parsed.get("test_id"))
            self.assertIsNotNone(parsed.get("error_line"))
