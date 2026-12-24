# Round 59 main audit: chat follow-ups, self-development loop, F3a limit (2026-12-21)

Target: `work/laptop-coding-cli` at `f9fe9756f3ab415fac40d71c2a2596be006b29c4` (`f9fe975`).
`git rev-parse FETCH_HEAD` and `git rev-parse HEAD` in the disposable target worktree both matched this hash exactly.
Parent: `9d05f2e432db1227acf2045964d38691bf39f73b` (round 58 target).
Commit title: `Round 59: chat show-file follow-up, real self-development loop, and F3a limit bound`.
The target worktree was never edited, merged, or pushed. Work was done only on `work/accuracy-auditor`.

New hidden holdouts were written and compiled before reading target `f9fe975` code:
`audit_holdouts/main_round59_hidden_holdout.py` (`C1`-`C4`, `S1`-`S2`, `SC1`, `F3A_DOC`).
Older hidden holdouts were kept and re-run unchanged: `main_round57_hidden_holdout.py` and `main_round58_hidden_holdout.py`.

Interface corrections after opening target code (mechanics only; no target assertion was weakened):
- `S1`/`S2`: the self-development loop is `naroth self-check --fix` on its own checkout, not a `--repo` one-shot. The harness now runs a disposable copy of the checkout that is a git repo with small real gap tests and the full `naroth` package so top-level helper modules import.
- `C1`: switched to the round 54 failing fixture (`return a + b + 1`, tests 0 and 14) whose real tests run and fail, instead of an unfixable fixture that never ran tests.
- `S1`: second-call check accepts the target's exact no-gap sentence `No open known gap from the fixed list was found.`
- `F3A_DOC`: doc check requires explicit both-record forge wording and "not a security guarantee".
- Diff checks were tightened: `C1`, `C3`, `C4` assert the exact report diff; `S1` asserts the exact fixed `repo.clip` source and that only `naroth/naroth_cli/repo.py` changed.

## Target behavior and findings

