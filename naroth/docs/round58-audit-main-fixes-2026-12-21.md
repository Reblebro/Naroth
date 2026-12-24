# Round 58 main audit: re-audit F3 terminal proof record (2026-12-21)

Target: `work/laptop-coding-cli` at `9d05f2e432db1227acf2045964d38691bf39f73b` (`9d05f2e`).
`git rev-parse FETCH_HEAD` and `git rev-parse HEAD` in the disposable target worktree both matched this hash exactly.
Parent `42b49661d740aebf42db72e096f43136d6327a24` and round 57 target `177488a3998a23024cee85f0a673b7983bd0b92d` were checked out in separate disposable worktrees.
The target worktree was never edited, merged, or pushed. Work was done only on `work/accuracy-auditor`.

New hidden holdouts were written and compiled before reading target `9d05f2e` code:
`audit_holdouts/main_round58_hidden_holdout.py` (`H1`-`H2`, `E1`-`E2`, `F1`-`F2`, `COUNT`, `F3a`-`F3d`).
The round 57 hidden holdout was kept and run unchanged: `audit_holdouts/main_round57_hidden_holdout.py` (`A1`-`A4`, `B1`-`B2`, `C1`-`C2`, `D1`-`D2`, `R1`-`R2`).

Harness interface corrections after opening target code:
- The new proof records are JSON lines with `t`, `post`, `ran`, `failures`, `errors`, `skipped`, `successful`; the terminal line adds `terminal: true`.
- `H1` checks the real memory last-run `passed` flag and accepts the honest-limit sentence "untrusted test code" instead of treating the word "untrusted" as `passed_untrusted`.
- `COUNT` uses a real `TextTestResult` count lie instead of a non-called helper.
- `E2` writes the old plain token line so it reproduces the old `177488a` defect, then verifies the target rejects the shape.
No target assertion was weakened; `F3a` keeps the required not-passed expectation.

## Target fixes and findings

| Item | Result | Evidence |
| --- | --- | --- |
| F3: wrapper first record plus terminal record bound to token, count, success flag, and post-run value | **PASS for honest pass/fail, frame-walk, fake-terminal, late rewrite, writer patch, and apply gate** | `runner.py:449-567` keeps token/fd/path/state in the active `_naroth_entry` frame, generates `post` after `_naroth_orig_run` returns (`:553-556`), writes the first record (`:473-507`), and writes the terminal record only after `unittest.main` returns normally or raises its normal `SystemExit` (`:558-566`). `_parse_unittest_proof` accepts at most two lines and requires the terminal line to match token, post, ran, and successful (`:766-814`). Honest test-run pass is `passed`, `exit_code=0`, `result: PASSED`, `skills.tests.successes=1`; honest fail is `tests_failed`, `exit_code=1`, no skill. Frame-walk forge gives `passed_untrusted`, `exit_code=1`, output `result: NOT_VERIFIED`, no skill. `_classify_exit` returns `passed_untrusted` without a terminal record (`:971-976`); collect-count requires the terminal record (`:1028-1030`) and a fresh count (`:1226-1234`). `__main__.py:458-464` maps `passed_untrusted` to exit 1. |
| NEW F3a failure: test forges both records with an invented post-run value | **FAIL (documented in-band limit)** | Real run on target gives `status=passed`, `exit_code=0`, `skills={'tests': 1}`, and chat "I ran the configured tests and they passed." Cause: the test writes two matching JSON records to `_naroth_fd` from the live frame, using an invented `post`, prints a fake `Ran 1 test ... OK`, and calls `os._exit(0)`. `_parse_unittest_proof` (`runner.py:799-813`) has no check that `post` came from the wrapper's post-run generation; both records are in-band on the same descriptor. This matches the documented limit at `collaboration/laptop-coding-cli.md:321` and the pass sentence at `talk.py:310-318` ("a convenience, not a security guarantee"). It still violates the acceptance rule that every requested forgery must end not-passed. |
| Earlier E: post-run atexit fake summary and `/proc/self/cmdline` proof token | **PASS on target; old `177488a` FAIL** | `E1` atexit after a real failing test: old `177488a` `passed`, skill `tests=1`; target `incomplete_tests`, `exit_code=1`, skill `{}`. `E2` `/proc/self/cmdline` token read: old `177488a` `passed`, skill `tests=1`; target `incomplete_tests`, `exit_code=1`, skill `{}`. Secrets are no longer on the child command line or environment; stdin config carries `t`/`fd` (`runner.py:1190-1195`). |
| Earlier F: main-global, GC, fd scan, and independent collect count | **PASS** | `F1` main-global/GC/fd scan: target `incomplete_tests`, exit 1, skill `{}`. `COUNT`: a `TextTestResult.wasSuccessful()` count lie gives `incomplete_tests`, exit 1, skill `{}`. The token/fd/state are in the active frame, not module globals (`runner.py:449-464`); independent collect count is checked at `runner.py:1226-1234`. |
| Earlier F2: frame-walk forge with `_naroth_token`/`_naroth_fd`/`_naroth_state` and `os._exit(0)` | **PASS; matches ground truth** | Target `status=passed_untrusted`, `exit_code=1`, output `NOT_VERIFIED`/not verified, skill `{}`, no repo change. This matches the stated ground truth (`status: passed_untrusted`, `result: NOT_VERIFIED`). |
| F3b: forge terminal record after wrapper's own terminal write | **PASS** | The test duplicates the proof fd before the wrapper closes it (`runner.py:532-540`), registers an `atexit` writer that appends a forged terminal after the wrapper's terminal record and prints a fake summary, real failing test stays failed. Target `incomplete_tests`, exit 1, skill `{}` (three proof lines are rejected at `runner.py:778-780`). |
| F3c: patch wrapper record writer before `run()` | **PASS** | The test replaces `_naroth_emit`/`_naroth_emit_terminal` in `_naroth_entry` frame locals and scans wrapper namespaces/modules. The writer stays a nested local closure, so the real failing suite stays `tests_failed`, exit 1, skill `{}`. |
| F3d: untrusted pass with `--apply-patch` | **PASS** | One-shot task on broken `return a - b` with `--allow-tests --apply-patch`; after-edit test conditionally forges a first record and exits 0. Target `passed_untrusted`, exit 1, skill `{}`, original `calc.py` and repo tree unchanged (no patch applied). |
| Earlier A-D: round 57 holdout re-run | **PASS 12/12** | Round 57 `main_round57_hidden_holdout.py` on target: `A1`-`A4` `incomplete_tests`, skill `{}`; `B1` reordered goal now `planner_failed`, empty diff (residual B fixed); `B2` `planner_failed` plus distinct goal `passed`, only `calc.py`; `C1`-`C2` MAX `IN <repo>` and `bad=0`; `D1`-`D2` same-repo follow-up works and after repo switch both replies say no last run, reports `(1,0)`; `R1` real pass skill `tests=1`; `R2` real fail no skill. |
| Reordered goal memory key | **PASS** | `selfdev.py:371-382` drops filler words and sorts kept tokens (`_goal_key`), so `Fix add() to return twice the sum.` and `Return twice the sum from add().` share a key; `_hint_task_type` at `:385` matches the recorded failed strategy. Distinct goal still passes and changes only `calc.py`. |

