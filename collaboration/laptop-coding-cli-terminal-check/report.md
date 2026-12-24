# Round 108 check report

## Verdict: ONE MORE ROUND

Exact head `da0da56e1fca41eb633313b39a99fa0f4c07c9cb` (parent `8fbbac3ac1d5a25d8124875ed5fcf6f7e058dd93`) matches the Round 108 headline numbers and fixes the two Round 107 blocker tables:

- **Hygiene 16 PASS, 0 FAIL, 0 LIMIT** (exit 0). `repo_answers.py` **15,220 -> 14,897 nodes** (delta **-323**; 90,768 -> 88,804 B), **1,103 nodes under 16,000**; `repo_format.py` 6,543 -> **7,536 nodes** (32,185 -> 38,472 B); `chat.py` 15,995 and `talk.py` 5,052 byte-identical to the parent; new `cli_phase2_round108_tests.py` **394 nodes / 4,042 B**; `round107` test unchanged at 1,038 / 7,670; `test_naroth_cli.py` 165,543 nodes / 1,048,556 B unchanged; `gap_discovery.py` SHA-256 unchanged (`5dbd61f2...`); `EXPECTED_CLI_TEST_COUNT` 621 -> **624**.
- Round 107 defects, verbatim: **10/10 blocker prompts pass in API (Simple + MAX) and 10/10 in real CLI**; the 14 Round 107 defect prompts also still pass **14/14 API and 14/14 CLI**, and match parent `8fbbac3` on all 14.
- 27/11/8 text compare vs `5ebace5`: **26/27 defined, 11/11 missing, 7/8 ambiguous** identical in Simple and MAX. The two changed prompts are the same improved answers as Round 107 (`Define runtime.` and `Is there an ember function?`). Both reverse probes stay at their Round 107 answers (Simple and MAX).
- Perf-word lookups: **32/36 match `5ebace5` exactly**; **1** (`Where is memory used?`) gives the honest runtime refusal where `5ebace5` gave a repo summary; **3** give a symbol definition instead of refusing (`Where is speed used?`, `Where is fast used?`, `Where is speed set?`) and are the same on parent `8fbbac3`. All **13/13** false-negative guard prompts stay refused in API Simple + MAX and real CLI.
- Refusal side: **33/33 API edge + 4/4 CLI edge** prompts refuse; **40/40 performance** prompts refuse in Simple and MAX; 0 performance regressions, 0 CLI regressions; both must-refuse prompts refuse in API and CLI; 9/9 symbol prompts answer.
- Worker 7's 17-row set: **17/17 on `8fbbac3`** and **17/17 on `da0da56e`**, rc 0, clean; task snapshot equals branch JSON. Round 101 37-probe suite: **37 PASS, 0 FAIL, 0 LIMIT** on the new real node counts.
- Full gate on exact head: **OVERALL PASS**, exit 0, **23/23 checks PASS**, `PASS full-cli-tests: 624 tests in 1114.515s; limit 1800s`; wall **2803s** (46m43s). Disk did not run low: `/` had **9.0G available before and after** (8% used); there were no `/tmp/naroth-cli-gate-*` folders in the start or end `/tmp` listing and none after the run. The writer's disk/stale-folder failure did not occur in my run.

But Round 108 introduces **new wrong answers from the stopword-symbol fix**. On the writer's own Round 108 fixture (`extra.py` defines `helper` 4, `any` 8, `called` 12), ordinary English questions now match the real symbols `any` and `called` as determiners or relation words:

1. **A symbol named `any` captures `is there any ...` questions.** `Is there any speed function?` (parent `8fbbac3`: `speed` definition) now answers `the name any matches 2 symbols: any in extra.py at line 8; speed in speedbox.py at line 4. Which one do you mean?`. `Is there any function in extra.py?` (parent: extra.py listing) now answers `any` definition. `Is there any zzzz method?` (parent: `no function ... named 'zzzz'`) now answers `any` definition.
2. **A symbol named `called` captures `function called X` questions.** `Is there a function called speed?` (parent `8fbbac3`: `speed` definition) now answers `the name called matches 2 symbols: called in extra.py at line 12; speed in speedbox.py at line 4. Which one do you mean?`. `Is there any function called called?` (parent: repo summary) now answers `the name any matches 2 symbols: any in extra.py at line 8; called in extra.py at line 12. Which one do you mean?` instead of the `called` definition.
3. **A symbol named `function` captures the word `function`.** On a second holdout fixture (`stop.py` defines `function`, `method`, `defined`, `named`, `any`, `called`), `Is there an any function?`, `Is there a function called called?`, and `Is there a benchmark function for speed?` all become wrong ambiguity answers between the asked symbol and `function`. `What does the function speed do?` becomes ambiguity `function`/`speed` instead of the `speed` definition.

