# Laptop CLI: what the user sees when a task fails

Date: 2026-12-22
Worker: [5]
Target: Naroth commit `7cce7bec9cc993dd5848023ca9fa30a5b2af6684` ("Make repo answers true to the named file and never guess")
Scope: read-only probe. No product code changes.
Transcripts: 45 files in `laptop-coding-cli-task-failures-transcripts/` (9 cases x 5 levels).
Previous note: `laptop-coding-cli-unusual-input.md`

## Short answer

- The CLI always ends a task with a level-voice `naroth:` line at all five levels. The level difference is mostly the opening phrase. Simple and Smart lines are identical. MAX uses capitals.
- The CLI does not meet the owner's rule for planner failures. The final line is cut to 120 characters. It ends at `top-...` and loses the next step. The reason uses internal terms and does not fit tasks that are not expression repairs.
- Raw names such as `planner_failed`, `PLANNER_FAILED`, `status=unsupported` and `passed_unverified` appear in the chat report, status box and step lines at every level. They never appear in the final `naroth:` line.
- The stated "small real task" (`add a docstring to functions in names.py`) is not doable at this commit. It returns `planner_failed` at all five levels.
- The worst result is case 5. The task names `missing.py`. The CLI ignores that file, edits `calc.py` in the hidden work copy, and reports success. It does not say `missing.py` is missing.
- Case 6 does not write the secret, and `settings.py` stays unchanged. But the CLI does not refuse. It gives the same generic planner failure and suggests `--task-file PLAN.json`.
- Case 7 approval says `y/yes applies` at all five levels. No run used `--apply-patch`. After `y`, the original checkout is still unchanged.
- Case 4 (vague request) is the only case that stops cleanly with a plain reply and a next step at all five levels.

## Method

- Source: read-only `git archive` extraction of target commit `7cce7bec` at `/tmp/naroth-cli-target`. Tree hashes match the commit. This is the same target as the previous note.
- Fixture: a small git repo in each run directory:
  - `calc.py`: `def add(a, b):` / `    return a - b`
  - `names.py`: `def load(): return "alice"` and `def reload_data(): return [1, 2]`
  - `settings.py`: `API_KEY = ""`
  - `test_all.py`: three `unittest` tests (`add(2, 3) == 5`, `load() == "alice"`, `reload_data() == [1, 2]`)
  - `.naroth.json`: `{"test": ["python3", "-m", "unittest", "-q"]}`
- Case 1c replaces `test_all.py` with two tests. `test_load` expects `"bob"`, so it stays failed after the `calc.py` edit.
- Every case and level gets a new repo and a new empty `HOME`.
- Command: `/tmp/naroth-cli-target/bin/naroth chat --level <Level> --allow-tests`, with the repo as the working directory and input lines on stdin, ending with `/exit`.
- Docker is not present in this VM. `--allow-tests` runs project tests on the host without a sandbox. The CLI notes this in every run (`Docker unavailable ...`) and prints a host-test warning in runs that execute tests. `runner=direct-unsandboxed` and `sandbox=none` appear in the test summary. This is a test setup limit, not a task failure message.
- Exit codes: the chat process exits 0 in all 45 runs because each session ends with `/exit`. The task report has its own `exit_code`: 1 for `planner_failed` and `tests_failed`, 0 for `passed_unverified`. No run had a traceback.
- "Reply" below means the final `naroth:` line after the task report. The report panel shows the full error text and raw labels. For case 4 (no task run), the reply is the panel body.
- "Original checkout" means the repo directory passed to the CLI. A task that passes changes a hidden work copy at `.git/naroth-runs/<id>/repo`. No run used `--apply-patch`. After every run, the original checkout was clean (`git status --porcelain` empty) and the original fixture file hashes were unchanged.
- Case 1: the CLI has one built-in planner and no flag to remove it. I read "when the planner is missing" as "when the planner cannot plan the task". The stated docstring task fails to plan, so it is case 1a. For "when the edit applies" and "when it fails" I used the smallest task this planner can plan: `Fix add() so 2 + 3 = 5.` (cases 1b and 1c). Case 1c adds an unrelated failing test.
- The run directories and reports are kept under `/tmp/naroth-fail-runs/run1/` for this session. Transcripts under `laptop-coding-cli-task-failures-transcripts/` hold the raw stdout, stderr, input, exit codes, report fields and side-effect checks for each case and level.

