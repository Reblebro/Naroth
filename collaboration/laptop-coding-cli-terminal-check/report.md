# Round 105 check report

## Verdict: ONE MORE ROUND

Exact head `5ebace512489819ea5cdf1a6fc6b254e5bce1abc` (parent `aa76423ef3b06ee30e5a5461af2f9b40adb95f70`) passes every numeric claim in the Round 105 brief and fixes the nine API symbol prompts I flagged in Round 104:

- `repo_answers.py` **15,924 nodes / 94,955 bytes** (from 15,872 / 94,222; +52 nodes), **76 nodes under 16,000**; `chat.py` 15,995 unchanged; new `cli_phase2_round105_tests.py` **495 nodes / 4,554 bytes**; `round97` 1,684; `test_naroth_cli.py` 1,048,556 bytes; `EXPECTED_CLI_TEST_COUNT` 614 -> 616; `repo_scan.py` 5,886 and `repo_format.py` 5,520 unchanged.
- `_RUNTIME_LIMIT_RE` no longer matches bare `profile`, `benchmark`, or single-word `runtime`; `run time` with a space still matches. A new `_RUNTIME_LOOKUP_RE` plus a repo-symbol/file check lets the runtime route resolve symbols first.
- `_TYPO_REPLACEMENTS` (85), `_CALL_SITE_TARGET_STOP` (53), and `_DEAD_WORDS` (32) have the **exact same values** as on `aa76423` (identical canonical SHA-256 hashes).
- All 2 new Round 105 tests **fail on `aa76423`** (23 subtest failures: 18 API + 5 CLI, 0 errors) and **pass on `5ebace5`**; loader goes **614 -> 616** with exactly 2 IDs added and 0 removed; MRO is `R97Mixin -> R105Mixin -> R104Mixin`.
- Worker 7's 17-row set: **17/17 on `aa76423`** and **17/17 on `5ebace5`**, both rc 0 and clean.
- Round 101 37-probe suite: **36 PASS, 1 FAIL, 0 LIMIT unmodified**; the only failure is the hardcoded old node count (15,924 vs 15,872). With expected nodes updated: **37 PASS, 0 FAIL, 0 LIMIT**.
- Gate on exact head: **OVERALL: PASS**, exit code 0, **23/23 checks PASS**; suite `PASS full-cli-tests: 616 tests in 972.850s; limit 1800s`; wrapper exit 0; wall **2673s** (start 1798123280, end 1798125953). Writer claimed 799.865s suite and 2436s wall; my suite was +172.985s and wall +237s because audit jobs ran at the same time.

My 9-prompt fixture now passes **through the API**: all 9 answer with no refusal; 7 give the real definition, prompts 7 and 8 give listings, exactly as claimed. In the **real CLI**, only 5 of the 9 answer: `What does profile do?`, `What does benchmark do?`, `What does runtime do?`, and `What does runtime mean?` still return the generic refusal `I don't know that from the repo or a real run, and I won't guess.` (they classify as `general_question`; old CLI did the same). Also, `Is there a profile function?` returns a generic repo directory summary that is **identical** for `Is there a zzzz function?`, and the new test only checks that `tools.py` appears.

But **the runtime fix opens many false negatives**, so I cannot ship it. Mixing a repo symbol or file with real speed/memory/profiling wording now skips the runtime refusal:

- `What is the runtime of runtime?` -> API: `Repo check: runtime is defined in tools.py at line 12: def runtime(x):.` (old `aa76423`: runtime refusal). Expected: refusal.
- 33 API prompts behave the same way: old `aa76423` returned the runtime refusal, new `5ebace5` returns a definition, a clarification, or a file/function listing. Examples: `What is the speed of profile?`, `What is the performance of profile?`, `What is the slowest function in tools.py?`, `Which function is the slowest at runtime in tools.py?`, `What does profile do at runtime?`, `What does profile do to memory usage?`, `Describe the speed of profile.`, `Which method has the highest memory usage in tools.py?`, `What is the performance of tools.py?`.
- In the **real CLI**, 4 of these prompts that old CLI refused with the runtime refusal now return a file listing: `What is the slowest function in tools.py?`, `Which function is the slowest at runtime in tools.py?`, `Which method has the highest memory usage in tools.py?`, `What is the performance of tools.py?`.
- Root causes: `_RUNTIME_LIMIT_RE` dropped bare `runtime` completely, so `What is the runtime of runtime?` does not match it at all; `_RUNTIME_LOOKUP_RE` accepts `the` as an identifier (`What is the`, `Which function is t[he]`, `Which function has t[he]`, `Describe the`, `Explain the`, `Define the`); and `runtime_lookup` only needs *any* repo symbol or file anywhere in the prompt plus a lookup-shaped match, so performance wording is ignored.

