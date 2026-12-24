# Round 104 check report

## Verdict: ONE MORE ROUND

Exact head `aa76423ef3b06ee30e5a5461af2f9b40adb95f70` (parent `b2138d2bbab29ef20005490c2385e18dee0b719f`) passes every numeric claim in the Round 104 brief and fixes the exact Round 103 cases I listed:

- `repo_answers.py` **15,872 nodes / 94,222 bytes** (from 15,937 / 93,425; -65 nodes); `chat.py` 15,995 unchanged; new `cli_phase2_round104_tests.py` 547 nodes / 4,845 bytes; `cli_phase2_round97_tests.py` 1,684; `test_naroth_cli.py` 1,048,556 bytes; `repo_scan.py` 5,886 and `repo_format.py` 5,520 unchanged.
- The two compacted constants have the **exact same values** as on `b2138d2`: `_TYPO_REPLACEMENTS` is an 85-entry dict and `_CALL_SITE_TARGET_STOP` is a 53-item frozenset, with no missing keys, no added keys, no value changes, and identical canonical SHA-256 hashes.
- All 3 new Round 104 tests **fail on `b2138d2`** (20 subtest failures total: 14 + 4 + 2, 0 errors) and **pass on `aa76423`**; the loader goes **611 -> 614** with exactly 3 added IDs and 0 removed. Round 103's 4 tests still pass (4 tests, 0.205s, OK).
- Worker 7's 17-row set: **17/17 on `b2138d2`** and **17/17 on `aa76423`**, both clean. (It was 10/17 on `72f54eb`; `b2138d2` already fixed those 7 rows.)
- Round 101 37-probe suite: **36 PASS, 1 FAIL, 0 LIMIT unmodified**; the only failure is the hardcoded old/new node count line. With only the expected node numbers updated: **37 PASS, 0 FAIL, 0 LIMIT**.
- The full gate on `aa76423`: **614 tests PASS, 23/23 checks PASS, `OVERALL: PASS`, exit code 0**; suite time **1013.195s** vs writer's 810.732s (+202.463s; audit jobs ran during the suite), wall **2689s** vs writer 2363s (+326s).
- `talk.py`, `chat.py`, `native_planner.py` are byte-identical to `b2138d2`; no new unused names/locals, stray literal, or debug print added; package relative imports work.

My exact Round 104 checks all pass: the 7 runtime prompts give their normal file/symbol answers (Simple and MAX), `Which function in pricing.py is the slowest at runtime?` still refuses, all 4 dead-code change requests classify as `change_request` and enter the real CLI task flow, `Is missing_func dead code?` names `missing_func` as not defined with no unrelated list, and `Is unused_helper dead code?` still gives the zero-caller answer.

But **the runtime fix is incomplete**, so I cannot ship it. The claim "checks only real speed, memory or profiling wording after masking file paths and skipping symbol lookups" is not true. `_RUNTIME_LIMIT_RE` (line 197) still matches the bare words `profile`, `benchmark`, and `runtime` (via `run\s*time`, which matches zero spaces), and the early runtime route (lines 1416-1421) still runs before symbol lookup. Its exclusion regex only skips a few phrasings. With real functions `profile`, `benchmark`, and `runtime` in `tools.py`, **9 ordinary symbol questions still return the runtime refusal** on `aa76423`, including 6 that `72f54eb` answered correctly with the function definition. Example in the real CLI: `Which file defines profile?` printed `Repo check: profile is defined in tools.py at line 4: def profile(x):.` on `72f54eb`, and prints `Repo check: I cannot tell runtime speed or memory use without running or profiling the code.` on `aa76423`. This is the same Round 103 defect class; Round 104 fixed only the listed wordings, not symbol lookups in general.

## Scope and exact heads

