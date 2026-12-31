"""Round 152 tests: exception expectation sent to planner."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from naroth_cli import gap_discovery


def _make_repo(root: Path, calc: str, test: str) -> Path:
    repo = root / "repo"
    repo.mkdir()
    (repo / "calc.py").write_text(calc, encoding="utf-8")
    (repo / "tests").mkdir()
    (repo / "tests" / "test_calc.py").write_text(test, encoding="utf-8")
    import subprocess
    subprocess.run(["git", "init", "-q"], cwd=str(repo), check=True)
    subprocess.run(["git", "config", "user.email", "t@t"], cwd=str(repo), check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=str(repo), check=True)
    subprocess.run(["git", "add", "."], cwd=str(repo), check=True)
    subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=str(repo), check=True)
    return repo


class TestRound152ExceptionExpectation(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.root = Path(self.td.name)

    def tearDown(self):
        self.td.cleanup()

    def _parse(self, test_src, line_marker="assertRaises"):
        calc = "def f(x):\n    return x\n"
        test = test_src
        repo = _make_repo(self.root, calc, test)
        test_path = repo / "tests" / "test_calc.py"
        text = test_path.read_text(encoding="utf-8")
        line_no = next(i for i, l in enumerate(text.splitlines(), 1) if line_marker in l)
        output = (
            "======================================================================\n"
            "FAIL: test_f (tests.test_calc.T)\n"
            "----------------------------------------------------------------------\n"
            "Traceback (most recent call last):\n"
            f"  File \"{test_path}\", line {line_no}, in test_f\n"
            "    ...\n"
            "AssertionError: ...\n"
        )
        # rebuild output with the actual assertion line
        assertion_line = text.splitlines()[line_no - 1].strip()
        output = (
            "======================================================================\n"
            "FAIL: test_f (tests.test_calc.T)\n"
            "----------------------------------------------------------------------\n"
            "Traceback (most recent call last):\n"
            f"  File \"{test_path}\", line {line_no}, in test_f\n"
            f"    {assertion_line}\n"
            "AssertionError: ...\n"
        )
        return gap_discovery.parse_failing_test_context(output, repo), test_path

    def test_expected_exception_reaches_planner(self):
        test_src = (
            "import unittest\nfrom calc import f\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_f(self):\n"
            "        with self.assertRaises(ValueError):\n"
            "            f(1)\n"
        )
        parsed, _ = self._parse(test_src, "assertRaises")
        self.assertIsNotNone(parsed)
        self.assertIsNone(parsed["refusal_reason"], parsed.get("refusal_reason"))
        sp = parsed.get("spec_packet")
        self.assertIsNotNone(sp)
        ee = sp.get("expected_exception")
        self.assertIsNotNone(ee)
        self.assertEqual(ee.get("exception"), "ValueError")

    def test_assert_raises_regex_yields_pattern(self):
        test_src = (
            "import unittest\nfrom calc import f\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_f(self):\n"
            "        with self.assertRaisesRegex(ValueError, r\"bad input\"):\n"
            "            f(1)\n"
        )
        parsed, _ = self._parse(test_src, "assertRaisesRegex")
        self.assertIsNotNone(parsed)
        sp = parsed["spec_packet"]
        ee = sp["expected_exception"]
        self.assertEqual(ee.get("exception"), "ValueError")
        self.assertEqual(ee.get("pattern"), "bad input")

    def test_try_except_else_fail_read_as_expected(self):
        test_src = (
            "import unittest\nfrom calc import f\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_f(self):\n"
            "        try:\n"
            "            f(1)\n"
            "        except ValueError:\n"
            "            pass\n"
            "        else:\n"
            "            self.fail(\"expected ValueError\")\n"
        )
        parsed, _ = self._parse(test_src, "try:")
        self.assertIsNotNone(parsed)
        self.assertIsNone(parsed["refusal_reason"], parsed.get("refusal_reason"))
        sp = parsed["spec_packet"]
        ee = sp["expected_exception"]
        self.assertIsNotNone(ee)
        self.assertEqual(ee.get("exception"), "ValueError")

    def test_no_expected_exception_no_failing_call_refuses(self):
        # Unparseable output -> no context -> refused at core level.
        repo = self.root / "r"
        repo.mkdir()
        (repo / "calc.py").write_text("def f(x):\n    return x\n", encoding="utf-8")
        parsed = gap_discovery.parse_failing_test_context("garbage output with no traceback", repo)
        self.assertIsNone(parsed)


if __name__ == "__main__":
    unittest.main()
