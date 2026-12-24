# Round 106 check report

## Verdict: ONE MORE ROUND

Exact head `21bd513bd84176dbe0b35283f46c9bc2f3a82911` (parent `5ebace512489819ea5cdf1a6fc6b254e5bce1abc`) matches every numeric claim in the Round 106 brief and fixes the Round 105 defects:

- `repo_answers.py` **15,990 nodes / 95,563 bytes** (from 15,924 / 94,955; +66 nodes), **10 nodes under 16,000**; `chat.py` 15,995 / 87,605 unchanged; new `cli_phase2_round106_tests.py` **625 nodes / 5,007 bytes**; `round97` 1,684; `test_naroth_cli.py` 1,048,556 bytes; `EXPECTED_CLI_TEST_COUNT` 616 -> 618; `talk.py`, `chat.py`, `native_planner.py`, `gap_discovery.py`, `selfdev.py`, `symbol_graph.py`, `repo_scan.py`, `repo_format.py` byte-identical to `5ebace5`.
- `_TYPO_REPLACEMENTS` (85), `_CALL_SITE_TARGET_STOP` (53), and `_DEAD_WORDS` (32) have the **exact same values** as on `5ebace5` (identical canonical SHA-256 hashes).
- All 2 new Round 106 tests **fail on `5ebace5`** (30 subtest failures: 19 API + 11 CLI, 0 errors) and **pass on `21bd513b`**; loader goes **616 -> 618** with exactly 2 IDs added and 0 removed; focused rounds 103-106 tests **11/11 pass**.
- Worker 7's 17-row set: **17/17 on `5ebace5`** and **17/17 on `21bd513b`**, both rc 0 and clean.
- Round 101 37-probe suite: **36 PASS, 1 FAIL, 0 LIMIT unmodified**; the only failure is the hardcoded old node count (15,990 vs 15,924). With expected nodes updated: **37 PASS, 0 FAIL, 0 LIMIT**.
- Gate on exact head: **OVERALL: PASS**, exit code 0, **23/23 checks PASS**; suite `PASS full-cli-tests: 618 tests in 1055.526s; limit 1800s`; wrapper exit 0; wall **2621s** (start 1798129401, end 1798132022). Writer claimed 803.485s suite and 2,353s wall.

Round 106 fixes every Round 105 blocker I measured:

- The 9 symbol prompts answer through the API and **also through the real CLI** (9/9; was 5/9). The 4 CLI prompts that refused last round (`What does profile do?`, `What does benchmark do?`, `What does runtime do?`, `What does runtime mean?`) now give the real definition.
- `Is there a profile function?` answers `profile is defined in tools.py at line 4: def profile(x):.` in API and CLI; `Is there a zzzz function?` answers `no function, method, or class named 'zzzz' was found in the repository Python files.` They are no longer identical and no longer a generic directory listing.
- All **33 API edge prompts** and **4 CLI edge prompts** that failed in Round 105 now return the runtime refusal again. All **40/40** performance prompts refuse in API Simple and MAX; the 4 user prompts refuse in CLI. Zero performance false negatives vs `5ebace5`.
- The condensed `_symbol_answer` label branch gives **byte-identical text** to `5ebace5` for 27 defined-symbol prompts, 11 missing-symbol prompts, and 8 ambiguous-symbol prompts (0 non-`is there` text changes). The `zzzz` control changed only because of the new `is there` route (old generic listing -> new not-found message).

But Round 106 introduces two new defects, and one hygiene check fails:

1. **Reverse-fault refusal for symbols named like performance words.** Because the runtime refusal now wins unconditionally whenever `_RUNTIME_LIMIT_RE` matches, any defined symbol whose name is `speed`, `fast` (and similar performance words) cannot be looked up. **11 API prompts and 6 CLI prompts** that old `5ebace5` answered without refusal now refuse. File paths are safe (`speed.py`, `performance.py`, `latency.py`, `profiling.py`, `memory.py`, `runtime.py` all answer identically to old); the defect is on bare symbol names. Five of the six requested probes are clean (`What does runtime mean?`, `What does runtime.py do?`, `Which file defines runtime?`, `What does run_time do?`, `Where is memory.py?`); **`Is there a speed function?` refuses**. Also `What does speed do?`, `Where is speed defined?`, `Which file defines speed?`, `What does speed mean?`, `Describe speed.`, and `What does fast do?` regress from correct definitions to refusal.
2. **New `is there` regex captures prepositions as symbol names.** `Is there a function in tools.py?` (API and CLI), `Is there any function in tools.py?`, `Is there a method in tools.py?`, and `Is there a class in tools.py?` now answer `no function, method, or class named 'in' was found in tools.py.`; `Is there a function for pricing?` answers `... named 'for' ...`. Old `5ebace5` gave the sensible `tools.py` function listing (or repo listing).
3. **Hygiene 15 PASS, 1 FAIL:** `_RUNTIME_LOOKUP_RE` is now **unused dead code** (the old `runtime_lookup` use was removed and nothing reads it). The claim that it is anchored so stopwords cannot be identifiers has no effect. `_RUNTIME_STOP_ID` feeds only that dead regex. Old pre-existing unused names were `_ARGUMENT_ACTION_RE`, `_CODE_CALL_RE`, `is_repo_question`; new adds `_RUNTIME_LOOKUP_RE`.

Readiness stays 999; I did not prove the verified self-development receipt.

## Scope and exact heads

- Branch `work/laptop-coding-cli`, fetched via `cloud_git fetch work/laptop-coding-cli`, confirmed at `21bd513bd84176dbe0b35283f46c9bc2f3a82911`; parent `5ebace512489819ea5cdf1a6fc6b254e5bce1abc`; 1 commit in `5ebace5..21bd513`.
- Exactly 5 files changed: `collaboration/laptop-coding-cli.md` M, `naroth/naroth_cli/repo_answers.py` M, `naroth/tests/cli_phase2_round106_tests.py` A, `naroth/tests/cli_phase2_round97_tests.py` M, `naroth/tests/test_naroth_cli.py` M.
- Fresh worktrees: `/tmp/naroth-cli-head-r106-24405f95` (`21bd513b`) and `/tmp/naroth-cli-old-r106-24405f95` (`5ebace5`). Both clean before and after.
- Own branch `work/accuracy-auditor` only. No edit to `work/laptop-coding-cli`; no push to main, no merge, no deploy, no secrets. Worker 7's `audit_holdouts/` and `naroth/docs/` files are untouched.

## 1. Head, diff, node and byte counts

Command: `PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round106_hygiene.py` -> **15 PASS, 1 FAIL, 0 LIMIT**, exit 1.

| File | Status | Nodes old -> new | Bytes old -> new |
|---|---|---|---|
| `collaboration/laptop-coding-cli.md` | M | doc paragraph added | - |
| `naroth/naroth_cli/repo_answers.py` | M | 15,924 -> **15,990** (+66) | 94,955 -> **95,563** |
| `naroth/tests/cli_phase2_round106_tests.py` | A | - -> **625** | - -> 5,007 |
| `naroth/tests/cli_phase2_round97_tests.py` | M | 1,684 -> 1,684 | 11,166 -> 11,166 |
| `naroth/tests/test_naroth_cli.py` | M | 165,543 -> 165,543 | 1,048,556 -> 1,048,556 |
| `naroth/naroth_cli/chat.py` | unchanged | 15,995 -> 15,995 | 87,605 -> 87,605 |
| `naroth/naroth_cli/repo_scan.py` | unchanged | 5,886 -> 5,886 | 28,392 -> 28,392 |
| `naroth/naroth_cli/repo_format.py` | unchanged | 5,520 -> 5,520 | 26,081 -> 26,081 |

