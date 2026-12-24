# Worker 9 boolean-operator audit — `981ada5`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. No target branch was edited, merged, or pushed. Target work was done in a fresh detached worktree at the exact commit and in a disposable archive copy for tests and mutants.

## Verdict

| Branch | Exact commit | Parent | Diff scope | Verdict |
| --- | --- | --- | --- | --- |
| `work/selfdev-champ` | `981ada50ee45c1084e03f861485e9ed8a8222d83` | `67d27f69f25320c0ceb0d8d09e34d957594960fa` | 6 files, +1198/-67 | **PASS** |
| `work/suite-doctor` | No new commit | Tip `c53446cca4cbede1767ab11036e50c5a3ff0754c` | — | No new commit after `c53446c` to audit |
| `work/laptop-coding-cli` | No new commit | Tip `03241f2b45d5078a89e3e7982a45141d24674b85` | — | No new commit after `03241f2` to audit |

Worker 6 round 23 and CLI batch 17 are not pushed. Only Worker 9's boolean-operator commit was new and audited.

## Diff scope — `981ada50ee45c1084e03f861485e9ed8a8222d83`

Subject: `Add bounded boolean-operator repair with branch proof`. It is the only commit after parent `67d27f6…`.

| File | Insertions | Deletions |
| --- | ---: | ---: |
| `collaboration/selfdev-champ.md` | 39 | 12 |
| `collaboration/selfdev-mutations.md` | 98 | 23 |
| `collaboration/selfdev_corpus.py` | 13 | 1 |
| `naroth/naroth_cli/native_planner.py` | 631 | 28 |
| `naroth/naroth_cli/selfdev.py` | 2 | 2 |
| `naroth/tests/test_naroth_cli.py` | 415 | 1 |
| **Total** | **1198** | **67** |

## Handled shape and refusal boundary

### Handled shape

- **Request trigger.** `_boolean_operator_request` uses a bounded regex: boolean wording (`boolean`, `bool`, `logical`) or an explicit `and`/`or` replacement phrase. Ordinary tasks that contain the word `and` are not treated as boolean-operator requests.
- **Target function.** A unique top-level, plain `FunctionDef`, not decorated or async, with simple positional parameters. `_simple_params` rejects positional-only, keyword-only, `*args`, `**kwargs`, defaults, and keyword defaults. Nested functions, classes, lambdas, and comprehensions are refused as nested definitions.
- **One boolean operator.** After scoped walking, the function has exactly one `BoolOp`, with exactly two values and operator `and` or `or`. The `BoolOp` must be the direct value of a `return`, or the direct test of a single `if` or `while`. Nested or mixed boolean expressions, chained boolean expressions, negated expressions, `is`/`is not`/`in`/`not in` comparisons, and chained comparisons are refused.
- **Body shape.** Simple assignments with one `Name` target, augmented assignments with a `Name` target and an allowed bounded arithmetic operator, returns, `pass`, and string docstring/expression statements are supported. `for`, `async for`, `try`, `with`, `async with`, `raise`, `assert`, `match`, imports, `delete`, `global`, `nonlocal`, `break`, `continue`, nested control flow, and `while ... else` are refused.
- **Bounded evaluation.** The evaluator runs only gathered literal examples, uses `code_gate69.MAX_FUEL`, and caps loops at 64 iterations. Each evaluated boolean operand must have type `bool`. Base tests must fail on at least one example, and switching only the one operator to its alternative must pass every example. The alternative must exercise both true and false outcomes. For the `return` kind, the true/false outcome check also uses the gathered expected values; because `code_gate69.exact` is type-sensitive and the alternative must match every example, this is equivalent for passing boolean examples.
- **Other-repair guard.** `_boolean_other_repairs` checks whether a comparison, arithmetic, or constant operand change could also pass the examples. If so, it refuses.
- **Edit and integration.** `_boolean_operator_edit` replaces only the operator word inside the `BoolOp` segment and rebuilds the function. Plan strategy is `boolean-operator`; evidence includes kind, from/to, branch flags, and verification. Discovery emits `evidence_kind: boolean-operator` and the task wording. Refusals carry `refusal_kind: boolean-operator-refused`, which `selfdev._classify` maps to `honest_abstain`.

### Refusal boundary

