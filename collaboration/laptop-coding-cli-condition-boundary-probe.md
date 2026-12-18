# Condition boundary and string-length offset fixes

Base commit: `74db5b0` (`work/laptop-coding-cli`)

## Defects fixed

1. **Two-example conditional boundary.** `_conditional_candidates` now checks
   `_condition_boundary_proven` for every condition edit. A changed single
   comparison must keep the same parameter metric and every old/new boundary
   value must be pinned by a gathered example at that boundary or by two
   examples whose metric values differ by one step. Unsupported comparison
   shapes are refused. This rejects the `is_negative(-1) == True`,
   `is_negative(1) == False` edit from `if x > 0:` to `if x <= 0:`; adding
   `is_negative(0) == False` pins the boundary and accepts `if x < 0:`.
2. **Negated conditional boundary.** The same boundary proof applies inside
   `not (...)`. With tests at `1` and `-1`, the edit from `if not (x < 0):` to
   `if not x >= 0:` is refused. Adding the boundary case `is_positive(0) ==
   False` accepts `if not x > 0:`.
3. **Chained comparison boundary.** Chained comparison condition rewrites now
   require unchanged boundary constants and every boundary value pinned by an
   example. Boundary constant shifts such as `0 <= x < 10` to `1 <= x < 10`
   are refused even when both `0` and `1` are gathered, because integer-only
   examples cannot pin the strictness shift between them. Operator-only
   changes with pinned boundaries are generated as one-node candidates and
   accepted, for example `0 <= x < 10` to `0 < x < 10` with examples at `0`,
   `1`, and `10`. The same checks run for `elif` chain conditions.
4. **String-length offset proof.** `_wrap_offset_proven` now requires at
   least two plain-ASCII string examples where `expected == len(value) +
   offset`, with at least two distinct string lengths (slope 1 proven).
   `width("a") == 2`, `width("bb") == 3` accepts `return len(text) + 1`;
   `width("a") == 0`, `width("bb") == 1` accepts `return len(text) - 1`.
   Constant expected values, duplicate-only string lengths, and the H11 CJK
   examples `"界"` and `"界a"` are refused.
5. **Range-to-equality boundary.** `_condition_boundary_proven` now refuses
   changing a range comparison (`<`, `<=`, `>`, `>=`) to an equality comparison
   (`==`, `!=`), or the reverse, unless the metric and boundary are unchanged
   and an adjacent neighbor value is pinned by the gathered examples. For
   `>`/`>=` at boundary `b`, the neighbor is `b + 1`; for `<`/`<=` at boundary
   `b`, the neighbor is `b - 1`. Chained comparisons apply the same rule per
   operator. This refuses `if x >= 5:` to `if x == 5:` for an elif-chain band
   with examples `0, 5, 10` (no `6`), and refuses `if x > 5:` to `if x == 5:`
   without the neighbor. With neighbor `6` present, the boundary proof allows
   the comparison change, and full verification still rejects it when the
   expected value at `6` does not match equality. A genuine equality repair
   such as `if x > 5:` to `if x == 5:` is accepted when examples `0, 5, 6`
   pin the equality result.

## Regression tests

- `test_native_planner_condition_boundary_requires_pinned_examples`: exact
  refusal outcomes without edits for the simple, negated, chained, and
  elif-chain unpinned boundaries; exact repaired source for the pinned
  simple (`if x < 0:`), negated (`if not x > 0:`), chained (`if 0 < x < 10:`),
  and elif-chain (`if x < 0:`) cases; direct boundary-proof assertions for
  chained constant shift and operator-only repair.
- `test_native_planner_two_example_width_offset_requires_slope_proof`: exact
  repaired sources for `+1` and `-1`; exact refusal for constant expected
  values; direct offset-proof assertions for distinct lengths, duplicate
  lengths, constant expected values, and CJK strings.
- `test_native_planner_range_to_equality_requires_neighbor_examples`:
  direct boundary-proof assertions for `>=`, `>`, `<=`, and `<` to `==`
  without and with the adjacent neighbor; refusal of a shifted equality
  boundary `x >= 5` to `x == 6`; refusal and neighbor-pinned acceptance for
  the chained `0 <= x < 10` to `0 == x < 10` case; full-planner refusal with
  no edit for the `band` elif chain on examples `0, 5, 10` and for the
  `if x > 5:` variant; full-planner refusal with neighbor `6` present when
  verification rejects the equality result; and acceptance of
  `exact_five` (`if x > 5:` to `if x == 5:`) when neighbor `6` pins it.
- Existing `test_hidden_holdout_two_example_width_offset_requires_ascii_proof`
  remains unchanged and still refuses the two-example CJK width case.

## Condition-boundary probe

Six synthetic fixture cases in `probe_condition_boundary.py`:

| ID | Case | Inputs / expected | Base `74db5b0` outcome | New outcome |
| --- | --- | --- | --- | --- |
| E01 | `is_negative`, pinned simple boundary | `-1 -> True`, `0 -> False` | fixed, `if x < 0:` | fixed, `if x < 0:` |
| E02 | `is_negative`, unpinned simple boundary | `-1 -> True`, `1 -> False` | fixed wrongly, `if x <= 0:` | abstain |
| E03 | `is_positive`, pinned negated boundary | `1 -> True`, `0 -> False` | fixed, `if not x > 0:` | fixed, `if not x > 0:` |
| E04 | `is_positive`, unpinned negated boundary | `1 -> True`, `-1 -> False` | fixed wrongly, `if not x >= 0:` | abstain |
| E05 | `in_window`, pinned chained operator repair | `0 -> 0`, `1 -> 1`, `5 -> 1`, `10 -> 0` | fixed wrongly, `if 1 <= x < 10:` | fixed, `if 0 < x < 10:` |
| E06 | `in_window`, unpinned chained boundary | `0 -> 0`, `5 -> 1` | fixed wrongly, `if 1 <= x < 10:` | abstain |

The gate probe checker only compares outcome classes, so baseline `74db5b0`
counts as `6 fixed / 0 abstain / 0 fail` and fails expected outcomes because
E02, E04, and E06 are unexpectedly fixed. New code produces
`3 fixed / 3 abstain / 0 fail`. Exact repaired source is pinned by the
regression tests.

## Audit follow-up: chained lower-bound operand direction

The `03852f3` audit found that chained lower bounds with the parameter on the
right (`0 <= x`, `5 <= x`) used the neighbor direction for the left-operand
operator. Equality edits passed when the inside neighbor `+1` was missing but
the outside neighbor `-1` was present. `_range_equality_neighbor_pinned` and
`_range_equality_transition_proven` now take `metric_on_left`, and
`_condition_boundary_proven` passes the operand side for single and chained
comparisons. Both operand orders and both bounds are covered, including the
symmetric `10 >= x >= 0` form. See
[laptop-coding-cli-equality-neighbor-probe.md](laptop-coding-cli-equality-neighbor-probe.md)
and gate probe `equality-neighbor-probe-5`. The existing chained direct
regression case now uses `2` instead of `1` as the unpinned bad-case value
because `1` is the correct `+1` neighbor for `0 <= x`. The two new regression
tests cover single and chained proof directions and full disposable CLI edits
for `0 <= x <= 10 -> 0 <= x < 10`, `5 <= x <= 10 -> 5 <= x < 10`, and
`10 >= x >= 0 -> 10 >= x > 0`. All 6 new mutants were killed.

## Mutations

All mutations were applied to `naroth/naroth_cli/native_planner.py`, killed by
the listed focused test, and restored:

| Mutation | Killed by |
| --- | --- |
| Remove single-comparison boundary pinning | `test_native_planner_condition_boundary_requires_pinned_examples` |
| Skip chained-comparison boundary guard | `test_native_planner_condition_boundary_requires_pinned_examples` |
| Allow chained boundary constant shift when both boundaries are pinned | `test_native_planner_condition_boundary_requires_pinned_examples` |
| Skip elif-chain boundary check | `test_native_planner_condition_boundary_requires_pinned_examples` |
| Disable chained operator candidate generation | `test_native_planner_condition_boundary_requires_pinned_examples` |
| Remove ASCII filter from offset proof | `test_hidden_holdout_two_example_width_offset_requires_ascii_proof` |
| Relax offset proof from two distinct lengths to one | `test_native_planner_two_example_width_offset_requires_slope_proof` |
| Accept base-length or offset expected values | `test_native_planner_two_example_width_offset_requires_slope_proof` |
| Disable range-to-equality transition proof | `test_native_planner_range_to_equality_requires_neighbor_examples` |
| Require neighbor to equal the boundary instead of adjacent value | Same test |
| Skip neighbor requirement for `>` equality transitions | Same test |
| Use the wrong neighbor direction for `<=`/`<` equality transitions | Same test |
| Skip chained comparison neighbor check | Same test |
| Skip single comparison neighbor check | Same test |

Result: `14 / 14` total boundary mutants killed (8 earlier + 6 new).

## Ctrl+C full-suite test stabilization

The two Ctrl+C tests failed when the test runner inherited an ignored SIGINT
(for example when launched as a background shell job). The PTY child and the
`subprocess.Popen` CLI children inherited the ignored signal across exec, so
Ctrl+C bytes or `send_signal(SIGINT)` did not interrupt the CLI. The PTY child
in `test_chat_ctrl_c_kills_test_process_group_and_keeps_chat_open` now resets
`SIGINT` to `SIG_DFL` before exec, and both CLI `Popen` children in
`test_hardening_ctrl_c_restores_repo_and_killed_child_reports_leftovers` use a
`preexec_fn` that resets `SIGINT` to `SIG_DFL`. No assertions were weakened or
skipped.

Two consecutive full `tests.test_naroth_cli` runs both passed: `204 tests`
OK in 113.867s and `204 tests` OK in 113.465s.

## Gate

Wired as `condition-boundary-probe-6` in `naroth-cli/regression_gate.py`.
Final gate (run from `naroth-cli/` at base commit
`31bc6219a0e7dc586e1b372b38faad624e20e226`):

```
NAROTH CLI REGRESSION GATE
commit: 31bc6219a0e7dc586e1b372b38faad624e20e226
PASS full-cli-tests: 204 tests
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
PASS plain-ansi: plain_rc=0 plain_clean=True color_rc=0 color_ansi=True help_clean=True chat_clean=True
PASS real-repo-unchanged: HEAD 31bc6219a0e7dc586e1b372b38faad624e20e226, status and diff unchanged
OVERALL: PASS
exit code: 0
```