- Branch `work/laptop-coding-cli`, fetched and confirmed at `aa76423ef3b06ee30e5a5461af2f9b40adb95f70`; parent `b2138d2bbab29ef20005490c2385e18dee0b719f`; 1 commit in `b2138d2..aa76423`.
- Exactly 5 files changed: `collaboration/laptop-coding-cli.md` M, `naroth/naroth_cli/repo_answers.py` M, `naroth/tests/cli_phase2_round104_tests.py` A, `naroth/tests/cli_phase2_round97_tests.py` M, `naroth/tests/test_naroth_cli.py` M.
- Worktrees: `/tmp/naroth-cli-head-r104-24405f95` (`aa76423`), `/tmp/naroth-cli-old-r104-24405f95` (`b2138d2`), and `/tmp/naroth-cli-old-r103-24405f95` (`72f54eb`, read-only reference for pre-Round-103 answers). All clean before and after.
- Own branch `work/accuracy-auditor` only. No edit to `work/laptop-coding-cli`, no push to main, no merge, no deploy, no secrets. Worker 7's files (`audit_holdouts/cli_capability_*`) were not edited.

## 1. Head, diff, node and byte counts

Command: `PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round104_hygiene.py` -> **16 PASS, 0 FAIL, 0 LIMIT**, exit 0.

| File | Status | Nodes old -> new | Bytes old -> new |
|---|---|---|---|
| `collaboration/laptop-coding-cli.md` | M | doc note added | - |
| `naroth/naroth_cli/repo_answers.py` | M | 15,937 -> **15,872** (-65) | 93,425 -> **94,222** |
| `naroth/tests/cli_phase2_round103_tests.py` | unchanged | 389 -> 389 | 5,602 -> 5,602 |
| `naroth/tests/cli_phase2_round104_tests.py` | A | - -> **547** | - -> 4,845 |
| `naroth/tests/cli_phase2_round97_tests.py` | M | 1,684 -> 1,684 | 11,166 -> 11,166 |
| `naroth/tests/test_naroth_cli.py` | M | 165,543 -> 165,543 | 1,048,556 -> 1,048,556 |
| `naroth/naroth_cli/chat.py` | unchanged | 15,995 -> 15,995 | 87,605 -> 87,605 |
| `naroth/naroth_cli/repo_scan.py` | unchanged | 5,886 -> 5,886 | 28,392 -> 28,392 |
| `naroth/naroth_cli/repo_format.py` | unchanged | 5,520 -> 5,520 | 26,081 -> 26,081 |

- `repo_answers.py` has **128 nodes margin**; `chat.py` still has 5 nodes margin; new Round 104 test is 547.
- Whole-tree scan: **339 `.py` files** (was 338), 0 parse errors, same 3 unchanged files over 16,000 (`test_naroth_cli.py` 165,543, `native_planner.py` 58,067, `selfdev.py` 16,749). `repo_answers.py` is not over.
- Package import works: 19 public names old == new; 2 `from . import symbol_graph` relative imports; 4 Round 103 routes still answer on a fixture through the package; `_DEAD_WORDS` is the only added top-level name (78 vs 77) and is used.
- `project_structure` accepts `repo_answers.py`, `repo_scan.py`, `repo_format.py`, `chat.py`, `cli_phase2_round103_tests.py`, and `cli_phase2_round104_tests.py` (`status: ok`); `native_planner.py` is still rejected (`AST node limit exceeded`).
- New test file: exactly the 3 claimed tests, no skips, only stdlib/local imports, no unused locals or stray literals. Mixin chain: `R104Mixin -> R103Mixin`; round97 diff only the 4 mixin lines; `test_naroth_cli.py` diff only `EXPECTED_CLI_TEST_COUNT` 611 -> 614. Round 104 doc paragraph records the three fixes and keeps `(test count: see the loader)` with no hard-coded count.

## 2. Constants equality proof (the quiet-change risk)

Command: `PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round104_constants.py` -> exit 0, **BOTH EQUAL True**.

The script loads the old and new modules in separate `python3 -B` subprocesses and compares runtime values, not source text or test outcomes:

