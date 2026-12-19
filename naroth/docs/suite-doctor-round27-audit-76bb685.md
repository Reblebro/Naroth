# Worker 6 round 27 audit — `76bb685`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branches were not edited or pushed. Static checks used a detached worktree at the exact commit.

## Exact commit and diff scope

| Field | Value |
| --- | --- |
| Branch | `work/suite-doctor` |
| Exact commit | `76bb6854d1ab0fc9da330b013adb5f453be95fb3` |
| Parent | `1456f7a65ba1f6c9b840c15b37120b6c559b579f` |
| Subject | `Record round 27 mutation sweep across 8 Naroth modules` |
| Diff | 2 files, +152 / -4 |
| Files | `naroth/docs/suite-doctor-mutation-record.md` (+151/-4), `naroth/test_atlas.py` (+1/-0) |
| Verdict | **PASS** (unverified items listed below) |

No production code changed and no `SkipTest` was added. The test change adds `self.assertEqual(db.execute('PRAGMA query_only').fetchone()[0],1)` inside the existing `AtlasTests.test_read_only_and_no_new_database` method, matching the record's survivor-strengthening explanation.

## Round 27 modules and 56 mutants

All 56 rows in the round 27 final results table were parsed and checked against source:

- **56 unique mutant IDs**, **8 distinct modules**, **7 mutants per module**:
  - `naroth/atlas.py`
  - `naroth/construction_demo29.py`
  - `naroth/flow_demo40.py`
  - `naroth/frame_demo45.py`
  - `naroth/handoff_demo26.py`
  - `naroth/feedback_demo27.py`
  - `naroth/synthesis_benchmark.py`
  - `naroth/atlas_demo.py`
- For every row, the old source text occurs exactly once in its module and at the stated line number.
- Every source and mutated Python source parses successfully.
- Every final row is recorded as `KILLED`; 0 source/record errors.
- The separate survivor table repeats `R27-ATLAS-03` and documents the added `PRAGMA query_only` assertion that kills it; the final results table includes the same ID once.

## Record totals and full-suite/coverage lines

- Final running module table: **132 data rows**, **132 unique module names**, mutant column sum **868**; 8 rows list round 27.
- Round totals across rounds 12–27: `[18, 55, 58, 58, 56, 56, 56, 56, 56, 56, 63, 56, 56, 56, 56, 56]`, sum **868** across 16 rounds; round 27 contributes 56 across 8 modules.
- The record line `Running totals across rounds 12-27: 132 distinct modules, 868 mutants` matches the table and round sums.
- Parent record totals were 124 distinct modules / 812 mutants; the commit adds 8 modules / 56 mutants.
- Unswept Naroth production Python files recorded: **48** (down from 56).
- Full-suite lines in the round 27 section:

```text
Ran 1461 tests in 1683.722s
OK
Summary: total=1461 passed=1461 failed=0 errors=0 skipped=0 time=1684.42s
```

- Coverage line: `TOTAL 13446 0 100%`.
- Outside-suite lines: `ios-companion`: `Ran 111 tests in 13.689s`, `OK (skipped=4)`; `mobile_acceptance`: `Ran 8 tests in 0.927s`, `OK`.

The record also documents that the first full-suite attempt failed one static-analysis assertion because the first strengthened assertion used `atlas.scalar`, then was changed to the direct `db.execute` check shown in the diff before the final full-suite run. That explanation matches the committed test change.

## Focused tests run

At `76bb685` in the detached worktree:

- `test_atlas.AtlasTests.test_read_only_and_no_new_database`: `Ran 1 test in 0.049s`, `OK`, exit `0`.
- `test_backlog_round8.LocalScriptEdgeTests.test_verification_demo20_entrypoint_redirects_report`: `Ran 1 test in 23.265s`, `OK`, exit `0`.

These are the two tests named in the record's survivor-strengthening and first-full-suite-attempt notes.

## Unverified / limits

- The full 1461-test suite, coverage run, ios-companion tests, and mobile acceptance tests were checked against the record only and were not re-executed.
- All 56 round 27 rows were checked statically against source and the record; the mutants were not re-executed one by one. The `R27-ATLAS-03` mutant kill is supported by the static `PRAGMA query_only` assertion plus the focused atlas test pass, not by a separate mutated run.
- Exact per-mutant timings in the record were not rechecked.
- No merge, deployment, or target-branch edit was done.

## Fetched tips

Last checked 2026-12-19 after the audit via the GitHub branch API:

- `work/suite-doctor`: `76bb6854d1ab0fc9da330b013adb5f453be95fb3` (audited here; round 27).
- `work/laptop-coding-cli`: `fd2a2e5716d08b7b32faa8d3ddd19147ec7c9f76` (unchanged at last check; batch 21 not yet pushed).
- `work/selfdev-champ`: `d839946a3f90e65584ac86f695085db2d3e1c8be` (unchanged; no next kind pushed).
- `freebuff/acorn-wildcard-shadowing`: `d30f6cecdd00ef7ff8e723aa2e3bcf9767b40561` (unchanged; no Acorn closeout pushed).