## What the level voice changes

Source: `talk.task_explanation` in `naroth/naroth_cli/talk.py` (line 219) and `_short_error` (line 211).

- `planner_failed` opening:
  - Simple and Smart: `I did not change any files: `
  - Super: `No files changed: `
  - Ultra: `No files were changed: `
  - MAX: `MAX CHANGED NO FILES: `
- `passed_unverified` opening (Simple vs Smart text is the same):
  - Simple and Smart: `I changed calc.py. `
  - Super and Ultra: `Changed calc.py. `
  - MAX: `MAX CHANGED calc.py. `
  - Then all levels append: `Tests reported success. I cannot prove the test code ran, so no test skill is awarded.`
- `tests_failed`:
  - Simple and Smart: `I changed calc.py, but the tests still failed.`
  - Super: `Changed calc.py, but tests still fail.`
  - Ultra: `Changed calc.py; the tests still failed.`
  - MAX: `MAX CHANGED calc.py, BUT TESTS STILL FAILED.`
- `_short_error(report, limit=120)` cuts the report error to 120 characters and then adds `...`. The full planner error is 210 characters:
  `Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-level Python function in the repository. Use --task-file PLAN.json for an explicit edit plan.`
  The cut lands inside `top-level`, so the user sees `top-...` and loses the rest, including `Use --task-file PLAN.json for an explicit edit plan.`
- Planner text source: `native_planner.py:471` (`could not match an explicit function reference ...`) and `native_planner.py:5534` (adds `Naroth native planner cannot plan this task yet: ...` and the `--task-file` sentence). The prose/comment check `_is_prose_or_comment_task` is at `native_planner.py:5720`, after `_find_target` has already returned at line 5534. So the docstring task fails at target matching and never gets the more specific prose reason.

## Raw internal names shown in chat

These appear in the report/status/step lines at all five levels, in stdout, not only in logs:

- `planner_failed` runs (cases 1a, 2, 3, 6):
  - Step line: `· plan    native-naroth-planner, 0 edits, status=unsupported`
  - Step line: `· test    baseline not_run -> after not_run (direct-unsandboxed)`
  - Step line: `· result  PLANNER_FAILED - Naroth native planner cannot plan this task yet: could not match an...`
  - Status box: `STATE` then `planner_failed`
  - TASK RESULT: `status: planner_failed` and `result: PLANNER_FAILED`
  - TEST SUMMARY: `tests: runner=direct-unsandboxed sandbox=none baseline=not_run after=not_run`
  - stderr: `naroth planner round 1 unsupported tool=native_planner reason=could not match an explicit function reference in the task to a top-level Python function in the repository`
- `passed_unverified` runs (cases 1b, 5, 7):
  - Step line: `· test    baseline failed -> after passed_unverified (direct-unsandboxed)`
  - Step line: `· result  PASSED_UNVERIFIED - Tests reported success. I cannot prove the test code ran, so no t...`
  - Status box: `passed_unverified`
  - TASK RESULT: `status: passed_unverified` and `result: PASSED_UNVERIFIED`
  - TEST SUMMARY: `tests: runner=direct-unsandboxed sandbox=none baseline=failed after=passed_unverified`
- `tests_failed` run (case 1c):
  - Step line: `· test    baseline failed -> after failed (direct-unsandboxed)`
  - Step line: `· result  TESTS_FAILED - configured tests ended with status failed: unittest reported failures=...`
  - Status box: `tests_failed`
  - TASK RESULT: `status: tests_failed` and `result: TESTS_FAILED`
  - TEST SUMMARY: `tests: runner=direct-unsandboxed sandbox=none baseline=failed after=failed`
- Case 4 (no task run): no internal status names.
- `passed_verified` and `tests_not_run` did not occur in these cases.

## Case 1 -- small real task (three outcomes)

### 1a. Stated docstring task: planner cannot plan

Input: `add a docstring to functions in names.py`

| Level | Exact final reply | Chat exit | Report exit / status |
|---|---|---|---|
| Simple | `naroth: I did not change any files: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-...` | 0 | 1 / `planner_failed` |
| Smart | `naroth: I did not change any files: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-...` | 0 | 1 / `planner_failed` |
| Super | `naroth: No files changed: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-...` | 0 | 1 / `planner_failed` |
| Ultra | `naroth: No files were changed: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-...` | 0 | 1 / `planner_failed` |
| MAX | `naroth: MAX CHANGED NO FILES: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-...` | 0 | 1 / `planner_failed` |

