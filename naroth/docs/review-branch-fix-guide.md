# Review branch fix guide

Target: review branch `63ffe56` (`review/acorn-wildcard-shadowing`).
Guide written on `work/accuracy-auditor`.

Each case name below matches `naroth/audit_review_branch.py`. After a fix, run:

```bash
python3 -B naroth/audit_review_branch.py <review-checkout> --case <case> --require-fixed
```

The case must print `FIXED` (not `PASS`). Fixes must keep existing tests green and must not weaken checks or remove owner data. The original 19 audit cases were not wrong. The script now has 26 cases: the original 19 plus the 7 new sandbox boundary cases in section 8.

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

## Owner decisions still open

- `user_site_torch_gate` and `owner_check_user_site_torch`: choose Option A (allow trusted user-site torch with pre-import and keep the local-runner warning) or Option B (keep strict native-extension blocking and change the owner check/expectations with owner approval). All other cases in this guide have a direct fix.
- The 7 new sandbox cases do not need a separate owner decision; each has a direct boundary fix. The existing local-runner weakness means `local_subprocess` must not be treated as a safe place for untrusted candidate code until this boundary is fixed.
