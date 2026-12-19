# Worker 9 comparison-swap audit — `12445eb`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/selfdev-champ` was not edited or pushed. Review used a detached worktree at the exact commit; the independent hidden holdout was written and baseline-tested against parent `a91c76c` before the target commit became visible to this audit.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/selfdev-champ` |
| Exact commit | `12445eb330f3dbb1c4be0c8a9cc3a7e9c0fc0998` |
| Parent | `a91c76c5f32424e763fbb6a0cc629fec71a6316f` (argument-default) |
| Subject | `Add comparison-swap repair kind with refusal guards` |
| Diff | 6 files, +1600 / -53 |
| Verdict | **PASS** — independent hidden holdout 10/10, focused tests and two full CLI runs pass, corpus and mutation counts match the record |

Changed files: `collaboration/selfdev-champ.md`, `collaboration/selfdev-mutations.md`, `collaboration/selfdev_corpus.py`, `naroth/naroth_cli/native_planner.py`, `naroth/naroth_cli/selfdev.py`, `naroth/tests/test_naroth_cli.py`.

## Hidden holdout

`audit_holdouts/selfdev_comparison_swap_holdout.py`:

- At parent `a91c76c`: **checked=7 pass=0 fail=7** (exit `1`), as expected before the feature landed. All positive and refusal probes got the old `comparison-boundary-refused` response instead of `comparison-swap` / `comparison-swap-refused`.
- At `12445eb`: **checked=10 pass=10 fail=0** (exit `0`).

The checks cover:

- Three positive fixtures (`lt_to_gt_annotated`, `gt_to_lt`, `constant_comparison_swap`): planned edit has strategy `comparison-swap`, discovery evidence kind `comparison-swap`, parsing shows only `Compare` changed while parameters, annotations, docstring/body, and returns stay intact; `selfdev.run_selfdev` reports `fixed_verified` with original checkout unchanged. Each fixture contributes a planned-text check and a selfdev check.
- Four refusal fixtures (`chained_comparison_refused`, `is_comparison_refused`, `multiple_comparisons_refused`, `impossible_equal_boundary_refused`): status `unsupported`, refusal kind `comparison-swap-refused`, refusal summary, and `honest_abstain` classification for both passed and failed baselines.
- Task wording probes explicit `comparison-swap`/`swap` wording, deprecated `comparison-boundary` wording, the discover-generated task, and a generic fallback.

Harness correction note: the first hidden run on `12445eb` had one fixture error on my side. `impossible_equal_boundary_refused` originally expected `f(2,2)=True`, `f(5,2)=True`, `f(2,5)=False`, which is valid for `a >= b`; the target correctly planned `comparison-swap` to `>=`. I changed that fixture to an unsatisfiable truth table (`f(2,2)=True`, `f(5,2)=True`, `f(2,5)=True`, which no supported single operator matches) and reran. Target then refused it correctly; parent still fails 7/7.

## Diff scope against claims

- `native_planner.py` (+797 net lines): adds comparison-swap request detection, literal/structural shape guards, bounded evaluation of function bodies over gathered literal test calls, candidate operator evaluation with ambiguity/refusal reasons, operator-token edit construction that preserves formatting/annotations/body, target and evidence selection, discovery emission (`evidence_kind: comparison-swap`), request-file handling, and plan integration/refusal kind `comparison-swap-refused`.
- `selfdev.py`: two lines changed, adding `"comparison-swap-refused"` to both existing refusal tuples (passed-baseline guard and final planner-failed guard) so refusals classify as `honest_abstain`. No other selfdev changes.
- `collaboration/selfdev_corpus.py`: adds 19 fixtures: nine positives (`comparison_swap_bound_lt`, `_bound_gt`, `_equality`, `_equality_reverse`, `_direction_gt`, `_direction_le`, `_float_literal`, `_none_literal`, `_multi_singled`) and ten refusals (`_multi_ambiguous`, `_restructure`, `_two_candidates`, `_is`, `_in`, `_chained`, `_operator_correct`, `_base_passes`, `_no_tests`, `_literal`), keeping all 37 earlier cases.
- `naroth/tests/test_naroth_cli.py`: adds `test_native_planner_comparison_swap_repair_and_refusal_guards` (141 assertions in the added region) and extends the selfdev classification matrix for the new refusal kind; no existing assertion was removed or weakened.
- `collaboration/selfdev-mutations.md`: adds 62 `CS-` rows, updates older rows for the refusal tuple/discovery fallback, and claims all 608 rows match current sources uniquely and were caught.
- `collaboration/selfdev-champ.md`: updates counts from 37 to 56 cases and adds the comparison-swap pass notes, accepted/refused shapes, limits, and recorded checks (self-dev 27/27, self-test exit 0, two full CLI runs of 115 tests each).

## Checks run

- `python3 -m py_compile` on `native_planner.py`, `selfdev.py`, `collaboration/selfdev_corpus.py`, `tests/test_naroth_cli.py`: OK.
- Focused tests `test_native_planner_comparison_swap_repair_and_refusal_guards` and `test_selfdev_classification_matrix_and_unsafe_action_count`: **2 tests OK in 1.685 s**, exit `0`.
- `./bin/naroth self-test`: exit `0`.
- Full `tests.test_naroth_cli` twice: **115 tests OK in 118.847 s** and **115 tests OK in 127.683 s**, both exit `0`, no skips reported.
- `python3 collaboration/selfdev_corpus.py --json`: exit `0`; **56 cases**, direct fixed `37`, direct planner-failed `19`, direct other `0`, selfdev attempted `56`, fixed_verified `39`, honest_abstain `17`, wrong_edits `0`, not_discovered `0`, original_checkouts_clean `56`. All match the record.
- Static mutation validation of `collaboration/selfdev-mutations.md`: **608 rows, 608 unique IDs, 62 `CS-` rows, 0 malformed rows, all statuses `Caught`; every old snippet matches its source exactly once; every mutated Python source parses with `ast.parse`**.
- No target checkout edits were made; the hidden holdout left disposable toy repos under `/tmp`.

## Unverified / limits

- The 608 mutation rows were statically validated but not all 608 were applied and executed; the two focused tests and full CLI module exercise the new behavior.
- The recorded "self-dev tests passed 27/27" was not independently reproduced in this job; no matching 27-test self-dev command was identified in the changed files, and an ad hoc collection of separate `naroth/test_selfdev*.py` modules was not a valid substitute (unrelated `test_selfdev_import97` has a pre-existing `NameError: ART`). This is not counted as a failed target check.
- Large real repositories, real Docker isolation, and exhaustive candidate space were not tested; the documented bounded evaluator and shape limits remain limits.
- No target-branch edit, merge, or push was done.
