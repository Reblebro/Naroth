# Suite Doctor audit at `aecbb2f` (round 16) and `845f343` (round 15)

- Branch audited: `work/suite-doctor` (read-only detached checkout at exact commit)
- Exact commit tested: `aecbb2f4dd1fe8386119bb3157a7dbeccc57d3e2` (`Run round-16 mutation sweep and update mutation record`)
- Parent: `845f34355a4c6c36418e11d123e8693944fed25a` (`Run round-15 mutation sweep and strengthen focused module tests`)
- Grandparent: `cd0b5ef309fafe0ead8791bc3bf836d353dad1b8` (round 14)
- Prior suite-doctor audit `0db74b846255ebb3c01eaf8b87e3f8d4be000e43` covered round 13 only; round 15 was not covered by that audit and is verified here.
- **Remote movement:** the initial fetch at the start of this audit returned `aecbb2f4dd1fe8386119bb3157a7dbeccc57d3e2`. A later fetch during the audit returned newer commit `efdf308bf933c108e734ee82cf8c56eae0a7d2ef` (`Run round-17 mutation sweep and update mutation record`), a descendant of `aecbb2f`. This note audits exact `aecbb2f` only; `efdf308` was not audited.
- The target branch was not edited or merged. The detached checkout stayed at exact `aecbb2f` and was clean before and after checks. Temporary worktree, copies, coverage data, logs, scripts, and `/tmp/cov718` were removed before this note was committed.

## Result summary

| Check | Result |
| --- | --- |
| 1. Exact commits, parent chain, diff scope (rounds 15 and 16) | **PASS**: `aecbb2f` exists with parent `845f343`; `845f343` exists with parent `cd0b5ef`. Round 16 changes only `docs/suite-doctor-mutation-record.md` (`+119/-4`); round 15 changes the record and 3 test files (`+192/-3`). Since prior audit `0db74b8..aecbb2f`: 10 files, `+469/-3`, only docs and real tests; no production code. |
| 2. Round 16 record: 8 new modules, 56 mutants, 7 each | **PASS**: 56 rows, 56 unique IDs, 8 modules x 7, all marked `KILLED`; running list has the 8 module rows with round `16`, 7 each. All 56 exact old spans match source once at the stated line; old != new; every mutated source compiles. |
| 3. Round 16 real mutants and literal assertions | **PASS**: 16-mutant sample (2 per module) in a disposable copy; focused baseline tests all passed; all 16 applied exact old text, killed with `rc=1` and assertion failures in real tests using hardcoded literals (table below). Full 56 were not rerun; static audit covered all 56. |
| 4. Round 15 record and real mutants | **PASS**: 58 rows, 58 unique IDs, 8 modules (counts match section header), all `KILLED`; final totals 58 killed/0 survived/0 equivalent/0 timeout. All 58 old spans match source once at the stated line; old != new; every mutated source compiles. 17-mutant sample (2 per module plus an extra `report_bridge` mutant) all killed `rc=1`; all 5 strengthened survivors killed with the new literal assertions. Full 58 were not rerun. |
| 5. Round 16 "56 killed first pass" | **PASS, with historical limit**: all 56 rows are real, valid, exact-span mutants; 16/16 sample killed; round 16 changes no tests, so no test-strengthening was needed (consistent with first-pass claim). The historical first-pass ordering itself cannot be independently observed from the repository. |
| 6. Full suite 1460 passed / 0 failed / 0 skipped | **PASS**: fresh coverage-instrumented full suite at exact `aecbb2f`: `Ran 1460 tests in 1995.395s`, `OK`, `Summary: total=1460 passed=1460 failed=0 errors=0 skipped=0 time=1996.13s`, `rc=0`. Host runtime differs from record times; counts/outcome match. |
| 7. Coverage 13446/13446 = 100% | **PASS**: fresh coverage report on the same run: `TOTAL 13446 0 100.000%`; JSON totals `covered_lines=13446`, `num_statements=13446`, `missing_lines=0`, 166 files, all 166 at 100%. |
| 8. Running module list across rounds 12-16 | **PASS**: list has 43 distinct module rows and sum of mutant counts = 245; round 16 8 modules/7 each exactly match the round-16 section; round 15 8 modules and per-module counts exactly match the round-15 section; no duplicate module rows. Record summary `(round 12: 18, round 13: 55, round 14: 58, round 15: 58, round 16: 56)` totals 245; shared `self_evolve97.py` (rounds 12, 13; 7 total = 1 + 6) is counted once in the 245 total. |
| 9. No skipped tests and no fakes | **PASS**: full suite reports `skipped=0`; static search over all target `naroth/*.py` and `naroth/tests/*.py` found no `skipTest`, `skipIf`, `skipUnless`, `expectedFailure`, `assertTrue(True)`, or `assertFalse(False)`. Changed tests call real production modules and use literal/fixture-anchored assertions; sampled mutants are real one-line production edits killed by real tests; no production code changed. |
| 10. Round 15 full suite/coverage claim | **PASS by tree identity (not a separate run)**: `git diff 845f343..aecbb2f` changes only the docs record; tests and production tree at `845f343` are identical to `aecbb2f`. The record claims `Ran 1460 tests in 1587.750s`, `1460 passed / 0 failed / 0 errors / 0 skipped`, and `TOTAL 13446 0 100%`; the exact-tree full-suite/coverage run above matches those counts and totals. The full suite was not rerun a second time at `845f343`. |

