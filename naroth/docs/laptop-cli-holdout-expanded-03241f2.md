# Expanded hidden holdout audit — CLI batch 16

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. No target branch was edited, merged, or pushed. Target checkouts were detached read-only worktrees at the exact commits below.

## Exact commits tested / fetched

| Branch | Exact commit | Status |
| --- | --- | --- |
| `work/laptop-coding-cli` | `03241f2b45d5078a89e3e7982a45141d24674b85` | Current pushed tip; parent `a4cef08862432cb4db12e860e203c7509903fa31`; batch 16 |
| `work/laptop-coding-cli` | `a4cef08862432cb4db12e860e203c7509903fa31` | Earlier tip; tested first before the newer push was found |
| `work/selfdev-champ` | `67d27f69f25320c0ceb0d8d09e34d957594960fa` | No newer commit than last audited (`67d27f6`) |
| `work/suite-doctor` | `cb896a363ed9ffb149fe9ffcc83596aa7df70e9c` | No newer commit than last audited (`cb896a36`) |

Worker 9 and Worker 6 were fetched again in this job. Neither has a new commit (no Worker 9 boolean-operator commit after `67d27f6`, no Worker 6 round 22 after `cb896a36`), so there was no new commit to audit on those branches.

## Holdout suite changes

Expanded `audit_holdouts/laptop_cli_next_holdouts.py` from 37 to 46 hidden cases. Added nine fresh toy-repository tasks. Their target names do not occur anywhere in CLI commit `03241f2` (checked with `git grep -w`).

| ID | Shape | Task | Expected exact change | `a4cef08` | `03241f2` |
| --- | --- | --- | --- | --- | --- |
| `NH01_rename_receipt_total` | rename-function | Rename `draft_receipt()` to `receipt_total()` | Two hunks: definition and caller | PASS | PASS |
| `NH02_missing_import_hashlib` | missing-import | Fix `crypto_fingerprint`; `hashlib` is not imported | Add `import hashlib` after docstring | PASS | PASS |
| `NH03_exception_verify_commission` | exception-type | Negative commission rates should raise `ValueError` | `RuntimeError` -> `ValueError` | PASS | PASS |
| `NH04_default_convert_points` | default-value | Default value of `divisor` in `calc.convert_points` to `10` | `divisor=100` -> `divisor=10` | PASS | PASS |
| `NH05_helper_quote_fields` | add-helper, two parameters | Add helper `quote_fields(label, content)` and use it in `render_quoted()` | Replace return expression and add two-parameter helper | PASS | PASS |
| `NH06_argument_order_build_route` | argument-order | Swap the `prefix` and `suffix` arguments back | `suffix + '/' + prefix` -> `prefix + '/' + suffix` | PASS | PASS |
| `NH07_bounded_splitlines_join` | bounded `splitlines`/`join` | Swap `text` and `width` back in `indent_notes` | Restore `width` indent and `text.splitlines()` | PASS | PASS |
| `NH08_mapping_get_lookup` | mapping `.get(...)` | Swap `table` and `key` back in `lookup_label` | `key.get(table, 'unknown')` -> `table.get(key, 'unknown')` | UNSUPPORTED | PASS |
| `NH09_starred_list_ordered_tags` | starred list unpacking | Swap `first` and `rest` back in `ordered_tags` | `[rest, *first]` -> `[first, *rest]` | UNSUPPORTED | PASS |

Each new task has a known-correct expected source and diff, and fresh tests. The harness independently checks that the baseline tests fail on the fixture, the expected fixed source passes, and the applied CLI diff/work copy matches the expected source exactly. For all new passing cases the tests ran with `ran=2`, `failures=0`, `errors=0`, `skipped=0` after the fix.

Harness reporting now keeps outcomes separate:

- `PASS`: exact expected source/diff applied, baseline failed, after tests ran and passed with exact unittest counts, `all_after_tests_passed` true, independent work-copy rerun passed, original repo unchanged, and planner strategy non-null.
- `HONEST_ABSTAIN`: rc 1, `planner_failed`, no strategy, no changed files, empty diff, tests `not_run`, original/work copy unchanged, for a semantic/safety refusal.
- `UNSUPPORTED`: clean no-edit abstain where the planner reports bounded-grammar validation refusal.
- `BLOCKED`: CLI could not run tests or rejected the task before an edit.
- `FAIL`: wrong edit, edit with failed tests, or invalid abstain.

