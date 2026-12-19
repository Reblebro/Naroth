# Suite-doctor round 34 audit — `3be3655`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/suite-doctor` was not edited or pushed. Review used a detached worktree at the exact commit; only the record and new settings test changed.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/suite-doctor` |
| Exact audited commit | `3be3655e8243783f1fc21f316a848c61e06d1dd4` |
| Parent | `c060d5e39750e142cae1160843ef4f8fe9051221` (round 33) |
| Subject | `Add settings HOME reload tests and record round 34 sweep` |
| Diff | 2 files, +119 / -4 (`naroth/docs/suite-doctor-mutation-record.md`, new `naroth/test_settings.py`) |
| Verdict | **PASS** for round 34 at `3be3655`; the final unswept production list is empty |

No production code changed. `naroth/test_settings.py` is a new test file with two reload tests; no existing test was weakened and no `SkipTest` was added.

## Round 34 rows and totals

- 6 `R34-SET-*` rows at lines 3183–3188, all on `settings.py:4`; every row is one physical table line with four columns, exact `KILLED (rc=1, <time>s)` form, unique IDs, matching old span once in source, differing old/new, and parsing after mutation.
- Running list has 179 module rows, with `settings.py | 34 | 6` at line 839; mutant-count sum is 1210. Totals line 859 states **179 distinct modules, 1210 mutants**; round 34 adds 1 module and 6 mutants.
- Final unswept line 3227 states **none** for Naroth production Python files and keeps `naroth/selfdev_checks/probe.py` outside the production sweep list.
- Independent inventory at `3be3655`: 165 root production `.py` files (excluding `test_*.py` and `__init__.py`); all 165 are in the running list, so zero root production files are unswept. `probe.py` is the only nested non-test Python file and is non-production.
- The new test file `naroth/test_settings.py` defines `SettingsTests` with an override reload test and a default-home reload test. It exercises `SETH_NATIVE_HOME` and `Path.home` via reload, and `tearDown` reloads the module to restore state.

## Checks run

- Static row validation at exact `3be3655`: 6/6 rows valid, 6 unique IDs, module `settings.py` × 6, old spans match once at line 4, mutated sources parse, running list 179 rows summing to 1210, totals 179/1210, only record + new test changed.
- Focused baseline `test_settings.SettingsTests` in a disposable copy: **2 tests OK** (exit 0).
- Independent mutant execution in a disposable `/tmp` copy with the recorded old/new strings: baseline exit 0; **all 6 mutants killed** with exit 1 (`R34-SET-01` failures=1, `02` failures=2, `03` failures=2, `04` failures=2, `05` failures=1, `06` failures=1). This matches `6 killed, 0 survived`.
- Outside suites rerun from `3be3655`: iOS `Ran 111 tests in 7.677s`, `OK (skipped=4)`; mobile `Ran 8 tests in 0.649s`, `OK`. Both match the recorded claims.

## Not rerun / could not verify

- The recorded round 34 full-suite run (`Ran 1463 tests in 1685.148s`, `OK`) and coverage report (`TOTAL 13446 0 100%`) were not rerun; no separate full-suite or coverage log files exist in the commit.
- No target-branch edit, merge, or push was done.
