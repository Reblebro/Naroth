# Round 71 audit: outer whitespace, gap ids, and failure keys (2026-12-22)

Target: `work/laptop-coding-cli` at `a45668a175c5ef585f56ad7d9a438ed9de9b1555`
(`a45668a`). `git rev-parse FETCH_HEAD` and
`git -C /tmp/r71/target rev-parse HEAD` both returned this hash.
Parent: `5ffe122198745f085757b2ac19df2ded3152a207` (`5ffe122`).
`git merge-base --is-ancestor 5ffe122 a45668a` returned 0.
Commit title: `Strip run types and keep gap ids and failure keys whole`.
The clean detached worktree was never edited, merged, or pushed. All work
stayed on `work/accuracy-auditor`.

The round 71 holdout was written before reading target source:
`audit_holdouts/main_round71_hidden_holdout.py`. The pre-read copy is
`/tmp/r71/holdout_original_before_source_read.py`. The holdout has 114 rows
= 104 re-bound round 67, 68, 69, and 70 rows + 10 new round 70/71 rows.
The round 70 row `R70_F64_outer_whitespace` was re-bound to the new stripped
expectation. After the first run (104/114), only probe mechanics were
changed: read loaded state and loaded ledger through the CLI API instead of
requiring raw-file rewrite, do not count a separately backed skill as failed,
check the gap skill threshold (1 pass not known), compare failure key lists
instead of substrings, and test the coded error on `_attempt_known_gap`.
No security assertion was weakened.

Final target run: `SUMMARY 114/114 PASS`, `RC=0`
(`/tmp/r71/holdout_final.log`). Parent `5ffe122` new-row run: `0/10 PASS`
(`/tmp/r71/holdout_new_parent_final.log`). Every new row fails at parent.

## Findings

| # | Claim | Result | Evidence |
| --- | --- | --- | --- |
| 1 | Outer whitespace is stripped before the 64-char rule, and the stripped type is returned | **CONFIRMED** | `_verified_type_key` (`naroth/naroth_cli/selfdev.py:130-150`) strips first, checks `not text or len(text) > 64`, checks the plain-ASCII allow-list regex, and returns `text` stripped. `R70_F64_outer_whitespace`, `R71_PAD64_matches_unpadded`, `R71_PAD64_load_memory` all keep `passed_verified`, loaded type equals the 64-char unpadded type, and skill successes stay 2. `R71_PAD_SHORT_stripped_verified` and `R71_PAD_SHORT_mem_stripped_ledger` store `"implement"` stripped and stay verified. |
| 2 | A padded 65-char type is refused with no cut | **CONFIRMED** | `R71_PAD65_refused_no_cut`: padded 65-char type (`raw_len=70`, stripped 65) downgrades to `passed_unverified`, `passed=false`, skill successes 0, known false, stored length 65 with no 60-char cut, no receipt, idempotent second `--fix`. |
| 3 | A 64-char gap id is stored whole with a ledger entry | **CONFIRMED** | `record_self_develop` (`selfdev.py:1414-1417`) uses `_verified_type_key` for the gap id. `R71_GAP64_stored_whole_with_ledger`: run type length 64, `passed_verified`, skill key length 64, ledger entry present with type length 64, no 57+`...` cut. |
| 4 | A gap id over 64 is refused with `invalid_gap_id` and no cut | **CONFIRMED with wording mismatch** | `R71_GAP65_refused_invalid_gap_id_no_cut`: `record_self_develop` returns `False` and writes nothing; `_attempt_known_gap` (`selfdev.py:1457-1466`) returns `status="error"`, `error="invalid_gap_id"`; no run, no ledger, no cut. The claim places the coded error in `record_self_develop`, but that bool-returning function has no coded error return. See Observation 1. |
| 5 | Two 64-char failure keys sharing 60 chars stay separate | **CONFIRMED** | `_apply_outcome` uses a verified full type as failure key (`selfdev.py:682-718`); `_normalize_state` refuses invalid failure keys (`:515-531`). `R71_FAIL_KEYS_two64_separate`: keys are both 64 chars, distinct, equal to the two run types, no cut. |
| 6 | A long and a short failure type do not share a key | **CONFIRMED** | `R71_FAIL_KEYS_long_short_separate`: a 64-char type and its 60-char prefix produce two distinct keys (lens `[64, 60]`), both whole, no cut key. |
| 7 | Inner whitespace, separator, allow-list, and uppercase rules are not loosened | **CONFIRMED** | All 104 re-bound round 67/68/69/70 rows PASS at target: `W_*` whitespace/control rows, `E_*` encoding tricks, `G_*` casing rows, `RB_*`, `P_*`, `B_*` separator refusals, `F_*` allowed types, truncation and collision rows. `R70_F64_outer_whitespace` passes with the stripped expectation. |
| 8 | No code path still cuts a type, gap id, or failure key | **CONFIRMED** | See path list below. No remaining cut of a run type, gap id, or failure key in `selfdev.py`. Only `strategy`, status, tests, lesson, kind, and goal keep `_clean_text` limits; those are not type, gap id, or failure key. |
| 9 | 433 tests OK | **CONFIRMED (count); timing differs** | Suite: `Ran 433 tests in 352.508s`, `OK`, `RC=0` (`/tmp/r71/suite.log`). `EXPECTED_CLI_TEST_COUNT = 433` at `naroth/tests/test_naroth_cli.py:37`; new tests at `:21255`, `:21283`, `:21315`. Worker reported 349.659s; platform timing differs, count and OK match. |
| 10 | Gate `OVERALL: PASS` bound to `a45668a` with clean real-repo row | **CONFIRMED** | `/tmp/r71/gate.log`: `commit: a45668a175c5ef585f56ad7d9a438ed9de9b1555`, `PASS full-cli-tests: 433 tests`, `PASS self-test: NAROTH SELF-TEST PASSED`, `PASS audit-55: pass=0 fixed=55 error=0`, `PASS real-probe-36: fixed=36 abstain=0 fail=0`, all batch probes PASS, `PASS plain-ansi`, `PASS real-repo-unchanged: HEAD a45668a... (target a45668a...), status and diff unchanged`, `OVERALL: PASS`, `exit code: 0`, `RC=0`; 23 PASS, 0 FAIL. |

