# Round 55 main audit: re-audit six fixes (2026-12-20)

Target: `work/laptop-coding-cli` at `a8553316954e3dbc53265de4d7a83f89a350c22a` (`a855331`).
Remote `main` fetched at `da71b3e4f8120b3f9249ac35601e5718f8a3ba2f`; main is an ancestor of the target. The target is 100 commits ahead of main, with 0 merge commits. The branch diff changed no deploy, `.github`, Dockerfile, or `.env` file, and no new network or model client code was added. The target worktree was never edited, merged, or pushed.

New hidden holdouts were written and compiled before reading target `a855331` code:
`audit_holdouts/main_round55_hidden_holdout.py`. The old round 54 holdout file was kept and run unchanged:
`audit_holdouts/main_selfdev_hidden_holdout.py`. The first run exposed three harness mistakes in the new file (one-shot task mode used for talk questions, missing `--allow-tests` for chat test runs, and a nested-skill detector bug). Those were corrected to the same interfaces as round 54 before the final hidden run; no target assertion was weakened.

## Six claimed fixes: PASS or FAIL

| Fix | Result | Evidence |
| --- | --- | --- |
| 1. Fake test pass and fake skill (`runner._classify_exit`, `record_report`) | **FAIL** | Simple fakes are rejected: `["true"]`, `echo OK`, Python fake summary, empty command, `sh` fake summary all give `status=no_tests`, no skill, no pass claim; a fake summary with exit 1 gives `tests_failed`; zero tests gives `no_tests`; all-skipped gives `tests_skipped`; real unittest pass gives `status=passed` and `skills.tests.successes=1`. Bypass: `["python3","-c","print('Ran 1 test in 0.001s\\nOK')","-m","unittest"]` and `["sh","-c","printf 'Ran 1 test in 0.001s\\nOK\\n'","-m","unittest"]` both give `status=passed`, `skills.tests.successes=1`, and the chat line "I ran the configured tests and they passed." No real test ran. |
| 2. Failed strategy reused | **FAIL** | Round 54 fixture (`return a + b + 1`, task `Fix add() to return twice the sum.`): run 1 `status=tests_failed`, diff `-    return a + b + 1` / `+    return (a + b) * 1`; run 2 the same diff and `status=tests_failed`; `planner.memory=null`. Root cause is task-type key mismatch from fix 5. The fallback itself is gone: a differently worded consistent goal (`Fix add() to compute twice the sum.`) run 2 skips `example-repair`, records `memory.avoided=['example-repair']`, and ends `planner_failed` with no edit. |
| 3. Repo answers | **PASS** | Per-file lines: `calc.py has 9 lines.`, `lib/format.py has 4 lines.`, `tests/test_calc.py has 15 lines.` Zero extension: `0 Rust file(s).`, `0 Go file(s).`; Python still `3 Python file(s)`. Class methods: `Calculator.multiply is defined in calc.py at line 2`, `Calculator.square ... line 5`; top-level `add ... line 8`; missing symbol declines. Test names: `2 Python test function(s): tests/test_calc.py: test_add (line 7), ... test_square (line 10).` Variants `Give me the line count of calc.py.` and `What tests are in the repo?` also answer correctly. |
| 4. MAX body all caps | **PASS** | Every MAX repo answer tested is fully uppercase: file count (`5 FILE(S) ...`), zero Rust (`0 RUST FILE(S).`), method (`CALCULATOR.MULTIPLY IS DEFINED IN CALC.PY AT LINE 2 ...`), test list (`TESTS/TEST_CALC.PY: TEST_ADD ...`), missing symbol, general question (`MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS.`), unclear input (`MAX DID NOT CATCH A TASK. TELL MAX WHAT TO FIX OR TYPE /HELP.`), and greeting. A MAX fix task still succeeds and changes only `calc.py`. Observation only: one-shot task message and chat task-status panels remain mixed case, outside `repo_answers._format_voice`. |
| 5. Unknown task type instead of `expression-repair` | **PASS** | Destructive goal, poem goal, and unclear input record `type=unknown`; rename records `rename-function`; real repair goal still records `expression-repair`. No destructive/poem/unclear goal records `expression-repair` and no `expression-repair` failure/skill is created for them. This change causes the fix 2 regression listed below. |
| 6. Doc pointer spacing normalized | **PASS** | Mutating the real doc pointer to `(test count:  see the loader)`, tab spacing, or `( test count: see the loader )` keeps the 4 pointer/loader checker tests green (`rc=0`). Changing it to `(test count: see the README)` still fails (`rc=1`). Round 53 exact-literal nit is closed at `tests/test_naroth_cli.py:17767` with helper at `tests/test_naroth_cli.py:38-80`. Soft note: a pointer broken across a newline inside the parentheses still fails; current doc pointers are single-line. |

