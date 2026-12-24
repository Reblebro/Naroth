# CLI batch 27 audit — `00d5c86`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/laptop-coding-cli` was not edited or pushed. Review used detached worktrees at the exact commits. The independent hidden batch 27 holdout was written and baseline-tested against parent `f9725a7` before the target commit became visible to this audit.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/laptop-coding-cli` |
| Exact commit | `00d5c86afacd706a028282752eec8a82738bdd7d` |
| Parent | `f9725a78cc50bcf72b7173e6bec499fb16d0155b` (batch 26) |
| Subject | `Batch 27: add /new fresh conversation command` |
| Diff | 4 files, +377 / -1 |
| Verdict | **PASS** — hidden batch 27 cases 4/4, 81-case regression 0 failures, full 281-test CLI module and self-test pass |

Changed files: `collaboration/laptop-coding-cli.md`, `naroth/naroth_cli/chat.py`, `naroth/naroth_cli/voice.py`, `naroth/tests/test_naroth_cli.py`.

## Hidden batch 27 holdout

`audit_holdouts/laptop_cli_batch27_holdout.py`:

- At parent `f9725a7` (final holdout): **cases=4 pass=0 fail=4** (exit `1`). `/new` is unknown; the stale case also has no `/new` confirmation line.
- At `00d5c86`: **cases=4 pass=4 fail=0** (exit `0`).

Cases cover:

- `B27_01_new_after_compact_resets`: eight real task turns with `--allow-tests`, `/compact` (2 folded, 6 kept, folded summary), `/new`, `/status` at level Ultra. `/new` prints the Ultra voice line, `/status` reports `context: 0 folded, 0 kept` after it, no old folded summary appears after `/new` (and appears only once overall), level Ultra and the repo path stay, session JSON has empty `turns`, `folded: 0`, empty `summary`, and repo files/HEAD/status stay unchanged.
- `B27_02_relaunch_starts_empty`: eight turns plus compact in level Super, then relaunch `/new` and `/status`; session becomes empty and keeps level/repo; a third launch `/status`, `/compact`, `/status` shows zero counts, no folded summary, and an empty-session `/compact`; repo unchanged.
- `B27_03_stale_old_session_file`: eight turns plus compact in level MAX, saves old session bytes with old turn/summary markers, runs `/new`; the session file is rewritten to empty and differs from old bytes; a backup kept outside HOME stays unchanged and is not loaded; relaunch `/status` and `/compact` stay empty; no file under `.naroth` keeps the old session text; repo unchanged.
- `B27_04_empty_new_all_levels_help`: fresh homes in Simple, Smart, Super, Ultra, and MAX run `/help`, `/status`, `/new`, `/status`, `/help`; `/help` lists `/new` in all five levels, `/new` prints the level-voice empty reply (`No conversation yet...`), `/status` shows `context: 0 folded, 0 kept`, level and repo remain, fresh empty `/new` creates no session file, and repo files/HEAD/status stay unchanged.

Harness note: the first pre-written holdout form used a broad `reset|cleared|started` confirmation regex and expected an empty session file after fresh `/new`. That regex matched the hyphenated temp repo name `new-reset-repo` in the prompt line; the empty case also differed from the documented "says so and changes nothing" path. The harness was corrected to skip prompt/goodbye lines, match explicit fresh-conversation phrases, require no session file when fresh empty `/new` runs, and to check the stale guarantee as a rewritten session file plus clean relaunch (not detection of a manually overwritten session file, which the target docs do not claim). Parent still fails 4/4 and target passes 4/4.

## Diff scope against claims

- `chat.py`: adds `/new` to slash completion and dispatch; `_new_conversation` returns a level-voice nothing-to-clear reply without writing when no turns/folded state exists; otherwise clears turns, folded counts, summary, folded task/chat counts, last folded status, last task, and last report, saves the session file, then prints the level-voice new reply. Level, approval, repo, state file, and repo files are not changed.
- `voice.py`: adds `/new` help lines in all five level voices, `new_reply` (five distinct level lines, including MAX `fresh board. same tools. go.`), and `new_nothing_reply` (five distinct empty-session lines).
- `tests/test_naroth_cli.py`: adds five focused tests for resetting turns/folded counts in every level, empty `/new` untouched session, relaunch without old-turn replay, preserved level and auto-scanned repo without rescanning, zero `/status`, `/help`, and repo/target-file invariance on dirty and untracked fixtures.
- `collaboration/laptop-coding-cli.md`: adds the batch 27 paragraph and claims 281 CLI tests total.

## Checks run

- `./bin/naroth self-test` at `00d5c86`: exit `0`.
- Focused five new chat tests: **5 tests OK in 0.554 s**, exit `0`.
- Full `naroth/tests/test_naroth_cli.py` module: **281 tests OK in 198.335 s**, exit `0`.
- Existing 81-case holdout `laptop_cli_next_holdouts.py --checkout .audit-cli27`: **cases=81 pass=59 honest_abstain=22 unsupported=0 blocked=0 fail=0**, `OK target-checkout-unchanged`.
  - First regression run failed only its final checkout-unchanged check because the audit's own `py_compile` had written `__pycache__` into the target worktree. The audit removed those untracked files and reran the full 81-case regression, which passed with the checkout unchanged.
- `python3 -B -m py_compile` on `chat.py`, `voice.py`, `tests/test_naroth_cli.py`: OK, exit `0`.
- `git diff --check HEAD^ HEAD`: OK.
- Target worktree status was clean after removing audit-created `__pycache__`.

## Not rerun / could not verify

- Real interactive TTY output, readline completion interaction, and laptop timing/OS behavior were not tested; all holdout runs used plain mode and piped stdin.
- The hidden holdout runs `/new` in all five level voices in the empty/help case and in Ultra, Super, and MAX in the compact/relaunch cases; all five level replies are implemented in `voice.py` and covered by the target's five focused tests (run inside the full 281-test module), not by separate hidden fixtures for every level in every state.
- Manual overwrite of `.naroth/session.json` with an old backup is outside the documented guarantee; the tested guarantee is that `/new` rewrites the session file empty so normal relaunch cannot replay dropped turns.
- The full Naroth repository suite (not just the CLI module) was not rerun; batch 27 changes only CLI files, docs, and CLI tests.
- No target-branch edit, merge, or push was done.
