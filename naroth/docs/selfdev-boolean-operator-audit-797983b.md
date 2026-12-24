# Self-dev boolean-operator audit — `797983b`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/selfdev-champ` was not edited or pushed. Review used a detached worktree at the exact commit; the holdout and corpus created disposable toy repositories.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/selfdev-champ` |
| Exact audited commit | `797983b81fc990c3cc9fee6f09da551c1e7b91ba` |
| Parent | `e17cad9bc4e6b306a02811d2e1f8510e28859dd6` (membership-negation) |
| Subject | `Extend boolean-operator with assert and refusal guards` |
| Diff | 5 files, +749 / -48 (`collaboration/selfdev-champ.md`, `collaboration/selfdev-mutations.md`, `collaboration/selfdev_corpus.py`, `naroth/naroth_cli/native_planner.py`, `naroth/tests/test_naroth_cli.py`) |
| Verdict | **PASS** — boolean-operator repairs work for return/if/assert, new refusal guards report `boolean-operator-refused` and honest abstain, tracked request files are discovered, and the 152-case corpus and 34 `BO-*` rows match the claims |

## Holdout and results

The holdout was written before opening the target and baselined on the parent `e17cad9`. Its first 10 checks (return `or`→`and`, return `and`→`or`, `if` `or`→`and`, plus multiple/chained/nested/base-pass refusals) passed **10/10 on the parent and 10/10 on the target**. After reading the new target claims, it was extended with assert repairs, newer refusal guards, and tracked request-file discovery; the extended target result is **24/24 PASS**.

- **Repairs (5 cases):** `boolean_operator_or_to_and`, `boolean_operator_and_to_or`, `boolean_operator_if_or_to_and`, `boolean_operator_assert_or_to_and`, and `boolean_operator_assert_comparison_or_to_and`. Each plan uses status `planned`, strategy `boolean-operator`, evidence kind `boolean-operator`, changes only the single `and`/`or` operator, keeps arguments and return annotations unchanged, and passes `selfdev` with `fixed_verified=1`, `wrong_edits=0`, `not_reproduced=0`, and original unchanged.
- **Refusals (12 cases):** multiple boolean operators, chained boolean expression, nested return inside control, base-passing tests, `not` around a join, call in the condition, same `if`/`else` branches, same fallthrough branches, constant operands (`True and True`), constant-false side (`a or False`), evidence that does not distinguish branches, and non-plain operand `(a + b) and b`. Each returns `unsupported` with `refusal_kind: boolean-operator-refused`, no edit, summary starting `Naroth native planner cannot plan this task yet:`, and `honest_abstain` classification for both passed and failed baseline inputs.
- **Tracked request files (2 cases):** a tracked `TASK.md` with the exact boolean request for `check()` is discovered with `evidence_kind: boolean-operator`, no refusal, exact task text, and plans with `boolean-operator`. A tracked request for same-behavior branches is discovered with `evidence_kind: boolean-operator` and `refusal_kind: boolean-operator-refused`; the real selfdev loop reports `discovered=1`, `attempted=1`, `fixed_verified=0`, `honest_abstain=1`, `wrong_edits=0`, `not_reproduced=0`, and original unchanged.
- On the parent worktree, the extended holdout reports **18 PASS / 4 FAIL**: the two assert repairs are not planned on the parent, and the two tracked request files are not discovered there.

## Corpus and mutation checks

Full runner `python3 collaboration/selfdev_corpus.py --json` on the target worktree:

| Measure | Observed | Documented |
| --- | ---: | ---: |
| Cases | 152 | 152 |
| Direct fixed verified | 77 | 77 |
| Direct planner failed (honest abstain) | 75 | 75 |
| Direct other | 0 | 0 |
| Self-dev attempted | 152 | 152 |
| Self-dev fixed verified | 79 | 79 |
| Self-dev honest abstain | 73 | 73 |
| Self-dev wrong edits | 0 | 0 |
| Self-dev not discovered | 0 | 0 |
| Original checkouts clean | 152 / 152 | 152 / 152 |

All 152 rows had empty stderr and both direct and selfdev original checkouts clean. All 12 `boolean_operator*` rows matched expectations: 5 repairs (`boolean_operator_return`, `boolean_operator_if`, `boolean_operator_assert`, `boolean_operator_assert_comparison`, `boolean_operator_while`) passed directly and were `fixed_verified` by selfdev with strategy `boolean-operator`; 7 refusal rows (`boolean_operator_nested_refusal`, `boolean_operator_not_refusal`, `boolean_operator_call_refusal`, `boolean_operator_same_branches_refusal`, `boolean_operator_constants_refusal`, `boolean_operator_false_side_refusal`, `boolean_operator_evidence_refusal`) were direct `planner_failed` with no strategy and selfdev `honest_abstain` with receipts `evidence_kind=boolean-operator`, `refusal_kind=boolean-operator-refused`, both original checkouts clean.

Static validation of `collaboration/selfdev-mutations.md` (newline decoding only, matching the record encoding):

- **895 data rows**, 0 malformed rows, 895 unique IDs, no duplicates.
- **34 `BO-*` rows**, 34 unique IDs. All 895 rows are marked `Caught`.
- Every old snippet matches its source exactly once (895/895).
- Every mutated Python file parses with `ast.parse` (895/895).
- **0 problems.** This checks record shape and mutation syntax; it does not execute the mutants.

## Checks run

- Extended independent holdout target: **checked=24 pass=24 fail=0**, exit `0`; parent baseline: 22 checks, 18 PASS / 4 FAIL, exit `1`.
- Focused two boolean-operator tests (`test_native_planner_boolean_operator_repair_and_refusal_guards`, `test_native_planner_boolean_operator_assert_and_refusal_guards`): **2 tests OK in 12.536 s**, exit `0`.
- Full `python3 -B -m unittest -q tests.test_naroth_cli`: **120 tests OK in 297.650 s**, exit `0`.
- `./bin/naroth self-test`: **NAROTH SELF-TEST PASSED**, exit `0`.
- Full corpus run: counts above, exit `0`; generated JSON showed 152 rows, no stderr, all original checkouts clean.
- `python3 -B -m py_compile naroth_cli/native_planner.py`: exit `0`.
- `git diff --check HEAD^ HEAD`: OK.
- Static mutation validation script: output `data_rows 895`, `bad_shape_rows 0`, `unique_ids 895`, `bo_rows 34 bo_unique 34`, `old_snippet_match_once 895`, `mutated_python_parse_ok 895 of 895`, `problems 0`, exit `0`.
- Target worktree was not edited by the audit; disposable repositories lived under `/tmp`.

## Not rerun / could not verify

- None of the 895 mutants were executed; only static row, snippet-match, and mutation-syntax checks were run. The recorded 895-mutant caught result is not independently reproduced.
- The recorded self-dev 27/27 test suite was not independently reproduced as a separate command; this audit ran the focused two boolean-operator tests, the full 120-test CLI module, self-test, and full 152-case corpus.
- The full Naroth repository discovery suite was not run.
- Large real repositories, Docker isolation, real sudo, exhaustive refusal shapes, and real interactive TTY/laptop timing were not tested; all planner and corpus evidence used disposable toy repositories and literal tests, and the target's own docs leave large-repo reliability unverified.
- No target-branch edit, merge, or push was done.
