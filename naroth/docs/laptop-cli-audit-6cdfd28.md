# Laptop coding CLI fix audit at `6cdfd28`

- Branch audited: `work/laptop-coding-cli` (read-only detached checkout)
- Exact commit tested: `6cdfd28583ff7711f6af486c7b4b7c16068aa6dc`
- Commit subject: `Fix chat routing for plain function names, test wording, and prose code terms`
- Remote tip confirmed by `cloud_git fetch branch work/laptop-coding-cli`: `FETCH_HEAD` and the detached checkout matched `6cdfd28583ff7711f6af486c7b4b7c16068aa6dc`. The branch was not edited.
- The commit is a fast-forward from `2660843853c25879632ceb50b5fc0bbdee196a24`: one commit changes `naroth/naroth_cli/voice.py` (+35/-22) and `naroth/tests/test_naroth_cli.py` (+207/-0).
- The CLI test file adds 7 regression test methods:
  - `test_voice_and_chat_plain_function_name_return_recipients_run`
  - `test_voice_and_chat_article_before_plain_function_call_runs`
  - `test_voice_and_chat_pass_or_work_with_the_tests_runs`
  - `test_voice_and_chat_standalone_test_run_requests_run_task`
  - `test_voice_and_chat_negated_code_terms_in_prose_not_tasks`
  - `test_voice_and_chat_creative_code_word_objects_not_tasks`
  - `test_voice_and_chat_unarticled_non_code_return_subjects_not_tasks`
- No other production file changed. Probes used temporary toy repositories and isolated temporary `HOME` directories. The disposable checkout and temporary files were removed after the audit.

## Test and audit results

- Target CLI tests (`PYTHONPATH=naroth python3 -B -m unittest discover -s naroth/tests -p test_naroth_cli.py -q`): `Ran 136 tests in 99.061s`, `OK`. The claim of 136 tests and 7 new regression tests is correct.
- `./bin/naroth self-test`: `NAROTH SELF-TEST PASSED`. Baseline tests were `failed`; after-edit tests were `passed`; the real CLI made the edit, recorded the diff, and left the original repo unchanged. The command prints no numeric test count.
- Full 55-case audit script (`python3 -B naroth/audit_laptop_cli.py .audit-cli-6cdfd28`):
  `SUMMARY: 0 PASS (hole still present), 55 FIXED (hole closed), 0 ERROR` (exit 0).
  - In this script, `PASS` means the defect is still present; `FIXED` means the defect is closed.
  - There are no failing or error cases. The earlier 50 cases and the 5 cases from the `29864b3` audit all remain closed.
- The audit script was run unchanged; no new cases were added for this audit.

## The 7 defect groups from `2660843` are closed

| Group | Result at `6cdfd28` |
| --- | --- |
| `Make foo return the result to the caller/user/screen/console.` with `def foo(a, b): return a - b` | FIXED: direct passes all 4 and chat runs all 4 with the correct `return a + b` diff. |
| `Fix the foo().` and `Fix the foo.` | FIXED: direct passes both and chat runs both with the correct diff. |
| `Make add pass with the tests.` and `Make add work with the tests.` | FIXED: direct passes both and chat runs both with the correct diff. |
| `Run the tests.`, `Run my tests.`, `Run all tests.`, `Start the tests.`, `Execute the tests.` | FIXED as routing: chat creates 1 run directory per prompt and prints `running task`; the planner reports `planner_failed`/`unsupported`. Standalone test execution remains unsupported by the planner and is reported honestly. |
| `Fix my bike, not the code.` and `Update my resume, not the database.` | FIXED: both get voice replies with `run_dirs=0`, `running_task=False`. |
| `Write a script for the school play.`, `Make a script for the school play.`, `Write a program for the school concert.` | FIXED: all 3 get voice replies with `run_dirs=0`, `running_task=False`. |
| `Make mom return the books.` and `Make printer return the paper.` | FIXED: both get voice replies with `run_dirs=0`, `running_task=False`. |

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

