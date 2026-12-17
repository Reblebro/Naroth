# Review branch fix guide

Target: review branch `63ffe56` (`review/acorn-wildcard-shadowing`).
Guide written on `work/accuracy-auditor`.

Each case name below matches `naroth/audit_review_branch.py`. After a fix, run:

```bash
python3 -B naroth/audit_review_branch.py <review-checkout> --case <case> --require-fixed
```

The case must print `FIXED` (not `PASS`). Fixes must keep existing tests green and must not weaken checks or remove owner data. The original 19 audit cases were not wrong. The script now has 50 cases: the original 19, the 7 new sandbox boundary cases in section 8, the 19 fresh full-diff review cases in section 9, and the 5 new ShareServer route and node-state audit cases in section 10.

## 1. Capability and service evidence (queue)

- **`capability_passed_false`** — `naroth/selfdev_queue100.py:608-611` (decision at line 609).
  - Cause: `passed` only checks `proc.returncode == expect`. Output such as `{"passed": false}` with exit code `0` is treated as a pass.
  - Fix: when the exit code matches, parse the captured output as JSON. If it is an object with boolean `passed` set to `False`, set `passed=False` and `status="failed"`. Only allow this to downgrade a pass; never let output upgrade a nonzero exit.
  - Prove: add `WorkQueueTests.test_capability_check_fails_closed_on_false_json` in `naroth/test_selfdev_queue100.py` using a command that prints `{"passed": false}` and exits 0; result must be `attempted`/`failed`. Audit case `capability_passed_false`.

- **`service_evidence_tampered_done`** — `naroth/selfdev_queue100.py:998-1019` (verification at 999, done branch at 1000-1007).
  - Cause: `_verify_evidence_ref` correctly marks a tampered bundle `verification="failed"`, but `run_next` ignores that result and still sets `done` when the capability check passes.
  - Fix: after line 999, if `final_state == "done"` and the evidence reference failed verification (`verification == "failed"`, or `signature_status` is `invalid`/`mismatch`/`malformed`/`missing`, or `chain_status == "broken"`), set `final_state="blocked"` and `reason` to the verification failure. Do not let a passing capability check override failed evidence. Keep the existing rule that a pending/unavailable bundle can still finish as `done`.
  - Prove: add `WorkQueueTests.test_service_does_not_mark_done_when_evidence_verification_fails` (write a signed bundle, change a field, run `run_next`; expect not `done`, failed ref). Audit case `service_evidence_tampered_done`.

- **`service_evidence_claimed_valid_done`** — `naroth/selfdev_queue100.py:509-512`.
  - Cause: a runner-supplied reference with `signature_status: "valid"` returns early as `verification="verified"` without finding or checking any bundle file.
  - Fix: remove the early return at lines 509-512. Always resolve the bundle path and verify it, even when the reference claims `valid`; a missing bundle becomes `signature_status="pending"`, `verification="pending"` (never `verified`). Only a valid `verify_bundle` result sets `verified`.
  - Prove: extend `naroth/test_selfdev_queue100.py` with `test_claimed_valid_ref_without_bundle_is_pending`; keep `test_recorded_reference_marks_unverified_bundle_pending` passing. Audit case `service_evidence_claimed_valid_done`.

- **`service_evidence_stale_last_json`** — `naroth/selfdev_queue100.py:711-720` (helper at 624-648).
  - Cause: `_normalize_outcome` falls back to `supervisor-status.json` and `last.json` whenever a cycle result has no `evidence_ref`. This attaches an old bundle from a previous cycle to the current entry.
  - Fix: remove the implicit state fallback at lines 711-720. Require the cycle outcome to return its own `evidence_ref`. The default `_run_supervisor_cycle` already builds and returns that reference at lines 687 and 691. If a fallback must stay for one caller, gate it on an explicit flag set only by that caller and confirm the record id matches the just-finished report; never read stale `last.json` for an arbitrary runner result.
  - Prove: add `QueueServiceTests.test_stale_last_json_is_not_attached_to_new_cycle` with a valid old bundle in `last.json` and a runner that returns no reference; expect no old record id and not verified. Audit case `service_evidence_stale_last_json`.

## 2. Recovery, heartbeat, and temp files (queue)

- **`live_temp_receipt_cleanup`** — `naroth/selfdev_queue100.py:777-799` (delete at 795; caller at 802).
  - Cause: `_clean_temp_receipts` deletes every regular `.receipt-*` file, including a fresh file that another process still has open. `self_develop96.atomic` uses these files at `naroth/self_develop96.py:67-72`.
  - Fix: pass `now` into `_clean_temp_receipts(state_dir, now)` and skip a file when `now - st.st_mtime < TEMP_RECEIPT_GRACE_SECONDS` (proposed 300 seconds). A future mtime is also skipped. Keep the owner check, regular-file check, and no-symlink handling. Update the existing stale-receipt test to set an old mtime on its stale file, and add a test for a fresh/open receipt.
  - Prove: `test_live_temp_receipt_is_not_cleaned` in `naroth/test_selfdev_queue100.py` (keep the file open, call `recover_stale_active(now=...)`, file must remain); keep the stale cleanup test passing with an aged fixture. Audit case `live_temp_receipt_cleanup`.

- **`recovery_double_run`** — `naroth/selfdev_queue100.py:801-858` (no heartbeat check), helpers at 1226-1246, callers at 860 and 1327.
  - Cause: `_recover_active_locked` reopens an `active` entry even while a service heartbeat is alive. Two workers can then run the same entry.
  - Fix: add a helper that reads `load_service_heartbeat(state_dir)` and returns alive only when the record is valid, `alive is True`, status is `starting`/`running`/`waiting`, and its integer pid is alive (`os.kill(pid, 0)`; treat `PermissionError` as alive). In `_recover_active_locked`, if that heartbeat is alive, leave active entries unchanged (do not finalize or reopen) and keep only safe temp cleanup. Dead or stale heartbeats recover as today.
  - Prove: add `WorkQueueTests.test_recovery_leaves_active_entry_alone_while_heartbeat_alive` (live pid holds active entry; expect `reopened == 0`, state still `active`). Audit case `recovery_double_run`.

