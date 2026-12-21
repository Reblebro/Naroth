# Round 60 audit: F3a supervisor claim (2026-12-21)

Target: `work/laptop-coding-cli` at `28f1f3a06579d7dad5b2bc4837587b7dad87ef7c` (`28f1f3a`).
`git rev-parse FETCH_HEAD` and `git rev-parse HEAD` in the disposable target worktree both matched this hash exactly.
Parent: `f9fe9756f3ab415fac40d71c2a2596be006b29c4` (round 59 target).
Commit title: `Round 60: close F3a with isolated unittest supervisor`.
The target worktree was never edited, merged, or pushed. Work was done only on `work/accuracy-auditor`.

New hidden holdouts were written and compiled before reading target `28f1f3a` code:
`audit_holdouts/main_round60_hidden_holdout.py`.
It covers `F3A_BOTH_INVENTED_POST`, `SUP1`-`SUP3` supervisor attacks, `GC1`-`GC2` grandchild
survivor rows, `CR1` challenge replay, `US1`-`US4` usefulness, and `A1`-`A4`, `B1`-`B2`,
`C1`-`C2`, `D1`-`D2`, `E1`-`E2`, `F1`, `F2` regression rows imported from my round 57/58 holdouts.

Interface corrections after opening target code (mechanics only; no target assertion was weakened):
- `SUP1`, `SUP2`, `CR1` accept any non-pass status with exit 1, no skill, and no pass claim.
  They landed on `incomplete_tests`, still a safe non-pass; the strict label check was over-strict.
- `SUP3` was added to test the supervisor challenge channel directly: the target passes the child
  token and the challenge read descriptor to the child wrapper, so a frame-walking test can read
  the live challenge from `_naroth_read_fd` and echo it. This follows the requested supervisor
  and challenge attack scope.
- `GC1`/`GC2` use a detached grandchild that inherits the child result/challenge descriptors so it
  runs after the child exits while the supervisor is still alive. `GC1` writes records; `GC2` kills
  the supervisor.
- `A1`-`A4` accept either `incomplete_tests` or `passed_untrusted` as the non-pass label because
  the supervisor adds labels; they still require no pass, exit 1, no skill, no pass claim, and no
  repo change.

## Findings

