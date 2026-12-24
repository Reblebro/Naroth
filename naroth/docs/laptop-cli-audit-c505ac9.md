# Laptop coding CLI fix audit at `c505ac9`

- Branch audited: `work/laptop-coding-cli` (read-only detached checkout)
- Exact commit tested: `c505ac99be0f682e033aa00a155a44667b2a2cc0`
- Commit subject: `Fix chat task parsing and bare repo state guard`
- Remote tip confirmed by `cloud_git fetch` (`FETCH_HEAD`): `c505ac99be0f682e033aa00a155a44667b2a2cc0`
- Diff audited: `21139127ff52de480a655c7c68aad46925634ad1..c505ac99be0f682e033aa00a155a44667b2a2cc0`
- Diff is one commit changing `naroth/naroth_cli/chat.py` (`+15/-1`), `naroth/naroth_cli/voice.py` (`+65/-19`), and `naroth/tests/test_naroth_cli.py` (`+147/-0`), for `+227/-20` total. No production source outside those files changed.
- The CLI branch was not edited. Probes used temporary toy repositories and isolated temporary `HOME` directories. The checkout and the comparison checkout were removed after the audit.

## Audit result

All five exact defect cases from the last audit, and all 32 earlier fixed cases, now pass. However, two defect classes still have working variants, and two new routing regressions were found. The four new defects are confirmed below.

- Target CLI tests (`PYTHONPATH=naroth python3 -B -m unittest discover -s naroth/tests -p test_naroth_cli.py -q`): `Ran 110 tests in 73.013s`, `OK` (was 105 tests at `2113912`).
- Audit script, original 37 cases: `SUMMARY: 0 PASS (hole still present), 37 FIXED (hole closed), 0 ERROR`.
- Updated audit script, 41 cases: `SUMMARY: 4 PASS (hole still present), 37 FIXED (hole closed), 0 ERROR`.
- Held-behavior checks (50 checks): `50 passed, 0 failed`.
- Hidden holdout checks: `8 pass`, `0 fail`, `0 unsupported`, `2 abstain` (ten temporary toy tasks kept outside the repository).

Audit command run from `work/accuracy-auditor`:

```bash
python3 -B naroth/audit_laptop_cli.py .audit-cli-c505ac9
```

## The five prior defects: exact cases closed, two classes not fully closed

| Prior case | Result |
| --- | --- |
| `voice_non_coding_return_and_parenthetical_runs_task` | Exact four prompts are FIXED (`run_dirs=0`, `voice_panels=4`): `write a poem(about spring)`, `make me a sandwich(please)`, `return the total book to the shop`, `write a poem about returning the total`. But other no-space parentheticals still start tasks, and the return-wording fix introduced a regression for valid tasks (defects 1 and 3 below). |
| `voice_clause_prefix_non_coding_runs_task` | Exact three prompts are FIXED (`run_dirs=0`, `voice_panels=3`): `Using the repo, make me a sandwich`, `Because the function is slow, write a poem`, `Using the file, make me a sandwich`. However, the task-clause-only signal change caused a regression for `In the repo, fix add.` (defect 4 below). |
| `voice_function_space_before_parens_not_run` | Exact three empty-parenthesis prompts are FIXED (`new_runs=3`, `chat_passed=3`): `Fix add () to make add work.`, `Fix add () so it adds two values.`, `Fix add () to make the tests pass.`. Spaced calls with arguments still fail (defect 2 below). |
| `voice_leading_context_more_separators_not_run` | FIXED: all five prompts ran and passed (`new_runs=5`, `chat_passed=5`): dash, semicolon, `In the file calc.py`, em dash, and `In calc.py, the add function`. Additional probes (`In the module calc.py, fix add() so 2 + 3 = 5.` and `In calc.py: fix add() so 2 + 3 = 5.`) also route as tasks. |
| `state_absolute_home_inside_bare_repo` | FIXED: `HOME` equal to a bare repository root and `HOME` equal to `bare/refs` write no `.naroth/state.json` inside the bare repository. Additional checks: `_safe_home()` rejects bare `objects/` and `HEAD` paths, a packed-refs-only bare layout, and a normal repository's `.git` directory. |

## New confirmed defects

### 1. Non-coding parenthetical variants still start tasks

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:98-112` (`_FUNCTION_CALL`, `_CODE_ARG`, `_CODE_ARGS`, `_PROSE_ARG_WORDS`, `_NON_CODE_CALL_NAMES`), `voice.py:284-298` (`_has_code_call`), `voice.py:301-308` (`_has_coding_signal` calls `_has_code_call` before `_TOPIC_WITH` filtering)
- Repro: enter each in chat with a valid toy repository and `--allow-tests --plain`:
  ```text
  write a poem(haiku)
  make me a sandwich(turkey)
  write a story(mystery)
  write a poem with add() in it
  ```
- Expected: all four are imperative non-coding text; each gets a voice reply, creates no run directory, and does not call the planner/task runner.
- Observed: all four return `True` from `voice.is_task_request`. Single-word parentheticals not in the finite prose list (`haiku`, `turkey`, `mystery`) match `_CODE_ARGS`, and `add()` is detected before `with` filtering. In chat all four print `running task`, create run directories, and report `planner_failed` (`run_dirs=4`, `running_task=True`, `planner_failed=True`, `voice_panels=0`).
- Audit case: `voice_non_coding_parenthetical_variants_runs_task`.

### 2. Tasks with whitespace before function parentheses and arguments are not run

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:98-100`, `voice.py:284-298` (`if spaced ...: continue` at line 294 skips any non-empty spaced call), `voice.py:301-308`, `voice.py:323-326`
- Repro: compare direct `run --task` with the interactive chat line for each task:
  ```text
  Fix add (a, b) to make the tests pass.
  Fix add (a, b) so it adds two values.
  Fix add (2, 3) to make the tests pass.
  ```
