# Suite Doctor audit at `50fe200`

- Branch audited: `work/suite-doctor` (read-only detached checkout)
- Exact commit tested: `50fe20021551bdc22d05f2d70c52c7da7c3e04ad`
- Parent: `5300a2ed067e4dbd62fecc47c4e5cd5b241215a8`
- Subject: `Kill round9/10 survivors and cover all 297 missing workflow lines`
- The target branch was not edited. The detached checkout, mutation copies, scripts, coverage data, and logs were removed after the audit.

## 1. Hash and diff scope: PASS

- Exact commit hash matches `50fe20021551bdc22d05f2d70c52c7da7c3e04ad`; parent matches `5300a2ed067e4dbd62fecc47c4e5cd5b241215a8`; HEAD stayed exact.
- Diff since `5300a2e` changes **4 files only**, all tests or docs, with no production changes:
  - `naroth/docs/suite-doctor-mutation-record.md` — `+111/-0`.
  - `naroth/test_native_checkpoint_round9.py` — `+383/-65`; 13 test methods.
  - `naroth/test_residual_round10.py` — `+230/-32`; 8 test methods.
  - `naroth/test_workflow_round11.py` — new, `+594`; 8 test methods.
- Total diff: `+1318/-97`. No production `.py` file changed.

## 2. Full suite under coverage: PASS

- Fresh full-suite command from the detached checkout: `cd .audit-suite-50fe200/naroth && GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='*' PYTHONPATH=/tmp/cov718 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 python3 -B -m coverage run --source=. --data-file=/tmp/cov-50fe200.data run_full_suite.py` (coverage 7.18.0).
- Result: **`Ran 1458 tests in 2012.338s`, `OK`**, exit 0; summary **`total=1458 passed=1458 failed=0 errors=0 skipped=0 time=2013.32s`**. This matches the claimed counts exactly, including 0 skipped.
- Coverage report command: `PYTHONPATH=/tmp/cov718 PYTHONDONTWRITEBYTECODE=1 python3 -B -m coverage report --data-file=/tmp/cov-50fe200.data --omit='test_*.py' --ignore-errors --precision=3`. JSON totals: **`13445 covered / 13446 statements`**, raw percent **`99.99256284396847%`** (`99.9926%`; the 3-decimal report displays `99.993%`), **1 missing line**, **`transfer79.py:109`**. This matches the claim `13445/13446 = 99.9926%` and the single missing line.
- All 297 previously missing statements are covered: only `transfer79.py` has any missing line (`[109]`), and every other production file is at 100%.
- The fresh run created only an untracked `naroth/__pycache__/` directory from child scripts; it was removed. Tracked files stayed clean and HEAD stayed `50fe20021551bdc22d05f2d70c52c7da7c3e04ad`.

## 3. New `test_workflow_round11.py`: PASS

The new file contains 8 real test methods: `EvolutionCycleTests.test_cycle_verified_candidate_rejected_and_pending_error_paths`, `ReviewBuildTests.test_build_reconstitutes_real_local_chain_and_skips_unrelated_folders`, `DevelopCycleTests.test_cycle_success_timeout_empty_and_error`, `RepairAndProposalTests.test_praxis_repair_main_and_invalid_candidate`, `RepairAndProposalTests.test_cognition_proposals_main_assess_and_invalid`, `TransferAndImportTests.test_transfer_replays_verified_chain_and_exports_fresh_files`, `TransferAndImportTests.test_import_integrate_recreates_branch_and_writes_receipt`, and `TransferAndImportTests.test_full_regression_probe_script_profiles`.

- Focused run in the disposable copy: `PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest -v test_workflow_round11` -> `Ran 8 tests in 6.684s`, `OK`, exit 0.
- The tests have no skip decorators, no `SkipTest`, no `expectedFailure`, and no `assertTrue(True)` placeholders. They make 126 `self.assert*` calls (`assertEqual`, `assertTrue`, `assertIn`, `assertIs`, `assertRaises`, and others).
- They call the production functions directly: `self_evolve97.cycle` four times (verified, rejected, pending error path, failed apply), `selfdev_review97.build` (real local clone, patch, bundle, SQLite archive, review packet), `self_develop96.cycle` (success, timeout, empty patch, rejected patch, evaluation error), `praxis_repair100.main` and `assess`, `cognition_proposals97.main` and `assess`, `selfdev_transfer97.transfer`, `selfdev_import97.integrate` with a real local Git bundle, and the standalone `selfdev_full_regression97.py` script through `runpy`.
- `unittest.mock.patch` is used only at external boundaries: Docker/sandbox observation, model generation/loading, worker subprocess output, and the full-suite test loader. The tests use real local Git repositories, commits, clones, patches, bundles, and files on disk, and assert on returned reports, written receipts, hashes, and cleanup.
- Fresh full-suite coverage (section 2) confirms the 8 tests execute all 297 previously missing statements, leaving only `transfer79.py:109` missing.

