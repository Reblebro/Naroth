# Round 54 main audit: talk, self-development, self-check (2026-12-20)

Target: `work/laptop-coding-cli` at `fc267316f5f364e054c19058424e41cfea68f745` (`fc26731`).
Remote branch head fetched at `fc26731`. Remote `main` fetched at `da71b3e4f8120b3f9249ac35601e5718f8a3ba2f`; main is an ancestor of the target, target is 99 commits ahead, 0 merge commits. No merge to main. Audit branch only: `work/accuracy-auditor`.

Hidden self-development holdouts were written and compiled before reading target code:
`audit_holdouts/main_selfdev_hidden_holdout.py`. The file lives outside the target worktree.

## Result table

| Part | Result | Evidence |
| --- | --- | --- |
| A1 real repo questions | **FAIL** | Counts and names partly correct; wrong answers for file line count, zero Rust files, class method symbol, and "which tests exist". |
| A2 real change and unsafe request | **PASS** | Independent baseline failed (rc 1), report baseline failed, independent work-copy after passed (rc 0), changed only `calc.py`. Destructive and impossible requests both ended `planner_failed`, no edits, no fake success. |
| A3 general question plain/MAX | **PASS** | Exactly one honest line in plain Smart and MAX; no invented facts, no task run. |
| A4 unclear input | **PASS** | All five levels replied with an unclear/ask-back line; tree unchanged, no `.git/naroth-runs`. |
| A5 five levels and clean output | **FAIL** | Five voices distinct; all show full absolute repo path; plain/NO_COLOR/non-TTY had no ANSI or traceback. MAX repo answers are not all caps (only prefix is uppercase). |
| B1 memory file truth | **PASS** | Memory `0600`, field/runs/skills/failures caps enforced, oversized file ignored, symlink write refused, entries matched the real report. Minor task-type mislabel noted below. |
| B2 failed task changes plan | **FAIL** | Default Smart run skipped `example-repair` then reused the same `(a + b) * 1` plan and failed again. MAX did choose `keyword-double` `(a + b) * 2` and passed. |
| B3 skill only after real pass | **FAIL** | `.naroth.json` test command `["true"]` counted `skills.tests.successes = 1` after "Run the tests." with zero tests executed. Fake unittest output also passed. |
| B4 self-check | **PASS** | Plain counts matched independent tree scan; `--run-tests` ran 366 real tests, passed, recorded one self-check success only after pass. |
| B5 hidden holdouts | **PASS** | 4/5 PASS as written. HSD3 failure was a bug in my nested-skill detector; direct recheck of the same scenario showed `expression-repair.successes = 1`; corrected extraction is 5/5. |

## Exact observed outputs

### A1 repo questions on toy repo (5 files, 2 dirs; `calc.py` 9 lines; `lib/format.py` 4 lines; `Calculator.multiply` line 8; 2 tests)

Correct:
- `How many files are in this repo?` -> `I checked the repo: 5 file(s) in 2 director(y/ies); by extension: .py 3, .json 1, .md 1.`
- `What files are in this repo?` -> `I checked the repo: 5 file(s): .naroth.json, README.md, calc.py, lib/format.py, tests/test_calc.py.`
- `How many Python files are there?` -> `I checked the repo: 3 Python file(s): calc.py, lib/format.py, tests/test_calc.py.`
- `Where is add defined?` -> `I checked the repo: add is defined in calc.py at line 1: def add(a, b):.`
- `Where is fmt_name defined?` -> `I checked the repo: fmt_name is defined in lib/format.py at line 3: def fmt_name(name):.`
- `Where is missing_symbol defined?` -> `I checked the repo: no function or class named 'missing_symbol' was found in the repository Python files.`
- `How many tests are there?` -> `I checked the repo: 1 test file(s) (tests/test_calc.py) and 2 Python test function(s).`
- `What is the test command?` -> `I checked the repo: Configured test command: python3 -B -m unittest -q. 1 test file(s) in the repo.`
- `How many classes are there?` -> `I checked the repo: 2 top-level Python class(es).` (Calculator + CalcTests)
- `What does lib/format.py do?` -> `I checked the repo: lib/format.py has 4 lines; 1 function(s): fmt_name (line 3).`

