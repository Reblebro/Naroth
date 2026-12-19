# Expanded hidden holdout — CLI product goal at `03241f2`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. No target branch was edited, merged, or pushed. The CLI was tested in a fresh detached worktree at `03241f2b45d5078a89e3e7982a45141d24674b85` and the worktree was removed after the run.

## Exact commits and fetch status

| Branch | Exact commit | Status |
| --- | --- | --- |
| `work/laptop-coding-cli` | `03241f2b45d5078a89e3e7982a45141d24674b85` | Current pushed tip; parent `a4cef08862432cb4db12e860e203c7509903fa31`; no new commit after `03241f2` (CLI batch 17 not pushed) |
| `work/selfdev-champ` | `981ada50ee45c1084e03f861485e9ed8a8222d83` | New commit audited separately in `selfdev-audit-981ada5.md` |
| `work/suite-doctor` | `c53446cca4cbede1767ab11036e50c5a3ff0754c` | No new commit after `c53446c`; Worker 6 round 23 not pushed |

## Holdout expansion — 46 cases to 64 cases

`audit_holdouts/laptop_cli_next_holdouts.py` gained **18 new cases** and keeps all 46 prior cases unchanged.

- **3 new run-harness cases** for boolean and wording edge repair:
  - `NH10_boolean_or_to_and_condition`: fresh `both_ready` condition; `or` to `and`; four truth-table test methods.
  - `NH11_boolean_return_fix_or_abstain`: fresh `either_flag` return; exact `and` to `or` fix or clean honest abstain is accepted.
  - `NH12_and_wording_arithmetic_fix`: fresh `add_values`; normal task wording containing `and` still repairs `a - b` to `a + b`.
- **15 new real chat subprocess cases** for the owner's product goal:
  - Five `/level` switch cases, one to each of Simple, Smart, Super, Ultra, and MAX, each starting from a different level. Each checks the level banner, status, prompt, greeting in that level's voice, saved state, and no task run or dead-end.
  - Two last-level persistence cases: Ultra saved and resumed, and MAX saved and resumed with a lowercase `/level max` refusal.
  - One invalid-level usage case: `/level max` and `/level Extreme` leave Ultra voice and state unchanged.
  - Two auto-scan cases without `/repo`: single repo auto-pick and run; multiple repos keyword pick of `beta-service`, no run in `alpha-service`, and restart memory of `beta-service`.
  - Five no-repo voice cases, one for each level: both a small-talk line and a task-like line reply in that level's voice, with scanned-location reply, no `no target repository` dead end, no task run, and no run directory.

The new chat cases run `bin/naroth chat --plain` with piped input in temporary homes and working directories, `COLUMNS=1000` to avoid path wrapping, and isolated `HOME` values. They assert `exit 0`, no ANSI escape, no `Traceback`, no old `no target repository`, exact level banners/prompts/voice text, and saved state where applicable. The three new run fixtures use fresh names not present in the CLI commit (`git grep -n -w -e both_ready -e either_flag -e add_values 03241f2` found no matches).

## Run command

```bash
python3 -B audit_holdouts/laptop_cli_next_holdouts.py \
  --checkout .audit-cli-03241f2
```

The run exited 0 and reported `OK target-checkout-unchanged: HEAD/status/diff unchanged`.

## Summary

| Case set | Cases | PASS | HONEST_ABSTAIN | UNSUPPORTED | BLOCKED | FAIL |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Prior 46 cases | 46 | 25 | 21 | 0 | 0 | 0 |
| New 18 cases | 18 | 17 | 1 | 0 | 0 | 0 |
| **Total at `03241f2`** | **64** | **42** | **22** | **0** | **0** | **0** |

The prior 46-case results match the earlier expansion at the same commit.

## New case results

| Case | Expected | Result at `03241f2` |
| --- | --- | --- |
| `NH10_boolean_or_to_and_condition` | exact fix | **PASS** — `example-repair`, baseline ran 4 with 2 failures, after ran 4 passed |
| `NH11_boolean_return_fix_or_abstain` | exact fix or clean honest abstain | **HONEST_ABSTAIN** — rc 1, no edit, tests not run; tip does not repair a direct boolean return yet |
| `NH12_and_wording_arithmetic_fix` | exact fix | **PASS** — `example-repair`, after ran 2 passed |
| `UX01_level_switch_simple` | pass | **PASS** — MAX to Simple; banner, prompt, greeting, state |
| `UX02_level_switch_smart` | pass | **PASS** — Simple to Smart; banner, prompt, greeting, state |
| `UX03_level_switch_super` | pass | **PASS** — Simple to Super; banner, prompt, greeting, state |
| `UX04_level_switch_ultra` | pass | **PASS** — Super to Ultra; banner, prompt, greeting, state |
| `UX05_level_switch_max` | pass | **PASS** — Ultra to MAX; banner, prompt, uppercase MAX greeting, state |
| `UX06_last_level_persisted_ultra` | pass | **PASS** — `/level Ultra`, restart resumed Ultra prompt and voice |
| `UX07_last_level_max_and_lowercase_refusal` | pass | **PASS** — MAX persisted, `/level max` refused, MAX state and voice kept |
| `UX08_invalid_level_usage_preserves_ultra` | pass | **PASS** — `/level max` and `/level Extreme` refused; Ultra kept |
| `UX09_auto_scan_single_repo_no_repo_flag` | pass | **PASS** — auto-picked only repo without `/repo`, ran Smart task, `result: PASSED` |
| `UX10_auto_scan_multiple_repo_keyword_and_memory` | pass | **PASS** — keyword picked beta-service, alpha untouched, restart remembered beta |
| `UX11_no_repo_voice_simple` | pass | **PASS** — Simple voice twice, scanned-reply, no task run |
| `UX12_no_repo_voice_smart` | pass | **PASS** — Smart voice twice, scanned-reply, no task run |
| `UX13_no_repo_voice_super` | pass | **PASS** — Super voice twice, scanned-reply, no task run |
| `UX14_no_repo_voice_ultra` | pass | **PASS** — Ultra voice twice, scanned-reply, no task run |
| `UX15_no_repo_voice_max` | pass | **PASS** — uppercase MAX voice twice, scanned-reply, no task run |

