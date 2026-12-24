# Round 107 check report

## Verdict: ONE MORE ROUND

Exact head `8fbbac3ac1d5a25d8124875ed5fcf6f7e058dd93` (parent `21bd513bd84176dbe0b35283f46c9bc2f3a82911`) matches every numeric claim in the Round 107 brief and fixes both Round 106 defect tables:

- **Hygiene 16 PASS, 0 FAIL, 0 LIMIT** (exit 0). `repo_answers.py` **15,990 -> 15,220 nodes** (delta **-770**; 95,563 -> 90,768 B), **780 nodes under 16,000**; `repo_format.py` 5,520 -> **6,543 nodes** (26,081 -> 32,185 B); `chat.py` 15,995 and `talk.py` 5,052 byte-identical to the parent; new `cli_phase2_round107_tests.py` **1,038 nodes / 7,670 B**; `round97` 1,684; `test_naroth_cli.py` 1,048,556 B; `EXPECTED_CLI_TEST_COUNT` 618 -> 621.
- The move is real and clean: the 10 symbol/return helpers and constants left `repo_answers.py` and are now in `repo_format.py`; `repo_answers.py` imports `_symbol_answer` and the related helpers from `repo_format`. AST dumps of 8 of 10 moved items are identical; `_symbol_answer` differs only by the new `_SYMBOL_CAPTURE_STOP` filter, and `_SYMBOL_QUESTION` adds `define`. `_RUNTIME_LOOKUP_RE` and `_RUNTIME_STOP_ID` are deleted; `_SYMBOL_CAPTURE_STOP` is read 3 times in `repo_format.py`.
- Constants equal: `_TYPO_REPLACEMENTS` (85), `_CALL_SITE_TARGET_STOP` (53), `_DEAD_WORDS` (32) have the same canonical SHA-256 hashes as `5ebace5`.
- Round 107 tests: **3/3 PASS on `8fbbac3`**; **3/3 FAIL on `21bd513b`** with **43 subtest failures, 0 errors**. Loader **618 -> 621** with exactly the 3 new IDs added and 0 removed; `EXPECTED_CLI_TEST_COUNT = 621`.
- Defect tables verbatim: **14/14 API pass (Simple + MAX) and 14/14 real CLI pass**. `speed` and `fast` symbols answer with their definitions; `Is there a function in tools.py?`, `Is there any function/method/class in tools.py?`, and `Is there a function for pricing?` give the old listing/summary, not a refusal and not `'in'`/`'for'`.
- Refusal side honest: all **33/33 API edge prompts** refuse in Simple and MAX; all **40/40 performance prompts** refuse in Simple and MAX; **4/4 CLI edge prompts** refuse; 0 performance regressions and 0 CLI regressions vs `21bd513b`. `What is the speed of speed?` and `Which function is fastest at runtime?` both refuse in API and CLI.
- Worker 7's 17-row set: **17/17 on `21bd513b`** and **17/17 on `8fbbac3`**, rc 0, clean, task snapshot equals branch JSON. Round 101 37-probe suite: **37 PASS, 0 FAIL, 0 LIMIT**.
- Gate on exact head: **OVERALL: PASS**, exit 0, **23/23 checks PASS**, `PASS full-cli-tests: 621 tests in 1153.738s; limit 1800s`; wall **2766s** (46m06s; start 1798137275, end 1798140041).

But Round 107 introduces **two new wrong-answer defects** on the border it was asked to probe:

1. **The stopword filter drops real defined symbols named like stopwords.** `_symbol_answer` filters real inventory matches through `_SYMBOL_CAPTURE_STOP`, so a repo function named `any` or `called` can no longer be found by `is there` questions. **4 API prompts and 2 CLI prompts** that `21bd513b` answered with the definition now answer the repo summary: `Is there an any function?`, `Is there a function named any?`, `Is there a function called called?`, `Is there an any?` (API); `Is there an any function?` and `Is there a function called called?` (CLI).
2. **The ambiguity label is wrong when a second defined symbol follows `for`.** `Is there a benchmark function for speed?` (API and CLI) now answers `the name benchmark matches 2 symbols: benchmark in tools.py at line 8; speed in speedbox.py at line 4. Which one do you mean?`. `speed` is not named `benchmark`, and the expected answer is the `benchmark` definition. The same wrong ambiguity appears for `Is there a profile function for speed?`, `Is there a runtime function for speed?`, `Is there a benchmark function for fast?`, `... for latency?`, and `... for memory?`.

