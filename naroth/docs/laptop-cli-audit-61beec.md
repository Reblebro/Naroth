# Laptop coding CLI audit at `61beec`

- Branch audited: `work/laptop-coding-cli` (read-only detached checkout)
- Exact commit tested: `61beecadb3849bff30cf62bd9f0399deacd60fa2`
- Commit subject: `Add saved level, repo auto-scan, and in-voice chat replies`
- Remote tip confirmed by fetch and GitHub `refs/heads/work/laptop-coding-cli`: `61beecadb3849bff30cf62bd9f0399deacd60fa2`
- CLI branch was not edited. The checkout was removed after the audit. All probes used temporary toy repositories and isolated temporary `HOME` directories.

## Audit result

Four new defects were confirmed. Twenty-five earlier laptop-CLI audit cases remained fixed, and the existing target CLI tests passed (`96` tests). A separate held-behavior check script passed `46` checks.

Audit command run from `work/accuracy-auditor`:

```bash
python3 -B naroth/audit_laptop_cli.py .audit-cli-61beec
```

Result:

```text
SUMMARY: 4 PASS (hole still present), 25 FIXED (hole closed), 0 ERROR
```

The four `PASS` cases are the new defects below. The audit script now isolates `HOME` per CLI invocation so saved state from one case cannot leak into another.

## Confirmed defects

### 1. Imperative small talk and non-coding text start task runs

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:58-65` (`_TASK_REQUEST`), `naroth/naroth_cli/voice.py:165-176` (`is_task_request`), `naroth/naroth_cli/chat.py:599-603` (routing), `naroth/naroth_cli/chat.py:517-523` (`_handle_task`)
- Repro: run the interactive chat in a valid toy repository and enter `fix me`, `make me a sandwich`, or `write a poem` at level `Smart`:
  ```bash
  printf 'fix me\nmake me a sandwich\nwrite a poem\n/exit\n' | HOME="$tmp_home" naroth --plain --repo "$toy_repo" --allow-tests
  ```
- Expected: all three are small talk or unclear text, get in-voice replies, create no run directories, and do not call the task runner or planner.
- Observed: all three match `_TASK_REQUEST` because the line starts with a broad imperative verb and has at least two words. The chat calls `_handle_task` for each, prints `running task at level Smart...`, creates three `.git/naroth-runs/<id>` directories, and reports `planner_failed` with planner `unsupported`. The same false positive lets arbitrary imperative text start the planner whenever a repo and valid config exist.
- Audit case: `voice_imperative_smalltalk_runs_task` (`run_dirs=3`, `running_task=True`, `planner_failed=True`, `voice_panels=0`).

### 2. Supported real tasks with leading context or polite question wording are not run

- Severity: High
- Files/lines: `naroth/naroth_cli/voice.py:53-65` (`_QUESTION` and anchored `_TASK_REQUEST`), `naroth/naroth_cli/voice.py:160-176` (`classify_small_talk` / `is_task_request`), `naroth/naroth_cli/chat.py:599-603` (routing)
- Repro: in the valid toy repository, compare the direct task command with the interactive chat line:
  ```bash
  HOME="$tmp_home" naroth run --repo "$toy_repo" --task "In calc.py, fix add() so 2 + 3 = 5." --level Smart --allow-tests --json
  HOME="$tmp_home" naroth run --repo "$toy_repo" --task "Can you fix add() so 2 + 3 = 5." --level Smart --allow-tests --json
  printf 'In calc.py, fix add() so 2 + 3 = 5.\nCan you fix add() so 2 + 3 = 5.\n/exit\n' | HOME="$tmp_home" naroth --plain --repo "$toy_repo" --level Smart --allow-tests
  ```
- Expected: both lines are real supported tasks and run through the same task flow as direct `run --task`; each produces one run and `result: PASSED`.
- Observed: direct `run --task` returns exit `0`, `status=passed`, planner strategy `example-repair` for both tasks. In chat, `voice.is_task_request` rejects both: the first fails the anchored `_TASK_REQUEST` match because it starts with `In calc.py,`; the second is classified as `question` (starts with `Can you`) and returns before `_TASK_REQUEST` runs. Both get voice panels (`NAROTH // Smart`) with zero new run directories and no `result: PASSED`. This is a regression from the previous chat loop, which sent non-small-talk lines to the task runner.
- Audit case: `voice_real_task_leading_context_not_run` (`supported=2`, `new_runs=0`, `chat_passed=0`, `voice_panels=2`).

### 3. Relative or empty `HOME` writes state inside the repository and points scanning/state at `/`

- Severity: Medium
- Files/lines: `naroth/naroth_cli/chat.py:47-50` (`user_state_path` uses raw `Path(home)`), `naroth/naroth_cli/chat.py:115` (`scan_repos` uses raw `Path(home)`), `naroth/naroth_cli/chat.py:255` (`self.home = Path.home()`), `naroth/naroth_cli/chat.py:94-101` (state save)
- Repro (relative `HOME` from inside a toy repository):
  ```bash
  HOME=relhome naroth --plain --level MAX --repo "$toy_repo"
  # enter /exit, then inspect "$toy_repo"
  ```
  Also check `HOME=''`:
  ```bash
  HOME='' python3 -B -c 'from pathlib import Path; print(Path.home())'
  # -> /
  ```