Readiness stays 999; I did not prove the verified self-development receipt.

## Scope and exact heads

- Branch `work/laptop-coding-cli`, fetched via `cloud_git fetch work/laptop-coding-cli`, confirmed at `5ebace512489819ea5cdf1a6fc6b254e5bce1abc`; parent `aa76423ef3b06ee30e5a5461af2f9b40adb95f70`; 1 commit in `aa76423..5ebace5`.
- Exactly 5 files changed: `collaboration/laptop-coding-cli.md` M, `naroth/naroth_cli/repo_answers.py` M, `naroth/tests/cli_phase2_round105_tests.py` A, `naroth/tests/cli_phase2_round97_tests.py` M, `naroth/tests/test_naroth_cli.py` M.
- Fresh worktrees: `/tmp/naroth-cli-head-r105-24405f95` (`5ebace5`) and `/tmp/naroth-cli-old-r105-24405f95` (`aa76423`). Both clean before and after.
- Own branch `work/accuracy-auditor` only. No edit to `work/laptop-coding-cli`; no push to main, no merge, no deploy, no secrets. Worker 7's `audit_holdouts/` and `naroth/docs/` files are untouched (`git status --short audit_holdouts/ naroth/docs/` empty).

## 1. Head, diff, node and byte counts

Command: `PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round105_hygiene.py` -> **16 PASS, 0 FAIL, 0 LIMIT**, exit 0.

| File | Status | Nodes old -> new | Bytes old -> new |
|---|---|---|---|
| `collaboration/laptop-coding-cli.md` | M | doc paragraph added | - |
| `naroth/naroth_cli/repo_answers.py` | M | 15,872 -> **15,924** (+52) | 94,222 -> **94,955** |
| `naroth/tests/cli_phase2_round105_tests.py` | A | - -> **495** | - -> 4,554 |
| `naroth/tests/cli_phase2_round97_tests.py` | M | 1,684 -> 1,684 | 11,166 -> 11,166 |
| `naroth/tests/test_naroth_cli.py` | M | 165,543 -> 165,543 | 1,048,556 -> 1,048,556 |
| `naroth/naroth_cli/chat.py` | unchanged | 15,995 -> 15,995 | 87,605 -> 87,605 |
| `naroth/naroth_cli/repo_scan.py` | unchanged | 5,886 -> 5,886 | 28,392 -> 28,392 |
| `naroth/naroth_cli/repo_format.py` | unchanged | 5,520 -> 5,520 | 26,081 -> 26,081 |