Two claim notes (not wrong answers):

- On my exact 27 defined / 11 missing / 8 ambiguous list, the text vs `5ebace5` is **26/27, 11/11, 7/8** identical (Simple and MAX). The two changed prompts are `Define runtime.` (old repo summary -> correct definition in `tools.py` at line 12) and `Is there an ember function?` (old repo summary -> correct 2-symbol ambiguity between `one.py` and `two.py`). Both are better answers, not caused by the move: `Define runtime.` follows the new `define` routing, and `Is there an ember function?` follows the Round 106 `is there` branch. The writer's "0 diff lines" does not reproduce on my list, but the two differences are corrections, not regressions.
- The writer's gate times (915.403s suite, 41m44s wall) are lower than mine (1153.738s, 46m06s); my gate ran while other audit jobs used the same VM, as in Round 106.

Border hunt result: of the 8 requested prompts, **7 give the correct answer** on a fixture where `speed`, `fast`, `latency`, `memory`, `time`, `speed.py`, `latency.py` exist; **1 gives a wrong answer** (`Is there a benchmark function for speed?`). Missing perf-word definition lookups are still refused: `Which file defines latency?` refuses when no `latency` symbol exists (same as `5ebace5`), and `Where is latency defined?` goes from `no function ... named 'latency'` on `5ebace5` to the runtime refusal on `21bd513b` and `8fbbac3`.

Readiness stays 999; I did not prove the verified self-development receipt.

## Scope and exact heads

- Branch `work/laptop-coding-cli` fetched via `cloud_git fetch work/laptop-coding-cli`, confirmed at `8fbbac3ac1d5a25d8124875ed5fcf6f7e058dd93`; parent `21bd513bd84176dbe0b35283f46c9bc2f3a82911`; 1 commit in `21bd513bd..8fbbac3ac`. Baseline for the text comparison: `5ebace512489819ea5cdf1a6fc6b254e5bce1abc`.
- Exactly 6 files changed: `collaboration/laptop-coding-cli.md` M, `naroth/naroth_cli/repo_answers.py` M, `naroth/naroth_cli/repo_format.py` M, `naroth/tests/cli_phase2_round107_tests.py` A, `naroth/tests/cli_phase2_round97_tests.py` M, `naroth/tests/test_naroth_cli.py` M.
- Fresh worktrees: `/tmp/naroth-cli-head-r107-24405f95` (`8fbbac3ac`), `/tmp/naroth-cli-old-r107-24405f95` (`21bd513bd`), `/tmp/naroth-cli-o5-r107-24405f95` (`5ebace512`). All clean before and after.
- Own branch `work/accuracy-auditor` only. No edit to `work/laptop-coding-cli`; no push to main, no merge, no deploy, no secrets. `audit_holdouts/` and `naroth/docs/` untouched.

## 1. Head, diff, node and byte counts

Command: `PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round107_hygiene.py` -> **16 PASS, 0 FAIL, 0 LIMIT**, exit 0.

| File | Status | Nodes old -> new | Bytes old -> new |
|---|---|---|---|
| `collaboration/laptop-coding-cli.md` | M | doc paragraph added | - |
| `naroth/naroth_cli/repo_answers.py` | M | 15,990 -> **15,220** (-770) | 95,563 -> **90,768** |
| `naroth/naroth_cli/repo_format.py` | M | 5,520 -> **6,543** (+1,023) | 26,081 -> **32,185** |
| `naroth/tests/cli_phase2_round107_tests.py` | A | - -> **1,038** | - -> **7,670** |
| `naroth/tests/cli_phase2_round97_tests.py` | M | 1,684 -> 1,684 | 11,166 -> 11,166 |
| `naroth/tests/test_naroth_cli.py` | M | 165,543 -> 165,543 | 1,048,556 -> 1,048,556 |
| `naroth/naroth_cli/chat.py` | unchanged | 15,995 -> 15,995 | 87,605 -> 87,605 |
| `naroth/naroth_cli/talk.py` | unchanged | 5,052 -> 5,052 | 36,077 -> 36,077 |
| `naroth/naroth_cli/repo_scan.py` | unchanged | 5,886 -> 5,886 | 28,392 -> 28,392 |