- **`service_live_heartbeat_double_run`** — `naroth/selfdev_queue100.py:1326-1327` (recovery runs before the new heartbeat at 1381; service loop at 1440-1455).
  - Cause: same missing heartbeat check as `recovery_double_run`. A resumed service reopens an entry that another live service is running and runs it again.
  - Fix: the shared heartbeat fix in `_recover_active_locked` closes this case. When a live heartbeat exists, recovery leaves the active entry alone, `lookup_next` sees no open entry, and the new service runs no work. Consider also refusing to start a second service with a different live pid; that is optional policy, not required for this hole.
  - Prove: add `QueueServiceTests.test_service_does_not_reopen_entry_with_live_heartbeat` (live heartbeat, active entry; expect no runner calls and entry stays active). Audit case `service_live_heartbeat_double_run`.

- **`old_done_row_recovery`** — `naroth/selfdev_queue100.py:813-818` (match condition at 817).
  - Cause: recovery accepts any run-log row with the same `entry_id` and `at >= started_at`. An old same-second `done` row from the previous attempt finalizes the new active attempt.
  - Fix: match the attempt, not just the entry. Run-log rows record the entry snapshot; require `row["entry"]["started_at"] == item["started_at"]` when present. If the row has no embedded `started_at`, require `at > started_at` (strictly greater, not `>=`). Keep accepting later rows so real crash recovery still works.
  - Prove: add `WorkQueueTests.test_same_second_old_done_row_does_not_finalize_new_attempt` (old row at `started_at`; expect `finalized == 0`, state `open` or rerun); keep the existing recovery test with a later row passing. Audit case `old_done_row_recovery`.

- **`service_old_done_row_drop`** — `naroth/selfdev_queue100.py:1327` then 813-818.
  - Cause: same old-row match as `old_done_row_recovery`. Service recovery finalizes the active entry from the old same-second row, so the service drops work that never ran.
  - Fix: the shared attempt-matching fix in `_recover_active_locked` closes this case. The old row is ignored, so the active entry is reopened and the service runs it once.
  - Prove: add `QueueServiceTests.test_service_runs_entry_instead_of_using_old_same_second_done_row`; expect one runner call and state `done` after that run. Audit case `service_old_done_row_drop`.

## 3. Finder and repair gates

- **`schema_sandbox_escape`** — `naroth/selfdev_repair101.py:96-100` and `123-126`.
  - Cause: `_fixture` sets `_allow_fixture=True` for the whole fixture and calls candidate `schema(conn)` at line 126 with the sandbox hook disabled. The function can write outside the workspace. The `parsed` fixture calls candidate `behavior` at lines 133-135 under the same flag.
  - Fix: keep `_allow_fixture` true only for trusted fixture setup (path creation, schema SQL strings). Set it false before calling candidate `schema(conn)` or candidate `behavior`, and run those calls under the normal audit-hook rules. Do not disable the hook for candidate code.
  - Prove: add a `RepairPlannerTests` test in `naroth/test_selfdev_repair101.py` where `schema` writes a marker outside the sandbox; planning must refuse or fail and the marker must not exist. Audit case `schema_sandbox_escape`.

- **`comment_only_test_reference`** — `naroth/selfdev_finder101.py:346-347` (`_covered`), used at 359, 478, and 488.
  - Cause: `_covered` uses a text regex on raw test source, so comments, docstrings, and string literals count as test references. A comment-only mention makes `check_finding` pass.
  - Fix: parse test files with `ast.parse` and collect executable identifiers from `ast.Name`, `ast.Attribute.attr`, and import alias names. Use that set in `_uncovered_findings`, `_referencing_test_modules`, and `_coverage_check`. Ignore comments, docstrings, and bare string literals. Keep syntax-error test files skipped as before.
  - Prove: add `DiscoverySignalTests.test_comment_only_test_reference_is_not_covered` in `naroth/test_selfdev_discovery101.py` (or the existing finder test module); a symbol mentioned only in a comment must fail coverage. Audit case `comment_only_test_reference`.

- **`missing_sqlite_table`** — `naroth/selfdev_repair101.py:323-331` (fixture spec), runner check at `113-126`.
  - Cause: if a module defines `schema`, the planner sets `schema_function=True` and `schema_missing=False` without checking that the schema creates the tables used by the target function. A schema that creates `items` while the target queries `missing_table` is accepted.
  - Fix: compute the required tables with `_sql_table_refs(function_src)` (plus module references) and pass them in the sqlite fixture as `required_tables`. In `_fixture` after `schema_fn(conn)`, query `sqlite_master` for table names and raise `"no real sqlite schema could be derived from module schema or local SQL strings"` if any required table is missing. That error already makes `_synthesize` refuse the plan.
  - Prove: add `RepairPlannerTests.test_sqlite_schema_function_must_create_queried_table` in `naroth/test_selfdev_repair101.py`; planner must refuse. Audit case `missing_sqlite_table`.

## 4. Local sandbox isolation and Torch (owner decision)

- **`sql_attach_sandbox_escape`** — `naroth/self_develop96.py:182-186` (SQLite connect check).
  - Cause: the audit hook only checks the path passed to `sqlite3.connect`. `ATTACH DATABASE` (and `VACUUM INTO`) runs inside native SQLite with no Python audit event and can create a file outside the temporary copy.
  - Fix: in the guard, wrap SQLite connections so every connection has an authorizer that returns `SQLITE_DENY` for `SQLITE_ATTACH` and `SQLITE_DETACH`. Cover direct `sqlite3.Connection(...)` use as well as `sqlite3.connect(...)` (for example subclass `sqlite3.Connection`, expose it as the module Connection, and reject attempts to clear or replace the authorizer). Keep the existing `sqlite3.connect` path check.
  - Prove: add a `LocalRunnerTests` test (or `LoopTests`) in `naroth/test_self_develop96.py` running the audit ATTACH probe; expect status `refused` and no marker file. Audit case `sql_attach_sandbox_escape`.

