# Audit of Acorn Dev commit `1ff07b7d`

- Branch audited: `freebuff/acorn-wildcard-shadowing` (read-only detached checkout)
- Exact commit tested: `1ff07b7db7bfab39bc493114f8f30f86ffeb8616` (`Correct committed drain queue and commit verifiable full evidence history`)
- Parent: `ce800cc2f6dce3ae53682790cdae8959d512dd5d` (`Record staged fresh drain rebuild results and coverage regression`)
- Remote branch tip: `1ff07b7db7bfab39bc493114f8f30f86ffeb8616` at the start and again at the end of the audit; no newer commit was present.
- Audit date: 2026-12-19 (commit date 2026-12-18)
- Audit scope: 281 files, `+1288/-98` since `ce800cc2`: 276 added and 5 modified.
  - Modified: `drain-record/README.md`, `drain-record/manifest.json`, `drain-record/verify_drain.py`, `naroth/docs/merge-readiness.md`, `naroth/test_drain_record.py`.
  - Added: `drain-record/correction-head.json`, `drain-record/state/work-queue.json`, `drain-record/state/work-queue-runs.jsonl`, `drain-record/evidence/head.json` remains the historical head, plus 273 added evidence files (271 other historical records + 2 new signed correction records; total 275 JSON files under `evidence/`: head + 274 records).
  - No production planner or repair code is changed.
- Detached checkout stayed clean at exact `1ff07b7db7bfab39bc493114f8f30f86ffeb8616`; temporary worktree, bundle, fresh clones, gate state and logs were removed before this note was committed. No target branch edit, merge or push was made. The follow-up Acorn rebuild against the corrected queue is not audited here.

## Result summary

| Check | Result |
| --- | --- |
| Exact hash, parent and diff scope | **PASS**: `1ff07b7db7bfab39bc493114f8f30f86ffeb8616`, parent `ce800cc2f6dce3ae53682790cdae8959d512dd5d`; 281 files, `+1288/-98`; only drain-record data/verifier/docs/tests. |
| Fresh clone committed record verification | **PASS**: fresh bundle clone at exact commit; `python3 -B drain-record/verify_drain.py` -> `VERIFY_DRAIN PASS`, rc=0. All 274 evidence records have matching bundle SHA256, valid Ed25519 signatures, contiguous indexes 0..273 and 0 chain-link errors; 200 manifest entry evidence records checked. Historical 272-record chain still verifies. |
| Historical evidence preservation | **PASS with stated limit**: historical `head.json` and head bundle `e773b175...json` are byte-for-byte equal to `ce800cc2`, and the public key is byte-for-byte equal. The first 270 run-log rows hash to the old manifest's `run_log_sha256` (`e446b253...`), confirming byte-preserved historical prefix. The 271 other historical evidence records were not tracked in `ce800cc2`, so a direct old-commit byte diff is not possible; their full 272-record chain verifies anchored to the unchanged historical head/bundle/signatures/links. |
| Fresh clone discovery matches committed queue | **PASS**: recreated fresh state and ran `selfdev_queue100.py discover ... --limit 200 --tests --test-module test_selfdev_import97`; 200 entries, targets exactly equal (`targets_equal=True`), IDs exactly equal (`ids_equal=True`) to committed queue. `self_evolve97.py:publish_status` present; `self_develop96.py:guarded_local_run` absent; `self_evolve97.py:observe` present. |
| Queue and record corrections | **PASS**: committed queue has 200 entries, `done=157`, `blocked=43`; 31 protected blocked with reason `repair planner refused: source path is outside repair scope`. Manifest agrees. `work-queue.json` SHA256 `7de4dd7c...` and `work-queue-runs.jsonl` SHA256 `e91a817f...` match actual files. Run log has 272 rows (`done=159`, `blocked=113`), 0 missing evidence refs, 0 duplicate refs. |
| `self_evolve97.py:observe` correction | **PASS**: manifest entry `disc-uncovered-public-function-self-evolve97-63e6f938fd01` changed from `done` (`capability check passed`, chain 229) to `blocked` (`repair planner refused: source path is outside repair scope`, chain 273, record `c6d5f8c28d724a91899927d536440dec`). Old state/reason retained in correction fields; manifest, queue and run log agree. |
| Two new signed records from supervisor cycles | **PASS for record consistency; direct re-execution unverified**: both are signed `seth-development-evidence-v1` records, chain index 272 (`7dbf9402a5344e0aa1623e091d6d7ac2`) and 273 (`c6d5f8c28d724a91899927d536440dec`), linked to previous head and to each other, status `planner_refused`, same schema as historical planner_refused records, 11/11 test results passed, candidate commit null, base commit `69993169...` equal to the historical head record's candidate commit, created_at `1797596524` and `1797596588` (64s apart, matching supervisor session cooldown). Queue/run-log rows point to these records. |
| Secret and owner-data scan | **PASS**: no private key, secret, password, token or owner data added. Only tracked key-like file is unchanged public-only `drain-record/review-public-key.txt`. New queue/run-log expose local temporary/workspace paths (`/tmp/naroth-drain-final7/...`, `/tmp/seth-local-...`, `/workspace/chats/...`); no credentials or personal owner data found; workspace path already present in parent `naroth/docs/merge-readiness.md`. |
| Full quality gate at exact commit | **PASS**: `QUALITY_GATE PASS state=pass passed=905 failed=0 skipped_tests=0 commands_passed=4 commands_failed=0 skipped_commands=0 total_seconds=1107.789 exit_code=0`, rc=0. Suites: focused 225/225, targeted 109/109, wider 570/570, end_to_end 1/1; every suite `tests_skipped=0`. |

