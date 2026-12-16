# Merge readiness

Status: local review branch only. No push, merge to `main`, deployment, activation, or use of existing secrets has been done.

## What works

- Strict supervisor signing sessions require an Ed25519 private key file at mode `0600`. HMAC shared keys are refused for strict signing sessions.
- The supervisor opens the signing key once with `O_NOFOLLOW`, validates a regular file at exact mode `0600`, and passes only the open descriptor to the child with `pass_fds`. The child resolves `/proc/self/fd/<n>`, rechecks regular-file and mode `0600` on the descriptor target, and removes the descriptor variable from its environment. No key path is placed in `NAROTH_REVIEW_KEY_PATH`, arguments, environment, logs, status output, or evidence output. Key material is not put in arguments, environment, logs, status output, or evidence output.
- The supervisor performs Docker preflight before starting a child. When Docker is present, the daemon answers, and the pinned `python:3.12-slim` image is available, the child runs probes through the container path (`--isolation docker`). When preflight fails, the supervisor falls back to `local_subprocess`, prints `SUPERVISOR_ISOLATION_FALLBACK ...` with the reason and weaker-isolation notice, and records `isolation_fallback`, `isolation_fallback_reason`, `isolation=local_subprocess`, and `isolation_notice` in status.
- Container probes use a digest-bound Python-only `python:3.12-slim` image, `--pull never`, `--network none`, read-only root, dropped capabilities, no-new-privileges, non-root user, one small tmpfs at `/tmp`, and read-only mounts for only the derived view modules (`/work`) and selected checks (`/checks`). The repository, state directory, Git history, and unselected tests are not mounted. The container command includes `TMPDIR=/tmp` and `HOME=/tmp` for temporary work.
- A verify-only supervisor run uses the Ed25519 public key alone (or `--verify-only`) to check existing receipts and evidence chains. It does not sign, does not reserve budget, and does not start a child. With no existing evidence it refuses to start a signing session with a clear reason.
- Receipts, evidence session bundles, evidence-chain results and manifests, supervisor status, observation status, and development summaries report `signature_algorithm` and `key_id`.
- Ed25519 public-key verification works without the private key. The older HMAC-SHA256 signing and verification path still works for old data, including old HMAC bundles without `key_id`.
- Peer key discovery: every signed Ed25519 chain record now carries `signing_node_id` and `signing_public_key` (32-byte Ed25519 public key as 64 hex characters). `signing_public_key` must hash to the record `signature_algorithm=ed25519` `key_id`; both fields are covered by the record signature but excluded from `bundle_sha256`, so local re-attestation keeps the shared record id and digest while updating the signing identity to the local node. `setup_node` creates `known-keys.json` with `keys={}`. `node_pull` can run without `--peer-public-key` and without `--peer-key-id`: it signs a list request with the local node key, selects the one peer key id in the list, fetches the bundle, reads the candidate public key and signer node id from the record structure without adding it, verifies the archive and every record signature with that key, and only after an accepted pull writes the peer key to `known-keys.json` with `public_key`, `node_id`, source `record_id`, `chain_index`, `source=pull`, `time` (and `first_seen`). A key seen in an unverified or tampered bundle is not added. A verified pull whose record signer node id is already known with a different key, or whose public key is already known for another node id, or whose node id equals the local node with a different key, is refused with `conflicting_node_key` before landing or adding. The discovered key can be revoked with `node-revoke`; later requests and pulls from it are refused with `revoked_key`. `NodeKeyDiscoveryTests` covers verified-pull discovery, no key add from unverified bundles, conflict refusal, and revoking a discovered key then refusing its later records.
- Node revocation: `node-revoke` (alias `revoke`) takes `--state`, `--key-id`/`--revoked-key-id` and `--reason`. It requires the key id to be a known node key (the local node key is implicitly allowed for self-revocation), refuses an already revoked key, signs a new `record_type=revocation` record with the revoking node key, and appends it to the shared local chain. The record names `revoked_key_id`, `signed_by_node_id`, `revoked_at` and `reason`, plus `record_id`, `chain_index`, previous links, `format=seth-development-evidence-v1`, and the Ed25519 signature. The node stores the revocation entry (record id, bundle digest, chain index, signer node id, time and reason) in `revocations.json` at mode `0600`; this file survives restart and is read on every signed request. Node pull refuses a locally revoked local key or peer key, a peer bundle signed by a revoked key, and a valid peer chain containing a revocation for the peer key or the local node key, with code `revoked_key`. Node push refuses a locally revoked key and maps a peer `revoked_key` response to `revoked_key`. Every signed server route rejects a request signed by a revoked key with HTTP `403` `revoked_key` before route handling, and `fetch` also rejects a revoked target bundle key. Unknown revocation target is refused with `unknown_key`; repeat revocation is refused with `already_revoked`. `NodeRevocationTests` covers signed record append, unknown key refusal, revoked pull refusal, chain-carried revocation refusal, revoked push refusal, local stop after receiving own revocation, and restart enforcement on every signed route.
- `BundleStore` implements single-version delete, history pruning, pagination, and legacy migration with behavior tests in `test_selfdev_evidence_share99.BundleStoreCapabilityTests`: `delete(key_id, version=N)`/`delete_version` removes one version and leaves other versions readable; `prune(keep=..., older_than=..., referenced=...)` keeps the newest version, removes older versions by count or age, and refuses the whole prune if a candidate version is referenced by an evidence chain; `list(page_size=..., cursor=...)` uses a snapshot cursor sorted by `(key_id, version)` so a full walk visits each existing entry once and changes between pages do not repeat or drop existing entries; `migrate_legacy()`/`migrate()` moves legacy `<key-id>.bundle` files to version 1, preserves bytes and signatures, and refuses half-migrated state.
- The signed HTTP endpoint exposes the same store operations over signed routes: `DELETE /bundle/<key-id>?version=N` deletes one version and keeps the rest; paginated `GET /list?key_id=...&page_size=N&cursor=...` returns a page, `has_more`, and `next_cursor` while no-query `GET /list` keeps the old unpaginated response; `POST /prune` takes a JSON body (`seth-evidence-share-prune-request-v1`) and `POST /migrate` takes a JSON body (`seth-evidence-share-migrate-request-v1`). All four routes keep Ed25519 request signing, allowed-key checks, timestamp checks, nonce replay defence, and TLS pin handling. Route refusal codes are `invalid_cursor` (400), `prune_referenced_version` (409), `half_migrated_store` (409), `migration_refused` (409), `malformed_prune_request`/`malformed_migrate_request` (400), `delete_forbidden` (403), and `version_not_found` (404), each with `detail`. Destructive routes record a structured `evidence` object on accepted and refused audit entries. Client helpers are `delete_bundle(..., version=N)`, `delete_bundle_version`, `list_bundles(..., key_id=, page_size=, cursor=)`, `prune_bundles`, and `migrate_bundles`.
- Route tests in `test_selfdev_evidence_share99.EvidenceShareTests` cover a valid signed request for each route, unsigned and replayed refusal for every route, referenced-version prune refusal, half-migrated prune and migration refusal, wrong cursor refusal, and all four routes on a pinned TLS server. Network capability tests in `BundleStoreRouteCapabilityTests` exercise each route through loopback HTTP.
- Node commands in `selfdev_evidence_share99.py` add `node-setup` (alias `setup-node`), `node-pull` (alias `pull`), `node-push` (alias `push`) and `node-revoke` (alias `revoke`). `setup_node` creates a node state directory at mode `0700` with `node.json`, `config.json`, `join.json`, `node.key`, `node.pub`, `.naroth-signing-policy.json`, `node-events.jsonl`, `known-keys.json` and `revocations.json` at mode `0600`, an `evidence/` directory at mode `0700`, a node id, an Ed25519 key pair, strict signing config, and a join record naming the continued chain (`existing_chain` and `continues_chain`). Node tests in `test_selfdev_evidence_share99.NodeShareTests` cover setup file modes and fields, valid pull landing, tampered pull refusal, chain gap refusal, duplicate and invalid push refusal, shared chain extension across two nodes, and CLI output. Pull verifies the peer bundle with the peer public key before writing, then requires the peer chain to extend the local chain without a gap; a duplicate is refused with `duplicate_bundle`, a divergence or gap with `chain_gap`, and bad verification with `invalid_bundle`. Landed records keep their `record_id`, `bundle_sha256`, `chain_index` and previous links and are re-signed with the local node key so local single-key verification and `/publish` stay valid. Accepted and refused pulls and pushes append `seth-node-event-v1` evidence lines to `node-events.jsonl`. Push verifies the local bundle with the local public key, checks the peer's stored entries and latest verified chain for the local key id, and refuses an already-held bundle with `duplicate_bundle` before upload. A `ShareServer` whose `data_dir` is a node state publishes the node's latest local chain under its own key id before signed `fetch` and `list` requests.
- `naroth/selfdev_queue100.py` stores `work-queue.json` in the state directory. Seed entries cover live Docker run, single-version delete, history pruning, old-store migration, listing pagination, and non-loopback live TLS. Entries have id, title, target, impact, risk, evidence needed, capability check, and state (`open`, `active`, `attempted`, `done`, `blocked`).
- Every seed entry has a capability check command. A check may be a command string, an argument list, or an object with `command`/`argv`/`test`, `timeout` (default 30 seconds, maximum 300), `expect_exit` (default 0), and `cwd` (`repo`, `source`, or `state`). `source` resolves to the configured repo's `naroth/` directory when present. Checks run without a shell with a minimal environment and their exit code decides pass or fail. The `old-store-migration`, `history-pruning`, `listing-pagination`, and `single-version-delete` checks run both `test_selfdev_evidence_share99.BundleStoreCapabilityTests.<methods>` and `test_selfdev_evidence_share99.BundleStoreRouteCapabilityTests.<route-method>` in `source`, so each check covers the local API and the signed network path. The Docker check is a Docker presence check; the non-loopback check validates `naroth/docs/live-non-loopback-tls-evidence.json` with `validate_live_tls_evidence_file`: format `seth-live-tls-evidence-v1`, `verified=true`, `loopback=false`, a non-loopback `address`, `port` 1-65535, 64-hex `certificate_fingerprint`, non-empty `time`, and `routes_proved` covering `list`, `delete_version`, `prune`, `migrate`, `node_pull`, and `node_push`.
- A completed cycle moves an entry to `done` when its capability check passes. A cycle that returns `no_reproduced_public_defect` or `no_defect_in_approved_probes` moves the entry to `attempted` when the capability check fails. A failed, missing, timed-out, or erroring check always moves the entry to `attempted`. The entry keeps its evidence reference and records `capability_check_result` (`passed`, `status`, `exit_code`, `output`, `command`, `checked_at`), `capability_output`, and `capability_passed`. The run log includes the same capability result.
- `selfdev_queue100.py reopen` moves an entry back to `open` and keeps its prior state, reason, result, evidence reference, and capability result in `prior_attempts`. The top-level evidence reference is kept for compatibility. Reopen can verify the kept evidence with `--review-key`.
- Recorded evidence references are checked with the configured review key when their signature status is unavailable or pending. A passing verification records `signature_status=valid`, `chain_status=valid`, `chain_length`, and `verification=verified`. If no bundle or key is available, the reference records `signature_status=pending`, `verification=pending`, and a reason; it does not leave the ambiguous `unavailable` value.
- Queue ranking selects the highest-impact open entry with risk at or below the acceptable threshold (default 5), then lower risk, then id. Blocked entries are skipped and their stored blocking reason is printed. High-risk, active, attempted, and done entries are also skipped with reasons.
- `selfdev_queue100.py run` takes the top entry, checks supervisor guardrails before starting, records guardrail refusals in `last_refusal` on the queue and entry without starting a cycle, marks an accepted entry active, runs the bounded supervisor self-development cycle, records the result and evidence-chain reference on the entry, runs the capability check for a completed cycle, and moves the entry to `done`, `attempted`, or `blocked` with a reason. The summary command prints the queue and the top three next picks with reasons.
- Unattended mode is available as `selfdev_queue100.py unattended` (aliases `run-all` and `drain`) or `run --unattended`. It runs acceptable open entries in rank order with `--max-entries` (default 3), `--max-seconds` (default 600), and `--max-blocked` (default 1). It stops on `no_acceptable_entry`, `guardrail_refusal`, `entry_limit`, `time_limit`, or `blocked_limit`, records `last_unattended` in the queue, and prints the stop reason. Guardrail refusal stops before a cycle and records `last_refusal`. The optional `--wait-cooldown` flag waits for a compute cooldown inside the time limit and then retries the same entry; all other guardrail refusals still stop the loop. Attempted entries count toward `--max-entries` and are skipped on a restart.
- Every completed queue cycle appends one JSON line to `<state>/work-queue-runs.jsonl` with the entry snapshot, outcome, capability check result, evidence reference, reason, and time (`at` and `time`). The log is mode `0600` and append-only. Done and attempted entries are skipped by ranking, so a restart does not rerun them.
- Earlier real queue run on `/tmp/naroth-queue-real-OWFR3q` was re-opened with `selfdev_queue100.py reopen --state /tmp/naroth-queue-real-OWFR3q/state --entry live-docker-run --reason "reopened: cycle completion is not capability closure; capability check required" --review-key /tmp/naroth-queue-real-OWFR3q/review.key`. The entry is `open` with the seeded capability check present, `last_reopen.entry_id=live-docker-run`, and one prior attempt with the original evidence reference. Reopen verification changed the kept reference to `signature_status=valid`, `chain_status=valid`, `chain_length=1`, and `verification=verified` for record `4803f550e8534536858a395a69b1429f` (bundle SHA-256 `24eeb5a552c60c65152c233ae8e8b0f323f16bd8eba384ab11c6c4591bb307ef`).
- Earlier real two-entry unattended run (before store behavior checks) on temporary full repo copy `/tmp/naroth-queue-unattended-1vLfhS` (repo HEAD `d349b7910cb6dd2b43e6fd3575d179b62bd5a9b3`) stopped with `status=stopped`, `stop_reason=entry_limit`, `reason=maximum entries reached (2)`, `entries_run=2`, `attempted=2`, `done=0`, `blocked=0`, `cooldown_waits=1`, `cooldown_seconds_waited=44.0`, and `elapsed_seconds=76.97`; final states were `live-docker-run=attempted`, `old-store-migration=attempted`, and the other four entries `open`.
- Real six-entry unattended run executed with no injected cycle runner on fresh temporary full repo copy `/tmp/naroth-queue-all-doNOud` (repo HEAD `00a887cc7b4f2ecb60b932b45097a334ff18c8b8`), separate state directory, Ed25519 key and config at mode `0600`, strict signing policy, and `--local-runner --max-entries 6 --max-seconds 600 --max-blocked 1 --wait-cooldown`. It stopped with `status=stopped`, `stop_reason=entry_limit`, `reason=maximum entries reached (6)`, `entries_run=6`, `done=4`, `attempted=2`, `blocked=0`, `cooldown_waits=5`, `cooldown_seconds_waited=221.0`, and `elapsed_seconds=320.485`.
- Final states for the real six-entry run: `old-store-migration=done`, `single-version-delete=done`, `history-pruning=done`, `listing-pagination=done`, `live-docker-run=attempted`, `non-loopback-live-tls=attempted`.
- Real six-entry run log line 1: entry `live-docker-run`, outcome `attempted`, `at=time=1797412544`, reason `cycle returned no_reproduced_public_defect; capability check failed: capability check command not found: [Errno 2] No such file or directory: 'docker'`, capability passed false with status `error` and exit code null, evidence record `8d673f14b90c4fc399911c662afbdbe9` (`evidence/8d673f14b90c4fc399911c662afbdbe9.json`, bundle SHA-256 `72bfc4e2d4e43b89f8d249f5926a48c0acc0e23ef6cf6dc60f44d20358fc75f1`), `chain_index=0`, `chain_length=1`, `signature_status=valid`, `chain_status=valid`, `verification=verified`.
- Real six-entry run log line 2: entry `old-store-migration`, outcome `done`, `at=time=1797412605`, reason `capability check passed`, capability passed true with status `passed`, exit code 0, output ran 2 tests in 0.124s ending `OK`, evidence record `2942cbb1ddbf426da2ed23e37bf40238` (`evidence/2942cbb1ddbf426da2ed23e37bf40238.json`, bundle SHA-256 `ea61f99822c644709b9bc7d55e04dfccc8b98f5d48cfb27acfa672b27f8e810f`), `chain_index=1`, `chain_length=2`, `signature_status=valid`, `chain_status=valid`, `verification=verified`.
- Real six-entry run log line 3: entry `non-loopback-live-tls`, outcome `attempted`, `at=time=1797412666`, reason `cycle returned no_reproduced_public_defect; capability check failed: non-loopback-live-tls evidence missing or not verified: naroth/docs/live-non-loopback-tls-evidence.json`, capability passed false with status `failed` and exit code 1, evidence record `96dfcc35eb6945428261aa7aa606a0fe` (`evidence/96dfcc35eb6945428261aa7aa606a0fe.json`, bundle SHA-256 `d0c1f0a047533d919c914dc3c1c005193e57a18be2ef9031dc3c48db90b63830`), `chain_index=2`, `chain_length=3`, `signature_status=valid`, `chain_status=valid`, `verification=verified`.
- Real six-entry run log line 4: entry `single-version-delete`, outcome `done`, `at=time=1797412727`, reason `capability check passed`, capability passed true with status `passed`, exit code 0, output ran 1 test in 0.017s ending `OK`, evidence record `ad0cf2755918462fac212b68efd7a611` (`evidence/ad0cf2755918462fac212b68efd7a611.json`, bundle SHA-256 `3893923c6f48584a707a39fd1002295238610d60ae3428b5afd630654dcaff76`), `chain_index=3`, `chain_length=4`, `signature_status=valid`, `chain_status=valid`, `verification=verified`.
- Real six-entry run log line 5: entry `history-pruning`, outcome `done`, `at=time=1797412788`, reason `capability check passed`, capability passed true with status `passed`, exit code 0, output ran 2 tests in 0.069s ending `OK`, evidence record `d8c121c1086e4f73b7e78de52c1b72a2` (`evidence/d8c121c1086e4f73b7e78de52c1b72a2.json`, bundle SHA-256 `d2e0d08c8d3b2028b28dcb72c05ab208a2396d74c44f7bd8f3498c84b1391df4`), `chain_index=4`, `chain_length=5`, `signature_status=valid`, `chain_status=valid`, `verification=verified`.
- Real six-entry run log line 6: entry `listing-pagination`, outcome `done`, `at=time=1797412849`, reason `capability check passed`, capability passed true with status `passed`, exit code 0, output ran 2 tests in 0.037s ending `OK`, evidence record `fed688505a6541afb91ea3005d2817d3` (`evidence/fed688505a6541afb91ea3005d2817d3.json`, bundle SHA-256 `ff12b3e011a6615add239b16423a186dc7d58d6bd81d53c1e451f362694b3ac2`), `chain_index=5`, `chain_length=6`, `signature_status=valid`, `chain_status=valid`, `verification=verified`.
- Real loopback route proof used temporary root `/tmp/naroth-route-proof-4owdt1hq`, loopback URL `http://127.0.0.1:39311`, two state directories (`server-state` and `client-state`, both mode `0700`), a strict signing policy repo with `require_signed=true`, and Ed25519 keys at mode `0600` (`key_id 9a92d2b54a9a5402de3e65a07a5cb12a8dc6758bd8e8c2ec459563d6b2c081c4`).
- Route proof `delete_version`: `DELETE /bundle/9a92...?version=2` returned `status=deleted`, `route=delete_version`, `deleted_version=2`, `deleted_versions=1`, `remaining_versions=[1,3]`, and evidence `{"operation":"delete_version","key_id":"9a92...","version":2,"deleted_versions":1}`.
- Route proof `list_page`: `GET /list?page_size=1` returned `status=listed`, `route=list`, `versions=[1]`, `count=1`, `page_size=1`, `has_more=true`, and a `next_cursor`. Wrong cursor `GET /list?cursor=not-a-real-cursor` returned `status_code=400`, `reason=invalid_cursor`, `detail=invalid cursor`.
- Route proof `prune`: `POST /prune` with `keep=1` returned `status=pruned`, `route=prune`, `removed_versions=[1]`, `kept_versions=[3]`, `removed_count=1`, `kept_count=1`, with prune evidence. Referenced prune `POST /prune` with `keep=1, referenced=[3]` returned `status_code=409`, `reason=prune_referenced_version`, `detail=cannot prune referenced bundle version(s): 3`.
- Route proof `migrate`: `POST /migrate` returned `status=migrated`, `route=migrate`, `migrated_count=1`, key `3097e2dee2cb4a34b53840cdb705aed71067c36f68db0e0f559c3f3fa043315f`, `legacy_remaining=[]`, fetched bytes equal to the legacy bundle, and `signature_status=valid` with `signature_algorithm=ed25519`. Repeating migrate with legacy and versioned layouts both present returned `status_code=409`, `reason=half_migrated_store`, `detail=half-migrated bundle store ... legacy and versioned layouts both exist`.
- Queue capability checks run directly through `run_capability_check` on the four store entries all passed: `old-store-migration` ran 3 tests in 0.302s `OK`; `single-version-delete` ran 2 tests in 0.452s `OK`; `history-pruning` ran 3 tests in 0.565s `OK`; `listing-pagination` ran 3 tests in 0.521s `OK`. Each command included the local `BundleStoreCapabilityTests` and the route `BundleStoreRouteCapabilityTests` test.