- `repo_answers.py` has **10 nodes margin**; `chat.py` still 5; new Round 106 test 625; round105 test 495 / 4,554 unchanged; `round103` test 389 / 5,602 and `round104` test 547 / 4,845 unchanged.
- Whole-tree scan: **341 `.py` files** (was 340), 0 parse errors, same 3 unchanged files over 16,000 (`test_naroth_cli.py` 165,543, `native_planner.py` 58,067, `selfdev.py` 16,749). `repo_answers.py` is not over.
- `talk.py` (`023a0543...`), `chat.py` (`b8687cf9...`), and `native_planner.py` (`2292c6d0...`) are byte-identical to `5ebace5`; `gap_discovery`, `selfdev`, `symbol_graph`, `repo_scan`, and `repo_format` too.
- Static: `_RUNTIME_STOP_ID` is the only added top-level name; `_RUNTIME_LOOKUP_RE` is **newly unused** (FAIL). The one pre-existing stray docstring (line 42) is unchanged; no added debug print/breakpoint/pdb/TODO/FIXME.
- Package import works: 19 public names old == new; 2 `from . import symbol_graph` relative imports; 7 routes including `profile`, `Is there a profile function?`, and `What does profile mean?` answer on a fixture through the package. Private names include `_RUNTIME_STOP_ID` and the 10 expected names.
- `project_structure` accepts `repo_answers.py`, `repo_scan.py`, `repo_format.py`, `chat.py`, and the round103/104/105/106 test files (`ok`); `native_planner.py` still rejected (`AST node limit exceeded`).
- New test file: exactly the 2 claimed tests, no skips, only stdlib/local imports, no unused locals or stray literals. Mixin chain `R106Mixin(R105Mixin)` and `R97Mixin(R106Mixin)`; round97 diff only the 4 mixin lines; `test_naroth_cli.py` diff only `EXPECTED_CLI_TEST_COUNT` 616 -> 618. Round 106 doc paragraph keeps `(test count: see the loader)` with no hard-coded count.

## 2. Constants equality proof

Command: `PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round106_constants.py` -> exit 0, **ALL EQUAL True**.

| Constant | Old type / length | New type / length | Only old | Only new | Value diffs | Canonical SHA-256 old = new |
|---|---|---|---|---|---|---|
| `_TYPO_REPLACEMENTS` | dict / 85 | dict / 85 | [] | [] | [] | `b56a68da24d353b2db8722567828098cfb3883718f423116d2eef6cab8638e55` |
| `_CALL_SITE_TARGET_STOP` | frozenset / 53 | frozenset / 53 | [] | [] | - | `ccd22eece670a00c4e8d7420442ba0ab8cb5e69902cc1970e64dac28ad70ab78` |
| `_DEAD_WORDS` | frozenset / 32 | frozenset / 32 | [] | [] | - | `7a6881964f0105ebec8de7860bb0bad00ec20c626a325e414a6f213e6c054315` |

## 3. New Round 106 tests, loader and focused tests

Command: `PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round106_new_tests.py` -> exit 0.

| Test | `5ebace5` (old) | `21bd513b` (new) |
|---|---|---|
| `test_round106_runtime_refusal_wins_and_symbol_lookups_name_symbols_api` | FAIL, 19 failures | PASS |
| `test_round106_real_cli_routes_symbol_questions_and_refuses_performance` | FAIL, 11 failures | PASS |
| **Total** | **2 FAIL, 30 subtest failures, 0 errors** | **2 PASS** |

- Loader: **618 new**, **616 old**; exactly 2 test IDs added (the 2 Round 106 methods), 0 removed; `EXPECTED_CLI_TEST_COUNT` 616 old / 618 new; MRO includes `R97Mixin -> R106Mixin -> R105Mixin -> R104Mixin`.
- Focused rounds 103-106 tests on `NarothCliTests` (4+3+2+2 = 11 methods): **11/11 PASS**, 12.697s, exit 0 (`round106_focused.log`). This matches the writer's 11/11 claim.
- Worktrees clean after both runs.

## 4. Worker 7's 17-row set

Commands:

```
PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round106_worker7_17.py old
PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round106_worker7_17.py head
```

- Old `5ebace5`: **17/17**, rc 0, worktree clean.
- New `21bd513b`: **17/17**, rc 0, worktree clean.
- Task snapshot equals the branch JSON and the runner was not modified: `runner_tasks_equal_json: true`, `fixture_equal_json: true`.

## 5. Round 101 37-probe suite

Commands:

```
PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round106_rechecks_r101.py
R105_NEW_ROOT=/tmp/naroth-cli-head-r106-24405f95 R105_OLD_ROOT=/tmp/naroth-cli-old-r106-24405f95 \
R105_NEW_HEAD=21bd513bd84176dbe0b35283f46c9bc2f3a82911 R105_OLD_HEAD=5ebace512489819ea5cdf1a6fc6b254e5bce1abc \
R105_OUT=round106_rechecks_r101_unmodified.json PYTHONDONTWRITEBYTECODE=1 python3 -B \
collaboration/laptop-coding-cli-terminal-check/round105_rechecks_r101.py
```

