# Laptop coding CLI fix audit at `9f056ba`

- Branch audited: `work/laptop-coding-cli` (read-only detached checkout)
- Exact commit tested: `9f056ba9ea9661d36a50d833059dfbae6a3c2f6c`
- Commit subject: `Fix chat routing for arbitrary function names, coding negation, and creative code words`
- Remote tip confirmed by `cloud_git fetch branch work/laptop-coding-cli`: `FETCH_HEAD` and the detached checkout matched `9f056ba9ea9661d36a50d833059dfbae6a3c2f6c`. The branch was not edited.
- The commit is a fast-forward from `6cdfd28583ff7711f6af486c7b4b7c16068aa6dc`: one commit changes `naroth/naroth_cli/voice.py` (+66/-8) and `naroth/tests/test_naroth_cli.py` (+150/-0).
- The CLI test file adds 5 regression test methods:
  - `test_voice_and_chat_non_placeholder_plain_function_name_runs`
  - `test_voice_and_chat_negation_keeps_coding_wording_runs`
  - `test_voice_and_chat_creative_function_object_runs_task`
  - `test_voice_and_chat_article_task_verb_return_subjects_not_tasks`
  - `test_voice_and_chat_creative_code_word_with_using_template_not_tasks`
- No other production file changed. Probes used temporary toy repositories and isolated temporary `HOME` directories. The disposable checkout and temporary files were removed after the audit.

## Test and audit results

- Target CLI tests (`PYTHONPATH=naroth python3 -B -m unittest discover -s naroth/tests -p test_naroth_cli.py -q`): `Ran 141 tests in 75.297s`, `OK`. The claim of 141 tests and 5 new regression tests is correct.
- `./bin/naroth self-test`: `NAROTH SELF-TEST PASSED`. Baseline tests were `failed`; after-edit tests were `passed`; the real CLI made the edit, recorded the diff, and left the original repo unchanged. The command prints no numeric test count.
- Full 55-case audit script (`python3 -B naroth/audit_laptop_cli.py .audit-cli-9f056ba`):
  `SUMMARY: 0 PASS (hole still present), 55 FIXED (hole closed), 0 ERROR` (exit 0).
  - In this script, `PASS` means the defect is still present; `FIXED` means the defect is closed.
  - There are no failing or error cases. All earlier cases remain closed.
- The audit script was run unchanged; no new cases were added for this audit.

## The 5 defect groups from `6cdfd28` are closed

| Group | Result at `9f056ba` |
| --- | --- |
| `Make wobble return the result.`, `Make wobble return the result to the caller.`, `Fix the wobble().`, `Fix the wobble.` with `def wobble(a, b): return a - b` | FIXED: direct passes all 4 and chat runs all 4 with the correct `return a + b` diff. |
| `Make add work without errors.`, `Make add pass without errors.`, `Make add handle no arguments.`, `Make add not use the database.` | FIXED: direct passes all 4 and chat runs all 4 with the correct `return a + b` diff. |
| `Create a function that adds two numbers.`, `Write a function that adds two numbers.`, `Write a function.`, `Create a function.` | FIXED as routing: direct returns `planner_failed`/`unsupported`; chat creates 1 run directory per prompt and reaches the runner with `running task` and `planner_failed`, not a voice reply. |
| `Make the copy return the books.`, `Make the update return the results.`, `Make the set return the values.` | FIXED: all 3 get voice replies with `run_dirs=0`, `running_task=False`. |
| `Write a script for the school play using a template.`, `Write a program for the concert using a template.` | FIXED: both get voice replies with `run_dirs=0`, `running_task=False`. |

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

The 8 passing tasks covered operator, off-by-one, and comparison example repairs; missing stdlib import insertion; multi-file function rename; helper extraction; a nonzero zero-divisor guard; and symbolic list wording.

For all 8 passing tasks:

- Baseline tests failed, and after-edit tests passed with `ran=1`, `failures=0`, `errors=0`, and `skipped=0`.
- An independent re-run of the configured command on a disposable copy of each edited work copy passed with `Ran 1 test`, `OK`, and no skipped tests.
- The actual diffs and changed files matched the required changes, and the work-copy contents matched the expected results.
- The original toy checkout stayed unchanged.
- Reports showed `level=MAX`, `full_access.enabled=true`, and `tests.runner=direct-unsandboxed`.

Both abstain tasks were honest abstains: an unsupported async conversion request and a task guard value that conflicts with the repository example. Both returned `status=planner_failed` with planner `unsupported`, no changed files, empty diff, baseline and after tests `not_run`, and an unchanged original checkout.

## New confirmed defects

### 1. Article-led return wording for an arbitrary plain function name gets a voice reply

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:493-499` (`_has_return_signal` article branch)
- Prompts: `Make the wobble return the result.`, `Make the wobble() return the result.`
- Toy repo: `def wobble(a, b): return a - b` with tests expecting `wobble(2, 3) == 5` and `wobble(4, 1) == 5`.
- Expected: chat treats each prompt as a task; direct planner supports the target.
- Observed: direct `run --task` passes both with `status=passed`, `strategy=example-repair`, and the correct `return a + b` diff. Chat gives a voice reply with `run_dirs=0`, `running_task=False`, and no task run. The article branch accepts only code-shaped names, placeholder names, or code terms, so arbitrary function names fail even though the no-article forms now work.

### 2. Function names that match the hardcoded prose word list get voice replies

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:152-165` (`_NON_CODE_PLAIN_WORDS`), `voice.py:410-418` (`_is_prose_word`), `voice.py:448-450` (article call skip), `voice.py:493-504` (`_has_return_signal`), `voice.py:553-557` (bare repair article branch)
- Prompts: `Make window return the result.`, `Fix the window().`, `Fix the window.`
- Toy repo: `def window(a, b): return a - b` with tests expecting `window(2, 3) == 5` and `window(4, 1) == 5`.
- Expected: chat treats each prompt as a task; direct planner supports the target via `make window` or `fix the window`.
- Observed: direct `run --task` passes all 3 with `status=passed`, `strategy=example-repair`, and the correct `return a + b` diff. Chat gives a voice reply with `run_dirs=0`, `running_task=False`, and no task run. `window` is in `_NON_CODE_PLAIN_WORDS`, so the article call, return subject, and bare-repair article checks all reject it.