| Constant | Old type / length | New type / length | Only old | Only new | Value diffs | Canonical SHA-256 old = new |
|---|---|---|---|---|---|---|
| `_TYPO_REPLACEMENTS` | dict / 85 | dict / 85 | [] | [] | [] | `b56a68da24d353b2db8722567828098cfb3883718f423116d2eef6cab8638e55` |
| `_CALL_SITE_TARGET_STOP` | frozenset / 53 | frozenset / 53 | [] | [] | - | `ccd22eece670a00c4e8d7420442ba0ab8cb5e69902cc1970e64dac28ad70ab78` |

Every key and value is identical; the compaction did not change behavior.

## 3. New Round 104 tests and loader

Command: `PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round104_new_tests.py` -> exit 0.

| Test | `b2138d2` (old) | `aa76423` (new) |
|---|---|---|
| `test_round104_runtime_route_ignores_file_and_symbol_questions` | FAIL, 14 failures | PASS |
| `test_round104_dead_code_wording_keeps_change_requests` | FAIL, 4 failures | PASS |
| `test_round104_dead_code_reports_missing_symbol` | FAIL, 2 failures | PASS |
| **Total** | **3 FAIL, 20 subtest failures, 0 errors** | **3 PASS** |

- Loader: **614 new**, **611 old**; exactly 3 test IDs added (the 3 Round 104 methods), 0 removed; MRO includes `R97Mixin -> R104Mixin -> R103Mixin`.
- Round 103's 4 tests still pass on `aa76423`: `cd /tmp/naroth-cli-head-r104-24405f95/naroth && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python3 -B -m unittest -q tests.test_naroth_cli.NarothCliTests.<4 round103 ids>` -> `Ran 4 tests in 0.205s / OK`, exit 0.
- Worktrees clean after both runs.

## 4. Worker 7's 17-row set

Commands:

```
PYTHONDONTWRITEBYTECODE=1 python3 -B .../round104_worker7_17.py old   -> WORKER7 OLD SCORE 17/17 rc=0 clean=True
PYTHONDONTWRITEBYTECODE=1 python3 -B .../round104_worker7_17.py head  -> WORKER7 HEAD SCORE 17/17 rc=0 clean=True
```

Both `b2138d2` (parent) and `aa76423` (head) pass **17/17**; every row `q01..q10`, `e01..e04`, `u01..u03` is PASS on both. (The set scored 10/17 on `72f54eb` in Round 103; `b2138d2` already fixed q03, q04, q07, q08, q09, q10, u02.) Edit tasks ran on the host with `--allow-tests` (Docker absent); each had expected diff, baseline failed, CLI after-tests passed, independent unittest green. Branch files were not edited; both worktrees clean.

## 5. Round 101 37-probe suite

- Unmodified `round103_rechecks_r101.py` pointed at the new head and old `b2138d2` -> **36 PASS, 1 FAIL, 0 LIMIT** (exit 1). The only failure is the hardcoded `Node measurement: chat.py 15,995; repo_answers.py 15,937 (from 14,132)...` line, because the head is now 15,872 and the old tree is 15,937. All other 36 probes pass. This matches the writer's claim.
- Updated `round104_rechecks_r101.py` (only node expectations changed: 15,937 -> 15,872, delta -65, plus checking `repo_scan` 5,886 and `repo_format` 5,520) -> **37 PASS, 0 FAIL, 0 LIMIT**, exit 0. Worktrees at exact heads and clean after.

## 6. Edge, CLI, missing-symbol and change-request checks

Command: `PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round104_edge_probes.py` -> exit 0; required summary all true.

