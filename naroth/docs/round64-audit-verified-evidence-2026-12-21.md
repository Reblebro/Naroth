# Round 64 audit: verified-evidence backing record for memory labels (2026-12-21)

Target: `work/laptop-coding-cli` at `1b8950aa927dea2eb02ba6a88d44f3af6f3b8af9` (`1b8950a`).
`git rev-parse FETCH_HEAD` and `git -C /tmp/r64/target rev-parse HEAD` both returned this hash.
Parent: `0400fb7e77a1ee729ac1b33057887edb74a63864` (`0400fb7`).
HEAD commit title: `Back passed_verified memory labels with CLI-written evidence`.
The clean disposable worktree was never edited, merged, or pushed. All work stayed on
`work/accuracy-auditor`.

The round 64 holdout was written and compiled before reading target source:
`audit_holdouts/main_round64_hidden_holdout.py`. After opening the target, only row
mechanics were aligned to the real ledger schema; no security assertion was weakened:

- Ledger shape is `{"version": 1, "receipts": {ref: {id, kind, type, status,
  successes}}}` with lowercase 32-hex refs (`selfdev.py:100-146`), not a `records`
  list. Fixture builder keys were changed to match; `successes` is only checked for
  skill backing (`selfdev.py:232-240`).
- A skill `passed` field is not created by repair; `passed: false` lives on the run
  record. Fixture checked the run field only.
- For skill-only boundary rows (`L8`, `L10`) a valid ledger run entry can keep the
  run record `passed_verified` while the skill downgrades to `successes: 0`. Those
  rows now assert the skill downgrades and no known skill remains; they do not
  require the run record to downgrade when its kind/type entry is valid.
- `C2` in the round 63 regression suite seeded an   unbacked `successes: 1` verify-ci
  memory; at 1b8950a it now downgrades to 0. The round 64 copy of C2 expects 0.
- Round 63 function defaults captured the old hash at import time, so the round 64
  runner rebinds those defaults to `1b8950aa...` before the regression run. `VC01`
  output confirms `commit: 1b8950aa927dea2eb02ba6a88d44f3af6f3b8af9`.
- `L17` was added after extra probing found a failure-record path; it is an
  additional check, not a weakened assertion.
- `D1` basename wording check accepts the word `refused` and does not treat the
  accurate "refuse a basename-only workflow argument" line as ambiguous.

Final holdout run: `SUMMARY 30/31 PASS`, `RC=1`, `WALL=176` (log `/tmp/r64/holdout.log`).
The single failure is `L17_failure_record_unbacked_label`, a minor real defect below.

## Findings

