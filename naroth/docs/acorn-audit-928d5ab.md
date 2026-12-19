# Acorn side-effect fixture audit — `928d5ab`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `freebuff/acorn-wildcard-shadowing` was not edited or pushed. Static review used a detached worktree; fresh-clone verification, tests, and focused drain proof ran in a fresh clone at the exact commit.

## Exact commit and diff scope

| Field | Value |
| --- | --- |
| Branch | `freebuff/acorn-wildcard-shadowing` |
| Exact commit | `928d5abeca23beccef42551a3016e67a5bb0af61` |
| Parent | `8ff6330a4c91bf3eeae9e7ae9b516534046edd71` |
| Subject | `Unlock subprocess side-effect planner fixtures for four blocked entries` |
| Diff scope | 7 files, +160/-19 |
| Newer Acorn commit after `928d5ab` | None fetched |
| Verdict | **PASS** |

| File | Insertions | Deletions |
| --- | ---: | ---: |
| `naroth/_torch_fixtures104.py` | 10 | 0 |
| `naroth/collaboration_mailbox.py` | 4 | 3 |
| `naroth/collaboration_room.py` | 6 | 5 |
| `naroth/local_verification66.py` | 10 | 8 |
| `naroth/release_updater.py` | 4 | 3 |
| `naroth/selfdev_repair101.py` | 54 | 0 |
| `naroth/test_selfdev_repair101.py` | 72 | 0 |

No `drain-record` file, proof JSON, or `naroth/docs` file changed in this commit.

## Optional runner and clock boundaries

| Entry | New optional arguments | Production default | Checks preserved |
| --- | --- | --- | --- |
| `collaboration_mailbox.py:fetch` | `runner=None` | `subprocess.run` | Same `gh api` argv, `cwd=Path.home()`, `capture_output=True`, `timeout=20`, `check=True`; still rejects responses over `2 * LIMIT`, duplicate JSON keys, non-`base64`/non-`file` envelopes, and invalid base64. |
| `release_updater.py:gh_json` | `runner=None` | `subprocess.run` | Same `gh api` argv, `cwd=Path.home()`, `capture_output=True`, `timeout=30`, `check=True`; still rejects output over 1 MiB and parses JSON. |
| `local_verification66.py:brain` | `runner=None, clock=None` | `subprocess.run`, `time.monotonic` | Same isolated unittest command, `cwd=ROOT`, `timeout=20`, `check=False`; status is `pass` only when return code is 0 and `tests_run == 30`. Injected clock only supplies elapsed timing. |
| `collaboration_room.py:local_health` | `runner=None` | `subprocess.run` | Same `systemctl --user show` and `dropbox status` argv/timeouts/check flags; same exception handling and status mapping. |

No real check was removed or weakened on the default production path. Every production call site passes no runner or clock:

- `collaboration_mailbox.py` calls `fetch()`.
- `release_updater.py` calls `gh_json(CHANNEL)` and `gh_json(REPO + '/releases/latest')`.
- `local_verification66.py` calls `brain()`.
- `collaboration_room.py` calls `local_health()`.

The optional arguments are test/planner seams. As with any injectable dependency, a caller that passes a fake runner can control what that call returns; no production caller does this. The diff removes no validation, timeout, check flag, size limit, or status condition.

## Four entries, fixtures, and regression tests

- `_torch_fixtures104._catalog` adds args for four keys: `collaboration_mailbox.py:fetch`, `collaboration_room.py:local_health`, `local_verification66.py:brain` (plus `monotonic_clock`), and `release_updater.py:gh_json`.
- `selfdev_repair101.py` adds deterministic fixture and generated-test support for `subprocess_runner` cases `mailbox_fetch`, `gh_json`, `brain_tests`, and `local_health`, plus `monotonic_clock`.
- `test_subprocess_side_effect_targets_plan_deterministic_tests` verifies all four plan statuses are `planned`, expected values are exact, and generated tests call `mod.<symbol>(*args)` with `assertEqual`.
- `test_injected_runner_and_clock_preserve_target_contracts` directly tests injected contracts: mailbox argv/check/cwd, GitHub endpoint argument, brain `tests_run=29` returns `status=fail` with `elapsed_ms=250`, and local health status map.

## Fresh-clone verification at `928d5ab`

Checkout was clean at the exact commit before and after checks.

