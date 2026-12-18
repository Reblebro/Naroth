# Suite Doctor round-7 test audit at `01a2bbf`

- Branch audited: `work/suite-doctor` (read-only detached checkout)
- Exact commit tested: `01a2bbfed7cd364564f7d203ad1f213dedefe2b4`
- Remote tip confirmed by `cloud_git fetch branch work/suite-doctor` before and after testing: `FETCH_HEAD` was `01a2bbfed7cd364564f7d203ad1f213dedefe2b4` both times. The detached checkout matched that hash.
- Diff audited: `fdaead48d57bd07c2644fd589b512452d77f3388..01a2bbfed7cd364564f7d203ad1f213dedefe2b4` (`01a2bbf` parent is `fdaead48`). Total diff: 1 file, `naroth/test_backlog_round7.py`, +25/-0. No production file changed.
  - Lines 540-550: failed-observation case for `self_evolve97.run_probe()` with a wrong expected value (also checks `status='failed'`, `checked_cases`, `failed_cases=1`, and the failure record).
  - Line 557: docstring says the test covers `full_tests` guards, CLI argument wiring, and supervisor completion.
  - Lines 565-575: failed-regression case for `selfdev_import97.full_tests()` (`FAKE_DOCKER_RUN_EXIT='1'`) and two incomplete-count fixtures (`missing`, `low`).
  - Line 583: comment says the three patched CLI main checks cover argument wiring only.
- Baseline note: `fdaead48` itself is one commit after `bab818f`. The `bab818f..fdaead48` diff changed `naroth/native_growth73.py` (-6 lines, -5 statements) and `naroth/test_local_gaps_round6.py` (+30/-12 lines). The statement removal explains why the non-test denominator moved from 13451 at `bab818f` to 13446 here. The `test_local_gaps_round6.py` changes close the four weak tests listed in the `bab818f` audit (verified below). No other production file changed in this range.

## Test, skip, and coverage results

- Focused new/changed test module (`PYTHONPATH=. python3 -B -m unittest test_backlog_round7 -q`): **Ran 10 tests in 9.976s**, `OK`.
- Full suite from `naroth` (`PYTHONPATH=. python3 -B run_full_suite.py`), first run: **Ran 1368 tests**, `FAILED (errors=1)`, summary `total=1368 passed=1367 failed=0 errors=1 skipped=0`. The single error was environment-only: `test_boundary72.BoundaryTests.test_cli_writes_frontier_report` ran `git show 7325d61f...:code_gate69.py` from the detached worktree and Git refused it as `dubious ownership` (exit 128), because the shared worktree gitdir is owned by `root` and the audit path is not in the shared safe-directory list.
- Full suite rerun with a per-command environment override (`GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='*'`), under coverage: **Ran 1368 tests in 1340.028s**, `OK`. Summary: `total=1368 passed=1368 failed=0 errors=0 skipped=0`. The 1368-passing, 0-failed/errors/skipped claim is accurate.
- Coverage used temporary `coverage 7.18.0` installed outside the repository (`/tmp/cov718`), run from the passing full-suite invocation:
  - Report of imported non-test files (`--omit='test_*.py' --ignore-errors --precision=3`): `TOTAL 13409 statements, 473 missed, 96.473%`.
  - Four non-test source modules are never imported by the suite and therefore have no data rows: `naroth_reserve98.py` (4 statements), `selfdev_behavior97.py` (12), `selfdev_full_regression97.py` (14), `selfdev_historical97.py` (7) = **37 statements, all missed**. Adding them gives **13446 statements, 510 missed, 12936 covered = 96.2071%**. The Worker 6 claim `12936/13446 = 96.2071% (510 missing)` is accurate under that full non-test source accounting (the same accounting used in the prior `bab818f` audit).
  - Unfiltered including test files: `TOTAL 25723 statements, 579 missed, 97.749%`; with the same four unimported modules: `25760 statements, 616 missed, 97.608%`.
