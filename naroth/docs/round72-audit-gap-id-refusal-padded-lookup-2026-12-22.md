# Round 72 audit: coded gap-id refusal and normalized gap lookup (2026-12-22)

Target: `work/laptop-coding-cli` at
`bbdba0f37916bd7b5ebacc5941d2e55849d4ff64` (`bbdba0f`).
`git rev-parse FETCH_HEAD` in the audit workspace and
`git -C /tmp/r72/target rev-parse HEAD` both returned this hash.
Parent: `a45668a175c5ef585f56ad7d9a438ed9de9b1555` (`a45668a`).
The target worktree was clean and was never edited, merged, or pushed.
All work stayed on `work/accuracy-auditor`.

Commit title: `Report gap-id refusal codes and normalize padded gap lookups`.
Diff from parent: 4 files, `+155/-78`:
- `naroth/naroth_cli/selfdev.py`: 68 changed lines.
- `naroth/tests/cli_memory_fixtures.py`: new 65-line test fixture helper.
- `naroth/tests/test_naroth_cli.py`: 98 changed lines; new tests at lines
  21258 and 21273; `EXPECTED_CLI_TEST_COUNT = 435` at line 38.
- `collaboration/laptop-coding-cli.md`: 2 lines added at line 635.

## Holdout

The round 72 holdout was written before reading target source:
`audit_holdouts/main_round72_hidden_holdout.py`. The pre-read copy is
`/tmp/r72/holdout_original_before_source_read.py`.

New round 72 rows:
- Bad gap id `record_self_develop` coded refusal with raw value and rule,
  and no run, failure key, skill, ledger, or verified label.
- Bad gap id `_attempt_known_gap` coded refusal with raw value and rule,
  and no memory or ledger write.
- Padded built-in `repo-clip-nonpositive-limit` reaches the known plan and
  probe lookup, applies `naroth/naroth_cli/repo.py`, and closes the gap.
- Padded non-built-in id still refuses; if an attempt is recorded, the run
  and failure key use the normalized key, not the padded raw value, and no
  verified label is written.

First full run after probe mechanics were fixed: **117/118 PASS**. The only
fail was the old round 71 row `R71_GAP65_refused_invalid_gap_id_no_cut`,
which asserted exact `res is False`. Round 72 intentionally returns a falsy
coded mapping from `record_self_develop`; I rebound that row to require a
falsy result, exact coded fields, raw value, rule, no writes, and
`_attempt_known_gap` coded refusal. No security assertion was weakened.
Other probe mechanics changes were only driver string escaping, real
plan/probe behavior for the padded built-in row, and checking normalized
keys for the padded non-built-in row.

Final full target run: **SUMMARY 118/118 PASS**, `RC=0`
(`/tmp/r72/holdout_final.log`).

## Round 67 to 71 rows

Unchanged round 67 to 71 rows: **113/114 PASS**. The one failure is the
old exact-False return check described above. After rebinding that row to
the new falsy coded-refusal contract: **114/114 PASS**. With the four new
round 72 rows, the full holdout is **118/118 PASS**.

## Findings

| # | Claim | Result | Evidence |
| --- | --- | --- | --- |
| 1 | `record_self_develop` refuses a bad gap id with `status=error`, `error=invalid_gap_id`, `step=record_self_develop`, raw value, and refusing rule; writes nothing | **CONFIRMED** | `_verified_type_refusal` (`selfdev.py:130-147`) returns the rule; `_gap_id_refusal` (`:1426-1432`) returns `status`, `error`, `step`, `raw`, `rule`; `record_self_develop` (`:1441-1445`) returns `_RecordRefusal` (falsy mapping, `:1419-1423`). `R72_BAD_GAP_record_self_develop_coded_refusal`: `raw_len=69`, `status='error'`, `error='invalid_gap_id'`, `step='record_self_develop'`, raw preserved, rule includes 64-character text, no runs/failures/skills/ledger. `R71_GAP65...`: falsy refusal with no cut. |
| 2 | `_attempt_known_gap` reports the same coded fields | **CONFIRMED** | `_attempt_known_gap` (`selfdev.py:1485-1499`) normalizes the id and returns `_gap_id_refusal(raw, "_attempt_known_gap")` fields; result includes `step`, `raw`, `rule`, `status=error`, `error=invalid_gap_id`. Holdout row passed with raw length 69 and no memory or ledger write. |
| 3 | Known-gap plan check and probe lookup use normalized `gap_key` | **CONFIRMED** | `gap_key = _verified_type_key(raw_gap_id)` at `:1486`; plan check `gap_key == "repo-clip-nonpositive-limit"` at `:1511`; probe lookup `_KNOWN_GAP_PROBES.get(gap_key)` at `:1540`. Padded built-in row: plan applied `naroth/naroth_cli/repo.py`, `gap_closed=true`, `applied=true`, normalized id present, no `no probe for this gap`. Padded non-built-in row refuses with `status=error`, no verified label. |
| 4 | 64-character rule and 65-character refusal unchanged | **CONFIRMED** | All round 67 to 71 rows pass after the one return-shape rebind, including round 71 padded type, 64-character gap id, 65-character gap refusal, and failure-key rows. `_verified_type_key` still calls `_verified_type_refusal` and returns stripped text; no cut. |
| 5 | 435 tests OK | **CONFIRMED count and result; timing differs** | Suite: `Ran 435 tests in 462.397s`, `OK`, `RC=0` (`/tmp/r72/suite.log`). `EXPECTED_CLI_TEST_COUNT = 435` at `naroth/tests/test_naroth_cli.py:38`; new tests at `:21258` and `:21273`. Worker reported 360.015s; count and OK match. |
| 6 | Gate `OVERALL: PASS` bound to `bbdba0f` with clean real-repo row | **CONFIRMED** | `/tmp/r72/gate.log`: `commit: bbdba0f37916bd7b5ebacc5941d2e55849d4ff64`, `PASS full-cli-tests: 435 tests`, `PASS self-test: NAROTH SELF-TEST PASSED`, `PASS audit-55`, `PASS real-probe-36`, `PASS generalization-probe-30`, all batch/body/function probes PASS, `PASS plain-ansi`, `PASS real-repo-unchanged: HEAD bbdba0f... (target bbdba0f...), status and diff unchanged`, `OVERALL: PASS`, `exit code: 0`, `RC=0`; 23 PASS, 0 FAIL. |

