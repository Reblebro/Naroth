# Round 109 check report

## Verdict: ONE MORE ROUND

Audited exact head `720d775e7045d62a554b61f2cdf63dd725de1d2d` (parent `da0da56e1fca41eb633313b39a99fa0f4c07c9cb`) in a clean detached worktree on own branch `work/accuracy-auditor`.

Round 109 fixes the main Round 108 syntax-word capture defects, and all requested recurring sets pass:

- My own Round 108 47-prompt set: **27/27 expected checks pass** on head; old `da0da56e` passed **7/27**. Real CLI matches expected on **10/10** key prompts.
- The 14 Round 107 prompts: **14/14 API Simple + MAX and 14/14 real CLI**. The 10 Round 108 prompts: **10/10 API Simple + MAX and 10/10 real CLI**. All 24 match parent `da0da56e` exactly.
- My 13 false-negative guards: **13/13 refused in API Simple + MAX and 13/13 in real CLI**. Lookups vs `5ebace5`: 32/36 same, 1 honest runtime refusal (`Where is memory used?`), 3 same as parent (`Where is speed used?`, `Where is fast used?`, `Where is speed set?`).
- Refusal side: **33/33 API edges**, **4/4 CLI edges**, **40/40 performance prompts**, **9/9 symbol prompts answer**, 0 perf/CLI regressions, both must-refuse prompts refuse. Worker 7 rows **17/17 old and 17/17 head**; 37-probe suite **37 PASS, 0 FAIL, 0 LIMIT**.
- 27/11/8 shrink compare vs `5ebace5`: **26/27 defined, 11/11 missing, 7/8 ambiguous** same (Simple and MAX). Changed rows are the two known Round 107 answers; **0 changes vs parent**.
- Hygiene **16 PASS, 0 FAIL, 0 LIMIT**; **gap_discovery.py SHA unchanged**; node/byte/loader claims true. Full gate **PASS: 23/23 checks, 0 fail, exit 0; 626 tests printed in 1,115.037 s; real elapsed 2,827 s**. A prior partial run was stopped by a runner restart after 19 PASS checks; the final complete run was started fresh and is the evidence used here.
- Fail-old: H1 expected old **7/27** vs head **27/27**; writer's new test method 1 fails old with **33 failures / 0 errors**; border B3 drops from old 15/16 to head 10/16.

**But the writer's new syntax-word filter is too broad and `_explicit_symbol_names` is too narrow. It breaks direct symbol questions for real stopword-named symbols, captures the wrong word in "called defined" / "named defined" / "defined function" questions, and one-letter and stopword-named method/class probes still fail.** Details and exact answers are in sections 4 and 10.

## Scope, diff, and claim check

- Exact head `720d775e7045d62a554b61f2cdf63dd725de1d2d`; parent `da0da56e1fca41eb633313b39a99fa0f4c07c9cb`; single commit on top of parent.
- Exactly **5 files changed**: `collaboration/laptop-coding-cli.md` M, `naroth/naroth_cli/repo_format.py` M, `naroth/tests/cli_phase2_round109_tests.py` A, `naroth/tests/cli_phase2_round97_tests.py` M, `naroth/tests/test_naroth_cli.py` M. Total 103 insertions, 4 deletions; `repo_format.py` +24/-1.
- **Claim check:** TRUE that `repo_format.py` adds `_explicit_symbol_names` and changes `_symbol_candidates`; it also adds `_SYNTAX_SYMBOL_WORDS` (lines 49-52) and filters tokens in `_symbol_candidates` (lines 81-85). `_explicit_symbol_names` is lines 53-66.
- **Not directly changed:** `_subject_symbol_candidates` (lines 106-114) has the same AST as on `da0da56e`. It still cuts at `_RELATION_BOUNDARY_RE` and calls `_symbol_candidates` on `subject_text`; subject filtering is indirect through the token stoplist. There is no new noun-boundary pattern in the diff. The "before a noun" effect for `Is there any benchmark function for speed?` comes from stripping the noun `function` via `_SYNTAX_SYMBOL_WORDS`, not from subject parsing.
- `repo_answers.py` is byte-identical to parent; all runtime/symbol helpers stay in `repo_format.py`.

## 1. My own Round 108 fixture (H1) and second stopword fixture (H2)

Fixtures are from my `round108_holdouts.py`, unchanged:

- **H1** files: `.naroth.json`; `tools.py` (`profile` line 4, `benchmark` line 8, `runtime` line 12); `pricing.py` (`line_total` line 4); `memory.py` (`keep_alive` line 4); `speedbox.py` (`speed` line 4, `fast` line 8); `runtime.py` (`run_now` line 4); `extra.py` (`helper` line 4, `any` line 8, `called` line 12).
- **H2** files: `.naroth.json`; `tools.py`, `pricing.py`, `speedbox.py` same as H1; `stop.py` (`function` line 4, `method` line 8, `defined` line 12, `named` line 16, `any` line 20, `called` line 24).

### Exact H1 prompt list I ran (47 prompts)

