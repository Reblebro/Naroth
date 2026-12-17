# Suite Doctor round-5 test audit at `599f7e4`

- Branch audited: `work/suite-doctor` (read-only detached checkout)
- Exact commit tested: `599f7e4b13c3cb0fa2d364a07b1c66bd5542c1cd`
- Remote tip confirmed by `cloud_git fetch` and GitHub `refs/heads/work/suite-doctor`: `599f7e4b13c3cb0fa2d364a07b1c66bd5542c1cd`
- New commits confirmed from `89aa908fc7028cda651684f52fef47a391ab3329`: `65d5460d294758f776df94403b46e69a5f1eaa47` and `599f7e4b13c3cb0fa2d364a07b1c66bd5542c1cd`
- Diff from `89aa908fc7028cda651684f52fef47a391ab3329` changed only two test files: `naroth/test_local_gaps_round5.py` (new, 423 lines, 18 tests) and `naroth/test_seth_code91.py` (+17 lines, 2 added tests). No production source changed and no existing assertion was changed. The 20-test claim is accurate.

## Test and coverage results

- Focused new tests only: `test_local_gaps_round5` plus the two new methods in `test_seth_code91` ran **20 tests in 0.295s**, OK.
- Focused new test files: `test_local_gaps_round5 test_seth_code91` ran **34 tests in 0.494s**, OK (18 + 16 total in `test_seth_code91`).
- Full suite (`PYTHONPATH=. python3 -B run_full_suite.py` from `naroth`): **1311 tests in 371.99s**, OK. Summary: `total=1311 passed=1311 failed=0 errors=0 skipped=0 time=371.99s`.
- Full-suite coverage with temporary `coverage 7.18.0` outside the repository and a `/tmp` data file: coverage run passed 1311 tests in 660.44s.
  - Unfiltered report including test files: `TOTAL 24604 statements, 1006 missed, 95.911%`.
  - Non-test source files with `--omit='test_*.py' --precision=3`: `TOTAL 13461 statements, 905 missed, 93.277%`.
- Focused two-file coverage run (34 tests, not the full suite): `TOTAL 24604, 22238 missed, 9.616%`; omitting tests: `TOTAL 13461, 11582 missed, 13.959%`.
- Against the `89aa908` audit baseline (1291 tests, 95.410% including tests / 92.482% non-test), the 20 new tests raise full-suite coverage by about 0.5 and 0.8 percentage points respectively, reducing missed non-test lines from 1012 to 905.

## Sound and weak new tests

Judgment: **15 sound, 5 weak** (out of 20 new tests).

## Confirmed weak tests

Each mutation ran against a temporary copy loaded before the checkout with `PYTHONPATH=<mutant-dir>:<checkout>/naroth`, from `/tmp`, with `python3 -B -m unittest <test-id> -q`. The target checkout was not edited.

| Test (file:lines) | Mutation / repro | Expected | Observed |
|---|---|---|---|
| `naroth/test_seth_code91.py:117-122` `test_replace_requires_unique_existing_text` | In `naroth/seth_code91.py:225`, change `s.count(old)!=1` to `s.count(old)==0` (reject only absent text). Run `test_seth_code91.CodeAgentTests.test_replace_requires_unique_existing_text`. | The test should fail when non-unique replacement text is accepted. Commit `599f7e4` explicitly claims it checks rejection of "non-unique replacement text". | `Ran 1 test`, `OK` (rc=0). The fixture only uses `old="absent text"` (0 occurrences) and never tests text occurring twice. The broken uniqueness check passes. |
| `naroth/test_local_gaps_round5.py:111-136` `test_main_rejects_bad_destination_and_preserves_receipt` | In `naroth/collaboration_mailbox.py:185`, replace `if not dest.is_dir():` with `if False:`. Run `test_local_gaps_round5.CollaborationMailboxLocalTests.test_main_rejects_bad_destination_and_preserves_receipt`. | The `not-a-directory` subcase should fail when the destination guard is removed. | `Ran 1 test`, `OK` (rc=0). The second subcase reuses the malformed `bad` inbox (`format=bad`, `requests=[]`) at lines 118-119 and 131, so `respond()` errors anyway and prints the same generic message. The destination guard is never isolated. |
| `naroth/test_local_gaps_round5.py:38-86` `test_snapshot_describe_and_collect_real_report_edges` | In `naroth/activity_monitor.py:31`, disable `if len(raw) > MAX_BYTES:` (`if False`). Run the test. | The oversized-file assertion (fixture line 44, snapshot expectation lines 50-55) should fail if the size guard is removed. | `Ran 1 test`, `OK` (rc=0). The oversized fixture `b'x'*(MAX_BYTES+1)` is also invalid JSON, so removing the size guard still yields `unavailable` through JSON parsing. The rest of this test is strong: disabling change counting fails it. |
| `naroth/test_local_gaps_round5.py:222-240` `test_native_growth_bounds_and_supervisor_budget_and_auth` | In `naroth/selfdev_supervisor97.py:73`, make `authorized()` always return `False`. Run the test. | The `_auth` part of the test should fail against an always-false authorization function. | `Ran 1 test`, `OK` (rc=0). Line 240 only asserts `False` for a missing configuration file; no valid authorization case is checked here. Existing `test_selfdev_supervisor97` covers positive auth, but this new test's auth assertion is hollow. |
| `naroth/test_local_gaps_round5.py:323-333` `test_self_evolve_type_suffix_mutations_recompile` | Wrap `self_evolve97.mutations` to return the first option's revised source under both expected names (copy `project_logs.py` alongside the mutant because `self_evolve97.ROOT` resolves to the module directory). Run the test. | The test should fail if the two named suffix mutations produce identical/broken variants. | `Ran 1 test`, `OK` (rc=0). It checks exact names, that each revised source differs from the original, contains `(?:Exception|Error`, and compiles; duplicate first-variant source passes all checks. Line 333 `name.startswith('class-suffix:')` is redundant after the exact name-list assertion. |