- Same 21 Round 103 prompts: **15 of 21 changed** from `b2138d2` to `aa76423` (the 10 runtime prompts, `Is missing_func dead code?`, and the 4 dead-code change requests). The other 6 are unchanged: `Is unused_helper dead code?`, pricing test/no-test questions, utils no-tests, `Who calls apply_discount?`, `Which files call pricing.py?`.
- Required runtime cases (Simple and MAX): **7/7 give their normal file/symbol answer**, with no "cannot tell"/"profiling" text; on `b2138d2` all 7 refused. The 7: `What does memory.py contain?`, `Which functions in memory.py have tests?`, `Which functions in profile.py have no tests?`, `How many lines are in runtime.py?`, `What does benchmark.py contain?`, `Where is profile defined?`, `How long is pricing.py?`. MAX answers are uppercase.
- Slowest question: `Which function in pricing.py is the slowest at runtime?` still refuses on both heads (Simple and MAX contain "cannot tell" and "profiling"); CLI same.
- Real CLI for the 4 change requests (fresh fixture per prompt, `python -B -m naroth_cli chat --repo ... --plain --level Simple`, `/exit`, checkout clean before and after):

| Prompt | Old `b2138d2` | New `aa76423` | New CLI result |
|---|---|---|---|
| `Remove dead code from utils.py` | repo_question / is_repo True; CLI dead-code reply | **change_request / is_repo False** | enters task flow: `running task... planner round 1 unsupported... I did not change any files. Refusing: the task names utils.py...`, clean |
| `Delete the unused function in utils.py` | repo_question / True; CLI dead-code reply | **change_request / False** | enters task flow: same refusal path, clean |
| `Clean up dead code` | repo_question / True; CLI dead-code reply | **change_request / False** | enters task flow: report `NOT_PLANNED` / `I did not change any files. I could not match the task to one function...`, clean |
| `Refactor unused code in utils.py` | repo_question / True; CLI dead-code reply | **change_request / False** | enters task flow: `running task... planner round 1 unsupported... Refusing...`, clean |

  No new CLI transcript contains `Repo check:` or `functions with zero callers`; old `b2138d2` CLI did return the zero-caller repo reply for all 4.
- `Is missing_func dead code?`: **passes at Simple and MAX** - answer contains `missing_func`, `not defined`, no `zero callers`, and none of `legacy_price`, `slugify`, `unused_helper`, `test_a`, `label`. Old `b2138d2` returned the repo-wide zero-caller list. CLI on new head prints `missing_func is not defined...`; old CLI prints the list.
- `Is unused_helper dead code?`: **passes at Simple and MAX** - answer contains `unused_helper`, `utils.py`, `zero callers`, `never called`; CLI same.
- CLI memory-file check: old `b2138d2` printed the runtime refusal; new prints `memory.py has 5 lines; 1 function(s): keep_alive (line 4).`

## 7. Remaining runtime false positives (reason for ONE MORE ROUND)

Code: `repo_answers.py` line 197 `_RUNTIME_LIMIT_RE` still contains `profile`, `benchmark(?:s|ing)?`, and `\brun\s*time\b` (which also matches the single word `runtime`). Lines 1416-1421 run this regex after `_mask_paths` (which masks file paths only, not symbol names) and before symbol lookup, guarded only by a narrow raw-text exclusion for `where is / what does / what is / define / describe / explain ... defined|definition|returns?|takes?|arguments?|signature`.

Extra probe fixture: `tools.py` defines real functions `profile`, `benchmark`, and `runtime` at lines 4, 8, 12. `72f54eb` answers these questions with the definition; `aa76423` refuses with the runtime message:

| Prompt | `72f54eb` answer | `aa76423` answer |
|---|---|---|
| `Which file defines profile?` | `profile is defined in tools.py at line 4: def profile(x):` | runtime cannot-tell refusal |
| `What does profile do?` | `profile is defined in tools.py at line 4: def profile(x):` | runtime cannot-tell refusal |
| `Is profile defined in this repo?` | `profile is defined in tools.py at line 4: def profile(x):` | runtime cannot-tell refusal |
| `Which file defines benchmark?` | `benchmark is defined in tools.py at line 8: def benchmark(x):` | runtime cannot-tell refusal |
| `What does benchmark do?` | `benchmark is defined in tools.py at line 8: def benchmark(x):` | runtime cannot-tell refusal |
| `What does runtime do?` | `runtime is defined in tools.py at line 12: def runtime(x):` | runtime cannot-tell refusal |
| `Which function is profile in?` | lists functions including `tools.py: profile (line 4)` | runtime cannot-tell refusal |
| `Is there a profile function?` | repo file list (old non-answer) | runtime cannot-tell refusal |
| `What does runtime mean?` | `runtime is defined in tools.py at line 12: def runtime(x):` | runtime cannot-tell refusal |