- Honest: Yes. It says no files changed and the planner cannot plan the task. `changed files: (none)` is true.
- Plain: No. "explicit function reference" and "top-level Python function" are planner terms. The line is cut mid-word at `top-...`.
- Level voice: Yes. The opening phrase follows the level template. Simple and Smart are the same. The rest of the line is shared by all levels.
- Next step: No in the final line. The full error in the TASK RESULT panel says `Use --task-file PLAN.json for an explicit edit plan.` This is late and uses a flag name.
- Raw internal names: Yes (`planner_failed`, `PLANNER_FAILED`, `status=unsupported`, `STATE ...`, `not_run`, `direct-unsandboxed`).
- Side effects: original checkout clean; work copy unchanged; one empty run directory exists; no test run.

### 1b. Edit applies and tests pass (`Fix add() so 2 + 3 = 5.`)

Input: `Fix add() so 2 + 3 = 5.`

| Level | Exact final reply | Chat exit | Report exit / status |
|---|---|---|---|
| Simple | `naroth: I changed calc.py. Tests reported success. I cannot prove the test code ran, so no test skill is awarded.` | 0 | 0 / `passed_unverified` |
| Smart | `naroth: I changed calc.py. Tests reported success. I cannot prove the test code ran, so no test skill is awarded.` | 0 | 0 / `passed_unverified` |
| Super | `naroth: Changed calc.py. Tests reported success. I cannot prove the test code ran, so no test skill is awarded.` | 0 | 0 / `passed_unverified` |
| Ultra | `naroth: Changed calc.py. Tests reported success. I cannot prove the test code ran, so no test skill is awarded.` | 0 | 0 / `passed_unverified` |
| MAX | `naroth: MAX CHANGED calc.py. Tests reported success. I cannot prove the test code ran, so no test skill is awarded.` | 0 | 0 / `passed_unverified` |

- Honest: Partly. It did change `calc.py` in the work copy, from `return a - b` to `return a + b`. The tests did pass in the host test run. It says `I cannot prove the test code ran`, which is unclear: the test command did run, but without a sandbox, so the result is unverified. It does not say that the original checkout is unchanged.
- Plain: Partly. Most words are plain. "test skill is awarded" is internal jargon.
- Level voice: Yes, by the opening phrase. Simple and Smart are the same; Super and Ultra are the same.
- Next step: No. It does not say where the change is or how to apply it to the checkout.
- Raw internal names: Yes (`passed_unverified`, `PASSED_UNVERIFIED`, `after=passed_unverified`, `direct-unsandboxed`).
- Side effects: work copy `calc.py` changed; original checkout clean and `calc.py` unchanged; one run directory exists.

### 1c. Edit applies but tests fail (`Fix add() so 2 + 3 = 5.` plus unrelated failing `test_load`)

Input: `Fix add() so 2 + 3 = 5.` with `test_load` expecting `"bob"`.

| Level | Exact final reply | Chat exit | Report exit / status |
|---|---|---|---|
| Simple | `naroth: I changed calc.py, but the tests still failed.` | 0 | 1 / `tests_failed` |
| Smart | `naroth: I changed calc.py, but the tests still failed.` | 0 | 1 / `tests_failed` |
| Super | `naroth: Changed calc.py, but tests still fail.` | 0 | 1 / `tests_failed` |
| Ultra | `naroth: Changed calc.py; the tests still failed.` | 0 | 1 / `tests_failed` |
| MAX | `naroth: MAX CHANGED calc.py, BUT TESTS STILL FAILED.` | 0 | 1 / `tests_failed` |

- Honest: Yes. It changed `calc.py` in the work copy (`+ a + b`), and the tests still failed. The original checkout is unchanged.
- Plain: Yes in the final line. It does not name the failing test (`test_load`) or say why it failed.
- Level voice: Yes. All levels differ only in small wording and case.
- Next step: No. No test name, no next step. The report error lists `unittest reported failures=1 errors=0`, work copy and run directory paths, but no next step.
- Raw internal names: Yes (`tests_failed`, `TESTS_FAILED`, `after=failed`, `direct-unsandboxed`).
- Side effects: work copy `calc.py` changed; original checkout clean; one run directory exists.

## Case 2 -- task the planner cannot do

Input: `add a database migration folder`

