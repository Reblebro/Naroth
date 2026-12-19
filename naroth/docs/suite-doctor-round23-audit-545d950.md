# Worker 6 round 23 audit — `545d950`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branches were not edited or pushed. Static checks used a detached worktree at the exact commit; focused tests and the survivor mutant ran in a disposable extracted copy at the same commit.

## Exact commit and diff scope

| Field | Value |
| --- | --- |
| Branch | `work/suite-doctor` |
| Exact commit | `545d950568f732a81c51fce0c22889b506a53f61` |
| Parent | `c53446cca4cbede1767ab11036e50c5a3ff0754c` |
| Subject | `Round 23: sweep 8 Naroth modules with 56 killed mutants` |
| Diff | 2 files, +152/-5 |
| Verdict | **PASS** |

| File | Insertions | Deletions |
| --- | ---: | ---: |
| `naroth/docs/suite-doctor-mutation-record.md` | 151 | 4 |
| `naroth/tests/test_calculation_audit37.py` | 1 | 1 |

No production code changed. Only the mutation record and the strengthened test changed.

## Round 23 modules and 56 mutants

All 56 table rows in the round 23 results section were parsed and checked against source:

- **56 unique mutant IDs**, **8 distinct modules**, **7 mutants per module**:
  - `naroth/calculation_audit.py`
  - `naroth/calculation_exercise.py`
  - `naroth/calculation_practice.py`
  - `naroth/crash_frames.py`
  - `naroth/flow_brief.py`
  - `naroth/function_flow.py`
  - `naroth/task_memory.py`
  - `naroth/topic_ground.py`
- For every row, the old source text occurs exactly once in its module and at the stated line number.
- For every row, old text differs from new text.
- Every mutated Python source parses successfully with `ast.parse`.
- Every record row is marked `KILLED (rc=1, ...)`; no survivor, equivalent, or timeout rows exist in the final table.
- The later survivor table repeats `R23-CAUD-03` to describe the first-sweep survivor; the final results table has exactly 56 rows.

## `R23-CAUD-03` survivor fix

- Source check in `naroth/calculation_audit.py:37`: `if any('error' in r for r in expected):`
- Mutant: `if False:`
- Test change in `naroth/tests/test_calculation_audit37.py`:

```python
        with self.assertRaisesRegex(ValueError, 'Reference fails within the audit domain'):a.audit('def f(x):return 1//x',VAR,SUITE,AX)
```

The literal `Reference fails within the audit domain` is present in both the test and the production source. This is a real literal assertion, not a skip or a generic catch. The old plain `assertRaises(ValueError)` is gone.

The full `tests.test_calculation_audit37` module passed on the disposable copy at baseline. With `R23-CAUD-03` applied, the module failed: `rc=1`, 13 tests run, `FAILED (failures=1)`. The source was restored and its SHA-256 matched the original.

## Record totals — 100 modules / 644 mutants

- The final module table has **100 data rows**, **100 unique module names**, and its mutant column sums to **644**.
- The round totals in the record are: 18, 55, 58, 58, 56, 56, 56, 56, 56, 56, 63, 56 for rounds 12–23.
- Their sum is **644** across 12 rounds.
- Round 23 contributes **56** mutants across **8** modules.
- These values match the record's line: `Running totals across rounds 12-23: 100 distinct modules, 644 mutants`.

## Focused tests on disposable copy

Command from the disposable copy's `naroth/`:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest -q \
  tests.test_calculation_audit37 tests.test_calculation_exercise33 \
  tests.test_calculation_practice34 tests.test_crash_frames45 \
  tests.test_flow_brief41 tests.test_function_flow39 \
  test_tasks test_topic_ground
```

Result:

```text
Ran 73 tests in 8.007s
OK
```

The 73 focused tests match the record's stated baseline count and cover all 8 modules.

## Unverified / limits

- The full 1461-test `run_full_suite.py` was not rerun, per instruction. Its reported 1461-test run, coverage total, and separate ios-companion/mobile runs were not rechecked here.
- All 56 round 23 rows were checked statically against source and the record, and all matched. Only `R23-CAUD-03` was executed as a mutant in this audit; the other 55 rows were not re-executed one by one.
- The record's exact per-mutant timings were not rechecked.
- No merge, deployment, or target-branch edit was done.