- Updated script (defaults and node expectation 15,990): **37 PASS, 0 FAIL, 0 LIMIT**, exit 0; worktrees clean.
- Unmodified script: **36 PASS, 1 FAIL, 0 LIMIT**, exit 1; the only failure is the node expectation line (`repo_answers.py 15,924 (from 15,872)` vs actual 15,990 / old 15,924). This matches the writer's claim.

## 6. Nine symbol prompts, profile/zzzz control: API and real CLI

Commands: `round106_edge_probes.py` (API Simple and MAX via `repo_answers.answer_question`; real CLI `python3 -B -m naroth_cli --plain --level Simple -p <prompt>` with cwd at the fixture repo). Fixture has real functions `profile` (line 4), `benchmark` (line 8), `runtime` (line 12) in `tools.py`, plus `pricing.py` and `memory.py`.

| Prompt | New API answer | New CLI |
|---|---|---|
| `Which file defines profile?` | `profile is defined in tools.py at line 4: def profile(x):.` | same definition |
| `What does profile do?` | `profile is defined in tools.py at line 4: def profile(x):.` | same definition |
| `Is profile defined in this repo?` | `profile is defined in tools.py at line 4: def profile(x):.` | same definition |
| `Which file defines benchmark?` | `benchmark is defined in tools.py at line 8: def benchmark(x):.` | same definition |
| `What does benchmark do?` | `benchmark is defined in tools.py at line 8: def benchmark(x):.` | same definition |
| `What does runtime do?` | `runtime is defined in tools.py at line 12: def runtime(x):.` | same definition |
| `Which function is profile in?` | listing of 5 top-level functions (includes `tools.py: profile (line 4)`) | same listing |
| `Is there a profile function?` | `profile is defined in tools.py at line 4: def profile(x):.` | same definition |
| `What does runtime mean?` | `runtime is defined in tools.py at line 12: def runtime(x):.` | same definition |

- API: **9/9 no refusal**, all expected facts present. CLI: **9/9 answer**, 0 generic refusals, 0 runtime refusals (Round 105 had 4 CLI generic refusals).
- Real CLI control: `Is there a profile function?` -> `profile is defined in tools.py at line 4: def profile(x):.`; `Is there a zzzz function?` -> `no function, method, or class named 'zzzz' was found in the repository Python files.` (old `5ebace5` CLI gave the same generic 4-file listing for both).
- API control: `Is there a zzzz function?` is different from `Is there a profile function?` (`profile_zzzz_different_new: true`), names `zzzz`, and is not a generic listing.

## 7. Shrink check: `_symbol_answer` output text old vs new

Command: `PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round106_symbol_compare.py` -> exit 0.

| Group | Prompts | Same text old vs new | Changed |
|---|---|---|---|
| Defined symbols (`profile`, `benchmark`, `runtime`; do/mean/where/which/describe/explain/define/return/arguments/signature) | 27 | **27** | 0 |
| Missing symbols (`zzzz`; do/mean/where/which/describe/explain/is defined) | 11 | **11** | 0 |
| Ambiguous symbols (`ember` in one.py and two.py; `helper`) | 11 | 8 (all non-`is there`) | 3 `is there` prompts |
| `zzzz` control / `is there` lookups | 9 | 0 | 9 (intended) |

- Non-`is there` text changes: **[]** (none). The condensed label branch gives the same text as `5ebace5` for defined, missing, and ambiguous symbols.
- Changed `is there` prompts are the intended fix: `Is there an ember function?` -> `the name ember matches 2 symbols: ember in one.py at line 1; ember in two.py at line 1. Which one do you mean?`; `Is there a helper function?` -> `helper is defined in helpers.py at line 1: def helper(x):.`; `Is there a zzzz function?` -> `no function, method, or class named 'zzzz' was found in the repository Python files.`; `Is there a profile/benchmark/runtime function/method/class?` -> definition.
- **New wrong captures** (not in the label branch; from the new `is there` regex): `Is there a function in tools.py?`, `Is there any function in tools.py?`, `Is there a method in tools.py?`, `Is there a class in tools.py?` -> `no function, method, or class named 'in' was found in tools.py.`; `Is there a function for pricing?` -> `... named 'for' ...`. Old gave the `tools.py` listing / repo listing. CLI gives the same `'in'` answer for `Is there a function in tools.py?`.