## 4. Round-9/round-10 survivor strengthening: PASS for the claimed tests; no skips or fakes added

- The 23 audited round-9/round-10 survivor rows target 14 methods (11 in `test_native_checkpoint_round9.py`, 3 in `test_residual_round10.py`). Both files were changed with large fixture and assertion additions (`+383/-65` and `+230/-32`).
- Removed old weaker assertions were replaced with stronger exact checks. Examples: fixed list assertions changed from `len(...) == 2` to exact `[0, 1]`; packed calls from `[8]` to `[8] * 15`; forced selected-step cases changed to assert `selected_step == 0` and `selected is False`; new seeded checkpoint fixtures assert `selected_step == 100`, checkpoint steps, lineage hashes, candidate hashes, and real replay/rank behavior.
- No `skipTest`, `@unittest.skip`, `expectedFailure`, `assertTrue(True)`, or stub-only test bodies were added to the changed test files. The tests continue to train real tiny Torch checkpoints and run real local scripts, Git, and evaluation paths.
- All 13 + 8 + 8 = 29 test methods in the three changed/new test files run and pass in the full suite with 0 skips.

## 5. Mutation claims: sample PASS (12/12 claimed kills); 16 prior survivors still survive

### Claimed 45/45 kills: sample 12/12 killed

All mutations were applied one at a time to a disposable copy and restored afterward. The sample covers 6 of the 23 strengthened survivors and 6 of the 22 earlier probes, across both rounds:

| ID | Row | File:line mutation | Result |
| --- | --- | --- | --- |
| B01 | R9-S01 | `focus.py:47` resume compatibility guard disabled | KILLED, rc=1 |
| B02 | R9-S10 | `multiplicity_select99.py:49` incomplete-matrix gate removed | KILLED, rc=1 |
| B03 | R9-S12 | `multiplicity_worker99.py:54` eligibility check removed | KILLED, rc=1 |
| B04 | R9-S16 | `transfer79.py:108` `if k>best_key:` -> `if True:` | KILLED, rc=1 |
| B05 | R9-K04a | `dialogue85.py:177` replay mismatch guard disabled | KILLED, rc=1 |
| B06 | R9-K06 | `native_conversation68.py:156` non-finite loss guard disabled | KILLED, rc=1 (`errors=1`) |
| B07 | R9-K08 | `multiplicity_select99.py:40` missing-worker exception handler removed | KILLED, rc=1 (`errors=1`) |
| B08 | R10-S01 | `approve_language88.py:45` language gate disabled | KILLED, rc=1 |
| B09 | R10-S03 | `continue78.py:69` `if k>best_key:` -> `if True:` | KILLED, rc=1 |
| B10 | R10-K03 | `balanced.py:60` stop flag set to False | KILLED, rc=1 |
| B11 | R10-K05 | `activity_monitor.py:159` empty-history text changed | KILLED, rc=1 |
| B12 | R10-K07 | `develop.py:56` stop flag set to False | KILLED, rc=1 |

The 45/45 claim is consistent with this sample. The full 45 rows were not rerun; I sampled 12 across both survivor and earlier-probe groups.

### The 16 `5300a2e` audit survivors still survive at `50fe200`: FAIL / not fixed

All 16 previously reported survivors were re-applied at exact tip `50fe200` with the same focused tests in `test_backlog_round8.py`. **All 16 survived** (rc=0, focused test passed):