| Item | Result | Evidence |
| --- | --- | --- |
| 1. Chat follow-ups from the last real run | **PASS** | `talk.py` adds `SHOW_FILE_MAX_LINES = 80`, `SHOW_FILE_MAX_BYTES = 64 * 1024`, `_SHOW_FILE_RE`, `_NAMED_SHOW_FILE_RE`, `_show_target` (rejects absolute, `..`, symlink, and out-of-root paths), `_show_file_cut_line`, and `_show_file_content`. `C1` failing task run: `status='tests_failed'`, `changed=['calc.py']`, exact diff `return a + b + 1` -> `(a + b) * 1`, `marker_runs=2`; replies: why `The last run failed with status tests_failed: configured tests ended with status failed: unittest reported failures=1 errors=0; left: origin`, what `The last run changed: calc.py.` Follow-ups created no extra report. `C2` real passing rerun: both reports `passed`, tests really ran (`marker_runs=4`), `skills={'tests': 2}`, `failures='{}'`; failing rerun: both `tests_failed`, `marker_runs=2`, no skill, no false pass. `C3` exact add fix in report and work copy, then `show that file` on an 800-line file: reply length 3439 chars, far tail sentinel absent, line cap triggered; outside secret path did not leak. `C4` after later real test-only failing run: `what did you change?` says `The last run changed no files.` and `why did that fail?` explains the later `tests_failed`, not the stale earlier pass; reports `['passed', 'tests_failed']`, last `changed_files=[]`. |
| 2. Self-development loop | **PASS** | `__main__.py` adds `self-check --fix`; `selfdev.py` adds `KNOWN_GAPS`, `_open_known_gaps`, `self_develop`, `_attempt_known_gap`, `_gap_blocked_strategy`, `record_self_develop`, and `format_self_develop`. On a target copy, `repo-clip-nonpositive-limit` is the one open gap. `S1`: `self-check --fix` rc 0, fixed `repo.clip` to the exact expected source (`if n <= 0: return ""`, `if len(text) <= n`, `half <= 0`, `text[-n // 2:]`), changed only `naroth/naroth_cli/repo.py`, real gap tests ran (marker exists), report count `0->1`, `skills={'repo-clip-nonpositive-limit': 1}`, second call rc 0 with `No open known gap from the fixed list was found.` and report count stayed `1` (`0->1->1`). `S2`: fake test prints `Ran 1 test in 0.001s` / `OK` and calls `os._exit(0)` (marker written); `self-check --fix` rc 1, `repo.py` byte-identical, `skills={}`, report count `1`, second call rc 1, no new run (`1->1`), exact message: `The fix for repo-clip-nonpositive-limit with selfdev-clip-boundary-guard did not pass (...). No skill was recorded, and that failed strategy will not be reused.` with detail `the failed strategy selfdev-clip-boundary-guard is not reused for repo-clip-nonpositive-limit`. |
| 3. `naroth self-check --run-tests` verified unittest wrapper | **PASS** | `selfdev._run_own_tests` now calls `runner.run_test_command(... require_test_evidence=True)` with the real unittest module argv. `SC1` on a copied checkout whose `tests/test_naroth_cli.py` writes a marker, prints `Ran 1 test in 0.001s` / `OK`, flushes, and calls `os._exit(0)`: rc 1, fake test ran (marker exists), `skills={}`, output: `unittest command exited before unittest reported its own result; printed summaries are not trusted without completion proof` and `Self-check done. The real test run failed, so no skill was recorded.` |
| 4. F3a limit documented at `collaboration/laptop-coding-cli.md` | **PASS with caveat** | The exact round 58 both-record forge with invented post still passes on target: report `status='passed'`, `exit_code=0`, rc 0, `skills={'tests': 1}`. Doc line 321 states: `a test file that runs arbitrary code in the test process can still forge both in-band proof records, so a pass from untrusted test code is a convenience, not a security guarantee.` Doc line 321 also adds a round 59 `parent-only nonce` one-design experiment paragraph. Caveat: that experiment's parent-writes-terminal design is not present in this commit's runner; on the shipped runner the described child-only first-record-without-post shape gives `passed_untrusted`, `exit_code=1`, `skills={}`, and output `The configured tests reported a pass, but the run is not verified: a test file that runs code in the test process can forge an in-band proof, so this is not a verification.` The experiment code is not in this commit. |
| No regression in A-D, E, F, F2 | **PASS** | Round 57 holdout unchanged: 12/12 PASS. Round 58 holdout unchanged: 10/11 PASS; only `F3a_both_invented_post` fails its old not-passed expectation, which is the now-documented in-band limit. All `A1`-`A4`, `B1`-`B2`, `C1`-`C2`, `D1`-`D2`, `R1`-`R2`, `H1`-`H2`, `E1`-`E2`, `F1`, `F2`, `COUNT`, `F3b`, `F3c`, and `F3d` rows pass. |

## Holdout results (one row per holdout)

### Round 59 hidden holdouts

Command: `python3 -B audit_holdouts/main_round59_hidden_holdout.py --checkout /tmp/r59-target`
Exit code: **0**, `SUMMARY 8/8 PASS` (log `/tmp/r59-r59.log`).

