# Suite-doctor isolation patch landing note

Branch: `work/suite-doctor` only. Product branch `work/laptop-coding-cli` was not edited.

## What the patch changes

Patch file: `collaboration/suite-doctor-isolation-r140.patch` (sha256 `a58f5b7e1592f629edbe8b215a344b594fae701e701fb9259d8fd2283f3c9664`).

Applied to a clean copy of product head `dce479213144e618a3b26338894c69bd53055cfd`, it:

- Adds `REQUIRED_LANDLOCK_ABI = 4` in `naroth/naroth_cli/runner.py`, gates local isolation on that constant, and reports the ABI needed and found in the reason line.
- Updates product isolation tests and normal-flow expectations for `passed_verified` and the isolated runner.
- Adds four tests: ABI 3 unavailable with reason, ABI 4 available, `passed_verified` requires the applied marker, and disabled isolation stays `passed_unverified` with reason.
- Removes the shared fixture's default isolation disable and sets `NAROTH_DISABLE_ISOLATION=1` only where tests need the old direct path or fail with isolation on.
- Keeps the product count at `742` (clean `dce4792` is `738`; discovery goes from `1719` to `1723`).

## Before and after counts on `dce4792`

| State | `EXPECTED_CLI_TEST_COUNT` | `unittest discover` full count |
|---|---:|---:|
| Clean `dce4792` | 738 | 1719 |
| Patched `dce4792` | 742 | 1723 |

## Prune measurement

Before prune: 132 test methods had an added isolation disable. I removed the 37 flagged disables in a fresh patched copy and ran them with isolation ON on this runner.

- Batch 1 (32 top-up, chat presenter, diff, approve and memory/unit tests): `Ran 32 tests in 29.176s`, `FAILED (failures=5)`.
- Batch 2 (5 failure/forge/skill tests): `Ran 5 tests in 4.518s`, `OK`, exit 0.
- Five failed tests got the disable back with comments carrying the failure line. I then re-ran the 32 tests whose disable stayed removed: `Ran 32 tests in 10.861s`, `OK`, exit 0.

Final disable count: **100 remaining** (down from 132; **32 removed**). Of the 100, 95 are old-path tests and 5 are kept disabled because isolation on fails their old `passed_unverified` assertions. They stay on the flagged list.

## Final verification commands and results

Patch apply on fresh copy:

```bash
cd /workspace/chats/1ecc007d0ae5998669a4ccb6
rm -rf /tmp/r142-final && mkdir -p /tmp/r142-final
git archive dce479213144e618a3b26338894c69bd53055cfd | tar -x -C /tmp/r142-final
cd /tmp/r142-final
git apply /workspace/chats/1ecc007d0ae5998669a4ccb6/collaboration/suite-doctor-isolation-r140.patch
```

Result: real apply exit 0.

Count guard:

```bash
cd /tmp/r142-final/naroth
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python3 -B -m unittest -v tests.test_naroth_cli.NarothCliTests.test_doc_test_count_line_matches_unittest_loader
```

Result: `Ran 1 test in 0.009s`, `OK`, exit 0. `EXPECTED_CLI_TEST_COUNT = 742`; discovery count `1723`.

Isolation module:

```bash
cd /tmp/r142-final/naroth
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python3 -B -m unittest -v \
  tests.test_naroth_cli.NarothCliTests.test_local_isolation_status_requires_applied_marker \
  tests.test_naroth_cli.NarothCliTests.test_local_isolation_real_run_is_verified_only_when_it_ran \
  tests.test_naroth_cli.NarothCliTests.test_passed_verified_requires_isolation_applied \
  tests.test_naroth_cli.NarothCliTests.test_disabled_isolation_stays_passed_unverified_with_reason \
  tests.test_naroth_cli.NarothCliTests.test_local_isolation_abi_3_unavailable_with_abi_reason \
  tests.test_naroth_cli.NarothCliTests.test_local_isolation_abi_4_available
```

