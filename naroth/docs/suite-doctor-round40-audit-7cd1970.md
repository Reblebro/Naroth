# Suite Doctor round 40 audit — `7cd1970`

## Verdict

**PASS for the stated round 40 freshness scope.** The five requested freshness attacks are rejected or reported absent as required, all reused round 38 and round 39 attack cases still behave as required, and the real clean-target gate exits `0` with the suite and coverage report checks correctly reported as `absent` (not pass). The mobile `OK (skipped=1)` residual is **still accepted**.

## Commit audited

- Target: `work/suite-doctor` commit `7cd1970cddf2bcc2b3ad1ec1ad5a364b40f4aef6`
- Parent: `649ac4e228ade9ac878f90a7be515f02755c490e` (round 39)
- Diff: 3 files changed, +327/-7 (`naroth/local_verification66.py`, `naroth/run_full_suite.py`, `naroth/test_local_verification66.py`)
- `git diff --check HEAD^ HEAD`: clean
- Stored minimum updated to `1494` Naroth tests; `run_full_suite.py` records `Commit: <HEAD>` after the summary.

## Implementation observed

- `current_head()` resolves HEAD from `ROOT` or cwd and requires a 40-hex SHA.
- `report_commit()` reads a sidecar `<report>.meta.json` commit first, then an inline `Commit: <sha>` line in the report.
- `worktree_newest_change()` scans the enclosing git worktree, skipping `.git`, `__pycache__`, report files, and report sidecars.
- `freshness()` marks reports from another commit or without a SHA as `fail`, reports older than gate start or the newest worktree change as `stale`, missing reports as `absent`, and live `source: run` outside-suite results as `pass` when HEAD is available.
- `freshness` is included in `overall_summary` and is `fail`-gated in `main()`; absent reports make overall `absent` (not pass), not `fail`.

## Freshness attacks and round 38/39 regressions

Independent script `.tmp-sd40-attacks.py` used disposable git repositories, temporary report sidecars or inline `Commit:` lines, and the target gate with only the unrelated website/brain/mutation steps patched to pass. Result: **21/21 expected checks PASS**, exit `0`.

Freshness cases:

- **Clean reports matching HEAD**: `freshness=pass`, `overall=pass`, gate exit `0`.
- **Report from an older commit**: sidecar-stamped older SHA and inline `Commit:` older SHA both fail freshness (`does not match current HEAD`), gate exit `1`, `freshness` in `overall.steps_failed`.
- **Report with no SHA**: no sidecar/inline SHA fails all four reports; one missing sidecar fails only that report; malformed sidecar JSON fails as no SHA; gate exit `1`.
- **SHA of HEAD but mtime older than newest worktree change**: fails with `status=stale` and `older than worktree newest change`; gate exit `1`. Also, report mtime older than gate start fails with `older than gate start`, exit `1`.
- **Missing report**: missing coverage report makes `coverage=absent`, `freshness=absent`, `overall=absent` (not pass), exit `0`; missing iOS report makes `outside_suites=absent`, freshness absent, overall absent, exit `0`.
- **Report copied from a sibling worktree**:
  - Sibling worktree at an older commit copied with matching old sidecar: fails SHA mismatch, exit `1`.
  - Sibling worktree at the same HEAD copied with preserved older mtime while the audited worktree has a newer change: fails `stale` (`older than worktree newest change`), exit `1`.
  - **Observation, not a round 40 defect**: a same-HEAD sibling report copied with a fresh mtime and matching SHA passes. The gate has no provenance field beyond commit SHA, path, and mtime; with identical SHA and fresh mtime it cannot distinguish that copy from a fresh report. The required stale/wrong-commit attacks are rejected.

Reused round 38/39 cases:

- Skip only in summary line, skip only in `OK (skipped=1)`, skip only in report body: all fail gate, exit `1`.
- Self-consistent lower count (`Ran 1488`) and zero count (`Ran 0`): both fail against stored minimum `1494`, exit `1`.
- Per-file missed statement (`calc.py 50 1 98%`) under a clean `TOTAL 13697 0 100%`: fails coverage, exit `1`.
- Extra iOS skip (`OK (skipped=5)`), iOS lower count (`Ran 110`), mobile lower count (`Ran 7`): all fail outside-suites, exit `1`.
- Clean suite/coverage, iOS allowed 4 skips, and mobile report pass together under round 40 freshness.

## Checks run on target

- `python3 -B -m unittest -q test_local_verification66`: **23 tests OK in 42.345 s**, exit `0`.
- `python3 -B -m unittest -q test_backlog_round8.LocalVerificationEntryTests`: **1 test OK in 11.076 s**, exit `0`.
- Independent attack script: **21/21 PASS**, exit `0`.
- Real clean-target gate run with a local dummy HTTP server and temporary `HOME`: exit `0`; brain pass, website home/chat pass, mutation record pass (`OK: verified 1255 mutation rows, 179 modules, 1210 mutants, unswept production Python files: none`), outside suites pass with live runs (iOS 111 tests, 4 allowed skips; mobile 8 tests, 0 skips), suite and coverage `absent`, freshness `absent` (not pass), overall `absent` (not pass). The earlier run without the dummy server returned `website_home=unavailable`, `website_chat=unavailable` and exit `1`; that was the missing local HTTP server, not a freshness result.

## Mobile `OK (skipped=1)` residual

Rerun in an otherwise clean round 40 temporary fixture with matching HEAD and fresh SHA-stamped reports: **still accepted**. Mobile report with one skip line and `OK (skipped=1)` gives `mobile.status=pass`, `mobile.skips=1`, `outside_suites.status=pass`, `freshness.status=pass`, `overall.status=pass`, and gate exit `0`. The real mobile suite currently reports 0 skips; the synthetic residual is unchanged from round 39.

## Checks not rerun

- Full Naroth suite from the target tree was not rerun; the focused harness, backlog entry, real gate's brain bundle, mutation record verification, and real outside suites were run.
- Real coverage generation and a real full-suite report were not produced; report parsing and freshness were checked with synthetic reports in temporary copies.
- No browser or macOS UI run; the website steps used the local dummy HTTP server in the real gate run and patched pass results in the attack fixtures.
- No target-branch edit, merge, or push was done.