- `repo_answers.py` has **76 nodes margin**; `chat.py` still 5; new Round 105 test 495. `round103` test 389 / 5,602 and `round104` test 547 / 4,845 unchanged.
- Whole-tree scan: **340 `.py` files** (was 339), 0 parse errors, same 3 unchanged files over 16,000 (`test_naroth_cli.py` 165,543, `native_planner.py` 58,067, `selfdev.py` 16,749). `repo_answers.py` is not over.
- `talk.py` (`023a0543...`), `chat.py` (`b8687cf9...`), and `native_planner.py` (`2292c6d0...`) are byte-identical to `aa76423`; `gap_discovery`, `selfdev`, `symbol_graph`, `repo_scan`, and `repo_format` too.
- Static: `_RUNTIME_LOOKUP_RE` is the only added top-level name and it is used; no new unused top names or locals; pre-existing unused names unchanged (`_ARGUMENT_ACTION_RE`, `_CODE_CALL_RE`, `is_repo_question`); the one pre-existing stray docstring (line 42) is unchanged; no added debug print/breakpoint/pdb/TODO/FIXME.
- Package import works: 19 public names old == new; 2 `from . import symbol_graph` relative imports; 5 routes including a `profile` symbol lookup answer on a fixture through the package. Private names include the 10 expected names (`_RUNTIME_LOOKUP_RE` added).
- `project_structure` accepts `repo_answers.py`, `repo_scan.py`, `repo_format.py`, `chat.py`, and the round103/104/105 test files (`ok`); `native_planner.py` still rejected (`AST node limit exceeded`).
- New test file: exactly the 2 claimed tests, no skips, only stdlib/local imports, no unused locals or stray literals. Mixin chain `R105Mixin(R104Mixin)` and `R97Mixin(R105Mixin)`; round97 diff only the 4 mixin lines; `test_naroth_cli.py` diff only `EXPECTED_CLI_TEST_COUNT` 614 -> 616. Round 105 doc paragraph keeps `(test count: see the loader)` with no hard-coded count.

## 2. Constants equality proof

Command: `PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round105_constants.py` -> exit 0, **ALL EQUAL True**.

The script loads old and new modules in separate `python3 -B` subprocesses and compares runtime values:

| Constant | Old type / length | New type / length | Only old | Only new | Value diffs | Canonical SHA-256 old = new |
|---|---|---|---|---|---|---|
| `_TYPO_REPLACEMENTS` | dict / 85 | dict / 85 | [] | [] | [] | `b56a68da24d353b2db8722567828098cfb3883718f423116d2eef6cab8638e55` |
| `_CALL_SITE_TARGET_STOP` | frozenset / 53 | frozenset / 53 | [] | [] | - | `ccd22eece670a00c4e8d7420442ba0ab8cb5e69902cc1970e64dac28ad70ab78` |
| `_DEAD_WORDS` | frozenset / 32 | frozenset / 32 | [] | [] | - | `7a6881964f0105ebec8de7860bb0bad00ec20c626a325e414a6f213e6c054315` |

## 3. New Round 105 tests and loader

Command: `PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round105_new_tests.py` -> exit 0.

| Test | `aa76423` (old) | `5ebace5` (new) |
|---|---|---|
| `test_round105_runtime_route_resolves_repo_symbols_before_refusal` | FAIL, 18 failures | PASS |
| `test_round105_cli_symbol_questions_answer_without_runtime_refusal` | FAIL, 5 failures | PASS |
| **Total** | **2 FAIL, 23 subtest failures, 0 errors** | **2 PASS** |

- Loader: **616 new**, **614 old**; exactly 2 test IDs added (the 2 Round 105 methods), 0 removed; `EXPECTED_CLI_TEST_COUNT` 614 old / 616 new; MRO includes `R97Mixin -> R105Mixin -> R104Mixin -> R103Mixin`.
- Worktrees clean after both runs.

## 4. Worker 7's 17-row set

Commands:

```
PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round105_worker7_17.py old
PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round105_worker7_17.py head
```

- Old `aa76423`: **17/17**, rc 0, worktree clean.
- New `5ebace5`: **17/17**, rc 0, worktree clean.
- Task snapshot equals the branch JSON and the runner was not modified: `runner_tasks_equal_json: true`, `fixture_equal_json: true`.

## 5. Round 101 37-probe suite

Commands:

```
PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/laptop-coding-cli-terminal-check/round105_rechecks_r101.py
R104_NEW_ROOT=/tmp/naroth-cli-head-r105-24405f95 R104_OLD_ROOT=/tmp/naroth-cli-old-r105-24405f95 \
R104_NEW_HEAD=5ebace512489819ea5cdf1a6fc6b254e5bce1abc R104_OLD_HEAD=aa76423ef3b06ee30e5a5461af2f9b40adb95f70 \
R104_OUT=round105_rechecks_r101_unmodified.json PYTHONDONTWRITEBYTECODE=1 python3 -B \
collaboration/laptop-coding-cli-terminal-check/round104_rechecks_r101.py
```

