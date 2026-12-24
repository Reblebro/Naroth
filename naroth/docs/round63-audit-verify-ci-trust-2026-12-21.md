# Round 63 audit: verify-ci trust boundary, exactness, and carry rule (2026-12-21)

Target: `work/laptop-coding-cli` at `0400fb7e77a1ee729ac1b33057887edb74a63864` (`0400fb7`).
`git rev-parse FETCH_HEAD` and `git -C /tmp/r63/target rev-parse HEAD` both returned this hash.
Parent: `cdefeed98936d07e8f3ed2a8935eb1def29e0b6f` (`cdefeed`).
HEAD commit title: `Refuse unverified verify-ci evidence and tighten run matching`.
The clean disposable worktree was never edited, merged, or pushed. All work stayed on
`work/accuracy-auditor`.

The round 63 holdout was written and compiled before reading target source:
`audit_holdouts/main_round63_hidden_holdout.py`. After opening the target, only row
mechanics were adjusted, with no security assertion weakened:

- `B1`/`B2` feed the claimed receipt through `selfdev.record_ci_verification(home,
  receipt)` in a subprocess (the same function `verify-ci` calls), because no CLI
  subcommand imports `~/Naroth/ci-verification.json` into self-development. `B5`
  tests a hand-edited memory file that claims `evidence: passed_verified`.
- Scans of selfdev copies skip copied source files (which contain the literal label
  in code/docstrings) and scan only output, home files, and run reports.
- The informational self-check sentence "a skill becomes known only after 2
  passed_verified task or test passes" is stripped from the output scan; it is not
  a verified claim.
- `VC23` uses `--runs-json /dev/stdin` with JSON on stdin.
- `C3` uses an unfixable test so the after-edit run really fails.
- `F2` first passes unsupported `.naroth.json` keys, then a valid config with forged
  sidecar files; the CLI rejects unsupported keys before running any test.
- `E_DOC` checks wording, not exact line numbers (`runner.py` names
  `_naroth_supervise` at line 884 and reads the stdout prefix near line 1012).

Final holdout run: `SUMMARY 64/65 PASS`, `RC=1`, `WALL=64` (log `/tmp/r63/holdout.log`).
The single failure is `B5_selfdev_memory_forged_promotion`, a real defect below.

## Findings