- **`user_site_torch_gate`** and **`owner_check_user_site_torch`** — OWNER DECISION.
  - Files/lines: `naroth/self_develop96.py:272` (temp `HOME`), `:275` (`python -I`), `:135-142` (preload then strip native modules), `:178-179` (native import block). Owner check command: `naroth/docs/merge-readiness.md:388`. Failing test: `naroth/test_self_evolve97.py:564-566` (`ContainerCycleTests.test_local_runner_cycle_marks_status_and_evidence_weaker_isolation`).
  - Cause: `-I` sets `ENABLE_USER_SITE=False` and the temporary `HOME` hides the parent user-site `torch` package. The local guard also blocks loading `.so` extensions. The owner check therefore runs the regression suite without torch, gets `baseline_regression`, and exits 1. `user_site_torch_gate` observes the missing torch in the child.
  - Candidate fix (needs owner approval): in `_local_sandbox`, pass the parent user-site directory from `site.getusersitepackages()` to the guard. In the guard, add that exact directory to `sys.path`, pre-import trusted `torch` before `sys.addaudithook(_audit)`, and keep the loaded `torch` modules when stripping native modules at lines 138-142. Keep `-I` and keep refusing every other native extension load. Do not remove the native hook or expose arbitrary user-site packages.
  - Why owner decision: pre-importing torch lets native torch code run before the hook, and torch native APIs can weaken the local native-extension boundary. Local isolation is already labeled weaker than Docker, but this is still a real policy choice. Option A (recommended for the audit): allow only trusted user-site torch as above and keep the local-runner warning; Docker remains the strong boundary. Option B: keep the strict native-extensions block and change the owner check/regression expectations with owner approval (for example run the torch-dependent test only in the Docker/container path), instead of weakening local isolation. Record the chosen option in the merge notes.
  - Prove: with Option A, `user_site_torch_gate` must report child torch available, `test_local_runner_blocks_native_extension_module_loading` must still pass, and `python3 -B -m unittest -v test_selfdev_supervisor97 test_self_develop96 test_self_evolve97 test_selfdev_evidence_portability98 test_selfdev_evidence_share99` must exit 0 (also proves `owner_check_user_site_torch`). With Option B, adjust the documented check and expectations explicitly; `owner_check_user_site_torch` must still be closed by the agreed rule, not hidden. Audit cases `user_site_torch_gate` and `owner_check_user_site_torch`.

## 5. Watchdog

- **`watchdog_clean_after_failure`** — `naroth/selfdev_watchdog102.py:164-168` (line 165).
  - Cause: the overall-limit branch sets `clean=True` even when the child exited nonzero. `completed` computed `clean=False` correctly at lines 150-151, then line 165 overwrites it.
  - Fix: use `clean=clean` (or `clean=bool(clean and rc == 0)`) in the overall-limit result instead of `clean=True`.
  - Prove: add a `WatchdogTests` test in `naroth/test_selfdev_watchdog102.py` with `max_total_runs=1` and a fake child returning 1; expect final `clean is False` and `child_returncode == 1`. Audit case `watchdog_clean_after_failure`.

## 6. Review receipts and key rotation

- **`fake_review_receipt`** — `naroth/selfdev_evidence97.py:277-301` (`_review`), bundle fields at 335 and 360.
  - Cause: `_review` only checks that the raw receipt digest matches `promotion_review.receipt_sha256`, then trusts any JSON object's `verdict` and `reason`. It does not validate receipt format, required fields, `receipt_sha256`, signature, or bind the receipt to the report/promotion bundle.
  - Fix: in `_review`, load and validate the receipt with `project_patch71.load_review_receipt`, including `patch_sha256`, `reviewed_files`, `verdict`, `reason`, and `receipt_sha256`. Reject malformed receipts with `ValueError` instead of recording `malformed`. Bind `patch_sha256` to the report's promotion/patch data and verify the receipt signature when the evidence is keyed or signing is required (pass the key/public-key parameters through `build_bundle`/`write_bundle` as needed). Do not record `apply_ready` from an unbound or unsigned fake receipt.
  - Prove: add a `PromotionReceiptTests` or evidence test where a fake receipt has matching raw digest; `write_bundle` must refuse it. Audit case `fake_review_receipt`.

- **`old_rotated_key`** — `naroth/selfdev_evidence97.py:135-161` (branch at 152-155), callers `verify_record_chain` at 163-168 and `_walk_chain` at 717-761; portability `naroth/selfdev_evidence_portability98.py:404-413`; share verification `naroth/selfdev_evidence_share99.py:639-672` and publish at 3299-3308.
  - Cause: reverse chain verification with the old key treats a rotation record signed by that old key as an ordinary old-key record and keeps expecting the old key. Records newer than the rotation but signed by the retired old key are accepted by `verify_bundle`, export, import, and server publish.
  - Fix: add a `has_newer` (or record index) argument to `_verify_record_with_expected`. In the rotation branch at lines 152-155 where the rotation is signed by the expected old key, if `has_newer` is true, return an error such as `"record after rotation signed by retired key"`. If false (the rotation itself is the chain head), keep the current behavior so `test_rotation_record_alone_learns_new_key` still passes. Pass `has_newer` from all reverse walkers: `_walk_chain` use whether `chain` already has a newer record, `verify_record_chain` and portability `_verify_records` use the reversed index (`index > 0`). Keep the new-key-to-old-key rotation branch at 144-151 unchanged.
  - Prove: add tests in `naroth/test_selfdev_evidence_portability98.py` and `naroth/test_selfdev_evidence_share99.py` that verify the forged old-key record after rotation is rejected by `verify_bundle` with the old key, `export_chain`, `import_archive`, and `publish_bundle`; the new key must still verify the chain. Audit case `old_rotated_key`.

