# Suite Doctor round-8 and round-7 fix audit at `48e0a30` and `ae30605`

- Branch audited: `work/suite-doctor` (read-only detached checkouts).
- Exact commits audited:
  1. `48e0a3002a3ba92fbf301e62bb46a80d3f250de7`, parent `01a2bbfed7cd364564f7d203ad1f213dedefe2b4`. Diff adds only `naroth/test_backlog_round8.py` (996 lines, 58 tests). Test-only change; no production file changed.
  2. `ae30605a8e643587bb0f026fd6308f8aad4f0aaa`, parent `48e0a3002a3ba92fbf301e62bb46a80d3f250de7`. Diff modifies only `naroth/test_backlog_round7.py` (+47/-0 lines, adds 2 tests; module now has 12 tests). Test-only change; no production file changed.
- The two exact commits were confirmed as hashes and parent links before testing; both detached checkouts matched those hashes. During the audit the remote branch advanced to a new commit `0b5816a743e10bff9fd5696a2e821600d382604a` (parent `ae30605`, adds only `naroth/test_native_checkpoint_round9.py` by commit subject "Cover native checkpoint paths with tiny real training"). That later push is outside the requested two-commit audit and was not tested or reviewed here.

## Tests, skips, and coverage

- Focused `test_backlog_round8` at `48e0a30`: **Ran 58 tests in 72.423s**, `OK`.
- Focused `test_backlog_round7` at `ae30605`: **Ran 12 tests in 9.403s**, `OK`.
- Full suite at `48e0a30` (detached worktree, per-command `safe.directory='*'` environment override for the detached-worktree Git ownership issue; no code change), run under temporary `coverage 7.18.0`: **Ran 1426 tests in 1789.180s**, `OK`; summary `total=1426 passed=1426 failed=0 errors=0 skipped=0 time=1790.01s`. The 1426-passing, 0-skipped claim is accurate.
- Full suite at `ae30605` (same per-command `safe.directory='*'` override, without coverage): **Ran 1428 tests in 935.294s**, `OK`; summary `total=1428 passed=1428 failed=0 errors=0 skipped=0 time=935.90s`. The 1428-passing, 0-skipped claim is accurate.
- Skip/hollow checks: `test_backlog_round8.py` and `test_backlog_round7.py` contain no `skipTest`/`SkipTest`/skip decorators/`expectedFailure`; all 58 round8 `test_*` methods contain at least one direct `assert*`/`fail` call; full-suite summary reports `skipped=0`. No hollow test was found, but many round8 assertions are weak (below).
- Coverage report from the passing `48e0a30` full run (`coverage report --data-file=.cov48 --omit='test_*.py' --ignore-errors --precision=3`): **TOTAL 13446 statements, 367 missed, 13079 covered**, line coverage **13079/13446 = 97.2706%**. (`coverage report` prints 94.918% because that column includes branch coverage; the line-coverage arithmetic is 97.2706%.) All 166 reported source files are included; `selfdev_full_regression97.py` is reported at 0/14 covered, and there is no extra unmeasured-module adjustment this time. The Worker 6 numbers `1426`, `13079/13446`, and `97.2706%` are real.
- Coverage delta from the prior `01a2bbf` audit: covered rose from 12936 to 13079 (+143), missed fell from 510 to 367 (-143), denominator unchanged at 13446. Thus "143 reachable lines covered" is numerically consistent with the run.
- **Honesty of "367 blocked": FAIL.** `self_evolve97.py:273-281` (the non-mutation `candidates()` branch, 9 statements) is still missing. The prior `01a2bbf` audit explicitly identified it as reachable with a stub worker script/subprocess in the same test style, and the branch needs no real Docker or Ollama when `subprocess.run` is stubbed or the worker script is faked. Therefore at least 9 remaining missing lines are reachable, so the remaining 367 are not all blocked. I did not attempt to classify every one of the 367 remaining lines; most are model-checkpoint, error, script-main, or external-tool branches, but the blanket "367 blocked" claim is not honest as stated. Some previously listed reachable gaps are now covered, including `self_evolve97.py:253-255`, `selfdev_harness97.py:28-31`, and `run_full_suite.py:27-29`.

## Round-7 fixes at `ae30605`