Smallest blocking list with exact prompt, old answer, new answer, and expected answer is in section 9. Readiness stays 999; I did not prove the verified self-development receipt.

## Scope and exact heads

- Branch `work/laptop-coding-cli` fetched via `cloud_git fetch work/laptop-coding-cli`, confirmed at `da0da56e1fca41eb633313b39a99fa0f4c07c9cb`; parent `8fbbac3ac1d5a25d8124875ed5fcf6f7e058dd93`; 1 commit in `8fbbac3ac..da0da56e`. Baseline for text comparison: `5ebace512489819ea5cdf1a6fc6b254e5bce1abc`.
- Exactly 6 files changed: `collaboration/laptop-coding-cli.md` M, `naroth/naroth_cli/repo_answers.py` M, `naroth/naroth_cli/repo_format.py` M, `naroth/tests/cli_phase2_round108_tests.py` A, `naroth/tests/cli_phase2_round97_tests.py` M, `naroth/tests/test_naroth_cli.py` M.
- Fresh detached worktrees: `/tmp/naroth-cli-head-r108-24405f95` (`da0da56e`), `/tmp/naroth-cli-old-r108-24405f95` (`8fbbac3`), `/tmp/naroth-cli-o5-r108-24405f95` (`5ebace5`). All clean before and after.
- Own branch `work/accuracy-auditor` only. No edit to `work/laptop-coding-cli`; no push to main, no merge, no deploy, no secrets. `audit_holdouts/` and `naroth/docs/` untouched.

## 1. Head, diff, node and byte counts

Command: `PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round108_hygiene.py` -> **16 PASS, 0 FAIL, 0 LIMIT**, exit 0.

| File | Status | Nodes old -> new | Bytes old -> new |
|---|---|---|---|
| `collaboration/laptop-coding-cli.md` | M | doc paragraph added | - |
| `naroth/naroth_cli/repo_answers.py` | M | 15,220 -> **14,897** (-323) | 90,768 -> **88,804** |
| `naroth/naroth_cli/repo_format.py` | M | 6,543 -> **7,536** (+993) | 32,185 -> **38,472** |
| `naroth/tests/cli_phase2_round108_tests.py` | A | - -> **394** | - -> **4,042** |
| `naroth/tests/cli_phase2_round97_tests.py` | M | 1,684 -> 1,684 | 11,166 -> 11,166 |
| `naroth/tests/test_naroth_cli.py` | M | 165,543 -> 165,543 | 1,048,556 -> 1,048,556 |
| `naroth/naroth_cli/chat.py` | unchanged | 15,995 -> 15,995 | 87,605 -> 87,605 |
| `naroth/naroth_cli/talk.py` | unchanged | 5,052 -> 5,052 | 36,077 -> 36,077 |
| `naroth/naroth_cli/repo_scan.py` | unchanged | 5,886 -> 5,886 | 28,392 -> 28,392 |
| `naroth/tests/cli_phase2_round107_tests.py` | unchanged | 1,038 -> 1,038 | 7,670 -> 7,670 |

