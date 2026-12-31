# Self-development defect set two

Branch: `work/holdout-defects-2` from `main` at `f297533c`

Each row is one single-function defect with one failing test. The test file is
`naroth/tests/test_selfdev_defect_set_two.py`. Run one row with:

`python3 -m unittest tests.test_selfdev_defect_set_two.TestSelfDevelopmentDefectSetTwo.<test>`

| # | Module | Function | Behavior | Test id | Shape | One-line correct fix |
|---|--------|----------|----------|---------|-------|----------------------|
| 1 | `naroth/naroth_cli/levels.py` | `resolve_budgets` | A test timeout equal to the level timeout cap is accepted. | `naroth/tests/test_selfdev_defect_set_two.py::TestSelfDevelopmentDefectSetTwo::test_resolve_budgets_accepts_timeout_at_level_cap` | off-by-one at upper range boundary | `if type(test_timeout) is not int or not 1 <= test_timeout <= spec.timeout_cap:` |
| 2 | `naroth/naroth_cli/undo_command.py` | `_history_too_old` | A whitespace-only changed-file entry does not make task history too old. | `naroth/tests/test_selfdev_defect_set_two.py::TestSelfDevelopmentDefectSetTwo::test_history_too_old_ignores_blank_changed_entries` | missing `str.strip()` | `if isinstance(changed, (list, tuple)) and any(str(item).strip() for item in changed):` |
| 3 | `naroth/naroth_cli/repo.py` | `has_protected_path` | An uppercase secret name is still a protected path component. | `naroth/tests/test_selfdev_defect_set_two.py::TestSelfDevelopmentDefectSetTwo::test_has_protected_path_matches_uppercase_secret_name` | missing `.lower()` case fold | `low = part.lower()` |
| 4 | `naroth/naroth_cli/presenter.py` | `SessionPresenter.__init__` | A fractional frame interval keeps its fractional value. | `naroth/tests/test_selfdev_defect_set_two.py::TestSelfDevelopmentDefectSetTwo::test_frame_interval_keeps_fractional_value` | `int()` instead of `float()` | `self.frame_interval = max(0.001, float(frame_interval))` |
| 5 | `naroth/naroth_cli/selfdev.py` | `_goal_key` | The normalized goal tokens are sorted. | `naroth/tests/test_selfdev_defect_set_two.py::TestSelfDevelopmentDefectSetTwo::test_goal_key_sorts_remaining_tokens` | missing `sorted()` | `return " ".join(sorted(kept))` |
| 6 | `naroth/naroth_cli/symbol_graph.py` | `_clean_pair` | A blank module name is rejected, not only a `None` value. | `naroth/tests/test_selfdev_defect_set_two.py::TestSelfDevelopmentDefectSetTwo::test_clean_pair_rejects_blank_module_name` | `None` check instead of falsy check | `if not module_text or not function_text:` |
| 7 | `naroth/naroth_cli/repo_format.py` | `_arguments_body` | One argument uses the singular noun "argument". | `naroth/tests/test_selfdev_defect_set_two.py::TestSelfDevelopmentDefectSetTwo::test_arguments_body_uses_singular_noun_for_one_argument` | wrong singular/plural agreement | `noun = "argument" if len(params) == 1 else "arguments"` |
| 8 | `naroth/naroth_cli/voice.py` | `approve_paths_line` | A repeated path appears once in the approval path line. | `naroth/tests/test_selfdev_defect_set_two.py::TestSelfDevelopmentDefectSetTwo::test_approve_paths_line_removes_duplicate_paths` | missing duplicate removal | `if text and text not in cleaned:` |

The correct fix column stays out of the test file and out of the source comments.
