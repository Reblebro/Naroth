# Self-dev mutation-record fix audit — `a6e8c8b`

Audit date: 2026-12-20. Audit branch: `work/accuracy-auditor`. Target branch `work/selfdev-champ` was not edited, merged, or pushed.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/selfdev-champ` |
| Exact commit | `a6e8c8b7bb96631898fcfe7ccb94e666a7bc743b` |
| Parent | `f55401e669c70bbda71984c37b79c99992040afb` (confirmed) |
| Subject | `Fix mutation row outcomes, six legacy targets, and record validation` |
| Fresh clone | `.audit-worker9-clone`, cloned from a temporary bare repository holding `work/selfdev-champ` at the exact commit |
| Diff | 3 files: `collaboration/selfdev-mutations.md` (record), `collaboration/validate_mutations.py` (validator), `collaboration/selfdev-champ.md` (docs); no source or test file changed |
| Verdict | **PASS** — record fix, labels, six retargeted rows, and validator rules all check out |

## Structure and labels

I parsed the record independently instead of trusting the validator output.

- **Mutation rows:** **1065** main table rows, **1065** unique row IDs, **0** duplicate full rows.
- **Parent comparison:** parent `f55401e6` also has **1065** rows with the same ID set. Missing rows: none. Extra rows: none. Only the six retargeted rows have a changed file/old/new/test cell.
- **Outcome and Target function:** present and non-empty on all **1065** rows. Outcome counts: `caught` **996**, `errored` **69**, `survived` **0**, `skipped` **0**.
- **Old cells:** every row's old cell occurs **exactly once** in its referenced current source file. All target functions exist in the current module, and all old-cell spans sit inside the named target function's line range.
- **Labels:** all **69** `errored` rows have Result = `errored` and Outcome = `errored`. No `caught` row has an error result, and no `errored` row has Result = `Caught`. The 69 IDs match the 69 error rows from the prior 1029-row sweep at `74e4f9e` exactly, with no missing or extra row.
- **Evidence table:** the appended 75-row rerun table has 6 `caught` rows and 69 `errored` rows. All 69 errored detail rows say `FAILED (... errors=...)`; all 6 caught detail rows say `FAILED (failures=1)` with `AssertionError`.
- **Validator run on the untouched clone:** `mutation record OK: 1065 rows, every test method exists, every old cell occurs exactly once, every target function exists, outcomes valid (caught=996, errored=69, survived=0, skipped=0)`, exit `0`.

Note: the record's appended 75-row rerun-evidence table has 4 columns and is not counted by the validator or by the 1065-row total above.

## Six retargeted rows

All six now target active code in `naroth/naroth_cli/missing_return_repair.py`. Each mutant was applied to a fresh disposable copy and the named test `test_native_planner_missing_return_repair_and_refusal_guards` ran.

| Row | Current target function | Exists in module | Rerun result | Caught by active code, not legacy fallback? |
| --- | --- | --- | --- | --- |
| `MR-target-redefined` | `_target` | Yes | `FAIL` (assertion, `failures=1`), rc 1 | Yes — duplicate-definition guard disabled in active `_target`; failure is missing `redefined` wording in active refusal |
| `MR-target-decorated` | `_target` | Yes | `FAIL` (assertion, `failures=1`), rc 1 | Yes — active decorated-node guard disabled; failure is missing `decorated` wording |
| `MR-target-nested` | `_target` | Yes | `FAIL` (assertion, `failures=1`), rc 1 | Yes — active nested-node guard disabled; failure is missing `nested` wording |
| `MR-target-async` | `_target` | Yes | `FAIL` (assertion, `failures=1`), rc 1 | Yes — active async guard disabled; failure is missing `async` wording |
| `MR-plan-explicit-several` | `plan` | Yes | `FAIL` (assertion, `failures=1`), rc 1 | Yes — mutates active `plan` refusal wording; failure is missing `several functions could match` wording |
| `MR-try-not-examples` | `_plan_target` | Yes | `FAIL` (assertion, `failures=1`), rc 1 | Yes — mutates active `_plan_target` refusal wording; failure is missing `tests do not cover` wording |

**No row is caught only because of a legacy fallback.** `missing_return_repair.plan` returns the active refusal result before the `native_planner` wrapper can fall back. For `MR-plan-explicit-several` and `MR-try-not-examples`, disabling only the guard could be masked by legacy fallback, but these rows change the active refusal wording, and the rerun failures are those active refusal messages.

## Validator seeded-bad-row proof

Both seeds were made in temporary copies of the record; the target record was not changed. Running `collaboration/validate_mutations.py --mutations <seed-file>` from the fresh clone gave exit `1` and these exact messages.

Seed 1 — `import-allowlist` target function changed to `seeded_missing_function`:

```text
INVALID row import-allowlist: target function does not exist in current module naroth/naroth_cli/native_planner.py: seeded_missing_function
mutation record INVALID: 1065 rows, 1 errors
```

Seed 2 — `E8-import-allowlist-evidence` Outcome changed from `errored` to `caught` while Result stayed `errored`:

```text
INVALID row E8-import-allowlist-evidence: marked caught but the record says the run ended in error ('errored')
mutation record INVALID: 1065 rows, 1 errors
```

## Sample rerun on disposable copies

I chose **27 of the 69 errored rows** (covering `native_planner.py`, `negative_index_slice.py`, `string_prefix_suffix.py`, and `missing_return_repair.py`) and reran **all 6 retargeted rows**, for **33 rows total**. Every row got a fresh disposable copy of the target tree without `.git`/`__pycache__`, one exact old→new replacement, a parse check, and the named real unittest method.

Result: **33/33 matched, 0 mismatches** — **6/6** retargeted rows caught by assertion failure (`FAIL`, rc 1), and **27/27** errored rows ended in unittest error (`ERROR`, rc 1, `errors=1`, including `R1-keyword-guard` with `failures=1, errors=1`).

Errored sample IDs: `NI-plan-edit-empty`, `SP-plan-edit-empty`, `MR-task-problem-guard`, `MR-plan-edits-empty`, `E8-import-allowlist-evidence`, `R1-builtin-guard`, `R1-keyword-guard`, `R1-dunder-guard`, `Q-refusal-evidence-field`, `MR-discovery-expr-guard`, `MR-try-expr-none`, `CB-structure-no-compare`, `CB-structure-assign-guard`, `B-struct-notbool`, `B-struct-unpack`, `RB-nested-top-guard`, `AA-struct-nested`, `AA-plan-target-select`, `SL-struct-nested`, `SL-plan-target-select`, `SM-struct-nested`, `AD-discovery-accepted-metadata`, `CS-plan-edits`, `DG-plan-evidence`, `SC-plan-edits`, `SR-plan-edits`, `MN-gate-off`.

## Checks run

- Fresh clone of `work/selfdev-champ` at `a6e8c8b7bb96631898fcfe7ccb94e666a7bc743b`; parent and diff scope verified.
- Independent parser for all 1065 rows, parent comparison, source old-cell counts, target-function existence and line containment.
- Target validator on untouched clone: exit `0`, 1065 rows, counts `caught=996, errored=69`.
- Two seeded-bad-row validator runs: both exit `1` with the exact messages above.
- Base focused test `tests.test_naroth_cli.NarothCliTests.test_native_planner_missing_return_repair_and_refusal_guards` on the clone: `Ran 1 test in 3.087s`, `OK`, exit `0`.
- 33-row disposable-copy rerun: 33/33 match.

## Not verified

- I did not rerun all 1065 rows; I independently reran 33 rows (all six retargeted plus 27 of 69 errored). The target docs claim all 1065 rows and full `tests.test_naroth_cli` runs; I did not reproduce those full runs.
- I did not rerun the full `tests.test_naroth_cli` suite, coverage, Docker isolation, or external logs.
- No target branch edit, merge, or push was done.