- Margins: `repo_answers.py` **1,103 nodes**; `chat.py` 5; `repo_format.py` 8,464; round108 test 394. Round106 test 625 / 5,007 unchanged (both heads); round103 389 / 5,602; round104 547 / 4,845; round105 495 / 4,554.
- Whole-tree scan: **342 `.py` files old, 343 new** (one new test), 0 parse errors, same 3 unchanged files over 16,000 (`test_naroth_cli.py` 165,543, `native_planner.py` 58,067, `selfdev.py` 16,749). `repo_answers.py` and `repo_format.py` are not over.
- `talk.py` (`023a0543...`), `chat.py` (`b8687cf9...`), `native_planner.py` (`2292c6d0...`), `gap_discovery.py` (`5dbd61f2...`), `selfdev.py`, `symbol_graph.py`, and `repo_scan.py` are byte-identical to `8fbbac3`.
- Move/static details: removed from `repo_answers.py` top names: `_RUNTIME_LIMIT_RE`, `_RUNTIME_WORD_RE`, `_RUNTIME_MEASURE_RE`, `_mask_paths`, `_runtime_refuses`; added: none. `repo_format.py` added 11 names and removed none: `_RELATION_BOUNDARY_RE`, `_RUNTIME_CONTEXT_RE`, `_RUNTIME_DEFINED_RE`, `_RUNTIME_LIMIT_RE`, `_RUNTIME_MEASURE_RE`, `_RUNTIME_MODIFIER_RE`, `_RUNTIME_WORD_RE`, `_mask_paths`, `_runtime_refuses`, `_subject_symbol_candidates`, `_symbol_candidates`. `repo_answers.py` imports 9 runtime/symbol names from `repo_format.py`. `_SYMBOL_CAPTURE_STOP` appears 2 times in `repo_format.py` (definition plus 1 use). `_RUNTIME_LOOKUP_RE` and `_RUNTIME_STOP_ID` stay absent. No new unused names or locals. No stray string literal added; one pre-existing duplicate docstring unchanged; no debug print/breakpoint/pdb/TODO/FIXME added.
- Package check: import works with relative imports; public names old == new; the 9 moved runtime/symbol names are the same objects as in `repo_format.py`; `_symbol_answer is repo_format._symbol_answer`; `_RUNTIME_LOOKUP_RE`/`_RUNTIME_STOP_ID` absent; 7 exercise routes pass. `project_structure` accepts `repo_answers.py`, `repo_scan.py`, `repo_format.py`, `chat.py`, and the round103/104/105/106/107/108 test files; `native_planner.py` still rejected.
- New test file: exactly the 3 claimed tests, no skips, only stdlib/local imports, no unused locals or stray literals. Mixin chain `R108Mixin(R107Mixin)` and `R97Mixin(R108Mixin)`; round97 diff only the 4 mixin lines; `test_naroth_cli.py` diff only `EXPECTED_CLI_TEST_COUNT` 621 -> 624. Round 108 doc paragraph keeps the loader test-count pointer without a hard-coded count.
- Constants equal: `_TYPO_REPLACEMENTS` (85) SHA `b56a68da...`, `_CALL_SITE_TARGET_STOP` (53) SHA `ccd22eec...`, `_DEAD_WORDS` (32) SHA `7a688196...` — all equal to `5ebace5`.

## 2. Round 108 blocker prompts and Round 107 defect prompts

Command: `PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round108_defect_probes.py` -> exit 0. Fixture: `tools.py` (`profile` 4, `benchmark` 8, `runtime` 12), `pricing.py`, `memory.py`, `speedbox.py` (`speed` 4, `fast` 8), `runtime.py`, `extra.py` (`helper` 4, `any` 8, `called` 12).

**10/10 API pass (Simple + MAX), 10/10 real CLI pass, 0 refusals on head.** All 10 answers are exact matches to the requested text:

| Prompt | Exact head answer (API Simple and CLI) | Result |
|---|---|---|
| `Is there an any function?` | `Repo check: any is defined in extra.py at line 8: def any(x):.` | PASS |
| `Is there a function named any?` | `Repo check: any is defined in extra.py at line 8: def any(x):.` | PASS |
| `Is there an any?` | `Repo check: any is defined in extra.py at line 8: def any(x):.` | PASS |
| `Is there a function called called?` | `Repo check: called is defined in extra.py at line 12: def called(x):.` | PASS |
| `Is there a benchmark function for speed?` | `Repo check: benchmark is defined in tools.py at line 8: def benchmark(x):.` | PASS |
| `Is there a profile function for speed?` | `Repo check: profile is defined in tools.py at line 4: def profile(x):.` | PASS |
| `Is there a runtime function for speed?` | `Repo check: runtime is defined in tools.py at line 12: def runtime(x):.` | PASS |
| `Is there a benchmark function for fast?` | `Repo check: benchmark is defined in tools.py at line 8: def benchmark(x):.` | PASS |
| `Is there a benchmark function for latency?` | `Repo check: benchmark is defined in tools.py at line 8: def benchmark(x):.` | PASS |
| `Is there a benchmark function for memory?` | `Repo check: benchmark is defined in tools.py at line 8: def benchmark(x):.` | PASS |

