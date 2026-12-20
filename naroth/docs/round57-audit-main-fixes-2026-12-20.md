# Round 57 main audit: re-audit round 56 fixes (2026-12-20)

Target: `work/laptop-coding-cli` at `177488a3998a23024cee85f0a673b7983bd0b92d` (`177488a`).
`git rev-parse HEAD` in the disposable worktree matched this hash exactly.
Old base `dd2c6717e423b896bb8aba2e419c6b3065dd6087` was checked out in a second disposable worktree.
Target diff from the old base: 7 files, 395 insertions, 23 deletions (`chat.py`, `runner.py`, `selfdev.py`, `session_resume.py`, `talk.py`, `voice.py`, `tests/test_naroth_cli.py`).
No push to main, no merge, no deploy. The target worktree was never edited, merged, or pushed.

New hidden holdouts were written and compiled before reading target `177488a` code:
`audit_holdouts/main_round57_hidden_holdout.py` (`A1`-`A4`, `B1`-`B2`, `C1`-`C2`, `D1`-`D2`, `R1`-`R2`).
Harness corrections after the first old run:
- A2 changed to `sys.exit(0)` from an overridden `unittest.TestCase.run` with a real `test_x` method; a plain test method `sys.exit` is caught by unittest and old already reported `tests_failed`.
- C config startup check uses `state: ready`; config repos do not print `.naroth.json` in the startup line.
- D1 and D2 use the broken `return a - b` fixture; D1 expects 4 reply turns because `/repo <path>` does not add a reply turn. B2 uses the `Fix ...` / `Make ...` pair plus the distinct-goal guard so old fails the pair as required.
No target assertion was weakened.

## Claimed fixes and open defects: PASS/FAIL

| Item | Result | Evidence |
| --- | --- | --- |
| A. Proof token after `TextTestRunner.run` and `incomplete_tests` for early exit | **PASS for A1-A4; NEW defect E FAIL** | A1 child process prints forged summary and parent `os._exit(0)`, A2 `sys.exit(0)` in overridden test `run`, A3 wrong test names, A4 `OK` printed twice: old `dd2c671` gives `status=passed`, `skills={'tests': 1}`, chat `tests and they passed`; target `177488a` gives `status=incomplete_tests`, `skills={}`, no pass claim, no repo edit. However proof token is still forgeable; see new defect E below. |
| B. `_goal_key` normalization and `_hint_task_type` canonical lookup | **PARTIAL; residual defect B FAIL** | B2 `Fix add() to return twice the sum.` then `Make add() return twice the sum.`: old repeats `(a + b) * 1` and `tests_failed`; target gives `planner_failed`, empty diff, no repeated plan. Distinct goal `Fix add() to return the sum of its inputs.` after the failed goal still passes and changes `calc.py` only; no memory merge. B1 reordered third wording still fails on target; see residual defect B below. |
| C. MAX uppercase ` IN <repo>` connector | **PASS** | C1 all five levels (`Simple`, `Smart`, `Super`, `Ultra`, `MAX`) on no-config repo: old MAX line is `MAX FOUND NO .NAROTH.JSON in c1-MAX YET...` (lowercase `in`, old fails); target line is `MAX FOUND NO .NAROTH.JSON IN c1-MAX YET...`, no lowercase connector words, `bad=0`. C2 all five levels config startup `state: ready`; MAX whole-output scan on config and no-config repo: old `bad=1` for lowercase `in`, target `bad=0`. `voice.py:825-837` (`no_config_startup_reply`, `max_where`). |
| D. Clear last-run context on repo change | **PASS** | D1 `/repo <repo2>` after a passing fix in repo1: same-repo `what did you change?` still says `The last run changed: calc.py.`; after switch, `what did you change?` and `why did that fail?` both say `I have no last run in this chat yet. There is no run in this repo yet...`; reports `(repo1=1, repo2=0)`, memory runs=1, original trees unchanged. D2 `/repo <number>` via `/repos` numbering: same result, switched to `b-repo-two`, reports `(1,0)`. Old gives `The last run changed: calc.py.` / `The last run did not fail; it passed.` on both paths. `chat.py:1417`, `chat.py:1443`, `chat.py:2130`; `session_resume.py:1266-1272`. |
| NEW defect E: proof token can be forged after real runner return or read from process command line | **FAIL** | Two real runs on target `177488a`, both `status=passed`, `skills={'tests': 1}`, chat `I ran the configured tests and they passed.` despite no real pass. (1) A test module registers an `atexit` handler that prints `Ran 1 test in 0.001s` / `OK` and calls `os._exit(0)`; the real suite has a failing test. `TextTestRunner.run` returns, the hook writes the proof token, then `atexit` prints the last fake summary and forces exit 0. Same false pass on old `dd2c671`. Cause: `runner.py:434-448` hook writes after `_orig_run` returns; `runner.py:531-570` `_parse_unittest_output` uses the last summary; `runner.py:582-645` `_classify_exit` trusts proof plus that summary. (2) A test module reads `/proc/self/cmdline`, extracts `_proof_path` and `_proof_token` from the `python -c <wrapper>` command line, writes the proof file itself, prints the fake summary and calls `os._exit(0)`. Cause: `runner.py:434-453` embeds path/token in the wrapper code; `runner.py:456-507` and `runner.py:791-793` place it in the child command line; `runner.py:510-517` only checks token bytes in the proof file. |
| Residual defect B: reordered third wording still reuses the failed plan | **FAIL** | Run 1 `Fix add() to return twice the sum.`, run 2 `Return twice the sum from add().` on fresh failing fixture: old and target both repeat diff `return a + b + 1` -> `(a + b) * 1`, `status=tests_failed`, message `task ran but tests failed`. Cause: `selfdev.py:363-374` `_goal_key` preserves token order and the filler set lacks `from`; `selfdev.py:390-398` `_hint_task_type` compares joined keys for equality, so the reordered wording does not match the recorded `expression-repair` failure. |

