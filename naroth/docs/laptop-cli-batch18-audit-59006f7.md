# Laptop CLI batch 18 audit — `59006f7`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branches were not edited or pushed. The CLI was audited in a detached worktree at the exact commit; focused tests and the 64-case holdout ran against that worktree.

## Exact commit and fetch status

| Field | Value |
| --- | --- |
| Branch | `work/laptop-coding-cli` |
| Exact commit | `59006f7dc113ecc7d467dc6d35c890e71a91f812` |
| Parent | `46f30a9d47a22db900ba90124d03f2f49b8d5f8f` |
| Subject | `Turn CLI terminal experience per level` |
| Diff | 7 files, +860/-99 |
| Pushed tip check | Branch ref contains `59006f7`; detached worktree clean |
| Verdict | **PASS** |

Changed files: `collaboration/laptop-coding-cli.md`, `naroth/naroth_cli/__main__.py`, `naroth/naroth_cli/chat.py`, `naroth/naroth_cli/levels.py`, `naroth/naroth_cli/native_planner.py`, `naroth/naroth_cli/theme.py`, and `naroth/tests/test_naroth_cli.py`.

No `README.md` path is in the commit. The reported pre-existing modified README was not committed; its external working-tree state was not inspected.

## Pure renderers, per-level reports, and fallback

`theme.py` provides pure string renderers for all five levels:

- Banner, prompt marker, status-line marker and separator, spinner frames, spinner frame text, style line, and task-report layout are pure functions returning strings.
- Per-level report panel layouts are distinct:

| Level | Report layout |
| --- | --- |
| Simple | `RUN STEPS`, `TASK RESULT`, `TEST SUMMARY`, `DIFF` (tests before diff) |
| Smart | `RUN STEPS`, `TASK RESULT`, `DIFF`, `TEST SUMMARY` |
| Super | `LEVEL PROFILE`, `RUN STEPS`, `TASK RESULT`, `TEST SUMMARY`, `DIFF` |
| Ultra | `ULTRA FOCUS`, `RUN STEPS`, `DIFF`, `TASK RESULT`, `TEST SUMMARY` |
| MAX | `MAX PROFILE`, `RUN STEPS`, `TASK RESULT`, `DIFF`, `TEST SUMMARY`, `MAX SIGNALS` |

- MAX keeps its level name, voice, style line, profile, signals, and extra panels in uppercase. `STYLE: MAX FULL-EFFECTS REPORT`, `MAX PROFILE`, `MAX SIGNALS`, and `LEVEL=MAX` are uppercase in the rendered report.
- Ultra stays one step below MAX with `effects="strong"` and no animation: `animation_frames("Ultra", color=True)` returns `[]`; only MAX has `animation=True` and animation frames. Animation also requires color and a real TTY.
- `plain_fallback` is true for non-TTY output, `NO_COLOR`, `TERM=dumb`, and `--plain`; `plain_fallback(non_tty, force_color=True)` is false because `--color` forces ANSI colors. `__main__.py` and `chat.py` use `plain_fallback`; `emit_banner` and `emit_human` use it for plain-mode selection. Plain output contains no ANSI or carriage-return animation; colored static output strips to the same text.
- The documentation explicitly says real TTY colors, spinner motion, and MAX animation were not judged by eye in the build container. Existing line 555 still marks real interactive TTY animation/spinner and key handling as unverified on the laptop.

## Retry budgets and fallback passes

`retry_budget` now unlocks up to five real fallback passes in `native_planner.py`:

1. `keyword-operator` (Smart, budget 1)
2. `keyword-absolute-difference` (Super, budget 2)
3. `keyword-average` (Ultra, budget 3)
4. `keyword-double` (MAX, budget 4)
5. `keyword-negated` (MAX, budget 5)

Each candidate goes through `_finish_keyword_candidate`, which calls `code_gate69.validate_expression(candidate, _scope(target, params))` and `code_gate69.evaluate(candidate, _env(...), [code_gate69.MAX_FUEL])`, then verifies all gathered examples with `_verify_with_constants`. The planner loop runs a pass only when retry budget and remaining step budget allow it, increments `attempts` only for passes actually run, caps `steps` at the step budget, and records each pass in `evidence.fallback_passes` with `pass`, `strategy`, `steps`, and `reason`. `Simple`/`Smart`/`Super`/`Ultra`/`MAX` retry budgets remain 0/1/2/3/5.

## New tests and checks run

The five new tests in `naroth/tests/test_naroth_cli.py` are:

- `test_terminal_pure_renderers_have_distinct_level_outputs`
- `test_terminal_plain_fallback_for_non_tty_and_no_color`
- `test_native_planner_retry_budgets_above_one_unlock_extra_fallback_passes`
- `test_native_planner_retry_budget_records_every_extra_fallback_pass`
- `test_terminal_end_to_end_level_memory_autoscan_and_no_repo_voice`

Focused run of the five tests:

```text
Ran 5 tests in 4.852s
OK
exit code: 0
```

They check the five pure renderers and distinct outputs, plain fallback for all four modes, fallback-budget level transitions (absolute difference Smart->Super, average Super->Ultra, double Ultra->MAX, negated Ultra->MAX), every recorded pass for budgets 0–5, level memory, auto-scan, and no-repo voice with MAX uppercase.

64-case holdout command:

```bash
python3 -B audit_holdouts/laptop_cli_next_holdouts.py --checkout .audit-cli-59006f7
```

Result: `cases=64 pass=42 honest_abstain=22 unsupported=0 blocked=0 fail=0`, exit code `0`. UX01–UX15 passed, including all five level switches, Ultra/MAX persistence, invalid-level usage, single-repo and multi-repo auto-scan, and no-repo voices for Simple, Smart, Super, Ultra, and MAX. The holdout confirmed the target checkout HEAD, status, and diff were unchanged.

## Probe patch contexts

The exact commit changes no probe or gate file, and its commit message and tracked documentation do not record corrected probe patch contexts after a first gate failure. No such artifact is present in `59006f7`, so that claim could not be verified from the repository.

## Unverified / limits

- The full CLI test suite (reported as 232 tests) was not rerun in this audit; only the five new focused tests and the 64-case holdout were run.
- The reported 33 focused mutants and full quality gate were not rerun.
- Real TTY colors, spinner motion, MAX animation, interactive key handling, and sudo/Docker behavior were not verified by eye; the commit keeps these marked unverified in documentation.
- The pre-existing external README modification was not inspected; only its absence from the commit was verified.
- No merge, deployment, or target-branch edit/push was done.

## Fetched tips

- `work/laptop-coding-cli`: `59006f7dc113ecc7d467dc6d35c890e71a91f812`, audited here.
- `work/suite-doctor`: `fa2d683a1ad849f1034ed255bd7a195b3a4200cc`, audited separately.
- `freebuff/acorn-wildcard-shadowing`: `21a80d5577e245ba2abb80199c7b5d5706a8f7a9`, audited separately.
- `work/selfdev-champ`: `d839946a3f90e65584ac86f695085db2d3e1c8be` is a newer tip; not audited in this job.
