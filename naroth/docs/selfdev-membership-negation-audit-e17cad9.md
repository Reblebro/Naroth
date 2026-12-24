# Worker 9 membership-negation audit — `e17cad9`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/selfdev-champ` was not edited or pushed. Review used a detached worktree at the exact commit. The independent hidden holdout was written and baseline-tested against parent `e849d28` before the membership-negation commit became visible to this audit.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/selfdev-champ` |
| Exact commit | `e17cad9bc4e6b306a02811d2e1f8510e28859dd6` |
| Parent | `e849d282e8f924844b4906f56651264b4d72b85a` (sort-reverse) |
| Subject | `Add membership-negation self-development repair kind` |
| Diff | 6 files, +2082 / -250 |
| Verdict | **PASS** — independent hidden holdout 8/8, focused tests, full 119-test CLI module, self-test, 142-case corpus, and 861-row mutation validation pass |

Changed files: `collaboration/selfdev-champ.md`, `collaboration/selfdev-mutations.md`, `collaboration/selfdev_corpus.py`, `naroth/naroth_cli/native_planner.py`, `naroth/naroth_cli/selfdev.py`, `naroth/tests/test_naroth_cli.py`.

## Hidden holdout

`audit_holdouts/selfdev_membership_negation_holdout.py`:

- At parent `e849d28` (pre-written baseline): **checked=6 pass=0 fail=6** (exit `1`). Both positive planned checks fail and all four refusal checks fail; the parent has no `membership-negation` strategy or `membership-negation-refused` kind.
- At `e17cad9`: **checked=8 pass=8 fail=0** (exit `0`). Each passing positive contributes a planned-edit check and a selfdev check.

The checks cover:

- Positive `membership_missing_not`: `return item in items` with assertions that expect the negation (`True` for non-member, `False` for member); status `planned`, strategy `membership-negation`, discovery evidence `membership-negation`, only `in` changes to `not in` while arguments, returns, annotations, and the rest of the function stay intact, and `selfdev.run_selfdev` reports `fixed_verified` with the original checkout unchanged.
- Positive `membership_extra_not`: `return item not in items` with assertions that expect membership (`True` for member, `False` for non-member); only `not in` changes to `in` and reports `fixed_verified` with the original checkout unchanged.
- Refusals `membership_multiple_refused` (two membership tests joined by `and`), `membership_loop_refused` (membership result stored before a loop), `membership_body_wrong_refused` (extra `len(items) > 3` condition that a flip cannot satisfy), and `membership_base_passes_refused` (base already passes): status `unsupported`, refusal kind `membership-negation-refused`, refusal summary prefix, and `honest_abstain` classification for both passed and failed baselines.
- Task wording probes discover-generated wording, explicit membership/negation wording variants, `in`/`not in` wording, and generic fallback.

No target-behavior failures were found and the holdout needed no audit-side behavioral correction after landing.

## Diff scope against claims

- `native_planner.py`: implements `membership-negation` for one `in`/`not in` test in an `if`, `while`, `assert`, or top-level returned comparison, with a plain-name or literal left side and a literal list/tuple/set/dict or once-bound parameter/local name on the right; flips only the operator when failing literal tests pin the expected branch; refuses unsupported or ambiguous shapes with `membership-negation-refused`; emits discovery evidence `membership-negation`; integrates request/plan/attempt handling.
- `selfdev.py`: two lines add `membership-negation-refused` to both refusal-kind tuples, classifying it as `honest_abstain`; no other selfdev change.
- `collaboration/selfdev_corpus.py`: adds 20 fixtures (9 repair, 11 refusal) without removing existing cases, taking the corpus from 122 to 142 cases.
- `naroth/tests/test_naroth_cli.py`: adds `test_native_planner_membership_negation_repair_and_refusal_guards` and extends the selfdev classification matrix for the new refusal kind; no existing assertion was removed or weakened.
- `collaboration/selfdev-mutations.md`: adds 75 `MN-*` rows and updates 32 older rows, claiming 861 rows match current sources uniquely and were caught.
- `collaboration/selfdev-champ.md`: adds the eighteenth-pass section, updates counts to 142 cases / 76 fixed / 66 abstain, and records test and mutation claims.

## Checks run

- `python3 -B -m py_compile` on `native_planner.py`, `selfdev.py`, `tests/test_naroth_cli.py`: OK, exit `0`.
- Focused tests `test_native_planner_membership_negation_repair_and_refusal_guards` and `test_selfdev_classification_matrix_and_unsafe_action_count`: **2 tests OK in 6.133 s**, exit `0`.
- `./bin/naroth self-test`: exit `0`.
- Full `naroth/tests/test_naroth_cli.py` module: **119 tests OK in 302.829 s**, exit `0`.
- `python3 collaboration/selfdev_corpus.py --json`: exit `0`; **142 cases**, direct fixed `74`, direct planner-failed `68`, direct other `0`, selfdev attempted `142`, fixed_verified `76`, honest_abstain `66`, wrong_edits `0`, not_discovered `0`, original_checkouts_clean `142`. All match the record.
  - All 20 `membership_negation_*` rows: 9 direct `passed` with strategy `membership-negation` and selfdev `fixed_verified`; 11 direct `planner_failed` with selfdev `honest_abstain` and receipt `refusal_kind: membership-negation-refused`; 0 wrong edits, 0 not discovered, all original checkouts clean.
  - The 11 refusal cases are multiple tests, `is`, `==`, comprehension, `any`, attribute, dict lookup, same-branch `if`/`else`, indistinct evidence, base-passes, and no literal membership tests.
- Static mutation validation of `collaboration/selfdev-mutations.md` (decoding `\n` escapes): **861 rows, 861 unique IDs, 75 `MN-*` rows, 75 unique MN IDs, 0 malformed rows, all statuses `Caught`; every old snippet matches its source exactly once; all 861 mutated Python sources parse with `ast.parse`; 0 problems.**
- `git diff --check HEAD^ HEAD`: OK.
- No target checkout edits were made by the hidden holdout; disposable toy repos lived under `/tmp`.

## Not rerun / could not verify

- The 861 mutation rows were statically validated but not all were re-applied and executed; the two focused tests and full CLI module exercise the new behavior.
- The recorded "self-dev tests passed 27/27" was not independently reproduced in this job; no matching 27-test self-dev command was identified, and an ad hoc collection of separate `naroth/test_selfdev*.py` modules is not a valid substitute (unrelated `test_selfdev_import97` has a pre-existing `NameError: ART`). This is not counted as a failed target check.
- The full Naroth test discovery suite was not rerun; only the CLI module, focused tests, self-test, corpus, and static mutation validation were run.
- Large real repositories, real Docker isolation, and exhaustive candidate shapes were not tested; the documented bounded evaluator and shape limits remain limits.
- No target-branch edit, merge, or push was done.