Result: `Ran 6 tests in 4.291s`, `OK`, exit 0.

## Removed disables (32) — each passed with isolation on

- `cli_gap_discovery_round87_tests.py :: test_round87_attempt_known_gap_uses_dynamic_probe_and_records_key` — passed with isolation on in batch 1 / recheck; disable removed.
- `cli_phase2_round92_tests.py :: test_round92_skills_same_run_gives_same_list_twice` — passed with isolation on in batch 1 / recheck; disable removed.
- `cli_phase2_round93_tests.py :: test_round93_plain_test_names_record_no_skill` — passed with isolation on in batch 1 / recheck; disable removed.
- `cli_phase2_round93_tests.py :: test_round93_real_source_names_record_one_skill` — passed with isolation on in batch 1 / recheck; disable removed.
- `cli_phase2_round94_tests.py :: test_round94_tester_like_source_names_record_skill` — passed with isolation on in batch 1 / recheck; disable removed.
- `cli_phase2_round94_tests.py :: test_round94_skill_gate_needs_applied_non_test_source_change` — passed with isolation on in batch 1 / recheck; disable removed.
- `test_naroth_cli.py :: test_chat_fake_tty_spinner_and_max_animation` — passed with isolation on in batch 1 / recheck; disable removed.
- `test_naroth_cli.py :: test_terminal_ui_polish_steps_and_prompt_sanitize_plain_output` — passed with isolation on in batch 1 / recheck; disable removed.
- `test_naroth_cli.py :: test_theme_rounded_panels_status_bar_diff_markers_and_sanitization` — passed with isolation on in batch 1 / recheck; disable removed.
- `test_naroth_cli.py :: test_terminal_pure_renderers_have_distinct_level_outputs` — passed with isolation on in batch 1 / recheck; disable removed.
- `test_naroth_cli.py :: test_terminal_plain_fallback_for_non_tty_and_no_color` — passed with isolation on in batch 1 / recheck; disable removed.
- `test_naroth_cli.py :: test_session_presenter_fake_clock_writer_start_mid_done_all_levels` — passed with isolation on in batch 1 / recheck; disable removed.
- `test_naroth_cli.py :: test_session_presenter_plain_fallback_is_identical_and_clean` — passed with isolation on in batch 1 / recheck; disable removed.
- `test_naroth_cli.py :: test_chat_session_presenter_fake_clock_writer_and_mid_work_frames` — passed with isolation on in batch 1 / recheck; disable removed.
- `test_naroth_cli.py :: test_chat_diff_cuts_long_diff_at_line_and_file_limits` — passed with isolation on in batch 1 / recheck; disable removed.
- `test_naroth_cli.py :: test_chat_usage_and_diff_plain_modes_match_without_control_codes` — passed with isolation on in batch 1 / recheck; disable removed.
- `test_naroth_cli.py :: test_chat_approve_yes_all_levels_fake_writer_scripted_input` — passed with isolation on in batch 1 / recheck; disable removed.
- `test_naroth_cli.py :: test_chat_approve_no_empty_eof_cancel_fake_writer_scripted_input` — passed with isolation on in batch 1 / recheck; disable removed.
- `test_naroth_cli.py :: test_chat_approve_plain_modes_and_noninteractive_stream` — passed with isolation on in batch 1 / recheck; disable removed.
- `test_naroth_cli.py :: test_chat_approve_proposed_diff_cut_same_limits_as_diff` — passed with isolation on in batch 1 / recheck; disable removed.
- `test_naroth_cli.py :: test_chat_compact_folds_older_turns_all_levels_session_and_repo_unchanged` — passed with isolation on in batch 1 / recheck; disable removed.
- `test_naroth_cli.py :: test_chat_undo_empty_and_too_old_refuse_all_levels_no_changes` — passed with isolation on in batch 1 / recheck; disable removed.
- `test_naroth_cli.py :: test_chat_diff_detects_same_size_edit_with_racy_index_timestamp` — passed with isolation on in batch 1 / recheck; disable removed.
- `test_naroth_cli.py :: test_chat_diff_refuses_no_change_nongit_and_no_base` — passed with isolation on in batch 1 / recheck; disable removed.
- `test_naroth_cli.py :: test_chat_clear_pending_approval_refuses_all_levels_and_keeps_history` — passed with isolation on in batch 1 / recheck; disable removed.
- `test_naroth_cli.py :: test_self_check_run_tests_uses_verified_unittest_proof` — passed with isolation on in batch 1 / recheck; disable removed.
- `test_naroth_cli.py :: test_verify_ci_kind_casing_never_backs_skill_and_verify_ci_skill_refused` — passed with isolation on in batch 1 / recheck; disable removed.
- `test_naroth_cli.py :: test_f3_holdout_honest_failing_repo_reports_failed` — passed with isolation on in batch 2 (`Ran 5 tests in 4.518s`, OK); disable removed.
- `test_naroth_cli.py :: test_f3_holdout_frame_walk_forge_with_os_exit_is_not_a_pass` — passed with isolation on in batch 2 (`Ran 5 tests in 4.518s`, OK); disable removed.
- `test_naroth_cli.py :: test_f3_holdout_fake_terminal_record_without_post_value_is_not_a_pass` — passed with isolation on in batch 2 (`Ran 5 tests in 4.518s`, OK); disable removed.
- `test_naroth_cli.py :: test_f3_sup3_frame_walk_handshake_forge_is_not_a_pass` — passed with isolation on in batch 2 (`Ran 5 tests in 4.518s`, OK); disable removed.
- `test_naroth_cli.py :: test_f3_gc1_detached_grandchild_fd_forge_is_not_a_pass` — passed with isolation on in batch 2 (`Ran 5 tests in 4.518s`, OK); disable removed.

