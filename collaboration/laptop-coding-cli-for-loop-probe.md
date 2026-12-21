# Bounded simple for-loop return shape

Base commit: `3c9bea3dd7cf6aa6315d69dc074664fc89e8850e` (`work/laptop-coding-cli`)

## Defects fixed

Grammar family 4 accepts a strict bounded loop body: optional leading
docstring, one accumulator binding, one `for <name> in <iterable>:` loop with
one or two straight-line `Assign` statements that update the same accumulator,
and a final `return` that uses the accumulator. The loop target and
accumulator cannot shadow parameters, the iterable cannot reference the
accumulator, and the return expression cannot leak the loop target. The loop
header iterable is never mutated.

Proof is strict:

1. At least two gathered normal examples are required.
2. Baseline simulation evaluates the binding and iterable for every example.
   At least one example must execute zero iterations and at least one must
   execute one or more iterations. Examples that cannot evaluate the binding or
   iterable, or that cannot provide both iteration counts, are refused.
3. Candidate mutations are one-node and bounded: operator, comparison, boolean,
   unary, name, and integer constant changes, including changes inside call
   arguments. Candidates are ranked like the elif-chain family so the bounded
   step budget reaches operator and boolean repairs first.
4. Each mutated expression site must be observed by the gathered examples.
   Changed comparisons are checked against per-site environment snapshots; the
   metric and both old and new boundaries must be pinned by observed values.
   Chained comparison constant shifts are always refused.
5. Every candidate is verified with `code_gate69.verify_function` on all
   gathered examples. Loop shape proof failures return immediately and never
   fall back to general statement candidates, and the iterable header is never
   rewritten.

## Regression tests

`test_native_planner_for_loop_return_body_repairs_and_abstains` covers:

- Exact values and exact repaired source for a one-statement loop with a
  leading docstring (`total = total - value` to `total = total + value`) and a
  two-statement loop body (`total = total - value` plus `total = total * 2`).
- Single-example refusal with the exact two-example reason.
- All-zero-iterations refusal (`[]` and `()`) and all-nonzero-iterations
  refusal.
- Iterable-only defect (`for value in values[1:]:`) refused without rewriting
  the loop header.
- Pinned loop comparison boundary repair (`value < 0` to `value > 0`) and
  unpinned boundary refusal when zero is never observed.
- Direct boundary proof assertions for pinned chained operator repair and
  refusal of chained constant shift and unpinned single-comparison change.

## For-loop probe

Four unseen real Naroth functions in the embedded `for-loop-probe-4` gate spec
(fixture tests in `probe_generalization_test.py`); F01-F03 are fixed bounded
loop projections and F04 is an honest abstain outside the strict shape.

| ID | Real function | Inputs / expected | New outcome |
| --- | --- | --- | --- |
| F01 | `naroth/naroth_cli/voice.py:_is_code_shaped` | `"" -> False`, `"plain" -> False`, `"a_b" -> True`, `"a1" -> True`, `"a.b" -> True` | fixed, return `and` chain becomes `or` |
| F02 | `naroth/calculation_review.py:statement_bound` | `[] -> 0`, `[1] -> 1`, `[1, 2] -> 2` | fixed, `total - 1` becomes `total + 1` |
| F03 | `naroth/naroth_cli/voice.py:_is_prose_word` | `"" -> False`, `"mom" -> True`, `"dad" -> True`, `"friend" -> True`, `"calculate" -> False`, `"MOM" -> True` | fixed, body `and` becomes `or` |
| F04 | `naroth/behavior.py:unique_pairs` | `[("a", 1), ("b", 2)] -> {"a": 1, "b": 2}` | abstain, no edit |

The fixture source is a bounded loop projection of each real function's tested
behavior. F01 covers dot, underscore, and digit shapes without the camelCase
regex; F02 covers flat non-control statements; F03 covers the tested prose
words through `lower().split()`. F04 keeps the exact real source shape with a
seeded `out[k] = k` defect; tuple loop targets, the duplicate guard, and
subscript assignment are outside family 4, so the planner must abstain rather
than make a wrong edit.

The gate probe checker compares outcome classes, so the new code produces
`3 fixed / 1 abstain / 0 fail`.

## Mutations

All mutations were applied to `naroth/naroth_cli/native_planner.py`, killed by
the listed focused test, and restored:

| Mutation | Killed by |
| --- | --- |
| Skip two-example proof in the for-loop branch | `test_native_planner_for_loop_return_body_repairs_and_abstains` |
| Skip zero-iterations / nonzero-iterations proof | `test_native_planner_for_loop_return_body_repairs_and_abstains` |
| Skip iterable-references-accumulator guard | `test_native_planner_for_loop_return_body_repairs_and_abstains` |
| Allow more than two loop body statements | `test_native_planner_for_loop_return_body_repairs_and_abstains` |
| Allow leaked loop target in return | `test_native_planner_for_loop_return_body_repairs_and_abstains` |
| Drop optional docstring support | `test_native_planner_for_loop_return_body_repairs_and_abstains` |
| Skip loop comparison boundary proof | `test_native_planner_for_loop_return_body_repairs_and_abstains` |
| Add the loop iterable as a mutation site | `test_native_planner_for_loop_return_body_repairs_and_abstains` |

## Holdout alignment

The fetched `work/accuracy-auditor` next-holdout harness (`ea8943`) contains
three `R` cases in `audit_holdouts/laptop_cli_next_holdouts.py`:

- `R01_real_chain_code_row`: if/elif/else chain, outside the loop family; honest
  abstain with no edit.
- `R02_real_loop_unique_pairs`: tuple loop target, duplicate guard, and
  subscript assignment; outside the strict single-Name accumulator shape;
  honest abstain with no edit.
- `R03_real_loop_symlink_component`: while loop and try/except; outside the
  strict for-loop shape; honest abstain with no edit.

A fourth `R` case was not present in the fetched harness. The three available
cases returned `PASS_PENDING` (honest abstain, no edit; fixture baseline failed
and expected source passed) with `SUMMARY: pass=1 pending_abstain=3 fail=0` and
the target checkout unchanged.

## Gate

Wired as `for-loop-probe-4` in `naroth-cli/regression_gate.py`. Final gate:
full-cli-tests `202 tests` PASS; self-test PASS; audit-55 `pass=0 fixed=55
error=0`; real-probe-36 `fixed=36 abstain=0 fail=0`;
generalization-probe-30 `fixed=13 abstain=17 fail=0`; body-grammar-probe-3
`fixed=3 abstain=0 fail=0`; conditional-body-probe-3 `fixed=3 abstain=0
fail=0`; elif-chain-probe-3 `fixed=3 abstain=0 fail=0`;
condition-boundary-probe-6 `fixed=3 abstain=3 fail=0`; for-loop-probe-4
`fixed=3 abstain=1 fail=0`; plain-ansi PASS; real-repo-unchanged PASS;
`OVERALL: PASS`.