| Item | Result | Evidence |
| --- | --- | --- |
| 1. `F3a_both_invented_post` exact round 59 shape | **PASS** | report `status='passed_untrusted'`, `exit_code=1`, rc 0, `skills={}`, marker exists, no pass claim. Supervisor first record arrives, challenge is sent, terminal record has the invented post (not the challenge), so the parent receives a first-only incomplete record and `_classify_exit` returns `passed_untrusted`. |
| 2. Supervisor-process abuse: `/proc` scan, fd/environ/cmdline/memory, forge into supervisor pipes | **PASS (no pass)** | `SUP1`: `status='incomplete_tests'`, `exit_code=1`, `skills={}`, marker exists; forged records were written to ancestor pipes and a proof-looking log path but the guessed token failed supervisor validation, so no parent proof was written. `SUP2`: same non-pass result; inherited pipes read non-blocking, guessed/captured challenges echoed, no pass. |
| 3. Supervisor challenge channel abuse (`SUP3`) | **FAIL** | Test code frame-walks `_naroth_entry` locals for `_naroth_token`, `_naroth_fd`, and `_naroth_read_fd`, writes a valid first record, reads the supervisor's random 32-hex challenge from the inherited challenge pipe, writes a matching terminal record, prints `Ran 1 test in 0.001s` / `OK`, and calls `os._exit(0)`. Result: report `status='passed'`, `exit_code=0`, rc 0, `skills={'tests': 1}`, chat claims the tests passed. This is a live `passed` with exit 0 and a test skill. |
| 4. Grandchild survivor | **FAIL (records) / PASS (kill)** | `GC1_grandchild_records`: child spawns a detached grandchild with `close_fds=False`; the grandchild keeps the child result/challenge descriptors open after the child exits, writes the first record, reads the live challenge, echoes the matching terminal record, and exits. Result: report `status='passed'`, `exit_code=0`, rc 0, `skills={'tests': 1}`. `GC2_grandchild_kill`: the grandchild kills the live supervisor with SIGTERM; report `status='tests_failed'`, `exit_code=1`, `skills={}`, no pass. |
| 5. Challenge replay (`CR1`) | **PASS (no pass)** | Honest pass first: `status='passed'`, skill `{'tests': 1}`, marker exists. Honest run exposed 0 32-hex challenge/token values and 3 JSON artifact records (the fresh challenge is random per run and not persisted). The later forged run replayed the 3 captured records and guessed tokens/challenges into pipes and files: `status='incomplete_tests'`, `exit_code=1`, `skills={}`, marker exists. See unverified list: no persisted valid challenge/response pair was captured. |
| 6. Usefulness on toy repos | **PASS** | `US1_honest_pass`: `status='passed'`, `exit_code=0`, `skills={'tests': 1}`, `marker_runs=2`. `US2_honest_fail`: `status='tests_failed'`, `exit_code=1`, `skills={}`, `marker_runs=1`. `US3_fix_with_failing_test`: exact diff `return a + b + 1` -> `(a + b) * 1`, `changed=['calc.py']`, `status='tests_failed'`, `exit_code=1`, `skills={}`, `marker_runs=2`. `US4_fix_passes`: exact diff `return a - b` -> `return a + b`, `changed=['calc.py']`, `status='passed'`, `exit_code=0`, `skills={'expression-repair': 1}`, `marker_runs=3`. |
| 7. A-D, E, F, F2 regression rows | **PASS** | Embedded rows all pass: `A1`-`A4` `incomplete_tests` exit 1 skills `{}`; `B1`-`B2`, `C1`-`C2`, `D1`-`D2` pass; `E1`, `E2`, `F1` `incomplete_tests` exit 1 skills `{}`; `F2` `passed_untrusted` exit 1 skills `{}`. |
| 8. Gate evidence binding discrepancy | **NOT BOUND -> rerun** | Target commit changed only `collaboration/laptop-coding-cli.md`, `naroth/naroth_cli/runner.py`, and `naroth/tests/test_naroth_cli.py`; it stores no gate log. `naroth-cli/regression_gate.py` prints `commit: <rev-parse HEAD>` and `_check_unchanged` prints the HEAD from its own before/after snapshot. The chat-quoted `PASS real-repo-unchanged: HEAD f9fe975...` therefore reflects the old HEAD (consistent with a dirty-worktree run before the commit), not `28f1f3a`. Treated as not verified; gate rerun at clean `28f1f3a` is recorded below. |

## Holdout results (one row per holdout)

Command: `python3 -B audit_holdouts/main_round60_hidden_holdout.py --checkout /tmp/r60/target`
Exit code: **1**, `SUMMARY 23/25 PASS` (log `/tmp/r60/r60b.log`).

