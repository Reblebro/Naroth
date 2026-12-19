# CLI batch 22 audit — `241a273`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/laptop-coding-cli` was not edited or pushed. Review used a detached worktree at the exact commit; holdout runs left the target checkout unchanged. The independent hidden batch 22 holdout was written and committed (`3a50556ea1c8d2d76bf6ed3657ced04bca4d73cd`) before batch 22 landed.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/laptop-coding-cli` |
| Exact commit | `241a27352de536798d4c7d7997b644637af37e1c` |
| Parent | `5ed32b37946f08ddcf555648edf4309a7023b845` |
| Subject | `Add /repos list and numbered /repo selection` |
| Diff | 4 files, +422 / -9 |
| Verdict | **PASS** — hidden batch 22 cases 6/6, existing 81-case holdout has 0 failures, focused tests pass |

Changed files: `collaboration/laptop-coding-cli.md`, `naroth/naroth_cli/chat.py`, `naroth/naroth_cli/voice.py`, `naroth/tests/test_naroth_cli.py`.

## Hidden batch 22 holdout

`audit_holdouts/laptop_cli_batch22_holdout.py` is separate from the existing 81-case holdout.

- At parent `5ed32b3`: **cases=6 pass=1 fail=5** (exit `1`). Only `B22_04_repo_path_unchanged` passes; `/repos` is an unknown command, numbered selection and level-voice listing fail, and `/repos` is absent from completion.
- At `241a273`: **cases=6 pass=6 fail=0** (exit `0`).

Cases:

- `B22_01_repos_list_output`: `/repos` lists both scanned repos with numbered entries 1 and 2.
- `B22_02_repo_number_selection`: `/repo 1` selects the first listed repo and changes `/repo` output.
- `B22_03_stale_or_unknown_number_error`: pre-`/repos` number, out-of-range/unknown numbers produce errors and keep the current repo; unknown/empty-list wording is checked. (Stale deletion is separately covered by the worker's focused test; see Unverified / limits.)
- `B22_04_repo_path_unchanged`: `/repo <path>` selects, switches, and runs a task in the chosen explicit repo.
- `B22_05_repos_and_number_all_levels`: `/repos`, `/repo 1`, `/status` work in all five level voices, with distinct list voice content and the selected repo shown in status.
- `B22_06_tab_completion`: Tab completion offers `/repos` and keeps `/repo` on slash-command prefixes.

Harness adjustment note: the first run exposed two holdout issues, not target defects. The numbered-entry parser read `22` from the temporary directory name `cli-batch22-holdout` instead of the entry number; it now requires the entry marker `<number>.`. The completion case also initially required `/repo ` argument completion (repo numbers/paths), which batch 22 does not claim; the docs and tests claim slash-command completion including `/repos`. The case was narrowed to assert `/repos` and `/repo` slash completion. With those corrections, parent still fails 5/6 and `241a273` passes 6/6.

## Diff scope against claims

- `chat.py`: `SLASH_COMPLETIONS` adds `/repos`; `ChatSession` stores the last `/repos` list in `repo_list`; `/repos` calls `_show_repos`, rescans, stores entries, and renders `voice.repos_panel` with the current marker. `/repo NUMBER` parses an optionally quoted signed integer, rejects no-list/unknown/out-of-range/stale values in level voice without rescans, and on success selects the valid normal Git repo, marks it as an auto scan pick, remembers it, updates status, and prevents later keyword auto-pick from overriding the explicit number choice. `/repo PATH` keeps its existing explicit behavior. `/help` and completion list `/repos`.
- `voice.py`: adds `repos_panel` with distinct titles/intros/messages for Simple, Smart, Super, Ultra, and MAX, numbered name/path rows, `(current)` marker (`(CURRENT)` for MAX), and empty-list text; adds `repo_selected_reply` and `repo_number_error` templates for no-list, stale, unknown/out-of-range, and empty-list in all five voices; adds `/repos` to each level's help panel.
- `collaboration/laptop-coding-cli.md`: documents `/repos`, `/repo NUMBER` errors, level voices, completion, and batch 22 history (claims 255 CLI tests total).
- `naroth/tests/test_naroth_cli.py`: updates the existing readline completion assertion for `/repo` plus `/repos` and adds five focused tests for list output, numbered selection, errors across levels, path selection, and help/completion. No existing test assertion was removed or weakened.

## Other checks run

- `python3 -m py_compile` on `chat.py`, `voice.py`, `tests/test_naroth_cli.py`: OK.
- Five new focused tests (list all levels, number selection, errors/no-list across levels, path selection unchanged, help/completion): **5 tests OK in 4.277 s**, exit `0`.
- Existing `test_chat_readline_history_completion_registration_and_no_leak`: **1 test OK in 0.038 s**, exit `0`.
- `./bin/naroth self-test`: exit `0`.
- Existing 81-case holdout `audit_holdouts/laptop_cli_next_holdouts.py --checkout .audit-cli`: **cases=81 pass=59 honest_abstain=22 unsupported=0 blocked=0 fail=0**, `OK target-checkout-unchanged`. No regression.

## Unverified / limits

- The full 255-test CLI module was not rereun; the five new focused tests, the existing completion test, self-test, and both hidden holdout suites were run.
- Hidden `B22_03` exercises no-list, unknown, and out-of-range number errors; the stale-after-deletion guard was exercised by the focused worker test (which deletes a listed repo before `/repo 2`), not as a separate hidden subcase.
- Tab completion was checked for slash commands (`/repos`, `/repo`); argument completion for `/repo <number>` or `/repo <path>` is not claimed by this commit and was not required. Controlled fake TTY/readline was used, not a real interactive terminal.
- No target-branch edit, merge, or push was done.
