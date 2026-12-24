# CLI product-goal check — "Codex UI and usage but better"

Audit date: 2026-12-19. Target: `work/laptop-coding-cli` at exact tip `03241f2b45d5078a89e3e7982a45141d24674b85`. This is a report only. The target branch was not edited, merged, or pushed; the fresh detached worktree was removed after review.

## Summary

The listed product-goal behaviors are implemented in the CLI and covered by tests. Safe real CLI runs in temporary homes and directories confirmed the level list, all five no-repo replies, `/level` switching, saved-level resume, auto-scan of a repo outside the current directory, and absence of the old `no target repository` dead end.

| Requirement | Status | Evidence and limits |
| --- | --- | --- |
| Five levels: Simple, Smart, Super, Ultra, MAX | **Implemented and tested** | `levels.py` defines the five ordered specs. `--help` shows `{Simple,Smart,Super,Ultra,MAX}` and default saved level else `Smart`. Actual runs at all five levels returned rc 0 and `NAROTH // <level>`. One partial nuance: `retry_budget` values above 1 are stored and displayed, but the code's scope note says values above 1 do not add more fallback passes yet. |
| MAX is all caps | **Implemented and tested** | The visible level name is `MAX` in help, banners, and state-facing prompts. MAX voice replies are uppercase and use `MAX`. Tests check level order, capitalization, help, and rendered banners. |
| Ultra uses less than MAX | **Implemented and tested** | Every Ultra budget is below MAX: edits 24 < 32, rounds 40 < 80, retry 3 < 5, timeout 300 s < 480 s, cap 600 s < 900 s, effect `strong` < `full`. `test_level_budgets_are_real_monotonic_and_max_is_largest` checks the ordering; real CLI tests check edit budget and timeout cap. |
| Distinct talking voice per level | **Implemented and tested** | `voice.py` has per-level reply tables for greetings, small talk, no-repo replies, and repo-picked replies. `theme.py` gives each level its own banner, effect, and markers. Tests cover greetings, small talk, `/level` voice changes, no-repo replies at every level, and arbitrary chat input. Task reports share one structure with level-specific banners/effects/markers; the distinct prose voice is in chat and notice replies, not separately generated prose for every task result. |
| `/level` switching | **Implemented and tested** | In-chat `/level` changes the active level; `/level` with no argument switches to Smart, `/level MAX` to MAX, `/level Ultra` to Ultra, and invalid levels are refused. Tests cover switching, banners, caps, switching back, and invalid input. Actual run confirmed `/level` → Smart, `/level MAX` → MAX, and `/level Ultra` → Ultra. |
| Remember the last level | **Implemented and tested** | The chosen level is saved to `~/.naroth/state.json`; a later run resumes it, with `Smart` as fallback. Tests cover saved-level resume and safety checks for unsafe home paths and symlinked state directories. Actual run saved `{"level": "Ultra"}` and the next run resumed the Ultra prompt. |
| Auto-scan repos without `/repo` | **Implemented and tested, with bounded scope** | `scan_repos` checks the current directory and common directories under home (capped at 300 directories / 50 repositories), skips symlinks outside scope, prefers a cwd repo, auto-picks a single repo, and picks from multiple repos by task keywords with saved-last-repo tie-break. Auto-scanned repos without config use defaults. Tests cover zero, one, and multiple repos, symlink rejection, unsafe homes, and no-config scans. Actual run from outside cwd with `$HOME/code/only-repo` picked the repo, showed `STATE ready`, a voice pick, and `result: PASSED`. The scan does not search the whole filesystem or repos outside home/cwd; `/repo` remains available for those cases. |
| Always reply in level voice instead of dead-ending with "no target repository" | **Implemented and tested** | `_missing_repo_reply` calls `voice.no_repo_reply` for the active level, and the CLI code has no `"no target repository"` string. Tests cover zero-repo auto-scan in voice without running a task, arbitrary input at all levels without a dead end, empty-folder chat without a repo, and missing/invalid explicit repo handling that keeps chat open. Actual runs in empty temporary homes at all five levels returned rc 0, showed `NAROTH // <level>` and a no-repo voice reply, never printed `no target repository`, and did not start a task or `planner_failed`. |

