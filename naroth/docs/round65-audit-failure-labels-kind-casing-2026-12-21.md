# Round 65 audit: failure labels, kind casing, and doc wording (2026-12-21)

Target: `work/laptop-coding-cli` at `e52d8970fa08d4a9e98ca4ce02a13f28c26f67e7` (`e52d897`).
`git rev-parse FETCH_HEAD` and `git -C /tmp/r65/target rev-parse HEAD` both returned this hash.
Parent: `1b8950aa927dea2eb02ba6a88d44f3af6f3b8af9` (`1b8950a`).
HEAD commit title: `Harden failure labels and kind casing in self-development memory`.
The clean disposable worktree was never edited, merged, or pushed. All work stayed on
`work/accuracy-auditor`.

The round 65 holdout was written and compiled before reading target source:
`audit_holdouts/main_round65_hidden_holdout.py`. After opening the target, only the
D3 behavior probe was changed from a non-CI promotion probe to a real `verify-ci`
commit-match probe; no assertion was weakened. The earlier rows were re-bound to
`e52d897` by rebinding module globals and function defaults before each row.

Final holdout run: `SUMMARY 35/39 PASS`, `RC=1` (log `/tmp/r65/holdout.log`).
The four failures are the four `K_skillname_*` rows, one real residual defect below.

## Findings

| # | Claim | Result | Evidence |
| --- | --- | --- | --- |
| 1 | Failure-only memory with `evidence: "passed_verified"` downgrades on load and on `self-check --fix`, leaves no verified label and no skill, and stays the same on a second run | **CONFIRMED** | `F1`: `self-check --fix` rc 0, failure evidence `passed_unverified`, `skills={}`, memory rewritten, second run rc 0 and byte-identical. `F2`: Python `selfdev.load_memory` rc 0 returned failure evidence `passed_unverified`, `skills={}`, no `passed_verified` literal. `F3`: plain `self-check` rc 0 did not surface the label, then `--fix` rc 0 cleaned it, second `--fix` rc 0 byte-identical. Code: `_downgrades_present` scans failures `selfdev.py:344-353`; failure normalization downgrades `:455-460`; `load_memory` saves when downgrades exist `:493-497`. |
| 2 | No letter case of `verify-ci` kind backs a verified run or skill; a skill named `verify-ci` stays refused in every casing (mixed and uppercase in both files) | **PARTIAL — kind and skill name fixed; cased type on a non-CI run still keeps the label** | `K_ci_lower`, `K_ci_mixed_Verify_CI`, `K_ci_mixed_verify_Ci`, `K_ci_upper`: forged memory, receipt and ledger all cased, `self-check --fix` rc 0, `successes: 0`, `known: false`, repaired, second run byte-identical. `K_skill_*` (skill key `verify-ci`, cased kind/type in memory, receipt, ledger): all rc 0, `successes: 0`, `known: false`. `K_nonci_ledger_*` (non-CI skill `demo-skill` backed by ledger kind `Verify-CI`/`verify-Ci`/`VERIFY-CI`): all rc 0, `successes: 0`, `known: false`, refused. `K_skillname_lower`, `K_skillname_mixed_Verify_CI`, `K_skillname_mixed_verify_Ci`, `K_skillname_upper` (skill key is a casing of `verify-ci`, kind `task`, type is the same casing, ledger kind `task` type same casing): **FAIL** — skill is refused (`successes: 0`, `known: false`) but the run record stays `evidence: "passed_verified"`, `status: "passed_verified"`, `passed: true` in memory. No promotion. |
| 3 | Doc line 365 synopsis shows exact full path or exact workflow name; 40-hex commit-match wording matches code trimming and letter case | **CONFIRMED** | `D3`: line 365 window (358-373) has `--workflow <exact-full-workflow-path-or-exact-workflow-name>` and line 367 gives `.github/workflows/naroth-cli.yml` and exact workflow name. Line 367 says `40-hex commit match after trimming outer whitespace and ignoring letter case`; `_verify_ci_backing_ok` does `commit.strip().lower()` and `receipt_commit.strip().lower() == wanted` (`selfdev.py:199`, `:225`). Behavior probes: uppercase run commit with lowercase CLI commit reached `ci_unverified` rc 1; uppercase CLI commit with lowercase run commit reached `ci_unverified` rc 1; run commit with outer spaces was refused (doc scopes trimming to the receipt match). |
| 4 | Re-bound rows at `e52d897`: L1, L3, L7, L9, L10, L11, L13, CI0-CI10, D2 | **CONFIRMED** | All 19 re-bound rows PASS. `RB_L1`: rc 0, `successes: 0`, `known: false`, `passed: false`, run `passed_unverified`, repaired, idempotent. `RB_L3`: rc 0, 0/false. `RB_L7` version 99, `RB_L9` short/nonhex/long/dash ids (all four), `RB_L10` successes 1 vs 2, `RB_L11` kind/type swap, `RB_L13` other-skill ref: all rc 0, `successes: 0`, `known: false`, repaired. `RB_CI0`-`RB_CI10`: all rc 0, `successes: 0`, `known: false`, repaired. `RB_D2`: exact path rc 1 `ci_unverified`, exact name rc 1 `ci_unverified`, bare basename rc 1 refused. |
| 5 | 425 test claim and gate PASS claim match at this commit | **CONFIRMED** | `naroth/tests/test_naroth_cli.py:37` has `EXPECTED_CLI_TEST_COUNT = 425`. Suite: `Ran 425 tests in 447.173s`, `OK`, `RC=0` (`/tmp/r65/suite_default.log`). Gate with `NAROTH_GATE_EXPECT_COMMIT=e52d8970...`: `PASS full-cli-tests: 425 tests`, `PASS self-test`, `PASS audit-55`, all probes PASS, `PASS plain-ansi`, `PASS real-repo-unchanged: HEAD e52d8970fa08d4a9e98ca4ce02a13f28c26f67e7 (target e52d8970fa08d4a9e98ca4ce02a13f28c26f67e7), status and diff unchanged`, `OVERALL: PASS`, `exit code: 0`, `RC=0` (`/tmp/r65/gate.log`). |