- `python3 -B drain-record/verify_drain.py`: exit `0`; `COMMITTED_RECORD_OK` and `VERIFY_DRAIN PASS`.
  - Historical chain: **272 / 272** signatures checked.
  - Corrected full chain: **274 / 274** signatures checked.
  - Entry evidence records checked: **200**; queue states `done=157`, `blocked=43`; run-log rows `272`.
  - Historical head `e773b175fc6940cd9438e8fb380ab191` at index `271`; head signature valid.
- `python3 -B -m unittest -q test_drain_record`: **7 tests OK in 22.740 s**, exit `0`.
- Focused regression tests:
  - `test_selfdev_repair101.RepairUnlockTests.test_subprocess_side_effect_targets_plan_deterministic_tests`
  - `test_selfdev_repair101.RepairUnlockTests.test_injected_runner_and_clock_preserve_target_contracts`
  - Result: **2 tests OK in 2.693 s**, exit `0`.
- Branch audit: `python3 -B naroth/audit_review_branch.py <fresh-clone> --require-fixed`: exit `0`, **0 PASS, 50 FIXED, 0 ERROR**.

## Focused four-entry drain proof

The commit does not include a separate proof file or update `drain-record`. I reproduced the focused four-entry drain on a fresh clone at `928d5ab` with a fresh Ed25519 key:

- Candidate clone got a temporary strict signing-policy commit `df19848a3ac98c889db89802b3521190d50e8926`; fresh key id `e9aab1aee5b97a3117f7dd3ab47c7ee526c1013707ccc3a50fad3d4507c41f7a`.
- Real discovery produced 200 entries; the queue was trimmed to the four target entries. `selfdev_queue100.py unattended --local-runner --max-entries 4 --max-seconds 240 --max-blocked 4 --wait-cooldown` took 3 m 31.6 s and exited `0`.
- Results: all four entries `done`, reason `capability check passed`; all four capability-check results `passed=true`; run log has 4 rows; evidence has 4 signed records plus `head.json`.
- Independent verification with the fresh public key: full chain **4 / 4** records valid, `signature_status=valid`, `chain_status=valid`, head index `3`, record `d4fd76cb8e164c069e48e317fc61b7`, `signature_algorithm=ed25519`, fresh key id matched. Exported bundle SHA-256 `fdad0254045e70f46d85b82f8f05ffbaf26a950373920d70d2c4d5fbce8ca0e1`; head record verification also returned valid.

## Secrets and temporary state

- Tracked `drain-record` contains only `review-public-key.txt` for key material; no `review.key`, `*.key`, `*.pem`, stage directories, `supervisor.json`, `service.log`, `restarts.log`, or temp state.
- `manifest.json` and `rebuild-stage-logs.json` record `"private_key_committed": false`.
- No private key or focused-drain temporary state was committed. All clone/key/state files used for this audit were temporary and removed after verification.
- Existing tracked example logs under `naroth/frame-example-v45/` and `naroth/project-log-example/` are pre-existing fixtures, not drain temp state.

## Fetched tips

- `freebuff/acorn-wildcard-shadowing`: `928d5abeca23beccef42551a3016e67a5bb0af61`, audited here; no newer Acorn commit after it.
- `work/selfdev-champ`: `5a197d9388d68bf27fa2f35b2ba19cf32b902fb3` (new Worker 9 range-boundary commit; audited separately).
- `work/suite-doctor`: `3c05d3119e9825c1c3d9dc1dfb538cbfd1c9238b` unchanged; no round 25 after `3c05d31`.
- `work/laptop-coding-cli`: `46f30a9d47a22db900ba90124d03f2f49b8d5f8f` unchanged; batch 18 at `82e32a9` or later is not pushed. CLI UX aspects were not audited because no new batch exists.

## Unverified / limits

- Full Acorn quality gate was not run. What ran instead: fresh `verify_drain.py`, full `test_drain_record.py`, the two new focused tests, the 50-case branch audit, tracked key/temp checks, and the focused four-entry signed drain reproduction.
- The focused drain verifies four entries only, using the real local service on a clean clone; it is not the full 274/200 corrected drain record. The committed record verification above was separate.
- `verify_rebuild.py` was not re-executed against live stage state (stages are not committed).
- No target-branch edit, merge, deployment, or push was done.
