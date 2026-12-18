# Audit of Acorn Dev commit `db2f1cb9`

- Branch audited: `freebuff/acorn-wildcard-shadowing` (read-only detached checkout)
- Exact commit tested: `db2f1cb9b9fdd8fd8c940031002fb6dc091b9868` (`Document final skipped-test gate fix, audit counts and drain record`)
- Parent / code+drain-record commit: `17294cd7e788708a95d1b139fffae4ed5c862512` (`Fix skipped-test gate accounting and close remaining real fixture gaps`)
- Commits since prior audit `fd658bb6`: `3fd7713`, `5084ec1`, `17294cd`, `db2f1cb`
- Remote branch tip: `db2f1cb9b9fdd8fd8c940031002fb6dc091b9868` at the start and again at the end of the audit; no newer commit was present on the remote branch.
- Audit date: 2026-12-18
- Detached checkout: `.audit-acorn-db2f1c`, HEAD exact, clean except one untracked `naroth/__pycache__/` removed with the checkout.
- Main workspace branch: `work/accuracy-auditor`; no merge, deploy, secret, or owner-data change was made.

## Claim results

| Check | Result | Evidence |
| --- | --- | --- |
| Exact tip and diff scope | **PASS** | HEAD and remote tip `db2f1cb9`; since `fd658bb6`: 17 files, +3706/-77; `db2f1cb` itself changes only 3 docs/drain-record files; `17294cd` changes 16 files including code, tests and `drain-record/`. |
| 1. Skipped tests | **PASS** | Gate: `passed=891 failed=0 skipped_tests=0 commands_passed=4 commands_failed=0 skipped_commands=0`, exit 0. Focused skip-failure tests pass; Docker replacement test passes and is fail-closed. No skipped unittest test in the gate run. |
| 2. Protected count and queue IDs | **FAIL for exact queue ID match** | Fresh discovery: 200 findings, 31 protected (30 uncovered public functions + `seth_code91.py` unused `collections`). Queue has 31 protected entries (30 blocked + 1 done `self_evolve97.py:observe`), but IDs do not match discovery: queue lacks `self_evolve97.py:publish_status` and contains extra `self_develop96.py:guarded_local_run`. Manifest blocked entries themselves are 30 protected + 12 non-protected. |
| 3. Reproducible drain record | **PASS (committed record), with stated limits** | Fresh clone at `db2f1cb`: `python3 -B drain-record/verify_drain.py` -> `COMMITTED_RECORD_OK ...` and `VERIFY_DRAIN PASS`, rc=0. Head signature valid; head/bundle/key file digests match manifest; manifest counts and head fields match; only public key committed; all 7 `drain-record/` files are tracked in `db2f1cb` (added in `17294cd`, README/rebuild updated in `db2f1cb`). Raw queue/run-log files are not committed, so committed verification can only print their manifest-recorded hashes, not recompute them (see limits). |
| 4. 11 newly closed and 42 blocked entries | **PASS with caveat** | Manifest has 11 `newly_closed_targets`, all `done`, `capability_passed=true`, unique evidence chain indices 261-271 and evidence record IDs. Code fixtures exist in `selfdev_repair101.py`; focused real-fixture tests pass. All 42 blocked entries are refused at the tip: 30 protected exact-reason refusals, 12 non-protected real environment refusals (5 have updated/different refusal wording at the tip). |
| Audit tool | **PASS** | `SUMMARY: 0 PASS (hole still present), 50 FIXED (hole closed), 0 ERROR`, rc=0. |
| Fresh discovery | **PASS on discovery counts** | Probes off and on returned identical 200 findings: 192 uncovered public functions, 7 unused imports, 1 test failure; 31 protected findings (30 uncovered functions + `seth_code91.py` unused `collections` import). |

## 1. Exact tip and diff scope: PASS

`cloud_git fetch` of `freebuff/acorn-wildcard-shadowing` resolved to `db2f1cb9b9fdd8fd8c940031002fb6dc091b9868`; the clean detached checkout HEAD also returned `db2f1cb9b9fdd8fd8c940031002fb6dc091b9868`. The same fetch after all checks still returned `db2f1cb9b9fdd8fd8c940031002fb6dc091b9868`.

`git diff --shortstat fd658bb..db2f1cb`: `17 files changed, 3706 insertions(+), 77 deletions(-)`. `git show --stat 17294cd`: 16 files, `+3368/-45`, including the new `drain-record/` directory; `git diff --shortstat 17294cd..db2f1cb`: 3 files, `+27/-5` (`drain-record/README.md`, `drain-record/rebuild_drain.sh`, `naroth/docs/merge-readiness.md`). No production code is changed in the final tip commit.

## 2. Skipped tests: PASS

