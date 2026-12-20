# Self-dev mutation-record fix audit — `234b5fc`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/selfdev-champ` was not edited or pushed. Review used detached worktrees at the target and its parent. The holdout was written before the target diff was read.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/selfdev-champ` |
| Exact commit | `234b5fc5ee8635bd074619ba403edcdca0f25b38` |
| Parent | `626d96fd05c18ff0f1a321d518e25daf07319067` (negative-index-slice) |
| Subject | `Fix mutation record test method names and validate them` |
| Diff | 3 files, +154 / -17 (`collaboration/selfdev-champ.md`, `collaboration/selfdev-mutations.md`, new `collaboration/validate_mutations.py`) |
| Verdict | **PASS** — all 17 repaired cells resolve to existing bare test methods; the new validator accepts the clean 957-row record and rejects each bad-row attack with the row id. |

`git diff --check HEAD^ HEAD` was clean.

## The 17 repaired cells

All 17 formerly broken cells now split to an existing bare method in `naroth/tests/test_naroth_cli.py`:

- 4 `CB-*` cells: `CB-structure-return-control`, `CB-structure-return-parent`, `CB-eval-no-cases`, `CB-edit-symbol`.
- 13 older cells: `Q-request-discovery-guard`, `B-edit-newseg`, `CS-request-discovery-gate`, `DG-request-discovery-gate`, `MN-gate-off`, `BO-struct-same-if-else`, `BO-struct-same-if-fallthrough`, `BO-outcome-equal-status`, `BO-examples-kind`, `BO-examples-raise-id`, `BO-examples-skip-with`, `BO-examples-direct-call-guard`, `BO-request-gate`.

The repair changes only the targeted-test cells and adds the validator/docs; mutation snippets were not changed.

## Independent holdout and validator attacks

`audit_holdouts/selfdev_mutation_record_fix_holdout.py`:

- Target `234b5fc`: **checked=21 pass=21 fail=0**, exit `0` (17 cell checks, clean validator check, and three bad-row attacks).
- Parent `626d96f`: **checked=18 pass=0 fail=18**, exit `1` (the cells remain broken and the validator does not exist).

Clean validator command on target:

```text
mutation record OK: 957 rows, every test method exists, every old cell occurs exactly once
```

Exit code `0`.

Own bad-row attacks against `collaboration/validate_mutations.py`, using row id `import-allowlist`, each failed nonzero and printed the row id:

1. Made-up test method name.
2. Duplicate mutation-row id.
3. Old cell/snippet that does not appear exactly once.

Harness note: the holdout parser counted 956 data rows while the validator reported 957 because the holdout parser missed one wrapped row (`RB-task-request` at line 362). This does not affect the clean check or any bad-row attack result.

## Checks not rerun

- The 957 mutants were not executed; this fix is static record validation.
- Full CLI tests and the self-development corpus were not rerun for this record-only commit.
- No target-branch edit, merge, or push was done.