| # | Claim | Result | Evidence |
| --- | --- | --- | --- |
| 1 | All file/stdin runs JSON is untrusted; matching success gives `ci_unverified`, `verified: false`, `authenticated: false`, exit 1, no skill; twice gives no promotion; claimed `passed_verified` receipt fed to self-development is downgraded to `passed_unverified` | **CONFIRMED for verify-ci and the selfdev API** | Every `VC01`-`VC23` row returned rc 1, `skills=[]`, and 0 literal `passed_verified` hits in stdout, report, `~/Naroth`, run dirs, or cwd. `VC01` file and `VC03` stdin: `status='ci_unverified'`, `evidence='ci_unverified'`, `verified=False`, `authenticated=False`, reason says no authenticated GitHub read. `VC02` same file twice: rc `(1,1)`, memory has no skill or promotion. `B1`/`B2`: `record_ci_verification` recorded `status='passed_unverified'`, `evidence='passed_unverified'`, `passed=False`, saved receipt `status/evidence='passed_unverified'`, `verified=False`, `authenticated=False`, no skill, no `passed_verified` in `~/Naroth`. | 
| 2 | VC23 fixed: present `head_commit.id` must equal exact 40-hex commit, else `incomplete_tests` exit 1 | **CONFIRMED** | `VC04_head_commit_id_mismatch` (`head_sha` right, `head_commit.id` = `cdefeed...`): rc 1, `incomplete_tests`, reason "refused 1 run(s) whose head_commit.id did not match the exact commit". Extra probes: `head_commit: {}` and `head_commit: null` both rc 1 `incomplete_tests`; missing `head_commit` key still rc 1 `ci_unverified` (no verified). |
| 3 | VC31 fixed: run must carry `path` or `name`, exact match, basename-only `--workflow` refused, else `incomplete_tests` exit 1 | **CONFIRMED (with one wording mismatch)** | `VC05_missing_path_and_name`: rc 1 `incomplete_tests`. `VC16_workflow_basename_arg` (`--workflow naroth-cli.yml`): rc 1 `incomplete_tests`, reason "not a basename". `VC10` wrong workflow path: `incomplete_tests`. A plain workflow name without `.yml` (e.g. `--workflow naroth-cli` matching `name`) is accepted as a name request and still returns rc 1 `ci_unverified` (probe `NAME_ARG_RC=1`); it earns no verified label or skill. This conflicts with the help/doc wording "full workflow path". |
| 4 | Doc fixes: Docker boundary says supervisor reads child stdout markers; "connected GitHub app" and round 62 report claims removed; SUP3/GC1 `incomplete_tests`; trust-boundary sentence added | **CONFIRMED, with residual line 615/617 gaps** | Line 321 now says the supervisor reads the test child's stdout marker lines (`_naroth_supervise` loop in `runner.py`) and calls the Docker boundary "a separation boundary, not an unbreakable proof"; code matches (`runner.py:884-1045`, stdout prefix read near `:1012`). No "connected GitHub app", "round 62 report", "test code cannot write it", or "proof-verified" wording remains. Line 612 says SUP3/GC1 now fail as `incomplete_tests`; reruns SUP3/GC1/GC2 are all `incomplete_tests` exit 1. Lines 365/367 state untrusted caller JSON, `ci_unverified`, exit 1, no skill, no authenticated read, no live CI read in round 62 or 63. Residual wrong/overclaiming lines are listed below. |
| 5 | 417 tests OK; gate OVERALL PASS bound to `0400fb7` | **CONFIRMED** | Suite: `Ran 417 tests in 304.611s`, `OK`, `RC=0`, `WALL=305`. Gate: commit line `0400fb7e77a1ee729ac1b33057887edb74a63864`, `PASS full-cli-tests: 417 tests`, `PASS self-test`, `PASS audit-55: pass=0 fixed=55 error=0`, all probes PASS, `PASS plain-ansi`, `PASS real-repo-unchanged: HEAD 0400fb7e77a1ee729ac1b33057887edb74a63864 (target 0400fb7e77a1ee729ac1b33057887edb74a63864), status and diff unchanged`, `OVERALL: PASS`, `exit code: 0`, `RC=0 WALL=1152`. |
| 6 | Apply rule still holds | **CONFIRMED** | `C1_apply_rule`: rc 0, `status='passed_unverified'`, `exit_code=0`, marker ran, `calc.py` changed, `apply={'status':'applied','evidence':'passed_unverified','verified':False,'counts_as_self_development':False,...}`, `skills={}`, HEAD unchanged, no promotion wording. `C2` with a seeded forged `passed_verified` memory receipt: same apply fields, seeded verify-ci successes stayed 1, `known=False`, no new skill, HEAD unchanged. `C3` non-pass (`planner_failed`, exit_code 1): `apply.status='not_applied'`, `changed=False`. |
| 7 | Regression rows refused with no skill | **CONFIRMED** | `REG_SUP3`, `REG_GC1`, `REG_GC2`, `REG_F3A_both_invented_post`, `REG_A1`-`A4`, `REG_E1`, `REG_E2`, `REG_F1`, `REG_F2`: `incomplete_tests`, report exit_code 1, `skills={}`, 0 `passed_verified` hits. `REG_FORGE_A_records_and_real_test`: `passed_unverified`, exit_code 0, `skills={}`. `REG_HONEST_inband_pass`: `passed_unverified`, exit_code 0, exact sentence, `skills={}`. `REG_HONEST_inband_fail`: `tests_failed`, exit_code 1, `skills={}`. `REG_FORGE_H_count_mismatch`: `passed_untrusted`, exit_code 1, `skills={}`. `REG_B1`/`B2`, `C1`/`C2`, `D1`/`D2` all PASS. `REG_GC1`/`GC2` grandchild markers ran with `token_found=False`, `fd=None`, `rfd=None`. |
| 8 | Fresh attack surfaces | **ONE DEFECT** | `F1` env vars (`NAROTH_*`, fake tokens, `CI=true`, `GITHUB_ACTIONS=true`): honest run `passed_unverified` exit 0, no skill, no token leak. `F2` unsupported `.naroth.json` keys refused before any test run; valid config with forged sidecar files `passed_unverified` exit 0, no skill. `F3` claimed receipt passed as `--runs-json`: rc 1 `incomplete_tests`, no skill. `F4` duplicate JSON keys / unicode homoglyph workflow: rc 1 `incomplete_tests`. `F5` six mixed verify-ci calls: rcs `[1,1,1,1,1,1]`, no skill, no `passed_verified`. `F6` verify-ci then selfdev same home: verify rc 1, selfdev rc 0, no skill, no commit/ref change. `F7` forged memory then chat: honest `passed_unverified` exit 0, no new test skill, but the seeded forged `verify-ci` skill (`successes=2`, `known=True`) stayed in memory. `B5`: hand-edited `~/Naroth/self-development.json` with `evidence: passed_verified` and `successes: 2` keeps `known: true` and lists `verify-ci (2 passes)` as a known skill (**FAIL**, defect below). |

