import contextlib
import importlib.util
import io
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

TOOL = Path(__file__).resolve().parent / "tools" / "verify_mutation_record.py"
SPEC = importlib.util.spec_from_file_location("verify_mutation_record", TOOL)
checker = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(checker)

CLEAN_RECORD = r"""# Test mutation record

### Running list of modules swept (rounds 12-34)

| Module | Rounds | Mutants |
|---|---|---|
| `alpha.py` | 12 | 5 |
| `beta.py` | 13 | 1 |
| `script.sh` | 14 | 1 |

Running totals across rounds 12-34: **3 distinct modules, 7 mutants**
(round 12: 5, round 13: 1, round 14: 1).

## Mutation results

| ID | Module:line | Exact mutation (old -> new) | Result |
|---|---|---|---|
| R12-A01 | `alpha.py:1` | `x = 1` -> `x = 2` | KILLED (rc=1, 0.01s) |
| R12-A02 | `alpha.py:2` | `y = 1` -> `y = 2` | KILLED (rc=1, 0.01s) |
| R12-A03 | `naroth/alpha.py:3` | `if x: y = 2 \| 3` -> `if x: y = 2` | KILLED (rc=1, 0.01s) |
| R12-A04 | `alpha.py:4` | `pattern = r"\\d+"` -> `pattern = r"\\w+"` | KILLED (rc=1, 0.01s) |
| R12-A05 | `alpha.py:5` | `if x:\n    y = 2` -> `if x:\n    y = 3` | KILLED (rc=1, 0.01s) |
| R13-B01 | `beta.py:1` | `z = 1` -> `z = 2` | KILLED (rc=1, 0.01s) |
| R14-S01 | `script.sh:1` | `echo ok` -> `echo no` | KILLED (rc=1, 0.01s) |
| R12-A01 | `alpha.py:1` | `x = 1` -> `x = 2` | Add an assertion. |

Remaining unswept Naroth production Python files: **none**.
"""

ALPHA_SOURCE = 'x = 1\ny = 1\nif x: y = 2 | 3\npattern = r"\\d+"\nif x:\n    y = 2\n'
ROW_A02 = (
    "| R12-A02 | `alpha.py:2` | `y = 1` -> `y = 2` | "
    "KILLED (rc=1, 0.01s) |"
)
ROW_A01 = (
    "| R12-A01 | `alpha.py:1` | `x = 1` -> `x = 2` | "
    "KILLED (rc=1, 0.01s) |"
)


class VerifyMutationRecordTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.workspace = Path(self.tmp.name)
        self.root = self.workspace / "naroth"
        (self.root / "docs").mkdir(parents=True)
        (self.root / "alpha.py").write_text(ALPHA_SOURCE)
        (self.root / "beta.py").write_text("z = 1\n")
        (self.workspace / "script.sh").write_text("echo ok\n")
        self.record = self.root / "docs" / "suite-doctor-mutation-record.md"
        self.record.write_text(CLEAN_RECORD)

    def run_checker(self, record=None, root=None):
        out = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = checker.main(
                [
                    "--record",
                    str(record or self.record),
                    "--root",
                    str(root or self.root),
                ]
            )
        return rc, out.getvalue(), err.getvalue()

    def row_line(self, row):
        return CLEAN_RECORD.splitlines().index(row) + 1

    def test_clean_record_passes(self):
        rc, out, err = self.run_checker()
        self.assertEqual(rc, 0)
        self.assertEqual(err, "")
        self.assertEqual(len(out.splitlines()), 1)
        self.assertIn("OK: verified 7 mutation rows, 3 modules, 7 mutants", out)
        self.assertIn("unswept production Python files: none", out)

    def test_split_row_fails(self):
        line_no = self.row_line(ROW_A02)
        variants = [
            (
                "ends without closing pipe",
                "| R12-A02 | `alpha.py:2` | `y = 1` ->\n"
                "`y = 2` | KILLED (rc=1, 0.01s) |",
                "starting and ending with '|'",
            ),
            (
                "split at cell boundary",
                "| R12-A02 | `alpha.py:2` |\n"
                "`y = 1` -> `y = 2` | KILLED (rc=1, 0.01s) |",
                "with 4 or 5 cells, got 2",
            ),
            (
                "unterminated escape",
                "| R12-A02 | `alpha.py:2` | `y = 1` -> `y = 2` | "
                "KILLED (rc=1, 0.01s) \\|",
                "starting and ending with '|'",
            ),
        ]
        for label, replacement, reason in variants:
            with self.subTest(label=label):
                text = CLEAN_RECORD.replace(ROW_A02, replacement, 1)
                self.assertNotEqual(text, CLEAN_RECORD)
                self.record.write_text(text)
                rc, out, _ = self.run_checker()
                self.assertNotEqual(rc, 0)
                self.assertIn("FAIL:", out)
                self.assertIn(f"line {line_no}: split row", out)
                self.assertIn("one physical line", out)
                self.assertIn(reason, out)
                self.assertNotIn("duplicate mutation ID", out)
                self.assertNotIn("stale old span", out)

    def test_duplicate_id_fails(self):
        text = CLEAN_RECORD.replace(ROW_A02, ROW_A02.replace("R12-A02", "R12-A01", 1), 1)
        self.assertNotEqual(text, CLEAN_RECORD)
        self.record.write_text(text)
        rc, out, _ = self.run_checker()
        self.assertNotEqual(rc, 0)
        self.assertIn("duplicate mutation ID R12-A01", out)
        self.assertIn(f"first used at line {self.row_line(ROW_A01)}", out)
        self.assertNotIn("split row", out)
        self.assertNotIn("stale old span", out)
        self.assertNotIn("running total mismatch", out)

    def test_stale_span_fails(self):
        (self.root / "alpha.py").write_text("x = 999\ny = 1\n")
        rc, out, _ = self.run_checker()
        self.assertNotEqual(rc, 0)
        self.assertIn("R12-A01", out)
        self.assertIn("stale old span in alpha.py", out)
        self.assertIn("expected exactly 1 source match, found 0", out)
        self.assertNotIn("split row", out)
        self.assertNotIn("duplicate mutation ID", out)
        self.assertNotIn("running total mismatch", out)

    def test_wrong_total_fails(self):
        variants = [
            (
                "wrong declared module count",
                CLEAN_RECORD.replace(
                    "**3 distinct modules, 7 mutants**",
                    "**4 distinct modules, 7 mutants**",
                    1,
                ),
                "running total mismatch: declared 4 distinct modules",
            ),
            (
                "wrong declared mutant count",
                CLEAN_RECORD.replace(
                    "**3 distinct modules, 7 mutants**",
                    "**3 distinct modules, 8 mutants**",
                    1,
                ),
                "running total mismatch: declared 8 mutants",
            ),
            (
                "wrong breakdown total",
                CLEAN_RECORD.replace(
                    "(round 12: 5, round 13: 1, round 14: 1).",
                    "(round 12: 6, round 13: 1, round 14: 1).",
                    1,
                ),
                "running total mismatch: round breakdown sums to 8",
            ),
            (
                "wrong breakdown round",
                CLEAN_RECORD.replace(
                    "(round 12: 5, round 13: 1, round 14: 1).",
                    "(round 12: 5, round 13: 1, round 15: 1).",
                    1,
                ),
                "running total mismatch: breakdown rounds",
            ),
            (
                "wrong module row count",
                CLEAN_RECORD.replace(
                    "| `alpha.py` | 12 | 5 |",
                    "| `alpha.py` | 12 | 8 |",
                    1,
                ),
                "running total mismatch: module alpha.py lists 8 mutants",
            ),
            (
                "wrong heading round range",
                CLEAN_RECORD.replace(
                    "### Running list of modules swept (rounds 12-34)",
                    "### Running list of modules swept (rounds 12-35)",
                    1,
                ),
                "running total mismatch: running list heading rounds 12-35",
            ),
        ]
        for label, text, expected in variants:
            with self.subTest(label=label):
                self.assertNotEqual(text, CLEAN_RECORD)
                self.record.write_text(text)
                rc, out, _ = self.run_checker()
                self.assertNotEqual(rc, 0)
                self.assertIn("FAIL:", out)
                self.assertIn(expected, out)
                self.assertNotIn("split row", out)
                self.assertNotIn("duplicate mutation ID", out)
                self.assertNotIn("stale old span", out)

    def test_sweep_python_module_without_rows_fails(self):
        text = CLEAN_RECORD.replace(
            "| `script.sh` | 14 | 1 |",
            "| `script.sh` | 14 | 1 |\n| `gamma.py` | 15 | 1 |",
            1,
        ).replace(
            "**3 distinct modules, 7 mutants**",
            "**4 distinct modules, 8 mutants**",
            1,
        ).replace(
            "(round 12: 5, round 13: 1, round 14: 1).",
            "(round 12: 5, round 13: 1, round 14: 1, round 15: 1).",
            1,
        )
        self.assertNotEqual(text, CLEAN_RECORD)
        self.record.write_text(text)
        rc, out, _ = self.run_checker()
        self.assertNotEqual(rc, 0)
        self.assertIn(
            "production Python module in sweep list has no mutation rows: "
            "gamma.py (lists 1 mutants)",
            out,
        )
        self.assertIn("running total mismatch: round 15 lists 1 mutants", out)
        self.assertNotIn("split row", out)
        self.assertNotIn("duplicate mutation ID", out)
        self.assertNotIn("stale old span", out)

    def test_missing_unswept_statement_fails(self):
        text = CLEAN_RECORD.replace(
            "Remaining unswept Naroth production Python files: **none**.\n", "", 1
        )
        self.assertNotEqual(text, CLEAN_RECORD)
        self.record.write_text(text)
        rc, out, _ = self.run_checker()
        self.assertNotEqual(rc, 0)
        self.assertIn(
            "record does not state the remaining unswept production Python files list",
            out,
        )
        self.assertNotIn("split row", out)
        self.assertNotIn("duplicate mutation ID", out)
        self.assertNotIn("stale old span", out)

    def test_missing_source_fails(self):
        (self.root / "alpha.py").unlink()
        rc, out, _ = self.run_checker()
        self.assertNotEqual(rc, 0)
        self.assertIn("source file missing: alpha.py", out)
        self.assertIn("source file missing: naroth/alpha.py", out)
        self.assertNotIn("split row", out)
        self.assertNotIn("duplicate mutation ID", out)

    def test_malformed_or_missing_structure_fails(self):
        variants = [
            (
                "malformed mutation row",
                CLEAN_RECORD.replace(
                    "`y = 1` -> `y = 2`", "broken", 1
                ),
                "malformed mutation row R12-A02",
            ),
            (
                "missing running list heading",
                CLEAN_RECORD.replace(
                    "### Running list of modules swept (rounds 12-34)\n", "", 1
                ),
                "missing the '### Running list of modules swept",
            ),
            (
                "missing totals line",
                CLEAN_RECORD.replace(
                    "Running totals across rounds 12-34: "
                    "**3 distinct modules, 7 mutants**\n",
                    "",
                    1,
                ),
                "missing the 'Running totals across rounds ...' totals line",
            ),
        ]
        for label, text, expected in variants:
            with self.subTest(label=label):
                self.assertNotEqual(text, CLEAN_RECORD)
                self.record.write_text(text)
                rc, out, _ = self.run_checker()
                self.assertNotEqual(rc, 0)
                self.assertIn("FAIL:", out)
                self.assertIn(expected, out)
                self.assertNotIn("split row", out)
                self.assertNotIn("duplicate mutation ID", out)
                self.assertNotIn("stale old span", out)

    def test_missing_record_fails(self):
        missing = self.root / "docs" / "missing-record.md"
        rc, out, _ = self.run_checker(record=missing)
        self.assertNotEqual(rc, 0)
        self.assertIn("FAIL: cannot read record", out)

    def test_cli_entrypoint_passes(self):
        out = io.StringIO()
        with patch.object(
            sys,
            "argv",
            [str(TOOL), "--record", str(self.record), "--root", str(self.root)],
        ), contextlib.redirect_stdout(out):
            with self.assertRaises(SystemExit) as raised:
                runpy.run_path(str(TOOL), run_name="__main__")
        self.assertEqual(raised.exception.code, 0)
        self.assertIn("OK: verified 7 mutation rows, 3 modules, 7 mutants", out.getvalue())


if __name__ == "__main__":
    unittest.main()
