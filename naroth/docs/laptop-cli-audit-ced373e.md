# Laptop coding CLI audit at `ced373e`

- Branch audited: `work/laptop-coding-cli` (read-only detached checkout)
- Exact commit tested: `ced373e8bf18a898aef8c2ed18fbb26a69c85019`
- Commit subject: `Fix laptop CLI chat routing for audited voice defects`
- Parent: `9f056ba9ea9661d36a50d833059dfbae6a3c2f6c`
- Remote tip was confirmed earlier by `cloud_git fetch branch work/laptop-coding-cli`: `6db4b6feb8c2eb1690d3178567a21c8878c36333` is the next commit. The branch was not edited.
- The commit changes 3 files, +594/-32: `naroth/naroth_cli/chat.py` (+42), `naroth/naroth_cli/voice.py` (+281), and `naroth/tests/test_naroth_cli.py` (+303, 12 new test methods).
- Probes used temporary toy repositories and an isolated temporary `HOME`. The disposable checkout and temporary files were removed after the audit.

## Test and audit results

- Target CLI tests (`PYTHONPATH=naroth python3 -B -m unittest discover -s naroth/tests -p test_naroth_cli.py -q`):
  `Ran 153 tests in 138.361s`, `OK` (exit 0). `9f056ba` had 141 tests; the 12 added methods match the 12-test increase.
- `./bin/naroth self-test`: `NAROTH SELF-TEST PASSED`. Baseline tests failed, after tests passed, the real CLI made the edit and recorded the diff, and the original repo stayed unchanged. The command prints no numeric test count.
- Full 55-case audit script (`python3 -B naroth/audit_laptop_cli.py .audit-cli-ced373e`):
  `SUMMARY: 0 PASS (hole still present), 55 FIXED (hole closed), 0 ERROR` (exit 0).
  - In this script, `PASS` means the defect is still present; `FIXED` means the defect is closed.

## Recheck of the 7 defect groups from `9f056ba`

All 7 groups are closed at `ced373e`. Direct `run` and real chat probes on fresh toy repositories agreed with the audit script.

| Group | Result at `ced373e` |
| --- | --- |
| G1 `Make wobble return the result.` / `... to the caller.` / `Fix the wobble().` / `Fix the wobble.` | FIXED: direct passes all 4 (`example-repair`, correct `a - b` -> `a + b`); chat starts the task and passes all 4. |
| G2 `Make window return the result.`, `Fix the window().`, `Fix the window.` | FIXED: direct planner passes all 3; chat starts the task and passes all 3 through the new repo-definition fallback (`chat.py:660-692`, dispatch at `chat.py:720-722`). |
| G3 `Make wobble return the user/item/balance.` | FIXED: direct passes all 3; chat starts the task and passes all 3. |
| G4 `Fix my bike not the code.`, `Update my resume not the database.` | FIXED: chat gives a voice reply, 0 run directories, no task run; direct returns `planner_failed` with no edit. |
| G5 `Make add work without crashing/failing/breaking.` | FIXED: direct passes all 3 (`example-repair`, correct diff); chat starts the task and passes all 3. |
| G6 `Write a new function...`, `Create a Python function...`, `Make a small function...`, `Write a helper function...`, `Build a function...` | FIXED as routing: direct returns `planner_failed`/`unsupported` with no change; chat starts the runner (1 new run directory, `running task`, `planner_failed`), not a voice reply. |
| G7 `Write a script using Python.`, `Make a program using Python.`, `Write a program using Python to add two numbers.`, `Write a script using a database.` | FIXED as routing: direct returns `planner_failed`/`unsupported`; chat starts the runner and reaches `planner_failed`, not a voice reply. Prose `Write a script for the school play using a template to render the scene.` gets a voice reply with 0 runs. |

## Hidden holdout result

Ten hidden toy-repository tasks (the same reusable holdout set as the `9f056ba` audit) ran in fresh temporary repositories through the real CLI with `--level MAX --full-access --json` and no `--allow-tests`. The task definitions stayed outside the repository and the temporary scripts were removed.

| Classification | Count |
| --- | ---: |
| pass | 8 |
| abstain | 2 |
| fail | 0 |

- Passing tasks: operator repair, off-by-one repair, comparison repair, missing stdlib `math` import, multi-file rename, helper extraction, zero-divisor guard, and symbolic even-total list wording.
- For all 8 passes: the right diff and changed files were produced, baseline tests failed, after tests passed with `ran=1`, `failures=0`, `errors=0`, `skipped=0`, an independent rerun on the work copy passed, the original checkout was unchanged, and the report showed `level=MAX`, `full_access.enabled=true`, and `tests.runner=direct-unsandboxed`.
- The 2 abstains were honest (`status=planner_failed`, no changed files, empty diff, original unchanged): unsupported async conversion and a guard value conflicting with repository examples.

