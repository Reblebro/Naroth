# Self-dev mutation rows: runtime audit at 74e4f9e

**Date:** 2026-12-20
**Auditor branch:** `work/accuracy-auditor`
**Target base:** `74e4f9e16bd55f3168d1d4b7423216c888ebdee1` (`work/selfdev-champ`, detached worktree)
**Target edits/commits/pushes:** none

## Method

- Source record: `collaboration/selfdev-mutations.md` (1029 rows, 1029 unique row ids, 36 targeted tests, 6 source files, all marked `Caught |`).
- Runner: `audit_tools/run_mutation_rows.py`.
- For every row, make a fresh disposable copy of the tree at the base commit (excluding `.git` and `__pycache__`) in a temporary directory.
- Verify the row's `old` cell occurs exactly once, apply the row's `new` cell, and check the mutated file still parses.
- Run only the row's named test with:
  `python3 -B -m unittest -q tests.test_naroth_cli.NarothCliTests.<method>`
  with a 180 s timeout and a clean environment (`PYTHONDONTWRITEBYTECODE=1`, Git safe-directory config).
- Restore the mutated file in the copy, compare its SHA-256 to the base copy, and compare a full-tree manifest digest to the base tree.
- Verify the base worktree is clean before and after each batch.
- Work was split into 52 batches of 20 rows (last batch 9 rows), with `audit_mutation_runs/batch_XXXX.jsonl` and `audit_mutation_runs/batch_XXXX_summary.txt` per batch. Resume/partial files were supported during the run.

## Strict classification

- **Caught:** the named test actually ran (`Ran 1 test`) and ended with `FAILED (failures>=1, errors=0)`; exit code nonzero. Only assertion failures count here.
- **Survived:** the named test actually ran and ended with `OK` (`failures=0, errors=0, skipped=0`); exit code 0.
- **Errored:** anything else, including a named test that ran and ended with unittest `ERROR` (`errors>=1`), skips, missing tests, syntax failures, timeouts, or harness failures. These stay separate from caught.
- **Restored:** the disposable copy's mutated file and full tree match the base after the row.
- **Real test method:** the row's named method exists in `NarothCliTests` at the base commit.

## Totals

| Metric | Count |
| --- | ---: |
| Rows in record | 1029 |
| Rows run | 1029 |
| Unique row ids run | 1029 |
| Caught (clean test FAIL) | 954 |
| Survived (test OK) | 6 |
| Errored (test ran and ERROR, or other) | 69 |
| Restored | 1029 |
| Real named test method | 1029 |
| Old cell unique | 1029 |
| Mutated file parses | 1029 |
| Missing from record | 0 |
| Extra not in record | 0 |

All 69 errors had the named test run and produce a unittest `ERROR` (`errors>=1`); 66 had `failures=0, errors=1`, and 3 (`R1-builtin-guard`, `R1-keyword-guard`, `R1-dunder-guard`) had `failures=1, errors=1`. None were skipped, missing, timed out, or a harness error. All batches reported clean base trees before and after.

## Survivors (6)

All six named `test_native_planner_missing_return_repair_and_refusal_guards`; each ran and passed (`OK`, rc 0):

- `MR-target-redefined`
- `MR-target-decorated`
- `MR-target-nested`
- `MR-target-async`
- `MR-plan-explicit-several`
- `MR-try-not-examples`

## Errors (69)

