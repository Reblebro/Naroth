# Suite Doctor audit at `0db74b8`

- Branch audited: `work/suite-doctor` (read-only detached checkout)
- Exact commit tested: `0db74b846255ebb3c01eaf8b87e3f8d4be000e43`
- Parents: `cebcd4644599c80c72924f7262bcf5fe3460c695`, then `50fe20021551bdc22d05f2d70c52c7da7c3e04ad`
- Subject: `Run round-13 mutation sweep and strengthen workflow tests`
- The target branch was not edited. Detached checkout, disposable copies, scripts, coverage data, and logs were removed after the audit.

## 1. Diff scope since `50fe200`: PASS

`git diff 50fe200..0db74b8` changes **4 files only**, all tests or docs, with **no production code changes**:

| File | Insertions | Deletions |
| --- | ---: | ---: |
| `naroth/docs/suite-doctor-mutation-record.md` | 188 | 0 |
| `naroth/test_backlog_round8.py` | 96 | 5 |
| `naroth/test_native_checkpoint_round9.py` | 17 | 18 |
| `naroth/test_workflow_round11.py` | 45 | 1 |

Total: `+346/-24`. Filtering out `naroth/test_*.py` and `naroth/docs/` leaves no files. The two commits are `cebcd46` (16 survivors plus transfer79 branch) and `0db74b8` (round-13 tests/docs). HEAD stayed at exact `0db74b846255ebb3c01eaf8b87e3f8d4be000e43`.

## 2. The 16 `5300a2e` survivors are now really killed: PASS

All 16 prior survivor mutations (R12-01..R12-16, matching prior audit rows A01..A16) were re-applied at exact tip `0db74b8`, one at a time, in a disposable copy. Every focused test exited with **rc=1 and `FAILED (failures=1)`** (no errors, no timeouts). This is 16/16 killed, versus 16/16 surviving at `50fe200`.

| ID | File:line | Mutation summary | Focused test | Result |
| --- | --- | --- | --- | --- |
| A01 / R12-01 | `first_session.py:89` | Remove `repairs_passed==repairs_total` from `ok` | `test_first_session_collect_captures_comprehension_error` | KILLED, failures=1 |
| A02 / R12-02 | `selfdev_behavior97.py:14` | String cap `<=128` to `<=1` | `test_behavior_worker_reports_valid_and_rejects_invalid_observation` | KILLED, failures=1 |
| A03 / R12-03 | `selfdev_behavior97.py:14` | Dict cap `<=8` to `<=1` | same | KILLED, failures=1 |
| A04 / R12-04 | `selfdev_behavior97.py:14` | Remove `value is None or ` | same | KILLED, failures=1 |
| A05 / R12-05 | `selfdev_harness97.py:22` | Remove `self.assertTrue(result.wasSuccessful())` | `test_harness_runs_cases_and_prints_receipt` | KILLED, failures=1 |
| A06 / R12-06 | `selfdev_harness97.py:25` | Remove `test_snapshot_and_publish` exclusion | same | KILLED, failures=1 |
| A07 / R12-07 | `run_full_suite.py:46` | `return 0 if ... else 1` to `return 0` | `test_main_success_inserts_root_and_prints_summary` | KILLED, failures=1 |
| A08 / R12-08 | `run_full_suite.py:38` | `failed = len(result.failures)` to `failed = 0` | same | KILLED, failures=1 |
| A09 / R12-09 | `local_verification66.py:23` | `len(body) <= LIMIT` to `< LIMIT` | `test_script_entrypoint_writes_verification_report` | KILLED, failures=1 |
| A10 / R12-10 | `verification_demo20.py:25` | `reduction_percent` to `0` | `test_verification_demo20_entrypoint_redirects_report` | KILLED, failures=1 |
| A11 / R12-11 | `verification_demo20.py:25` | `total_unique_top_level_symbols` to `0` | same | KILLED, failures=1 |
| A12 / R12-12 | `speed_benchmark11.py:36` | `functions_per_file=80` to `1` | `test_benchmark_and_speed_storage_entrypoints` | KILLED, failures=1 |
| A13 / R12-13 | `refinement_benchmark.py:27` | `historical_checkpoint_count` to `0` | `test_refinement_benchmark_entrypoint` | KILLED, failures=1 |
| A14 / R12-14 | `topic_benchmark.py:19` | `references` formula to `len(rows)` | `test_topic_benchmark_entrypoint_uses_small_real_fixture` | KILLED, failures=1 |
| A15 / R12-15 | `candidate_demo25.py:36` | `throughput_change_percent` to `0` | `test_candidate_demo25_entrypoint_compares_old_and_new_memory` | KILLED, failures=1 |
| A16 / R12-16 | `self_evolve97.py:274` | Remove `d.make_clone(base,work)` | `test_candidates_external_model_branch_uses_fake_subprocess_worker` | KILLED, failures=1 |

The tests are in `test_backlog_round8.py`; R12-17 and R12-18 (transfer79) are not among the 16 independent survivors and were not needed for this check.