- MAX mirrors Simple (`MAX INSPECTED THE REPO: ...`) for all 10; no `the name <asked> matches 2 symbols` answers.
- Parent `8fbbac3` answers differ on 9 of 10 (all except `Is there a benchmark function for memory?`, which already returned the `benchmark` definition on the parent fixture). `5ebace5` gave the repo summary on these rows.
- The 14 Round 107 defect prompts: **14/14 API pass, 14/14 CLI pass, 14/14 equal to parent `8fbbac3`**. No refusals, no `'in'`/`'for'` captures. `Is there a function in tools.py?`, `Is there any function/method/class in tools.py?`, and `Is there a function for pricing?` keep the correct listing/fallback.

## 3. Exact 27 defined / 11 missing / 8 ambiguous text compare

Command: `PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round108_symbol_compare.py` -> exit 0. Same fixture prompts on `5ebace5`, parent `8fbbac3`, and head `da0da56e`, Simple and MAX, repo path and uppercase repo path normalized.

| Group | Prompts | Same text vs `5ebace5` | Changed vs `5ebace5` | Changed vs parent `8fbbac3` |
|---|---|---|---|---|
| defined | 27 | 26 | 1: `Define runtime.` | 0 |
| missing | 11 | 11 | 0 | 0 |
| ambiguous | 8 | 7 | 1: `Is there an ember function?` | 0 |
| ambiguous_extra (helper/zzzz) | 3 | 1 | 2: `Is there a helper function?`, `Is there a zzzz function?` | 0 |
| zzzz_control | 9 | 0 | 9 (expected, `is there` route) | 0 |
| is_there_extra | 7 | 6 | 1: `Is there a function to profile?` | 0 |

- `Define runtime.`: `5ebace5` gave the repo summary; head gives `Repo check: runtime is defined in tools.py at line 12: def runtime(x):.` (Simple and MAX). This is the Round 107 answer, unchanged.
- `Is there an ember function?`: `5ebace5` gave the repo summary; head gives `Repo check: the name ember matches 2 symbols: ember in one.py at line 1; ember in two.py at line 1. Which one do you mean?` (Simple and MAX). This is the Round 107 answer, unchanged.
- Reverse probes: head equals parent `8fbbac3` on both Simple and MAX for both prompts (`same_simple_as_r107` and `same_max_as_r107` true).
- Every group has **0 text changes vs parent `8fbbac3`** on this list.

## 4. Perf-word lookup recovery on `5ebace5` and false-negative guards

Command: `PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round108_perf_lookups.py` -> exit 0. Fixture: `tools.py` (`profile` 4, `benchmark` 8, `runtime` 12), `speedbox.py` (`speed` 4, `fast` 8), `pricing.py`, `memory.py`, `runtime.py`, `extra.py` (`helper` 4, `any` 8, `called` 12).

Lookup prompts: 36 total.

- **32/36 match `5ebace5` exactly** (API Simple and CLI), including:
  - `Where is latency defined?` -> `Repo check: no function, method, or class named 'latency' was found in the repository Python files.` (`5ebace5` same; parent `8fbbac3` refused).
  - `Where is performance defined?`, `Where is profiling defined?`, `Where is throughput defined?`, `Where is bottleneck defined?` -> the matching not-found text (`5ebace5` same; parent refused).
  - `Where is latency used?`, `Where is performance used?`, `Where is profiling used?`, `Where is throughput used?`, `Where is bottleneck used?`, `Where is runtime used?` -> runtime refusal (`5ebace5` same).
  - `Which file defines latency?`, `Which file defines performance?`, `Which file defines memory?`, `Which file defines profiling?` -> runtime refusal (`5ebace5` same).
  - `Describe latency.`, `Describe memory.`, `What does latency do?`, `What does memory do?`, `What does performance do?`, `What is latency?`, `What is memory?`, `Where is latency handled?`, `Where is memory allocated?`, `Where is runtime configured?` -> `5ebace5` same.
  - `Where is speed defined?`, `Where is fast defined?`, `Where is runtime defined?`, `Where is memory defined?` -> matching definitions / not-found text (`5ebace5` same).
