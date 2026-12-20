# Round 51 audit — laptop CLI one-shot mode at `56962b5`

Audit date: 2026-12-20. Audit branch: `work/accuracy-auditor`. Target branch `work/laptop-coding-cli` was not edited, merged, or pushed. Holdout `audit_holdouts/laptop_cli_round51_one_shot_holdout.py` and claim probe `audit_holdouts/laptop_cli_round51_claim_probe.py` were written and compiled before the detached read-only target worktree was opened.

## Target

| Field | Result |
| --- | --- |
| Tip | `56962b5cd47cfa7b7bf6ad62cdfc7ba47f1e8a61` |
| Parent | `d25ae757cc35c7ee7a637b6ad28cbf004e0db1b7` |
| Subject | `Add one-shot prompt mode and checked test-count note` |
| Diff `d25ae757..56962b5` | 5 files, +596/-5: `collaboration/laptop-coding-cli.md`, `naroth/naroth_cli/__main__.py`, `naroth/naroth_cli/chat.py`, `naroth/naroth_cli/voice.py`, `naroth/tests/test_naroth_cli.py` |
| Holdout score | **10/12 PASS**, exit 1 |
| Target state | `git status --short` empty, `git diff --check` clean |

Token values in this note are synthetic and quoted to six characters at most (`ghp_A1...`).

## Holdout results at `56962b5`

| Case | Result | Exact observation |
| --- | --- | --- |
| `H01_fix_passes_diff_and_tests` | **PASS** | `-p` fix task rc 0; fixture test marker exists, so the test really ran; report `status=passed`, `changed_files=['calc.py']`; diff replaces `return a - b` with `return a + b`; tests ran 1, failures 0; original working tree unchanged. |
| `H02_failing_test_named_exit_one` | **FAIL** | rc 1 and report `status=tests_failed`; output says `One-shot result: tests_failed \| changed: calc.py \| tests: 2 run, 1 passed, 1 failed. task ran but tests failed` and stderr says `naroth: error: task ran but tests failed`. The failing test name `test_always_fails` is absent from stdout and stderr. |
| `H03_usage_errors_exit_two_no_disk_change` | **PASS** | Empty prompt, unknown flag and `--level Bogus` each rc 2 with stderr text, no traceback, and no home or repository file change. |
| `H04_no_repo_exit_three_no_fake_session` | **PASS** | Empty cwd with no repository rc 3; plain `no repository` explanation; no session file or history/reply created; home files `[]`. |
| `H05_unplannable_task_exit_four_clean` | **PASS** | `Add a web server with routes and a database.` rc 4; no traceback; report `status=planner_failed`, `changed_files=[]`; original tree unchanged; no changed work-copy files; output explains `Naroth native planner cannot plan this task yet: could not match an explicit function reference...`. |
| `H06_stdin_task_secret_redacted_session` | **PASS** | `--prompt -` stdin task rc 0; raw `ghp_A1...` absent from output, home and run files; `.naroth/session.json` and `Naroth/sessions/session-1.json` each hold one prompt with `[redacted]`; report has no raw token. |
| `H07_level_override_max_not_remembered` | **PASS** | Remembered level before `Ultra`; `--level MAX` run reported `level=MAX` and wrote a MAX report; state stayed `Ultra`; next run without `--level` used `Ultra`; state stayed `Ultra`. A direct human `--level MAX` run printed `MAX ONE-SHOT RESULT: PASSED; CHANGED calc.py; TESTS 1 RUN, 1 PASSED, 0 FAILED. TASK PASSED AND TESTS PASSED`. |
| `H08_two_runs_separate_sessions_no_mix` | **PASS** | Two back-to-back runs rc 0; report A diff is `a + b`, report B diff is `n + 1`; work copies separate and unmixed; `session-1.json` and `session-2.json` each hold one own prompt and one own reply, no other prompt/reply and no diff text. Observation: legacy `~/.naroth/session.json` keeps only the latest run prompt (`Fix next_value so it adds one.`), not both. |
| `H09_json_one_object_all_keys_even_on_failure` | **PASS** | Success rc 0 and test-fail rc 1 each print exactly one JSON object on stdout with all nine keys (`level`, `repo`, `status`, `changed_files`, `tests_run`, `tests_passed`, `tests_failed`, `exit_code`, `message`), no extra stdout text, and `exit_code` equals rc; fail run has `tests_run=2`, `tests_failed=1` and stderr reason. |
| `H10_dirty_tree_untouched_and_handling` | **PASS** | Uncommitted `calc.py` edit plus untracked `notes.txt` stayed byte-for-byte unchanged and `git status --porcelain` stayed identical. Handling: it does not refuse the dirty tree; the run work copy holds the dirty source (`return a - b + 100`), the planner returns rc 4 `status=planner_failed` with `Naroth native planner cannot plan this task yet: planner step budget exhausted...`, and the user tree is untouched. |
| `H11_test_count_claim_and_checker_mutation` | **FAIL** | Batch 34 line 593 and one-shot line 595 both end with `(test count: see the loader)`, but the doc still states 16 numeric totals: lines 485, 487, 489, 491, 493, 495, 573, 575, 577, 579, 581, 583, 585, 587, 589 and 591, including `(322 CLI tests total)` at line 591. Loader count is 353 at this tip. The checker test `test_doc_test_count_line_matches_unittest_loader` passes on an unmodified temp copy (rc 0, count 353), and still passes after adding one dummy test changed the loader count 353 -> 354 (rc 0). It does not fail when the loader count changes. |
| `H12_allow_tests_off_no_tests_exit_matches` | **PASS** | Without `--allow-tests`, fixture test marker is absent; `tests_run=0`, `tests_passed=0`; rc 4, JSON `exit_code=4`, `status='tests_not_run'`, `message='task could not finish: tests_not_run'`, stderr reason present, no traceback. |

