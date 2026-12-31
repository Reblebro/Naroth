"""Standalone failing tests for the third self-development defect set."""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from naroth_cli import diff_command, repo_answers, talk, undo_journal


class _Session:
    def __init__(self, repo):
        self.repo = repo


class TestSelfDevelopmentDefectSetThree(unittest.TestCase):
    def test_clean_quote_removes_two_quote_characters(self):
        self.assertEqual(diff_command._clean_quote("\"\""), "")

    def test_files_text_ignores_whitespace_only_changed_files(self):
        report = {"changed_files": ["   ", "a.py"]}
        self.assertEqual(talk._files_text(report), "a.py")

    def test_clean_entry_reads_the_mode_key(self):
        entry = undo_journal._clean_entry({"path": "a.py", "mode": 0o600})
        self.assertEqual(entry["mode"], 0o600)

    def test_undo_journal_path_rejects_unsafe_home_with_value_error(self):
        with self.assertRaises(ValueError):
            undo_journal.undo_journal_path(home=Path("/"))

    def test_diff_counts_includes_the_last_section(self):
        diff = (
            "diff --git a/a.py b/a.py\n"
            "--- a/a.py\n"
            "+++ b/a.py\n"
            "@@ -0,0 +1 @@\n"
            "+added\n"
        )
        self.assertEqual(diff_command._diff_counts(diff), [("a.py", 1, 0, False)])

    def test_count_unit_recognizes_a_function_count_question(self):
        self.assertEqual(repo_answers._count_unit("how many functions"), "functions")

    def test_show_target_skips_symlink_candidates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "target.txt"
            target.write_text("ok", encoding="utf-8")
            link = root / "link.txt"
            link.symlink_to(target)
            session = _Session(root)
            report = {"changed_files": ["link.txt"]}
            self.assertEqual(talk._show_target(session, report, ""), (None, None))

    def test_atomic_restore_replaces_file_and_cleans_temp_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "a.txt"
            path.write_text("old", encoding="utf-8")
            undo_journal._atomic_restore(path, b"new", 0o644)
            self.assertEqual(path.read_text(encoding="utf-8"), "new")
            self.assertEqual(list(root.glob(".naroth-undo-*")), [])