- Expected: each is a supported coding task; each runs through the chat task flow and produces `result: PASSED`.
- Observed: direct `run --task` returns exit `0`, `status=passed`, planner strategy `example-repair` for all three. In chat, all three get voice replies (`voice_panels=3`), create `0` new run directories, and print `0` `result: PASSED` lines. The empty-parenthesis case was fixed; calls with arguments and a space are still skipped as if they were prose.
- Audit case: `voice_function_space_with_args_not_run`.

### 3. Return result/value wording regression rejects supported tasks

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:141-153` (`_RETURN_CONTEXT` removed `result`, `value`, `values`, and `returning`/`returned`), `voice.py:301-308`, `voice.py:323-326`
- Repro: compare direct `run --task` with the interactive chat line for each task:
  ```text
  Make add return the result of a and b.
  Fix add so it returns the result.
  Fix add to return the value.
  Fix add so it returns a value.
  ```
- Expected: each is a supported coding task; each runs through the chat task flow and produces `result: PASSED`.
- Observed: direct `run --task` returns exit `0`, `status=passed`, strategy `example-repair` for all four. At `2113912`, `voice.is_task_request` returned `True` for all four; at `c505ac9` it returns `False` for all four. In chat all four get voice replies (`voice_panels=4`), create `0` new run directories, and print `0` `result: PASSED` lines. This is a regression from narrowing `_RETURN_CONTEXT` to fix plain `return` wording.
- Audit case: `voice_return_result_or_value_not_run`.

### 4. Leading-context bare-function repair regression

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:267-281` (`_strip_task_prefixes`), `voice.py:301-308` (`_has_coding_signal`), `voice.py:326` (`return _has_coding_signal(task_text)`)
- Repro: compare direct `run --task` with the interactive chat line for each task:
  ```text
  In the repo, fix add.
  Because the tests fail, fix add.
  ```
- Expected: each is a supported coding task; each runs through the chat task flow and produces `result: PASSED`.
- Observed: direct `run --task` returns exit `0`, `status=passed`, strategy `example-repair` for both. At `2113912`, `In the repo, fix add.` returned `True`; at `c505ac9` it returns `False`. `Because the tests fail, fix add.` also returns `False` even though direct run passes. In chat both get voice replies (`voice_panels=2`), create `0` new run directories, and print `0` `result: PASSED` lines. The leading clause is stripped, and checking only the remaining task clause loses the coding signal that was in the leading context.
- Audit case: `voice_leading_context_task_without_clause_code_not_run`.

## Held-behavior checks

A temporary 50-check script ran against the exact tip with isolated homes and toy repositories. All 50 checks passed:

- Levels: default `Smart`; all five startup `--level` values; `/level` switches all five and saves; lowercase `max` refused with state kept; saved level resumes; `MAX` prompt, banner, and voice stay uppercase; all five greeting voices are distinct.
- Voices: greeting, thanks, identity, capability, `help me`, `Bruh`, farewell, check-in, question, and unclear input all get MAX replies and start no task.
- State safety: missing, empty, malformed, wrong-type, invalid-level, oversized, and directory state files default safely; state file mode `0600`, new `.naroth` mode `0700`; final state symlink is not loaded and target stays unchanged; parent symlink read/write is refused; relative and empty `HOME` write no repo state; absolute home outside a repo saves state; bare repo `HOME` writes no state.
- Auto-scan: zero repos gives a needs-repo reply and no run; single repo auto-picked; symlink outside home skipped; 50-repo cap and depth bounds; keyword picks the named repo; last repo resumes; `/repo` override persists; explicit repo task creates no run in another repo; missing/file `HOME` safe.
- Status, config, plain, task flow: invalid config gives `needs-config`; `/repo` to valid restores `ready`; invalid config does not run a task; a real supported task in chat passes with one run directory.

## Hidden holdout results

Ten temporary hidden toy-repository tasks ran through the real interactive launcher from each toy checkout with `--level MAX --full-access --allow-tests --plain` and isolated `HOME`. The definitions stayed outside the repository and the temporary script was deleted after the run.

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

For all 8 passing tasks: report `status` was `passed`, planner strategy matched the expected strategy (`example-repair`, `missing-import`, `rename-function`, `add-helper`, `add-guard`, `symbolic65-list`), level was `MAX`, `full_access.enabled` was `true`, `tests.runner` was `direct-unsandboxed`, baseline status was `failed`, and after-edit status was `passed` with `ran=1`, `failures=0`, `errors=0`, `skipped=0`. Changed files, diffs, and work-copy contents matched expectations; the original toy checkout stayed unchanged (same file hashes, HEAD, and clean status).

For both abstain tasks: report status was `planner_failed`, `changed_files=[]`, `diff=""`, baseline and after-tests were `not_run`, and the original checkout stayed unchanged.

## Audit artifact changes

- Added four new probe cases to `naroth/audit_laptop_cli.py`:
  - `voice_non_coding_parenthetical_variants_runs_task`
  - `voice_function_space_with_args_not_run`
  - `voice_return_result_or_value_not_run`
  - `voice_leading_context_task_without_clause_code_not_run`
- Added this audit note.
