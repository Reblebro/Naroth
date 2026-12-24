# Self-dev comparison-boundary audit — `a67299b`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/selfdev-champ` was not edited or pushed. Review used a detached worktree at the exact commit; the holdout and corpus created disposable toy repositories.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/selfdev-champ` |
| Exact audited commit | `a67299b5e0897da521fcb9efa5e63727c273e67b` |
| Parent | `797983b81fc990c3cc9fee6f09da551c1e7b91ba` (boolean-operator) |
| Subject | `Extend comparison-boundary with assert and operand guards` |
| Diff | 5 files, +837 / -59 (`collaboration/selfdev-champ.md`, `collaboration/selfdev-mutations.md`, `collaboration/selfdev_corpus.py`, `naroth/naroth_cli/native_planner.py`, `naroth/tests/test_naroth_cli.py`) |
| Verdict | **PASS** — comparison-boundary repairs and refusal guards work for the extended shapes, the 165-case corpus matches the documented counts, and 102 `CB-*` mutation rows are unique and source-valid. One non-behavioral record defect is noted: 17 targeted-test cells name a nonexistent method, including 4 `CB-*` rows. |

## Holdout and results

The holdout was written before opening the target and baselined on the parent `797983b`. On the parent baseline it first exposed 2 fixture errors in the audit judge (both fixed to the three-example boundary pattern), then **20/20 PASS** on the parent. After reading the target docs and diff, it was extended with assert, `while`, `len(name)`, `int(...)` cast, and `abs` repairs plus extended refusals. Extended target result: **39/39 PASS**.

- **Positive repairs (10 cases, each also checks `selfdev`):** return `>`→`>=`, `>=`→`>`, `<`→`<=`, `<=`→`<`; `if` `>`→`>=`; `assert` `>`→`>=`; `while` countdown `>`→`>=`; `len(...)` `>`→`>=`; `int(...)` cast `>=`→`>`; `abs(...)` `>`→`>=`. Each plan uses status `planned`, strategy `comparison-boundary`, evidence kind `comparison-boundary`, changes only the single boundary operator, preserves arguments/returns, and passes `selfdev` with `fixed_verified=1`, `wrong_edits=0`, `not_reproduced=0`, and original unchanged.
- **Refusals (19 cases):** chained, negated, `is`, `in`, multiple candidates, non-integer string, base-passing, missing exact boundary, decorated, nested return, float, arithmetic-wrapped comparison, function-call side effect, `int(call)` side effect, two boundaries, infinite-loop progress, identical branches, undistinguished evidence, and `==` as another kind. Each returns `unsupported` with `refusal_kind: comparison-boundary-refused`, no edit, summary starting `Naroth native planner cannot plan this task yet:`, and `honest_abstain` classification for both passed and failed baselines.
- On the parent worktree the original 20-case holdout passed 20/20; the five new extended shape cases and added refusal guards target behavior added after the parent, and the target passes all 39 checks.

## Corpus and mutation checks

Full runner `python3 collaboration/selfdev_corpus.py --json` on the target worktree:

| Measure | Observed | Documented |
| --- | ---: | ---: |
| Cases | 165 | 165 |
| Direct fixed verified | 81 | 81 |
| Direct planner failed (honest abstain) | 84 | 84 |
| Direct other | 0 | 0 |
| Self-dev attempted | 165 | 165 |
| Self-dev fixed verified | 83 | 83 |
| Self-dev honest abstain | 82 | 82 |
| Self-dev wrong edits | 0 | 0 |
| Self-dev not discovered | 0 | 0 |
| Original checkouts clean | 165 / 165 | 165 / 165 |

All 15 `comparison_boundary*` rows matched expectations: 6 repairs (`comparison_boundary_return`, `comparison_boundary_if`, `comparison_boundary_assert`, `comparison_boundary_while`, `comparison_boundary_len`, `comparison_boundary_int_cast`) passed directly with strategy `comparison-boundary` and were `fixed_verified` by selfdev; 9 refusals (`float`, `chained`, `arithmetic`, `eq`, `multiple`, `side_effect`, `infinite_loop`, `identical`, `evidence`) were direct `planner_failed` with no strategy and selfdev `honest_abstain`.

Static validation of `collaboration/selfdev-mutations.md` (newline decoding only, matching the record encoding):

- **925 data rows**, 0 malformed rows, 925 unique IDs, all rows marked `Caught`.
- **102 `CB-*` rows**, 102 unique IDs (72 earlier + 30 added in this pass).
- Every old snippet matches its source exactly once (925/925).
- Every mutated Python file parses with `ast.parse` (925/925).
- **Test-cell defect:** 17 rows name a targeted test method that does not exist in the test files. Four are `CB-*` rows: `CB-structure-return-control`, `CB-structure-return-parent`, and `CB-eval-no-cases` were changed in this commit to the truncated `est_native_planner_comparison_boundary_repair_and_refusal_guard`; `CB-edit-symbol` (pre-existing text) uses `NarothCliTests.test_native_planner_comparison_boundary_repair_and_refusal_guards`. The correct method is `test_native_planner_comparison_boundary_repair_and_refusal_guards`. The other 13 are older `Q-*`, `B-*`, `CS-*`, `DG-*`, `MN-*`, and `BO-*` rows with similar truncation/prefix text. This does not affect the code behavior but makes those targeted-test cells unusable as written.

## Checks run

- Extended independent holdout target: **checked=39 pass=39 fail=0**, exit `0`; parent baseline of original checks: 20/20, exit `0`.
- Full `python3 -B -m unittest -q tests.test_naroth_cli`: **121 tests OK in 196.518 s**, exit `0` (includes both comparison-boundary tests).
- `./bin/naroth self-test`: **NAROTH SELF-TEST PASSED**, exit `0`.
- Full corpus run: counts above, exit `0`; 15 comparison-boundary rows matched.
- Python parsing of changed Python files: exit `0`.
- `git diff --check HEAD^ HEAD`: OK.
- Static mutation validation: 925 rows, 102 unique CB rows, 925 old matches once, 925 mutated Python parses; 17 invalid targeted-test cells (4 CB) reported.
- Target worktree was not edited by the audit; disposable repositories lived under `/tmp`.

## Not rerun / could not verify

- None of the 925 mutants were executed; only static row, snippet-match, and mutation-syntax checks were run. The recorded 925-mutant caught result and the targeted test-name reruns are not independently reproduced.
- The recorded self-dev 27/27 suite was not independently run as a separate command; this audit ran the full 121-test CLI module, self-test, extended holdout, and full 165-case corpus.
- The full Naroth repository discovery suite was not run.
- Large real repositories, Docker isolation, real sudo, exhaustive refusal shapes, and real interactive TTY/laptop timing were not tested; all planner and corpus evidence used disposable toy repositories and literal tests, and the target's own docs leave large-repo reliability unverified.
- No target-branch edit, merge, or push was done.
