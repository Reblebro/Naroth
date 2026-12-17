# Laptop coding CLI fix audit at `2113912`

- Branch audited: `work/laptop-coding-cli` (read-only detached checkout)
- Exact commit tested: `21139127ff52de480a655c7c68aad46925634ad1`
- Commit subject: `Harden chat task detection and keep state out of repos`
- Remote tip confirmed by `cloud_git fetch` (`FETCH_HEAD`) and GitHub `refs/heads/work/laptop-coding-cli`: `21139127ff52de480a655c7c68aad46925634ad1`
- Diff audited: `9e70a3a2fd4949b2ec5425e6184cb43efe1a699a..21139127ff52de480a655c7c68aad46925634ad1`
- Diff is one commit: `collaboration/laptop-coding-cli.md`, `naroth/naroth_cli/chat.py`, `naroth/naroth_cli/voice.py`, `naroth/tests/test_naroth_cli.py` (`+166/-18`).
- CLI branch was not edited. The checkout was removed after the audit. Probes used temporary toy repositories and isolated temporary `HOME` directories.

## Audit result

All three exact cases from the last audit are closed. All 29 earlier fixed cases remain fixed. Five new defect cases are confirmed: three residual or new variants of chat task detection and one state-store gap, plus the new clause-prefix regression.

- Target CLI tests: `Ran 105 tests in 64.859s`, `OK`.
- Audit script: `SUMMARY: 5 PASS (hole still present), 32 FIXED (hole closed), 0 ERROR` (37 cases total).
  - The `32 FIXED` cases are the 29 earlier cases plus the 3 cases from the last audit.
  - The `5 PASS` cases are the five new defects below.
- Held-behavior checks: `50` checks passed, with no regressions in levels, voices, saved state, auto-scan, `/repo`, status, plain output, or `MAX` uppercase behavior.
- Hidden holdout checks: `8 pass`, `0 fail`, `0 unsupported`, `2 abstain` (ten temporary toy tasks; definitions stayed outside the repository and the temporary scripts were deleted).

Audit command run from `work/accuracy-auditor`:

```bash
python3 -B naroth/audit_laptop_cli.py .audit-cli-2113912
```

## Last audit's three defects: closed

| Case | Result |
| --- | --- |
| `voice_non_coding_with_code_signal_runs_task` | FIXED: `write a poem (about spring)`, `write a poem about Python`, `make me a sandwich with tests`, and `return the book to the library` gave 4 voice panels, 0 run directories, and no planner run. |
| `voice_leading_context_no_separator_not_run` | FIXED: all four leading-context tasks ran and passed in chat (`new_runs=4`, `chat_passed=4`, `voice_panels=0`). |
| `state_absolute_home_inside_repo` | FIXED: a HOME nested inside or equal to a normal Git repository wrote no `.naroth/state.json` in the repository. |

## New confirmed defects

