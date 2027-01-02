"""Standalone failing tests for the eighth self-development defect set."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from naroth_cli import chat, diff_command, full_access, levels, repo_format, session_resume, symbol_graph, undo_command
from naroth_cli.config import CliError


def test_get_level_rejects_unknown_level():
    raised = False
    try:
        levels.get_level("not-a-level")
    except CliError:
        raised = True
    assert raised is True


def test_clean_init_line_default_limit_keeps_text():
    assert chat._clean_init_line("hello") == "hello"


def test_clean_quote_strips_single_quotes():
    assert diff_command._clean_quote("'abc'") == "abc"


def test_clean_pair_rejects_empty_module():
    assert symbol_graph._clean_pair("", "fn") is None


def test_history_too_old_any_changed_item():
    class Session:
        pass

    session = Session()
    session.folded_tasks = 0
    session.turns = [{"kind": "task", "changed": ["a", ""]}]
    assert undo_command._history_too_old(session) is True


def test_strip_voice_prefix_removes_prefix():
    assert repo_format._strip_voice_prefix("Repo check: hello") == "hello"


def test_has_symlink_component_detects_symlink():
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "real"
        target.write_text("x", encoding="utf-8")
        link = Path(tmp) / "link"
        link.symlink_to(target)
        assert full_access._has_symlink_component(link) is True


def test_valid_number_accepts_max_int():
    assert session_resume._valid_number(999_999_999) == 999_999_999
