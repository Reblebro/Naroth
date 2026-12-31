"""Round 151 tests: spec packet and removal of literal-value refusal."""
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


class TestRound151SpecPacket(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.root = Path(self.td.name)

    def tearDown(self):
        self.td.cleanup()

    def test_no_literal_expected_reaches_planner(self):
        calc = "def line_total(a, b):\n    return a + b\n"
        test = (
            "import unittest\nfrom calc import line_total\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_line_total(self):\n"
            "        expected = 12\n"
            "        self.assertEqual(line_total(3, 4), expected)\n"
        )
        repo = _make_repo(self.root, calc, test)
        test_path = repo / "tests" / "test_calc.py"
        line_no = next(i for i, l in enumerate(test.splitlines(), 1) if "assertEqual" in l)
        output = (
            "======================================================================\n"
            "FAIL: test_line_total (tests.test_calc.T)\n"
            "----------------------------------------------------------------------\n"
            "Traceback (most recent call last):\n"
            f"  File \"{test_path}\", line {line_no}, in test_line_total\n"
            "    self.assertEqual(line_total(3, 4), expected)\n"
            "AssertionError: 7 != 12\n"
        )
        parsed = gap_discovery.parse_failing_test_context(output, repo)
        self.assertIsNotNone(parsed)
        # With traceback present, refusal must be cleared.
        self.assertIsNone(parsed["refusal_reason"], parsed.get("refusal_reason"))
        # spec packet attached.
        sp = parsed.get("spec_packet")
        self.assertIsNotNone(sp)

    def test_spec_packet_has_six_parts(self):
        calc = "def line_total(a, b):\n    \"\"\"Compute line total.\"\"\"\n    return a + b\n"
        test = (
            "import unittest\nfrom calc import line_total\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_line_total(self):\n"
            "        expected = 12\n"
            "        self.assertEqual(line_total(3, 4), expected)\n"
        )
        repo = _make_repo(self.root, calc, test)
        test_path = repo / "tests" / "test_calc.py"
        line_no = next(i for i, l in enumerate(test.splitlines(), 1) if "assertEqual" in l)
        output = (
            "======================================================================\n"
            "FAIL: test_line_total (tests.test_calc.T)\n"
            "----------------------------------------------------------------------\n"
            "Traceback (most recent call last):\n"
            f"  File \"{test_path}\", line {line_no}, in test_line_total\n"
            "    self.assertEqual(line_total(3, 4), expected)\n"
            "AssertionError: 7 != 12\n"
        )
        parsed = gap_discovery.parse_failing_test_context(output, repo)
        sp = parsed["spec_packet"]
        self.assertIsNotNone(sp)
        for part in ("signature", "docstring", "source", "traceback", "diff", "invariants"):
            self.assertIn(part, sp, f"missing {part}")
        # signature populated
        self.assertIsNotNone(sp["signature"])
        self.assertIn("def line_total", sp["signature"])
        # source populated
        self.assertIsNotNone(sp["source"])
        # traceback populated (frames)
        self.assertTrue(sp["traceback"])
        # diff populated
        self.assertIsNotNone(sp["diff"])

    def test_no_traceback_still_refuses(self):
        # Output with no traceback frames and no literal expected value.
        root = self.root
        repo = root / "repo2"
        repo.mkdir()
        (repo / "calc.py").write_text("def f(x):\n    return x\n", encoding="utf-8")
        output = "some failure without traceback\n"
        parsed = gap_discovery.parse_failing_test_context(output, repo)
        # Either None (unparseable) or refusal_reason set.
        if parsed is not None:
            self.assertIsNotNone(parsed.get("refusal_reason"), "expected refusal reason")


if __name__ == "__main__":
    unittest.main()