| # | Claim | Result | Evidence |
| --- | --- | --- | --- |
| 1 | A `passed_verified` label in `~/Naroth/self-development.json` needs a CLI-written record in `~/Naroth/verified-evidence.json` (0600, atomic, bounded, per-pass random id tied to kind/type or skill name/count) | **CONFIRMED for runs and skills** | `L1`: forged verify-ci memory alone, fresh HOME, `naroth self-check --fix` returned rc 0, wrote back `evidence: passed_unverified`, `successes: 0`, `known: false`, run `status: passed_unverified`, `passed: false`; second run left identical bytes. Code: mode/size/symlink checks `selfdev.py:100-146`, atomic write `:149-184`, key/type/success checks `:221-240`, normalize `:335-444`. |
| 2 | A hand-edited memory file alone downgrades and the repair is written back idempotently | **CONFIRMED, with one minor failure-record gap** | `L1`, `L14`, `L16` show rc 0, rewritten memory, no skill, idempotent bytes. `L17` (FAIL): a memory file with only `failures.forged-failure.evidence = "passed_verified"` and no runs/skills is not downgraded; after `self-check --fix` rc 0 the failure record still has `evidence: "passed_verified"`. `_downgrades_present` checks only runs and skills (`selfdev.py:292-332`), and failure normalization copies raw evidence (`:433-442`). No skill or promotion results from it. |
| 3 | Forged memory plus a hand-written ledger for a non-CI skill | **OBSERVED — combined-file limit** | `L2`: with a valid-shaped hand-written `verified-evidence.json` entry (`kind: task`, `type: demo-skill`, `status: passed_verified`, `successes: 2`, id 32-hex), `self-check --fix` returned rc 0 and kept `successes: 2`, `known: true`. The ledger is not signed; this matches the documented combined-file limit (doc line 619). `SKILL_ONLY_VALID_LEDGER` also promoted with no run record. |
| 4 | Forged CI receipt plus forged matching ledger is refused; verify-ci never backs `passed_verified` | **CONFIRMED** | `L3`, `CI0`-`CI10`: all rc 0, `successes: 0`, `known: false`, no skill/promotion, repaired memory written. Skill check returns False for name `verify-ci` (`selfdev.py:232-234`); run check calls `_verify_ci_backing_ok`, which ends in `runner.ci_receipt_verified()` that always returns False (`runner.py:213-221`, `selfdev.py:187-229`). |
| 5 | Boundary attempts: ledger symlink, wrong mode, oversized, version mismatch, duplicate ids, bad id, successes mismatch, kind/type swap, missing `evidence_ref`, ref to another skill, downgrade then re-upgrade, old memory mtime, race, skipped repair/exit > 0 | **CONFIRMED (all refused as expected)** | `L4` symlink, `L5` mode 0644, `L6` 2 MB ledger, `L7` version 99, `L8` duplicate JSON key with successes 2/1, `L9` short/nonhex/long/dash ids, `L10` ledger successes 1 vs memory 2, `L11` kind/type swap, `L12` no `evidence_ref`, `L13` entry type `other-skill`, `L15` old memory mtime: all rc 0, `successes: 0`, `known: false`, repaired memory, no `passed_verified` in memory/skills. `L14` downgrade then forged CI re-upgrade then alone: all rc 0, final 0/false. `L16` four concurrent `self-check --fix` workers on one HOME: all rc 0, no traceback, final valid JSON, 0/false. |
| 6 | Real isolated/Docker passes still mint a backing record in the same run | **NOT LIVE-VERIFIED** | Docker is unavailable here. Unit tests exercise synthetic verified reports and `record_self_check`/`record_report` to mint entries (`test_naroth_cli.py:20914-20958`) and pass. `_prepare_verified_ledger` mints from normalized state with a non-empty `evidence_ref` only for non-verify-ci records (`selfdev.py:243-289`). Static path looks correct; a live isolated/Docker pass was not run. |
| 7 | `--workflow` help and doc wording match: exact path or exact name, no basename match | **CONFIRMED, with a small synopsis nit** | Help says exact workflow path or exact workflow name, basename-only refused (`__main__.py:175-177`). Doc lines 365, 367 say the same. `D2`: `--workflow .github/workflows/naroth-cli.yml` and `--workflow naroth-cli` both reached `ci_unverified` rc 1; `--workflow naroth-cli.yml` was refused (rc 1, not `ci_unverified`). Code `_ci_workflow_kind` matches (`runner.py:140-155`). Nit: doc line 365 synopsis still shows `--workflow <full-workflow-path>` only. |
| 8 | 422 tests OK, gate PASS bound to `1b8950a` | **CONFIRMED** | Suite: `Ran 422 tests in 439.583s`, `OK`, `RC=0`, `WALL=440` (`/tmp/r64/suite_default.log`). Gate with `NAROTH_GATE_EXPECT_COMMIT=1b8950aa...`: `PASS full-cli-tests: 422 tests`, `PASS self-test`, `PASS audit-55`, all probes PASS, `PASS plain-ansi`, `PASS real-repo-unchanged: HEAD 1b8950aa927dea2eb02ba6a88d44f3af6f3b8af9 (target 1b8950aa927dea2eb02ba6a88d44f3af6f3b8af9), status and diff unchanged`, `OVERALL: PASS`, `exit code: 0`, `RC=0`, `WALL=1503` (`/tmp/r64/gate.log`). |
| 9 | Regression: round 63 verify-ci matrix, apply rule, label split, in-band sentence, SUP3/GC1, round 60/61/62 rows | **CONFIRMED** | `REG_round63_full_suite` ran all 65 round 63 rows: `65/65 PASS`. `VC01`-`VC23`: rc 1, `ci_unverified`/`incomplete_tests`/`tests_failed` as expected, `verified: false`, `authenticated: false`, `skills=[]`, 0 `passed_verified` hits. `B5`/`B7` now pass (memory downgraded, retry statuses `['tests_failed','passed_unverified']`). `C1`-`C3` apply rule passes. `SUP3`, `GC1`, `GC2`, `F3A`, honest pass/fail, AST mismatch, round 61/62 rows all pass. |

