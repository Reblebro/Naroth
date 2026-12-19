# Acorn service and display boundary audit — `21a80d55`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `freebuff/acorn-wildcard-shadowing` was not edited or pushed. Static review used a detached worktree; fresh-clone verification, focused tests, and focused drain reproduction ran in a fresh clone at the exact commit.

## Exact commit and diff scope

| Field | Value |
| --- | --- |
| Branch | `freebuff/acorn-wildcard-shadowing` |
| Exact commit | `21a80d5577e245ba2abb80199c7b5d5706a8f7a9` |
| Parent | `928d5abeca23beccef42551a3016e67a5bb0af61` |
| Subject | `Unlock service and display boundary fixtures for three blocked entries` |
| Diff | 6 files, +191/-17 |
| Verdict | **PASS** |

| File | Insertions | Deletions |
| --- | ---: | ---: |
| `naroth/_torch_fixtures104.py` | 11 | 2 |
| `naroth/activity_monitor.py` | 7 | 3 |
| `naroth/collaboration_room.py` | 16 | 7 |
| `naroth/selfdev_repair101.py` | 75 | 0 |
| `naroth/test_selfdev_repair101.py` | 78 | 3 |
| `naroth/wiki.py` | 4 | 2 |

No `drain-record` file, proof JSON, or `naroth/docs` file changed in this commit.

## Injectable boundaries and preserved defaults

| Entry | New optional arguments | Production default | Checks preserved |
| --- | --- | --- | --- |
| `activity_monitor.py:window` | `ui_factory=None` | Real `tkinter`/`ttk` import when unset | Existing widget setup, controls, refresh binding, and `mainloop()` unchanged; adds return `{'rows': len(state['rows']), 'bucket': state['bucket']}`. `main()` still calls `window(a.db)` with no fake UI. |
| `collaboration_room.py:serve` | `server_factory=None, health_provider=None, clock=None, max_requests=None` | `LocalServer`, `local_health`, `time.monotonic` | Same `127.0.0.1` bind, Host allowlist (403), route allowlist `/`, `/history.json`, `/status.json` (404), security headers, 2 s socket timeout, 1 s server timeout, 10 s status refresh, and 30 s health refresh. Optional request cap stops the loop; returns port, requests, status, and health. `main()` still calls `serve(folder, db, port)` with defaults. |
| `wiki.py:serve` | `server_factory=None` | `wiki.server` | Same server construction, startup print, `serve_forever()`, `KeyboardInterrupt` handling, and `server_close()` in `finally`; returns the URL. Default production call path still uses `server(db, port)`. |

No real check was removed or weakened on the default production path. The optional arguments are test/planner seams; no production caller passes fakes. No validation, timeout, route check, Host check, or cleanup path was removed.

## Fixtures and regression tests

- `_torch_fixtures104._REFUSE` removes only the two entries now covered by seams: `activity_monitor.py:window` and `wiki.py:serve`. It still refuses nondeterministic RSS, timing, file-lock, and benchmark entries.
- `_torch_fixtures104._catalog` adds deterministic args for `collaboration_room.py:serve`, `wiki.py:serve`, and `activity_monitor.py:window`, using the new fixture kinds.
- `selfdev_repair101.py` adds fixture kinds `room_server_factory`, `health_provider`, `wiki_server_factory`, and `display_factory`, with generated deterministic tests.
- Regression tests added in `test_selfdev_repair101.py`:
  - `test_service_and_display_boundaries_plan_deterministic_tests`
  - `test_injected_service_and_display_boundaries_preserve_contracts`
- Focused test result: **2 tests OK in 3.466 s**, exit code `0`.

## Fresh-clone verification at `21a80d55`

The fresh clone was clean at the exact commit before and after checks.

- `python3 -B drain-record/verify_drain.py`: exit `0`; `COMMITTED_RECORD_OK` and `VERIFY_DRAIN PASS`.
  - Historical chain: **272 / 272** signatures checked.
  - Corrected full chain: **274 / 274** signatures checked.
  - Entry evidence records: **200**; queue states `done=157`, `blocked=43`.
