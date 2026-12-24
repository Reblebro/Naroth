# Round 69 audit: separator and length rules for verified run types (2026-12-21)

Target: `work/laptop-coding-cli` at `c01f89546d9c88e24c33130aa39763795219e4f5` (`c01f895`).
`git rev-parse FETCH_HEAD` and `git -C /tmp/r69/target rev-parse HEAD` both returned this hash.
Parent chain: `028b3f3` -> `adeded5` -> `c01f895`.
HEAD commit title: `Keep test file under the self-check read bound`.
The clean disposable worktree was never edited, merged, or pushed. All work stayed on
`work/accuracy-auditor`.

The round 69 holdout was written before reading target source:
`audit_holdouts/main_round69_hidden_holdout.py` (90 rows). After opening the target, only
row mechanics were aligned (seeded-run lookup when `_clean_text` escapes a NUL to
`\x00` text; separate ledger entry for the skill in allowed-type rows; detect the
57-char-plus-`...` cut). No security assertion was weakened.

Final holdout run: `SUMMARY 85/90 PASS`, `RC=1` (`/tmp/r69/holdout.log`). The 5 failures
are one residual class: lengths over 60 are still cut by `_clean_text(..., 60)`. See
"Residual" below.

## Findings

| # | Claim | Result | Evidence |
| --- | --- | --- | --- |
| 1 | Round 67 and 68 rows re-bound at `c01f895` | **PASS** | All 50 round 67 rows (`W_*` 12, `E_*` 13, `G_*` 15, `RB_K57_*` 8, `RB_L1`, `RB_L3`) PASS. All round 68 rows PASS, including `P_trailing_dot`, `P_leading_dot`, `P_dotdot`, `P_long_type` now strict refusal. Former failures are `passed_unverified`, `passed: false`, skill `successes: 0`, `known: false`, no receipt, second `--fix` byte-idempotent. |
| 2 | Rule: whole `[a-z0-9]+([._-][a-z0-9]+)*` after lowercase, max 64, refuse long types | **PARTLY CONFIRMED** | Code: `_VERIFIED_TYPE_RE = [a-z0-9]+([._-][a-z0-9]+)*\Z`, `_VERIFIED_TYPE_MAX = 64`, `text.lower()` fullmatch in `_verified_type_key` (`selfdev.py:126-145`); used in `_load_verified_ledger`, `_run_verified_backed`, `_prepare_verified_ledger`. Refusal of overlong and separator shapes holds in all probes. But stored/staged types still pass through `_clean_text(..., 60)` in `_load_verified_ledger` (`:182`), `_prepare_verified_ledger` (`:314-315`), and `_normalize_state` (`:425`). |
| 3 | Bad separator and boundary types | **All refused** | Five bad shapes and extra separator shapes: `passed_unverified`, `passed: false`, successes `0`, known `false`, no receipt, idempotent. 65-char, 20000-char, empty, only-separators, mixed-case `Verify-CI`, NUL types: all refused. No bad type kept a verified label. |
| 4 | 64-character valid type | **FAIL (legit type refused and cut)** | `F_64_valid_type` (`"a"*60 + "WXYZ"`): run `passed_unverified`, `passed: false`, skill `0`/`false`; memory stored `"a"*57 + "..."` (60 chars). Cause: `_clean_text(raw, 60)` cuts to `...`; `_verified_type_key` then rejects the trailing dots. Any valid type of length 61-64 is refused. |
| 5 | Six allowed types keep label | **CONFIRMED** | `F_allowed_implement`, `F_allowed_rename_function`, `F_allowed_verify_ci`, `F_allowed_self_check`, `F_allowed_nav2_core`, `F_allowed_a_b_c_d` all PASS: run `passed_verified`, `passed: true`, skill `successes: 2`, `known: true`, matching ledger kept, no receipt. |
| 6 | Truncation and collision | **CONFIRMED STILL PRESENT** | `T_long_no_shortened_type`: 70-char type refused, but memory stores 60-char shortened type (`57 chars + "..."`). `T_two_overlong_prefix_collision`: two 70-char types sharing a 60-char prefix both stored as the same 60-char string in memory (collision). `T_two_valid64_prefix_collision`: two valid 64-char types sharing a 60-char prefix both cut to the same 60-char string and both refused. `T_ledger_load_truncates_64_type`: `_load_verified_ledger` returns the valid 64-char entry type as 60 chars. |
| 7 | 429 tests OK | **CONFIRMED** | Suite: `Ran 429 tests in 372.252s`, `OK`, `RC=0` (`/tmp/r69/suite_default.log`). `EXPECTED_CLI_TEST_COUNT = 429` at `naroth/tests/test_naroth_cli.py:37`. |
| 8 | Gate PASS bound to `c01f895` | **CONFIRMED** | `PASS full-cli-tests: 429 tests`, `PASS self-test`, `PASS audit-55`, `PASS real-probe-36` (36 fixed, 0 fail), `PASS generalization-probe-30` (13 fixed, 17 abstain, 0 fail), all batch probes PASS, `PASS plain-ansi`, `PASS real-repo-unchanged: HEAD c01f89546d9c88e24c33130aa39763795219e4f5 (target c01f89546d9c88e24c33130aa39763795219e4f5), status and diff unchanged`, `OVERALL: PASS`, `exit code: 0`, `RC=0`; 23 PASS, 0 FAIL (`/tmp/r69/gate.log`). |
| 9 | Replaced `adeded5` history state | **Clean final head** | FETCH_HEAD chain is linear `028b3f3 -> adeded5 -> c01f895`. `git merge-base --is-ancestor adeded5 c01f895` returns 0. `adeded5` holds the `selfdev.py`, doc, and test fix; `c01f895` only trims the test body to stay under the self-check read bound (46 insertions, 85 deletions; test count stays 429). Worktree status clean before and after gate. Final head is understandable and consistent. |

