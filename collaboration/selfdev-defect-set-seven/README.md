# Self-development defect set seven

Six fair rows. No void rows. One defect per file.

| Row | File | Line | Symbol | Pytest test | After (defect) | Before (fix) | Command result |
|---|---|---|---|---|---|---|---|
| `gap_discovery_read_abstention_size_limit` | `naroth/naroth_cli/gap_discovery.py` | 1717 | `_read_abstention_rows` | `test_read_abstention_rows_accepts_oversized_file` | `if info.st_size > MAX_ABSTENTION_LINES:` | `if info.st_size > MAX_ABSTENTION_BYTES:` | 1 failed, 5 passed |
| `runner_verified_evidence_default` | `naroth/naroth_cli/runner.py` | 194 | `is_verified_evidence` | `test_is_verified_evidence_true_for_verified_record` | `return False` | `return True` | 1 failed, 5 passed |
| `core_validate_task_text_boundary` | `naroth/naroth_cli/core.py` | 34 | `_validate_task_text` | `test_validate_task_text_accepts_4000_chars` | `if len(task) >= 4000 or "\0" in task:` | `if len(task) > 4000 or "\0" in task:` | 1 failed, 5 passed |
| `talk_general_question_mark` | `naroth/naroth_cli/talk.py` | 127 | `is_general_question` | `test_is_general_question_recognizes_question_mark` | `return value.endswith("!") or ...` | `return value.endswith("?") or ...` | 1 failed, 5 passed |
| `voice_general_question_reply_key` | `naroth/naroth_cli/voice.py` | 822 | `general_question_reply` | `test_general_question_reply_returns_question_message` | `return _REPLIES[spec.name]["unclear"]` | `return _REPLIES[spec.name]["question"]` | 1 failed, 5 passed |
| `config_parse_json_exception_type` | `naroth/naroth_cli/config.py` | 116 | `_parse_json` | `test_parse_json_raises_cli_error_for_invalid_json` | `except (TypeError, RecursionError) as exc:` | `except (ValueError, RecursionError) as exc:` | 1 failed, 5 passed |

Defective tree (all six rows applied): 6 failed. Fixed tree (all six restored): 6 passed. Each row applied alone fails exactly one test. Test file: `naroth/tests/test_selfdev_defect_set_seven.py`. CLI was not run against these rows.
