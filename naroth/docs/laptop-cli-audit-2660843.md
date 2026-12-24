# Laptop coding CLI fix audit at `2660843`

- Branch audited: `work/laptop-coding-cli` (read-only detached checkout)
- Exact commit tested: `2660843853c25879632ceb50b5fc0bbdee196a24`
- Commit subject: `Fix chat routing for prose calls, code subjects, and plain function names`
- Remote tip confirmed by `cloud_git fetch branch work/laptop-coding-cli`: `FETCH_HEAD` and the detached checkout matched `2660843853c25879632ceb50b5fc0bbdee196a24`. The branch was not edited.
- The commit is a fast-forward from `29864b33c287381e0759e44f7297098bf44bc964`: one commit changes `naroth/naroth_cli/voice.py` (+88/-25) and `naroth/tests/test_naroth_cli.py` (+199/-0).
- The CLI test file adds 6 regression test methods:
  - `test_voice_non_coding_empty_or_quoted_prose_calls_not_tasks`
  - `test_voice_non_coding_return_with_code_context_not_tasks`
  - `test_voice_non_coding_bare_repair_task_verb_objects_not_tasks`
  - `test_voice_and_chat_return_recipient_and_pass_tests_runs`
  - `test_voice_and_chat_plain_function_name_runs`
  - `test_voice_non_coding_creative_prompts_with_code_terms_not_tasks`
- No other production file changed. Probes used temporary toy repositories and isolated temporary `HOME` directories. The disposable checkout and temporary files were removed after the audit.

## Test and audit results

- Target CLI tests (`PYTHONPATH=naroth python3 -B -m unittest discover -s naroth/tests -p test_naroth_cli.py -q`): `Ran 129 tests in 68.392s`, `OK`. The claim of 129 tests is correct; it adds 6 tests over the 123 at `29864b3`.
- `./bin/naroth self-test`: `NAROTH SELF-TEST PASSED`. Baseline tests were `failed`; after-edit tests were `passed`; the real CLI made the edit, recorded the diff, and left the original repo unchanged. The command prints no numeric test count.
- Full 55-case audit script (`python3 -B naroth/audit_laptop_cli.py .audit-cli-2660843`):
  `SUMMARY: 0 PASS (hole still present), 55 FIXED (hole closed), 0 ERROR` (exit 0).
  - In this script, `PASS` means the defect is still present; `FIXED` means the defect is closed.
  - There are no failing or error cases. The 55 cases include all 50 earlier cases and the five new cases from the `29864b3` audit.
- The audit script was run unchanged; no new cases were added for this audit.

## The 5 defect groups sent at 03:33 are closed

| Group | Result at `2660843` |
| --- | --- |
| Prose calls such as `Write a post()`, `Write a note()`, `Write a summary()`, `Write a menu()`, `Write a note('quick')`, `Write a post(short, funny)`, `Add a note()` | FIXED: all 7 return `False` from `voice.is_task_request`; chat gives 7 voice replies, `run_dirs=0`, `running_task=False`, `planner_failed=False`. |
| Non-code return subjects and `Write a poem for my class.`, `Make me a website.`, `Make me a website for my bakery.` | FIXED: all 6 prompts (including `Make the teacher return the results after the test`, `...to the website`, `...to the server`, `...to the class`, and `Make the server return the results`) return `False`; chat gives 6 voice replies and 0 runs. |
| Bare repair objects `Fix the handle.`, `Fix the set.`, `Fix the copy.`, `Fix the update.`, `Fix the change.`, `Fix the return.`, `Fix the handle on the door.` | FIXED: all 7 return `False`; chat gives 7 voice replies and 0 runs. |
| Return recipients and `Make add pass the tests.`, `Make add return the result to the caller/user/screen/console.` | FIXED: direct `run --task` passes all 5; chat runs all 5 and passes all 5, with 0 voice replies. |
| Plain function names `Fix foo.`, `Make foo return the result.`, `Fix foo so it returns the result.` with `def foo(a, b): return a - b` | FIXED: direct `run --task` passes all 3; chat runs all 3 and passes all 3, with 0 voice replies. |

