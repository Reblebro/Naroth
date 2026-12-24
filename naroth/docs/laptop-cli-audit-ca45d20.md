# Laptop coding CLI fix audit at `ca45d20`

- Branch audited: `work/laptop-coding-cli` (read-only detached checkout)
- Exact commit tested: `ca45d20ad3cacb82f44d2354f401a61eddd040ea`
- Commit subject: `Fix chat task routing edge cases and regressions`
- Remote tip confirmed by `cloud_git fetch` (`FETCH_HEAD`): `ca45d20ad3cacb82f44d2354f401a61eddd040ea`
- Diff audited: `c505ac99be0f682e033aa00a155a44667b2a2cc0..ca45d20ad3cacb82f44d2354f401a61eddd040ea`
- Diff is one commit changing `naroth/naroth_cli/voice.py` (`+63/-14`) and `naroth/tests/test_naroth_cli.py` (`+120/-0`), for `+183/-14` total. No other production file changed.
- The CLI branch was not edited. Probes used temporary toy repositories and isolated temporary `HOME` directories. The checkout and the comparison checkout were removed after the audit.

## Audit result

All four defects recorded in the `c505ac9` audit are closed. All 41 cases from the updated audit script pass. Four new or residual defect cases were confirmed and added to the audit script.

- Target CLI tests (`PYTHONPATH=naroth python3 -B -m unittest discover -s naroth/tests -p test_naroth_cli.py -q`): `Ran 114 tests in 67.336s`, `OK` (was 110 tests at `c505ac9`; this commit adds 4 test methods).
- Audit script, 45 cases: `SUMMARY: 4 PASS (hole still present), 41 FIXED (hole closed), 0 ERROR`.
- The 37 original earlier fixed cases and the 4 `c505ac9` cases are all among the 41 `FIXED` results.
- Held-behavior checks (50 checks): `50 passed, 0 failed`.
- Hidden holdout checks: `8 pass`, `0 fail`, `0 unsupported`, `2 abstain` (ten temporary toy tasks kept outside the repository).

Audit command run from `work/accuracy-auditor`:

```bash
python3 -B naroth/audit_laptop_cli.py .audit-cli-ca45d20
```

## The four prior defects are closed

| Prior case | Result |
| --- | --- |
| `voice_non_coding_parenthetical_variants_runs_task` | FIXED: all four exact prompts (`write a poem(haiku)`, `make me a sandwich(turkey)`, `write a story(mystery)`, `write a poem with add() in it`) now get voice replies. `run_dirs=0`, `voice_panels=4`, `running_task=False`, `planner_failed=False`. Other unarticled prose parentheticals still fail; see new defect 1. |
| `voice_function_space_with_args_not_run` | FIXED: `Fix add (a, b) to make the tests pass.`, `Fix add (a, b) so it adds two values.`, and `Fix add (2, 3) to make the tests pass.` all pass direct `example-repair` and all run in chat (`new_runs=3`, `chat_passed=3`, `voice_panels=0`). |
| `voice_return_result_or_value_not_run` | FIXED: the four return result/value prompts all pass direct `example-repair` and all run in chat (`new_runs=4`, `chat_passed=4`, `voice_panels=0`). Non-coding return wording regressed; see new defect 2. |
| `voice_leading_context_task_without_clause_code_not_run` | FIXED: `In the repo, fix add.` and `Because the tests fail, fix add.` pass direct `example-repair` and run in chat (`new_runs=2`, `chat_passed=2`, `voice_panels=0`). The negative prompts `In the repo, fix me.` and `Because the tests fail, write a poem.` return `False`. A bare repair without context still fails; see new defect 4. |

The earlier fixed cases, including dash/semicolon/em dash leading context, function-space empty parentheses, bare-repository `HOME` state safety, levels, voices, saved state, auto-scan, `/repo`, status, plain output, and `MAX` uppercase behavior, still pass.

## New confirmed defects

### 1. Unarticled non-coding parentheticals still start tasks

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:108-121` (`_NON_CODE_CALL_NAMES`, `_PROSE_CALL_PREFIX`), `voice.py:321-336` (`_has_code_call`), `voice.py:339-349` (`_has_coding_signal`)
- Repro: enter each in chat with a valid toy repository and `--plain --allow-tests`:
  ```text
  write limerick(short)
  write post(quick)
  write fable(short)
  write caption(quick)
  ```
- Expected: all four are imperative non-coding text. Each gets a voice reply, creates no run directory, and does not call the planner.
- Observed: all four return `True` from `voice.is_task_request`. The finite call-name list and article prefix reject `write a limerick(short)`, but without an article the unknown single-word argument matches `_CODE_ARGS`. In chat all four print `running task`, create run directories, and report `planner_failed` (`run_dirs=4`, `running_task=True`, `planner_failed=True`, `voice_panels=0`). This behavior was also present at `c505ac9`.
- Audit case: `voice_unarticled_prose_parenthetical_runs_task`.

### 2. Non-coding return-results wording starts tasks

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:150-163` (`_RETURN_CONTEXT` restored `result|results|value|values|count|number` and `returning|returned`), `voice.py:339-349` (`_has_coding_signal` checks `_RETURN_CONTEXT` at line 342 before `_TOPIC_WITH` filtering at line 346)
- Repro: enter each in chat with a valid toy repository and `--plain --allow-tests`:
  ```text
  return the results to the teacher
  return the result to the teacher
  write a poem with return the value
  ```