## 7. Revocation crash window

- **`revocation_crash_window`** — `naroth/selfdev_evidence_share99.py:1854-1865` (land then store), `:3642-3648` (`revoked_key_ids`), and `:3246-3250` (server auth).
  - Cause: `node_revoke` lands the signed revocation record and new head, then calls `_store_revocation_entry` to write `revocations.json`. A crash between those steps leaves the revocation in the chain but not in `revocations.json`. The server and `revoked_key_ids` read only `revocations.json`, so the revoked key is still accepted.
  - Fix: make the signed local chain the source of truth. In `ShareServer.revoked_key_ids`, merge store keys with `_revocations_in_records(_local_chain(_load_node_state(self.data_dir)))`; if the chain cannot be read or validated, fail closed by raising `NodeError` (do not return an empty set). Optionally heal `revocations.json` on startup/refresh from chain records; `node_revoke` already stores an existing chain revocation at lines 1824-1826. No owner data is deleted.
  - Prove: add `NodeRevocationTests.test_revocation_crash_before_store_still_rejects_signed_request` simulating the crash at `_store_revocation_entry`, then starting `ShareServer` and checking `revoked_key_ids()` contains the key and a signed list/fetch request is refused with `403 revoked_key`. Audit case `revocation_crash_window`.

## 8. New sandbox boundary holes

- **`repair_runner_sandbox_escape`** — `naroth/selfdev_repair101.py:45-75` (`_hook`), `:150` (candidate call), `:399` (`_safe_call`).
  - Cause: the repair runner has a second, weak audit hook. It does not block `ctypes`, has no `sqlite3.connect` check, and ignores `dir_fd`. A candidate function can write outside the temporary workspace through `os.open(..., dir_fd=...)`, `sqlite3.connect(outside)`, or `ctypes` libc calls.
  - Fix at the boundary: do not keep a separate ad hoc hook. Run all repair fixture and candidate calls through the same hardened execution boundary as the local runner or container. Deny native and `ctypes` loading, all SQLite file access and URI/bytes/ATTACH/VACUUM writes, and `dir_fd` path operations at that boundary. Treat a blocked call as a refusal. Do not add one check per function.
  - Prove: audit case `repair_runner_sandbox_escape` must print `FIXED`. Add a `naroth/test_selfdev_repair101.py` test where the candidate function tries `dir_fd`, SQLite, and `ctypes` writes; no outside marker files may exist.

- **`finder_unsandboxed_tests`** — `naroth/selfdev_finder101.py:372-380` (`_run_unittest`), callers at `:427`, `:493`, `:561`; candidate work call at `naroth/self_evolve97.py:515`; also `naroth/selfdev_repair101.py:967`.
  - Cause: `_run_unittest` starts `python -m unittest` with a minimal environment but no sandbox guard. A candidate module imported by a test can write outside while the finder checks coverage or a test.
  - Fix at the boundary: run candidate tests through the same sandbox boundary as other candidate code (container by default; shared guard for local fallback). Mount or copy only the approved view and test files read-only. Do not import candidate tests in a plain subprocess.
  - Prove: audit case `finder_unsandboxed_tests` must print `FIXED`. Add a `naroth/test_selfdev_discovery101.py` or `naroth/test_selfdev_repair101.py` test where a candidate module writes a marker on import; the marker must not exist and the check must not pass.

- **`local_guard_dirfd_escape`** — `naroth/self_develop96.py:190-200`.
  - Cause: the `open` audit check reads only the path string. Python's `open` audit event does not include `dir_fd`, and the mutation checks skip integer values. `os.open` and `os.mkdir` with `dir_fd` can write or create directories outside the temporary copy.
  - Fix at the boundary: reject descriptor-relative path operations (`dir_fd`, `src_dir_fd`, `dst_dir_fd`) in wrapped `os`/`posix` calls, or use an OS-level sandbox that resolves `*at` paths under the sandbox root. A Python audit hook alone cannot see `dir_fd` in the `open` event. Keep the ordinary realpath checks and share this boundary with the repair runner.
  - Prove: audit case `local_guard_dirfd_escape` must print `FIXED`. Add a `LocalRunnerTests` test in `naroth/test_self_develop96.py` with `dir_fd` write and mkdir; the marker and directory must be absent and the run must be refused.

- **`local_guard_sqlite_escape`** — `naroth/self_develop96.py:182-186`.
  - Cause: the SQLite check accepts only `str` paths and only exempts `file::memory:`. A `file:` URI with `uri=True`, a bytes path (not `str`), and `VACUUM INTO` write files outside with no Python audit event.
  - Fix at the boundary: enforce one SQLite policy on every connection, not a string check. Install a guarded connection factory or authorizer that denies file open/create outside the sandbox, `SQLITE_ATTACH`, `SQLITE_DETACH`, and outside `VACUUM INTO`, and reject all `file:` URIs except safe in-memory forms. Normalize bytes, URI, and `PathLike` inputs. Apply this with the `sql_attach_sandbox_escape` fix; native bypasses still need the container or OS boundary.
  - Prove: audit cases `local_guard_sqlite_escape` and `sql_attach_sandbox_escape` must print `FIXED`. Add a `naroth/test_self_develop96.py` test for URI, bytes, and `VACUUM INTO`; no outside files may exist.

