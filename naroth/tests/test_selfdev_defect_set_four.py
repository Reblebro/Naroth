"""Standalone failing tests for the fourth self-development defect set."""
from __future__ import annotations

from pathlib import PurePosixPath
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from naroth_cli import core, repo, skills


class TestSelfDevelopmentDefectSetFour(unittest.TestCase):
    def test_relpath_accepts_a_relative_path(self):
        self.assertEqual(repo.relpath("foo/bar"), PurePosixPath("foo/bar"))

    def test_normalize_path_rejects_parent_traversal(self):
        self.assertIsNone(skills._normalize_path("../x"))

    def test_validate_task_text_returns_stripped_text(self):
        self.assertEqual(core._validate_task_text("  hi  "), "hi")