## 3. `transfer79.py:109` real warm test: PASS

`test_transfer79_selected_checkpoint_save_reload_with_tiny_warm_model` in `test_native_checkpoint_round9.py` was changed as follows:

- Loads real `seed/composition-latest.pt` and runs `transfer79.main()` with `--mode retain --steps 600` (step 500 and final step 600 are evaluated).
- Wraps `transfer79.rank` with `record_rank`, which calls the real `real_rank(result, base_result)` and records each real result.
- Asserts exactly 3 rank calls with hardcoded literal tuples: baseline `(True, True, 0, 0, 0, 0)`, step 500 `(True, True, 0, 2, 0, 0)`, and step 600 `(True, True, 0, 2, 0, 0)`. Step 500 is a real tuple improvement (fourth element `2 > 0`); step 600 is not an improvement.
- Computes `expected_selected` from those values, asserts `expected_selected == 500`, and asserts `report['selected_step'] == 500`.
- Loads `runs79/retain/candidate.pt`, asserts its step is `ck['step'] + 500`, checks warm hash, strategy, lineage against `seed/best.pt`, and asserts candidate parameters differ from the initial model.

- Focused test run at exact tip (disposable copy, coverage 7.18.0): `Ran 1 test in 176.760s`, `OK`, rc=0.
- Focused coverage of that single test for `transfer79.py`: **102/102 statements = 100.000%**, `missing_lines: []` — line 109 is covered by this test, not only by another suite path.
- This verifies a real rank improvement and selected/saved candidate, not just line execution: the literal rank tuple changes from `(True, True, 0, 0, 0, 0)` at baseline to `(True, True, 0, 2, 0, 0)` at step 500, selects step 500, saves a candidate whose step is `ck['step'] + 500`, and whose parameters differ from the initial model.

## 4. Round-13 mutation sample: PASS

A fair 16-mutant sample was rerun across all 8 modules. It includes **all 13 former survivors** that required the new literal assertions (`R13-E04`, `E05`, `F04`, `F06`, `F07`, `I01`, `I04`, `R02`, `R03`, `R04`, `T04`, `T05`, `T07`) plus one non-survivor mutant from each of the other modules (`C01`, `D01`, `P01`). All 16 were applied one at a time to `test_workflow_round11.py` with the module's focused real test; all returned **KILLED, rc=1, `FAILED (failures=1)`**.

| ID | Module | Killing test method | Failed assertion / evidence |
| --- | --- | --- | --- |
| R13-C01 | `cognition_proposals97.py` | `test_cognition_proposals_main_assess_and_invalid` | Assertion failure (`failures=1`) |
| R13-D01 | `self_develop96.py` | `test_cycle_success_timeout_empty_and_error` | Assertion failure (`failures=1`) |
| R13-E04 | `self_evolve97.py` | `test_cycle_verified_candidate_rejected_and_pending_error_paths` | `AssertionError: True is not False` (new `active` literal) |
| R13-E05 | `self_evolve97.py` | same | `AssertionError: True is not False` (new `production_activated` literal) |
| R13-F04 | `selfdev_full_regression97.py` | `test_full_regression_probe_script_profiles` | `AssertionError: False is not True` (failing-suite exit/passed check) |
| R13-F06 | `selfdev_full_regression97.py` | same | `AssertionError: False is not True` (failing-suite exit check) |
| R13-F07 | `selfdev_full_regression97.py` | same | `AssertionError: [] != [((1, 2), {})]` (new `dup2` call check) |
| R13-I01 | `selfdev_import97.py` | `test_import_integrate_recreates_branch_and_writes_receipt` | `AssertionError: 493 != 448` (`0o755` vs `0o700` literal) |
| R13-I04 | `selfdev_import97.py` | same | Git HEAD mismatch (`+` candidate tip shown; new evidence-clone HEAD assertion) |
| R13-P01 | `praxis_repair100.py` | `test_praxis_repair_main_and_invalid_candidate` | Assertion failure (`failures=1`) |
| R13-R02 | `selfdev_review97.py` | `test_build_reconstitutes_real_local_chain_and_skips_unrelated_folders` | `AssertionError: 493 != 448` (mode literal) |
| R13-R03 | `selfdev_review97.py` | same | Review branch diff (`+ review/evolution`; literal branch assertion) |
| R13-R04 | `selfdev_review97.py` | same | Eligibility diff (`+ review_only`; literal eligibility/rollback assertion) |
| R13-T04 | `selfdev_transfer97.py` | `test_transfer_replays_verified_chain_and_exports_fresh_files` | Old experiment diff (`+ bbb...`; literal `'b'*32` assertion) |
| R13-T05 | `selfdev_transfer97.py` | same | Base/commit diff (`+ <commit>`; `fresh_head`/new-commit length checks) |
| R13-T07 | `selfdev_transfer97.py` | same | `AssertionError: 493 != 448` (mode literal) |

**Why the new assertions are real, not tautologies or mirrors:**