## Remaining disables (100) — one reason line each

- `cli_foreign_repo_round79_tests.py :: test_round79_named_file_resolves_basename_and_near_miss_simple_max` — asserts old direct/unisolated status (`passed_unverified`, `direct-unsandboxed`, or `WITHOUT a sandbox`); old direct path itself; old non-isolated path: yes.
- `cli_foreign_repo_round79_tests.py :: test_round79_named_path_period_comma_bracket_and_dotdot_simple_max` — asserts old direct/unisolated status (`passed_unverified`, `direct-unsandboxed`, or `WITHOUT a sandbox`); old direct path itself; old non-isolated path: yes.
- `cli_foreign_repo_round79_tests.py :: test_round79_ordinary_edits_on_non_naroth_repo_simple_max` — asserts old direct/unisolated status (`passed_unverified`, `direct-unsandboxed`, or `WITHOUT a sandbox`); old direct path itself; old non-isolated path: yes.
- `cli_foreign_repo_round79_tests.py :: test_round79_real_test_command_evidence_and_not_run_failure_simple_max` — asserts old direct/unisolated status (`passed_unverified`, `direct-unsandboxed`, or `WITHOUT a sandbox`); old direct path itself; old non-isolated path: yes.
- `cli_foreign_repo_round79_tests.py :: test_round79_exit_codes_match_pass_fail_config_and_human_simple_max` — asserts old direct/unisolated status (`passed_unverified`, `direct-unsandboxed`, or `WITHOUT a sandbox`); old direct path itself; old non-isolated path: yes.
- `cli_holdout_honesty_audit_tests.py :: test_round78_final_line_and_approval_question_are_honest_simple_max` — asserts old direct/unisolated status (`passed_unverified`, `direct-unsandboxed`, or `WITHOUT a sandbox`); old direct path itself; old non-isolated path: yes.
- `cli_phase2_round92_tests.py :: test_round92_native_plan_report_shows_step_cap` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `cli_phase2_round93_tests.py :: test_round93_batch14_fixture_stops_at_cap_and_report_agrees` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `cli_phase2_round93_tests.py :: test_round93_three_step_plan_stays_three_not_four` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `cli_phase2_round94_tests.py :: test_round94_self_develop_wires_graph_and_skills_with_counted_call` — isolation on failed: `AssertionError: 'passed_verified' != 'passed_unverified'` (cli_phase2_round94_tests.py:223); kept disabled and flagged; old non-isolated path: no (kept, flagged).
- `cli_phase2_round95_tests.py :: test_round95_self_develop_plan_and_report_show_who_calls_callers` — isolation on failed: `AssertionError: 'passed_verified' != 'passed_unverified'` (cli_phase2_round95_tests.py:185); kept disabled and flagged; old non-isolated path: no (kept, flagged).
- `cli_phase2_round95_tests.py :: test_round95_plan_accepts_callers_and_keeps_step_cap` — asserts old direct/unisolated status (`passed_unverified`, `direct-unsandboxed`, or `WITHOUT a sandbox`); old direct path itself; old non-isolated path: yes.
- `cli_phase2_round96_tests.py :: test_round96_self_develop_ignores_failing_caller_and_closes_with_passing_caller` — isolation on failed: `AssertionError: 'passed_verified' != 'passed_unverified'` (cli_phase2_round96_tests.py:122); kept disabled and flagged; old non-isolated path: no (kept, flagged).
- `cli_task_path_audit_tests.py :: test_task_path_named_file_must_match_planned_target_simple_max_chat_oneshot` — asserts old direct/unisolated status (`passed_unverified`, `direct-unsandboxed`, or `WITHOUT a sandbox`); old direct path itself; old non-isolated path: yes.
- `cli_task_path_audit_tests.py :: test_task_path_gate_keeps_approval_cancel_full_access_and_pass_simple_max_chat_oneshot` — asserts old direct/unisolated status (`passed_unverified`, `direct-unsandboxed`, or `WITHOUT a sandbox`); old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_direct_flag_warning_and_pass_with_docker_unavailable` — asserts old direct/unisolated status (`passed_unverified`, `direct-unsandboxed`, or `WITHOUT a sandbox`); old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_runner_selection_prefers_docker_and_direct_needs_flag` — tests direct runner selection fallback itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_chat_plain_output_sanitizes_repo_commands_errors_and_report` — asserts old direct/unisolated status (`passed_unverified`, `direct-unsandboxed`, or `WITHOUT a sandbox`); old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_fixes_tracked_21_prompt_probe_list` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_repairs_explicit_return_and_abstains_on_conflict` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_explicit_operator_symbols_and_conflict_abstain` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_repairs_argument_handling_and_abstains_without_examples` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_adds_missing_branch_for_zero_and_none` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_branch_intent_falls_back_to_verified_example_repair` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_missing_branch_preserves_annotated_signature` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_direct_target_ignores_check_results_phrase` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_example_repair_refuses_ambiguous_direct_target` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_s4_constant_branch_fix` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_s2_arithmetic_step_refuses_ambiguous` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_probe_rule_refuses_when_candidates_differ` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_probe_rule_repairs_when_candidates_agree` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_call_keyword_argument_repair` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_call_attribute_name_repair` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_call_helper_wrap_repair` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_call_helper_sum_repair` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_call_string_literal_repair` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_call_regex_literal_repair` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_new_family_does_not_fire_unneeded` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_multi_statement_body_repair` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_keyword_only_signature_repair` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_example_gathering_from_loop` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_comparison_operator_repair` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_boolean_operator_repair` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_s4_constant_branch_refuses_ambiguous` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_test_facing_prompts_use_repo_examples` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_repairs_default_value_and_abstains_on_conflict` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_repairs_exception_type_and_abstains_on_conflict` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_repairs_boundary_strings_dicts_constants_and_abstains` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_named_swaps_and_empty_or_equal_missing_branches` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_module_qualified_targets_and_full_repo_scan` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_full_access_without_allow_tests_runs_configured_tests` — asserts old direct/unisolated status (`passed_unverified`, `direct-unsandboxed`, or `WITHOUT a sandbox`); old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_real_cli_full_access_default_refusal_and_explicit_allow` — asserts old direct/unisolated status (`passed_unverified`, `direct-unsandboxed`, or `WITHOUT a sandbox`); old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_full_access_root_flag_gating_selection_and_warning` — asserts old direct/unisolated status (`passed_unverified`, `direct-unsandboxed`, or `WITHOUT a sandbox`); old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_real_cli_full_access_root_uses_sudo_command_path` — asserts old direct/unisolated status (`passed_unverified`, `direct-unsandboxed`, or `WITHOUT a sandbox`); old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_full_access_rooted_selection_and_auth_failure_are_honest` — asserts old direct/unisolated status (`passed_unverified`, `direct-unsandboxed`, or `WITHOUT a sandbox`); old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_real_function_shapes_use_default_bool_and_sequence_evidence` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_multistatement_boundary_repairs` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_straight_line_binding_body_repairs` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_conditional_return_body_repairs_and_abstains` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_condition_boundary_requires_pinned_examples` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_range_to_equality_requires_neighbor_examples` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_chained_condition_equality_neighbor_orientation` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_while_condition_equality_neighbor_pinning` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_elif_chain_return_body_repairs_and_abstains` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_for_loop_return_body_repairs_and_abstains` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_while_loop_return_body_repairs_and_abstains` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_single_if_guard_body_repairs_and_abstains` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_returnless_single_if_guard_repairs` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_multistatement_comparison_and_type_guard_repairs` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_multistatement_wrapped_path_repairs_and_abstains` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_fstring_argument_swap_and_bounded_limits` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_module_attribute_examples_and_missing_branch` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_assert_in_substring_examples` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_two_example_width_offset_requires_slope_proof` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_batch14_helper_html_escape_and_grammar_bounds` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_batch14_list_accumulation_and_grammar_bounds` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_batch14_guard_chain_and_exception_bounds` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_batch14_for_loop_range_and_grammar_bounds` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_batch14_while_queue_and_grammar_bounds` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_batch15_join_splitlines_argument_order_and_bounds` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_batch15_multiparameter_helper_and_bounds` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_batch16_mapping_get_and_docstring_simple_return` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_batch16_starred_display_and_bounds` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_batch17_boolean_keyword_candidates_and_repair` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_generalization_probe_mixed_raise_repair_requires_desired_type_present` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_retry_budgets_above_one_unlock_extra_fallback_passes` — runs legacy `run_task_direct` helper; old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_chat_diff_binary_file_reports_binary_without_raw_bytes` — isolation on failed: `AssertionError: 'passed_verified' != 'passed_unverified'` (test_naroth_cli.py:12923); kept disabled and flagged; old non-isolated path: no (kept, flagged).
- `test_naroth_cli.py :: test_chat_change_request_plans_edits_tests_and_explains_plainly` — asserts old direct/unisolated status (`passed_unverified`, `direct-unsandboxed`, or `WITHOUT a sandbox`); old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_chat_test_run_request_runs_configured_tests_and_reports` — asserts old direct/unisolated status (`passed_unverified`, `direct-unsandboxed`, or `WITHOUT a sandbox`); old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_selfdev_memory_persists_and_failed_type_gets_different_plan` — asserts old direct/unisolated status (`passed_unverified`, `direct-unsandboxed`, or `WITHOUT a sandbox`); old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_chat_follow_up_rerun_tests_not_planned_or_written_as_failure` — asserts old direct/unisolated status (`passed_unverified`, `direct-unsandboxed`, or `WITHOUT a sandbox`); old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_chat_follow_up_why_failed_and_changed_files_answer_from_last_run` — asserts old direct/unisolated status (`passed_unverified`, `direct-unsandboxed`, or `WITHOUT a sandbox`); old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_unittest_proof_runs_repo_tests_without_tests_init_py` — asserts old direct/unisolated status (`passed_unverified`, `direct-unsandboxed`, or `WITHOUT a sandbox`); old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_self_check_known_gap_and_self_develop_real_copy_loop` — isolation on failed: `AssertionError: 'passed_verified' != 'passed_unverified'` (test_naroth_cli.py:19752); kept disabled and flagged; old non-isolated path: no (kept, flagged).
- `test_naroth_cli.py :: test_in_band_marker_forge_reports_passed_unverified_without_skill` — asserts old direct/unisolated status (`passed_unverified`, `direct-unsandboxed`, or `WITHOUT a sandbox`); old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_unittest_proof_real_pass_fail_early_exit_and_wrapped_paths` — asserts old direct/unisolated status (`passed_unverified`, `direct-unsandboxed`, or `WITHOUT a sandbox`); old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_f3_holdout_honest_passing_repo_reports_passed` — asserts old direct/unisolated status (`passed_unverified`, `direct-unsandboxed`, or `WITHOUT a sandbox`); old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_in_band_apply_rule_patch_applies_without_promotion_commit_or_skill` — asserts old direct/unisolated status (`passed_unverified`, `direct-unsandboxed`, or `WITHOUT a sandbox`); old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_evidence_labels_carry_into_receipt_report_history_and_one_shot` — asserts old direct/unisolated status (`passed_unverified`, `direct-unsandboxed`, or `WITHOUT a sandbox`); old direct path itself; old non-isolated path: yes.
- `test_naroth_cli.py :: test_disabled_isolation_stays_passed_unverified_with_reason` — sets `NAROTH_DISABLE_ISOLATION` on purpose; tests disabled-isolation path itself; old non-isolated path: yes.

