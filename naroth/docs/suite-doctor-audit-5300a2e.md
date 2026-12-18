# Suite Doctor audit at `5300a2e`

- Branch audited: `work/suite-doctor` (read-only detached checkout)
- Exact commit tested: `5300a2ed067e4dbd62fecc47c4e5cd5b241215a8`
- Parent: `a17b8de0e05dd746146ffae956514b7fe4940c85`
- Subject: `Kill round8 survivor mutants and record mutation evidence`
- The target branch was not edited. The detached checkout, mutation copies, scripts, coverage data, and logs were removed after the audit.

## 1. Hash and diff scope

- Exact commit hash matches `5300a2ed067e4dbd62fecc47c4e5cd5b241215a8`; parent matches `a17b8de0e05dd746146ffae956514b7fe4940c85`.
- Changed files: **2 files only**, no production files:
  - `naroth/docs/suite-doctor-mutation-record.md` — new, 134 lines.
  - `naroth/test_backlog_round8.py` — `+344/-82` lines (426 changed lines).
- Total diff: `+478/-82`. The test file has **59 test methods** (parent had 58; the new method is `test_candidates_external_model_branch_uses_fake_subprocess_worker`).

## 2. Full suite, skips, and coverage

- Full suite command from the detached checkout: `cd naroth && PYTHONPATH=<coverage 7.18.0> PYTHONDONTWRITEBYTECODE=1 python3 -B -m coverage run --source=. --data-file=<tmp> run_full_suite.py` with the detached-worktree Git ownership environment override (`GIT_CONFIG_COUNT=1`, `GIT_CONFIG_KEY_0=safe.directory`, `GIT_CONFIG_VALUE_0='*'`).
- Result: **`Ran 1450 tests in 1905.600s`, `OK`**; summary **`total=1450 passed=1450 failed=0 errors=0 skipped=0 time=1906.46s`**. Exit/result successful, 0 skipped.
- Coverage report (`coverage report --omit='test_*.py' --ignore-errors --precision=3`): **TOTAL 13446 statements, 297 missing, 97.791%**. JSON totals: **13149 covered / 13446 statements = 97.79116465863454%**, **297 missing**, 166 files. This matches the claim `13149/13446 = 97.7912%`, 297 missing.
- `ROOT/cases.json` was not created. Both scripts under test use per-test temp files: `test_backlog_round8.py:904` and `:947` write `folder / 'cases.json'` inside `tempfile.TemporaryDirectory()`. After the full run, `find` found no `cases.json` in the checkout, and tracked file status was clean (only an untracked `__pycache__` directory created by child scripts was present and was removed).
- No `SkipTest`/`skipTest`/`expectedFailure`/skip decorators exist in `test_backlog_round8.py`.

## 3. Worker claim checks