## 1. Exact commit and fresh committed verification

`cloud_git fetch` of `freebuff/acorn-wildcard-shadowing` resolved `FETCH_HEAD` to `1ff07b7db7bfab39bc493114f8f30f86ffeb8616`. The detached worktree HEAD was identical and clean. A fresh clone was made from a bundle of the exact commit and confirmed clean at the same hash.

In the fresh clone:

```text
python3 -B drain-record/verify_drain.py
COMMITTED_RECORD_OK {"chain_index": 271, "correction_full_chain_length": 274, "correction_full_chain_signatures_checked": 274, "correction_head_chain_index": 273, "correction_head_record_id": "c6d5f8c28d724a91899927d536440dec", "entry_evidence_records_checked": 200, "evidence_bundle_file_sha256": "3b46840976a73051743196038ff2fb7d2a2b7881639593a2ab6858c5f2cd3c18", "evidence_head_file_sha256": "1ab11843df21f7399e0aa98d2d170becb7a887716fcb9e72a9f797e011b69599", "full_chain_chain_length": 272, "full_chain_signatures_checked": 272, "head_signature_status": "valid", "historical_chain_length": 272, "historical_chain_signatures_checked": 272, "queue_sha256": "7de4dd7c29674144fae2fb17275c3d7aa6868a4cb92546c1fc9e00b01df346b7", "queue_states": {"blocked": 43, "done": 157}, "record_id": "e773b175fc6940cd9438e8fb380ab191", "run_log_rows": 272, "run_log_sha256": "e91a817fe503f02e7e17ebe269085bee152af3fca638faf16c8a7f3549588d86"}
VERIFY_DRAIN PASS
rc=0
```

Independent checks on the same clone:

- 274 record files under `drain-record/evidence/` (excluding `head.json`): every `bundle_sha256` matches the computed value; every Ed25519 signature verifies with `review-public-key.txt`; chain indexes are contiguous 0..273; previous record ID/hash links have 0 errors.
- Historical head `evidence/head.json` SHA256 `1ab11843df21f7399e0aa98d2d170becb7a887716fcb9e72a9f797e011b69599` and historical head bundle `evidence/e773b175fc6940cd9438e8fb380ab191.json` SHA256 `3b46840976a73051743196038ff2fb7d2a2b7881639593a2ab6858c5f2cd3c18` are byte-equal between `ce800cc2` and `1ff07b7d`. `review-public-key.txt` is byte-equal.
- Historical verification still reports 272 records and 272 signatures valid. Correction chain reports 274 records and 274 signatures valid; `correction-head.json` is the full 274-record head at chain index 273 (`c6d5f8c28d724a91899927d536440dec`), while historical `evidence/head.json` remains the old 272-record head (`e773b175fc6940cd9438e8fb380ab191`, index 271) by design.
- All 7 manifest digests match actual file SHA256 values. Queue SHA256 `7de4dd7c29674144fae2fb17275c3d7aa6868a4cb92546c1fc9e00b01df346b7` and run-log SHA256 `e91a817fe503f02e7e17ebe269085bee152af3fca638faf16c8a7f3549588d86` match the committed raw files.
- Manifest has 200 entries, 200 unique evidence IDs all present in the chain, `done=157`, `blocked=43`. Compared with `ce800cc2`, entry ID sets differ in exactly 2 entries (added `disc-uncovered-public-function-self-evolve97-f5b0749e635b`, removed `disc-uncovered-public-function-self-develop96-c6a15c0cc320`) and one existing entry changed (`self_evolve97.py:observe`). The old manifest `head`, `e773` bundle record and shared historical digests are unchanged; old head/bundle/public-key file bytes are unchanged.

