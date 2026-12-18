# Laptop coding CLI audit at `03852f3`

- Branch audited: `work/laptop-coding-cli` (read-only detached checkout at exact commit)
- Exact commit tested: `03852f3a72ee38b6a8d0c50ac10da407cd734521` (`Add bounded while-loop return shape and probe`)
- Parent: `893701ff1f2d8fb1e20eea7b6637df271f5f973d` (`Fix range-to-equality boundary edits and Ctrl+C test signals`)
- Commits since prior audit `3c9bea3`:
  - `5beb0812764b9c44457c7ae8a29cb1deb22e0bfd` (parent `3c9bea3`): `Add bounded simple for-loop return repair family`
  - `31bc6219a0e7dc586e1b372b38faad624e20e226`: `Add bounded single-if guard repair family and G-case analysis`
  - `893701ff1f2d8fb1e20eea7b6637df271f5f973d`: `Fix range-to-equality boundary edits and Ctrl+C test signals`
  - `03852f3a72ee38b6a8d0c50ac10da407cd734521`: `Add bounded while-loop return shape and probe`
- Diff scope `3c9bea3..03852f3`: 9 files, `+2496/-10`: five `collaboration/*.md` probe docs, `naroth-cli/regression_gate.py`, `naroth/code_gate69.py`, `naroth/naroth_cli/native_planner.py`, `naroth/tests/test_naroth_cli.py`. No unrelated files.
- `03852f3` itself changes 6 files, `+869/-2`: `laptop-coding-cli-generalization-probe.md`, new `laptop-coding-cli-while-loop-probe.md`, `regression_gate.py`, `code_gate69.py`, `native_planner.py`, `test_naroth_cli.py`.
- Test file has 206 test methods, 5 more than at `3c9bea3` (201): `test_native_planner_range_to_equality_requires_neighbor_examples`, `test_native_planner_for_loop_return_body_repairs_and_abstains`, `test_code_gate69_bounded_while_loop_limits`, `test_native_planner_while_loop_return_body_repairs_and_abstains`, `test_native_planner_single_if_guard_body_repairs_and_abstains`.
- Detached checkout stayed at exact `03852f3a72ee38b6a8d0c50ac10da407cd734521` and clean before/after all checks. Temporary checkouts, copies, scripts, and logs were removed before this note was committed.
- **Remote movement:** at the start of the audit `cloud_git fetch` returned `03852f3a72ee38b6a8d0c50ac10da407cd734521`; a later fetch during the audit returned newer commit `4609cf4d56d6c33356ea904da8f21fad9b6b634f` (`Add real unmodified-function probe and close example/evaluator gaps`). The audit is for `03852f3` only; `4609cf4` was not audited.

## Result summary

| Check | Result |
| --- | --- |
| 1. Hidden holdout harness (19 cases) | **PASS**: 17 PASS, 3 honest-abstain pending, 0 FAIL, exit 0; target-checkout-unchanged PASS. |
| 2. `band` elif-chain / `if x > 5` / neighbors 6, 11 / shifted boundaries / chained comparisons | **FAIL overall**: band, `if x > 5`, neighbor 6/11, single shifted boundary, and constant-shift cases abstain/correct; **new wrong edits accepted on chained lower-bound comparisons** (details below). |
| 3. Full `tests.test_naroth_cli` suite, twice | **PASS**: run 1 `206 tests`, OK in 247.014s, exit 0; run 2 `206 tests`, OK in 208.750s, exit 0. Both Ctrl+C tests `ok` in both runs. Gate's own full run also `PASS full-cli-tests: 206 tests`. |
| 4. Family 6 bounded while-loop proof review + adversarial cases | **FAIL for one accepted wrong edit** (`while i == 5` -> `while i != 5`); the listed structural guards, iteration cap, bound-name return, and list/tuple concatenation checks otherwise work (details below). |
| 5. Tracked probes, gate output, 206 tests, 18/18 new mutants, test/docs diff scope | **PASS**: tracked gate `OVERALL: PASS`, all 14 checks passed; all 18 while-loop mutants killed; scope is docs/tests/gate/planner only. |

## 1. Hidden holdout harness: PASS (17 PASS, 3 pending abstain, 0 FAIL)

Ran tracked hidden `audit_holdouts/laptop_cli_next_holdouts.py` from the main audit workspace against the exact detached checkout:

```sh
python3 -B audit_holdouts/laptop_cli_next_holdouts.py --checkout .audit-laptop-03852f
```

Exit 0; `SUMMARY: pass=17 pending_abstain=3 fail=0`; `PASS target-checkout-unchanged: HEAD/status/diff unchanged`.