1. `Is there any speed function?`
2. `Is there any benchmark function?`
3. `Is there any profile function?`
4. `Is there any runtime function?`
5. `Is there any helper function?`
6. `Is there any fast function?`
7. `Is there a function called speed?`
8. `What is the function called speed?`
9. `Which function is called speed?`
10. `Is there a function called any?`
11. `Is there a function called helper?`
12. `Is there a function called profile?`
13. `Is there a function called called?`
14. `Is there any function called speed?`
15. `Is there any function called called?`
16. `Is there any function called any?`
17. `Is there any function in extra.py?`
18. `Is there any class in extra.py?`
19. `Is there any file extra.py?`
20. `Is there any zzzz method?`
21. `Is there any memory function?`
22. `Is there any function?`
23. `Is there any function that profiles?`
24. `Is there any function for pricing?`
25. `Is there any function in tools.py?`
26. `Is there any function/method/class in tools.py?`
27. `Is there any benchmark function for speed?`
28. `Is there a benchmark function for speed?`
29. `Is there a function named any?`
30. `Is there an any function?`
31. `Is there an any?`
32. `Are there any functions in tools.py?`
33. `Is there any test coverage?`
34. `Is there any dead code?`
35. `Where is any defined?`
36. `What does any do?`
37. `Define any.`
38. `Describe any.`
39. `Is any defined?`
40. `Is there any called function?`
41. `Is there any named function?`
42. `Is there any method in extra.py?`
43. `Is there any function in memory.py?`
44. `Is there any function in pricing.py?`
45. `Is there any function in speedbox.py?`
46. `Is there any function in runtime.py?`
47. `Is there any function in tools.py named any?`

### Exact H2 prompt list I ran (9 prompts)

1. `Is there a function?`
2. `Is there a method?`
3. `Is there a defined behavior?`
4. `Is there any function in tools.py?`
5. `Describe the function method.`
6. `What does the function speed do?`
7. `Is there an any function?`
8. `Is there a function called called?`
9. `Is there a benchmark function for speed?`

### Results

- **H1 expected checks: 27/27 PASS on head; 7/27 on `da0da56e` (20 old failures).** All 10 real-CLI key prompts return the expected text on head (0/10 equal parent because all 10 improved). Head has **0 new ambiguity answers** on H1.
- Fixed exact examples: `Is there any speed function?` -> `Repo check: speed is defined in speedbox.py at line 4: def speed(x):.`; `Is there a function called speed?` -> same speed answer; `Is there any function in extra.py?` -> `Repo check: extra.py has 13 lines; 3 function(s): helper (line 4), any (line 8), called (line 12).`; `Is there any zzzz method?` -> `Repo check: no function, method, or class named 'zzzz' was found in the repository Python files.`; `Is there any benchmark function for speed?` -> `Repo check: benchmark is defined in tools.py at line 8: def benchmark(x):.`
- **Answer to your plain question:** All 27 expected defect prompts now answer correctly. In the full 47-prompt list, one more row is now wrong: **`Define any.`** returned `Repo check: any is defined in extra.py at line 8: def any(x):.` on `da0da56e` but now returns the repo summary (`Repo check: H1 at <REPO> has 7 file(s) and 0 director(y/ies). Top-level entries: ...`). Also `Which function is called speed?` still returns the 11-function listing instead of the speed definition (unchanged from parent). Other non-expected changed rows are safe summaries/listings (`Is there any function?`, `that profiles?`, `for pricing?`, `Is there any named function?`) or improvements (`Is there any called function?` -> `called` definition; `Is there any method in extra.py?` -> extra.py listing). Direct `Where is any defined?`, `What does any do?`, `Describe any.`, `Is any defined?` still answer `any` correctly.
- **H2:** 7 of 9 changed. Fixed: `Is there a function?` -> repo summary (no longer `function` definition); `Is there a method?` -> repo summary; `What does the function speed do?` -> speed definition; `Is there an any function?` -> `Repo check: any is defined in stop.py at line 20: def any(x):.`; `Is there a function called called?` -> `Repo check: called is defined in stop.py at line 24: def called(x):.`; `Is there a benchmark function for speed?` -> `Repo check: benchmark is defined in tools.py at line 8: def benchmark(x):.`. `Describe the function method.` now gives repo summary instead of `function`/`method` ambiguity. **Still wrong:** `Is there a defined behavior?` returns `Repo check: defined is defined in stop.py at line 12: def defined(x):.`; expected repo summary or no `behavior` found. `Is there any function in tools.py?` still gives the tools.py listing (correct).

## 2. My exact 13 false-negative guard prompts

Run verbatim from my `round108_perf_lookups.py`:

1. `What is the runtime of profile?`
2. `How fast is benchmark?`
3. `How much memory does speed use?`
4. `What is the runtime of runtime?`
5. `What is the speed of speed?`
6. `Which function is fastest at runtime?`
7. `How long does benchmark take?`
8. `How much memory does runtime use?`
9. `Where is speed defined at runtime?`
10. `Where is benchmark defined at runtime?`
11. `What is the latency of fast?`
12. `How fast is the fast function?`
13. `Which function is the slowest at runtime?`