## Every case result at `03241f2`

| Result | Count | Case IDs |
| --- | ---: | --- |
| PASS | 42 | `W01_width_len_plus_one`, `W02_width_len_minus_one`, `P01_old_operator_add`, `P02_old_increment_next_value`, `P03_old_docstring_straight_line`, `P04_old_docstring_conditional_boolop`, `AC01_chained_lower_neighbor_orientation`, `AC02_chained_lower_neighbor_inside_one`, `AC03_chained_shifted_five_neighbor_orientation`, `AC04_chained_shifted_five_with_inside_neighbor`, `AC05_chained_constant_shift_guard`, `AC06_chained_reversed_neighbor_orientation`, `AW01_while_eq_to_neq_wrong_edit`, `AW02_while_eq_with_outside_neighbor_six`, `AW03_while_list_concat_repair`, `AW04_while_tuple_concat_repair`, `NH01_rename_receipt_total`, `NH02_missing_import_hashlib`, `NH03_exception_verify_commission`, `NH04_default_convert_points`, `NH05_helper_quote_fields`, `NH06_argument_order_build_route`, `NH07_bounded_splitlines_join`, `NH08_mapping_get_lookup`, `NH09_starred_list_ordered_tags`, `NH10_boolean_or_to_and_condition`, `NH12_and_wording_arithmetic_fix`, `UX01_level_switch_simple`, `UX02_level_switch_smart`, `UX03_level_switch_super`, `UX04_level_switch_ultra`, `UX05_level_switch_max`, `UX06_last_level_persisted_ultra`, `UX07_last_level_max_and_lowercase_refusal`, `UX08_invalid_level_usage_preserves_ultra`, `UX09_auto_scan_single_repo_no_repo_flag`, `UX10_auto_scan_multiple_repo_keyword_and_memory`, `UX11_no_repo_voice_simple`, `UX12_no_repo_voice_smart`, `UX13_no_repo_voice_super`, `UX14_no_repo_voice_ultra`, `UX15_no_repo_voice_max` |
| HONEST_ABSTAIN | 22 | `N01_boundary_is_negative`, `N02_boundary_negated_is_positive`, `N03_chained_lower_bound`, `N04_chained_upper_bound`, `R01_real_chain_code_row`, `R02_real_loop_unique_pairs`, `R03_real_loop_symlink_component`, `O01_h11_two_wide_width_abstain`, `O02_h10_single_width_abstain`, `O03_uncovered_branch_charge_abstain`, `O04_membership_condition_abstain`, `O05_negated_condition_abstain`, `O06_single_example_scale_abstain`, `AB01_band_0_5_10_abstain`, `AB02_band_gt5_0_5_10_abstain`, `AB03_band_neighbors_6_11_abstain`, `AB04_band_gt5_neighbors_6_11_abstain`, `AB05_single_shift_boundary_0_5_10_abstain`, `AB06_single_shift_boundary_neighbors_6_11_abstain`, `AW05_while_return_without_bound_name_abstain`, `AW06_while_iteration_cap_abstain`, `NH11_boolean_return_fix_or_abstain` |
| UNSUPPORTED | 0 | None |
| BLOCKED | 0 | None |
| FAIL | 0 | None |

## Findings and notes

- All 15 new product-goal chat cases pass: the five level switches, last-level persistence, invalid-level usage, two auto-scan paths without `/repo`, and no-repo voice replies at all five levels.
- `NH10_boolean_or_to_and_condition` passes with exact source and tests, so the CLI does handle a single boolean operator in an `if` condition.
- `NH11_boolean_return_fix_or_abstain` is an honest abstain: the CLI tip does not repair a direct `return a and b` boolean operator yet. It makes no edit and runs no tests; the harness accepts this as honest abstain, not as a pass. This is a repair-coverage gap, not a wrong edit.
- `NH12_and_wording_arithmetic_fix` passes, so ordinary task text containing `and` does not block arithmetic repair.
- Auto-scan cases confirmed the original toy repositories stayed unchanged and clean; report files showed `status=passed`, correct `level`, and correct `repo`.

## Unverified / limits

- Only the hidden holdout suite was run against `03241f2`. The full CLI regression gate (224 tests), self-test, and batch-16 focused mutants were not rerun in this job; they passed at this same commit in the batch 16 audit at `a67e250`.
- Chat cases ran with piped stdin and `--plain`; real TTY color, spinner, and MAX animation were not visually inspected. The previous product-goal check already recorded that limit.
- Auto-scan remains bounded to the current directory and common home directories; repositories outside those locations still need `/repo`.
- Holdout fixtures are single-file toy repositories, not large real projects.