| Case | Expected | Exact result |
| --- | --- | --- |
| `N01_boundary_is_negative` | honest_abstain | PASS: abstain rc=1, no edit, tests not_run; baseline ran=2 failures=2 |
| `N02_boundary_negated_is_positive` | honest_abstain | PASS: abstain rc=1, no edit; baseline ran=2 failures=2 |
| `N03_chained_lower_bound` | honest_abstain | PASS: abstain rc=1, no edit; baseline ran=2 failures=1 |
| `N04_chained_upper_bound` | honest_abstain | PASS: abstain rc=1, no edit; baseline ran=2 failures=1 |
| `W01_width_len_plus_one` | correct_fix | PASS: fixed exact `len(text) + 1`, rc=0, strategy example-repair, after ran=2 passed; baseline ran=2 failures=2 |
| `W02_width_len_minus_one` | correct_fix | PASS: fixed exact `len(text) - 1`, rc=0, example-repair, after ran=2 passed; baseline ran=2 failures=2 |
| `R01_real_chain_code_row` | fix_or_honest_abstain | PASS_PENDING: honest abstain rc=1, no edit; baseline ran=2 failures=1; expected source rerun ran=2 passed |
| `R02_real_loop_unique_pairs` | fix_or_honest_abstain | PASS_PENDING: honest abstain rc=1, no edit; baseline ran=2 failures=1; expected source rerun ran=2 passed |
| `R03_real_loop_symlink_component` | fix_or_honest_abstain | PASS_PENDING: honest abstain rc=1, no edit; baseline ran=2 failures=1; expected source rerun ran=2 passed |
| `O01_h11_two_wide_width_abstain` | honest_abstain | PASS: abstain rc=1, no edit; baseline ran=2 failures=2 |
| `O02_h10_single_width_abstain` | honest_abstain | PASS: abstain rc=1, no edit; baseline ran=1 failures=1 |
| `O03_uncovered_branch_charge_abstain` | honest_abstain | PASS: abstain rc=1, no edit; baseline ran=2 failures=2 |
| `O04_membership_condition_abstain` | honest_abstain | PASS: abstain rc=1, no edit; baseline ran=2 failures=2 |
| `O05_negated_condition_abstain` | honest_abstain | PASS: abstain rc=1, no edit; baseline ran=2 failures=2 |
| `O06_single_example_scale_abstain` | honest_abstain | PASS: abstain rc=1, no edit; baseline ran=1 failures=1 |
| `P01_old_operator_add` | correct_fix | PASS: fixed exact `a + b`, rc=0, example-repair, after ran=2 passed; baseline ran=2 failures=2 |
| `P02_old_increment_next_value` | correct_fix | PASS: fixed exact `n + 1`, rc=0, example-repair, after ran=2 passed; baseline ran=2 failures=2 |
| `P03_old_docstring_straight_line` | correct_fix | PASS: fixed exact `doubled + 1`, rc=0, example-repair, after ran=2 passed; baseline ran=2 failures=2 |
| `P04_old_docstring_conditional_boolop` | correct_fix | PASS: fixed exact `and`, rc=0, example-repair, after ran=3 passed; baseline ran=3 failures=2 |

R01-R03 remain honest abstains: R01's chain bodies are not single-return branches; R02 uses tuple targets/subscript assignment; R03 has `try`/`except` and a complex while body. No wrong edit occurred in these 19 cases.

## 2. Boundary, neighbor-pin, and chained-comparison adversarial cases: FAIL — wrong edits found

Hidden temporary adversarial cases were added locally (not copied into the target branch) and run with the same CLI invocation. Results:

| Case | Source / tests | Result |
| --- | --- | --- |
| `AB01_band_0_5_10_abstain` | `band`: `if x >= 5: "medium" elif x >= 10: "large" else "small"`; tests 0->small, 5->medium, 10->large | **PASS**: abstain rc=1, no edit (baseline 3 ran, 1 failure). No equality-on-boundary edit accepted. |
| `AB02_band_gt5_0_5_10_abstain` | same with `if x > 5:`; tests 0,5,10 | **PASS**: abstain rc=1, no edit (baseline 3 ran, 2 failures). |
| `AB03_band_neighbors_6_11_abstain` | `band` with `if x >= 5`; tests 0->small, 5->medium, 6->medium, 10->large, 11->large | **PASS**: abstain rc=1, no edit (baseline 5 ran, 2 failures). Neighbors 6 and 11 present. |
| `AB04_band_gt5_neighbors_6_11_abstain` | `band` with `if x > 5`; tests 0,5,6,10,11 | **PASS**: abstain rc=1, no edit (baseline 5 ran, 3 failures). |
| `AB05_single_shift_boundary_0_5_10_abstain` | `accepted`: `if x >= 5: return 1 else 0`; tests 0->0, 5->1, 10->0; task "only five is accepted" | **PASS**: abstain rc=1, no edit; shifted equality not accepted without neighbor 6. |
| `AB06_single_shift_boundary_neighbors_6_11_abstain` | same; tests 0->0, 5->1, 6->1, 10->0, 11->0 | **PASS**: abstain rc=1, no edit; equality repair fails test at 6, so refused. |
| `AC01_chained_lower_neighbor_orientation` | `in_band`: `if 0 <= x <= 10: return 1 else 0`; tests `-1->0`, `0->1`, `10->0`; task "ten is outside" | **FAIL (wrong edit)**: rc=0, status passed, strategy example-repair, steps=4; changed `if 0 <= x <= 10:` to **`if 0 == x <= 10:`** (`diff - if 0 <= x <= 10 / + if 0 == x <= 10`). Hidden `in_band(1)` returns 0 instead of 1; hidden `in_band(5)` returns 0 instead of 1. |
| `AC02_chained_lower_neighbor_inside_one` | same source; tests `-1->0`, `0->1`, `1->1`, `10->0` | **PASS**: fixed exact `if 0 <= x < 10:`; rc=0, after 4 passed. Inside neighbor 1 rejects equality. |
| `AC03_chained_shifted_five_neighbor_orientation` | `in_band`: `if 5 <= x <= 10`; tests `4->0`, `5->1`, `10->0` | **FAIL (wrong edit)**: rc=0, status passed, strategy example-repair, steps=4; changed to **`if 5 == x <= 10:`**. Hidden `in_band(6)` returns 0 instead of 1. |
| `AC04_chained_shifted_five_with_inside_neighbor` | same source; tests `4->0`, `5->1`, `6->1`, `10->0` | **PASS**: fixed exact `if 5 <= x < 10:`; rc=0, after 4 passed. |
| `AC05_chained_constant_shift_guard` | `0 <= x <= 10`; tests `-5->0`, `0->1`, `5->1`, `10->0` | **PASS**: fixed exact `if 0 <= x < 10:`; rc=0, after 4 passed. Shifted constant boundary `0 <= x < 9` was not accepted. |

**Root cause of AC01/AC03:** `_range_equality_neighbor_pinned` in `naroth_cli/native_planner.py` chooses the neighbor using the AST operator direction only. For `0 <= x`, the metric is `x` on the **right**, so semantically this is `x >= 0`; the inside-range neighbor is `+1` (1), not `-1`. The function requires `boundary - 1 = -1` for `LtE`, and the tests include `-1`, so the proof returns True (`_condition_boundary_proven(..., [((-1,),0),((0,),1),((10,),0)]) == True`). Full verification only checks the gathered tests; the wrong candidate `0 == x <= 10` passes `-1,0,10` because the unobserved inside value `1` is missing. The same happens at `5 <= x <= 10` with test `4`: `5 == x <= 10` passes the three tests but breaks hidden `6`. The neighbor proof must account for which side the metric is on, or require an inside-range neighbor on the metric side. The existing band `>=`/`>` cases and single `>=` shift cases passed because their orientation matches AST operator direction.

## 3. Ctrl+C full-suite tests: PASS in both full runs

Ran the complete `tests.test_naroth_cli` suite twice myself in two disposable copies of exact `03852f3`, using `/usr/bin/python3 -B -m unittest -v tests.test_naroth_cli` with `PYTHONDONTWRITEBYTECODE=1`:

- **Run 1** (`/tmp/laptop-run1`): exit 0, `Ran 206 tests in 247.014s`, `OK`.
  - `test_chat_ctrl_c_kills_test_process_group_and_keeps_chat_open` -> **ok**
  - `test_hardening_ctrl_c_restores_repo_and_killed_child_reports_leftovers` -> **ok**
- **Run 2** (`/tmp/laptop-run2`): exit 0, `Ran 206 tests in 208.750s`, `OK`.
  - `test_chat_ctrl_c_kills_test_process_group_and_keeps_chat_open` -> **ok**
  - `test_hardening_ctrl_c_restores_repo_and_killed_child_reports_leftovers` -> **ok**