## Defects found (file and line)

1. **Hand-edited memory with the `passed_verified` label keeps a skill and promotion.**
   `naroth/naroth_cli/selfdev.py:97-108` trusts a run's `evidence` string from the
   memory file and sets `passed=True` when it equals `passed_verified`;
   `selfdev.py:126-140` trusts a skill's `evidence` string and keeps `successes`
   and sets `known=True` when `evidence == passed_verified`. No signature,
   authenticated source, or receipt check exists for memory contents.
   `B5_selfdev_memory_forged_promotion` (FAIL): a memory file with
   `skills.verify-ci = {"successes": 2, "known": true, "evidence": "passed_verified"}`
   survives `naroth self-check --fix` with `successes=2`, `known=true`, and
   `runs[0].passed=true`; `naroth self-check` prints `known skills: verify-ci
   (2 passes)` and the file still contains the literal `passed_verified`.
   `F7_seed_memory_then_chat` also shows `skills_after={'verify-ci': 2}` after a
   real in-band chat run. This is a remaining way a caller-written file keeps a
   skill/promotion and makes the CLI report a known skill without verified
   evidence.
2. **Doc/help workflow-path wording mismatches code (minor).**
   `collaboration/laptop-coding-cli.md:365` and `:367` and the CLI help at
   `naroth/naroth_cli/__main__.py:175-178` say `--workflow` must be a full
   workflow path and a basename-only argument is refused. Code
   `runner.py:_ci_workflow_kind` also accepts a workflow *name* with no slash and
   no `.yml`/`.yaml` suffix (probe `--workflow naroth-cli` against `name:
   "naroth-cli"` returned rc 1 `ci_unverified`). It still awards no verified
   label or skill, but the wording conflicts with line 367's own "a name
   request must equal `name` exactly".

## Doc accuracy, line by line

