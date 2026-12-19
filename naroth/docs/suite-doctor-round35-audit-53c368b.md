# Suite-doctor round 35 audit — `53c368b`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/suite-doctor` was not edited or pushed. Review used a detached worktree at the exact commit; only a verifier tool and its test file were added.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/suite-doctor` |
| Exact audited commit | `53c368bc3d27653545474eec682114ffd06255bd` |
| Parent | `3be3655e8243783f1fc21f316a848c61e06d1dd4` (round 34) |
| Subject | `Add mutation record verifier and tests` |
| Diff | 2 files, +696 / -0 (`naroth/tools/verify_mutation_record.py`, new `naroth/test_verify_mutation_record.py`) |
| Verdict | **PASS** for round 35 at `53c368b`; verifier passes the real record and independently fails on split row, duplicate ID, stale span, and wrong total |

No production code, record file, or existing test file changed.

## Verifier behavior checked

`naroth/tools/verify_mutation_record.py` checks one-physical-line rows, unique round IDs, old spans matching current source once, running totals (module rows, round breakdown, declared module/mutant counts), swept Python modules having rows, and the unswept production Python list. It reads the record without running mutants and writes no target files.

Independent runs from `naroth/` with `python3 -B tools/verify_mutation_record.py`:

- Real record: exit `0`, `OK: verified 1255 mutation rows, 179 modules, 1210 mutants, unswept production Python files: none`.
- Split row (split the first `R34-SET-01` row across physical lines in a temporary copy): exit `1`, output reports `split row` (3 problems, including the split row).
- Duplicate ID (change `R34-SET-01` to `R34-SET-02` in a temporary copy): exit `1`, output reports `duplicate mutation ID R34-SET-02 (first used at line 3183)`.
- Stale span (alter the old side of `R34-SET-01` in a temporary copy): exit `1`, output reports `stale old span in settings.py: expected exactly 1 source match, found 0 (raw match counts [0, 0])`.
- Wrong total, module count (`179` -> `180` distinct modules in a temporary copy): exit `1`, output reports `running total mismatch: declared 180 distinct modules but running list has 179 rows`.
- Wrong total, mutant count (`1210` -> `1211` in a temporary copy): exit `1`, output reports both declared-mutant mismatch and round-breakdown mismatch (`2 problem(s)`).

The record itself was not edited by any test; all mutated copies lived in temporary directories.

## Checks run

- `python3 -B -m unittest -q test_verify_mutation_record` at `53c368b`: **11 tests OK in 0.029 s**, exit `0`. The suite includes clean-real-record pass, split-row failure, duplicate-ID failure, stale-span failure, wrong-total failure, missing-module-row, missing-unswept, missing-source, malformed-structure, missing-record, and CLI entrypoint checks.
- Real-record verifier run: exit `0` with counts `1255` rows / `179` modules / `1210` mutants / unswept `none`.
- Independent temporary-copy failure runs for split row, duplicate ID, stale span, and wrong total as above.
- `git diff --check HEAD^ HEAD`: OK.
- Target checkout remained unchanged by the verifier tests and temporary runs.

## Not rerun / could not verify

- The recorded full Naroth suite and coverage report were not rerun; this commit did not change the record or production code, and the verifier is a standalone tool plus tests.
- The verifier was exercised on the real record and targeted malformed copies, not on every possible malformed markdown variant.
- No target-branch edit, merge, or push was done.