- Margins: `repo_answers.py` **780 nodes**; `chat.py` 5; `repo_format.py` 9,457; round107 test 1,038. Round106 test 625 / 5,007 unchanged (both heads); round103 389 / 5,602; round104 547 / 4,845; round105 495 / 4,554.
- Whole-tree scan: **341 `.py` files old, 342 new** (one new test), 0 parse errors, same 3 unchanged files over 16,000 (`test_naroth_cli.py` 165,543, `native_planner.py` 58,067, `selfdev.py` 16,749). `repo_answers.py` and `repo_format.py` are not over.
- `talk.py` (`023a0543...`), `chat.py` (`b8687cf9...`), and `native_planner.py` (`2292c6d0...`) are byte-identical to `21bd513b`; `gap_discovery`, `selfdev`, `symbol_graph`, and `repo_scan` too.
- Move details: removed from `repo_answers.py` top names: `_PRONOUN_SUBJECTS`, `_RETURN_QUESTION_RE`, `_RUNTIME_LOOKUP_RE`, `_RUNTIME_STOP_ID`, `_SYMBOL_QUESTION`, `_copy_item`, `_is_repo_reply`, `_reply_intent`, `_return_answer`, `_strip_voice_prefix`, `_symbol_answer`, `_symbol_from_reply`; added: `_RUNTIME_MEASURE_RE`, `_RUNTIME_WORD_RE`, `_runtime_refuses`. `repo_answers.py` unused names are now only the pre-existing `_ARGUMENT_ACTION_RE`, `_CODE_CALL_RE`, `is_repo_question` (no new unused names, no unused locals). `repo_format.py` added 11 names and no names removed; every added name is imported/used in `repo_answers.py` or read inside `repo_format.py` (`_SYMBOL_CAPTURE_STOP` read 3 times). No stray string literal added; one pre-existing duplicate docstring unchanged; no debug print/breakpoint/pdb/TODO/FIXME added.
- Package check: import works with relative imports; 19 public names old == new; `repo_answers._symbol_answer is repo_format._symbol_answer`; `_RUNTIME_LOOKUP_RE`/`_RUNTIME_STOP_ID` absent; 7 exercise routes pass. `project_structure` accepts `repo_answers.py`, `repo_scan.py`, `repo_format.py`, `chat.py`, and the round103/104/105/106/107 test files; `native_planner.py` still rejected.
- New test file: exactly the 3 claimed tests, no skips, only stdlib/local imports, no unused locals or stray literals. Mixin chain `R107Mixin(R106Mixin)` and `R97Mixin(R107Mixin)`; round97 diff only the 4 mixin lines; `test_naroth_cli.py` diff only `EXPECTED_CLI_TEST_COUNT` 618 -> 621. Round 107 doc paragraph keeps the loader test-count pointer without a hard-coded count.

## 2. Constants equality proof

Command: `PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round107_constants.py` -> exit 0, **ALL EQUAL True**.

| Constant | Old type / length | New type / length | Only old | Only new | Canonical SHA-256 old = new |
|---|---|---|---|---|---|
| `_TYPO_REPLACEMENTS` | dict / 85 | dict / 85 | [] | [] | `b56a68da24d353b2db8722567828098cfb3883718f423116d2eef6cab8638e55` |
| `_CALL_SITE_TARGET_STOP` | frozenset / 53 | frozenset / 53 | [] | [] | `ccd22eece670a00c4e8d7420442ba0ab8cb5e69902cc1970e64dac28ad70ab78` |
| `_DEAD_WORDS` | frozenset / 32 | frozenset / 32 | [] | [] | `7a6881964f0105ebec8de7860bb0bad00ec20c626a325e414a6f213e6c054315` |

## 3. New Round 107 tests and loader

Command: `PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round107_new_tests.py` -> exit 0.