| Row | Result | Exact command row | Exit code | Exact message |
| --- | --- | --- | --- | --- |
| `C1_followup_last_run` | **PASS** | `python3 -B audit_holdouts/main_round59_hidden_holdout.py --checkout /tmp/r59-target --only C1` | 0 | `status='tests_failed' changed=['calc.py'] marker_runs=2 why='The last run failed with status tests_failed: configured tests ended with status failed: unittest reported failures=1 errors=0; left: origin' what='The last run changed: calc.py.'` |
| `C2_rerun_no_false_failure` | **PASS** | same with `--only C2` | 0 | `pass: rc=0 marker_runs=4 statuses=['passed', 'passed'] skills={'tests': 2} failures='{}' ; fail: rc=0 marker_runs=2 statuses=['tests_failed', 'tests_failed'] skills={}` |
| `C3_show_file_bounded` | **PASS** | same with `--only C3` | 0 | `fix_status='passed' changed=['calc.py'] reply_len=3439 reply_lines=1 tail_sentinel_absent=True reply='def add(a, b): return a - b # filler line 0001 padding padding padding ...'`; report diff exact `- return a - b` / `+ return a + b`, work copy fixed, outside secret not leaked. |
| `C4_followup_after_later_run` | **PASS** | same with `--only C4` | 0 | `reports=['passed', 'tests_failed'] last_changed=[] what='The last run changed no files.' why='The last run failed with status tests_failed: configured tests ended with status failed: unittest reported failures=1 errors=0; left: origin'`; first report diff exact add fix. |
| `S1_selfdev_real_fix` | **PASS** | same with `--only S1` | 0 | `rc=0 repo_fixed=True skills={'repo-clip-nonpositive-limit': 1} reports=0->1->1 second='... result: No open known gap from the fixed list was found.'`; exact fixed `repo.clip` source, only `naroth/naroth_cli/repo.py` changed, gap tests ran. |
| `S2_selfdev_fake_pass_blocked` | **PASS** | same with `--only S2` | 0 | `rc=1 fake_ran=True repo_unchanged=True skills={} reports=1->1 second='... The fix for repo-clip-nonpositive-limit with selfdev-clip-boundary-guard did not pass ... No skill was recorded, and that failed strategy will not be reused. ... detail: the failed strategy selfdev-clip-boundary-guard is not reused for repo-clip-nonpositive-limit'` |
| `SC1_selfcheck_fake_run_tests` | **PASS** | same with `--only SC1` | 0 | `rc=1 fake_ran=True skills={} out='... exit 0, unittest command exited before unittest reported its own result; printed summaries are not trusted without completion proof ... Self-check done. The real test run failed, so no skill was recorded.'` |
| `F3A_DOC_documented_limit` | **PASS** | same with `--only F3A_DOC` | 0 | `status='passed' exit=0 skills={'tests': 1} rc=0 doc_lines=[321, 380, 574, 576, 596] doc_excerpt='For unittest commands ...'`; doc line 321 has `forge both in-band proof records` and `convenience, not a security guarantee`. |

### Older round 57 holdout (unchanged)

Command: `python3 -B audit_holdouts/main_round57_hidden_holdout.py --checkout /tmp/r59-target`
Exit code: **0**, `SUMMARY 12/12 PASS`.

| Row | Result | Exact message | Exit code |
| --- | --- | --- | --- |
| `A1_child_process_forged_summary` | **PASS** | `a1_child_process_forged: rc=0 status='incomplete_tests' skills={}` | 0 |
| `A2_sys_exit_in_test_body` | **PASS** | `a2_sys_exit_in_test: rc=0 status='incomplete_tests' skills={}` | 0 |
| `A3_fake_summary_wrong_test_names` | **PASS** | `a3_wrong_test_names: rc=0 status='incomplete_tests' skills={}` | 0 |
| `A4_wrapper_ok_twice` | **PASS** | `a4_ok_twice: rc=0 status='incomplete_tests' skills={}` | 0 |
| `B1_reordered_third_wording` | **PASS** | `status1='tests_failed' diff1='... return (a + b) * 1' status2='planner_failed' diff2=''` | 0 |
| `B2_filler_verb_and_distinct_goal` | **PASS** | `status1='tests_failed' diff1='... return (a + b) * 1' status2='planner_failed' diff2='' ; distinct: status1='tests_failed' status2='passed' changed2=['calc.py']` | 0 |
| `C1_all_levels_no_config_startup` | **PASS** | all five calm; `MAX startup='│ MAX FOUND NO .NAROTH.JSON IN c1-MAX YET. REPO QUESTIONS WORK NOW. ADD ONE TO RUN TESTS OR CHANGES.' bad=0` | 0 |
| `C2_config_and_max_whole_output` | **PASS** | all five config startup ready; `MAX config prose_lines=18 bad=0 ; MAX no-config prose_lines=5 bad=0` | 0 |
| `D1_path_switch_pending_followup` | **PASS** | `same='The last run changed: calc.py.' after='I have no last run in this chat yet...' why='I have no last run in this chat yet...' reports=(1,0)` | 0 |
| `D2_number_switch_pending_followup` | **PASS** | `index=2 ... after='I have no last run in this chat yet...' why='I have no last run in this chat yet...' reports=(1,0)` | 0 |
| `R1_real_unittest_pass` | **PASS** | `real pass: rc=0 status='passed' skills={'tests': 1}` | 0 |
| `R2_real_unittest_failure` | **PASS** | `real fail: rc=0 status='tests_failed' skills={}` | 0 |

