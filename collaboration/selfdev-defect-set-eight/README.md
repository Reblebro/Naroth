# Self-development defect set eight

Eight fair rows. One defect per file. No void rows.

| Row | File | Line | Before (fix) [correct] | After (defect) [broken] | Failing test |
|---|---|---|---|---|---|
| `levels_get_level_exception_type` | `naroth/naroth_cli/levels.py` | 55 | `raise CliError("level must be one of: " + ", ".join(LEVEL_NAMES))` | `raise ValueError("level must be one of: " + ", ".join(LEVEL_NAMES))` | `test_get_level_rejects_unknown_level` |
| `chat_clean_init_line_default_limit` | `naroth/naroth_cli/chat.py` | 473 | `def _clean_init_line(value, limit: int = 160) -> str:` | `def _clean_init_line(value, limit: int = 0) -> str:` | `test_clean_init_line_default_limit_keeps_text` |
| `diff_command_clean_quote_string_value` | `naroth/naroth_cli/diff_command.py` | 24 | `if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"'):` | `if len(text) >= 2 and text[0] == text[-1] and text[0] in ('"',):` | `test_clean_quote_strips_single_quotes` |
| `symbol_graph_clean_pair_operator` | `naroth/naroth_cli/symbol_graph.py` | 77 | `if not module_text or not function_text:` | `if not module_text and not function_text:` | `test_clean_pair_rejects_empty_module` |
| `undo_command_history_too_old_quantifier` | `naroth/naroth_cli/undo_command.py` | 13 | `if isinstance(changed, (list, tuple)) and any(str(item).strip() for item in changed):` | `if isinstance(changed, (list, tuple)) and all(str(item).strip() for item in changed):` | `test_history_too_old_any_changed_item` |
| `repo_format_strip_voice_prefix_slice` | `naroth/naroth_cli/repo_format.py` | 413 | `return text[len(prefix):].strip()` | `return text[len(prefix) + 1:].strip()` | `test_strip_voice_prefix_removes_prefix` |
| `full_access_has_symlink_component_boolean` | `naroth/naroth_cli/full_access.py` | 26 | `return True` | `return False` | `test_has_symlink_component_detects_symlink` |
| `session_resume_valid_number_bound` | `naroth/naroth_cli/session_resume.py` | 229 | `if type(value) is int and 1 <= value <= 999_999_999:` | `if type(value) is int and 1 <= value < 999_999_999:` | `test_valid_number_accepts_max_int` |

Defective tree (all eight rows applied): 8 failed. Fixed tree (all eight restored): 8 passed. Each row applied alone fails exactly one test. Test file: `naroth/tests/test_selfdev_defect_set_eight.py`. CLI was not run against these rows.
"""