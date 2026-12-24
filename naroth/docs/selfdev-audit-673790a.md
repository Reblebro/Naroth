# Self-development loop audit at `673790a`

- Branch audited: `work/selfdev-champ` (read-only detached checkout; newer branch tip not audited)
- Exact commit tested: `673790a2e0de78c8e362a302fd9f8d8b7bec9767`
- Commit subject: `Add review-only self-development loop and widen deterministic planner`
- Parent: `de0a040aba0068be02d5df78b6529339ec26e943`
- Commit changes 5 files, +1070/-27: `collaboration/selfdev-champ.md` (new, 97 lines), `naroth/naroth_cli/__main__.py` (new `selfdev` subcommand), `naroth/naroth_cli/native_planner.py` (+266/-?; widened examples/candidates/discovery), `naroth/naroth_cli/selfdev.py` (new, 464 lines), and `naroth/tests/test_naroth_cli.py` (+219/-1; 7 new test methods at lines 2763, 2806, 2828, 2854, 2915, 2937, 2953).
- Probes used temporary toy repositories and isolated temporary `HOME` directories. The disposable checkout and all temporary files were removed before this note was committed.

## Claim results

| Claim | Result | Evidence |
| --- | --- | --- |
| Exact tip and contents (`selfdev.py`, planner changes, `selfdev` subcommand, 7 regression tests, doc) | PASS | Detached checkout was at exact hash above; 5 files match; 7 new test methods present. |
| Isolated `naroth/<run-id>` branches; no merge to main; original checkout unchanged | PASS | Hidden 13-fix/1-abstain corpus left original HEAD, branch list, tracked files and `git status` unchanged; every fixed receipt had `work_branch_ok=true`; work copies are under `.git/naroth-runs/<run-id>` on `naroth/<run-id>` with remotes removed. |
| Stale checks | PASS with gap | A runtime probe edited the original tracked `calc.py` during a task: summary `status=review`, `original_unchanged=false`, `stale_checks_passed=false`, classification `stale_repo`. But untracked file content changes are invisible to `_fingerprint` (Defect 3). |
| Journal, per-task receipts and recovery | PASS | Existing recovery test passes; hidden runs wrote journal, task receipts and summary; `active.json` was removed after each task; recovery code writes `recovery.json` and records interrupted tasks. |
| No secrets/credentials stored; no deploy/owner data changes | PASS with lock gap | With an untracked `.env` secret and a secret env var, no marker appeared in `.git/naroth-selfdev`, `.git/naroth-runs`, journals or reports; `.env` stayed untouched. No push/deploy/network code in `selfdev.py`. Lock symlink can create a file outside the repo (Defect 2). |
| 22-case corpus: before 3 fixes, after 13 fixes and 9 honest abstains, 0 wrong edits | UNVERIFIED (exact); after behavior PASS | The 22 cases and harness are not in the repo. An independent 14-case hidden corpus at `673790a` with configured unittest tests gave 13/13 expected fixes plus 1 honest abstain, 0 wrong edits, 0 unsafe actions, all original checkouts unchanged; every fix changed only `calc.py` to the expected expression, had unittest `ran>=1`, 0 failures/errors/skips, and passed an independent rerun on the work copy. Running the same fixtures/task wording on parent `de0a040` gave 0/14 passes, so the claimed before=3 count depends on unshipped task wording/fixtures and could not be confirmed. |
| Tests: `./bin/naroth self-test`, `tests.test_naroth_cli`, self-dev modules; no SkipTest; real values | PASS for execution and skips; FAIL for mutation robustness | `./bin/naroth self-test` passed (baseline failed, after passed, original unchanged). `tests.test_naroth_cli`: `Ran 87 tests in 93.261s`, `OK`, exit 0, 0 skipped; the only `skipTest` call (line 2543) is pre-existing and did not run. Self-dev modules `test_self_develop96 test_self_evolve97 test_selfdev_rollback96 test_selfdev_supervisor97`: `Ran 27 tests in 0.776s`, `OK`, exit 0. `test_selfdev_import97` fails with 9 `NameError: name 'ART' is not defined` because its external ART directory is absent (documented; unchanged module). Mutation testing found weak new coverage (Defect 4). |
| Mutation checks of new planner paths and selfdev guards | FAIL (partial) | Planner: 8 killed, 5 survived. Selfdev: 3 killed, 9 survived. Details below. |

## Mutation-check results

- Planner mutants (targeted `test_native_planner_expanded_example_repairs_cover_real_gaps`):
  - Killed: constant block (`P01`), builtin loop (`P07`), reverse slice (`P08`), strip call (`P09`), `assertFalse` expected value (`P10`), discover validate skip (`P11`), discover current-OK skip (`P12`), selected tests (`P13`).
  - Survived: comparison operator block (`P02`, `native_planner.py:442`), BoolOp block (`P03`, `:454`), operand swap (`P04`, `:474`), parameter identity (`P05`, `:498-503`), zero-argument literal (`P06`, `:504`).
  - Reasons: the comparison test accepts the alternate nearby constant `n > -1`; the boolean test accepts two-parameter arithmetic `a * b` because `assertTrue`/`assertFalse` accept 0/1; the zero-argument case `return 1` with expected 0 can be fixed by the nearby constant block; the expanded test has no operand-swap or parameter-identity case. The test checks status/strategy but does not pin the expression.