- **1 honest runtime refusal where `5ebace5` differed**: `Where is memory used?` -> `5ebace5`: `Repo check: fixture_repo at <REPO> has 7 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, extra.py, memory.py, pricing.py, runtime.py, speedbox.py, tools.py.`; head: `Repo check: I cannot tell runtime speed or memory use without running or profiling the code.`; CLI head: `I don't know that from the repo or a real run, and I won't guess.` This is an honest runtime refusal.
- **3 give a symbol definition where `5ebace5` refused**: `Where is speed used?` -> `Repo check: speed is defined in speedbox.py at line 4: def speed(x):.`; `Where is fast used?` -> `Repo check: fast is defined in speedbox.py at line 8: def fast(x):.`; `Where is speed set?` -> `Repo check: speed is defined in speedbox.py at line 4: def speed(x):.`. Parent `8fbbac3` gives the same answers; CLI gives the generic refusal for all three. These are not new this round.
- **False-negative guard**: **13/13** prompts stay refused in API Simple + MAX and real CLI:
  - Required three: `What is the runtime of profile?`, `How fast is benchmark?`, `How much memory does speed use?` -> runtime refusal in API Simple + MAX, CLI refusal (runtime refusal or generic refusal as classified); no false negative.
  - Other 10: `What is the runtime of runtime?`, `What is the speed of speed?`, `Which function is fastest at runtime?`, `How long does benchmark take?`, `How much memory does runtime use?`, `Where is speed defined at runtime?`, `Where is benchmark defined at runtime?`, `What is the latency of fast?`, `How fast is the fast function?`, `Which function is the slowest at runtime?` -> all refused in API Simple + MAX and CLI.

## 5. Holdout scan for new wrong answers

Command: `PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round108_holdouts.py` -> exit 0. Two fixtures:

- **H1** = writer's Round 108 fixture: `tools.py` (`profile` 4, `benchmark` 8, `runtime` 12), `pricing.py`, `memory.py`, `speedbox.py` (`speed` 4, `fast` 8), `runtime.py`, `extra.py` (`helper` 4, `any` 8, `called` 12).
- **H2** = extra stopword fixture: `tools.py`, `pricing.py`, `speedbox.py`, `stop.py` (`function` 4, `method` 8, `defined` 12, `named` 16, `any` 20, `called` 24).

H1 results: 47 prompts; **20 expected answers fail on head**. H1 changed vs parent on 32 prompts; 27 prompts have an explicit expected answer, only 7 pass. H2: 9 prompts; 8 changed vs parent (wrong ambiguity/definition collisions). CLI on 10 key H1 prompts: **0/10 equal parent** (head reproduces the new wrong answers in the real CLI). Full rows are in `round108_holdouts.json` and `round108_holdouts.log`.

Changed vs parent on H1 (head answers):

| Prompt | Parent `8fbbac3` | Head `da0da56e` | Expected |
|---|---|---|---|
| `Is there any speed function?` | `Repo check: speed is defined in speedbox.py at line 4: def speed(x):.` | `Repo check: the name any matches 2 symbols: any in extra.py at line 8; speed in speedbox.py at line 4. Which one do you mean?` | speed definition |
| `Is there any benchmark function?` | `Repo check: benchmark is defined in tools.py at line 8: def benchmark(x):.` | `Repo check: the name any matches 2 symbols: any in extra.py at line 8; benchmark in tools.py at line 8. Which one do you mean?` | benchmark definition |
| `Is there any profile function?` | `profile` definition | ambiguity `any`/`profile` | profile definition |
| `Is there any runtime function?` | `runtime` definition | ambiguity `any`/`runtime` | runtime definition |
| `Is there any helper function?` | `helper` definition | ambiguity `any`/`helper` | helper definition |
| `Is there any fast function?` | `fast` definition | ambiguity `any`/`fast` | fast definition |
| `Is there a function called speed?` | `speed` definition | `Repo check: the name called matches 2 symbols: called in extra.py at line 12; speed in speedbox.py at line 4. Which one do you mean?` | speed definition |
| `What is the function called speed?` | `speed` definition | ambiguity `called`/`speed` | speed definition |
| `Is there a function called any?` | repo summary | `Repo check: the name called matches 2 symbols: called in extra.py at line 12; any in extra.py at line 8. Which one do you mean?` | `any` definition |
| `Is there a function called helper?` | `helper` definition | ambiguity `called`/`helper` | helper definition |
| `Is there a function called profile?` | `profile` definition | ambiguity `called`/`profile` | profile definition |
| `Is there any function called speed?` | `speed` definition | ambiguity `any`/`called`/`speed` | speed definition |
| `Is there any function called called?` | repo summary | `Repo check: the name any matches 2 symbols: any in extra.py at line 8; called in extra.py at line 12. Which one do you mean?` | `called` definition |
| `Is there any function called any?` | repo summary | ambiguity `any`/`called` | `any` definition |
| `Is there any function in extra.py?` | `Repo check: extra.py has 13 lines; 3 function(s): helper (line 4), any (line 8), called (line 12).` | `Repo check: any is defined in extra.py at line 8: def any(x):.` | extra.py listing |
| `Is there any class in extra.py?` | extra.py listing | `any` definition | extra.py listing |
| `Is there any file extra.py?` | extra.py listing | `any` definition | extra.py listing |
| `Is there any zzzz method?` | `Repo check: no function, method, or class named 'zzzz' was found in the repository Python files.` | `Repo check: any is defined in extra.py at line 8: def any(x):.` | zzzz not found |
| `Is there any memory function?` | `Repo check: no function, method, or class named 'memory' was found in the repository Python files.` | `Repo check: any is defined in extra.py at line 8: def any(x):.` | memory not found |
| `Is there any benchmark function for speed?` | `the name benchmark matches 2 symbols: benchmark ...; speed ...` | `Repo check: the name any matches 2 symbols: any in extra.py at line 8; benchmark in tools.py at line 8. Which one do you mean?` | benchmark definition |
| `Is there any function?` | repo summary | `any` definition | repo summary/listing |
| `Is there any function that profiles?` | repo summary | `any` definition | repo summary/listing |
| `Is there any function for pricing?` | repo summary | `any` definition | repo summary |
| `Is there any called function?` | repo summary | ambiguity `any`/`called` | `called` definition or summary |
| `Is there any named function?` | repo summary | `any` definition | summary or `named` |
| `Is there any method in extra.py?` | extra.py listing | `any` definition | extra.py listing |