- Expected: `~/.naroth/state.json` is resolved under the user's home and never inside a repository; an empty or relative `HOME` is rejected or safely normalized, and no state or scan root is `/`.
- Observed: `Path.home()` with `HOME=relhome` returns the relative path `relhome`. Starting from a repository with `--level MAX` creates `$toy_repo/relhome/.naroth/state.json` and leaves an untracked `relhome/` directory in the repository. `scan_repos` also resolves `relhome` relative to the current directory, so its scan root depends on cwd. With `HOME=''`, `Path.home()` returns `/`; `user_state_path()` returns `/.naroth/state.json` and `scan_repos()` uses `/` as the scan root.
- Audit case: `state_relative_or_empty_home_outside_repo` (`relative_state_in_repo=True`, `empty_home_state_path='/.naroth/state.json'`).

### 4. State loader follows a symlinked `~/.naroth` directory and reads state outside home

- Severity: Medium
- Files/lines: `naroth/naroth_cli/chat.py:53-61` (`load_user_state` only `lstat`s the final `state.json`; no parent symlink check). The write path does reject the parent symlink at `naroth/naroth_cli/chat.py:92-95`.
- Repro:
  ```bash
  mkdir -p "$tmp_home" "$outside"
  printf '{"level":"Ultra"}\n' > "$outside/state.json"
  ln -s "$outside" "$tmp_home/.naroth"
  HOME="$tmp_home" naroth --plain
  # enter /level then /exit
  ```
- Expected: a symlinked `~/.naroth` is treated as unsafe state; loader ignores it and defaults to `Smart` (matching the write path's refusal and the no-outside-home boundary).
- Observed: startup loads `Ultra` from `$outside/state.json`: the startup line shows `level: Ultra`, the prompt is `OMNIVARETH [Ultra] >`, and `/level` prints `level: Ultra`. The outside file remains unchanged because `save_user_state` refuses the symlinked parent, so read and write safety disagree.
- Audit case: `state_parent_symlink_loads_outside` (`loaded_outside_state=True`, `outside_unchanged=True`).

## What held

- **State resume**: all five levels (`Simple`, `Smart`, `Super`, `Ultra`, `MAX`) save and resume through `/level NAME` and startup `--level NAME`; default is `Smart` with no state file; `MAX` stays all capitals in banner, prompt, saved state, and voice replies; lowercase `max` is refused without changing state.
- **State safety**: missing, empty, malformed JSON, wrong-shape, invalid-level, relative-`last_repo`, oversized, and unreadable state files fall back safely without a traceback. State files are mode `0600` and a newly created `.naroth` directory is `0700`. A final `state.json` symlink is not loaded and is atomically replaced without changing its target. A symlinked `.naroth` parent prevents state writes to the outside directory. With an absolute `HOME`, state stays in home and no state directory appears in the toy repository.
- **Auto-scan**: zero repos gives an in-voice `needs-repo` reply with no dead-end error and no run; one repo is picked and used; keyword selection picks the named repo and not the alphabetical first; last-repo memory resumes the selected repo and `/repo` override updates memory; a task for another repo does not create runs in the wrong repo. Scan results respect the 50-repo cap and bounded depth, skip non-common directories at depth, never return paths outside resolved home, skip symlinks both inside and outside home, and handle missing or file `HOME` safely without scanning outside it.
- **Arbitrary input and voices**: greetings, thanks, identity, capability, `help me`, `Bruh`, farewell, check-in, questions, random words, and unclear input get deterministic voice panels at all five levels with distinct replies per level; `MAX` replies are uppercase and contain `MAX`. Small talk and unclear input create no run directories and do not call the task runner; a real task still works with a valid repo/config, needs a repo when none is found, and does not run when config validation fails.
- **`/repo`, status bar, config validation**: `/repo` switches and persists the target; status transitions between `needs-repo`, `needs-config`, and `ready` match the actual repo and `.naroth.json` validation; switching from an invalid-config repo back to a valid repo restores `ready`; auto-keyword switching to an invalid-config repo shows `needs-config` and does not run a task; no task runs on an invalid config.
- **Plain mode and control characters**: `--plain`, `NO_COLOR`, and plain `MAX` output contain no ANSI escapes; ESC in non-command input, invalid `/level` values, and repository paths is escaped or omitted; no raw ESC or control bytes leak from report data. Earlier audit cases for panel wrapping, wide characters, duplicate status bars, chat Ctrl+C cleanup, invalid repo paths, plain errors, and prior planner/test defects all remained closed (`25 FIXED`).

## Audit artifact changes

- Added the four new probe cases to `naroth/audit_laptop_cli.py`.
- Changed `_run_cli` in the audit script to isolate `HOME` per call, preventing state written by one probe from changing the saved level of the next probe.