| # | File:line | Mutation | Focused test | Result |
| ---: | --- | --- | --- | --- |
| A01 | `first_session.py:89` | Remove `repairs_passed==repairs_total` from `ok` | `SessionEdgeTests.test_first_session_collect_captures_comprehension_error` | SURVIVED |
| A02 | `selfdev_behavior97.py:14` | String cap `<=128` -> `<=1` | `SelfdevScriptTests.test_behavior_worker_reports_valid_and_rejects_invalid_observation` | SURVIVED |
| A03 | `selfdev_behavior97.py:14` | Dict cap `<=8` -> `<=1` | same | SURVIVED |
| A04 | `selfdev_behavior97.py:14` | Remove `value is None or` | same | SURVIVED |
| A05 | `selfdev_harness97.py:22` | Remove `self.assertTrue(result.wasSuccessful())` | `SelfdevScriptTests.test_harness_runs_cases_and_prints_receipt` | SURVIVED |
| A06 | `selfdev_harness97.py:25` | Remove `("test_snapshot_and_publish",)` exclusion | same | SURVIVED |
| A07 | `run_full_suite.py:46` | `return 0 if ... else 1` -> `return 0` | `SuiteRunnerTests.test_main_success_inserts_root_and_prints_summary` | SURVIVED |
| A08 | `run_full_suite.py:38` | `failed = len(result.failures)` -> `failed = 0` | same | SURVIVED |
| A09 | `local_verification66.py:23` | `len(body) <= LIMIT` -> `< LIMIT` | `LocalVerificationEntryTests.test_script_entrypoint_writes_verification_report` | SURVIVED |
| A10 | `verification_demo20.py:25` | `'reduction_percent'` -> `0` | `LocalScriptEdgeTests.test_verification_demo20_entrypoint_redirects_report` | SURVIVED |
| A11 | `verification_demo20.py:25` | `'total_unique_top_level_symbols'` -> `0` | same | SURVIVED |
| A12 | `speed_benchmark11.py:36` | `functions_per_file=80` -> `1` | `LocalScriptEdgeTests.test_benchmark_and_speed_storage_entrypoints` | SURVIVED |
| A13 | `refinement_benchmark.py:27` | `'historical_checkpoint_count'` -> `0` | `LocalScriptEdgeTests.test_refinement_benchmark_entrypoint` | SURVIVED |
| A14 | `topic_benchmark.py:19` | `references=sum(...experimental_suggestion...)` -> `len(rows)` | `SelfdevScriptTests.test_topic_benchmark_entrypoint_uses_small_real_fixture` | SURVIVED |
| A15 | `candidate_demo25.py:36` | `throughput_change_percent` -> `0` | `SelfdevScriptTests.test_candidate_demo25_entrypoint_compares_old_and_new_memory` | SURVIVED |
| A16 | `self_evolve97.py:274` | Remove `d.make_clone(base,work)` call | `SessionEdgeTests.test_candidates_external_model_branch_uses_fake_subprocess_worker` | SURVIVED |

Cause: the commit changes only the round-9/round-10 test files and adds `test_workflow_round11.py`. It does not touch `test_backlog_round8.py`, and production files are unchanged since `5300a2e`. The 16 round-8 survivors from the `5300a2e` audit remain open at this tip.

## 6. `transfer79.py:109` reachability: reachable, missing because the test never improves rank

`transfer79.py:108-109` is inside the training loop evaluation (every 500 steps or at the final step):

```python
obs=report(m,od,nd,DEV);k=rank(obs,base_dev)
if k>best_key:
    best_key=k;selected=step;best={k:v.detach().clone() for k,v in m.state_dict().items()};save()
```

- **Reachable:** a reachability probe using the existing tiny-warm setup and a rank wrapper that returns a higher rank at step 100 produced `rank_calls 2`, `selected_step 100`, and `candidate_step 101` from `warm_step 1`. This executed line 109, set `selected=100`, and saved the selected candidate. The guard is ordinary live code, not dead or blocked code.
- **Why it is still missing:** `test_transfer79_selected_checkpoint_save_reload_with_tiny_warm_model` runs only `--steps 100` with a tiny one-step warm model. At the single step-100 evaluation the real rank does not exceed the baseline rank; the test computes `expected_selected=0` and passes without entering `if k>best_key`. The mutation `if k>best_key:` -> `if True:` is killed by that test because the forced save would set `selected_step=100` against expected `0`, so the test guards against always saving but never exercises a real improving checkpoint. `continue78` and `context80` cover their analogous save branches with seeded checkpoint fixtures; transfer79 has no equivalent seeded-improvement fixture yet.

## 7. Summary of PASS/FAIL claims and holes

- Diff since `5300a2e` is only test/docs files, no production changes: **PASS**.
- Full suite under coverage and exact coverage numbers: **PASS** — `1458/1458` passed, 0 failed, 0 errors, 0 skipped; coverage `13445/13446 = 99.9926%`; only missing line `transfer79.py:109`.
- New `test_workflow_round11.py` 8 tests are real tests with real assertions and all 297 previously missing workflow lines covered: **PASS** (fresh coverage confirms all 297 lines are covered).
- 23 round-9/round-10 survivor tests strengthened; no skips or fakes added: **PASS** for the reported mutations and changed tests.
- Mutation claims 45/45 killed: **PASS for the 12-row sample** (12/12 killed); full 45 not rerun.
- 16 independent survivors from the `5300a2e` audit: **FAIL — all 16 still survive** at `50fe200` in their unchanged `test_backlog_round8.py` tests.
- `transfer79.py:109` real reachability: **reachable**; missing because the tiny test never produces a rank improvement, not because the line is blocked.

## 8. Audit artifact changes

- Added this audit note. No repository test or production file was changed.
