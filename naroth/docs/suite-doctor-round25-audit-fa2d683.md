# Worker 6 round 25 audit — `fa2d683`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branches were not edited or pushed. Static checks used a detached worktree at the exact commit.

## Exact commit and diff scope

| Field | Value |
| --- | --- |
| Branch | `work/suite-doctor` |
| Exact commit | `fa2d683a1ad849f1034ed255bd7a195b3a4200cc` |
| Parent | `3c05d3119e9825c1c3d9dc1dfb538cbfd1c9238b` |
| Subject | `Record round 25 mutation sweep across 8 Naroth modules` |
| Diff | 1 file, +133/-4 |
| File | `naroth/docs/suite-doctor-mutation-record.md` |
| Verdict | **PASS** |

The diff is record-only. No production code, test code, or documentation outside the mutation record changed.

## Round 25 modules and 56 mutants

All 56 rows in the round 25 results table were parsed and checked against source:

- **56 unique mutant IDs**, **8 distinct modules**, **7 mutants per module**:
  - `naroth/fast_decode.py`
  - `naroth/runtime_regression.py`
  - `naroth/balanced.py`
  - `naroth/project_structure.py`
  - `naroth/overnight_candidate.py`
  - `naroth/activity_monitor.py`
  - `naroth/selfdev_policy97.py`
  - `naroth/neural77.py`
- For every row, the old source text occurs exactly once in its module and at the stated line number.
- For every row, old text differs from new text.
- Every source and mutated Python source parses successfully.
- Every final row is recorded as `KILLED`; 0 source/record errors.
- The escaped pipe in `R25-SP97-02` decodes to `|`; it is not a source/record error.

## Record totals and full-suite/coverage lines

- Final module table: **116 data rows**, **116 unique module names**, mutant column sum **756**.
- Round totals across rounds 12–25: `[18, 55, 58, 58, 56, 56, 56, 56, 56, 56, 63, 56, 56, 56]`, sum **756** across 14 rounds; round 25 contributes 56 across 8 modules.
- The record line `Running totals across rounds 12-25: 116 distinct modules, 756 mutants` matches the table and round sums.
- Unswept mutants recorded: **64** (down from 72).
- Full-suite line in the record:

```text
Ran 1461 tests in 1712.594s
OK
Summary: total=1461 passed=1461 failed=0 errors=0 skipped=0 time=1713.34s
```

- Coverage line: `TOTAL 13446 0 100%`.
- Outside-suite lines: `ios-companion`: `Ran 111 tests in 9.883s`, `OK (skipped=4)`; `mobile_acceptance`: `Ran 8 tests in 0.772s`, `OK`.

These lines match the recorded report. The full suite and coverage were not rerun in this audit.

## Unverified / limits

- The full 1461-test suite, coverage run, ios-companion tests, and mobile acceptance tests were checked against the record only and were not re-executed.
- All 56 round 25 rows were checked statically against source and the record; the mutants were not re-executed one by one.
- Exact per-mutant timings in the record were not rechecked.
- No merge, deployment, or target-branch edit was done.

## Fetched tips

- `work/suite-doctor`: `fa2d683a1ad849f1034ed255bd7a195b3a4200cc`, audited here.
- `work/laptop-coding-cli`: `59006f7dc113ecc7d467dc6d35c890e71a91f812`, audited separately.
- `freebuff/acorn-wildcard-shadowing`: `21a80d5577e245ba2abb80199c7b5d5706a8f7a9`, audited separately.
- `work/selfdev-champ`: `d839946a3f90e65584ac86f695085db2d3e1c8be` is a newer tip; not audited in this job.
