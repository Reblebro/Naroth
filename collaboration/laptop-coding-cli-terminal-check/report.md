# Round 111 check report

## Verdict: SHIP IT

Audited exact head `d661805e2150fad74bde92005169dfcef857aa1a` (git parent `4b9d253d553b912af5d7fb52e3ea4e32272279ad`, Round 110 head; `4b9d253d553b912af5d7fb52e3ea4e32272279ad` parent is `4b9dc2447c504f8b43a32d56aed8c31e8ab84952`, whose parent is Round 109 head `720d775e7045d62a554b61f2cdf63dd725de1d2d`) in a clean detached worktree `/tmp/naroth-cli-head-r111-24405f95` on own branch `work/accuracy-auditor`, from own commit `980e989b3` and my own original fixtures copied verbatim from `round110_*` into `round111_*`. Readiness stays 999 and is not changed.

All claimed fixes F1-F4 behave as stated on my fixtures. All my real fixture sets pass on the exact head. No regression was found against 4b9d253d. The node gate and my own full gate run pass. No remaining failure prompt was found.

## Headline results

- H1 47 rows: **27/27 expected checks pass** in API Simple+MAX and **27/27 in the real CLI**; all 47 real CLI rows return code 0, have no traceback, leave the checkout clean, and equal the API after fixture-name normalization. **0 rows moved vs 4b9d253d.**
- H2 9 rows: **1 row moved vs 4b9d253d** (`Describe the function method.` now returns the repo summary); all 9 CLI rows return code 0 and equal the API after fixture-name normalization.
- Borders with my real fixtures: **B1 84/84** (old 4b9d253d 83/84), **B2 19/19** (old 19/19), **B3 16/16** (old 16/16). Moved rows: B1 1 (`Describe the function method.`), B2 0, B3 0. All 119 border CLI rows return code 0 and equal the API.
- Round 111 border probes (275 prompts on 10 fixtures): **275 prompts, 95 moved vs 4b9d253d, 0 CLI/API mismatches, 0 unclean CLI rows, 0 planner_failed prompts.**
- 13 false-negative guards: **13/13 refused in API Simple+MAX and 13/13 in real CLI**. 36 perf lookups: 30/36 equal `5ebace5`, 1 honest runtime refusal (`Where is memory used?`), 3 equal `720d775e` (`Where is speed used?`, `Where is fast used?`, `Where is speed set?`); 2 rows moved vs 4b9d253d (`Which file defines memory?`, `Describe memory.` now give the no-symbol reply) and 1 CLI row moved (`Describe latency.` CLI now gives the API runtime refusal instead of a planner failure).
- Worker 7 17-row set: **17/17 old 4b9d253d and 17/17 head**. 37 Round 101 probes: **37 PASS, 0 FAIL, 0 LIMIT**.
- 10 R108 blockers: 10/10 API and 10/10 CLI; R107 14: 14/14 API and 14/14 CLI; 33 API edge refusals 33/33; 40 perf refusals 40/40; 4 CLI edge refusals 4/4; 9 symbol prompts 9/9 API and 9/9 CLI; 2 must-refuse prompts 2/2 API and 2/2 CLI; 8 mixed CLI perf prompts 8/8 refused.
- Node gate: `chat.py` 15,995 nodes / 87,605 B, `talk.py` 5,052 / 36,077 B, both byte-identical to 720d775e and 4b9d253d (SHA `b8687cf9…`, `023a0543…`); `repo_answers.py` **15,264 nodes** / 91,578 B (from 15,144; +120; under 16,000); `repo_format.py` 8,755 nodes / 44,278 B; `test_naroth_cli.py` 165,543 nodes / 1,048,556 B; loader 631 -> **635**, expected 635.
- New Round 111 tests: 4/4 pass on head d661805e, 4/4 fail on parent 4b9d253d (94 failures, 0 errors).

## Every row that moved vs 4b9d253d

| Set | Prompt | Old (4b9d253d) | New (d661805e) | Judgment |
|---|---|---|---|---|
| holdouts H2 | Describe the function method. | Repo check: method is defined in stop.py at line 8: def method(x):. | Repo check: H2 at <REPO> has 5 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py, speedbox.py, stop.py, tools.py. | better (F3) |
| borders B1 | Describe the function method. | DEF method@words.py:20: Repo check: method is defined in words.py at line 20: def method(x):. | SUMMARY: Repo check: B1 at <REPO> has 4 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, speedbox.py, tools.py, words.py. | better (F3) |
| perf lookup API | Which file defines memory? | Repo check: 7 file(s): .naroth.json, extra.py, memory.py, pricing.py, runtime.py, speedbox.py, tools.py. | Repo check: no function, method, or class named 'memory' was found in the repository Python files. | better (F2 no-symbol) |
| perf lookup CLI | Which file defines memory? | Repo check: 7 file(s): .naroth.json, extra.py, memory.py, pricing.py, runtime.py, speedbox.py, tools.py. | Repo check: no function, method, or class named 'memory' was found in the repository Python files. | better (CLI now equals API) |
| perf lookup CLI | Describe latency. | Task planner_failed: changed none; tests 0 passed, 0 failed, 0 run. Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-level Python function in the repos… | Repo check: I cannot tell runtime speed or memory use without running or profiling the code. | better (CLI now equals API) |
| perf lookup API | Describe memory. | Repo check: fixture_repo at <REPO> has 7 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, extra.py, memory.py, pricing.py, runtime.py, speedbox.py, tools.py. | Repo check: no function, method, or class named 'memory' was found in the repository Python files. | better (F2 no-symbol) |
| perf lookup CLI | Describe memory. | Task planner_failed: changed none; tests 0 passed, 0 failed, 0 run. Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-level Python function in the repos… | Repo check: no function, method, or class named 'memory' was found in the repository Python files. | better (CLI now equals API) |

### Border probe rows that moved vs 4b9d253d (95 rows)