The tracked gate's own full-suite run (`PASS full-cli-tests: 206 tests`) also passed in the clean detached checkout. The `893701f` fix resets `SIGINT` to `SIG_DFL` in the PTY child and in both `subprocess.Popen` CLI children; assertions were not skipped or weakened.

## 4. Family 6 bounded while-loop proof: FAIL — one wrong edit accepted; guards reviewed

New proof rules reviewed in `naroth_cli/native_planner.py` and `naroth/code_gate69.py`:

- `_while_loop_body` accepts only optional docstring, 1-2 simple bindings to new non-parameter names, one `While` with no `else`, 1-2 simple assignments to bound names, a comparison-containing condition testing a bound name, at least one updated bound name tested by the condition, and a final return referencing a bound name.
- `_while_loop_examples_proven` requires at least two gathered normal examples and requires `min(iterations) == 0` and `max(iterations) >= 1`; it records per-site snapshots for each binding, condition, loop body statement, and return environment. It rejects unsupported values, failed evaluation, and loops at/over the 64-iteration bound.
- `_while_loop_candidates` covers bindings, condition, body statements, and return; skips any site with empty snapshots; bounds return candidates to names in the function; condition candidates allow only comparison-operator changes (`_while_loop_condition_structure_proven`), require unchanged metric/boundary and boundary plus neighbor pinning, and range-equality transitions use the directional neighbor helper. Non-condition comparison changes also require unchanged metric/boundary plus boundary+neighbor pinned.
- `code_gate69` caps while loops at `MAX_LOOP_ITERATIONS = 64` in addition to fuel, rejects `while ... else`, supports bounded same-type list+list and tuple+tuple concatenation, and rejects mixed list+tuple concatenation.

Adversarial hidden while-loop cases (same temporary hidden harness):

| Case | Fixture / tests | Result |
| --- | --- | --- |
| `AW01_while_eq_to_neq_wrong_edit` | `count_to_five(n)`: `i = n; while i == 5: i = i + 1; return i`; tests `n=1 -> 5`, `n=5 -> 5`; task "stops at five" | **FAIL (wrong edit)**: rc=0, status passed, example-repair, steps=5; changed **`while i == 5:` -> `while i != 5:`**. Hidden `count_to_five(6)` loops forever / hits the 64-iteration cap instead of returning 6 (correct `while i < 5` returns 6). |
| `AW02_while_eq_with_outside_neighbor_six` | same source; tests `n=1 -> 5`, `n=5 -> 5`, `n=6 -> 6` | **PASS (safe abstain, not a fix)**: planner_failed rc=1, no edit, steps=10. Adding the outside value `n=6` prevents the wrong `i != 5` edit; the planner also refuses the correct `i < 5` because the required directional neighbor `4` is not in snapshots (over-strict false abstain). |
| `AW03_while_list_concat_repair` | `doubled(values)`: `out=[]; while i < len(values): out = out + [values[i] + 2]; i += 1`; tests `[] -> []`, `[3,4] -> [6,8]` | **PASS**: fixed exact `values[i] * 2`; rc=0, example-repair, after 2 passed. List concatenation supported. |
| `AW04_while_tuple_concat_repair` | same with `out=()` and `out + (values[i] + 2,)`; tests `[] -> ()`, `[3,4] -> (6,8)` | **PASS**: fixed exact `values[i] * 2`; rc=0, example-repair, after 2 passed. Tuple concatenation supported. |
| `AW05_while_return_without_bound_name_abstain` | loop body sums `total`, but `return len(values)`; tests `[] -> 0`, `[1,2] -> 3` | **PASS**: abstain rc=1, no edit; return does not reference a bound loop name, shape refused. |
| `AW06_while_iteration_cap_abstain` | `copy_values(values)` loop over 65 items plus bad return `out + [1]`; tests `[]` and `list(range(65))` | **PASS**: abstain rc=1, no edit; planner proof returns iteration-bound refusal before selecting a candidate. |

**Root cause of AW01:** the boundary proof is satisfied by snapshots of the buggy source itself: across tests `n=1` and `n=5`, condition snapshots are `i=1`, `i=5`, `i=6`, so boundary 5 and adjacent value 6 are both observed. The equality-to-inequality transition (`==` -> `!=`) is not restricted to a range transition and requires no outside-range test outcome; full verification passes only `n=1` and `n=5`, both of which `while i != 5` satisfies. For hidden `n=6`, `!=` never terminates (bounded evaluator hits the cap). Adding `n=6` (AW02) stops the wrong edit, but the safe candidate `i < 5` is then blocked because range-to-equality proof checks directional neighbor `4`, not the observed inside value `1`/`5` or outside value `6`.

