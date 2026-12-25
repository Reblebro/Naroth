# Independent review: discovery prototype on `work/selfdev-champ`

Reviewed commit: `02218e69f22fa524671a19ccc281ab83079a4c07` (parent `c38375ed6`).
Scope: the prototype claim only. I used a fresh detached copy of the branch and did
not use the tier 1 or tier 2 discovery holdouts. I made no edits to
`work/selfdev-champ` and did not push it.

## 1. Harness score, two fresh runs

Command, run twice from a clean copy of the branch:

```
PYTHONPATH=naroth python3 -B collaboration/run_discovery_prototype.py
```

| Run | Score | Passing repos | Failing repo |
| --- | --- | --- | --- |
| 1 | **4/5** | `shop_total`, `page_order`, `access_level`, `sale_price` | `scores_average` (`planner_failed`) |
| 2 | **4/5** | same four, same strategies | `scores_average` (`planner_failed`) |

Both runs gave identical targets, strategies and results:

- `shop_total` -> `shop/cart.py:line_total`, `example-repair`, baseline failed -> after passed.
- `page_order` -> `paging/pages.py:page_items`, `slice-boundary`, baseline failed -> after passed.
- `access_level` -> `access/levels.py:can_enter`, `comparison-boundary`, baseline failed -> after passed.
- `sale_price` -> `pricing/discount.py:sale_price`, `argument-default`, baseline failed -> after passed.
- `scores_average` -> `grades/stats.py:average_score`, baseline failed, planner `unsupported`, after `not_run`.

## 2. Does the target really come from the failure?

**Yes, in this prototype.** The path is:

1. `run_discovery_task` copies the repo to a temporary directory and runs the
   configured test command before calling the planner.
2. `parse_unittest_failure` parses the first `FAIL`/`ERROR` unittest block.
   `target_candidates` come from non-test traceback frames. The prototype also
   reads the failing test method and tries to extract a literal call example
   from an `assertEqual`, `assertTrue`, `assertFalse` or `assertIs` assertion.
3. `native_planner._find_target_from_failure` matches those traceback functions
   against top-level repository functions, and adds the assertion example's
   function only if it resolves uniquely. If more than one function name
   matches, it refuses.
4. The planner tries an explicit name from the prompt first. With the harness
   prompt `One test fails. Fix the code.`, that explicit lookup finds nothing,
   so the failure context supplies the target.

I found no hidden cheat in the target path:

- No fixture repository name, fixture path, or test name is hardcoded in
  `discovery_prototype.py` or in the `native_planner.py` changes.
- `_is_test_path` uses generic patterns (`test_*.py`, `*_test.py`, `tests/`,
  `test/`), not patterns that fit only these five repos.
- The generic prompt used by the harness contains no function name. On the
  all-pass edge case the same prompt yields no target at all, which is
  consistent with the failure being the source of the target.

An extra independent probe with new names (`hours/window.py:is_open`, same
prompt) parsed the failure and selected `is_open` from the traceback. The
planner then refused that repair because the test evidence was ambiguous
(`==` also passed). That refusal is a separate planning decision; the target
still came from the failure.

## 3. The one hidden cheat risk

**Fixture-shape overfit, not a name cheat.** All five repos use unittest text
output, one directly called top-level function, literal assertions, and mostly
single-return functions. `parse_unittest_failure` only understands unittest
`FAIL`/`ERROR` blocks and `_call_example` only understands a few assertion
forms with literal arguments. It also chooses the assertion nearest the
failing line inside the test method, rather than proving which assertion
failed. On a repo with helper assertions, subtests, pytest output, multiple
calls, or non-literal arguments, the parser can miss the failure or attach the
wrong example. The harness cannot detect that because its own fixtures never
exercise those shapes.

## 4. Why `scores_average` failed

Discovery worked:

- Parsed `ERROR: test_average_of_no_scores_is_zero`.
- Target selected: `grades/stats.py:average_score`.
- Extracted example: `average_score([]) -> 0`.
- `failure_examples = 1`; `repository_examples = 3`.

The failure is at the repair step. `average_score` has two statements
(`total = sum(scores)` then `return total / len(scores)`). The generic
example-repair path calls `_simple_return`, which requires exactly one
`Return` statement, and reports:

> target function is not a simple single-return function

The symbolic fallback also requires a one-parameter single-return function.
There is also no empty-list/zero-division guard repair.

So the worker's claim is **directionally accurate but incomplete**: this is a
repair-strategy gap, not a discovery gap. It is not one missing template; the
generic repair path structurally rejects multi-statement bodies, and no
strategy covers a conditional zero guard.

## 5. All-pass edge case

The original harness has no all-pass fixture. I added one in my own copy:
`calc/ops.py` with `add(a, b)`, one passing test, and the same prompt
`One test fails. Fix the code.`

Result from `run_discovery_task`:

- baseline: `passed` (exit 0, `Ran 1 test ... OK`)
- failure: `None`
- planner: `unsupported` (`could not match an explicit function reference in the task`)
- status: `planner_failed`, exit code 1
- `changed_files: []`, `diff: ""`
- source file bytes unchanged before and after

It changes nothing and does record `tests.baseline.status = "passed"`. It does
**not** clearly say "all tests pass, no change is needed"; it only reports a
generic planner failure. That is an honest no-op but not a clean outcome.

## 6. What this result proves and does not prove

**Proves:** on five small self-built unittest repos with a plain prompt, running
the tests first and parsing the first failing test can select the right target
without a function name in the prompt, and the existing planner can complete four
simple repairs end to end. The 4/5 result repeats identically.

**Does not prove:** a real self-development run on unseen work. The worker built
its own repositories and its own fixture shapes, so this is an experiment on its
own fixtures, not evidence that the method generalizes to independent repos.
The normal CLI path does not call the prototype. It also says nothing about
pytest output, multi-statement repairs, ambiguity, or more than one failing
test. Per instruction, I did not compare it with tier 1 or tier 2 holdouts.

## 7. Should the CLI worker copy this shape?

Copy the shape (run tests before planning, parse the failure, pass target and
failure context to the planner), but treat it as an unproven prototype: add a
clear all-pass no-op result, a broader failure parser, and independent unseen
repos before relying on its score.
