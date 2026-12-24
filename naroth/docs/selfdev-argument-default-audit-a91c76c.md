# Worker 9 argument-default audit — `a91c76c`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/selfdev-champ` was not edited or pushed. Review used a detached worktree at the exact commit; the independent hidden holdout was written and committed (`3a50556ea1c8d2d76bf6ed3657ced04bca4d73cd`) before Worker 9 pushed `a91c76c`.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/selfdev-champ` |
| Exact commit | `a91c76c5f32424e763fbb6a0cc629fec71a6316f` |
| Parent | `89e3ce6ef56b1e9e40bfa048ee45fff30e78bc1e` |
| Subject | `Add argument-default repair kind with refusal guards` |
| Diff | 6 files, +1530 / -35 |
| Verdict | **PASS** — independent hidden holdout 19/19, focused and full CLI tests pass, corpus counts match the record |

Changed files: `collaboration/selfdev-champ.md`, `collaboration/selfdev-mutations.md`, `collaboration/selfdev_corpus.py`, `naroth/naroth_cli/native_planner.py`, `naroth/naroth_cli/selfdev.py`, `naroth/tests/test_naroth_cli.py`.

## Hidden holdout

`audit_holdouts/selfdev_argument_default_holdout.py`:

- At parent `89e3ce6e`: **checked=13 pass=0 fail=13** (exit `1`), as expected before the feature landed.
- At `a91c76c`: **checked=19 pass=19 fail=0** (exit `0`).

The 13 fixtures cover:

- Direct literal repairs for `int`, `float`, `str`, `bool`, and `None` defaults, including both planned-edit and selfdev `fixed_verified` outcomes.
- Preservation of parameter order, annotations, and function body text.
- Refusal cases for mutable list default, name default, call default, ambiguous multiple defaults, body-also-wrong, pure keyword-only default, and mixed keyword-only default; each asserts `argument-default-refused` and `honest_abstain` semantics.

The holdout probes flexible task wording (explicit target wording plus generic `discover`-generated wording) and checks edit output, original checkout unchanged, refusal kind, and selfdev classification.

## Diff scope against claims

- `native_planner.py` (+937 lines) implements the `argument-default` planner kind: literal shape checks for `int`, `float`, `str`, `bool`, and `None` (including signed numeric literals), a bounded evaluator, literal-call assertion gathering, candidate generation, single-default selection, refusal reasons, discovery emission, and edit planning. The edit splices only the selected default literal in the function source and reparses it; the rest of the function, including parameter order, annotations, and body, is copied unchanged. The bounded evaluator and candidate search match the documented limits (max 160 candidates, bounded values, supported expression subset).
- `selfdev.py` changes exactly two lines: `"argument-default-refused"` is added to both existing refusal tuples that classify `planner_failed`/`no_patch`/`task_rejected` as `honest_abstain`, including the passed-baseline guard. No other selfdev changes.
- `collaboration/selfdev_corpus.py` appends nine fixtures: five positive (`argument_default_int`, `_float`, `_str`, `_bool`, `_none`) and four refusal (`_mutable_refusal`, `_call_refusal`, `_ambiguous_refusal`, `_body_wrong_refusal`), keeping all existing 28 cases.
- `naroth/tests/test_naroth_cli.py` adds the new argument-default repair/refusal test and extra direct assertions in two older tests; no existing assertion was removed or weakened.
- `collaboration/selfdev-mutations.md` changes 17 older rows for the new refusal tuple and adds 20 `AD-` rows. Static check: **546 rows, 546 unique IDs, 0 malformed mutant rows**, every old snippet matches its source exactly once, every mutated source parses with `ast.parse`, all statuses are `Caught`. The diff has 20 added `AD-` rows and 17 replaced older rows, matching the record.
- `collaboration/selfdev-champ.md` updates corpus counts from 28 to 37, adds the pass section, newly accepted/refused shapes, mutation summary, and limits.

## Checks run

- `python3 -m py_compile` on the changed Python files: OK.
- Focused new test `NarothCliTests.test_native_planner_argument_default_repair_and_refusal_guards`: **1 test OK in 1.863 s**, exit `0`.
- `./bin/naroth self-test`: exit `0`.
- Full `tests.test_naroth_cli` twice, as claimed: **114 tests OK in 127.547 s** and **114 tests OK in 123.756 s**, both exit `0`.
- `collaboration/selfdev_corpus.py --json`: exit `0`; **37 cases**, direct fixed `28`, direct planner-failed/honest abstain `9`, direct other/wrong `0`, original checkouts clean `37/37`; selfdev attempted `37`, fixed_verified `30`, honest_abstain `7`, not_discovered `0`, wrong_edits `0`. These match the documented before/after counts.

## Unverified / limits

- All 546 mutation rows were statically validated, but not all 546 mutants were re-applied and executed; the two new focused tests and full CLI tests exercise the new behavior.
- Separate selfdev test modules outside `tests.test_naroth_cli` were not run in this job (the full `tests.test_naroth_cli` module, the focused test, self-test, hidden holdout, and corpus were run).
- Real large repositories, real Docker isolation, and exhaustive candidate space were not tested; the documented candidate cap and bounded evaluator remain limits.
- No target-branch edit, merge, or push was done.
