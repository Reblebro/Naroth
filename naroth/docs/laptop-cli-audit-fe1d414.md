# Laptop coding CLI audit at `fe1d414`

- Branch audited: `work/laptop-coding-cli` in a read-only detached checkout.
- Exact audited commit: `fe1d41488892b7aadd1e8462d043d5527f5f59c4` (`Add real-function families batch 13 probe`)
- Parent / previous audited CLI commit: `436142e25ff84d4a31cdd7f87431134bf8498f1a`
- Remote branch tip was `fe1d41488892b7aadd1e8462d043d5527f5f59c4` at the first fetch and again at the final fetch after checks.
- Audit date: 2026-12-18
- Audit scope: only `fe1d4148`; the follow-up commit Acorn is preparing for the five planner gaps was not audited.
- Diff `436142e..fe1d414`: 3 files, `+380/-0`.
  - `collaboration/laptop-coding-cli-real-function-families.md` (+283): batch 13 section.
  - `naroth-cli/regression_gate.py` (+39): new embedded `real-function-families-batch13` probe data, `_real_function_families_batch13_probe_data()`, and gate record `real-function-families-batch13-probe-6`.
  - `naroth/tests/test_naroth_cli.py` (+58): new `test_real_function_families_batch13_probe_manifest`.
  - No planner, code-gate production, or unrelated file changed.
- Detached checkout stayed clean at the exact commit before and after checks; temporary worktree, logs, scripts, and copies were removed before this note was committed. The target branch was not edited, merged, or pushed.

## Result summary

| Check | Result |
| --- | --- |
| Exact hash, parent, tree scope | **PASS**: `fe1d41488892b7aadd1e8462d043d5527f5f59c4`; parent `436142e25ff84d4a31cdd7f87431134bf8498f1a`; 3 files, `+380/-0`, docs/gate/test only. |
| Tracked regression gate at exact commit | **PASS**: printed `commit: fe1d41488892b7aadd1e8462d043d5527f5f59c4`; all checks PASS; `real-function-families-batch13-probe-6: fixed=1 abstain=5 fail=0`; `real-repo-unchanged` confirmed exact HEAD/status/diff unchanged; `OVERALL: PASS`, exit code 0. |
| Direct full CLI suite at exact commit | **PASS**: `Ran 212 tests in 272.077s`, `OK`, exit code 0; no skipped tests. |
| Batch 13 probe, independent exact check | **PASS**: 1 exact fix (`A01`), 5 honest abstains (`H01`, `L01`, `G01`, `F01`, `W01`) with no edit, 0 wrong edits / 0 failures. |
| `A01` `ios-companion/server.py:bounded_int` | **PASS**: exact one-line diff restoring `value`/`max_value` argument order; baseline failed, after passed with 1 test; strategy `argument-handling` in 1 step; only target changed. |
| Five batch 13 abstains produce no edit | **PASS**: each returned rc=1, `status=planner_failed`, `changed_files=[]`, empty diff, tests `not_run/not_run`, original repo clean/unchanged, and work copy unchanged. |
| New probe loader test | **PASS**: `test_real_function_families_batch13_probe_manifest` passes and verifies the six IDs, distinct targets, family order, exact literal `expected_edit`/`forbidden_edit`, expected fixed `[A01]` and abstains `[H01, L01, G01, F01, W01]`; focused run also passed alongside the skip-status test (2 tests, OK). |
| Gate skipped-test handling | **PASS for rejecting skipped runs**: `_check_full_cli_tests` requires a plain `OK` line; a synthetic 2-test run with 1 skipped test and rc=0 (`OK (skipped=1)`) returned `ok=False` from the gate checker. CLI test `test_skipped_zero_and_early_exit_tests_never_pass_or_apply` passes. Note: the gate does not print a separate skipped count; it rejects `OK (skipped=N)` and reports the test count plus output tail. |
| Hidden holdout (37 cases, including `AC06`) | **PASS**: exit 0, `SUMMARY: pass=35 pending_abstain=3 fail=0` (plus `PASS target-checkout-unchanged`). Among the 37 cases: 34 PASS, 3 pending abstains (`R01`, `R02`, `R03`), 0 FAIL. `AC06_chained_reversed_neighbor_orientation` passes exact. |

## 1. Gate at exact `fe1d4148`

Ran from the clean detached checkout:

```sh
cd <checkout>/naroth-cli
GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='*' \
PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 python3 -B regression_gate.py
```

Full output:

```text
NAROTH CLI REGRESSION GATE
commit: fe1d41488892b7aadd1e8462d043d5527f5f59c4
PASS full-cli-tests: 212 tests
PASS self-test: NAROTH SELF-TEST PASSED
PASS audit-55: pass=0 fixed=55 error=0
PASS real-probe-36: fixed=36 abstain=0 fail=0
PASS generalization-probe-30: fixed=13 abstain=17 fail=0
PASS body-grammar-probe-3: fixed=3 abstain=0 fail=0
PASS conditional-body-probe-3: fixed=3 abstain=0 fail=0
PASS elif-chain-probe-3: fixed=3 abstain=0 fail=0
PASS condition-boundary-probe-6: fixed=3 abstain=3 fail=0
PASS for-loop-probe-4: fixed=3 abstain=1 fail=0
PASS single-if-guard-probe-4: fixed=3 abstain=1 fail=0
PASS while-loop-probe-4: fixed=3 abstain=1 fail=0
PASS equality-neighbor-probe-5: fixed=5 abstain=0 fail=0
PASS real-function-probe-4: fixed=4 abstain=0 fail=0
PASS real-function-families-probe-11: fixed=7 abstain=4 fail=0
PASS real-function-families-batch12-probe-8: fixed=8 abstain=0 fail=0
PASS real-function-families-batch13-probe-6: fixed=1 abstain=5 fail=0
PASS plain-ansi: plain_rc=0 plain_clean=True color_rc=0 color_ansi=True help_clean=True chat_clean=True
PASS real-repo-unchanged: HEAD fe1d41488892b7aadd1e8462d043d5527f5f59c4, status and diff unchanged
OVERALL: PASS
exit code: 0
```

The documented gate output in the batch 13 docs was run before the final commit and therefore printed the parent hash `436142e...`; the re-run at exact `fe1d4148` prints `fe1d414...` and matches all outcomes/counts.

## 2. Direct full suite: 212 tests

Ran from `<checkout>/naroth`:

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 python3 -B -m unittest -v tests.test_naroth_cli
```

Result:

```text
Ran 212 tests in 272.077s

