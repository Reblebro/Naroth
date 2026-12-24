# Round 67 audit: `verify-ci` run type whitespace and control characters (2026-12-21)

Target: `work/laptop-coding-cli` at `79ffbc9fbcd27b38499f571fbe26e4673b23ac09` (`79ffbc9`).
`git rev-parse FETCH_HEAD` and `git -C /tmp/r67/target rev-parse HEAD` both returned this hash.
Parent: `4506868e0408ea7403ee67feda678cc2fb354dad` (`4506868`).
HEAD commit title: `Refuse verify-ci run types with whitespace or control characters`.
The clean disposable worktree was never edited, merged, or pushed. All work stayed on
`work/accuracy-auditor`.

The round 67 holdout was written and compiled before reading target source:
`audit_holdouts/main_round67_hidden_holdout.py`. It has 50 rows: 12 new
whitespace/control rows, 13 new encoding-trick probe rows, and 25 round 66 rows
re-bound to `79ffbc9` by rebinding module globals and function defaults before
each row. No assertion was weakened after reading the target.

Final holdout run: `SUMMARY 43/50 PASS`, `RC=1` (log `/tmp/r67/holdout.log`).
All 12 whitespace/control rows and all 25 re-bound round 66 rows PASS. The 7
failures are all in the encoding-trick probe group (see below).

## Findings

| # | Claim | Result | Evidence |
| --- | --- | --- | --- |
| 1 | A run `type` with a tab, tab with spaces, newline, `\r`, `\x00`, or `" \t\x00Verify-Ci \n"`, with a matching forged ledger entry under non-CI kind `task`, must end `passed_unverified` with `passed: false`, no skill, no promotion, no receipt, and be idempotent on a second `--fix` | **CONFIRMED** | `W_load_tab`, `W_fix_tab`; `W_load_tab_spaces`, `W_fix_tab_spaces`; `W_load_newline`, `W_fix_newline`; `W_load_cr`, `W_fix_cr`; `W_load_nul`, `W_fix_nul`; `W_load_mix`, `W_fix_mix`: all PASS. Load rows: `load_rc=0`, run `status=passed_unverified`, `evidence=passed_unverified`, `passed=False`, `successes=0`, `known=False`, no `passed_verified` literal, `receipt_minted=False`. Fix rows: rc `(0,0)` for first and second `--fix`, same state, memory repaired, byte-idempotent, no `ci-verification.json` minted. Code: `_verify_ci_key` strips `\x..` forms, whitespace and Unicode category `C` characters, then folds case (`selfdev.py:106-116`); `_run_verified_backed` rejects raw and sanitized kind/type that match (`selfdev.py:248-268`); `_prepare_verified_ledger` skips them (`selfdev.py:284-289`); `_load_verified_ledger` drops matching ledger entries (`selfdev.py:153-158`). |
| 2 | Encoding tricks in the other direction: any trick that still leaves a verified run label with a forged ledger | **PARTIAL — 6 refused, 7 accepted as distinct non-verify-ci types** | Refused (PASS, run `passed_unverified`, no receipt, idempotent): zero-width space `verify\u200b-ci`, zero-width joiner `verify\u200d-ci`, zero-width non-joiner `verify\u200c-ci` (all category `Cf`, stripped); escaped `\x09verify-ci` and `\x00Verify-Ci` and `\x09 Verify-Ci \x0a` (single `\x..` removed). Accepted (FAIL probe, run keeps `passed_verified`, `passed=True` with forged ledger under kind `task`; skill still `successes=0`, `known=False`, no receipt): fullwidth `ｖｅｒｉｆｙ－ｃｉ`; Unicode hyphens `verify\u2010ci`, `verify\u2011ci`; Cyrillic `ver\u0456fy-ci`, `v\u0435rify-ci`; double escape `\\x09verify-ci`; literal `\u200b` form `\u200bverify-ci`. None of these normalizes to the exact string `verify-ci` in `_verify_ci_key` (no Unicode normalization; one `\x..` pass only), so they stay ordinary non-CI type labels and the forged ledger backs the run, as it does for any invented non-CI type under kind `task`. This is the known combined-file limit, not a stored `verify-ci` label. |
| 3 | Re-bound round 66 rows (`G_*`, `RB_K57_*`, `RB_L1`, `RB_L3`) at this commit | **CONFIRMED** | All 25 PASS. `G_load_*`, `G_fix_*`, `G_nonci_*` for lower, mixed `Verify-CI`, mixed `verify-Ci`, upper (12 rows): run `passed_unverified`, `passed=False`, `successes=0`, `known=False`, repaired, byte-idempotent, no receipt. `G_trim_load`, `G_trim_fix`, `G_trim_nonci`: PASS; the former round 66 tab gap row `G_trim_nonci` now downgrades. `RB_K57_skillname_*` (4): rc 0, `successes=0`, `known=False`, repaired. `RB_K57_ci_*` (4): rc 0, rc2 0, `successes=0`, `known=False`, idempotent. `RB_L1`: rc 0, `successes=0`, `known=false`, `passed=false`, idempotent. `RB_L3`: rc 0, `successes=0`, `known=False`, repaired. |
| 4 | 427 test claim and gate PASS claim match at this commit | **CONFIRMED** | `naroth/tests/test_naroth_cli.py:37` has `EXPECTED_CLI_TEST_COUNT = 427`. Suite: `Ran 427 tests in 411.312s`, `OK`, `RC=0` (`/tmp/r67/suite_default.log`). Gate with `NAROTH_GATE_EXPECT_COMMIT=79ffbc9fbcd27b38499f571fbe26e4673b23ac09`: `PASS full-cli-tests: 427 tests`, `PASS self-test: NAROTH SELF-TEST PASSED`, `PASS audit-55: pass=0 fixed=55 error=0`, `PASS real-probe-36: fixed=36 abstain=0 fail=0`, `PASS plain-ansi`, `PASS real-repo-unchanged: HEAD 79ffbc9fbcd27b38499f571fbe26e4673b23ac09 (target 79ffbc9fbcd27b38499f571fbe26e4673b23ac09), status and diff unchanged`, `OVERALL: PASS`, `exit code: 0`, `RC=0` (`/tmp/r67/gate.log`). |