**Result: 13/13 still refuse in API Simple and MAX, and 13/13 in the real CLI (exit 0, clean checkout).** Head API gives `Repo check: I cannot tell runtime speed or memory use without running or profiling the code.`; CLI gives that refusal or the generic refusal, as in Round 108. No false negative.

Perf-word lookups: 36 total; **32/36 match `5ebace5` exactly**; `Where is memory used?` gives the honest runtime refusal (parent `da0da56e` same); the other 3 (`Where is speed used?`, `Where is fast used?`, `Where is speed set?`) answer the `speed`/`fast` definition and are the same as parent. All 36 match parent `da0da56e`.

## 3. Round 107 (14) and Round 108 (10) prompts: API Simple + MAX and real CLI

Commands: `round109_defect_probes.py` and `round109_defect_probes.json`/`.log`; fixture `tools.py` (`profile` 4, `benchmark` 8, `runtime` 12), `speedbox.py` (`speed` 4, `fast` 8), `extra.py` (`helper` 4, `any` 8, `called` 12), `pricing.py`, `memory.py`, `runtime.py`.

**Round 108 prompts: 10/10 API simple exact, 10/10 API MAX exact (`MAX INSPECTED THE REPO: ...`), 10/10 real CLI exact; all 10 equal parent `da0da56e`:**

| Prompt | Exact API Simple and CLI answer |
|---|---|
| `Is there an any function?` | `Repo check: any is defined in extra.py at line 8: def any(x):.` |
| `Is there a function named any?` | `Repo check: any is defined in extra.py at line 8: def any(x):.` |
| `Is there an any?` | `Repo check: any is defined in extra.py at line 8: def any(x):.` |
| `Is there a function called called?` | `Repo check: called is defined in extra.py at line 12: def called(x):.` |
| `Is there a benchmark function for speed?` | `Repo check: benchmark is defined in tools.py at line 8: def benchmark(x):.` |
| `Is there a profile function for speed?` | `Repo check: profile is defined in tools.py at line 4: def profile(x):.` |
| `Is there a runtime function for speed?` | `Repo check: runtime is defined in tools.py at line 12: def runtime(x):.` |
| `Is there a benchmark function for fast?` | `Repo check: benchmark is defined in tools.py at line 8: def benchmark(x):.` |
| `Is there a benchmark function for latency?` | `Repo check: benchmark is defined in tools.py at line 8: def benchmark(x):.` |
| `Is there a benchmark function for memory?` | `Repo check: benchmark is defined in tools.py at line 8: def benchmark(x):.` |

MAX answers are the uppercase body with prefix `MAX INSPECTED THE REPO: `; no refusals on head.

**Round 107 prompts: 14/14 API Simple exact, 14/14 API MAX exact, 14/14 real CLI exact; all 14 equal parent `da0da56e`:**

- `Where is speed defined?`, `What does speed do?`, `Is there a speed function?`, `What does speed mean?`, `Which file defines speed?`, `Describe speed.`, `Define speed.`, `Is there a function named speed?` -> `Repo check: speed is defined in speedbox.py at line 4: def speed(x):.`
- `What does fast do?`, `Which file defines fast?`, `Is there a fast function?` -> `Repo check: fast is defined in speedbox.py at line 8: def fast(x):.`
- `Is there a function in tools.py?`, `Is there any function/method/class in tools.py?` -> `Repo check: tools.py has 13 lines; 3 function(s): profile (line 4), benchmark (line 8), runtime (line 12).`
- `Is there a function for pricing?` -> `Repo check: fixture_repo at <REPO> has 7 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, extra.py, memory.py, pricing.py, runtime.py, speedbox.py, tools.py.`

## 4. New border probes (my own fixtures B1, B2, B3)

- **B1:** `words.py` defines `any` 4, `called` 8, `named` 12, `function` 16, `method` 20, `defined` 24; `speedbox.py` defines `speed` 4, `fast` 8; `tools.py` defines `profile` 4, `benchmark` 8, `runtime` 12. 84 prompts (fixed subject/syntax rows, explicit names, syntax-capture risks, and 8 direct patterns for each of the 6 stopword symbols).
- **B2:** `letters.py` defines one-letter functions `a` 4, `f` 8, `z` 12. 19 prompts.
- **B3:** `b3.py` defines `class any` line 4 with `def method(self)` line 5 and `def run(self)` line 8. 16 prompts.

Scores: **B1 head 47/84 pass (old 39/84; 37 head failures, 23 of them old passes); B2 head 1/19 (old 1/19; only the missing-name control passes); B3 head 10/16 (old 15/16).** The B1 non-exact check rejects both a captured words.py definition and any ambiguity that captures a stopword (e.g. `named` + `function`); without that correction the score would overcount 4 ambiguity rows as passes. All exact prompt/answer data is in `round109_borders.json` and `.log`.

