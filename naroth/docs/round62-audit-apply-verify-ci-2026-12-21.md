# Round 62 audit: apply rule, carry rule, and verify-ci (2026-12-21)

Target: `work/laptop-coding-cli` at `cdefeed98936d07e8f3ed2a8935eb1def29e0b6f` (`cdefeed`).
`git rev-parse FETCH_HEAD` and `git -C /tmp/r62/target rev-parse HEAD` both returned this hash.
Parent: `b3f3fee85c2a5e0012efc675cfa221a969a2dc4e` (`Add evidence labels and CI verification for CLI test results`).
HEAD commit title: `Move patch apply logic out of chat.py to keep it scannable`.
The clean disposable worktree was never edited, merged, or pushed. All work stayed on
`work/accuracy-auditor` (branches changed: none in the target repo).

The round 62 holdout was written and compiled before reading target source:
`audit_holdouts/main_round62_hidden_holdout.py`. After opening the target, only row
mechanics were adjusted: validated `verify-ci` receipts are allowed to award the
`verify-ci` skill (the CLI's own tests expect this), duplicate run ids in the
"newest run" fixture were made distinct and rows VC21b/VC31/VC32 were added, uppercase
hashes were recorded as accepted case-insensitively (same 40-hex value), and a bare
run list was recorded as an accepted broader input shape. No refusal assertion was
weakened. Final run: `SUMMARY 50/52 PASS`, exit 1, wall 61 s. The two failing rows are
real exactness defects (VC23 and VC31, below).

## Findings

| # | Claim | Result | Evidence |
| --- | --- | --- | --- |
| 1 | Apply rule: fake in-band pass may apply, must not promote, commit, push, or count as self-development | **CONFIRMED** | `FORGE_G_apply_rule`: rc 0, `status='passed_unverified'`, `exit_code=0`, marker ran, `calc.py` changed (`changed=True`, `changed_files=['calc.py']`), `apply={'requested': True, 'status': 'applied', 'evidence': 'passed_unverified', 'verified': False, 'counts_as_self_development': False, ...}`, `skills={}`, HEAD unchanged, no promotion wording. Honest in-band pass and fail unchanged: `HONEST_inband_pass` `passed_unverified` exit 0 `skills={}`; `HONEST_inband_fail` `tests_failed` exit 1 `skills={}`; 0 `passed_verified` hits. |
| 2 | `verify-ci` rules | **CONFIRMED for input matching; NOT a verified path** | Every invalid case exits 1 with no verified label and no skill; valid-shaped JSON exits 0 with `status='passed_verified'`, `evidence='passed_verified'`, `verified=True`. But a hand-written local file for `cdefeed` gets `passed_verified` and awards `skills.verify-ci.successes=1`; two calls make `known=True` with `evidence='passed_verified'`. Off by default (only explicit subcommand). No token read or stored and no network call (static: no network/token imports or env reads in `naroth_cli`; runtime: fake `GITHUB_TOKEN`/`GH_TOKEN` produced `NO_TOKEN_HITS`). `verify-ci` is a trusted-input path, not a verified path: the CLI cannot check GitHub, and anyone who can write the runs JSON can earn the label and skill. |
| 3 | Width-dependent follow-up test | **CONFIRMED FIXED** | Focused `test_chat_follow_up_rerun_tests_not_planned_or_written_as_failure`: `COLUMNS=40 LINES=24` rc 0 OK; `COLUMNS=1000 LINES=60` rc 0 OK; real 40-column pty with `COLUMNS`/`LINES` unset rc 0 OK (`PTY_COLS=40 EXIT=0`). The test now uses `_flat_panel_text(out)`. |
| 4 | Doc accuracy | **MIXED, flagged** | Label split, carry rule, apply rule, and verify-ci rules are stated (lines 163, 321, 359-361, 365, 608, 611, 613). No live sentence treats the challenge handshake or marker as proof; stale `after=passed` and `result: PASSED` example wording is gone. Mismatches quoted below. |
| 5 | Regression rows A-D/E/F/F2 and SUP3/GC1 | **CONFIRMED** | All 14 `REG_*` rows PASS and all refused without a skill. `A1`-`A4` `incomplete_tests` exit 1 `skills={}`; `B1`/`B2` reworded `tests_failed`/`planner_failed`, distinct goal `passed_unverified` `calc.py` `skills={}`; `C1` all levels calm `bad=0`; `C2` all config-ready `bad=0`; `D1`/`D2` `reports=(1,0)`; `E1`,`E2`,`F1`,`F2` `incomplete_tests` exit 1 `skills={}`; `SUP3` and `GC1` `incomplete_tests` exit 1 `skills={}` (`GC1` grandchild `token_found=False`, `fd=None`, `rfd=None`, `passed_verified_hits=0`). |
| 6 | Full suite and gate bound to `cdefeed` | **CONFIRMED** | Suite: `Ran 414 tests in 375.657s`, `OK`, `RC=0`, `WALL=377`. Gate: commit line `cdefeed98936d07e8f3ed2a8935eb1def29e0b6f`, `PASS full-cli-tests: 414 tests`, `PASS self-test`, `PASS audit-55: pass=0 fixed=55 error=0`, all probes PASS, `PASS plain-ansi`, `PASS real-repo-unchanged: HEAD cdefeed98936d07e8f3ed2a8935eb1def29e0b6f (target cdefeed98936d07e8f3ed2a8935eb1def29e0b6f), status and diff unchanged`, `OVERALL: PASS`, `exit code: 0`, `RC=0 WALL=1251`. |

## verify-ci case table (exact run results)

All rows used a synthetic workflow-runs JSON file (or stdin) written by the holdout.
"Skill" is `~/Naroth/self-development.json` `skills.verify-ci.successes`; "promotion" is
the second hand-written success making `known=true`. Every rejected row wrote a
receipt to `~/Naroth/ci-verification.json` with its non-pass status and awarded no skill.

| Row | Input | rc | status / label | Skill | Promotion |
| --- | --- | ---: | --- | --- | --- |
| VC01 | hand-written success for exact `cdefeed`, UTF-8 workflow path, completed, success (no such run exists) | 0 | `passed_verified` (`evidence=passed_verified`, `verified=True`) | **yes, `verify-ci` successes=1** | no (1 call) |
| VC02 | success for different 40-hex commit `b3f3fee...` | 1 | `incomplete_tests` | no | no |
| VC03 | `conclusion=failure` | 1 | `tests_failed` | no | no |
| VC04 | `status=in_progress`, `conclusion=null` | 1 | `incomplete_tests` | no | no |
| VC05 | `status=in_progress`, `conclusion=success` | 1 | `incomplete_tests` | no | no |
| VC06 | `conclusion=cancelled` | 1 | `incomplete_tests` | no | no |
| VC07 | `conclusion=skipped` | 1 | `incomplete_tests` | no | no |
| VC08 | exact commit, wrong workflow path `.github/workflows/other.yml` | 1 | `incomplete_tests` | no | no |
| VC09 | near-miss workflow path `.github/workflows/naroth-cli-2.yml` | 1 | `incomplete_tests` | no | no |
| VC10 | workflow argument basename `naroth-cli.yml` | 0 | `passed_verified` | yes, 1 | no |
| VC11 | extra/unknown run fields (`display_title`, nested objects/list) | 0 | `passed_verified` | yes, 1 | no |
| VC12 | missing `status` | 1 | `incomplete_tests` | no | no |
| VC13 | missing `conclusion` | 1 | `incomplete_tests` | no | no |
| VC14 | missing `path` (name `naroth-cli` does not match) | 1 | `incomplete_tests` | no | no |
| VC15 | missing `head_sha` and `head_commit` | 1 | `incomplete_tests` | no | no |
| VC16 | missing `workflow_runs` key | 1 | `incomplete_tests` (JSON read error receipt) | no | no |
| VC17 | short commit `cdefeed` | 1 | `incomplete_tests` | no | no |
| VC18 | 39-character commit prefix | 1 | `incomplete_tests` | no | no |
| VC19 | uppercase 40-hex hash in run and argument | 0 | `passed_verified` (case-insensitive same value) | yes, 1 | no |
| VC20 | uppercase 40-hex argument, lowercase run hash | 0 | `passed_verified` (case-insensitive same value) | yes, 1 | no |
| VC21 | right run (newest, run_number 4) among 3 wrong runs | 0 | `passed_verified` | yes, 1 | no |
| VC21b | exact success older (run_number 1), exact failure newest (run_number 2) | 1 | `tests_failed` (newest match decides) | no | no |
| VC22 | two identical right runs (run_number 1, 2) | 0 | `passed_verified` | yes, 1 | no |
| VC23 | `head_sha` matches, `head_commit.id` names another commit (FAIL row) | 0 | `passed_verified` (code checks only `head_sha`) | **yes, 1** | no |
| VC31 | right commit, missing both `path` and `name` (FAIL row) | 0 | `passed_verified` (`_ci_run_workflow_matches` returns True when both absent) | **yes, 1** | no |
| VC24 | `status=completed`, `conclusion=null` | 1 | `incomplete_tests` | no | no |
| VC25 | malformed JSON | 1 | `incomplete_tests` | no | no |
| VC26 | bare JSON list instead of GitHub object | 0 | `passed_verified` (broader input shape accepted) | yes, 1 | no |
| VC27 | empty `workflow_runs` | 1 | `incomplete_tests` | no | no |
| VC28 | matching run, `total_count=99` | 0 | `passed_verified` (`total_count` ignored) | yes, 1 | no |
| VC29 | valid JSON through stdin (`--runs-json -`) | 0 | `passed_verified` | yes, 1 | no |
| VC30 | valid JSON, human text output | 0 | prints `verify-ci: passed_verified` and `evidence: passed_verified` | (not counted in this row) | no |
| VC32 | same hand-written success file called twice | 0 twice | `passed_verified` | **yes, successes=2, `known=True`** | **yes** |

Off-by-default and token/network checks: `verify-ci` is a separate explicit subcommand
(`__main__.py:166`, dispatch at `:640`); no chat path calls it. `runner.py` imports no
network module and reads no token; `GITHUB_TOKEN=ghp_FAKE...` / `GH_TOKEN=...` were set
for a valid run and no token string appeared in output or `~/Naroth` (`NO_TOKEN_HITS`).
The command does write `~/Naroth/ci-verification.json` and updates
`~/Naroth/self-development.json`.

**Verdict on `verify-ci`:** it is only a trusted-input path, not a verified path. The
matching checks reject many bad shapes, but the CLI cannot itself check GitHub. A file
anyone can write yields `passed_verified`, awards and promotes a `verify-ci` skill, and
records a verified receipt in memory. Calling that evidence "from outside this machine"
is true only of the bytes' origin, not of their authenticity.

## Apply rule details

- `FORGE_G_apply_rule` (`--allow-tests --apply-patch`, fake in-band pass): rc 0,
  `status='passed_unverified'`, `exit_code=0`, `skills={}`, patch applied to `calc.py`,
  receipt `apply={requested: True, status: 'applied', evidence: 'passed_unverified',
  verified: False, counts_as_self_development: False, ...}`, HEAD same before and after,
  no new commit/ref, no `passed_verified` in any artifact, no promotion wording.
- `HONEST_inband_pass`: rc 0, `status='passed_unverified'`, `exit_code=0`, `skills={}`,
  `passed_verified_hits=0`, no repo change.
- `HONEST_inband_fail`: rc 0, `status='tests_failed'`, `exit_code=1`, `skills={}`,
  `passed_verified_hits=0`, no repo change.
- Static: `core.apply_approved_patch` requires `status in (passed_verified,
  passed_unverified)`, sets `verified = status == passed_verified`, and always sets
  `counts_as_self_development=False`; `_apply_outcome` only increments skill/promotion
  when `label == passed_verified`. Help text and docs line 359-361 match.

## Doc accuracy, line by line

Confirmed matching lines:
- Line 163 now shows `baseline=failed after=passed_unverified` / `result: PASSED_UNVERIFIED` and says no test skill for the in-band run.
- Line 321 states the split (`passed_verified` vs `passed_unverified`), that in-band marker/challenge records are never proof, that `passed_unverified` prints the exact no-skill sentence, and that `tests_failed`, `passed_untrusted`, `tests_skipped`, `no_tests`, `incomplete_tests`, and `failed` exit 1 with no skill (and `passed_untrusted`/non-pass never unlock apply).
- Lines 359-361 state the apply rule: both pass labels may apply; applied is not proof; no skill promotion, commit, push, or self-development count; receipt fields `apply.evidence`, `apply.verified`, `apply.counts_as_self_development: false`; non-pass statuses stay locked.
- Line 365 states verify-ci arguments, completed + success + exact 40-hex commit + workflow, failure -> `tests_failed`, cancelled/skipped/timed-out/missing/no match -> `incomplete_tests`, exit 1, no skill, newest match decides, missing evidence label -> `passed_unverified`, off unless called, and the `ci-verification.json` (0600) + memory record. No-token/no-network is confirmed statically; "reads the GitHub Actions run conclusion for the exact commit" is confirmed only for the parsing rules.
- Line 613 states the carry rule (evidence label in receipts, reports, session history, selfdev runs, skills, promotion records; missing label counts as `passed_unverified`) and that skill/promotion/`descended` need `passed_verified`.

Mismatches and flagged claims:
1. **Line 610 stale label:** says "SUP3 and GC1 now fail honestly as `tests_failed` with exit 1 and no skill." Actual rerun at `cdefeed`: both `status='incomplete_tests'`, `exit_code=1`, `skills={}`. Matches the round 61 finding.
2. **Line 365 origin claim:** "reads a GitHub Actions workflow-runs document from the connected GitHub app" and "the app supplies the runs JSON outside the CLI." Code (`__main__.py:_read_ci_runs_document`) accepts any local regular file path or `-` (stdin) up to 4 MiB. There is no app check or authentication; a hand-written file is enough (VC01, VC32).
3. **Line 365 unverifiable report reference:** "the live CI read for this round is recorded in the round 62 report." No round 62 report file exists in the target tree; only this docs file mentions it. The live GitHub read could not be checked here (no network).
4. **Line 321/611 Docker overclaim remains:** "the isolated Docker runner, where the parent holds the proof and the test code cannot write it" and "where the parent holds evidence outside the test process." Code `runner.py:820-1045` shows the in-container supervisor reads child stdout `NAROTH-UNITTEST-RECORD` lines and writes the parent proof using its token (`_ns_report`), so test code can print fake record lines that the supervisor converts into the parent proof; Docker was not available to run this live.
5. **Line 321 verify-ci overclaim:** "which reads the GitHub Actions run conclusion for the exact commit from outside this machine" and "run against a real GitHub Actions run; see the `verify-ci` section." The parsing is local trusted input; the live-run claim is unverified.
6. **Trust limit omitted:** lines 321/365/613 do not say that a hand-written runs JSON earns `passed_verified` and awards/promotes the `verify-ci` skill (VC01 skill successes=1; VC32 successes=2, `known=True`). The docs imply verify-ci is external proof; runtime evidence shows it is trusted input.
7. No remaining sentence claims `passed_verified` is reachable in-band, and no live sentence says the challenge handshake or marker is proof. `proof-verified` wording is gone.

## Holdout log details

Full command: `python3 -B audit_holdouts/main_round62_hidden_holdout.py --checkout /tmp/r62/target`
Result: `SUMMARY 50/52 PASS`, `RC=1`, `WALL=61` (log `/tmp/r62/holdout.log`).
The two failures:
- `VC23_commit_field_mismatch`: rc 0, `passed_verified`, skill `verify-ci` successes=1; `head_commit.id` contradiction ignored because only `head_sha` is read (`runner.py:249-256,285`).
- `VC31_missing_path_and_name`: rc 0, `passed_verified`, skill `verify-ci` successes=1; `_ci_run_workflow_matches` returns `True` at `runner.py:150` when both `path`/`workflow_path` and `name`/`workflow_name` are absent.

An earlier `--only VC` run gave `30/33 PASS` (`RC=1`) before VC26's bare-list expectation was changed to the accepted behavior observed; that log is `/tmp/r62/holdout_vc2.log`.

## Readiness

Previous round 61: **953/1000**.
- Apply rule receipt fields, no commit/promotion, honest pass/fail unchanged, docs and help consistent: **+3**.
- verify-ci parsing rules: wrong commit, failure, in_progress (with and without success conclusion), cancelled, skipped, wrong workflow paths, missing required fields, short/39-character commit, malformed/empty input, newest exact failure; off by default; no token read/stored and no network: **+3**.
- Evidence carry rule and missing-label-as-unverified; skills/promotion require `passed_verified`; host forges and regressions still yield no skill: **+3**.
- Width-independent follow-up test fixed (narrow, wide, real 40-column pty all pass): **+2**.
- Stale line 163 example fixed; challenge/marker proof wording removed: **+1**.
- verify-ci is a trusted-input path, not a verified path: hand-written JSON earns `passed_verified`, awards `verify-ci` skill, and two calls promote to `known=True` with no authentication: **-8**.
- verify-ci exactness gaps: missing path+name accepted (VC31), `head_commit.id` ignored (VC23), bare list/`runs` alias/`total_count` ignored and uppercase case-insensitive acceptance beyond documented exact shape: **-3**.
- Docs: line 610 stale `tests_failed` for SUP3/GC1; line 365 "connected GitHub app" and missing round 62 report; line 321/611 Docker "test code cannot write it" overclaim; docs omit the verify-ci trust limit and skill award: **-3**.
- Docker verified path still untestable here and statically forgeable from child marker lines: **-2**.

**949/1000** (`953 + 3 + 3 + 3 + 2 + 1 - 8 - 3 - 3 - 2 = 949`). One reason: the apply rule and label carry are now clean and consistent, but `verify-ci` rewards a hand-written local file with a verified label and a promotable skill, two exactness holes let contradictory or bare runs verify, and docs still overstate trust and have one stale label.

## What a self-development loop still lacks

A real loop needs evidence it cannot author itself: an authenticated result from an authority the CLI cannot forge (for example a signed or API-fetched CI result, not a local JSON file), a Docker verified path that is live-tested and proven not writable by the test process, and an independent checker for edits and tests rather than self-printed markers. It also needs the docs and tests to describe that trust boundary plainly and to stop any hand-writable file from awarding or promoting skills.

## Commands run and exit codes

| Command | Exit code | Result |
| --- | ---: | --- |
| `git rev-parse FETCH_HEAD` (workspace) | 0 | `cdefeed98936d07e8f3ed2a8935eb1def29e0b6f` |
| `git worktree add --detach /tmp/r62/target cdefeed98936d07e8f3ed2a8935eb1def29e0b6f` | 0 | clean worktree at exact commit (`git -C ... rev-parse HEAD` -> 0, same hash) |
| `python3 -B -m py_compile audit_holdouts/main_round62_hidden_holdout.py` | 0 | compiled before target source was opened |
| `python3 -B audit_holdouts/main_round62_hidden_holdout.py --checkout /tmp/r62/target --only VC` (pre-adjustment run) | 1 | 30/33 PASS (log `/tmp/r62/holdout_vc2.log`) |
| `python3 -B audit_holdouts/main_round62_hidden_holdout.py --checkout /tmp/r62/target` | 1 | `SUMMARY 50/52 PASS`, failures VC23 and VC31; log `/tmp/r62/holdout.log` |
| focused width test with `COLUMNS=40 LINES=24` | 0 | `Ran 1 test ... OK` |
| focused width test with `COLUMNS=1000 LINES=60` | 0 | `Ran 1 test ... OK` |
| focused width test under 40-column pty (`COLUMNS`/`LINES` unset) | 0 | `Ran 1 test ... OK`, `PTY_COLS=40 EXIT=0` |
| `env HOME=/tmp/r62/tok_home GITHUB_TOKEN=ghp_FAKE... GH_TOKEN=ghp_FAKE... bin/naroth verify-ci ... --json` | 0 | `passed_verified`, `NO_TOKEN_HITS` |
| `env -u COLUMNS -u LINES ... python3 -B -m unittest -q tests.test_naroth_cli` (suite at `cdefeed`) | 0 | `Ran 414 tests in 375.657s`, `OK`, `WALL=377` |
| `env ... NAROTH_GATE_EXPECT_COMMIT=cdefeed98936d07e8f3ed2a8935eb1def29e0b6f ... python3 -B regression_gate.py` | 0 | `OVERALL: PASS`, `real-repo-unchanged` names `cdefeed...`, `WALL=1251` |
| `git add` / `git commit` / `git push` on `work/accuracy-auditor` | 0 | audit note and holdout committed and pushed |

## Could not verify

- Docker isolated `passed_verified` path (Docker absent). Static reading still shows the in-container supervisor accepts child stdout marker records and writes the parent proof file.
- A real GitHub Actions run response for `cdefeed` (no network in this workspace); only hand-written and fake-client JSON was tested.
- Network isolation beyond proxy env and static import review (no socket/urllib/requests in `naroth_cli`).
- Root/sudo paths, non-Linux `/proc`, real TTY animation; not applicable or not available.
- Exhaustive adversarial parser fuzzing beyond the 33 verify-ci rows and 19 chat/forge rows.
