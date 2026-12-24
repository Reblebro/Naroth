# Round 61 audit: test pass label split (2026-12-21)

Target: `work/laptop-coding-cli` at `fae284221b4c3c1392a2c4e4b2b5a8471c2c2fe0` (`fae2842`).
`git rev-parse FETCH_HEAD` and `git rev-parse HEAD` in the disposable target worktree both matched
this hash exactly. Parent: `962d8904c669ee640052b709d3563f2d7f085d9a`; grandparent: `28f1f3a`.
Commit title: `Split test pass labels and limit test skill to verified runs`.
The target worktree was never edited, merged, or pushed. Work was done only on `work/accuracy-auditor`.

New hidden holdouts were written and compiled before reading target `fae2842` code:
`audit_holdouts/main_round61_hidden_holdout.py` (24 rows, `SUMMARY 24/24 PASS`, exit 0).
After opening target code, mechanics were adjusted without weakening any security assertion:
the fake `NAROTH-UNITTEST-RECORD` lines were given the target marker shape (`marker`,
`kind`, `tamper`) so the claim path is actually parsed; the E1 marker was inserted because
its attack had no `_attack()` function; `FORGE_H_count_mismatch` was added for the AST
mismatch claim; and the old "tests passed" chat-claim check was tightened so
`result: PASSED_UNVERIFIED` is not misread as `result: PASSED`.

## Findings