## Node setup and shared chain (ThinkPad)

`selfdev_evidence_share99.py` node commands share one evidence chain between two nodes over the signed loopback routes. Node state layout:

- state directory: mode `0700`
- `node.json`, `config.json`, `join.json`, `node.key`, `node.pub`, `.naroth-signing-policy.json`, `node-events.jsonl`, `known-keys.json`, `revocations.json`: mode `0600`. `known-keys.json` starts with `keys={}` and holds discovered keys as `{key_id: {key_id, public_key, node_id, record_id, chain_index, source, time, first_seen}}`.
- `evidence/`: mode `0700`
- `node.key` is the Ed25519 private key and `node.pub` is its public key; never copy `node.key` to another machine.
- `config.json` sets `signing_policy=strict`, `require_signed=true`, `require_peer_signature=true`, `key_algorithm=ed25519`, `key_mode=0600`.
- `join.json` names the existing chain with `chain_id`, `existing_chain` and `continues_chain`.

CLI results: success prints `NODE_SETUP`, `NODE_PULL`, `NODE_PUSH` or `NODE_REVOKE` followed by one JSON line (exit `0`). Refusal prints `NODE_REFUSED` with `format=seth-node-refused-v1`, `ok=false`, `status=refused`, `command`, `code`, `reason`, `detail` and the recorded event evidence (exit `2`). Refusal codes include `node_state_exists`, `invalid_node_state`, `invalid_node_key_mode`, `invalid_bundle`, `duplicate_bundle`, `chain_gap`, `local_chain_invalid`, `peer_key_mismatch`, `peer_unavailable`, `peer_bundle_missing`, `peer_refused`, `invalid_peer_key`, `peer_key_required`, `conflicting_node_key`, `invalid_chain_id`, `invalid_node_id`, `revoked_key`, `unknown_key`, `already_revoked`, `invalid_reason` and `invalid_key_id`. Every accepted and refused pull or push appends one `seth-node-event-v1` line to `node-events.jsonl` with event, decision, code, peer URL/key id, bundle digest, chain index, head record id, detail and structured `evidence`.

