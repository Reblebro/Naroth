# Queued Naroth commit audit — 2026-12-19

Audit branch: `work/accuracy-auditor`. No target branch was edited, merged, or pushed.
Each requested commit was fetched from the shared Naroth remote, checked out in a detached worktree at that exact commit, and checked for parent, diff scope, claimed behavior, and tests. Acorn rebuild was out of scope.

## Verdict

| Commit | Branch | Parent | Scope | Verdict |
| --- | --- | --- | --- | --- |
| `164cff9188cd874c988188b810b4a60ae2c2cd6b` | `work/selfdev-champ` | `5e04f14068d9cbda45f29877235b8739fd18ed47` | 6 files, +365/-18 | PASS |
| `57d14392300d749cbebf2b5357e74621421fc7c6` | `work/selfdev-champ` | `164cff9188cd874c988188b810b4a60ae2c2cd6b` | 6 files, +1000/-38 | PASS |
| `67d27f69f25320c0ceb0d8d09e34d957594960fa` | `work/selfdev-champ` | `57d14392300d749cbebf2b5357e74621421fc7c6` | 6 files, +1083/-24 | PASS |
| `efdf308bf933c108e734ee82cf8c56eae0a7d2ef` | `work/suite-doctor` | `aecbb2f4dd1fe8386119bb3157a7dbeccc57d3e2` | 1 file, +119/-4 | PASS |
| `dec62030012706c1a6bbaf4e85b84a71862cd33c` | `work/suite-doctor` | `efdf308bf933c108e734ee82cf8c56eae0a7d2ef` | 3 files, +148/-5 | PASS |
| `e9d6d969aafd8082bd70625d6215384b00578f3c` | `work/suite-doctor` | `dec62030012706c1a6bbaf4e85b84a71862cd33c` | 3 files, +153/-4 | PASS |
| `b536822741382dd72a7be23c69a0695963f64705` | `work/suite-doctor` | `e9d6d969aafd8082bd70625d6215384b00578f3c` | 3 files, +141/-6 | PASS |
| `78a7c6ab7b09b2cb36f744d2f082ba766579eb04` | `work/laptop-coding-cli` | `fe1d41488892b7aadd1e8462d043d5527f5f59c4` | 5 files, +1072/-35 | PASS |

All eight exact hashes were present on their fetched branch refs and were ancestors of the observed branch tips (`67d27f6` for `work/selfdev-champ`, `b536822` for `work/suite-doctor`, `78a7c6a` for `work/laptop-coding-cli`). The in-progress boolean-operator work on `work/selfdev-champ` was not part of this audit.

## Worker 9 — `work/selfdev-champ`

Changed files in each commit: `collaboration/selfdev-champ.md`, `collaboration/selfdev-mutations.md`, `collaboration/selfdev_corpus.py`, `naroth/naroth_cli/native_planner.py`, `naroth/naroth_cli/selfdev.py`, `naroth/tests/test_naroth_cli.py`.

No `quality_gate98.py` exists in these trees. The repository gate used was `./bin/naroth self-test`; focused tests, self-development modules, full `tests.test_naroth_cli`, corpus counts, and independent probes were also run at each exact commit.

### Checks run (each in the exact-commit detached checkout)

- `./bin/naroth self-test`: exit 0 at all three commits (`164cff9`, `57d1439`, `67d27f6`).
- `python3 -B -m unittest -v test_self_develop96 test_self_evolve97 test_selfdev_rollback96 test_selfdev_supervisor97`: 27 tests passed at each commit.
- `python3 -B -m unittest -v tests.test_naroth_cli`:
  - `164cff9`: `Ran 106 tests`, `OK`, exit 0.
  - `57d1439`: `Ran 107 tests`, `OK`, exit 0.
  - `67d27f6`: `Ran 108 tests`, `OK`, exit 0 (matches the doc's claimed 108-test count; the doc's two-consecutive-runs claim was run once in this audit).
- New focused test passed at each commit:
  - `164cff9`: `test_native_planner_discovers_and_refuses_test_only_and_multi_file_requests`, 1 test, OK.
  - `57d1439`: `test_native_planner_missing_return_repair_and_refusal_guards`, 1 test, OK.
  - `67d27f6`: `test_native_planner_comparison_boundary_repair_and_refusal_guards`, 1 test, OK.