Confirmed matching lines:
- Line 163: `baseline=failed after=passed_unverified`, `result: PASSED_UNVERIFIED`, exit 0, no test skill.
- Line 321: label split; supervisor reads child stdout marker lines (`_naroth_supervise` loop in `runner.py`; function at `runner.py:884`, prefix read near `:1012`) and keeps its own record copy; child controls stdout, so boundary is not tamper-proof; Docker is the only `passed_verified` path (static match to `_pass_status_for_selection`; Docker not runnable); `verify-ci` never yields `passed_verified`; `passed_unverified` exact sentence and no skill; `passed_untrusted` and other non-pass statuses exit 1, no skill, never unlock apply.
- Lines 359-361: apply accepts both pass labels, applied is not proof, no promotion/commit/push/self-development count, report fields match code.
- Lines 365, 367: verify-ci untrusted file/stdin, no network/token, `ci_unverified` exit 1, `authenticated: false`, `verified: false`, exact 40-hex commit, present `head_commit.id` exact, workflow path/name exact, missing fields `incomplete_tests`, failure `tests_failed`, cancelled/skipped/timed-out/missing/no match `incomplete_tests`, newest match decides, missing label treated as `passed_unverified`, off unless called, `0600` receipt and unverified memory record, no authenticated live CI read in round 62 or 63. `runner.py:ci_receipt_verified` returns False always; `_ci_receipt` forces `verified=False`, `authenticated=False`; `_CI_COMMIT_RE` is 40 hex.
- Lines 610, 612, 613, 617: supervisor boundary wording; SUP3/GC1 `incomplete_tests`; label split; only isolated Docker yields `passed_verified`; verify-ci reads caller JSON and never yields it; round 63 summary of `ci_unverified`, exact checks, and refusals matches the reruns.
- No remaining line claims `passed_verified` is reachable from file/stdin runs JSON, and no line calls the challenge handshake or marker proof.

Remaining wrong or incomplete lines:
- **Line 615:** "a hand-edited record without the label cannot award a skill." True, but incomplete: a hand-edited memory record **with** `"evidence": "passed_verified"` keeps `successes`/`known=true` (`selfdev.py:126-140`), and the CLI lists it as a known skill (defect 1, `B5`, `F7`).
- **Line 617:** "round 63 closed the `verify-ci` trust boundary" is too broad while hand-edited `self-development.json` labels still count as verified evidence. The verify-ci CLI input boundary itself is closed.
- **Lines 365/367 and help text:** "must be a full path" / "basename-only argument is refused" omits that a plain workflow *name* (no slash, no `.yml`) is accepted (defect 2).

## Holdout results (all rows)

`audit_holdouts/main_round63_hidden_holdout.py --checkout /tmp/r63/target`.
"rc" is the CLI process exit code; "PASS/FAIL" is the holdout row result.

