# Round 66 audit: cased and trimmed `verify-ci` run type (2026-12-21)

Target: `work/laptop-coding-cli` at `4506868e0408ea7403ee67feda678cc2fb354dad` (`4506868`).
`git rev-parse FETCH_HEAD` and `git -C /tmp/r66/target rev-parse HEAD` both returned this hash.
Parent: `e52d8970fa08d4a9e98ca4ce02a13f28c26f67e7` (`e52d897`).
HEAD commit title: `Refuse cased verify-ci run types in self-development memory`.
The clean disposable worktree was never edited, merged, or pushed. All work stayed on
`work/accuracy-auditor`.

The round 66 holdout was written and compiled before reading target source:
`audit_holdouts/main_round66_hidden_holdout.py`. After opening the target, only two
test-fixture lookups were fixed for cleaned skill names (a trimmed skill key is
stored under its cleaned name); assertions were not weakened. The final skill check
scans every skill entry for positive or verified labels. Re-bound rows were re-bound
to `4506868` by rebinding module globals and function defaults before each row.

Final holdout run: `SUMMARY 24/25 PASS`, `RC=1` (log `/tmp/r66/holdout4.log`).
The one failure is `G_trim_nonci`, one real residual edge-case defect below.

## Findings

| # | Claim | Result | Evidence |
| --- | --- | --- | --- |
| 1 | A run whose `type` trims and casefolds to `verify-ci`, under a non-CI `kind`, must end `passed_unverified` with `passed: false`, no skill, no promotion, no receipt minted, with lower, upper and mixed casing and a matching forged ledger entry, in memory load, `self-check --fix`, and a second `--fix` | **CONFIRMED for letter case and space trimming; one control-character edge case fails** | `G_load_lower`, `G_fix_lower`, `G_nonci_lower`; `G_load_mixed_Verify_CI`, `G_fix_mixed_Verify_CI`, `G_nonci_mixed_Verify_CI`; `G_load_mixed_verify_Ci`, `G_fix_mixed_verify_Ci`, `G_nonci_mixed_verify_Ci`; `G_load_upper`, `G_fix_upper`, `G_nonci_upper`; `G_trim_load`, `G_trim_fix` (type `"  Verify-CI  "`): all PASS. Load rows: `load_rc=0`, run `status=passed_unverified`, `evidence=passed_unverified`, `passed=False`, `successes=0`, `known=False`, no `passed_verified` literal, `receipt_minted=False`. Fix rows: rc `(0,0)` for first and second `--fix`, same state, memory repaired, byte-idempotent, `receipt_minted=False` (no `ci-verification.json`). `G_trim_nonci` (type `"\tVERIFY-ci "`, kind `task`, skill `demo-skill`, matching forged ledger): **FAIL** — run stays `evidence=passed_verified`, `status=passed_verified`, `passed=true` (see below). Code: `_run_verified_backed` rejects a type that folds to verify-ci (`selfdev.py:239-240`); `_prepare_verified_ledger` skips such a run (`:270-271`). |
| 2 | Re-bound round 65 `K_skillname_*` (4) and `K_ci_*` (4) rows, plus `L1` and `L3`, at this commit | **CONFIRMED** | All 10 re-bound rows PASS. `RB_K57_skillname_lower`, `RB_K57_skillname_mixed_Verify_CI`, `RB_K57_skillname_mixed_verify_Ci`, `RB_K57_skillname_upper`: rc 0, `successes=0`, `known=False`, repaired. `RB_K57_ci_lower`, `RB_K57_ci_mixed_Verify_CI`, `RB_K57_ci_mixed_verify_Ci`, `RB_K57_ci_upper`: rc 0, second run rc 0, `successes=0`, `known=False`, repaired, byte-idempotent. `RB_L1`: rc 0, `successes=0`, `known=false`, `passed=false`, run `passed_unverified`, repaired, idempotent. `RB_L3`: rc 0, `successes=0`, `known=False`, repaired. |
| 3 | 426 test claim and gate PASS claim match at this commit | **CONFIRMED** | `naroth/tests/test_naroth_cli.py:37` has `EXPECTED_CLI_TEST_COUNT = 426`. Suite: `Ran 426 tests in 292.402s`, `OK`, `RC=0` (`/tmp/r66/suite_default.log`). Gate with `NAROTH_GATE_EXPECT_COMMIT=4506868e0408ea7403ee67feda678cc2fb354dad`: `PASS full-cli-tests: 426 tests`, `PASS self-test: NAROTH SELF-TEST PASSED`, `PASS audit-55`, all probes PASS, `PASS plain-ansi`, `PASS real-repo-unchanged: HEAD 4506868e0408ea7403ee67feda678cc2fb354dad (target 4506868e0408ea7403ee67feda678cc2fb354dad), status and diff unchanged`, `OVERALL: PASS`, `exit code: 0`, `RC=0` (`/tmp/r66/gate.log`). |

