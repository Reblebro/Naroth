# Round 70 audit: verified run type and skill name truncation (2026-12-22)

Target: `work/laptop-coding-cli` at `5ffe122198745f085757b2ac19df2ded3152a207` (`5ffe122`).
`git rev-parse FETCH_HEAD` and `git -C /tmp/r70/target rev-parse HEAD` both returned this hash.
Parent: `c01f89546d9c88e24c33130aa39763795219e4f5` (`c01f895`).
Commit title: `Store verified run types exactly without truncation`.
The clean disposable worktree was never edited, merged, or pushed. All work stayed on
`work/accuracy-auditor`.

The round 70 holdout was written before reading target source:
`audit_holdouts/main_round70_hidden_holdout.py` (105 rows = 90 re-bound round 67, 68 and
69 rows + 15 new round 70 rows). After opening the target, only row mechanics were
aligned (skill seeds use skill name = run type; the recording row calls
`_apply_outcome` and `save_memory`; the loader row reads `type` only because the ledger
has no `skill` key). No security assertion was weakened. The pre-read copy was kept in
`/tmp/r70/holdout_original_before_source_read.py`.

Final full holdout run: `SUMMARY 104/105 PASS`, `RC=1` (`/tmp/r70/holdout_full.log`).
The one failure is `R70_F64_outer_whitespace`: outer whitespace handling changed.

## Findings

