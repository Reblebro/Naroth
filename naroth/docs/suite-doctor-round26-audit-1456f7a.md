# Worker 6 round 26 audit — `1456f7a`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branches were not edited or pushed. Static checks used a detached worktree at the exact commit.

## Exact commit and diff scope

| Field | Value |
| --- | --- |
| Branch | `work/suite-doctor` |
| Exact commit | `1456f7a65ba1f6c9b840c15b37120b6c559b579f` |
| Parent | `fa2d683a1ad849f1034ed255bd7a195b3a4200cc` |
| Subject | `Record round 26 mutation sweep across 8 Naroth modules` |
| Diff | 1 file, +132 / -4 |
| File | `naroth/docs/suite-doctor-mutation-record.md` |
| Verdict | **PASS** |

The diff is record-only. No production code, test code, or documentation outside the mutation record changed.

## Round 26 modules and 56 mutants

All 56 rows in the round 26 results table were parsed and checked against source:

- **56 unique mutant IDs**, **8 distinct modules**, **7 mutants per module**:
  - `naroth/benchmark.py`
  - `naroth/runtime_profile.py`
  - `naroth/retrieval_benchmark.py`
  - `naroth/intelligence.py`
  - `naroth/naroth_train98.py`
  - `naroth/collaboration_dashboard.py`
  - `naroth/selfdev_discovery97.py`
  - `naroth/selfdev_resource97.py`
- For every row, the old source text occurs exactly once in its module and at the stated line number.
- For every row, old text differs from new text.
- Every source and mutated Python source parses successfully.
- Every final row is recorded as `KILLED`; 0 source/record errors.
- `R26-RBEN-01` contains a literal `\n` escape inside a Python string in the record; it matches the source text at `retrieval_benchmark.py:16` exactly and is not a record error.

## Record totals and full-suite/coverage lines

- Final running module table: **124 data rows**, **124 unique module names**, mutant column sum **812**; 8 rows list round 26.
- Round totals across rounds 12–26: `[18, 55, 58, 58, 56, 56, 56, 56, 56, 56, 63, 56, 56, 56, 56]`, sum **812** across 15 rounds; round 26 contributes 56 across 8 modules.
- The record line `Running totals across rounds 12-26: 124 distinct modules, 812 mutants` matches the table and round sums.
- Parent record totals were 116 distinct modules / 756 mutants; the commit adds 8 modules / 56 mutants.
- Unswept Naroth production Python files recorded: **56** (down from 64).
- Full-suite lines in the round 26 section:

```text
Ran 1461 tests in 1823.769s
OK
Summary: total=1461 passed=1461 failed=0 errors=0 skipped=0 time=1824.46s
```

- Coverage line: `TOTAL 13446 0 100%`.
- Outside-suite lines: `ios-companion`: `Ran 111 tests in 10.323s`, `OK (skipped=4)`; `mobile_acceptance`: `Ran 8 tests in 0.878s`, `OK`.

These recorded lines match the round 26 record; the full suite and coverage were not rerun in this audit.

## Unverified / limits

- The full 1461-test suite, coverage run, ios-companion tests, and mobile acceptance tests were checked against the record only and were not re-executed.
- All 56 round 26 rows were checked statically against source and the record; the mutants were not re-executed one by one.
- Exact per-mutant timings in the record were not rechecked.
- No merge, deployment, or target-branch edit was done.

## Fetched tips

Last checked 2026-12-19 after the audit via the GitHub branch API; no newer commits were present:

- `work/suite-doctor`: `1456f7a65ba1f6c9b840c15b37120b6c559b579f` (audited here; no round 27 pushed).
- `work/laptop-coding-cli`: `fd2a2e5716d08b7b32faa8d3ddd19147ec7c9f76` (batch 20; audited separately; no batch 21 pushed).
- `work/selfdev-champ`: `d839946a3f90e65584ac86f695085db2d3e1c8be` (unchanged; previously audited; no next kind pushed).
- `freebuff/acorn-wildcard-shadowing`: `d30f6cecdd00ef7ff8e723aa2e3bcf9767b40561` (unchanged; no Acorn closeout commit pushed).
