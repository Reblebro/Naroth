# Laptop coding CLI fix audit at `d845db0`

- Branch audited: `work/laptop-coding-cli` (read-only detached checkout)
- Exact commit tested: `d845db01e6c8e8fe53c94078154524bccdd3ffdf`
- Commit subject: `Fix chat task routing for prose calls and bare repairs`
- Remote tip confirmed by `cloud_git fetch branch work/laptop-coding-cli`: `FETCH_HEAD` and the detached checkout matched `d845db01e6c8e8fe53c94078154524bccdd3ffdf` (re-fetched after testing; still the same hash).
- Diff audited: `ca45d20ad3cacb82f44d2354f401a61eddd040ea..d845db01e6c8e8fe53c94078154524bccdd3ffdf`. One commit changes `naroth/naroth_cli/voice.py` and `naroth/tests/test_naroth_cli.py` (+174/-19). It adds four test methods at `test_naroth_cli.py:1932-2052`. No other production file changed.
- The CLI branch was not edited. Probes used temporary toy repositories and isolated temporary `HOME` directories. The disposable checkout and temporary files were removed after the audit.

## Audit result

All four defects recorded in the `ca45d20` audit are closed. The original 45 audit cases all report `FIXED`. Five new defect cases were confirmed and added to the audit script.

- Target CLI tests (`PYTHONPATH=naroth python3 -B -m unittest discover -s naroth/tests -p test_naroth_cli.py -q`): `Ran 118 tests in 96.839s`, `OK` (was 114 tests at `ca45d20`; this commit adds 4 test methods).
- `./bin/naroth self-test`: `NAROTH SELF-TEST PASSED`; the real CLI edited the toy repo, baseline tests were `failed`, after tests were `passed`, and the original repo stayed unchanged. The command prints no numeric test count.
- Full audit script at the exact tip before adding new cases: `SUMMARY: 0 PASS (hole still present), 45 FIXED (hole closed), 0 ERROR`.
- Full audit script after adding 5 new cases (50 cases total): `SUMMARY: 5 PASS (hole still present), 45 FIXED (hole closed), 0 ERROR`.
  - In this script, `PASS` means the defect is still present; `FIXED` means the defect is closed.
  - The 41 earlier cases and the 4 `ca45d20` cases are all among the 45 `FIXED` results. No regression was found.
  - New cases are `PASS` because their defects are still present; they are listed below and in the script.

Audit command run from `work/accuracy-auditor`:

```bash
python3 -B naroth/audit_laptop_cli.py .audit-cli-d845db0
```

## The four prior defects are closed

| Prior case | Result |
| --- | --- |
| `voice_non_coding_parenthetical_variants_runs_task` | FIXED: all four exact prompts (`write a poem(haiku)`, `make me a sandwich(turkey)`, `write a story(mystery)`, `write a poem with add() in it`) get voice replies. `rc=0`, `run_dirs=0`, `voice_panels=4`, `running_task=False`, `planner_failed=False`. |
| `voice_return_results_non_coding_runs_task` | FIXED: `return the results to the teacher`, `return the result to the teacher`, and `write a poem with return the value` get voice replies. `rc=0`, `run_dirs=0`, `voice_panels=3`, no `running_task` or `planner_failed`. |
| `voice_article_before_code_call_not_run` | FIXED: `Fix the add() to make add work.`, `Fix the add() so it adds two values.`, `Fix the add (a, b) to make the tests pass.`, and `Fix the add (a, b) so it adds two values.` all pass direct `example-repair`. Chat runs all four (`new_runs=4`, `chat_passed=4`, `voice_panels=0`). |
| `voice_bare_repair_without_context_not_run` | FIXED: direct `run --task "Fix add."` passes; chat runs it and passes (`new_runs=1`, `chat_passed=1`, `voice_panels=0`). `Fix me.` is still rejected by `voice.is_task_request` (`False`), as asserted by the new test. |

The earlier fixed cases, including dash/semicolon/em dash leading context, function-space empty parentheses, bare-repository `HOME` state safety, levels, voices, saved state, auto-scan, `/repo`, status, plain output, and `MAX` uppercase behavior, still report `FIXED`.

## New confirmed defects

### 1. Articles before calls still fail with task verbs missing from `_CODE_LEAD_VERBS`

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:134-138` (`_CODE_LEAD_VERBS`), `voice.py:342-351` (`_has_prose_article_prefix`), `voice.py:354-372` (`_has_code_call`)
- Repro: compare direct `run --task` with the interactive chat line for each prompt:
  ```text
  Make the add() work.
  Make the add (a, b) work.
  Keep the add() working.
  Use the add() in main.
  Make the add() return the correct result.
  ```
- Expected: each direct-supported task runs in chat and passes.
- Observed: direct `run --task` passes all five with `status=passed` (strategy `example-repair`). Chat gives five voice replies and creates no run directory (`voice_panels=5`, `new_runs=0`, `chat_passed=0`). `_has_prose_article_prefix` skips the call whenever the word before the article is not in the finite `_CODE_LEAD_VERBS` set, so verbs such as `make`, `keep`, and `use` hide the call.
- Audit case: `voice_article_before_call_more_verbs_not_run`.

### 2. Supported return-result wording outside the small noun list gets voice replies

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:167-180` (`_RETURN_CONTEXT`), `voice.py:195-202` (`_RETURN_SUBJECT`), `voice.py:375-380` (`_has_return_signal`), `voice.py:396-414` (`is_task_request`)
- Repro: compare direct `run --task` with the interactive chat line for each prompt:
  ```text
  Make add return the answer.
  Make add return the total.
  Make add return the correct result.
  Make add return the correct value.
  ```
