# CLI batch 23 audit — `77f4925`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/laptop-coding-cli` was not edited or pushed. Review used a detached worktree at the exact commit; holdout runs left the target checkout unchanged. The independent hidden batch 23 holdout was written before the target commit became visible to this audit.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/laptop-coding-cli` |
| Exact commit | `77f4925f339a14599d335bc5c7c8eff91dfc25cc` |
| Parent | `241a27352de536798d4c7d7997b644637af37e1c` (batch 22) |
| Subject | `Add launch status panel details` |
| Diff | 4 files, +325 / -8 |
| Verdict | **PASS** — hidden launch panel cases 6/6, focused tests pass, existing 81-case holdout has 0 failures |

Changed files: `collaboration/laptop-coding-cli.md`, `naroth/naroth_cli/chat.py`, `naroth/naroth_cli/voice.py`, `naroth/tests/test_naroth_cli.py`.

## Hidden batch 23 holdout

`audit_holdouts/laptop_cli_batch23_holdout.py` is separate from the existing 81-case holdout.

- At parent `241a273`: **cases=6 pass=0 fail=6** (exit `1`); parent startup lacks repo name/path lines, `repo: no repo yet`, git branch/tree details, and the `/repos` hint.
- At `77f4925`: **cases=6 pass=6 fail=0** (exit `0`).

Cases:

- `B23_01_launch_panel_ready_explicit`: extension of the existing `OMNIVARETH CHAT` panel shows CLI version, exact level, repo name and path, clean Git branch/tree, ready state, one hint line naming `/repos`, `/level`, `/help`, and `/status` still works.
- `B23_02_launch_panel_needs_config`: plain Git repo without config shows needs-config plus repo and Git details.
- `B23_03_launch_panel_needs_repo`: empty home/cwd shows `repo: no repo yet`, needs-repo, no git line, and `/repo <path>` guidance.
- `B23_04_launch_panel_auto_remembered`: remembered repo on the next launch shows its name, path, branch, and hint.
- `B23_05_launch_panel_all_levels`: all five levels show the launch panel with exact level casing, distinct title, distinct hint, and level-voiced git wording; MAX uses `MAX` casing.
- `B23_06_launch_panel_dirty_and_fallbacks`: dirty tree is shown as dirty (not clean); `launch_git_status` returns `not-git` for a non-Git folder, `path-gone` for a missing path, `none` for no repo, `missing-git` when Git is unavailable, and `unavailable` on timeout.

Harness adjustment note: the first hidden run failed on an invented "launch/status" panel title and a chosen-source field. The documented feature extends the existing `OMNIVARETH CHAT` panel in place and adds repo name/path, Git branch/tree, and a hint line; the holdout was corrected to test those claimed fields and fallbacks. A follow-up assertion that `/status` appears literally in piped output was also corrected to check the `/status` panel title. Under the corrected holdout, parent still fails 6/6 and `77f4925` passes 6/6.

## Diff scope against claims

- `chat.py`: adds `launch_git_status(repo)` with a 1-second bounded read-only `git status --porcelain=v2 --branch` call using safe Git flags and `repo_mod.git_env()`, returning `git` with branch/dirty state or short fallbacks (`none`, `path-gone`, `not-git`, `missing-git`, `unavailable`). `_startup` now builds repo name, calls `launch_git_status`, and renders `voice.launch_panel(...)` instead of the previous hard-coded chat panel; it does not run in or modify the target repo and does not add a second panel.
- `voice.py`: adds `launch_panel` with the legacy chat line, version line, `repo name: ... | repo path: ...` or `repo: no repo yet`, a voiced git line with branch and clean/dirty tree plus fallback lines, state line, and one hint naming `/repos`, `/level`, `/help`; titles/hints/git wording differ by level voice and MAX keeps uppercase `MAX`.
- `collaboration/laptop-coding-cli.md`: documents the extended in-place launch panel, base-fields, fallbacks, and batch 23 note (claims 259 CLI tests total).
- `naroth/tests/test_naroth_cli.py`: adds four focused tests for panel lines and level voices, no-repo, non-Git/path-gone/missing-Git/timeout, and dirty tree. No existing assertion was removed or weakened.

## Other checks run

- `python3 -m py_compile` on `chat.py`, `voice.py`, `tests/test_naroth_cli.py`: OK.
- Four new focused tests: **4 tests OK in 2.884 s**, exit `0`.
- Existing 81-case holdout `audit_holdouts/laptop_cli_next_holdouts.py --checkout .audit-cli`: **cases=81 pass=59 honest_abstain=22 unsupported=0 blocked=0 fail=0**, `OK target-checkout-unchanged`. No regression.

## Unverified / limits

- The full 259-test CLI module was not rereun; the four new focused tests, the 81-case holdout, and the hidden batch 23 holdout were run.
- Real interactive TTY output and real timing on a laptop were not tested; plain output and mocked/short-fallback paths were checked.
- The hidden holdout checks `/status` still works after the launch panel but does not re-test every earlier batch 21/22 feature beyond the 81-case regression suite.
- No target-branch edit, merge, or push was done.