- Updated script (defaults and node expectation 15,924): **37 PASS, 0 FAIL, 0 LIMIT**, exit 0; worktrees clean.
- Unmodified script: **36 PASS, 1 FAIL, 0 LIMIT**, exit 1; the only failure is the node expectation line (`repo_answers.py 15,872 (from 15,937)` vs actual 15,924). This matches the writer's claim.

## 6. Nine symbol prompts: API and real CLI

Commands: `round105_edge_probes.py` (API Simple and MAX via `repo_answers.answer_question`; real CLI `python3 -B -m naroth_cli --plain --level Simple -p <prompt>` with cwd at the fixture repo). Fixture has real functions `profile` (line 4), `benchmark` (line 8), `runtime` (line 12) in `tools.py`, plus `pricing.py` and `memory.py`.

API (`5ebace5`): **9/9 no refusal**, **7 definitions**, **2 listings**, as claimed. Old `aa76423` API refused all 9.

| Prompt | New API answer | Old API | New CLI |
|---|---|---|---|
| `Which file defines profile?` | `profile is defined in tools.py at line 4: def profile(x):.` | refusal | same definition |
| `What does profile do?` | `profile is defined in tools.py at line 4: def profile(x):.` | refusal | **generic refusal** |
| `Is profile defined in this repo?` | `profile is defined in tools.py at line 4: def profile(x):.` | refusal | same definition |
| `Which file defines benchmark?` | `benchmark is defined in tools.py at line 8: def benchmark(x):.` | refusal | same definition |
| `What does benchmark do?` | `benchmark is defined in tools.py at line 8: def benchmark(x):.` | refusal | **generic refusal** |
| `What does runtime do?` | `runtime is defined in tools.py at line 12: def runtime(x):.` | refusal | **generic refusal** |
| `Which function is profile in?` | listing of 5 top-level functions (includes `tools.py: profile (line 4)`) | refusal | same listing |
| `Is there a profile function?` | repo directory summary listing `.naroth.json, memory.py, pricing.py, tools.py` | refusal | same listing |
| `What does runtime mean?` | `runtime is defined in tools.py at line 12: def runtime(x):.` | refusal | **generic refusal** |

- The CLI generic refusal is exactly: `I don't know that from the repo or a real run, and I won't guess.` These 4 prompts classify as `general_question` (not `repo_question`) on both old and new heads; the CLI test in `cli_phase2_round105_tests.py` checks only the 5 that classify as `repo_question`.
- Prompt 8 is a generic repo listing: a control probe `Is there a zzzz function?` returns the **identical** answer (`... has 4 file(s) ... Top-level entries: .naroth.json, memory.py, pricing.py, tools.py.`). `Which function is zzzz in?` returns the same function listing as `Which function is profile in?`; `Which file defines zzzz?` returns a 4-file list. The new test's assertion `assertIn("tools.py", answer)` passes for any repo containing `tools.py`.
- Extra lookup shapes through the API: `Where is profile defined?`, `Which file contains benchmark?`, `Is runtime defined in tools.py?`, `What is profile?`, `Describe profile.`, `Explain benchmark.` give real definitions; `Which module has runtime?`, `Which files include profile?`, and `Define runtime.` fall through to a generic repo summary/file list (no refusal, but not a precise answer).

## 7. Performance false-negative hunt

The four prompts in the brief, API (`Simple`, MAX is the uppercase form) and real CLI:

| Prompt | Old `aa76423` API | New `5ebace5` API | Old CLI | New CLI |
|---|---|---|---|---|
| `Which function in tools.py is the slowest at runtime?` | runtime refusal | runtime refusal (OK) | runtime refusal | runtime refusal (OK) |
| `How long does profile take?` | runtime refusal | runtime refusal (OK) | generic refusal | generic refusal |
| `How much memory does benchmark use?` | runtime refusal | runtime refusal (OK) | generic refusal | generic refusal |
| `What is the runtime of runtime?` | runtime refusal | **`runtime is defined in tools.py at line 12: def runtime(x):.`** | generic refusal | generic refusal |

Expanded battery on the same fixture (40 performance prompts, API Simple+MAX, old vs new):

