# Suite-doctor round 33 audit — `c060d5e`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/suite-doctor` was not edited or pushed. Review used a detached worktree at the exact commit; only the record file changed.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/suite-doctor` |
| Exact audited commit | `c060d5e39750e142cae1160843ef4f8fe9051221` |
| Parent | `71bcdcd6fdbb8cd5397c7103a0c58827fcdbdc7c` (round 32) |
| Subject | `Record round 33 mutation sweep across 6 Naroth modules` |
| Diff | 1 file, +146 / -4 (`naroth/docs/suite-doctor-mutation-record.md` only) |
| Verdict | **PASS** for round 33 at `c060d5e`; final unswept accounting is honest: 8 after round 32, 6 swept in round 33, 1 named production file left (`naroth/settings.py`), plus `naroth/selfdev_checks/probe.py` named as non-production |

Changed files: `naroth/docs/suite-doctor-mutation-record.md` only. No production code, test file, or other file changed.

## Round 33 rows and modules

- 56 `R33-` rows at lines 3062–3117. Every row is one physical table line with four columns and the exact `KILLED (rc=1, <time>s)` form; 56 unique IDs.
- 6 modules, matching the stated allocation in the scope section:
  `cognition_train97.py` 8, `multiplicity_worker99.py` 9, `naroth_reserve98.py` 4, `native_repair95.py` 12, `praxis100.py` 12, `praxis_worker100.py` 11 (total 56).
- Every old span matches its current source exactly once at the stated line; every old/new pair differs; every mutated Python source parses with `ast.parse`.
- `R33-C97-06` (line 3067) contains `\n` inside its code span. Decoding that escape to a newline gives an old span that matches `cognition_train97.py` once at line 56; the mutation applies as written.
- Running list at lines 679–856 has 178 module rows and the mutant-count column sums to 1204. Totals line 858 states **178 distinct modules, 1204 mutants**; round 33 adds 6 modules and 56 mutants. Every added module appears once with round `33`.
- No prior round row changed; all 56 round 33 probes are recorded as first-pass killed, with no corrections or equivalent-code exclusions.

## Unswept accounting

- The end of the round 32 section (line 3015) states **8** remaining unswept Naroth production Python files. The round 33 scope section (lines 3017–3056) names the 6 modules swept above and names the two prior remaining files not swept:
  - `naroth/settings.py` is production code, but its only executable line defines `HOME` from `SETH_NATIVE_HOME` and `Path.home()`. No existing test asserts the environment override or default path (a search finds `SETH_NATIVE_HOME` only in `settings.py`), so mutations to that line survive the existing focused tests; it is untestable without a test edit, and no test was edited.
  - `naroth/selfdev_checks/probe.py` is an owner-controlled unittest probe harness mounted read-only outside the candidate and run as external checks; no production module imports it, and it is not counted as production code.
- The final line (3149) states **1** remaining unswept Naroth production Python file, named `naroth/settings.py` with that reason, and notes `probe.py` remains outside the production sweep list.
- Independent inventory at `c060d5e`: `naroth/*.py` excluding `test_*.py` and `__init__.py` has 165 files; 164 are in the running list; the only unswept root file is `settings.py`. The only nested non-test Python file is `selfdev_checks/probe.py`. Thus the count and named list are honest.

## Checks run

- Static row validation at exact `c060d5e`: 56/56 rows valid, 56 unique IDs, 6 modules with the stated 8/9/4/12/12/11 allocation, every old span matches source once at the stated line, every mutated source parses, running list 178 rows summing to 1204, totals 178/1204, only record file changed.
- Independent unswept inventory and `settings.py`/`probe.py` reference checks as described above.
- Outside suites rerun from `c060d5e`: iOS `Ran 111 tests in 7.674s`, `OK (skipped=4)`; mobile `Ran 8 tests in 0.677s`, `OK`. Both match the recorded claims.

## Not rerun / could not verify

- The recorded round 33 full-suite run (`Ran 1461 tests in 1740.042s`, `OK`) and coverage report (`TOTAL 13446 0 100%`) were not rerun; no separate full-suite or coverage log files exist in the commit.
- The 56 round 33 mutants were statically validated but not all 56 were re-applied and executed; the recorded kill times and final sweep result rely on the record.
- The claim that mutations to `settings.py` survive existing focused tests was checked by source/test inspection, not by executing surviving mutants.
- No target-branch edit, merge, or push was done.