Pull verifies every fetched bundle with the peer public key (`verify_peer_bundle`, record signatures and chain links) before anything is written. It then compares the peer chain with the local chain by `(record_id, bundle_sha256, chain_index)`: an empty local chain lands the whole peer chain; a peer chain equal to or a prefix of the local chain is refused with `duplicate_bundle`; divergence, a missing link or a gap is refused with `chain_gap`; verification failure is refused with `invalid_bundle`. Landed records are re-signed with the local node key while keeping `record_id`, `bundle_sha256`, `chain_index`, previous links and all evidence content unchanged, because `bundle_sha256` excludes `key_id` and the signature fields. Both nodes therefore keep one shared logical chain with identical record ids, digests and indexes, while each local copy verifies with its own single node key. Push verifies the local bundle with the local public key, lists the peer's stored entries for the local key id and checks the peer's latest verified chain for that key id; an already-held bundle is refused with `duplicate_bundle` without a new version, and an invalid or tampered bundle is refused with `invalid_bundle` and never uploaded. A `ShareServer` with a node state as `data_dir` publishes the node's latest local chain under its own key id before signed `fetch` and `list` requests, so a peer can pull it directly.

### Real two-node proof (one machine, loopback)

The proof used two real node state directories `/tmp/naroth-node-proof-vmi0yn9b/server-node` and `/tmp/naroth-node-proof-vmi0yn9b/thinkpad-node`, two generated Ed25519 keys, two loopback `ShareServer` instances (`http://127.0.0.1:42841` and `http://127.0.0.1:37043`), and the real `node-setup`, `node-pull` and `node-push` CLI commands. Real output excerpts:

- `node-setup --node-id server-a --chain-id naroth-shared`: `NODE_SETUP` `status=ready`, `key_id=cbed66d80d38a39a7f31c7f5cecb3a6da6f52e934e4e8f1a1a01b9bed4e7ec3c`, `signing_policy=strict`, `require_signed=true`, `join.existing_chain=naroth-shared`, `join.continues_chain=naroth-shared`, all seven files `0600`, state `0700`, evidence dir `0700`.
- `node-setup --node-id thinkpad-b --chain-id naroth-shared`: `NODE_SETUP` `status=ready`, `key_id=38975159b69f9a17684261d8108023c7fa459743bbbe1177274ccbeca8ea44aa`, same strict config, join chain and file modes.
- Server node record `aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa` written with the node key: `chain_index=0`, `bundle_sha256=ad9e5cb91fe82e8e02b6964d20243c3330bcfcabfc09bb922543ebd2a4c11d4e`.
- ThinkPad `node-pull` from the server node: `NODE_PULL` `code=accepted`, `status=accepted`, `disposition=initial`, `records_landed=1`, `chain_index=0`, `head_record_id=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa`, `peer_verified=true`, `peer_signature_algorithm=ed25519`, `peer_key_id=cbed...ec3c`, `local_key_id=3897...44aa`, `re_attested=true`.
- ThinkPad record `bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb`: `chain_index=1`, `previous_record_id=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa`, `bundle_sha256=f84e2e2d0b51fa2322be34035b4f09797b0e2af6ae0aafb6332b0a0c73092f9a`.
- ThinkPad `node-push` to the server node: `NODE_PUSH` `code=accepted`, `bundle_sha256=aa747a3b6ee07b4f8d88d93901859da101bf080bb870f8c3ce7e50bf01a4949f`, `bundle_size=2128`, `peer_version=1`, `head_record_id=bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb`, `chain_index=1`, `local_verified=true`.
- Server node `node-pull` of the pushed ThinkPad bundle: `NODE_PULL` `code=accepted`, `disposition=extended`, `records_landed=1`, `previous_chain_index=0`, `chain_index=1`, `head_record_id=bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb`, `peer_verified=true`, `re_attested=true`.
- Duplicate ThinkPad `node-push` refused: exit `2`, `NODE_REFUSED` `format=seth-node-refused-v1`, `ok=false`, `status=refused`, `command=node-push`, `code=duplicate_bundle`, `detail="peer already holds this chain at version 1"`, `evidence.duplicate_reason=chain_head`, `evidence.duplicate_version=1`; no new version stored.
- Tampered ThinkPad bundle published directly into the second node's store at version `1` with SHA-256 `3364d839c03144adfd16d58b4ed74f0aea82de8e494f9ddbc69976cbdf5833a5`, then `node-pull --version 1` refused: exit `2`, `NODE_REFUSED` `code=invalid_bundle`, `detail="peer bundle verification failed: peer chain verification failed: invalid archive entry: records/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.json"`, event evidence `verified=false`, `peer_bundle_sha256=3364...33a5`; no record landed.
- Shared chain check: both nodes had `length=2`, `chain_index=1`, `head_record_id=bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb`, `head_bundle_sha256=f84e2e2d0b51fa2322be34035b4f09797b0e2af6ae0aafb6332b0a0c73092f9a`, `record_order=[aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa,bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb]`, `same_chain=true`, with different local `key_id` values per node.
- Recorded refusal events: `server-a` `node-events.jsonl` has pull `invalid_bundle` with `bundle_sha256=3364...33a5`; `thinkpad-b` `node-events.jsonl` has push `duplicate_bundle` with `duplicate_reason=chain_head` and `duplicate_version=1`.
- `NODE_PROOF_RESULT`: `{"chain_length":2,"duplicate_refused":"duplicate_bundle","ok":true,"pull_initial":"accepted","pull_shared":"accepted","push":"accepted","same_chain":true,"tampered_refused":"invalid_bundle"}`.

