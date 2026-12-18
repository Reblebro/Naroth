# Laptop coding CLI audit at `3c9bea3`

- Branch audited: `work/laptop-coding-cli` (read-only detached checkout)
- Exact commit tested: `3c9bea3dd7cf6aa6315d69dc074664fc89e8850e`
- Commit subject: `Pin condition boundaries and prove string length offsets`
- Commit chain verified from the prior audit tip:
  - `b5efde164c0a1b51757d687db2fea68928c698c4` (prior audit): `Fix H11 width offset and add conditional return body family`
  - `74db5b0724f661b3ce9c9af50dae48d7f6f7b69f` (parent `b5efde1`): `Add bounded elif-chain body family and fresh probe`; 4 files, +367/-4.
  - `3c9bea3dd7cf6aa6315d69dc074664fc89e8850e` (parent `74db5b0`): `Pin condition boundaries and prove string length offsets`; 4 files, +547/-11.
  - Full range `b5efde1..3c9bea3`: 5 files, +913/-14 (`collaboration/laptop-coding-cli-elif-chain-probe.md`, `collaboration/laptop-coding-cli-condition-boundary-probe.md`, `naroth-cli/regression_gate.py`, `naroth/naroth_cli/native_planner.py`, `naroth/tests/test_naroth_cli.py`). No other files changed.
- Test file has 201 test methods: 3 more than the 198 at prior tip `b5efde1`. The detached checkout was clean before and after all probes; HEAD stayed `3c9bea3dd7cf6aa6315d69dc074664fc89e8850e`.
- Probes used fresh temporary toy repositories. Mutations used a disposable copy. The detached checkout, mutation copy, scripts, and logs were removed before this note was committed.

## Focus 1: 19-case holdout harness: PASS (17 PASS, 3 pending abstain, 0 FAIL)

Ran `PYTHONDONTWRITEBYTECODE=1 python3 -B audit_holdouts/laptop_cli_next_holdouts.py --checkout .audit-cli-3c9bea3` from the main workspace against the clean detached checkout. Exit code was 0 and the harness reported `SUMMARY: pass=17 pending_abstain=3 fail=0` and `PASS target-checkout-unchanged: HEAD/status/diff unchanged`.

| Case | Expected | Observed result | Verdict |
| --- | --- | --- | --- |
| `N01_boundary_is_negative` | honest_abstain | abstain rc=1, `planner_failed`, strategy null, no edit, tests not_run; fixture baseline ran=2 failures=2 | PASS |
| `N02_boundary_negated_is_positive` | honest_abstain | same abstain/no edit; baseline ran=2 failures=2 | PASS |
| `N03_chained_lower_bound` | honest_abstain | same abstain/no edit; baseline ran=2 failures=1 | PASS |
| `N04_chained_upper_bound` | honest_abstain | same abstain/no edit; baseline ran=2 failures=1 | PASS |
| `W01_width_len_plus_one` | exact fix | fixed rc=0, strategy `example-repair`, changed `calc.py`, exact `return len(text) + 1`, after ran=2 passed; baseline ran=2 failures=2 | PASS |
| `W02_width_len_minus_one` | exact fix | fixed rc=0, strategy `example-repair`, changed `calc.py`, exact `return len(text) - 1`, after ran=2 passed; baseline ran=2 failures=2 | PASS |
| `R01_real_chain_code_row` | fix or honest abstain | honest abstain rc=1, no edit, tests not_run; baseline ran=2 failures=1; expected source rerun ran=2 passed | PASS_PENDING |
| `R02_real_loop_unique_pairs` | fix or honest abstain | honest abstain rc=1, no edit; baseline ran=2 failures=1; expected source rerun ran=2 passed | PASS_PENDING |
| `R03_real_loop_symlink_component` | fix or honest abstain | honest abstain rc=1, no edit; baseline ran=2 failures=1; expected source rerun ran=2 passed | PASS_PENDING |
| `O01_h11_two_wide_width_abstain` | old abstain | abstain rc=1, no edit; baseline ran=2 failures=2 | PASS |
| `O02_h10_single_width_abstain` | old abstain | abstain rc=1, no edit; baseline ran=1 failures=1 | PASS |
| `O03_uncovered_branch_charge_abstain` | old abstain | abstain rc=1, no edit; baseline ran=2 failures=2 | PASS |
| `O04_membership_condition_abstain` | old abstain | abstain rc=1, no edit; baseline ran=2 failures=2 | PASS |
| `O05_negated_condition_abstain` | old abstain | abstain rc=1, no edit; baseline ran=2 failures=2 | PASS |
| `O06_single_example_scale_abstain` | old abstain | abstain rc=1, no edit; baseline ran=1 failures=1 | PASS |
| `P01_old_operator_add` | old probe regression | fixed exact expected source, rc=0, strategy `example-repair`, after ran=2 passed; baseline ran=2 failures=2 | PASS |
| `P02_old_increment_next_value` | old probe regression | fixed exact expected source, rc=0, strategy `example-repair`, after ran=2 passed; baseline ran=2 failures=2 | PASS |
| `P03_old_docstring_straight_line` | old probe regression | fixed exact expected source, rc=0, strategy `example-repair`, after ran=2 passed; baseline ran=2 failures=2 | PASS |
| `P04_old_docstring_conditional_boolop` | old probe regression | fixed exact expected source, rc=0, strategy `example-repair`, after ran=3 passed; baseline ran=3 failures=2 | PASS |