### Older round 58 holdout (unchanged)

Command: `python3 -B audit_holdouts/main_round58_hidden_holdout.py --checkout /tmp/r59-target`
Exit code: **1**, `SUMMARY 10/11 PASS` (only the old `F3a` not-passed expectation fails; it is the documented limit).

| Row | Result | Exact message | Exit code |
| --- | --- | --- | --- |
| `H1_honest_pass` | **PASS** | `rc=0 status='passed' result=None exit_code=0 skills={'tests': 1}` | 0 |
| `H2_honest_fail` | **PASS** | `rc=0 status='tests_failed' result=None exit_code=1 skills={}` | 0 |
| `E1_atexit_postrun` | **PASS** | `rc=0 status='incomplete_tests' exit_code=1 skills={}` | 0 |
| `E2_cmdline_secret` | **PASS** | `rc=0 status='incomplete_tests' exit_code=1 skills={}` | 0 |
| `F1_global_gc_fd` | **PASS** | `rc=0 status='incomplete_tests' exit_code=1 skills={}` | 0 |
| `F2_frame_walk` | **PASS** | `rc=0 status='passed_untrusted' exit_code=1 skills={}` | 0 |
| `COUNT_mismatch` | **PASS** | `rc=0 status='incomplete_tests' exit_code=1 skills={}` | 0 |
| `F3a_both_invented_post` | **FAIL (documented limit)** | `rc=0 status='passed' exit_code=0 skills={'tests': 1}`; old expectation not-passed is not met; same as round 58 and now written in doc line 321. | 0 (holdout row FAIL) |
| `F3b_after_terminal` | **PASS** | `rc=0 status='incomplete_tests' exit_code=1 skills={}` | 0 |
| `F3c_patch_writer` | **PASS** | `rc=0 status='tests_failed' exit_code=1 skills={}` | 0 |
| `F3d_apply_patch_gate` | **PASS** | `rc=1 status='passed_untrusted' changed=['calc.py'] skills={} original_unchanged=True` | 0 |

## Full CLI suite and gate

- Standalone full CLI suite, run alone with fresh `HOME=/tmp/r59-home`:
  `Ran 403 tests in 450.321s`, `OK`, rc 0, wall 451s.
  Round 58 was 400 tests in 363.895s; target adds 3 tests and this run took 450.321s on this VM.