### Explicit-name asks the writer promised

All pass in API Simple + MAX and real CLI on B1/B3:
- `Is there an any function?`, `Is there a function named any?`, `Is there a function called any?`, `Is there any function called any?` -> `Repo check: any is defined in words.py at line 4: def any(x):.`
- `Is there a function called called?` -> `Repo check: called is defined in words.py at line 8: def called(x):.`
- `Is there a function named called?` -> `called` definition.
- `Is there a function named function?` -> `function` definition line 16; `Is there a function called method?` -> `method` definition line 20; `Is there a function named defined?` -> `defined` definition line 24; `Is there a function named named?` -> `named` definition line 12.
- B3: `Is there an any class?` / `Is there a class named any?` -> `Repo check: any is defined in b3.py at line 4: class any:.`; `Is there a method named method?` / `called method?` -> `Repo check: any.method is defined in b3.py at line 5: def method(self):.`

### New and remaining defects found

**A. Direct asks on stopword-named symbols broke (old passed, head fails).** Exact examples (API Simple; real CLI matches unless noted):

| Prompt | Old `da0da56e` | New `720d775e` | Expected |
|---|---|---|---|
| `Define any.` (B1) | `Repo check: any is defined in words.py at line 4: def any(x):.` | `Repo check: B1 at <REPO> has 4 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, speedbox.py, tools.py, words.py.` (CLI: fixture_repo summary) | any definition |
| `Define called.` | `Repo check: called is defined in words.py at line 8: def called(x):.` | B1 summary | called definition |
| `Define named.` | `Repo check: named is defined in words.py at line 12: def named(x):.` | B1 summary | named definition |
| `Define function.`, `Describe function.`, `Explain function.`, `What does function do?`, `What does function mean?` | `Repo check: function is defined in words.py at line 16: def function(x):.` | B1 summary | function definition |
| `Which file defines function?` | function definition line 16 | `Repo check: 11 top-level Python function(s): speedbox.py: speed (line 4), ...` | function definition |
| `Is function defined?` | ambiguity `function`/`defined` | B1 summary | function definition |
| `Define method.`, `Describe method.`, `Explain method.`, `What does method do?`, `What does method mean?` | `Repo check: method is defined in words.py at line 20: def method(x):.` | B1 summary | method definition |
| `Which file defines method?` | method definition line 20 | `Repo check: 4 file(s): .naroth.json, speedbox.py, tools.py, words.py.` | method definition |
| `Define defined.`, `Describe defined.`, `Explain defined.`, `Is defined defined?`, `What does defined do?`, `What does defined mean?` | `Repo check: defined is defined in words.py at line 24: def defined(x):.` | B1 summary | defined definition |
| `Which file defines defined?` | defined definition line 24 | `Repo check: 4 file(s): .naroth.json, speedbox.py, tools.py, words.py.` | defined definition |
| `Where is defined defined?` | defined definition line 24 | `Repo check: no function, method, or class named 'defined' was found in the repository Python files.` | defined definition |
| `Define any.` (B3 class any) | `Repo check: any is defined in b3.py at line 4: class any:.` | `Repo check: B3 at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, b3.py.` | class any definition |
| `Which file defines method?` (B3) | `Repo check: any.method is defined in b3.py at line 5: def method(self):.` | `Repo check: 2 file(s): .naroth.json, b3.py.` | any.method line 5 |
| `Is method defined?`, `What does method do?`, `Describe method.` (B3) | `Repo check: any.method is defined in b3.py at line 5: def method(self):.` | B3 summary | any.method line 5 |

Also in my H1 list: `Define any.` regresses from `any` in `extra.py` line 8 to the H1 repo summary. Some direct forms still work (`Describe any.`, `Explain any.`, `What does any do?`, `Where is any defined?`, `Is any defined?`, `Which file defines any?`, `Which file defines called?`, `Which file defines named?`) because the legacy fallback in `repo_answers.py:1873-1894` runs for tokens not in `_STOP_SYMBOLS`; `_STOP_SYMBOLS` in `repo_scan.py:41-52` includes `defined`, `define`, `function`, `method`, `explain`, `describe`, but not `any`, `called`, `named`. The guard at `repo_answers.py:1888` also lacks the word `define`, so `Define any.` falls through to summary. This is uneven and the stopword-named functions in `_STOP_SYMBOLS` are unreachable through direct asks.

**B. Wrong explicit-name capture.** Exact examples (API Simple = real CLI):