- **`local_guard_outside_reads`** — `naroth/self_develop96.py:190-196`.
  - Cause: the guard checks only write opens. Reads outside the sandbox are allowed, including `/proc/<ppid>/environ`, so candidate code can read host files and parent environment secrets under the same user.
  - Fix at the boundary: deny reads and directory access outside the sandbox root too. For the local Python guard, check read opens and `os.listdir`/`os.scandir`, and block `/proc` parent and other-process access. Native paths (SQLite/ctypes) require the container or OS-level boundary with only the view and checks mounted. Keep the child environment minimal and do not expose parent process data.
  - Prove: audit case `local_guard_outside_reads` must print `FIXED` with outside secret read false and parent environment marker false. Add a `naroth/test_self_develop96.py` test with an outside secret and a parent marker; the probe must not read either.

- **`local_runner_fake_receipt`** — `naroth/self_develop96.py:236-248` (`_sandbox_receipt`), `:276-300` (`_local_sandbox`), `:208-214` (guard catches exceptions, not `os._exit`).
  - Cause: the parent trusts a single `SETH_CHECKS` line printed by the child. A candidate module imported by the probe can print a fake passing receipt with flush and call `os._exit(0)` before the real tests run.
  - Fix at the boundary: do not treat candidate stdout as proof of a pass. Run trusted tests and receipt generation where candidate code cannot exit early or forge output, or run candidate code in a separate confined process and make the trusted parent compute the result. Treat an early exit, missing proof, or unexpected process identity as unavailable or failed. In-process Python isolation is not enough because candidate code can forge stdout and call `os._exit`.
  - Prove: audit case `local_runner_fake_receipt` must print `FIXED`, with status not `passed` and the fake receipt rejected. Add a `naroth/test_self_develop96.py` test where fake `hardware.py` prints a passing receipt and exits; the result must be failed or unavailable.

- **`finder_path_traversal_read`** — `naroth/selfdev_finder101.py:499-504` (`check_finding` joins `source/relpath`), `:90-98` (`_read`).
  - Cause: `check_finding` joins a finding path without checking that the resolved path stays inside the source root. `../outside/secret.py` reads an outside file and changes the check result.
  - Fix at the boundary: use one safe path resolver for every finder and repair read and write, like `_safe_relative_file` or `repo_path`. Reject absolute paths, backslashes, `..`, symlinks, and any resolved path outside the source root before reading. Apply it to CLI `--file` inputs and return unreadable or an error.
  - Prove: audit case `finder_path_traversal_read` must print `FIXED`. Add a `DiscoverySignalTests` test in `naroth/test_selfdev_discovery101.py` using `../outside/secret.py`; it must return unreadable or an error and must not read the marker line.

## 9. Fresh full-diff review cases

- **`share_cross_key_prune`** — `naroth/selfdev_evidence_share99.py:3402-3447` (`prune` route), `BundleStore.prune` at `:2910-2950`.
  - Cause: `delete` and `delete_version` refuse a signing key that differs from `target_key_id` (`:3358-3360`, `:3378-3380`), but `prune` passes the request's `key_id` straight to `prune_history` with no owner check. Any allowed key can prune another key's versions.
  - Fix: before calling `prune_history`, require the target key to match the signing key. Refuse another key with `403 delete_forbidden` (or a documented prune-specific reason) and an audit refusal. If `key_id` is omitted, limit the prune to the signing key's own history or refuse it.
  - Prove: publish three versions for Alice, call `prune_bundles` signed by Bob with `key_id=alice, keep=1`; expect 403 and all three versions remain. Audit case `share_cross_key_prune`.

- **`retired_key_fail_open`** — `naroth/selfdev_evidence_share99.py:3650-3691` (`_refresh_allowed_keys`, `retired_key_ids`), auth at `:3242-3256`.
  - Cause: both retired-key sources catch every `Exception` and continue. A corrupt `known-keys.json` makes `retired_key_ids()` return an empty set while `allowed_keys` still has the old key, so a retired key changes from `403 rotated_key` to an accepted request.
  - Fix: fail closed on corrupt/missing node state for signed routes, like revocations do. Derive retired keys from validated known keys and the verified local chain; if either cannot be read, refuse the request (500 `invalid_node_state`) instead of treating it as empty.
  - Prove: rotate a node key, confirm the old key gets `403 rotated_key`, corrupt `known-keys.json`, and confirm the old key is still refused (never `200 listed`). Audit case `retired_key_fail_open`.

- **`replay_eviction_replay`** — `naroth/selfdev_evidence_share99.py:2580-2604` (`ReplayStore.use_nonce`), `:2499`.
  - Cause: when the replay cache is full, `use_nonce` evicts the entry with the earliest expiry even when it is still valid. With capacity 2, nonces 1, 2, 3 are accepted and nonce 1 is then accepted again inside the timestamp window.
  - Fix: delete only expired entries. When the cache is full of unexpired entries, refuse the new request (for example 503 `replay_cache_full` or 409) rather than evicting a valid nonce. Keep the persistent store bounded.
  - Prove: create `ReplayStore(..., max_entries=2)` at fixed time; use three nonces; replaying the first must be refused, or the third request must be refused without evicting the first. Audit case `replay_eviction_replay`.

- **`portability_archive_expansion`** — `naroth/selfdev_evidence_portability98.py:202-236` (`_read_archive_entries`), called at `:427`; export already enforces the sum at `:170-171`.
  - Cause: import limits each entry to `MAX_BUNDLE` but never tracks the total decompressed size. A 79,616-byte ZIP with 72 entries expands to 68,400,002 bytes (over the 67,108,864-byte `MAX_ARCHIVE`) and all entries are returned.
  - Fix: accumulate declared and actual expanded sizes across entries and raise `ArchiveError` once the total would exceed `MAX_ARCHIVE` (do this before reading more entries). Keep the per-entry limit and count limit.
  - Prove: build a small compressed ZIP with entries summing over `MAX_ARCHIVE`; `_read_archive_entries` must raise `ArchiveError`. Audit case `portability_archive_expansion`.