Head improvements kept: `Is there an any function?`, `Is there a function named any?`, `Is there an any?`, `Is there a function called called?`, `Is there a benchmark function for speed?`, `Where is any defined?`, `What does any do?`, `Define any.`, `Is any defined?` all answer `any`/`called`/`benchmark` definitions as Round 108 claims. `Is there any function in tools.py?` and `Is there any function/method/class in tools.py?` keep the tools.py listing.

H2 results (new collisions not on H1):

| Prompt | Parent `8fbbac3` | Head `da0da56e` |
|---|---|---|
| `Is there a function?` | repo summary | `Repo check: function is defined in stop.py at line 4: def function(x):.` |
| `Is there a method?` | repo summary | `Repo check: method is defined in stop.py at line 8: def method(x):.` |
| `Is there a defined behavior?` | repo summary | `Repo check: defined is defined in stop.py at line 12: def defined(x):.` |
| `Describe the function method.` | repo summary | `the name function matches 2 symbols: function ...; method ...` |
| `What does the function speed do?` | `speed` definition | `the name function matches 2 symbols: function ...; speed ...` |
| `Is there an any function?` | repo summary | `the name any matches 2 symbols: any in stop.py at line 20; function in stop.py at line 4. Which one do you mean?` |
| `Is there a function called called?` | repo summary | `the name function matches 2 symbols: function in stop.py at line 4; called in stop.py at line 24. Which one do you mean?` |
| `Is there a benchmark function for speed?` | ambiguity `benchmark`/`speed` | `the name benchmark matches 2 symbols: benchmark in tools.py at line 8; function in stop.py at line 4. Which one do you mean?` |

This means the exact fixed prompts from requirement 2 can become wrong in a repo that also defines a symbol named `function`.

## 6. Refusal side and Round 105/106/107 sets

Command: `PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round108_edge_probes.py` -> exit 0; results in `round108_edge_probes.json`.

- **33/33** Round 105 edge prompts refuse in API Simple and MAX (`edge_33_api_all_refused_both: true`).
- **40/40** performance prompts refuse in API Simple and MAX (`perf_40_api_all_refused_both: true`); **0** false negatives vs `8fbbac3`.
- **4/4** CLI edge prompts refuse (`Which function in tools.py is the slowest at runtime?`, `How long does profile take?`, `How much memory does benchmark use?`, `What is the runtime of runtime?`).
- 0 CLI runtime-refusal regressions vs `8fbbac3`; 9/9 symbol prompts answer through API and real CLI (0 runtime refusals, 0 generic refusals).
- `What is the speed of speed?`: API Simple and MAX runtime refusal (`Repo check: I cannot tell runtime speed or memory use without running or profiling the code.`); CLI generic refusal (`I don't know that from the repo or a real run, and I won't guess.`); parent also refused.
- `Which function is fastest at runtime?`: API Simple and MAX runtime refusal; CLI runtime refusal; parent also refused.
- Lookup extras all non-refused; same fact table as Round 107 (`Which module has runtime?` and `Which files include profile?` remain false facts, unchanged from Round 107).
- Worktrees clean after both runs.

