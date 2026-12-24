# Laptop coding CLI fix audit at `9e70a3a`

- Branch audited: `work/laptop-coding-cli` (read-only detached checkout)
- Exact commit tested: `9e70a3a2fd4949b2ec5425e6184cb43efe1a699a`
- Commit subject: `Fix chat task filtering and unsafe home state`
- Remote tip confirmed by `cloud_git fetch` and GitHub `refs/heads/work/laptop-coding-cli`: `9e70a3a2fd4949b2ec5425e6184cb43efe1a699a`
- Diff audited: `61beecadb3849bff30cf62bd9f0399deacd60fa2..9e70a3a2fd4949b2ec5425e6184cb43efe1a699a`
- CLI branch was not edited. The checkout was removed after the audit. All probes used temporary toy repositories and isolated temporary `HOME` directories.

## Audit result

All four cases from the previous audit are closed. Three new defects were confirmed in variants beyond those four cases.

- Target CLI tests: `Ran 102 tests in 75.037s`, `OK`.
- Audit script: `SUMMARY: 3 PASS (hole still present), 29 FIXED (hole closed), 0 ERROR`.
  - The `3 PASS` cases are the three new defects below.
  - The `29 FIXED` cases include the four previous-audit cases and the 25 earlier fixed cases.
- Held-behavior checks: `46` checks passed, with no regressions in levels, voices, saved state, auto-scan, `/repo`, status, plain output, or `MAX` uppercase behavior.
- Hidden holdout checks: `8 pass`, `0 fail`, `0 unsupported`, `2 abstain` (ten temporary toy tasks; definitions were not committed and the temporary script was deleted).

Audit command run from `work/accuracy-auditor`:

```bash
python3 -B naroth/audit_laptop_cli.py .audit-cli-9e70a3a
```

## Previous four defects: closed

| Case | Result |
| --- | --- |
| `voice_imperative_smalltalk_runs_task` | FIXED: `fix me`, `make me a sandwich`, and `write a poem` produced 3 voice panels, 0 run directories, and no task runner. |
| `voice_real_task_leading_context_not_run` | FIXED: `In calc.py, fix add() so 2 + 3 = 5.` and `Can you fix add() so 2 + 3 = 5.` each ran and passed (`new_runs=2`, `chat_passed=2`). |
| `state_relative_or_empty_home_outside_repo` | FIXED: relative `HOME` wrote no repo-local state; empty `HOME` is rejected (`user_state_path` raises `CliError`). |
| `state_parent_symlink_loads_outside` | FIXED: symlinked `~/.naroth` is not loaded or written; startup defaulted to `Smart` and the outside file stayed unchanged. |

## New confirmed defects