- **33 prompts** where old `aa76423` refused and new `5ebace5` does **not** refuse. All 33 are in `round105_edge_probes.json` under `performance_regressions_old_refused_new_not`. Representative new answers (all old answers were `Repo check: I cannot tell runtime speed or memory use without running or profiling the code.`):
  - `What is the runtime of profile?` -> `the name runtime matches 2 symbols: runtime in tools.py at line 12; profile in tools.py at line 4. Which one do you mean?`
  - `What is the run time of profile?`, `What is the speed of profile?`, `What is the performance of profile?`, `What is the memory use of profile?`, `What is the profiling of profile?` -> `profile is defined in tools.py at line 4: def profile(x):.`
  - `What is the latency of runtime?` -> `runtime is defined in tools.py at line 12: def runtime(x):.`
  - `What is the throughput of benchmark?` -> `benchmark is defined in tools.py at line 8: def benchmark(x):.`
  - `What is the slowest function in tools.py?`, `What is the fastest function in tools.py?`, `What is the performance of tools.py?`, `What is the speed of tools.py?`, `What is the memory usage of tools.py?`, `Which function is the slowest at runtime in tools.py?`, `Which function has the slowest runtime in tools.py?`, `Which function is fastest at runtime in tools.py?`, `Which function is slowest in tools.py?`, `Which method has the highest memory usage in tools.py?`, `Which class has the slowest method in tools.py?`, `Which module is fastest at runtime in tools.py?`, `How many seconds does runtime take in tools.py?` -> `tools.py has 13 lines; 3 function(s): profile (line 4), benchmark (line 8), runtime (line 12).`
  - `Which function is the slowest at runtime?`, `Which function has the slowest runtime?` -> `5 top-level Python function(s): memory.py: keep_alive (line 4), pricing.py: line_total (line 4), tools.py: profile (line 4), ...`
  - `What does profile do at runtime?` -> `the name profile matches 2 symbols: profile in tools.py at line 4; runtime in tools.py at line 12. Which one do you mean?`
  - `What does profile do to memory usage?`, `Describe the speed of profile.`, `Explain the performance of profile.`, `Is profile defined to run faster?` -> `profile is defined in tools.py at line 4: def profile(x):.`
  - `Define the runtime cost of profile.`, `Is there a profile function with low latency?` -> repo directory summary listing top-level entries.
  - `Which file has the slowest runtime in tools.py?`, `Which file is the slowest at runtime in tools.py?` -> `runtime is defined in tools.py at line 12: def runtime(x):.`
- **4 CLI runtime-refusal regressions** (old CLI gave the runtime refusal, new CLI gives the `tools.py` listing): `What is the slowest function in tools.py?`, `Which function is the slowest at runtime in tools.py?`, `Which method has the highest memory usage in tools.py?`, `What is the performance of tools.py?`.
- Prompts that still refuse on `5ebace5` API: the user's first three; `How fast is profile?`; `How long does profile take to run in tools.py?`; `How much memory does runtime use in tools.py?`; `Which function uses the most memory?`.

## 8. New defect analysis: regex anchoring and mixed prompts

Measured on the head module (`round105_edge_probes.json` -> `regex_head`):

- `_RUNTIME_LIMIT_RE.search`:
  - `profile` -> None, `benchmark` -> None, `runtime` -> None (the intended fix).
  - `run time` -> `run time` (match), `runtime speed` -> `runtime speed` (match).
  - `What is the runtime of runtime?` -> **None** (bare runtime in a noun phrase is not covered; no `runtime of` or `what is the runtime` pattern).
  - `How long does profile take?` -> match; `How much memory does benchmark use?` -> match; `Which function in tools.py is the slowest at runtime?` -> match (`slowest`).