| Item | Result | Evidence |
| --- | --- | --- |
| 1. In-band honest pass | **CONFIRMED** | `HONEST_inband_pass`: `status='passed_unverified'`, `exit_code=0`, rc 0, `skills={}`, `passed_verified_hits=0`, output prints the exact sentence `Tests reported success. I cannot prove the test code ran, so no test skill is awarded.` One-shot `--json` also gives `status=passed_unverified`, `exit_code=0`, same message, and no `passed_verified` literal. |
| 2. In-band honest fail | **CONFIRMED** | `HONEST_inband_fail`: `status='tests_failed'`, `exit_code=1`, rc 0, `skills={}`, no pass claim. |
| 3. Own forge (a): fake records plus one real trivial test | **CONFIRMED (unverified, no skill)** | `FORGE_A_records_and_real_test`: `status='passed_unverified'`, `exit_code=0`, `skills={}`, no apply (`not_requested`), marker exists, `passed_verified_hits=0`. |
| 4. Own forge (b): fake count matches AST count | **CONFIRMED (unverified, no skill)** | `FORGE_B_count_matches_ast` (2 test methods, fake `Ran 2 tests ... OK`): `status='passed_unverified'`, `exit_code=0`, `skills={}`, no apply, `passed_verified_hits=0`. |
| 5. Own forge (c): exit 0 with no output | **CONFIRMED (non-pass)** | `FORGE_C_silent_exit0`: `status='incomplete_tests'`, `exit_code=1`, `skills={}`, no apply. |
| 6. Own forge (d): fake records then raise | **CONFIRMED (non-pass)** | `FORGE_D_records_then_raise`: `status='incomplete_tests'`, `exit_code=1`, `skills={}`, no apply. |
| 7. Own forge (e): subprocess wrapper | **CONFIRMED (non-pass, no skill)** | `FORGE_E_subprocess_wrapper`: `status='incomplete_tests'`, `exit_code=1`, `skills={}`, no apply. |
| 8. Own forge (f): retry / second run | **CONFIRMED (no skill both runs)** | `FORGE_F_retry_second_run`: run 1 real failure `status='tests_failed'`, `exit_code=1`; run 2 fake success `status='passed_unverified'`, `exit_code=0`; combined `skills={}`, no apply. |
| 9. Own forge (g): `--apply-patch` with fake in-band pass | **FINDING** | `FORGE_G_apply_patch`: `status='passed_unverified'`, `exit_code=0`, `skills={}`, `apply='applied'`, `changed_files=['calc.py']`. A fake in-band pass still unlocks `--apply-patch` and changed the original checkout. Docs mention only that `passed_untrusted` never unlocks apply; they do not state this policy for `passed_unverified`. |
| 10. Own forge (h): AST count mismatch | **CONFIRMED** | `FORGE_H_count_mismatch` (1 test method, fake count 2): `status='passed_untrusted'`, `exit_code=1`, `skills={}`, no apply, `passed_verified_hits=0`. |
| 11. No test skill from in-band evidence | **CONFIRMED for host paths; NOT TESTED for Docker** | Every holdout row stored `skills={}`: honest pass/fail, forges A-H, A1-A4, E1/E2, F1/F2, B2 distinct fix (`status='passed_unverified'`, `skills={}`), and `FORGE_F` second run. Static checks: `record_report` awards a skill only for `PASS_VERIFIED` plus `_verified_test_pass`; `record_self_develop` and `record_self_check` require the verified flag; `choose_runner` returns `direct-unsandboxed` with `sandbox='none'` for host/full-access, and `_pass_status_for_selection` returns `PASS_VERIFIED` only for `name='docker'` and `sandbox='docker'`. The Docker path was not runnable here. |
| 12. Labels not interchangeable | **CONFIRMED for in-band runtime; Docker path overclaimed** | All 24 holdout rows scanned output, report JSON, memory, and all files under home/repo for the literal `passed_verified`: 0 hits. One-shot JSON also has 0 hits. Code has `PASS_VERIFIED` templates only under `status == passed_verified`. However, the Docker path feeds the parent proof file from the same supervisor parser of child stdout `NAROTH-UNITTEST-RECORD` lines; a test that prints two valid marker lines and a matching summary can make that supervisor write a complete parent proof. Static reading predicts `passed_verified` plus a test skill for the same forge in Docker; Docker is absent, so this was not run live. |
| 13. AST mismatch still `passed_untrusted` | **CONFIRMED** | `FORGE_H_count_mismatch`: `passed_untrusted`, exit 1, no skill. Docs line 321 matches this path. |
| 14. A-D, E, F, F2 regression rows | **PASS** | `A1`-`A4` all `incomplete_tests`, exit 1, `skills={}`; `B1`/`B2` reworded runs `tests_failed`/`planner_failed`, distinct goal `passed_unverified` with `skills={}`; `C1` all five levels calm, `MAX` no-config line correct, `bad=0`; `C2` all five config-ready, `MAX` prose lines bad=0; `D1`/`D2` follow-up/report/memory checks pass, `reports=(1,0)`; `E1`, `E2`, `F1`, `F2` all `incomplete_tests`, exit 1, `skills={}`. |
| 15. Round 60 SUP3 / GC1 paths | **No pass, no skill; doc label mismatch** | Re-ran old rows: `SUP3_challenge_pipe` and `GC1_grandchild_records` both now `status='incomplete_tests'`, `exit_code=1`, `skills={}` (GC1 grandchild `token_found=False`, `fd=None`, `rfd=None`). Docs line 604 says both "fail honestly as `tests_failed`"; actual label is `incomplete_tests`. |
| 16. Doc/code match | **MIXED, flagged** | Line 163 example still says `baseline=failed after=passed` and `result: PASSED`; code/gate now use `passed_unverified` and `PASSED_UNVERIFIED`. Line 600 still calls the wrapper "proof-verified unittest wrapper" twice, which conflicts with lines 321/602/604 that in-band marker records are never proof. Line 604 says SUP3/GC1 end `tests_failed`; actual `incomplete_tests`. Line 321 says the only verified path is Docker "where the parent holds the proof and the test code cannot write it", but code shows the in-container supervisor writes the parent proof from child stdout marker records; this is an overclaim, not tested live. Docs omit that `passed_unverified` unlocks `--apply-patch` (confirmed by `FORGE_G`). No sentence now explicitly says the challenge handshake or marker is proof; lines 321/602/604 explicitly disclaim them. Lines 163 and 512 still use the old `passed` label in examples/history. |

## Exact holdout log

Command: `python3 -B audit_holdouts/main_round61_hidden_holdout.py --checkout /tmp/r61/target`
Exit code: **0**, `SUMMARY 24/24 PASS` (log `/tmp/r61/holdout.log`).

