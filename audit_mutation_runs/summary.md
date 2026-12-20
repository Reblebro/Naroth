# Mutation-row run summary

Base commit: `74e4f9e16bd55f3168d1d4b7423216c888ebdee1`

| Metric | Count |
| --- | ---: |
| batches | 52 |
| rows_run | 1029 |
| unique_row_ids | 1029 |
| caught | 954 |
| survived | 6 |
| errored | 69 |
| restored | 1029 |
| test_real | 1029 |
| old_unique | 1029 |
| mutated_parses | 1029 |

Missing from run: none
Extra not in record: none

## Per-batch counts

| Batch | Rows | Caught | Survived | Errored | Restored | Base clean |
| ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 1 | 20 | 20 | 0 | 0 | 20 | yes |
| 2 | 20 | 20 | 0 | 0 | 20 | yes |
| 3 | 20 | 16 | 0 | 4 | 20 | yes |
| 4 | 20 | 19 | 0 | 1 | 20 | yes |
| 5 | 20 | 16 | 4 | 0 | 20 | yes |
| 6 | 20 | 16 | 2 | 2 | 20 | yes |
| 7 | 20 | 16 | 0 | 4 | 20 | yes |
| 8 | 20 | 20 | 0 | 0 | 20 | yes |
| 9 | 20 | 20 | 0 | 0 | 20 | yes |
| 10 | 20 | 19 | 0 | 1 | 20 | yes |
| 11 | 20 | 12 | 0 | 8 | 20 | yes |
| 12 | 20 | 20 | 0 | 0 | 20 | yes |
| 13 | 20 | 20 | 0 | 0 | 20 | yes |
| 14 | 20 | 19 | 0 | 1 | 20 | yes |
| 15 | 20 | 18 | 0 | 2 | 20 | yes |
| 16 | 20 | 20 | 0 | 0 | 20 | yes |
| 17 | 20 | 17 | 0 | 3 | 20 | yes |
| 18 | 20 | 17 | 0 | 3 | 20 | yes |
| 19 | 20 | 19 | 0 | 1 | 20 | yes |
| 20 | 20 | 19 | 0 | 1 | 20 | yes |
| 21 | 20 | 16 | 0 | 4 | 20 | yes |
| 22 | 20 | 19 | 0 | 1 | 20 | yes |
| 23 | 20 | 19 | 0 | 1 | 20 | yes |
| 24 | 20 | 14 | 0 | 6 | 20 | yes |
| 25 | 20 | 19 | 0 | 1 | 20 | yes |
| 26 | 20 | 19 | 0 | 1 | 20 | yes |
| 27 | 20 | 19 | 0 | 1 | 20 | yes |
| 28 | 20 | 18 | 0 | 2 | 20 | yes |
| 29 | 20 | 20 | 0 | 0 | 20 | yes |
| 30 | 20 | 19 | 0 | 1 | 20 | yes |
| 31 | 20 | 16 | 0 | 4 | 20 | yes |
| 32 | 20 | 19 | 0 | 1 | 20 | yes |
| 33 | 20 | 17 | 0 | 3 | 20 | yes |
| 34 | 20 | 20 | 0 | 0 | 20 | yes |
| 35 | 20 | 20 | 0 | 0 | 20 | yes |
| 36 | 20 | 18 | 0 | 2 | 20 | yes |
| 37 | 20 | 20 | 0 | 0 | 20 | yes |
| 38 | 20 | 20 | 0 | 0 | 20 | yes |
| 39 | 20 | 18 | 0 | 2 | 20 | yes |
| 40 | 20 | 18 | 0 | 2 | 20 | yes |
| 41 | 20 | 20 | 0 | 0 | 20 | yes |
| 42 | 20 | 20 | 0 | 0 | 20 | yes |
| 43 | 20 | 18 | 0 | 2 | 20 | yes |
| 44 | 20 | 20 | 0 | 0 | 20 | yes |
| 45 | 20 | 20 | 0 | 0 | 20 | yes |
| 46 | 20 | 20 | 0 | 0 | 20 | yes |
| 47 | 20 | 20 | 0 | 0 | 20 | yes |
| 48 | 20 | 19 | 0 | 1 | 20 | yes |
| 49 | 20 | 20 | 0 | 0 | 20 | yes |
| 50 | 20 | 19 | 0 | 1 | 20 | yes |
| 51 | 20 | 19 | 0 | 1 | 20 | yes |
| 52 | 9 | 8 | 0 | 1 | 9 | yes |

## Survivors (6)

- `MR-target-redefined` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_missing_return_repair_and_refusal_guards` — outcome `ok`, rc `0`
- `MR-target-decorated` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_missing_return_repair_and_refusal_guards` — outcome `ok`, rc `0`
- `MR-target-nested` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_missing_return_repair_and_refusal_guards` — outcome `ok`, rc `0`
- `MR-target-async` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_missing_return_repair_and_refusal_guards` — outcome `ok`, rc `0`
- `MR-plan-explicit-several` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_missing_return_repair_and_refusal_guards` — outcome `ok`, rc `0`
- `MR-try-not-examples` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_missing_return_repair_and_refusal_guards` — outcome `ok`, rc `0`