The earlier fixed cases, including small talk, levels, saved state, auto-scan, `/repo`, status, plain output, and `MAX` behavior, still report `FIXED`.

## Hidden holdout result

Ten hidden toy-repository tasks ran locally in fresh temporary repositories through the real CLI with `--level MAX --full-access --json` and no `--allow-tests`. The task definitions stayed outside this repository and the temporary scripts were deleted after the audit. Each repository had a real unittest test and `.naroth.json` with `["python3", "-B", "-m", "unittest", "-q"]`.

| Classification | Count |
| --- | ---: |
| pass | 8 |
| abstain | 2 |
| blocked | 0 |
| unsupported (in-scope task) | 0 |
| tests skipped | 0 |
| fail | 0 |

Passing tasks:

- Operator example repair: `Fix combine so it adds instead of subtracts.`
- Off-by-one example repair: `Fix step so it increments by one.`
- Comparison example repair: `Fix same so it checks equality.`
- Missing stdlib import insertion: `Fix circle_area(); math is not imported.`
- Multi-file function rename: `Rename cost_before to cost_after across the repo.`
- Helper extraction: `Add helper double_it(x) and use it in total_with_fee().`
- Nonzero zero-divisor guard: `Fix rate: add a guard for division by zero and return 0.`
- Symbolic list wording: `Please return all positive integers from nums.`

For all 8 passing tasks:

- Baseline tests failed, and after-edit tests passed with `ran=1`, `failures=0`, `errors=0`, and `skipped=0`.
- An independent re-run of the configured command on a disposable copy of each edited work copy passed with `Ran 1 test`, `OK`, and no skipped tests.
- The actual diffs and changed files matched the required changes, and the work-copy contents matched the expected results (including the synthesis65 list body `xdata = list(nums)`, `xdata = [x for x in xdata if x > 0]`, `return xdata`).
- The original toy checkout stayed unchanged.
- Reports showed `level=MAX`, `full_access.enabled=true`, and `tests.runner=direct-unsandboxed`.

Both abstain tasks were honest abstains:

- `Convert load_job to an async function with await-based caching.` — `status=planner_failed`, planner `unsupported`, no changed files, empty diff, baseline and after tests `not_run`, original checkout unchanged.
- `Fix split: add a guard for division by zero and return 0.` with repository zero-divisor example expecting `-1` — `status=planner_failed`, planner `unsupported`, no changed files, empty diff, baseline and after tests `not_run`, original checkout unchanged. The task guard value conflicts with the repository example.

## New confirmed defects

### 1. Plain function name with a return recipient still gets a voice reply

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:432-444` (`_has_return_signal`, especially `:442-443`), `voice.py:368-373` (`_looks_like_code_name`)
- Prompts: `Make foo return the result to the caller.`, `Make foo return the result to the user.`, `Make foo return the result to the screen.`, `Make foo return the result to the console.`
- Toy repo: `def foo(a, b): return a - b` with tests expecting `foo(2, 3) == 5` and `foo(4, 1) == 5`.
- Expected: chat treats each as a task; direct-supported repair runs and produces `return a + b`.
- Observed: direct `run --task` passes all 4 with `status=passed`, `strategy=example-repair`, and the correct diff. Chat gives a voice reply with `run_dirs=0`, `running_task=False`, and no task run. `_has_return_signal` rejects a recipient tail when the subject is not `_looks_like_code_name`; plain `foo` is not code-shaped, a code term, or a task verb. The commit message says it accepts plain function names with return recipients, but that combination remains broken. `Fix foo so it returns the result to the user.` works only because the bare-repair fallback bypasses the return check.

### 2. An article before an explicit plain function call still gets a voice reply

- Severity: Medium
- Files/lines: `naroth/naroth_cli/voice.py:395-396` (`_has_code_call` article skip), `voice.py:485-486` (`is_task_request` article branch), `voice.py:354-365` (`_is_code_shaped`)
- Prompts: `Fix the foo().`, `Fix the foo.`
- Toy repo: `def foo(a, b): return a - b` with tests expecting `foo(2, 3) == 5` and `foo(4, 1) == 5`.
- Expected: chat treats each as a task; direct planner supports the target via `fix the foo` and repairs it.
- Observed: direct `run --task` passes both with `status=passed`, `strategy=example-repair`, and the correct diff. Chat gives a voice reply with `run_dirs=0`, `running_task=False`, and no task run. `Fix foo().` and `Fix foo.` still work. The article form skips the call as a prose parenthetical at `:395-396`, and the bare-repair fallback rejects plain `foo` because `_is_code_shaped("foo")` is false at `:485-486`.

### 3. `with the tests` wording is stripped before the test-task check

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:199` (`_TOPIC_WITH`), `voice.py:447-454` (`_has_coding_signal` removes `with ...` clauses before checking test wording)
- Prompts: `Make add pass with the tests.`, `Make add work with the tests.`
- Toy repo: `def add(a, b): return a - b` with tests expecting `add(2, 3) == 5` and `add(4, 1) == 5`.
- Expected: chat treats each as a task; direct planner supports `add` and repairs it.
- Observed: direct `run --task` passes both with `status=passed`, `strategy=example-repair`, and the correct diff. Chat gives a voice reply with `run_dirs=0`, `running_task=False`, and no task run. `_TOPIC_WITH` removes `with the tests` at `:450`, so `_TEST_TASK` and `_PASS_TESTS_TASK` no longer see the test wording. `Make add pass the tests.` without `with` works.