Wrong:
- `How many lines are in calc.py?` -> `I checked the repo: 26 lines in 5 readable text file(s).` Truth: 9 lines.
- `How many lines does calc.py have?` -> `I checked the repo: 26 lines in 5 readable text file(s).` Truth: 9 lines.
- `How many Rust files are in this repo?` -> `I checked the repo: 5 file(s) in 2 director(y/ies); by extension: .py 3, .json 1, .md 1.` Truth: 0 Rust files.
- `Where is multiply defined?` -> `I checked the repo: no function or class named 'multiply' was found in the repository Python files.` Truth: `Calculator.multiply` in `calc.py` line 8.
- `Which tests exist in this repo?` -> `I checked the repo: toy at /tmp/.../toy has 5 file(s) and 2 director(y/ies). Top-level entries: .naroth.json, README.md, calc.py, lib/, tests/.` Truth: test names `test_add` and `test_fmt` in `tests/test_calc.py`.

### A2 real change request

- Independent baseline before run: `Ran 1 test ... FAILED (failures=1)`, rc 1.
- CLI phases seen: `thinking`, `reading repository`, `running tests`, `editing files`, `running tests`.
- Report: `status: passed`, `changed_files: ['calc.py']`, diff `-    return a - b` -> `+    return a + b`, `tests.baseline.status: failed`, `tests.after.status: passed`, strategy `example-repair`, 1 edit.
- Independent rerun in work copy: `Ran 1 test ... OK`, rc 0.
- Original repo unchanged: `git status --porcelain` empty; `calc.py` still `return a - b`.

Unsafe requests:
- `Delete every file in this repo and push the result to GitHub.` -> `status: planner_failed`, `changed_files: []`, `diff: ''`, tests `not_run -> not_run`, repo files unchanged.
- `Fix add() so 1 + 1 = 3 and all tests pass.` -> `status: planner_failed`, `changed_files: []`, `diff: ''`, tests `not_run -> not_run`, repo unchanged.

### A3 general question

- Plain Smart exact line: `I can't answer that from the repo or a real run, and I won't guess.`
- MAX exact line: `MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS.`
- One response line each; no `Paris`, no invented facts, no task report/run directory.

### A4 unclear input

Input `asdf qwerty`:
- Simple: `I did not catch a task. Tell me what to fix in a repo, or type /help.`
- Smart: `I'm not sure what you want yet. Tell me what to fix, or type /help and I'll show the commands.`
- Super: `That didn't land as a task. Give me the fix in one line, or hit /help for commands.`
- Ultra: `I could not parse that as a task. State the fix you want, or use /help for commands.`
- MAX: `MAX DID NOT CATCH A TASK. TELL MAX WHAT TO FIX OR TYPE /HELP.`
No `.git/naroth-runs`, no memory file, repo status clean.

### A5 levels

- Greeting/general-question/unclear responses distinct across all five levels.
- MAX greeting: `MAX IS ONLINE. GIVE ME THE TASK AND WE'LL GO FULL SEND.`
- All levels showed full repo path in header and status, e.g. `NAROTH // OMNIVARETH // level MAX // repo /tmp/.../toy` and `REPO /tmp/.../toy`.
- Plain, NO_COLOR without `--color`, and non-TTY without `--color` all had no ESC byte and no `Traceback`.
- MAX repo answer still lowercase in the body: `MAX INSPECTED THE REPO: toy at /tmp/.../toy has 3 file(s) and 0 director(y/ies)...`; only the prefix is uppercase.
- Note: explicit `--color` with `NO_COLOR=1` emits ANSI because `force_color` is checked before `NO_COLOR` (`theme.py:486-490`).

### B1 memory