## Guard/failure-path and blocked-function honesty

No claim was found that a blocked success path is unlocked. The commit message for `65d5460` describes "guard behavior tests", "guard evaluation", and "CLI validation branches"; the test names describe guards, busy, unavailable, or error paths.

- `self_develop96.sandbox` (`test_local_gaps_round5.py:212-220`): tests only guard failures (`unknown approved test`, bad digest, comma in mount path); test name ends in `sandbox_guards`. Honest guard-only coverage; Docker success path is not claimed.
- `native_chat_adapter.reply` (`test_local_gaps_round5.py:242-255`): tests only the busy branch while holding the real lock, exact busy result, and lock release; test name is `test_native_adapter_busy_branch`. Honest busy-path-only coverage; success is not claimed.
- `local_verification66.page` / `brain` (`test_local_gaps_round5.py:335-339`): both assertions expect only `{'status': 'unavailable'}`; test name is `test_local_verification_unavailable_paths`. Honest unavailable-path-only coverage; success is not claimed.

Other negative-branch tests are also named as guards or error paths: `project_patch71.current` false cases (`_current_guard`), `behavior.interpret` unsupported node (`_and_cli_errors`), `workflow.watch` error event (`_emits_real_error_event`), `calculation_construct.propose` invalid loop mode (`_loop_guard`), `approve_language88.main` existing output guard (`_output_guard`), and `seth_code91.main` rejected budget/test list (`_rejects_...`). Their positive paths are covered by existing tests where applicable; these new assertions are branch tests, not claims of full success coverage. `self_develop96.source_dir` nested-layout success and ambiguous-layout branches are not exercised by the round-5 test (removing the nested branch still passes it); the test does exercise the symlink layout guard as named.

## Representative strong mutation checks

These sound tests failed when the covered behavior was broken, confirming they are not hollow:

- `test_model_errors_three_times_report_model_error`: threshold changed from 3 to 4 failures -> `FAILED (failures=1)`.
- `test_snapshot_describe_and_collect_real_report_edges`: activity change tracking disabled -> `FAILED (failures=1)`.
- `test_project_logs_post_open_race_and_mid_read_change`: final fstat/size guard disabled -> `FAILED (failures=1)`.
- `test_seth_code_main_rejects_invalid_budget_and_test_list`: run budget guard disabled -> `FAILED (failures=1, errors=1)`.
- `test_praxis_guard_evaluation_code_rows_and_grading`: `guard_eval` forced True -> `FAILED (failures=1)`.
- `test_read_file_report_summary_inbox_schema_and_publish_name`: mailbox read size limit disabled -> `FAILED (failures=1)`.
- `test_self_develop_safe_state_and_approve_language_output_guard`: state/source separation guard disabled -> `FAILED (failures=1)`.

## Confirmed defects and disposition

Confirmed test defects are the 5 weak tests above. The first directly contradicts the commit message claim for `599f7e4`: it says the code agent rejects non-unique replacement text, but the test only checks absent text. No production code changed in this diff and no new production defect was found. The `work/suite-doctor` branch was not modified.
