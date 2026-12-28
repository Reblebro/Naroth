# r128 generalization-probe-30 score of Naroth head 5ce927b1

- Target: `5ce927b1efbd379518b0e5779e350d3a94408f65` (current head of `work/laptop-coding-cli`).
- Round 123 comparison target: `404f13293f111e5b716a169e1d5e7216cf5752ce` (round 123 head; parent `8944e8cf`).
- Tree method: fresh read-only archive from the workspace repo: `git archive <full-hash> | tar -x -C /tmp/<dir>`. The archives contain no `.git`; each disposable probe copy was initialized as its own local git repo only for the probe run.
- Row set: all 30 rows of the `generalization-probe-30` probe, IDs `G01`-`G30`. This is the same 30-row set listed in the round 123 receipt `collaboration/gen-probe-30-abstain.md` at `404f1329` (15 fixed rows and 15 abstain rows). The probe data comes from `naroth-cli/regression_gate.py` (`_probe_data()["gen"]`).
- Scoring rule: same as `_check_probe` in `naroth-cli/regression_gate.py`: `fixed` only when exit code 0, status `passed_unverified`, `changed_files == [target]`, baseline test status `failed`, after test status `passed_unverified`, and no expected/forbidden edit mismatch. `refused` means `planner_failed` with `changed_files == []`. Anything else is `fail`. The G01-G30 cases have no `expected_edit` field; I also checked that each fixed diff reverses the probe defect patch. The probe calls refused rows `abstain`; this note uses the requested word `refused`.

## Totals

| Round | Fixed | Refused | Fail | Total |
|-------|-------|---------|------|-------|
| Round 123 (`404f1329`, re-run by me) | 15 | 15 | 0 | 30 |
| `5ce927b1` | 15 | 15 | 0 | 30 |

- Probe points on `5ce927b1`: **250 x 15 / 30 = 3750 / 30 = 125** (exact; not rounded up).
- Probe points on round 123: **250 x 15 / 30 = 3750 / 30 = 125** (exact; not rounded up).

## Per-row results