Refusal reasons present in code and focused tests cover: nested target or nested definitions; nested control flow or return boolean inside control; while-else; nested or mixed boolean expressions; chained boolean expressions; negated boolean expressions; `is`/`in` comparisons; chained comparisons; more than one boolean operator or control structure; several functions from explicit task names or evidence; another comparison/arithmetic/constant operand repair could also work; base tests already pass; tests do not pass with exactly one boolean-operator change; tests do not pin both true and false outcomes; boolean operands are not booleans; no examples or conflicting examples; decorated, async, redefined, or nested targets; and no single boolean operator in the target.

The report's stated limits match the code: no `for`/`try`/`with`, nested definitions or nested control flow, mixed/chained/negated boolean expressions, `is`/`in` comparisons, non-boolean operands, decorators, or async. The report's note that the other-repair guard does not check simpler parameter-projection or builtin-wrapper rewrites also matches the `Compare`/`BinOp`/`Constant` filter in `_boolean_other_repairs`.

Two wording nuances, not failures: "operands must evaluate to real booleans" is enforced for operands actually evaluated by the bounded short-circuit evaluator, not by static annotation checking of short-circuited operands. The report states that one redundant nested-target guard mutant was not exercised and was omitted; the record has 75 boolean-operator rows and all 75 were checked, but an omitted mutant has no row to verify.

## Checks run at the exact commit

- `./bin/naroth self-test` in the disposable copy: exit 0.
- Focused tests:
  - `tests.test_naroth_cli.NarothCliTests.test_native_planner_boolean_operator_repair_and_refusal_guards`
  - `tests.test_naroth_cli.NarothCliTests.test_selfdev_classification_matrix_and_unsafe_action_count`
  - Result: **2 tests OK in 4.800 s**.
- Self-development modules: `test_self_develop96`, `test_self_evolve97`, `test_selfdev_rollback96`, `test_selfdev_supervisor97`: **27 tests OK in 5.421 s**.
- Full `python3 -B -m unittest -q tests.test_naroth_cli` twice in the exact disposable copy:
  - Run 1: **109 tests OK in 103.250 s**, `exit 0`.
  - Run 2: **109 tests OK in 112.640 s**, `exit 0`.
  - This matches the report's "two consecutive full runs passed 109 tests each" claim.
- Reproducible corpus `python3 -B collaboration/selfdev_corpus.py --json`: exit 0 and counts match the report:
  - `cases=28`
  - `direct_fixed=23`, `direct_planner_failed=5`, `direct_other=0`
  - `selfdev_attempted=28`, `selfdev_fixed_verified=25`, `selfdev_honest_abstain=3`, `selfdev_wrong_edits=0`, `selfdev_not_discovered=0`
  - `original_checkouts_clean=28`
- Mutation record static validation: **265 rows, 265 unique IDs, 0 errors**. Every row's old text occurs exactly once at the stated committed source, old differs from new, the mutated source compiles, and the result is `Caught`. The boolean-operator section has **75 rows, 75 unique IDs**, all `Caught`.
- Mutation sample on the disposable copy: **13/13 killed** with `rc=1`, assertion failures (`FAILED (failures=1)`), no syntax errors, and every restored file matched its before SHA-256. The disposable copy's `git status` was clean afterward.
  - Sample IDs: `B-request-false`, `B-target-async`, `B-struct-isin`, `B-struct-negated`, `B-struct-chained-bool`, `B-struct-mixed`, `B-eval-and`, `B-eval-branch`, `B-eval-others`, `B-edit-newseg`, `B-plan-edit-block`, `B-discover-accepted`, `B-selfdev-first-tuple`.

## Unverified / limits

- Only 13 of the 75 boolean-operator mutants were executed; the full 265-row record was checked statically, not executed row by row.
- The broad `unittest discover -s tests` was not run because it needs PyTorch and external `ART` fixtures, as documented by Worker 9. The exact `tests.test_naroth_cli`, self-development modules, corpus, focused tests, and `self-test` gate were run.
- Boolean-operator repair was tested on disposable toy fixtures and focused tests, not large real repositories.
- The claim that one extra redundant nested-target guard mutant was omitted cannot be verified from the record because no row exists for it.
- Worker 6 and the CLI had no new commits, so no new Worker 6 or CLI commit audit was done in this job.