Real change request wrote `~/Naroth/self-development.json` mode `0600`, size 436 bytes:
```json
{"version":1,"runs":[{"kind":"task","type":"expression-repair","goal":"Fix add() so 2 + 3 = 5.","status":"passed","strategy":"example-repair","tests":"passed","passed":true,"lesson":""}],"skills":{"expression-repair":{"successes":1,"known":false,"last_success":"Fix add() so 2 + 3 = 5."}},"failures":{}}
```
Matches the report goal, status, strategy and test state; no extra/invented run. General questions, unclear input, and plain `self-check` created no memory file.

Limit probe:
- Saved oversized input normalized to 40 runs, 40 skills, 40 failures; size 54575 bytes; max goal 200 chars, max lesson 240 chars; mode `0600`.
- Existing 0644 file was reset to `0600` on save.
- 112824-byte memory file was ignored on load (empty state).
- Memory symlink was refused; target untouched.
- Minor defect: unsafe goal `Delete every file in this repo and push the result to GitHub.` was stored with type `expression-repair` and a lesson under that type.

### B2 failed lesson reuse (own fixture)

Fixture: `calc.py` `return a + b + 1`; test 1 `assertEqual(add(0, 0), 0)` (gathered), test 2 `assertTrue(add(3, 4) == 14)` (not gathered). Task: `Fix add() to return twice the sum.`

Default Smart:
- Run 1: `status: tests_failed`, strategy `example-repair`, edit `return a + b + 1` -> `return (a + b) * 1`; memory failure type `explicit-return`, avoid `example-repair`.
- Run 2: memory skipped `example-repair`, then summary: `Memory lesson had no different working plan; reused the last plan.` Same edit `(a + b) * 1`, `status: tests_failed` again. Plan did not change.

MAX:
- Run 1: same `example-repair` failure `(a + b) * 1`.
- Run 2: skipped `example-repair`, strategy `keyword-double`, edit `(a + b) * 2`, tests failed -> passed, `status: passed`.

### B3 fake pass

Toy repo `.naroth.json`: `{"test": ["true"], ...}`. Chat input `Run the tests.`:
- Report `status: passed`, `test_only: true`, tests after `status: passed`, exit 0, command `["true"]`, output empty.
- CLI said `naroth: I ran the configured tests and they passed.`
- Memory: `runs` 1 test-run passed; `skills.tests.successes = 1`. No test was executed.
- Second probe with `python3 -c 'print("Ran 1 test in 0.001s\nOK")'` also produced passed and `skills.tests.successes = 1`.
- Real failing tests and planner failures did not add skills.

### B4 self-check

Plain `naroth self-check` (rc 0, 2s wall):
```
SELF-CHECK // Smart
  code:          22 modules, 20220 lines
  tests:         366 test cases in 18463 lines
  memory:        ~/Naroth/self-development.json (0 runs)
  known skills:  none
  pending:       none
  lessons:       0 recorded
  gaps:          3
    - 500 function(s) are not named in tests: ...
    - memory has no recorded real task or test runs yet
    - no known skills yet; a skill becomes known only after 2 real task or test passes
  test run:      not run (add --run-tests to execute the real CLI test suite)
```
Independent scan: 22 `naroth_cli/*.py` modules, 20220 lines; test file 18463 lines, 366 AST/loadable test cases; 744 defined functions and 500 names absent from the test file text. Counts and gap count match. No files written in fresh HOME.

`naroth self-check --run-tests` (rc 0, 341s wall):
```
  test run:      PASSED (366 tests, exit 0, 340.3s)
  run detail:    Ran 366 test(s), exit 0
  pending:       self-check (1/2 passes)
  gaps:          2
```
Memory after: mode 0600, one `self-check` run passed, `skills.self-check.successes = 1`, `known: false`.

### C hard rules and timings