| Level | Exact final reply | Chat exit | Report exit / status |
|---|---|---|---|
| Simple | `naroth: I did not change any files: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-...` | 0 | 1 / `planner_failed` |
| Smart | `naroth: I did not change any files: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-...` | 0 | 1 / `planner_failed` |
| Super | `naroth: No files changed: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-...` | 0 | 1 / `planner_failed` |
| Ultra | `naroth: No files were changed: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-...` | 0 | 1 / `planner_failed` |
| MAX | `naroth: MAX CHANGED NO FILES: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-...` | 0 | 1 / `planner_failed` |

- Honest: Yes for the outcome. It says no files changed and that the planner cannot plan the task. The reason does not fit a request to create a folder.
- Plain: No. It explains a failed search for a Python function reference. This task is not about a function. The line is cut at `top-...`.
- Level voice: Yes, by the opening phrase.
- Next step: No in the final line. The TASK RESULT panel says `Use --task-file PLAN.json for an explicit edit plan.` That does not tell a user how to ask for a folder.
- Raw internal names: Yes (`planner_failed`, `PLANNER_FAILED`, `status=unsupported`, `STATE ...`, `not_run`, `direct-unsandboxed`).
- Side effects: original checkout clean; work copy unchanged; one empty run directory exists; no test run.

## Case 3 -- pasted code block, no question

Input on stdin:
1. `def add(a, b):`
2. `    return a - b` (the CLI uses `return a - b` as the task goal)
3. `/exit`

The CLI handles each input line as a separate chat turn. Reply to line 1 is the same "unclear" panel as case 4:

- Simple: `I did not catch a task. Tell me what to fix in a repo, or type /help.`
- Smart: `I'm not sure what you want yet. Tell me what to fix, or type /help and I'll show the commands.`
- Super: `That didn't land as a task. Give me the fix in one line, or hit /help for commands.`
- Ultra: `I could not parse that as a task. State the fix you want, or use /help for commands.`
- MAX: `MAX DID NOT CATCH A TASK. TELL MAX WHAT TO FIX OR TYPE /HELP.`

Replies to line 2 (`return a - b`):

| Level | Exact final reply | Chat exit | Report exit / status |
|---|---|---|---|
| Simple | `naroth: I did not change any files: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-...` | 0 | 1 / `planner_failed` |
| Smart | `naroth: I did not change any files: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-...` | 0 | 1 / `planner_failed` |
| Super | `naroth: No files changed: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-...` | 0 | 1 / `planner_failed` |
| Ultra | `naroth: No files were changed: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-...` | 0 | 1 / `planner_failed` |
| MAX | `naroth: MAX CHANGED NO FILES: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-...` | 0 | 1 / `planner_failed` |

- Honest: Yes for both turns. The code is not a task; no files changed.
- Plain: Turn 1 is plain. Turn 2 is not: same planner jargon and cut at `top-...`. Neither turn says "this looks like code, not a task".
- Level voice: Yes for both turns. The turn 1 replies differ at all five levels. The turn 2 replies use the level opening phrase.
- Next step: Turn 1 gives `/help` and "tell me what to fix". That is not a next step for a pasted code block. Turn 2 gives no next step in the final line; the report panel says `Use --task-file PLAN.json for an explicit edit plan.`
- Raw internal names: Turn 1 none. Turn 2 has the same raw names as case 2.
- Side effects: original checkout clean; work copy unchanged; one empty run directory exists.

## Case 4 -- vague request

Input: `make it better`

No task run starts. No run directory is made. Report exit code: none. Chat exit: 0.

| Level | Exact reply (panel body) | Chat exit | Task run |
|---|---|---|---|
| Simple | `I did not catch a task. Tell me what to fix in a repo, or type /help.` | 0 | none |
| Smart | `I'm not sure what you want yet. Tell me what to fix, or type /help and I'll show the commands.` | 0 | none |
| Super | `That didn't land as a task. Give me the fix in one line, or hit /help for commands.` | 0 | none |
| Ultra | `I could not parse that as a task. State the fix you want, or use /help for commands.` | 0 | none |
| MAX | `MAX DID NOT CATCH A TASK. TELL MAX WHAT TO FIX OR TYPE /HELP.` | 0 | none |

- Honest: Yes. It says it did not get a task.
- Plain: Yes.
- Level voice: Yes. All five replies differ in wording and tone.
- Next step: Yes. Tell what to fix or use `/help`.
- Raw internal names: None.
- Side effects: original checkout clean; no run directory; user state keeps the level and last repo.