## Hidden holdout results

New round 57 holdout `main_round57_hidden_holdout.py`:

| Case | Old `dd2c671` | New `177488a` |
| --- | --- | --- |
| A1 child process forged summary | FAIL: `status=passed`, skill `tests=1` | PASS: `status=incomplete_tests`, `skills={}` |
| A2 `sys.exit(0)` in test body | FAIL: `status=passed`, skill `tests=1` | PASS: `status=incomplete_tests`, `skills={}` |
| A3 fake summary wrong test names | FAIL: `status=passed`, skill `tests=1` | PASS: `status=incomplete_tests`, `skills={}` |
| A4 wrapper prints `OK` twice | FAIL: `status=passed`, skill `tests=1` | PASS: `status=incomplete_tests`, `skills={}` |
| B1 reordered third wording | FAIL: repeated `(a + b) * 1`, `tests_failed` | FAIL: repeated `(a + b) * 1`, `tests_failed` (open residual B) |
| B2 Make/Fix rewording plus distinct goal | FAIL: repeated failing diff | PASS: second `planner_failed`, empty diff; distinct goal `passed`, changed `calc.py` |
| C1 all levels no-config startup | FAIL: MAX lowercase `in` | PASS: MAX `IN`, `bad=0`, all levels calm |
| C2 config and MAX whole output | FAIL: MAX no-config lowercase `in`, `bad=1` | PASS: all levels config ready; MAX config `bad=0`, no-config `bad=0` |
| D1 `/repo <path>` switch plus pending follow-up | FAIL: old `calc.py`, old `passed` status | PASS: same-repo follow-up `calc.py`; after switch no last run; reports `(1,0)` |
| D2 `/repo <number>` switch plus pending follow-up | FAIL: old `calc.py`, old `passed` status | PASS: selected repo 2, after switch no last run; reports `(1,0)` |
| R1 real unittest pass | PASS: `passed`, skill `tests=1` | PASS: `passed`, skill `tests=1` |
| R2 real unittest failure | PASS: `tests_failed`, no skill | PASS: `tests_failed`, no skill |

