# Acorn merge audit — `bee3297e973e8a10bc9494c17f5698f630d475ce`

Audit date: 2026-12-26. Audit branch: `work/accuracy-auditor`.
Target branch: `freebuff/acorn-wildcard-shadowing`. Target commit checked out read-only in a detached worktree at `/tmp/acorn-audit-bee3297e9`. No changes were made to the target branch or to `main`.

## 1. Commit and diff vs parent

- Commit: `bee3297e973e8a10bc9494c17f5698f630d475ce` ("note Acorn merge readiness and suite numbers").
- Parent: `10ea01bd8d14b865acff05f1018e7d6d7ada5eed` ("Keep Acorn helpers private and restore public import helpers").
- Diff vs parent: **1 file added**, `collaboration/acorn-merge-readiness.md` (+65 lines). No code or test change in this commit. Change kind: **note only**.

## 2. Fix claims vs new tests

### Claim A — `ca88721cc` (final indirect-call / rebind rule, N05 + N07)

- Diff vs its parent `f02e880`: `naroth/acorn.py` (+260), `naroth/test_acorn.py` (+112), `README.md`.
- New tests added: 15 (`test_holdout_N05_...`, `test_holdout_N07_...`, 13 `test_indirect_shape_*` / `test_rebind_*`).
- Verification: transplanted the 15 tests onto parent `f02e880` and ran them: **12 failed** (status `'checked' != 'unsupported_source'`), 3 already passed. On `ca88721cc` (and on `bee3297e9`): **15/15 pass**. Claim supported for the two holdout cases; the per-shape tests document already-working shapes as well.

### Claim B — `10ea01bd8` (62 helpers private + restored import helpers)

- Diff vs its parent `ca88721cc`: `naroth/acorn.py` (519 +/-), `naroth/test_acorn.py` (+26).
- New tests added: 2 (`test_internal_helpers_stay_private_for_discovery`, `test_public_import_helpers_preserved`).
- Verification: transplanted the 2 tests onto parent `ca88721cc` and ran them: **both failed** (helper names still public; `imported_functions`/`has_wildcard_import` missing). On `bee3297e9`: **2/2 pass**.
- `test_drain_record.RebuildSupportTests.test_committed_queue_matches_fresh_discovery`: **fails on `ca88721cc`** (62 helpers reported as uncovered public functions), **passes on `bee3297e9`**. Claim that this branch-caused failure is removed is verified.

Fix vs new-test count (separate): **2 fix commits**; **17 new tests** total (15 + 2). New tests that fail on their parent and pass after: 14 of 17 (12 + 2); 3 per-shape tests already passed on the parent.

## 3. Sixty-two helper renames

- Exactly **62** `def name(...)` -> `def _name(...)` renames between `ca88721cc` and `10ea01bd8`.
- All 62 have **identical signatures** (parameters unchanged). No other public API signature changed in that diff.
- Two public helpers restored/added: `imported_functions(tree, module)` and `has_wildcard_import(tree, module)`.
- Behavior check (from `test_public_import_helpers_preserved`): `imported_functions` on `from sample import f as g\nfrom sample import *\n` returns `({'g': 'f'}, {})`; `has_wildcard_import` is `True` with `*` and `False` without. Verified pass on `bee3297e9`.
- No public Acorn function other than these two was added or removed by the rename commit (helpers became private only).

## 4. Full test suite at `bee3297e9`

Command run from `naroth/`: `python3 -B -m unittest discover -s . -p 'test*.py' -v`.

Result: **Ran 1474 tests in 810.826s. FAILED (errors=14). 0 failures. Exit code 1.**