- Skip/hollow checks: `SkipTest` tokens in test files = 0; skip decorators/marks (`skip`, `skipIf`, `skipUnless`, `expectedFailure`) = 0; skip calls = 0; full-suite result `skipped=0`. The word `skip` appears only in test names/status fields, not as a unittest skip. AST scan of 151 test files found 1206 `test_*` methods and **9 methods without a direct `assert*`/`fail` call**; all 9 are non-hollow: four run a child `python -c` with `assert` and `check=True` (`test_atlas.py:75`, `test_behavior.py:55`, `test_repair21.py:36`, `test_synthesis16.py:47`), four use `self.reject()`/`self.value()` helpers that call `assertRaises`/`assertEqual` (`test_calculation_loops32.py:33,36,39,47`), and `test_selfdev_harness97.py:30` runs `Cases.check`/`Regression.run_group`, which call `assertEqual`/`assertGreater`/`assertTrue`. No hollow test found.

## Mutation results

The three required mutations were run from a full temporary copy of `naroth` (loaded before the checkout, to preserve module-relative resources), single test method, `python3 -B -m unittest <test> -q`.

| Required mutation | Test | Result |
|---|---|---|
| `self_evolve97.py:52`: `r.update(status="failed" if failures else "passed",checked_cases=len(rows),failed_cases=len(failures),` -> `r.update(status="passed",checked_cases=len(rows),failed_cases=0,` | `test_evolve_run_probe_observe_and_all_results_with_docker_fixture` | **KILLED** (`FAILED (failures=1)`, 7.952s) |
| `selfdev_import97.py:89`: `REQ(result["status"]=="passed",...)` -> `pass` | `test_import_full_tests_cli_mains_and_supervisor_run` | **KILLED** (`FAILED (failures=1)`, 0.992s) |
| `selfdev_import97.py:93`: `REQ(set(counts)==set(required) and all(type(counts[k]) is int and counts[k]>=n for k,n in required.items()),"incomplete tests")` -> `pass` | `test_import_full_tests_cli_mains_and_supervisor_run` | **KILLED** (`FAILED (failures=2)`, 2.869s) |

All three prior surviving mutations are now killed. The new tests call real production functions (`self_evolve97.run_probe` -> real `verify_observations`, and `selfdev_import97.full_tests` -> real `d.sandbox` with the executable fake Docker script). They assert real statuses, counts, output records, and `ValueError` text; they are not mock-only or hollow checks of the functions under test.

The four weak tests from the `cbcf387` audit are also killed at this commit by the `fdaead48` test changes:

- `fast_decode.py:44` `return decode(new)` -> `return ''`: **KILLED** (`test_fast_decode_sampled_generation`).
- `release_updater.py:57` digest guard -> `if False:`: **KILLED** (`test_channel_and_asset_schema_guards`).
- `composition63.py:22` `len(prompt) > 1024` -> `False`: **KILLED** (`test_composition_guards`).
- `release_updater.py:180` envelope guard -> `if False:`: **KILLED** (`test_poll_announcement_archive_and_error_branches`).

## New weak assertions / surviving mutations in touched logic

The new tests are real, but five additional mutations in the newly covered guards survive the new test methods:

1. **`naroth/test_backlog_round7.py:540-550` does not isolate strict type comparison.** Mutation `self_evolve97.py:51` `if type(v) is not type(row[-1]) or v!=row[-1]` -> `if v!=row[-1]` **SURVIVES** (`Ran 1 test`, `OK`). The fixture changes `None` to `'wrong'`, so ordinary equality already detects it; no type-only mismatch (for example expected `1` vs actual `True`, or `0` vs `False`) is tested.
2. **`naroth/test_backlog_round7.py:549-550` only checks failure index 0.** Mutation `self_evolve97.py:51` `failures=[dict(index=i,...` -> `failures=[dict(index=0,...` **SURVIVES** (`OK`). Only row 0 is made wrong, so the reported index for a later failing row is unverified.
3. **`naroth/test_backlog_round7.py:569-575` does not test extra count keys.** Mutation `selfdev_import97.py:93` `set(counts)==set(required)` -> `set(required)<=set(counts)` **SURVIVES** (`OK`). Neither fixture has all required keys plus an extra key.
4. **`naroth/test_backlog_round7.py:569-575` does not test non-integer counts.** Mutation `selfdev_import97.py:93` removing `type(counts[k]) is int and` **SURVIVES** (`OK`). All fixture values are integers; a float such as `120.0` would be accepted by the mutant.
5. **`naroth/test_backlog_round7.py:569-575` combines two low fields in `low`.** Mutation `selfdev_import97.py:92` `required.update(development=30,operations=11)` -> `required.update(development=29,operations=11)` **SURVIVES** (`OK`). `low` has both `brain=119` and `development=29`, so it still fails because `brain` is low; relaxing the `development` threshold alone is not detected.