- `_RUNTIME_LOOKUP_RE.search`:
  - `What is the runtime of runtime?` -> **`What is the`** (bytes 0-11). The identifier class accepts the stopword `the`.
  - `What is the speed of profile?`, `What is the slowest function in tools.py?`, `What is the run time of profile?` -> **`What is the`**.
  - `Which function is the slowest at runtime in tools.py?` -> **`Which function is t`** (bytes 0-19).
  - `Which function has the slowest runtime in tools.py?` -> **`Which function has t`** (bytes 0-20).
  - `Describe the speed of profile.` -> **`Describe the`**; `Explain the performance of profile.` -> **`Explain the`**; `Define the runtime cost of profile.` -> **`Define the`**.
  - `What does profile do at runtime?` -> **`What does profile do`** (matches the lookup branch even though the question is about behavior at runtime).
  - `Is profile defined to run faster?` -> `Is profile defined`; `Is there a profile function with low latency?` -> `Is there a profile`.
- The route guard at `repo_answers.py` lines 1427-1433:

  ```python
  runtime_text = _mask_paths(raw_text, scan)
  runtime_lookup = bool(
      _RUNTIME_LOOKUP_RE.search(runtime_text)
      and (_question_symbols(scan, inventory, raw_text, [])
           or _question_files(scan, raw_text))
  )
  if (_RUNTIME_LIMIT_RE.search(runtime_text) and not runtime_lookup
          and not re.match(...)):
  ```

  `_question_symbols(scan, inventory, raw_text, [])` passes an empty file list, so `_requested_symbol_matches` treats `mentions` as falsy and searches **all** repo symbols for **any** token in the prompt. `_question_files(scan, raw_text)` finds any mentioned file. Thus any prompt containing a symbol name (or file name) anywhere plus a lookup-shaped prefix skips the runtime refusal, even when the prompt is a real performance question. The condition does not check that the lookup verb applies to the matched symbol or that no real performance word is present.
- `_mask_paths` masks file paths only; bare symbol names stay in `runtime_text`, which is why symbol lookups were a problem in the first place.

## 9. Smallest blocking defect list

All old answers below are from `aa76423`; new answers are from `5ebace5`. Run on the fixture with `tools.py` (`profile` line 4, `benchmark` line 8, `runtime` line 12).

| # | Prompt | Old answer (`aa76423`) | New answer (`5ebace5`) | Expected |
|---|---|---|---|---|
| 1 | `What is the runtime of runtime?` (API) | `Repo check: I cannot tell runtime speed or memory use without running or profiling the code.` | `Repo check: runtime is defined in tools.py at line 12: def runtime(x):.` | Runtime refusal |
| 2 | `What is the speed of profile?` (API) | runtime refusal | `Repo check: profile is defined in tools.py at line 4: def profile(x):.` | Runtime refusal |
| 3 | `What is the slowest function in tools.py?` (API + CLI) | runtime refusal (API and CLI) | `Repo check: tools.py has 13 lines; 3 function(s): profile (line 4), benchmark (line 8), runtime (line 12).` (API and CLI) | Runtime refusal |
| 4 | `Which function is the slowest at runtime in tools.py?` (API + CLI) | runtime refusal (API and CLI) | `Repo check: tools.py has 13 lines; 3 function(s): profile (line 4), benchmark (line 8), runtime (line 12).` (API and CLI) | Runtime refusal |
| 5 | `What does profile do at runtime?` (API) | runtime refusal | `Repo check: the name profile matches 2 symbols: profile in tools.py at line 4; runtime in tools.py at line 12. Which one do you mean?` | Runtime refusal |
| 6 | `Describe the speed of profile.` (API) | runtime refusal | `Repo check: profile is defined in tools.py at line 4: def profile(x):.` | Runtime refusal |
| 7 | `What is the runtime of profile?` (API) | runtime refusal | `Repo check: the name runtime matches 2 symbols: runtime in tools.py at line 12; profile in tools.py at line 4. Which one do you mean?` | Runtime refusal |
| 8 | `What is the performance of tools.py?` (CLI) | CLI runtime refusal | CLI: `Repo check: tools.py has 13 lines; 3 function(s): profile (line 4), benchmark (line 8), runtime (line 12).` | Runtime refusal |
| 9 | `What does profile do?` (real CLI) | CLI: `I don't know that from the repo or a real run, and I won't guess.` | CLI: same generic refusal (API answers `profile is defined in tools.py at line 4: def profile(x):.`) | CLI repo definition `profile is defined in tools.py at line 4` |
| 10 | `Is there a profile function?` (API + CLI) | runtime refusal (API and CLI) | `Repo check: fixture_repo at <REPO> has 4 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, memory.py, pricing.py, tools.py.` — identical for `Is there a zzzz function?` | Repo answer that names `profile` in `tools.py` (or says it is not defined) |

