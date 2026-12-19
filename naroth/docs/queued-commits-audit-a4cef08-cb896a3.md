# Queued commit audit — CLI batch 15 and Worker 6 round 21

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. No target branch was edited, merged, or pushed. Each audited commit was checked out in its own detached worktree or disposable copy at the exact commit.

## Verdict

| Branch | Exact commit | Parent | Diff scope | Verdict |
| --- | --- | --- | --- | --- |
| `work/laptop-coding-cli` | `a4cef08862432cb4db12e860e203c7509903fa31` | `78a7c6ab7b09b2cb36f744d2f082ba766579eb04` | 5 files, +424/-3 | PASS |
| `work/suite-doctor` | `cb896a363ed9ffb149fe9ffcc83596aa7df70e9c` | `b536822741382dd72a7be23c69a0695963f64705` | 2 files, +151/-4 | PASS |
| `work/selfdev-champ` | No new commit | — | Tip remained `67d27f69f25320c0ceb0d8d09e34d957594960fa` | No new commit to audit |

## CLI — `work/laptop-coding-cli` — `a4cef08862432cb4db12e860e203c7509903fa31`

Branch tip at fetch and final recheck: `a4cef08…`; no newer commit was pushed. Changed files: `collaboration/laptop-coding-cli-real-function-families.md`, `naroth-cli/regression_gate.py`, `naroth/code_gate69.py`, `naroth/naroth_cli/native_planner.py`, `naroth/tests/test_naroth_cli.py`.

### Claimed six fixed real functions and diff checks

All six targets are real, unmodified functions in their target files. The probe patches the exact defect into a disposable copy, writes its test file, runs the real CLI, and requires `changed_files == [target]`, baseline failed, after passed, exact `expected_edit`, and no `forbidden_edit`.

| ID | Family | Real target | Defect / expected edit |
| --- | --- | --- | --- |
| R01 | `rename-function` | `naroth/project_structure.py:spelling` | Rename `legacy_spelling` back to `spelling`; expected `+def spelling(expr):` |
| M01 | `missing-import` | `naroth/project_patch71.py:sha` | Add missing `hashlib`; expected `+import hashlib` |
| E01 | `exception-type` | `ios-companion/updater.py:private_directory` | Change `RuntimeError` to `ValueError`; expected `+        raise ValueError('updater directory must be mode 0700 and not symlinked')` |
| D01 | `default-value` | `ios-companion/monitor.py:public_summary` | Change `now=0` to `now=None`; expected `+def public_summary(data, now=None):` |
| H01 | `helper` | `naroth/loop_review32.py:src` | Extract two-parameter helper `render_source(source_text, parameter_names)`; expected `+    return render_source(body, params)` |
| A01 | `argument-order` | `naroth/calculation_demo28.py:source` | Swap `body` and `arity` back; expected `'def f(' + ','.join('abc'[:arity]) + '):...body.splitlines()...` |

Production diff review:

- `code_gate69.py` adds bounded `str.splitlines()` (no arguments) and `str.join(parts)` for string, list, or tuple inputs. `splitlines` checks `MAX_SEQ`; `join` checks `MAX_SEQ`, all-string members, and runs through `bounded()` (`MAX_TEXT`). Extra arguments, wrong arity, non-string members, and oversized inputs are refused by evaluation or validation.
- `native_planner.py` extends helper extraction from one parameter to a helper whose parameters map one-to-one to distinct target call arguments. The reverse mapping, bounded expression validation, exact AST round trip, helper example verification, helper-environment mapping, and one-parameter path remain intact.
- New focused tests and the compressed probe manifest test assert exact edits, forbidden neighbours, `splitlines` empty-line preservation, string/list `join`, refusal of `splitlines(1)` and `join()`, refusal of non-string join members, and the `MAX_SEQ` join bound.

### Checks run in the exact-commit worktree

- Focused tests: the three new Batch 15 tests (`test_native_planner_batch15_join_splitlines_argument_order_and_bounds`, `test_native_planner_batch15_multiparameter_helper_and_bounds`, `test_real_function_families_batch15_probe_manifest`) passed 3/3 in 1.186 s.
- Full gate from `naroth-cli/`: `PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py` exited 0.
  - `commit: a4cef08862432cb4db12e860e203c7509903fa31`
  - `PASS full-cli-tests: 221 tests`
  - `PASS self-test: NAROTH SELF-TEST PASSED`
  - `PASS audit-55: pass=0 fixed=55 error=0`
  - `PASS real-probe-36: fixed=36 abstain=0 fail=0`
  - `PASS generalization-probe-30: fixed=13 abstain=17 fail=0`
  - `PASS body-grammar-probe-3: fixed=3 abstain=0 fail=0`
  - `PASS conditional-body-probe-3: fixed=3 abstain=0 fail=0`
  - `PASS elif-chain-probe-3: fixed=3 abstain=0 fail=0`
  - `PASS condition-boundary-probe-6: fixed=3 abstain=3 fail=0`
  - `PASS for-loop-probe-4: fixed=3 abstain=1 fail=0`
  - `PASS single-if-guard-probe-4: fixed=3 abstain=1 fail=0`
  - `PASS while-loop-probe-4: fixed=3 abstain=1 fail=0`
  - `PASS equality-neighbor-probe-5: fixed=5 abstain=0 fail=0`
  - `PASS real-function-probe-4: fixed=4 abstain=0 fail=0`
  - `PASS real-function-families-probe-11: fixed=7 abstain=4 fail=0`
  - `PASS real-function-families-batch12-probe-8: fixed=8 abstain=0 fail=0`
  - `PASS real-function-families-batch13-probe-6: fixed=1 abstain=5 fail=0`
  - `PASS real-function-families-batch14-probe-5: fixed=5 abstain=0 fail=0`
  - `PASS real-function-families-batch15-probe-6: fixed=6 abstain=0 fail=0`
  - `PASS plain-ansi: plain_rc=0 plain_clean=True color_rc=0 color_ansi=True help_clean=True chat_clean=True`
  - `PASS real-repo-unchanged: HEAD a4cef08862432cb4db12e860e203c7509903fa31, status and diff unchanged`
  - `OVERALL: PASS`, exit code 0.