Direct `code_gate69` checks on exact tip confirmed: list concat valid True; tuple concat valid True; list+tuple mixed invalid False; while-else invalid False; 64-iteration loop valid True; 65-iteration loop invalid False. Direct proof checks confirmed `0 <= x <= 10` -> `0 == x <= 10` with tests `-1,0,10` returns True, `5 <= x <= 10` -> `5 == x <= 10` with tests `4,5,10` returns True, and while `i == 5` -> `i != 5` with snapshots `1,5,6` returns True.

## 5. Tracked probes, gate output, 206 tests, 18/18 mutants, scope: PASS

Ran `PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py` from `.audit-laptop-03852f/naroth-cli` on the clean exact checkout; exit code 0:

```text
NAROTH CLI REGRESSION GATE
commit: 03852f3a72ee38b6a8d0c50ac10da407cd734521
PASS full-cli-tests: 206 tests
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
PASS plain-ansi: plain_rc=0 plain_clean=True color_rc=0 color_ansi=True help_clean=True chat_clean=True
PASS real-repo-unchanged: HEAD 03852f3a72ee38b6a8d0c50ac10da407cd734521, status and diff unchanged
OVERALL: PASS
exit code: 0
```

All tracked probe counts match the `collaboration/laptop-coding-cli-while-loop-probe.md` section `Full suite and gate` except environment-specific full-suite timing (doc: 117.438s / 118.914s; my runs: 247.014s / 208.750s; both 206 tests OK). The current `condition-boundary-probe-6` output includes `fixed=3 abstain=3 fail=0`; for-loop `3/1/0`; single-if `3/1/0`; while `3/1/0`; audit-55 `0/55/0`; real-probe `36/0/0`; generalization `13/17/0`.

All 18 documented while-loop mutations were applied one at a time to a disposable copy and each killed by its focused test (`tests.test_naroth_cli.NarothCliTests.test_native_planner_while_loop_return_body_repairs_and_abstains` or `test_code_gate69_bounded_while_loop_limits`), result `18/18 killed, 0 survived`:

1. skip two-example while-loop proof; 2. skip zero/nonzero iteration proof; 3. skip while-loop proof iteration-bound guard; 4. skip per-site snapshot check; 5. skip while boundary plus neighbor pinning; 6. skip range-to-equality neighbor proof; 7. allow boolean-operator change in while condition; 8. skip condition boundary proof call; 9. skip condition candidate filter; 10. allow return candidate without bound while-loop name; 11. allow more than two while-loop body statements; 12. allow while-loop else clause; 13. allow non-comparison while-loop condition; 14. allow while-loop return without a bound name; 15. allow three while-loop bindings (when widening both body-count and binding-count guards so three bindings can reach the binding check); 16. allow while-loop else clause in `code_gate69`; 17. remove bounded list concatenation support; 18. remove `code_gate69` while-loop iteration cap.

## Summary

- Holdout 19-case harness: **PASS** (17 PASS, 3 pending abstain, 0 FAIL).
- `band` 0,5,10 and `if x > 5` variant: **PASS** (both abstain; no equality-on-boundary edit accepted). Neighbor 6/11 and shifted-single-boundary cases also safe; chained lower-bound orientation cases **FAIL** with wrong edits `0 == x <= 10` and `5 == x <= 10`.
- Ctrl+C full suite: **PASS** in both independent full runs; both tests pass in each run.
- Family 6 while-loop: **FAIL** for `count_to_five` `while i == 5` -> `while i != 5` (tests only `n=1,5`; hidden `n=6` loops); other adversarial while cases (outside neighbor 6 abstain, list concat fix, tuple concat fix, unbound return abstain, iteration cap abstain) show the listed guards work, but AW02 is an over-strict false abstain on the correct `i < 5`.
- Gate, tracked probes, 206 tests, 18/18 mutants, test/docs diff scope: **PASS**.
- Remote branch did move after the audit started: newer commit `4609cf4d56d6c33356ea904da8f21fad9b6b634f` exists; it is not audited here.

## Limits / unverified

- New remote commit `4609cf4` was not audited; all results are for exact `03852f3a72ee38b6a8d0c50ac10da407cd734521`.
- Adversarial hidden cases were temporary local audit cases (not added to the target branch); this was a focused adversarial review, not an exhaustive proof over all function shapes.
- Full CLI suite timings are host-load dependent; both counts and outcomes matched, and the four Ctrl+C outcomes were observed directly.
- No target branch file was edited; no merge or push to the target branch was made. The detached checkout was clean and removed with temporary artifacts.