### Exact ThinkPad two-machine steps

Prerequisite: both machines have this branch checked out and use Python 3 only. No key material is committed. The server node must have existing signed evidence records in its node state `evidence/` directory (for example from signed development cycles using that node state as `--state` and its `node.key` as the review key). For a quick bootstrap after setup, write one signed record with the node state and node key using `selfdev_evidence97.write_bundle(state, report, key_path=state/"node.key", require_signed=True)` with a new 32-hex session id and valid baseline/candidate commit ids.

On the server machine:

```sh
# 1. Create the server node state (new path; refuses an existing path).
cd ~/naroth/naroth
python3 -B selfdev_evidence_share99.py node-setup \
  --state ~/naroth-nodes/server-node --node-id server-a --chain-id naroth-shared
# Ensure ~/naroth-nodes/server-node/evidence contains the signed chain and head.json.
```

On the ThinkPad:

```sh
# 2. Create the ThinkPad node state that continues the same chain id.
cd ~/naroth/naroth
python3 -B selfdev_evidence_share99.py node-setup \
  --state ~/naroth-nodes/thinkpad-node --node-id thinkpad-b --chain-id naroth-shared
```

Exchange public keys only. Copy `thinkpad-node/node.pub` to the server as `~/naroth-nodes/thinkpad-node.pub`, and copy `server-node/node.pub` to the ThinkPad as `~/naroth-nodes/server-node.pub`. Keep both files mode `0600` and regular files. Do not copy `node.key`.

On the server machine, start the signed loopback endpoint and keep it running:

```sh
cd ~/naroth/naroth
python3 -B selfdev_evidence_share99.py serve \
  --host 127.0.0.1 --port 8765 \
  --allowed-public-key ~/naroth-nodes/server-node/node.pub \
  --allowed-public-key ~/naroth-nodes/thinkpad-node.pub \
  --data-dir ~/naroth-nodes/server-node
```

On the ThinkPad, forward the server loopback port over SSH and keep the tunnel running:

```sh
ssh -N -L 8765:127.0.0.1:8765 <user>@<server>
```

All share URLs on the ThinkPad are `http://127.0.0.1:8765`; no non-loopback bind is used. Then, on the ThinkPad:

```sh
cd ~/naroth/naroth
# 3. Pull and verify the server chain before landing it.
python3 -B selfdev_evidence_share99.py node-pull \
  --state ~/naroth-nodes/thinkpad-node \
  --peer-url http://127.0.0.1:8765 \
  --peer-public-key ~/naroth-nodes/server-node.pub
# 4. Develop on the ThinkPad, write signed evidence with
#    ~/naroth-nodes/thinkpad-node as state and node.key as review key, then push:
python3 -B selfdev_evidence_share99.py node-push \
  --state ~/naroth-nodes/thinkpad-node \
  --peer-url http://127.0.0.1:8765
```

The push stores the ThinkPad bundle under the ThinkPad key id on the server endpoint. On the server machine, land it from that signed loopback endpoint:

```sh
cd ~/naroth/naroth
python3 -B selfdev_evidence_share99.py node-pull \
  --state ~/naroth-nodes/server-node \
  --peer-url http://127.0.0.1:8765 \
  --peer-public-key ~/naroth-nodes/thinkpad-node.pub
```

Verify each node's head with its own public key (repeat with the other node path):

```sh
head="$(python3 -B -c 'import json,os; print(json.load(open(os.path.expanduser("~/naroth-nodes/server-node/evidence/head.json")))["record_id"])')"
python3 -B selfdev_evidence97.py verify \
  --bundle ~/naroth-nodes/server-node/evidence/$head.json \
  --public-key ~/naroth-nodes/server-node/node.pub --require-signed
```

Expected: each successful command prints `NODE_PULL` or `NODE_PUSH` with `status=accepted` and exit `0`. A repeated pull of the same chain or repeated push of an already-held chain is refused with `NODE_REFUSED` `code=duplicate_bundle` and exit `2`; a diverging or gapped peer chain is refused with `chain_gap`; a tampered or invalid bundle is refused with `invalid_bundle`. Refusals are recorded in `<node>/node-events.jsonl`. Both nodes then have the same record ids, bundle digests and chain indexes with local Ed25519 re-attestation. If the SSH tunnel is not acceptable, `serve` also supports non-loopback TLS with `--host`, `--tls-cert`, `--tls-key` and `--allow-non-loopback`, and clients use `--pin-file`; the live non-loopback TLS proof below exercised that path on this machine's own address.

### Live non-loopback TLS proof (this machine)

On 2026-12-16, the machine's own non-loopback address was `10.90.189.116` on `eth0` (`ip -4 addr show`: `inet 10.90.189.116/32 scope global eth0`). Two `ShareServer` instances were bound to that address with real TLS and `allow_non_loopback=True`: `https://10.90.189.116:45799` (node A) and `https://10.90.189.116:33619` (node B). The temporary self-signed certificate had `CN=10.90.189.116` and `subjectAltName=IP:10.90.189.116`; its SPKI certificate fingerprint was `3ca00dc18fd09cbab571562c4f13162665a648ec5267293fc4e60d2fc68550f5`. Both servers reported `loopback=false` and `tls=true`.