| # | Claim | Result | Evidence |
| --- | --- | --- | --- |
| 1 | 64-char rule applies to the raw type before cleaning | **CONFIRMED** | `_verified_type_key` (`selfdev.py:130-147`) checks `len(value) > 64` on the raw value and then matches the stripped, lowercased text against `_VERIFIED_TYPE_RE`. A 65-char type is refused. A raw 64-char value with padding is also refused, because the padding counts before strip. See Defect 1. |
| 2 | Valid 64-char type keeps verified label and backing record | **CONFIRMED** | `R70_F64_keeps_label_record`: type `"a"*60 + "AAAA"`, run `passed_verified`, evidence `passed_verified`, passed `true`, stored type length 64, skill successes 2, known true, ledger keeps full 64 type, no receipt minted. `R70_F64_load_memory` same through `load_memory`. |
| 3 | 65-char type refused with no label and no receipt, stored uncut | **CONFIRMED** | `R70_65_refused_no_cut`: rc `(0,0)`, run `passed_unverified`, passed `false`, successes 0, known false, repaired, idempotent, no 60-char shortened type in memory or ledger, no receipt. `R70_65_outer_whitespace_refused`: same. `R70_D64_ledger_has_65`, `R70_65_ledger_has_64`, `R70_D64_without_ledger`: all downgrade cleanly. |
| 4 | Two distinct long types sharing first 60 chars stay separate in ledger, state, skill record | **CONFIRMED** | `R70_T64_two_types_distinct_state_ledger_skill`: `"a"*60+"AAAA"` and `"a"*60+"BBBB"` both kept full (memory lengths `[64, 64]`, ledger `[64, 64]`), distinct, both skill records kept full and verified, idempotent. `R70_T70_two_types_no_cut_collision`: two 68-char types sharing 60 chars refused, stored full and distinct (lengths `[68, 68]`), no 60-char cut, no collision. |
| 5 | Round 69 separator and allow-list rules still hold | **CONFIRMED** | All 90 re-bound rows PASS: round 67 (`W_*` 12, `E_*` 13, `G_*` 15, `RB_K57_*` 8, `RB_L1`, `RB_L3`), all round 68 rows including `P_long_type`, `P_trailing_dot`, `P_leading_dot`, `P_dotdot`, and round 69 boundary rows. Two bad-shape types still refused; six allowed types (`implement`, `rename-function`, `verify_ci`, `self-check`, `nav2.core`, `a_b-c.d`) keep `passed_verified`. |
| 6 | Outer whitespace handling unchanged | **FAIL (changed)** | `R70_F64_outer_whitespace` (`"\t  " + "a"*60 + "AAAA" + " \r\n"`) is refused (`passed_unverified`, passed `false`). Round 69 stripped outer whitespace before the length check and stored the stripped value. See Defect 1. |
| 7 | Stored byte for byte in `_load_verified_ledger`, `_prepare_verified_ledger`, `_normalize_state`, downgrade checks, run recording | **MOSTLY CONFIRMED; 3 gaps** | Loader (`selfdev.py:191`) stores `type_name` raw; prepare (`:318`) uses `_verified_type_key(raw_type)` raw and skill name raw (`:339`); normalize stores raw `task_type` (`:426`) and raw skill name (`:474`); downgrade check passes raw value (`:379`); `_apply_outcome` stores raw `task_type` (`:647`). Probes `R70_T64_ledger_load_full_type_and_skill` (`[64, 64]`, 65 dropped, no cut), `R70_T64_prepare_full_type` (`[64, 64]`, run verified), `R70_T64_record_run_full_type` (recorded type length 64, ledger 64, skill key kept) PASS. Gaps: Defects 1, 2, 3. |
| 8 | Skill names stored uncut | **CONFIRMED with limit** | `R70_SKILL_long_name_uncut` (64-char skill name) keeps label, successes 2, known true, full 64 key. `R70_SKILL_two_long_names_distinct`: two 64-char skill names sharing 60 chars stay distinct (keys `[64, 64]`, ledger `[64, 64]`), both verified. An extra probe with a 70-char skill name shows the key is stored uncut (`70` chars) but the skill downgrades, because `_load_verified_ledger` (`:186`) applies the 64-char type rule to ledger entry `type`, which is also the skill name. This matches the 64-char type limit. |
| 9 | 430 tests OK | **CONFIRMED** | Suite: `Ran 430 tests in 363.331s`, `OK`, `RC=0` (`/tmp/r70/suite_default.log`). `EXPECTED_CLI_TEST_COUNT = 430` at `naroth/tests/test_naroth_cli.py:37`; new test `test_verified_run_type_is_never_truncated` at `:21300`. |
| 10 | Gate PASS bound to `5ffe122` | **CONFIRMED** | `PASS full-cli-tests: 430 tests`, `PASS self-test`, `PASS audit-55`, `PASS real-probe-36` (36 fixed, 0 fail), `PASS generalization-probe-30` (13 fixed, 17 abstain, 0 fail), all batch probes PASS, `PASS plain-ansi`, `PASS real-repo-unchanged: HEAD 5ffe122198745f085757b2ac19df2ded3152a207 (target 5ffe122198745f085757b2ac19df2ded3152a207), status and diff unchanged`, `OVERALL: PASS`, `exit code: 0`, `RC=0`; 23 PASS, 0 FAIL (`/tmp/r70/gate.log`). |
| 11 | History of the fix | **Clean** | `git log` chain: `028b3f3 -> adeded5 -> c01f895 -> 5ffe122`. `git merge-base --is-ancestor c01f895 HEAD` returns 0. Diff touches 3 files: `naroth/naroth_cli/selfdev.py`, `naroth/tests/test_naroth_cli.py`, `collaboration/laptop-coding-cli.md`. |

## Exact new-row results

| Row | Condition | Result |
| --- | --- | --- |
| `R70_F64_keeps_label_record` | `"a"*60 + "AAAA"` (64) | rc 0, run `passed_verified`, passed `true`, stored type len 64, skill successes 2, known true, ledger keeps full 64 type, no receipt |
| `R70_F64_load_memory` | same through `load_memory` | same result |
| `R70_F64_outer_whitespace` | `"\t  " + 64 valid + " \r\n"` | **FAIL**: run `passed_unverified`, passed `false`, skill downgraded, stored type keeps raw padding |
| `R70_SKILL_long_name_uncut` | 64-char skill name | `passed_verified`, successes 2, known true, full 64 key |
| `R70_SKILL_two_long_names_distinct` | two 64-char skill names sharing 60 chars | both kept full and distinct in state and ledger, both verified |
| `R70_65_refused_no_cut` | `"a"*60 + "WXYZQ"` (65) | rc `(0,0)`, `passed_unverified`, passed `false`, successes 0, known false, idempotent, no 60-char cut in memory or ledger, no receipt |
| `R70_65_outer_whitespace_refused` | padded 65-char type | same refusal result |
| `R70_D64_without_ledger` | 64-char type, no ledger | `passed_unverified`, passed `false`, successes 0, known false, no receipt |
| `R70_D64_ledger_has_65` | 64-char run, 65-char ledger type | same downgrade |
| `R70_65_ledger_has_64` | 65-char run, 64-char ledger type | same downgrade |
| `R70_T64_two_types_distinct_state_ledger_skill` | two valid 64-char types sharing 60 chars | both kept `[64, 64]` in memory, ledger and skill records; distinct; both `passed_verified`; idempotent |
| `R70_T70_two_types_no_cut_collision` | two 68-char types sharing 60 chars | refused, stored full `[68, 68]`, distinct, no 60-char cut or collision |
| `R70_T64_ledger_load_full_type_and_skill` | loader on 64 type, 64 skill name, 65 type | keeps both 64 values, drops 65, no shortened value |
| `R70_T64_prepare_full_type` | prepare pass on 64 type and 64 skill name | writes both full `[64, 64]`; self-check keeps run verified and skill successes 2 |
| `R70_T64_record_run_full_type` | `_apply_outcome` + `save_memory` with 64 type | recorded type len 64, `passed_verified`, ledger 64, skill key kept |

