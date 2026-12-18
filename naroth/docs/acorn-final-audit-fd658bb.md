# Final audit of Acorn Dev commit `fd658bb6`

- Branch audited: `freebuff/acorn-wildcard-shadowing` (read-only detached checkout)
- Exact commit tested: `fd658bb6f79776db6ea1fab1273b381bcab97c3b` (`Record final review-branch audit closure, gate, and 200-entry drain results`)
- Code commit under test: `e41b9a962728d8f4f545d0514a38ae68c9e14ddb` (`Close remaining review-branch audit holes with regressions`, 24 files changed)
- Audit date: 2026-12-18
- Detached checkout: `.audit-acorn-fd658bb`, HEAD `fd658bb6`, clean before and after checks; removed before this note was committed.
- Main workspace branch: `work/accuracy-auditor`; no merge, deploy, secret, or owner-data change was made.

## Claim results

| # | Claim | Result |
| --- | --- | --- |
| 1 | Remote/fetched and local checkout tip equal `fd658bb6`; diff summary and changed files since `d1dce11a` | **PASS** (no local `freebuff/acorn-wildcard-shadowing` ref existed; fetched tip and checkout HEAD equal `fd658bb6`) |
| 2 | Audit tool returns `0 PASS, 50 FIXED, 0 ERROR` | **PASS** |
| 2 | Quality gate returns `878 passed, 0 failed, 0 skipped` | **PASS on exact gate output; wording caveat** (2 unittest tests are skipped in detail; see below) |
| 2 | Independent probes on wildcard/alias and previously open review holes; fixes are real, not test-only | **PASS** |
| 3 | 200-entry drain counts `119 done, 81 blocked, 0 open, 0 active, 0 attempted`; all done capability passed; run log matches | **UNVERIFIED** (final state artifacts absent; fresh discovery shows a related blocked-reason discrepancy) |
| 3 | Run log `229` rows over `200` unique entries; evidence chain `231` signed records valid | **UNVERIFIED** (state and evidence bundle absent; not committed) |
| 3 | Blocked entries have real reasons (`30` protected source paths, `8` missing sqlite schemas, `5` sandbox-blocked side effects, argument/schema gaps, deterministic refusals) | **FAIL for the `30` protected count**; fresh exact-commit discovery/planning gives `31` protected findings. Other categories are real; final counts unverified. |
| 4 | Torch catalog `47/51` done and the four blocked reasons | **PASS** |
| 4 | `.audit-read/` and `naroth-test-venv/` are untracked and not committed | **PASS** (not committed, absent in clean checkout) |

## 1. Tip, commits, and diff: PASS

`cloud_git fetch` of `freebuff/acorn-wildcard-shadowing` resolved `FETCH_HEAD` to `fd658bb6f79776db6ea1fab1273b381bcab97c3b`; main workspace `git rev-parse FETCH_HEAD` also returned `fd658bb6f79776db6ea1fab1273b381bcab97c3b`, and the clean detached checkout HEAD returned the same hash. This workspace had no local branch ref `freebuff/acorn-wildcard-shadowing` (only stale `review/acorn-wildcard-shadowing` at `63ffe56`), so there was no stale local branch tip. A terminal `git ls-remote` could not authenticate; the remote check used `cloud_git fetch`.

`git diff --shortstat d1dce11a..fd658bb6`: `25 files changed, 1898 insertions(+), 271 deletions(-)`.

Commits in range:

- `cee2cf9` `Keep generated repair tests compact under evidence limit`: 2 files, +90/-24 (`naroth/selfdev_repair101.py`, `naroth/test_selfdev_repair101.py`).
- `e41b9a9` `Close remaining review-branch audit holes with regressions`: 24 files, +1794/-247.
- `fd658bb` `Record final review-branch audit closure, gate, and 200-entry drain results`: 1 file, +14 (`naroth/docs/merge-readiness.md` only).

Changed files since `d1dce11a`: `naroth/docs/merge-readiness.md`; 13 production files (`ed25519_98.py`, `environment_doctor98.py`, `project_logs.py`, `project_patch71.py`, `quality_gate98.py`, `self_develop96.py`, `selfdev_evidence97.py`, `selfdev_evidence_portability98.py`, `selfdev_evidence_share99.py`, `selfdev_finder101.py`, `selfdev_queue100.py`, `selfdev_repair101.py`, `selfdev_watchdog102.py`); and 11 test files (`test_environment_doctor98.py`, `test_project_logs44.py`, `test_project_patch71.py`, `test_quality_gate98.py`, `test_self_develop96.py`, `test_selfdev_discovery101.py`, `test_selfdev_evidence_portability98.py`, `test_selfdev_evidence_share99.py`, `test_selfdev_queue100.py`, `test_selfdev_repair101.py`, `test_selfdev_watchdog102.py`).

The checkout remained clean (`git status --short` empty) before and after checks.

## 2. Audit tool and quality gate: PASS

The tracked audit tool on `work/accuracy-auditor` (`naroth/audit_review_branch.py`, 50 cases) was run against the clean detached checkout (the target checkout does not contain `.audit-read/`). Result, exit code 0:

```text
SUMMARY: 0 PASS (hole still present), 50 FIXED (hole closed), 0 ERROR
```

All 50 case lines were `FIXED`; none were `PASS` or `ERROR`.

Quality gate command on the exact checkout:

```sh
cd .audit-acorn-fd658bb/naroth
PYTHONDONTWRITEBYTECODE=1 python3 -B quality_gate98.py --state /tmp/acorn-owner-gate-fd658
```

Result, exit code 0 (`/tmp/acorn-gate-fd658.rc` = `0`):

```text
QUALITY_GATE PASS state=pass passed=878 failed=0 commands_passed=4 commands_failed=0 skipped=0 total_seconds=991.175 exit_code=0
```

All 4 commands passed: focused, targeted, wider, end_to_end. **Caveat:** `quality-report.json` has `tests_run=880` with `passed=878`, `failed=0`; focused reported 213 run / 212 passed / 0 failed and wider reported 557 run / 556 passed / 0 failed, so 2 unittest tests were skipped. The gate's `skipped=0` field is `commands_skipped` (`quality_gate98.py:190,203`), not a count of skipped tests. The rerun matches the claimed gate output, but the docs' phrase "0 skipped" is misleading if read as test skip count.

### Independent probes on closed holes

Fresh probes used disposable temp databases/directories and the target modules; all matched the closed-hole behavior:

- **Wildcard/alias handling (16 cases):** valid multi-import `import other, sample as s` checked with binding match; `from other import *` before/after alias rejected `module alias shadowed`; wildcard before module rejected `module name shadowed`; `from sample import *` rejected `wildcard import from audited module`; alias shadow via Store/class/except/match rest rejected `module alias shadowed`; nested alias rejected `module alias must be top-level`; valid imported function checked; imported function Store shadow rejected `imported function shadowed`; nested imported function rejected `imported function must be at top-level`; star call checked with binding match; extra kwarg reported binding mismatch; source containing a `raise` after the import was not executed (`source_executed=False`, status checked). These are real production checks in `naroth/acorn.py`.
- **ed25519:** normal fresh signature verified `True`; tampered message `False`; identity public key with forged `R=B, S=1` signature `False`; non-canonical encoded point decode returned `None`.
- **Live TLS evidence:** `0.0.0.0`, `::` rejected as `address must be a concrete reachable address`; `127.0.0.1` rejected as `address must not be loopback`; `203.0.113.7` returned `(True, 'verified')`.
- **Ledger dates:** `0000-00-00`, `2026-02-30`, `2025-02-29` returned `False`; `2026-12-18` and `2024-02-29` returned `True`.
- **Capability check:** JSON `{"passed": false}` and `{"passed": false, "note": "denied"}` returned `passed=False` and `status=failed`; `{"passed": true}` returned `passed=True`/`passed`.
- **Temp receipt cleanup:** stale `.receipt-stale` removed; live `.receipt-live` kept; `.receipt-link` symlink not removed or followed and its target kept.
- **Gate count parsing:** output with failures/errors/skipped parsed tests as run 5 / passed 1 / failed 2; zero tests parsed run 0 / passed 0 / failed 0; skipped=1 parsed run 3 / passed 2 / failed 0 (skipped is not counted as passed).
- **Environment doctor:** policy mode `0666` rejected as `permissions` with owner-only 0600 requirement; state directory `0777` blocked; `0700` state directory ok.
- **Patch signing sidecar:** reading matching key material for signing returned `ok=True` and left the matching public-key sidecar mtime unchanged (not rewritten).
- **Logs:** `terror happened` classified `None`; `ValueError: boom`, `unhandled EXCEPTION: boom`, and `TError happened` classified as exception; lowercase `myerror happened` classified `None`.

Production fixes are real, not test-only: the 13 production files in `e41b9a9` carry the checks exercised above (validation, bounds, mode checks, signature checks, queue/recovery handling, gate parsing, rescue/repair logic), and independent probes above call those production APIs directly. The 11 test files add regressions; `fd658bb` changes only documentation.

**Residual observation (not a failed audit case):** when a runner supplies a claimed-valid evidence ref with no bundle, `run_next` returns `status=done`, `verification=pending`, `signature_status=pending`, `bundle_exists=False` (`naroth/selfdev_queue100.py:1047-1065`); the audit case is closed because verification is no longer claimed as verified, and `test_selfdev_queue100.py:701` asserts pending status. The entry can still be `done` on its capability check while evidence verification stays pending.

## 3. 200-entry drain: UNVERIFIED; protected-reason count discrepancy

The claimed final state directory `/tmp/naroth-drain-final7/state`, run log, temporary clone, and evidence bundle `76353809575345dfa4116c9e45a69db4.json` are not present on this machine and were not committed. Therefore the exact counts `119 done, 81 blocked, 0 open, 0 active, 0 attempted`, the `229` log rows over `200` unique entry IDs, the matching latest-row/capability checks for all 119 done entries, and the `231`-record signed evidence chain could not be independently confirmed from artifacts. A full 200-entry drain was not rerun (the earlier recorded drains took about 12,364–12,514 seconds).