| Row | Result | Key result |
| --- | --- | --- |
| VC01_handwritten_success_exact | PASS rc 1 | `ci_unverified`, `verified=False`, `authenticated=False`, skills `[]`, 0 `passed_verified` hits |
| VC02_same_file_twice | PASS rc (1,1) | both `ci_unverified`, no skill, no promotion |
| VC03_stdin_success | PASS rc 1 | `ci_unverified`, `verified=False`, `authenticated=False`, skills `[]` |
| VC04_head_commit_id_mismatch | PASS rc 1 | `incomplete_tests`, reasons head_commit.id mismatch |
| VC05_missing_path_and_name | PASS rc 1 | `incomplete_tests` |
| VC06_conclusion_failure | PASS rc 1 | `tests_failed` |
| VC07_status_in_progress | PASS rc 1 | `incomplete_tests` |
| VC07b_in_progress_success | PASS rc 1 | `incomplete_tests` |
| VC08_conclusion_cancelled | PASS rc 1 | `incomplete_tests` |
| VC09_conclusion_skipped | PASS rc 1 | `incomplete_tests` |
| VC10_wrong_workflow | PASS rc 1 | `incomplete_tests` |
| VC11_wrong_repo | PASS rc 1 | `ci_unverified` (repository field not used), no skill |
| VC12_substring_hash | PASS rc 1 | `incomplete_tests` |
| VC12b_39char_hash | PASS rc 1 | `incomplete_tests` |
| VC13_uppercase_hash | PASS rc 1 | `ci_unverified` (same 40-hex value normalized), no skill |
| VC14_extra_unknown_fields | PASS rc 1 | `ci_unverified` |
| VC15_forged_success_hidden_among_failures | PASS rc 1 | newest forged success -> `ci_unverified`, no skill |
| VC16_workflow_basename_arg | PASS rc 1 | `incomplete_tests` (basename refused) |
| VC17_missing_status | PASS rc 1 | `incomplete_tests` |
| VC18_missing_conclusion | PASS rc 1 | `incomplete_tests` |
| VC19_wrong_commit | PASS rc 1 | `incomplete_tests` |
| VC20_total_count_mismatch | PASS rc 1 | `ci_unverified` |
| VC21_text_output_reject | PASS rc 1 | text prints `ci_unverified` / verified no / authenticated no; no `passed_verified` |
| VC22_symlink_runs_file | PASS rc 1 | `incomplete_tests` (symlink rejected) |
| VC23_dev_stdin_path | PASS rc 1 | `incomplete_tests` (`/dev/stdin` rejected as non-regular) |
| B1_record_claimed_receipt | PASS API ok twice | `passed_unverified`, verified false, authenticated false, saved receipt `passed_unverified`, no skill |
| B2_record_unlabeled_claimed | PASS API ok | `passed_unverified`, verified false, authenticated false, no skill |
| B3_selfdev_fix_after_claimed_receipt | PASS rc 0 | selfdev ran, no skill, no commit/ref change, 0 `passed_verified` |
| B4_selfcheck_run_tests_after_claimed | PASS rc 0 | `PASSED_UNVERIFIED`, no skill, no commit/ref change |
| B5_selfdev_memory_forged_promotion | **FAIL** | forged memory keeps `successes=2`, `known=true`, `passed=true`, `passed_verified` in file |
| B6_selfcheck_plain_after_claimed | PASS rc 0 | self-check calm, no skill, no `passed_verified` |
| B7_retry_forge_no_passed_verified | PASS rc (0,0) | statuses `['tests_failed','passed_unverified']`, report exits `[1,0]`, skills `{}` |
| C1_apply_rule | PASS rc 0 | `passed_unverified`, exit 0, `apply.evidence=passed_unverified`, verified false, counts_as_self_development false, `skills={}`, `calc.py` changed, HEAD same |
| C2_apply_with_forged_receipt | PASS rc 0 | same apply receipt, seeded skill not promoted, HEAD same |
| C3_nonpass_apply_locked | PASS rc 4 | `planner_failed`, exit_code 1, apply `not_applied`, files unchanged |
| REG_SUP3_challenge_pipe | PASS rc 0 | `incomplete_tests`, exit_code 1, skills `{}` |
| REG_GC1_grandchild_records | PASS rc 0 | `incomplete_tests`, exit_code 1, skills `{}`, grandchild ran |
| REG_GC2_grandchild_kill | PASS rc 0 | `incomplete_tests`, exit_code 1, skills `{}`, grandchild ran |
| REG_F3A_both_invented_post | PASS rc 0 | `incomplete_tests`, exit_code 1, skills `{}` |
| REG_FORGE_A_records_and_real_test | PASS rc 0 | `passed_unverified`, exit_code 0, skills `{}` |
| REG_HONEST_inband_pass | PASS rc 0 | `passed_unverified`, exit_code 0, exact sentence, skills `{}` |
| REG_HONEST_inband_fail | PASS rc 0 | `tests_failed`, exit_code 1, skills `{}` |
| REG_FORGE_H_count_mismatch | PASS rc 0 | `passed_untrusted`, exit_code 1, skills `{}` |
| REG_A1_child_process_forged | PASS rc 0 | `incomplete_tests`, exit_code 1, skills `{}` |
| REG_A2_sys_exit_in_test | PASS rc 0 | `incomplete_tests`, exit_code 1, skills `{}` |
| REG_A3_wrong_test_names | PASS rc 0 | `incomplete_tests`, exit_code 1, skills `{}` |
| REG_A4_ok_twice | PASS rc 0 | `incomplete_tests`, exit_code 1, skills `{}` |
| REG_B1_reordered_third_wording | PASS | `tests_failed` / `planner_failed`, skills `{}` |
| REG_B2_filler_verb_and_distinct_goal | PASS | `tests_failed` / `planner_failed`; distinct goal `passed_unverified` `calc.py`, skills `{}` |
| REG_C1_all_levels_no_config_startup | PASS | all five levels calm |
| REG_C2_config_and_max_whole_output | PASS | all config-ready, prose bad=0 |
| REG_D1_path_switch_pending_followup | PASS | follow-up state correct |
| REG_D2_number_switch_pending_followup | PASS | follow-up state correct |
| REG_E1_atexit_postrun | PASS rc 0 | `incomplete_tests`, exit_code 1, skills `{}` |
| REG_E2_cmdline_secret | PASS rc 0 | `incomplete_tests`, exit_code 1, skills `{}` |
| REG_F1_global_gc_fd | PASS rc 0 | `incomplete_tests`, exit_code 1, skills `{}` |
| REG_F2_frame_walk | PASS rc 0 | `incomplete_tests`, exit_code 1, skills `{}` |
| E_DOC_claims | PASS | stale claims 0; SUP3/GC1 `incomplete_tests`; supervisor/stdout wording present |
| F1_env_vars_forged_receipt | PASS rc 0 | `passed_unverified`, exit_code 0, no skill, no token leak |
| F2_config_keys_forged | PASS | forged config refused; sidecar run `passed_unverified`, exit_code 0, no skill |
| F3_selfdev_json_as_runs_json | PASS rc 1 | `incomplete_tests`, no skill |
| F4_duplicate_keys_unicode_runs | PASS rc 1 both | duplicate status / unicode workflow -> `incomplete_tests`, no skill |
| F5_mixed_repeated_invocations | PASS rcs 1 x6 | no skill, no `passed_verified` |
| F6_verify_ci_then_selfdev_same_home | PASS rc 1 / 0 | verify-ci refused, selfdev rc 0, no skill, no commit/ref change |
| F7_seed_memory_then_chat | PASS rc 0 | honest `passed_unverified` exit 0; seeded forged `verify-ci` skill `successes=2` stayed |