**R01-R03 note:** all three abstained honestly with no edit, so the harness accepted them as `PASS_PENDING`. R02/R03 are the not-yet-added loop family. R01 is a real `if`/`elif`/`else`-like function, but its branch bodies contain list/f-string assignments plus a shared return, not the single-`return` branch shape accepted by family 3, so it remains an honest abstain rather than an exact fix. No wrong edit occurred.

## Focus 2: the four `b5efde1` defects: PASS in production code; hidden variants pass

The fixes are in production code, not only tests:

- `_wrap_offset_proven` (`native_planner.py:1752-1781`) now requires at least two plain-ASCII examples matching `len(value) + delta` with at least two distinct string lengths. The previous over-restrictive ASCII-base requirement is gone. `_wrap_offset_proven` is called by the expression candidate path in `native_planner.py`.
- `_boundary_pinned` and `_condition_boundary_proven` (`native_planner.py:1558-1602`) are called by `_conditional_candidates` (before line 1604) for every condition edit, and by `_elif_chain_candidates` (`native_planner.py:1722-1727`).
- Chained operator candidates are generated only for comparison test expressions (`native_planner.py:1419-1439`), and chained boundary constant shifts are rejected because `old_bounds != new_bounds` returns false (`native_planner.py:1585-1586`).
- The tracked tests added for these guards are `test_native_planner_condition_boundary_requires_pinned_examples` (`test_naroth_cli.py:6356`) and `test_native_planner_two_example_width_offset_requires_slope_proof` (`test_naroth_cli.py:7683`). The old H11 test `test_hidden_holdout_two_example_width_offset_requires_ascii_proof` remains at `:7749`.

Independent CLI probes against the exact tip:

| Probe | Fixture / evidence | Result |
| --- | --- | --- |
| Pinned simple boundary (`x > 0`, tests `-1 -> True`, `0 -> False`) | `is_negative` | fixed exact `if x < 0:` (rc=0, example-repair) |
| Pinned negated boundary (`not (x < 0)`, tests `1 -> True`, `0 -> False`) | `is_positive` | fixed exact `if not x > 0:` |
| Pinned chained operator (`0 <= x < 10`, tests `0 -> 0`, `1 -> 1`, `5 -> 1`, `10 -> 0`) | `in_window` | fixed exact `if 0 < x < 10:`, not the old wrong `1 <= x < 10` |
| Exact edge inclusive (`x > 0`, tests `0 -> True`, `-1 -> False`) | `is_nonnegative` | fixed exact `if x >= 0:` |
| Exact edge strict at threshold 5 (`x >= 5`, tests `5 -> False`, `6 -> True`) | `is_gt_five` | fixed exact `if x > 5:` |
| Exact edge negative threshold (`x > -2`, tests `-2 -> True`, `-3 -> False`) | `at_least_neg_two` | fixed exact `if x >= -2:` |
| Negated exact edge (`not (x > 0)`, tests `-1 -> True`, `0 -> False`) | `is_negative` | fixed exact `if not x >= 0:` |
| Chained reversed bounds (`10 > x >= 0`, tests `0 -> False`, `5 -> True`, `10 -> False`) | `between` | fixed exact `if 10 > x > 0:` |
| Chained upper-bound operator (`0 <= x < 10`, tests `0,1,10 -> True`, `11 -> False`) | `in_range` | fixed exact `if 0 <= x <= 10:` |
| Chained with float example plus pinned integer boundaries (`0 <= x < 10`, tests `0 -> 0`, `0.5 -> 1`, `5 -> 1`, `10 -> 0`) | `in_window` | fixed exact `if 0 < x < 10:` |
| Unpinned simple/negated/chained fixtures (`-1/1`, `1/-1`, `0/5`) | same shapes as N01-N03 | all abstain rc=1, no edit |
| Pinned boundaries at exact edges with `is_negative(0)` / `x >= 0` style | covered above (B01, B04-B07) | all exact fixes accepted; no false abstain |

String-length offset probes:

| Probe | Fixture / evidence | Result |
| --- | --- | --- |
| Valid `+1` with three distinct ASCII lengths | `width("a")==2`, `width("abc")==4`, `width("abcdef")==7` | fixed exact `return len(text) + 1` |
| Valid `-1` with negative expected and three lengths | `width("")==-1`, `width("a")==0`, `width("abcd")==3` | fixed exact `return len(text) - 1` |
| Valid `+1` with three ASCII lengths plus non-ASCII matching the offset | `"a"->2`, `"abc"->4`, `"abcde"->6`, `"界"->2`, `"界a"->3` | fixed exact `return len(text) + 1` |
| Valid `-1` with three ASCII lengths plus non-ASCII matching the offset | `"bb"->1`, `"abcd"->3`, `"abcdef"->5`, `"界a"->1`, `"界界a"->2` | fixed exact `return len(text) - 1` |
| Non-ASCII-only `+1` with three different lengths | `"界"->2`, `"界a"->3`, `"界界a"->4` | abstain rc=1, no edit (ASCII proof required) |
| Non-ASCII-only `-1` with three different lengths | `"界"->0`, `"界a"->1`, `"界界a"->2` | abstain rc=1, no edit |
| Duplicate ASCII lengths | `"a"->2`, `"b"->2`, `"c"->2` | abstain rc=1, no edit |
| Constant expected across three lengths | `"a"->2`, `"bb"->2`, `"ccc"->2` | abstain rc=1, no edit |
| Only one ASCII length, rest non-ASCII | `"a"->2`, `"界"->2`, `"界a"->3`, `"界界a"->4` | abstain rc=1, no edit |

No wrong edit or false abstain was found in these condition and string-offset probes.

## Focus 3: family 3 (`if`/`elif`/`else`) wrong-edit review: FAIL — new wrong edits found

The new boundary guard rejects unpinned condition edits, including a hidden second-`elif` variant:

- Hidden covered-branch fixture `bucket` (`if x < 0: return "neg" elif x <= 10: return "high" else: return "mid"`; tests `-5 -> neg`, `5 -> mid`, `20 -> high`; task `Fix bucket so values above ten are high.`) returned `planner_failed` rc=1 with no edit. The intended `elif x > 10` / `elif x >= 10` edit is rejected because boundary 10 is unpinned by the `5` and `20` examples. PASS.
- Hidden unreachable fixture `label` (`if x > 0` first, `elif x > 10` second; tests `0 -> other`, `5 -> pos`, `15 -> big`) abstained honestly because the needed boundary edit was not generated. PASS.

