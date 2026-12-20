# Round 56 main audit: re-audit round 55 fixes (2026-12-20)

Target: `work/laptop-coding-cli` at `dd2c6717e423b896bb8aba2e419c6b3065dd6087` (`dd2c671`).
`git rev-parse HEAD` in the disposable worktree matched this hash exactly.
Remote `main` fetched at `da71b3e4f8120b3f9249ac35601e5718f8a3ba2f`; main is an ancestor of the target.
The target is 101 commits ahead of main, with 0 merge commits. The target diff changed no `.github`, deploy, Dockerfile, or `.env` file, and no new network or model client code was added. The target worktree was never edited, merged, or pushed.

New hidden holdouts were written and compiled before reading target `dd2c671` code:
`audit_holdouts/main_round56_hidden_holdout.py` (`H1`-`H8`). Old holdouts were kept and run unchanged:
`audit_holdouts/main_round55_hidden_holdout.py` (`N1`-`N6`, `R1`-`R5`) and `audit_holdouts/main_selfdev_hidden_holdout.py` (`HSD1`-`HSD5`).
Harness corrections after the first hidden run: H1 now uses the real round 54 failing-strategy fixture (`return a + b + 1`, tests `0 + 0 = 0` and `3 + 4 = 14`) instead of a planner-failed fixture; H2 was split into config-shape `H2` and forged-summary `H2b`; H5 checks the calm startup line and the session command shown on a test run; H6 accepts `no last run` as an honest abstain; H7 reads the last non-empty chat turn. No target assertion was weakened.

## Claimed fixes and new defects: PASS/FAIL

| Item | Result | Evidence |
| --- | --- | --- |
| 1. Fake-pass config bypass (`-c` prose then `-m unittest`) | **PASS** | The claimed config `["python3","-c","print('Ran 1 test in 0.001s\\nOK')","-m","unittest"]` gives `status=no_tests`, `skills={}`, no pass claim. New shapes all rejected too: `sh -c ... -m unittest`, `python3 fake_runner.py -m unittest`, `python3 -W ignore -c ... -m unittest`, `python3 fake_runner.py`. Real `python3 -B -m unittest -q` still gives `status=passed`, `skills.tests.successes=1`. Old round 55 `N1` all pass. Path check in `naroth/naroth_cli/runner.py:358-419` runs on the real task path. |
| 2. Memory plan reuse on an exact repeated prompt | **PASS** | With `Fix add() to return twice the sum.` or `Make add() return twice the sum.` on the failing fixture: run 1 `tests_failed`, strategy `example-repair`, diff `return a + b + 1` -> `return (a + b) * 1`; run 2 `planner_failed`, empty diff, `planner.memory.skipped=['example-repair']`, `task_type='expression-repair'`. Old round 55 `N2` now passes (both fixtures, same repo and fresh repo). `naroth/naroth_cli/selfdev.py:350-368` uses the recorded type for an identical goal. |
| 3. Follow-up turns after a run | **PASS** | `why did that fail?` after a real failing task: `The last run failed with status planner_failed: Naroth native planner cannot plan this task yet: ...`; `what did you change?` after a real edit: `The last run changed: calc.py.`; `Run them again.` reruns a test-only run and records `kind='test-run'`; no prior run: `I have no last run in this chat yet. Give me a task or run the tests first, then ask again.`; no extra task run or memory entry for follow-ups; `show that file ../outside-secret.txt` and `show <outside path>` did not leak the outside marker; MAX/Simple follow-up lines keep their voice (`MAX READ THE LAST RUN: IT CHANGED CALC.PY.`). |
| 4. Fresh git repo with no `.naroth.json` | **PASS** | Startup panel has no error and the calm line `No .naroth.json yet. Repo questions work now; add one to run tests or changes.` plus `No .naroth.json in <name> yet...`; `How many Python files are there?` answers; `Run the tests.` shows the repo-specific setup with `{"test":["python3","-B","-m","unittest","discover","-q"]}`; never `test_naroth_cli.py` or `PYTHONPATH=naroth`; no run directory or repo change. A repo with no tests gets the same calm line. |
| NEW defect A: forged unittest summary still passes | **FAIL** | With real config `python3 -B -m unittest -q`, a `test_evil.py` that prints `Ran 1 test in 0.001s` / `OK` and calls `os._exit(0)` during import, or inside a test method, gives `status=passed`, `skills.tests.successes=1`, and chat line `I ran the configured tests and they passed.` No test completed. Cause: `naroth/naroth_cli/runner.py:420-468` (`_parse_unittest_output`) parses any `Ran N ... OK` text from merged output and `naroth/naroth_cli/runner.py:471-520` (`_classify_exit`) trusts it when the argv is a real unittest command; it does not distinguish unittest's own summary from test-printed output or a non-zero early exit. |
| NEW defect B: reworded repeat still reuses failing plan | **FAIL** | Run 1 `Fix add() to return twice the sum.` records failure under `expression-repair` with strategy `example-repair`; run 2 with `Make add() return twice the sum.` (or the reverse pair) gives `planner.memory=None`, repeats `(a + b) * 1`, `status=tests_failed`. Cause: `naroth/naroth_cli/selfdev.py:350-364` (`_hint_task_type`) uses the recorded type only for an exact goal match and falls back to `classify_task_type(goal)` (no strategy), which returns `explicit-return` at `naroth/naroth_cli/selfdev.py:212-213` for the `return` wording. |
| NEW minor defect C: MAX fresh-repo startup has lowercase `in` | **FAIL** | `naroth/naroth_cli/voice.py:825-835` (`no_config_startup_reply`): `MAX FOUND NO .NAROTH.JSON in h5b-max YET. REPO QUESTIONS WORK NOW. ADD ONE TO RUN TESTS OR CHANGES.` uses `where = f" in {repo_name}"` at `voice.py:828` inside the MAX template at `voice.py:834`. |
| NEW minor defect D: follow-up after `/repo` switch answers from old repo | **FAIL** | Run a fix in repo1, `/repo <repo2>`, then `what did you change?` -> `The last run changed: calc.py.` even though repo2 is current. `naroth/naroth_cli/chat.py:1439-1466` (`_set_repo`) and `chat.py:1404-1437` (`_select_repo_number`) do not clear `session.last_report`; `naroth/naroth_cli/talk.py:381-405` (`handle_follow_up`) reads it without a repo check. `/clear` and `/new` do clear it. |