- `python3 -B -m unittest -q test_drain_record`: **7 tests OK in 16.963 s**, exit `0`.
- Branch audit: `python3 -B naroth/audit_review_branch.py <fresh-clone> --require-fixed`: exit `0`, **0 PASS, 50 FIXED, 0 ERROR**.
- Tracked key/temp scan: only `drain-record/review-public-key.txt` is tracked key material; no private key, stage directory, `supervisor.json`, service log, restart log, or focused-run work-queue state is committed. `drain-record/manifest.json` and `drain-record/rebuild-stage-logs.json` both record `"private_key_committed": false`.

## Focused three-entry drain reproduction

The commit does not include a separate proof file or update `drain-record`. I reproduced the focused three-entry drain on a fresh clone at `21a80d55` with a fresh Ed25519 key:

- Candidate clone got temporary strict signing-policy commit `f66ebbaeb4749686978473e480891bd2df710e24`; fresh key id `98939e8b759cadf6c5277b17cf75fd8323b273cda08d45c5eb3c561bb5c572c3`.
- Real discovery produced 200 entries; the queue was trimmed to the three target entries.
- A first trial with the repository minimum `session_seconds=60` let only `collaboration_room.py:serve` finish; `activity_monitor.py:window` and `wiki.py:serve` ended as blocked `child_exit` with internal status `budget_exhausted` after the child exhausted its 60 s session budget before producing a candidate. This was a tight time budget, not a fixture failure.
- Rerun with `session_seconds=180` in fresh state: `selfdev_queue100.py unattended --local-runner --max-entries 3 --max-seconds 900 --max-blocked 3 --wait-cooldown` exited `0` in 164 s with `status=stopped`, `stop_reason=entry_limit`, `done=3`, `blocked=0`, `attempted=0`.
- Results: all three entries `done`, reason `capability check passed`; all three capability-check results `passed=true`. Candidate commits: `activity_monitor.py:window` `25c5bc27124a4610195af39c9830b6a2532a1a3f`, `collaboration_room.py:serve` `52a39e50005942adfe78ae2908afdbcde2c38a0e`, `wiki.py:serve` `25166bc748307cb8e85daa1a334022c494018ea0`.
- Run log has 3 rows; evidence has 3 signed records plus `head.json`. Independent verification with the fresh public key: full chain **3 / 3** records valid at chain indexes 0, 1, 2; every record `signature_status=valid`, `chain_status=valid`, key id matched. Head record `d9ee521226674527920af302f94cd2bf` at index 2 with bundle SHA-256 `5701af5704603074e427254c004eb97919bc7a9977d1276eac1c2823825f2733`; `selfdev_supervisor97.py --verify-only` returned exit `0`.

## Unverified / limits

- Full Acorn quality gate was not run. What ran instead: fresh `verify_drain.py`, full `test_drain_record.py`, the two new focused tests, the 50-case branch audit, tracked key/temp checks, and the focused three-entry signed drain reproduction.
- `verify_rebuild.py` was not re-executed against live stage state (stages are not committed).
- The focused drain verifies three entries only, using the real local service on a clean clone; it is not the full 274/200 corrected drain record. The committed record verification is separate.
- No target-branch edit, merge, deployment, or push was done.

## Fetched tips

- `freebuff/acorn-wildcard-shadowing`: `21a80d5577e245ba2abb80199c7b5d5706a8f7a9`, audited here; no newer Acorn commit.
- `work/laptop-coding-cli`: `59006f7dc113ecc7d467dc6d35c890e71a91f812`, audited separately.
- `work/suite-doctor`: `fa2d683a1ad849f1034ed255bd7a195b3a4200cc`, audited separately.
- `work/selfdev-champ`: `d839946a3f90e65584ac86f695085db2d3e1c8be` is a newer tip; not audited in this job.
