# Worker 9 dict-get-default audit — `8b36868`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/selfdev-champ` was not edited or pushed. Review used a detached worktree at the exact commit; the independent hidden holdout was written and baseline-tested against parent `12445eb` before the target commit became visible to this audit.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/selfdev-champ` |
| Exact commit | `8b36868f4a2fdbe181e20d9c2d4b56466031b625` |
| Parent | `12445eb330f3dbb1c4be0c8a9cc3a7e9c0fc0998` (comparison-swap) |
| Subject | `Add dict-get-default repair kind with refusal guards` |
| Diff | 6 files, +1820 / -57 |
| Verdict | **PASS** — independent hidden holdout 9/9, focused tests and two full CLI runs pass, corpus and mutation counts match the record |

Changed files: `collaboration/selfdev-champ.md`, `collaboration/selfdev-mutations.md`, `collaboration/selfdev_corpus.py`, `naroth/naroth_cli/native_planner.py`, `naroth/naroth_cli/selfdev.py`, `naroth/tests/test_naroth_cli.py`.

## Hidden holdout

`audit_holdouts/selfdev_dict_get_holdout.py`:

- At parent `12445eb`: **checked=7 pass=0 fail=7** (exit `1`), as expected before the feature landed. All probes got old `argument-default-refused` responses instead of `dict-get-default` / `dict-get-default-refused`.
- At `8b36868`: **checked=9 pass=9 fail=0** (exit `0`).

The checks cover:

- Positive fixtures `dict_get_default_int` (`d.get('a', 0)` -> `1`) and `dict_get_default_str` (`d.get('status', 'off')` -> `'missing'`): planned edit has strategy `dict-get-default`, discovery evidence kind `dict-get-default`, only the `.get` default argument changes while args/returns/body/key stay intact, the new default matches expectation, and `selfdev.run_selfdev` reports `fixed_verified` with original checkout unchanged. Each fixture contributes a planned-text check and a selfdev check.
- `dict_get_missing_default`: accepts either a valid plan that adds the expected default or an honest `dict-get-default-refused` refusal; target adds default `0` with strategy `dict-get-default`.
- Refusal fixtures `dict_get_multiple_refused` (two `.get` calls, ambiguous default), `dict_get_variable_key_refused` (non-literal key), `dict_get_list_default_refused` (list default unsupported), and `dict_get_body_wrong_refused` (body also wrong): status `unsupported`, refusal kind `dict-get-default-refused`, refusal summary, and `honest_abstain` classification for both passed and failed baselines.
- Task wording probes discover-generated wording, explicit `dict.get` / `dict-get-default` variants, and generic fallback.

## Diff scope against claims

- `native_planner.py` (+963 lines): implements `dict-get-default` for a top-level plain function with one literal-key `.get(...)` call on a positional parameter or local alias; literal defaults `int`, `str`, `bool`, `None`, `[]`, `()` and missing default; bounded literal assertion gathering, candidate evaluation with code_gate69/fallback, edit construction that changes only the default literal or adds one, refusal reasons, discovery emission (`evidence_kind: dict-get-default`), request-file handling, and plan integration/refusal kind `dict-get-default-refused`.
- `selfdev.py`: two lines changed, adding `"dict-get-default-refused"` to both existing refusal tuples (passed-baseline guard and final planner-failed guard). No other selfdev changes.
- `collaboration/selfdev_corpus.py`: adds 22 fixtures: nine repairs (`dict_get_default_int`, `_str`, `_bool`, `_none`, `_empty_list`, `_empty_tuple`, `_missing`, `_local_alias`, `_negative_int`) and thirteen refusals (`_multi_get`, `_nonliteral_key`, `_call`, `_empty_dict`, `_built_dict`, `_chained`, `_setdefault`, `_getitem`, `_defaultdict`, `_ambiguous`, `_base_passes`, `_operator_wrong`, `_no_tests`), keeping all 56 earlier cases.
- `naroth/tests/test_naroth_cli.py`: adds `test_native_planner_dict_get_default_repair_and_refusal_guards` and extends the selfdev classification matrix for the new refusal kind; no existing assertion was removed or weakened.
- `collaboration/selfdev-mutations.md`: adds 60 `DG-*` rows, updates older rows for the refusal tuple/discovery fallback, and claims all 668 rows match sources uniquely and were caught.
- `collaboration/selfdev-champ.md`: updates counts from 56 to 78 cases and adds the dict-get-default pass notes, accepted/refused shapes, limits, and recorded checks (self-dev 27/27, self-test exit 0, two full CLI runs of 116 tests each).

## Checks run

- `python3 -m py_compile` on `native_planner.py`, `selfdev.py`, `collaboration/selfdev_corpus.py`, `tests/test_naroth_cli.py`: OK.
- Focused tests `test_native_planner_dict_get_default_repair_and_refusal_guards` and `test_selfdev_classification_matrix_and_unsafe_action_count`: **2 tests OK in 2.808 s**, exit `0`.
- `./bin/naroth self-test`: exit `0`.
- Full `tests.test_naroth_cli` twice: **116 tests OK in 99.439 s** and **116 tests OK in 128.644 s**, both exit `0`, no skips reported.
- `python3 collaboration/selfdev_corpus.py --json`: exit `0`; **78 cases**, direct fixed `46`, direct planner-failed `32`, direct other `0`, selfdev attempted `78`, fixed_verified `48`, honest_abstain `30`, wrong_edits `0`, not_discovered `0`, original_checkouts_clean `78`. All match the record.
- Static mutation validation of `collaboration/selfdev-mutations.md`: **668 rows, 668 unique IDs, 60 `DG-` rows, 0 malformed rows, all statuses `Caught`; every old snippet matches its source exactly once; every mutated Python source parses with `ast.parse`**.
- No target checkout edits were made by the hidden holdout; disposable toy repos lived under `/tmp`.

## Not rerun / could not verify

- The 668 mutation rows were statically validated but not all 668 were applied and executed; the two focused tests and full CLI module exercise the new behavior.
- The recorded "self-dev tests passed 27/27" was not independently reproduced in this job; no matching 27-test self-dev command was identified in the changed files, and an ad hoc collection of separate `naroth/test_selfdev*.py` modules is not a valid substitute (unrelated `test_selfdev_import97` has a pre-existing `NameError: ART`). This is not counted as a failed target check.
- Large real repositories, real Docker isolation, and exhaustive candidate space were not tested; the documented bounded evaluator and shape limits remain limits.
- No target-branch edit, merge, or push was done.
