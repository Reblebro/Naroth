# Bounded single-if guard shape and G16/G17/G21/G24/G29 analysis

Base commit: `5beb0812764b9c44457c7ae8a29cb1deb22e0bfd` (`work/laptop-coding-cli`)

## Refused generalization cases (G16, G17, G21, G24, G29)

The five `no safe candidate expression matched` abstains are not missing
simple one-node forms. Each refused function is a small body, but each needs
library, helper, regex, aggregate, or string-format semantics outside the
bounded evaluator, and none has two gathered real examples to pin any change.

| ID | Real function and seeded defect | Real fix needs | Why still a safe abstain |
| --- | --- | --- | --- |
| G16 | `acorn.canonical`: `json.dumps(obj, sort_keys=True, ensure_ascii=True)` | Add keyword `separators=(",", ":")` to the `json.dumps` call | Keyword-call semantics for `json.dumps` are outside the evaluator and the probe gathers one example, below the two-example proof floor |
| G17 | `acorn.digest`: `hashlib.md5(...).hexdigest()` | Change attribute `md5` to `sha256` | `hashlib` and `.encode("utf-8")`/`.hexdigest()` method semantics are unsupported; one gathered example |
| G21 | `theme._visible_len`: `_display_width(str(text))` | Wrap the argument as `strip_ansi(str(text))` | Sibling helper `strip_ansi` uses a compiled regex `_SGR.sub`; helper semantics and one gathered example are outside the safe candidate set |
| G24 | `theme._display_width`: `len(text)` | `sum(_char_width(char) for char in text)` | Requires a generator aggregate and helper call semantics; one gathered example does not pin the rewrite |
| G29 | `selfdev_supervisor97.day`: `strftime("%Y/%m/%d")` | Change string format to `"%Y-%m-%d"` | `datetime.fromtimestamp(...).strftime` semantics and format-string behavior are unsupported; one gathered example |

Extending one-node candidates for simple binary arithmetic on names and
constants, unary minus, `len(name)`, simple indexing/slicing, or attribute-free
calls of already-allowed keys would not fix any of the five: each real fix
still needs unsupported library/helper/method behavior and still cannot pass
the two-real-example rule. No candidate-form extension was added. Boundary and
slope proof rules are unchanged.

## Single-if guard shape (family 5)

Grammar family 5 accepts an optional leading docstring followed by exactly two
statements:

- a single `if <condition>:` with no `else` and exactly one body statement,
  either `return <expression>` or a simple `raise <Call>(...)` with no cause;
- a final `return <expression>`.

The condition and return expressions must stay inside the bounded function
grammar. The shape is detected only after the straight-line, conditional,
elif-chain, and for-loop shapes fail.

Proof is strict:

1. At least two gathered normal examples are required.
2. For the `raise` variant, at least one gathered `assertRaises` example is
   required.
3. Condition candidates are limited to removing a root `not`, one-node
   condition mutations, and wrapping the root condition in `not`. Each
   condition candidate must pass the unchanged `_condition_boundary_proven`
   check over the gathered normal and raise cases, and its evaluated outcomes
   over those cases must include both `True` and `False`.
4. Return-expression mutations run only when branch coverage is pinned:
   - `if-return` requires the original condition to evaluate to both `True`
     and `False` across normal examples, so both return sites are observed;
   - `if-raise` requires the original condition to evaluate to `False` on
     every normal example, so the final return expression is observed before
     verification; gathered raise examples still pin the raise path.
5. Every candidate is verified with `code_gate69.verify_function` on all
   gathered normal and raise cases. When the guard proof passes, guard
   candidates are used exclusively and never fall back to generic statement
   candidates. When the guard proof fails, the planner falls back to the
   pre-existing generic statement candidates (keeping existing single-example
   type-guard repairs intact); if those find no verified candidate, the exact
   guard proof reason is returned.

## Regression tests

`test_native_planner_single_if_guard_body_repairs_and_abstains` covers:

- Exact values and exact repaired source for an `if-return` guard with a
  leading docstring and root `not` removal (`if not value.endswith('/')` to
  `if value.endswith('/')`).
- Exact repaired source for an `if-return` return-expression defect
  (`value[:-2]` to `value[:-1]`).
- Exact values and exact repaired source for an `if-raise` chained boundary
  repair (`1 <= limit < 200` to `1 <= limit <= 200`).