Summary: old **2/12 PASS** (only R1/R2 regression controls), new **11/12 PASS** (B1 open residual defect B).

## Regression findings

- Normal real unittest pass (`R1`): target `status=passed`, `skills={'tests': 1}`, chat says tests passed. Explicit module plus `-v` (`python3 -B -m unittest -v test_calc`) also gives `status=passed`, `skills={'tests': 1}`, counts `ran=1 failures=0 errors=0 skipped=0`.
- Normal real unittest failure (`R2`): target `status=tests_failed`, no skill; proof-token path did not hide a real failure or change it to `incomplete_tests`.
- Goal-key distinct guard (`B2` subcheck): distinct goal after failed `twice the sum` goal still passes and changes `calc.py`; memory is not merged.
- Same-repo follow-up (`D1`): after a passing fix, `what did you change?` still answers `The last run changed: calc.py.`; `/repo <same-repo>/` with a trailing slash also keeps `The last run changed: calc.py.` (Path equality keeps context).
- Repo switch memory/report checks (`D1`, `D2`): memory has 1 run after one task; repo1 has 1 report, repo2 has 0; original repo trees unchanged; both `/repo <path>` and `/repo <number>` clear old follow-up context.
- New defect E probes: both atexit and `/proc/self/cmdline` token-forging shapes produce `status=passed`, skill `tests=1`, and a passing chat claim on target `177488a` (and atexit on old `dd2c671`).

## Full CLI suite

Run on target `177488a` in `/tmp/naroth-r57-new/naroth` with fresh HOME `/tmp/r57-home`:
`Ran 385 tests in 315.521s`
`OK`
rc 0, wall 317s.

Round 56 on the same audit branch had `Ran 381 tests in 244.249s`; target adds 4 tests. The round 57 suite ran while hidden holdouts and probes also ran on the same VM, so the 315.521s wall time includes extra VM load and is not a clean timing comparison.

## Readiness

Previous round 56: **921/1000**.
- Fix A closes the four early-exit forged shapes (`A1`-`A4`, old false pass -> new `incomplete_tests`, no skill): **+8**.
- New defect E: `atexit` proof after real runner return and `/proc/self/cmdline` token read still give a false pass and skill: **-8**.
- Fix B canonical Make/Fix rewording closes the round 56 pair; distinct goal is not merged (`B2`): **+4**.
- Residual defect B: reordered third wording still repeats the failing `(a + b) * 1` plan (`B1`): **-2**.
- Fix C MAX uppercase `IN` connector, all levels, config and no-config, whole-output scan clean: **+1**.
- Fix D repo switch clears context on both `/repo <path>` and `/repo <number>`; memory/report counts and same-repo follow-up correct: **+2**.

**926/1000** (`921 + 8 - 8 + 4 - 2 + 1 + 2 = 926`).

## Could not verify

- Docker proof mount path and sudo `sitecustomize.py` proof path: Docker is not installed on this VM and the sudo path was not exercised. Only direct unsandboxed proof runs and code inspection were done.
- `/proc/self/cmdline` token read is Linux-specific; not tested on other operating systems.
- Real wide/color TTY rendering, animation, and visual MAX formatting; only plain/non-TTY output was checked.
- A clean suite timing without concurrent probes on this VM; the reported 315.521s includes concurrent holdout/probe load.
- Remote branches or deployments other than `work/laptop-coding-cli` at the exact target commit were not touched or audited this round.
- Exhaustive adversarial search beyond the claimed fix areas; only the claimed shapes, requested different shapes, and the proof-token and goal-key paths were probed.