The 14 errors (all pre-existing relative to this branch's final changes; identical names and messages reproduce on the earlier commit `f02e880`):

1. `test_native_repair95.Repair95Tests.test_groups` — `ValueError: group` in `native_repair95.py` fixture.
2. `test_native_repair95.Repair95Tests.test_neural_beam` — same `ValueError: group`.
3. `test_neural76.Specialist` (setUpClass) — missing `neural76-output/digit-brain.pt`.
4. `test_neural77.RouterTests.test_persisted_candidate` — missing `neural77-output/router.pt`.
5. `test_reason81_weights.ActualWeights` (setUpClass) — missing `trained76/digit-brain.pt`.
6. `test_selfdev_import97.ImportTests.test_actual_packet` — `NameError: ART` (needs CLI args).
7. `test_selfdev_import97.ImportTests.test_bundle` — same.
8. `test_selfdev_import97.ImportTests.test_digest` — same.
9. `test_selfdev_import97.ImportTests.test_dirty_and_stale` — same.
10. `test_selfdev_import97.ImportTests.test_duplicate` — same.
11. `test_selfdev_import97.ImportTests.test_missing` — same.
12. `test_selfdev_import97.ImportTests.test_patch` — same.
13. `test_selfdev_import97.ImportTests.test_policy` — same.
14. `test_selfdev_import97.ImportTests.test_tree` — same.

These 14 also fail on `f02e880` (an earlier commit on the same branch) with the same messages, so they are not introduced by `ca88721cc`, `10ea01bd8`, or `bee3297e9`. Whether they fail on a pre-branch base commit (`ada3aac57`) was not independently run; the note's claim about base copies is not verified here.

## 5. Claims in `collaboration/acorn-merge-readiness.md`

- Suite numbers (1474 tests, 14 errors, 0 failures after; 1472 tests, 1 failure, 14 errors before): **match** our run and the +2 test count.
- "14 pre-existing errors, not caused by this branch": **consistent** with our reproduction on `f02e880`.
- "test_drain_record failure removed by 10ea01bd8": **verified** (fails on `ca88721cc`, passes on `bee3297e9`).
- "62 helpers private + restored imported_functions/has_wildcard_import": **verified**.
- "No source is executed by Acorn; all checks static": not independently audited; not contradicted.
- **Push-state line is stale/wrong**: the note states the branch is at `10ea01bd8...` and that remote tip equals `10ea01bd8...`. In fact the branch tip (and the commit under audit) is `bee3297e9...`, which is exactly this note commit. `cloud_git fetch` resolved `FETCH_HEAD` to `bee3297e9...`. The note was written before it was committed, so its push-state line does not account for itself. It should be updated to `bee3297e9` if the owner wants the note to stay accurate.
- "Worker 6 is fixing test_native_repair95 and test_selfdev_import97": not verified here.

## 6. What stays unproven

- That the 14 errors clear once Worker 6's fixes land (not tested; depends on unmerged work).
- PR / merge / "no main push" status: not checked against GitHub (no authenticated remote access beyond fetch); only the remote tip hash was confirmed.
- Reproduction of the 14 errors on a pre-branch base commit (`ada3aac57` / `f02e8809f`) was not run.
- "No source executed by Acorn" was not audited.
- The note's claim that top-level public Acorn functions without test references are exactly the 9 committed queue targets is asserted by the passing test, but the count of 9 was not independently enumerated.

## Verdict

The Acorn code changes in this branch (`ca88721cc` indirect-call/rebind rule and `10ea01bd8` private-helper rename + restored import helpers) are supported by real test runs: the new tests fail on their parent commits and pass on `bee3297e9`, the 62 renames are pure renames with identical signatures, and `test_drain_record` no longer fails. The full suite at `bee3297e9` is **not green**: 1474 tests, 0 failures, 14 errors (all pre-existing by reproduction on `f02e880`). Do not treat as merge-ready until those 14 errors are resolved or explicitly accepted. The merge-readiness note is mostly accurate; its push-state line is stale (names `10ea01bd8` instead of `bee3297e9`) and should be corrected.

## 7. Follow-up (next job) findings

### 7.1 Stale push-state line fixed

The note's push-state line was corrected on `freebuff/acorn-wildcard-shadowing` to name the real tip. New tip after the note-only commit: `36b2f3fee7522f24f7cab17cf4af1eb31876a8b8`. Push result: `bee3297..36b2f3f  HEAD -> freebuff/acorn-wildcard-shadowing`. No code, tests, merge, or main push. The acorn branch tip is now `36b2f3fee7522f24f7cab17cf4af1eb31876a8b8`.

### 7.2 Sorting the 14 errors

Worker 6's patch (`collaboration/suite-doctor-round50b.patch`, tested on a throwaway copy of `bee3297e9`, not committed anywhere) was applied cleanly and the affected tests ran.

- Cleared by Worker 6's patch (11): `test_native_repair95` (2 errors: `test_groups`, `test_neural_beam`, `ValueError: group`) and `test_selfdev_import97` (9 errors, `NameError: ART`). The patch fixes a parameter-order bug in `fixture`/`fixtures` and adds a self-contained local fixture so the import tests no longer need CLI args.
- Cleared by a missing data file (3): `test_neural76.Specialist` (needs `neural76-output/digit-brain.pt`), `test_neural77.RouterTests.test_persisted_candidate` (needs `neural77-output/router.pt`), `test_reason81_weights.ActualWeights` (needs `trained76/digit-brain.pt`). These clear only if those weight files are present in the run environment.
- Real defect (0): none remain after the patch and the weight files.

After the patch, the suite drops from 14 errors to 3.

### 7.3 Base-commit reproduction

- The two fix commits' new tests were re-run on their immediate parents: the 15 indirect-call tests fail on `f02e880` (12 failures) and the 2 helper tests plus `test_drain_record` fail on `ca88721cc` (as reported in sections 2 and 3).
- Attempting to reproduce on an earlier base commit from before the Acorn work (`ada3aac57`, "Acorn 005") by cherry-picking `ca88721cc` and `10ea01bd8` did not apply (conflicts in `README.md`, `naroth/acorn.py`, `naroth/test_acorn.py`). So the fixes cannot be replayed cleanly onto that base; the failures were confirmed on the immediate parent commits instead, which are the latest commits before each fix.

### 7.4 "9 committed queue targets" count

The test `test_internal_helpers_stay_private_for_discovery` asserts the set of untested public Acorn functions equals exactly 9 names: `bind_signature`, `declaration`, `has_wildcard_import`, `identifier`, `imported_functions`, `module_aliases`, `name_shadowed`, `title`, `verified_signature`. The count 9 is correct and enforced by the passing test. Whether those 9 names are the same 9 entries in the committed queue was not independently cross-checked (no queue file found in the checkout); only the number is confirmed.

### 7.5 Verdict

Merge ready with listed fixes. Reason: the Acorn code changes are verified (new tests fail on parents and pass after; 62 renames are pure renames; `test_drain_record` passes), and the only remaining suite failures are 11 errors fixed by Worker 6's patch and 3 errors needing weight files in the environment. The branch is not green as-is (14 errors at `bee3297e9`), so it should not be merged until Worker 6's patch is applied and the 3 weight files are provided or those 3 errors are explicitly accepted. The merge-readiness note's push-state line is now corrected to tip `36b2f3fee7522f24f7cab17cf4af1eb31876a8b8`.

Counts: fixed (verified) = 2 fix commits / 17 new tests (14 fail on parent, 3 already pass); refused = 0 Acorn changes refused; unproven = 6 (Worker 6 fixes clearing errors, PR/merge status, base-commit reproduction beyond immediate parents, "no source executed" claim, 9 queue-target mapping, weight-file availability).