Real results over the non-loopback address:

- `node_pull` initial from `https://10.90.189.116:45799`: `code=accepted`, `records_landed=1`, `chain_index=0`, `head_record_id=11111111111111111111111111111111`, `peer_verified=true`.
- `node_push` to `https://10.90.189.116:45799`: `code=accepted`, `peer_version=1`, `bundle_sha256=8e3aa8cd...7a0c35`, `head_record_id=22222222222222222222222222222222`, `chain_index=1`.
- `node_pull` shared from `https://10.90.189.116:33619`: `code=accepted`, `disposition=extended`, `records_landed=1`, `previous_chain_index=0`, `chain_index=1`, `head_record_id=22222222222222222222222222222222`. Both nodes verified as one shared chain of length 2 with `same_chain=true` and head bundle SHA-256 `e456fedabe96f234eea9fc90b494e40bbce77f51fbdb1fe058401a58e34ceb80`.
- `list` over `https://10.90.189.116:45799`: `status=listed`, `count=3`.
- `delete_version` over the non-loopback address: removed version `2` and kept versions `[1,3]` (`status=deleted`, `deleted_version=2`, `deleted_versions=1`).
- `prune` over the non-loopback address: `keep=1`, `status=pruned`, `removed_versions=[1]`, `kept_versions=[3]`.
- `migrate` over the non-loopback address: moved one legacy bundle for key id `d0f1b66e254060e8c4a8bef58f4b6ad564a51c306b8d39921977cf6656976a25` into version `1`; `status=migrated`, `migrated_count=1`.
- Final `list`: `count=3`.
- Pin refusal: a client using the pin of a different certificate (`wrong_fingerprint=4234b1cc438d497f52299ee178eafa3524c881af6470778c83716a7b0ccbda3b`) connected to the non-loopback URL and was refused with `ShareClientError.reason=tls_pin_mismatch` before any HTTP request; server audit entries stayed `11` before and `11` after.
- Missing certificate refusal: `ShareServer(host="10.90.189.116", allow_non_loopback=True)` with no TLS was refused with `non-loopback bind requires TLS certificate and key`; a missing certificate file was refused with `TLS certificate unreadable`; the `serve` CLI printed `EVIDENCE_SHARE_SERVER refused: TLS certificate unreadable` and exited `2`. The data directory was not created.
- Evidence file: `naroth/docs/live-non-loopback-tls-evidence.json` was written from this run with `format=seth-live-tls-evidence-v1`, `verified=true`, `loopback=false`, address, ports, certificate fingerprint, time, routes proved, route results, pin refusal, missing certificate refusal, and shared chain details. Its `time` is `2026-12-16T10:13:24.511008Z`.
- Queue capability check: the seeded `non-loopback-live-tls` check ran through `selfdev_queue100.run_capability_check` and passed with exit `0` and output `non-loopback-live-tls capability verified`. In a temporary seeded queue with a completed cycle result, `run_next` moved `non-loopback-live-tls` to `done` with reason `capability check passed` and `capability_passed=true`. A real self-development cycle was not run for this proof.

New tests in `test_selfdev_evidence_share99.LiveNonLoopbackTLSTests` cover wrong pin refusal over a non-loopback TLS bind and missing certificate refusal to start (API and CLI). `test_selfdev_queue100.WorkQueueTests.test_non_loopback_live_tls_evidence_rejects_loopback_and_missing_fields` covers `loopback=true`, missing required fields, bad routes, a loopback address, and the capability command using the validator.

### Live two-node TLS revocation proof (this machine)

The revocation proof used this machine's non-loopback address `10.90.189.116` with two real node state directories `/tmp/naroth-revoke-proof-14585/node-a` (`node_id=server-a`, key id `13a4815ecc0d6ded4d6e021d9589dd36552f4ce6d9a83cef52abc85abf21933f`) and `/tmp/naroth-revoke-proof-14585/node-b` (`node_id=thinkpad-b`, key id `88b32b2c5e3e365e3c7605c09a81247c95efbb1e3fd792103fb7429115844ffe`). Two TLS servers were bound to that address with `allow_non_loopback=True`: `https://10.90.189.116:46541` (node A, certificate fingerprint `63d477a191f9fa66d57c24580b547b56ac8f8afa8abee0c26023568fd557a1fd`) and `https://10.90.189.116:35965` (node B, certificate fingerprint `f1b215bb2efa93541d3075dfdac0e6afa9b69d7c1349132a5e6c3b69d72abd4c`). Both temporary self-signed certificates had `CN=10.90.189.116` and `subjectAltName=IP:10.90.189.116`; both servers reported `loopback=false` and `tls=true`.

Real results over TLS:

- `node_pull` by B from `https://10.90.189.116:46541`: `status=accepted`, `code=accepted`, `records_landed=1`, `chain_index=0`, `head_record_id=11111111111111111111111111111111`, `peer_verified=true`.
- `node_pull` by A from `https://10.90.189.116:35965`: `status=accepted`, `code=accepted`, `records_landed=1`, `chain_index=1`, `head_record_id=22222222222222222222222222222222`, `peer_verified=true`, `peer_key_id=88b3...4ffe`. A's shared chain had length `2` with record ids `[1111...1111,2222...2222]`; `known-keys.json` held both node keys.
- `node-revoke --state node-a --key-id 88b3...4ffe --reason "ThinkPad B left the group"`: exit `0`, `NODE_REVOKE` with `status=revoked`, `code=accepted`, `signed_by_node_id=server-a`, `signed_by_key_id=13a4...933f`, `revoked_at=1797417202`, `chain_index=2`, `chain_length=3`, `previous_record_id=22222222222222222222222222222222`, `record_id=96b6dfa4e14aae1a7d11796d128c5340`, `bundle_sha256=b6b4045ff4e89a79acc47dd7741ea976c40ef47b88b0e6bc6b8ef11e87f81035`. Recorded signed record: `format=seth-development-evidence-v1`, `record_type=revocation`, `session_id=96b6dfa4e14aae1a7d11796d128c5340`, `session_sequence=0`, `revoked_key_id=88b32b2c5e3e365e3c7605c09a81247c95efbb1e3fd792103fb7429115844ffe`, `signed_by_node_id=server-a`, `revoked_at=1797417202`, `reason=ThinkPad B left the group`, `created_at=1797417202`, `base_commit=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa`, `status=revocation`, `previous_bundle_sha256=fe0bc683a8c62dfc0a292fd3bd0132f1c9a2836ea027a6cb79401e0d35aeb103`, `signature_algorithm=ed25519`, `key_id=13a4815ecc0d6ded4d6e021d9589dd36552f4ce6d9a83cef52abc85abf21933f`, `signature=fb0011870cf6a393ab0460ade37917ace26003d0193257204d658c90d5e63a601ac7f7d29a75ad6ca9e4371c9db68f01f4ff4425d12b5dcfc498498b8eded001`.
- Revocation verification: `e.verify_bundle(..., public_key_path=node-a/node.pub, require_signed=True)` returned `valid=true`, `signature_status=valid`, `key_id=13a4...933f`, `record_type=revocation`, `chain_length=3`, `chain_record_types=[revocation,session,session]`. `node-a/revocations.json` had mode `0600` and held B's key id with the same record id, bundle digest, chain index, signer node id, time and reason.
- Signed request from B to A after revocation: `list_bundles` returned HTTP `403`, `reason=revoked_key`, `detail="request signed by a revoked node key"`; A's server audit recorded a refused `list` entry with `key_id=88b3...4ffe`, `reason=revoked_key`, `tls=true`, `tls_pin=matched`.
- Fetch of B's bundle target from A: A signed `fetch_bundle_record` for target B returned HTTP `403`, `reason=revoked_key`, `detail="target bundle key is revoked"`; audit recorded refused `fetch` with `tls=true`, `tls_pin=matched`.
- `node-push` CLI by B to A after revocation: exit `2`, `NODE_REFUSED` `command=node-push`, `code=revoked_key`, `reason=revoked_key`, B event `push` refused `revoked_key` with `peer_status=403`, `peer_reason=revoked_key`.
- `node-pull` CLI by A from B after revocation: exit `2`, `NODE_REFUSED` `command=node-pull`, `code=revoked_key`, `reason=revoked_key`, `detail="peer key is revoked"`, `revoked_key_id=88b3...4ffe`; A's chain stayed length `3` with last record type `revocation` and head `96b6...c5340`.
- Restart survival: server A was stopped and restarted on `https://10.90.189.116:34419` with the same node state and TLS certificate. It reported `loopback=false`, `tls=true`, and `revoked_key_ids=[88b32b2c5e3e365e3c7605c09a81247c95efbb1e3fd792103fb7429115844ffe]`; a new signed request from B returned HTTP `403`, `reason=revoked_key`.
- Tests: `test_selfdev_evidence_share99.NodeRevocationTests` passed 6 tests: signed and appended revocation record, unknown key refusal, revoked pull refusal, revoked push refusal, revoked node stop after receiving own revocation in a pulled chain, and restart enforcement on every signed route. Existing node, portability, and archive tests still pass with the `revocation` record type accepted by chain validation and archive verification.

