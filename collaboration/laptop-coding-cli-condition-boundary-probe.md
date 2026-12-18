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

## Gate

Wired as `condition-boundary-probe-6` in `naroth-cli/regression_gate.py`.
Final gate: full CLI tests `201 tests` PASS; audit-55 `pass=0 fixed=55
error=0`; real-probe-36 `fixed=36 abstain=0 fail=0`;
generalization-probe-30 `fixed=13 abstain=17 fail=0`; body-grammar-probe-3
`fixed=3 abstain=0 fail=0`; conditional-body-probe-3 `fixed=3 abstain=0
fail=0`; elif-chain-probe-3 `fixed=3 abstain=0 fail=0`;
condition-boundary-probe-6 `fixed=3 abstain=3 fail=0`; plain-ansi PASS;
real-repo-unchanged PASS; `OVERALL: PASS`.