## New-row results

| Row | Condition | Result |
| --- | --- | --- |
| `R70_F64_outer_whitespace` | padded valid 64-char type | loaded type 64 stripped, `passed_verified`, skill successes 2, known true, idempotent |
| `R71_PAD64_matches_unpadded` | padded valid 64-char type, other padding | same stripped result and full ledger loader type |
| `R71_PAD64_load_memory` | padded valid 64-char type, other padding | same stripped result |
| `R71_PAD_SHORT_stripped_verified` | padded `implement` in memory and ledger | loaded type `"implement"`, `passed_verified`, skill successes 2 |
| `R71_PAD_SHORT_mem_stripped_ledger` | padded memory, stripped ledger `implement` | loaded type `"implement"`, `passed_verified` |
| `R71_PAD65_refused_no_cut` | padded 65-char type | `passed_unverified`, `passed=false`, successes 0, known false, stored 65 uncut, no receipt |
| `R71_GAP64_stored_whole_with_ledger` | 64-char gap id | run type 64 `passed_verified`, skill key 64, ledger entry type 64, no cut |
| `R71_GAP65_refused_invalid_gap_id_no_cut` | 65-char gap id | `record_self_develop` returns `False`; `_attempt_known_gap` returns `status="error"`, `error="invalid_gap_id"`; no run, no ledger, no cut |
| `R71_FAIL_KEYS_two64_separate` | two 64-char types sharing 60 chars | failure keys two 64-char distinct full strings |
| `R71_FAIL_KEYS_long_short_separate` | 64-char type and 60-char prefix | failure keys `[60, 64]` distinct, both whole |

Parent `5ffe122` failed all 10 new rows: padded types were kept raw and a
padded valid 64-char type downgraded, the gap id was cut to 60 and not
refused, and failure keys collided on the 60-char cut.

## Paths checked for type, gap id, and failure key

- `_verified_type_key` (`selfdev.py:130-150`): strips outer whitespace,
  checks 64-char limit, rejects non-ASCII, backslash, bad separator shapes,
  and verify-ci look-alikes; `.lower()` is used only for the regex match,
  the returned/stored value keeps its case. No cut.
- `_stored_type` (`:151-153`): strips outer whitespace only; keeps case; no
  cut. Used for run type (`:435`, `:659`) and skill key (`:483`).
- `_load_verified_ledger` (`:187`): stores `_verified_type_key` result
  (stripped valid type); drops invalid/overlong. No cut.
- `_run_verified_backed` (`:286-293`): validates and compares stripped type
  keys, case-preserving; uses raw values for checks. No cut.
- `_skill_verified_backed` (`:307-311`): same stripped key compare for skill
  name. No cut.
- `_prepare_verified_ledger` (`:327`, `:348`): run type and skill name use
  `_verified_type_key`; no cut.
- `_normalize_state` (`:435`, `:483`, `:515-531`): run type and skill key
  stripped, failure key uses `_verified_type_key` and invalid/overlong keys
  are dropped, not cut.