## New confirmed defects at `ced373e`

### 1. Broadened task verbs route ordinary `import`/`debug` prose to the task runner

- Severity: Medium
- Files/lines: `naroth/naroth_cli/voice.py:58-64` (`_TASK_VERBS` adds `have|let|debug|test|check|print|show|import|extract|guard|switch|swap`), `voice.py:69-73` (`_TASK_REQUEST`), `voice.py:644-678` (`_has_coding_signal`), `naroth/naroth_cli/chat.py:720-722`.
- Prompts: `Import the groceries.`, `Import my photos.`, `Debug the recipe.`, `Debug my dinner.`
- Expected: non-coding prose gets a voice reply with no task run.
- Observed: `voice.is_task_request` is `True` for all 4; chat starts the task flow, creates 1 run directory per prompt, prints `running task`/`planner_failed`, and makes no edit. Direct `run --task` returns `planner_failed`/`unsupported`.

### 2. Descriptive, outcome, and want-subject patterns route ordinary prose to the task runner

- Severity: Medium
- Files/lines: `naroth/naroth_cli/voice.py:301-316` (`_SUBJECT_DEFECT`), `voice.py:318-328` (`_WANT_SUBJECT_TASK`), `voice.py:356-369` (`_SUBJECT_OUTCOME_TASK`), checks at `voice.py:704-723` gated only by `_is_prose_word` (`voice.py:547-552`) and `_GENERIC_TARGET_NAMES`.
- Prompts: `The weather is wrong.`, `The economy is broken.`, `The soup is wrong.`, `My internet is failing.`, `The price is off.`, `I want the wifi to work.`, `Make the wifi work.`
- Expected: a voice reply with no task run.
- Observed: `voice.is_task_request` is `True` for all 7; chat starts the task flow, creates 1 run directory per prompt, and ends in `planner_failed` with no edit. The finite prose-word list does not contain `weather`, `economy`, `soup`, `internet`, `price`, or `wifi`.

### 3. `_WITHOUT_RESULT` matches any subject, including non-code objects

- Severity: Medium
- Files/lines: `naroth/naroth_cli/voice.py:271-275` (`_WITHOUT_RESULT`), `voice.py:651-652` (`_has_coding_signal` returns `True` immediately on this match).
- Prompts: `Make my bike work without crashing.`, `Make my dinner work without failing.`
- Expected: a voice reply with no task run.
- Observed: both have `voice.is_task_request == True`; chat creates 1 run directory per prompt, prints `running task`/`planner_failed`, and makes no edit. This closes G5 for coding subjects but matches non-coding subjects too.

### 4. No-article negation still starts tasks

- Severity: Medium
- Files/lines: `naroth/naroth_cli/voice.py:265-269` (`_NEGATED_TOPIC` only strips `not` when followed by an article/possessive such as `the`, `a`, `my`), `voice.py:648-661` (`_has_coding_signal`).
- Prompts: `Fix my bike not code.`, `Update my resume not the database.`
- Expected: a voice reply with no task run.
- Observed: `Update my resume not the database.` now gets a voice reply (0 runs). `Fix my bike not code.` still has `voice.is_task_request == True`; chat starts the task flow, creates 1 run directory, reaches `planner_failed`, and makes no edit. The article form from G4 is closed; the no-article form remains open.

### 5. Clear program/script requests still get voice replies

- Severity: Medium (remaining hole; not fixed by this patch)
- Files/lines: `naroth/naroth_cli/voice.py:115-126` (`_CREATIVE_PROSE`/`_CREATIVE_STOP`), `voice.py:133-135` (`_AMBIGUOUS_CREATIVE_WORK_TERMS`), `voice.py:661-678` (ambiguous object returns `False` when no language/using/acceptable tail is recognized).
- Prompts: `Write a program that adds two numbers.`, `Write a script that adds two numbers.`, `Create a program to add two numbers.`, `Make a script to add two numbers.`
- Expected: route as a task request and let the runner give an honest `planner_failed`/`unsupported`.
- Observed: all 4 get a voice reply with `run_dirs=0`, `running_task=False`; direct `run --task` returns `planner_failed`/`unsupported` with no edit. These are clear coding requests that never reach the runner.

## Carried into `6db4b6f`

`voice.py` and `chat.py` did not change between `ced373e` and `6db4b6f`. The same `voice.is_task_request` results were rechecked at `6db4b6f` (14 `True` and 5 `False` on the 19 prompts above). The 5 new routing defect groups therefore remain at `6db4b6f`.

## Not verified / limits

- No full project-wide test suite was run; only the CLI test file and `./bin/naroth self-test` were run for this tip.
- The new defect probes used toy repositories and direct/chat CLI probes; no real user repository was touched.

## Audit artifact changes

- Added this audit note. No repository test or production file was changed.