Quality gate command run on exact checkout:

```sh
cd .audit-acorn-db2f1c/naroth
PYTHONDONTWRITEBYTECODE=1 python3 -B quality_gate98.py --state /tmp/acorn-owner-gate-db2f1c
```

Result, rc=0:

```text
QUALITY_GATE PASS state=pass passed=891 failed=0 skipped_tests=0 commands_passed=4 commands_failed=0 skipped_commands=0 total_seconds=921.314 exit_code=0
```

`/tmp/acorn-owner-gate-db2f1c/quality-report.json`: `tests_run=891`, `passed=891`, `failed=0`, `tests_skipped=0`, `commands_skipped=0`. Suites: focused `218/218`, targeted `109/109`, wider `563/563`, end_to_end `1/1`; every suite `tests_skipped=0`.

Focused checks (all pass):

- `test_quality_gate98.QualityGateTests.test_skipped_unittest_test_fails_gate_and_is_reported_separately`: passes; injects a skipped unittest test and asserts gate rc=1, `state=fail`, `tests_skipped=1`, `commands_skipped=0`, failed command output `skipped tests are not allowed`, and the fast-mode `skipped_tests=0/skipped_commands=1` split.
- `test_quality_gate98.QualityGateAuditTests.test_parse_unittest_counts_subtracts_skipped_from_failed_totals`: passes; parses skipped tests separately from failed/passed counts.
- `test_self_develop96.ContainerRunnerTests.test_missing_docker_runtime_fails_closed_and_excludes_outside_file`: passes. The replacement Docker test uses `PATH=""`, asserts Docker preflight is unavailable with `Docker CLI not found`, `sandbox()` returns `status="unavailable"` and `receipt=None`, `isolation="docker"`, and the outside secret file path is excluded from the container command. There is no `SkipTest` in that test/file.

`quality_gate98.py` now records `tests_skipped` per suite, marks a command with `tests_skipped>0` as failed with exit code 1 and prefix `skipped tests are not allowed`, and prints `skipped_tests` and `skipped_commands` separately.

**Static note:** conditional POSIX/non-loopback/torch/local-e2e skip guards still exist in other test files (`test_environment_doctor98.py`, `test_selfdev_repair101.py`, `test_selfdev_evidence_share99.py`, `test_runtime.py`, `test_selfdev_local_e2e97.py`), but none skipped on this host: the gate run reports `tests_skipped=0`, and the end-to-end suite ran 1 test with 0 skipped. A condition that did skip would now fail the gate.

## 3. Protected count and queue IDs: FAIL for exact queue match

Fresh discovery at exact tip (probes off and probes on; identical IDs):

- `python3 -B selfdev_finder101.py discover --repo . --no-probes --tests --test-module test_selfdev_import97 --limit 200` and the same without `--no-probes` returned exactly `200` findings: `uncovered_public_function=192`, `unused_import=7`, `test_failure=1`.
- Protected findings: **31** = **30 uncovered public functions** + **`seth_code91.py` unused import `collections`** (`disc-unused-import-seth-code91-6726e4af44a9`).
- Non-protected findings: 169 (`162` uncovered public functions, `6` unused imports, `1` failing test `test_selfdev_import97.ImportTests.test_actual_packet`).

`drain-record/manifest.json`:

- 200 entries, `done=158`, `blocked=42` (30 protected blocked + 12 non-protected blocked).
- All protected entries by target path: **31 total** = 30 blocked + 1 done (`disc-uncovered-public-function-self-evolve97-63e6f938fd01`, target `self_evolve97.py:observe`, `state=done`, `capability_passed=true`).
- Protected ID set comparison against fresh discovery: **30 common IDs**, but not identical:
  - Fresh discovery has `disc-uncovered-public-function-self-evolve97-f5b0749e635b` (`discovery:uncovered_public_function:self_evolve97.py:publish_status`) which is **not** in the manifest queue.
  - Manifest queue has `disc-uncovered-public-function-self-develop96-c6a15c0cc320` (`discovery:uncovered_public_function:self_develop96.py:guarded_local_run`, blocked protected) which is **not** in fresh discovery at exact `db2f1cb`.
- `naroth/docs/merge-readiness.md:457` says the queue itself has `30` protected entry IDs; the manifest actually has 31 protected entries (30 blocked + 1 done) and 169 non-protected queue entries, matching the 31/169 discovery split but not the exact protected IDs above.

So fresh discovery's 31-protected count is confirmed, and the 30 blocked protected entries are real, but the queue protected entry count/ID set does not exactly match fresh discovery at the exact tip.

## 4. Reproducible drain record: PASS for committed verification, with limits