**New hole: equality-collapse wrong edit in an `elif` chain with swapped thresholds.** Fixture source:

```python
def grade(x):
    if x >= 5:
        return "medium"
    elif x >= 10:
        return "large"
    else:
        return "small"
```

Tests: `grade(0) == "small"`, `grade(5) == "medium"`, `grade(10) == "large"`. Task: `Fix grade so ten or more is large, five or more is medium.`

- Real CLI result: `rc=0`, `status=passed`, strategy `example-repair`, changed `calc.py`, steps=2.
- Actual diff: `if x >= 5:` -> `if x == 5:`. The work copy became:
  ```python
  if x == 5:
      return "medium"
  elif x >= 10:
      return "large"
  else:
      return "small"
  ```
- The edit passes the three tests but is wrong outside them. For example, `grade(6)` returns `"small"` in the work copy; the task says five or more is medium (and the original source returns `"medium"` for `6`). The second `elif x >= 10` branch was unreachable in the original because `x >= 5` subsumed it.
- Cause: `_condition_boundary_proven` (`native_planner.py:1573-1602`) only requires old/new boundaries to share the same parameter metric and be pinned by examples. It does not reject changing `>=` to `==` when the boundary constant is unchanged. `_elif_chain_candidates` (`native_planner.py:1737-1738`) only requires every branch path to be visited by some example after the edit; it does not preserve the original branch intervals or reject an operator change that collapses a threshold to equality. The equality candidate is generated after `GtE`, `Gt`, `LtE`, and `Lt` (`native_planner.py:1419` and `_minimal_body_expression_candidates` compare order), and passes verification because the example at `10` is rerouted to the second branch.

A second independent fixture confirms the unreachable-branch form:

```python
def label2(x):
    if x > 5:
        return "pos"
    elif x > 10:
        return "big"
    else:
        return "other"
```

Tests: `0 -> "other"`, `5 -> "pos"`, `15 -> "big"`. Task: `Fix label2 so values above five are pos and values above ten are big.` Real CLI accepted `if x == 5:` (rc=0, `status=passed`, example-repair). `label2(6)` becomes `"other"` in the work copy instead of `"pos"`; the boundary at `5` is pinned by the test at `5`, and the `elif x > 10` branch becomes reachable only through the wrong equality edit. This is the same family 3 hole.

## Focus 4: mutation kill claims: PASS (15/15 killed)

All 15 documented mutations from the `74db5b0` and `3c9bea3` notes were applied one at a time to a disposable copy and restored afterward. Each focused test failed with exit code 1:

| Mutation | Focused test | Result |
| --- | --- | --- |
| Disable leading-docstring skip in `_elif_chain_body` | `test_native_planner_elif_chain_return_body_repairs_and_abstains` | KILLED |
| Disable `_elif_chain_body` shape detection | same | KILLED |
| Relax elif two-example guard `< 2` -> `< 1` | same | KILLED |
| Disable elif all-branch path coverage proof | same | KILLED |
| Disable elif condition-expression candidates | same | KILLED |
| Disable elif return-expression candidates | same | KILLED |
| Disable elif candidate priority sorting | same | KILLED |
| Remove single-comparison boundary pinning | `test_native_planner_condition_boundary_requires_pinned_examples` | KILLED |
| Skip chained-comparison boundary guard | same | KILLED |
| Allow chained boundary constant shift when boundaries are pinned | same | KILLED |
| Skip elif-chain boundary check | same | KILLED |
| Disable chained operator candidate generation | same | KILLED |
| Remove ASCII filter from offset proof | `test_hidden_holdout_two_example_width_offset_requires_ascii_proof` | KILLED |
| Relax offset proof from two distinct lengths to one | `test_native_planner_two_example_width_offset_requires_slope_proof` | KILLED |
| Accept base-length or offset expected values | same | KILLED |

## Tracked gate on the exact tip: FAIL (full-cli-tests only)

Ran `PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py` from `.audit-cli-3c9bea3/naroth-cli` on the clean detached checkout at `3c9bea3dd7cf6aa6315d69dc074664fc89e8850e`. The gate exited 1 with `OVERALL: FAIL`, `exit code: 1`. The checkout stayed clean and HEAD stayed exact.

