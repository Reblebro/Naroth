# Worker 9 string-case audit — `e9868f2`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/selfdev-champ` was not edited or pushed. Review used a detached worktree at the exact commit. The independent hidden holdout was written and baseline-tested against parent `8b36868` before the target commit became visible to this audit.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/selfdev-champ` |
| Exact commit | `e9868f27c49d93cefc4c19c062c37166a9e83c07` |
| Parent | `8b36868f4a2fdbe181e20d9c2d4b56466031b625` (dict-get-default) |
| Subject | `Add string-case repair kind with refusal guards` |
| Diff | 6 files, +1505 / -46 |
| Verdict | **PASS** — independent hidden holdout 8/8, focused tests, full 117-test CLI module, self-test, corpus, and 725-row mutation validation pass |

Changed files: `collaboration/selfdev-champ.md`, `collaboration/selfdev-mutations.md`, `collaboration/selfdev_corpus.py`, `naroth/naroth_cli/native_planner.py`, `naroth/naroth_cli/selfdev.py`, `naroth/tests/test_naroth_cli.py`.

## Hidden holdout

`audit_holdouts/selfdev_string_case_holdout.py`:

- At parent `8b36868`: **checked=6 pass=0 fail=6** (exit `1`). Both positive planned checks and all four refusal checks fail; old responses have no `string-case` strategy or `string-case-refused` kind.
- At `e9868f2`: **checked=8 pass=8 fail=0** (exit `0`). Each positive fixture now contributes a planned-edit check and a selfdev check.

The checks cover:

- Positive fixtures `string_case_lower_to_upper` (`return s.lower()` -> `.upper()`) and `string_case_upper_to_lower` (`return s.upper()` -> `.lower()`): status `planned`, strategy `string-case`, discovery evidence kind `string-case`, only the method token changes while args, returns, and the rest of the function stay intact, and `selfdev.run_selfdev` reports `fixed_verified` with original checkout unchanged.
- Refusal fixtures `string_case_chained_refused` (`s.lower().strip()`), `string_case_multiple_refused` (two calls requiring two changes), `string_case_encode_refused` (unsupported non-case method), and `string_case_body_wrong_refused` (body suffix also wrong): status `unsupported`, refusal kind `string-case-refused`, refusal summary, and `honest_abstain` classification for both passed and failed baselines.
- Task wording probes discover-generated wording, explicit `string-case`/case-method variants, and generic fallback.

## Diff scope against claims

- `native_planner.py`: implements `string-case` for a top-level plain function with one zero-argument call from `lower`, `upper`, `title`, `capitalize`, `strip`, `lstrip`, or `rstrip` on a positional string parameter or one direct local alias/assignment in a straight-line body; gathers literal expected strings, evaluates candidate methods against examples/controls, replaces only the method token while preserving formatting/annotations, refuses ambiguous or unsupported shapes with `string-case-refused`, emits discovery evidence `string-case`, and integrates request/plan handling. Existing `string-method` discovery keeps priority for strip methods.
- `selfdev.py`: two lines add `string-case-refused` to both refusal-kind tuples (passed-baseline guard and final planner-failed guard), classifying it as `honest_abstain`; no other selfdev changes.
- `collaboration/selfdev_corpus.py`: adds 23 new fixtures (10 repair and 13 refusal) without removing prior cases, taking the corpus from 78 to 101 cases.
- `naroth/tests/test_naroth_cli.py`: adds `test_native_planner_string_case_repair_and_refusal_guards` and extends the selfdev classification matrix for the new refusal kind; no existing assertion was removed or weakened.
- `collaboration/selfdev-mutations.md`: adds 57 `SC-*` rows (lines 822–878) and updates older refusal/discovery rows; claims all 725 rows match current sources uniquely and were caught.
- `collaboration/selfdev-champ.md`: adds the sixteenth-pass section, updates counts to 101 cases, and records measured corpus, test, and mutation claims.

## Checks run

- `python3 -B -m py_compile` on `native_planner.py`, `selfdev.py`, `collaboration/selfdev_corpus.py`, `tests/test_naroth_cli.py`: OK, exit `0`.
- Focused tests `test_native_planner_string_case_repair_and_refusal_guards` and `test_selfdev_classification_matrix_and_unsafe_action_count`: **2 tests OK in 2.395 s**, exit `0`.
- `./bin/naroth self-test`: exit `0`.
- Full `naroth/tests/test_naroth_cli.py` module: **117 tests OK in 132.087 s**, exit `0`, no skips.
- `python3 collaboration/selfdev_corpus.py --json`: exit `0`; **101 cases**, direct fixed `56`, direct planner-failed `45`, direct other `0`, selfdev attempted `101`, fixed_verified `58`, honest_abstain `43`, wrong_edits `0`, not_discovered `0`, original_checkouts_clean `101`. All match the record; all 23 string-case rows report `string-case`/`fixed_verified` for the 10 repairs and `planner_failed`/`honest_abstain` for the 13 refusals.
- Static mutation validation of `collaboration/selfdev-mutations.md`: **725 rows, 725 unique IDs, 57 `SC-*` rows, 57 unique SC IDs, 0 malformed rows, all statuses `Caught`; every old snippet matches its source exactly once (decoding `\n` escapes), and every mutated Python source parses with `ast.parse`; 0 problems.**
- `git diff --check HEAD^ HEAD`: OK.
- No target checkout edits were made by the hidden holdout; disposable toy repos lived under `/tmp`.

## Not rerun / could not verify

- The 725 mutation rows were statically validated but not all 725 were re-applied and executed; the two focused tests and full CLI module exercise the new behavior.
- The recorded "self-dev tests passed 27/27" was not independently reproduced in this job; no matching 27-test self-dev command was identified, and an ad hoc collection of separate `naroth/test_selfdev*.py` modules is not a valid substitute (unrelated `test_selfdev_import97` has a pre-existing `NameError: ART`). This is not counted as a failed target check.
- Large real repositories, real Docker isolation, and exhaustive candidate space were not tested; the documented bounded evaluator and shape limits remain limits.
- No target-branch edit, merge, or push was done.