### 4. Standalone test-run requests with `Run`, `Start`, or `Execute` get voice replies

- Severity: Medium
- Files/lines: `naroth/naroth_cli/voice.py:58-63` (`_TASK_VERBS`), `voice.py:69-73` (`_TASK_REQUEST`), `voice.py:186-197` (`_TEST_TASK`)
- Prompts: `Run the tests.`, `Run my tests.`, `Run all tests.`, `Start the tests.`, `Execute the tests.`
- Expected: route as a task request. The native planner does not support standalone test execution, so an honest `planner_failed`/`unsupported` result is acceptable; a conversational voice reply is not.
- Observed: direct `run --task` for all five returns `status=planner_failed`, `changed_files=[]`, empty diff, and planner `unsupported`. Chat returns a voice reply, `run_dirs=0`, `running_task=False`; none starts a task run. `run` is missing from `_TASK_VERBS`, so `_TEST_TASK` including `run` at `:189` cannot be reached through `_TASK_REQUEST`. `Start` is a task verb but is not in `_TEST_TASK`'s verb list; `Execute` is not a task verb.

### 5. Negated code terms in non-code prose still start tasks

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:457-461` (`_has_coding_signal` accepts any `_CODE_TERMS` match without checking negation)
- Prompts: `Fix my bike, not the code.`, `Update my resume, not the database.`
- Expected: non-coding prose gets a voice reply with no task run.
- Observed: `voice.is_task_request` returns `True`. Chat prints `running task` and `planner_failed`, creates 1 run directory per prompt, and does no edit.

### 6. Creative prompts whose object is itself a code word still start tasks

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:112-118` (`_CREATIVE_PROSE`), `voice.py:457-460` (creative exception requires the captured object not to be a code term)
- Prompts: `Write a script for the school play.`, `Make a script for the school play.`, `Write a program for the school concert.`
- Expected: creative writing prose gets a voice reply with no task run.
- Observed: `voice.is_task_request` returns `True`. Chat prints `running task` and `planner_failed`, creates 1 run directory per prompt, and shows no voice reply. `script` and `program` are `_CODE_TERMS`, so the creative exception at `:459-460` does not apply.

### 7. Non-code return subjects without an article still start tasks

- Severity: Medium
- Files/lines: `naroth/naroth_cli/voice.py:207-214` (`_RETURN_SUBJECT` makes the article optional), `voice.py:440-444` (`_has_return_signal` only rejects a non-code subject when the article is present)
- Prompts: `Make mom return the books.`, `Make printer return the paper.`
- Expected: non-coding prose gets a voice reply with no task run.
- Observed: `voice.is_task_request` returns `True`. Chat prints `running task` and `planner_failed`, creates 1 run directory per prompt, and does no edit. The article form `Make the server return the results` is closed, but omitting `the` bypasses the non-code subject check.

## Audit artifact changes

- Added this audit note. No repository test or production file was changed.
