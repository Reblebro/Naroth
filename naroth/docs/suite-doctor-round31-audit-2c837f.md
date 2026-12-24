# Suite-doctor round 31 audit — `2c837f`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/suite-doctor` was not edited or pushed. Review used detached worktrees at the exact commits; only record files changed.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/suite-doctor` |
| Exact audited commit | `2c837fba3d244c4180004a6fb78e8dbde8a91478` |
| Parent | `55d25d9ed010d1318fee180095c04280ba15c898` (round 30) |
| Subject | `Record round 31 mutation sweep across 8 Naroth modules` |
| Diff | 1 file, +145 / -4 (`naroth/docs/suite-doctor-mutation-record.md` only) |
| Verdict | **PASS** for round 31 at `2c837f`; the older `R29-EX33-02` row format defect is still open at line 2567 of this exact commit, and newer child `d068b7e` fixes it |

Changed files: `naroth/docs/suite-doctor-mutation-record.md` only. No production code, test file, or other file changed.

## Round 31 rows and modules

- 56 `R31-` rows at lines 2793–2848. Every row is one physical table line with four columns and the exact `KILLED (rc=1, <time>s)` form.
- 56 unique IDs, 7 rows for each of the 8 named modules:
  `regression30.py`, `regression31.py`, `regression32.py`, `regression33.py`, `multiplicity_eval99.py`, `refinement15_benchmark.py`, `focus.py`, `collaboration_room.py`.
- Every old span appears exactly once in its current source, every stated line contains that span, every old/new pair differs, and every mutated Python source parses with `ast.parse`.
- `R31-RF15-03` (line 2830) shows `\n` inside its code span. The source at `refinement15_benchmark.py:14` contains those literal backslash-n characters, and the row's raw code-span text matches the source exactly once; the mutation applies as written.
- Running list at lines 681–842 has 164 module rows, and the mutant-count column sums to 1092. Totals line 844 states **164 distinct modules, 1092 mutants**; round 31 adds exactly 8 modules and 56 mutants. Unswept line 2880 states **16** (down from 24).
- Header changes only update rounds 12-30 to 12-31 and add the 8 new module rows. No prior row was changed in the round 31 diff.

## Stated corrections

- `R31-ME99-01` (line 2813) uses the full `m.require(data["id"]=="naroth-multiplicity-reserve-v3","reserve ID")` call at `multiplicity_eval99.py:13`; it matches source once and parses after mutation.
- `R31-CR-01` (line 2842) uses `Evidence needed: ' + fields[2]` without the leading quote at `collaboration_room.py:59`; it matches source once and parses after mutation.
- The replaced refinement15 probe `model_hashes={k:hashlib.sha256(p.read_bytes()).hexdigest() for k,p in agent.paths.items()}` -> `model_hashes={}` is at line 2829, matches source once at `refinement15_benchmark.py:33`, and is non-equivalent. Existing test `test_refinement_benchmark.py:52-53` asserts 2 model hashes of length 64, so `{}` is killed. The earlier candidate `f='edge_'+str(i)` -> `f='edge_'+str(i%63)` at line 13 changes generated function names but existing test checks 64 distinct prompts, not function-name uniqueness; the stated reason is consistent with the existing test.

## Round 29 row status

- At exact `2c837f`: `R29-EX33-02` at line 2567 is still split across physical lines (`| R29-EX33-02 | ... | \`def main():` followed by continuation lines), so the open round 29 format defect remains. This exact row was not changed by round 31.
- A newer commit exists: `d068b7edbcc611a3c5be11bd4eb444f51b251237` (parent `2c837f`), subject `Join split R29-EX33-02 mutation record row onto one line`, changes only the record file (+1 / -3). At `d068b7e`, line 2567 is one physical table line with escaped `\n`, and its decoded old span `def main():\n    rows=[]` matches `exercise_demo33.py` once. The row format defect is fixed there.

## Checks run

- Static row validation at `2c837f`: 56/56 rows valid, unique, raw old spans match source once, mutated sources parse, totals 164/1092, running list sum 1092, only record changed.
- Focused existing test `test_refinement_benchmark` from `naroth/`: 3 tests OK in 0.342 s, exit 0.
- Outside suites rerun from `2c837f`: iOS `Ran 111 tests in 8.290s OK (skipped=4)`; mobile `Ran 8 tests in 0.686s OK`. Both match the recorded claims.
- Refinement15 replacement check inspected against existing test assertions; no production or test files differ.

## Not rerun / could not verify

- The recorded full-suite run (`Ran 1461 tests`, `OK`) and coverage report (`TOTAL 13446 0 100%`) were not rerun; no separate full-suite or coverage log files exist in the commit.
- The 56 round 31 mutants were statically validated but not all 56 were re-applied and executed; the recorded kill times and final sweep result rely on the record.
- The initial failed-span attempts mentioned in the record are historical; only the final corrected rows can be checked against the source.
- No target-branch edit, merge, or push was done.
