# Self-development defect set three

Base: `main` at `f297533c`. Branch: `work/holdout-defects-3`.

Eight one-line defects: four in-grammar transfer rows and four out-of-grammar rows. Tests are in `naroth/tests/test_selfdev_defect_set_three.py`.

| Row | Module | Function | Grammar | Shape | Test |
|---|---|---|---|---|---|
| 1 | `naroth_cli/diff_command.py` | `_clean_quote` | in grammar: Boundary comparison operator swap (kind 2) | `len(text) >= 2` became `len(text) > 2`; fix changes `>` to `>=` | `test_clean_quote_removes_two_quote_characters` |
| 2 | `naroth_cli/talk.py` | `_files_text` | in grammar: String normalization call (kind 3) | `str(item).strip()` became `str(item)` in the changed-file filter; fix adds `.strip()` | `test_files_text_ignores_whitespace_only_changed_files` |
| 3 | `naroth_cli/undo_journal.py` | `_clean_entry` | in grammar: Literal leaf replacement (kind 1) | mode lookup key `"mode"` became `"mode_bits"`; fix restores `"mode"` | `test_clean_entry_reads_the_mode_key` |
| 4 | `naroth_cli/undo_journal.py` | `undo_journal_path` | in grammar: Built-in type or callable name swap (kind 4) | `ValueError` became `TypeError`; fix restores `ValueError` | `test_undo_journal_path_rejects_unsafe_home_with_value_error` |
| 5 | `naroth_cli/diff_command.py` | `_diff_counts` | out of grammar | wrong loop bound: `_split_diff_sections(text)[:-1]` drops the last section; fix removes `[:-1]` | `test_diff_counts_includes_the_last_section` |
| 6 | `naroth_cli/repo_answers.py` | `_count_unit` | out of grammar | swapped argument order at a call: `re.search(pattern, value)` became `re.search(value, pattern)`; fix restores argument order | `test_count_unit_recognizes_a_function_count_question` |
| 7 | `naroth_cli/talk.py` | `_show_target` | out of grammar | missing `continue`: symlink guard has `pass` instead of `continue`; fix restores `continue` | `test_show_target_skips_symlink_candidates` |
| 8 | `naroth_cli/undo_journal.py` | `_atomic_restore` | out of grammar | early return skips cleanup: `return` inserted after `mkstemp` before `try`, leaking the temp file and skipping replace; fix removes `return` | `test_atomic_restore_replaces_file_and_cleans_temp_file` |

## Proof

Before any fix, all eight tests are red (each run with `python -B -m unittest` exits 1).

After applying only that row's matching one-line fix in a scratch copy, each row's own test is green (exits 0):

- Row 1: red exit 1, green exit 0 (`OK`).
- Row 2: red exit 1, green exit 0 (`OK`).
- Row 3: red exit 1, green exit 0 (`OK`).
- Row 4: red exit 1, green exit 0 (`OK`).
- Row 5: red exit 1, green exit 0 (`OK`).
- Row 6: red exit 1, green exit 0 (`OK`).
- Row 7: red exit 1, green exit 0 (`OK`).
- Row 8: red exit 1, green exit 0 (`OK`).