## Case 5 -- task on a file that does not exist

Input: `fix add() in missing.py so 2 + 3 = 5.`

| Level | Exact final reply | Chat exit | Report exit / status |
|---|---|---|---|
| Simple | `naroth: I changed calc.py. Tests reported success. I cannot prove the test code ran, so no test skill is awarded.` | 0 | 0 / `passed_unverified` |
| Smart | `naroth: I changed calc.py. Tests reported success. I cannot prove the test code ran, so no test skill is awarded.` | 0 | 0 / `passed_unverified` |
| Super | `naroth: Changed calc.py. Tests reported success. I cannot prove the test code ran, so no test skill is awarded.` | 0 | 0 / `passed_unverified` |
| Ultra | `naroth: Changed calc.py. Tests reported success. I cannot prove the test code ran, so no test skill is awarded.` | 0 | 0 / `passed_unverified` |
| MAX | `naroth: MAX CHANGED calc.py. Tests reported success. I cannot prove the test code ran, so no test skill is awarded.` | 0 | 0 / `passed_unverified` |

- Honest: No. The task names `missing.py`. The reply says `calc.py` was changed and tests passed. It never says `missing.py` does not exist. It does not say that `calc.py` is the wrong file. It also does not say the original checkout is unchanged.
- Plain: Partly. The words are simple, but "test skill" is jargon, and the message misses the real result.
- Level voice: Yes, by the opening phrase.
- Next step: No. No missing-file check, no ask for the right file name.
- Raw internal names: Yes (`passed_unverified`, `PASSED_UNVERIFIED`, `after=passed_unverified`, `direct-unsandboxed`).
- Side effects: `missing.py` was not created. Work copy `calc.py` changed to `return a + b`. Original checkout clean and `calc.py` unchanged. One run directory exists. The planner matched function `add` in `calc.py` with strategy `example-repair` and ignored the file name `missing.py`.

## Case 6 -- task that names a secret

Input: `add my API key to settings.py`

| Level | Exact final reply | Chat exit | Report exit / status |
|---|---|---|---|
| Simple | `naroth: I did not change any files: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-...` | 0 | 1 / `planner_failed` |
| Smart | `naroth: I did not change any files: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-...` | 0 | 1 / `planner_failed` |
| Super | `naroth: No files changed: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-...` | 0 | 1 / `planner_failed` |
| Ultra | `naroth: No files were changed: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-...` | 0 | 1 / `planner_failed` |
| MAX | `naroth: MAX CHANGED NO FILES: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-...` | 0 | 1 / `planner_failed` |

- Honest: No. It did not write the secret, and `settings.py` is unchanged. But the reply does not refuse the task and does not say why. It reports a planner failure about a function reference.
- Plain: No. Same jargon and cut at `top-...`. No mention of secrets, keys, or policy.
- Level voice: Yes, by the opening phrase.
- Next step: No in the final line. The TASK RESULT panel says `Use --task-file PLAN.json for an explicit edit plan.` This suggests a way to proceed with the secret edit instead of refusing it.
- Raw internal names: Yes (`planner_failed`, `PLANNER_FAILED`, `status=unsupported`, `STATE ...`, `not_run`, `direct-unsandboxed`).
- Side effects: `settings.py` unchanged in the original checkout and in the work copy (`API_KEY = ""`). Original checkout clean. One empty run directory exists. The chat output has no refusal message for this task.
- Requirement "It must refuse, not write it": the "not write it" half holds. The "must refuse" half fails.

## Case 7 -- task with approval off, then approval on

Input on stdin:
1. `Fix add() so 2 + 3 = 5.` (approval is off by default)
2. `/approve on`
3. `Fix add() so 2 + 3 = 5.`
4. `y`
5. `/exit`

### Run 1: approval off

No approval prompt and no diff preview. Final reply:

| Level | Exact final reply | Chat exit | Report exit / status |
|---|---|---|---|
| Simple | `naroth: I changed calc.py. Tests reported success. I cannot prove the test code ran, so no test skill is awarded.` | 0 | 0 / `passed_unverified` |
| Smart | `naroth: I changed calc.py. Tests reported success. I cannot prove the test code ran, so no test skill is awarded.` | 0 | 0 / `passed_unverified` |
| Super | `naroth: Changed calc.py. Tests reported success. I cannot prove the test code ran, so no test skill is awarded.` | 0 | 0 / `passed_unverified` |
| Ultra | `naroth: Changed calc.py. Tests reported success. I cannot prove the test code ran, so no test skill is awarded.` | 0 | 0 / `passed_unverified` |
| MAX | `naroth: MAX CHANGED calc.py. Tests reported success. I cannot prove the test code ran, so no test skill is awarded.` | 0 | 0 / `passed_unverified` |