### Live two-node TLS peer key discovery proof (this machine)

The discovery proof used this machine's own address `10.90.189.116` with two fresh node state directories `/tmp/naroth-discovery-proof-31856/node-a` (`node_id=server-a`, key id `47c597362a57b5c1264e4b868e78b3b52d4ab8000f7b306a940f40956bbe4904`, public key `62025309087fe562fa3e1aeba054f71ba1477cbbbb95aacdf85acd7aac061b21`) and `/tmp/naroth-discovery-proof-31856/node-b` (`node_id=thinkpad-b`, key id `4b1162671a5dc78d584292782bec5a906e97185fb5c518ce586a468cb78441b4`, public key `94e88f68e5a4c8e6ca1c5a8a83eb9f2f2e854de016aa18e12f3586e3f3418f53`). Both `known-keys.json` files started empty: `{"format":"seth-node-known-keys-v1","keys":{}}`.

Two TLS servers were bound to that address with `allow_non_loopback=True`: `https://10.90.189.116:33007` (node A, fingerprint `759a3324d3e397efaff1ca0158516250df045b40588a742de0592e17c8b4251d`) and `https://10.90.189.116:42055` (node B, fingerprint `b6e7e99dbeb434083380eddcd4c0bc8ff85c2673b9ee6ff6eec1e563cb858cff`). Both used temporary self-signed certificates with `CN=10.90.189.116` and `subjectAltName=IP:10.90.189.116`; both reported `loopback=false` and `tls=true`.

Real results over TLS:

- A's first record: `record_id=11111111111111111111111111111111`, `key_id=47c5...4904`, `signing_node_id=server-a`, `signing_public_key=6202...1b21`.
- B `node-pull --state node-b --peer-url https://10.90.189.116:33007 --pin-file pin-a` with no peer public key file and no peer key id: exit `0`, `status=accepted`, `code=accepted`, `peer_key_id=47c5...4904`, `peer_discovered=true`, `records_landed=1`, `chain_index=0`, `head_record_id=1111...1111`, `known_key_added=true`. B's discovered entry in `known-keys.json`: `key_id=47c597362a57b5c1264e4b868e78b3b52d4ab8000f7b306a940f40956bbe4904`, `public_key=62025309087fe562fa3e1aeba054f71ba1477cbbbb95aacdf85acd7aac061b21`, `node_id=server-a`, `record_id=11111111111111111111111111111111`, `chain_index=0`, `source=pull`, `time=1797418269`, `first_seen=1797418269`.
- B wrote record `22222222222222222222222222222222`. A `node-pull --state node-a --peer-url https://10.90.189.116:42055 --pin-file pin-b` with no peer public key file and no peer key id: exit `0`, `status=accepted`, `code=accepted`, `peer_key_id=4b11...41b4`, `peer_discovered=true`, `records_landed=1`, `chain_index=1`, `head_record_id=2222...2222`, `known_key_added=true`. A's discovered entry in `known-keys.json`: `key_id=4b1162671a5dc78d584292782bec5a906e97185fb5c518ce586a468cb78441b4`, `public_key=94e88f68e5a4c8e6ca1c5a8a83eb9f2f2e854de016aa18e12f3586e3f3418f53`, `node_id=thinkpad-b`, `record_id=22222222222222222222222222222222`, `chain_index=1`, `source=pull`, `time=1797418270`, `first_seen=1797418270`.
- A revoked the discovered B key with `node-revoke --state node-a --key-id 4b11...41b4 --reason "ThinkPad B left the group"`: exit `0`, `status=revoked`, `code=accepted`, `revoked_key_id=4b11...41b4`, `signed_by_node_id=server-a`, `signed_by_key_id=47c5...4904`, `revoked_at=1797418270`, `record_id=e1b8a61f5caa43b8d0d1b72f28fa5a8b`, `chain_index=2`, `chain_length=3`, `bundle_sha256=c6a69c84683350c7d8001faecfdb1c8bd3bd9f95d3227cf44020d5d754c8668e`. The signed revocation record also carried `signing_node_id=server-a`, `signing_public_key=6202...1b21`, `signature=586e2d3735ba9a2ff017497fe5c839521dab8f2e53d5b1d2c979dea4396010d0e6fa2c91cf21504e880d5ca1b3eb8b11293119f80fffe2fae8275bef747c0502`, `reason=ThinkPad B left the group`, and `previous_record_id=2222...2222`.
- B wrote its later record `33333333333333333333333333333333` at chain index `2`, `key_id=4b11...41b4`, `signing_node_id=thinkpad-b`, `signing_public_key=94e8...8f53`.
- Signed request from B (`list_bundles`) to A after revocation: HTTP `403`, `reason=revoked_key`, detail `request signed by a revoked node key`. Fetch of B's bundle target from A: HTTP `403`, `reason=revoked_key`, detail `target bundle key is revoked`.
- `node-pull` by A from B after revocation: exit `2`, `NODE_REFUSED`, `command=node-pull`, `code=revoked_key`, `reason=revoked_key`, `detail=peer key is revoked`, `revoked_key_id=4b11...41b4`, `peer_url=https://10.90.189.116:42055`. `node-push` by B to A: exit `2`, `NODE_REFUSED`, `command=node-push`, `code=revoked_key`, `peer_status=403`, `peer_reason=revoked_key`.
- A's chain after the refusals: length `3`, record ids `[11111111111111111111111111111111, 22222222222222222222222222222222, e1b8a61f5caa43b8d0d1b72f28fa5a8b]`, record types `[session, session, revocation]`; B's later record `3333...3333` was not landed. A's discovered B key entry stayed in `known-keys.json`.
- Tests: `test_selfdev_evidence_share99.NodeKeyDiscoveryTests` passed 4 tests: key discovered from verified pull without peer public key, key not added from unverified bundle (both discovery and supplied-key paths), conflicting key for same node id refused with `conflicting_node_key`, and discovered key revoked then its later pull/push/signed request refused with `revoked_key`.