## 1. Commit and diff scope (rounds 15 and 16)

- `aecbb2f` (`Run round-16 mutation sweep and update mutation record`), parent `845f343`:
  - 1 file: `naroth/docs/suite-doctor-mutation-record.md` (`+119/-4`).
  - No tests and no production code changed in round 16.
- `845f343` (`Run round-15 mutation sweep and strengthen focused module tests`), parent `cd0b5ef`:
  - 4 files, `+192/-3`: docs record (`+171`), `test_build_report49.py` (`+4`), `test_project_logs44.py` (`+7/-1`), `test_repair_review22.py` (`+13/-2`).
  - No production code changed.
- Since prior suite-doctor audit `0db74b8`: 10 files, `+469/-3`, all under `naroth/docs/suite-doctor-mutation-record.md` and `naroth/test_*.py` (`test_build_report49.py`, `test_project_logs44.py`, `test_project_review.py`, `test_repair.py`, `test_repair_review22.py`, `test_self_feedback27.py`, `test_self_handoff26.py`, `test_self_plan19.py`, `test_self_verify20.py`). Filtering out docs/tests leaves no production files.

## 2. Round 16 record and independent mutant sample

Round 16 section: **56 rows, 56 unique IDs**, 8 new modules, 7 each:

`compare17.py`, `binding87.py`, `approve_language88.py`, `adaptive.py`, `synthesis65.py`, `exploration_chat.py`, `release_updater.py`, `selfdev_supervisor97.py`.

All 56 rows are marked `KILLED (rc=1, ...)`; final totals **56 killed, 0 survived, 0 equivalent, 0 timeout**; record says no test strengthening or production change was needed. Static exact-span audit of all 56 rows:

- each `old` text matched the named production file **exactly once** at the stated line;
- `old != new` for every row;
- replacing that exact span once produced valid Python (compiled with no syntax error).

Independent rerun: copied exact-tip `naroth/` into a disposable directory; ran the record's focused real test file(s) for each module as a baseline (all 16 focused baselines passed: `compare17` 3 tests, `binding87` 5, `approve_language88` 4, `adaptive` 2, `synthesis65` 14, `exploration_chat` 12, `release_updater` 19, `selfdev_supervisor97` 18, etc.). Applied each selected row's exact old span to the disposable copy, one at a time, ran the focused real test file(s) with `python3 -B -m unittest -q`, restored the original file after each run, and observed:

| ID | Module | Killing real test | Observed literal failure evidence |
| --- | --- | --- | --- |
| R16-C17-03 | `compare17.py:32` | `test_main_runs_paired_comparison_on_small_real_tasks` | `AssertionError: Lists differ: ['extended16', 'prior41'] != ['extended16', 'prior40']` |
| R16-C17-07 | `compare17.py:43` | `test_main_runs_paired_comparison_on_small_real_tasks` | `AssertionError: 'prior40' not found in '... done\n'` |
| R16-B87-01 | `binding87.py:23` | `test_binding87.py` + `test_binding87_cli.py` | `AssertionError: 1 != 32` (real tests also use hardcoded `[11, 99, None]`, literal `32`) |
| R16-B87-03 | `binding87.py:64` | `test_binding87.py` + `test_binding87_cli.py` | `AssertionError: 0 != 32` (stress literal `32`; also CLI test failure) |
| R16-A88-05 | `approve_language88.py:27` | `test_accepts_valid_checkpoint` | `AssertionError: True is not false` (`assertFalse(model.training)`) |
| R16-A88-07 | `approve_language88.py:35` | `test_main_real_candidate_gate_failure_writes_no_package` | `AssertionError: '2' != 'Language gate failed; no deployable package produced.'` |
| R16-AD-04 | `adaptive.py:49` | `test_main_complete_uses_committed_checkpoints` | `AssertionError: 'experimental' != 'experimental_suggestion'` |
| R16-AD-05 | `adaptive.py:49` | `test_main_complete_uses_committed_checkpoints` | `AssertionError: 0 != 10100` |
| R16-S65-01 | `synthesis65.py:11` | `test_nested` | `AssertionError: -4 != 20` |
| R16-S65-06 | `synthesis65.py:105` | `test_ambiguous` | `AssertionError: 'found' != 'candidate'` |
| R16-EX-05 | `exploration_chat.py:134` | `test_history` | `AssertionError: 3 != 2` |
| R16-EX-07 | `exploration_chat.py:134` | `test_history` | `AssertionError: True is not false` (`assertFalse(r['verified'])`) |
| R16-RU-04 | `release_updater.py:39` | `test_draft_release_rejected` | `AssertionError: {'name': 'Seth-Native-v0.57.zip', ...} is not None` (`assertIsNone(...)`) |
| R16-RU-06 | `release_updater.py:93` | `test_verified_download_and_cache` | `AssertionError: 'downloaded' != 'already verified'` |
| R16-SV-03 | `selfdev_supervisor97.py:45` | `test_budget_crash_reservation` | `AssertionError: None != 'cooldown'` |
| R16-SV-07 | `selfdev_supervisor97.py:90` | `test_partial_success_requires_fresh_matching_receipt` | `AssertionError: 'completed' != 'awaiting_review'` |

All **16/16 sample mutants killed with `rc=1`**; every selected mutant produced a real `AssertionError` against a hardcoded literal or fixture value in a real test (some binding87 rows also produced additional errors in other tests, but the assertion failures above are present). No selected focus test was skipped or faked. The full 56 were not rerun; 16 is the sample required here and static exact-span/compile checks covered all 56.

## 3. Round 15 record and independent mutant sample

Round 15 section: **58 rows, 58 unique IDs**, 8 modules with per-module counts:

| Module | Mutants |
| --- | ---: |
| `build_report.py` | 7 |
| `hardware.py` | 7 |
| `project_logs.py` | 8 |
| `project_triage70.py` | 7 |
| `repair_review.py` | 8 |
| `report_bridge.py` | 7 |
| `self_dossier.py` | 7 |
| `self_review.py` | 7 |

All 58 rows are marked `KILLED`; final totals **58 killed, 0 survived, 0 equivalent, 0 timeout**. The record documents **53 first-sweep kills and 5 real survivors** (`R15-BR06`, `R15-PL02`, `R15-PL08`, `R15-RR01`, `R15-RR05`), all in 4 modules, strengthened by adding hardcoded literal assertions to real tests (`test_build_report49.py`, `test_project_logs44.py`, `test_repair_review22.py`), then reran **58/58 killed**.

Static exact-span audit of all 58 rows: every old span matches the named production file exactly once at the stated line, old != new, and every mutated source compiles. (Markdown-escaped `\|` and `\n` in a few record cells were normalized to source form; `R15-PL03` also has doubled backslashes in its display text, normalized once to the real regex and still matching source exactly once. This is a record-display escaping quirk, not a missing row.)

Independent rerun: 17-mutant sample across all 8 modules (2 per module, plus `R15-RB02` as an extra `report_bridge.py` mutant). Focused baseline tests passed; each mutation was applied one at a time to a disposable exact-tip copy and restored afterward. **All 17/17 killed with `rc=1`**; 16 ended in `FAILED (failures=...)` and `R15-RB01` ended in `FAILED (errors=1)` (`test_git_local_head`, because inverting the Git environment filter removes `PATH`; still `rc=1` killed). All five strengthened survivors were killed via the new literal assertions:

| ID | Module | Killing real test | Observed failure evidence |
| --- | --- | --- | --- |
| R15-BR06 | `build_report.py:112` | `test_snapshot_and_publish` | `AssertionError: 'seth-build-report-v0' != 'seth-build-report-v1'` |
| R15-PL02 | `project_logs.py:72` | `test_pengu_jni_dalvik_prefix_and_other_tag` | `AssertionError: None != 'exception'` (new prefix/classify literals) |
| R15-PL08 | `project_logs.py:11` | `test_cli_report_and_input_error` | `AssertionError: 'seth-project-logs-v0' != 'seth-project-logs-v1'` |
| R15-RR01 | `repair_review.py:15` | `test_reproducible` | `AssertionError: 'finite-arithmetic-review-v0' != 'finite-arithmetic-review-v1'` |
| R15-RR05 | `repair_review.py:43` | `test_reference_error` / `test_candidate_error` | `AssertionError: Items in the first set but not the second:` (literal `{'ZeroDivisionError'}` set assertion) |

Other sampled rows all killed `rc=1`: `R15-BR03` (`test_limits`, `0 != 1`), `R15-HW01` (`test_memory_values_malformed`, `{} != {'MemTotal': 20480}`), `R15-HW02` (`{'MemTotal': 20} != {'MemTotal': 20480}`), `R15-TR01` and `R15-TR07` (`ValueError not raised` in `test_utf8` / `test_duplicate_input`), `R15-RB04` (`OSError not raised` in `test_symlink_destination_file`), `R15-RB02` (4 failures including `AssertionError: True is not false`, `False is not true`, and `3 != 4`), `R15-SD01` (`ValueError not raised` in `test_corrupted_archive_rejected`), `R15-SD02` (`'changed_ast' != 'unchanged_ast'` in `test_comment_delta`), `R15-SR01` (`Lists differ: ['hardware.py', 'native.py'] != ['native.py']`), `R15-SR04` (`0 != 1` in `test_audit_transaction_rolls_back`). The full 58 were not rerun; static checks covered all 58.

The added round-15 test assertions inspected directly are real literal checks in real tests, not production-value mirrors: e.g. `test_build_report49.py` asserts literal format/release/project/recognized-line values; `test_project_logs44.py` adds a test asserting the exact `('', 'pengu-jni', 'uncaught Dalvik exception in Lfoo;.a()V')` tuple, `'exception'`, and `None`, and changes the CLI report assertion to literal `'seth-project-logs-v1'`; `test_repair_review22.py` asserts engine/scope literals and exact `{'ZeroDivisionError'}` error-name sets for both reference and candidate errors.

## 4. Full suite and coverage

Fresh run from a disposable copy of exact `aecbb2f` (`naroth/`, coverage 7.18.0 installed under temporary `/tmp/cov718`, `PYTHONPATH=/tmp/cov718`, `PYTHONDONTWRITEBYTECODE=1`, `GIT_CONFIG_COUNT=1 safe.directory='*'`):

```
python3 -B -m coverage run --source=. --omit="test_*.py,test/*" run_full_suite.py
```

Observed (`rc=0`):

```
Ran 1460 tests in 1995.395s

OK

Summary: total=1460 passed=1460 failed=0 errors=0 skipped=0 time=1996.13s
```

Coverage from the same `/tmp/cov-aecbb2f.data`:

```
TOTAL                               13446      0  100.000%
```

JSON totals: `covered_lines=13446`, `num_statements=13446`, `percent_covered=100.0`, `missing_lines=0`; **166 files, all 166 at 100%**. This matches the claimed `1460 passed / 0 failed / 0 skipped` and `13446/13446 = 100%`. The worker-recorded runtimes (round 15 `1587.750s`; round 16 `1494.976s`) differ from this host's `1995.395s`; counts, failures/errors/skips, and coverage match. The suite emitted `NO TESTS RAN` lines from subprocess fixture checks during the run, but the final runner result is the `1460 tests ... OK` above.

`845f343` and `aecbb2f` have identical tests and production files (`git diff 845f343..aecbb2f` changes only the docs record), so this full-suite/coverage result applies to the round-15 code tree as well. The suite was not separately rerun at `845f343`.

## 5. Skips, fakes, and weak-assertion scan

- Full-suite result: `skipped=0`, `errors=0`, `failed=0`.
- Static search over target `naroth/*.py` and `naroth/tests/*.py` for `skipTest`, `skipIf`, `skipUnless`, `expectedFailure`, `assertTrue(True)`, `assertFalse(False)` returned no hits.
- All changed tests in `0db74b8..aecbb2f` call real modules (`build_report`, `project_logs`, `repair_review`, `project_review`, `repair`, `self_feedback`, `self_handoff`, `self_plan`, `self_verify`) and assert literal output fields, exception names, or fixture-derived exact structures; no fake stub tests or hardcoded production shortcuts were found.
- All 56 round-16 and 58 round-15 record rows have real exact-span production mutations; no test-only or equivalent fake rows were found. No production code changed in either round.