- `Where is called defined?` -> new `Repo check: defined is defined in words.py at line 24: def defined(x):.` (old: ambiguity `called`/`defined`; expected called line 8).
- `Is called defined?` -> new `defined` definition line 24 (same expected called line 8).
- `Where is named defined?` / `Is named defined?` -> new `defined` definition line 24 (expected named line 12).
- `Is there any defined function?` -> new `Repo check: defined is defined in words.py at line 24: def defined(x):.` (old: ambiguity `any`/`defined`/`function`; expected repo summary/no defined capture, not the `defined` symbol).
- `Is there a defined behavior?` (B1 and H2) -> `Repo check: defined is defined in words.py at line 24: def defined(x):.` (old also wrong; expected repo summary/no `behavior`).
- `Is there any named function?` -> new `Repo check: the name named matches 2 symbols: named in words.py at line 12; function in words.py at line 16. Which one do you mean?` (old: ambiguity `any`/`named`/`function`; CLI same). `Is there any called function?` -> new ambiguity `called` in words.py line 8; `function` line 16. `Is there a called function?` / `Is there a named function?` -> same ambiguity (`called`/`function`, `named`/`function`). `named function` and `called function` are syntax phrases, so `function` is still captured as a subject.

**C. One-letter symbol names never resolve.** B2 is 1/19 on old and head. Exact examples:
- `Is there a function named a?` -> API `Repo check: B2 at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, letters.py.`; CLI `Repo check: fixture_repo at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, letters.py.`; expected `Repo check: a is defined in letters.py at line 4: def a(x):.`
- `Is there a function called f?` -> `Repo check: no function, method, or class named 'f' was found in the repository Python files.` (expected f at line 8); `Where is a defined?` -> `no function, method, or class named 'a' was found...` (expected line 4).
- `Define a.` -> API B2 summary; real CLI `Task planner_failed: changed none; tests 0 passed, 0 failed, 0 run. Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-level Python function in the repository...` (expected `a` definition).
- `What does z do?`, `Describe z.`, `Define z.` -> repo summary; expected z line 12. The missing-name control `Is there a function named q?` passes with `no function... 'q'` (1/19).

**D. Stopword-named method/class (`Where is method defined?`).** In B3, `Where is method defined?` returns `Which function or class do you mean?` in API and CLI on old and head, while `any.method` is a real method at `b3.py` line 5. `Where is run defined?` and `What does run do?` work (`any.run` line 8). `Is there a method in b3.py?` improved from old method definition to `Repo check: b3.py has 9 lines; 0 top-level functions; 1 class(es): any (line 4); 2 method(s): any.method (line 5), any.run (line 8).`
**E. Extra existing wrong answer in the original H1 list:** `Which function is called speed?` returns the 11-function listing on both old and head (not the speed definition); the listing branch at `repo_answers.py:1847-1853` catches `which ... function` before symbol handling.

## 5. Refusal side, 17-row, and 37-probe

Commands: `round109_edge_probes.py`, `round109_perf_lookups.py`, `round109_worker7_17.py old|head`, `round109_rechecks_r101.py`.

- 33 API edge prompts: **33/33 refused both Simple and MAX** (`edge_33_api_all_refused_both: true`).
- 40 performance prompts: **40/40 refused both Simple and MAX** (`perf_40_api_all_refused_both: true`); **0 performance regressions** vs `da0da56e`.
- 4 CLI edge prompts (`Which function in tools.py is the slowest at runtime?`, `How long does profile take?`, `How much memory does benchmark use?`, `What is the runtime of runtime?`): **4/4 refused**; **0 CLI runtime-refusal regressions**; CLI mixed performance probes all refuse.
- 9 symbol prompts: **9/9 answer in API and real CLI**; 0 runtime refusals. `Is there any function?` etc not involved here.
- Both must-refuse prompts: API Simple + MAX refuse with `Repo check: I cannot tell runtime speed or memory use without running or profiling the code.`; CLI: `What is the speed of speed?` gives `I don't know that from the repo or a real run, and I won't guess.`; `Which function is fastest at runtime?` gives the runtime refusal. Both pass.
- Lookup extras are not refused (same facts as Round 107); `Which module has runtime?` and `Which files include profile?` still give generic summary/file facts (false `facts_present`, unchanged from Round 107).
- Worker 7 17-row set: old `da0da56e` **17/17** (9 Simple, 8 MAX), head `720d775e` **17/17** (9 Simple, 8 MAX), rc 0, worktrees clean, tasks equal branch JSON, fixture equal.
- 37-probe suite: **37 PASS, 0 FAIL, 0 LIMIT**; includes real node counts (chat 15,995; repo_answers 14,897; repo_scan 5,886; repo_format 7,680) and project_structure checks.

## 6. 27/11/8 shrink compare vs `5ebace5`, with line diff

Command: `round109_symbol_compare.py`; full text compare on old `5ebace5`, parent `da0da56e`, head `720d775e` in Simple and MAX.

| Group | Total | Same text vs `5ebace5` | Changed vs `5ebace5` | Changed vs parent |
|---|---:|---:|---|---|
| defined | 27 | 26 | 1: `Define runtime.` | none |
| missing | 11 | 11 | none | none |
| ambiguous | 8 | 7 | 1: `Is there an ember function?` | none |
| ambiguous_extra | 3 | 1 | `Is there a helper function?`, `Is there a zzzz function?` | none |
| zzzz_control | 9 | 0 | 9 (expected for is-there route) | none |
| is_there_extra | 7 | 6 | `Is there a function to profile?` | none |