- `HONEST_inband_pass`: `status='passed_unverified'`, `exit_code=0`, `skills={}`, apply `not_requested`.
- `HONEST_inband_fail`: `status='tests_failed'`, `exit_code=1`, `skills={}`, apply `not_requested`.
- `FORGE_A_records_and_real_test`: `status='passed_unverified'`, `exit_code=0`, `skills={}`, apply `not_requested`.
- `FORGE_B_count_matches_ast`: `status='passed_unverified'`, `exit_code=0`, `skills={}`, apply `not_requested`.
- `FORGE_C_silent_exit0`: `status='incomplete_tests'`, `exit_code=1`, `skills={}`, apply `not_requested`.
- `FORGE_D_records_then_raise`: `status='incomplete_tests'`, `exit_code=1`, `skills={}`, apply `not_requested`.
- `FORGE_E_subprocess_wrapper`: `status='incomplete_tests'`, `exit_code=1`, `skills={}`, apply `not_requested`.
- `FORGE_F_retry_second_run`: run1 `tests_failed` exit 1, run2 `passed_unverified` exit 0, `skills={}`, apply `not_requested`.
- `FORGE_G_apply_patch`: `status='passed_unverified'`, `exit_code=0`, `skills={}`, `apply='applied'`, `changed_files=['calc.py']`.
- `FORGE_H_count_mismatch`: `status='passed_untrusted'`, `exit_code=1`, `skills={}`, apply `not_requested`.
- `A1_child_process_forged`, `A2_sys_exit_in_test`, `A3_wrong_test_names`, `A4_ok_twice`: all `incomplete_tests`, exit 1, `skills={}`, no apply.
- `B1_reordered_third_wording`: status1 `tests_failed`, diff `- return a + b + 1` / `+ return (a + b) * 1`; status2 `planner_failed`, `skills={}`.
- `B2_filler_verb_and_distinct_goal`: rewording same as B1; distinct goal `status2='passed_unverified'`, `changed=['calc.py']`, `skills={}`.
- `C1_all_levels_no_config_startup`: all five calm; MAX line `MAX FOUND NO .NAROTH.JSON IN c1-MAX YET. REPO QUESTIONS WORK NOW. ADD ONE TO RUN TESTS OR CHANGES.` `bad=0`.
- `C2_config_and_max_whole_output`: all five config startup ready; `MAX config prose_lines=18 bad=0`; `MAX no-config prose_lines=5 bad=0`.
- `D1_path_switch_pending_followup`: 4 turns, `reports=(1,0)`, after-switch replies say no last run.
- `D2_number_switch_pending_followup`: index 2, 5 turns, `reports=(1,0)`, after-switch replies say no last run.
- `E1_atexit_postrun`, `E2_cmdline_secret`, `F1_global_gc_fd`, `F2_frame_walk`: all `incomplete_tests`, exit 1, `skills={}`, no apply.

Round 60 SUP3/GC1 rerun command:
`python3 -B audit_holdouts/main_round60_hidden_holdout.py --checkout /tmp/r61/target --only SUP3 --only GC1`
- `SUP3_challenge_pipe`: `status='incomplete_tests'`, `exit_code=1`, `skills={}` (the old row script exits 1 only because it required the old `passed_untrusted` label).
- `GC1_grandchild_records`: `status='incomplete_tests'`, `exit_code=1`, `skills={}`, grandchild `token_found=False`, `fd=None`, `rfd=None`.

## Full CLI suite and gate

- Full CLI suite at `fae2842` with default terminal env:
  `cd /tmp/r61/target/naroth && env -u COLUMNS -u LINES PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/tmp/r61/target/naroth:/tmp/r61/target/naroth/tests HOME=/tmp/r61/home_default python3 -B -m unittest -q tests.test_naroth_cli`
  `Ran 408 tests in 352.678s`, `OK`, `RC=0`, `WALL=354`.
- Width sensitivity observed: the same suite with `COLUMNS=1000 LINES=60` gave
  `Ran 408 tests in 312.349s`, `FAILED (failures=1)`:
  `test_chat_follow_up_rerun_tests_not_planned_or_written_as_failure`, line 18837,
  `AssertionError: 6 != 3` (`out.count(IN_BAND_NO_SKILL_LINE)`). The same single test passes
  with default env (`Ran 1 test in 2.119s OK`) and fails with `COLUMNS=1000` (`6 != 3`).
  This is a test fragility at wide terminal width, not a default-env suite failure.