## CI boundary rows (item 3)

All rows seeded memory claiming verify-ci `passed_verified`, plus a matching ledger
entry where noted, then ran `naroth self-check --fix` with fresh HOME. Every row:
rc 0, `successes: 0`, `known: false`, repaired memory, no promoted skill, no known
skill text. `CI1` verified true, `CI2` verified false, `CI3` uppercase commit,
`CI4` leading-space commit, `CI5` 39-char and 41-char commit, `CI6` receipt
`kind: "task"`, `CI7` 2 MB receipt, `CI8` receipt mode 0644, `CI9` receipt symlink,
`CI10` ledger `kind: "task"` with verify-ci memory. `CI0` no ledger also refused.
The refusal is structural: `ci_receipt_verified` returns False (`runner.py:213-221`)
and skill name `verify-ci` is hard-refused (`selfdev.py:232-234`). Note: these rows
do not prove the receipt validator rejects each bad shape on its own, because the
final return is always False.

## Combined-file limit judgment (item 2)

"A user who can write both owner-only files can forge them together" is an acceptable
documented limit for a local CLI whose owner runs it under the same OS account. Both
files live in the same trust domain; no secret or signature exists outside files the
owner can write. The code enforces the single-file boundary (memory alone downgrades)
and the verify-ci boundary (caller-supplied CI evidence is never verified even with
both files forged). A stronger proof would need evidence the owner cannot author
locally: an OS keystore/TPM-backed key, a separate privileged service, or a network
authenticated GitHub/CI attestation performed by the CLI with a token the CLI never
stores in owner-writable form. That costs key management, platform dependencies,
network failure paths, migration of the ledger format, and still does not stop an
attacker who runs the CLI as the owner or reads the key. It is worth doing only if
the threat model includes a same-user local attacker or malware. Otherwise keep the
documented limit and do not call the ledger tamper-proof.

## Doc check (item 5)

- Lines 365, 367 and CLI help now say exact full workflow path or exact workflow name
  with no slash and no `.yml`/`.yaml` suffix; basename-only refused. Matches `D2` and
  `_ci_workflow_kind`.
- Line 365 backing-record paragraph matches code: owner-only `0600`, bounded, random
  per-pass id, kind/type or name/success count, verify-ci never backs verified,
  combined-file limit stated. Line 619 adds the combined-file limit honestly.
- Minor wording issues, not overclaims:
  - Line 365 synopsis still says `--workflow <full-workflow-path>` without "or exact
    workflow name"; the prose and help are correct.
  - "exact 40-hex commit match" for the CI receipt: `_verify_ci_backing_ok` strips and
    lowercases both sides (`selfdev.py:189-191`, `:214-216`); whitespace/case variants
    are still refused, but "exact" is slightly loose.
  - "A `passed_verified` label in self-development memory is now honored only when..."
    is accurate for runs/skills; a failure record label is copied without backing
    (`L17`), so "hand-edited memory file alone downgrades" is too broad for failures.
  - "A real CLI-recorded isolated or Docker pass still mints its backing record" is
    not live-verified here (synthetic tests only; Docker unavailable).