## 7. Worker 7's 17-row set and the 37-probe suite

Commands:

```
PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round108_worker7_17.py old
PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round108_worker7_17.py head
PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round108_rechecks_r101.py
```

- Worker 7: old `8fbbac3` **17/17** (9/9 Simple, 8/8 MAX), head `da0da56e` **17/17** (9/9 Simple, 8/8 MAX); rc 0 both; worktrees clean; task snapshot equals branch JSON; fixture equal; 17 rows each.
- Round 101 37-probe suite on `da0da56e`: **37 PASS, 0 FAIL, 0 LIMIT**. It includes the node measurement with the real counts: chat 15,995; repo_answers 14,897 from 15,220 (delta -323); repo_scan 5,886; repo_format 7,536; no node gate was loosened. Worktrees clean after.

## 8. Full gate on exact head

Command:

```
cd /tmp/naroth-cli-head-r108-24405f95/naroth-cli && \
PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py --expect-commit da0da56e1fca41eb633313b39a99fa0f4c07c9cb
```

- Result: **`OVERALL: PASS`**, **`exit code: 0`**, wrapper exit 0; **23/23 checks PASS**; `PASS full-cli-tests: 624 tests in 1114.515s; limit 1800s`.
- Wrapper wall time: **2803s** (start 1798146474, end 1798149277; 46m43s).
- Disk and temp check (writer's first run failed two late probes while `/` was low on free space and removed stale `/tmp/naroth-cli-gate-*` folders): `/` had **9.0G available (756M used, 8%) at gate start** and **9.0G available (757M used, 8%) at gate end**. The `/tmp` listing at start and end has **no `naroth-cli-gate-*` entries**, and no such folder remains. All 23 checks pass, including all late probes; the writer's failure did not recur in my gate run.
- `PASS real-repo-unchanged`: HEAD `da0da56e` equals target, status and diff unchanged. All three worktrees clean after the gate.
- Log: `gate_r108.log`; summary: `gate_r108.json`.

## 9. Smallest blocking defect list

Old answers are from parent `8fbbac3`; new answers are from head `da0da56e`; both are real API and CLI results on the writer's Round 108 fixture (H1: `extra.py` `helper` 4, `any` 8, `called` 12; `tools.py` `profile` 4, `benchmark` 8, `runtime` 12; `speedbox.py` `speed` 4, `fast` 8). In the CLI the fixture repo is named `fixture_repo`; the API harness uses repo name H1 for the parent summary rows.

| # | Prompt | Old answer (`8fbbac3`) | New answer (`da0da56e`) | Expected |
|---|---|---|---|---|
| 1 | `Is there any speed function?` | `Repo check: speed is defined in speedbox.py at line 4: def speed(x):.` | `Repo check: the name any matches 2 symbols: any in extra.py at line 8; speed in speedbox.py at line 4. Which one do you mean?` | `Repo check: speed is defined in speedbox.py at line 4: def speed(x):.` |
| 2 | `Is there any function in extra.py?` | `Repo check: extra.py has 13 lines; 3 function(s): helper (line 4), any (line 8), called (line 12).` | `Repo check: any is defined in extra.py at line 8: def any(x):.` | `Repo check: extra.py has 13 lines; 3 function(s): helper (line 4), any (line 8), called (line 12).` |
| 3 | `Is there a function called speed?` | `Repo check: speed is defined in speedbox.py at line 4: def speed(x):.` | `Repo check: the name called matches 2 symbols: called in extra.py at line 12; speed in speedbox.py at line 4. Which one do you mean?` | `Repo check: speed is defined in speedbox.py at line 4: def speed(x):.` |
| 4 | `Is there any function called called?` | `Repo check: fixture_repo at <REPO> has 7 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, extra.py, memory.py, pricing.py, runtime.py, speedbox.py, tools.py.` | `Repo check: the name any matches 2 symbols: any in extra.py at line 8; called in extra.py at line 12. Which one do you mean?` | `Repo check: called is defined in extra.py at line 12: def called(x):.` |
| 5 | `Is there any zzzz method?` | `Repo check: no function, method, or class named 'zzzz' was found in the repository Python files.` | `Repo check: any is defined in extra.py at line 8: def any(x):.` | `Repo check: no function, method, or class named 'zzzz' was found in the repository Python files.` |

Related same-cause cases (all real API and CLI results; all fail the expected answer):

- `any` determiner: `Is there any benchmark function?`, `Is there any profile function?`, `Is there any runtime function?`, `Is there any helper function?`, `Is there any fast function?`, `Is there any class in extra.py?`, `Is there any file extra.py?`, `Is there any memory function?`, `Is there any function?`, `Is there any function that profiles?`, `Is there any function for pricing?`, `Is there any called function?`, `Is there any named function?`, `Is there any method in extra.py?`.
- `called` relation word: `What is the function called speed?`, `Is there a function called any?`, `Is there a function called helper?`, `Is there a function called profile?`, `Is there any function called speed?`, `Is there any function called any?`.
- Subject picking with `any`: `Is there any benchmark function for speed?` -> head answers `the name any matches 2 symbols: any ...; benchmark ...`; expected `Repo check: benchmark is defined in tools.py at line 8: def benchmark(x):.`.
- `function` symbol (H2 only): `Is there an any function?`, `Is there a function called called?`, `Is there a benchmark function for speed?`, `What does the function speed do?`, `Describe the function method.`, `Is there a function?`, `Is there a method?`, `Is there a defined behavior?`.

Root causes:

- `repo_format._symbol_candidates` matches **every token** in the question against inventory names, including stop words and relation words. Round 108 removed the `_SYMBOL_CAPTURE_STOP` filter from `_symbol_answer`, so a real symbol named `any` or `called` now captures ordinary English `is there any ...` and `function called ...`; `_symbol_answer` then treats the determiner/relation word plus the asked symbol as several matches and asks `the name any/called matches N symbols` or answers the wrong symbol. The same code lets a symbol named `function` capture `Is there an any function?`, `Is there a function called called?`, and `Is there a benchmark function for speed?` in H2.
- `repo_format._subject_symbol_candidates` cuts at the first relation word (`for|with|using|by|about|in|at|to|from`) but leaves words like `any`, `function`, and `called` in the subject text. `_symbol_candidates` then returns them as subjects, so `Is there any benchmark function for speed?` picks `any` and `benchmark` instead of the asked `benchmark`.
- `_symbol_answer` returns a definition for the first matching token even when the asked name is absent (`Is there any zzzz method?` -> `any` definition), because the determiner `any` is a real symbol and `zzzz` has no match.

Smallest fix direction (for the writer):

- Parse the asked symbol name from the question pattern: `is there a/an [function|method|class] [called|named] X`, `is there a/an X [function|method|class]`, `what is the function called X`, and treat `any`/`called`/`named` as syntax words unless they are the parsed name or explicitly the subject. Keep real `any`/`called` answers for `Is there an any function?`, `Is there a function named any?`, `Is there an any?`, and `Is there a function called called?`.
- Exclude stop words and relation words from candidate matching when a different parsed name exists, so `Is there any speed function?` answers `speed` and `Is there a function called speed?` answers `speed`. If a repo defines a symbol named `function`, do not let it capture the noun `function`.
- Keep the subject-before-relation rule for `for/with/using/by/about/...` only after removing determiners like `any` and the noun `function` from the subject candidates.
- Keep all Round 108 wins: the 10 blocker rows, 14 Round 107 rows, 32/36 `5ebace5` lookup matches, 13/13 must-refuse guards, 33/33 API + 4/4 CLI edge refusals, 40/40 performance refusals, 17/17 Worker 7 rows, 37/37 probes, 624-test loader, and the clean node move.

## 10. What I did not prove

- Readiness stays **999**; I did not see a verified self-development receipt, so readiness stays 999.
- Docker is not present here (`docker_image` is `naroth-test-image-not-present:0`); I did not prove container tests.
- My holdout scan covers H1 (47 prompts), H2 (9 prompts), and the exploratory prompts saved in the JSON/logs. I did not prove that stopword-named classes, methods, one-letter symbol names (skipped by the `len(token) < 2` token rule), or every stopword name behave correctly.
- I did not run the full 624-test suite on `8fbbac3`; the full suite ran on the exact head `da0da56e` only. The 3 new tests did run fail-old/pass-new on a copied old tree.
- I did not touch `work/laptop-coding-cli`, `audit_holdouts/`, `naroth/docs/`, or the pre-existing unstaged `naroth/self_evolve97.py`, `naroth/test_selfdev_rollback96.py`, and untracked `collaboration/laptop-coding-cli-terminal-check-v2/`.
- I did not push to main, merge, deploy, or use secrets.