### 3. Arbitrary function return nouns outside the hint list get voice replies

- Severity: Medium
- Files/lines: `naroth/naroth_cli/voice.py:205-210` (`_RETURN_VALUE_HINT`), `voice.py:500-504` (`_has_return_signal` final fallback)
- Prompts: `Make wobble return the user.`, `Make wobble return the item.`, `Make wobble return the balance.`
- Toy repo: `def wobble(a, b): return a - b` with tests expecting `wobble(2, 3) == 5` and `wobble(4, 1) == 5`.
- Expected: chat treats each prompt as a task; direct planner supports `wobble`.
- Observed: direct `run --task` passes all 3 with `status=passed`, `strategy=example-repair`, and the correct diff. Chat gives a voice reply with `run_dirs=0`, `running_task=False`, and no task run. After rejecting code-like and prose subjects, `_has_return_signal` requires a noun from the finite `_RETURN_VALUE_HINT` list; `user`, `item`, and `balance` are not in it.

### 4. No-comma negation still starts tasks

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:230-234` (`_NEGATED_TOPIC` requires a comma before `not`)
- Prompts: `Fix my bike not the code.`, `Update my resume not the database.`
- Expected: non-coding prose gets a voice reply with no task run.
- Observed: `voice.is_task_request` returns `True`. Chat prints `running task` and `planner_failed`, creates 1 run directory per prompt, and makes no edit. The comma forms `Fix my bike, not the code.` and `Update my resume, not the database.` are closed.

### 5. Coding tasks with `without crashing`, `without failing`, or `without breaking` get voice replies

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:230-234` (`_NEGATED_TOPIC` no longer handles `without`), `voice.py:507-530` (`_has_coding_signal` does not recognize these result words)
- Prompts: `Make add work without crashing.`, `Make add work without failing.`, `Make add work without breaking.`
- Toy repo: `def add(a, b): return a - b` with tests expecting `add(2, 3) == 5` and `add(4, 1) == 5`.
- Expected: chat treats each prompt as a task; direct planner supports `add`.
- Observed: direct `run --task` passes all 3 with `status=passed`, `strategy=example-repair`, and the correct `return a + b` diff. Chat gives a voice reply with `run_dirs=0`, `running_task=False`, and no task run. `crashing`, `failing`, and `breaking` are not in `_CODE_TERMS`, and no other coding signal remains in the prompt.

### 6. Function-building prompts with a modifier after the article get voice replies

- Severity: Medium
- Files/lines: `naroth/naroth_cli/voice.py:112-118` (`_CREATIVE_PROSE` captures the first word after the article as the object), `voice.py:518-523` (`_has_coding_signal` rejects when that object is not code-like), `voice.py:58-63` (`_TASK_VERBS` lacks `build`)
- Prompts: `Write a new function that adds two numbers.`, `Create a Python function that adds two numbers.`, `Make a small function that adds two numbers.`, `Write a helper function that adds two numbers.`
- Expected: route as a task request and let the runner report honest `planner_failed`/`unsupported`; a voice reply is not correct for a clear coding request.
- Observed: direct `run --task` returns `status=planner_failed`, planner `unsupported`, and no changed files for all 4. Chat returns a voice reply with `run_dirs=0`, `running_task=False`, and never reaches the runner. `_CREATIVE_PROSE` captures `new`, `Python`, `small`, or `helper` as the object instead of `function`, and `_looks_like_code_name` rejects each one.
- Additional prompt: `Build a function that adds two numbers.` behaves the same way because `build` is missing from `_TASK_VERBS`; direct returns `planner_failed`/`unsupported`, while chat gives a voice reply with 0 runs.

### 7. Decorative `using` phrase handling both drops coding terms and keeps prose tails

- Severity: Medium
- Files/lines: `naroth/naroth_cli/voice.py:125-131` (`_USING_PHRASE`), `voice.py:524-528` (creative branch strips `using ...` before rechecking code terms)
- Coding prompts that get voice replies: `Write a script using Python.`, `Make a program using Python.`, `Write a program using Python to add two numbers.`, `Write a script using a database.`
  - Expected: route to the task runner and report honest `planner_failed`/`unsupported`.
  - Observed: direct `run --task` returns `status=planner_failed`, planner `unsupported`, no changed files; chat returns a voice reply with `run_dirs=0`, `running_task=False`. Stripping `using ...` removes the only code term after the ambiguous `script`/`program` object.
- Prose prompt that still starts a task: `Write a script for the school play using a template to render the scene.`
  - Expected: creative writing prose gets a voice reply with no task run.
  - Observed: direct returns `planner_failed`/`unsupported`; chat creates 1 run directory, prints `running task` and `planner_failed`, and makes no edit. `_USING_PHRASE` stops before `to`, leaving `render` from the prose tail as a `_CODE_TERMS` match after the ambiguous object.

## Audit artifact changes

- Added this audit note. No repository test or production file was changed.