- Honest limits found: combined-file forgery stated; verify-ci can never back
  verified; handler boundary already states child controls stdout and Docker is not
  runnable in the build container.

## Minor defects and hardening notes

1. **Failure-record `passed_verified` label survives repair (minor, `L17`).**
   `_downgrades_present` scans only `runs` and `skills` (`selfdev.py:292-332`), and
   failure normalization copies `evidence` unchanged (`selfdev.py:433-442`). A
   hand-edited failure record with `evidence: "passed_verified"` stays in
   `self-development.json` after `naroth self-check --fix` (rc 0, no repair of that
   label). It awards no skill, known status, or pass; it contradicts the broad label
   claim and leaves an unbacked label in memory.
2. **Doc synopsis nit (minor).** `collaboration/laptop-coding-cli.md:365` still shows
   `<full-workflow-path>` only while prose/help allow exact path or exact name.
3. **Kind case sensitivity (minor hardening note, not a claim failure).**
   Verify-ci refusal uses exact `"verify-ci"` comparisons (`selfdev.py:227`, `:238`;
   `runner.py` receipts use exact kind too). With hand-written memory+ledger both
   using `kind: "Verify-CI"`, a non-verify-ci skill (`type: demo-skill`) can be backed
   (`KIND_CASE_VARIANT` probe: promoted `demo-skill`, run kept `passed_verified`).
   Skill named `verify-ci` still always refuses (`selfdev.py:233`), and this needs
   both owner-only files. Case-folding kind checks would tighten it.

## Commands

```
cd /workspace/chats/eb582d49656218e72cab2998
git rev-parse FETCH_HEAD
GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='*' \
  git worktree add --detach /tmp/r64/target 1b8950aa927dea2eb02ba6a88d44f3af6f3b8af9
python3 -B audit_holdouts/main_round64_hidden_holdout.py --checkout /tmp/r64/target
cd /tmp/r64/target/naroth && env -u COLUMNS -u LINES PYTHONDONTWRITEBYTECODE=1 \
  PYTHONPATH=/tmp/r64/target/naroth:/tmp/r64/target/naroth/tests \
  HOME=/tmp/r64/home_default python3 -B -m unittest -q tests.test_naroth_cli
cd /tmp/r64/target/naroth-cli && env GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory \
  GIT_CONFIG_VALUE_0='*' NAROTH_GATE_EXPECT_COMMIT=1b8950aa927dea2eb02ba6a88d44f3af6f3b8af9 \
  PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py
```

## Readiness

Previous round: **956/1000**.

- Hand-edited memory-label hole closed for runs and skills; single-file forgery now
  downgrades with repair written back; ledger mode/size/symlink/version/id/success
  checks hold: **+6**.
- `--workflow` help and doc prose now match exact path/name behavior; combined-file
  limit and backing-record scope documented: **+2**.
- Failure record can still keep an unbacked `passed_verified` label (`L17`, no
  promotion): **-2**.
- Doc synopsis still says `<full-workflow-path>` only, and "exact commit" wording is
  loose versus strip/lowercase code: **-1**.
- Docker path still not runnable here (untested): carried, unchanged.
- Full suite (422 tests OK) and gate PASS bound to `1b8950a`: matches the claim.

**961/1000** (`956 + 6 + 2 - 2 - 1 = 961`).

## What could not be verified

- A live isolated Docker pass minting its backing record (Docker not available; only
  synthetic report tests and code inspection).
- A live authenticated GitHub read for `verify-ci` (the command has no network/token
  path by design).
- Crash/power-loss atomicity of the ledger and memory replace; only concurrent
  four-worker race and static atomic-write inspection were run.
- Protection against a same-user attacker who can write both owner-only files
  (documented combined-file limit).
- Root/sudo, non-Linux, and exhaustive JSON-shape fuzzing of the ledger and receipt.