## Residual defect

**A run `type` with a control character (tab) keeps `passed_verified` (minor, `G_trim_nonci`).**
The round 66 note says "A memory run whose `type` trims and folds to `verify-ci` is
never backed under any `kind`" (`collaboration/laptop-coding-cli.md:623`). In code,
`_clean_text` runs `theme.sanitize_text` before whitespace collapse, and
`theme.sanitize_text("\tVERIFY-ci ")` returns the literal text `\x09VERIFY-ci`
(backslash, `x`, `0`, `9`), because the tab is escaped, not trimmed
(`selfdev.py:64-71`). `_kind_key` then sees `"\\x09verify-ci"`, not `"verify-ci"`.
With memory run `kind: "task"`, `type: "\tVERIFY-ci "` and a hand-written ledger
entry with the same cleaned kind/type, `_run_verified_backed` returns true
(`selfdev.py:231-243`) and the run keeps `evidence: "passed_verified"`,
`status: "passed_verified"`, `passed: true` after `self-check --fix` rc 0. The
`demo-skill` skill is still downgraded to `successes: 0`, `known: false`, and no
receipt is minted. Plain spaces trim correctly (`"  Verify-CI  "` downgrades). This
needs both owner-only files (combined-file limit). The doc wording is slightly
overbroad: it should say that trims apply after control characters are removed or
escaped, or the type check should also compare the sanitized text.

## Doc check

- Line 623 says the run type that "trims and folds to `verify-ci`" is never backed;
  true for letter case and plain spaces, false for a tab that sanitizes to `\x09`.
- Line 367 and earlier wording are unchanged from round 65 and still match the code.

## Commands

```
cd /workspace/chats/eb582d49656218e72cab2998
git rev-parse FETCH_HEAD
GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='*' \
  git worktree add --detach /tmp/r66/target 4506868e0408ea7403ee67feda678cc2fb354dad
python3 -B audit_holdouts/main_round66_hidden_holdout.py --checkout /tmp/r66/target
cd /tmp/r66/target/naroth && env -u COLUMNS -u LINES PYTHONDONTWRITEBYTECODE=1 \
  PYTHONPATH=/tmp/r66/target/naroth:/tmp/r66/target/naroth/tests \
  HOME=/tmp/r66/home_default python3 -B -m unittest -q tests.test_naroth_cli
cd /tmp/r66/target/naroth-cli && env GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory \
  GIT_CONFIG_VALUE_0='*' NAROTH_GATE_EXPECT_COMMIT=4506868e0408ea7403ee67feda678cc2fb354dad \
  PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py
```

## Readiness

Previous round: **964/1000**.

- Cased `verify-ci` run type now refused under any kind. The four former
  `K_skillname_*` rows now pass; new lower/mixed/upper load, `--fix`, and non-CI
  promotion rows pass with `passed_unverified`, `passed: false`, no skill, no
  promotion, no receipt minted: **+2**.
- Residual control-character trim gap: a tab in the `type` is escaped to `\x09`
  before trimming, so the run keeps the verified label with a matching forged
  ledger entry under a non-CI kind (skill refused, no promotion; doc wording
  slightly overbroad): **-1**.
- Full suite (426 tests OK) and gate PASS bound to `4506868`: matches the claim.
- Docker path still not runnable here (untested): carried, unchanged.

**965/1000** (`964 + 2 - 1 = 965`).

## What could not be verified

- A live isolated Docker pass minting its backing record (Docker not available; only
  synthetic report tests and code inspection).
- A live authenticated GitHub read for `verify-ci` (the command has no network/token
  path by design).
- Crash/power-loss atomicity of the ledger and memory replace; only concurrent
  race and static atomic-write inspection were run.
- Protection against a same-user attacker who can write both owner-only files
  (documented combined-file limit).
- Root/sudo, non-Linux, and exhaustive JSON-shape fuzzing of the ledger and receipt.