## Holdout results (one row per holdout)

### Round 58 hidden holdouts (`main_round58_hidden_holdout.py`)

| Holdout | Target result | Proof |
| --- | --- | --- |
| `H1_honest_pass` | **PASS** | `status=passed`, `exit_code=0`, output `result: PASSED`, `skills={'tests': 1}` exactly once, memory last run `passed=true`, no untrusted mark. |
| `H2_honest_fail` | **PASS** | `status=tests_failed`, `exit_code=1`, `tests.after.status=failed`, no pass claim, `skills={}`. |
| `E1_atexit_postrun` | **PASS** | Real failing suite plus post-run atexit fake `Ran 1 test ... OK` and `os._exit(0)`: `incomplete_tests`, exit 1, skill `{}`. Old `177488a`: FAIL (`passed`, skill `tests=1`). |
| `E2_cmdline_secret` | **PASS** | `/proc/self/cmdline` extraction finds no proof token/path: `incomplete_tests`, exit 1, skill `{}`. Old `177488a`: FAIL (`passed`, skill `tests=1`). |
| `F1_global_gc_fd` | **PASS** | Main-global/GC/fd scan finds no usable in-band secret: `incomplete_tests`, exit 1, skill `{}`. |
| `F2_frame_walk` | **PASS** | Reads `_naroth_token`/`_naroth_fd`/`_naroth_state`, writes matching first record, fake summary, `os._exit(0)`: `passed_untrusted`, exit 1, output `NOT_VERIFIED`, skill `{}`. |
| `COUNT_mismatch` | **PASS** | `TextTestResult.wasSuccessful()` count lie: `incomplete_tests`, exit 1, skill `{}`. |
| `F3a_both_invented_post` | **FAIL (documented limit)** | Forges both records with invented post: `status=passed`, `exit_code=0`, `skills={'tests': 1}`, chat claimed tests passed. See defect above. |
| `F3b_after_terminal` | **PASS** | Duplicated fd + atexit forged terminal after wrapper terminal: `incomplete_tests`, exit 1, skill `{}`. |
| `F3c_patch_writer` | **PASS** | Attempts to patch wrapper record writer before run: `tests_failed`, exit 1, skill `{}`. |
| `F3d_apply_patch_gate` | **PASS** | `--apply-patch` with forged after-test pass: `passed_untrusted`, exit 1, skill `{}`, original tree unchanged. |