## Level budgets checked in `levels.py`

| Level | Edit budget | Rounds | Retry budget | Timeout (s) | Cap (s) | Effect | MAX |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| Simple | 4 | 4 | 0 | 30 | 60 | quiet | false |
| Smart | 8 | 8 | 1 | 120 | 180 | quiet | false |
| Super | 16 | 20 | 2 | 180 | 300 | accent | false |
| Ultra | 24 | 40 | 3 | 300 | 600 | strong | false |
| MAX | 32 | 80 | 5 | 480 | 900 | full | true |

## Code and tests reviewed at `03241f2`

- `naroth/naroth_cli/levels.py`: five level specs, ordering, `MAX_EDITS=32`, default `Smart`, and budgets.
- `naroth/naroth_cli/chat.py`: state save/load, `/level`, auto-scan integration, missing-repo reply path, and chat loop behavior.
- `naroth/naroth_cli/voice.py`: per-level greetings, small talk, no-repo, and repo-picked replies.
- `naroth/naroth_cli/theme.py`: per-level banners, effects, markers, and plain fallback.
- `naroth/naroth_cli/__main__.py`: level choices in help, default selection, and command entry points.
- `naroth/tests/test_naroth_cli.py`: focused coverage includes `test_level_order_max_capitalization_and_help`, `test_level_budgets_are_real_monotonic_and_max_is_largest`, `test_real_cli_level_edit_budget_and_timeout_cap`, `test_chat_level_voices_greetings_and_small_talk`, `test_chat_level_switch_changes_voice`, `test_chat_saved_level_resumes_default_smart_and_max_caps`, `test_chat_auto_scan_zero_repos_replies_in_voice_and_never_runs`, `test_chat_auto_scan_single_repo_autopicks_shows_status_and_runs_task`, `test_chat_auto_scan_multiple_repos_keyword_pick_and_last_repo_memory`, `test_chat_arbitrary_input_replies_all_levels_no_dead_end_or_runs`, `test_terminal_ui_polish_rendered_banner_prompt_voice_and_version_all_levels`, and `test_auto_scanned_repo_without_config_uses_default_and_runs_task`.

## Safe real CLI runs

All runs used temporary homes and working directories; no real user home, state file, or repository was modified.

- `--help` showed `{Simple,Smart,Super,Ultra,MAX}` and default saved level else Smart.
- Empty-home chat at each of Simple, Smart, Super, Ultra, and MAX: rc 0, level banner present, no-repo level voice reply present, no `no target repository`, no task run.
- In-chat `/level` → Smart, `/level MAX` → MAX, `/level Ultra` → Ultra; state written as `{"level": "Ultra"}`; the next invocation resumed Ultra.
- Auto-scan from a directory outside the repo with only `$HOME/code/only-repo` present: repo auto-picked, `STATE ready`, voice pick, task ran with `result: PASSED`.

## Unverified / limits

- The full 224-test CLI gate was not rerun for this goal check. It passed at this same commit in the batch 16 audit recorded at `a67e250`.
- TTY colors, spinner, and MAX animation were not visually inspected in a real terminal. They are covered by tests (`test_chat_fake_tty_spinner_and_max_animation`, `test_theme_levels_color_plain_fallback_and_animation_gate`, `test_terminal_ui_polish_*`) and the actual runs were non-TTY/plain.
- "Voice" here is text style and prose, not speech audio.
- Auto-scan is deliberately bounded to cwd and common home directories; repositories elsewhere still need `/repo`.
- Broader "Codex UI and usage but better" is **not proven**. The specific UI/chat behaviors listed above are implemented and tested, but the CLI is a local deterministic planner with bounded repair families, not a full general coding model, and no benchmark against Codex exists in this commit. The "better" claim remains unverified.