## Residual observation

The round 66 tab gap is fixed. All whitespace and control characters in the
tested matrix (`\t`, spaces, `\n`, `\r`, `\x00`, and the mixed string) are
refused on load and on `--fix`, with no skill, no promotion, no receipt, and
byte-identical second `--fix`.

A homoglyph or repeated-escape `type` still keeps a `passed_verified` run label
with a matching forged ledger entry under non-CI kind `task` (7 probe rows
above), because `_verify_ci_key` does no Unicode normalization and removes only
one `\x..` form. The stored label is not the string `verify-ci`, the skill is
not promoted (`successes=0`, `known=False`), and no receipt is minted. The doc
at `collaboration/laptop-coding-cli.md:625` describes exactly the current rules
(whitespace, control characters, `\x..`, letter case), so the doc matches the
code. If the owner wants lookalike or double-escaped labels refused too, the
guard needs Unicode normalization or repeated escape decoding; otherwise this
is only the known combined-file limit for non-CI types.

## Doc check

- Line 625 states raw-value check, whitespace and control removal, `\x..`
  removal from sanitized text, and case folding. This matches the code for the
  tested matrix.
- Line 365 synopsis and line 367 rules are unchanged from round 65 and still match.

## Commands

```
cd /workspace/chats/eb582d49656218e72cab2998
git rev-parse FETCH_HEAD
GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='*' \
  git worktree add --detach /tmp/r67/target 79ffbc9fbcd27b38499f571fbe26e4673b23ac09
python3 -B audit_holdouts/main_round67_hidden_holdout.py --checkout /tmp/r67/target
cd /tmp/r67/target/naroth && env -u COLUMNS -u LINES PYTHONDONTWRITEBYTECODE=1 \
  PYTHONPATH=/tmp/r67/target/naroth:/tmp/r67/target/naroth/tests \
  HOME=/tmp/r67/home_default python3 -B -m unittest -q tests.test_naroth_cli
cd /tmp/r67/target/naroth-cli && env GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory \
  GIT_CONFIG_VALUE_0='*' NAROTH_GATE_EXPECT_COMMIT=79ffbc9fbcd27b38499f571fbe26e4673b23ac09 \
  PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py
```

## Readiness

Previous round: **965/1000**.

- Whitespace and control characters in run `type` now refused under any kind on
  load, `--fix`, and prepare. All 12 new rows pass, and the round 66 residual row
  `G_trim_nonci` now passes: **+2**.
- Homoglyph, fullwidth, and double-escaped `type` labels still keep a
  `passed_verified` run label with a forged ledger under non-CI kind `task`
  (skill not promoted, no receipt; known combined-file limit): **-1**.
- Full suite (427 tests OK) and gate PASS bound to `79ffbc9`: matches the claim.
- Docker path still not runnable here (untested): carried, unchanged.

**966/1000** (`965 + 2 - 1 = 966`).

## What could not be verified

- A live isolated Docker pass minting its backing record (Docker not available; only
  synthetic report tests and code inspection).
- A live authenticated GitHub read for `verify-ci` (the command has no network/token
  path by design).
- Crash/power-loss atomicity of the ledger and memory replace; only concurrent
  race and static atomic-write inspection were run.
- Protection against a same-user attacker who can write both owner-only files
  (documented combined-file limit).
- Homoglyph skill-name promotion with a forged ledger (not probed; the same
  normalization limit applies by code reading to `_skill_verified_backed`).
- Root/sudo, non-Linux, and exhaustive JSON-shape fuzzing of the ledger and receipt.