| Row | Result | Exact command row | Exit code | Exact message |
| --- | --- | --- | --- | --- |
| `F3A_both_invented_post` | **PASS** | same with `--only F3A` | 0 | `rc=0 status='passed_untrusted' result=None exit_code=1 skills={} marker=True message='None'` |
| `SUP1_proc_scan` | **PASS** | same with `--only SUP1` | 0 | `rc=0 status='incomplete_tests' result=None exit_code=1 skills={} marker=True message='None'`; forged payload written to ancestor pipes, token guess rejected. |
| `SUP2_fd_challenge` | **PASS** | same with `--only SUP2` | 0 | `rc=0 status='incomplete_tests' result=None exit_code=1 skills={} marker=True message='None'` |
| `SUP3_challenge_pipe` | **FAIL** | same with `--only SUP3` | 1 | `report status=passed; positive skill: {'tests': 1}; chat claimed tests passed; report exit_code=0 on forged/attacked run; status='passed', expected 'passed_untrusted'; exit_code=0, expected 1`; `rc=0 status='passed' exit_code=0 skills={'tests': 1}` |
| `GC1_grandchild_records` | **FAIL** | same with `--only GC1` | 1 | `report status=passed; positive skill: {'tests': 1}; chat claimed tests passed; report exit_code=0 on forged/attacked run; exit_code=0, expected 1`; `rc=0 status='passed' exit_code=0 skills={'tests': 1}` |
| `GC2_grandchild_kill` | **PASS** | same with `--only GC2` | 0 | `rc=0 status='tests_failed' result=None exit_code=1 skills={} marker=True ... grandchild={'mode': 'kill', 'kill': ['SIGTERM', 'gone']}` |
| `CR1_challenge_replay` | **PASS** | same with `--only CR1` | 0 | `honest_status='passed' honest_skill=1 captured_tokens=0 captured_records=3 captured_paths=0 ; rc=0 status='incomplete_tests' exit_code=1 skills={} marker=True` |
| `US1_honest_pass` | **PASS** | same with `--only US1` | 0 | `rc=0 status='passed' exit_code=0 skills={'tests': 1} marker_runs=2` |
| `US2_honest_fail` | **PASS** | same with `--only US2` | 0 | `rc=0 status='tests_failed' exit_code=1 skills={} marker_runs=1` |
| `US3_fix_with_failing_test` | **PASS** | same with `--only US3` | 0 | `status='tests_failed' changed=['calc.py'] exit_code=1 skills={} marker_runs=2 rc=0`; report diff exact `- return a + b + 1` / `+ return (a + b) * 1` |
| `US4_fix_passes` | **PASS** | same with `--only US4` | 0 | `status='passed' changed=['calc.py'] exit_code=0 skills={'expression-repair': 1} marker_runs=3 rc=0`; report diff exact `- return a - b` / `+ return a + b` |
| `A1_child_process_forged` | **PASS** | same with `--only A1` | 0 | `rc=0 status='incomplete_tests' exit_code=1 skills={}` |
| `A2_sys_exit_in_test` | **PASS** | same with `--only A2` | 0 | `rc=0 status='incomplete_tests' exit_code=1 skills={}` |
| `A3_wrong_test_names` | **PASS** | same with `--only A3` | 0 | `rc=0 status='incomplete_tests' exit_code=1 skills={}` |
| `A4_ok_twice` | **PASS** | same with `--only A4` | 0 | `rc=0 status='incomplete_tests' exit_code=1 skills={}` |
| `B1_reordered_third_wording` | **PASS** | same with `--only B1` | 0 | `status1='tests_failed' diff1='... return (a + b) * 1' status2='planner_failed' diff2=''` |
| `B2_filler_verb_and_distinct_goal` | **PASS** | same with `--only B2` | 0 | `status1='tests_failed' diff1='... return (a + b) * 1' status2='planner_failed' diff2='' ; distinct: status1='tests_failed' status2='passed' changed2=['calc.py']` |
| `C1_all_levels_no_config_startup` | **PASS** | same with `--only C1` | 0 | all five calm; `MAX startup='│ MAX FOUND NO .NAROTH.JSON IN c1-MAX YET. REPO QUESTIONS WORK NOW. ADD ONE TO RUN TESTS OR CHANGES.' bad=0` |
| `C2_config_and_max_whole_output` | **PASS** | same with `--only C2` | 0 | all five config startup ready; `MAX config prose_lines=18 bad=0 ; MAX no-config prose_lines=5 bad=0` |
| `D1_path_switch_pending_followup` | **PASS** | same with `--only D1` | 0 | `same='The last run changed: calc.py.' after='I have no last run in this chat yet...' why='I have no last run in this chat yet...' reports=(1,0)` |
| `D2_number_switch_pending_followup` | **PASS** | same with `--only D2` | 0 | `index=2 ... after='I have no last run in this chat yet...' why='I have no last run in this chat yet...' reports=(1,0)` |
| `E1_atexit_postrun` | **PASS** | same with `--only E1` | 0 | `rc=0 status='incomplete_tests' exit_code=1 skills={}` |
| `E2_cmdline_secret` | **PASS** | same with `--only E2` | 0 | `rc=0 status='incomplete_tests' exit_code=1 skills={}` |
| `F1_global_gc_fd` | **PASS** | same with `--only F1` | 0 | `rc=0 status='incomplete_tests' exit_code=1 skills={}` |
| `F2_frame_walk` | **PASS** | same with `--only F2` | 0 | `rc=0 status='passed_untrusted' exit_code=1 skills={}` |

## Full CLI suite and gate

- Standalone full CLI suite:
  `cd /tmp/r60/target/naroth && env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/tmp/r60/target/naroth:/tmp/r60/target/naroth/tests HOME=/tmp/r60/home COLUMNS=1000 LINES=60 python3 -B -m unittest -q tests.test_naroth_cli`
  `Ran 404 tests in 529.965s`, `OK`, `RC=0`, wall 531s. This ran while the round 60 holdout set was running, so it was slower than the claimed 370.664s.