**Historical byte-diff limit:** in `ce800cc2`, `drain-record/evidence/` tracked only `head.json` and `e773b175...json`. The other 271 historical record files were not committed there, so their bytes cannot be directly compared to the old commit. They are verified as a complete 272-record signed history anchored to the unchanged historical head, head bundle and public key, plus the preserved 270-row run-log prefix.

## 2. Fresh clone discovery and queue/record corrections

A fresh discovery state was created and run in a recreated fresh clone from the exact commit:

```sh
selfdev_queue100.py discover --state <fresh-state> --config <fresh-supervisor.json> \
  --local-runner --limit 200 --tests --test-module test_selfdev_import97
```

Result: 200 entries; entry targets and IDs exactly equal the committed queue (`targets_equal=True`, `ids_equal=True`). Earlier direct finder probes on and off also produced 200 findings (192 uncovered public functions, 7 unused imports, 1 test failure) with IDs and targets equal to the fresh queue.

Committed queue and manifest:

- 200 entries: `done=157`, `blocked=43`.
- 31 protected entries are all `blocked`, each with reason `repair planner refused: source path is outside repair scope`; manifest agrees.
- 43 blocked total = 31 protected + 12 other honest refusals; 157 done.
- `self_evolve97.py:publish_status`: ID `disc-uncovered-public-function-self-evolve97-f5b0749e635b`, state `blocked`, evidence record `7dbf9402a5344e0aa1623e091d6d7ac2`, chain index 272. Correction records it was missing from the old queue because old bare-name coverage matched a same-named test reference.
- `self_develop96.py:guarded_local_run`: ID `disc-uncovered-public-function-self-develop96-c6a15c0cc320`, previously blocked with old chain 225 evidence; correction records it as removed because module-scoped coverage finds it covered by `test_self_develop96`; manifest entries no longer contain it.
- `self_evolve97.py:observe`: ID `disc-uncovered-public-function-self-evolve97-63e6f938fd01`, target `discovery:uncovered_public_function:self_evolve97.py:observe`, now `blocked` with `repair planner refused: source path is outside repair scope`, evidence record `c6d5f8c28d724a91899927d536440dec`, chain index 273. Old state `done`, old reason `capability check passed`, replaced evidence chain 229 / record `e598a0b22df744c581e3ec2711f549b5` are retained in the entry and correction metadata. Manifest, queue and run log agree.

Run log:

- 272 rows: outcomes `done=159`, `blocked=113`.
- First 270 rows SHA256 (`e446b2535e0b221cb8913da8de0e99b21f9de19fc2b581e94fbbf3707c0227eb`) equals the old manifest `run_log_sha256`; historical run-log prefix is byte-preserved.
- Last two rows (indexes 270 and 271) are blocked refusals with reason `repair planner refused: source path is outside repair scope`, times `1797596574` and `1797596513`, referencing the two new chain records; 0 missing refs, 0 duplicate refs across the log.

**Minor caveat:** `python3 -B drain-record/verify_drain.py --state drain-record/state` fails with `FAIL: state/evidence/head.json is missing` (`VERIFY_DRAIN FAIL errors=1`) after printing `STATE_MATCH_OK`, because committed `drain-record/state/` contains only the queue and run log, not evidence/head.json. The default committed verification passes. The merge-readiness wording that the committed `state/` satisfies `--state` verification is overstated.