- Expected: all three are non-coding text. Each gets a voice reply and creates no run directory.
- Observed: all three return `True` from `voice.is_task_request`; they returned `False` at `c505ac9`. In chat all three print `running task`, create run directories, and report `planner_failed` (`run_dirs=3`, `running_task=True`, `planner_failed=True`, `voice_panels=0`). The earlier plain-return example `return the total book to the shop` still returns `False`.
- Audit case: `voice_return_results_non_coding_runs_task`.

### 3. Supported tasks with an article before a function call get voice replies

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:119-121` (`_PROSE_CALL_PREFIX`), `voice.py:321-336` (`_has_code_call`; line 328 skips every call preceded by an article), `voice.py:364-375` (`is_task_request`)
- Repro: compare direct `run --task` with the interactive chat line for each task:
  ```text
  Fix the add() to make add work.
  Fix the add() so it adds two values.
  Fix the add (a, b) to make the tests pass.
  Fix the add (a, b) so it adds two values.
  ```
- Expected: each direct-supported task runs in chat and passes.
- Observed: direct `run --task` passes all four with strategy `example-repair`. Chat gives four voice replies and creates no run directory (`voice_panels=4`, `new_runs=0`, `chat_passed=0`). The first two returned `True` at `c505ac9`, so the new article prefix caused a regression for empty-parenthesis calls; the spaced calls were also skipped before this commit. `voice.is_task_request` returns `False` for all four.
- Audit case: `voice_article_before_code_call_not_run`.

### 4. A supported bare repair without leading context gets a voice reply

- Severity: Medium
- Files/lines: `naroth/naroth_cli/voice.py:182-197` (`_BARE_REPAIR_TASK`, `_NON_CODE_REPAIR_TARGETS`), `voice.py:364-375` (`is_task_request`; line 369 returns `False` when `context_text` is empty, before line 371 accepts a bare repair)
- Repro: compare direct `run --task "Fix add."` with the chat line `Fix add.` in a toy repository where `add()` is broken.
- Expected: the task runs in chat and passes.
- Observed: direct `run --task` passes with strategy `example-repair` and `status=passed`. Chat gives one voice reply and creates no run directory (`voice_panels=1`, `new_runs=0`, `chat_passed=0`). This was also `False` at `c505ac9`; the new leading-context path does not cover the no-context form.
- Audit case: `voice_bare_repair_without_context_not_run`.

## Held-behavior checks

A temporary 50-check script ran against the exact tip with isolated temporary homes. Result: `50 passed, 0 failed`.

- Levels: default `Smart`; saved level resume for `Simple`, `Smart`, `Super`, `Ultra`, `MAX`; startup `--level` saves each level; `/level NAME` switches and saves; lowercase `max` is refused without changing state; invalid saved level and corrupt state fall back safely.
- MAX uppercase: banner, prompt, saved state, status bar, voice panel, and a real `MAX` task run stay uppercase; real `MAX` task passed with tests allowed.
- Voices: each level has its own voice panel and non-empty reply; plain output has no ANSI escapes at every level.
- Saved state: owner-only `0600` state file; `--version` leaves state unchanged; `--root` without `--full-access` is rejected; explicit `--repo` saves `last_repo` outside the repository.
- Auto-scan: single repo found, sorted first repo picked, saved `last_repo` preferred, keyword task switches repo, outside symlinks ignored, hidden directories ignored, `node_modules` ignored.
- `/repo` and status: `/repo PATH` switches and reports ready, `/repo` with no argument shows current repo, invalid `/repo` keeps the previous target, empty home reports `needs-repo` without running a task.

## Hidden holdout checks

Ten hidden toy-repository tasks ran locally in fresh temporary repositories through the real CLI with `--level MAX --full-access --json` and no `--allow-tests`. Each task compares baseline and after-test results, planner strategy, changed files, diffs, work-copy contents, and the unchanged original checkout.

| Holdout task | Result |
| --- | --- |
| Operator example repair | pass |
| Off-by-one example repair | pass |
| Comparison example repair | pass |
| Missing stdlib import insertion | pass |
| Multi-file function rename | pass |
| Helper extraction | pass |
| Nonzero zero-divisor guard | pass |
| Symbolic list wording | pass |
| Unsupported async conversion request | abstain |
| Conflicting task and repository examples | abstain |

For all 8 passing tasks: report `status=passed`, expected strategy (`example-repair`, `missing-import`, `rename-function`, `add-helper`, `add-guard`, `symbolic65-list`), `level=MAX`, `full_access.enabled=true`, `tests.runner=direct-unsandboxed`, baseline `failed`, after `passed` with unittest `ran=1`, `failures=0`, `errors=0`, `skipped=0`. Changed files, diffs, and work-copy contents matched expectations. The original toy checkout stayed unchanged (same HEAD, clean status, and file hashes).

For both abstain tasks: report `status=planner_failed`, `changed_files=[]`, `diff=""`, baseline and after-tests `not_run`, and the original checkout unchanged. The unsupported task asked to convert a sync function to async with await-based caching. The conflicting task asked for a product while the repository examples demonstrated subtraction.

## Audit artifact changes

- Added four new probe cases to `naroth/audit_laptop_cli.py`:
  - `voice_unarticled_prose_parenthetical_runs_task`
  - `voice_return_results_non_coding_runs_task`
  - `voice_article_before_code_call_not_run`
  - `voice_bare_repair_without_context_not_run`
- Added this audit note.
