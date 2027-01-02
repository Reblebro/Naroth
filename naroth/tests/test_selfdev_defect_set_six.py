"""Standalone failing tests for the sixth self-development defect set."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from naroth_cli import config, discovery_context, repo, selfdev_receipt, skills, theme


class TestSelfDevelopmentDefectSetSix(unittest.TestCase):
    def test_terminal_reflow_defaults_on(self):
        self.assertIs(theme.terminal_reflow_enabled({}), True)

    def test_normalize_path_accepts_300_chars(self):
        self.assertEqual(skills._normalize_path("a" * 300), "a" * 300)

    def test_read_regular_accepts_exact_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "f.txt"
            path.write_bytes(b"a" * 10)
            raw, text = config._read_regular(path, 10, "f")
            self.assertEqual(text, "a" * 10)

    def test_clip_default_keeps_short_text(self):
        self.assertEqual(repo.clip("abc"), "abc")

    def test_is_test_path_recognizes_test_suffix(self):
        self.assertTrue(discovery_context._is_test_path("foo_test.py"))

    def test_protected_change_path_flags_tests_suffix(self):
        self.assertTrue(selfdev_receipt._protected_change_path("foo_tests.py"))


if __name__ == "__main__":
    unittest.main()