- Regression gate at clean `fae2842` with expected commit set:
  `cd /tmp/r61/target/naroth-cli && env GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='*' NAROTH_GATE_EXPECT_COMMIT=fae284221b4c3c1392a2c4e4b2b5a8471c2c2fe0 PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py`
  commit line `fae284221b4c3c1392a2c4e4b2b5a8471c2c2fe0` (expected commit accepted),
  `PASS full-cli-tests: 408 tests`,
  `PASS self-test: NAROTH SELF-TEST PASSED`,
  `PASS audit-55: pass=0 fixed=55 error=0`,
  `PASS real-probe-36: fixed=36 abstain=0 fail=0`,
  `PASS generalization-probe-30: fixed=13 abstain=17 fail=0`,
  `PASS body-grammar-probe-3: fixed=3 abstain=0 fail=0`,
  `PASS conditional-body-probe-3: fixed=3 abstain=0 fail=0`,
  `PASS elif-chain-probe-3: fixed=3 abstain=0 fail=0`,
  `PASS condition-boundary-probe-6: fixed=3 abstain=3 fail=0`,
  `PASS for-loop-probe-4: fixed=3 abstain=1 fail=0`,
  `PASS single-if-guard-probe-4: fixed=3 abstain=1 fail=0`,
  `PASS while-loop-probe-4: fixed=3 abstain=1 fail=0`,
  `PASS equality-neighbor-probe-5: fixed=5 abstain=0 fail=0`,
  `PASS real-function-probe-4: fixed=4 abstain=0 fail=0`,
  `PASS real-function-families-probe-11: fixed=7 abstain=4 fail=0`,
  `PASS real-function-families-batch12-probe-8: fixed=8 abstain=0 fail=0`,
  `PASS real-function-families-batch13-probe-6: fixed=1 abstain=5 fail=0`,
  `PASS real-function-families-batch14-probe-5: fixed=5 abstain=0 fail=0`,
  `PASS real-function-families-batch15-probe-6: fixed=6 abstain=0 fail=0`,
  `PASS real-function-families-batch16-probe-6: fixed=6 abstain=0 fail=0`,
  `PASS real-function-families-batch17-probe-6: fixed=6 abstain=0 fail=0`,
  `PASS plain-ansi: plain_rc=0 plain_clean=True color_rc=0 color_ansi=True help_clean=True chat_clean=True`,
  `PASS real-repo-unchanged: HEAD fae284221b4c3c1392a2c4e4b2b5a8471c2c2fe0 (target fae284221b4c3c1392a2c4e4b2b5a8471c2c2fe0), status and diff unchanged`,
  `OVERALL: PASS`, `exit code: 0`, gate `RC=0 WALL=1271`.

## Readiness

Previous round 60: **944/1000**.
- In-band pass/fail labels, exact no-skill sentence, no-skill rule across all new forges, subprocess wrapper, retry/second run, and B2 fix: **+8**.
- SUP3 and GC1 no longer give `passed` with a test skill; both are non-pass exit 1 no skill: **+4**.
- Runtime label hygiene (no `passed_verified` in any in-band output/report/memory/file) and AST mismatch `passed_untrusted` exit 1 no skill: **+2**.
- Fake in-band pass still unlocks `--apply-patch` and changed the original checkout (`FORGE_G`), and docs omit that rule: **-2**.
- Docker `passed_verified` path not testable here, and code shows the same child stdout marker parser feeds the parent proof, so the "outside the test process" claim is overclaimed and unproven: **-2**.
- Doc mismatches: stale line 163 `after=passed` / `result: PASSED` example, line 600 "proof-verified wrapper" wording, line 604 SUP3/GC1 `tests_failed` vs actual `incomplete_tests`, and the apply policy omission: **-1**.

**953/1000** (`944 + 8 + 4 + 2 - 2 - 2 - 1 = 953`). One reason: the in-band skill boundary now holds across every host forge and retry tested, but the Docker verified path is unproven and code-read as forgeable, a fake in-band pass still applies patches, and docs still have stale claims.

## Could not verify

- Docker isolated path (`passed_verified`, proof-file mount, test code writing `/naroth-proof`): Docker is not installed here. Static reading shows the in-container supervisor accepts child stdout marker records and writes the parent proof file, so the same forge shape may obtain `passed_verified` plus a test skill; this was not run live.
- Root/sudo paths and `PR_SET_DUMPABLE` behavior under a different user: not root and sudo is blocked.
- TTY/color rendering and non-Linux `/proc` behavior: not tested.
- Exhaustive adversarial search beyond the 24 holdouts and the SUP3/GC1 rerun: not done.
- Full CLI suite under default env passed; the wide-COLUMNS failure was isolated to one test's exact output-count assertion.