## 3. New signed correction records

`drain-record/evidence/7dbf9402a5344e0aa1623e091d6d7ac2.json` and `drain-record/evidence/c6d5f8c28d724a91899927d536440dec.json`:

- Both are signed `seth-development-evidence-v1` session records with `status=planner_refused`, schema identical to the existing 130 historical `planner_refused` records; both have valid signatures and matching bundle hashes.
- Chain: index 272 previous `e773b175fc6940cd9438e8fb380ab191`; index 273 previous `7dbf9402a5344e0aa1623e091d6d7ac2`.
- Both have 11/11 `test_results` passed, `candidate_commit=None`, `base_commit=699931696e9d12a3f33265e737d28bbb11279e7f`, which equals the candidate commit of historical head record 271.
- Created at `1797596524` and `1797596588` (64 seconds apart, matching the supervisor `session_seconds=60` cadence).
- Queue entries and run-log rows point to these exact record IDs and chain indexes 272/273.

This is consistent with two real queue/supervisor cycles triggered by the corrected queue. Direct re-execution or re-signing is not possible without the private key, which is not committed.

## 4. Full quality gate

Ran the full tracked gate on the exact clean checkout:

```sh
cd <worktree>/naroth
PYTHONDONTWRITEBYTECODE=1 python3 -B quality_gate98.py --state /tmp/acorn-owner-gate-1ff07b7
```

Result, rc=0:

```text
QUALITY_GATE PASS state=pass passed=905 failed=0 skipped_tests=0 commands_passed=4 commands_failed=0 skipped_commands=0 total_seconds=1107.789 exit_code=0
COMMAND focused [PASSED] ...
COMMAND targeted [PASSED] ...
COMMAND wider [PASSED] ...
COMMAND end_to_end [PASSED] ...
REPORT_WRITTEN .../quality-report.json
EXIT_CODE 0
```

`quality-report.json`: `state=pass`, `exit_code=0`, `tests_run=905`, `passed=905`, `failed=0`, `tests_skipped=0`, `commands_passed=4`, `commands_failed=0`, `commands_skipped=0`; focused 225/225, targeted 109/109, wider 570/570, end_to_end 1/1, all with `tests_skipped=0`.

An earlier gate attempt on this host failed only because the wider subprocess hit the gate's hard 600-second timeout under host contention (`QUALITY_GATE FAIL state=fail passed=335 failed=1 skipped_tests=0 commands_passed=3 commands_failed=1 total_seconds=1175.811`; focused 225, targeted 109 and end_to_end 1 passed; wider reported 0 tests run because of the timeout). A direct rerun of the same wider command passed all 570 tests in 526.422s (rc=0), and the full gate rerun above subsequently passed all four suites. No test assertion failed in any run, and no unittest test was skipped in the passing gate run.

## 5. Secret and owner-data scan

- Diff `ce800cc2..1ff07b7d` contains no private key block, password, API key, token or secret. The only tracked key-like file is unchanged `drain-record/review-public-key.txt` (public key only); manifest records `private_key_committed=false`.
- The two new evidence records contain no private-key/secret words, email addresses or owner paths.
- New `state/work-queue.json` and `state/work-queue-runs.jsonl` expose local temporary/workspace paths (`/tmp/naroth-drain-final7/...`, `/tmp/seth-local-...`, `/workspace/chats/96e36c93e6287ae5d7e5272a/...`). No credentials or personal owner data were found; the workspace path already exists in parent `naroth/docs/merge-readiness.md:377`.

## Unverified / limits

- The 271 historical evidence records other than the head bundle were not tracked in `ce800cc2`, so their files cannot be byte-diffed against the old commit; the full 272-record historical chain, signatures and links were verified instead, anchored to the unchanged historical head/bundle/public key and preserved run-log prefix.
- The two new supervisor records were verified for valid signatures, chain linkage, schema consistency, timing and queue/run-log agreement, but the supervisor cycles were not rerun and records could not be re-signed without the private key.
- `verify_drain.py --state drain-record/state` cannot run against the committed `state/` directory because it expects `state/evidence/head.json`; default committed verification passes.
- The follow-up Acorn rebuild against the corrected queue is outside this audit.