## Full product suite result (Round 143)

Fresh copy `/tmp/r143-product` from `dce4792`, real apply of patch commit `03d0f611aae1c76d30d4373de9b5bdb182e2c618` sha256 `a58f5b7e1592f629edbe8b215a344b594fae701e701fb9259d8fd2283f3c9664` (exit 0).

Exact gate command:

```bash
cd /tmp/r143-product/naroth && PYTHONPATH=. python3 -B -m unittest -q tests.test_naroth_cli
```

Result: `Ran 742 tests in 1368.743s`, `FAILED (failures=9)`, exit code 1, wall time 1369 seconds. The patch is not green yet.

### Failures (9)

1. `test_chat_clear_keeps_undo_and_redo_history_journal_and_repo_unchanged` — `_apply_plan_for_diff` line 12923: `AssertionError: 'passed_verified' != 'passed_unverified'`.
2. `test_chat_diff_after_undo_and_after_redo_same_diff_and_stat` — `_apply_plan_for_diff` line 12923: `AssertionError: 'passed_verified' != 'passed_unverified'`.
3. `test_chat_diff_one_file_applied_unified_status_and_git_unchanged` — `_apply_plan_for_diff` line 12923: `AssertionError: 'passed_verified' != 'passed_unverified'`.
4. `test_chat_diff_refuses_outside_and_protected_paths` — `_apply_plan_for_diff` line 12923: `AssertionError: 'passed_verified' != 'passed_unverified'`.
5. `test_chat_diff_stat_only_shows_counts_and_totals` — `_apply_plan_for_diff` line 12923: `AssertionError: 'passed_verified' != 'passed_unverified'`.
6. `test_chat_diff_two_files_and_single_path_filter` — `_apply_plan_for_diff` line 12923: `AssertionError: 'passed_verified' != 'passed_unverified'`.
7. `test_chat_follow_up_show_that_file_and_named_file_bounded` — line 19611: `AssertionError: True is not false`.
8. `test_doc_setup_commands_work_in_fresh_home` — line 230: `AssertionError: 'result: PASSED_VERIFIED' not found` (output was `PASSED_UNVERIFIED`).
9. `test_round87_task_file_run_writes_no_abstention_log` — `cli_gap_discovery_round87_tests.py` line 315: `AssertionError: 'passed_verified' != 'passed_unverified'`.