- Expected: each direct-supported task runs in chat and passes.
- Observed: direct passes all four with `status=passed` (`example-repair`). Chat gives four voice replies and creates no run directory (`voice_panels=4`, `new_runs=0`, `chat_passed=0`). The return-noun list matches `result`/`value` only directly after an optional article, so `answer`, `total`, and adjectives such as `correct` miss it; `total`/`product`/`difference`/`average` only match with `of`. Additional direct-supported variants `Make add return the output.`, `Make add return the product.`, `Make add return the difference.`, and `Make add return the average.` also return `False` from `voice.is_task_request`.
- Audit case: `voice_return_wording_more_supported_not_run`.

### 3. Other prose parentheticals still start tasks

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:108-119` (`_NON_CODE_CALL_NAMES`), `voice.py:123-133` (`_CREATIVE_CALL_PREFIX`), `voice.py:354-372` (`_has_code_call`)
- Repro: enter each in chat with a valid toy repository and `--plain --allow-tests`:
  ```text
  fix kitchen(quick)
  clean room(quick)
  fix the kitchen(quick)
  write a very short daily post(quick)
  ```
- Expected: all four are non-coding text; each gets a voice reply, creates no run directory, and does not call the planner.
- Observed: each returns `True` from `voice.is_task_request`. Chat prints `running task` and `planner_failed`, creates four run directories, and shows no voice panel (`rc=0`, `run_dirs=4`, `voice_panels=0`, `passed=0`). The finite prose call-name list and the creative-prefix pattern (`write|make|create|use` plus at most two words after an optional article) do not cover these nouns/prefixes; the unknown single-word argument matches `_CODE_ARGS`.
- Audit case: `voice_more_prose_parentheticals_runs_task`.

### 4. Non-coding return-results wording with non-code subjects still starts tasks

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:195-202` (`_RETURN_SUBJECT`), `voice.py:212-218` (`_NON_CODE_REPAIR_TARGETS`), `voice.py:375-380` (`_has_return_signal`)
- Repro: enter each in chat with a valid toy repository and `--plain --allow-tests`:
  ```text
  make the teacher return the results to the office
  make the office return the values to the teacher
  make the team return the results to the coach
  ```
- Expected: all three are non-coding text and get voice replies with no run directories.
- Observed: all three return `True` from `voice.is_task_request`. Chat prints `running task` and `planner_failed`, creates three run directories, and shows no voice panel (`rc=0`, `run_dirs=3`, `voice_panels=0`, `passed=0`). `_RETURN_SUBJECT` accepts any subject identifier after `make`/`fix` unless it is in the finite `_NON_CODE_REPAIR_TARGETS` stoplist, which lacks `teacher`, `office`, `team`, and similar nouns.
- Audit case: `voice_return_results_more_non_coding_runs_task`.

### 5. Bare repair without context runs non-coding objects

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:203-211` (`_BARE_REPAIR_TASK`), `voice.py:212-218` (`_NON_CODE_REPAIR_TARGETS`), `voice.py:396-414` (`is_task_request`)
- Repro: enter each in chat with a valid toy repository and `--plain --allow-tests`:
  ```text
  Fix my car.
  Correct my answer.
  Repair the road.
  Update the menu.
  ```
- Expected: all four are non-coding text and get voice replies with no run directories.
- Observed: each returns `True` from `voice.is_task_request`. Chat prints `running task` and `planner_failed`, creates four run directories, and shows no voice panel (`rc=0`, `run_dirs=4`, `voice_panels=0`, `passed=0`). The bare-repair regex strips only optional `the`, so `Fix my car.` captures `my`; the finite stoplist lacks `my`/`your`/`our` and nouns such as `weather`, `road`, and `menu`. The new no-context acceptance runs any non-stoplist target.
- Audit case: `voice_bare_repair_non_coding_objects_runs_task`.

## Wording variants that behaved correctly

- Other short repair verbs around a real function reference worked in both direct run and chat when direct support existed: `Repair add.`, `Correct add.`, `Update add.`, `Change add.`, and `Edit add.` all passed direct and chat (`new_runs=5`, `chat_passed=5`, `voice_panels=0`).
- `Fix me.` still returns `False` from `voice.is_task_request`.
- Creative-verb variants such as `write a quick poem(haiku)`, `write sonnet(short)`, `create collage(quick)`, and `make a cheese sandwich(turkey)` get voice replies (`False`).

## Audit artifact changes

- Added five probe cases to `naroth/audit_laptop_cli.py`:
  - `voice_more_prose_parentheticals_runs_task`
  - `voice_return_results_more_non_coding_runs_task`
  - `voice_return_wording_more_supported_not_run`
  - `voice_article_before_call_more_verbs_not_run`
  - `voice_bare_repair_non_coding_objects_runs_task`
- Added this audit note.
