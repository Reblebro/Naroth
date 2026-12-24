# CLI batch 21 audit — `f7ad111`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/laptop-coding-cli` was not edited or pushed. Review used a detached worktree at the exact commit; holdout run left the target checkout unchanged.

## Exact commit and diff scope

| Field | Value |
| --- | --- |
| Branch | `work/laptop-coding-cli` |
| Exact commit | `f7ad11117ea705d7619d4e1210f54999f67dead0` |
| Parent | `fd2a2e5716d08b7b32faa8d3ddd19147ec7c9f76` (batch 20) |
| Subject | `Add level help, status, and interactive readline` |
| Diff | 4 files, +774 / -20 |
| Verdict | **Batch 21 UI/TTY checks PASS; batch 20 discovery fix FAIL (not present)** |

Follow-up: the CLI tip later moved to `5ed32b37946f08ddcf555648edf4309a7023b845` (parent `f7ad111`), which fixes the two discovery failures; see `laptop-cli-5ed32b3-audit.md`. This note records the exact `f7ad111` audit.

Files: `collaboration/laptop-coding-cli.md` (+9/-? in stat: 9 changed), `naroth/naroth_cli/chat.py` (+269/-? lines), `naroth/naroth_cli/voice.py` (+143), `naroth/tests/test_naroth_cli.py` (+373).

## What landed

- `/help` renders the command list in each level's voice and layout. `/status` shows the current level, repo path, how the repo was chosen (`explicit`, `remembered`, `scan`, or `none`), state, and the last-task summary only after a task has run; before a task, the status panel intentionally has no `last task:` line.
- Plain fallback stays clean for non-TTY input/output, `--plain`, `NO_COLOR=1`, and `TERM=dumb`; readline history/completion is gated to a real TTY, injectable through `readline_module`, clears/restores state, and falls back to plain input if `readline` is missing.
- The batch 20 discovery code is unchanged. The commit does not include the batch 20 fixes.

## Holdout run on the exact commit

Command:

```text
python3 -B audit_holdouts/laptop_cli_next_holdouts.py --checkout .audit-cli-f7ad111
```

Result:

```text
SUMMARY: cases=81 pass=57 honest_abstain=22 unsupported=0 blocked=0 fail=2
FAIL DISC01_home_direct_before_common_nearest [discovery]: direct home child was not picked; wanted .../home/zeta-home
FAIL DISC02_common_folder_immediate_only [discovery]: common-folder grandchild was treated as an immediate child repo
OK target-checkout-unchanged: HEAD/status/diff unchanged
```

- **Batch 21 cases `B21_01`–`B21_10`: all PASS.** Before a task, the holdout now accepts an omitted last-task line or an explicit empty placeholder; `B21_06` still requires a passed last-task summary after a real task. This matches the CLI docs and focused tests.
- **Discovery cases:** `DISC01` and `DISC02` still fail, so the two batch 20 bugs are not fixed at this tip. `DISC03`–`DISC07` pass.
- Existing 64 cases still pass or honestly abstain.

## Focused tests

Ran in the exact CLI worktree:

```text
python3 -B -m unittest -v tests.test_naroth_cli.NarothCliTests.\
test_chat_help_command_voice_layout_all_levels_and_plain_fallback \
test_chat_status_command_repo_choices_and_level_layouts \
test_chat_status_command_last_task_summary_real_and_failed \
test_chat_readline_history_completion_registration_and_no_leak \
test_chat_readline_tty_gate_plain_paths_and_missing_module
```

Result: **5 tests OK in 12.743 s**, exit `0`.

## Unverified / limits

- The full CLI test suite was not run in this job; focused batch 21 tests and the 81-case hidden holdout were run.
- Batch 20 discovery fixes are absent at this commit; rerun `DISC01`/`DISC02` when a fix is pushed.
- No exact wording beyond required observable content is asserted; the batch 21 holdout was adjusted only for the documented pre-task `/status` shape.
- No target-branch edit, merge, or push was done.