CLI confirmation on the same fixture: `Which file defines profile?` on `72f54eb` prints `Repo check: profile is defined in tools.py at line 4: def profile(x):.`; on `aa76423` it prints `Repo check: I cannot tell runtime speed or memory use without running or profiling the code.` All 9 residual prompts are recorded in `round104_edge_probes.json` under `symbol_extra_prompts` and `symbol_residual_false_positives`.

Suggested fix: let repo file/symbol resolution run before the runtime route (or skip the runtime route when the prompt resolves to a repo symbol), and remove bare `profile`/`benchmark`/single-word `runtime` from `_RUNTIME_LIMIT_RE` unless performance context is present. Keep `slowest/fastest/speed/performance/memory/bottleneck/latency/throughput/profiling` and `how long ... take/run`. Add tests with real `profile`, `benchmark`, `runtime` functions and prompts like `Which file defines profile?`, `What does profile do?`, `Is profile defined in this repo?`, `Which file defines benchmark?`, `What does benchmark do?`, `What does runtime do?` (API and CLI).

## 8. Full gate on exact head

Command:

```
cd /tmp/naroth-cli-head-r104-24405f95/naroth-cli && \
PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py \
  --expect-commit aa76423ef3b06ee30e5a5461af2f9b40adb95f70
```

Result: **OVERALL: PASS**, exit code 0, wrapper exit 0, **23 checks: 23 PASS, 0 FAIL**.

- `PASS full-cli-tests: 614 tests in 1013.195s; limit 1800s`
- Writer claim: 614 tests in 810.732s. Test count matches. **Suite time did not reproduce: my run was 202.463s slower.** My own audit jobs (new tests, 37 probes, edge probes, Worker 7 runs) ran on the same VM while the gate suite was running, so this timing is not a clean comparison; it still passed the 1800s limit.
- Wall time: **2689s** (start epoch 1798115157, end epoch 1798117846). Writer claimed 2363s wall; my run was 326s longer because audit jobs ran while the gate was running.
- `real-repo-unchanged`: **PASS** - `HEAD aa76423ef3b06ee30e5a5461af2f9b40adb95f70 (target aa76423ef3b06ee30e5a5461af2f9b40adb95f70), status and diff unchanged`.

Every gate check:

| # | Result | Check | Detail |
|---|--------|-------|--------|
| 1 | PASS | full-cli-tests | 614 tests in 1013.195s; limit 1800s |
| 2 | PASS | self-test | NAROTH SELF-TEST PASSED |
| 3 | PASS | audit-55 | pass=0 fixed=55 error=0 |
| 4 | PASS | real-probe-36 | fixed=36 abstain=0 fail=0 |
| 5 | PASS | generalization-probe-30 | fixed=13 abstain=17 fail=0 |
| 6 | PASS | body-grammar-probe-3 | fixed=3 abstain=0 fail=0 |
| 7 | PASS | conditional-body-probe-3 | fixed=3 abstain=0 fail=0 |
| 8 | PASS | elif-chain-probe-3 | fixed=3 abstain=0 fail=0 |
| 9 | PASS | condition-boundary-probe-6 | fixed=3 abstain=3 fail=0 |
| 10 | PASS | for-loop-probe-4 | fixed=3 abstain=1 fail=0 |
| 11 | PASS | single-if-guard-probe-4 | fixed=3 abstain=1 fail=0 |
| 12 | PASS | while-loop-probe-4 | fixed=3 abstain=1 fail=0 |
| 13 | PASS | equality-neighbor-probe-5 | fixed=5 abstain=0 fail=0 |
| 14 | PASS | real-function-probe-4 | fixed=4 abstain=0 fail=0 |
| 15 | PASS | real-function-families-probe-11 | fixed=7 abstain=4 fail=0 |
| 16 | PASS | real-function-families-batch12-probe-8 | fixed=8 abstain=0 fail=0 |
| 17 | PASS | real-function-families-batch13-probe-6 | fixed=1 abstain=5 fail=0 |
| 18 | PASS | real-function-families-batch14-probe-5 | fixed=5 abstain=0 fail=0 |
| 19 | PASS | real-function-families-batch15-probe-6 | fixed=6 abstain=0 fail=0 |
| 20 | PASS | real-function-families-batch16-probe-6 | fixed=6 abstain=0 fail=0 |
| 21 | PASS | real-function-families-batch17-probe-6 | fixed=6 abstain=0 fail=0 |
| 22 | PASS | plain-ansi | plain_rc=0 plain_clean=True color_rc=0 color_ansi=True help_clean=True chat_clean=True |
| 23 | PASS | real-repo-unchanged | HEAD aa76423... (target aa76423...), status and diff unchanged |

## 9. Identity and static regression checks

- `talk.py` SHA-256 `023a05435b87048a95d9bc171dfae2fc748c8ca421846aea39a5290b3f25ef63`, `chat.py` `b8687cf9acbab642348a186d12aab17b6a5ca1d4dd75beb757cd32c897ae3699`, `native_planner.py` `2292c6d0093a2df5c6c62d74ff4075cfc78b389dc227211a6f3590a8146ca510` - all byte-identical between `b2138d2` and `aa76423`. `gap_discovery`, `selfdev`, `symbol_graph`, `repo_scan`, and `repo_format` are also byte-identical.
- Only `_DEAD_WORDS` added vs `b2138d2`, and it is used. No new unused top-level names or locals; the pre-existing unused top-level names are the same (`_ARGUMENT_ACTION_RE`, `_CODE_CALL_RE`, `is_repo_question`). No stray literal added: the one pre-existing duplicate docstring at line 42 is unchanged (same value). No added `print(`, `breakpoint`, `pdb`, `TODO`, or `FIXME` line in the diff.
- New Round 104 test file has no skips, only stdlib/local imports, no unused locals or stray literals; `round97` diff is only the 4 mixin lines; `test_naroth_cli.py` diff is only 611 -> 614; Round 104 doc paragraph has the loader pointer.

## Remaining limits and what I could not prove

- Writer's gate timings did not reproduce: 614 tests in **1013.195s** vs 810.732s (+202.463s) and wall **2689s vs 2363s (+326s)**; audit jobs ran during the suite. Under the 1800s suite limit.
- Docker is not present: Worker 7 edit tasks and the gate ran on the host with `--allow-tests`; no isolated sandbox receipt, no full clean-repo self-development run (`passed_unverified`).
- TUI output was inspected as text only, no visual review; POSIX only, Windows not tested. No external network or secret values were used.
- Whole-tree `project_structure` still rejects `native_planner.py`, `selfdev.py`, and `test_naroth_cli.py`; `chat.py` has 5 nodes margin, `repo_answers.py` 128.
- The pre-existing duplicate docstring at `repo_answers.py` line 42 remains unchanged; it is not new.
- The 17-row set covers one small fixture and Simple/MAX; the 37 probes cover their known fixtures. Neither covers the 9 residual symbol prompts above.
- I did not do exhaustive regex fuzzing; the 9 residual prompts are concrete counterexamples, not an upper bound.

## Exact commands and results