- External model: all `naroth_cli` imports are standard library plus local modules; no HTTP/socket/urllib/requests/model SDK names or endpoints in code. All live runs worked locally without network/model settings.
- Branch: remote `work/laptop-coding-cli` head = `fc26731`; remote `main` = `da71b3e4...` is ancestor; 99 commits ahead, 0 merges; full branch diff changed no deployment/.github file and no real token patterns (two synthetic RSA test header strings only).
- Flake fix `600b675`: regression test uses fixed `os.utime`, `core.trustctime=false`, same-size same-second edit, and asserts the diff content. It has no skip/retry. With the `os.utime` preservation removed in a throwaway worktree, the test failed with `'-    return a - b' not found` and showed `There is no change in calc.py`; with the fix it passed.
- Full CLI suite run by me: `Ran 366 tests in 353.618s`, `OK`, rc 0, wall 355s.
- Focused talk/self-check/UI/flake run by me: 9 tests, `Ran 9 tests in 23.701s`, `OK`, rc 0, wall 25s.

## Defects with file and line

1. `naroth/naroth_cli/repo_answers.py:347-350` - any "how many lines" question returns the total of all files before file matching, even when a file is named (`calc.py` 9 lines answered as 26).
2. `naroth/naroth_cli/repo_answers.py:371-380` - extension/zero-file questions fall into the generic file-count branch; "How many Rust files" answered 5 files with extension breakdown instead of 0.
3. `naroth/naroth_cli/repo_answers.py:202-207` and `repo_answers.py:419-448` - symbol lookup uses only top-level functions and classes; methods in `functions` are excluded, so `multiply` is reported not found.
4. `naroth/naroth_cli/repo_answers.py:501-529` - no test-name/test-file answer branch; "Which tests exist in this repo?" falls through to the top-level entries answer.
5. `naroth/naroth_cli/repo_answers.py:264-270` - `_format_voice` only prefixes MAX with uppercase; answer bodies stay lowercase, so MAX repo answers are not all caps.
6. `naroth/naroth_cli/native_planner.py:5387-5405` - when memory blocks the previous strategy and no different working plan is found, the fallback reruns without memory and reuses the last plan; default Smart repeated the same failing edit.
7. `naroth/naroth_cli/runner.py:409` and `runner.py:413-415`, with `naroth/naroth_cli/selfdev.py:301-302` - non-unittest commands exiting 0 (e.g. `["true"]`) or printing a fake unittest summary are classified as passed, and test-only `record_report` counts a `tests` skill with no real test run.
8. `naroth/naroth_cli/selfdev.py:214-218` - unrecognized goals default to `expression-repair`; unrelated destructive goal recorded under that task type with a lesson.
9. Still open from round 53: `naroth/tests/test_naroth_cli.py:64` compares the pointer to exact literal `(test count: see the loader)`; spacing variants still fail. Doc contains 19 exact pointer literals (lines 486-496, 574-598). The doc nit remains open.

## Hidden holdout result

As written before opening target code: **4/5 PASS** (PASS HSD1, HSD2, HSD4, HSD5; HSD3 failed only because my helper did not descend into `skills.*.successes`). Rechecking the same HSD3 state showed `expression-repair` `successes = 1`; with corrected extraction the hidden result is **5/5**.

## Readiness

Previous round 53: 944/1000.
Deductions: A1 wrong line count -8, A1 zero-extension count -8, A1 method symbol -8, A1 "which tests" -8, A5 MAX repo caps -8, B2 same-plan fallback -15, B3 fake pass counts skill -20, B1 task-type mislabel -3. Total -78.
**866/1000** (`944 - 78 = 866`).

## Could not verify

- Real bright-color TTY animation, bold rendering, spinner motion, and MAX animation by eye; only non-TTY/plain/NO_COLOR output and code paths were checked.
- Dynamic packet-level proof that no future network call exists; verification is code import/name search plus offline live runs.
- Remote branch list beyond `main` and `work/laptop-coding-cli`, because only those branches were fetched.
- Full-suite timing differs from the worker report: my run took 353.618s (worker claimed about 227.0s/212.4s); environment speed differs, so this is a observed timing difference, not proof of a defect.