## 6. Running module list

The `### Running list of modules swept (rounds 12-16)` table contains **43 distinct module rows**, with mutant counts summing to **245**. Parsed per-round checks:

- Round 16 section has 8 modules, 7 each (56): `compare17.py`, `binding87.py`, `approve_language88.py`, `adaptive.py`, `synthesis65.py`, `exploration_chat.py`, `release_updater.py`, `selfdev_supervisor97.py`. Every one appears in the running list with round `16` and count `7`.
- Round 15 section has 8 modules with counts matching the running list: `build_report.py` 7, `hardware.py` 7, `project_logs.py` 8, `project_triage70.py` 7, `repair_review.py` 8, `report_bridge.py` 7, `self_dossier.py` 7, `self_review.py` 7.
- All 43 running-list module names are unique. The shared `self_evolve97.py` row has rounds `12, 13` and mutant count `7` (1 round-12 + 6 round-13), counted once in the 245 total; round totals are 18 + 55 + 58 + 58 + 56 = 245.

## 7. Additional hidden CLI holdout preservation

In the audit workspace (not the target branch), `audit_holdouts/laptop_cli_next_holdouts.py` was extended from 19 to **36 cases** with the 17 adversarial cases retained from the `03852f3` laptop CLI audit:

- `AB01`-`AB06`: boundary/neighbor cases; expected `honest_abstain`.
- `AC01`/`AC03`: chained lower-bound orientation cases that previously accepted `0 == x <= 10` / `5 == x <= 10`; expected `fix_or_honest_abstain` with exact `< 10` expected source (any wrong equality edit fails).
- `AC02`/`AC04`/`AC05`: inside-neighbor and constant-shift cases; expected `correct_fix` to `0 <= x < 10` / `5 <= x < 10`.
- `AW01`/`AW02`: equality-to-inequality while-loop cases; expected `fix_or_honest_abstain` with exact `while i < 5` expected source (wrong `while i != 5` fails).
- `AW03`/`AW04`: bounded list/tuple concatenation repairs; expected `correct_fix`.
- `AW05`/`AW06`: unbound return / 65-iteration cap abstains; expected `honest_abstain`.

All 17 new cases were statically checked (unique IDs; expected edits reconstruct expected source) and their fixture baseline/expected-source unittest runs matched expected counts with zero errors. No target checkout was modified.

## Summary of PASS/FAIL and unverified

- Exact commits/parents/diff scope (round 15 and round 16): **PASS** (10 files, `+469/-3` since `0db74b8`, docs/tests only; no production changes).
- Round 16: 8 modules x 7 = 56 real mutants, all killed in record, 16/16 sample independently killed with literal assertions: **PASS**.
- Round 15: 8 modules = 58 real mutants, all killed in record, 5 strengthened survivors killed by literal assertions, 17/17 sample killed: **PASS**.
- Full suite `1460 passed / 0 failed / 0 skipped`: **PASS** (fresh run at exact tip; `Ran 1460 tests in 1995.395s`, `OK`, `skipped=0`).
- Coverage `13446/13446 = 100%`: **PASS** (fresh run; `13446` covered / `13446` statements, 0 missing, 166 files).
- No skipped tests and no fakes: **PASS** (static scan and suite `skipped=0`; real tests/mutants only).
- Running module list 43 modules / 245 mutants and round-specific entries: **PASS**.
- Remote movement: **YES** — initial fetch `aecbb2f4dd1fe8386119bb3157a7dbeccc57d3e2`; later fetch `efdf308bf933c108e734ee82cf8c56eae0a7d2ef` (round 17), descendant of `aecbb2f`; `efdf308` is not audited here.
- **Unverified:** full 56 round-16 and full 58 round-15 mutant sets were not all independently rerun (16/56 and 17/58 samples; all 114 rows were statically exact-span/compile audited). The historical "first pass" ordering of round-16 kills is not independently observable from the repository. Round-15 full suite/coverage was not separately rerun at `845f343`; it is verified by exact test/production tree identity with the fresh `aecbb2f` run. Worker-recorded runtimes differ from this host's run.