## Residual defect

**Cased `verify-ci` type on a non-CI run keeps `passed_verified` (minor, `K_skillname_*`).**
`_run_verified_backed` rejects only a `kind` that casefolds to `verify-ci`
(`selfdev.py:231-241`). It does not reject a `type` that casefolds to `verify-ci`.
With memory run `kind: "task"`, `type: "Verify-CI"` (or `verify-ci`, `verify-Ci`,
`VERIFY-CI`), and a hand-written ledger entry with the same kind/type, the run is
treated as backed and keeps `evidence: "passed_verified"`, `status: "passed_verified"`,
`passed: true` after `self-check --fix` rc 0. The skill is still refused because
`_skill_verified_backed` checks `_is_verify_ci_kind(name)` (`selfdev.py:244-252`), so
no skill, known status, or promotion results. `_prepare_verified_ledger` also checks
only `kind` for verify-ci (`selfdev.py:264-277`). This needs both owner-only files
(combined-file limit) and leaves an unbacked verified label on the run record.

## Doc check

- Line 365 synopsis now names exact full workflow path or exact workflow name.
- Line 367 commit-match wording matches `_verify_ci_backing_ok` trimming and case
  folding for the CI receipt check.
- Line 367 still says the commit "must equal the run `head_sha`"; `verify-ci`
  compares `head_sha` and `head_commit.id` case-insensitively (`runner.py:286`,
  `:293`, `:185`). The probes show uppercase commits reach `ci_unverified`; this is
  not an overclaim, only slightly loose wording.
- Combined-file limit and verify-ci-never-verified statements remain accurate.

## Commands

```
cd /workspace/chats/eb582d49656218e72cab2998
git rev-parse FETCH_HEAD
GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='*' \
  git worktree add --detach /tmp/r65/target e52d8970fa08d4a9e98ca4ce02a13f28c26f67e7
python3 -B audit_holdouts/main_round65_hidden_holdout.py --checkout /tmp/r65/target
cd /tmp/r65/target/naroth && env -u COLUMNS -u LINES PYTHONDONTWRITEBYTECODE=1 \
  PYTHONPATH=/tmp/r65/target/naroth:/tmp/r65/target/naroth/tests \
  HOME=/tmp/r65/home_default python3 -B -m unittest -q tests.test_naroth_cli
cd /tmp/r65/target/naroth-cli && env GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory \
  GIT_CONFIG_VALUE_0='*' NAROTH_GATE_EXPECT_COMMIT=e52d8970fa08d4a9e98ca4ce02a13f28c26f67e7 \
  PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py
```

## Readiness

Previous round: **961/1000**.

- Failure-record label now downgrades on load and on `self-check --fix`, with no
  verified label, no skill, and idempotent second run: **+2**.
- Kind casing fixed for memory, receipt, ledger, and verify-ci skill name in all
  casings: **+2**.
- Doc line 365 synopsis and 40-hex commit-match wording now match code: **+1**.
- Residual run-label gap: non-CI `kind` with cased `verify-ci` `type` keeps
  `passed_verified` on the run record (skill refused, no promotion): **-2**.
- Full suite (425 tests OK) and gate PASS bound to `e52d897`: matches the claim.
- Docker path still not runnable here (untested): carried, unchanged.

**964/1000** (`961 + 2 + 2 + 1 - 2 = 964`).

## What could not be verified

- A live isolated Docker pass minting its backing record (Docker not available; only
  synthetic report tests and code inspection).
- A live authenticated GitHub read for `verify-ci` (the command has no network/token
  path by design).
- Crash/power-loss atomicity of the ledger and memory replace; only concurrent
  four-worker race (round 64) and static atomic-write inspection were run.
- Protection against a same-user attacker who can write both owner-only files
  (documented combined-file limit).
- Root/sudo, non-Linux, and exhaustive JSON-shape fuzzing of the ledger and receipt.