- `python3 -B collaboration/selfdev_corpus.py --json` in fresh disposable runs; counts match the committed docs:
  - `164cff9`: direct fixed 17 / abstain 5 / other 0; selfdev loop attempted 22 / fixed 19 / abstain 3 / wrong 0 / not discovered 0 / clean 22.
  - `57d1439`: direct 19 / 5 / 0; loop 24 / 21 / 3 / 0 / 0 / 24.
  - `67d27f6`: direct 21 / 5 / 0; loop 26 / 23 / 3 / 0 / 0 / 26.
- Independent probe repos against `naroth_cli.native_planner`:
  - `164cff9`: test-only request discovered as `test-only-request` / `test-only-change` and refused; named-file and two-function multi-file requests refused as `multi-file-change`; unrelated request discovered nothing; sources unchanged.
  - `57d1439`: missing-return repair planned `def total(items): result = 0; return 0`; one-example, loop, and conflicting-return cases refused as `missing-return-refused`, with no plan.
  - `67d27f6`: comparison-boundary repair planned `return age >= 18` for `return age > 18`; chained, non-integer, negated, and missing-neighbor cases refused as `comparison-boundary-refused`, with no plan.
- Mutation record static validation:
  - `164cff9`: 79 rows / 79 unique names, 0 errors (request-shape section 7).
  - `57d1439`: 118 rows / 118 unique names, 0 errors (missing-return section 39; cumulative 118).
  - `67d27f6`: 190 rows / 190 unique names, 0 errors (comparison-boundary section 72; cumulative 190). Every row's old span matched exactly once at the stated source, new text differed, mutated source compiled, and result was `Caught`.

All three commits: PASS.

## Worker 6 — `work/suite-doctor`

Changed files:

- `efdf308` (round 17): `naroth/docs/suite-doctor-mutation-record.md` only.
- `dec6203` (round 18): record, `naroth/test_dialogue82.py`, `naroth/test_second_session.py`.
- `e9d6d96` (round 19): record, `naroth/test_behavior.py`, `naroth/test_continue78.py`.
- `b536822` (round 20): record, `ios-companion/tests/test_monitor.py`, `ios-companion/tests/test_server.py`.

No production code changed in any of these four commits; the test edits add the record's strengthening assertions.

### Record checks

- Each round 17–20 has 56 `KILLED` rows, 56 unique row IDs, and 8 modules × 7 rows. Module table names and test files exist in the exact commit.
- All 224 round-17–20 rows were checked against the exact committed source at the stated line: each old span occurs once, old differs from new, every mutated source compiles, and each result is marked `KILLED`. Markdown escaping was decoded when matching spans.
- Running-list totals in the record reconcile: 75 distinct module rows, sum 469 mutants; rounds 12–20 totals 18+55+58+58+56+56+56+56+56 = 469; round 17–20 section totals and module names match.
- Recorded survivors/strengthening entries were checked in the test diffs: `R18-D82-04`, `R18-SS-03`, `R19-BH-02`, `R19-C78-01` (third candidate equivalent, replaced by `R19-CR-06`), `R20-SRV-03`, and `R20-MON-06` have committed literal/behavior assertions and no production changes.

### Baseline focused tests

Run with `python3 -B -m unittest -q <round module test files>` in each exact checkout (and iOS tests from `ios-companion`):

