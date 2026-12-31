"""Tests for the literal provenance gate."""
from __future__ import annotations

import difflib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from naroth_cli import literal_provenance as gate

NAROTH_DIR = Path(__file__).resolve().parents[1]


def make_diff(old, new, path="calc.py"):
    return "".join(
        difflib.unified_diff(
            old.splitlines(True),
            new.splitlines(True),
            fromfile="a/" + path,
            tofile="b/" + path,
        )
    )


CLIP_OLD = (
    "def clip(text, n):\n"
    "    return text if len(text) <= n else text[: n // 2] + \"...\" + text[-n // 2:]\n"
)


class LiteralProvenanceTests(unittest.TestCase):
    def test_clip_guard_literal_from_docstring_passes(self):
        old = (
            "def clip(text, n):\n"
            "    \"\"\"Return at most n characters. A limit below 1 returns \"\".\"\"\"\n"
            "    return text if len(text) <= n else text[: n // 2] + \"...\" + text[-n // 2:]\n"
        )
        new = (
            "def clip(text, n):\n"
            "    \"\"\"Return at most n characters. A limit below 1 returns \"\".\"\"\"\n"
            "    if n < 1:\n"
            "        return \"\"\n"
            "    return text if len(text) <= n else text[: n // 2] + \"...\" + text[-n // 2:]\n"
        )
        test = (
            "import unittest\n"
            "from calc import clip\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_clip(self):\n"
            "        self.assertEqual(clip(\"abcdef\", 0), \"\")\n"
            "        self.assertEqual(clip(\"abcdef\", 1), \"a\")\n"
            "        self.assertEqual(clip(\"abcdef\", 4), \"ab...ef\")\n"
        )
        report = gate.analyze(make_diff(old, new), test)
        self.assertEqual(report["verdict"], "pass")
        self.assertEqual(report["exit_code"], 0)
        one = next(row for row in report["literals"] if row["literal"] == "1")
        self.assertEqual(one["verdict"], "spec_literal")
        self.assertIn("docstring", one["sources"])
        empty = next(row for row in report["literals"] if row["literal"] == "''")
        self.assertEqual(empty["verdict"], "spec_literal")
        self.assertIn("docstring", empty["sources"])

    def test_literal_from_function_source_passes(self):
        new = (
            "def clip(text, n):\n"
            "    if n <= 2:\n"
            "        return text[:2]\n"
            "    return text if len(text) <= n else text[: n // 2] + \"...\" + text[-n // 2:]\n"
        )
        test = (
            "import unittest\n"
            "from calc import clip\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_clip(self):\n"
            "        self.assertEqual(clip(\"abcdef\", 4), \"ab...ef\")\n"
        )
        report = gate.analyze(make_diff(CLIP_OLD, new), test)
        self.assertEqual(report["verdict"], "pass")
        self.assertEqual(report["exit_code"], 0)
        two = next(row for row in report["literals"] if row["literal"] == "2")
        self.assertEqual(two["verdict"], "spec_literal")
        self.assertIn("function_source", two["sources"])

    def test_literal_from_module_constant_passes(self):
        old = (
            "MAX_WIDTH = 10\n\n"
            "def clip(text, n):\n"
            "    return text if len(text) <= n else text[: n // 2] + \"...\" + text[-n // 2:]\n"
        )
        new = (
            "MAX_WIDTH = 10\n\n"
            "def clip(text, n):\n"
            "    if n > 10:\n"
            "        n = 10\n"
            "    return text if len(text) <= n else text[: n // 2] + \"...\" + text[-n // 2:]\n"
        )
        test = (
            "import unittest\n"
            "from calc import clip\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_clip(self):\n"
            "        self.assertEqual(clip(\"abcdef\", 4), \"ab...ef\")\n"
        )
        report = gate.analyze(make_diff(old, new), test)
        self.assertEqual(report["verdict"], "pass")
        self.assertEqual(report["exit_code"], 0)
        ten = next(row for row in report["literals"] if row["literal"] == "10")
        self.assertEqual(ten["verdict"], "spec_literal")
        self.assertIn("module_constant", ten["sources"])

    def test_clip_guard_literal_only_in_test_is_test_ast_literal(self):
        new = (
            "def clip(text, n):\n"
            "    if n <= 1:\n"
            "        return text[:n]\n"
            "    return text if len(text) <= n else text[: n // 2] + \"...\" + text[-n // 2:]\n"
        )
        test = (
            "import unittest\n"
            "from calc import clip\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_clip(self):\n"
            "        self.assertEqual(clip(\"abcdef\", 0), \"\")\n"
            "        self.assertEqual(clip(\"abcdef\", 1), \"a\")\n"
            "        self.assertEqual(clip(\"abcdef\", 4), \"ab...ef\")\n"
        )
        report = gate.analyze(make_diff(CLIP_OLD, new), test)
        self.assertEqual(report["verdict"], "test_ast_literal")
        self.assertEqual(report["exit_code"], 1)
        one = next(row for row in report["literals"] if row["literal"] == "1")
        self.assertEqual(one["verdict"], "test_ast_literal")
        self.assertEqual(one["sources"], ["test_file_expected_or_assertion"])

    def test_unexplained_literal_is_flagged(self):
        new = (
            "def clip(text, n):\n"
            "    if n < 42:\n"
            "        return text[:n]\n"
            "    return text if len(text) <= n else text[: n // 2] + \"...\" + text[-n // 2:]\n"
        )
        test = (
            "import unittest\n"
            "from calc import clip\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_clip(self):\n"
            "        self.assertEqual(clip(\"abcdef\", 4), \"ab...ef\")\n"
        )
        report = gate.analyze(make_diff(CLIP_OLD, new), test)
        self.assertEqual(report["verdict"], "unexplained")
        self.assertEqual(report["exit_code"], 2)
        novel = next(row for row in report["literals"] if row["literal"] == "42")
        self.assertEqual(novel["verdict"], "unexplained")
        self.assertEqual(novel["sources"], ["nowhere"])

    def test_observed_call_literal_passes(self):
        new = (
            "def clip(text, n):\n"
            "    if n < 42:\n"
            "        return text[:n]\n"
            "    return text if len(text) <= n else text[: n // 2] + \"...\" + text[-n // 2:]\n"
        )
        test = (
            "import unittest\n"
            "from calc import clip\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_clip(self):\n"
            "        self.assertEqual(clip(\"abcdef\", 4), \"ab...ef\")\n"
        )
        observed = "clip(42)"
        report = gate.analyze(make_diff(CLIP_OLD, new), test, observed)
        self.assertEqual(report["verdict"], "pass")
        self.assertEqual(report["exit_code"], 0)
        novel = next(row for row in report["literals"] if row["literal"] == "42")
        self.assertEqual(novel["verdict"], "spec_literal")
        self.assertIn("observed_call", novel["sources"])

    def test_clean_diff_without_added_literals_passes(self):
        old = "def add(a, b):\n    return a - b\n"
        new = "def add(a, b):\n    return a + b\n"
        test = (
            "import unittest\n"
            "from calc import add\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_add(self):\n"
            "        self.assertEqual(add(2, 3), 5)\n"
        )
        report = gate.analyze(make_diff(old, new), test)
        self.assertEqual(report["verdict"], "pass")
        self.assertEqual(report["exit_code"], 0)
        self.assertEqual(report["literals"], [])

    def test_test_literal_outranks_spec_literal_in_same_diff(self):
        new = (
            "def clip(text, n):\n"
            "    if n < 1:\n"
            "        return text[:n]\n"
            "    if n <= 2:\n"
            "        return text[:2]\n"
            "    return text if len(text) <= n else text[: n // 2] + \"...\" + text[-n // 2:]\n"
        )
        test = (
            "import unittest\n"
            "from calc import clip\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_clip(self):\n"
            "        self.assertEqual(clip(\"abcdef\", 1), \"a\")\n"
            "        self.assertEqual(clip(\"abcdef\", 4), \"ab...ef\")\n"
        )
        report = gate.analyze(make_diff(CLIP_OLD, new), test)
        self.assertEqual(report["verdict"], "test_ast_literal")
        self.assertEqual(report["exit_code"], 1)

    def test_cli_exit_codes_and_json_report(self):
        old = "def add(a, b):\n    return a - b\n"
        good_new = "def add(a, b):\n    return b + a\n"
        test = (
            "import unittest\n"
            "from calc import add, clip\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_add(self):\n"
            "        self.assertEqual(add(2, 3), 5)\n"
            "    def test_clip(self):\n"
            "        self.assertEqual(clip(\"abcdef\", 1), \"a\")\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            test_path = root / "test_calc.py"
            test_path.write_text(test, encoding="utf-8")
            cases = [
                ("pass.diff", make_diff(CLIP_OLD, good_new), 0, "pass"),
                (
                    "test_ast.diff",
                    make_diff(
                        CLIP_OLD,
                        "def clip(text, n):\n"
                        "    if n <= 1:\n"
                        "        return text[:n]\n"
                        "    return text\n",
                    ),
                    1,
                    "test_ast_literal",
                ),
                (
                    "unexplained.diff",
                    make_diff(
                        CLIP_OLD,
                        "def clip(text, n):\n"
                        "    if n < 42:\n"
                        "        return text[:n]\n"
                        "    return text\n",
                    ),
                    2,
                    "unexplained",
                ),
            ]
            env = dict(os.environ)
            env["PYTHONPATH"] = str(NAROTH_DIR)
            for name, diff_text, expected_code, expected_verdict in cases:
                diff_path = root / name
                diff_path.write_text(diff_text, encoding="utf-8")
                proc = subprocess.run(
                    [sys.executable, "-B", "-m", "naroth_cli.literal_provenance",
                     str(diff_path), str(test_path)],
                    cwd=NAROTH_DIR,
                    env=env,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(proc.returncode, expected_code, proc.stderr)
                report = json.loads(proc.stdout)
                self.assertEqual(report["verdict"], expected_verdict)


    def test_none_language_constant_passes(self):
        old = "def f(x):\n    return x\n"
        new = "def f(x):\n    if x is None:\n        return None\n    return x\n"
        test = "import unittest\nfrom calc import f\n\nclass T(unittest.TestCase):\n    def test_f(self):\n        self.assertEqual(f(1), 1)\n"
        report = gate.analyze(make_diff(old, new), test)
        self.assertEqual(report["verdict"], "pass")
        none_row = next(row for row in report["literals"] if row["literal"] == "None")
        self.assertEqual(none_row["verdict"], "spec_literal")
        self.assertIn("language_constant", none_row["sources"])

    def test_test_only_number_still_fails(self):
        old = "def f(x):\n    return x\n"
        new = "def f(x):\n    if x == 7:\n        return x\n    return x\n"
        test = "import unittest\nfrom calc import f\n\nclass T(unittest.TestCase):\n    def test_f(self):\n        self.assertEqual(f(7), 7)\n"
        report = gate.analyze(make_diff(old, new), test)
        self.assertEqual(report["verdict"], "test_ast_literal")

if __name__ == "__main__":
    unittest.main()