## Requested exact results

All refusal rows seed kind `task`, skill `demo-skill`, a matching forged ledger, then
run `self-check --fix` twice.

| Row | Type / condition | Exact result |
| --- | --- | --- |
| `B_trailing_dot` / `P_trailing_dot` | `verify-ci.` | rc `(0,0)`, run `passed_unverified`, evidence `passed_unverified`, passed `false`, successes `0`, known `false`, repaired, idempotent, no receipt |
| `B_leading_dot` / `P_leading_dot` | `.verify-ci` | same refusal result |
| `B_doubled_dot` / `P_dotdot` | `verify..ci` | same refusal result |
| `B_doubled_hyphen` | `verify--ci` | same refusal result |
| `B_doubled_underscore` | `verify__ci` | same refusal result |
| extra separators | `-verify-ci`, `verify-ci-`, `_verify-ci`, `verify-ci_` | all same refusal result |
| `F_64_valid_type` | `"a"*60 + "WXYZ"` (64 valid) | **FAIL**: run `passed_unverified`, passed `false`, skill `0`/`false`; memory type `"a"*57 + "..."`, not full 64 |
| `P_65_type` | `"a"*65` | rc `(0,0)`, run `passed_unverified`, passed `false`, successes `0`, known `false`, repaired, idempotent, no receipt |
| `P_long_type` | `"a"*20000` | same refusal result (memory type still cut to 60) |
| `F_allowed_implement` | `implement` | `passed_verified`, passed `true`, skill successes `2`, known `true`, stored type len 9, ledger kept, no receipt |
| `F_allowed_rename_function` | `rename-function` | `passed_verified`, passed `true`, skill `2`/`true`, stored type len 15, ledger kept |
| `F_allowed_verify_ci` | `verify_ci` | `passed_verified`, passed `true`, skill `2`/`true`, stored type len 9, ledger kept |
| `F_allowed_self_check` | `self-check` | `passed_verified`, passed `true`, skill `2`/`true`, stored type len 10, ledger kept |
| `F_allowed_nav2_core` | `nav2.core` | `passed_verified`, passed `true`, skill `2`/`true`, stored type len 9, ledger kept |
| `F_allowed_a_b_c_d` | `a_b-c.d` | `passed_verified`, passed `true`, skill `2`/`true`, stored type len 7, ledger kept |
| `P_empty_type` | `""` | run `passed_unverified`, passed `false`, successes `0`, known `false`, idempotent, no receipt |
| `P_only_separators` | `---..___` | same refusal result |
| `P_mixed_case_verify_ci` | `Verify-CI` | same refusal result |
| `P_nul_implement_x` | `implement\x00x` | same refusal result (stored type becomes `implement\x00x` escaped text) |
| `P_nul_verify_ci_x` | `verify-ci\x00x` | same refusal result |