| Test | `21bd513b` (old) | `8fbbac3` (new) |
|---|---|---|
| `test_round107_speed_and_fast_symbols_answer_in_api_and_cli` | FAIL, 37 failures (27.04s) | PASS (27.44s) |
| `test_round107_is_there_stopwords_fall_back_in_api_and_cli` | FAIL, 4 failures (5.95s) | PASS (11.13s) |
| `test_round107_reverse_probes_clean_api_and_cli` | FAIL, 2 failures (8.75s) | PASS (12.19s) |
| **Total** | **3 FAIL, 43 subtest failures, 0 errors** | **3 PASS** |

- Loader: **621 new**, **618 old**; exactly 3 test IDs added (the 3 Round 107 methods) and 0 removed; `EXPECTED_CLI_TEST_COUNT` 618 old / 621 new; MRO includes `R97Mixin -> R107Mixin -> R106Mixin -> R105Mixin -> R104Mixin`.
- Worktrees clean after both runs.

## 4. Exact 27 defined / 11 missing / 8 ambiguous text compare

Command: `PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round107_symbol_compare.py` -> exit 0. Same fixture prompts on `5ebace5` and `8fbbac3`, Simple and MAX, repo path normalized.

| Group | Prompts | Same text | Changed |
|---|---|---|---|
| defined | 27 | 26 | 1: `Define runtime.` |
| missing | 11 | 11 | 0 |
| ambiguous | 8 | 7 | 1: `Is there an ember function?` |
| ambiguous_extra (helper/zzzz) | 3 | 1 | 2: `Is there a helper function?`, `Is there a zzzz function?` |
| zzzz_control | 9 | 0 | 9 (expected, `is there` route) |
| is_there_extra | 7 | 6 | 1: `Is there a function to profile?` |

- `Define runtime.`: `5ebace5` and `21bd513b` gave the repo summary; `8fbbac3` gives `Repo check: runtime is defined in tools.py at line 12: def runtime(x):.` (Simple and MAX).
- `Is there an ember function?`: `5ebace5` and `21bd513b` gave the repo summary; `8fbbac3` gives `Repo check: the name ember matches 2 symbols: ember in one.py at line 1; ember in two.py at line 1. Which one do you mean?` (Simple and MAX).
- Both changes are corrected answers from routing added in Rounds 106/107, not from the move. The moved code AST is identical for `_strip_voice_prefix`, `_is_repo_reply`, `_symbol_from_reply`, `_reply_intent`, `_copy_item`, `_return_answer`, `_RETURN_QUESTION_RE`, `_PRONOUN_SUBJECTS`; `_symbol_answer` adds the stopword filter and `_SYMBOL_QUESTION` adds `define`.
- The `zzzz` control: `Is there a profile function?` -> `profile is defined in tools.py at line 4: def profile(x):.`; `Is there a zzzz function?` -> `no function, method, or class named 'zzzz' was found in the repository Python files.` (API and CLI, distinct answers). `Is there a helper function?` -> `helper is defined in helpers.py at line 1: def helper(x):.` on the ambiguous fixture.

## 5. Defect tables, verbatim, API and real CLI

Command: `PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round107_defect_probes.py` -> 14/14 API pass, 14/14 CLI pass. Fixture: `tools.py` (`profile` 4, `benchmark` 8, `runtime` 12), `speedbox.py` (`speed` 4, `fast` 8), `pricing.py`, `memory.py`, `runtime.py`.

| Prompt | API new (`8fbbac3`) | CLI new (`8fbbac3`) | Result |
|---|---|---|---|
| `Where is speed defined?` | `Repo check: speed is defined in speedbox.py at line 4: def speed(x):.` | same | OK |
| `What does speed do?` | `Repo check: speed is defined in speedbox.py at line 4: def speed(x):.` | same | OK |
| `Is there a speed function?` | `Repo check: speed is defined in speedbox.py at line 4: def speed(x):.` | same | OK |
| `What does speed mean?` | `Repo check: speed is defined in speedbox.py at line 4: def speed(x):.` | same | OK |
| `Which file defines speed?` | `Repo check: speed is defined in speedbox.py at line 4: def speed(x):.` | same | OK |
| `Describe speed.` | `Repo check: speed is defined in speedbox.py at line 4: def speed(x):.` | same | OK |
| `Define speed.` | `Repo check: speed is defined in speedbox.py at line 4: def speed(x):.` | same | OK |
| `Is there a function named speed?` | `Repo check: speed is defined in speedbox.py at line 4: def speed(x):.` | same | OK |
| `What does fast do?` | `Repo check: fast is defined in speedbox.py at line 8: def fast(x):.` | same | OK |
| `Which file defines fast?` | `Repo check: fast is defined in speedbox.py at line 8: def fast(x):.` | same | OK |
| `Is there a fast function?` | `Repo check: fast is defined in speedbox.py at line 8: def fast(x):.` | same | OK |
| `Is there a function in tools.py?` | `Repo check: tools.py has 13 lines; 3 function(s): profile (line 4), benchmark (line 8), runtime (line 12).` | same | OK |
| `Is there any function/method/class in tools.py?` | same tools.py listing | same | OK |
| `Is there a function for pricing?` | `Repo check: fixture_repo at <REPO> has 6 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, memory.py, pricing.py, runtime.py, speedbox.py, tools.py.` | same | OK |