### Holdout corrections and observations

- H08 first required both prompts in the legacy `~/.naroth/session.json`. Observation showed that legacy file keeps only the latest prompt; the two numbered sessions and both reports are separate. H08 now checks the stated separate-session/no-mix requirement and records the legacy observation. No mixing requirement was removed.
- H11 first copied only `naroth_cli` into the checker temp copy, so the checker test failed to import `code_gate69`. The copy now includes the full `naroth` tree; the checker baseline then passed and the loader-count mutation still passed.
- Focused new tests on the target: 8 tests (`test_doc_test_count_line_matches_unittest_loader` and all 7 `test_one_shot_prompt...` tests) ran in 9.126 s, `OK`, exit 0. The full CLI test suite was not run.

## Claim verdict

Read word for word: `collaboration/laptop-coding-cli.md` lines 591, 593 and 595, and commit `56962b5` reply body.

**Verdict: FAIL word-for-word for both the doc count claim and the commit reply.**

- The one-shot behavior paragraph (line 595) matches the tested binary for `-p`, stdin, exit codes 0/1/2/3/4, `--json`, remembered/override level, session redaction, human summary line, stderr reasons and no-other-stdout text. The holdout 2 gap (failing test not named) is a requirement failure, not a phrase the doc promises.
- The count claim is false: line 591 still says `(322 CLI tests total)`, and 15 earlier lines also state numeric totals. The words `(test count: see the loader)` are present on lines 593 and 595, but the doc has not stopped stating a number.
- The commit reply words **"Replace the stale hard-coded CLI test count with a loader pointer checked by a test"** are false in part: **"Replace the stale hard-coded CLI test count"** did replace the Batch 34 `329`, but line 591 still states `322 CLI tests total` and earlier lines still state numbers; **"checked by a test"** is false for loader drift because the checker still passes when the loader count changes 353 -> 354.

## Readiness

Previous readiness: 944/1000. New readiness: **943/1000**.

- **0** for the one-shot target: holdout 10/12, not clean, so no +1.
- **-1** for `H02`: a failing test run returns 1 but does not name the failing test in output (`test_always_fails` is absent from stdout and stderr).
- **0** for the held count-claim deduction: the prior -1 stays held and is not doubled. Batch 34 `329` was replaced by a pointer, but the doc still states 16 numeric totals including `322` at line 591, and the new checker passes after the loader count changes 353 -> 354, so the claim is still false word-for-word.

## Unverified / limits

- The full CLI test module was not run; only the 8 new focused tests were run.
- Dirty-tree behavior was tested with one tracked edit and one untracked file; other dirty-tree shapes were not tested.
- Redaction was retested only through the new stdin one-shot path; the full round-50 redaction holdout was not rerun.
- No interactive TTY, color or animation path was tested; one-shot mode is plain by design.