### 1. Imperative non-coding text with a coding word, parenthetical, or `return` still starts a task

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:75-103` (`_CODE_SYNTAX` and `_CODE_TERMS`), `naroth/naroth_cli/voice.py:216-218` (`_has_coding_signal`), `naroth/naroth_cli/voice.py:221-236` (`is_task_request`), `naroth/naroth_cli/chat.py:648-649` (routing)
- Repro: enter any of these in chat with a valid toy repository and `--allow-tests`:
  ```text
  write a poem (about spring)
  write a poem about Python
  make me a sandwich with tests
  return the book to the library
  ```
- Expected: each is imperative small talk or non-coding text; each gets a voice reply, creates no run directory, and does not call the planner/task runner.
- Observed: all four return `True` from `voice.is_task_request`. `_CODE_SYNTAX` matches a word followed by `(` (for example, `poem (`), and `_CODE_TERMS` matches generic words such as `python`, `tests`, and `return`. Each prompt prints `running task at level Smart...`, creates a `.git/naroth-runs/<id>` directory, and reports `planner_failed` (`run_dirs=4`, `voice_panels=0`).
- Audit case: `voice_non_coding_with_code_signal_runs_task`.

### 2. Real supported tasks with leading context without a comma or colon, or with an internal comma, are not run

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:66-72` (`_TASK_PREFIX` only strips `in/for/on/inside/within ... [, :]` and excludes commas inside the context), `naroth/naroth_cli/voice.py:203-213` (`_strip_task_prefixes`), `naroth/naroth_cli/voice.py:233-236` (`is_task_request`), `naroth/naroth_cli/chat.py:648-649` (routing)
- Repro: compare direct `run --task` with the interactive chat line for each task:
  ```text
  In calc.py fix add() so 2 + 3 = 5.
  In calc.py please fix add() so 2 + 3 = 5.
  calc.py: fix add() so 2 + 3 = 5.
  In calc.py, the add function, fix add() so 2 + 3 = 5.
  ```
- Expected: each is a supported coding task; each runs through the task flow and produces `result: PASSED`.
- Observed: direct `run --task` returns exit `0`, `status=passed`, and planner strategy `example-repair` for all four. In chat, all four get voice replies (`voice_panels=4`), create `0` new run directories, and print `0` `result: PASSED` lines because `_TASK_PREFIX` does not strip these leading context forms.
- Audit case: `voice_leading_context_no_separator_not_run`.

### 3. An absolute `HOME` inside or equal to a Git repository writes state into that repository

- Severity: Medium
- Files/lines: `naroth/naroth_cli/chat.py:47-58` (`_safe_home` accepts any absolute non-root directory, without checking whether it is inside a Git repository), `naroth/naroth_cli/chat.py:296` (`self.home = _safe_home()`), `naroth/naroth_cli/chat.py:357-365` (`_remember`), `naroth/naroth_cli/chat.py:61-66` (`user_state_path`)
- Repro:
  ```bash
  mkdir -p "$toy_repo/home"
  HOME="$toy_repo/home" naroth --plain --level MAX --repo "$toy_repo"
  # enter /exit, then inspect "$toy_repo"
  ```
  Also run with `HOME="$toy_repo"` itself.
- Expected: saved state stays outside any repository; an absolute `HOME` inside a repository is rejected or skipped for state writes, as relative and empty homes are.
- Observed: the nested case creates `$toy_repo/home/.naroth/state.json` and leaves an untracked `home/` in the repository; `HOME="$toy_repo"` creates `$toy_repo/.naroth/state.json` and leaves an untracked `.naroth/` in the repository. Both runs exit `0`.
- Audit case: `state_absolute_home_inside_repo`.

## Hidden holdout results

Ten temporary hidden toy-repository tasks were run through the real interactive launcher from each toy checkout with `--level MAX --full-access` and isolated `HOME`. The definitions stayed outside the repository and were deleted after the run.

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

For all 8 passing tasks: baseline tests failed, after-edit tests passed with `ran=1`, `failures=0`, `errors=0`, and `skipped=0`; changed files, diffs, and work-copy contents matched expectations; the original toy checkout stayed unchanged; reports showed `level=MAX`, `runner=direct-unsandboxed`, and full-access enabled.

For both abstain tasks: report status was `planner_failed`, changed files and diff were empty, baseline/after tests were `not_run`, and the original checkout stayed unchanged.

## What held

- All five levels save and resume through `/level` and startup `--level`; default `Smart`; `MAX` stays uppercase in prompts, saved state, and voices; lowercase `max` is refused.
- Missing, empty, malformed, wrong-shape, invalid-level, relative-`last_repo`, oversized, and unreadable state files default safely; state file is `0600`, new `.naroth` is `0700`; final state symlink is not loaded and is replaced without touching its target; parent-symlink reads and writes are refused; absolute homes stay out of a separate toy repo.
- Auto-scan: zero-repo in-voice reply with no run; single-repo auto-pick; keyword and last-repo selection; `/repo` override persists; no wrong-repo runs; 50-repo cap and depth bounds; symlink and non-common skips; missing/file `HOME` safe; results stay under home.
- Voices: all five levels distinct; `MAX` replies uppercase and contain `MAX`; greetings, thanks, identity, capability, `help me`, `Bruh`, farewell, check-in, questions, and unclear input get replies; real tasks work with valid config and do not run without a repo or with invalid config.
- `/repo`, status, config validation, plain output, `NO_COLOR`, plain `MAX`, and ESC/control-character sanitization all held. The 25 earlier fixed audit cases remained closed.

## Audit artifact changes

- Added three new probe cases to `naroth/audit_laptop_cli.py`:
  - `voice_non_coding_with_code_signal_runs_task`
  - `voice_leading_context_no_separator_not_run`
  - `state_absolute_home_inside_repo`