## What is unverified

- No two-physical-machine transfer or SSH tunnel was run. The node, revocation, and key discovery proofs used two real node state directories, two generated Ed25519 keys, two servers on this machine, and the real CLI pull/push/revoke commands on one machine; tests use temporary local directories on loopback. The live revocation and discovery proofs used this machine's own non-loopback address `10.90.189.116` with temporary self-signed certificates, not a public CA or hostname validation.
- Peer key discovery removes the manual peer public key file from `node-pull`, but each `serve` process still needs its allowed public key files configured in advance to accept signed requests. When `node-pull` is called without `--peer-public-key`, the first verified pull trusts the key carried in the signed chain (trust on first use); later pulls refuse a different key for the same node id with `conflicting_node_key`. There is no separate out-of-band identity proof, key directory, or automatic server allow-list update.
- Revocation authority is local state plus revocations carried in signed shared chains. A node accepts revocation of a key id it knows in `known-keys.json` (discovered peer keys) or its own local key; there is no multi-party quorum rule. A revoked node learns its own revocation only if it is presented a valid chain containing that revocation, and a chain-carried revocation is applied to local state before the pull is refused. No revocation expiry, reinstatement, or key rotation command exists yet.
- The live non-loopback TLS proof ran only on this machine's own `eth0` address `10.90.189.116` with temporary self-signed certificates; it did not test a public CA, hostname validation, or a route between two physical machines. TLS pin checks cover the SPKI pin only, not hostname, expiry, or CA chain validation.
- Docker is not installed in this environment (`docker: command not found`). The live container self-development cycle and the live container cannot-read-outside-mount check are unverified; the check is skipped with a clear reason. Docker preflight, fallback selection, descriptor handoff, and command construction were verified with mocked runners and unit tests only.
- A real container run was not executed here. No custom image was built; the container path expects the pre-pulled `python:3.12-slim` image pinned by digest through `docker image inspect`. Container fallback is automatic only when preflight fails; a Docker image missing on the host also selects the labelled weaker local fallback.
- Legacy compatibility remains on the signed HTTP endpoint: `DELETE /bundle/<key-id>` still deletes all versions for a key id, and `GET /list` without query fields still returns the unpaginated list. Clients must use `?version=N` for one-version delete and query fields for pagination.
- The queue command orchestrates the existing bounded self-development cycle and does not add capability-specific probes or planners for each seeded gap. The four store capability checks now cover both local and network behavior tests. The Docker capability check only checks the `docker` executable presence; the non-loopback TLS check validates the recorded evidence file fields and non-loopback address.
- The earlier real loopback route proof used HTTP on loopback plus a separate TLS route test with a temporary certificate and pin mismatch refusal; the later live non-loopback TLS proof on `10.90.189.116` is recorded above and in `naroth/docs/live-non-loopback-tls-evidence.json`. No live Docker container run was performed. The two attempted entries in the earlier real six-entry run were `live-docker-run` because `docker` is not installed and `non-loopback-live-tls` because the required live evidence file was missing or not verified; the non-loopback evidence file and capability check now pass.
- Unattended tests use an injected runner and clock, except the cooldown-wait test which uses a recorded sleep stub. The real six-entry unattended run exercised the real local runner, five explicit cooldown waits, and the local behavior checks used at that time; the later route capability checks were run directly through the queue capability runner and passed.
- `fcntl.flock` locking is Unix/Linux only.
- No persistent live server, existing secret, production activation, deployment, push, or merge was performed.

## Owner checks before merge

Run from the repository root. Each command must exit `0`:

```sh
cd naroth
python3 -B -m unittest -v test_selfdev_supervisor97 test_self_develop96 test_self_evolve97 test_selfdev_evidence_portability98 test_selfdev_evidence_share99
python3 -B -m unittest -v test_project_patch71 tests.test_acorn_verification test_acorn
python3 -B -m unittest -v test_selfdev_queue100
python3 -B quality_gate98.py --state "$(mktemp -d /tmp/naroth-owner-gate-XXXXXX)"
```

To inspect the seeded queue or run the next task after review:

```sh
cd naroth
python3 -B selfdev_queue100.py init --state <state>
python3 -B selfdev_queue100.py summary --state <state>
python3 -B selfdev_queue100.py run --state <state> --config <supervisor.json> --review-key <ed25519-private>
python3 -B selfdev_queue100.py unattended --state <state> --config <supervisor.json> --review-key <ed25519-private> --local-runner --max-entries 3 --max-seconds 600 --max-blocked 1 --wait-cooldown
python3 -B selfdev_queue100.py reopen --state <state> --entry <entry-id> --reason "reopened for capability review" --review-key <ed25519-private>
```

On a Docker host, with `python:3.12-slim` already present locally, run one real container self-development cycle on a temporary repo copy:

```sh
cd naroth
tmp="$(mktemp -d /tmp/naroth-docker-cycle-XXXXXX)"
mkdir -p "$tmp/state"
python3 -B self_evolve97.py run --repo "$PWD/.." --state "$tmp/state" --engine mutation --cycles 1 --session-seconds 180 --agent-seconds 30 --rounds 1 --backoff 0 --isolation docker
```

The run clones the repo into a temporary experimental repo under `$tmp/state` and leaves the source repo untouched. The command must print `SUMMARY97` with container probes passing (no `infrastructure_unavailable` block). Also run the conditional live isolation test on that host to verify the container cannot read a file outside its mount:

```sh
cd naroth
python3 -B -m unittest -v test_self_develop96.ContainerRunnerTests.test_real_container_cannot_read_file_outside_mount
```

Then check the diff and commit scope:

```sh
git status --short
git log --oneline -3
```

Do not merge until the owner has reviewed the diff and chosen whether the unverified items above are acceptable.
