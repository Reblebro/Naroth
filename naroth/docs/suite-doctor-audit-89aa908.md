# Suite Doctor weak-test fixes audit at `89aa908`

- Branch audited: `work/suite-doctor` (read-only detached checkout)
- Exact commit tested: `89aa908fc7028cda651684f52fef47a391ab3329`
- Remote tip confirmed by `cloud_git fetch` and GitHub `refs/heads/work/suite-doctor`: `89aa908fc7028cda651684f52fef47a391ab3329`
- New commits confirmed: `fdae497`, `ac352c0`, `89aa908`
- Diff from `3d462f5818e00c56c54d58591e4e2d8b8310b6f3` changed only three test files: `naroth/test_local_gaps_round4.py`, `naroth/test_local_scripts_round4.py`, and `naroth/test_reachable_blocks_round3.py`. No production source changed.

## Closure of the 9 defects from the `3d462f5` audit

All 9 defects are confirmed closed. Each strengthened test was run against a broken implementation of the behavior it covers; all 12 mutation probes failed the test as expected.

1. **Chat/code row skipping (`test_local_gaps_round4.py`)**: `test_chat_and_code_row_filtering_boundaries` now checks 1520 chat rows, 0 rows at context 4 and 16, 1005 at context 96, minimum-length boundaries, token boundaries, and decoded corpus rows. Code rows are checked in a temporary working directory with 2322 rows, 0 at context 4, 2322 at context 96, both corpus texts decoded once, 400 `def add` rows, and BOS/EOS/start offsets. Empty `chat_rows` and empty `code_rows` mutants both fail.
2. **Temperature branch (`test_local_gaps_round4.py`)**: `test_generate_temperature_branch` now checks 4 generated tokens, deterministic output with the same seed, difference from greedy `temp=0`, and empty output for `n=0`. Empty-output and temperature-ignoring mutants both fail.
3. **`complete` CLI (`test_local_gaps_round4.py`)**: `test_complete_remember_recall_cli` now computes expected model output, requires it to strip to `x + y`, and checks exact stdout. An empty-generate mutant fails.
4. **Resolve/suggest (`test_local_gaps_round4.py`)**: `test_cli_work_resolve_and_suggest_with_real_model` now requires `candidate_archived`, exact resolution completion/verdict/origin, suggested inference status and completion `a y`, and candidate verdict/origin. A `no_candidate` mutant fails.
5. **`resolve-topic` (`test_local_gaps_round4.py`)**: `test_main_resolve_commands` now requires `reference_adapted`, completion `x - y`, syntax and structural match, topic, reference text, and evidence reference. A broken-status mutant fails.
6. **Benchmark (`test_local_gaps_round4.py`)**: `test_main_benchmark_writes_output` now checks stored case prompt, expected, baseline/adaptive outputs, route, match flags, totals, baseline/adaptive scores, specialist routes, and printed summary. A fake `{'plain': {'total': 1}}` evaluate mutant fails.
7. **Latin-1 scan skip (`test_local_gaps_round4.py`)**: `test_latin1_cookie_file_skips_utf8_scan` uses the same unresolved-name source in latin-1 and UTF-8. Latin-1 is parsed with 1 function and no findings; UTF-8 reports `unresolved_name_hint` for `valus` with possible parameter `values`. A mutant that disables the scanner fails the positive control.
8. **Native-mode adapter (`test_reachable_blocks_round3.py`)**: `test_native_mode_calls_real_adapter` now asserts the direct adapter answer, calls the wrapped adapter once with `hi`, and checks status/method/model/verified flag/exact answer. Failure-result and adapter-bypass mutants both fail.
9. **Dossier script (`test_local_scripts_round4.py`)**: `test_dossier_demo18_runs_real_script_and_redirects_output` removes the dead outer module copy, asserts the repository output file is absent before and after the script, and checks real comment-only and added-function delta fields. A mutant returning a wrong delta fails.

## Signal tests

- No `threading.Timer` or fixed `0.5s` timer remains in either signal test.
- The wiki test waits for the real startup line in captured output, performs a real HTTP GET, checks status 200 and body content, then sends SIGINT. It asserts the request succeeded, SIGINT was sent, output contains the URL, and the helper thread is joined.
- The native test sends SIGINT from the output writer when a real `Step ` line is written. It asserts the step triggered, `Step 1:` output, the exact stop message, and a saved checkpoint at step 1 (< 10 steps).
- Repeated runs with `threading.Timer` blocked to raise an error all passed: wiki 6 runs (0.0265–0.0485s) and native 10 runs (0.0138–0.4937s; first run includes lazy Torch import). Prior SIGINT handlers (`default_int_handler`, `SIG_IGN`, and a custom function) were restored after every run, and no non-main threads remained alive.
- Independent native probe: triggered by real step output in 0.62s, stop message present, saved step 1 of 10, handler restored, no threads before or after. No hang observed.

## Focused tests

Run from the `naroth` directory with `PYTHONPATH=. python3 -B -m unittest <module> -q`:

- `test_local_helpers_round4`: 3 tests, OK, 0.016s
- `test_local_scripts_round4`: 5 tests, OK, 7.826s
- `test_self_feedback27`: 13 tests, OK, 0.414s
- `test_local_gaps_round4`: 33 tests, OK, 1.766s
- `test_reachable_blocks_round3`: 34 tests, OK, 3.246s

Total: 88 focused tests passed, 0 failures, 0 errors, 0 skipped.

## Full suite and coverage

- Full suite: `PYTHONPATH=. python3 -B run_full_suite.py` from `naroth` ran **1291 tests in 357.655s**, OK. Summary: `total=1291 passed=1291 failed=0 errors=0 skipped=0 time=358.05s`. The claimed 1291 tests is confirmed.
- Coverage was measured with a temporary `coverage 7.18.0` install outside the repository and a `/tmp` data file. `coverage run --source=. run_full_suite.py` passed 1291 tests in 573.32s. The unfiltered report was `TOTAL 24229 statements, 1112 missed, 95.410%`.
- Omitting test files with `coverage report --omit='test_*.py' --precision=3` produced `TOTAL 13461 statements, 1012 missed, 92.482%`, matching the claimed `92.482%` coverage figure. The claim is accurate for non-test source files; including test files gives 95.410%.

## Confirmed defects

No defect from the prior audit remains open, and no new defect was found at `89aa908fc7028cda651684f52fef47a391ab3329`. The `work/suite-doctor` branch was not modified.
