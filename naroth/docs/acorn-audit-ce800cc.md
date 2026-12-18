# Audit of Acorn Dev commit `ce800cc2`

- Branch audited: `freebuff/acorn-wildcard-shadowing` (read-only detached checkout)
- Exact commit tested: `ce800cc2f6dce3ae53682790cdae8959d512dd5d` (`Record staged fresh drain rebuild results and coverage regression`)
- Parent: `cb9ead5db508f83ab3ce301eb7951d65720af7c6` (`Add real fixtures for uncovered develop and multiplicity validate`)
- Earlier rebuild commit in scope: `6dffce532a0b538a64aa807651f2499fdda8e943` (`Fix drain rebuild setup and support bounded stage slices`), parent `db2f1cb9b9fdd8fd8c940031002fb6dc091b9868`
- Remote branch tip: `ce800cc2f6dce3ae53682790cdae8959d512dd5d` at the start and again at the end of the audit; no newer commit was present.
- Audit date: 2026-12-18
- Audit scope since `db2f1cb9`: 12 files, `+4285/-21`.
  - `6dffce53`: 4 files, `+197/-8` (`drain-record/rebuild_drain.sh`, new `drain-record/rebuild_support.py`, `naroth/quality_gate98.py`, new `naroth/test_drain_record.py`).
  - `cb9ead5d`: 2 files, `+8/-0` (`naroth/_torch_fixtures104.py`, `naroth/test_selfdev_repair101.py`).
  - `ce800cc2`: 6 files, `+4080/-13` (`drain-record/README.md`, new `drain-record/rebuild-results.json`, new `drain-record/rebuild-stage-logs.json`, new `drain-record/verify_rebuild.py`, `naroth/docs/merge-readiness.md`, `naroth/test_selfdev_discovery101.py`).
- Detached checkout stayed clean at exact `ce800cc2f6dce3ae53682790cdae8959d512dd5d`; temporary worktree, bundle, disposable clone, rebuild setup, gate state and logs were removed before this note was committed. No target branch edit, merge, deploy, or push was made. The follow-up commit Acorn is preparing was not audited.

## Result summary

| Check | Result |
| --- | --- |
| Exact hash, parent chain and diff scope | **PASS**: `ce800cc2f6dce3ae53682790cdae8959d512dd5d`; 12 files since `db2f1cb9`; all changes are drain-record rebuild support, docs/gate/tests. No production planner change. |
| Fresh clone and committed record verification | **PASS for committed head**: fresh bundle clone at exact commit; `python3 -B drain-record/verify_drain.py` -> `COMMITTED_RECORD_OK ...`, `VERIFY_DRAIN PASS`, rc=0. Manifest/evidence/public-key/verify_drain blobs unchanged from `db2f1cb9`. |
| Rebuild script against disposable clone | **PASS for setup/stage slices, with one minor bug**: setup-only stages 1 and 2 succeed with absolute `/usr/bin/python3`; each creates 100 open entries; candidate policy commit `0e6c655...` matches; stage slices are disjoint and union exactly equals committed 200 IDs. Bare relative `python3` fails because the script resolves it to `<clone>/python3`. Full service run not performed (hours-long). |
| Rebuild verifier and stage chains/signatures/digests | **UNVERIFIED from clean clone / FAIL to reproduce independently**: raw stage queues, run logs, evidence chains, public keys and service logs are not committed. `verify_rebuild.py --root <setup-root> --stages 2` fails with missing `state/evidence/head.json`. Only the committed summary JSON/logs exist; their claimed stage chains, signatures and digests cannot be recomputed from the clone. |
| Independent partition and 199/200 match check on committed summaries | **PASS for arithmetic/consistency**: 200 unique entries, 0 missing, 0 extra; stage logs match results; 199/200 states match, 193/200 reasons match (7 mismatches); matches README/merge-readiness claims. |
| `self_evolve97.py:observe` difference | **PASS (honest and documented)**: manifest has it `done` (`capability check passed`); fresh rebuild has it `blocked` (`source path is outside repair scope`); README, merge-readiness, stage logs and results record this exact one state mismatch. Manifest and signed head were not modified; current module-scoped regression test passes. |
| Secret / owner-data scan of diff | **PASS**: no private key, secret or owner data added. Only the existing 2-line public key is tracked; rebuild script creates a fresh temporary private key outside the repo. Stage logs use `<REBUILD_ROOT>` sanitization. New docs mention temporary paths `/tmp/naroth-rebuild-proof` and `/tmp/naroth-drain-final7/state` but no owner data or credentials. |
| Full quality gate at exact commit | **PASS**: `QUALITY_GATE PASS state=pass passed=899 failed=0 skipped_tests=0 commands_passed=4 commands_failed=0 skipped_commands=0 total_seconds=743.435 exit_code=0`, rc=0. Gate counts skipped tests (`tests_skipped=0` per suite; skip-injection and parser tests pass). |
| Old issue: protected queue IDs vs fresh discovery | **STILL FAILS (unchanged mismatch)**: fresh discovery at `ce800cc2` (probes off and on) has 200 findings with 31 protected (30 uncovered public functions + `seth_code91.py` unused import); manifest has 31 protected (30 blocked + 1 done `observe`); 30 common protected IDs. Fresh discovery has `self_evolve97.py:publish_status` not in manifest; manifest has `self_develop96.py:guarded_local_run` not in fresh discovery. |
| Old issue: raw chain check from a clone | **STILL STANDS**: committed evidence contains only the signed head record; the full committed 272-record chain is not committed. New stage outputs are summaries only, not raw evidence chains/keys. Verifier cannot run against committed artifacts; raw queue/run-log digests remain unverifiable. |