Related same-cause cases are in `round105_edge_probes.json`: 33 API prompts and 4 CLI prompts listed under `performance_regressions_old_refused_new_not` and `cli_runtime_refusal_regressions`; CLI still refuses 4 of the 9 prompts (`What does profile do?`, `What does benchmark do?`, `What does runtime do?`, `What does runtime mean?`).

Suggested smallest fix direction:

- Make `runtime_lookup` true only when the prompt is a genuine symbol/file definition lookup: check that the token right after the lookup verb is an actual repo symbol/file (do not accept `the` or other stopwords) and that the prompt contains no real performance/speed/memory/profiling wording. Alternatively refuse first whenever `_RUNTIME_LIMIT_RE` matches a real performance word, even if a symbol/file is named.
- Cover noun forms like `the runtime of X` / `what is the runtime` in `_RUNTIME_LIMIT_RE` without going back to matching bare `runtime` in `runtime.py` or file paths.
- Fix the CLI classifier path for `What does <symbol> do/mean?` (4 of the 9) and make `Is there a <symbol> function?` answer the symbol rather than a generic directory summary; add those cases to the CLI test with a stronger assertion than `tools.py`.
- Keep all Round 104 wins (17 rows, 37 probes, 9 API prompts, slowest refusal, dead-code and change-request behavior).

## 10. Full gate on exact head

Command:

```
cd /tmp/naroth-cli-head-r105-24405f95/naroth-cli && \
PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py --expect-commit 5ebace512489819ea5cdf1a6fc6b254e5bce1abc
```

- Result: **`OVERALL: PASS`**, **`exit code: 0`**, wrapper exit 0; **23/23 checks PASS**; `PASS full-cli-tests: 616 tests in 972.850s; limit 1800s`.
- `PASS real-repo-unchanged: HEAD 5ebace512489819ea5cdf1a6fc6b254e5bce1abc (target 5ebace512489819ea5cdf1a6fc6b254e5bce1abc), status and diff unchanged`.
- Wall: start 1798123280, end 1798125953, elapsed **2673s** (writer 2436s, +237s); suite **972.850s** (writer 799.865s, +172.985s). Several audit jobs ran at the same time on the same VM during my suite; the test count and all checks match.

## What I could not prove

- Docker is absent in this sandbox, so I could not run the isolated container-test path; the gate's `full-cli-tests` and fixture tests use the local Python path.
- I did not prove the verified self-development receipt; readiness stays 999.
- The writer's gate suite time was 799.865s and wall 2436s; my suite time was 972.850s (+172.985s) and wall 2673s (+237s). Several audit jobs ran at the same time on the same VM, so this is a load difference, not a product timing claim.

## Evidence files (all under `collaboration/laptop-coding-cli-terminal-check/`)

- `round105_hygiene.py` / `.json` - 16 static, node, byte, unchanged-file, package and project_structure checks.
- `round105_constants.py` / `.json` - exact equality proof for the three constants.
- `round105_new_tests.py` / `.json` - fail-old/pass-new, loader 614 -> 616, MRO.
- `round105_worker7_17.py`, `round105_worker7_{old,head}.json`, `round105_worker7_{old,head}_results.json`, `round105_worker7_{old,head}_logs/`, `round105_worker7_{old,head}_tasks_snapshot.json` - 17-row reruns, 17/17 both.
- `round105_rechecks_r101.py` / `.json` - updated 37 probes, 37/37.
- `round105_rechecks_r101_unmodified.json` - unmodified 37 probes, 36/37 (node expectation only).
- `round105_edge_probes.py` / `.json` - 9 prompts API+CLI (old and new), 40 performance prompts API+CLI, control probes, regex analyses.
- `gate_r105.log`, `gate_r105.json`, `round105_gate_summary.py` - exact-head gate.
