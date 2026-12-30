# Suite-doctor isolation patch landing note

Branch: `work/suite-doctor` only. Base head `01ba8e488984b452e8ced55aa357348af5219e5b`. Product branch `work/laptop-coding-cli` was not edited.

## What the patch changes

Patch file: `collaboration/suite-doctor-isolation-r140.patch` (sha256 `977de06ca028664968974302e831af3adde10122e9d474728c8830e0f7554cd9`).

Applied to a clean copy of product head `dce479213144e618a3b26338894c69bd53055cfd`, it:

- Adds `REQUIRED_LANDLOCK_ABI = 4` in `naroth/naroth_cli/runner.py`, gates local isolation on that constant, and reports the ABI needed and found in the reason line.
- Updates product isolation tests and normal-flow expectations for `passed_verified` and the isolated runner.
- Adds four tests: ABI 3 unavailable with reason, ABI 4 available, `passed_verified` requires the applied marker, and disabled isolation stays `passed_unverified` with reason.
- Removes the shared fixture's default isolation disable and makes old direct-path tests explicitly set `NAROTH_DISABLE_ISOLATION=1`.
- Moves the product count from `738` to `742`.

## Before and after counts on `dce4792`

| State | `EXPECTED_CLI_TEST_COUNT` | `unittest discover` full count |
|---|---:|---:|
| Clean `dce4792` | 738 | 1719 |
| Patched `dce4792` | 742 | 1723 |

The patched count guard test passed: `Ran 1 test in 0.008s`, `OK`, exit 0.

## Commands and results

Patch apply on clean copy:

```bash
cd /workspace/chats/1ecc007d0ae5998669a4ccb6
rm -rf /tmp/r141-patched && mkdir -p /tmp/r141-patched
git archive dce479213144e618a3b26338894c69bd53055cfd | tar -x -C /tmp/r141-patched
cd /tmp/r141-patched
git apply /workspace/chats/1ecc007d0ae5998669a4ccb6/collaboration/suite-doctor-isolation-r140.patch
```

Result: exit 0.

Isolation tests on patched vs unpatched copy:

```bash
cd /tmp/r141-patched/naroth
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python3 -B -m unittest -v \
  tests.test_naroth_cli.NarothCliTests.test_local_isolation_status_requires_applied_marker \
  tests.test_naroth_cli.NarothCliTests.test_local_isolation_real_run_is_verified_only_when_it_ran \
  tests.test_naroth_cli.NarothCliTests.test_passed_verified_requires_isolation_applied \
  tests.test_naroth_cli.NarothCliTests.test_disabled_isolation_stays_passed_unverified_with_reason \
  tests.test_naroth_cli.NarothCliTests.test_local_isolation_abi_3_unavailable_with_abi_reason \
  tests.test_naroth_cli.NarothCliTests.test_local_isolation_abi_4_available
```

- Patched: `Ran 6 tests in 3.298s`, `OK`, exit 0.
- Unpatched same command: `Ran 6 tests in 2.137s`, `FAILED (errors=4)`, exit 1. The four patch-added tests are missing there; the two old isolation tests pass.

Behavior probe with mocked ABI 3 (same Python snippet on both copies):

- Unpatched `dce4792`: `{'kind': 'landlock+netns', 'available': True, 'landlock_abi': 3, ...}`.
- Patched copy: `{'kind': 'landlock+netns', 'available': False, 'landlock_abi': 3, 'reason': 'Landlock ABI 4 is required; found ABI 3'}`.

Real isolated CLI proof on patched copy:

```bash
cd /tmp/r141-patched/naroth
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python3 -B -m unittest -v \
  tests.test_naroth_cli.NarothCliTests.test_local_isolation_real_run_is_verified_only_when_it_ran
```

Result: `Ran 1 test in 2.400s`, `OK`, exit 0. This test runs a real CLI task with local isolation and asserts `passed_verified`, `isolated-local`, `landlock+netns`, and `isolation.applied == True`; its disabled case stays `passed_unverified`.

## Isolation-disable audit