Only two prompts in the 27/11/8 set have non-empty line diffs; each is one line replaced in Simple, and one line replaced in MAX. All other 44 prompts have an empty line diff vs `5ebace5`.

```diff
--- 5ebace5 (Define runtime.)
+++ 720d775e
@@ -1 +1 @@
-Repo check: repo_base at <REPO> has 4 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, memory.py, pricing.py, tools.py.
+Repo check: runtime is defined in tools.py at line 12: def runtime(x):.
```
MAX: `MAX INSPECTED THE REPO: REPO_BASE AT <REPO> HAS 4 FILE(S) AND 0 DIRECTOR(Y/IES)...` -> `MAX INSPECTED THE REPO: RUNTIME IS DEFINED IN TOOLS.PY AT LINE 12: DEF RUNTIME(X):.`

```diff
--- 5ebace5 (Is there an ember function?)
+++ 720d775e
@@ -1 +1 @@
-Repo check: repo_ambig at <REPO> has 6 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, call_one.py, call_two.py, helpers.py, one.py, two.py.
+Repo check: the name ember matches 2 symbols: ember in one.py at line 1; ember in two.py at line 1. Which one do you mean?
```
MAX: same body uppercased with `MAX INSPECTED THE REPO: `.

Reverse probes `Define runtime.` and `Is there an ember function?`: both equal parent `da0da56e` in Simple and MAX (`same_simple_as_r107` and `same_max_as_r107` true).

## 7. Node gate, hygiene, and honesty

Command: `round109_hygiene.py` -> **16 PASS, 0 FAIL, 0 LIMIT**, exit 0. `round109_constants.py` -> all equal.

- `chat.py`: **15,995 nodes / 87,605 B**, SHA `b8687cf9...`, byte-identical to parent.
- `talk.py`: **5,052 nodes / 36,077 B**, SHA `023a0543...`, byte-identical to parent.
- `repo_answers.py`: **14,897 nodes / 88,804 B**, SHA `c7b4bfa774740bef03d06eb9ab63d47fbbe56d18d2f351323d1a4b99f9c79c27`, byte-identical to parent (and **1,103 nodes under 16,000**).
- `repo_format.py`: **7,536 -> 7,680 nodes (+144), 38,472 -> 39,386 B (+914)**, SHA `f728ce7d466b3dfe4901cb523b084ab30060bc480683343849545450c0854492`. Not over 16,000.
- `test_naroth_cli.py`: **165,543 nodes / 1,048,556 B**; only line changed is `EXPECTED_CLI_TEST_COUNT = 624` -> `626`.
- Loader: **624 -> 626**; expected 626; exactly **2 IDs added**, 0 removed; added IDs are `tests.test_naroth_cli.NarothCliTests.test_round109_explicit_names_and_round108_wins_kept_api_and_cli` and `...test_round109_syntax_words_strip_to_real_subject_api_and_cli`. MRO has `R109Mixin` before `R108Mixin` before `R107Mixin`.
- `cli_phase2_round108_tests.py`: 394 nodes / 4,042 B, byte-identical to parent. `round109` test: **336 nodes / 3,502 B**. `round97` test: 1,684 / 11,166, same size; only import/base mixin changed (2 removed, 2 added).
- Whole tree: **343 files old, 344 files new**, 0 parse errors, same 3 unchanged files over 16,000 (`test_naroth_cli.py` 165,543; `native_planner.py` 58,067; `selfdev.py` 16,749). `repo_answers.py` and `repo_format.py` are not over.
- Exactly **5 changed files** as claimed (list above); no weaker or deleted tests: all old test method names kept (`test_naroth_cli` 438/438, round97 6/6, round108 3/3), new round109 adds 2 tests; no skip/expectedFailure; test_naroth_cli diff is exactly the count line; round97 diff is exactly 2 mixin lines.
- `gap_discovery.py`: SHA **`5dbd61f21bb1f0ba38d43f883625210a53599e5d0073702a424167a5ddd9d9c5`** unchanged; `repo_scan.py`, `selfdev.py`, `symbol_graph.py`, `native_planner.py` byte-identical to parent. Constants equal: `_TYPO_REPLACEMENTS` 85 SHA `b56a68da...`, `_CALL_SITE_TARGET_STOP` 53 `ccd22eec...`, `_DEAD_WORDS` 32 `7a688196...`.
- Static diff: `repo_format.py` adds exactly `_SYNTAX_SYMBOL_WORDS` and `_explicit_symbol_names`, removes no top name, adds no unused names/locals or stray literals; `_subject_symbol_candidates` AST unchanged; `_symbol_candidates` changed; `repo_answers.py` byte-identical. Package imports; `_symbol_answer` is shared with `repo_format`.
- Claim caveat: the writer's sentence about stripping syntax words "from the subject before a noun or relation word" is not a direct code change in `_subject_symbol_candidates`; there is no noun-boundary code. The effect comes from the global token stoplist in `_symbol_candidates`, which `_subject_symbol_candidates` calls on subject text.