## 1. Exact commit and rebuilding setup from a fresh clone

`cloud_git fetch` of `freebuff/acorn-wildcard-shadowing` resolved to `ce800cc2f6dce3ae53682790cdae8959d512dd5d`. The detached worktree HEAD was identical and clean. Re-fetch at the end again returned `ce800cc2f6dce3ae53682790cdae8959d512dd5d`.

A fresh clone was made from a git bundle of `ce800cc2` (`git -C <worktree> bundle create <bundle> HEAD`, then `git clone <bundle> <clone>`), checked out at the exact commit, and confirmed clean. In that clone:

```text
python3 -B drain-record/verify_drain.py
COMMITTED_RECORD_OK {"chain_index": 271, "evidence_bundle_file_sha256": "3b46840976a73051743196038ff2fb7d2a2b7881639593a2ab6858c5f2cd3c18", "evidence_head_file_sha256": "1ab11843df21f7399e0aa98d2d170becb7a887716fcb9e72a9f797e011b69599", "full_chain_chain_length": 272, "full_chain_signatures_checked": 272, "head_signature_status": "valid", "queue_sha256": "3080d51b60c5ec20b113ea7ab9d19288f18907081eb392dae4e502795d553d2b", "record_id": "e773b175fc6940cd9438e8fb380ab191", "run_log_sha256": "e446b2535e0b221cb8913da8de0e99b21f9de19fc2b581e94fbbf3707c0227eb"}
VERIFY_DRAIN PASS
rc=0
```

The manifest, head evidence, record bundle, public key and `verify_drain.py` have identical blob hashes at `db2f1cb9` and `ce800cc2`; none was rewritten. The head Ed25519 signature verifies with the committed public key. The committed manifest still records 200 entries, `done=158`, `blocked=42`, 270 run-log rows, 272-record chain and 272 signatures.

### Rebuild script setup-only runs on the clone