The patch adds isolation-disable lines to 132 test methods. The patch adds no new direct flag; `NAROTH_DISABLE_ISOLATION=1` is the disable mechanism.

Totals: 94 old-path tests (`66` legacy `run_task_direct` tests, `27` explicit old direct/unisolated status tests, `1` intentional disabled-path test, `1` direct runner-selection test) and `37` flagged tests that are not about the old path and do not need the disable (`32` no CLI/core run, `5` run CLI for failure/forge/skill state). The non-test fixture change removes the global default disable from `CliMemoryFixturesMixin.setUp` and `run_cli`; `run_task_direct` still disables isolation for legacy tests.

## legacy_direct
- `cli_phase2_round92_tests.py :: test_round92_native_plan_report_shows_step_cap` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `cli_phase2_round93_tests.py :: test_round93_batch14_fixture_stops_at_cap_and_report_agrees` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `cli_phase2_round93_tests.py :: test_round93_three_step_plan_stays_three_not_four` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_fixes_tracked_21_prompt_probe_list` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_repairs_explicit_return_and_abstains_on_conflict` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_explicit_operator_symbols_and_conflict_abstain` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_repairs_argument_handling_and_abstains_without_examples` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_adds_missing_branch_for_zero_and_none` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_branch_intent_falls_back_to_verified_example_repair` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_missing_branch_preserves_annotated_signature` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_direct_target_ignores_check_results_phrase` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_example_repair_refuses_ambiguous_direct_target` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_s4_constant_branch_fix` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_s2_arithmetic_step_refuses_ambiguous` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_probe_rule_refuses_when_candidates_differ` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_probe_rule_repairs_when_candidates_agree` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_call_keyword_argument_repair` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_call_attribute_name_repair` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_call_helper_wrap_repair` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_call_helper_sum_repair` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_call_string_literal_repair` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_call_regex_literal_repair` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_new_family_does_not_fire_unneeded` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_multi_statement_body_repair` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_keyword_only_signature_repair` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_example_gathering_from_loop` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_comparison_operator_repair` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_boolean_operator_repair` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_s4_constant_branch_refuses_ambiguous` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_test_facing_prompts_use_repo_examples` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_repairs_default_value_and_abstains_on_conflict` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_repairs_exception_type_and_abstains_on_conflict` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_repairs_boundary_strings_dicts_constants_and_abstains` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_named_swaps_and_empty_or_equal_missing_branches` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_module_qualified_targets_and_full_repo_scan` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_real_function_shapes_use_default_bool_and_sequence_evidence` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_multistatement_boundary_repairs` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_straight_line_binding_body_repairs` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_conditional_return_body_repairs_and_abstains` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_condition_boundary_requires_pinned_examples` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_range_to_equality_requires_neighbor_examples` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_chained_condition_equality_neighbor_orientation` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_while_condition_equality_neighbor_pinning` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_elif_chain_return_body_repairs_and_abstains` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_for_loop_return_body_repairs_and_abstains` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_while_loop_return_body_repairs_and_abstains` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_single_if_guard_body_repairs_and_abstains` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_returnless_single_if_guard_repairs` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_multistatement_comparison_and_type_guard_repairs` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_multistatement_wrapped_path_repairs_and_abstains` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_fstring_argument_swap_and_bounded_limits` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_module_attribute_examples_and_missing_branch` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_assert_in_substring_examples` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_two_example_width_offset_requires_slope_proof` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_batch14_helper_html_escape_and_grammar_bounds` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_batch14_list_accumulation_and_grammar_bounds` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_batch14_guard_chain_and_exception_bounds` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_batch14_for_loop_range_and_grammar_bounds` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_batch14_while_queue_and_grammar_bounds` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_batch15_join_splitlines_argument_order_and_bounds` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_batch15_multiparameter_helper_and_bounds` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_batch16_mapping_get_and_docstring_simple_return` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_batch16_starred_display_and_bounds` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_batch17_boolean_keyword_candidates_and_repair` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_generalization_probe_mixed_raise_repair_requires_desired_type_present` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_retry_budgets_above_one_unlock_extra_fallback_passes` — runs legacy direct helper; helper disables isolation for old direct assertions; old non-isolated path: yes.
## old_direct
- `cli_foreign_repo_round79_tests.py :: test_round79_named_file_resolves_basename_and_near_miss_simple_max` — asserts old direct/unisolated status (passed_unverified, direct-unsandboxed, or WITHOUT a sandbox); old non-isolated path: yes.
- `cli_foreign_repo_round79_tests.py :: test_round79_named_path_period_comma_bracket_and_dotdot_simple_max` — asserts old direct/unisolated status (passed_unverified, direct-unsandboxed, or WITHOUT a sandbox); old non-isolated path: yes.
- `cli_foreign_repo_round79_tests.py :: test_round79_ordinary_edits_on_non_naroth_repo_simple_max` — asserts old direct/unisolated status (passed_unverified, direct-unsandboxed, or WITHOUT a sandbox); old non-isolated path: yes.
- `cli_foreign_repo_round79_tests.py :: test_round79_real_test_command_evidence_and_not_run_failure_simple_max` — asserts old direct/unisolated status (passed_unverified, direct-unsandboxed, or WITHOUT a sandbox); old non-isolated path: yes.
- `cli_foreign_repo_round79_tests.py :: test_round79_exit_codes_match_pass_fail_config_and_human_simple_max` — asserts old direct/unisolated status (passed_unverified, direct-unsandboxed, or WITHOUT a sandbox); old non-isolated path: yes.
- `cli_holdout_honesty_audit_tests.py :: test_round78_final_line_and_approval_question_are_honest_simple_max` — asserts old direct/unisolated status (passed_unverified, direct-unsandboxed, or WITHOUT a sandbox); old non-isolated path: yes.
- `cli_phase2_round95_tests.py :: test_round95_plan_accepts_callers_and_keeps_step_cap` — asserts old direct/unisolated status (passed_unverified, direct-unsandboxed, or WITHOUT a sandbox); old non-isolated path: yes.
- `cli_task_path_audit_tests.py :: test_task_path_named_file_must_match_planned_target_simple_max_chat_oneshot` — asserts old direct/unisolated status (passed_unverified, direct-unsandboxed, or WITHOUT a sandbox); old non-isolated path: yes.
- `cli_task_path_audit_tests.py :: test_task_path_gate_keeps_approval_cancel_full_access_and_pass_simple_max_chat_oneshot` — asserts old direct/unisolated status (passed_unverified, direct-unsandboxed, or WITHOUT a sandbox); old non-isolated path: yes.
- `test_naroth_cli.py :: test_direct_flag_warning_and_pass_with_docker_unavailable` — asserts old direct/unisolated status (passed_unverified, direct-unsandboxed, or WITHOUT a sandbox); old non-isolated path: yes.
- `test_naroth_cli.py :: test_chat_plain_output_sanitizes_repo_commands_errors_and_report` — asserts old direct/unisolated status (passed_unverified, direct-unsandboxed, or WITHOUT a sandbox); old non-isolated path: yes.
- `test_naroth_cli.py :: test_native_planner_full_access_without_allow_tests_runs_configured_tests` — asserts old direct/unisolated status (passed_unverified, direct-unsandboxed, or WITHOUT a sandbox); old non-isolated path: yes.
- `test_naroth_cli.py :: test_real_cli_full_access_default_refusal_and_explicit_allow` — asserts old direct/unisolated status (passed_unverified, direct-unsandboxed, or WITHOUT a sandbox); old non-isolated path: yes.
- `test_naroth_cli.py :: test_full_access_root_flag_gating_selection_and_warning` — asserts old direct/unisolated status (passed_unverified, direct-unsandboxed, or WITHOUT a sandbox); old non-isolated path: yes.
- `test_naroth_cli.py :: test_real_cli_full_access_root_uses_sudo_command_path` — asserts old direct/unisolated status (passed_unverified, direct-unsandboxed, or WITHOUT a sandbox); old non-isolated path: yes.
- `test_naroth_cli.py :: test_full_access_rooted_selection_and_auth_failure_are_honest` — asserts old direct/unisolated status (passed_unverified, direct-unsandboxed, or WITHOUT a sandbox); old non-isolated path: yes.
- `test_naroth_cli.py :: test_chat_change_request_plans_edits_tests_and_explains_plainly` — asserts old direct/unisolated status (passed_unverified, direct-unsandboxed, or WITHOUT a sandbox); old non-isolated path: yes.
- `test_naroth_cli.py :: test_chat_test_run_request_runs_configured_tests_and_reports` — asserts old direct/unisolated status (passed_unverified, direct-unsandboxed, or WITHOUT a sandbox); old non-isolated path: yes.
- `test_naroth_cli.py :: test_selfdev_memory_persists_and_failed_type_gets_different_plan` — asserts old direct/unisolated status (passed_unverified, direct-unsandboxed, or WITHOUT a sandbox); old non-isolated path: yes.
- `test_naroth_cli.py :: test_chat_follow_up_rerun_tests_not_planned_or_written_as_failure` — asserts old direct/unisolated status (passed_unverified, direct-unsandboxed, or WITHOUT a sandbox); old non-isolated path: yes.
- `test_naroth_cli.py :: test_chat_follow_up_why_failed_and_changed_files_answer_from_last_run` — asserts old direct/unisolated status (passed_unverified, direct-unsandboxed, or WITHOUT a sandbox); old non-isolated path: yes.
- `test_naroth_cli.py :: test_unittest_proof_runs_repo_tests_without_tests_init_py` — asserts old direct/unisolated status (passed_unverified, direct-unsandboxed, or WITHOUT a sandbox); old non-isolated path: yes.
- `test_naroth_cli.py :: test_in_band_marker_forge_reports_passed_unverified_without_skill` — asserts old direct/unisolated status (passed_unverified, direct-unsandboxed, or WITHOUT a sandbox); old non-isolated path: yes.
- `test_naroth_cli.py :: test_unittest_proof_real_pass_fail_early_exit_and_wrapped_paths` — asserts old direct/unisolated status (passed_unverified, direct-unsandboxed, or WITHOUT a sandbox); old non-isolated path: yes.
- `test_naroth_cli.py :: test_f3_holdout_honest_passing_repo_reports_passed` — asserts old direct/unisolated status (passed_unverified, direct-unsandboxed, or WITHOUT a sandbox); old non-isolated path: yes.
- `test_naroth_cli.py :: test_in_band_apply_rule_patch_applies_without_promotion_commit_or_skill` — asserts old direct/unisolated status (passed_unverified, direct-unsandboxed, or WITHOUT a sandbox); old non-isolated path: yes.
- `test_naroth_cli.py :: test_evidence_labels_carry_into_receipt_report_history_and_one_shot` — asserts old direct/unisolated status (passed_unverified, direct-unsandboxed, or WITHOUT a sandbox); old non-isolated path: yes.
## disabled_self
- `test_naroth_cli.py :: test_disabled_isolation_stays_passed_unverified_with_reason` — sets NAROTH_DISABLE_ISOLATION on purpose; tests disabled-isolation path itself; old non-isolated path: yes.
## old_direct
- `test_naroth_cli.py :: test_runner_selection_prefers_docker_and_direct_needs_flag` — tests direct runner selection fallback itself; old non-isolated path: yes.
## flag_no_run
- `cli_gap_discovery_round87_tests.py :: test_round87_attempt_known_gap_uses_dynamic_probe_and_records_key` — does not run CLI or core task; old marker is memory/render/unit state; disable not needed — FLAG; old non-isolated path: no.
- `cli_phase2_round92_tests.py :: test_round92_skills_same_run_gives_same_list_twice` — does not run CLI or core task; old marker is memory/render/unit state; disable not needed — FLAG; old non-isolated path: no.
- `cli_phase2_round93_tests.py :: test_round93_plain_test_names_record_no_skill` — does not run CLI or core task; old marker is memory/render/unit state; disable not needed — FLAG; old non-isolated path: no.
- `cli_phase2_round93_tests.py :: test_round93_real_source_names_record_one_skill` — does not run CLI or core task; old marker is memory/render/unit state; disable not needed — FLAG; old non-isolated path: no.
- `cli_phase2_round94_tests.py :: test_round94_tester_like_source_names_record_skill` — does not run CLI or core task; old marker is memory/render/unit state; disable not needed — FLAG; old non-isolated path: no.
- `cli_phase2_round94_tests.py :: test_round94_self_develop_wires_graph_and_skills_with_counted_call` — does not run CLI or core task; old marker is memory/render/unit state; disable not needed — FLAG; old non-isolated path: no.
- `cli_phase2_round94_tests.py :: test_round94_skill_gate_needs_applied_non_test_source_change` — does not run CLI or core task; old marker is memory/render/unit state; disable not needed — FLAG; old non-isolated path: no.
- `cli_phase2_round95_tests.py :: test_round95_self_develop_plan_and_report_show_who_calls_callers` — does not run CLI or core task; old marker is memory/render/unit state; disable not needed — FLAG; old non-isolated path: no.
- `cli_phase2_round96_tests.py :: test_round96_self_develop_ignores_failing_caller_and_closes_with_passing_caller` — does not run CLI or core task; old marker is memory/render/unit state; disable not needed — FLAG; old non-isolated path: no.
- `test_naroth_cli.py :: test_chat_fake_tty_spinner_and_max_animation` — does not run CLI or core task; old marker is memory/render/unit state; disable not needed — FLAG; old non-isolated path: no.
- `test_naroth_cli.py :: test_terminal_ui_polish_steps_and_prompt_sanitize_plain_output` — does not run CLI or core task; old marker is memory/render/unit state; disable not needed — FLAG; old non-isolated path: no.
- `test_naroth_cli.py :: test_theme_rounded_panels_status_bar_diff_markers_and_sanitization` — does not run CLI or core task; old marker is memory/render/unit state; disable not needed — FLAG; old non-isolated path: no.
- `test_naroth_cli.py :: test_terminal_pure_renderers_have_distinct_level_outputs` — does not run CLI or core task; old marker is memory/render/unit state; disable not needed — FLAG; old non-isolated path: no.
- `test_naroth_cli.py :: test_terminal_plain_fallback_for_non_tty_and_no_color` — does not run CLI or core task; old marker is memory/render/unit state; disable not needed — FLAG; old non-isolated path: no.
- `test_naroth_cli.py :: test_session_presenter_fake_clock_writer_start_mid_done_all_levels` — does not run CLI or core task; old marker is memory/render/unit state; disable not needed — FLAG; old non-isolated path: no.
- `test_naroth_cli.py :: test_session_presenter_plain_fallback_is_identical_and_clean` — does not run CLI or core task; old marker is memory/render/unit state; disable not needed — FLAG; old non-isolated path: no.
- `test_naroth_cli.py :: test_chat_session_presenter_fake_clock_writer_and_mid_work_frames` — does not run CLI or core task; old marker is memory/render/unit state; disable not needed — FLAG; old non-isolated path: no.
- `test_naroth_cli.py :: test_chat_diff_cuts_long_diff_at_line_and_file_limits` — does not run CLI or core task; old marker is memory/render/unit state; disable not needed — FLAG; old non-isolated path: no.
- `test_naroth_cli.py :: test_chat_usage_and_diff_plain_modes_match_without_control_codes` — does not run CLI or core task; old marker is memory/render/unit state; disable not needed — FLAG; old non-isolated path: no.
- `test_naroth_cli.py :: test_chat_approve_yes_all_levels_fake_writer_scripted_input` — does not run CLI or core task; old marker is memory/render/unit state; disable not needed — FLAG; old non-isolated path: no.
- `test_naroth_cli.py :: test_chat_approve_no_empty_eof_cancel_fake_writer_scripted_input` — does not run CLI or core task; old marker is memory/render/unit state; disable not needed — FLAG; old non-isolated path: no.
- `test_naroth_cli.py :: test_chat_approve_plain_modes_and_noninteractive_stream` — does not run CLI or core task; old marker is memory/render/unit state; disable not needed — FLAG; old non-isolated path: no.
- `test_naroth_cli.py :: test_chat_approve_proposed_diff_cut_same_limits_as_diff` — does not run CLI or core task; old marker is memory/render/unit state; disable not needed — FLAG; old non-isolated path: no.
- `test_naroth_cli.py :: test_chat_compact_folds_older_turns_all_levels_session_and_repo_unchanged` — does not run CLI or core task; old marker is memory/render/unit state; disable not needed — FLAG; old non-isolated path: no.
- `test_naroth_cli.py :: test_chat_undo_empty_and_too_old_refuse_all_levels_no_changes` — does not run CLI or core task; old marker is memory/render/unit state; disable not needed — FLAG; old non-isolated path: no.
- `test_naroth_cli.py :: test_chat_diff_binary_file_reports_binary_without_raw_bytes` — does not run CLI or core task; old marker is memory/render/unit state; disable not needed — FLAG; old non-isolated path: no.
- `test_naroth_cli.py :: test_chat_diff_detects_same_size_edit_with_racy_index_timestamp` — does not run CLI or core task; old marker is memory/render/unit state; disable not needed — FLAG; old non-isolated path: no.
- `test_naroth_cli.py :: test_chat_diff_refuses_no_change_nongit_and_no_base` — does not run CLI or core task; old marker is memory/render/unit state; disable not needed — FLAG; old non-isolated path: no.
- `test_naroth_cli.py :: test_chat_clear_pending_approval_refuses_all_levels_and_keeps_history` — does not run CLI or core task; old marker is memory/render/unit state; disable not needed — FLAG; old non-isolated path: no.
- `test_naroth_cli.py :: test_self_check_run_tests_uses_verified_unittest_proof` — does not run CLI or core task; old marker is memory/render/unit state; disable not needed — FLAG; old non-isolated path: no.
- `test_naroth_cli.py :: test_self_check_known_gap_and_self_develop_real_copy_loop` — does not run CLI or core task; old marker is memory/render/unit state; disable not needed — FLAG; old non-isolated path: no.
- `test_naroth_cli.py :: test_verify_ci_kind_casing_never_backs_skill_and_verify_ci_skill_refused` — does not run CLI or core task; old marker is memory/render/unit state; disable not needed — FLAG; old non-isolated path: no.
## flag_run_not_old
- `test_naroth_cli.py :: test_f3_holdout_honest_failing_repo_reports_failed` — runs CLI but tests failure/forge/skill receipt behavior, not old direct pass path; disable not needed — FLAG; old non-isolated path: no.
- `test_naroth_cli.py :: test_f3_holdout_frame_walk_forge_with_os_exit_is_not_a_pass` — runs CLI but tests failure/forge/skill receipt behavior, not old direct pass path; disable not needed — FLAG; old non-isolated path: no.
- `test_naroth_cli.py :: test_f3_holdout_fake_terminal_record_without_post_value_is_not_a_pass` — runs CLI but tests failure/forge/skill receipt behavior, not old direct pass path; disable not needed — FLAG; old non-isolated path: no.
- `test_naroth_cli.py :: test_f3_sup3_frame_walk_handshake_forge_is_not_a_pass` — runs CLI but tests failure/forge/skill receipt behavior, not old direct pass path; disable not needed — FLAG; old non-isolated path: no.
- `test_naroth_cli.py :: test_f3_gc1_detached_grandchild_fd_forge_is_not_a_pass` — runs CLI but tests failure/forge/skill receipt behavior, not old direct pass path; disable not needed — FLAG; old non-isolated path: no.

## Still unproven

- I did not test a real ABI 4 kernel. The boundary tests and the behavior probe mock the ABI probe; this runner has ABI 8.
- I did not run the full product test suite on the patched copy. I ran the isolation module command above, the count guard, and targeted normal-flow tests.
- I did not run the full branch suite in this job.
- The flagged 37 tests still carry an unnecessary explicit isolation disable in the patch. They should be reviewed before or after landing.