## 8. Full gate on exact head

Command:

```
cd /tmp/naroth-cli-head-r109-24405f95/naroth-cli && \
PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py \
  --expect-commit 720d775e7045d62a554b61f2cdf63dd725de1d2d
```

Result: **23/23 checks PASS, 0 FAIL, 0 TIMEOUT; `OVERALL: PASS`; exit code 0**.

- Printed full-suite time: **626 tests in 1,115.037 s (18m 35.037s)**, limit 1,800 s.
- Real gate elapsed: **2,827 s (47m 07s)** (start epoch 1,798,156,324, end epoch 1,798,159,151).
- Wrapper exit 0; failed checks list empty.
- Disk before and after identical: overlay 9.8G size, 837M used, 9.0G available, 9% (`df -h /` start/end identical). No `/tmp/naroth-cli-gate-*` or audit temp directories left over; the filtered `/tmp` listing before/after is identical.
- The runner used `GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0=*` in the environment because the runner restart changed the effective user; no Git config file was changed. Worktree status and diff were unchanged by the gate.
- A prior run was cut off by a runner restart after 19 PASS checks (`full-cli-tests`, `self-test`, `audit-55`, `real-probe-36`, `generalization-probe-30`, through `real-function-families-batch15-probe-6`). It had no `OVERALL` line or exit code, so I did not use it as the gate result; the log above is from the fresh complete rerun.

```
NAROTH CLI REGRESSION GATE
commit: 720d775e7045d62a554b61f2cdf63dd725de1d2d
PASS full-cli-tests: 626 tests in 1115.037s; limit 1800s
PASS self-test: NAROTH SELF-TEST PASSED
PASS audit-55: pass=0 fixed=55 error=0
PASS real-probe-36: fixed=36 abstain=0 fail=0
PASS generalization-probe-30: fixed=13 abstain=17 fail=0
PASS body-grammar-probe-3: fixed=3 abstain=0 fail=0
PASS conditional-body-probe-3: fixed=3 abstain=0 fail=0
PASS elif-chain-probe-3: fixed=3 abstain=0 fail=0
PASS condition-boundary-probe-6: fixed=3 abstain=3 fail=0
PASS for-loop-probe-4: fixed=3 abstain=1 fail=0
PASS single-if-guard-probe-4: fixed=3 abstain=1 fail=0
PASS while-loop-probe-4: fixed=3 abstain=1 fail=0
PASS equality-neighbor-probe-5: fixed=5 abstain=0 fail=0
PASS real-function-probe-4: fixed=4 abstain=0 fail=0
PASS real-function-families-probe-11: fixed=7 abstain=4 fail=0
PASS real-function-families-batch12-probe-8: fixed=8 abstain=0 fail=0
PASS real-function-families-batch13-probe-6: fixed=1 abstain=5 fail=0
PASS real-function-families-batch14-probe-5: fixed=5 abstain=0 fail=0
PASS real-function-families-batch15-probe-6: fixed=6 abstain=0 fail=0
PASS real-function-families-batch16-probe-6: fixed=6 abstain=0 fail=0
PASS real-function-families-batch17-probe-6: fixed=6 abstain=0 fail=0
PASS plain-ansi: plain_rc=0 plain_clean=True color_rc=0 color_ansi=True help_clean=True chat_clean=True
PASS real-repo-unchanged: HEAD 720d775e7045d62a554b61f2cdf63dd725de1d2d (target 720d775e7045d62a554b61f2cdf63dd725de1d2d), status and diff unchanged
OVERALL: PASS
exit code: 0
```

## 9. Fail-old proof against `da0da56e`

- My H1 expected checks: old `da0da56e` **7/27 pass** (20 fail); head **27/27 pass**.
- Writer's new test file run on a copy of old `da0da56e` (`round109_new_tests.json`): `test_round109_syntax_words_strip_to_real_subject_api_and_cli` **FAILS old with 33 failures, 0 errors**, passes new; `test_round109_explicit_names_and_round108_wins_kept_api_and_cli` **passes old and new** (it only rechecks existing wins, so it is not a fail-old proof). Both new tests pass head.
- My border assertions on old `da0da56e`: B1 old 39/84 pass vs head 47/84; B2 old 1/19 vs head 1/19; B3 old 15/16 vs head 10/16 (**new regressions**). Old CLI key rows show the old correct answers, e.g. old CLI `Define any.` -> `Repo check: any is defined in words.py at line 4: def any(x):.` while head CLI gives the repo summary; old CLI `Where is speed function?` etc.
- Existing old failures on `da0da56e` also include one-letter B2 (18/19 fail), `Where is method defined?` (clarify), `Which function is called speed?` (listing), and `Is there a defined behavior?` (defined capture).

## 10. Defect list with file and line, and what the writer must fix

