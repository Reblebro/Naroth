# CLI batch 19 audit — `6a84bf7`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/laptop-coding-cli` was not edited or pushed. Static review used a detached worktree at the exact commit; focused tests, full tests, gate, and holdout ran on that exact worktree and left it unchanged.

## Exact commit and diff scope

| Field | Value |
| --- | --- |
| Branch | `work/laptop-coding-cli` |
| Exact commit | `6a84bf715f80efae0570ce163754d9fadb2e02d6` |
| Parent | `59006f7dc113ecc7d467dc6d35c890e71a91f812` |
| Subject | `Wire level presenter into live CLI sessions` |
| Diff | 5 files, +631 / -26 |
| Verdict | **PASS** (unverified items listed below) |

| File | Insertions | Deletions |
| --- | ---: | ---: |
| `collaboration/laptop-coding-cli.md` | 2 | 0 |
| `naroth/naroth_cli/chat.py` | 40 | 25 |
| `naroth/naroth_cli/presenter.py` | 243 | 0 |
| `naroth/naroth_cli/theme.py` | 14 | 0 |
| `naroth/tests/test_naroth_cli.py` | 332 | 1 |
| **Total** | **631** | **26** |

The documentation change is the two-line Batch 19 note at `collaboration/laptop-coding-cli.md:481`. No other tracked file changed.

## Presenter and live chat wiring

- `naroth/naroth_cli/presenter.py` adds `SessionPresenter`. Its constructor accepts keyword arguments `level`, `repo`, `stream`, `writer`, `clock`, `plain`, `force_color`, `env`, `width`, `animate=True`, `frame_interval=0.08`, and `sleep`. Defaults are `sys.stdout`, `time.monotonic`, and `time.sleep`. `writer` can be a callable or an object with `write`/`flush`. All writes use one lock.
- Mode decisions delegate to `theme.plain_fallback`, `theme.spinner_enabled`, and `theme.animation_enabled` with the injected `env`, `width`, `plain`, and `force_color`.
- `start()` writes the banner, a newline, and the status line. `begin_work()` marks work active, records the clock start, hides the cursor, and writes the first spinner frame through `tick(force=True)`. `tick()` returns `None` when work is not active or when no frame changed. When active, the frame index is derived only from injected clock elapsed time (`elapsed / frame_interval` modulo the level frame tuple). `end_work()` clears `_running` and `_spinner_active`, shows the cursor and clears the line (`\r\x1b[2K\x1b[?25h`) when a spinner started, and later `tick()` calls do nothing. `working()` wraps `begin_work`/`end_work` and optionally runs a background ticker.
- Plain fallback has no spinner and no ANSI; `begin_work()` writes `naroth: <label>\n`. The focused test checks non-TTY, `NO_COLOR`, `TERM=dumb`, and `--plain` against one identical output per level. It checks no `⠋` spinner frame, banner/status lines, `attempts`/`steps`, `RUN STEPS`, and the exact report ending. It also checks that none of the four plain modes sleep or animate.
- `levels.py` keeps `Ultra` at `effects="strong", animation=False` (one step below `MAX`), and `MAX` at `effects="full", animation=True`. `theme.animation_enabled` is true only for `MAX` on a color TTY. The focused test checks `MAX` has at least three animation frames, 0.07 s sleeps for each frame, cursor hide/show codes, and repeated uppercase `OMNIVARETH // LEVEL MAX` headings. It checks `Ultra` has `animation_frames == []`, no sleeps, no cursor hide code, and plain `OMNIVARETH // LEVEL Ultra`. MAX plain output keeps the uppercase style line (`STYLE: MAX FULL-EFFECTS REPORT`) and uppercase `MAX PROFILE` / `MAX SIGNALS` rows.
- `ChatSession` accepts `clock`, `writer`, `env`, `width`, and `presenter`, constructs a `SessionPresenter` when none is given, and routes live chat writes, color checks, status changes, banners, prompts, task spinner (`with self.presenter.working(label, background=True)`), and the final report through the presenter. The level/repo setters update the presenter.
- `theme.render_task_report` adds two real planner rows. `attempts` shows the planner integer or `none`; `steps` shows the planner integer or `0`; booleans are rejected. The focused tests check exact `attempts: index+2` and `steps: index*3+5` values in the plain output and in the done report.

## Focused tests and checks run

The four new tests in `naroth/tests/test_naroth_cli.py` are:

- `test_session_presenter_fake_clock_writer_start_mid_done_all_levels`
- `test_session_presenter_plain_fallback_is_identical_and_clean`
- `test_chat_session_presenter_fake_clock_writer_and_mid_work_frames`
- `test_session_presenter_end_to_end_level_run`

Focused run:

```text
Ran 4 tests in 1.792s
OK
exit code: 0
```

- 64-case holdout (`audit_holdouts/laptop_cli_next_holdouts.py --checkout .audit-cli-6a84bf7`): `cases=64 pass=42 honest_abstain=22 unsupported=0 blocked=0 fail=0`, exit `0`. UX01–UX15 all passed. Target checkout HEAD, status, and diff stayed unchanged.
- Full `python3 -B -m unittest -q tests.test_naroth_cli` twice:
  - Run 1: **236 tests OK in 488.326 s**, exit `0`.
  - Run 2: **236 tests OK in 314.149 s**, exit `0`.
- `python3 -B regression_gate.py` in `naroth-cli` at `6a84bf7`: exit `0`, `OVERALL: PASS`, **23 PASS lines**. They include 236 full CLI tests, self-test, `audit-55` (`pass=0 fixed=55 error=0`), `real-probe-36` (`fixed=36 abstain=0 fail=0`), `generalization-probe-30` (`fixed=13 abstain=17 fail=0`), all listed focused probes through batch 17, `plain-ansi`, and `real-repo-unchanged` at HEAD `6a84bf715f80efae0570ce163754d9fadb2e02d6`.
- The commit and documentation claim 18 focused mutants on the presenter, chat wiring, and report counts were killed. No tracked mutant list, IDs, or runner for those 18 exists in `6a84bf7` or `naroth-cli`; only the closing note mentions the number. They were not independently reproduced.

## Unverified / limits

- The 18/18 focused mutant set is not reproducible from tracked files in this commit, so that exact mutant count is unverified. The focused tests, full suite twice, holdout, and gate were run and passed.
- Real TTY colors, spinner motion, and MAX animation were not judged by eye. The commit and documentation keep these unverified; fake-TTY tests cover rendered strings, frame selection, and cursor codes.
- No target-branch edit, merge, deployment, or push was done.

## Fetched tips

- `work/laptop-coding-cli`: `fd2a2e5716d08b7b32faa8d3ddd19147ec7c9f76` is a newer tip after `6a84bf7` (batch 20 auto-scan: `Widen bounded automatic repository discovery`). Audited commit was `6a84bf715f80efae0570ce163754d9fadb2e02d6`; batch 20 was not audited in this job.
- `work/selfdev-champ`: `d839946a3f90e65584ac86f695085db2d3e1c8be`, audited separately; unchanged.
- `freebuff/acorn-wildcard-shadowing`: `d30f6cecdd00ef7ff8e723aa2e3bcf9767b40561`, audited separately; unchanged.
- `work/suite-doctor`: `1456f7a65ba1f6c9b840c15b37120b6c559b579f` is a newer tip after `fa2d683` (round 26 mutation record). Not audited in this job.