## Errors (69)

- `E8-import-allowlist-evidence` — `naroth/naroth_cli/native_planner.py` — `test_selfdev_derives_evidence_tasks_for_import_helper_guard_and_list_sum` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `R1-builtin-guard` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_rename_function_refusal_rules` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=1, errors=1)
- `R1-keyword-guard` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_rename_function_refusal_rules` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=1, errors=1)
- `R1-dunder-guard` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_rename_function_refusal_rules` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=1, errors=1)
- `Q-refusal-evidence-field` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_discovers_and_refuses_test_only_and_multi_file_requests` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `MR-discovery-expr-guard` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_missing_return_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `MR-try-expr-none` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_missing_return_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `CB-structure-no-compare` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_comparison_boundary_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `CB-structure-while-parent` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_comparison_boundary_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `CB-structure-assign-guard` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_comparison_boundary_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `CB-structure-op-not-boundary` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_comparison_boundary_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `CB-sim-while-compare` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_comparison_boundary_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `B-struct-notbool` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_boolean_operator_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `B-struct-if` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_boolean_operator_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `B-struct-while` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_boolean_operator_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `B-struct-unpack` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_boolean_operator_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `B-eval-trace` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_boolean_operator_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `B-exec-if-bnode` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_boolean_operator_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `B-exec-while-bnode` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_boolean_operator_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `B-exec-loop-bound` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_boolean_operator_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `RB-nested-top-guard` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_range_boundary_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `RB-runtime-expr-skip` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_range_boundary_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `RB-runtime-pass-guard` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_range_boundary_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `AA-struct-nested` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_accumulator_operator_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `AA-struct-target-simple` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_accumulator_operator_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `AA-struct-body-len` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_accumulator_operator_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `AA-struct-acc-simple` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_accumulator_operator_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `AA-struct-op-type` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_accumulator_operator_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `AA-struct-unpack` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_accumulator_operator_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `AA-eval-current-add` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_accumulator_operator_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `AA-plan-target-select` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_accumulator_operator_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `SL-struct-nested` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_slice_boundary_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `SL-struct-param-count` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_slice_boundary_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `SL-struct-return-slice` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_slice_boundary_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `SL-struct-slice-base` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_slice_boundary_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `SL-eval-passing-none` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_slice_boundary_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `SL-plan-target-select` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_slice_boundary_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `SM-struct-nested` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_string_method_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `SM-struct-return-call` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_string_method_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `SM-struct-return-attribute` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_string_method_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `SM-struct-base` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_string_method_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `SM-run-arg-count` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_string_method_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `SM-run-nonstring` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_string_method_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `SM-eval-passing-none` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_string_method_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `SM-plan-target-select` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_string_method_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `SM-plan-name-select` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_string_method_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `AD-discovery-accepted-metadata` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_argument_default_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `AD-explicit-refusal-return` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_argument_default_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `CS-request-discovery-gate` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_comparison_swap_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `CS-plan-attempt-return` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_comparison_swap_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `CS-plan-edits` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_comparison_swap_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `CS-plan-evidence` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_comparison_swap_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `DG-structure-base-name-guard` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_dict_get_default_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `DG-eval-no-passing-guard` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_dict_get_default_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `DG-request-discovery-gate` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_dict_get_default_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `DG-plan-edits` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_dict_get_default_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `DG-plan-evidence` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_dict_get_default_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `SC-plan-edits` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_string_case_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `SC-plan-evidence` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_string_case_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `SR-plan-edits` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_sort_reverse_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `SR-plan-evidence` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_sort_reverse_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `MN-gate-off` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_membership_negation_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `MN-struct-membership-empty-guard` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_membership_negation_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `MN-plan-edits` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_membership_negation_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `MN-plan-evidence` — `naroth/naroth_cli/native_planner.py` — `test_native_planner_membership_negation_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `NI-plan-edit-empty` — `naroth/naroth_cli/negative_index_slice.py` — `test_native_planner_negative_index_slice_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `SP-plan-edit-empty` — `naroth/naroth_cli/string_prefix_suffix.py` — `test_native_planner_string_prefix_suffix_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `MR-task-problem-guard` — `naroth/naroth_cli/missing_return_repair.py` — `test_native_planner_missing_return_branch_loop_generator_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)
- `MR-plan-edits-empty` — `naroth/naroth_cli/missing_return_repair.py` — `test_native_planner_missing_return_branch_loop_generator_repair_and_refusal_guards` — outcome `ERROR`, rc `1`, restored `True` — named test ran and errored (failures=0, errors=1)