- `efdf308` (round 17): 97 tests OK, exit 0.
- `dec6203` (round 18): 65 tests OK, exit 0.
- `e9d6d96` (round 19): 97 tests OK, exit 0.
- `b536822` (round 20): Naroth focused modules 29 tests OK, exit 0; `tests/test_server.py` + `tests/test_monitor.py` 23 tests OK, exit 0 (matches the record's 23/23 iOS focused claim).

### Mutant sample

Ran 69 mutants on disposable copies of the exact commits: first and last recorded row of every module in each round (16 per round, 64 total) plus the five recorded survivor/strengthening rows not already selected. Each mutant used the record's exact old/new text and its recorded module test files.

- Result: 69/69 killed with `rc=1` and test failures.
- `R19-BH-01` timed out at the initial 90-second limit under load, so it was rerun with a 300-second limit: `rc=1`, 44.26 s, `FAILED (failures=2)` in `test_behavior.py` (including `test_duplicate_cases` and `test_conditional_and_chain`). Outcome matches `KILLED`.
- The other 68 mutants returned `rc=1` in the initial run.

All four commits: PASS on hash/parent/diff scope, record/module/mutant consistency, and focused tests.

## CLI — `work/laptop-coding-cli` — `78a7c6a`

Changed files: `collaboration/laptop-coding-cli-real-function-families.md`, `naroth-cli/regression_gate.py`, `naroth/code_gate69.py`, `naroth/naroth_cli/native_planner.py`, `naroth/tests/test_naroth_cli.py`.

### Diff and claimed fixes

- `code_gate69.py`: bounded evaluator/grammar changes for HTML-escaped booleans, `Counter`/`deque`/`dict`, unpacked loops, subscript/augmented assignment, expression statements, and extra exception forms.
- `native_planner.py`: helper extraction, augmented-assignment neighbors, bounded guard chains, module exceptions, negated-while handling, and comparison neighbors.
- Focused batch-14 tests and the compressed probe manifest test are present in `test_naroth_cli.py` and contain literal/refusal assertions.
- `regression_gate.py` adds the batch-14 probe (`real-function-families-batch14-probe-5`).

### Checks run in the exact-commit checkout

- `cd naroth-cli && python3 -B regression_gate.py` (fresh checkout of `78a7c6a`): exit 0, `OVERALL: PASS`.
  - `commit: 78a7c6ab7b09b2cb36f744d2f082ba766579eb04`
  - `PASS full-cli-tests: 218 tests`
  - `PASS self-test: NAROTH SELF-TEST PASSED`
  - `PASS audit-55: pass=0 fixed=55 error=0`
  - `PASS real-probe-36: fixed=36 abstain=0 fail=0`
  - `PASS generalization-probe-30: fixed=13 abstain=17 fail=0`
  - `PASS body-grammar-probe-3: fixed=3 abstain=0 fail=0`
  - `PASS conditional-body-probe-3: fixed=3 abstain=0 fail=0`
  - `PASS elif-chain-probe-3: fixed=3 abstain=0 fail=0`
  - `PASS condition-boundary-probe-6: fixed=3 abstain=3 fail=0`
  - `PASS for-loop-probe-4: fixed=3 abstain=1 fail=0`
  - `PASS single-if-guard-probe-4: fixed=3 abstain=1 fail=0`
  - `PASS while-loop-probe-4: fixed=3 abstain=1 fail=0`
  - `PASS equality-neighbor-probe-5: fixed=5 abstain=0 fail=0`
  - `PASS real-function-probe-4: fixed=4 abstain=0 fail=0`
  - `PASS real-function-families-probe-11: fixed=7 abstain=4 fail=0`
  - `PASS real-function-families-batch12-probe-8: fixed=8 abstain=0 fail=0`
  - `PASS real-function-families-batch13-probe-6: fixed=1 abstain=5 fail=0`
  - `PASS real-function-families-batch14-probe-5: fixed=5 abstain=0 fail=0`
  - `PASS plain-ansi: plain_rc=0 plain_clean=True color_rc=0 color_ansi=True help_clean=True chat_clean=True`
  - `PASS real-repo-unchanged: HEAD 78a7c6ab7b09b2cb36f744d2f082ba766579eb04, status and diff unchanged`
- The full suite count matches the doc's claimed 218 tests; the gate ran the full CLI suite and batch-14 probe at the exact commit.

PASS.

## Unverified / limits

- Worker 6's claimed full-suite counts and coverage (`1460` tests at round 17; `1461` at rounds 18–20, ~25 minutes each on the recording host, and 100% coverage) were not rerun in this audit; only the focused module tests, iOS focused tests, record consistency, and 69-mutant sample were run.
- Worker 9's broad `unittest discover -s tests` was not run because the committed checks note it requires PyTorch and external `ART` fixtures not present here. The exact `tests.test_naroth_cli`, self-development modules, corpus, probes, and `self-test` gate were run.
- Worker 9's `67d27f6` note claims two consecutive full `tests.test_naroth_cli` runs; this audit ran one full 108-test pass at that commit.
- CLI: only the commit's own tracked `regression_gate.py` and its probes were run; no external hidden holdout harness was run.
- Acorn rebuild rerun was not audited; no rebuild commit had been pushed at the time of this audit.
