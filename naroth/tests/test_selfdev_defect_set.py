"""Standalone failing tests for the self-development defect set."""
from __future__ import annotations

import ast
import json
from pathlib import Path
import sys
import tempfile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from naroth_cli import (
    config,
    full_access,
    gap_discovery,
    repo_scan,
    runner,
    session_resume,
    skills,
    theme,
)


class TestSelfDevelopmentDefectSet:
    def test_load_task_plan_default_allows_more_than_one_edit(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "task.json"
            edits = [
                {"path": "a.py", "old": "a", "new": "b"},
                {"path": "c.py", "old": "c", "new": "d"},
            ]
            path.write_text(
                json.dumps({"goal": "fix two files", "edits": edits}),
                encoding="utf-8",
            )
            plan = config.load_task_plan(path)
        assert len(plan["edits"]) == 2

    def test_compare_literals_less_than_is_false_when_equal(self):
        assert gap_discovery._compare_literals(2, ast.Lt(), 2) is False

    def test_is_test_file_recognizes_nested_tests_directory(self):
        assert skills.is_test_file("src/tests/foo.py") is True

    def test_evidence_label_reads_the_evidence_key(self):
        assert runner.evidence_label({"evidence": runner.PASS_VERIFIED}) == runner.PASS_VERIFIED

    def test_resolve_external_path_invalid_path_raises_value_error(self):
        with pytest.raises(ValueError):
            full_access.resolve_external_path(
                "\0",
                original_repo=Path("/tmp/original"),
                work=Path("/tmp/work"),
            )

    def test_spinner_is_disabled_without_color(self):
        class Tty:
            def isatty(self):
                return True

        assert theme.spinner_enabled(Tty(), color=False, env={}) is False

    def test_path_boundaries_accepts_token_at_start_of_text(self):
        assert repo_scan._path_boundaries("a/b.py", 0, 6) is True

    def test_repo_number_token_returns_none_for_a_path(self):
        assert session_resume.repo_number_token("path/to/repo") is None