The script was run against the fresh clone with `DRAIN_SETUP_ONLY=1`, two deterministic stage slices, and absolute Python `/usr/bin/python3` (required because this host's usable Python is `/usr/bin/python3` with torch 2.6.0+cpu):

```sh
REBUILD_STAGE_INDEX=1 REBUILD_STAGE_COUNT=2 DRAIN_SETUP_ONLY=1 \
  REPO_SOURCE=<clone> <clone>/drain-record/rebuild_drain.sh <root>/stage1 /usr/bin/python3
REBUILD_STAGE_INDEX=2 REBUILD_STAGE_COUNT=2 DRAIN_SETUP_ONLY=1 \
  REPO_SOURCE=<clone> <clone>/drain-record/rebuild_drain.sh <root>/stage2 /usr/bin/python3
```

Both exited 0 with:

```text
REBUILD_SETUP_OK candidate_commit=0e6c655df9dff8fd26f422521bb2812f69620d07 entries=100 stage_index=1 stage_count=2 state=<root>/stage1/state
REBUILD_SETUP_OK candidate_commit=0e6c655df9dff8fd26f422521bb2812f69620d07 entries=100 stage_index=2 stage_count=2 state=<root>/stage2/state
```

- Each candidate repo HEAD is the exact declared policy commit `0e6c655df9dff8fd26f422521bb2812f69620d07` on base `e41b9a962728d8f4f545d0514a38ae68c9e14ddb`, clean.
- Fresh discovery created 200 entries (signals: 192 uncovered public functions, 7 unused imports, 1 test failure); each stage queue has 100 unique `open` entries; the two stage ID sets are disjoint and their union equals the committed manifest's 200 IDs exactly.
- `stage-slice.json` IDs match each queue; `rebuild_support.py` focused tests (three tests) pass.
- **Minor script bug found:** passing bare `python3` as the optional Python argument fails with `error: <clone>/python3 cannot import torch`. In `rebuild_drain.sh`, a non-absolute `$PYTHON` is resolved with `cd "$(dirname "$PYTHON")"`, so `dirname python3` is `.` and it looks for `<cwd>/python3`. Passing an absolute Python path works. The documented `<TORCH_PYTHON>` command uses an absolute path, so this does not block the documented command, but `[python]` should not accept a bare command name.

### Verifier against clone/setup-only output

`python3 -B drain-record/verify_rebuild.py --root <root> --stages 2` on the setup-only root exits 1 with `FileNotFoundError: .../stage1/state/evidence/head.json` and the same for stage2 (plus 200 missing entries). This is expected after setup-only because no service/evidence ran. More importantly, the raw stage state/evidence required by `verify_rebuild.py` is not committed anywhere in `ce800cc2`: `git ls-files` contains only the 11 files under `drain-record/`, with `rebuild-results.json` and `rebuild-stage-logs.json` holding summaries/entries, not `work-queue.json`, `work-queue-runs.jsonl`, evidence bundles, public keys or service logs. A full 200-entry fresh service run was not performed in this audit: the service has a hard-coded 60-second cooldown and the recorded stage elapsed time is about 4840 seconds for stage 2 alone (hours for both stages).

## 2. Committed rebuild results: what is independently checkable

Independent recomputation from `drain-record/rebuild-results.json`, `drain-record/rebuild-stage-logs.json` and `drain-record/manifest.json`:

- Stage entry partition: stage 1 has 100 entries, stage 2 has 100 entries; across stages 200 unique IDs, **0 missing and 0 extra** versus the committed manifest. Stage logs entries equal results entries and match `stage_dir_entry_ids`.
- Queue states: stage1 `done=77 blocked=23`; stage2 `done=80 blocked=20`; total `done=157 blocked=43` versus committed `done=158 blocked=42`.
- Run-log rows/outcomes: stage1 107 rows (`done=77 blocked=30`); stage2 103 rows (`done=80 blocked=23`); total 210 rows (`done=157 blocked=53`) vs committed 270 rows (`done=159 blocked=111`), expected because historical reopens differ.
- Claimed evidence chains: stage1 `chain_length=106`, `signatures_checked=106`, `chain_index=105`, `chain_status=valid`, `signature_status=valid`, `is_head=true`, bundle hash `2c4bc21a...`; stage2 `101/101`, index 100, both valid, bundle hash `799d60b1...`; total 207. Stage logs/results agree on these values; stage `errors` lists are empty.
- **199/200 match claim confirmed on the committed summaries**: 199 of 200 entry states match the manifest. The one state mismatch is `disc-uncovered-public-function-self-evolve97-63e6f938fd01` (`self_evolve97.py:observe`), manifest `done` vs rebuild `blocked`.
- **7 reason mismatches confirmed**: 6 other still-blocked entries use current planner wording, and the 7th is the `observe` state difference; 193/200 reason strings match.
- Digest table in README/merge-readiness matches the values in `rebuild-results.json`; all stage digests differ from the committed single-state digests (expected: fresh keys, timestamps, split states).
- **Run-log evidence reference caveats:** stage 1 has a duplicate evidence ref (`9a9d8c7e...` rows 60/61); stage 2 has a duplicate ref (`967cb9ee...` rows 59/60) and **1 unresolved run-log ref** (`disc-uncovered-public-function-praxis100-2e40e69ca673`, outcome `blocked`, reason `deadline`, record id `e2547cdbd59e4452b711cc1539b0e15b`, signature `unavailable`). `verify_rebuild.py` records these in counts but does not make them errors; current queue entries missing evidence is 0, so the documented claim that every current queue entry has a valid signed evidence reference is not contradicted. However the unresolved run-log row and duplicate refs are not mentioned in README/merge-readiness.
- **Limits:** the claimed 207 stage signatures, chain validity, canonical bundle hashes and stage digests are only summary fields in the committed JSON; raw stage evidence/keys are not committed, so they could not be independently recomputed from a clean clone. `verify_rebuild.py` itself computes `all_stage_chains_valid` from the stage head verification errors only; unresolved/duplicate run-log refs do not fail it.

## 3. `self_evolve97.py:observe` difference and non-forgery

This difference is honestly documented and consistent across artifacts:

- Manifest entry `disc-uncovered-public-function-self-evolve97-63e6f938fd01` has `target=discovery:uncovered_public_function:self_evolve97.py:observe`, `state=done`, `capability_passed=true`, `reason="capability check passed"`, chain index 229, evidence record `e598a0b2...`.
- `rebuild-results.json` `state_mismatches` records expected `done`, actual `blocked`; stage logs `known_committed_record_difference` records the same entry and reason `repair planner refused: source path is outside repair scope`; README and merge-readiness explain the cause and say the committed manifest/head were left unchanged.
- Commit `17294cd7` introduced module-aware coverage references (`_file_references_module_symbol` / `_referencing_test_modules(..., relpath)`), so a same-named `observe()` reference in another module no longer satisfies coverage for `self_evolve97.py:observe`; `self_evolve97.py` is in the protected prefix set and the planner refuses edits (`source path is outside repair scope`). The new regression test `test_uncovered_coverage_is_module_scoped_not_bare_symbol_name` passes.
- Manifest and signed head were not rewritten: their blob hashes are identical before and after `ce800cc2`, `verify_drain.py` verifies the committed head signature and digest consistency, and `ce800cc2` adds no change to `manifest.json` or `evidence/`.

## 4. Quality gate: PASS, skipped tests counted

Ran the full tracked gate on the exact clean checkout:

```sh
cd <worktree>/naroth
PYTHONDONTWRITEBYTECODE=1 python3 -B quality_gate98.py --state /tmp/acorn-owner-gate-ce800cc
```

Exit 0, output:

```text
QUALITY_GATE PASS state=pass passed=899 failed=0 skipped_tests=0 commands_passed=4 commands_failed=0 skipped_commands=0 total_seconds=743.435 exit_code=0
COMMAND focused [PASSED] ...
COMMAND targeted [PASSED] ...
COMMAND wider [PASSED] ...
COMMAND end_to_end [PASSED] ...
REPORT_WRITTEN .../quality-report.json
EXIT_CODE 0
```

`quality-report.json`: `state=pass`, `exit_code=0`, `tests_run=899`, `tests_skipped=0`, `commands_passed=4`, `commands_failed=0`, `commands_skipped=0`; focused 222/222, targeted 109/109, wider 567/567, end_to_end 1/1, every suite `tests_skipped=0`. Compared with prior audit 891 tests, the gate now includes 3 `test_drain_record` tests in focused and wider plus the new discovery regression test (total 899 across suites).

Skipped-test accounting is present and works: `quality_gate98.py` parses `skipped=` separately, records `tests_skipped` per suite, and fails a command with `tests_skipped>0` (`skipped tests are not allowed`, exit code 1). Focused checks pass:

- `test_quality_gate98.QualityGateTests.test_skipped_unittest_test_fails_gate_and_is_reported_separately`
- `test_quality_gate98.QualityGateAuditTests.test_parse_unittest_counts_subtracts_skipped_from_failed_totals`
- new `test_selfdev_discovery101...test_uncovered_coverage_is_module_scoped_not_bare_symbol_name`
- all 3 `test_drain_record` tests

No unittest test was skipped in this full gate run.

## 5. Old `db2f1cb9` issues: still present

### Protected queue IDs vs fresh discovery: STILL STANDS

Fresh discovery at exact `ce800cc2` (`selfdev_finder101.py discover --repo . --tests --test-module test_selfdev_import97 --limit 200`, with probes on and with `--no-probes`; both runs produced identical results):

- 200 findings: `uncovered_public_function=192`, `unused_import=7`, `test_failure=1`.
- 31 protected findings: 30 uncovered public functions + `seth_code91.py` unused import `collections`.
- Manifest protected entries: 31 (30 blocked + 1 done `observe`).
- Common protected IDs: 30. Fresh discovery includes `disc-uncovered-public-function-self-evolve97-f5b0749e635b` (`self_evolve97.py:publish_status`) not in the manifest; manifest includes `disc-uncovered-public-function-self-develop96-c6a15c0cc320` (`self_develop96.py:guarded_local_run`) not in fresh discovery.
- The mismatch is unchanged from `db2f1cb9`. Note: `rebuild_drain.sh` uses candidate repo base `e41b9a96` and fresh setup discovery produced the old manifest's 200 IDs exactly (including `guarded_local_run`), so the rebuild partition matches the manifest, but fresh discovery on the current branch still has the mismatch.

### Raw chain and raw digests from a clone: STILL STANDS

- `drain-record/evidence/` still contains only `head.json` and the head record `e773b175...json`; the other 271 records of the committed chain are not committed. `verify_drain.py` verifies the head signature/digests but cannot verify the full 272-record chain without raw drain state.
- The new stage rebuild files (`rebuild-results.json`, `rebuild-stage-logs.json`) are summaries; the raw stage evidence chains, public keys, queues, run logs and service logs are not committed. Therefore stage chain/signature/digest claims cannot be checked from a clone without running the multi-hour service rebuild.
- Raw `work-queue.json` / `work-queue-runs.jsonl` remain uncommitted, so the committed manifest's queue/run-log SHA256 values still cannot be recomputed from the clone.

### New minor rebuild-script issue

- `rebuild_drain.sh` bare relative Python name bug (see section 1): `./drain-record/rebuild_drain.sh <out> python3` resolves to `<cwd>/python3` and fails; use an absolute path (as the documented `<TORCH_PYTHON>` command does). `rebuild_support.py` and the two-stage setup otherwise work.

## 6. Secret and owner-data check: PASS

- Diff `db2f1cb9..ce800cc2` contains no private key, secret, password, token, API key, or owner data; `git ls-files` has only `drain-record/review-public-key.txt`, which is unchanged and contains only the `seth-ed25519-public-v1` public key.
- `rebuild_drain.sh` generates a fresh temporary private key under `<output-dir>/review.key` outside the repository; setup temp keys were deleted with the disposable setup directory.
- New JSON/log files contain no `/workspace`, `/home` or `/root` paths and sanitize candidate paths as `<REBUILD_ROOT>`. New docs mention `/tmp/naroth-rebuild-proof` and `/tmp/naroth-drain-final7/state` temporary paths, not credentials or personal owner data.

## Unverified / limits

- Could not independently verify the fresh rebuild's raw stage chains, 207 signatures, stage key IDs, or stage file digests because raw stage state/evidence is not committed; only the summary JSON/logs and self-consistency were checked. A full fresh 200-entry service rebuild was not run because of the hard-coded 60-second cooldown and multi-hour runtime (recorded stage 2 elapsed about 4840s).
- Could not verify the committed full 272-record evidence chain or recompute committed queue/run-log digests from a clone; only the signed head and recorded digests are available.
- The 199/200 state match, 193/200 reason match, 200-entry partition, and 6 wording + 1 `observe` mismatch claims were confirmed from committed summaries; the unresolved stage2 run-log evidence ref and duplicate refs are recorded here as caveats.
- The follow-up commit Acorn is preparing was not audited. Only `ce800cc2` and its stated earlier rebuild commits since `db2f1cb9` were checked.