Boundary command rows: `P_trailing_dot` (`verify-ci.`), `P_leading_dot` (`.verify-ci`),
`P_dotdot` (`verify..ci`), `P_long_type` (20000), `P_65_type`, and the six allowed-type
rows all PASS with the same refusal/allow results as round 69.

## New defects

1. **Outer whitespace handling changed, and padded valid 64-char types are refused.**
   `naroth/naroth_cli/selfdev.py:140` checks `if not value or len(value) > 64` on the raw
   value before `strip()`, and `:146` returns the raw `value` instead of the stripped
   `text`. In round 69 the length check and returned value used the stripped text.
   Effects, all seen in real runs:
   - Padded valid 64-char type (`raw length 70`) is refused (`R70_F64_outer_whitespace`).
   - A valid short padded type is stored with its outer spaces: memory and ledger with
     `"  implement  "` load as run `type: "  implement  "`, `passed_verified`; round 69
     stored `"implement"` (`/tmp/r70/extra_probes.log`, `PAD_BOTH`).
   - A padded memory type backed by a stripped ledger type (`"  implement  "` vs
     `"implement"`) now downgrades; round 69 stripped both and kept the verified label
     (`PAD_MEM_STRIP_LEDGER`).

2. **A run type is still cut to 60 characters in `record_self_develop`.**
   `naroth/naroth_cli/selfdev.py:1401`: `gap_id = _clean_text(gap.get("id"), 60) or
   "unknown"`, then passed as `task_type=gap_id` to `_apply_outcome` at `:1430`. A
   64-char gap id (`"a"*60 + "WXYZ"`) is stored as the 60-char string `"a"*57 + "..."`
   in the run `type` and as the skill key. The run downgrades to `passed_unverified`,
   `passed: false`, no ledger entry is written, successes 0 (`/tmp/r70/extra_probes.log`,
   `SD_RECORD`). The 64-char rule does not apply to the raw gap id here.

3. **Failure record keys derived from run types are still cut to 60 characters.**
   `naroth/naroth_cli/selfdev.py:515`: `state["failures"][_clean_text(name, 60)]`.
   Two 64-char run types sharing 60 chars (`"b"*60+"AAAA"`, `"b"*60+"BBBB"`) record
   only one failure key `"b"*57 + "..."`; the failure records collide
   (`/tmp/r70/extra_probes.log`, `FAIL_KEYS`).

## Paths checked for run type and skill name write/read

- `_verified_type_key` (`:130-147`): raw length check, plain-ASCII check, stripped and
  lowercased regex check, verify-ci kind check; returns raw `value` unchanged (Defect 1).
- `_load_verified_ledger` (`:150-203`): validates entry `type` with `_verified_type_key`
  (`:186`), stores `type_name` raw (`:191`). Ledger entries carry `id`, `kind`, `type`,
  `status`, `successes`; a skill name is stored as the entry `type`. Kind is cleaned to
  30 chars. No case-folding or shortening of a valid type.
- `_run_verified_backed` (`:269-291`): compares `entry["type"] != type_name` exactly;
  validates `type_name`, ledger type, and `raw_type`; no stored change.
