"""Standalone failing tests for the fifth self-development defect set."""
from __future__ import annotations

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from naroth_cli import literal_provenance, repo_scan, voice


class TestSelfDevelopmentDefectSetFive(unittest.TestCase):
    def test_path_text_keeps_full_limit(self):
        self.assertEqual(len(voice._path_text("a" * 300)), 240)

    def test_format_path_splits_on_tab(self):
        self.assertEqual(literal_provenance._format_path('"foo bar"\tbaz'), "foo bar")

    def test_clean_path_token_strips_brackets_and_braces(self):
        self.assertEqual(repo_scan._clean_path_token("{foo}"), "foo")

    def test_format_path_strips_short_quoted_value(self):
        self.assertEqual(literal_provenance._format_path('"ab"'), "ab")
