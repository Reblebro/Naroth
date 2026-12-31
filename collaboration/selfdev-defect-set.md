# Self-development defect set

Branch: `work/holdout-defects`

Each row is one single-function defect with one failing test. The test file is
`naroth/tests/test_selfdev_defect_set.py`. Run one row with:

`python -m pytest <test id>`

| # | Module | Function | Behavior | Test id | Shape | One-line correct fix |
|---|--------|----------|----------|---------|-------|----------------------|
| 1 | `naroth/naroth_cli/config.py` | `load_task_plan` | A task plan that omits `edit_budget` accepts up to the MAX budget, as the docstring states. | `naroth/tests/test_selfdev_defect_set.py::TestSelfDevelopmentDefectSet::test_load_task_plan_default_allows_more_than_one_edit` | wrong default | `def load_task_plan(path: Path, *, edit_budget: int = MAX_EDITS) -> dict:` |
| 2 | `naroth/naroth_cli/gap_discovery.py` | `_compare_literals` | An `ast.Lt` comparison is false when both values are equal. | `naroth/tests/test_selfdev_defect_set.py::TestSelfDevelopmentDefectSet::test_compare_literals_less_than_is_false_when_equal` | wrong operator | `return left < right` |
| 3 | `naroth/naroth_cli/skills.py` | `is_test_file` | A file under a nested directory named `tests` is a test file. | `naroth/tests/test_selfdev_defect_set.py::TestSelfDevelopmentDefectSet::test_is_test_file_recognizes_nested_tests_directory` | wrong slice bound | `if any(part in _TEST_DIR_NAMES for part in parts[:-1]):` |
| 4 | `naroth/naroth_cli/runner.py` | `evidence_label` | The evidence label is read from the `evidence` key of a record. | `naroth/tests/test_selfdev_defect_set.py::TestSelfDevelopmentDefectSet::test_evidence_label_reads_the_evidence_key` | wrong key or attribute name | `label = record.get("evidence")` |
| 5 | `naroth/naroth_cli/full_access.py` | `resolve_external_path` | An invalid path raises `ValueError`, as the docstring states. | `naroth/tests/test_selfdev_defect_set.py::TestSelfDevelopmentDefectSet::test_resolve_external_path_invalid_path_raises_value_error` | wrong exception type | `raise ValueError("invalid path")` |
| 6 | `naroth/naroth_cli/theme.py` | `spinner_enabled` | The spinner is disabled when color is off, as the docstring states. | `naroth/tests/test_selfdev_defect_set.py::TestSelfDevelopmentDefectSet::test_spinner_is_disabled_without_color` | missing guard | `if plain or not color: return False` |
| 7 | `naroth/naroth_cli/repo_scan.py` | `_path_boundaries` | A whole path token at the start of the text has valid boundaries. | `naroth/tests/test_selfdev_defect_set.py::TestSelfDevelopmentDefectSet::test_path_boundaries_accepts_token_at_start_of_text` | wrong branch condition | `if start > 0 and text[start - 1] in path_chars:` |
| 8 | `naroth/naroth_cli/session_resume.py` | `repo_number_token` | A path is not a `/repo NUMBER` token, so the function returns `None`. | `naroth/tests/test_selfdev_defect_set.py::TestSelfDevelopmentDefectSet::test_repo_number_token_returns_none_for_a_path` | wrong return value | `return None` |

The correct fix column stays out of the test file and out of the source comments.