All five exact mutations from the `01a2bbf` audit were re-run at `ae30605` in a temporary copy with exact source replacements and the named single test/group. All five are **KILLED**:

| Mutation at `ae30605` | Round-7 test | Result |
|---|---|---|
| `self_evolve97.py:51`: remove `type(v) is not type(row[-1]) or` (leave `if v!=row[-1]`) | `test_verify_observations_rejects_type_only_mismatch` (round7 line 567) | **KILLED** |
| `self_evolve97.py:51`: `index=i` -> `index=0` in failure rows | `test_evolve_run_probe_observe_and_all_results_with_docker_fixture` (round7 line 500; later-row check) | **KILLED** |
| `selfdev_import97.py:93`: `set(counts)==set(required)` -> `set(required)<=set(counts)` | `test_full_tests_rejects_extra_key_non_integer_and_development_shortfall` (round7 line 586) | **KILLED** |
| `selfdev_import97.py:93`: remove `type(counts[k]) is int and` | same test (round7 line 586; `development:30.0` fixture) | **KILLED** |
| `selfdev_import97.py:92`: `development=30` -> `development=29` | same test (round7 line 586; `development-shortfall` fixture with `brain=120`) | **KILLED** |

The two new round-7 tests call the real `self_evolve97.verify_observations` and `selfdev_import97.full_tests` functions, use the real fake-Docker fixture for `full_tests`, and assert statuses, counts, and exact failure records rather than mock-only outcomes. The `index=i` fix is verified by the added later-row (index 1) failure assertion. The CLI main checks in the same method remain argument-wiring-only as their comment says. PASS.

## Round-8 test soundness and mutation audit

The 58 round-8 tests do call real production functions or run real scripts, and all have direct assertions; none are hollow or skipped. However, their assertions are often too loose or exercise only the positive/one-row case. The exact 52 mutations behind Worker 6's "52/52 killed" claim are not recorded in the branch, commit messages, or docs, so **52/52 cannot be verified**. I ran 32 independent targeted mutation probes across 14 round-8 tests in temporary copies: **1 killed, 31 survived**.

The one killed probe was `selfdev_historical97.py:5` disabling the script-name allowlist, killed by `test_historical_wrapper_runs_allowed_script_only` (line 715). The other probes all invoke real round-8 tests and expose the following **confirmed surviving mutants**:

