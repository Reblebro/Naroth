# Suite-doctor round 32 audit — `71bcdcd`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/suite-doctor` was not edited or pushed. Review used a detached worktree at the exact commit; only the record file changed.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/suite-doctor` |
| Exact audited commit | `71bcdcd6fdbb8cd5397c7103a0c58827fcdbdc7c` |
| Parent | `d068b7edbcc611a3c5be11bd4eb444f51b251237` (round 29 row join fix) |
| Subject | `Record round 32 mutation sweep across 8 Naroth modules` |
| Diff | 1 file, +135 / -4 (`naroth/docs/suite-doctor-mutation-record.md` only) |
| Verdict | **PASS** for round 32 at `71bcdcd` |

Changed files: `naroth/docs/suite-doctor-mutation-record.md` only. No production code, test file, or other file changed.

## Round 32 rows and modules

- 56 `R32-` rows at lines 2922–2977. Every row is one physical table line with four columns and the exact `KILLED (rc=1, <time>s)` form.
- 56 unique IDs, 7 rows for each of the 8 named modules:
  `approve_context89.py`, `multiplicity99.py`, `native.py`, `native_conversation68.py`, `native_repair92.py`, `praxis_plan100.py`, `seth_code91.py`, `synthesis.py`.
- Every old span matches its current source exactly once at the stated line; every old/new pair differs; every mutated Python source parses with `ast.parse`.
- Running list has 172 module rows and the mutant-count column sums to 1148. Totals line 852 states **172 distinct modules, 1148 mutants**; round 32 adds 8 modules and 56 mutants. Unswept line 3015 states **8** (down from 16).
- The round 32 diff changes only the record file; the new section is added at the end and the running list gains the 8 new module rows. The parent `d068b7e` already has the former split `R29-EX33-02` row joined onto one physical line at line 2575, and all seven `R29-EX33-*` rows now have four columns.
- No corrections or equivalent-code exclusions are claimed for round 32; all 56 probes are recorded as first-pass killed.

## Checks run

- Static row validation at exact `71bcdcd`: 56/56 rows valid, 56 unique IDs, 8 modules × 7 rows, every old span matches source once at the stated line, every mutated source parses, totals 172/1148, running list sum 1148, only record file changed.
- Outside suites rerun from `71bcdcd`: iOS `Ran 111 tests in 7.818s`, `OK (skipped=4)`; mobile `Ran 8 tests in 0.656s`, `OK`. Both match the recorded claims.

## Not rerun / could not verify

- The recorded round 32 full-suite run (`Ran 1461 tests in 1853.829s`, `OK`) and coverage report (`TOTAL 13446 0 100%`) were not rerun; no separate full-suite or coverage log files exist in the commit.
- The 56 round 32 mutants were statically validated but not all 56 were re-applied and executed; the recorded kill times and final sweep result rely on the record.
- No target-branch edit, merge, or push was done.
