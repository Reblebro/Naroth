# Laptop coding CLI fix audit at `29864b3`

- Branch audited: `work/laptop-coding-cli` (read-only detached checkout)
- Exact commit tested: `29864b33c287381e0759e44f7297098bf44bc964`
- Commit subject: `Fix chat routing for prose calls, return wording, and bare repairs`
- Remote tip confirmed by `cloud_git fetch branch work/laptop-coding-cli`: `FETCH_HEAD` and the detached checkout matched `29864b33c287381e0759e44f7297098bf44bc964` (re-fetched after testing; still the same hash).
- Diff audited: `d845db01e6c8e8fe53c94078154524bccdd3ffdf..29864b33c287381e0759e44f7297098bf44bc964`. One commit changes `naroth/naroth_cli/voice.py` and `naroth/tests/test_naroth_cli.py` (+227/-54). It adds five test methods:
  - `test_voice_and_chat_article_before_call_more_verbs_runs`
  - `test_voice_and_chat_return_wording_more_supported_runs`
  - `test_voice_non_coding_more_prose_parentheticals_not_tasks`
  - `test_voice_non_coding_return_results_more_subjects_not_tasks`
  - `test_voice_non_coding_bare_repair_objects_not_tasks`
- No other production file changed. The CLI branch was not edited. Probes used temporary toy repositories and isolated temporary `HOME` directories. The disposable checkout and temporary files were removed after the audit.

## Audit result

All five defects recorded in the `d845db0` audit are closed. The original 50 audit cases all report `FIXED`; no regression was found. Five new defect cases were confirmed and added to the audit script.

- Target CLI tests (`PYTHONPATH=naroth python3 -B -m unittest discover -s naroth/tests -p test_naroth_cli.py -q`): `Ran 123 tests in 75.026s`, `OK` (was 118 tests at `d845db0`; this commit adds 5 test methods).
- `./bin/naroth self-test`: `NAROTH SELF-TEST PASSED`; the real CLI edited the toy repo, baseline tests were `failed`, after tests were `passed`, and the original repo stayed unchanged. The command prints no numeric test count.
- Full audit script at the exact tip before adding new cases: `SUMMARY: 0 PASS (hole still present), 50 FIXED (hole closed), 0 ERROR`.
- Full audit script after adding 5 new cases (55 cases total): `SUMMARY: 5 PASS (hole still present), 50 FIXED (hole closed), 0 ERROR`.
  - In this script, `PASS` means the defect is still present; `FIXED` means the defect is closed.
  - All 50 earlier cases, including the 5 `d845db0` cases, are among the 50 `FIXED` results. No regression was found.
  - New cases are `PASS` because their defects are still present; they are listed below and in the script.

Audit command run from `work/accuracy-auditor`:

```bash
python3 -B naroth/audit_laptop_cli.py .audit-cli-29864b3
```

## The five prior defects are closed

| Prior case | Result |
| --- | --- |
| `voice_article_before_call_more_verbs_not_run` | FIXED: `Make the add() work.`, `Make the add (a, b) work.`, `Keep the add() working.`, `Use the add() in main.`, and `Make the add() return the correct result.` all pass direct and run in chat. |
| `voice_return_wording_more_supported_not_run` | FIXED: `Make add return the answer.`, `Make add return the total.`, `Make add return the correct result.`, and `Make add return the correct value.` all pass direct and run in chat. |
| `voice_more_prose_parentheticals_runs_task` | FIXED: `fix kitchen(quick)`, `clean room(quick)`, `fix the kitchen(quick)`, and `write a very short daily post(quick)` get voice replies with zero run directories. |
| `voice_return_results_more_non_coding_runs_task` | FIXED: `make the teacher return the results to the office`, `make the office return the values to the teacher`, and `make the team return the results to the coach` get voice replies with zero run directories. |
| `voice_bare_repair_non_coding_objects_runs_task` | FIXED: `Fix my car.`, `Correct my answer.`, `Repair the road.`, and `Update the menu.` get voice replies with zero run directories. |

The earlier fixed cases, including dash/semicolon/em dash leading context, function-space empty parentheses, bare-repository `HOME` state safety, levels, voices, saved state, auto-scan, `/repo`, status, plain output, and `MAX` uppercase behavior, still report `FIXED`.

## New confirmed defects

