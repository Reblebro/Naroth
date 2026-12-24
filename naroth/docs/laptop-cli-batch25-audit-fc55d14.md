# CLI batch 25 audit — `fc55d14`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/laptop-coding-cli` was not edited or pushed. Review used detached worktrees at the exact commits. The independent hidden batch 25 holdout was written and baseline-tested against parent `38c730f` before the target commit became visible to this audit.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/laptop-coding-cli` |
| Exact commit | `fc55d14fe6e73d020ed8e51f52b583ab003a6984` |
| Parent | `38c730f3e837289da723676a6a30a2b5af4f3c5c` (batch 24) |
| Subject | `Batch 25: add opt-in edit approval gate` |
| Diff | 4 files, +858 / -17 |
| Verdict | **PASS** — hidden batch 25 cases 7/7, 81-case regression 0 failures, full 271-test CLI module and self-test pass |

Changed files: `collaboration/laptop-coding-cli.md`, `naroth/naroth_cli/chat.py`, `naroth/naroth_cli/voice.py`, `naroth/tests/test_naroth_cli.py`.

## Hidden batch 25 holdout

`audit_holdouts/laptop_cli_batch25_holdout.py`:

- At parent `38c730f` (final holdout form): **cases=7 pass=1 fail=6** (exit `1`). The six `/approve` cases fail with unknown command; only `B25_07_default_off` passes, as expected for the old default.
- At `fc55d14`: **cases=7 pass=7 fail=0** (exit `0`).

Cases cover:

- `B25_01_approve_yes_applies`: `/approve on` is accepted, a real task run with `--allow-tests --apply-patch` under `--plain` shows a unified diff preview and a yes/no question, and `y` applies the deferred patch to the original `calc.py` (`return a + b`) without changing HEAD or leaving unexpected git status.
- `B25_02_approve_no_cancels`, `B25_03_approve_empty_cancels`, `B25_04_approve_eof_cancels`: with `--apply-patch` requested, `no`, empty input, and end of input each cancel; the question appears, repo files/HEAD/status are unchanged, and no run directory is left under `.git/naroth-runs`.
- `B25_05_no_edit_no_prompt`: with approval on and `--apply-patch`, an already-correct repo task reports `planner_failed`/no changes, prints no approval question, still consumes `/exit` normally, and leaves the repo unchanged.
- `B25_06_setting_saved_restored_off`: `/help` lists `/approve`; `/approve on` saves the setting, a new launch without sending `/approve on` restores it and applies on `y` with `--apply-patch`, `/approve off` saves off, and the next launch runs with no question and no write.
- `B25_07_default_off`: a fresh HOME runs a task with no `/approve`, prints no question, reaches `/exit` normally, and leaves the repo unchanged.

Plain-mode checks (`--plain` in every case) verify no ANSI escape, no Traceback, and no carriage return. Approval yes applies the deferred patch only when the explicit `--apply-patch` flag is requested, as the target docs state; without that flag, yes continues the normal task flow and the original checkout stays untouched (existing no-apply contract).

Harness note: the first pre-written version expected `/approve on` plus `y` to apply without `--apply-patch`; the target docs/code defer only an already requested `--apply-patch` apply. The holdout was corrected to pass `--apply-patch` in the apply and cancellation cases and to assert no cancelled run directories remain; parent still fails 6/7 and target passes 7/7.

## Diff scope against claims

- `chat.py`: adds `/approve` to slash completions and dispatch, `approve`/`approval` boolean persistence in the existing user state file, startup restore/save hooks, `/help` and `/status` approval rows, proposed-diff rendering with the existing 200-line/20-file limits, yes/no prompt (`y`/`yes` accepted; other, empty, EOF, noninteractive, or interrupt cancel), cancelled-run directory cleanup, and deferred `--apply-patch` application only after approval. Existing `--apply-patch` without approval stays immediate; approval off is the default.
- `voice.py`: adds level-voice approval help, status, question, diff header, set/status/usage and cancel replies for all five levels.
- `tests/test_naroth_cli.py`: adds seven focused tests covering yes/no/empty/EOF cancellation, no-edit prompt skip, saved/restored settings across levels, plain modes and noninteractive streams, proposed-diff line/file cuts, and a real cancelled task with a clean temp repo; no existing assertion was removed or weakened.
- `collaboration/laptop-coding-cli.md`: adds the batch 25 note and claims 271 CLI tests total.

## Checks run

- `./bin/naroth self-test` at `fc55d14`: exit `0`.
- Full `naroth/tests/test_naroth_cli.py` module: **271 tests OK in 200.719 s**, exit `0`, no skips.
- `python3 -B -m py_compile` on `chat.py`, `voice.py`, `tests/test_naroth_cli.py`: OK, exit `0`.
- Existing 81-case holdout `laptop_cli_next_holdouts.py --checkout .audit-cli25-new`: **cases=81 pass=59 honest_abstain=22 unsupported=0 blocked=0 fail=0**, `OK target-checkout-unchanged`.
- `git diff --check HEAD^ HEAD`: OK.
- Target checkout remained unchanged by the holdout and tests.

## Not rerun / could not verify

- Real interactive TTY output, readline completion interaction, and laptop timing/OS behavior were not tested; plain mode and piped stdin were checked.
- The noninteractive stream with no buffered input path is covered by the target's focused test, not by a separate hidden no-input fixture; hidden EOF and empty-input checks passed.
- The full Naroth repository suite (not just the CLI module) was not rerun; batch 25 only changes CLI files, docs, and CLI tests.
- The seven new focused tests were run as part of the full 271-test CLI module, not separately listed by name.
- No target-branch edit, merge, or push was done.