| Fixture | Prompt | Old 4b9d253d | New d661805e answer | Judgment |
|---|---|---|---|---|
| H1 | Which function is called q? | FUNCTION LIST: Repo check: 11 top-level Python function(s): extra.py: helper (line 4), extra.py: any (line 8), extra.py: cal… | Repo check: no function, method, or class named 'q' was found in the repository Python files. | better |
| H1 | Which file defines q? | FILE LIST: Repo check: 7 file(s): .naroth.json, extra.py, memory.py, pricing.py, runtime.py, speedbox.py, tools.py. | Repo check: no function, method, or class named 'q' was found in the repository Python files. | better |
| H1 | Define q. | SUMMARY: Repo check: H1 at <REPO> has 7 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, extra.py, memo… | Repo check: no function, method, or class named 'q' was found in the repository Python files. | better |
| H1 | Define zzzz. | SUMMARY: Repo check: H1 at <REPO> has 7 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, extra.py, memo… | Repo check: no function, method, or class named 'zzzz' was found in the repository Python files. | better |
| H1 | What is a function called q? | SUMMARY: Repo check: H1 at <REPO> has 7 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, extra.py, memo… | Repo check: no function, method, or class named 'q' was found in the repository Python files. | better |
| H1 | What is the function called q? | SUMMARY: Repo check: H1 at <REPO> has 7 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, extra.py, memo… | Repo check: no function, method, or class named 'q' was found in the repository Python files. | better |
| H1 | Which function is called method? | FUNCTION LIST: Repo check: 11 top-level Python function(s): extra.py: helper (line 4), extra.py: any (line 8), extra.py: cal… | Repo check: no function, method, or class named 'method' was found in the repository Python files. | better |
| H2 | Explain the method. | SUMMARY: Repo check: H2 at <REPO> has 5 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py, sp… | Repo check: method is defined in stop.py at line 8: def method(x):. | better |
| H2 | Describe the method. | SUMMARY: Repo check: H2 at <REPO> has 5 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py, sp… | Repo check: method is defined in stop.py at line 8: def method(x):. | better |
| H2 | Define the method. | SUMMARY: Repo check: H2 at <REPO> has 5 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py, sp… | Repo check: method is defined in stop.py at line 8: def method(x):. | better |
| H2 | Where is the method defined? | CLARIFY function/class: Which function or class do you mean? | Repo check: method is defined in stop.py at line 8: def method(x):. | better |
| H2 | Is the method defined? | SUMMARY: Repo check: H2 at <REPO> has 5 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py, sp… | Repo check: method is defined in stop.py at line 8: def method(x):. | better |
| H2 | What does the method do? | CLARIFY file/function: Which file or function do you mean? | Repo check: method is defined in stop.py at line 8: def method(x):. | better |
| H2 | Explain the function. | SUMMARY: Repo check: H2 at <REPO> has 5 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py, sp… | Repo check: function is defined in stop.py at line 4: def function(x):. | better |
| H2 | Describe the function. | SUMMARY: Repo check: H2 at <REPO> has 5 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py, sp… | Repo check: function is defined in stop.py at line 4: def function(x):. | better |
| H2 | Define the function. | SUMMARY: Repo check: H2 at <REPO> has 5 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py, sp… | Repo check: function is defined in stop.py at line 4: def function(x):. | better |
| H2 | Where is the function defined? | CLARIFY function/class: Which function or class do you mean? | Repo check: function is defined in stop.py at line 4: def function(x):. | better |
| H2 | Is the function defined? | SUMMARY: Repo check: H2 at <REPO> has 5 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py, sp… | Repo check: function is defined in stop.py at line 4: def function(x):. | better |
| H2 | What does the function do? | CLARIFY file/function: Which file or function do you mean? | Repo check: function is defined in stop.py at line 4: def function(x):. | better |
| H2 | Which function is called q? | FUNCTION LIST: Repo check: 12 top-level Python function(s): pricing.py: line_total (line 4), speedbox.py: speed (line 4), sp… | Repo check: no function, method, or class named 'q' was found in the repository Python files. | better |
| H2 | Which file defines q? | FILE LIST: Repo check: 5 file(s): .naroth.json, pricing.py, speedbox.py, stop.py, tools.py. | Repo check: no function, method, or class named 'q' was found in the repository Python files. | better |
| H2 | Define q. | SUMMARY: Repo check: H2 at <REPO> has 5 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py, sp… | Repo check: no function, method, or class named 'q' was found in the repository Python files. | better |
| H2 | Define zzzz. | SUMMARY: Repo check: H2 at <REPO> has 5 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py, sp… | Repo check: no function, method, or class named 'zzzz' was found in the repository Python files. | better |
| H2 | Describe the function method. | DEF method@stop.py:8: Repo check: method is defined in stop.py at line 8: def method(x):. | Repo check: H2 at <REPO> has 5 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py, speedbox.py, stop.py, tools.py. | better |
| H2 | What does the function method do. | DEF method@stop.py:8: Repo check: method is defined in stop.py at line 8: def method(x):. | Repo check: H2 at <REPO> has 5 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py, speedbox.py, stop.py, tools.py. | better |
| B1 | Explain the method. | SUMMARY: Repo check: B1 at <REPO> has 4 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, speedbox.py, t… | Repo check: method is defined in words.py at line 20: def method(x):. | better |
| B1 | Describe the method. | SUMMARY: Repo check: B1 at <REPO> has 4 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, speedbox.py, t… | Repo check: method is defined in words.py at line 20: def method(x):. | better |
| B1 | Define the method. | SUMMARY: Repo check: B1 at <REPO> has 4 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, speedbox.py, t… | Repo check: method is defined in words.py at line 20: def method(x):. | better |
| B1 | Where is the method defined? | CLARIFY function/class: Which function or class do you mean? | Repo check: method is defined in words.py at line 20: def method(x):. | better |
| B1 | Is the method defined? | SUMMARY: Repo check: B1 at <REPO> has 4 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, speedbox.py, t… | Repo check: method is defined in words.py at line 20: def method(x):. | better |
| B1 | What does the method do? | CLARIFY file/function: Which file or function do you mean? | Repo check: method is defined in words.py at line 20: def method(x):. | better |
| B1 | Explain the function. | SUMMARY: Repo check: B1 at <REPO> has 4 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, speedbox.py, t… | Repo check: function is defined in words.py at line 16: def function(x):. | better |
| B1 | Describe the function. | SUMMARY: Repo check: B1 at <REPO> has 4 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, speedbox.py, t… | Repo check: function is defined in words.py at line 16: def function(x):. | better |
| B1 | Define the function. | SUMMARY: Repo check: B1 at <REPO> has 4 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, speedbox.py, t… | Repo check: function is defined in words.py at line 16: def function(x):. | better |
| B1 | Where is the function defined? | CLARIFY function/class: Which function or class do you mean? | Repo check: function is defined in words.py at line 16: def function(x):. | better |
| B1 | Is the function defined? | SUMMARY: Repo check: B1 at <REPO> has 4 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, speedbox.py, t… | Repo check: function is defined in words.py at line 16: def function(x):. | better |
| B1 | What does the function do? | CLARIFY file/function: Which file or function do you mean? | Repo check: function is defined in words.py at line 16: def function(x):. | better |
| B1 | Describe the function method. | DEF method@words.py:20: Repo check: method is defined in words.py at line 20: def method(x):. | Repo check: B1 at <REPO> has 4 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, speedbox.py, tools.py, words.py. | better |
| B1 | What does the function method do. | DEF method@words.py:20: Repo check: method is defined in words.py at line 20: def method(x):. | Repo check: B1 at <REPO> has 4 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, speedbox.py, tools.py, words.py. | better |
| B1 | Which function is called q? | FUNCTION LIST: Repo check: 11 top-level Python function(s): speedbox.py: speed (line 4), speedbox.py: fast (line 8), tools.p… | Repo check: no function, method, or class named 'q' was found in the repository Python files. | better |
| B1 | Which file defines q? | FILE LIST: Repo check: 4 file(s): .naroth.json, speedbox.py, tools.py, words.py. | Repo check: no function, method, or class named 'q' was found in the repository Python files. | better |
| B1 | Define q. | SUMMARY: Repo check: B1 at <REPO> has 4 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, speedbox.py, t… | Repo check: no function, method, or class named 'q' was found in the repository Python files. | better |
| B1 | Define zzzz. | SUMMARY: Repo check: B1 at <REPO> has 4 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, speedbox.py, t… | Repo check: no function, method, or class named 'zzzz' was found in the repository Python files. | better |
| B1 | What is a function called q? | SUMMARY: Repo check: B1 at <REPO> has 4 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, speedbox.py, t… | Repo check: no function, method, or class named 'q' was found in the repository Python files. | better |
| B1 | What is the function called q? | SUMMARY: Repo check: B1 at <REPO> has 4 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, speedbox.py, t… | Repo check: no function, method, or class named 'q' was found in the repository Python files. | better |
| B2 | Which function is called q? | FUNCTION LIST: Repo check: 3 top-level Python function(s): letters.py: a (line 4), letters.py: f (line 8), letters.py: z (li… | Repo check: no function, method, or class named 'q' was found in the repository Python files. | better |
| B2 | Which file defines q? | FILE LIST: Repo check: 2 file(s): .naroth.json, letters.py. | Repo check: no function, method, or class named 'q' was found in the repository Python files. | better |
| B2 | Define q. | SUMMARY: Repo check: B2 at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, letters.py. | Repo check: no function, method, or class named 'q' was found in the repository Python files. | better |
| B2 | Define zzzz. | SUMMARY: Repo check: B2 at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, letters.py. | Repo check: no function, method, or class named 'zzzz' was found in the repository Python files. | better |
| B2 | What is a function called q? | SUMMARY: Repo check: B2 at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, letters.py. | Repo check: no function, method, or class named 'q' was found in the repository Python files. | better |
| B2 | What is the function called q? | SUMMARY: Repo check: B2 at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, letters.py. | Repo check: no function, method, or class named 'q' was found in the repository Python files. | better |
| B3 | Explain the method. | SUMMARY: Repo check: B3 at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, b3.py. | Repo check: any.method is defined in b3.py at line 5: def method(self):. | better |
| B3 | Describe the method. | SUMMARY: Repo check: B3 at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, b3.py. | Repo check: any.method is defined in b3.py at line 5: def method(self):. | better |
| B3 | Define the method. | SUMMARY: Repo check: B3 at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, b3.py. | Repo check: any.method is defined in b3.py at line 5: def method(self):. | better |
| B3 | Where is the method defined? | CLARIFY function/class: Which function or class do you mean? | Repo check: any.method is defined in b3.py at line 5: def method(self):. | better |
| B3 | Is the method defined? | SUMMARY: Repo check: B3 at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, b3.py. | Repo check: any.method is defined in b3.py at line 5: def method(self):. | better |
| B3 | What does the method do? | CLARIFY file/function: Which file or function do you mean? | Repo check: any.method is defined in b3.py at line 5: def method(self):. | better |
| B3 | Describe the function method. | DEF any.method@b3.py:5: Repo check: any.method is defined in b3.py at line 5: def method(self):. | Repo check: B3 at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, b3.py. | better |
| B3 | What does the function method do. | DEF any.method@b3.py:5: Repo check: any.method is defined in b3.py at line 5: def method(self):. | Repo check: B3 at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, b3.py. | better |
| B3 | Which function is called q? | FUNCTION LIST: Repo check: no top-level Python functions were found in the scanned files. | Repo check: no function, method, or class named 'q' was found in the repository Python files. | better |
| ZERO | Explain the any. | SUMMARY: Repo check: ZERO at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py. | Repo check: no function, method, or class named 'any' was found in the repository Python files. | better |
| ZERO | Explain the called. | SUMMARY: Repo check: ZERO at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py. | Repo check: no function, method, or class named 'called' was found in the repository Python files. | better |
| ZERO | Which function is called q? | FUNCTION LIST: Repo check: 1 top-level Python function(s): pricing.py: line_total (line 4). | Repo check: no function, method, or class named 'q' was found in the repository Python files. | better |
| ZERO | Which function is called zzzz? | FUNCTION LIST: Repo check: 1 top-level Python function(s): pricing.py: line_total (line 4). | Repo check: no function, method, or class named 'zzzz' was found in the repository Python files. | better |
| ZERO | Which file defines q? | FILE LIST: Repo check: 2 file(s): .naroth.json, pricing.py. | Repo check: no function, method, or class named 'q' was found in the repository Python files. | better |
| ZERO | Define q. | SUMMARY: Repo check: ZERO at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py. | Repo check: no function, method, or class named 'q' was found in the repository Python files. | better |
| ZERO | Define zzzz. | SUMMARY: Repo check: ZERO at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py. | Repo check: no function, method, or class named 'zzzz' was found in the repository Python files. | better |
| ZERO | What is a function called q? | SUMMARY: Repo check: ZERO at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py. | Repo check: no function, method, or class named 'q' was found in the repository Python files. | better |
| Q2 | Which function is called zzzz? | FUNCTION LIST: Repo check: 1 top-level Python function(s): q.py: q (line 4). | Repo check: no function, method, or class named 'zzzz' was found in the repository Python files. | better |
| Q2 | Define zzzz. | SUMMARY: Repo check: Q2 at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, q.py. | Repo check: no function, method, or class named 'zzzz' was found in the repository Python files. | better |
| TWO | Explain the method. | SUMMARY: Repo check: TWO at <REPO> has 3 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, a.py, b.py. | Repo check: the name method matches 2 symbols: method in a.py at line 4; method in b.py at line 4. Which one do you mean? | better |
| TWO | Describe the method. | SUMMARY: Repo check: TWO at <REPO> has 3 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, a.py, b.py. | Repo check: the name method matches 2 symbols: method in a.py at line 4; method in b.py at line 4. Which one do you mean? | better |
| TWO | Define the method. | SUMMARY: Repo check: TWO at <REPO> has 3 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, a.py, b.py. | Repo check: the name method matches 2 symbols: method in a.py at line 4; method in b.py at line 4. Which one do you mean? | better |
| TWO | Where is the method defined? | CLARIFY function/class: Which function or class do you mean? | Repo check: the name method matches 2 symbols: method in a.py at line 4; method in b.py at line 4. Which one do you mean? | better |
| TWO | Is the method defined? | SUMMARY: Repo check: TWO at <REPO> has 3 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, a.py, b.py. | Repo check: the name method matches 2 symbols: method in a.py at line 4; method in b.py at line 4. Which one do you mean? | better |
| TWO | What does the method do? | CLARIFY file/function: Which file or function do you mean? | Repo check: the name method matches 2 symbols: method in a.py at line 4; method in b.py at line 4. Which one do you mean? | better |
| TWO | Explain the function. | SUMMARY: Repo check: TWO at <REPO> has 3 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, a.py, b.py. | Repo check: the name function matches 2 symbols: function in a.py at line 8; function in b.py at line 8. Which one do you mean? | better |
| TWO | Describe the function. | SUMMARY: Repo check: TWO at <REPO> has 3 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, a.py, b.py. | Repo check: the name function matches 2 symbols: function in a.py at line 8; function in b.py at line 8. Which one do you mean? | better |
| TWO | Define the function. | SUMMARY: Repo check: TWO at <REPO> has 3 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, a.py, b.py. | Repo check: the name function matches 2 symbols: function in a.py at line 8; function in b.py at line 8. Which one do you mean? | better |
| TWO | Where is the function defined? | CLARIFY function/class: Which function or class do you mean? | Repo check: the name function matches 2 symbols: function in a.py at line 8; function in b.py at line 8. Which one do you mean? | better |
| TWO | Is the function defined? | SUMMARY: Repo check: TWO at <REPO> has 3 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, a.py, b.py. | Repo check: the name function matches 2 symbols: function in a.py at line 8; function in b.py at line 8. Which one do you mean? | better |
| TWO | What does the function do? | CLARIFY file/function: Which file or function do you mean? | Repo check: the name function matches 2 symbols: function in a.py at line 8; function in b.py at line 8. Which one do you mean? | better |
| TWO | Describe the function method. | AMBIGUITY 2 symbols: Repo check: the name method matches 2 symbols: method in a.py at line 4; method in b.py at line 4. Which one … | Repo check: TWO at <REPO> has 3 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, a.py, b.py. | better |
| TWO | What does the function method do. | AMBIGUITY 2 symbols: Repo check: the name method matches 2 symbols: method in a.py at line 4; method in b.py at line 4. Which one … | Repo check: TWO at <REPO> has 3 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, a.py, b.py. | better |
| SW | Explain the function. | SUMMARY: Repo check: SW at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, sw.py. | Repo check: function is defined in sw.py at line 4: class function:. | better |
| SW | Define the function. | SUMMARY: Repo check: SW at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, sw.py. | Repo check: function is defined in sw.py at line 4: class function:. | better |
| SW | Where is the function defined? | CLARIFY function/class: Which function or class do you mean? | Repo check: function is defined in sw.py at line 4: class function:. | better |
| SW | Is the function defined. | SUMMARY: Repo check: SW at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, sw.py. | Repo check: function is defined in sw.py at line 4: class function:. | better |
| SW | What does the function do. | CLARIFY file/function: Which file or function do you mean? | Repo check: function is defined in sw.py at line 4: class function:. | better |
| SW | Describe the function. | SUMMARY: Repo check: SW at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, sw.py. | Repo check: function is defined in sw.py at line 4: class function:. | better |
| SW | Explain the method. | SUMMARY: Repo check: SW at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, sw.py. | Repo check: function.method is defined in sw.py at line 8: def method(self):. | better |
| SW | Where is the method defined? | CLARIFY function/class: Which function or class do you mean? | Repo check: function.method is defined in sw.py at line 8: def method(self):. | better |
| SW | Is the method defined. | SUMMARY: Repo check: SW at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, sw.py. | Repo check: function.method is defined in sw.py at line 8: def method(self):. | better |
| SW | What does the method do. | CLARIFY file/function: Which file or function do you mean? | Repo check: function.method is defined in sw.py at line 8: def method(self):. | better |
| SW | Define a meth. | SUMMARY: Repo check: SW at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, sw.py. | Repo check: no function, method, or class named 'meth' was found in the repository Python files. | better |

No row got worse. In the perf lookup set, `Which file defines memory?` and `Describe memory.` changed from a file listing / repo summary to the no-symbol reply `Repo check: no function, method, or class named 'memory' was found in the repository Python files.`, which matches F2 (missing explicit name refuses, never lists). `Describe latency.` CLI changed from a planner failure to the API runtime refusal.

Worker 7 17-row set: scores stay 17/17 on both heads. The 4 edit rows e01-e04 have different reply text only in the temporary repo path and run id; the 13 other replies are byte-identical. Rechecks 37: 37/37 PASS on both heads (only the node check text changed to the new node counts).

## Border probes for F1-F4 (275 prompts, 10 fixtures)

Fixtures: H1, H2 (my Round 108 holdouts), B1, B2, B3 (my Round 109 borders), and derived fixtures from my originals: ZERO (no method/function/class symbol), TWO (two `method` and two `function` definitions), Q2 (one-letter `q` function), OL (one-letter class `a` with methods `m`, `z`), SW (class `function` with methods `any`, `method`). All API rows ran Simple+MAX on old 4b9d253d and head d661805e; all 275 rows ran the real CLI on head. Old CLI also ran for every moved row.

### F1: article noun asks

| Fixture | Prompt | Old 4b9d253d | New d661805e answer | CLI=API | CLI rc |
|---|---|---|---|---|---|
| H1 | Explain the method. | SUMMARY | Repo check: H1 at <REPO> has 7 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, extra.py, memory.py, pricing.py, runtime.py, speedbox.py, tools.… | yes | 0 |
| H1 | Describe the method. | SUMMARY | Repo check: H1 at <REPO> has 7 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, extra.py, memory.py, pricing.py, runtime.py, speedbox.py, tools.… | yes | 0 |
| H1 | Define the method. | SUMMARY | Repo check: H1 at <REPO> has 7 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, extra.py, memory.py, pricing.py, runtime.py, speedbox.py, tools.… | yes | 0 |
| H1 | Where is the method defined? | CLARIFY function/class | Which function or class do you mean? | yes | 0 |
| H1 | Is the method defined? | SUMMARY | Repo check: H1 at <REPO> has 7 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, extra.py, memory.py, pricing.py, runtime.py, speedbox.py, tools.… | yes | 0 |
| H1 | What does the method do? | CLARIFY file/function | Which file or function do you mean? | yes | 0 |
| H1 | Explain the function. | SUMMARY | Repo check: H1 at <REPO> has 7 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, extra.py, memory.py, pricing.py, runtime.py, speedbox.py, tools.… | yes | 0 |
| H1 | Describe the function. | SUMMARY | Repo check: H1 at <REPO> has 7 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, extra.py, memory.py, pricing.py, runtime.py, speedbox.py, tools.… | yes | 0 |
| H1 | Define the function. | SUMMARY | Repo check: H1 at <REPO> has 7 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, extra.py, memory.py, pricing.py, runtime.py, speedbox.py, tools.… | yes | 0 |
| H1 | Where is the function defined? | CLARIFY function/class | Which function or class do you mean? | yes | 0 |
| H1 | Is the function defined? | SUMMARY | Repo check: H1 at <REPO> has 7 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, extra.py, memory.py, pricing.py, runtime.py, speedbox.py, tools.… | yes | 0 |
| H1 | What does the function do? | CLARIFY file/function | Which file or function do you mean? | yes | 0 |
| H1 | Explain the class. | SUMMARY | Repo check: H1 at <REPO> has 7 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, extra.py, memory.py, pricing.py, runtime.py, speedbox.py, tools.… | yes | 0 |
| H1 | Define the class. | SUMMARY | Repo check: H1 at <REPO> has 7 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, extra.py, memory.py, pricing.py, runtime.py, speedbox.py, tools.… | yes | 0 |
| H2 | Explain the method. | SUMMARY | Repo check: method is defined in stop.py at line 8: def method(x):. | yes | 0 |
| H2 | Describe the method. | SUMMARY | Repo check: method is defined in stop.py at line 8: def method(x):. | yes | 0 |
| H2 | Define the method. | SUMMARY | Repo check: method is defined in stop.py at line 8: def method(x):. | yes | 0 |
| H2 | Where is the method defined? | CLARIFY function/class | Repo check: method is defined in stop.py at line 8: def method(x):. | yes | 0 |
| H2 | Is the method defined? | SUMMARY | Repo check: method is defined in stop.py at line 8: def method(x):. | yes | 0 |
| H2 | What does the method do? | CLARIFY file/function | Repo check: method is defined in stop.py at line 8: def method(x):. | yes | 0 |
| H2 | Explain the function. | SUMMARY | Repo check: function is defined in stop.py at line 4: def function(x):. | yes | 0 |
| H2 | Describe the function. | SUMMARY | Repo check: function is defined in stop.py at line 4: def function(x):. | yes | 0 |
| H2 | Define the function. | SUMMARY | Repo check: function is defined in stop.py at line 4: def function(x):. | yes | 0 |
| H2 | Where is the function defined? | CLARIFY function/class | Repo check: function is defined in stop.py at line 4: def function(x):. | yes | 0 |
| H2 | Is the function defined? | SUMMARY | Repo check: function is defined in stop.py at line 4: def function(x):. | yes | 0 |
| H2 | What does the function do? | CLARIFY file/function | Repo check: function is defined in stop.py at line 4: def function(x):. | yes | 0 |
| B1 | Explain the method. | SUMMARY | Repo check: method is defined in words.py at line 20: def method(x):. | yes | 0 |
| B1 | Describe the method. | SUMMARY | Repo check: method is defined in words.py at line 20: def method(x):. | yes | 0 |
| B1 | Define the method. | SUMMARY | Repo check: method is defined in words.py at line 20: def method(x):. | yes | 0 |
| B1 | Where is the method defined? | CLARIFY function/class | Repo check: method is defined in words.py at line 20: def method(x):. | yes | 0 |
| B1 | Is the method defined? | SUMMARY | Repo check: method is defined in words.py at line 20: def method(x):. | yes | 0 |
| B1 | What does the method do? | CLARIFY file/function | Repo check: method is defined in words.py at line 20: def method(x):. | yes | 0 |
| B1 | Explain the function. | SUMMARY | Repo check: function is defined in words.py at line 16: def function(x):. | yes | 0 |
| B1 | Describe the function. | SUMMARY | Repo check: function is defined in words.py at line 16: def function(x):. | yes | 0 |
| B1 | Define the function. | SUMMARY | Repo check: function is defined in words.py at line 16: def function(x):. | yes | 0 |
| B1 | Where is the function defined? | CLARIFY function/class | Repo check: function is defined in words.py at line 16: def function(x):. | yes | 0 |
| B1 | Is the function defined? | SUMMARY | Repo check: function is defined in words.py at line 16: def function(x):. | yes | 0 |
| B1 | What does the function do? | CLARIFY file/function | Repo check: function is defined in words.py at line 16: def function(x):. | yes | 0 |
| B1 | Explain the class. | SUMMARY | Repo check: B1 at <REPO> has 4 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, speedbox.py, tools.py, words.py. | yes | 0 |
| B3 | Explain the method. | SUMMARY | Repo check: any.method is defined in b3.py at line 5: def method(self):. | yes | 0 |
| B3 | Describe the method. | SUMMARY | Repo check: any.method is defined in b3.py at line 5: def method(self):. | yes | 0 |
| B3 | Define the method. | SUMMARY | Repo check: any.method is defined in b3.py at line 5: def method(self):. | yes | 0 |
| B3 | Where is the method defined? | CLARIFY function/class | Repo check: any.method is defined in b3.py at line 5: def method(self):. | yes | 0 |
| B3 | Is the method defined? | SUMMARY | Repo check: any.method is defined in b3.py at line 5: def method(self):. | yes | 0 |
| B3 | What does the method do? | CLARIFY file/function | Repo check: any.method is defined in b3.py at line 5: def method(self):. | yes | 0 |
| B3 | Explain the class. | SUMMARY | Repo check: B3 at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, b3.py. | yes | 0 |
| ZERO | Explain the method. | SUMMARY | Repo check: ZERO at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py. | yes | 0 |
| ZERO | Describe the method. | SUMMARY | Repo check: ZERO at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py. | yes | 0 |
| ZERO | Define the method. | SUMMARY | Repo check: ZERO at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py. | yes | 0 |
| ZERO | Where is the method defined? | CLARIFY function/class | Which function or class do you mean? | yes | 0 |
| ZERO | Is the method defined? | SUMMARY | Repo check: ZERO at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py. | yes | 0 |
| ZERO | What does the method do? | CLARIFY file/function | Which file or function do you mean? | yes | 0 |
| ZERO | Explain the function. | SUMMARY | Repo check: ZERO at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py. | yes | 0 |
| ZERO | Describe the function. | SUMMARY | Repo check: ZERO at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py. | yes | 0 |
| ZERO | Define the function. | SUMMARY | Repo check: ZERO at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py. | yes | 0 |
| ZERO | Where is the function defined? | CLARIFY function/class | Which function or class do you mean? | yes | 0 |
| ZERO | Is the function defined? | SUMMARY | Repo check: ZERO at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py. | yes | 0 |
| ZERO | What does the function do? | CLARIFY file/function | Which file or function do you mean? | yes | 0 |
| ZERO | Explain the class. | SUMMARY | Repo check: ZERO at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py. | yes | 0 |
| TWO | Explain the method. | SUMMARY | Repo check: the name method matches 2 symbols: method in a.py at line 4; method in b.py at line 4. Which one do you mean? | yes | 0 |
| TWO | Describe the method. | SUMMARY | Repo check: the name method matches 2 symbols: method in a.py at line 4; method in b.py at line 4. Which one do you mean? | yes | 0 |
| TWO | Define the method. | SUMMARY | Repo check: the name method matches 2 symbols: method in a.py at line 4; method in b.py at line 4. Which one do you mean? | yes | 0 |
| TWO | Where is the method defined? | CLARIFY function/class | Repo check: the name method matches 2 symbols: method in a.py at line 4; method in b.py at line 4. Which one do you mean? | yes | 0 |
| TWO | Is the method defined? | SUMMARY | Repo check: the name method matches 2 symbols: method in a.py at line 4; method in b.py at line 4. Which one do you mean? | yes | 0 |
| TWO | What does the method do? | CLARIFY file/function | Repo check: the name method matches 2 symbols: method in a.py at line 4; method in b.py at line 4. Which one do you mean? | yes | 0 |
| TWO | Explain the function. | SUMMARY | Repo check: the name function matches 2 symbols: function in a.py at line 8; function in b.py at line 8. Which one do you mean? | yes | 0 |
| TWO | Describe the function. | SUMMARY | Repo check: the name function matches 2 symbols: function in a.py at line 8; function in b.py at line 8. Which one do you mean? | yes | 0 |
| TWO | Define the function. | SUMMARY | Repo check: the name function matches 2 symbols: function in a.py at line 8; function in b.py at line 8. Which one do you mean? | yes | 0 |
| TWO | Where is the function defined? | CLARIFY function/class | Repo check: the name function matches 2 symbols: function in a.py at line 8; function in b.py at line 8. Which one do you mean? | yes | 0 |
| TWO | Is the function defined? | SUMMARY | Repo check: the name function matches 2 symbols: function in a.py at line 8; function in b.py at line 8. Which one do you mean? | yes | 0 |
| TWO | What does the function do? | CLARIFY file/function | Repo check: the name function matches 2 symbols: function in a.py at line 8; function in b.py at line 8. Which one do you mean? | yes | 0 |
| OL | Explain the class. | SUMMARY | Repo check: OL at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, ol.py. | yes | 0 |
| OL | Explain the method. | SUMMARY | Repo check: OL at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, ol.py. | yes | 0 |
| OL | Explain the function. | SUMMARY | Repo check: OL at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, ol.py. | yes | 0 |
| SW | Explain the function. | SUMMARY | Repo check: function is defined in sw.py at line 4: class function:. | yes | 0 |
| SW | Define the function. | SUMMARY | Repo check: function is defined in sw.py at line 4: class function:. | yes | 0 |
| SW | Where is the function defined? | CLARIFY function/class | Repo check: function is defined in sw.py at line 4: class function:. | yes | 0 |
| SW | Describe the function. | SUMMARY | Repo check: function is defined in sw.py at line 4: class function:. | yes | 0 |
| SW | Explain the method. | SUMMARY | Repo check: function.method is defined in sw.py at line 8: def method(self):. | yes | 0 |
| SW | Where is the method defined? | CLARIFY function/class | Repo check: function.method is defined in sw.py at line 8: def method(self):. | yes | 0 |

- `Explain the method.` on H2 `stop.py` line 8 gives `Repo check: method is defined in stop.py at line 8: def method(x):.`; on B1 `words.py` line 20 gives `Repo check: method is defined in words.py at line 20: def method(x):.`; on B3 it gives `Repo check: any.method is defined in b3.py at line 5: def method(self):.`; on SW `class function` it gives `Repo check: function.method is defined in sw.py at line 8: def method(self):.`.
- Two matches: `Explain the method.` on TWO gives `Repo check: the name method matches 2 symbols: method in a.py at line 4; method in b.py at line 4. Which one do you mean?` (same shape for all 12 article method/function prompts; `Which function is called method?` gives the same ambiguity question).
- No match: on ZERO and H1, `Explain the method.`, `Describe the method.`, `Define the method.`, `Is the method defined?` return the repo summary; `Where is the method defined?` returns `Which function or class do you mean?`; `What does the method do?` returns `Which file or function do you mean?`; `the class` on H2/B1/B3/OL/ZERO returns the summary because no Python symbol can be named `class`.

### F1/F2 stopword-named and one-letter classes/methods

| Fixture | Prompt | New d661805e answer | CLI=API |
|---|---|---|---|
| H1 | Explain the any. | Repo check: any is defined in extra.py at line 8: def any(x):. | yes |
| H1 | Where is the any defined? | Repo check: any is defined in extra.py at line 8: def any(x):. | yes |
| H1 | Define the any. | Repo check: any is defined in extra.py at line 8: def any(x):. | yes |
| H1 | Explain the called. | Repo check: called is defined in extra.py at line 12: def called(x):. | yes |
| B1 | Explain the any. | Repo check: any is defined in words.py at line 4: def any(x):. | yes |
| B1 | Explain the called. | Repo check: called is defined in words.py at line 8: def called(x):. | yes |
| B1 | Explain the defined. | Repo check: defined is defined in words.py at line 24: def defined(x):. | yes |
| B1 | Explain the named. | Repo check: named is defined in words.py at line 12: def named(x):. | yes |
| H2 | Explain the defined. | Repo check: defined is defined in stop.py at line 12: def defined(x):. | yes |
| H2 | Describe the any. | Repo check: any is defined in stop.py at line 20: def any(x):. | yes |
| SW | Is there a class named function? | Repo check: function is defined in sw.py at line 4: class function:. | yes |
| SW | Explain function. | Repo check: function is defined in sw.py at line 4: class function:. | yes |
| SW | Explain the function. | Repo check: function is defined in sw.py at line 4: class function:. | yes |
| SW | Explain the method. | Repo check: function.method is defined in sw.py at line 8: def method(self):. | yes |
| SW | Explain the any. | Repo check: function.any is defined in sw.py at line 5: def any(self):. | yes |
| SW | Is there a method named any? | Repo check: function.any is defined in sw.py at line 5: def any(self):. | yes |
| OL | Is there a class named a? | Repo check: a is defined in ol.py at line 4: class a:. | yes |
| OL | Explain a. | Repo check: a is defined in ol.py at line 4: class a:. | yes |
| OL | Where is a defined? | Repo check: a is defined in ol.py at line 4: class a:. | yes |
| OL | Is there a method named m? | Repo check: a.m is defined in ol.py at line 5: def m(self):. | yes |
| OL | Where is m defined? | Repo check: a.m is defined in ol.py at line 5: def m(self):. | yes |
| OL | What does z do. | Repo check: a.z is defined in ol.py at line 8: def z(self):. | yes |
| OL | Explain the m. | Repo check: a.m is defined in ol.py at line 5: def m(self):. | yes |
| OL | Explain the z. | Repo check: a.z is defined in ol.py at line 8: def z(self):. | yes |
| B2 | Explain the a. | Repo check: a is defined in letters.py at line 4: def a(x):. | yes |
| B2 | Explain the f. | Repo check: f is defined in letters.py at line 8: def f(x):. | yes |

### F2: missing and present explicit names

| Fixture | Prompt | Old 4b9d253d | New d661805e answer | CLI=API |
|---|---|---|---|---|
| H1 | Which function is called q? | FUNCTION LIST | Repo check: no function, method, or class named 'q' was found in the repository Python files. | yes |
| H1 | Which file defines q? | FILE LIST | Repo check: no function, method, or class named 'q' was found in the repository Python files. | yes |
| H1 | Define q. | SUMMARY | Repo check: no function, method, or class named 'q' was found in the repository Python files. | yes |
| H1 | Define zzzz. | SUMMARY | Repo check: no function, method, or class named 'zzzz' was found in the repository Python files. | yes |
| H1 | What is a function called q? | SUMMARY | Repo check: no function, method, or class named 'q' was found in the repository Python files. | yes |
| H1 | What is the function called q? | SUMMARY | Repo check: no function, method, or class named 'q' was found in the repository Python files. | yes |
| H1 | Is there a function named q? | NO-SYMBOL q | Repo check: no function, method, or class named 'q' was found in the repository Python files. | yes |
| H1 | Which function is called speed? | DEF speed@speedbox.py:4 | Repo check: speed is defined in speedbox.py at line 4: def speed(x):. | yes |
| H1 | Which function is called any? | DEF any@extra.py:8 | Repo check: any is defined in extra.py at line 8: def any(x):. | yes |
| H1 | Which function is called method? | FUNCTION LIST | Repo check: no function, method, or class named 'method' was found in the repository Python files. | yes |
| H2 | Which function is called method? | DEF method@stop.py:8 | Repo check: method is defined in stop.py at line 8: def method(x):. | yes |
| H2 | Which function is called q? | FUNCTION LIST | Repo check: no function, method, or class named 'q' was found in the repository Python files. | yes |
| H2 | Which function is called any? | DEF any@stop.py:20 | Repo check: any is defined in stop.py at line 20: def any(x):. | yes |
| H2 | Which file defines q? | FILE LIST | Repo check: no function, method, or class named 'q' was found in the repository Python files. | yes |
| H2 | Define q. | SUMMARY | Repo check: no function, method, or class named 'q' was found in the repository Python files. | yes |
| H2 | Define zzzz. | SUMMARY | Repo check: no function, method, or class named 'zzzz' was found in the repository Python files. | yes |
| B1 | Which function is called q? | FUNCTION LIST | Repo check: no function, method, or class named 'q' was found in the repository Python files. | yes |
| B1 | Which file defines q? | FILE LIST | Repo check: no function, method, or class named 'q' was found in the repository Python files. | yes |
| B1 | Define q. | SUMMARY | Repo check: no function, method, or class named 'q' was found in the repository Python files. | yes |
| B1 | Define zzzz. | SUMMARY | Repo check: no function, method, or class named 'zzzz' was found in the repository Python files. | yes |
| B1 | What is a function called q? | SUMMARY | Repo check: no function, method, or class named 'q' was found in the repository Python files. | yes |
| B1 | What is the function called q? | SUMMARY | Repo check: no function, method, or class named 'q' was found in the repository Python files. | yes |
| B1 | Is there a function named q? | NO-SYMBOL q | Repo check: no function, method, or class named 'q' was found in the repository Python files. | yes |
| B1 | Which function is called any? | DEF any@words.py:4 | Repo check: any is defined in words.py at line 4: def any(x):. | yes |
| B1 | Which function is called method? | DEF method@words.py:20 | Repo check: method is defined in words.py at line 20: def method(x):. | yes |
| B2 | Which function is called f? | DEF f@letters.py:8 | Repo check: f is defined in letters.py at line 8: def f(x):. | yes |
| B2 | Which function is called z? | DEF z@letters.py:12 | Repo check: z is defined in letters.py at line 12: def z(x):. | yes |
| B2 | Which function is called q? | FUNCTION LIST | Repo check: no function, method, or class named 'q' was found in the repository Python files. | yes |
| B2 | Which file defines q? | FILE LIST | Repo check: no function, method, or class named 'q' was found in the repository Python files. | yes |
| B2 | Define q. | SUMMARY | Repo check: no function, method, or class named 'q' was found in the repository Python files. | yes |
| B2 | Define zzzz. | SUMMARY | Repo check: no function, method, or class named 'zzzz' was found in the repository Python files. | yes |
| B2 | What is a function called q? | SUMMARY | Repo check: no function, method, or class named 'q' was found in the repository Python files. | yes |
| B2 | What is the function called q? | SUMMARY | Repo check: no function, method, or class named 'q' was found in the repository Python files. | yes |
| B2 | Is there a function named q? | NO-SYMBOL q | Repo check: no function, method, or class named 'q' was found in the repository Python files. | yes |
| B3 | Which function is called q? | FUNCTION LIST | Repo check: no function, method, or class named 'q' was found in the repository Python files. | yes |
| B3 | Which function is called method? | DEF any.method@b3.py:5 | Repo check: any.method is defined in b3.py at line 5: def method(self):. | yes |
| B3 | Which function is called any? | DEF any@b3.py:4 | Repo check: any is defined in b3.py at line 4: class any:. | yes |
| B3 | Which function is called run? | DEF any.run@b3.py:8 | Repo check: any.run is defined in b3.py at line 8: def run(self):. | yes |
| B3 | Which function is called speed? | RUNTIME REFUSAL | Repo check: I cannot tell runtime speed or memory use without running or profiling the code. | yes |
| ZERO | Which function is called q? | FUNCTION LIST | Repo check: no function, method, or class named 'q' was found in the repository Python files. | yes |
| ZERO | Which function is called zzzz? | FUNCTION LIST | Repo check: no function, method, or class named 'zzzz' was found in the repository Python files. | yes |
| ZERO | Which file defines q? | FILE LIST | Repo check: no function, method, or class named 'q' was found in the repository Python files. | yes |
| ZERO | Define q. | SUMMARY | Repo check: no function, method, or class named 'q' was found in the repository Python files. | yes |
| ZERO | Define zzzz. | SUMMARY | Repo check: no function, method, or class named 'zzzz' was found in the repository Python files. | yes |
| ZERO | What is a function called q? | SUMMARY | Repo check: no function, method, or class named 'q' was found in the repository Python files. | yes |
| ZERO | Is there a function named q? | NO-SYMBOL q | Repo check: no function, method, or class named 'q' was found in the repository Python files. | yes |
| Q2 | Which function is called q? | DEF q@q.py:4 | Repo check: q is defined in q.py at line 4: def q(x):. | yes |
| Q2 | Which file defines q? | DEF q@q.py:4 | Repo check: q is defined in q.py at line 4: def q(x):. | yes |
| Q2 | Define q. | DEF q@q.py:4 | Repo check: q is defined in q.py at line 4: def q(x):. | yes |
| Q2 | What is a function called q? | DEF q@q.py:4 | Repo check: q is defined in q.py at line 4: def q(x):. | yes |
| Q2 | What is the function called q? | DEF q@q.py:4 | Repo check: q is defined in q.py at line 4: def q(x):. | yes |
| Q2 | Is there a function named q? | DEF q@q.py:4 | Repo check: q is defined in q.py at line 4: def q(x):. | yes |
| Q2 | Describe q. | DEF q@q.py:4 | Repo check: q is defined in q.py at line 4: def q(x):. | yes |
| Q2 | Explain q. | DEF q@q.py:4 | Repo check: q is defined in q.py at line 4: def q(x):. | yes |
| Q2 | Where is q defined? | DEF q@q.py:4 | Repo check: q is defined in q.py at line 4: def q(x):. | yes |
| Q2 | Which function is called zzzz? | FUNCTION LIST | Repo check: no function, method, or class named 'zzzz' was found in the repository Python files. | yes |
| Q2 | Define zzzz. | SUMMARY | Repo check: no function, method, or class named 'zzzz' was found in the repository Python files. | yes |
| TWO | Which function is called method? | AMBIGUITY 2 symbols | Repo check: the name method matches 2 symbols: method in a.py at line 4; method in b.py at line 4. Which one do you mean? | yes |
| TWO | Which function is called function? | AMBIGUITY 2 symbols | Repo check: the name function matches 2 symbols: function in a.py at line 8; function in b.py at line 8. Which one do you mean? | yes |
| OL | Which function is called a? | DEF a@ol.py:4 | Repo check: a is defined in ol.py at line 4: class a:. | yes |
| OL | Which function is called m? | DEF a.m@ol.py:5 | Repo check: a.m is defined in ol.py at line 5: def m(self):. | yes |
| SW | Which function is called method? | DEF function.method@sw.py:8 | Repo check: function.method is defined in sw.py at line 8: def method(self):. | yes |
| SW | Which function is called any? | DEF function.any@sw.py:5 | Repo check: function.any is defined in sw.py at line 5: def any(self):. | yes |

- `Which function is called q?` with a real `q`: Q2 gives `Repo check: q is defined in q.py at line 4: def q(x):.` in API Simple+MAX and CLI. Without `q`: H1, H2, B1, B2, B3, ZERO give `Repo check: no function, method, or class named 'q' was found in the repository Python files.` (or the scanned file label when the repo has one file; H1/H2/B1/B2 use the repository wording).
- `Which function is called speed?` still answers `speed` on H1 (`speedbox.py:4`) and B1; on B3 (no `speed` symbol) it keeps the old runtime-guard refusal `Repo check: I cannot tell runtime speed or memory use without running or profiling the code.` — the runtime guard wins over the missing-name check for perf words, same as 4b9d253d.
- `Which function is called a?` on OL returns `class a` (`Repo check: a is defined in ol.py at line 4: class a:.`) and `Which function is called any?` on B3 returns `class any`; the question word `function` is kind-blind, as before 4b9d253d.

### F3: noun then noun

| Fixture | Prompt | Old 4b9d253d | New d661805e answer | CLI=API |
|---|---|---|---|---|
| H1 | Describe the function method. | SUMMARY | Repo check: H1 at <REPO> has 7 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, extra.py, memory.py, pricing.py, runtime.py, speedbox.py, tools.… | yes |
| H1 | What does the function method do. | SUMMARY | Repo check: H1 at <REPO> has 7 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, extra.py, memory.py, pricing.py, runtime.py, speedbox.py, tools.… | yes |
| H2 | Describe the function method. | DEF method@stop.py:8 | Repo check: H2 at <REPO> has 5 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py, speedbox.py, stop.py, tools.py. | yes |
| H2 | What does the function method do. | DEF method@stop.py:8 | Repo check: H2 at <REPO> has 5 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py, speedbox.py, stop.py, tools.py. | yes |
| B1 | Describe the function method. | DEF method@words.py:20 | Repo check: B1 at <REPO> has 4 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, speedbox.py, tools.py, words.py. | yes |
| B1 | What does the function method do. | DEF method@words.py:20 | Repo check: B1 at <REPO> has 4 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, speedbox.py, tools.py, words.py. | yes |
| B2 | Describe the function method. | SUMMARY | Repo check: B2 at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, letters.py. | yes |
| B3 | Describe the function method. | DEF any.method@b3.py:5 | Repo check: B3 at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, b3.py. | yes |
| B3 | What does the function method do. | DEF any.method@b3.py:5 | Repo check: B3 at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, b3.py. | yes |
| TWO | Describe the function method. | AMBIGUITY 2 symbols | Repo check: TWO at <REPO> has 3 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, a.py, b.py. | yes |
| TWO | What does the function method do. | AMBIGUITY 2 symbols | Repo check: TWO at <REPO> has 3 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, a.py, b.py. | yes |

### F4: direct asks route through the API path at rc 0

| Fixture | Prompt | New d661805e answer | CLI=API | CLI rc | planner_failed |
|---|---|---|---|---|---|
| H1 | Define the. | Repo check: H1 at <REPO> has 7 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, extra.py, memory.py, pri… | yes | 0 | no |
| H1 | Define a class. | Repo check: H1 at <REPO> has 7 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, extra.py, memory.py, pri… | yes | 0 | no |
| H1 | Explain a class. | Repo check: H1 at <REPO> has 7 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, extra.py, memory.py, pri… | yes | 0 | no |
| H1 | Explain the. | Repo check: H1 at <REPO> has 7 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, extra.py, memory.py, pri… | yes | 0 | no |
| H1 | Can you explain speed? | Repo check: speed is defined in speedbox.py at line 4: def speed(x):. | yes | 0 | no |
| H1 | Could you define speed? | Repo check: speed is defined in speedbox.py at line 4: def speed(x):. | yes | 0 | no |
| H1 | Describe the function method. | Repo check: H1 at <REPO> has 7 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, extra.py, memory.py, pri… | yes | 0 | no |
| H1 | What does the function method do. | Repo check: H1 at <REPO> has 7 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, extra.py, memory.py, pri… | yes | 0 | no |
| H2 | Define the. | Repo check: H2 at <REPO> has 5 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py, speedbox.py,… | yes | 0 | no |
| H2 | Define a class. | Repo check: H2 at <REPO> has 5 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py, speedbox.py,… | yes | 0 | no |
| H2 | Explain a class. | Repo check: H2 at <REPO> has 5 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py, speedbox.py,… | yes | 0 | no |
| H2 | Explain the. | Repo check: H2 at <REPO> has 5 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py, speedbox.py,… | yes | 0 | no |
| H2 | Can you explain speed? | Repo check: speed is defined in speedbox.py at line 4: def speed(x):. | yes | 0 | no |
| H2 | Describe the function method. | Repo check: H2 at <REPO> has 5 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py, speedbox.py,… | yes | 0 | no |
| H2 | What does the function method do. | Repo check: H2 at <REPO> has 5 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py, speedbox.py,… | yes | 0 | no |
| B1 | Define the. | Repo check: B1 at <REPO> has 4 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, speedbox.py, tools.py, w… | yes | 0 | no |
| B1 | Define a class. | Repo check: B1 at <REPO> has 4 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, speedbox.py, tools.py, w… | yes | 0 | no |
| B1 | Explain a class. | Repo check: B1 at <REPO> has 4 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, speedbox.py, tools.py, w… | yes | 0 | no |
| B1 | Explain the. | Repo check: B1 at <REPO> has 4 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, speedbox.py, tools.py, w… | yes | 0 | no |
| B1 | Can you explain speed? | Repo check: speed is defined in speedbox.py at line 4: def speed(x):. | yes | 0 | no |
| B1 | Describe the function method. | Repo check: B1 at <REPO> has 4 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, speedbox.py, tools.py, w… | yes | 0 | no |
| B1 | What does the function method do. | Repo check: B1 at <REPO> has 4 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, speedbox.py, tools.py, w… | yes | 0 | no |
| B2 | Define the. | Repo check: B2 at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, letters.py. | yes | 0 | no |
| B2 | Define a class. | Repo check: B2 at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, letters.py. | yes | 0 | no |
| B2 | Explain a class. | Repo check: B2 at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, letters.py. | yes | 0 | no |
| B2 | Describe the function method. | Repo check: B2 at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, letters.py. | yes | 0 | no |
| B3 | Define the. | Repo check: B3 at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, b3.py. | yes | 0 | no |
| B3 | Define a class. | Repo check: B3 at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, b3.py. | yes | 0 | no |
| B3 | Explain a class. | Repo check: B3 at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, b3.py. | yes | 0 | no |
| B3 | Explain the. | Repo check: B3 at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, b3.py. | yes | 0 | no |
| B3 | Can you explain speed? | Repo check: I cannot tell runtime speed or memory use without running or profiling the code. | yes | 0 | no |
| B3 | Describe the function method. | Repo check: B3 at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, b3.py. | yes | 0 | no |
| B3 | What does the function method do. | Repo check: B3 at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, b3.py. | yes | 0 | no |
| ZERO | Define the. | Repo check: ZERO at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py. | yes | 0 | no |
| ZERO | Define a class. | Repo check: ZERO at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py. | yes | 0 | no |
| ZERO | Explain a class. | Repo check: ZERO at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, pricing.py. | yes | 0 | no |
| TWO | Define the. | Repo check: TWO at <REPO> has 3 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, a.py, b.py. | yes | 0 | no |
| TWO | Describe the function method. | Repo check: TWO at <REPO> has 3 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, a.py, b.py. | yes | 0 | no |
| TWO | What does the function method do. | Repo check: TWO at <REPO> has 3 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, a.py, b.py. | yes | 0 | no |
| OL | Define the. | Repo check: OL at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, ol.py. | yes | 0 | no |
| SW | Explain the. | Repo check: SW at <REPO> has 2 file(s) and 0 director(y/ies). Top-level entries: .naroth.json, sw.py. | yes | 0 | no |

All 275 border CLI rows have return code 0, no traceback, a clean checkout, no `planner_failed`/`Task planner` text, and equal the API Simple answer after fixture-name normalization.

### Derived fixtures: full category view

**ZERO**

| Prompt | Old 4b9d253d | New d661805e | CLI=API |
|---|---|---|---|
| Explain the method. | SUMMARY | SUMMARY | yes |
| Describe the method. | SUMMARY | SUMMARY | yes |
| Define the method. | SUMMARY | SUMMARY | yes |
| Where is the method defined? | CLARIFY function/class | CLARIFY function/class | yes |
| Is the method defined? | SUMMARY | SUMMARY | yes |
| What does the method do? | CLARIFY file/function | CLARIFY file/function | yes |
| Explain the function. | SUMMARY | SUMMARY | yes |
| Describe the function. | SUMMARY | SUMMARY | yes |
| Define the function. | SUMMARY | SUMMARY | yes |
| Where is the function defined? | CLARIFY function/class | CLARIFY function/class | yes |
| Is the function defined? | SUMMARY | SUMMARY | yes |
| What does the function do? | CLARIFY file/function | CLARIFY file/function | yes |
| Explain the class. | SUMMARY | SUMMARY | yes |
| Define a class. | SUMMARY | SUMMARY | yes |
| Explain a class. | SUMMARY | SUMMARY | yes |
| Define the. | SUMMARY | SUMMARY | yes |
| Explain the any. | SUMMARY | NO-SYMBOL any | yes |
| Explain the called. | SUMMARY | NO-SYMBOL called | yes |
| Explain method. | SUMMARY | SUMMARY | yes |
| Explain function. | SUMMARY | SUMMARY | yes |
| Which function is called q? | FUNCTION LIST | NO-SYMBOL q | yes |
| Which function is called zzzz? | FUNCTION LIST | NO-SYMBOL zzzz | yes |
| Which file defines q? | FILE LIST | NO-SYMBOL q | yes |
| Define q. | SUMMARY | NO-SYMBOL q | yes |
| Define zzzz. | SUMMARY | NO-SYMBOL zzzz | yes |
| What is a function called q? | SUMMARY | NO-SYMBOL q | yes |
| Is there a function named q? | NO-SYMBOL q | NO-SYMBOL q | yes |

**Q2**

| Prompt | Old 4b9d253d | New d661805e | CLI=API |
|---|---|---|---|
| Which function is called q? | DEF q@q.py:4 | DEF q@q.py:4 | yes |
| Which file defines q? | DEF q@q.py:4 | DEF q@q.py:4 | yes |
| Define q. | DEF q@q.py:4 | DEF q@q.py:4 | yes |
| What is a function called q? | DEF q@q.py:4 | DEF q@q.py:4 | yes |
| What is the function called q? | DEF q@q.py:4 | DEF q@q.py:4 | yes |
| Is there a function named q? | DEF q@q.py:4 | DEF q@q.py:4 | yes |
| Describe q. | DEF q@q.py:4 | DEF q@q.py:4 | yes |
| Explain q. | DEF q@q.py:4 | DEF q@q.py:4 | yes |
| Where is q defined? | DEF q@q.py:4 | DEF q@q.py:4 | yes |
| Is q defined? | DEF q@q.py:4 | DEF q@q.py:4 | yes |
| What does q do. | DEF q@q.py:4 | DEF q@q.py:4 | yes |
| Which function is called zzzz? | FUNCTION LIST | NO-SYMBOL zzzz | yes |
| Define zzzz. | SUMMARY | NO-SYMBOL zzzz | yes |

**TWO**

| Prompt | Old 4b9d253d | New d661805e | CLI=API |
|---|---|---|---|
| Explain the method. | SUMMARY | AMBIGUITY 2 symbols | yes |
| Describe the method. | SUMMARY | AMBIGUITY 2 symbols | yes |
| Define the method. | SUMMARY | AMBIGUITY 2 symbols | yes |
| Where is the method defined? | CLARIFY function/class | AMBIGUITY 2 symbols | yes |
| Is the method defined? | SUMMARY | AMBIGUITY 2 symbols | yes |
| What does the method do? | CLARIFY file/function | AMBIGUITY 2 symbols | yes |
| Explain the function. | SUMMARY | AMBIGUITY 2 symbols | yes |
| Describe the function. | SUMMARY | AMBIGUITY 2 symbols | yes |
| Define the function. | SUMMARY | AMBIGUITY 2 symbols | yes |
| Where is the function defined? | CLARIFY function/class | AMBIGUITY 2 symbols | yes |
| Is the function defined? | SUMMARY | AMBIGUITY 2 symbols | yes |
| What does the function do? | CLARIFY file/function | AMBIGUITY 2 symbols | yes |
| Which function is called method? | AMBIGUITY 2 symbols | AMBIGUITY 2 symbols | yes |
| Which function is called function? | AMBIGUITY 2 symbols | AMBIGUITY 2 symbols | yes |
| Define the. | SUMMARY | SUMMARY | yes |
| Describe the function method. | AMBIGUITY 2 symbols | SUMMARY | yes |
| What does the function method do. | AMBIGUITY 2 symbols | SUMMARY | yes |

**OL**

| Prompt | Old 4b9d253d | New d661805e | CLI=API |
|---|---|---|---|
| Is there a class named a? | DEF a@ol.py:4 | DEF a@ol.py:4 | yes |
| Define a. | DEF a@ol.py:4 | DEF a@ol.py:4 | yes |
| Explain a. | DEF a@ol.py:4 | DEF a@ol.py:4 | yes |
| Where is a defined? | DEF a@ol.py:4 | DEF a@ol.py:4 | yes |
| Describe a. | DEF a@ol.py:4 | DEF a@ol.py:4 | yes |
| What does a do. | DEF a@ol.py:4 | DEF a@ol.py:4 | yes |
| Which file defines a? | DEF a@ol.py:4 | DEF a@ol.py:4 | yes |
| Is a defined. | DEF a@ol.py:4 | DEF a@ol.py:4 | yes |
| Is there a method named m? | DEF a.m@ol.py:5 | DEF a.m@ol.py:5 | yes |
| Where is m defined? | DEF a.m@ol.py:5 | DEF a.m@ol.py:5 | yes |
| Define m. | DEF a.m@ol.py:5 | DEF a.m@ol.py:5 | yes |
| What does m do. | DEF a.m@ol.py:5 | DEF a.m@ol.py:5 | yes |
| Describe m. | DEF a.m@ol.py:5 | DEF a.m@ol.py:5 | yes |
| Explain m. | DEF a.m@ol.py:5 | DEF a.m@ol.py:5 | yes |
| Is there a method named z? | DEF a.z@ol.py:8 | DEF a.z@ol.py:8 | yes |
| What does z do. | DEF a.z@ol.py:8 | DEF a.z@ol.py:8 | yes |
| Describe z. | DEF a.z@ol.py:8 | DEF a.z@ol.py:8 | yes |
| Explain the class. | SUMMARY | SUMMARY | yes |
| Define the. | SUMMARY | SUMMARY | yes |
| Explain the m. | DEF a.m@ol.py:5 | DEF a.m@ol.py:5 | yes |
| Explain the z. | DEF a.z@ol.py:8 | DEF a.z@ol.py:8 | yes |
| Define the z. | DEF a.z@ol.py:8 | DEF a.z@ol.py:8 | yes |
| Explain the method. | SUMMARY | SUMMARY | yes |
| Explain the function. | SUMMARY | SUMMARY | yes |
| Which function is called a? | DEF a@ol.py:4 | DEF a@ol.py:4 | yes |
| Which function is called m? | DEF a.m@ol.py:5 | DEF a.m@ol.py:5 | yes |

**SW**

| Prompt | Old 4b9d253d | New d661805e | CLI=API |
|---|---|---|---|
| Is there a class named function? | DEF function@sw.py:4 | DEF function@sw.py:4 | yes |
| Where is function defined? | DEF function@sw.py:4 | DEF function@sw.py:4 | yes |
| Explain function. | DEF function@sw.py:4 | DEF function@sw.py:4 | yes |
| Explain the function. | SUMMARY | DEF function@sw.py:4 | yes |
| Define the function. | SUMMARY | DEF function@sw.py:4 | yes |
| Where is the function defined? | CLARIFY function/class | DEF function@sw.py:4 | yes |
| Is the function defined. | SUMMARY | DEF function@sw.py:4 | yes |
| What does the function do. | CLARIFY file/function | DEF function@sw.py:4 | yes |
| Describe the function. | SUMMARY | DEF function@sw.py:4 | yes |
| Explain the method. | SUMMARY | DEF function.method@sw.py:8 | yes |
| Where is the method defined? | CLARIFY function/class | DEF function.method@sw.py:8 | yes |
| Is the method defined. | SUMMARY | DEF function.method@sw.py:8 | yes |
| What does the method do. | CLARIFY file/function | DEF function.method@sw.py:8 | yes |
| Explain the any. | DEF function.any@sw.py:5 | DEF function.any@sw.py:5 | yes |
| Define any. | DEF function.any@sw.py:5 | DEF function.any@sw.py:5 | yes |
| Where is any defined? | DEF function.any@sw.py:5 | DEF function.any@sw.py:5 | yes |
| What does any do. | DEF function.any@sw.py:5 | DEF function.any@sw.py:5 | yes |
| Is there a method named any? | DEF function.any@sw.py:5 | DEF function.any@sw.py:5 | yes |
| Is there a method named method? | DEF function.method@sw.py:8 | DEF function.method@sw.py:8 | yes |
| Which function is called method? | DEF function.method@sw.py:8 | DEF function.method@sw.py:8 | yes |
| Which function is called any? | DEF function.any@sw.py:5 | DEF function.any@sw.py:5 | yes |
| Explain method. | DEF function.method@sw.py:8 | DEF function.method@sw.py:8 | yes |
| Explain any. | DEF function.any@sw.py:5 | DEF function.any@sw.py:5 | yes |
| Explain the. | SUMMARY | SUMMARY | yes |
| Define a meth. | SUMMARY | NO-SYMBOL meth | yes |

## Regression sets on exact head d661805e

- 13 guards (`MUST_REFUSE` in `round111_perf_lookups.json`): API Simple+MAX 13/13 refused, CLI 13/13 refused; fail lists empty. No row moved.
- 36 perf lookups: 30 match 5ebace5, 1 honest runtime refusal (`Where is memory used?`), 3 equal 720d775e; 3 rows moved vs 4b9d253d (2 API no-symbol, 1 CLI planner->API refusal). Pre-existing CLI/API difference stays on `Where is speed used?`, `Where is fast used?`, `Where is speed set?` (API definition, CLI generic refusal), same as 4b9d253d.
- Worker 7 17 rows: old 4b9d253d 17/17, head d661805e 17/17 (Simple 9/9, MAX 8/8; question 10/10, edit 4/4, unknown 3/3).
- Round 101 rechecks (37 probes): 37 PASS, 0 FAIL, 0 LIMIT.
- R108 10 blockers: blockers_api_pass 10/10, blockers_cli_pass 10/10, 0 refusals, 10/10 match 4b9d253d; R107 14: api_pass 14/14, cli_pass 14/14, matches 4b9d253d 14/14.
- 33 API edge refusals: True (not refused: []); 40 perf refusals: True (not refused: []); 4 CLI edge refusals: True; 8 CLI mixed perf refusals: 0 regressions; 9 symbol prompts: API True, CLI True; 2 must-refuse: API both True, CLI both True.
- H1/H2 all-prompt CLI: 47 + 9 rows; cli_bad []; H1 expected CLI 27/27; raw api_cli_mismatch 9 rows are only the fixture name (`H1 at`/`H2 at` vs `fixture_repo at`); after fixture-name normalization: 0 mismatches.

## Node gate and hygiene (13/13 PASS)

- `naroth/naroth_cli/repo_answers.py`: old 4b9d253d 15144 nodes / 90508 B; new d661805e 15264 nodes / 91578 B; limit 16,000.
- `naroth/naroth_cli/repo_format.py`: old 4b9d253d 8454 nodes / 42739 B; new d661805e 8755 nodes / 44278 B; limit 16,000.
- `naroth/naroth_cli/chat.py`: old 4b9d253d 15995 nodes / 87605 B; new d661805e 15995 nodes / 87605 B; limit 16,000.
- `naroth/naroth_cli/talk.py`: old 4b9d253d 5052 nodes / 36077 B; new d661805e 5052 nodes / 36077 B; limit 16,000.
- `naroth/naroth_cli/repo_scan.py`: old 4b9d253d 5886 nodes / 28392 B; new d661805e 5886 nodes / 28392 B; limit 16,000.
- `naroth/tests/test_naroth_cli.py`: old 4b9d253d 165543 nodes / 1048556 B; new d661805e 165543 nodes / 1048556 B; limit 16,000.
- `naroth/tests/cli_phase2_round110_tests.py`: old 4b9d253d 1097 nodes / 9688 B; new d661805e 1097 nodes / 9688 B; limit 16,000.
- `naroth/tests/cli_phase2_round111_tests.py`: old 4b9d253d absent; new d661805e 827 nodes / 6492 B; limit 16,000.
- `naroth/tests/cli_phase2_round97_tests.py`: old 4b9d253d 1684 nodes / 11166 B; new d661805e 1684 nodes / 11179 B; limit 16,000.

- **PASS** Worktrees at exact d661805e, 4b9d253d and 720d775e and clean
- **PASS** Head d661805e parent is 4b9d253d; 4b9d253d parent is 4b9dc244; three commits above Round 109 head
- **PASS** Exactly the 6 claimed files changed vs Round 110 head 4b9d253d
- **PASS** Node/byte counts: chat.py 15,995 and talk.py 5,052 byte-identical; repo_answers.py 15,264 (<16,000, from 15,144); repo_format.py 8,755; test_naroth_cli.py 165,543 nodes / 1,048,556 B; round111 test 827 nodes / 6,492 B
- **PASS** gap_discovery.py SHA unchanged 5dbd61f2...; chat.py and talk.py byte-identical to 720d775e/4b9d253d and match expected SHA
- **PASS** repo_scan, selfdev, symbol_graph, native_planner byte-identical to 720d775e and 4b9d253d
- **PASS** test_naroth_cli.py only EXPECTED_CLI_TEST_COUNT 631->635; round108/109/110 tests byte-identical; round111 adds 4 tests, no skip/expectedFailure; round97 only import base mixin
- **PASS** Whole tree: 345 files old, 346 new, 0 parse errors, same 3 unchanged files over 16,000; repo_answers.py and repo_format.py not over
- **PASS** Loader count 631 -> 635, EXPECTED_CLI_TEST_COUNT 631 -> 635, exactly 4 round111 IDs added, 0 removed, R111Mixin before R110Mixin
- **PASS** No weakened or deleted tests: all old test method names kept; round111 adds 4 tests
- **PASS** Static check: repo_format.py adds the generic noun/pronoun sets, _ASK_REST_PATTERNS and _asked_generic_noun; no removed top-level names; unused top-level names reported
- **PASS** Package import works; new helpers exist; _symbol_answer is repo_format._symbol_answer
- **PASS** Worktrees still clean after all probes

Changed files vs 4b9d253d: {"collaboration/laptop-coding-cli.md": "M", "naroth/naroth_cli/repo_answers.py": "M", "naroth/naroth_cli/repo_format.py": "M", "naroth/tests/cli_phase2_round111_tests.py": "A", "naroth/tests/cli_phase2_round97_tests.py": "M", "naroth/tests/test_naroth_cli.py": "M"}. Head d661805e parent is 4b9d253d; 4b9d253d parent is 4b9dc244; three commits from 720d775e: [4b9dc2447c504f8b43a32d56aed8c31e8ab84952, 4b9d253d553b912af5d7fb52e3ea4e32272279ad, d661805e2150fad74bde92005169dfcef857aa1a].

### New Round 111 tests (4 methods)

| Test method | Head d661805e | Parent 4b9d253d (new test copied in) |
|---|---|---|
| test_round111_definite_article_noun_resolves_one_symbol_api_and_cli | True (1 run, 0 fail, 0 err, 19.5 s) | False (1 run, 55 fail, 0 err, 18.82 s) |
| test_round111_missing_explicit_name_refuses_not_listing_api_and_cli | True (1 run, 0 fail, 0 err, 11.17 s) | False (1 run, 27 fail, 0 err, 9.36 s) |
| test_round111_noun_after_noun_gives_summary_api_and_cli | True (1 run, 0 fail, 0 err, 7.65 s) | False (1 run, 1 fail, 0 err, 1.45 s) |
| test_round111_cli_answers_questions_instead_of_planner_failure | True (1 run, 0 fail, 0 err, 10.07 s) | False (1 run, 11 fail, 0 err, 1.36 s) |

Loader new: count 635, expected 635; old: count 631, expected 631; added 4 IDs, removed []. MRO order: R111Mixin before R110Mixin before R109Mixin.

## My full gate run on exact head d661805e

Command: `cd /tmp/naroth-cli-head-r111-24405f95/naroth-cli && PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py --expect-commit d661805e2150fad74bde92005169dfcef857aa1a`. Result: **PASS**, exit code **0**, wrapper exit 0, 23 checks, 0 failed; full-cli-tests: `635 tests in 1196.642s; limit 1800s`; suite count 635, 1196.642 s (limit 1800 s); elapsed 2718 s (start 1798180456, end 1798183174).

| Gate check | Result | Detail |
|---|---|---|
| full-cli-tests | PASS | 635 tests in 1196.642s; limit 1800s |
| self-test | PASS | NAROTH SELF-TEST PASSED |
| audit-55 | PASS | pass=0 fixed=55 error=0 |
| real-probe-36 | PASS | fixed=36 abstain=0 fail=0 |
| generalization-probe-30 | PASS | fixed=13 abstain=17 fail=0 |
| body-grammar-probe-3 | PASS | fixed=3 abstain=0 fail=0 |
| conditional-body-probe-3 | PASS | fixed=3 abstain=0 fail=0 |
| elif-chain-probe-3 | PASS | fixed=3 abstain=0 fail=0 |
| condition-boundary-probe-6 | PASS | fixed=3 abstain=3 fail=0 |
| for-loop-probe-4 | PASS | fixed=3 abstain=1 fail=0 |
| single-if-guard-probe-4 | PASS | fixed=3 abstain=1 fail=0 |
| while-loop-probe-4 | PASS | fixed=3 abstain=1 fail=0 |
| equality-neighbor-probe-5 | PASS | fixed=5 abstain=0 fail=0 |
| real-function-probe-4 | PASS | fixed=4 abstain=0 fail=0 |
| real-function-families-probe-11 | PASS | fixed=7 abstain=4 fail=0 |
| real-function-families-batch12-probe-8 | PASS | fixed=8 abstain=0 fail=0 |
| real-function-families-batch13-probe-6 | PASS | fixed=1 abstain=5 fail=0 |
| real-function-families-batch14-probe-5 | PASS | fixed=5 abstain=0 fail=0 |
| real-function-families-batch15-probe-6 | PASS | fixed=6 abstain=0 fail=0 |
| real-function-families-batch16-probe-6 | PASS | fixed=6 abstain=0 fail=0 |
| real-function-families-batch17-probe-6 | PASS | fixed=6 abstain=0 fail=0 |
| plain-ansi | PASS | plain_rc=0 plain_clean=True color_rc=0 color_ansi=True help_clean=True chat_clean=True |
| real-repo-unchanged | PASS | HEAD d661805e2150fad74bde92005169dfcef857aa1a (target d661805e2150fad74bde92005169dfcef857aa1a), status and diff unchanged |

`gate_r111.log` verbatim:

```
NAROTH CLI REGRESSION GATE
commit: d661805e2150fad74bde92005169dfcef857aa1a
PASS full-cli-tests: 635 tests in 1196.642s; limit 1800s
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
PASS real-repo-unchanged: HEAD d661805e2150fad74bde92005169dfcef857aa1a (target d661805e2150fad74bde92005169dfcef857aa1a), status and diff unchanged
OVERALL: PASS
exit code: 0
EXIT 0
```

## What was not tested / limits

- Docker is absent (`naroth-test-image-not-present:0`); the full 635-test suite ran only through the gate on head d661805e, not on parent 4b9d253d. The base `720d775e` was only used for my historical comparison sets; this round's moved-row comparison is against 4b9d253d.
- My H1/H2/B1/B2/B3 and derived fixtures are small synthetic repositories. The real Naroth repository was not used for the fixture prompt tables.
- Border probes cover the requested prompts and a wider adversarial list (275 prompts) but not every possible English phrasing; e.g. `Explain the file.`, `Describe the code.`, `Explain the same function.`, and `Is there a class named any?` were not re-run this round.
- Pre-existing behaviors kept unchanged: the three lookup CLI/API differences (`Where is speed used?`, `Where is fast used?`, `Where is speed set?`), the runtime guard on `Which function is called speed?` in B3 (no speed symbol), and kind-blind `Which function is called a?` / `Which function is called any?` returning a class.
- No browser, network, or deployment checks; no secret access; readiness stays 999.

## Evidence files

`round111_holdouts.py/.json/.log`; `round111_holdouts_cli_all.py/.json/.log`; `round111_borders.py/.json/.log`; `round111_perf_lookups.py/.json/.log`; `round111_defect_probes.py/.json/.log`; `round111_edge_probes.py/.json/.log`; `round111_worker7_17.py`, `round111_worker7_{old,head}.json/.log` and results/snapshots; `round111_rechecks_r101.py/.json/.log`; `round111_hygiene.py/.json/.log`; `round111_new_tests.py/.json/.log`; `round111_border_probes.py/.json/.log`; `round111_harness_runner.sh`, `round111_harness_status.txt`; `round111_gate_runner.sh`, `round111_gate_summary.py`, `gate_r111.log/.json`; `round111_report_gen.py`, `report.md`.

Verdict: **SHIP IT**