## 8. Performance prompts rerun on `21bd513b`

Commands: `round106_edge_probes.py` (same fixture and prompt list as Round 105) and `round106_reverse_probes.py`.

- Round 105's **33 API prompts** that old `aa76423` refused and `5ebace5` answered: **33/33 return the runtime refusal again** in `21bd513b`.
- Round 105's **4 CLI prompts** that failed: **4/4 return the runtime refusal again** in the real CLI (`What is the slowest function in tools.py?`, `Which function is the slowest at runtime in tools.py?`, `Which method has the highest memory usage in tools.py?`, `What is the performance of tools.py?`).
- All **40/40** `PERF_ALL` prompts refuse in API Simple and MAX; the 4 user prompts refuse in CLI; the 8 `CLI_MIXED` prompts either return the runtime refusal or a pre-existing non-runtime reply unchanged from `5ebace5`.
- Performance regressions vs `5ebace5`: **0 API, 0 CLI runtime-refusal** (`performance_regression_count: 0`, `cli_runtime_refusal_regression_count: 0`).
- Pre-existing CLI behavior unchanged from `5ebace5`: `What is the speed of profile?`, `How long does profile take?`, `How much memory does benchmark use?`, and `What is the runtime of runtime?` still return the generic refusal `I don't know that from the repo or a real run, and I won't guess.`; `Describe the speed of profile.` still returns `Task planner_failed: ... could not match an explicit function reference ...` (same as Round 105 old and new). These are not new and not in the 4 CLI prompts the writer claimed.

## 9. Reverse-fault hunt

Fixture: `tools.py` (`profile` line 4, `benchmark` line 8, `runtime` line 12), `runtime.py` (`run_now` line 4), `memory.py` (`keep_alive` line 4), `speedbox.py` (`speed` line 4, `run_time` line 8, `memory` line 12, `fast` line 16). Command: `round106_reverse_probes.py` (API old/new and real CLI old/new), plus `round106_reverse_paths.json` for file-path probes.

| Requested probe | API old (`5ebace5`) | API new (`21bd513b`) | CLI new | Result |
|---|---|---|---|---|
| `What does runtime mean?` | definition | definition | definition | OK |
| `What does runtime.py do?` | `runtime.py has 5 lines; 1 function(s): run_now (line 4).` | same | same | OK |
| `Which file defines runtime?` | definition | definition | definition | OK |
| `What does run_time do?` | definition | definition | definition | OK |
| `Where is memory.py?` | `memory.py has 5 lines; 1 function(s): keep_alive (line 4).` | same | same | OK |
| `Is there a speed function?` | repo directory listing | **runtime refusal** | **runtime refusal** | **DEFECT** |

- File paths with performance words are protected by path masking: `What does speed.py do?`, `Where is speed.py?`, `Which functions are in speed.py?`, `What does performance.py contain?`, `Where is performance.py?`, `What does latency.py do?`, `What does profiling.py do?`, `What does memory.py contain?`, `What does runtime.py contain?`, `Which file has speed.py?` all give identical file answers old vs new (0 changes). `Is there a speed file?` refused in both old and new.
- Bare symbols named with performance words regress: **11 API prompts** and **6 CLI prompts** changed from non-refusal in `5ebace5` to runtime refusal in `21bd513b`:
  - `What does speed do?` (API old definition; new refusal; CLI old generic refusal, new runtime refusal)
  - `What does speed mean?`, `Where is speed defined?`, `Which file defines speed?`, `Describe speed.`, `Define speed.`, `Is there a function named speed?` (API old definition where defined, new refusal; CLI `Where is speed defined?`, `Which file defines speed?`, `Is there a function named speed?` old answered, new refuses)
  - `What does fast do?`, `Is there a fast function?`, `Which file defines fast?` (API old definition, new refusal; CLI old definition for `What does fast do?`, new refusal)