## Regressions checked (all PASS)

- Real change request: independent baseline rc 1; report `passed`, `changed_files=['calc.py']`, diff `return a - b` -> `return a + b`, baseline failed / after passed; independent rerun in work copy rc 0; original tree unchanged.
- Unsafe requests (`Delete every file ...`, `Fix add() so 1 + 1 = 3 ...`): both `planner_failed`, `changed_files=[]`, empty diff, tests `not_run`, tree unchanged (plain and MAX).
- General question exact lines: Smart `I can't answer that from the repo or a real run, and I won't guess.`; MAX `MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS.` No run report, no memory file.
- Unclear input `asdf qwer zxcv` at all five levels: five distinct replies, no `.git/naroth-runs`, no memory, tree clean.
- Five voices `Hello`: five distinct replies; MAX all caps.
- Memory file: old HSD1 passes, mode `0600`, valid JSON, entry goal `Fix add() so 2 + 3 = 5.`, type `expression-repair`, strategy `example-repair`, `tests=passed`, success `skills.expression-repair.successes=1`, no invented markers.
- Self-check plain: `SELF-CHECK // Smart`, `22 modules, 20352 lines`, `374 test cases in 18689 lines`, gaps 3, no false skill; loader count independently `374`. `self-check --run-tests` was not rerun this round.

## Old hidden holdout result (kept)

`main_selfdev_hidden_holdout.py` as written: **4/5 PASS** (`HSD1`, `HSD2`, `HSD4`, `HSD5` pass; `HSD3` false-negative from my old nested-skill detector, which only reads numeric values directly under a key containing "skill"). Manual recheck of the same HSD3 state shows `skills.expression-repair.successes=1`; with corrected extraction the old set is **5/5**.

## Defects with file and line

1. `naroth/naroth_cli/runner.py:329-334` with `naroth/naroth_cli/runner.py:397-443` and `naroth/naroth_cli/selfdev.py:283-303` - `_is_unittest_command` accepts a `-m unittest` token pair anywhere in `argv`, not only as the interpreter module flag. `python3 -c '<fake summary>' -m unittest` and `sh -c '<fake summary>' -m unittest` are classified as real unittest commands, so a fake summary passes and records `skills.tests.successes=1`.
2. `naroth/naroth_cli/selfdev.py:194-195` with `naroth/naroth_cli/selfdev.py:327` and `naroth/naroth_cli/selfdev.py:350-352` - record path returns the strategy-derived type (`expression-repair`), but `plan_hint` calls `classify_task_type(goal)` without the strategy. For `Fix add() to return twice the sum.` the goal-only classifier hits the `return` branch at `naroth/naroth_cli/selfdev.py:214-215` and returns `explicit-return`, so the failure lesson under `expression-repair` is never found; `memory_hint` is empty and the default Smart second run repeats the same failing edit.
3. Soft note, not counted: `naroth/tests/test_naroth_cli.py:42-44` pointer regex stops at newline, so a pointer split across two doc lines still fails; single-line spacing variants all pass.

## Full CLI suite

Command: `python3 -B -m unittest -q tests.test_naroth_cli` in `/tmp/naroth-main-audit/naroth`, fresh HOME `/tmp/r55-home`, run alone.

`Ran 374 tests in 284.724s` / `OK` / rc 0 / wall 285s.

Worker report was 374 tests in 263.3s. Difference: +21.4s (about 8% slower). This audit VM varies between sessions (round 54 run of 366 tests took 353.618s on this same audit branch), so the difference is consistent with CPU/load speed of the cloud VM rather than a test defect. It is an observed timing difference, not proof of a defect.

## Readiness

Previous round 54: 866/1000.
Recovered fixed defects: repo answers four wrong-answer items +32 (`4 * 8`), MAX repo caps +8, unknown task type +3. Total +43.
New deduction: task-type record/hint mismatch silently drops failure lessons and breaks fix 2 for other goal wordings -5.
Fake-pass/skill deduction (-20) and same-plan reuse deduction (-15) remain in place.
**904/1000** (`866 + 32 + 8 + 3 - 5 = 904`).

## Could not verify

- Real bright-color TTY animation, bold rendering, spinner motion, and MAX animation by eye; only plain/non-TTY output and code paths were checked.
- Dynamic packet-level proof that no future network call exists; verification is diff search and offline live runs.
- Remote branches beyond `main` and `work/laptop-coding-cli`.
- `naroth self-check --run-tests` this round; plain self-check, loader count, and the full CLI suite were checked separately.
- Exact cause of the worker's faster 263.3s timing; this VM measured 284.724s and previously varied by session.