| Claim | Result | Evidence |
| --- | --- | --- |
| Killed all 31 prior survivors plus new candidates() mutation: 32/32 killed | **PASS** | The record has 33 rows (row 0 is the already-killed allowlist probe; rows 1–31 are the 31 prior survivors; row 32 is the new candidates mutation). I parsed every row's exact old/new strings, applied each to a disposable `naroth/` copy, restored after each run, and ran the named test with the correct module prefix. All **33/33 rows were killed** (`rc=1`, test executed; row 12's nested harness reports `Ran 2 tests` while the outer test method fails). The 32 claim rows (1–32) are therefore 32/32 killed. |
| Strengthened weak round-8 tests in `test_backlog_round8.py` (59 tests) | **PASS for count and reported-survivor kills; incomplete mutation strength** | File has 59 test methods, all run and pass in the full suite with 0 skips. All 31 named round-8 mutation tests now fail under their listed mutation. However, 15 independent mutants still survive in the strengthened tests (plus 1 in the new candidates test), listed below. |
| Removed `ROOT/cases.json` leak with per-test temp files | **PASS** | Both behavior/harness tests create `cases.json` and the script inside their own `TemporaryDirectory` (`test_backlog_round8.py:901-985`); no `cases.json` was created in the checkout during focused or full runs; tracked tree stayed clean. |
| Added real `candidates()` test with fake `subprocess.run` worker and real Git calls; covers `self_evolve97.py:273-281` (9 statements) | **PASS** | `test_candidates_external_model_branch_uses_fake_subprocess_worker` (`test_backlog_round8.py:712`) calls the real `self_evolve97.candidates()` for five cases (success, missing patch, nonzero return code, empty patch, OSError). A spy wrapper around `subprocess.run` during the test observed **38 real Git commands** (init/add/commit/rev-parse/status/clone/checkout/remote/status), including **5 real `git clone` calls**, with all non-worker commands delegated to the real `subprocess.run`; no worker command reached real `subprocess.run`. Coverage JSON does not list lines `273-281` of `self_evolve97.py` as missing; all nine statements are covered. The test fails under six independent candidates mutations (skip yield, ignore return code, yield empty patch, force mutation engine, raise on OSError, hardcode rounds). Caveat: skipping the `d.make_clone` call itself still lets the test pass (see survivor below). |
| Full suite 1450 pass, 0 skipped; coverage 13149/13446 = 97.7912%, 297 missing | **PASS** | Exact suite and coverage results above. |
| Remaining 297 split (self_evolve97 56, selfdev_review97 58, self_develop96 51, praxis_repair100 35, selfdev_transfer97 34, cognition_proposals97 28, selfdev_import97 21, selfdev_full_regression97 14); verified blocked list 0 | **PASS** | Coverage JSON has exactly 8 missing files with counts in that order: 56 + 58 + 51 + 35 + 34 + 28 + 21 + 14 = **297**. The missing line sets match the record's line ranges exactly. No line is listed as blocked. My source review found all 297 lines are ordinary orchestration, main/script, error-handling, or control paths reachable with local fixtures/stubs or the existing fake Docker/model-test style; none requires an installed real Docker/Ollama daemon, so **0 proven blocked** is consistent. I did not build new fixtures for all 297 lines; this is a source-reasoning classification, not 297 new executed tests. |
| Mutation record at `naroth/docs/suite-doctor-mutation-record.md` | **PASS** | New 134-line tracked document exists and includes the 33 round-8 rows plus round-7/9/10 records and missing-line classification; reproduced rows are accurate. Note the document itself has 33 round-8 rows (row 0 already-killed plus 32), while the claim says 32/32. |

### Remaining missing-line split from my coverage JSON

| File | Statements | Missing | Covered | Missing lines |
| --- | ---: | ---: | ---: | --- |
| `self_evolve97.py` | 358 | 56 | 302 | 303-305, 309-315, 317-320, 322-336, 339-352, 354-366 |
| `selfdev_review97.py` | 76 | 58 | 18 | 22-56, 59-68, 71-79, 85-88 |
| `self_develop96.py` | 273 | 51 | 222 | 200-202, 206-214, 218-228, 230-231, 233-237, 240-245, 246-254, 257-262 |
| `praxis_repair100.py` | 60 | 35 | 25 | 32-43, 45-65, 69-70 |
| `selfdev_transfer97.py` | 60 | 34 | 26 | 26-29, 31-57, 59-61 |
| `cognition_proposals97.py` | 67 | 28 | 39 | 50-61, 63-78 |
| `selfdev_import97.py` | 118 | 21 | 97 | 96-116 |
| `selfdev_full_regression97.py` | 14 | 14 | 0 | 1-5, 9-17 |

`self_evolve97.py:273-281` is absent from the missing list (covered by the new test). Real Docker/Podman/Ollama are not installed in this VM; no test was run against a real container daemon or real Ollama, but those Python paths are reachable with stubs/fakes and none is proven blocked.

## 4. Own independent mutation probes

I ran **23 independent mutations** on a disposable copy, one at a time, restoring each file after the run and running the single named test in `test_backlog_round8.py`. Result: **16 survivors, 7 killed**. These are separate from the 31 previously reported survivors and the new candidates mutation.