- Head has **0 refusals** and **0 `'in'` / `'for'` captures** in API and CLI for these 14. Parent `21bd513b` refused the 11 speed/fast prompts and gave `'in'`/`'for'` for the last three (except the any-function line already listed correctly).
- 10 of 14 head answers equal `5ebace5`; 4 are better than `5ebace5` (old repo summary -> correct definition): `Is there a speed function?`, `Define speed.`, `Is there a function named speed?`, `Is there a fast function?`.
- MAX mirrors Simple (`MAX INSPECTED THE REPO: ...`) on all 14; no refusals in MAX.

## 6. Refusal side

Commands: `round107_edge_probes.py` (API on `21bd513b` and `8fbbac3`, real CLI on both) -> exit 0; results in `round107_edge_probes.json`.

- **33/33** Round 105 edge prompts refuse in API Simple and MAX (`edge_33_api_all_refused_both: true`).
- **40/40** performance prompts refuse in API Simple and MAX (`perf_40_api_all_refused_both: true`); **0** false negatives vs `21bd513b`.
- **4/4** user CLI prompts refuse: `Which function in tools.py is the slowest at runtime?`, `How long does profile take?`, `How much memory does benchmark use?`, `What is the runtime of runtime?`.
- 0 CLI runtime-refusal regressions vs `21bd513b`.
- `What is the speed of speed?`: API Simple and MAX runtime refusal (`Repo check: I cannot tell runtime speed or memory use without running or profiling the code.`); CLI generic refusal (`I don't know that from the repo or a real run, and I won't guess.`); parent also refused.
- `Which function is fastest at runtime?`: API Simple and MAX runtime refusal; CLI runtime refusal; parent also refused.
- The 9 symbol prompts answer through API and real CLI (9/9, 0 runtime refusals, 0 generic refusals), same as Round 106. Lookup extras all non-refused; `Define runtime.` now keeps the definition (Round 106 fact check was false).

## 7. New border hunt

Command: `PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round107_border_probes.py` -> results in `round107_border_probes.json` (superset fixture: `tools.py` profile/benchmark/runtime; `speedbox.py` speed 4, fast 8, latency 12, memory 16, time 20; `speed.py` run_fast 4; `latency.py` measure 4; `pricing.py`; `memory.py`).

| # | Prompt | Parent `21bd513b` API | Head `8fbbac3` API (CLI same) | Result |
|---|---|---|---|---|
| 1 | `Is there a function in speed.py?` | `no function, method, or class named 'in' was found in speed.py.` | `Repo check: speed.py has 5 lines; 1 function(s): run_fast (line 4).` | OK |
| 2 | `Where is fast defined in speedbox.py?` | runtime refusal | `Repo check: fast is defined in speedbox.py at line 8: def fast(x):.` | OK |
| 3 | `Is there a named function?` | repo summary | same repo summary (7 files, top-level entries) | OK; not `named 'named'` |
| 4 | `Is there a function called time?` | `Repo check: time is defined in speedbox.py at line 20: def time(x):.` | same | OK (with no `time` symbol: `no function ... named 'time'`) |
| 5 | `What does the function speed do?` | runtime refusal | `Repo check: speed is defined in speedbox.py at line 4: def speed(x):.` | OK |
| 6 | `Which file defines latency?` | runtime refusal | `Repo check: latency is defined in speedbox.py at line 12: def latency(x):.` | OK when `latency` exists; refuses when no `latency` symbol (same as `5ebace5`) |
| 7 | `Is there a benchmark function for speed?` | runtime refusal | `Repo check: the name benchmark matches 2 symbols: benchmark in tools.py at line 8; speed in speedbox.py at line 4. Which one do you mean?` | **WRONG** |
| 8 | `Describe the memory function.` | `Repo check: memory is defined in speedbox.py at line 16: def memory(x):.` | same | OK (no `memory` symbol: repo summary) |