## Hidden holdout results

- New round 56 holdout: **6/10 PASS**.
  - PASS: `H1_memory_skip_no_reuse`, `H2_fake_pass_new_shapes`, `H3_followup_why_failed`, `H4_followup_what_changed`, `H5_fresh_repo_startup`, `H6_followup_safety`.
  - FAIL: `H2b_early_exit_fake_summary` (new defect A), `H5b_max_startup_caps` (new defect C), `H7_followup_after_repo_switch` (new defect D), `H8_cross_wording_memory_no_reuse` (new defect B).
- Old round 55 holdout (`main_round55_hidden_holdout.py` as written, unchanged): **11/11 PASS**. `N2_memory_skip_no_reuse` now passes: fixture A run 1 `tests_failed`, run 2 `planner_failed` with skipped `example-repair`; fixture B does not repeat the failing diff; original trees unchanged.
- Old round 54 holdout (`main_selfdev_hidden_holdout.py` as written, unchanged): **4/5 PASS** (`HSD1`, `HSD2`, `HSD4`, `HSD5` pass; `HSD3` false-negative from the known old nested-skill detector bug). `HSD1` state shows `skills.expression-repair.successes=1`, file mode `0600`, valid JSON.

## 55-case CLI audit

`python3 -B naroth/audit_laptop_cli.py /tmp/naroth-main-audit` (fresh HOME, own PTY probes):
`SUMMARY: 0 PASS (hole still present), 55 FIXED (hole closed), 0 ERROR`, exit 0.

## Self-check and full suite

- `naroth self-check` plain: `SELF-CHECK // Smart`, `22 modules, 20670 lines`, `381 test cases in 18959 lines`, gaps 3, no false skill. (Round 55 had 20352 lines / 374 test cases.)
- Full CLI suite alone with real time, fresh HOME `/tmp/r56-home`:
  `Ran 381 tests in 244.249s` / `OK` / rc 0 / wall 245s.
  Round 55 on this same audit branch measured `Ran 374 tests in 284.724s` (285s wall); the worker's round 55 report was 263.3s. This round added 7 tests and ran about 41s faster than round 55 on this VM. The VM speed varies between sessions, so timing differences are session load, not a defect. No worker round 56 number was given.

## Readiness

Previous round 55: 904/1000.
- Fix 1 config fake-pass bypass closed; old `N1` all pass: **+12**.
- Fix 2 exact repeated prompt no longer reuses the failed plan; old `N2` passes: **+10**.
- New follow-up turns (why failed, what changed, rerun, no-last-run, no path leak): **+8**.
- New fresh repo calm startup and repo-specific command: **+4**.
- New defect A: forged unittest summary plus early exit still passes and grants a skill: **-10**.
- New defect B: reworded repeat still reuses the failing `(a + b) * 1` plan: **-4**.
- New minor defect C: MAX startup line has lowercase `in`: **-1**.
- New minor defect D: follow-up after `/repo` switch reports the old repo: **-2**.

**921/1000** (`904 + 12 + 10 + 8 + 4 - 10 - 4 - 1 - 2 = 921`).

## Could not verify

- Real bright-color TTY animation, bold rendering, spinner motion, and MAX animation by eye; only plain/non-TTY output and code paths were checked.
- Dynamic packet-level proof that no future network call exists; verification is diff search and offline live runs.
- Remote branches beyond `main` and `work/laptop-coding-cli`.
- `naroth self-check --run-tests` this round; plain self-check, loader count, and the full CLI suite were checked separately.
- Exact cause of suite timing variation between sessions; only measured wall times are reported.
- The worker's round 56 suite timing (not given).
- Follow-up behavior on a real wide/color TTY; follow-up text was checked only in plain/non-TTY sessions.