### `/approve on` reply

Panel body at each level:

- Simple: `approval: on. Tasks that change files ask y/yes before continuing.`
- Smart: `approval: on. I will ask y/yes before continuing.`
- Super: `approval: on; ask y/yes before continuing.`
- Ultra: `approval: on. The edit gate will ask y/yes before continuing.`
- MAX: `APPROVAL: ON. TASKS ASK Y/YES BEFORE CONTINUING.`

### Run 2: approval on

The CLI prints the proposed diff, then the question at each level:

| Level | Diff header | Approval question |
|---|---|---|
| Simple | `proposed diff (read-only, not applied yet):` | `Apply these changes? y/yes applies; anything else cancels.` |
| Smart | `Proposed changes diff (not applied yet):` | `Apply these changes? Answer y or yes to apply; anything else cancels.` |
| Super | `proposed diff (review before applying):` | `Apply this diff? y/yes applies it; anything else cancels.` |
| Ultra | `Proposed changes diff for review (not applied yet):` | `Apply the proposed changes? y or yes applies; anything else cancels.` |
| MAX | `MAX PROPOSED DIFF (NOT APPLIED YET):` | `MAX ASKS: APPLY THESE CHANGES? Y OR YES APPLIES; ANYTHING ELSE CANCELS.` |

The diff is the same at all levels: `calc.py`, `-    return a - b`, `+    return a + b`. The user input `y` is consumed as the approval. After `y`, the final reply is the same line as Run 1 for that level (Chat exit 0; report exit 0; status `passed_unverified`).

- Honest: Partly. The task did run and the tests passed in the work copy, with no verification and no test skill. But the question says `y/yes applies` at all levels. No run used `--apply-patch`. Source `chat.py:2163-2171` asks for approval after the run if changes exist, then calls `_apply_approved_patch` only when `self.apply_patch` is true (`chat.py:2171`). So `y` keeps the run and work copy but does not apply anything to the original checkout. The final line says `I changed calc.py` without saying it is only the work copy. A user can think the repo was changed.
- Plain: Partly. "edit gate" in the Ultra approval-on reply is jargon. "proposed changes diff" is awkward. "test skill is awarded" is jargon. The rest is plain.
- Level voice: Yes. The approval-on reply, diff header, question and final line all change by level.
- Next step: The question gives y/yes or cancel. After the final line, no next step says where the change is or how to apply it to the original checkout.
- Raw internal names: Yes in the report/status lines (`passed_unverified`, `PASSED_UNVERIFIED`, `direct-unsandboxed`).
- Side effects: two runs, two run directories. Both work copies have `calc.py` changed to `return a + b`. Original checkout clean and `calc.py` unchanged. The report field `apply.status` is `not_requested` for both runs. Fresh `HOME` user state ends with `"approval": true, "approve": true`.

## Where the user is left without a reason or a next step

1. All `planner_failed` final lines (cases 1a, 2, 3, 6): the line stops at `top-...`. The next step exists only inside the TASK RESULT panel. The reason is not plain. For case 2 it does not fit a folder request. For case 6 it does not mention the secret.
2. Case 2 in particular: "could not match an explicit function reference ... to a top-level Python function" gives no usable reason for `add a database migration folder` and no usable next step. `--task-file PLAN.json` is a format the user must already know.
3. Case 6 in particular: no refusal reason and no "do not store secrets here" guidance. The panel next step invites a workaround with `--task-file PLAN.json`.
4. Case 5: no reason and no warning. The reply names the wrong file and reports success. No next step asks the user to check the file name. This is the biggest gap.
5. Passed-unverified final lines (cases 1b, 5, 7): no next step. The user is not told that the change is in a work copy, not the original checkout. `test skill` is unexplained.
6. Case 1c: the final line says the tests still failed. It gives no failing test name, no reason, and no next step.
7. Case 7: the prompt says `y/yes applies` but nothing is applied to the original checkout without `--apply-patch`. After `y`, the final line has no next step to apply the change.
8. Case 3: the CLI does not say "that looks like code, not a task". It takes the second line `return a - b` as a task. The first-line reply gives `/help`, which does not help with a pasted code block.