### 1. Plain function names outside the placeholder list still get voice replies

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:120-124` (`_PLACEHOLDER_FUNCTION_NAMES`), `voice.py:375-385` (`_is_placeholder_name`, `_looks_like_code_name`), `voice.py:451-452` (`_has_return_signal`), `voice.py:497-499` (`is_task_request` article branch)
- Prompts: `Make wobble return the result.`, `Make wobble return the result to the caller.`, `Fix the wobble().`, `Fix the wobble.`
- Toy repo: `def wobble(a, b): return a - b` with tests expecting `wobble(2, 3) == 5` and `wobble(4, 1) == 5`.
- Expected: chat treats each prompt as a task; direct planner supports the target via `make wobble` or `fix the wobble`.
- Observed: direct `run --task` passes all 4 with `status=passed`, `strategy=example-repair`, and the correct `return a + b` diff. Chat gives a voice reply with `run_dirs=0`, `running_task=False`, and no task run. The fix adds only a fixed list of placeholder names (`foo`, `bar`, `baz`, and similar), so other plain function names fail the return-subject and article checks. `Fix wobble.` and `Fix wobble().` work without the article through the bare-repair fallback.

### 2. Negation stripping removes real coding wording after `no`, `not`, or `without`

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:202-204` (`_NEGATED_TOPIC`), `voice.py:455-466` (`_has_coding_signal` removes negation tails before code checks)
- Prompts: `Make add work without errors.`, `Make add pass without errors.`, `Make add handle no arguments.`, `Make add not use the database.`
- Toy repo: `def add(a, b): return a - b` with tests expecting `add(2, 3) == 5` and `add(4, 1) == 5`.
- Expected: chat treats each prompt as a task; direct planner supports `add`.
- Observed: direct `run --task` passes all 4 with `status=passed`, `strategy=example-repair`, and the correct `return a + b` diff. Chat gives a voice reply with `run_dirs=0`, `running_task=False`, and no task run. `_NEGATED_TOPIC` strips from `without`, `no`, or `not` to the end of the clause before `_has_code_call` and `_CODE_TERMS` run, removing the code signal in normal task wording.

### 3. Creative code-word objects without a trailing code term get voice replies

- Severity: Medium
- Files/lines: `naroth/naroth_cli/voice.py:112-118` (`_CREATIVE_PROSE`), `voice.py:466-473` (`_has_coding_signal` creative branch)
- Prompts: `Create a function that adds two numbers.`, `Write a function that adds two numbers.`, `Write a function.`, `Create a function.`
- Expected: route as a task request and let the planner report honest `unsupported`/`planner_failed` when it cannot identify a target function. A voice reply is not correct for a clear coding request.
- Observed: direct `run --task` returns `status=planner_failed`, planner `unsupported`, and no changed files for all 4. Chat returns a voice reply with `run_dirs=0`, `running_task=False`, and never reaches the runner. The new creative check requires a second `_CODE_TERMS` match after the object; for `function` with phrases like `that adds two numbers`, no second code term exists, so the whole code signal is discarded. At `2660843`, these prompts returned `True` from `voice.is_task_request`.

### 4. Non-code return subjects named like task verbs still start tasks

- Severity: Medium
- Files/lines: `naroth/naroth_cli/voice.py:380-385` (`_looks_like_code_name` treats task verbs and code terms as code names), `voice.py:442-452` (`_has_return_signal`)
- Prompts: `Make the copy return the books.`, `Make the update return the results.`, `Make the set return the values.`
- Expected: non-coding prose gets a voice reply with no task run.
- Observed: `voice.is_task_request` returns `True`. Chat prints `running task` and `planner_failed`, creates 1 run directory per prompt, and makes no edit. `copy`, `update`, and `set` are in `_TASK_VERB_NAMES`, so `_looks_like_code_name` accepts them as code subjects in return wording.

### 5. Creative code-word objects with a trailing code term still start tasks

- Severity: Medium
- Files/lines: `naroth/naroth_cli/voice.py:112-118` (`_CREATIVE_PROSE`), `voice.py:466-473` (creative branch accepts when any code term appears after the object)
- Prompts: `Write a script for the school play using a template.`, `Write a program for the concert using a template.`
- Expected: creative writing prose gets a voice reply with no task run.
- Observed: `voice.is_task_request` returns `True`. Chat prints `running task` and `planner_failed`, creates 1 run directory per prompt, and shows no voice reply. `template` is a `_CODE_TERMS` match after the object, so the creative rejection at `:471-472` does not trigger.

## Audit artifact changes

- Added this audit note. No repository test or production file was changed.