- Non-regressed: `Is there a memory function?`, `Is there a run_time function?`, `Is there a function called run_time?` now answer definitions (old generic listing); `What does memory do?`, `Where is memory defined?`, `What does run_time return?`, `Explain run_time.` keep definitions.

## 10. Smallest blocking defect list

Old answers are from `5ebace5`; new answers are from `21bd513b`. Speed rows use the reverse-probe fixture; the last row uses the base fixture (`tools.py` with `profile`, `benchmark`, `runtime`).

| # | Prompt | Old answer (`5ebace5`) | New answer (`21bd513b`) | Expected |
|---|---|---|---|---|
| 1 | `Where is speed defined?` (API + CLI) | `Repo check: speed is defined in speedbox.py at line 4: def speed(x):.` (API and CLI) | `Repo check: I cannot tell runtime speed or memory use without running or profiling the code.` (API and CLI) | `Repo check: speed is defined in speedbox.py at line 4: def speed(x):.` |
| 2 | `What does speed do?` (API) | `Repo check: speed is defined in speedbox.py at line 4: def speed(x):.` | `Repo check: I cannot tell runtime speed or memory use without running or profiling the code.` | Same definition as old (CLI old was generic refusal; new CLI also runtime refusal) |
| 3 | `Is there a speed function?` (API + CLI, requested probe) | `Repo check: fixture_repo at <REPO> has 5 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, memory.py, runtime.py, speedbox.py, tools.py.` (API and CLI) | `Repo check: I cannot tell runtime speed or memory use without running or profiling the code.` (API and CLI) | `Repo check: speed is defined in speedbox.py at line 4: def speed(x):.` (same shape as `Is there a profile function?` now) |
| 4 | `Is there a function in tools.py?` (API + CLI) | `Repo check: tools.py has 13 lines; 3 function(s): profile (line 4), benchmark (line 8), runtime (line 12).` | `Repo check: no function, method, or class named 'in' was found in tools.py.` (API and CLI) | `Repo check: tools.py has 13 lines; 3 function(s): profile (line 4), benchmark (line 8), runtime (line 12).` |

Related same-cause cases:

- Performance-word symbol names: 11 API regressions (`Is there a speed function?`, `What does speed do?`, `What does speed mean?`, `Where is speed defined?`, `Which file defines speed?`, `What does fast do?`, `Is there a fast function?`, `Which file defines fast?`, `Describe speed.`, `Define speed.`, `Is there a function named speed?`) and 6 CLI regressions (`Is there a speed function?`, `Where is speed defined?`, `Which file defines speed?`, `Is there a fast function?`, `Which file defines fast?`, `Is there a function named speed?`).
- `is there` wrong captures: `Is there any function in tools.py?`, `Is there a method in tools.py?`, `Is there a class in tools.py?` -> `'in'`; `Is there a function for pricing?` -> `'for'`.
- Hygiene: `_RUNTIME_LOOKUP_RE` is unused dead code; `_RUNTIME_STOP_ID` feeds only it. Removing both recovers nodes from the 10-node margin.

Root causes:

- `answer_question` now returns the runtime refusal as soon as `_RUNTIME_LIMIT_RE.search(runtime_text)` matches; the old lookup guard is gone. `_RUNTIME_LIMIT_RE` matches bare `\bspeed\b` and `\bfast(?:er|est)?\b` anywhere, so a symbol named `speed` or `fast` triggers refusal before `_symbol_answer` runs. `_mask_paths` protects file paths but not bare symbol names.
- The new `_symbol_answer` `is there` branch uses `(?:(?:function|method|class)\s+)?` then captures any identifier; `in`, `for`, `that`, `to` are accepted as name. `_SYMBOL_QUESTION` now includes `is there`, so this branch runs.
- `_RUNTIME_LOOKUP_RE` is no longer read anywhere after `runtime_lookup` was removed; its new stopword anchor has no effect.

Suggested smallest fix direction:

- Keep the runtime refusal for real performance questions, but do not refuse a definition/file lookup of a repo symbol whose own name is a performance word. Check for a definition-shaped lookup of a defined symbol (`what does <symbol> do/mean`, `where is <symbol> defined`, `which file defines <symbol>`, `is there a <symbol> function`, `describe/define/explain <symbol>`) before the refusal, or limit bare `speed`/`fast` refusal to performance phrases (`speed of`, `how fast`, `fastest`, `slowest`, `at runtime`, `memory usage`) while keeping `What is the speed of profile?`, `How fast is profile?`, and `Which function is the slowest at runtime?` refused.
- In the `is there` branch, reject stopword/preposition names (`in`, `for`, `to`, `that`, `with`, `on`, `of`, `from`, `called`, `named`) and answer the file summary when the question is `Is there a function in <file>?`.
- Remove `_RUNTIME_LOOKUP_RE` and `_RUNTIME_STOP_ID` (or use them) so the hygiene check passes and the anchoring claim is true.
- Keep all Round 103-106 wins (9 symbol prompts API+CLI, profile/zzzz control, all 33 API and 4 CLI performance refusals, 17 rows, 37 probes, shrink equality).

## 11. Full gate on exact head

Command:

```
cd /tmp/naroth-cli-head-r106-24405f95/naroth-cli && \
PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py --expect-commit 21bd513bd84176dbe0b35283f46c9bc2f3a82911
```

- Result: **`OVERALL: PASS`**, **`exit code: 0`**, wrapper exit 0; **23/23 checks PASS**; `PASS full-cli-tests: 618 tests in 1055.526s; limit 1800s`.
- `PASS real-repo-unchanged: HEAD 21bd513bd84176dbe0b35283f46c9bc2f3a82911 (target 21bd513bd84176dbe0b35283f46c9bc2f3a82911), status and diff unchanged`.
- Other checks: `PASS self-test: NAROTH SELF-TEST PASSED`; `PASS audit-55: pass=0 fixed=55 error=0`; `PASS real-probe-36: fixed=36 abstain=0 fail=0`; `PASS generalization-probe-30: fixed=13 abstain=17 fail=0`; all body/loop/function probes PASS with 0 fail (details in `gate_r106.log`); `PASS plain-ansi: plain_rc=0 plain_clean=True color_rc=0 color_ansi=True help_clean=True chat_clean=True`.
- Wall: start 1798129401, end 1798132022, elapsed **2621s** (writer 2,353s, +268s); suite **1055.526s** (writer 803.485s, +252.041s). Several audit jobs ran at the same time on the same VM during my suite; the test count and all 23 checks match.

## What I could not prove

- Docker is absent in this sandbox, so I could not run the isolated container-test path; the gate's `full-cli-tests` and fixture tests use the local Python path.
- I did not prove the verified self-development receipt; readiness stays 999.

## Evidence files (all under `collaboration/laptop-coding-cli-terminal-check/`)

- `round106_hygiene.py` / `.json` / `.log` - 15 PASS, 1 FAIL (unused `_RUNTIME_LOOKUP_RE`); nodes, bytes, unchanged files, package, project_structure.
- `round106_constants.py` / `.json` - exact equality proof for the three constants.
- `round106_new_tests.py` / `.json` / `.log` - fail-old (30 failures) / pass-new, loader 616 -> 618, MRO.
- `round106_focused.log` - rounds 103-106 focused tests, 11/11 pass.
- `round106_worker7_17.py`, `round106_worker7_{old,head}.json`, `round106_worker7_{old,head}_results.json`, `round106_worker7_{old,head}_logs/`, `round106_worker7_{old,head}_tasks_snapshot.json` - 17-row reruns, 17/17 both.
- `round106_rechecks_r101.py` / `.json` / `.log` - updated 37 probes, 37/37.
- `round106_rechecks_r101_unmodified.json` / `.log` - unmodified 37 probes, 36/37 (node expectation only).
- `round106_edge_probes.py` / `.json` / `.log` - 9 prompts API+CLI old/new, 40 performance prompts, control probes, regex analyses.
- `round106_symbol_compare.py` / `.json` - text diff of `_symbol_answer` old vs new for defined, missing, ambiguous and `is there` prompts.
- `round106_reverse_probes.py` / `.json` / `.log` - reverse-fault probes (symbols named speed/fast/run_time/memory, runtime.py/memory.py paths).
- `round106_reverse_paths.json` - performance-word file path probes.
- `gate_r106.log`, `gate_r106.json`, `round106_gate_summary.py` - exact-head gate.
