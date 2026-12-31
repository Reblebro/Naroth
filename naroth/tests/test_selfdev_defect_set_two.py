"""Standalone failing tests for the second self-development defect set."""
from __future__ import annotations

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from naroth_cli import (
    levels,
    presenter,
    repo,
    repo_format,
    selfdev,
    symbol_graph,
    undo_command,
    voice,
)


class TestSelfDevelopmentDefectSetTwo(unittest.TestCase):
    def test_resolve_budgets_accepts_timeout_at_level_cap(self):
        budgets = levels.resolve_budgets("Simple", test_timeout=60)
        assert budgets["test_timeout"] == 60

    def test_history_too_old_ignores_blank_changed_entries(self):
        class Session:
            folded_tasks = 0
            turns = [{"kind": "task", "changed": ["   "]}]

        assert undo_command._history_too_old(Session()) is False

    def test_has_protected_path_matches_uppercase_secret_name(self):
        assert repo.has_protected_path(".ENV") is True

    def test_frame_interval_keeps_fractional_value(self):
        p = presenter.SessionPresenter(writer=lambda text: None, frame_interval=0.5)
        assert p.frame_interval == 0.5

    def test_goal_key_sorts_remaining_tokens(self):
        assert selfdev._goal_key("fix beta alpha") == "alpha beta"

    def test_clean_pair_rejects_blank_module_name(self):
        assert symbol_graph._clean_pair("   ", "fn") is None

    def test_arguments_body_uses_singular_noun_for_one_argument(self):
        body = repo_format._arguments_body(
            {"name": "f", "rel": "a.py", "line": 1, "args": ["x"]}
        )
        assert "takes 1 argument:" in body

    def test_approve_paths_line_removes_duplicate_paths(self):
        line = voice.approve_paths_line("Smart", ["a.py", "a.py"])
        assert line == "Exact path that will change: a.py."