| Mutant file:line | Mutation | Round-8 test (file line) | Result |
|---|---|---|---|
| `selfdev_historical97.py:6` | remove `sys.path.insert(0,str(script.parent))` | `test_historical_wrapper_runs_allowed_script_only` (715) | SURVIVED |
| `selfdev_historical97.py:6` | remove `sys.path.insert(0,str(base))` | same (715) | SURVIVED |
| `selfdev_historical97.py:7` | `sys.argv[0]=str(script)` -> `pass` | same (715) | SURVIVED |
| `selfdev_behavior97.py:10` | disable `1<=len(rows)<=64` request-count guard | `test_behavior_worker_reports_valid_and_rejects_invalid_observation` (741) | SURVIVED |
| `selfdev_behavior97.py:14` | drop `len(value)<=128` string-length guard | same (741) | SURVIVED |
| `selfdev_behavior97.py:16` | receipt `tests=2` -> `tests=3` | same (741) | SURVIVED |
| `selfdev_behavior97.py:7` | remove `os.dup2(1,2)` | same (741) | SURVIVED |
| `selfdev_behavior97.py:8` | remove `sys.path.insert(0,"/work")` | same (741) | SURVIVED |
| `selfdev_harness97.py:31` | `raise SystemExit(not r.wasSuccessful())` -> `raise SystemExit(0)` | `test_harness_runs_cases_and_prints_receipt` (763) | SURVIVED |
| `selfdev_harness97.py:30` | `passed=r.wasSuccessful()` -> `passed=True` | same (763) | SURVIVED |
| `selfdev_harness97.py:28` | `cls=Regression if CONFIG["regression"] else Cases` -> `cls=Cases` | same (763) | SURVIVED |
| `selfdev_harness97.py:10` | swap `test_first`/`test_second` row slices | same (763) | SURVIVED |
| `selfdev_harness97.py:15` | remove `self.assertEqual(...expected)` in `Cases.check` | same (763) | SURVIVED |
| `first_session.py:102` | `return 0 if report['status']=='pass' else 1` -> `return 1` | `test_first_session_script_entrypoint_exits_with_report` (604) | SURVIVED |
| `first_session.py:89` | narrow `ok` to only `checks['comprehension_passed']` | same (604) | SURVIVED |
| `first_session.py:90` | `status='pass' if ok else 'needs_review'` -> always `'needs_review'` | same (604) and `test_first_session_collect_captures_comprehension_error` (596) | SURVIVED |
| `collaboration_dashboard.py:37` | changed-frame count -> `len(all frame_changes)` | `test_dashboard_renders_frame_changes_and_programming_facts` (119) | SURVIVED |
| `collaboration_dashboard.py:38` | changed-run count -> `0` | same (119) | SURVIVED |
| `run_full_suite.py:41` | `passed = total - failed - errors - skipped` -> drop `- skipped` | `test_main_success_inserts_root_and_prints_summary` (397) | SURVIVED |
| `run_full_suite.py:40` | `skipped = len(result.skipped)` -> `skipped = 0` | same (397) | SURVIVED |
| `local_verification66.py:23` | drop `marker in body` check | `test_script_entrypoint_writes_verification_report` (677) | SURVIVED |
| `local_verification66.py:23` | drop `response.status == 200` check | same (677) | SURVIVED |
| `flow_demo40.py:41` | `before_supported=sum(...)` -> `before_supported=0` | `test_flow_demo40_reports_unsupported_previous_analysis` (878) | SURVIVED |
| `verification_demo20.py:25` | `'modules':len(sd.MODULES)` -> `1` | `test_verification_demo20_entrypoint_redirects_report` (948) | SURVIVED |
| `verification_demo20.py:25` | `'file_review_case_opportunities':coarse` -> `1` | same (948) | SURVIVED |
| `verification_demo20.py:25` | `'integrity_ok':topics.verify(db)['ok']` -> `True` | same (948) | SURVIVED |
| `speed_benchmark11.py:36` | `integrity=topics.verify(db)` -> `{'ok':True}` | `test_benchmark_and_speed_storage_entrypoints` (905) | SURVIVED |
| `refinement_benchmark.py:27` | `'integrity':topics.verify(db)['ok']` -> `True` | `test_refinement_benchmark_entrypoint` (972) | SURVIVED |
| `runtime_profile.py:66` | `return {'topic':topic,'knowledge':kid,'checkpoint':cp}` -> `'checkpoint':0` | `test_runtime_profile_main_tunes_and_records_real_profile` (783) | SURVIVED |
| `topic_benchmark.py:19` | `correct=sum(r['match'] for r in rows)` -> `correct=len(rows)` | `test_topic_benchmark_entrypoint_uses_small_real_fixture` (809) | SURVIVED |
| `candidate_demo25.py:36` | `integrity=topics.verify(b)['ok']` -> `True` | `test_candidate_demo25_entrypoint_compares_old_and_new_memory` (800) | SURVIVED |

Additional weak assertions and test-quality notes:

- `test_first_session_script_entrypoint_exits_with_report` (line 604) asserts `exception.code == (0 if report['status'] == 'pass' else 1)`, which is a relation that always matches the report's own field. It never pins `status` to `'pass'` or `'needs_review'` and never tests the passing branch; this is why all three `first_session` mutants survive.
- `test_dashboard...` (line 119) checks headings and programming facts only; it never checks rendered frame/run-change counts.
- `test_main_success_inserts_root_and_prints_summary` (line 397) supplies `skipped=[]`; it cannot detect skipped tests being counted as passed or forced to zero.
- `test_script_entrypoint_writes_verification_report` (line 677) uses only a 200-with-marker success fixture; dropping either the status or marker guard survives.
- `test_behavior_worker...` (line 741) tests one valid request, one valid short string, and one `math.isqrt` invalid-observation case; it does not test request-count/length bounds, the `tests` field value, `dup2`, or `/work` path insertion. `test_harness_runs_cases_and_prints_receipt` (line 763) tests only a successful two-test `Cases` run with one row, so swapping slices, removing the assertion, forcing `passed=True`, forcing exit 0, or forcing `Cases` all survive; regression mode is not exercised.
- `test_verification_demo20...` (line 948) uses only `assertTrue(integrity_ok)` and `assertGreater(..., 0)` for the two counts; hardcoded `True`/`1` survive. `test_candidate_demo25...` (line 800) similarly only asserts truth of `integrity`; `test_refinement_benchmark...` (line 972) does not assert `integrity`; `test_benchmark_and_speed_storage...` (line 905) only asserts truth of `integrity['ok']`.
- `test_runtime_profile...` (line 783) checks only `isinstance(checkpoint, int)`, so `checkpoint=0` survives.
- `test_topic_benchmark...` (line 809) uses one positive row where `match=True`; `correct=1` equals both `sum(match)` and `len(rows)`, so replacing the sum with `len(rows)` survives.
- `test_flow_demo40...` (line 878) asserts only `before_supported < 120`, so forcing `before_supported=0` survives.
- `test_strength_and_refinement15_benchmark_entrypoints` (line 915) asserts only `timing.requests > 0`; a probe changing `requests=len(paired)` to `requests=1` was attempted but timed out under load and is **unverified**, not reported as a survivor. This assertion is weak on inspection.
- New test hygiene defect: `test_behavior_worker_reports_valid_and_rejects_invalid_observation` (lines 741-760) and `test_harness_runs_cases_and_prints_receipt` (lines 763-781) create `ROOT/cases.json` in the checked-out source tree, assert it does not already exist, and remove it in `finally`. A crash, interrupted run, or parallel test execution can leave or collide with that file. They also temporarily change global `sys.path`/`sys.argv`/cwd. This is a test-code defect; no production code changed.

No new production defect was found. The round-8 tests are real and non-hollow, but the weak assertions above and the 31 surviving mutants mean the tests do not meet the claimed mutation strength.

## PASS/FAIL summary

1. Exact hashes and test-only diffs for the two requested commits (`48e0a30` adds only `test_backlog_round8.py`; `ae30605` modifies only `test_backlog_round7.py`): **PASS**. Note: the branch later advanced to unaudited `0b5816a` (`test_native_checkpoint_round9.py`).
2. Full suite runs and passes with 0 skipped: **PASS** at `48e0a30` (1426/1426, 0 failed/errors/skipped) and `ae30605` (1428/1428, 0 failed/errors/skipped); focused round7 tests 12/12 and round8 tests 58/58 pass.
3. Coverage numbers are real: **PASS** — 13079/13446 = 97.2706%, 367 missed, +143 covered versus `01a2bbf`.
4. Reachable vs blocked split is honest: **FAIL** — `self_evolve97.py:273-281` remains reachable and untested, so at least 9 of the 367 missing lines are not blocked; a blanket "367 blocked" claim is unsupported.
5. The 5 round-7 fixes kill the 5 exact mutants: **PASS** — all 5 independently re-run and KILLED; new tests use real functions and real assertions.
6. Round-8 tests are sound and kill their targeted mutations (and "52/52 mutations killed"): **FAIL / unverified** — tests are real and have no skips/hollow methods, but 31 independent surviving mutants were confirmed across 14 test methods, and the exact 52-mutation list is not recorded so 52/52 cannot be checked. A new test-hygiene defect (`ROOT/cases.json` mutation) was also found.

## Suggested follow-up for Worker 6

1. Strengthen round-8 assertions: pin `first_session` pass/fail status and exit code with explicit fixtures; assert dashboard change counts; assert `run_full_suite` skipped behavior; add negative status/marker cases for `local_verification66`; assert exact values for `verification_demo20`, `speed_benchmark11`, `refinement_benchmark`, `runtime_profile`, `topic_benchmark`, `candidate_demo25`, and `flow_demo40`.
2. Expand `selfdev_behavior97` and `selfdev_harness97` tests to cover count/length guards, receipt `tests` value, failing cases, regression mode, and `dup2`/path behavior, and stop writing `ROOT/cases.json` in the source tree (use a temporary copy/working directory).
3. Cover the reachable external-model branch at `self_evolve97.py:273-281`, and reconcile the "52/52" mutation claim with a committed or documented mutation list.

## Audit artifact changes

- Added this audit note. No repository test or production file was changed. Disposable worktrees and temporary mutation/coverage files were removed after the audit.