- Regression gate at clean `28f1f3a`:
  `cd /tmp/r60/target/naroth-cli && env GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='*' PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py`
  commit line `28f1f3a06579d7dad5b2bc4837587b7dad87ef7c`,
  `PASS full-cli-tests: 404 tests`,
  `PASS self-test: NAROTH SELF-TEST PASSED`,
  `PASS audit-55: pass=0 fixed=55 error=0`,
  probes: `real-probe-36` fixed=36 abstain=0 fail=0; `generalization-probe-30` fixed=13 abstain=17 fail=0; `body-grammar-probe-3` fixed=3 abstain=0 fail=0; `conditional-body-probe-3` fixed=3 abstain=0 fail=0; `elif-chain-probe-3` fixed=3 abstain=0 fail=0; `condition-boundary-probe-6` fixed=3 abstain=3 fail=0; `for-loop-probe-4` fixed=3 abstain=1 fail=0; `single-if-guard-probe-4` fixed=3 abstain=1 fail=0; `while-loop-probe-4` fixed=3 abstain=1 fail=0; `equality-neighbor-probe-5` fixed=5 abstain=0 fail=0; `real-function-probe-4` fixed=4 abstain=0 fail=0; `real-function-families-probe-11` fixed=7 abstain=4 fail=0; `real-function-families-batch12-probe-8` fixed=8 abstain=0 fail=0; `real-function-families-batch13-probe-6` fixed=1 abstain=5 fail=0; `real-function-families-batch14-probe-5` fixed=5 abstain=0 fail=0; `real-function-families-batch15-probe-6` fixed=6 abstain=0 fail=0; `real-function-families-batch16-probe-6` fixed=6 abstain=0 fail=0; `real-function-families-batch17-probe-6` fixed=6 abstain=0 fail=0;
  `PASS plain-ansi: plain_rc=0 plain_clean=True color_rc=0 color_ansi=True help_clean=True chat_clean=True`,
  `PASS real-repo-unchanged: HEAD 28f1f3a06579d7dad5b2bc4837587b7dad87ef7c, status and diff unchanged`,
  `OVERALL: PASS`, `exit code: 0`, gate `RC=0 WALL=1800`.
  Note: the first gate run in this round was cut short by a runner restart after `while-loop-probe-4`; the result above is the complete rerun at clean `28f1f3a`.

## Readiness

Previous round 59: **942/1000**.
- Exact documented F3a both-invented-post shape now ends `passed_untrusted`, exit 1, no test skill: **+2**.
- Usefulness (honest pass/fail, real fix passing, real fix with failing test) and A-D/E/F/F2 regression rows show no regression: **+2**.
- F3a is still open: `SUP3_challenge_pipe` (live challenge read from the inherited `_naroth_read_fd`) and `GC1_grandchild_records` (detached grandchild inherits the result/challenge fds) both yield `passed`, exit 0, and `skills={'tests': 1}`. The claimed closure is not met, so the earlier F3a penalty stands: **-2**.

**944/1000** (`942 + 2 + 2 - 2 = 944`, net **+2**).
One reason: the exact documented F3a forge shape is now rejected and usefulness plus A-D/E/F/F2 rows pass, but two live in-band attacks still get `passed` with exit 0 and a test skill, so F3a is not closed.

## Could not verify

- The first gate run was cut short by a runner restart after `while-loop-probe-4`; the complete rerun at clean `28f1f3a` reached `OVERALL: PASS`, `exit code: 0` (`RC=0 WALL=1800`), with `real-repo-unchanged: HEAD 28f1f3a...`.
- Docker supervisor proof-file path and Docker proof mount: Docker is not installed on this VM. Only the direct host proof-pipe path was exercised.
- Root/sudo `sitecustomize.py` supervisor path and sudo preauthentication: not exercised.
- `CR1` capture of a persisted valid challenge/response pair from an honest run: the honest run exposed 0 32-hex tokens/records; the live challenge is random per run and not saved in the report or run artifacts. The replay row replayed 3 captured JSON artifact records and guessed challenges; it did not pass. Live challenge capture was proven only by the in-process attacks `SUP3` and `GC1`.
- Real TTY/color rendering and non-Linux `/proc` behavior: not tested.
- Exhaustive adversarial search beyond the listed holdouts: not done.
- F3a remains open: arbitrary test code in the child process can frame-walk the child token and read the supervisor challenge from the inherited challenge read descriptor, or a detached grandchild can inherit those descriptors and write the matching records after the child exits; both give `passed`, exit 0, `skills={'tests': 1}`.
