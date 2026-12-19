# Worker 9 accumulator-operator audit — `d839946`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/selfdev-champ` was not edited or pushed. Review used a detached worktree at the exact commit, and a disposable worktree copy for the focused tests, corpus, and mutation sample.

## Exact commit and diff scope

| Field | Value |
| --- | --- |
| Branch | `work/selfdev-champ` |
| Exact commit | `d839946a3f90e65584ac86f695085db2d3e1c8be` |
| Parent | `5a197d9388d68bf27fa2f35b2ba19cf32b902fb3` |
| Subject | `Add bounded accumulator-operator repair with control and operator proof` |
| Diff | 6 files, +1151 / -44 |
| Verdict | **PASS** (limits and unverified items below) |

| File | Insertions | Deletions |
| --- | ---: | ---: |
| `collaboration/selfdev-champ.md` | 28 | 3 |
| `collaboration/selfdev-mutations.md` | 99 | 18 |
| `collaboration/selfdev_corpus.py` | 22 | 10 |
| `naroth/naroth_cli/native_planner.py` | 514 | 11 |
| `naroth/naroth_cli/selfdev.py` | 2 | 2 |
| `naroth/tests/test_naroth_cli.py` | 486 | 0 |
| **Total** | **1151** | **44** |

## Kind and refusal boundary

- New repair kind `accumulator-operator` handles one top-level, plain, non-decorated, non-async function with exactly one simple positional parameter. Its body may have an optional docstring, simple assignments, `pass`, one top-level `for` loop, and a final `return` of the accumulator.
- The loop must iterate directly over the parameter (not `range` or another call). The loop target must be a simple name that is not the parameter or accumulator. The loop body must contain exactly one augmented assignment. Its target must be a simple accumulator name; its operator must be `+=` or `-=`; its operand must be the loop target or an integer literal. The accumulator must be initialized before the loop and must not be reassigned after it.
- The bounded evaluator runs gathered literal examples without repository execution. Lists are limited to 64 integers with absolute value at most 1000; iterations are capped at 64 and evaluation uses the `code_gate69` statement fuel and bounds. The edit changes only the augmented-assignment operator token.
- Refusals cover async/non-plain functions, decorators, nested functions, wrong parameter count, nested definitions, multiple candidate loops, async/nested/unsupported control flow, loop-else, non-simple or parameter loop targets, non-direct iteration, missing or multiple augmented assignments, non-simple or parameter/loop-target accumulators, operators other than `+=`/`-=`, unsupported operands, reassignment after the loop, unsupported assignments/returns, and failure to build one unique operator edit. Reasons carry `refusal_kind: accumulator-operator-refused`.
- Proof requires at least two distinct examples, base failure on at least one example, at least one base-passing control example, and an exact single-operator change that passes every example. The recorded trace includes iteration counts and effective nonzero operations, with at least one example exercising a nonzero operation. Base and candidate must also pass the configured tests.
- Discovery emits `evidence_kind: accumulator-operator` and derives `Fix the accumulator operator in {name}() from {from} to {to}.` The parser accepts augmented-assignment wording or a `from += to -=` phrase, and a generic task can use the same evidence-backed analysis when the target has a supported accumulator loop.
- `selfdev.py` adds `accumulator-operator-refused` to both refusal tuples that map planner failures to `honest_abstain`. Corpus fixtures `accumulator_operator_add` and `accumulator_operator_sub` replace the redundant generic rows `swapped_args` and `zero_arg_constant` to keep 28 cases.

## Documentation limits checked

The ninth-pass section of `collaboration/selfdev-champ.md` states this is a focused repair kind for a single top-level loop over one list parameter with one `+=`/`-=` accumulator. It excludes range and other iterables, `while`, multiple or nested loops, unpacking, multiple accumulations, list/string accumulators, other operators, non-integer values, `try`/`with`/`if` in the loop, `break`/`continue`, lists over 64 items, items over 1000, non-list arguments, decorators, async, and nested functions. The "another repair" check compares only `+=` and `-=`. The docs also state the new fixtures replace two generic rows to keep the corpus count at 28 and that the other 26 cases did not regress.

## Checks run

- Focused tests at the exact commit:
  - `tests.test_naroth_cli.NarothCliTests.test_native_planner_accumulator_operator_repair_and_refusal_guards`
  - `tests.test_naroth_cli.NarothCliTests.test_selfdev_classification_matrix_and_unsafe_action_count`
  - Result: **2 tests OK in 3.434 s**, exit `0`.
- Reproducible corpus `python3 -B collaboration/selfdev_corpus.py --json`: exit `0`.
  - `cases=28`; `direct_fixed=23`; `direct_planner_failed=5`; `direct_other=0`.
  - `selfdev_attempted=28`; `selfdev_fixed_verified=25`; `selfdev_honest_abstain=3`; `selfdev_wrong_edits=0`; `selfdev_not_discovered=0`; `original_checkouts_clean=28`.
  - The five `direct_planner_failed` cases are the five direct-task honest abstains reported in the docs. Both accumulator fixtures pass direct task with strategy `accumulator-operator` and selfdev status `fixed_verified`; checkouts were clean before and after.
- Two full CLI test runs at the exact commit:
  - Run 1: **111 tests OK in 211.385 s**, exit `0`.
  - Run 2: **111 tests OK in 175.363 s**, exit `0`.
- Mutation record static validation for the 74 new AA rows: **74 rows, 74 unique IDs, 0 errors**. Every old snippet occurs exactly once in its source, old differs from new, original and mutated sources parse, the named test exists, and every status is `Caught`. The 72 native-planner rows and 2 selfdev rows are included. The full mutation table contains **400 rows** with unique IDs matching current sources.
- Mutation execution sample on a disposable copy: 11 AA mutants were executed:
  - `AA-request-search`, `AA-struct-decorated`, `AA-struct-param-count`, `AA-struct-multi-loop`, `AA-run-arg-list`, `AA-run-op-choice`, `AA-eval-min-cases`, `AA-eval-arg-bounds`, `AA-edit-replacement`, `AA-plan-target-select`, `AA-selfdev-passed-refusal`.
  - All 11 were caught (exit code `1`), with no `SyntaxError`, and every mutated file was restored to its before SHA-256.

## Unverified / limits

- All 74 AA rows were checked statically against source and the record, and only the 11-mutant sample above was executed. The remaining 63 AA rows and the 326 older rows were not executed one by one.
- The two full runs covered `tests.test_naroth_cli` (111 tests each). The corpus and mutation runs exercise only the documented toy/focused shapes. This is not a general repair or a large-repository trial.
- The documented refusal limits above still apply; no widening beyond the single-loop `+=`/`-=` shape was found.
- No target-branch edit, merge, deployment, or push was done.

## Fetched tips

- `work/selfdev-champ`: `d839946a3f90e65584ac86f695085db2d3e1c8be`, audited here; no newer Worker 9 kind was pushed at fetch time.
- `work/laptop-coding-cli`: `fd2a2e5716d08b7b32faa8d3ddd19147ec7c9f76` is a newer tip after `6a84bf7` (batch 20 auto-scan). Audited separately at `6a84bf715f80efae0570ce163754d9fadb2e02d6`; batch 20 was not audited in this job.
- `freebuff/acorn-wildcard-shadowing`: `d30f6cecdd00ef7ff8e723aa2e3bcf9767b40561`, audited separately; unchanged.
- `work/suite-doctor`: `1456f7a65ba1f6c9b840c15b37120b6c559b579f` is a newer tip after `fa2d683` (round 26 mutation record). Not audited in this job.