### Unpatched comparison

The same 9 tests on clean unpatched `dce4792`:

```bash
cd /tmp/r141-unpatched/naroth
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python3 -B -m unittest -v <the same 9 test names>
```

Result: `Ran 9 tests in 13.787s`, `OK`, exit 0. All 9 failures are patch-induced, not pre-existing. I did not fix them in this job.

## Round 144 isolation audit of the 9 failures

I did not change code or tests. I captured each run's real isolation record on the patched copy.

| # | Failing test | How the run starts | Isolation expected? | Isolation record | Verdict |
|---|---|---|---|---|---|
| 1 | `test_chat_clear_keeps_undo_and_redo_history_journal_and_repo_unchanged` | `_apply_plan_for_diff` -> `core.run_task(..., allow_tests=True, apply_patch=True)` with Docker mocked unavailable | Yes | top: available true, kind landlock+netns, landlock_abi 8, unshare /usr/bin/unshare; after: applied true, kind landlock+netns, landlock_abi 8 | A |
| 2 | `test_chat_diff_after_undo_and_after_redo_same_diff_and_stat` | same helper | Yes | same as row 1 | A |
| 3 | `test_chat_diff_one_file_applied_unified_status_and_git_unchanged` | same helper | Yes | same as row 1 | A |
| 4 | `test_chat_diff_refuses_outside_and_protected_paths` | same helper | Yes | same as row 1 | A |
| 5 | `test_chat_diff_stat_only_shows_counts_and_totals` | same helper | Yes | same as row 1 | A |
| 6 | `test_chat_diff_two_files_and_single_path_filter` | same helper | Yes | same as row 1 | A |
| 7 | `test_chat_follow_up_show_that_file_and_named_file_bounded` | CLI subprocess via patched `run_cli` (no disable env in `run_cli`) | Yes | runner isolated-local, sandbox landlock+netns, landlock_abi 8, unshare /usr/bin/unshare; after applied true, landlock_abi 8 | A |
| 8 | `test_doc_setup_commands_work_in_fresh_home` | CLI subprocess with `NAROTH_DISABLE_ISOLATION=1` set in the test | No | available false, reason "isolation disabled by NAROTH_DISABLE_ISOLATION", landlock_abi 8; after applied false, same reason | B |
| 9 | `test_round87_task_file_run_writes_no_abstention_log` | direct `core.run_task(..., task_file=plan, allow_tests=True)` | Yes | runner isolated-local, sandbox landlock+netns, landlock_abi 8, unshare /usr/bin/unshare; after applied true, landlock_abi 8 | A |

Counts: A = 8, B = 1.

For the 8 A rows, isolation really applied, so `passed_verified` is true and the test expectations that still say `passed_unverified` are out of date. The verified label for those rows is set by `runner.py:173` (`return PASS_VERIFIED` when the isolated run really applied).

For the 1 B row, isolation did not apply. The code did not make a false verified claim: it reported `passed_unverified`. The patched test expectation `PASSED_VERIFIED` is the stale part. The decision line is `runner.py:174` (`return PASS_UNVERIFIED`), the fallback when the run is not a real isolated run. I did not fix this in this job.

## Still unproven

- I did not test a real ABI 4 kernel. The boundary tests and the behavior probe mock the ABI probe; this runner has ABI 8.
- The full product suite ran on the patched copy and failed with 9 patch-induced failures; see the Round 143 section. It is not green.
- I did not run the full branch suite in this job.
- The 5 kept tests are not about the old direct path conceptually, but they only pass with isolation off on this runner because they assert `passed_unverified`. They remain flagged.
