# CLI batch 24 audit — `38c730f`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/laptop-coding-cli` was not edited or pushed. Review used a detached worktree at the exact commit; the independent hidden batch 24 holdout was written and baseline-tested against parent `77f4925` before the target commit became visible to this audit.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/laptop-coding-cli` |
| Exact commit | `38c730f3e837289da723676a6a30a2b5af4f3c5c` |
| Parent | `77f4925f339a14599d335bc5c7c8eff91dfc25cc` (batch 23) |
| Subject | `Batch 24: add read-only /diff and post-task usage line` |
| Diff | 5 files, +563 / -1 |
| Verdict | **PASS** — hidden batch 24 cases 6/6, 81-case regression 0 failures, focused tests and self-test pass |

Changed files: `collaboration/laptop-coding-cli.md`, `naroth/naroth_cli/chat.py`, `naroth/naroth_cli/theme.py`, `naroth/naroth_cli/voice.py`, `naroth/tests/test_naroth_cli.py`.

## Hidden batch 24 holdout

`audit_holdouts/laptop_cli_batch24_holdout.py`:

- At parent `77f4925`: **cases=6 pass=0 fail=6** (exit `1`); parent `/diff` is an unknown command and `/help` has no `/diff` line.
- At `38c730f`: **cases=6 pass=6 fail=0** (exit `0`).

Cases cover:

- `B24_01_help_diff_usage_all_levels`: `/help` shows a `/diff` usage line in all five level voices.
- `B24_02_diff_no_task_yet`: `/diff` before any task gives a clear no-task reply, no unknown command, and leaves repo files, HEAD, status, and run directories unchanged.
- `B24_03_diff_after_real_task`: a real task with `--allow-tests` changes `calc.py` in the isolated copy; `/diff` shows `-    return a - b` and `+    return a + b`; task report shows the post-task usage line with real values (`files changed 1`, `lines added 1`, `lines removed 1`, `steps 1`, `commands run 2`); original repo files/HEAD/status stay unchanged and only one run directory exists.
- `B24_04_diff_task_no_change`: a real task on an already-correct repo reports `planner_failed` with no changed files; `/diff` gives a clear empty-diff reply; usage line shows zero values; repo stays unchanged.
- `B24_05_diff_cut_and_readonly`: programmatic session with a 1000-line synthetic diff; `/diff` shows the start of the diff, prints `more lines not shown`, truncates the tail (fewer than 900 marker lines), has no ANSI/Traceback, and changes no repo files, HEAD, status, or run directories.
- `B24_06_plain_repeated_diff_readonly`: plain repeated `/diff` after a real task shows the same diff output both times, has no ANSI/Traceback, leaves original repo unchanged, and creates no extra run directories.

Harness note: the prewritten holdout first treated the new usage line as only a `/help` line. The target adds both a `/help` entry and a post-task usage line from real report values; the holdout was extended with post-task usage assertions (real values after change, zero values after no change). Parent still fails 6/6 and target passes 6/6 under the extended holdout.

## Diff scope against claims

- `chat.py`: adds `MAX_DIFF_LINES=200`, `MAX_DIFF_FILES=20`, bounded read helpers, newest recorded-report lookup under `.git/naroth-runs` (read-only), `changes.patch` fallback, line/file caps, `/diff` command handling and `/diff` completion entry. `_run_task` saves the in-session report. Startup/help/diff paths use read-only reads and never write to the repo (no target repo writes were observed).
- `voice.py`: adds `/diff` to `help_panel` in all five levels plus level-voice helpers for usage stats/line, diff header, no-task reply, no-change reply, and cut reply containing `more lines not shown`.
- `theme.py`: appends the short usage line from real report values to the rendered task report, with plain/color wrapping and gap handling.
- `tests/test_naroth_cli.py`: adds five focused tests for real change, no-change all levels, no-task all levels and help/completion, line and file cuts, and plain fallback modes with fake writer; no existing assertion was removed or weakened.
- `collaboration/laptop-coding-cli.md`: adds the batch 24 note (claims 264 CLI tests total).

## Checks run

- `python3 -m py_compile` on `chat.py`, `theme.py`, `voice.py`, `tests/test_naroth_cli.py`: OK.
- Five new focused CLI tests: **5 tests OK in 1.013 s**, exit `0`.
- `./bin/naroth self-test`: exit `0`.
- Existing 81-case holdout `laptop_cli_next_holdouts.py --checkout .audit-cli`: **cases=81 pass=59 honest_abstain=22 unsupported=0 blocked=0 fail=0**, `OK target-checkout-unchanged`. No regression.

## Not rerun / could not verify

- The full 264-test CLI module was not rerun; the 5 new focused tests, the 81-case regression, and the hidden batch 24 holdout were run.
- Real interactive TTY output and real timing on a laptop were not tested; plain mode and piped stdin were checked.
- The hidden 1000-line diff exercises the line cap; the file cap is covered by the target's focused test, not by a separate hidden fixture.
- Older batch 23 launch panel checks were not expanded beyond the hidden batch 24 checks and the existing 81-case regression.
- No target-branch edit, merge, or push was done.