- `_skill_verified_backed` (`:294-302`): requires `entry["type"] == name`; no stored change.
- `_prepare_verified_ledger` (`:305-352`): run type `_verified_type_key(raw_type)` raw
  (`:318`); skill name `name` raw (`:339`); no new skill-only ledger entries; existing
  ledger entry must match name exactly to update successes. No shortening.
- `_downgrades_present` (`:360-407`): passes raw `task_type` (`:379`) and raw skill
  `name` (`:395`); no shortening.
- `_normalize_state` (`:410-522`): run type raw `task_type` (`:426`); skill key raw
  `name` (`:474`); status/strategy/tests/lesson still use `_clean_text` (not run type or
  skill name); failure keys still cut to 60 at `:515` (Defect 3).
- `_apply_outcome` (`:633-707`): run `type` raw `task_type` (`:647`); skill key is
  `run["type"]` (`:670`); `strategy` field still `_clean_text(..., 60)` at `:651` (not a
  run type).
- `record_report` (`:752-817`): task type comes from `classify_task_type(goal, strategy)`,
  which returns fixed short names; the planner strategy is not stored as a run type
  unless it is in `_STRATEGY_TYPES`.
- `record_self_check` (`:901-935`): fixed type `self-check`.
- `record_ci_verification` (`:1021-1052`): fixed type `verify-ci`.
- `record_self_develop` (`:1395-1439`): gap id cut to 60 at `:1401` (Defect 2).
- Other modules: `naroth/naroth_cli/talk.py` only calls `plan_hint` and `record_report`;
  `naroth/naroth_cli/__main__.py` only calls `record_ci_verification` and
  `run_self_check_cli`. No other module writes or reads memory, ledger, run type, or
  skill name.

## Commands

```
cd /workspace/chats/eb582d49656218e72cab2998
git rev-parse FETCH_HEAD
GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='*' \
  git worktree add --detach /tmp/r70/target 5ffe122198745f085757b2ac19df2ded3152a207
GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='*' \
  python3 -B audit_holdouts/main_round70_hidden_holdout.py --checkout /tmp/r70/target
cd /tmp/r70/target/naroth && env -u COLUMNS -u LINES PYTHONDONTWRITEBYTECODE=1 \
  PYTHONPATH=/tmp/r70/target/naroth:/tmp/r70/target/naroth/tests \
  HOME=/tmp/r70/home_default python3 -B -m unittest -q tests.test_naroth_cli
cd /tmp/r70/target/naroth-cli && env GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory \
  GIT_CONFIG_VALUE_0='*' NAROTH_GATE_EXPECT_COMMIT=5ffe122198745f085757b2ac19df2ded3152a207 \
  PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py
```

## Readiness

Previous round: **968/1000**.

- Round 69 residual closed: valid 64-char type keeps its verified label and full backing
  record; 65-char type is refused with no label, no receipt, and no 60-char cut; two
  valid 64-char and two overlong types sharing 60 chars stay separate and uncut; loader,
  prepare, state normalization, downgrade checks, and `_apply_outcome` keep full 64-char
  values; 64-char skill names are uncut and distinct; all 90 re-bound rows pass; suite
  430 tests OK and gate PASS bound to `5ffe122`: **+2**.
- New outer whitespace regression (padded 64-char type refused; padded short type keeps
  spaces; padded memory with stripped ledger downgraded), with
  `R70_F64_outer_whitespace` failing: **-1**.
- Remaining 60-char cuts on type-derived values: `record_self_develop` gap id
  (`selfdev.py:1401`) and failure record keys (`selfdev.py:515`), with real-probe
  evidence of cut and collision: **-1**.
- Docker path still not runnable here (untested): carried, unchanged.

**968/1000** (`968 + 2 - 1 - 1 = 968`).

## What could not be verified

- A live isolated Docker pass minting its backing record (Docker not available).
- A live authenticated GitHub read for `verify-ci` (no network/token path by design).
- Crash/power-loss atomicity of the ledger and memory replace.
- Protection against a same-user attacker who can write both owner-only files.
- Root/sudo, non-Linux, and exhaustive JSON-shape/length fuzzing.
- A skill name over 64 characters with a working backing record: the ledger loader
  applies the 64-char type rule to the ledger `type` field, so such a skill is stored
  uncut in memory but cannot keep a verified label.