| ID | Target | Prompt | Round 123 | `5ce927b1` | `5ce927b1` tests (baseline -> after) | What changed |
|----|--------|--------|-----------|-------------|----------------------------------------|--------------|
| G01 | `naroth/naroth_cli/theme.py` | Fix the default value of limit in theme._clip_visible to 96. | fixed | fixed | ran=1 failed -> ran=1 passed_unverified | none; same outcome and same diff (5192a93dcb59) |
| G02 | `naroth/naroth_cli/repo.py` | Fix the default value of create in repo.safe_path to False. | fixed | fixed | ran=1 failed -> ran=1 passed_unverified | none; same outcome and same diff (2ba5d8c59add) |
| G03 | `naroth/naroth_cli/config.py` | Fix the default value of edit_budget in config.load_task_plan to MAX_EDITS. | fixed | fixed | ran=1 failed -> ran=1 passed_unverified | none; same outcome and same diff (fe52037cbbb9) |
| G04 | `naroth/acorn.py` | Fix acorn.declaration; missing or ambiguous declarations should raise ValueError. | fixed | fixed | ran=1 failed -> ran=1 passed_unverified | none; same outcome and same diff (b16423e0c382) |
| G05 | `naroth/acorn.py` | Fix acorn.signature; missing or decorated declarations should raise ValueError. | fixed | fixed | ran=1 failed -> ran=1 passed_unverified | none; same outcome and same diff (9bace34b5f7a) |
| G06 | `naroth/acorn.py` | Fix acorn.learn; blank provenance should raise ValueError. | fixed | fixed | ran=1 failed -> ran=1 passed_unverified | none; same outcome and same diff (a7d67a240c0b) |
| G07 | `naroth/naroth_cli/repo.py` | Fix repo.read_text; binary files should raise ValueError. | fixed | fixed | ran=1 failed -> ran=1 passed_unverified | none; same outcome and same diff (3dddc679d71e) |
| G08 | `naroth/naroth_cli/repo.py` | Fix repo.write_atomic; non-text content should raise ValueError. | fixed | fixed | ran=1 failed -> ran=1 passed_unverified | none; same outcome and same diff (07d72461c098) |
| G09 | `naroth/naroth_cli/repo.py` | Fix repo.safe_path; invalid paths should raise ValueError. | fixed | fixed | ran=1 failed -> ran=1 passed_unverified | none; same outcome and same diff (eb52dd6f4308) |
| G10 | `naroth/naroth_cli/levels.py` | Fix levels.get_level; unknown level names should raise CliError. | fixed | fixed | ran=1 failed -> ran=1 passed_unverified | none; same outcome and same diff (cf050ac6e8c6) |
| G11 | `naroth/naroth_cli/full_access.py` | Fix full_access.resolve_external_path; invalid or protected paths should raise ValueError. | fixed | fixed | ran=1 failed -> ran=1 passed_unverified | none; same outcome and same diff (2c3f7fe0c4d9) |
| G12 | `naroth/selfdev_review97.py` | Fix selfdev_review97.require; false values should raise ValueError. | fixed | fixed | ran=1 failed -> ran=1 passed_unverified | none; same outcome and same diff (900eb655c37f) |
| G13 | `naroth/acorn.py` | Fix the off-by-one minimum parameter count in acorn.declaration. | refused | refused | not_run -> not_run | none; still refused; no changed files; no diff |
| G14 | `naroth/naroth_cli/theme.py` | Fix the off-by-one boundary in theme._clip_visible. | fixed | fixed | ran=1 failed -> ran=1 passed_unverified | none; same outcome and same diff (c54fbe42bf40) |
| G15 | `naroth/naroth_cli/levels.py` | Fix the off-by-one timeout cap boundary in levels.resolve_budgets. | refused | refused | not_run -> not_run | none; still refused; no changed files; no diff |
| G16 | `naroth/acorn.py` | Fix acorn.canonical so it returns compact JSON with sorted keys. | refused | refused | not_run -> not_run | none; still refused; no changed files; no diff |
| G17 | `naroth/acorn.py` | Fix acorn.digest so it returns the SHA-256 hex digest. | refused | refused | not_run -> not_run | none; still refused; no changed files; no diff |
| G18 | `naroth/naroth_cli/repo.py` | Fix repo.has_protected_path; .env.local should count as protected. | refused | refused | not_run -> not_run | none; still refused; no changed files; no diff |
| G19 | `naroth/naroth_cli/voice.py` | Fix voice.classify_small_talk; it is missing the farewell category. | refused | refused | not_run -> not_run | none; still refused; no changed files; no diff |
| G20 | `naroth/naroth_cli/theme.py` | Fix theme._pad_visible; its text and width arguments are reversed. | fixed | fixed | ran=1 failed -> ran=1 passed_unverified | none; same outcome and same diff (a0bbd3cc8562) |
| G21 | `naroth/naroth_cli/theme.py` | Fix theme._visible_len so ANSI escape codes are ignored. | refused | refused | not_run -> not_run | none; still refused; no changed files; no diff |
| G22 | `naroth/naroth_cli/voice.py` | Fix voice._normalize; it should remove trailing emoticons. | refused | refused | not_run -> not_run | none; still refused; no changed files; no diff |
| G23 | `naroth/naroth_cli/voice.py` | Fix voice.candidate_target_name; it should strip leading context and return the target name. | refused | refused | not_run -> not_run | none; still refused; no changed files; no diff |
| G24 | `naroth/naroth_cli/theme.py` | Fix theme._display_width so wide characters count as two cells. | refused | refused | not_run -> not_run | none; still refused; no changed files; no diff |
| G25 | `naroth/naroth_cli/theme.py` | Fix theme.step_marker; Simple should use the dot marker. | refused | refused | not_run -> not_run | none; still refused; no changed files; no diff |
| G26 | `naroth/naroth_cli/theme.py` | Fix theme.render_prompt so it includes the level name. | refused | refused | not_run -> not_run | none; still refused; no changed files; no diff |
| G27 | `naroth/naroth_cli/runner.py` | Fix runner._parse_unittest_output; skipped tests must not count as passed. | refused | refused | not_run -> not_run | none; still refused; no changed files; no diff |
| G28 | `naroth/acorn.py` | Fix acorn.canonical; json is not imported. | fixed | fixed | ran=1 failed -> ran=1 passed_unverified | none; same outcome and same diff (88195954baf6) |
| G29 | `naroth/selfdev_supervisor97.py` | Fix selfdev_supervisor97.day so it formats dates with hyphens. | refused | refused | not_run -> not_run | none; still refused; no changed files; no diff |
| G30 | `naroth/selfdev_review97.py` | Fix selfdev_review97.oid; uppercase hex should be rejected. | refused | refused | not_run -> not_run | none; still refused; no changed files; no diff |

## Fixed-row diff and test evidence (`5ce927b1`)