Fresh local clone of exact `db2f1cb9` (cloned from the exact detached checkout, `--no-local`, then checked out `db2f1cb9`):

```text
python3 -B drain-record/verify_drain.py
COMMITTED_RECORD_OK {"chain_index": 271, "evidence_bundle_file_sha256": "3b46840976a73051743196038ff2fb7d2a2b7881639593a2ab6858c5f2cd3c18", "evidence_head_file_sha256": "1ab11843df21f7399e0aa98d2d170becb7a887716fcb9e72a9f797e011b69599", "full_chain_chain_length": 272, "full_chain_signatures_checked": 272, "head_signature_status": "valid", "queue_sha256": "3080d51b60c5ec20b113ea7ab9d19288f18907081eb392dae4e502795d553d2b", "record_id": "e773b175fc6940cd9438e8fb380ab191", "run_log_sha256": "e446b2535e0b221cb8913da8de0e99b21f9de19fc2b581e94fbbf3707c0227eb"}
VERIFY_DRAIN PASS
```

`verify_drain.py` checks: head evidence file SHA256, evidence bundle file SHA256, public key file SHA256, manifest head equals `head.json`, canonical bundle hash equals `head.json`, public-key material readable, key id matches manifest, head evidence record signature valid (`head_signature_status=valid`), record id/chain index/session/previous bundle match, chain-length numbers consistent, and manifest state/outcome sums add to `entries_total`/`run_log_rows`.

Committed record is actually in the commit: `git ls-tree -r --name-only db2f1cb -- drain-record` lists 7 files (`README.md`, `manifest.json`, `verify_drain.py`, `rebuild_drain.sh`, `review-public-key.txt`, `evidence/head.json`, `evidence/e773b175fc6940cd9438e8fb380ab191.json`). They were added in `17294cd`; `db2f1cb` updates README/rebuild script (and docs). Clean checkout contains them; the worktree was clean before checks, and tests produced one untracked `naroth/__pycache__/` directory that was removed with the checkout.

Secret/key check: `review-public-key.txt` is only the 2-line public key (`seth-ed25519-public-v1` + base64 public key); no private key file exists. Scan of `drain-record/` found no private-key material (`seth-ed25519-private`, `BEGIN ... PRIVATE KEY`, `"private_key"`), no raw run log, no `/tmp` or `/workspace` paths in manifest; the only key mentions are README/notes and `rebuild_drain.sh` creating a fresh temporary key outside the repo. The evidence bundle contains the signed head record with `signing_public_key`/`signature` (public verification fields), not a private key.

**Limits / unverified hashes:** the committed record does not include raw `work-queue.json` or `work-queue-runs.jsonl`; `verify_drain.py` in committed mode prints the manifest's recorded `queue_sha256` and `run_log_sha256` but cannot recompute them without `--state <live-state-dir>`. No live drain state was present on this machine. The manifest claims full-chain verification (`full_chain_chain_length=272`, `full_chain_signatures_checked=272`, verified from drain-state at record time), but the committed `evidence/` contains only the head record; full 272-record chain verification is therefore not independently reproducible from the committed files alone. The committed head record signature and all committed digests were verified.

## 5. 11 newly closed entries and remaining 42 blocked entries: PASS with caveat

Manifest `newly_closed_targets` has exactly 11 targets; each maps to a manifest entry with `state=done`, `capability_passed=true`, `last_outcome=done`, and a unique evidence chain index/record id (indices 261-271):

- `test_selfdev_import97.py:test_actual_packet` (idx 270, record `d9fcbb11a1c64a32842c7afec418b619`)
- `cognition_eval97.py:validate` (271, `e773b175fc6940cd9438e8fb380ab191`)
- `cognition_train97.py:replay_loss` (261, `e66bf1c7ebb04958b29902f29af00961`)
- `context86.py:operation` (262, `0fb9611db5a64100b5b9f3a438db0cc3`)
- `efficiency_benchmark.py:measure` (263, `9d9d46a1cac74157b4e2e82c079b2f16`)
- `grounded.py:populate_reference` (264, `6df309a3bbf54766b0f53d3bb206635f`)
- `language87.py:conditional` (265, `7abc2548ec344838a348fb7e58ac29b9`)
- `self_dossier.py:archived_body` (266, `6e6e2021c9d94801b8c3cda72755695e`)
- `speed_benchmark11.py:median` (267, `008437c0a57f44e8af043ddc45ed7137`)
- `synthesis.py:check_inputs` (268, `fe693f356f1a4dbdb62ac54df43fe9ce`)
- `workflow.py:diagnose` (269, `a03cb5f7af2a4a858ffaf7eab8ce6b10`)

Real guarded tests/fixtures are present and pass:

- `naroth/selfdev_repair101.py:532-559,796` defines concrete fixtures for the 10 function targets (timing callables, module JSON, workflow DB, reference DB/digest, dossier DB/audit, compose table, seth model/native text rows, language brain/tokenizer, synthesis prompt/spec); `naroth/test_selfdev_repair101.py:671-711` runs `plan_finding` for all 10 and asserts each is planned with a real `expected` value, while 7 refusal cases stay refused with real reasons. Passed: `test_new_real_fixtures_plan_remaining_entries_and_keep_deterministic_refusals` and `test_large_result_over_guard_capture_limit_returns_full_real_value` (`Ran 2 tests ... OK`).
- `naroth/test_selfdev_repair101.py:398-425` tests guard-safe packet fixture for `test_selfdev_import97.py` and runs the real `test_selfdev_import97.py` subprocess with the fixture packet; asserts `Ran 9 tests` and no skip. Passed: `test_real_cli_fixture_plan_uses_guard_safe_packet_builder` and `test_real_local_cli_fixture_runs_test_selfdev_import97_without_skip`.
- All 158 `done` entries satisfy `capability_passed=true`, `last_capability_passed=true`, `last_outcome=done`, 32-char evidence record id, and evidence chain index 1-271 (200 unique indices).

Remaining `42` blocked entries in the manifest:

- **30 protected blocked entries** (`reason="repair planner refused: source path is outside repair scope"`): ids/targets are the 30 protected queue entries listed above minus the done `observe` entry. Re-running `repair.plan_finding` at exact `db2f1cb` returns `refused` with the exact same reason for **30/30**.
- **12 non-protected blocked entries** (`manifest` reasons) are real environment/permission refusals: 4 sandbox child-process blocks (`collaboration_mailbox.py:fetch`, `collaboration_room.py:local_health`, `local_verification66.py:brain`, `release_updater.py:gh_json`), 1 sandbox network-socket block (`collaboration_room.py:serve`), 1 missing `tkinter` (`activity_monitor.py:window`), 2 non-deterministic candidate calls (`repair_demo21.py:paired_timing`, `workflow.py:lock`), 1 process-specific RSS (`multiplicity99.py:memory_mib`), 1 wall-clock benchmark (`speed_benchmark11.py:inference`), 1 SQLite disk I/O benchmark refusal (`speed_benchmark11.py:storage`), and 1 SQLite-schema/server refusal (`wiki.py:serve`).
- At exact tip, re-running `plan_finding` on all 12 returns `refused` **12/12**; 7 reasons match the manifest text exactly and 5 have updated/clearer refusal wording (`activity_monitor` tkinter/display, `repair_demo21` wall-clock timings, `speed_benchmark11:storage` wall-clock/RSS, `wiki:serve` local HTTP socket blocked, `workflow:lock` file-lock context manager). All are honest refusals, none silently passed or weakened.

**Caveat:** the protected ID mismatch in section 3 also affects this section: fresh discovery has one protected finding not in the queue (`self_evolve97.py:publish_status`) and the queue has one extra protected finding not in fresh discovery (`self_develop96.py:guarded_local_run`); the manifest's 42 blocked entries themselves are honest and all 30 blocked protected entries are correctly refused.

## 6. Audit tool, gate, and fresh discovery summary

- Audit tool on `work/accuracy-auditor` (50 cases): `SUMMARY: 0 PASS (hole still present), 50 FIXED (hole closed), 0 ERROR`, rc=0; 50 `FIXED` lines, 0 `PASS`, 0 `ERROR`.
- Quality gate: `QUALITY_GATE PASS ... passed=891 failed=0 skipped_tests=0 commands_passed=4 commands_failed=0 skipped_commands=0 ... exit_code=0`, rc=0; report `tests_run=891`, `passed=891`, `failed=0`, `tests_skipped=0`.
- Fresh discovery at exact `db2f1cb` (probes off and on): `200` findings = `192` uncovered public functions + `7` unused imports + `1` test failure; `31` protected findings (30 uncovered public functions + `seth_code91.py` unused `collections`).

## Unverified / limits

- Could not verify the raw queue/run-log SHA256 hashes from a clean clone because `work-queue.json` and `work-queue-runs.jsonl` are not committed; only the manifest records those digests. `--state` was not available. The 272-record full evidence chain is not committed (only head record is); full-chain verification is claimed from drain state at record time and was not independently rerun.
- Full 200-entry drain was not rerun (multi-hour operation); manifest and committed record artifacts were checked instead.
- Conditional test skip guards remain in some gate-suites files for non-POSIX/missing-feature hosts; none triggered on this Linux host, and the gate now fails if any unittest test skips.
- Independent probes in this audit were focused checks of the four caveats, not an exhaustive proof of all possible variants.