## Gap-id path audit

Paths that read or write a gap id:

- `_open_known_gaps` (`selfdev.py:1336-1350`): reads fixed `KNOWN_GAPS`
  ids; internal constants are clean. Probe lookup uses the same fixed key.
- `_gap_blocked_strategy` (`:1407-1416`): normalizes the input gap id with
  `_verified_type_key` for failure lookup; not raw.
- `record_self_develop` (`:1435-1479`): normalizes raw gap id at `:1441-1442`;
  uses normalized `gap_id` for lesson, run `task_type`, and failure key
  (`:1474`); coded refusal preserves raw only in the `raw` field and writes
  nothing.
- `_attempt_known_gap` (`:1482-1577`): normalizes raw gap id at `:1485-1486`;
  uses `gap_key` for accept check (`:1487`), plan check (`:1511`), probe
  lookup (`:1540`), and then calls `record_self_develop`, which normalizes
  again. No raw key write found.
- `self_develop` (`:1580-1615`): reads fixed clean gap ids from open gaps;
  passes gaps through the normalized blocker and attempt functions.
- `self_check` and `format_self_develop` (`:1620-1888`): read and display gap
  text only; no gap key write.
- `naroth/naroth_cli/__main__.py` and `talk.py`: no direct gap-id key read
  or write; CLI calls `selfdev` functions and displays their result.

No path was found that uses a raw value where a normalized key is needed,
or a normalized value where a raw value is needed. Raw values remain only
in refusal `raw` fields and display `"gap"` result fields (for example
`selfdev.py:1491`, `:1530`, `:1567`), not in keys or lookups.

## New defects and observations

No new defect found.

1. Return-shape change: `record_self_develop` refusal now returns the falsy
   mapping `_RecordRefusal`, not literal `False` (`selfdev.py:1419-1445`).
   Truthiness checks still see `False`; the round 71 exact identity check
   needed a rebound row. No internal caller depends on literal `False`.
2. Observation: `_attempt_known_gap` result `"gap"` fields at `:1491`,
   `:1530`, and `:1567` return the input string, so a direct padded call
   shows padding in that display field. Keys, plan, probe, and stored
   failure/run values are normalized; this is display-only.
3. Observation: a valid padded non-built-in gap id reaches the plan error
   path and records a failed run and failure key under the normalized key
   through `record_self_develop` at `:1528`. It stays unverified and gains no
   skill; it still refuses as claimed.
4. Observation: `_attempt_known_gap` use of the normalized key also preserves
   the prior behavior for an unpadded built-in. No regression row failed.

## Readiness

Previous baseline given for this round: **976/1000**.

- `record_self_develop` now gives the same coded `invalid_gap_id` reason as
  `_attempt_known_gap`, with raw value, step, and refusing rule, and writes
  nothing: **+1**.
- Normalized `gap_key` now drives the known-gap plan check and probe lookup,
  so a padded built-in reaches its probe and a padded non-built-in still
  refuses: **+1**.
- No new defect; raw display fields and normalized failure record are
  observations, not deductions: **0**.
- Docker and authenticated `verify-ci` `passed_verified` paths remain
  untested: carried, unchanged.

**978/1000** (`976 + 1 + 1 = 978`). This matches the readiness total in the
round 71 note.

## What could not be verified

- The worker's exact timing (`360.015s`): our suite was 435 tests OK in
  `462.397s`; count and result match. Gate ran concurrently with the suite
  and holdout.
- A live Docker path and the authenticated `verify-ci` `passed_verified`
  path: not run or verified here, as Worker 1 also states.
- The worker's local working tree: this audit checked the clean detached
  target worktree only.
- Exhaustive JSON-shape and length fuzzing of gap-id refusal fields.

## Commands

```
cd /workspace/chats/eb582d49656218e72cab2998
git rev-parse FETCH_HEAD
git worktree add --detach /tmp/r72/target bbdba0f37916bd7b5ebacc5941d2e55849d4ff64
git worktree add --detach /tmp/r72/target_parent a45668a175c5ef585f56ad7d9a438ed9de9b1555
python3 -B audit_holdouts/main_round72_hidden_holdout.py --checkout /tmp/r72/target
cd /tmp/r72/target/naroth
env -u COLUMNS -u LINES PYTHONDONTWRITEBYTECODE=1 \
  PYTHONPATH=/tmp/r72/target/naroth:/tmp/r72/target/naroth/tests \
  HOME=/tmp/r72/home_suite python3 -B -m unittest -q tests.test_naroth_cli
cd /tmp/r72/target/naroth-cli
env GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory \
  GIT_CONFIG_VALUE_0='*' \
  NAROTH_GATE_EXPECT_COMMIT=bbdba0f37916bd7b5ebacc5941d2e55849d4ff64 \
  PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py
```
