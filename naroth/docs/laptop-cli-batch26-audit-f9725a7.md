# CLI batch 26 audit — `f9725a7`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/laptop-coding-cli` was not edited or pushed. Review used detached worktrees at the exact commits. The independent hidden batch 26 holdout was written and baseline-tested against parent `fc55d14` before the target commit became visible to this audit.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/laptop-coding-cli` |
| Exact commit | `f9725a78cc50bcf72b7173e6bec499fb16d0155b` |
| Parent | `fc55d14fe6e73d020ed8e51f52b583ab003a6984` (batch 25) |
| Subject | `Batch 26: add /compact and saved chat turns` |
| Diff | 4 files, +685 / -3 |
| Verdict | **PASS** — hidden batch 26 cases 4/4, 81-case regression 0 failures, full 276-test CLI module and self-test pass |

Changed files: `collaboration/laptop-coding-cli.md`, `naroth/naroth_cli/chat.py`, `naroth/naroth_cli/voice.py`, `naroth/tests/test_naroth_cli.py`.

## Hidden batch 26 holdout

`audit_holdouts/laptop_cli_batch26_holdout.py`:

- At parent `fc55d14` (final holdout form): **cases=4 pass=0 fail=4** (exit `1`). All `/compact` cases fail with unknown command; session 1 also lacks the compact counts.
- At `f9725a7`: **cases=4 pass=4 fail=0** (exit `0`).

Cases cover:

- `B26_01_help_status_nothing`: fresh plain session `/help`, `/status`, `/compact`, `/exit`; `/help` lists `/compact`, status/output has a turn/compact line, fresh `/compact` says there is nothing to fold, repo files/HEAD/status are unchanged, and no run storage is created.
- `B26_02_compact_folds_newest`: eight real task turns with `--allow-tests` under `--plain`, then `/compact` and `/status`; output shows folded count `2`, kept newest `6`, a `Summary: folded 2 turns` line, `context: 2 folded, 6 kept`, and the explicit `turn budget target` line; repo files/HEAD/status are unchanged.
- `B26_03_one_turn_nothing`: one real task turn, then `/compact`; reply takes the nothing-to-fold path and repo is unchanged.
- `B26_04_persists_relaunch`: eight turns and `/compact` in session 1 produce `2 folded, 6 kept`; a new launch with the same HOME restores the `Summary: folded 2 turns` line and `context: 2 folded, 6 kept` in output and `/status`, relaunch `/compact` with six kept turns says nothing to fold, and repo files/HEAD/status stay unchanged.

Plain-mode checks (`--plain` in every case) verify no ANSI escape, no Traceback, and no carriage return. Raw repo snapshots exclude `.git` run storage; working files, HEAD, and status are compared unchanged.

Harness note: the pre-written holdout first used four turns and expected three folded turns plus the newest turn kept whole. The target docs/code define a six-turn budget and keep the newest six turns whole; the holdout was corrected to use eight turns (2 folded, 6 kept), with assertions for the summary line, context counts, budget line, and relaunch restoration. Parent still fails 4/4 and target passes 4/4 under the corrected holdout.

## Diff scope against claims

- `chat.py`: adds `/compact` to slash completions and dispatch; adds a `.naroth/session.json` user session store under HOME with owner-only permissions and safety checks; records completed chat and task turns with safe metadata; folds older turns when total exceeds six into a `Summary: folded N turns into one line (...)` summary; saves folded/kept counts, folded task/chat counts, and summary; restores the summary/context on startup and relaunch; shows context counts in `/status` and `/help` in every level; handles six-or-fewer turns with a nothing-to-fold reply; never writes inside the target repo.
- `voice.py`: adds `CONTEXT_TURN_BUDGET = 6`, context line (`context: N folded, M kept (turn budget target: keep newest 6)`), compact summary line, level-voice compact reply/nothing-to-fold replies, and help/status approval+context rows.
- `tests/test_naroth_cli.py`: adds five focused tests for folding eight turns in every level, nothing-to-fold voice with untouched session, relaunch restored counts/dropped context, help/status/completion in every level, and repo/target-file invariance on dirty and untracked fixtures; no existing assertion was removed or weakened.
- `collaboration/laptop-coding-cli.md`: adds the batch 26 note and claims 276 CLI tests total.

## Checks run

- `./bin/naroth self-test` at `f9725a7`: exit `0`.
- Full `naroth/tests/test_naroth_cli.py` module: **276 tests OK in 238.686 s**, exit `0`, no skips.
- `python3 -B -m py_compile` on `chat.py`, `voice.py`, `tests/test_naroth_cli.py`: OK, exit `0`.
- Existing 81-case holdout `laptop_cli_next_holdouts.py --checkout .audit-cli26`: **cases=81 pass=59 honest_abstain=22 unsupported=0 blocked=0 fail=0**, `OK target-checkout-unchanged`.
- `git diff --check HEAD^ HEAD`: OK.
- Target checkout remained unchanged by the holdout and tests.

## Not rerun / could not verify

- Real interactive TTY output, readline completion interaction, and laptop timing/OS behavior were not tested; plain mode and piped stdin were checked.
- The hidden holdout uses Smart level and real task turns; all five level voices and saved session file internals are covered by the target's five focused tests (run inside the full 276-test module), not by separate hidden fixtures for every level.
- The full Naroth repository suite (not just the CLI module) was not rerun; batch 26 only changes CLI files, docs, and CLI tests.
- No target-branch edit, merge, or push was done.