What I could verify independently on the exact commit:

- Fresh discovery with the documented settings (`test_selfdev_import97`, tests, limit 200; probes off and on) returned exactly `200` findings, all with `capability_before.passed=false`.
- A full fresh planning pass was not completed (stopped after about 50 of 200 findings because some candidate calls are slow); the partial pass and targeted probes confirmed real refusal reasons, including protected source paths, missing real sqlite schemas, sandbox-blocked side effects, missing optional modules, and deterministic argument/call failures. The source code and tests contain the refusal paths (`selfdev_repair101.py`, `selfdev_finder101.py`, `selfdev_queue100.py`).
- **Discrepancy:** fresh discovery on `fd658bb6` returns **31** protected findings, not 30: 30 `uncovered_public_function` findings plus the protected unused import `seth_code91.py:9` (`import collections`). Both `_unused_plan` (`selfdev_repair101.py:740`) and `_uncovered_plan` (`selfdev_repair101.py:751`) first check `finder.repair_allowed` and refuse with `source path is outside repair scope` (verified by direct `plan_finding` probes on both). The docs at `naroth/docs/merge-readiness.md:364` claim `30` protected source paths. The final queue file is absent, so I cannot prove whether that run somehow had 30; on the exact committed code the reproducible protected count is 31.

Because the exact drain state is absent, I cannot confirm the claimed exact done/blocked counts or the 231-record chain; I also found no committed drain artifacts to check.

## 4. Torch catalog and untracked directories: PASS

Independent catalog check on the exact checkout called `selfdev_repair101._synthesize` for all 51 keys in `_torch_fixtures104._ARITY` with system Python (`torch 2.6.0+cpu`, `numpy 2.5.5`):

- `47` succeeded.
- `4` blocked with exact reasons:
  - `multiplicity99.py:memory_mib`: `returns process-specific max RSS; exact cross-process check is not deterministic`
  - `speed_benchmark11.py:inference`: `returns wall-clock benchmark medians; exact deterministic check is not possible`
  - `cognition_train97.py:replay_rows`: `candidate call failed: candidate call returned malformed result`
  - `continue78.py:full`: `candidate call failed: candidate call returned malformed result`

This matches `naroth/docs/merge-readiness.md:365` (`47/51`, with the two deliberate refusals and two large-result malformed-result blockers).

`.audit-read/` and `naroth-test-venv/` checks on the clean checkout:

- `git ls-files` count: 0 each.
- `git ls-tree -r --name-only HEAD -- <path>` count: 0 each.
- `git log --all --name-only --format= -- <path>` hits: 0 each.
- Neither directory exists in the clean checkout (`test -e` false).
- `git status --short --ignored` showed no such files.

So neither path is tracked or committed. The original worker's untracked local directories are not present in this clean checkout, so their local existence cannot be observed here.

## 5. Wrong claims or holes found

1. **Protected blocked-reason count appears off by one.** `naroth/docs/merge-readiness.md:364` says `30` protected source paths; fresh exact-commit discovery/planning gives `31` protected findings (`seth_code91.py` unused import plus 30 uncovered functions), all refused with `source path is outside repair scope` (`selfdev_repair101.py:740,751`). Exact final state is absent, so this is a reproducible discrepancy rather than a verified final-state count.
2. **Gate "0 skipped" wording.** `naroth/docs/merge-readiness.md:362,409` says `skipped=0` / `0 skipped`. The gate line reproduces exactly, but `quality_gate98.py:190,203` prints `commands_skipped` as `skipped`, while `/tmp/acorn-owner-gate-fd658/quality-report.json` shows `tests_run=880`, `passed=878`, `failed=0` with 2 skipped unittest tests (focused 213 run / 212 passed; wider 557 run / 556 passed). The gate does not count skipped tests as passes, but the summary wording hides the 2 skipped tests.
3. **Residual pending-evidence behavior.** A claimed-valid evidence ref without a bundle still yields `status=done` alongside `verification=pending`/`signature_status=pending` (`selfdev_queue100.py:1047-1065`; regression only asserts pending at `test_selfdev_queue100.py:701`). This does not claim verified evidence, so the audit case is closed, but done status on pending evidence is worth noting.
4. **Drain counts and chain unverified.** The final drain state, run log, and signed bundle are temporary-clone artifacts outside git; exact `119/81` counts, `229` rows, and `231`-record chain could not be checked on this machine. No committed artifact contradicts them, but the docs are the only source for those numbers.

## Unverified / limits

- Could not inspect `/tmp/naroth-drain-final7` or verify the actual 200-entry final state, run-log rows, capability-result join, or evidence signatures; no full drain rerun due to recorded multi-hour duration.
- Did not test remote GitHub API authentication in the terminal; used `cloud_git fetch` and local git object checks.
- Independent probes are samples of the closed holes, not an exhaustive proof of all possible variants.
- This audit did not merge, deploy, alter secrets, or change owner data; the only repository change is this note on `work/accuracy-auditor`.