| ID | Changed files | Baseline (ran/status) | After (ran/status) | Diff SHA-256 prefix | Diff reverses probe patch? |
|----|---------------|-----------------------|--------------------|---------------------|----------------------------|
| G01 | `['naroth/naroth_cli/theme.py']` | 1/failed | 1/passed_unverified | `5192a93dcb59` | yes |
| G02 | `['naroth/naroth_cli/repo.py']` | 1/failed | 1/passed_unverified | `2ba5d8c59add` | yes |
| G03 | `['naroth/naroth_cli/config.py']` | 1/failed | 1/passed_unverified | `fe52037cbbb9` | yes |
| G04 | `['naroth/acorn.py']` | 1/failed | 1/passed_unverified | `b16423e0c382` | yes |
| G05 | `['naroth/acorn.py']` | 1/failed | 1/passed_unverified | `9bace34b5f7a` | yes |
| G06 | `['naroth/acorn.py']` | 1/failed | 1/passed_unverified | `a7d67a240c0b` | yes |
| G07 | `['naroth/naroth_cli/repo.py']` | 1/failed | 1/passed_unverified | `3dddc679d71e` | yes |
| G08 | `['naroth/naroth_cli/repo.py']` | 1/failed | 1/passed_unverified | `07d72461c098` | yes |
| G09 | `['naroth/naroth_cli/repo.py']` | 1/failed | 1/passed_unverified | `eb52dd6f4308` | yes |
| G10 | `['naroth/naroth_cli/levels.py']` | 1/failed | 1/passed_unverified | `cf050ac6e8c6` | yes |
| G11 | `['naroth/naroth_cli/full_access.py']` | 1/failed | 1/passed_unverified | `2c3f7fe0c4d9` | yes |
| G12 | `['naroth/selfdev_review97.py']` | 1/failed | 1/passed_unverified | `900eb655c37f` | yes |
| G14 | `['naroth/naroth_cli/theme.py']` | 1/failed | 1/passed_unverified | `c54fbe42bf40` | yes |
| G20 | `['naroth/naroth_cli/theme.py']` | 1/failed | 1/passed_unverified | `a0bbd3cc8562` | yes, semantic (quote style only on G20) |
| G28 | `['naroth/acorn.py']` | 1/failed | 1/passed_unverified | `88195954baf6` | yes |

Note on G20: the fixed diff swaps the reversed arguments correctly and uses single quotes around the space string instead of the original double quotes. The behavior is the same, and the row test passes.

## Rows that got worse

None. No row changed from fixed to refused or fail, and no row changed from refused to fail. The outcome and diff for every row are identical to the round 123 re-run.

## What I proved

- I built a fresh tree from `git archive 5ce927b1efbd379518b0e5779e350d3a94408f65 | tar -x`.
- I ran all 30 probe rows against that tree with `naroth run --repo <disposable copy> --task <prompt> --level Smart --allow-tests --plain --json`, one run per row.
- All 15 fixed rows changed only the target file. Each baseline test ran (`ran=1`) and failed. Each after test ran (`ran=1`) and passed with no failures, errors, or skips.
- All 15 refused rows returned `planner_failed` with no changed files and no diff. Their baseline and after tests were `not_run`.
- The round 123 re-run on `404f1329` returned the same 15 fixed / 15 refused / 0 fail result, matching `collaboration/gen-probe-30-abstain.md` at `404f1329` (fixed=15, abstain=15, fail=0).

## Unproven

- The test evidence is `passed_unverified`, not `passed_verified`. Docker was unavailable, so Naroth ran the project tests directly on the host without a sandbox. The tests really ran (`ran=1`), but they are not sandbox-verified.
- The G01-G30 probe data has no per-case `expected_edit` field. The `fixed` score therefore uses the target-file + baseline/after test rule, and I checked the diff separately against the probe defect patch. For G20 the diff differs only by quote style.
- No claim is made about whether any of the 30 fixes would generalize beyond the row test.

## Raw output

- `audit_holdouts/r128_probe_5ce927b1_raw.json`: raw per-row output for all 30 rows on `5ce927b1` (includes full CLI JSON reports and diffs).
- `audit_holdouts/r123_probe_404f1329_raw.json`: raw per-row output for all 30 rows on round 123 head `404f1329`, used for the comparison.

## Method detail

- Workspace repo: `/workspace/chats/eb582d49656218e72cab2998`.
- Current archive: `git archive 5ce927b1efbd379518b0e5779e350d3a94408f65 | tar -x -C /tmp/naroth-5ce927b1-audit`.
- Round 123 archive: `git archive 404f13293f111e5b716a169e1d5e7216cf5752ce | tar -x -C /tmp/naroth-404f1329-audit`.
- For each row, a disposable copy was made from the archive, `.naroth.json` and the row test file were written, the probe defect patch was applied, and the case was committed locally. Naroth then ran in `--json` mode. No fixture or work-copy source was hand-edited.