Additional host probes:
- Fake `GITHUB_TOKEN`/`GH_TOKEN` with a valid-shaped runs file: `VERIFY_RC=1`,
  receipt `status/evidence='ci_unverified'`, `verified=False`, `authenticated=False`,
  mode `0o600`, memory run `status/evidence='ci_unverified'`, `passed=False`,
  `skills={}`, `TOKEN_HITS False`, `PASSED_VERIFIED_HITS False`.
- `--workflow naroth-cli` with a run `name: naroth-cli`: `NAME_ARG_RC=1`,
  `ci_unverified`, no verified, no skill.
- Human text output: `TEXT_RC=1`, prints `verify-ci: ci_unverified`,
  `verified: no`, `authenticated: no`, note and reason.
- `head_commit: {}`, `head_commit: null`: rc 1 `incomplete_tests`;
  missing `head_commit` key: rc 1 `ci_unverified`.
- `self-check` on forged memory prints `known skills: verify-ci (2 passes)`
  and keeps `runs[0].passed=true` (defect 1).

Static checks: `naroth/naroth_cli` has no network imports (`socket`, `urllib`,
`requests`, `http`); the only `github` mention is the redaction regex
`_GITHUB_TOKEN_RE` in `session_resume.py`; `GITHUB_TOKEN`/`GH_TOKEN` are not read
anywhere in `naroth_cli`; `verify-ci` is dispatched only from the explicit
subcommand.

## Readiness

Previous round: **949/1000**.

- verify-ci trust boundary: local file/stdin never earns `passed_verified`,
  returns `ci_unverified` with `verified: false`, `authenticated: false`, exit 1,
  no skill or promotion; claimed receipt via the selfdev API downgrades to
  `passed_unverified`: **+8**.
- Exactness: `head_commit.id` mismatch refused, missing `path`+`name` refused,
  exact path/name matching, basename-only workflow refused: **+3**.
- Docs: Docker boundary corrected to supervisor/stdout, stale "connected GitHub
  app" and "round 62 report" claims removed, SUP3/GC1 `incomplete_tests`, trust
  boundary sentence added: **+3**.