- **`watchdog_stop_masks_failure`** — `naroth/selfdev_watchdog102.py:158-160`.
  - Cause: after a child exits with return code 1, the later stop-file check overwrites the result with `reason="stop_file"`, `clean=True` even though the heartbeat has no clean stop and `child_returncode=1`.
  - Fix: classify a stop file as clean only when the child exited 0 and the heartbeat reports a clean stopped status. Otherwise keep `clean=False` and report the abnormal exit or a stop-file-after-failure reason; never discard `child_returncode`.
  - Prove: watchdog launch writes the stop file and returns a child with return code 1; final record must have `clean=False`. Audit case `watchdog_stop_masks_failure`.

- **`capability_timeout_grandchild`** — `naroth/selfdev_queue100.py:605-618` (`run_capability_check`).
  - Cause: `subprocess.run(..., timeout=...)` kills only the direct child on timeout. A grandchild process survives and can write files after the result reports `status="timeout"`.
  - Fix: start the capability command in its own process group/session (`start_new_session=True`), kill the whole process group on timeout, reap the child, and keep the minimal environment. Repeat for any other timed runner where descendants can survive.
  - Prove: parent spawns a grandchild that writes a marker after the timeout; result must be `timeout` and the marker must not appear. Audit case `capability_timeout_grandchild`.