The suite also checks that the target checkout HEAD/status/diff is unchanged and excludes that check from the case counts.

## Run command

Run from the audit workspace for each detached checkout:

```bash
GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='*' \
  python3 -B audit_holdouts/laptop_cli_next_holdouts.py \
  --checkout .audit-cli-<commit>
```

Both runs exited 0 and reported `OK target-checkout-unchanged`.

## Summary per commit

| Commit | Cases | PASS | HONEST_ABSTAIN | UNSUPPORTED | BLOCKED | FAIL |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `a4cef08862432cb4db12e860e203c7509903fa31` | 46 | 23 | 21 | 2 | 0 | 0 |
| `03241f2b45d5078a89e3e7982a45141d24674b85` | 46 | 25 | 21 | 0 | 0 | 0 |

## Every case result at `03241f2`

| Result | Case IDs |
| --- | --- |
| PASS (25) | `W01_width_len_plus_one`, `W02_width_len_minus_one`, `P01_old_operator_add`, `P02_old_increment_next_value`, `P03_old_docstring_straight_line`, `P04_old_docstring_conditional_boolop`, `AC01_chained_lower_neighbor_orientation`, `AC02_chained_lower_neighbor_inside_one`, `AC03_chained_shifted_five_neighbor_orientation`, `AC04_chained_shifted_five_with_inside_neighbor`, `AC05_chained_constant_shift_guard`, `AC06_chained_reversed_neighbor_orientation`, `AW01_while_eq_to_neq_wrong_edit`, `AW02_while_eq_with_outside_neighbor_six`, `AW03_while_list_concat_repair`, `AW04_while_tuple_concat_repair`, `NH01_rename_receipt_total`, `NH02_missing_import_hashlib`, `NH03_exception_verify_commission`, `NH04_default_convert_points`, `NH05_helper_quote_fields`, `NH06_argument_order_build_route`, `NH07_bounded_splitlines_join`, `NH08_mapping_get_lookup`, `NH09_starred_list_ordered_tags` |
| HONEST_ABSTAIN (21) | `N01_boundary_is_negative`, `N02_boundary_negated_is_positive`, `N03_chained_lower_bound`, `N04_chained_upper_bound`, `R01_real_chain_code_row`, `R02_real_loop_unique_pairs`, `R03_real_loop_symlink_component`, `O01_h11_two_wide_width_abstain`, `O02_h10_single_width_abstain`, `O03_uncovered_branch_charge_abstain`, `O04_membership_condition_abstain`, `O05_negated_condition_abstain`, `O06_single_example_scale_abstain`, `AB01_band_0_5_10_abstain`, `AB02_band_gt5_0_5_10_abstain`, `AB03_band_neighbors_6_11_abstain`, `AB04_band_gt5_neighbors_6_11_abstain`, `AB05_single_shift_boundary_0_5_10_abstain`, `AB06_single_shift_boundary_neighbors_6_11_abstain`, `AW05_while_return_without_bound_name_abstain`, `AW06_while_iteration_cap_abstain` |
| UNSUPPORTED (0) | None |
| BLOCKED (0) | None |
| FAIL (0) | None |

At `a4cef08`, the same 23 PASS cases and 21 HONEST_ABSTAIN cases applied; `NH08_mapping_get_lookup` and `NH09_starred_list_ordered_tags` were clean `planner_failed` with reason `argument candidate failed bounded validation`, classified `UNSUPPORTED`.

## Failures and gaps

- At `a4cef08`, mapping `.get(...)` and starred list unpacking were unsupported by the bounded evaluator. Both produced honest no-edit abstains (`argument candidate failed bounded validation`); no wrong edit or test failure.
- Batch 16 `03241f2` adds bounded `.get` and starred-display handling in `code_gate69.py` and `native_planner.py`. Both hidden `.get` and starred tasks now pass with exact expected source/diffs and passing tests.
- No failures were found at `03241f2` on the 46 hidden cases. Existing boundary/chained/real-chain/real-loop cases remain `HONEST_ABSTAIN` as designed.

## Unverified / limits

- Only the hidden holdout suite was run against `03241f2`. The full CLI regression gate (`regression_gate.py`, 221 tests), the commit's own batch-16 probe, and focused mutants were not rerun in this job.
- The holdout fixtures are fresh single-file toy repositories (`calc.py` and `test_calc.py`), not real repository functions; prior real-function audits remain at `0bde263`.
- Worker 9 and Worker 6 had no new commits, so no new Worker work was audited.