- #7 is wrong in API and CLI. `Is there a benchmark function?` and `Is there a benchmark function for pricing?` both answer `Repo check: benchmark is defined in tools.py at line 8: def benchmark(x):.`. The label "the name benchmark matches 2 symbols" is false because `speed` is not named `benchmark`.
- Same wrong ambiguity for `Is there a profile function for speed?`, `Is there a runtime function for speed?`, `Is there a benchmark function for fast?`, `Is there a benchmark function for latency?`, and `Is there a benchmark function for memory?` (all API; parent refused or gave summary).
- Stopword-symbol border (`round107_border_stopword.json`; fixture `extra.py` with `def method` 4, `def any` 8, `def called` 12, `def function` 16):
  - `Is there an any function?` (API + CLI), `Is there a function named any?` (API), `Is there a function called called?` (API + CLI), `Is there an any?` (API): parent `21bd513b` answered `Repo check: any is defined in extra.py at line 8: def any(x):.` / `Repo check: called is defined in extra.py at line 12: def called(x):.`; head answers the repo summary `Repo check: fixture_repo at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, extra.py.`.
  - `Where is method defined?` -> `Which function or class do you mean?` on `5ebace5`, `21bd513b`, and `8fbbac3` (pre-existing). `Describe function.` -> repo summary on all three (pre-existing).
  - `Which file defines any?`, `Where is any defined?`, `Where is called defined?`, `Which file defines called?`, `What does called mean?` still return definitions (the capture path works; the filter hits the `is there` / `Describe` / `What does` match list).
- Missing perf-word lookups (`round107_border_missing.json`; fixture has `latency.py` but no `latency` symbol):
  - `Which file defines latency?`, `Is there a latency function?`, `What does latency do?`, `Describe latency.` -> runtime refusal on `5ebace5`, `21bd513b`, and `8fbbac3`.
  - `Where is latency defined?` -> `Repo check: no function, method, or class named 'latency' was found in the repository Python files.` on `5ebace5`; runtime refusal on `21bd513b` and `8fbbac3`. This is a regression vs `5ebace5` left over from Round 106.

## 8. Worker 7's 17-row set and the 37-probe suite

Commands:

```
PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round107_worker7_17.py old
PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round107_worker7_17.py head
PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round107_rechecks_r101.py
```

- Worker 7: old `21bd513b` **17/17** (9/9 Simple, 8/8 MAX), head `8fbbac3` **17/17** (9/9 Simple, 8/8 MAX); rc 0 both; worktrees clean; task snapshot equals branch JSON; fixture equal.
- Round 101 37-probe suite on `8fbbac3`: **37 PASS, 0 FAIL, 0 LIMIT** (including the node check: chat 15,995; repo_answers 15,220 from 15,990, delta -770; repo_format 6,543). Worktrees clean after.

## 9. Smallest blocking defect list

Old answers are from the parent I held, `21bd513b`; new answers are from `8fbbac3`; both are real API and CLI results. Fixtures are named per row.

| # | Prompt | Old answer (`21bd513b`) | New answer (`8fbbac3`) | Expected |
|---|---|---|---|---|
| 1 | `Is there an any function?` (API + CLI; fixture `extra.py` with `def any(x)` at line 8) | `Repo check: any is defined in extra.py at line 8: def any(x):.` | `Repo check: fixture_repo at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, extra.py.` | `Repo check: any is defined in extra.py at line 8: def any(x):.` |
| 2 | `Is there a benchmark function for speed?` (API + CLI; fixture `tools.py` `benchmark` line 8, `speedbox.py` `speed` line 4) | `Repo check: I cannot tell runtime speed or memory use without running or profiling the code.` (`5ebace5` gave the repo summary) | `Repo check: the name benchmark matches 2 symbols: benchmark in tools.py at line 8; speed in speedbox.py at line 4. Which one do you mean?` | `Repo check: benchmark is defined in tools.py at line 8: def benchmark(x):.` |

