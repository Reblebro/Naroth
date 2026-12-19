# Self-dev negative-index-slice audit — `626d96f`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/selfdev-champ` was not edited or pushed. Review used a detached worktree at the exact commit; holdout and corpus checks created disposable toy repositories.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/selfdev-champ` |
| Exact audited commit | `626d96fd05c18ff0f1a321d518e25daf07319067` |
| Parent | `a67299b5e0897da521fcb9efa5e63727c273e67b` (comparison-boundary) |
| Subject | `Add negative-index-slice repair with honest refusals` |
| Diff | 7 files, +1654 / -13 (`collaboration/selfdev-champ.md`, `collaboration/selfdev-mutations.md`, `collaboration/selfdev_corpus.py`, `naroth/naroth_cli/native_planner.py`, `naroth/naroth_cli/negative_index_slice.py`, `naroth/naroth_cli/selfdev.py`, `naroth/tests/test_naroth_cli.py`) |
| Verdict | **PASS for negative-index-slice behavior and honest refusals.** Independent holdout passed 26/26 on target and failed 13/13 checks on parent. **The 17 nonexistent method cells were NOT fixed:** all 4 `CB-*` cells and all 13 older cells still name nonexistent methods. |

## Independent holdout

`audit_holdouts/selfdev_negative_index_holdout.py` uses fresh examples (different constants and inputs from the committed corpus), disposable Git toy repos, and real self-development runs.

- **7 novel repairs** (`items[-3]`→`items[-2]`, `items[-4]`→`items[-3]`, slice start `2`→`1`, slice stop `3`→`4`, `len(items) - 3`→`len(items) - 2` for index and slice, negative slice start `-4`→`-3`): each discovered one `negative-index-slice` defect with verified from/to, planned `negative-index-slice` with the exact edit and original file unchanged, and self-development returned `fixed_verified=1`, `wrong_edit=0`, `not_reproduced=0`, `original_unchanged=True`.
- **6 novel refusals** (candidate alters a valid input, more than one bound wrong, side-effect call, non-sequence operand, ambiguous evidence, nonterminating loop): each returned `unsupported` with no plan, `refusal_kind=negative-index-slice-refused`, and self-development returned `honest_abstain=1`, `fixed_verified=0`, `wrong_edit=0`, `original_unchanged=True`.
- Target result: **checked=26 pass=26 fail=0**, exit `0`. Parent baseline: **checked=13 pass=0 fail=13**, exit `1`.

## Corpus and tests on target

- Full runner `python3 collaboration/selfdev_corpus.py --json`: **180 cases**, `direct_fixed=88`, `direct_planner_failed=92`, `direct_other=0`, `selfdev_attempted=180`, `selfdev_fixed_verified=90`, `selfdev_honest_abstain=90`, `selfdev_wrong_edits=0`, `selfdev_not_discovered=0`, `original_checkouts_clean=180`, exit `0`.
- All **15 `negative_index*` rows** matched expectations: 7 repairs passed directly with strategy `negative-index-slice` and selfdev `fixed_verified`; 8 refusals were direct `planner_failed` with no strategy and selfdev `honest_abstain` with `negative-index-slice-refused`. Both direct and selfdev original checkouts were clean on all 15.
- Focused `tests.test_naroth_cli -k negative_index -k negative-index`: **1 test OK in 2.931 s**, exit `0`.
- Full `python3 -B -m unittest -q tests.test_naroth_cli`: **122 tests OK in 197.785 s**, exit `0`.
- `./bin/naroth self-test`: **NAROTH SELF-TEST PASSED**, exit `0`.
- `git diff --check HEAD^ HEAD`: OK.

## Mutation record recheck

Validation decoded only `\n` in recorded snippets, split Markdown cells while respecting backtick code spans, checked exact single old-snippet matches, applied each mutation, and parsed mutated Python with `ast.parse`.

- **957 data rows**, 0 malformed, 957 unique IDs, all rows marked `Caught`.
- **102 `CB-*` rows** (unchanged count), **32 `NI-*` rows**.
- **957/957** old snippets match exactly once; **957/957** mutated Python files parse.
- **17 targeted-test cells still name nonexistent methods — not fixed in this commit:**
  - 4 `CB-*` rows: `CB-structure-return-control`, `CB-structure-return-parent`, `CB-eval-no-cases` (truncated `est_native_planner_comparison_boundary_repair_and_refusal_guard`); `CB-edit-symbol` (prefixed `NarothCliTests.test_native_planner_comparison_boundary_repair_and_refusal_guards`). Actual method is `test_native_planner_comparison_boundary_repair_and_refusal_guards`.
  - 13 older rows: `Q-request-discovery-guard`, `B-edit-newseg`, `CS-request-discovery-gate`, `DG-request-discovery-gate`, `MN-gate-off`, `BO-struct-same-if-else`, `BO-struct-same-if-fallthrough`, `BO-outcome-equal-status`, `BO-examples-kind`, `BO-examples-raise-id`, `BO-examples-skip-with`, `BO-examples-direct-call-guard`, `BO-request-gate`.
- This remains a non-behavioral mutation-record defect: source mutations are valid and parse, but those targeted-test cells cannot run as written.

## Checks not rerun

- None of the 957 mutants were executed; only static row, exact old-snippet, and mutated-syntax checks ran.
- The recorded 27/27 self-dev test suite was not run as a separate command; this audit ran the full 122-test CLI module, self-test, independent holdout, and full 180-case corpus.
- The full Naroth repository discovery suite was not run.
- Large real repositories, Docker isolation, real sudo, exhaustive refusal shapes, and real interactive TTY/laptop timing were not tested.
- No target-branch edit, merge, or push was done.
