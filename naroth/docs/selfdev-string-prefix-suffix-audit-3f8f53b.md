# Self-dev string-prefix-suffix audit — `3f8f53b`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/selfdev-champ` was not edited or pushed. Review used detached worktrees at the target and its parent. Both independent holdouts were written before the target diff was read.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/selfdev-champ` |
| Exact commit | `3f8f53b61c4189dbf32eab6d8ecf3ef00bed0b4a` |
| Parent | `234b5fc5ee8635bd074619ba403edcdca0f25b38` (mutation-record fix) |
| Subject | `Add string prefix/suffix repair planner` |
| Diff | 7 files, +2148 / -2 (`collaboration/selfdev-champ.md`, `collaboration/selfdev-mutations.md`, `collaboration/selfdev_corpus.py`, `naroth/naroth_cli/native_planner.py`, `naroth/naroth_cli/selfdev.py`, new `naroth/naroth_cli/string_prefix_suffix.py`, `naroth/tests/test_naroth_cli.py`) |
| Verdict | **PASS** — the planner repairs the accepted string prefix/suffix shapes, refuses the tested unsupported shapes with `string-prefix-suffix-refused` and honest abstention, and all 36 `SP-*` rows die when applied. |

`git diff --check HEAD^ HEAD` was clean.

## Honest behavior and refusals

`audit_holdouts/selfdev_string_prefix_suffix_holdout.py` uses fresh examples and disposable Git toy repos.

- Target `3f8f53b`: **checked=30 pass=30 fail=0**, exit `0`.
- Parent `234b5fc`: **checked=22 pass=0 fail=22**, exit `1`.

Covered behavior:

- Swapped `startswith`/`endswith` checks: planned and `fixed_verified`.
- Wrong prefix or suffix literal: planned and `fixed_verified`.
- Prefix/suffix slice wrong end converted to call: planned and `fixed_verified`.
- Explicit slice flip and explicit slice-to-call: planned and `fixed_verified`.
- Explicit call-to-slice: planned in the planner response, but self-development returns `not_reproduced`; this is a recorded limitation, not a refusal.
- 13 refusal shapes: base passes, multiple prefix/suffix checks, non-literal argument, ambiguous check, non-string input, control flow, regex, tuple, `start`/`end` argument, side-effect argument, alters valid input, multiple wrong checks, and unproven string evidence. Each returned `unsupported` with no plan, refusal kind `string-prefix-suffix-refused`, and self-development `honest_abstain=1`, no wrong edit.

## SP mutation rows

`audit_holdouts/selfdev_sp_mutation_holdout.py` reported **checked=110 pass=110 fail=0**, exit `0`:

- Exactly **36 `SP-*` rows**; all row IDs are unique.
- Every old snippet occurs exactly once, and every mutated Python file parses with `ast.parse`.
- All **36 mutants die** when applied (nonzero unittest exit, no `SyntaxError`/`IndentationError`).
- The source file is restored after every row.

## Corpus and tests on target

- Full runner `python3 collaboration/selfdev_corpus.py --json`: **198 cases**, exit `0`; `direct_fixed=97`, `direct_planner_failed=101`, `direct_other=0`, `selfdev_attempted=198`, `selfdev_fixed_verified=99`, `selfdev_honest_abstain=99`, `selfdev_wrong_edits=0`, `selfdev_not_discovered=0`, `original_checkouts_clean=198`. The 18 new string prefix/suffix cases all matched their expected direct/self-dev outcomes.
- Full `python3 -B -m unittest -q tests.test_naroth_cli`: **123 tests OK in 169.534 s**, exit `0`.
- Focused string prefix/suffix test: **1 test OK in 4.553 s**, exit `0`.
- `./bin/naroth self-test`: **PASS**, exit `0`.
- AST/compile checks on all changed Python files and the mutation validator: OK.

## Checks not rerun / limitations

- The 36 `SP-*` mutants were executed on the target; the other 921 mutation rows were not run in this audit.
- Explicit call-to-slice is planned but self-development returns `not_reproduced`; it does not produce a `fixed_verified` result.
- Large real repositories, Docker isolation, real sudo, and exhaustive refusal shapes beyond the 12 tested were not checked.
- No target-branch edit, merge, or push was done.
