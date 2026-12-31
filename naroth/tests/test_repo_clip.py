"""Tests for naroth_cli.repo.clip boundary handling."""
import unittest

from naroth_cli import repo as repo_mod


class RepoClipBoundaryTests(unittest.TestCase):
    def test_clip_nonpositive_and_unit_limits(self):
        text = "abcdef"
        self.assertEqual(repo_mod.clip(text, 0), "")
        self.assertEqual(repo_mod.clip(text, 1), "a")
        self.assertEqual(repo_mod.clip(text, 3), "a\n[output truncated]\nef")
        self.assertEqual(repo_mod.clip(text, 10), text)
