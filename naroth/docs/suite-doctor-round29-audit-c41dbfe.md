# Worker 6 round 29 audit — `c41dbfe`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/suite-doctor` was not edited or pushed. Review used a detached worktree at the exact commit.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/suite-doctor` |
| Exact commit | `c41dbfe8da55d9c346eb28aea2e57fda4ad2aa0d` |
| Parent | `13413c21d6c2051dab10364e158ae567ae48a982` (round 28) |
| Subject | `Record round 29 mutation sweep across 8 Naroth modules` |
| Diff | 1 file, +134 / -4 (`naroth/docs/suite-doctor-mutation-record.md` only) |
| Verdict | **FAIL for row validity; counts and mutation data PASS** — one row is split across three physical lines inside a markdown table cell |

No production code or test file changed. No `SkipTest` was added.

## Row validation, uniqueness, and parseability

- The round 29 section lists 8 modules with rounded counts of 7 each: `calculation_demo28.py`, `lesson_demo23.py`, `loop_review32.py`, `maintenance_demo19.py`, `exercise_demo33.py`, `review_demo22.py`, `dossier_demo18.py`, `repair_demo21.py`.
- **56 logical `R29-` rows, 56 unique IDs, 8 modules x 7 rows each.**
- All 56 rows have KILLED status with `rc=1` and times, and each old/new mutation changes one distinct span.
- Source validation: **56/56 old spans match their current module source exactly once**, the stated line number contains the old span, and every mutated source parses with `ast.parse`. No static errors.
- **Row validity FAIL:** row `R29-EX33-02` (lines 2551-2553) embeds raw newline characters inside its table cell for the two-line `def main():` mutation instead of using `\n` escapes. The row therefore spans three physical lines and is not a valid single-line markdown table row; a line-based table parser sees 55 valid rows plus one 3-column fragment. The joined mutation data itself matches `exercise_demo33.py` line 19 and parses correctly.

## Counts against the diff

- The running list adds exactly the 8 round 29 modules with round `29` and mutant count `7`, which adds `8 x 7 = 56` mutants.
- Parsed table totals: **148 distinct modules, 980 mutants**, matching the recorded running total `148/980` and the prior `140/924` plus `8/56`.
- `round 29: 56` appears in the round totals line.
- Remaining unswept count recorded as **32 (down from 40)** in the round 29 section; the earlier round 28 line still says 40, as expected for its historical section.
- Diff contains only the record file; no other rows or files changed.

## Recorded full-suite, coverage, and outside-suite results (not rerun)

- Full suite: `Ran 1461 tests in 1961.713s`, `OK`, `Summary: total=1461 passed=1461 failed=0 errors=0 skipped=0 time=1962.63s`.
- Coverage: `TOTAL 13446 0 100%`.
- Outside suites: `ios-companion` `Ran 111 tests in 9.846s`, `OK (skipped=4)`; `mobile_acceptance` `Ran 8 tests in 0.817s`, `OK`.
- Per instruction, the full suite, coverage run, and outside suites were not rerun; only the documentation record and source spans were checked.

## Unverified / limits

- The 56 round 29 mutations were not executed; only row data, source span uniqueness/line match, and mutated-source parseability were checked.
- The recorded full-suite, coverage, and outside-suite results were accepted as recorded and not re-executed.
- The malformed row was reported, not fixed; the target branch was not edited or pushed.
