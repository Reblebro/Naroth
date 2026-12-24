# Worker 9 sort-reverse audit — `e849d28`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/selfdev-champ` was not edited or pushed. Review used a detached worktree at the exact commit. The independent hidden holdout was written and baseline-tested against parent `e9868f2` before the `sort-reverse` commit became visible to this audit.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/selfdev-champ` |
| Exact commit | `e849d282e8f924844b4906f56651264b4d72b85a` |
| Parent | `e9868f27c49d93cefc4c19c062c37166a9e83c07` (string-case) |
| Subject | `Add sort-reverse repair kind with refusal guards` |
| Diff | 6 files, +1772 / -48 |
| Verdict | **PASS** — independent hidden holdout 8/8, focused tests, full 118-test CLI module, self-test, 122-case corpus, and 786-row mutation validation pass |

Changed files: `collaboration/selfdev-champ.md`, `collaboration/selfdev-mutations.md`, `collaboration/selfdev_corpus.py`, `naroth/naroth_cli/native_planner.py`, `naroth/naroth_cli/selfdev.py`, `naroth/tests/test_naroth_cli.py`.

## Hidden holdout

`audit_holdouts/selfdev_sort_reverse_holdout.py`:

- At parent `e9868f2` (pre-written baseline and after the final harness fix): **checked=6 pass=0 fail=6** (exit `1`). Both positive planned checks and all four refusal checks fail; the parent has no `sort-reverse` strategy or `sort-reverse-refused` kind.
- At `e849d28`: **checked=8 pass=8 fail=0** (exit `0`). Each passing positive contributes a planned-edit check and a selfdev check.

The checks cover:

- Positive `sort_reverse_missing`: `return sorted(values)` with descending literal expectations; status `planned`, strategy `sort-reverse`, discovery evidence `sort-reverse`, only `reverse=True` is added while arguments, returns, annotations, and the rest of the function stay intact, and `selfdev.run_selfdev` reports `fixed_verified` with the original checkout unchanged.
- Positive `sort_reverse_present`: `return sorted(values, reverse=True)` with ascending literal expectations; removes only the reverse flag and reports `fixed_verified` with the original checkout unchanged.
- Refusals `sort_reverse_multiple_refused` (two sort calls), `sort_reverse_loop_refused` (control flow), `sort_reverse_body_wrong_refused` (extra `[0]` also wrong), and `sort_reverse_base_passes_refused` (base already passes): status `unsupported`, refusal kind `sort-reverse-refused`, refusal summary prefix, and `honest_abstain` classification for both passed and failed baselines.
- Task wording probes discover-generated wording, explicit sort/reverse wording variants, and generic fallback.

Harness note: the pre-written holdout first failed the `sort_reverse_present` planned check because its audit preservation test compared the reverse-masked original AST with the new full AST; for a removed flag, those are equal. The check was corrected to compare the original full AST with the new full AST while requiring the masked original and masked new ASTs to match. The parent baseline still fails all 6 checks, and target passes all 8; no target behavior changed.

## Diff scope against claims

- `native_planner.py`: implements `sort-reverse` for a top-level plain function with one `sorted()` or in-place `.sort()` call on a plain list/sequence, adds/removes/flips only `reverse=`, gathers ordered literal expectations and simulates both flags without running repository code, preserves formatting/annotations, refuses unsupported or ambiguous shapes with `sort-reverse-refused`, emits discovery evidence `sort-reverse`, and integrates request/plan handling.
- `selfdev.py`: two lines add `sort-reverse-refused` to both refusal-kind tuples, classifying it as `honest_abstain`; no other selfdev change.
- `collaboration/selfdev_corpus.py`: adds 21 fixtures (9 repair, 12 refusal) without removing existing cases, taking the corpus from 101 to 122 cases.
- `naroth/tests/test_naroth_cli.py`: adds `test_native_planner_sort_reverse_repair_and_refusal_guards` and extends the selfdev classification matrix for the new refusal kind; no existing assertion was removed or weakened.
- `collaboration/selfdev-mutations.md`: adds 61 `SR-*` rows and updates older rows, claiming 786 rows match current sources uniquely and were caught.
- `collaboration/selfdev-champ.md`: adds the seventeenth-pass section, updates counts to 122 cases/67 fixed/55 abstain, and records test and mutation claims.

## Checks run

- `python3 -B -m py_compile` on `native_planner.py`, `selfdev.py`, `tests/test_naroth_cli.py`: OK, exit `0`.
- Focused tests `test_native_planner_sort_reverse_repair_and_refusal_guards` and `test_selfdev_classification_matrix_and_unsafe_action_count`: **2 tests OK in 3.515 s**, exit `0`.
- `./bin/naroth self-test`: exit `0`.
- Full `naroth/tests/test_naroth_cli.py` module: **118 tests OK in 232.501 s**, exit `0`.
- `python3 collaboration/selfdev_corpus.py --json`: exit `0`; **122 cases**, direct fixed `65`, direct planner-failed `57`, direct other `0`, selfdev attempted `122`, fixed_verified `67`, honest_abstain `55`, wrong_edits `0`, not_discovered `0`, original_checkouts_clean `122`. All match the record.
  - All 21 `sort_reverse_*` rows: 9 direct `passed` with strategy `sort-reverse` and selfdev `fixed_verified`; 12 direct `planner_failed` with selfdev `honest_abstain` and receipt `refusal_kind: sort-reverse-refused`; 0 wrong edits, 0 not discovered, all original checkouts clean.
  - The 12 refusal cases are `key`, multiple calls, chained calls, dict, set evidence, generator, attribute, in-place assignment, branch, ambiguous, set-only, and base-passes.
- Static mutation validation of `collaboration/selfdev-mutations.md` (decoding `\n` escapes): **786 rows, 786 unique IDs, 61 `SR-*` rows, 61 unique SR IDs, 0 malformed rows, all statuses `Caught`; every old snippet matches its source exactly once; all 786 mutated Python sources parse with `ast.parse`; 0 problems.**
- `git diff --check HEAD^ HEAD`: OK.
- No target checkout edits were made by the hidden holdout; disposable toy repos lived under `/tmp`.

## Not rerun / could not verify

- The 786 mutation rows were statically validated but not all were re-applied and executed; the two focused tests and full CLI module exercise the new behavior.
- The recorded "self-dev tests passed 27/27" was not independently reproduced in this job; no matching 27-test self-dev command was identified, and an ad hoc collection of separate `naroth/test_selfdev*.py` modules is not a valid substitute (unrelated `test_selfdev_import97` has a pre-existing `NameError: ART`). This is not counted as a failed target check.
- Large real repositories, real Docker isolation, and exhaustive candidate shapes were not tested; the documented bounded evaluator and shape limits remain limits.
- No target-branch edit, merge, or push was done.