`self_evolve97.py:52` `failed_cases=len(failures),` -> `failed_cases=1,` was also tried and **KILLED** by the existing positive-path `failed_cases == 0` assertion.

The three CLI main checks at `test_backlog_round7.py:583-608` still patch `integrate`, `build`, and `transfer`; they verify argument wiring only, not those functions' bodies. The new docstring (line 557) and comment (line 583) now state this honestly. This is not a new defect, but those bodies remain untested.

## Missing coverage lines that are reachable

- The two functions targeted by this diff now have **zero missing lines** in the full run: `self_evolve97.verify_observations` (`self_evolve97.py:33-54`, including the failure path at 51-53) and `selfdev_import97.full_tests` (`selfdev_import97.py:75-94`) are fully covered.
- The 510 missing non-test lines include reachable branches, not only blocked infrastructure:
  - `self_evolve97.py:253-255` — `ScopedAgent.dispatch` `t=="test"` path. Reachable with a fake model returning `tool='test'` and the existing fake Docker fixture.
  - `self_evolve97.py:273-281` — external-model candidate branch in `candidates()`. Reachable with a stub worker script/subprocess in the same test style.
  - `self_evolve97.py:423-437` — `main()` cycle/summary path. Reachable with a temporary repo/state and patched fake Docker/Ollama.
  - `selfdev_harness97.py:28-31` — script entry block. Reachable by running the harness as a script with a temporary `cases.json`/workspace.
  - `run_full_suite.py:27-29` — missing-package error message. Reachable with a patched `missing_packages()`.
- The previously listed 9 zero-line public functions remain blocked by real Docker/native checkpoint requirements: `cognition_proposals97.assess/main`, `praxis_repair100.assess/main`, `self_develop96.cycle`, `self_evolve97.cycle`, `selfdev_import97.integrate`, `selfdev_review97.build`, `selfdev_transfer97.transfer`. No report file claims these are verified.

## PASS/FAIL summary

1. Exact tip hash matches `01a2bbfed7cd364564f7d203ad1f213dedefe2b4` and was re-confirmed after testing: **PASS**.
2. Tests actually run and pass: **PASS** — focused 10/10; full suite 1368/1368 passed, 0 failed/errors/skipped. The only baseline failure was the detached-worktree Git ownership environment error, cleared with a per-command `safe.directory` override; no code change was needed.
3. Coverage is real and matches the reported numbers under full non-test source accounting: **PASS** — 13446 statements, 510 missed, 12936 covered = 96.2071% (imported-only report: 13409/473 = 96.473%; the 37-statement difference is the four unimported source modules listed above).
4. Three required mutations: **PASS** — all 3 killed; the new tests exercise real functions with real assertions.
5. Weak/hollow tests and reachable missing lines: **PASS on factual claims, FAIL on test strength** — no hollow or skipped tests found; the new assertions leave 5 surviving mutants listed above and some reachable missing lines remain. No new production defect group was introduced.

## Next job for Worker 6

1. Strengthen the failed-observation case: add a type-only mismatch fixture (for example expected `1` with observed `True`), and put the wrong value on a row after index 0 so `index` and failing-row selection are observed.
2. Strengthen the incomplete-count cases: add fixtures for an extra key, a non-integer count, and one fixture per required key with only that key below its threshold (especially `development=29` with `brain=120`, and `brain=119` with `development=30`).
3. Optional coverage work: cover the reachable missing lines in `self_evolve97.py:253-255`, `:273-281`, `:423-437`, `selfdev_harness97.py:28-31`, and `run_full_suite.py:27-29`.

## Audit artifact changes

- Added this audit note. No repository test or production file was changed. The disposable checkout and temporary mutation/coverage files were removed after the audit.