| # | File:line | Mutation | Test (line in `test_backlog_round8.py`) | Result / why |
| ---: | --- | --- | --- | --- |
| 1 | `first_session.py:89` | Remove ` and checks['repairs_passed']==checks['repairs_total']` from `ok` | `SessionEdgeTests.test_first_session_collect_captures_comprehension_error` (599) | **SURVIVED** — all fixtures have `repairs_passed=0, repairs_total=0` |
| 2 | `selfdev_behavior97.py:14` | String cap `len(value)<=128` -> `<=1` | `SelfdevScriptTests.test_behavior_worker_reports_valid_and_rejects_invalid_observation` (901) | **SURVIVED** — only valid string output is `'1'` (length 1); long invalid output still rejected |
| 3 | `selfdev_behavior97.py:14` | Dict cap `len(value)<=8` -> `<=1` | same (901) | **SURVIVED** — valid dict has one key |
| 4 | `selfdev_behavior97.py:14` | Remove allowance `value is None or` | same (901) | **SURVIVED** — no `None` observation fixture |
| 5 | `selfdev_harness97.py:22` | Remove `self.assertTrue(result.wasSuccessful())` in `Regression.run_group` | `SelfdevScriptTests.test_harness_runs_cases_and_prints_receipt` (944) | **SURVIVED** — regression fixture exercises only passing groups |
| 6 | `selfdev_harness97.py:25` | Remove exclusion `("test_snapshot_and_publish",)` from `test_build_report49` | same (944) | **SURVIVED** — test only checks `test_build` output presence; excluded test passes/does not affect assertion |
| 7 | `run_full_suite.py:46` | `return 0 if result.wasSuccessful() else 1` -> `return 0` | `SuiteRunnerTests.test_main_success_inserts_root_and_prints_summary` (400) | **SURVIVED** — test covers only success runner result (missing-packages path has a separate test) |
| 8 | `run_full_suite.py:38` | `failed = len(result.failures)` -> `failed = 0` | same (400) | **SURVIVED** — fixture has `failures=[]`; no failing/error result fixture |
| 9 | `local_verification66.py:23` | `len(body) <= LIMIT` -> `len(body) < LIMIT` | `LocalVerificationEntryTests.test_script_entrypoint_writes_verification_report` (794) | **SURVIVED** — fixtures use short body and `LIMIT+1`; no exact-`LIMIT` body |
| 10 | `verification_demo20.py:25` | `'reduction_percent':100*(1-focused/coarse)` -> `0` | `LocalScriptEdgeTests.test_verification_demo20_entrypoint_redirects_report` (1179) | **SURVIVED** — field not asserted |
| 11 | `verification_demo20.py:25` | `'total_unique_top_level_symbols':all_symbols` -> `0` | same (1179) | **SURVIVED** — field not asserted |
| 12 | `speed_benchmark11.py:36` | `functions_per_file=80` -> `1` | `LocalScriptEdgeTests.test_benchmark_and_speed_storage_entrypoints` (1133) | **SURVIVED** — field not asserted |
| 13 | `refinement_benchmark.py:27` | `'historical_checkpoint_count':len(...)` -> `0` | `LocalScriptEdgeTests.test_refinement_benchmark_entrypoint` (1217) | **SURVIVED** — field not asserted |
| 14 | `topic_benchmark.py:19` | `references=sum(r['status']=='experimental_suggestion' for r in rows)` -> `references=len(rows)` | `SelfdevScriptTests.test_topic_benchmark_entrypoint_uses_small_real_fixture` (1023) | **SURVIVED** — both fixture rows have status `experimental_suggestion`, so `len(rows)=2` equals expected `references=2` |
| 15 | `candidate_demo25.py:36` | `throughput_change_percent=100*(old_t/new_t-1)` -> `0` | `SelfdevScriptTests.test_candidate_demo25_entrypoint_compares_old_and_new_memory` (1003) | **SURVIVED** — field not asserted |
| 16 | `self_evolve97.py:274` | Remove `d.make_clone(base,work)` call (`work=Path(tmp)/"work";...` -> `work=Path(tmp)/"work"`) | `SessionEdgeTests.test_candidates_external_model_branch_uses_fake_subprocess_worker` (712) | **SURVIVED** — fake worker never inspects the cloned `work` directory; test still receives the fake patch. Real Git delegation is verified separately in the unmutated path (38 real Git commands, 5 clones). |

Killed independent probes: `first_session_status_always_pass`; `candidates_ignore_returncode`; `candidates_yield_empty_patch`; `candidates_skip_external_yield`; `candidates_force_mutation_engine`; `candidates_raise_on_oserror`; `candidates_hardcode_rounds`. The candidates tests therefore do fail if the worker result is skipped, ignored, or misread; the only candidates-test survivor is skipping the clone setup.

## 5. Unverified items and limits

- The full 297-line missing classification is based on source review and the existing repository fixture/stub style; I did not create and execute new fixtures for all 297 lines. No line was proven blocked; real Docker/Ollama endpoints were not exercised because neither daemon nor Ollama is installed in this VM.
- The full suite was run under coverage 7.18.0 in the detached checkout; timing may vary. All 1450 tests passed with 0 skipped.
- The 16 own survivors are targeted findings, not an exhaustive mutation analysis of every test. No target branch file or production file was changed.

## 6. Audit artifact changes

- Added this audit note. No repository test or production file was changed; temporary worktree, mutations copies, coverage packages/data, and logs were removed.