- **`queue_size_limit_mismatch`** — `naroth/selfdev_queue100.py:60` (`MAX_QUEUE_BYTES`), `:321-342` (`load_queue`, `save_queue`), `self_develop96.py:74-77` (`d.load`).
  - Cause: `load_queue` checks a 4 MiB file limit but then calls `d.load`, which rejects files over 2 MiB. `save_queue` has no size check. A 2,212,254-byte queue saves but fails to load as unreadable/malformed; a 4,294,334-byte queue saves and then fails as too large.
  - Fix: use one shared byte limit for save and load and a bounded loader that accepts up to `MAX_QUEUE_BYTES` (not `d.load`'s 2 MiB receipt limit). Reject oversized queues before writing so the state file stays readable.
  - Prove: add boundary tests just below and above the limit; oversized `save_queue` must refuse and leave the old queue intact. Audit case `queue_size_limit_mismatch`.

- **`budget_invalid_date`** — `naroth/selfdev_queue100.py:429-435` (`_budget_guardrail`), `:1105-1110` (`_budget_ledger_problem`).
  - Cause: the date check only uses `\d{4}-\d{2}-\d{2}`, so `0000-00-00` passes validation and both functions return `None` (treated as stale/absent budget).
  - Fix: parse with `datetime.date.fromisoformat` or validate a real calendar date; reject impossible dates as malformed guardrail/ledger state.
  - Prove: write `compute-budget.json` with `date="0000-00-00"`; both guardrail and ledger check must report malformed. Audit case `budget_invalid_date`.

- **`live_tls_unspecified_address`** — `naroth/selfdev_queue100.py:98-106` (`validate_live_tls_evidence`).
  - Cause: the validator rejects loopback but accepts the unspecified addresses `0.0.0.0` and `::` as a verified non-loopback live TLS proof.
  - Fix: reject `parsed.is_unspecified` (and other invalid bind/reserved cases as appropriate); require a concrete reachable non-loopback address from the live proof.
  - Prove: feed `address="0.0.0.0"` with all required routes; validation must fail. Audit case `live_tls_unspecified_address`.

- **`doctor_permissive_modes`** — `naroth/environment_doctor98.py:104-137` (`_inspect_policy`), `:208-218` (`_state_check`).
  - Cause: state directory mode `0777` and signing policy file mode `0666` both report `status="ok"` and overall `ok`; the doctor checks only writability and JSON validity, not unsafe permission bits.
  - Fix: reject group/other access on the state directory (ideally require owner-only `0700`) and reject group/other write on the policy file (align with key permission checks). Return blocked with a `chmod` next step.
  - Prove: run the doctor on state `0777` and policy `0666`; both checks must be blocked. Audit case `doctor_permissive_modes`.

- **`quality_gate_zero_tests`** — `naroth/quality_gate98.py:87-104` (`parse_unittest_counts`), `:125-187` (`run_gate`).
  - Cause: a runner exiting 0 with `Ran 0 tests` gives each suite `status="passed"`, `tests_run=0`, and the full gate reports `state="pass"`, exit 0.
  - Fix: treat a missing or zero test count as failed; require each executed suite to have a positive `tests_run` and matching successful result before marking passed. Do not let command exit 0 alone prove a suite.
  - Prove: fake runner returning exit 0 and `Ran 0 tests` must produce a failed gate. Audit case `quality_gate_zero_tests`.

- **`quality_gate_skipped_count`** — `naroth/quality_gate98.py:91-104`.
  - Cause: skipped tests are parsed only when `exit_code==0`. On a failing run with `Ran 10` and `FAILED (failures=2, errors=1, skipped=2)`, `tests_passed` is 7 instead of 5.
  - Fix: parse `skipped` regardless of exit code and subtract skipped from total when computing passed on failure; avoid inventing a passed count when `Ran` is missing.
  - Prove: `parse_unittest_counts` on `Ran 10 tests` + `FAILED (failures=2, errors=1, skipped=2)` must return `tests_passed=5`. Audit case `quality_gate_skipped_count`.

- **`ed25519_small_order_key`** — `naroth/ed25519_98.py:59-61` (base point), `:96-106` (`_decode_point`), `:138-150` (`verify`).
  - Cause: verification accepts a small-order identity public key and a signature with `S=1`, `R=B`; `verify` returns true for every message. The point decoder does not reject small-order points and the equation uses cofactored/small-order behavior.
  - Fix: implement strict RFC 8032 verification checks: reject small-order public keys and `R` points, require canonical point encodings and `S < L`, and compare against standard Ed25519 vectors. This protects evidence, receipts, and node authentication.
  - Prove: identity public key `01` followed by 31 zero bytes with `R=B`, `S=1` must return false for `a`, `b`, and empty message. Audit case `ed25519_small_order_key`.

- **`patch_signing_rewrites_pub`** — `naroth/project_patch71.py:450-456` (`read_key_material`, Ed25519 signing branch), `naroth/ed25519_98.py:269-273`.
  - Cause: every signing key read calls `write_public_key_beside`, even when a matching `.pub` sidecar exists. It changes the sidecar mtime, and if the key directory is read-only (`0500`) signing fails with `cannot write public key beside private key`.
  - Fix: only write the sidecar when it is missing or does not match the derived public key; reading a private key for signing must not require writing anything beside it.
  - Prove: set an old mtime on a matching `.pub`, sign once, and verify mtime is unchanged; also verify signing works with a `0500` key directory. Audit case `patch_signing_rewrites_pub`.

- **`finder_fake_unittest_result`** — `naroth/selfdev_finder101.py:372-381` (`_run_unittest`), `:486-496` (`_coverage_check`), `:559-564` (`test_failure`).
  - Cause: a candidate module imported by a test can print `Ran 1 test in 0.000s` and call `os._exit(0)`, making the coverage check pass; `os._exit(0)` also makes a failing `test_failure` test appear passed because only the exit code is checked.
  - Fix: do not trust candidate-controlled stdout or early exit. Run candidate tests through an isolated boundary and have a trusted harness report structured results; reject early exit, zero tests, and forged counts. Coverage must require a real executed test, and test failure checks must require real unittest success.
  - Prove: a module that prints fake `Ran 1 test` and exits must fail coverage; a failing test importing a module that exits 0 must fail `test_failure`. Audit case `finder_fake_unittest_result`.

- **`finder_forced_local_runner`** — `naroth/selfdev_finder101.py:550-558` (line `:555`).
  - Cause: the `probe_failure` capability branch hardcodes `local_runner=True` in `evolve.run_probe`, bypassing the default container runner and any explicit opt-in policy.
  - Fix: pass the caller's runner/isolation choice through `check_finding` (and CLI) instead of forcing local mode. Default to isolated/container execution and allow local only with explicit opt-in.
  - Prove: monkeypatch `run_probe` and confirm the probe call does not force `local_runner=True` unless requested. Audit case `finder_forced_local_runner`.

- **`repair_fake_json_result`** — `naroth/selfdev_repair101.py:384-420` (`_safe_call`).
  - Cause: the parent accepts any JSON line starting with `{` from the candidate process's combined stdout/stderr. A candidate module that prints `{"ok": true, "values": ["fake", "fake"]}` and calls `os._exit(0)` returns `('fake', None)` without the real call finishing.
  - Fix: use a trusted structured channel/process boundary that candidate code cannot forge or terminate early; reject early exit and require the wrapper's real completion result. Do not parse candidate stdout as the result.
  - Prove: candidate `mod.py` prints the fake JSON and exits 0; `_safe_call` must return an error, not `fake`. Audit case `repair_fake_json_result`.

- **`repair_scope_read_oracle`** — `naroth/selfdev_repair101.py:622-625` (`_marker_plan`), `:953-962` (`_test_failure_plan`).
  - Cause: both planners read the target path before checking repair scope. An existing path outside the repo returns `source path is outside repair scope` / `failing test path is outside repair scope`, while an absent path returns `source unreadable` / `failing test file not found`, leaking outside-file existence through the refusal reason.
  - Fix: resolve and validate the path with the safe scope resolver (`repair_allowed` or `test_repair_allowed`) before any `_read`; return one refusal for out-of-scope paths regardless of existence.
  - Prove: call both planners on existing and missing `../outside/...` paths; reasons must be identical outside-scope refusals and no outside file may be read. Audit case `repair_scope_read_oracle`.

- **`project_logs_terror_exception`** — `naroth/project_logs.py:26` (`EXCEPTION` regex), used at `:84`.
  - Cause: with `re.I`, `[A-Za-z_][\w.]*(?:Exception|Error)` matches `t` + `error` in `terror`, so `classify("I", "terror happened")` returns `"exception"`.
  - Fix: require an exception/error token boundary or a recognized separator/camel-case boundary instead of allowing any leading letter before `Error`. Keep real names such as `ValueError` and `RuntimeException`, and add a regression line for `terror`.
  - Prove: `classify` on `terror happened` must not return `exception`. Audit case `project_logs_terror_exception`.

## 10. ShareServer route and node-state audit

- **`node_marker_fail_open`** — `naroth/selfdev_evidence_share99.py:3642-3668` (`revoked_key_ids`, `_refresh_allowed_keys`), `:3670-3691` (`retired_key_ids`), auth at `:3246-3260`. Severity: High.
  - Cause: `revoked_key_ids()` returns an empty set when `node.json` is missing (including a broken symlink), and `retired_key_ids()` returns empty or swallows every exception when the marker is missing or corrupt. `_refresh_allowed_keys()` also returns early. A node directory with revoked keys in `revocations.json`, or a rotated key in the local chain, changes from `403 revoked_key` / `403 rotated_key` to an accepted `200 listed` request after `node.json` is corrupted or removed. The startup allowed key stays in `allowed_keys`.
  - Fix: fail closed whenever the data directory is node state. Detect node state from any of its files (`node.json`, `config.json`, `join.json`, `known-keys.json`, `revocations.json`, `node.key`, `node.pub`, or `evidence/`). If any marker exists and full `_load_node_state` fails, raise `NodeError` so signed routes return `500 invalid_node_state`. Build revoked keys from both the validated revocation store and verified local chain records, and retired keys from validated known keys plus the verified local chain. Keep plain share data directories without any node-state files working without node checks.
  - Prove: rotate a node key and confirm the old allowed key gets `403 rotated_key`; corrupt and then remove `node.json` and confirm it is still refused, never `200 listed`. Revoke a node key, confirm `403 revoked_key`, remove `node.json`, and confirm it is still refused. Audit case `node_marker_fail_open`.

- **`prune_cross_key_reference`** — `naroth/selfdev_evidence_share99.py:2968-2990` (`BundleStore.prune`, scan loop at `:2977-2985`), route `/prune` at `:3402-3428`. Severity: Medium.
  - Cause: for each key, prune checks candidate bundle digests only against other versions of that same key (`for other in versions`). A stored bundle under another key id that contains a candidate digest as a JSON reference string is never scanned, so the candidate version is deleted while the other key's stored bundle still references it.
  - Fix: compute candidates for all selected keys first. Then scan every stored bundle that will remain, across all key ids (and any top-level legacy `<key-id>.bundle` files), for every candidate digest before deleting anything. Refuse the whole prune with `ValueError("cannot prune referenced bundle version(s): ...")` so the route returns `409 prune_referenced_version` and leave all versions intact.
  - Prove: store two versions for key A (`first-bundle`, `second-bundle`) and one version for key B whose ZIP JSON contains `previous_bundle_sha256=sha256(first-bundle)`. Prune key A with `keep=1`; it must refuse and keep both A versions. Audit case `prune_cross_key_reference`.

- **`share_permissive_state_modes`** — `naroth/selfdev_evidence_share99.py:3538-3557` (`ShareServer.__init__`), `:2492-2499` (`ReplayStore.__init__`), `:2608-2620` (`BundleStore` lock/paths). Severity: Medium.
  - Cause: existing share state paths are checked only for symlink/type, not owner-only permissions. New paths are created `0700`/`0600`, but an existing data directory `0777`, bundle directory `0777`, `audit.jsonl` `0666`, and `replay.json` `0644` are accepted and left permissive. Another local user can then read replay state, alter audit evidence, or replace bundle files and indexes (and in node-state directories replace `revocations.json`).
  - Fix: reject existing share state directories and files that allow group or other access (require owner-only `0700` for directories and `0600` for regular files, matching node-state and TLS key checks) before creating or using any state. Check the data directory, `bundles/`, its `store.lock`, `audit.jsonl`, `replay.json`, and `replay.lock`. Return a clear startup error telling the owner to `chmod` the paths; do not silently rewrite existing data.
  - Prove: create existing data dir `0777`, bundle dir `0777`, audit `0666`, and replay `0644`; `ShareServer` must refuse startup, or at least leave no permissive path in use. Audit case `share_permissive_state_modes`.

- **`corrupt_index_wrong_status`** — `naroth/selfdev_evidence_share99.py:3384-3388` (`DELETE` single version catch), `:3342-3348` (`GET /list` paginated catch), compare whole delete at `:3364-3367` and index loader at `:2642-2661`. Severity: Low.
  - Cause: the handler converts almost every `ValueError` from bundle store operations into a client 400 error: `delete_version` maps a corrupt `index.json` (`bundle index malformed`) to `400 malformed_version`, and paginated `GET /list` maps the same store corruption to `400 malformed_list_query`. Whole-history delete and fetch return `500 server_error` for the same corrupt store, so the status is inconsistent and wrongly blames the client request.
  - Fix: convert only validated request errors (bad query, cursor, version, or JSON) to 400. Treat bundle store integrity errors such as a malformed or unreadable index as server-side errors (`500 server_error` or a documented 500 store-invalid reason), matching whole delete and fetch. Do not use string substring matching as the only classification; use distinct exception types or explicit validation results.
  - Prove: store one version, corrupt `index.json`, then call `DELETE /bundle/<id>?version=1` and paginated `GET /list?page_size=1`. Neither may return `400 malformed_version` or `400 malformed_list_query`; a missing version must still return `404 version_not_found` on a valid store. Audit case `corrupt_index_wrong_status`.

- **`numeric_overflow_status`** — `naroth/selfdev_evidence_share99.py:3180` (`page_size`), `:3199` and `:3210` (`version`), `:3230` (`timestamp`), `:3272` (`Content-Length`), generic catch at `:3503-3514`. Severity: Low.
  - Cause: the query/header regexes accept arbitrarily long digit strings, then call `int()`. Python rejects decimal strings over its digit limit with `ValueError`. Those conversions sit outside the `_Refused` handling, so a 5000-digit `page_size`, `version`, timestamp, or `Content-Length` returns `500 server_error` instead of the documented 400/413 client refusal.
  - Fix: bound the digit length (or maximum numeric value) before `int()` for every numeric query/header field, or catch the `ValueError` around each conversion and raise `_Refused(400,"malformed_page_size" / "malformed_version" / "malformed_timestamp" / "malformed_content_length")`; for oversized `Content-Length`, return `413 bundle_too_large` when appropriate. Never let malformed numeric input reach the generic 500 handler.
  - Prove: send 5000-digit values for list `page_size`, bundle `version`, `X-Naroth-Timestamp`, and `Content-Length`; each must return a 400 malformed refusal (or 413 for an oversized length), never `500 server_error`. Audit case `numeric_overflow_status`.

## Owner decisions still open

- `user_site_torch_gate` and `owner_check_user_site_torch`: choose Option A (allow trusted user-site torch with pre-import and keep the local-runner warning) or Option B (keep strict native-extension blocking and change the owner check/expectations with owner approval). All other cases in this guide have a direct fix.
- The 7 new sandbox cases and 19 fresh-review cases do not need a separate owner decision; each has a direct boundary or validation fix. The existing local-runner weakness means `local_subprocess` must not be treated as a safe place for untrusted candidate code until this boundary is fixed.