- New checks in `test_workflow_round11.py` use fixed literals or known fixture inputs: observation fields `format='seth-development-observation-v2'`, `policy='selfdev-v2-review-only'`, `status='verified_candidate'`, `target='meminfo-unit-integrity'`, `backend='mutation'`, `active is False`, `production_activated is False`; review `integration_branch='review/evolution'`, `eligibility='review_only'`, rollback equals `source_head`; directory modes `0o700`; transfer `old_experiment == 'b'*32`, `base == fresh_head`, `commit != fresh_head` and length 40; import evidence clone HEAD equals fixture `tip`; failing regression fixture asserts `SystemExit.code is True` and `payload['passed'] is False`; `os.dup2` call list is hardcoded `[((1, 2), {})]`.
- Values are not read back from the function under test or computed from its output. The failing mutants above fail at these explicit checks.
- The 3 non-survivor sample rows (C01, D01, P01) also fail with `failures=1` under the same focused tests.

The full 55 round-13 mutants were not rerun; this is a 16/55 sample, with all 13 strengthened survivors included. The record's other 39 rows were checked by static audit (section 6).

## 5. Full suite and coverage: PASS

- Fresh full-suite command from the detached checkout:
  `cd .audit-0db74b8/naroth && GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='*' PYTHONPATH=/tmp/cov718 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 python3 -B -m coverage run --source=. --data-file=/tmp/cov-0db74b8.data run_full_suite.py` (coverage 7.18.0).
- Result: **`Ran 1458 tests in 2226.990s`, `OK`**, rc=0; summary **`total=1458 passed=1458 failed=0 errors=0 skipped=0 time=2227.89s`**. This matches the claimed 1458 passing and 0 skipped.
- Coverage command: `PYTHONPATH=/tmp/cov718 PYTHONDONTWRITEBYTECODE=1 python3 -B -m coverage report --data-file=/tmp/cov-0db74b8.data --omit='test_*.py' --ignore-errors --precision=3`. JSON totals: **`13446 covered / 13446 statements`**, **`100.0%`**, **`0` missing lines**; all 166 production files at 100%, including `transfer79.py` 102/102. This matches the claimed `13446/13446 = 100%`.
- The fresh run created only an untracked `naroth/__pycache__/` directory from child scripts; it was removed. Tracked files stayed clean and HEAD stayed `0db74b846255ebb3c01eaf8b87e3f8d4be000e43`.

## 6. Weak assertions, skipped tests, and mutation-record gaps: PASS (no new gaps found)

- **No skips or expected failures:** static search over all `*.py` files found no `skipTest`, `@unittest.skip`, `skipIf`, `skipUnless`, `expectedFailure`, `assertTrue(True)`, or `assertFalse(False)`. The fresh full suite reports `skipped=0` (section 5).
- **New assertions:** the round-13 additions are literal or fixture-anchored behavioral assertions as listed in section 4. No mirror-only check was found. Note: the existing `expected_rank` helper in the transfer79 test repeats the production rank formula, but that test also asserts hardcoded literal rank tuples, `expected_selected == 500`, selected step, candidate step, and changed parameters, so it is not tautological.
- **Round-13 record:** the final round-13 table has **55 rows, 55 unique IDs**, with per-module counts matching the header table (`self_develop96.py` 6, `self_evolve97.py` 6, `selfdev_review97.py` 6, `selfdev_transfer97.py` 7, `selfdev_import97.py` 7, `cognition_proposals97.py` 7, `praxis_repair100.py` 8, `selfdev_full_regression97.py` 8).
- For every one of the 55 rows, the exact `old` text (after converting record `\n` escapes to newlines) matches the stated module **exactly once**, at the stated line number; `old != new`; and replacing it once produces valid Python that compiles with no syntax error. All 55 rows are marked `KILLED`; 0 equivalent/0 timeout.
- The later "Initial survivors and strengthening" table contains 13 summary rows that repeat the same 13 mutant spans already in the 55-row final table; they are explanatory duplicates, not extra mutants. In the source, each old text still matches exactly once.
- `R13-F05` and `R13-F08` share the same source span with different replacement texts; each old text still matches source exactly once and each mutation applies unambiguously.

## 7. Summary of PASS/FAIL and unverified items

- Diff since `50fe200`: **PASS** (4 test/doc files, no production changes).
- 16 `5300a2e` survivors killed: **PASS** (16/16, rc=1, failures=1).
- `transfer79.py:109` covered and real-rank value checked: **PASS** (focused test 102/102, 100%, 0 missing; literal rank improvement at step 500 selected/saved).
- Round-13 sample of 55 mutants: **PASS** (16/16 sample killed across all 8 modules; all 13 strengthened survivors included).
- Full suite and coverage 13446/13446: **PASS** (1458 tests, 1458 passed, 0 failed, 0 errors, 0 skipped; coverage 13446/13446 = 100.0000%, 0 missing).
- Remaining weak assertions/skips/record gaps: **PASS** (none found; record exact-match audit 55/55).
- **Unverified:** the full 55 round-13 mutants were not all rerun (16-row sample only); R12-17/R12-18 were not rerun in this audit (outside the 16 prior survivors).