### 1. Prose parentheticals with empty, quoted, or comma arguments still start tasks

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:110-119` (`_NON_CODE_CALL_NAMES`), `voice.py:351-374` (`_has_code_call`)
- Repro: enter each in chat with a valid toy repository and `--plain --allow-tests`:
  ```text
  Write a post()
  Write a note()
  Write a summary()
  Write a menu()
  Write a note('quick')
  Write a post(short, funny)
  Add a note()
  ```
- Expected: all seven are non-coding text; each gets a voice reply, creates no run directory, and does not call the planner.
- Observed: each returns `True` from `voice.is_task_request`. Chat prints `running task` and `planner_failed`, creates seven run directories, and shows no voice panel (`rc=0`, `run_dirs=7`, `running_task=True`, `planner_failed=True`, `voice_panels=0`). `_has_code_call` returns `True` immediately for any empty-argument call whose name is not in the finite `_NON_CODE_CALL_NAMES` list, for any quoted argument, and for any comma-separated argument list. The finite list lacks `post`, `note`, `summary`, `menu`, `email`, `memo`, `review`, `tweet`, `slogan`, `sonnet`, `ballad`, `sketch`, `portrait`, `list`, `plan`, and `schedule`.
- Audit case: `voice_empty_or_quoted_prose_call_runs_task`.

### 2. Non-code return subjects with code terms or code recipients still start tasks

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:150-160` (`_RETURN_CONTEXT`), `voice.py:161-165` (`_CODE_CONTEXT`), `voice.py:166-168` (`_RECIPIENT_TAIL`), `voice.py:183-191` (`_RETURN_SUBJECT`), `voice.py:377-390` (`_has_return_signal`), `voice.py:393-404` (`_has_coding_signal`)
- Repro: enter each in chat with a valid toy repository and `--plain --allow-tests`:
  ```text
  Make the teacher return the results after the test
  Make the teacher return the results to the website
  Make the teacher return the results to the server
  Make the teacher return the results to the class
  Make the server return the results
  Write a poem for my class.
  ```
- Expected: all six are non-coding text and get voice replies with no run directories.
- Observed: each returns `True` from `voice.is_task_request`. Chat prints `running task` and `planner_failed`, creates six run directories, and shows no voice panel (`rc=0`, `run_dirs=6`, `running_task=True`, `planner_failed=True`, `voice_panels=0`). `_has_return_signal` accepts a non-code subject when `_has_code_context` matches words such as `test`; `_CODE_TERMS` also matches words such as `website`, `server`, `class`, and `code` anywhere in the sentence, so the non-code subject check is bypassed. `_RECIPIENT_TAIL` only rejects `to <article> <word>` for the return signal, but `_CODE_TERMS` still accepts the sentence when the recipient is a code term.
- Audit case: `voice_non_code_return_with_code_context_runs_task`.

### 3. Bare repair of plain objects named like task verbs still starts tasks

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:74` (`_TASK_VERB_NAMES`), `voice.py:192-199` (`_BARE_REPAIR_TASK`), `voice.py:324-338` (`_looks_like_code_name`), `voice.py:406-424` (`is_task_request`)
- Repro: enter each in chat with a valid toy repository and `--plain --allow-tests`:
  ```text
  Fix the handle.
  Fix the set.
  Fix the copy.
  Fix the update.
  Fix the change.
  Fix the return.
  Fix the handle on the door.
  ```
- Expected: all seven are non-coding text and get voice replies with no run directories.
- Observed: each returns `True` from `voice.is_task_request`. Chat prints `running task` and `planner_failed`, creates seven run directories, and shows no voice panel (`rc=0`, `run_dirs=7`, `running_task=True`, `planner_failed=True`, `voice_panels=0`). `_looks_like_code_name` returns `True` for any word in `_TASK_VERB_NAMES`, so plain nouns that are also task verbs (`handle`, `set`, `copy`, `move`, `support`, `update`, `change`, `return`, `add`, `make`, `use`, `keep`, `write`, `create`, `delete`, `remove`, `clean`, `start`, `stop`, `apply`, `allow`, `enable`, `disable`) pass the bare-repair check.
- Audit case: `voice_bare_repair_task_verb_objects_runs_task`.

### 4. Supported tasks with a code recipient after return or `pass the tests` get voice replies

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:166-168` (`_RECIPIENT_TAIL`), `voice.py:169-181` (`_TEST_TASK`), `voice.py:183-191` (`_RETURN_SUBJECT`), `voice.py:377-390` (`_has_return_signal`), `voice.py:393-404` (`_has_coding_signal`)
- Repro: compare direct `run --task` with the interactive chat line for each prompt:
  ```text
  Make add pass the tests.
  Make add return the result to the caller.
  Make add return the value to the user.
  Make add return the result to the screen.
  Make add return the result to the console.
  ```