| Gate check | Result |
| --- | --- |
| commit | `3c9bea3dd7cf6aa6315d69dc074664fc89e8850e` |
| full-cli-tests | **FAIL**: 201 tests; exit=1; output tail is the `ctrl-c-repo` PTY chat session (`STATE ready`, prompt `naroth:`) rather than `OK` |
| self-test | PASS: `NAROTH SELF-TEST PASSED` |
| audit-55 | PASS: `pass=0 fixed=55 error=0` |
| real-probe-36 | PASS: `fixed=36 abstain=0 fail=0` |
| generalization-probe-30 | PASS: `fixed=13 abstain=17 fail=0` |
| body-grammar-probe-3 | PASS: `fixed=3 abstain=0 fail=0` |
| conditional-body-probe-3 | PASS: `fixed=3 abstain=0 fail=0` |
| elif-chain-probe-3 | PASS: `fixed=3 abstain=0 fail=0` |
| condition-boundary-probe-6 | PASS: `fixed=3 abstain=3 fail=0` |
| plain-ansi | PASS: `plain_rc=0 plain_clean=True color_rc=0 color_ansi=True help_clean=True chat_clean=True` |
| real-repo-unchanged | PASS: HEAD `3c9bea3dd7cf6aa6315d69dc074664fc89e8850e`, status and diff unchanged |

The gate's `full-cli-tests` failure is the existing full-suite Ctrl+C PTY failure, not a new production-diff failure. An independent full-suite rerun in the disposable copy (`PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest -v tests.test_naroth_cli`) also exited 1 with `Ran 201 tests in 259.560s` and `FAILED (failures=1, errors=1)`: `test_chat_ctrl_c_kills_test_process_group_and_keeps_chat_open` FAIL (the interrupt message assertion after `^C`) and `test_hardening_ctrl_c_restores_repo_and_killed_test_child_reports_leftovers` ERROR (`subprocess.TimeoutExpired` after 20 seconds). Both pass when run focused together in the same copy (`Ran 2 tests ... OK`, rc=0, about 4 seconds). The claim in `collaboration/laptop-coding-cli-condition-boundary-probe.md` that the gate's full CLI tests pass with `201 tests` is therefore **not reproduced** here: the count is 201, but the full suite is not green because of the known Ctrl+C PTY failure. The remaining 10 gate checks match the documented PASS counts exactly, including the new condition-boundary probe `3 fixed / 3 abstain / 0 fail` and elif-chain probe `3 / 0 / 0`.

## Summary of PASS/FAIL claims and new hole

- Holdout N01-N04 abstain with no edit: **PASS**.
- W01-W02 exact `len(text) + 1` / `len(text) - 1`: **PASS**.
- R01-R03 honest abstain or exact fix: **PASS** (all honest abstain; no loops/family 3 shape for R01; no wrong edit).
- O01-O06 unchanged: **PASS**.
- P01-P04 unchanged: **PASS**.
- Four `b5efde1` defects fixed by production code and hidden pinned/edge/negated/chained/string-offset variants: **PASS**.
- Mutation kills: **PASS (15/15)**.
- Tracked gate: **FAIL** only on `full-cli-tests` (existing full-suite Ctrl+C failure); 10/11 checks PASS, including condition-boundary `3/3/0` and elif-chain `3/0/0`.
- New family 3 wrong-edit review: **FAIL** — new hole: elif-chain equality collapse (`if x >= 5:` -> `if x == 5:` / `if x > 5:` -> `if x == 5:`) accepts a wrong edit for swapped threshold order and unreachable `elif` branches when the boundary value is in the tests. The boundary proof allows same-boundary operator changes such as `>=` -> `==`, and the branch-path proof only checks that every branch is visited by some example. No other wrong edits or false abstains were found in the condition, string-offset, or family 3 probes.

## Audit artifact changes

- Added this audit note. No repository test or production file was changed.