- Focused mutants on a disposable copy of the exact commit: 13/13 killed with `rc=1` (probe loader `{}`, dropped last case, removed `expected_edit`; `splitlines` using `split()`; `join` rejecting strings, accepting non-strings, dropping `MAX_SEQ`, validator requiring two args; `splitlines` validator requiring an argument; helper limited to one parameter, reverse mapping keeping target names, helper environment using the first parameter for all, helper call arguments reversed). Restored file hashes matched before/after each run.
- Three probe mutants on disposable copies matched the recorded results exactly:
  - Helper limited to one parameter: `fixed=5 abstain=1 fail=0`, `H01=abstain`.
  - `join` rejects string iterable: `fixed=5 abstain=1 fail=0`, `A01=abstain`.
  - `splitlines` calls `split()`: `fixed=4 abstain=2 fail=0`, `H01=abstain; A01=abstain`.
- Worktree `git status --short` was empty before and after; the gate's `real-repo-unchanged` check passed.

PASS.

## Worker 6 — `work/suite-doctor` — `cb896a363ed9ffb149fe9ffcc83596aa7df70e9c`

This round-21 commit was pushed after the start of this audit; fetched tip and final recheck: `cb896a3…`. Changed files only: `naroth/docs/suite-doctor-mutation-record.md` and `naroth/test_language89.py` (+151/-4). No production code changed. The test diff adds exactly the two literal assertions recorded for strengthening `Language89Tests.test_coverage_selection`: `selection(b)[0][0] == 1` and `selection(a)[0][0] == 0`.

### Record checks

- Round 21 has exactly 56 final `KILLED` rows with 56 unique IDs; 8 modules × 7 rows: `ios-companion/updater.py`, `ios-companion/app.js`, `ios-companion/sw.js`, `naroth/context86.py`, `naroth/language89.py`, `naroth/native_repair93.py`, `naroth/native_chat_adapter.py`, `naroth/topics.py`. All referenced test files exist.
- All 56 recorded old spans match the exact committed source uniquely at the stated line; old differs from new; Python mutants compile; JavaScript mutants pass `node --check`; every row is marked `KILLED`.
- Running list for rounds 12–21 has 83 distinct modules and sums to 525 mutants, including exactly the 8 round-21 modules (7 each).
- Recorded survivors/strengthening rows `R21-L89-04` and `R21-L89-06` correspond to the committed literal assertions; no equivalent-code exclusions were claimed.

### Tests run in the exact-commit worktree

- Focused `ios-companion` updater baseline: 9 tests OK (`tests/test_deployment.py`, `tests.test_updater.UpdaterTests`).
- Focused frontend contract/offline shell baseline: 9 tests OK.
- Focused `sw.js` Python test: 1 test OK; `node tests/smoke_sw.js` exited 0 (`Service-worker checks: verified, cached, repaired, corrupt rejected, offline rejected, APIs ignored.`).
- Focused Naroth tests for the 5 modules: 34 tests OK (25.433 s).
- Separate full discovery checks matched the record: `ios-companion` 92 tests OK (`skipped=4`, the recorded pre-existing conditional skips); `mobile_acceptance` 8 tests OK.

### Mutant runs

All 56 recorded mutants were applied one at a time to disposable copies of the exact commit, using the recorded focused real tests/commands and exact old/new spans. For `updater.py` mutations, the copy's `update-manifest.json` digest was updated as described in the record. Each mutated file and manifest was restored and checked afterward.

- Result: 56/56 killed with `rc=1`.
- The three JavaScript modules: app.js mutations were killed by the focused Python contract/offline-shell tests; sw.js mutations were killed by either the Python offline-shell test, `node tests/smoke_sw.js`, or both. No timeouts.
- `R21-TOP-03` hit the 90 s timeout during the first sequential run under load; a separate rerun returned `rc=1` in 40.92 s with the test failing. `TOP-05`, `TOP-06`, and `TOP-07` then returned `rc=1` in a follow-up run (27.75 s, 30.73 s, 27.04 s). All were genuine test failures, not timeouts.
- All recorded survivor rows `R21-L89-04` and `R21-L89-06` were killed by the strengthened `test_language89.py` assertions.

PASS.

## Worker 9 — `work/selfdev-champ`

Fetched the branch twice during this audit. The tip remained `67d27f69f25320c0ceb0d8d09e34d957594960fa`. There are no commits newer than `67d27f6`; the boolean-operator work was not committed yet. No new commit was available to audit, and the earlier `164cff9`, `57d1439`, and `67d27f6` audit at `bb62907` remains unchanged.

## Unverified / limits

- CLI: the commit doc claims two consecutive full 221-test runs; this audit's full gate ran the full 221-test suite once. The three probe mutants were run through the commit's own `_check_probe` on disposable copies, not by rerunning the complete gate for each mutant. No external hidden holdout or torch-dependent behavior tests were run.
- Worker 6 round 21: the record's full Naroth suite (`Ran 1461 tests`, `OK`) and 100% coverage (`13446/13446`) were not rerun in this audit. Focused baselines, full iOS/mobile discovery, record/static checks, and all 56 round-21 mutants were run.
- Earlier rounds 17–20 and the previously audited commits were not rerun; their results remain those recorded at `bb62907`.