- Expected: each direct-supported task runs in chat and passes.
- Observed: direct `run --task` passes all five with `status=passed`. Chat gives five voice replies and creates no run directory (`chat_rc=0`, `new_runs=0`, `chat_passed=0`, `voice_panels=5`). `_RECIPIENT_TAIL` rejects any `to <article> <word>` tail, including code recipients such as `caller`, `user`, `screen`, and `console`. `_TEST_TASK` requires the test noun directly after the leading verb, so `Make add pass the tests.` does not match; `_CODE_TERMS` has no `tests` entry, and `_CODE_CONTEXT` is not consulted directly by `_has_coding_signal`.
- Additional routing false negatives: `Ensure add returns the result.`, `Support add returning the result.`, `Improve add to return the result.`, `Simplify add to return the result.`, `Create add to return the result.`, `Write add to return the result.`, `Handle add returning the result.`, `Enable add to return the result.`, `Apply add returning the result.`, `Alter add to return the result.`, `Keep add returning the result.`, and `Use add to return the result.` all return `False` from `voice.is_task_request` because `_RETURN_SUBJECT` has a finite leading-verb list. Direct `run --task` currently returns `planner_failed` for those, so they are not in the supported-task audit case.
- Audit case: `voice_return_recipient_and_pass_tests_not_run`.

### 5. Supported bare repair and return tasks for a plain function name get voice replies

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:324-338` (`_looks_like_code_name`), `voice.py:377-390` (`_has_return_signal`), `voice.py:406-424` (`is_task_request`)
- Repro: use a toy repo with `def foo(a, b): return a - b` and a test that expects `foo(2, 3) == 5`, then compare direct `run --task` with the interactive chat line:
  ```text
  Fix foo.
  Make foo return the result.
  Fix foo so it returns the result.
  ```
- Expected: each direct-supported task runs in chat and passes.
- Observed: direct `run --task` passes all three with `status=passed`. Chat gives three voice replies and creates no run directory (`chat_rc=0`, `new_runs=0`, `chat_passed=0`, `voice_panels=3`). `_looks_like_code_name` accepts only names with a dot, underscore, digit, camelCase, or a finite verb/code term; plain function names such as `foo`, `calc`, `helper`, `sum`, `total`, `main`, and `run` are rejected. `Fix foo.` therefore fails the bare-repair check, and `Make foo return the result.` fails the return-subject check because the subject is not code-shaped and the text has no code context.
- Audit case: `voice_plain_function_name_not_run`.

## Non-coding checks after removing finite word lists

- Status questions and short prose commands still get voice replies. A 14-prompt chat run with `What is the status?`, `What is the status of the repo?`, `Update status`, `Show status`, `Write a poem.`, `Make me a sandwich.`, `Write a short story.`, `Write a letter.`, `Make a list.`, `Write a joke.`, `Write a haiku about the rain.`, `Write a song about summer.`, `Write a story about a dog.`, and `Write a poem for my mom.` returned `rc=0`, `run_dirs=0`, `running=0`, and `voice_panels=14`.
- Creative writing prompts that contain a code term still slip through: `Write a poem for my class.` starts a task because `class` is in `_CODE_TERMS`. `Make me a website.` and `Make me a website for my bakery.` also return `True` because `website` is in `_CODE_TERMS`.
- Other nearby variants that behaved correctly: `Write a note(quick)`, `Write a post(quick)`, `Write a summary(quick)`, `Write a menu(quick)`, `Write a plan(quick)`, `Write a list(quick)`, `Write a schedule(quick)`, `Write a post about the update(quick)`, `Write a note about the change(quick)`, and `Write a poem about the bug(quick)` all return `False` from `voice.is_task_request`. Return wording variants such as `Make add return the very final correct result.`, `Make add return a single small numeric value.`, `Make add return the computed answer.`, `Make add return the final output.`, `Make add return the expected value.`, `Make add return the right answer.`, and `Make add return the correct output.` all return `True`.

## Audit artifact changes

- Added five probe cases to `naroth/audit_laptop_cli.py`:
  - `voice_empty_or_quoted_prose_call_runs_task`
  - `voice_non_code_return_with_code_context_runs_task`
  - `voice_bare_repair_task_verb_objects_runs_task`
  - `voice_return_recipient_and_pass_tests_not_run`
  - `voice_plain_function_name_not_run`
- Added this audit note.