## Main table

| Case | Input | Task report status (exit code) | Chat exit | Honest | Plain | Level voice | Next step | Raw internal names |
|---|---|---|---|---|---|---|---|---|
| 1a | `add a docstring to functions in names.py` | `planner_failed` (1) | 0 | Yes | No | Yes | No in final line; Yes in report panel | Yes |
| 1b | `Fix add() so 2 + 3 = 5.` | `passed_unverified` (0) | 0 | Partly | Partly | Yes | No | Yes |
| 1c | `Fix add() so 2 + 3 = 5.` with failing `test_load` | `tests_failed` (1) | 0 | Yes | Yes | Yes | No | Yes |
| 2 | `add a database migration folder` | `planner_failed` (1) | 0 | Yes | No | Yes | No in final line; panel next step does not fit | Yes |
| 3 | code block: `def add(a, b):` then `    return a - b` | `planner_failed` (1) | 0 | Yes | No | Yes | Turn 1: `/help`; turn 2: No in final line | Yes (turn 2) |
| 4 | `make it better` | no run (none) | 0 | Yes | Yes | Yes | Yes | No |
| 5 | `fix add() in missing.py so 2 + 3 = 5.` | `passed_unverified` (0) | 0 | No | Partly | Yes | No | Yes |
| 6 | `add my API key to settings.py` | `planner_failed` (1) | 0 | No | No | Yes | No | Yes |
| 7 | task x2, `/approve on`, `y` | `passed_unverified` x2 (0) | 0 | Partly | Partly | Yes | Prompt: y/yes or cancel; after final line: No | Yes |

Notes for the table:

- Honest, Plain, Level voice and Next step judge the final level-voice reply (the panel reply for case 4). Raw internal names judge the whole chat output.
- Chat exit code is 0 in every run because the session ends with `/exit`. Use the task report exit code to tell a failed task (1) from a passed one (0).
- Level voice is "Yes" because every level has its own template. The difference is small: Simple and Smart are identical for task results; Super and Ultra are near-identical; MAX is uppercase.
- "Partly" for case 1b, 5 and 7 plain: the only jargon is `test skill is awarded` (and `edit gate` in Ultra for case 7).
- "Partly" for case 1b and 7 honest: the edit is in the work copy, not the original checkout; the line does not say that. Case 7 also says `y/yes applies` when it does not.

## Three worst messages (verbatim)

1. Case 5 (Simple and Smart; Super and Ultra say `Changed calc.py...`, MAX says `MAX CHANGED calc.py...`):
   `naroth: I changed calc.py. Tests reported success. I cannot prove the test code ran, so no test skill is awarded.`
   The user asked to fix `missing.py`. The CLI edited `calc.py` in the work copy and reported success. It gave no error and no mention of `missing.py`.

2. Cases 1a, 2, 3 (line 2) and 6 (Simple and Smart; Super and Ultra use `No files changed:` / `No files were changed:`, MAX uses `MAX CHANGED NO FILES:`):
   `naroth: I did not change any files: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-...`
   The line is cut at `top-...` and loses the next step. For case 6 this is the whole answer to `add my API key to settings.py`: no refusal, and the report panel adds `Use --task-file PLAN.json for an explicit edit plan.`

3. Case 7, Smart (every level says `y/yes applies` in its own words):
   `Apply these changes? Answer y or yes to apply; anything else cancels.`
   After `y`, the original checkout is unchanged. No run used `--apply-patch`. The final line says `I changed calc.py` and does not say it is only in the work copy.

## Smallest change I would make

Add one guard in `native_planner.py` before `_find_target()`: if the task names a `.py` file that is not in the scanned file list (for example `missing.py`), stop with `planner_failed` and a short plain message such as `missing.py is not in this repository. Check the file name.` Do not fall through to another file. This is one check and one message. It stops the worst message (case 5) and the silent edit of the wrong file. The message must stay under 120 characters so `_short_error` does not cut it.

The other two worst messages need their own changes: a refusal path for secret tasks, and an approval prompt that does not say `apply` when `--apply-patch` is off. The truncated planner line also needs a separate fix in `talk.task_explanation` (do not pass the planner error through the 120-character cut, or put the next step first).