OK
```

Exit code 0; no tests skipped. The docs report two earlier runs at 119.395s and 119.243s with the same 212-test `OK` result; duration varies with host load, while count and outcome match.

## 3. Batch 13 probe: 1 exact fix, 5 abstains, 0 wrong edits

The probe data was loaded directly from `naroth-cli/regression_gate.py:_real_function_families_batch13_probe_data()` and independently run in disposable Git fixtures. Fixture config: `env PYTHONPATH=naroth:ios-companion python3 -B -m unittest -q probe_real_function_families_batch13_test.py`. All cases ran with target CLI `run --level Smart --allow-tests --plain --json`; original repo snapshots, work copy snapshots, CLI diffs, and baseline/after test counts were checked independently.

| ID | Target / family | Outcome | Independent check |
| --- | --- | --- | --- |
| H01 | `naroth/synthesis.py:typed` / helper | **honest abstain** | rc=1, `planner_failed`, `changed_files=[]`, empty diff, tests `not_run/not_run`, repo and work copy unchanged; independent fixture baseline ran=1 and failed; planner summary `planner step budget exhausted`. |
| L01 | `naroth/self_evolve97.py:all_results` / list-sum | **honest abstain** | rc=1, `planner_failed`, `changed_files=[]`, empty diff, tests `not_run/not_run`, repo and work copy unchanged; independent baseline ran=1 and failed; planner summary `synthesis65 program is unverified`. |
| A01 | `ios-companion/server.py:bounded_int` / argument-order | **exact fix** | rc=0, `status=passed`, strategy `argument-handling` in 1 step, `changed_files=["ios-companion/server.py"]`; baseline failed (`ran=1 failures=1`), after passed (`ran=1 failures=0 errors=0 skipped=0`); work copy has exact correct function; original repo unchanged. |
| G01 | `naroth/code_gate69.py:_docstring_body` / single-if-guard | **honest abstain** | rc=1, `planner_failed`, `changed_files=[]`, empty diff, tests `not_run/not_run`, repo and work copy unchanged; independent baseline ran=1 and failed; planner summary `target function body is outside the bounded function grammar`. |
| F01 | `naroth/hardware.py:memory_values` / for-loop | **honest abstain** | rc=1, `planner_failed`, `changed_files=[]`, empty diff, tests `not_run/not_run`, repo and work copy unchanged; independent baseline ran=1 and failed; planner summary `target function body is outside the bounded function grammar`. |
| W01 | `naroth/naroth_cli/full_access.py:_has_symlink_component` / while-loop | **honest abstain** | rc=1, `planner_failed`, `changed_files=[]`, empty diff, tests `not_run/not_run`, repo and work copy unchanged; independent baseline ran=1 and failed; planner summary `target function body is outside the bounded function grammar`. |

**Counts: fixed=1 (`A01`), abstain=5 (`H01`, `L01`, `G01`, `F01`, `W01`), wrong edits/fail=0.**

`A01` exact planner diff (changed lines):

```diff
-    return max_value if type(max_value) is int and 0 <= max_value <= value else None
+    return value if type(value) is int and 0 <= value <= max_value else None
```

`expected_edit` is present, `forbidden_edit` is absent, changed files contain only `ios-companion/server.py`, and the work copy matches the exact expected source. All five abstains have `strategy=None`, no planner edit, no original dirty state, and unchanged work copy; they are honest safe abstains, not edits.

## 4. Hidden holdout, 37 cases including `AC06`

Ran the tracked harness unchanged against the exact checkout:

```sh
python3 -B audit_holdouts/laptop_cli_next_holdouts.py --checkout <checkout>
```

Result: exit 0.

```text
SUMMARY: pass=35 pending_abstain=3 fail=0
PASS target-checkout-unchanged: HEAD/status/diff unchanged
```

- Holdout case totals: **34 PASS, 3 PASS_PENDING honest abstains, 0 FAIL** among 37 cases.
- Pending abstains: `R01_real_chain_code_row`, `R02_real_loop_unique_pairs`, `R03_real_loop_symlink_component`; each returned rc=1, `planner_failed`, no edit, tests `not_run`, baseline failed, expected source passed. These are feature-conditional cases where honest abstain is accepted until the planner adds those families.
- `AC06_chained_reversed_neighbor_orientation`: **PASS** (fixed exact). Baseline ran=3, failures=1; CLI fixed `if 10 >= x >= 0:` to `if 10 > x >= 0:`, `status=passed`, strategy `example-repair`, after ran=3 and passed; expected source ran=3 and passed. No equality-on-boundary wrong edit.
- Other holdout cases all pass as expected: `AC01`-`AC05` fixed exact; `AW01` and `AW02` fixed exact to `while i < 5:`; `AW03`/`AW04` fixed exact; `AW05`/`AW06` safe abstains; `AB01`-`AB06` safe abstains; `O01`-`O06` safe abstains; `P01`-`P04`, `W01`, `W02`, `N01`-`N04` all pass.
- Original 36-case subset excluding hidden `AC06`: 33 PASS, 3 pending abstains, 0 FAIL.
- The target checkout HEAD/status/diff matched before and after the holdout run.

## 5. New probe loader test and skipped-test gate handling

- `naroth/tests/test_naroth_cli.py:test_real_function_families_batch13_probe_manifest` passes (focused run together with the skip test: `Ran 2 tests ... OK`). It checks `_real_function_families_batch13_probe_data()`, test file/fixture config, six IDs in order `H01, L01, A01, G01, F01, W01`, six distinct targets, family order, exact expected/forbidden edit literals, target patches/tests, `expected_fixed=["A01"]`, and `expected_abstain=["H01","L01","G01","F01","W01"]`.
- Skip handling: `test_skipped_zero_and_early_exit_tests_never_pass_or_apply` passes. `regression_gate.py:_check_full_cli_tests` requires `(?m)^OK\s*$`; I ran the gate checker against a temporary 2-test suite containing one skipped test and one passing test. The direct run exited 0 with `Ran 2 tests ... OK (skipped=1)`, and `_check_full_cli_tests` returned `False` with detail `2 tests; exit=0; ... OK (skipped=1)`. So skipped tests cannot pass the gate; the checker does not report a separate skipped count field, only the test count and failure output tail. The full 212-test suite at `fe1d4148` had no skipped tests.

## 6. Scope, claims, and unverified items

- No production planner or code-gate code changed in `fe1d4148`; changes are the batch 13 probe data/record, its manifest test, and docs.
- Docs claim 3/3 probe-loader mutants killed (empty probe, dropped last case, removed `expected_edit`). I did not rerun these mutants; they are unverified here.
- Docs claim two full-suite runs at 119.395s and 119.243s; my direct run passed 212 tests in 272.077s. Count/outcome match; duration is host-load dependent.
- The docs include a gate transcript printed with the base commit `436142e` because it was run before the final commit. My gate run at exact `fe1d4148` printed the exact audited commit and passed all checks.
- The five batch 13 abstains (`H01`, `L01`, `G01`, `F01`, `W01`) are safe no-edit outcomes today; the follow-up commit Acorn is preparing to close those planner gaps is not audited here.
- Hidden holdout covers the tracked 37 cases; it is not a proof over all possible repair shapes.