- `test_native_planner_accumulator_operator_repair_and_refusal_guards` (8): `AA-struct-nested`, `AA-struct-target-simple`, `AA-struct-body-len`, `AA-struct-acc-simple`, `AA-struct-op-type`, `AA-struct-unpack`, `AA-eval-current-add`, `AA-plan-target-select`
- `test_native_planner_argument_default_repair_and_refusal_guards` (2): `AD-discovery-accepted-metadata`, `AD-explicit-refusal-return`
- `test_native_planner_boolean_operator_repair_and_refusal_guards` (8): `B-struct-notbool`, `B-struct-if`, `B-struct-while`, `B-struct-unpack`, `B-eval-trace`, `B-exec-if-bnode`, `B-exec-while-bnode`, `B-exec-loop-bound`
- `test_native_planner_comparison_boundary_repair_and_refusal_guards` (5): `CB-structure-no-compare`, `CB-structure-while-parent`, `CB-structure-assign-guard`, `CB-structure-op-not-boundary`, `CB-sim-while-compare`
- `test_native_planner_comparison_swap_repair_and_refusal_guards` (4): `CS-request-discovery-gate`, `CS-plan-attempt-return`, `CS-plan-edits`, `CS-plan-evidence`
- `test_native_planner_dict_get_default_repair_and_refusal_guards` (5): `DG-structure-base-name-guard`, `DG-eval-no-passing-guard`, `DG-request-discovery-gate`, `DG-plan-edits`, `DG-plan-evidence`
- `test_native_planner_discovers_and_refuses_test_only_and_multi_file_requests` (1): `Q-refusal-evidence-field`
- `test_native_planner_membership_negation_repair_and_refusal_guards` (4): `MN-gate-off`, `MN-struct-membership-empty-guard`, `MN-plan-edits`, `MN-plan-evidence`
- `test_native_planner_missing_return_branch_loop_generator_repair_and_refusal_guards` (2): `MR-task-problem-guard`, `MR-plan-edits-empty`
- `test_native_planner_missing_return_repair_and_refusal_guards` (2): `MR-discovery-expr-guard`, `MR-try-expr-none`
- `test_native_planner_negative_index_slice_repair_and_refusal_guards` (1): `NI-plan-edit-empty`
- `test_native_planner_range_boundary_repair_and_refusal_guards` (3): `RB-nested-top-guard`, `RB-runtime-expr-skip`, `RB-runtime-pass-guard`
- `test_native_planner_rename_function_refusal_rules` (3): `R1-builtin-guard`, `R1-keyword-guard`, `R1-dunder-guard`
- `test_native_planner_slice_boundary_repair_and_refusal_guards` (6): `SL-struct-nested`, `SL-struct-param-count`, `SL-struct-return-slice`, `SL-struct-slice-base`, `SL-eval-passing-none`, `SL-plan-target-select`
- `test_native_planner_sort_reverse_repair_and_refusal_guards` (2): `SR-plan-edits`, `SR-plan-evidence`
- `test_native_planner_string_case_repair_and_refusal_guards` (2): `SC-plan-edits`, `SC-plan-evidence`
- `test_native_planner_string_method_repair_and_refusal_guards` (9): `SM-struct-nested`, `SM-struct-return-call`, `SM-struct-return-attribute`, `SM-struct-base`, `SM-run-arg-count`, `SM-run-nonstring`, `SM-eval-passing-none`, `SM-plan-target-select`, `SM-plan-name-select`
- `test_native_planner_string_prefix_suffix_repair_and_refusal_guards` (1): `SP-plan-edit-empty`
- `test_selfdev_derives_evidence_tasks_for_import_helper_guard_and_list_sum` (1): `E8-import-allowlist-evidence`

## Static record vs real rows

The static record marks all 1029 rows `Caught`. The real run does **not** match:

- 954 rows were caught by a clean test failure (`FAIL`, assertion failure).
- 6 rows survived because the named test passed (`OK`).
- 69 rows errored because the named test ran and raised a unittest `ERROR`.
- Even if unittest `ERROR` rows were counted as killed, 1023/1029 would be detected and 6 would still survive; under the strict rule, caught is 954/1029.

## Files

- Runner: `audit_tools/run_mutation_rows.py`
- Aggregator: `audit_tools/summarize_mutation_runs.py`
- Per-batch logs and full per-row error/survivor summary: `audit_mutation_runs/`
- Aggregate summary: `audit_mutation_runs/summary.md` (contains the per-batch counts table and full per-row survivor/error details).