Related same-cause cases:

- Blocker 1 (stopword filter on real symbols): `Is there a function named any?` (API), `Is there a function called called?` (API + CLI; parent answered `called is defined in extra.py at line 12: def called(x):.`), `Is there an any?` (API). All now answer the repo summary.
- Blocker 2 (ambiguity label + perf-word object): `Is there a profile function for speed?`, `Is there a runtime function for speed?`, `Is there a benchmark function for fast?`, `Is there a benchmark function for latency?`, `Is there a benchmark function for memory?` -> the head lists the asked symbol and the object symbol under `the name <asked> matches 2 symbols`; expected the definition of the asked symbol. Parent refused these.
- Leftover from Round 106 (not blocking this round's requested list, but still wrong): `Where is latency defined?` when no `latency` symbol exists -> runtime refusal on `21bd513b` and `8fbbac3`; `5ebace5` said `no function, method, or class named 'latency' was found in the repository Python files.`.

Root causes:

- `repo_format._symbol_answer` filters `_requested_symbol_matches(inventory, raw_text, mentions)` with `if item["name"].casefold() not in _SYMBOL_CAPTURE_STOP`. `_SYMBOL_CAPTURE_STOP` contains valid function names such as `any`, `called`, `named`, `method`, `function`, `defined`, `the`, `a`, `of`, `to`, `on`, `at`, `that`, `this`, `it`. Real symbols with those names are dropped from the match list and the answer falls back to the repo summary. The stop list was added to stop capturing `in`/`for` from the question text, but it also applies to confirmed inventory matches.
- `repo_answers._runtime_refuses` now returns False when a perf word is the asked symbol name (`names & words`), so `Is there a benchmark function for speed?` reaches `_symbol_answer`. `_symbol_answer` matches every defined symbol in the raw question (both `benchmark` and `speed`) and, when `len(matches) > 1`, calls `_ambiguity_body(matches[0]["name"], matches)`. That prints `the name benchmark matches 2 symbols: benchmark ...; speed ...`, which is false for `speed`.
- Missing perf-word definitions: `_runtime_refuses` returns True when `not names or not words or not (names & words)`. With no `latency` symbol, `names` is empty and the definition question is refused before the not-found path runs.

Suggested smallest fix direction:

- Apply the stopword check only to the regex-captured name when no inventory match was found (or only when the captured token is not a confirmed symbol in the repo). Keep filtering `'in'`/`'for'` when they are not defined symbols.
- In the `is there` branch, select the asked symbol by the captured `<name>` after `a/an/any [function|method|class] [called|named]`, not every defined symbol in the sentence. Do not pass a match list whose other members are not named by the label. Keep the runtime refusal of real measurement questions.
- For missing perf-word definition lookups, treat `where is <word> defined` / `which file defines <word>` as a symbol lookup that returns the not-found text when the word is not a defined symbol.
- Keep the Round 107 wins: the 14 defect-table rows in API and CLI, 33/33 API + 4/4 CLI edge refusals, 40/40 performance refusals, both must-refuse prompts, 17/17 rows, 37/37 probes, 621-test loader, and the clean node move.

## 10. Full gate on exact head

Command:

```
cd /tmp/naroth-cli-head-r107-24405f95/naroth-cli && \
PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py --expect-commit 8fbbac3ac1d5a25d8124875ed5fcf6f7e058dd93
```

- Result: **`OVERALL: PASS`**, **`exit code: 0`**, wrapper exit 0; **23/23 checks PASS**; `PASS full-cli-tests: 621 tests in 1153.738s; limit 1800s`.
- Wrapper wall time: **2766s** (start 1798137275, end 1798140041; 46m06s). Writer claimed 915.403s suite and 41m44s wall; my gate ran while other audit jobs used the same VM.
- `PASS real-repo-unchanged`: HEAD `8fbbac3ac` equals target, status and diff unchanged. All three worktrees clean after the gate.
- Log: `gate_r107.log`; summary: `gate_r107.json`.