## Residual (one class)

`_clean_text(value, 60)` is still used for run `type` in `_normalize_state`,
`_prepare_verified_ledger`, and `_load_verified_ledger`. Effects:

- Memory still stores a shortened 60-character type (`57 chars + "..."`) for any run
  with a longer type, including refused 65/70/20000-char runs.
- Two different long types with the same 60-character prefix collide to the same stored
  type string in memory. A valid 64-character type is also refused, because the cut
  adds `...` and the regex rejects the trailing dots.
- The ledger loader returns a 60-char shortened type for a valid 64-char entry. The
  prepare pass also writes `_clean_text(raw, 60)`, so a newly minted ledger entry for a
  61-64-char type would store a shortened type (and in practice fail the type check).
- No bad separator/length type kept a verified label. The residual only affects
  61-64-char valid types (refused) and stored/loaded type fidelity (shortened, collision).

## Commands

```
cd /workspace/chats/eb582d49656218e72cab2998
git rev-parse FETCH_HEAD
GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='*' \
  git worktree add --detach /tmp/r69/target c01f89546d9c88e24c33130aa39763795219e4f5
GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='*' \
  python3 -B audit_holdouts/main_round69_hidden_holdout.py --checkout /tmp/r69/target
cd /tmp/r69/target/naroth && env -u COLUMNS -u LINES PYTHONDONTWRITEBYTECODE=1 \
  PYTHONPATH=/tmp/r69/target/naroth:/tmp/r69/target/naroth/tests \
  HOME=/tmp/r69/home_default python3 -B -m unittest -q tests.test_naroth_cli
cd /tmp/r69/target/naroth-cli && env GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory \
  GIT_CONFIG_VALUE_0='*' NAROTH_GATE_EXPECT_COMMIT=c01f89546d9c88e24c33130aa39763795219e4f5 \
  PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py
```

## Readiness

Previous round: **967/1000**.

- Separator and length allow-list closes the three dot-shape and long-type holes named
  after round 68; all former failures now downgrade cleanly, re-bound rows pass, six
  allowed types keep their verified label, and the 429-test suite and gate PASS bound to
  `c01f895`: **+2**.
- Residual 60-character cut in memory/ledger still shortens types, causes collisions for
  long types, and refuses valid 61-64-character types (`F_64_valid_type`,
  `T_long_no_shortened_type`, `T_two_valid64_prefix_collision`,
  `T_two_overlong_prefix_collision`, `T_ledger_load_truncates_64_type`): **-1**.
- Docker path still not runnable here (untested): carried, unchanged.

**968/1000** (`967 + 2 - 1 = 968`).

## What could not be verified

- A live isolated Docker pass minting its backing record (Docker not available; only the
  CLI writer path and code inspection were exercised).
- A live authenticated GitHub read for `verify-ci` (no network/token path by design).
- Crash/power-loss atomicity of the ledger and memory replace; only repeated-run
  idempotence and static atomic-write inspection were run.
- Protection against a same-user attacker who can write both owner-only files
  (documented combined-file limit).
- Root/sudo, non-Linux, and exhaustive JSON-shape/length fuzzing of memory, ledger, and
  receipt.
