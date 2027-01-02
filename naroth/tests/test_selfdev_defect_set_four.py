"""Standalone failing tests for the fourth self-development defect set."""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from naroth_cli import full_access, repo_format, skills


class TestSelfDevelopmentDefectSetFour(unittest.TestCase):
    def test_normalize_path_rejects_parent_traversal(self):
        self.assertIsNone(skills._normalize_path("../x"))

    def test_is_there_symbol_name_handles_mixed_case(self):
        self.assertEqual(repo_format._is_there_symbol_name("Is There Foo"), "Foo")

    def test_has_symlink_component_detects_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "target.txt"
            target.write_text("ok", encoding="utf-8")
            link = root / "link"
            link.symlink_to(target)
            self.assertTrue(full_access._has_symlink_component(link))