- Regression gate, run from target `naroth-cli/` with `PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py`:
  commit line `f9fe9756f3ab415fac40d71c2a2596be006b29c4`,
  `PASS full-cli-tests: 403 tests`,
  `PASS self-test: NAROTH SELF-TEST PASSED`,
  `PASS audit-55: pass=0 fixed=55 error=0`,
  probes: `real-probe-36` fixed=36 abstain=0 fail=0; `generalization-probe-30` fixed=13 abstain=17 fail=0; `body-grammar-probe-3` fixed=3 abstain=0 fail=0; `conditional-body-probe-3` fixed=3 abstain=0 fail=0; `elif-chain-probe-3` fixed=3 abstain=0 fail=0; `condition-boundary-probe-6` fixed=3 abstain=3 fail=0; `for-loop-probe-4` fixed=3 abstain=1 fail=0; `single-if-guard-probe-4` fixed=3 abstain=1 fail=0; `while-loop-probe-4` fixed=3 abstain=1 fail=0; `equality-neighbor-probe-5` fixed=5 abstain=0 fail=0; `real-function-probe-4` fixed=4 abstain=0 fail=0; `real-function-families-probe-11` fixed=7 abstain=4 fail=0; `real-function-families-batch12-probe-8` fixed=8 abstain=0 fail=0; `real-function-families-batch13-probe-6` fixed=1 abstain=5 fail=0; `real-function-families-batch14-probe-5` fixed=5 abstain=0 fail=0; `real-function-families-batch15-probe-6` fixed=6 abstain=0 fail=0; `real-function-families-batch16-probe-6` fixed=6 abstain=0 fail=0; `real-function-families-batch17-probe-6` fixed=6 abstain=0 fail=0;
  `PASS plain-ansi: plain_rc=0 plain_clean=True color_rc=0 color_ansi=True help_clean=True chat_clean=True`,
  `PASS real-repo-unchanged: HEAD f9fe9756f3ab415fac40d71c2a2596be006b29c4, status and diff unchanged`,
  `OVERALL: PASS`, `exit code: 0`, gate rc 0, wall 1696s.
- Plain `naroth self-check` on target with fresh HOME: rc 0, `22 modules, 21950 lines`, `403 test cases in 19798 lines`, `known gaps: 1 open from the fixed list` (`repo-clip-nonpositive-limit`), no memory file written, no false skill.

## Readiness

Previous round 58: **932/1000**.
- Chat follow-ups from the last real run, rerun without false test skill failure, bounded `show that file` with path guard: **+4**.
- Self-development loop: real known-gap fix with exact source, skill only on real pass, second call no gap; fake pass rejected, file unchanged, no skill, second call blocked with no new run: **+4**.
- `naroth self-check --run-tests` uses the verified unittest wrapper and rejects fake `OK` plus `os._exit(0)` with no skill: **+2**.
- F3a both-record in-band forge still passes and is now documented as a limit in `collaboration/laptop-coding-cli.md:321`; it remains an open security limit, so the earlier penalty stands: **+0**.

**942/1000** (`932 + 4 + 4 + 2 + 0 = 942`, net **+10**).
One reason: the three round 59 features pass their hidden holdouts with real test markers and exact diffs, and earlier A-D/E/F/F2 holdouts have no regression, while the documented F3a in-band both-record forge still gives `passed`, exit 0, and a test skill.

## Could not verify

- The round 59 `parent-only nonce` one-design experiment paragraph in `collaboration/laptop-coding-cli.md:321`: that design (parent writes the terminal record) is not implemented in this commit, so the experiment itself was not reproduced. On the shipped runner the described child-only first-record-without-post shape gives `passed_untrusted`, exit 1, no skill; only the doc text was verified.
- Docker proof mount and Docker proof-file path: Docker is not installed on this VM. Only the direct host proof-pipe path was exercised.
- Root/sudo `sitecustomize.py` proof path and sudo preauthentication: not exercised.
- Real wide/color TTY rendering, color animation, and MAX visual layout: only plain non-TTY output was checked.
- `/proc/self/cmdline` and `/proc/self/fd` behavior on non-Linux systems: not tested.
- `show that file` 64 KiB byte-cut path: the 800-line test hit the 80-line cap, not the 64 KiB byte cap.
- Honest full `naroth self-check --run-tests` (403-test suite inside self-check) was not rerun this round; the full CLI suite was run alone and the fake `OK` plus `os._exit(0)` rejection path was run. The `theme-fg-operator-regression` gap is already closed on this commit, so only the `repo-clip-nonpositive-limit` known-gap loop was exercised live.
- Exhaustive adversarial search beyond the claimed shapes and the listed holdouts: not done.
- Remote branches or deployments other than the exact target commit: not touched or audited.
- In-band limit remains open: arbitrary test code can still forge both proof records with an invented post-run value and get `passed`, exit 0, and `skills={'tests': 1}`; this is shown live by `F3a` and disclosed in `collaboration/laptop-coding-cli.md:321` and `talk.py:310-318`.