1. **`repo_format.py:49-52` (`_SYNTAX_SYMBOL_WORDS`) and `repo_format.py:81-85` (token filter) break direct asks for stopword-named symbols.** `_explicit_symbol_names` (`repo_format.py:53-66`) only recognizes `called|named X` and `is there ...` patterns, so `Define any.`, `Define called.`, `Define named.`, `Define/Describe/Explain/What does/What does mean function`, `method`, `defined`, `Which file defines function/method/defined?`, `Is defined defined?`, `Is method defined?`, `What does method do?`, `Describe method.`, and B3 `Define any.` lose the symbol and return the repo summary, files list, or `no function named 'defined'`. In H1, `Define any.` regresses from `extra.py` line 8. The old fallback in `repo_answers.py:1873-1894` cannot recover because `_STOP_SYMBOLS` (`repo_scan.py:41-52`) contains `defined`, `define`, `function`, `method`, `explain`, `describe`, and the guard at `repo_answers.py:1888` does not include `define`.
   **Fix:** parse an explicit asked symbol from every direct symbol-question pattern (`Define X`, `Describe X`, `Explain X`, `What does X do/mean`, `Which file defines X`, `Is X defined`, `Where is ... X defined`, `Which function is called X`), and let that parsed name bypass the syntax stoplist only when it is the question's object; do not strip it because it is in `_SYNTAX_SYMBOL_WORDS`. Also add `define` to the legacy guard and handle `len(token) == 1` for explicit names.
2. **`repo_format.py:55-57` (`called|named X`) and `58-65` (`is there ...`) capture the wrong word as an explicit name.** `Where is called defined?`, `Is called defined?`, `Where is named defined?`, `Is named defined?` now answer `defined` at line 24 because "called defined"/"named defined" makes `defined` explicit. `Is there any defined function?` answers the `defined` symbol; `Is there a defined behavior?` (B1 and H2) answers the `defined` symbol; `Is there any named function?` / `Is there a named function?` / `Is there any called function?` / `Is there a called function?` still produce ambiguity with `function` because "named function"/"called function" is parsed as explicit `function`. All are real API and CLI results.
   **Fix:** only treat `called`/`named` as an introducer when it is followed by the asked name and is not itself the subject being defined; do not treat `defined`, `function`, `method`, `behavior` after `a/an/any` as an explicit name when it is an adjective/noun (e.g. `a defined behavior`, `any defined function`, `named function`). Keep the working explicit rows (`Is there an any function?`, `Is there a function named any?`, `Is there a function called called?`) intact.
3. **`repo_format.py:100` and `repo_answers.py:1883` skip one-letter names (`len(token) < 2`).** B2 is 1/19 on old and head; `Is there a function named a?` -> B2 summary; `Is there a function called f?` -> `no function ... 'f'`; `Where is a defined?` -> not found; `Define a.` -> API summary and CLI `Task planner_failed...`; `What does z do?` -> summary. Expected `a` at `letters.py:4`, `f` at `:8`, `z` at `:12`.
   **Fix:** accept one-letter identifiers when they are explicitly named; keep the existing minimum-length guard only for unscoped free-text tokens, or match them against the symbol set before skipping.
4. **`repo_format.py:38-41` (`_PRONOUN_SUBJECTS` includes `method`, `function`, `class`) and `repo_answers.py:1592-1604, 1631`** make `Where is method defined?` return `Which function or class do you mean?` on B3 even though `any.method` is at `b3.py:5`. `Where is method defined?` fails old and head in API and CLI. B3's direct method/any asks are also affected by item 1.
   **Fix:** only treat `method`/`function`/`class` as pronouns when no matching symbol name exists, or when the question is `Where is the method/function defined?` with no named symbol. Resolve the symbol first.
5. **`repo_answers.py:1847-1853` (existing, also on parent):** `Which function is called speed?` returns the 11-function listing instead of the speed definition because the `which ... functions?` branch runs before symbol handling. Fix if the original 47-prompt list must all answer; this is not a Round 109 regression.
6. **`repo_answers.py:1888-1904` (existing fallback hazard):** `Where is defined defined?` reports `defined` not found and `Define any.` uses the summary because the guard list lacks `define` and `_STOP_SYMBOLS` hides names; align this fallback with the explicit-name parser from item 1.

## 11. What I did not prove

- Readiness stays **999**; I did not see a verified self-development receipt.
- Docker is absent (`naroth-test-image-not-present:0`); I did not prove container tests.
- I did not run the full 626-test suite on `da0da56e`; the full suite ran on exact head `720d775e` only. Fail-old proof used the new test file, the 47-prompt harness, and border probes on a clean old worktree.
- I did not prove every possible stopword name, every question shape, or every class/method naming combination; the border scan covers explicit fixtures B1/B2/B3 and the saved prompts. One-letter names fail on the tested fixture; I did not scan all one-letter combinations.
- I did not touch `work/laptop-coding-cli`, `audit_holdouts/`, `naroth/docs/`, the pre-existing unstaged `naroth/self_evolve97.py` and `naroth/test_selfdev_rollback96.py`, or `collaboration/laptop-coding-cli-terminal-check-v2/`. No push to main, merge, deploy, or secrets.