- Exact values and exact repaired source for an `if-raise` return-expression
  repair (`return limit - 2` to `return limit + 2`).
- Single-example refusal with the exact two-example reason.
- `if-raise` refusal when no raise example is gathered, with the exact
  missing-raise reason.
- Uncovered condition-branch refusal (`no safe function-body candidate
  matched`) with no edit and clean repository status.
- Branch-coverage refusal for a comparison rewrite that would not cover both
  outcomes, including no generic statement fallback.
- Direct shape assertions rejecting `else`, extra statements, and non-guard
  bodies; direct boundary/outcome assertions for unpinned condition constants,
  root `not` wrapping, and `if-raise` return coverage.

## Single-if-guard probe

Four cases in the embedded `single-if-guard-probe-4` gate spec use unseen real
Naroth functions (fixture tests in `probe_guard_test.py`). S01-S03 are fixed;
S04 is an honest abstain on a one-normal-example boundary.

| ID | Real function | Inputs / expected | New outcome |
| --- | --- | --- | --- |
| S01 | `naroth/atlas.py:bound` | `1 -> 1`, `200 -> 200`, raises on `0` and `201` | fixed, `< 200` becomes `<= 200` |
| S02 | `naroth/naroth_cli/voice.py:_split_task_prefixes` | `"please fix it" -> ("please ", "fix it")`, `"please test now" -> ("please ", "test now")`, `"fix the bug" -> ("", "fix the bug")` | fixed, root `not` removed from `value.startswith('please ')` |
| S03 | `naroth/seth_code91.py:prefix_value` | `"dir/" -> "dir"`, `"nested/dir/" -> "nested/dir"`, `"file" -> "file"` | fixed, root `not` removed from `s.endswith("/")` |
| S04 | `naroth/seth_code91.py:prefix_value` | `"dir/" -> "dir"` | abstain, one normal example cannot pin the guarded root `not` change |

S01 uses the real `bound` function with its chained comparison condition.
S02 is a bounded projection of the real `_split_task_prefixes` function: its
polite-prefix path matches the real function on all three inputs, while the real regex loop is outside the bounded grammar. S03 is a bounded projection of
the real `prefix_value` function; the projected `endswith`/slice form matches
the real function's outputs on those three inputs. S04 reuses the S03 function
with only one normal example to exercise the two-example refusal in the gate.

The fixture source for each case seeds the listed defect before the planner
runs. The gate probe checker compares outcome classes, so the new code produces
`3 fixed / 1 abstain / 0 fail`.

## Mutations

All mutations were applied to `naroth/naroth_cli/native_planner.py`, killed by
the focused test above, and restored:

| Mutation | Rule removed | Killed by |
| --- | --- | --- |
| `single-guard-no-else` | Reject `else` on the guarded `if` | `test_native_planner_single_if_guard_body_repairs_and_abstains` |
| `single-guard-two-statements` | Require exactly two body statements | Same test |
| `single-guard-two-normal-examples` | Require two gathered normal examples | Same test |
| `single-guard-raise-example` | Require a gathered raise example for `if-raise` | Same test |
| `single-guard-condition-boundary` | Require unchanged condition boundary proof | Same test |
| `single-guard-condition-coverage` | Require candidate condition outcomes `{True, False}` | Same test |
| `single-guard-root-not-removal` | Generate root `not` removal condition candidate | Same test |
| `single-guard-root-not-wrap` | Generate root `not` wrapping condition candidate | Same test |
| `single-guard-return-coverage` | Require both original condition outcomes before `if-return` return mutations | Same test |
| `single-guard-raise-return-proof` | Require original normal condition `{False}` before `if-raise` return mutations | Same test |
| `single-guard-no-generic-fallback` | Re-enable generic statement fallback after a passing guard proof | Same test |

Result: `11 / 11` mutants killed.

## Gate

Wired as `single-if-guard-probe-4` in `naroth-cli/regression_gate.py`. Final
gate (run from `naroth-cli/` at base commit
`5beb0812764b9c44457c7ae8a29cb1deb22e0bfd`):

```
NAROTH CLI REGRESSION GATE
commit: 5beb0812764b9c44457c7ae8a29cb1deb22e0bfd
PASS full-cli-tests: 203 tests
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
PASS real-repo-unchanged: HEAD 5beb0812764b9c44457c7ae8a29cb1deb22e0bfd, status and diff unchanged
OVERALL: PASS
exit code: 0
```
