"""Standalone failing tests for the seventh self-development defect set."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from naroth_cli import config, core, gap_discovery, runner, talk, voice


def test_read_abstention_rows_accepts_oversized_file():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "rows.jsonl"
        path.write_bytes((json.dumps({"task": "x"}) + "\n").encode() + b" " * 200)
        rows = gap_discovery._read_abstention_rows(path)
        assert len(rows) == 1


def test_is_verified_evidence_true_for_verified_record():
    record = {"evidence_label": "passed_verified", "status": "passed_verified"}
    assert runner.is_verified_evidence(record) is True


def test_validate_task_text_accepts_4000_chars():
    assert core._validate_task_text("a" * 4000) == "a" * 4000


def test_is_general_question_recognizes_question_mark():
    assert talk.is_general_question("hello?") is True


def test_general_question_reply_returns_question_message():
    assert voice.general_question_reply("Simple") == (
        "I don't know that from the repo or a real run, and I won't guess."
    )


def test_parse_json_raises_cli_error_for_invalid_json():
    from naroth_cli.config import CliError

    raised = False
    try:
        config._parse_json("not json", "label")
    except CliError:
        raised = True
    assert raised