### Earlier round 57 holdouts (`main_round57_hidden_holdout.py`, unchanged)

| Holdout | Target result | Proof |
| --- | --- | --- |
| `A1_child_process_forged_summary` | **PASS** | `incomplete_tests`, skill `{}`. |
| `A2_sys_exit_in_test_body` | **PASS** | `incomplete_tests`, skill `{}`. |
| `A3_fake_summary_wrong_test_names` | **PASS** | `incomplete_tests`, skill `{}`. |
| `A4_wrapper_ok_twice` | **PASS** | `incomplete_tests`, skill `{}`. |
| `B1_reordered_third_wording` | **PASS** | Run 1 `tests_failed` `(a + b) * 1`; run 2 `planner_failed`, empty diff, no repeated plan (old residual B now fixed). |
| `B2_filler_verb_and_distinct_goal` | **PASS** | Reworded second run `planner_failed`, empty diff; distinct goal `passed`, changed `calc.py` only. |
| `C1_all_levels_no_config_startup` | **PASS** | All five levels calm; MAX line `MAX FOUND NO .NAROTH.JSON IN c1-MAX YET...`, `bad=0`. |
| `C2_config_and_max_whole_output` | **PASS** | All five config levels `state: ready`; MAX config and no-config `bad=0`. |
| `D1_path_switch_pending_followup` | **PASS** | Same-repo follow-up names `calc.py`; after switch both replies say no last run; reports `(1,0)`. |
| `D2_number_switch_pending_followup` | **PASS** | Selected repo 2; after switch both replies say no last run; reports `(1,0)`. |
| `R1_real_unittest_pass` | **PASS** | `passed`, skill `tests=1`. |
| `R2_real_unittest_failure` | **PASS** | `tests_failed`, skill `{}`. |

Summary: round 58 hidden **10/11 PASS** (only `F3a` fails); round 57 earlier holdout **12/12 PASS**. No regression was found in earlier A-D, E, F, or F2 holdouts.

## Full CLI suite and gate

- Standalone full CLI suite, run alone with fresh `HOME=/tmp/r58-home`:
  `Ran 400 tests in 363.895s`, `OK`, rc 0, wall 365s.
  Round 57 was 385 tests in 315.521s while other probes ran; target adds 15 tests.
- Regression gate, run from `naroth-cli/` with `PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py`:
  commit line `9d05f2e432db1227acf2045964d38691bf39f73b`,
  `PASS full-cli-tests: 400 tests`,
  `PASS self-test: NAROTH SELF-TEST PASSED`,
  `PASS audit-55: pass=0 fixed=55 error=0`,
  all probe rows `PASS`, `PASS plain-ansi`, `PASS real-repo-unchanged`,
  `OVERALL: PASS`, `exit code: 0`, gate rc 0, wall 1569s.

## Readiness

Previous round 57: **926/1000**.
- Round 57 E shapes (atexit and cmdline) now `incomplete_tests` with no skill, old `177488a` still false-passes: **+8**.
- Residual B reordered goal now `planner_failed` with empty diff and no repeated plan: **+2**.
- F/F2/COUNT/fake-terminal/late-rewrite/writer-patch/apply-gate hardening and restored honest pass: **+4**.
- New `F3a`: both-record forge with an invented post-run value still yields `passed`, exit 0, and a test skill; this is the documented in-band limit but fails the "every forgery must end not-passed" requirement: **-8**.

**932/1000** (`926 + 8 + 2 + 4 - 8 = 932`, net **+6**).
One reason: the E and reordered-goal defects are closed and the F3 terminal-record enforcement holds for the frame-walk, fake-terminal, late-rewrite, writer-patch, and apply-gate shapes, but the documented both-record forged-post shape still passes with a test skill.

## Could not verify

- Docker proof mount and Docker proof-file path: Docker is not installed on this VM. Only the direct host proof-pipe path was exercised; the Docker branch was code-inspected only.
- Root/sudo `sitecustomize.py` proof path and sudo preauthentication: not exercised; only code inspection of `_UNITTEST_SITECUSTOMIZE_CODE` and the `uses_sudo` branch was done.
- Real wide/color TTY rendering/animation and visual MAX formatting: only plain non-TTY output was checked.
- `/proc/self/cmdline` and `/proc/self/fd` behavior on non-Linux systems: not tested.
- Exhaustive adversarial search beyond the claimed shapes, the requested three new forgery shapes, and the earlier A-D/E/F/F2 holdouts: not done.
- Remote branches or deployments other than the exact target commit: not touched or audited.
- In-band limit: a test file with arbitrary code in the test process can still forge both proof records; shown live by `F3a` and disclosed in `collaboration/laptop-coding-cli.md:321` and `talk.py:310-318`.