- `_apply_outcome` (`:659`, `:682-718`): run type stripped; skill key and
  failure key use `_verified_type_key`; invalid/overlong name is `None`, so
  no skill and no failure key is written (dropped, not cut).
- `_gap_blocked_strategy` (`:1398`): gap key uses `_verified_type_key`.
- `record_self_develop` (`:1414-1417`): gap id uses `_verified_type_key`;
  refuses with `False` when invalid/overlong. No cut.
- `_attempt_known_gap` (`:1457-1466`): validates gap id and returns coded
  `invalid_gap_id`. Special-case comparisons at `:1479` and probe lookup at
  `:1508` still use raw `gap.get("id")`; see Observation 2.
- Other modules: `talk.py` and `__main__.py` do not write or read memory run
  type, gap id, or failure keys directly. `plan_hint`/`_hint_task_type`
  (`:877-890`) and `_skill_lists` read stored types unchanged.

## New defects and observations

No new user-visible defect or clean-result hole was found in the three
round 70 fixes.

1. **Claim wording mismatch: `record_self_develop` has no coded error.**
   `naroth/naroth_cli/selfdev.py:1414-1417` returns `False` on an invalid or
   over-64 gap id. The coded error `invalid_gap_id` is only returned by
   `_attempt_known_gap` at `:1457-1466`. The CLI `self_develop` loop feeds
   only built-in gap ids, so no CLI path reaches this refusal with user
   input. Direct callers still see a clean refusal with no cut.
2. **Padded built-in gap id lookup uses the raw id.**
   `naroth/naroth_cli/selfdev.py:1479` and `:1508` compare and look up the
   raw `gap.get("id")`, while `:1457` accepts a padded id through
   `_verified_type_key`. A padded built-in gap id would pass validation but
   miss its special-case probe. It fails safe and no CLI path sends padded
   gap ids.

Detail, not a defect: when a padded memory and ledger already match after
stripping, no repair is needed, so the raw files can keep outer padding
until the next write; every `load_memory` and ledger load returns the
stripped type.

## Commands

```
cd /workspace/chats/eb582d49656218e72cab2998
git rev-parse FETCH_HEAD
git worktree add --detach /tmp/r71/target a45668a175c5ef585f56ad7d9a438ed9de9b1555
git worktree add --detach /tmp/r71/target_parent 5ffe122198745f085757b2ac19df2ded3152a207
GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='*' \
  python3 -B audit_holdouts/main_round71_hidden_holdout.py --checkout /tmp/r71/target
GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='*' \
  python3 -B audit_holdouts/main_round71_hidden_holdout.py --checkout /tmp/r71/target_parent \
  --only R70_F64_outer_whitespace --only R71_
cd /tmp/r71/target/naroth && env -u COLUMNS -u LINES PYTHONDONTWRITEBYTECODE=1 \
  PYTHONPATH=/tmp/r71/target/naroth:/tmp/r71/target/naroth/tests \
  HOME=/tmp/r71/home_suite python3 -B -m unittest -q tests.test_naroth_cli
cd /tmp/r71/target/naroth-cli && env GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory \
  GIT_CONFIG_VALUE_0='*' NAROTH_GATE_EXPECT_COMMIT=a45668a175c5ef585f56ad7d9a438ed9de9b1555 \
  PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py
```

## Readiness

Previous overall score: **976/1000** (round 70 laptop audit was 968; Worker 9
close added +8).

- Outer whitespace regression from round 70 closed: padded 64-char type
  equals unpadded and stays verified, padded short type is stripped and
  verified, padded 65-char type is refused, no cut: **+1**.
- Remaining 60-char cuts from round 70 closed (the combined round 70
  deduction): 64-char gap id is stored whole with a ledger entry, overlong
  gap id is refused with no cut, failure keys keep full types distinct and
  long/short types do not share a key: **+1**.
- No new user-visible defect; observations are minor API/wording and
  built-in padded-id lookup only: **0**.
- Docker path still not runnable here (untested): carried, unchanged.

**978/1000** (`976 + 1 + 1 = 978`).

## What could not be verified

- The worker's exact suite timing (`349.659s`): our run was 433 tests OK in
  `352.508s`; count and result match.
- The worker's own working tree snapshot: gate ran in a clean detached
  worktree at `a45668a`; the `real-repo-unchanged` row proves that worktree
  HEAD, status, and diff did not change. Uncommitted files in the worker's
  local folder cannot be checked from this commit.
- A live Docker pass, non-Linux operating systems, root/sudo, and
  exhaustive JSON-shape/length fuzzing.
