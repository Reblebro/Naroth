# Worker 6 round 30 audit — `55d25d9`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/suite-doctor` was not edited or pushed. Review used a detached worktree at the exact commit.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/suite-doctor` |
| Exact commit | `55d25d9ed010d1318fee180095c04280ba15c898` |
| Parent | `c41dbfe8da55d9c346eb28aea2e57fda4ad2aa0d` (round 29) |
| Subject | `Record round 30 mutation sweep across 8 Naroth modules` |
| Diff | 1 file, +133 / -4 (`naroth/docs/suite-doctor-mutation-record.md` only) |
| Verdict | **PASS** — all 56 rows are single-line, unique, source-valid; totals match the diff; recorded suite claims are consistent and outside suites match |

No production code or test file changed. No `SkipTest` was added.

## Row validation, uniqueness, and parseability

- The round 30 section starts at line 2620 and lists 8 modules with 7 probes each: `lesson_demo24.py`, `retrieval_curriculum.py`, `pair_demo30.py`, `regression29.py`, `selfdev_historical97.py`, `praxis_select100.py`, `multiplicity_select99.py`, and `praxis_eval100.py`.
- **56 logical `R30-` rows, 56 unique IDs, 8 modules x 7 rows each.**
- **Every row is one physical table line** (lines 2652–2707), starts and ends with `|`, has 4 columns, and matches the exact row form `| ID | \`module.py:line\` | \`old\` -> \`new\` | KILLED (rc=1, time) |`. No raw newline split exists (the round 29 failure is fixed).
- All 56 rows have KILLED status with `rc=1` and times; every old span differs from its new span.
- **Source validation: 56/56 old spans match their current module source exactly once**, the stated line number contains the old span, and every mutated source parses with `ast.parse`. No static errors.

## Counts against the diff

- The running table adds exactly the 8 round 30 modules, each with round `30` and mutant count `7`: `8 x 7 = 56` new mutants. No prior running-list row was removed or changed.
- Running table before: 148 distinct modules, 980 mutants. After: **156 distinct modules, 1036 mutants** (sum of the parsed mutant counts is 1036). The totals line at 836–837 records `156 distinct modules, 1036 mutants` and includes `round 30: 56`.
- Remaining unswept count recorded at line 2739 as **24 (down from 32)**; the earlier round 29 line still says 32 as expected for its historical section.
- Diff contains only the record file; no other rows or files changed.

## Recorded full-suite, coverage, and outside-suite results

Recorded in the round 30 section (lines 2712–2735):

- Full suite: `Ran 1461 tests in 1864.764s`, `OK`, `Summary: total=1461 passed=1461 failed=0 errors=0 skipped=0 time=1865.62s`.
- Coverage: `TOTAL 13446 0 100%`.
- `ios-companion`: `Ran 111 tests in 11.855s`, `OK (skipped=4)`; the four skips are recorded as conditional on `/mnt/data` in `test_offline_update.py` (x2), `test_updater.py` (x1), and `test_self_development.py` (x1).
- `mobile_acceptance`: `Ran 8 tests in 0.907s`, `OK`.

Verification performed:

- No separate log files or coverage data files are present in the target tree, and GitHub reports no check runs for `55d25d9`; there are no external logs beyond the recorded lines in the record.
- Because production and test files are unchanged from rounds 28–29, the recorded full-suite count (1461), coverage total (13446, 100%), and outside-suite counts (111/8) are consistent with the earlier records. Recorded lines match the documented commands and timings are plausible.
- Outside suites were rerun from the exact worktree: **ios-companion 111 tests OK (skipped=4) in 8.809s**, and **mobile_acceptance 8 tests OK in 0.739s**. Source inspection confirms the four skip gates are the `/mnt/data` conditional skips in `test_offline_update.py` (x2), `test_updater.py` (x1), and `test_self_development.py` (x1).
- Per instruction, the full suite and coverage run were not rerun; the coverage claim is accepted only as recorded and cross-checked for consistency.

## Unverified / limits

- The 56 round 30 mutations were not executed; only row data, single-line format, ID uniqueness, source-span uniqueness/line match, and mutated-source parseability were checked.
- The full-suite and coverage claims were not independently reproduced; no separate coverage log or `.coverage` artifact exists in the tree.
- The malformed-row issue from round 29 is fixed by inspection; no target-branch edit, merge, or push was done.