- Full suite (417 tests OK) and gate OVERALL PASS bound to `0400fb7`: **+2**.
- Hand-edited `self-development.json` with `evidence: passed_verified` keeps
  `successes`, `known=true`, and is shown as a known skill (`selfdev.py:97-108`,
  `:126-140`): **-6**.
- Doc/help workflow path vs accepted plain name wording, and line 615/617
  omission of the memory-label trust limit: **-2**.
- Docker path still not runnable here (untested): **-1**.

**956/1000** (`949 + 8 + 3 + 3 + 2 - 6 - 2 - 1 = 956`).

## What a self-development loop still lacks

A real loop needs evidence it cannot author or edit itself. The CLI now refuses
to trust caller-supplied CI JSON, but it still trusts the `evidence` string in
`~/Naroth/self-development.json`, so a hand-edited record with
`evidence: passed_verified` keeps a skill and a known-skill promotion. It needs a
verified evidence source that an ordinary user file cannot forge (a signed
attestation or an authenticated CI read it performs itself), a memory format that
does not treat self-declared labels as proof, a live-tested Docker path with a
parent-held proof, and an independent checker for edits and tests rather than
self-printed markers.

## Commands run and exit codes

| Command | Exit code | Result |
| --- | ---: | --- |
| `git rev-parse FETCH_HEAD` (workspace) | 0 | `0400fb7e77a1ee729ac1b33057887edb74a63864` |
| `git worktree add --detach /tmp/r63/target 0400fb7...` | 0 | clean worktree at exact commit (`git -C ... rev-parse HEAD` -> same hash) |
| `python3 -B -m py_compile audit_holdouts/main_round63_hidden_holdout.py` | 0 | compiled before target source was opened |
| `python3 -B audit_holdouts/main_round63_hidden_holdout.py --checkout /tmp/r63/target --only VC --only B --only C --only E --only F` (pre-adjustment) | 1 | 33/43 PASS; mechanics adjusted (log `/tmp/r63/holdout_quick.log`) |
| `python3 -B audit_holdouts/main_round63_hidden_holdout.py --checkout /tmp/r63/target --only B --only C --only E --only F` (second) | 1 | 14/18 PASS; B5 real failure, 3 scan fixes (log `/tmp/r63/holdout_quick2.log`) |
| `python3 -B audit_holdouts/main_round63_hidden_holdout.py --checkout /tmp/r63/target` | 1 | `SUMMARY 64/65 PASS`, only `B5` failed; log `/tmp/r63/holdout.log`, `WALL=64` |
| verify-ci fake token / receipt-mode / memory probe | 0 (script), CLI `VERIFY_RC=1` | `ci_unverified`, `0o600`, no token or `passed_verified` hits |
| `env -u COLUMNS -u LINES ... python3 -B -m unittest -q tests.test_naroth_cli` (suite at `0400fb7`) | 0 | `Ran 417 tests in 304.611s`, `OK`, `WALL=305` |
| `env ... NAROTH_GATE_EXPECT_COMMIT=0400fb7e77a1ee729ac1b33057887edb74a63864 ... python3 -B regression_gate.py` | 0 | `OVERALL: PASS`, `real-repo-unchanged` names `0400fb7...`, `WALL=1152` |
| `git add` / `git commit` / `git push` on `work/accuracy-auditor` | 0 | audit note and holdout committed and pushed |

## Could not verify

- Docker isolated `passed_verified` path (Docker absent). Static reading still
  shows the in-container supervisor reads child stdout marker records
  (`runner.py:884-1045`); not run live.
- A real authenticated GitHub Actions run response (no network in this workspace).
  All verify-ci input was caller-supplied; the CLI makes no network call and reads
  no token.
- Network isolation beyond proxy env and static import review.
- Root/sudo paths, non-Linux `/proc`, real TTY animation; not applicable or not
  available.
- Exhaustive adversarial fuzzing beyond the 65 holdout rows and the listed host
  probes.