### 1. Non-coding text with a no-space parenthetical, plain `return` wording, or code term still starts a task

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:90-101` (`_CODE_SYNTAX` line 92 matches any word immediately followed by `(`), `voice.py:119-126` (`_RETURN_CONTEXT`), `voice.py:140` (`_TOPIC_PHRASE` only strips after `about|regarding|with`), `voice.py:255-262` (`_has_coding_signal` checks return context and raw terms), `voice.py:265-280` (`is_task_request`), `naroth/naroth_cli/chat.py:648-649` (routing)
- Repro: enter each in chat with a valid toy repository and `--allow-tests`:
  ```text
  write a poem(about spring)
  make me a sandwich(please)
  return the total book to the shop
  write a poem about returning the total
  ```
- Expected: each is imperative non-coding text; each gets a voice reply, creates no run directory, and does not call the planner/task runner.
- Observed: all four return `True` from `voice.is_task_request`. A no-space parenthetical matches `poem(`/`sandwich(`, and plain `return the total`/`returning the total` matches `_RETURN_CONTEXT` before topic filtering. In chat, all four print `running task`, create a `.git/naroth-runs/<id>` directory, and report `planner_failed` (`run_dirs=4`, `running_task=True`, `voice_panels=0`).
- Audit case: `voice_non_coding_return_and_parenthetical_runs_task`.

### 2. Leading clause with a code term makes non-coding text start a task

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:86-89` (`_CLAUSE_PREFIX` strips any leading comma clause not starting with a task verb), `voice.py:240-252` (`_strip_task_prefixes`), `voice.py:255-262` (`_has_coding_signal` still searches the raw text for code terms), `voice.py:277-280` (`is_task_request`), `naroth/naroth_cli/chat.py:648-649` (routing)
- Repro: enter these in chat with a valid toy repository and `--allow-tests`:
  ```text
  Using the repo, make me a sandwich
  Because the function is slow, write a poem
  Using the file, make me a sandwich
  ```
- Expected: each is non-coding text with leading context; each gets a voice reply and creates no run directory.
- Observed: `_strip_task_prefixes` now removes the clause before the comma, so `task_text` starts with `make`/`write`; the raw `value` still contains `repo`/`function`/`file`, so `_has_coding_signal(value)` is true. In chat all three start a task, create a run directory, and report `planner_failed` (`run_dirs=3`, `running_task=True`, `voice_panels=0`). These three were not tasks at `9e70a3a`, so this is a regression from the new clause-prefix handling.
- Audit case: `voice_clause_prefix_non_coding_runs_task`.

### 3. Supported tasks with whitespace before function parentheses are not run

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:90-101` (`_CODE_SYNTAX` line 92 no longer allows whitespace between a function name and `(`), `voice.py:255-262` (`_has_coding_signal`), `voice.py:277-280` (`is_task_request`), `naroth/naroth_cli/chat.py:648-649` (routing)
- Repro: compare direct `run --task` with the interactive chat line for each task:
  ```text
  Fix add () to make add work.
  Fix add () so it adds two values.
  Fix add () to make the tests pass.
  ```
- Expected: each is a supported coding task; each runs through the task flow and produces `result: PASSED`.
- Observed: direct `run --task` returns exit `0`, `status=passed`, and planner strategy `example-repair` for all three. In chat, all three get voice replies (`voice_panels=3`), create `0` new run directories, and print `0` `result: PASSED` lines because `add (` does not match `_CODE_SYNTAX` and the rest of the text has no other coding signal. The previous `_CODE_SYNTAX` allowed optional whitespace before `(`; tightening it created this false negative.
- Audit case: `voice_function_space_before_parens_not_run`.

### 4. Supported tasks with other leading context separators or forms are not run

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:74-85` (`_TASK_PREFIX` only strips comma/colon contexts, a direct file token after `in/for/on/inside/within`, or a file token before a comma or space), `voice.py:86-89` (`_CLAUSE_PREFIX` only handles commas), `voice.py:240-252` (`_strip_task_prefixes`), `voice.py:277-280` (`is_task_request`), `naroth/naroth_cli/chat.py:648-649` (routing)
- Repro: compare direct `run --task` with the interactive chat line for each task:
  ```text
  In calc.py - fix add() so 2 + 3 = 5.
  In calc.py; fix add() so 2 + 3 = 5.
  In the file calc.py fix add() so 2 + 3 = 5.
  calc.py — fix add() so 2 + 3 = 5.
  In calc.py, the add function fix add() so 2 + 3 = 5.
  ```
- Expected: each is a supported coding task; each runs through the task flow and produces `result: PASSED`.
- Observed: direct `run --task` returns exit `0`, `status=passed`, and planner strategy `example-repair` for all five. In chat, all five get voice replies (`voice_panels=5`), create `0` new run directories, and print `0` `result: PASSED` lines because the leading context remains before the task verb after prefix stripping.
- Audit case: `voice_leading_context_more_separators_not_run`.

### 5. An absolute `HOME` inside or equal to a bare Git repository still gets state inside that repository

- Severity: Medium
- Files/lines: `naroth/naroth_cli/chat.py:47-61` (`_inside_git_repo` only looks for a `.git` entry in the path or an ancestor), `chat.py:64-77` (`_safe_home`), `chat.py:80-85` (`user_state_path`), `chat.py:357-365` (`_remember`)
- Repro:
  ```bash
  git init --bare "$root/bare.git"
  HOME="$root/bare.git" naroth --level MAX --plain --repo "$toy_repo"
  # enter /exit
  HOME="$root/bare.git/refs" naroth --level MAX --plain --repo "$toy_repo"
  # enter /exit
  ```
- Expected: a bare repository is a Git repository without a `.git` entry; saved state stays outside any Git repository, or the unsafe home is rejected/skipped for state writes.
- Observed: both runs exit `0` and create `$root/bare.git/.naroth/state.json` and `$root/bare.git/refs/.naroth/state.json` inside the bare repository (`bare_state_in_repo=True`, `sub_state_in_repo=True`).
- Audit case: `state_absolute_home_inside_bare_repo`.

## Hidden holdout results

Ten temporary hidden toy-repository tasks were run through the real interactive launcher from each toy checkout with `--level MAX --full-access --allow-tests`, plain output, and isolated `HOME`. The definitions stayed outside the repository and were deleted after the run.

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

For all 8 passing tasks: baseline tests failed, after-edit tests passed with `ran=1`, `failures=0`, `errors=0`, and `skipped=0`; changed files, diffs, and work-copy contents matched expectations; the original toy checkout stayed unchanged; reports showed `level=MAX`, `tests.runner=direct-unsandboxed`, and `full_access.enabled=true`.

For both abstain tasks: report status was `planner_failed` with planner status `unsupported`, changed files and diff were empty, baseline/after tests were `not_run`, and the original checkout stayed unchanged.

## What held

- All five levels start and resume through startup `--level` and `/level`; default `Smart`; `MAX` stays uppercase in prompts and voices; lowercase `max` is refused.
- Missing, empty, malformed, wrong-type, invalid-level, directory, and oversized state files default safely; state file is `0600`, new `.naroth` is `0700`; final state symlink is not loaded and is replaced without touching its target; parent-symlink reads and writes are refused; absolute homes outside normal repos save state outside the repo.
- Auto-scan: zero-repo reply and no run; single-repo auto-pick; keyword and last-repo selection; `/repo` override persists; keyword task does not run in the wrong repo; 50-repo cap and depth bounds; symlink and non-common skips; missing/file `HOME` safe; results stay under home.
- Voices: all five levels distinct; `MAX` replies uppercase and contain `MAX`; greetings, thanks, identity, capability, `help me`, `Bruh`, farewell, check-in, questions, and unclear input get replies; real tasks work with valid config and do not run without a repo or with invalid config.
- `/repo`, status, config validation, plain output, `NO_COLOR`, plain `MAX`, and ESC/control-character sanitization all held. The 29 earlier fixed audit cases remained closed.

## Audit artifact changes

- Added five new probe cases to `naroth/audit_laptop_cli.py`:
  - `voice_non_coding_return_and_parenthetical_runs_task`
  - `voice_clause_prefix_non_coding_runs_task`
  - `voice_function_space_before_parens_not_run`
  - `voice_leading_context_more_separators_not_run`
  - `state_absolute_home_inside_bare_repo`
