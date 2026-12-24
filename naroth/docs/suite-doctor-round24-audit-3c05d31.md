# Worker 6 round 24 audit — `3c05d31`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branches were not edited or pushed. Static checks used a detached worktree at the exact commit; focused tests and the two survivor mutants ran in a disposable extracted copy at the same commit.

## Exact commit and diff scope

| Field | Value |
| --- | --- |
| Branch | `work/suite-doctor` |
| Exact commit | `3c05d3119e9825c1c3d9dc1dfb538cbfd1c9238b` |
| Parent | `545d950568f732a81c51fce0c22889b506a53f61` |
| Subject | `Record round 24 mutation sweep across 8 Naroth modules` |
| Diff | 3 files, +162/-19 |
| Verdict | **PASS** |

| File | Insertions | Deletions |
| --- | ---: | ---: |
| `naroth/docs/suite-doctor-mutation-record.md` | 146 | 4 |
| `naroth/test_batch_decode_main.py` | 15 | 14 |
| `naroth/test_topics.py` | 1 | 1 |

No production code changed. No `SkipTest` was added.

## Round 24 modules and 56 mutants

All 56 rows in the round 24 final results table were parsed and checked against source:

- **56 unique mutant IDs**, **8 distinct modules**, **7 mutants per module**:
  - `naroth/acorn.py`
  - `naroth/batch_decode.py`
  - `naroth/identifiers.py`
  - `naroth/reading_trace.py`
  - `naroth/curriculum.py`
  - `naroth/develop.py`
  - `naroth/wiki.py`
  - `naroth/waypoints.py`
- For every row, the old source text occurs exactly once in its module and at the stated line number.
- For every row, old text differs from new text.
- Every mutated Python source parses successfully with `ast.parse`.
- Every final row is recorded as `KILLED`; 0 source/record errors.
- The record notes an initial malformed mutation span for `R24-WP-06` that was corrected before the final sweep.

## Two survivor fixes

Both fixes are real literal assertions in existing tests:

- **`R24-BATCH-01`** (`naroth/batch_decode.py:12`, `not 1<=batch_size<=32` -> `not 2<=batch_size<=32`):
  - `naroth/test_batch_decode_main.py` now runs both `--batch-size 1` and `--batch-size 2`.
  - It keeps literal assertions for `len(rows) == 2`, the exact prompt list, and string completion types.
  - Executed on the disposable copy: `test_batch_decode_main` failed with `rc=1` (`FAILED (errors=1)`). Source restored and SHA-256 matched.
- **`R24-WIKI-07`** (`naroth/wiki.py:75`, escaped heading title -> raw title):
  - `naroth/test_topics.py` adds literal `self.assertNotIn('<script>', p)` to `Topics.test_wiki_escape`.
  - Executed on the disposable copy: `test_topics` failed with `rc=1` (`FAILED (failures=1)`). Source restored and SHA-256 matched.

## Focused tests on disposable copy

Selected focused modules from the disposable copy's `naroth/`:

```text
test_acorn test_batch_decode_main test_identifiers tests.test_reading_trace38
test_curriculum test_develop test_topics test_workflow
```

Result:

```text
Ran 61 tests in 53.596s
OK
```

## Record totals and full-suite line

- The final module table has **108 data rows**, **108 unique module names**, and the mutant column sums to **700**.
- Round totals in the record are: 18, 55, 58, 58, 56, 56, 56, 56, 56, 56, 63, 56, 56 for rounds 12–24.
- Their sum is **700** across 13 rounds; round 24 contributes 56 across 8 modules.
- The record line is `Running totals across rounds 12-24: 108 distinct modules, 700 mutants`, matching the table and round sums.
- The round 24 full-suite line in the record is:

```text
Ran 1461 tests in 1629.229s
OK
Summary: total=1461 passed=1461 failed=0 errors=0 skipped=0 time=1630.02s
```

This matches the report's "1461 tests, 1629 s" line (1629.229 s run time, 1630.02 s summary time). The record also lists coverage `TOTAL 13446 0 100%`, ios-companion `111` tests with 4 pre-existing skips, and mobile_acceptance `8` tests.

## Fetched tips

- `work/suite-doctor`: `3c05d3119e9825c1c3d9dc1dfb538cbfd1c9238b`, audited here.
- `work/selfdev-champ`: still `981ada50ee45c1084e03f861485e9ed8a8222d83`; no newer Worker 9 commit.
- `work/laptop-coding-cli`: still `46f30a9d47a22db900ba90124d03f2f49b8d5f8f`; no batch 18 commit at `82e32a9` or later was pushed.

## Unverified / limits

- The full 1461-test suite was not rerun, per instruction. Its reported 1461-test run, coverage total, and outside-suite runs were checked against the record only.
- All 56 round 24 rows were checked statically against source and the record. Only the two survivor mutants were executed in this audit; the other 54 rows were not re-executed one by one.
- Exact per-mutant timings in the record were not rechecked.
- No merge, deployment, or target-branch edit was done.