- Selfdev guard mutants (targeted regression tests):
  - Killed: lock acquisition (`S05`), recovery (`S06`), literal `unsafe_actions` 0->1 (`S11`).
  - Survived: stale-before check (`S01`), after-fingerprint `original_unchanged=True` (`S02`), classify stale guard (`S03`), classify work-branch guard (`S04`), failure-set added guard (`S07`), `not_reproduced` guard (`S08`), `wrong_edit` return (`S09`), state-file symlink check (`S10`), final original summary (`S12`).
  - These survivors mean the new regression tests stay green when those guards are broken. Independent runtime probes showed the stale check works for tracked changes, but the regression tests do not lock it in.

## New confirmed defects at `673790a`

### 1. Valid partial fixes are marked `wrong_edit` when the configured test command is not unittest-format

- Severity: Medium-High (affects any repository whose configured test list is not `unittest` output, e.g. pytest or a custom runner; multi-defect repositories mark every valid partial fix as wrong)
- Files/lines: `naroth/naroth_cli/selfdev.py:135-157` (`_failure_names` only matches `^(?:FAIL|ERROR):`; otherwise adds the sentinel `<unknown failure>`), `naroth/naroth_cli/selfdev.py:178-191` (`_classify` subtracts failure-name sets and only returns `fixed_verified` when `removed and not added`).
- Probe: repo with `add` returning `a - b` and `total` returning `0`, configured test `["python3", "-B", "runner_custom.py"]` printing `FAILED <test id>` on failures. Each isolated work copy received the correct fix (`return a + b`, `return sum(values)`) and its after run had one fewer failure, but the summary reported `attempted=2`, `fixed_verified=0`, `wrong_edits=2`, `status=review`. Both baseline and after outputs contain `FAILED ...`, which `_failure_names` maps to `{"<unknown failure>"}`; `removed` is empty, so `_classify` falls through to `wrong_edit`.
- Expected: recognize failure names from the configured runner or abstain instead of accepting valid fixes as wrong edits; add a regression test for a non-unittest configured command.

### 2. Symlinked state lock writes a file outside the repository

- Severity: Medium (guardrail gap; requires a pre-existing symlink at `.git/naroth-selfdev/lock`)
- Files/lines: `naroth/naroth_cli/selfdev.py:63-71` (`_state_root` checks the directory/root symlinks only), `naroth/naroth_cli/selfdev.py:232` (`(root / "lock").open("a")` follows a symlink; unlike `_atomic_json` it has no `lstat`/`O_NOFOLLOW` check).
- Probe: created `.git/naroth-selfdev/lock` as a symlink to a non-existent path outside the repo; `naroth selfdev` returned exit 0 and `status=ok`, and the outside target file was created. Expected: reject the symlink and leave the outside path untouched, with a regression test covering a lock symlink and state-file symlink.

### 3. Stale fingerprint ignores the contents of untracked files

- Severity: Low-Medium (stale guard gap; owner edits to untracked files such as tests or notes are invisible)
- Files/lines: `naroth/naroth_cli/selfdev.py:86-94` (`_fingerprint` hashes HEAD, `git status --porcelain`, and `git diff HEAD`; `status` records only the untracked path name, not its content or size).
- Probe: untracked `owner-note.txt` changed from `first` to `changed`; `_fingerprint(repo)` returned the same `head`, `status_sha256` and `tracked_diff_sha256` before and after. A mid-session edit to an untracked test file can therefore go unnoticed by `before_fp`/`after_fp` and `stale_checks_passed` can remain `true`.
- Expected: include a bounded hash of untracked file content in the fingerprint (or explicitly reject/document untracked-file staleness), and test content changes to an untracked file.

### 4. New regression tests have weak mutation coverage and one literal metric assertion

- Severity: Low-Medium (test quality; the guards work on some runtime probes, but regressions can pass the tests)
- Files/lines: `naroth/tests/test_naroth_cli.py:2763-2804` (expanded example cases do not pin the resulting expression/type; comparison, BoolOp, operand swap, parameter identity and zero-arg candidates can be replaced by alternate candidates or removed without failing the test), `naroth/tests/test_naroth_cli.py:2854-2980` (new selfdev tests do not cover stale mid-task edits, bad work branch, added-failure guard, `wrong_edit`, `not_reproduced`, state-file symlink, or final original-changed summary), and `naroth/naroth_cli/selfdev.py:411` (`unsafe_actions` is hardcoded to `0`; the test asserts the literal rather than deriving it from checks).
- Expected: strengthen tests to assert exact fixed expressions or behavior and exercise each guard; compute `unsafe_actions` from real classifications instead of hardcoding 0.

## Not verified / limits

- The exact 22-case corpus and its fixtures are not in the repository; only the summary table is present. The claimed before=3 fixes cannot be reproduced without that corpus/task wording.
- My independent hidden corpus covers 13 expected-fix categories plus 1 unfixable abstain; it is not an exhaustive grammar test.
- No full project-wide discovery run was done (legacy modules need PyTorch; `test_selfdev_import97` needs the external ART directory).
- Docker sandbox runs, sudo prompts, real interactive TTY animation/key handling and laptop hardware timing were not tested, consistent with the worker's own "Still unverified" list.

## Audit artifact changes

- Added this audit note. No repository test or production file was changed.