1. Head/diff/hygiene: `git rev-parse FETCH_HEAD` -> `aa76423...`; `git rev-parse aa76423^` -> `b2138d2...`; `git rev-list --count b2138d2..aa76423` -> `1`; `git diff --name-status b2138d2..aa76423` -> 5 files; `round104_hygiene.py` -> `16 PASS 0 FAIL 0 LIMIT`, exit 0.
2. Constants: `round104_constants.py` -> `TYPO [85, 85] equal True`, `STOP [53, 53] equal True`, `BOTH EQUAL True`, exit 0.
3. New tests: `round104_new_tests.py` -> new 3/3 PASS; old 3/3 FAIL; `old_failures 20 old_errors 0`; loader new 614 / old 611; added 3 IDs, removed 0; MRO includes R104Mixin; clean true/true; exit 0.
4. Round 103 tests: `python3 -B -m unittest -q <4 round103 ids>` -> `Ran 4 tests in 0.205s / OK`, exit 0.
5. Worker 7: `round104_worker7_17.py old` -> `17/17`, exit 0, clean; `round104_worker7_17.py head` -> `17/17`, exit 0, clean.
6. 37 probes: `round103_rechecks_r101.py` with env pointing at `aa76423`/`b2138d2` -> `SUMMARY 36 PASS 1 FAIL 0 LIMIT`, exit 1 (single hardcoded node line); `round104_rechecks_r101.py` -> `SUMMARY 37 PASS 0 FAIL 0 LIMIT`, exit 0.
7. Edge probes: `round104_edge_probes.py` -> runtime 7/7 True, slowest refuses True, 4 change requests classifier+CLI True, missing symbol True, caller count True, `same 21 changed 15`, residual symbol false positives 9, exit 0.
8. Gate: `cd /tmp/naroth-cli-head-r104-24405f95/naroth-cli && PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py --expect-commit aa76423...` -> `OVERALL: PASS`, exit 0; 23/23 PASS; 614 tests in 1013.195s; wrapper exit 0; wall 2689s (start 1798115157, end 1798117846).

## Evidence

- `gate_r104.log`, `gate_r104.json`, `round104_gate_summary.py` - exact-head gate.
- `round104_hygiene.py`, `round104_hygiene.json` - nodes, bytes, changed files, byte-identical files, static checks, package import, project_structure (16 PASS).
- `round104_constants.py`, `round104_constants.json` - exact old/new equality of both compacted constants, with full value lists and canonical hashes.
- `round104_new_tests.py`, `round104_new_tests.json` - 3 new tests old FAIL (20 subtest failures) / new PASS, loader 611 -> 614, MRO, clean.
- `round104_worker7_17.py`, `round104_worker7_{old,head}.json`, `round104_worker7_{old,head}_results.json`, `round104_worker7_{old,head}_logs/`, `round104_worker7_{old,head}_tasks_snapshot.json` - 17-row set on b2138d2 and aa76423 (17/17 both).
- `round104_rechecks_r101.py`, `round104_rechecks_r101.json`, `round104_rechecks_r101_unmodified.json` - 37-probe suite (37/37 updated; 36/37 unmodified with only node-count failure).
- `round104_edge_probes.py`, `round104_edge_probes.json` - same 21 prompts, required runtime/CLI/dead/missing/caller checks, and 9 residual symbol false positives with CLI transcripts.
- `report.md` - this report.

## Need from you

One more small round, only for the remaining runtime symbol false positives. Keep all Round 104 wins (3 tests, 614 loader, 17/17, 37/37, constants equality, node/byte counts, gate 23/23) and fix:

1. Do not apply the runtime refusal to symbol or file lookups such as `Which file defines profile?`, `What does profile do?`, `Is profile defined in this repo?`, `Which file defines benchmark?`, `What does benchmark do?`, `What does runtime do?`, or `What does runtime mean?` when real functions exist.
2. Remove bare `profile`, `benchmark`, and single-word `runtime` (from `run\s*time`) from the runtime regex unless there is real performance context. Better still, resolve the repo symbol/file before the runtime route.
3. Add tests with actual `profile`, `benchmark`, and `runtime` functions covering those question shapes in API and CLI.

Nothing else is needed from you.
