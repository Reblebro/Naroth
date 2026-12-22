# Naroth

**Naroth (formerly Seth) · native local intelligence and autonomous development research**

Naroth is an experimental local AI built from original neural weights, Waypoint knowledge storage, verified software repair and a bounded experimental development controller. The repository was renamed to Reblebro/Naroth. Existing checkpoint formats, service names, local directories and update channels retain their historical identifiers for compatibility.

## Current evidence

- [Cognition checkpoint](collaboration/cognition-checkpoint.md): native broad benchmark v1 measured 25% before and after refinement; six genuine neural repair attempts produced no accepted patch.
- [Forge checkpoint](collaboration/forge-checkpoint.md): five verified deterministic repairs, independently reconstructed review tree and 192 passing cumulative source tests.
- [Naroth reserve benchmark](collaboration/naroth-benchmark-reserve.md): frozen independent-of-training evaluation for the next native research candidate.
- [Native generalization workflow](.github/workflows/naroth-native98.yml): real weight updates, option-permutation consistency and coding replay. Results are only established by completed workflow evidence.

The deterministic evolution engine is software, not evidence of native neural intelligence. The separately configured Ollama coding agent is optional and is not the native model. No external model is required for native training.

## Repository and deployment

See [published releases](https://github.com/Reblebro/Naroth/releases). Current source, experimental artifacts, authorized releases and installed runtime are distinct. The existing [update channel](collaboration/update-channel.json) and [activation channel](collaboration/runtime-activation.json) remain unchanged. Existing downloads, Waypoint storage, Dropbox bridge paths and service identifiers are not migrated automatically. No production activation is implied by this rename.

- [Experimental development controller](naroth/self_evolve97.py)
- [Bounded supervisor](naroth/selfdev_supervisor97.py)
- [Persistent work queue](naroth/selfdev_queue100.py)
- [Legacy coding agent](naroth/seth_code91.py)
- [Brain regression](.github/workflows/seth-regression.yml)
- [Full changelog](CHANGELOG.md)

### Portable evidence bundles

Evidence records and chains can move between machines as local ZIP archives with `naroth/selfdev_evidence_portability98.py`:

```sh
cd naroth
python3 -B selfdev_evidence_portability98.py export --state <state-A> --output <chain.zip> --review-key <key-A> --require-signed
python3 -B selfdev_evidence_portability98.py import --archive <chain.zip> --target <state-B> --review-key <key-B> --require-signed
python3 -B selfdev_evidence97.py verify --state <state-B> --record <record-id> --review-key <key-B> --require-signed
```

Records use HMAC-SHA256 or Ed25519 signatures. New receipts, session bundles, exported manifests, evidence chains, and status outputs record `signature_algorithm` and `key_id` (the SHA-256 hex digest of the public key for Ed25519). HMAC-SHA256 remains the default for raw key files, so old HMAC bundles without `key_id` still verify. For old HMAC evidence to verify on another machine, both machines must hold the same review signing key (a shared trust root); each machine can keep it at its own path, but it must be private (mode 0600). Strict supervisor signing sessions do not use a shared secret: they require an Ed25519 private key on the signing machine, and a machine that only verifies uses the public key alone. For Ed25519, create a private key at mode 0600 and its public key beside it as `<private-path>.pub`:

```sh
cd naroth
python3 -B ed25519_98.py keygen --private-key <key-A>
```

Signing with an Ed25519 private key writes the public key beside it if it is missing. Standard OpenSSL PEM Ed25519 private keys are also accepted, and the sibling public key uses the same marker or PEM style as the private key. A machine that does not sign can verify evidence, receipts, and imported archives with only the public key file:

```sh
python3 -B selfdev_evidence_portability98.py import --archive <chain.zip> --target <state-B> --public-key <key-A>.pub --require-signed
python3 -B selfdev_evidence97.py verify --state <state-B> --record <record-id> --public-key <key-A>.pub --require-signed
python3 -B project_patch71.py receipt-status <base> <bundle.json> <receipt.json> --public-key <key-A>.pub --require-signed
```

A different public key is refused with `evidence record signature mismatch` or `receipt signature invalid`. Private key permission checks require mode 0600 and refuse group or other read or write bits with the same messages as before. The archive also carries SHA-256 digests, so a changed record or manifest field is refused before import or verification; a tampered signed bundle refused during verification still reports the key metadata it was checked with. No network transfer is performed; move the ZIP file yourself.

The bounded supervisor (`naroth/selfdev_supervisor97.py`) enforces the same separation. A strict signing session requires `--review-key <ed25519-private>` at mode 0600; the supervisor refuses HMAC shared keys for strict sessions. It opens the key with `O_NOFOLLOW`, validates mode 0600, and inherits the open descriptor to the child with `pass_fds` through `NAROTH_REVIEW_KEY_FD`; the child reads `/proc/self/fd/<n>` with a descriptor mode 0600 check, and no key path is placed in the child command line, environment, logs, or status output. Key material is also never placed in arguments, environment, logs, or status output. Before starting a child, the supervisor checks Docker and the pinned `python:3.12-slim` image; when Docker is available and the daemon answers it uses read-only, networkless container probes with only the derived view and selected tests mounted. When Docker preflight fails it prints a clear fallback line and uses `local_subprocess`, labelled as weaker isolation in status and evidence. A verify-only machine runs with `--public-key <key>.pub` alone (or with `--verify-only`), verifies existing receipts and chains, and never signs or starts a child session. A verify-only run refuses to start a signing session without existing evidence and reports the refusal.

### Persistent work queue

`naroth/selfdev_queue100.py` stores a work queue in `<state>/work-queue.json`. Each entry records its id, title, target module or capability, impact score, risk score, evidence needed, capability check, and state (`open`, `active`, `attempted`, `done`, or `blocked`). The queue seeds six known gaps: live Docker run, single-version delete, history pruning, old-store migration, listing pagination, and non-loopback live TLS. Every seed entry has a capability check command. Ranking picks the highest impact open entry with risk at or below the acceptable threshold (default 5), then lower risk, then id. Blocked and attempted entries are skipped and their stored reason is shown.

```sh
cd naroth
python3 -B selfdev_queue100.py init --state <state>
python3 -B selfdev_queue100.py summary --state <state>
python3 -B selfdev_queue100.py run --state <state> --config <supervisor.json> --review-key <ed25519-private>
```

`run` checks supervisor guardrails first: configuration, enabled flag, matching repo and state, pause marker, storage budget, strict signing policy and key, recovery/pending promotion state, and compute cooldown/daily budget. A guardrail refusal records `last_refusal` in the queue and on the entry, leaves the entry open, and exits nonzero without starting a cycle. For an accepted entry, the command marks it active, runs the bounded supervisor self-development cycle, records the result and evidence-chain reference, and runs the entry capability check when a cycle completes. `done` requires a passing capability check with recorded output. A completed cycle whose check fails, including a `no_reproduced_public_defect` cycle whose check fails, moves the entry to `attempted` with its evidence reference and check output; a failed cycle moves it to `blocked`. `summary` prints the queue with the top three next picks and the reason for each rank. Recorded evidence references report `signature_status=valid` and `verification=verified` when verification passes, or `pending` with a reason when no bundle or key is available.

Unattended mode runs entries in rank order until the queue has no acceptable open entry. Use the `unattended` subcommand (aliases `run-all` and `drain`) or add `--unattended` to `run`.

```sh
python3 -B selfdev_queue100.py unattended --state <state> --config <supervisor.json> --review-key <ed25519-private> --local-runner --max-entries 3 --max-seconds 600 --max-blocked 1
```

It stops on `no_acceptable_entry`, `guardrail_refusal`, `entry_limit`, `time_limit`, or `blocked_limit`, records `last_unattended` in the queue, and prints the stop reason. The optional `--wait-cooldown` flag waits for a compute cooldown inside the time limit and retries the same entry; other guardrail refusals still stop the loop. Each completed cycle appends a line to `<state>/work-queue-runs.jsonl` with the entry, outcome, capability check result, evidence reference, reason, and time (`at` and `time`). Done and attempted entries stay skipped, so a restart does not rerun them.

To re-open an entry and keep its prior evidence as a prior attempt:

```sh
python3 -B selfdev_queue100.py reopen --state <state> --entry <entry-id> --reason "reopened for capability review" --review-key <ed25519-private>
```

### Evidence sharing endpoint (off by default; loopback plain, TLS for remote use)

`naroth/selfdev_evidence_share99.py` provides a small signed evidence-sharing endpoint. It does nothing unless the `serve` subcommand is started. No outbound internet access is performed.

Settings:

- **Bind host:** `--host`, default `127.0.0.1` (loopback). Loopback uses plain HTTP by default. A non-loopback host requires all three: `--host`, the owner flag `--allow-non-loopback`, and TLS with `--tls-cert` and `--tls-key`; the server refuses to bind otherwise. TLS may also be enabled on loopback for testing. Tests use loopback only.
- **Port:** `--port`, default `8765`. Port `0` lets the operating system choose a free port.
- **Allowed public keys:** repeatable `--allowed-public-key PATH`; at least one Ed25519 public key file is required. The allowed key id is the SHA-256 hex digest of that public key. Requests from other keys are refused with `unknown_public_key`.
- **Timestamp window:** `--timestamp-window SECONDS`, default `60`, range 1 to 86400. Requests whose timestamp is more than this window before or after server time are refused.
- **TLS:** `--tls-cert PATH` and `--tls-key PATH` must be given together. The key must not allow group or other access. Server startup output includes `server_public_key_sha256`, the SHA-256 hex digest of the certificate's DER SubjectPublicKeyInfo (SPKI) public key.
- **Storage:** `--data-dir PATH` is required. It holds the versioned `bundles/` history, `audit.jsonl`, `replay.json` and `replay.lock`.

Start a loopback plain server, or a TLS server when you choose to share:

```sh
cd naroth
python3 -B selfdev_evidence_share99.py serve --host 127.0.0.1 --port 8765 --allowed-public-key <peer>.pub --data-dir <share-data-dir>
python3 -B selfdev_evidence_share99.py serve --host 127.0.0.1 --port 8765 --allowed-public-key <peer>.pub --data-dir <share-data-dir> --tls-cert <server.crt> --tls-key <server.key>
```

Routes:

- `POST /publish` accepts a raw evidence-chain ZIP bundle. The server verifies the full evidence chain with the publisher's allowed public key before storing it. A bad chain is refused with `422` and reason `invalid_evidence_chain`, plus a `detail` string. The accepted publish creates the next version for that key id. The response includes `version`, `bundle_sha256`, `bundle_size`, `signature_algorithm`, and `published_at`.
- `GET /bundle/<key-id>` returns the newest stored version for that key id.
- `GET /bundle/<key-id>?version=N` returns the exact version `N`. A missing key returns `404 bundle_not_found`; a missing explicit version returns `404 version_not_found`.
- `GET /list` returns all stored versions, sorted by key id and then version. Each entry has `key_id`, `version`, `bundle_sha256`, `signature_algorithm`, `size`, and `published_at`.
- `DELETE /bundle/<key-id>` requires a signed request by the same key id. A request from another key is refused with `403 delete_forbidden`. An owner delete removes all stored version files for that key id and returns `deleted_versions`.

**Version rule:** versions are positive integers per key id, starting at `1`, and each accepted publish increments the version by `1`. The newest version is the highest version number. Delete removes the version files but keeps the next version number, so later publishes do not reuse old numbers. Fetch response headers include `X-Naroth-Version`, `X-Naroth-Bundle-Sha256`, and `X-Naroth-Signature-Algorithm`.

**Store layout:** `<data-dir>/bundles/store.lock` is the store lock. Each key id has `<data-dir>/bundles/<key-id>/index.json` with the version metadata and `v000001.bundle`, `v000002.bundle`, and so on for the bundle bytes. Files use mode `0600`; directories use mode `0700`. Version numbers are never reused after delete or prune.

`BundleStore` also provides direct store maintenance methods:

- `delete(key_id, version=N)` or `delete_version(key_id, N)` removes one version and keeps the other versions readable. `delete(key_id)` still removes all versions for the key id.
- `prune(key_id, keep=N, older_than=SECONDS, now=T, referenced=...)` removes old versions and always keeps the newest version. It refuses the whole prune with an error if a candidate version is referenced by an evidence chain, either by an explicit version/hash reference or by a reference hash found in another stored ZIP bundle. `max_versions`, `max_age_seconds`, and `protected_versions` are accepted aliases for the same limits and references.
- `list(key_id=None, limit=N, page_size=N, cursor=...)` returns one page sorted by `(key_id, version)` with a stable opaque cursor. A walk started on page 1 uses a snapshot of the existing keys and versions: bundles added after page 1 do not shift the walk, and the cursor never repeats or drops an existing item. `next_cursor` is `None` on the last page.
- `migrate_legacy()` (alias `migrate()`) moves legacy single-file `<key-id>.bundle` files into versioned history as version 1, keeps each bundle's bytes unchanged, and sets metadata with Ed25519 algorithm and digest. It refuses half-migrated state: both legacy and versioned layouts for one key, a key directory without a complete valid index, missing or mismatched version files, or leftover temporary paths.

The signed HTTP endpoint exposes the same operations over the network with the existing Ed25519 request signing, allowed-key check, nonce replay defence, timestamp window, and TLS pin requirement:

- `DELETE /bundle/<key-id>?version=N` deletes one version for the owning key id and keeps other versions readable. `DELETE /bundle/<key-id>` still deletes all versions. A missing version returns `404 version_not_found`; another key id gets `403 delete_forbidden`.
- `GET /list?key_id=...&page_size=N&cursor=...` returns one page with `page_size`, `has_more`, and `next_cursor`. Omitting all query fields keeps the old unpaginated list behavior. A bad cursor returns `400 invalid_cursor` with `detail`.
- `POST /prune` takes JSON `{"format":"seth-evidence-share-prune-request-v1","key_id":...,"keep":...,"older_than":...,"referenced":...,"now":...}` and returns `status=pruned` with removed and kept versions. A referenced candidate returns `409 prune_referenced_version`; a half-migrated store returns `409 half_migrated_store`; malformed input returns `400 malformed_prune_request`.
- `POST /migrate` takes JSON `{"format":"seth-evidence-share-migrate-request-v1"}` and returns `status=migrated`. A half-migrated store returns `409 half_migrated_store`; other migration conflicts return `409 migration_refused`.
- Accepted and refused destructive requests (`delete`, `delete_version`, `prune`, `migrate`) write the reason and a structured `evidence` object to `audit.jsonl`. Client helpers are `delete_bundle(..., version=N)`, `delete_bundle_version`, `list_bundles(..., key_id=, page_size=, cursor=)`, `prune_bundles`, and `migrate_bundles`.
- The four store queue capability checks run both the local `BundleStoreCapabilityTests` behavior tests and the network `BundleStoreRouteCapabilityTests` tests on loopback.

Every request must carry an Ed25519 signature in headers `X-Naroth-Key-Id`, `X-Naroth-Nonce`, `X-Naroth-Timestamp`, and `X-Naroth-Signature`. The signature covers the canonical request fields `method`, `path`, `key_id`, `nonce`, `timestamp`, and `body_sha256`; `path` includes `?version=N` when that query is used. TLS requests also carry `X-Naroth-TLS-Pin: matched`, covered by the signature. Unsigned requests, invalid signatures, unknown public keys, timestamps outside the window, and repeated nonces are refused.

Replay state is persistent: key id, nonce, request timestamp and expiry are stored in `replay.json` in the data directory under the `replay.lock` file lock. A server restart keeps old nonces, and two server processes sharing the data directory cannot both accept the same nonce. Expired entries are pruned when the server starts and on each request.

For HTTPS, the client requires `--pin-file PATH`: a JSON config file with the expected server public key fingerprint:

```json
{"format": "seth-evidence-share-pin-v1", "server_public_key_sha256": "<64 lowercase hex characters>"}
```

The client checks the pinned fingerprint during the TLS handshake, before sending any HTTP request, and refuses a mismatch with `tls_pin_mismatch`. Do not use `--pin-file` with plain HTTP.

The client command on another machine exports the local chain as a ZIP bundle, signs and publishes it, signs and fetches the peer bundle by peer key id, and verifies the fetched chain with only the peer public key:

```sh
python3 -B selfdev_evidence_share99.py client --state <state-A> --key <alice.key> --peer-url https://<server>:8765 --peer-key-id <bob-key-id> --peer-public-key <bob>.pub --pin-file <server-pin.json>
```

If the peer has not published its bundle yet, the client retries the fetch with fresh signed requests. `--retry-attempts` defaults to 4, `--retry-delay` to 0.5 seconds, and `--retry-timeout` to 5 seconds total. It then fails with a clear `peer bundle not published after ...` error. It prints one `EVIDENCE_SHARE` JSON result line with `peer_version`, `peer_chain_status`, `peer_verified`, and `fetch_attempts`. The module also has signed helpers `fetch_bundle(..., version=N)`, `list_bundles`, and `delete_bundle`.

### Node setup and shared chain

`naroth/selfdev_evidence_share99.py` also provides `node-setup` (alias `setup-node`), `node-pull` (alias `pull`) and `node-push` (alias `push`) for two nodes sharing one evidence chain over the signed loopback routes:

```sh
cd naroth
python3 -B selfdev_evidence_share99.py node-setup --state ~/naroth-nodes/thinkpad-node --node-id thinkpad-b --chain-id naroth-shared
python3 -B selfdev_evidence_share99.py node-pull --state ~/naroth-nodes/thinkpad-node --peer-url http://127.0.0.1:8765 --peer-public-key ~/naroth-nodes/server-node.pub
python3 -B selfdev_evidence_share99.py node-push --state ~/naroth-nodes/thinkpad-node --peer-url http://127.0.0.1:8765
```

`node-setup` creates a mode `0700` node state directory with `node.json`, `config.json`, `join.json`, `node.key`, `node.pub`, `.naroth-signing-policy.json` and `node-events.jsonl` at mode `0600`, an Ed25519 key pair, a strict signing config, and a join record naming the continued `chain_id` even when the `evidence/` directory is still empty. Pull verifies each peer bundle with the peer public key before landing it and requires it to extend the local chain without a gap; duplicates are refused with `duplicate_bundle`, gaps/divergences with `chain_gap`, and bad bundles with `invalid_bundle`. Landed records keep their ids, bundle digests, chain indexes and previous links and are re-signed with the local node key so each node's local chain still verifies with its own single key while both nodes share the same logical chain. Push verifies the local bundle with the local public key, refuses a bundle the peer already holds with `duplicate_bundle`, refuses invalid bundles with `invalid_bundle`, and stores a new version only after server verification. Accepted and refused pulls and pushes append evidence lines to `<node>/node-events.jsonl`. CLI success prints `NODE_SETUP`, `NODE_PULL` or `NODE_PUSH` JSON (exit `0`); refusals print `NODE_REFUSED` JSON with a clear code and exit `2`. Exact two-machine ThinkPad steps are in `naroth/docs/merge-readiness.md`.

The audit log `audit.jsonl` records every accepted publish, fetch, list, and delete and every refused request with `key_id`, `reason`, `tls` (boolean), and `tls_pin` (`matched`, `not_applicable`, `unreported`, `mismatch`, or `invalid`). Accepted publish and fetch entries include `version`. Refused bad chains include `detail`. A pin mismatch is refused by the client before any HTTP request, so it has no server audit entry.

Private local runtime data, credentials and raw diagnostics should not be committed.

### Regression test layout

Standalone regression tests are being organized under `naroth/tests/`. Run the relocated suite from `naroth/` with `python3 -m unittest discover -s tests -v` using an environment with the native runtime dependencies installed. Legacy tests with fixed-path consumers remain at the source directory root. The desktop installer preserves the existing flat installed test layout.

## Source organization

- `naroth/`: existing Python runtime, research, data, weights, examples and tests, preserving their relative layout.
- `collaboration/`: coordination and update channels, retained at their existing public API paths.
- `deployment/`, `ios-companion/`, `mobile_acceptance/`: existing deployment and mobile integration paths.
- Root shell entry points delegate to their original scripts under `naroth/`.

**Layout migration:** existing releases and activation records are unchanged. Historical proof bundles remain tied to their original commits and controller digests; old receipts must not be accepted as proof of a changed controller. The pre-migration source is retained at `archive/pre-compact-root-20261203`. New mobile integration configuration uses the `naroth/` source directory, while existing flat installations remain unchanged. The repository layout does not itself authorize installation or activation. Open worker branches must be reconciled with this layout before integration.

## Acorn 001

The local `naroth/acorn.py` module records explicitly supplied Python declarations with exact source hashes and immutable Waypoint evidence, then checks simple positional call shapes against those declarations. It never imports or runs supplied source. This is a static observation and retrieval capability, not proof of runtime behavior, neural learning, or autonomous development. The regression suite compares cold and warm calls in separate processes and rejects stale or altered evidence. No external AI service or network access is required.

### Acorn 002

`learn-signature` and `inspect-binding` add explicit positional and keyword argument binding against stored source declarations, including positional-only and keyword-only parameters. Existing Acorn 001 evidence remains usable. Dynamic unpacking and unresolved runtime behavior remain outside the static contract; source is never executed.

### Acorn 003

`inspect-binding` accepts bounded tuple/list `*` expansions and dict `**` expansions with literal string keys. All expansions in one call share a 64-item raw entry limit. Repeated keys in one dict literal keep one key in its original position, while duplicate keywords across separate argument sources still fail. Source is never executed.

### Acorn 004

`inspect-calls` checks all direct calls to a recorded module in an explicitly supplied Python source file. It reports each call's line, column, function, binding status and exact evidence without executing the source. Dynamic or oversized expansions remain unsupported. Sources that rebind or shadow the module name are rejected. More than 128 matching calls is rejected as an unsupported source. Sources that exceed the Python parser's nesting or stack limit, including a parser `MemoryError` stack overflow, are rejected with a `ValueError` instead of overflowing the stack. The CLI reports invalid UTF-8, invalid syntax, unreadable source files and parser stack overflow as a clean `acorn error:` message with exit status 2, not a traceback. Existing Acorn evidence remains usable.

### Acorn 005

`inspect-calls` also checks calls made through a top-level `import <module> as <alias>` alias. Module aliases must not be rebound or shadowed. Bare calls imported with `from ... import ...` remain outside this static contract. Existing Acorn evidence remains usable; source is never executed.

### Acorn 006

`inspect-calls` rejects a call to the recorded module or its alias when a wildcard `from ... import *` can rebind that name before the call is evaluated. The first iterable of a generator expression is evaluated eagerly, so a matched call there follows normal call order rather than deferred-body order. A top-level explicit `import` of the target module after the wildcard restores the binding; `import <module>.<submodule>` binds the top-level package and is treated as an explicit import of the target module, while `import <module>.<submodule> as <name>` binds the submodule and does not, and a call outside a lambda, generator or comprehension body evaluated before a later wildcard stays `checked`. A function-local explicit `import` of the target module also binds the name for direct calls in that function only when that import executes on the direct path before the call; a later or conditional local import that leaves the name unbound is refused. An explicit import in the same executed branch before the call also restores the binding, including an `else` branch and a `finally` branch; when both branches of an `if`/`else` import it, or a `finally` branch imports it before a later call, the later call is bound on every path. A nested function or method defined after a function-local import inherits that closure binding for direct calls. A class body inherits the enclosing function-local import only when the class body does not bind the name itself; a class body's own later import of the target leaves an earlier direct call in that class body unbound and is refused. Decorators, defaults and annotations follow their evaluation time; when that order is uncertain, the call is refused. A matched call inside a lambda, generator or comprehension body is refused when a wildcard import exists anywhere in the module, even if source order would be safe; a refusal is chosen over a wrong `checked`. A wildcard in a nested scope is still refused. Calls to unrelated modules are not audited. Only the module name or aliases actually used by matched calls are checked for shadowing; shadowing an unused alias does not block another name. A same-named binding counts as shadowing only in a scope that can affect the call: module-level bindings, bindings in an enclosing function, or a binding directly in an enclosing class body. A local variable in an unrelated function or a class attribute in an unrelated class does not block a bound top-level call. A type parameter counts as shadowing only when the call is inside the scope of the function, class or type alias that declares it; a type parameter in an unrelated function, class, or type alias does not block a bound call. Existing Acorn evidence remains usable; source is never executed.

#### Acorn 006 module binding flow and rebinding

For a module-level call, `inspect-calls` follows the binding of the target name through the module's control flow. An `if` with no `else`, an `if`/`elif` without a covering `else`, a `try`/`except` where only some paths import, a `for` or `while` body that may not run, a `with` body that may not finish, and a `match` without an exhaustive irrefutable case can leave the name unbound at the call; those calls are refused as `module name may be unbound` (or `module alias may be unbound`). All-path imports, including both branches of an `if`/`else`, all `if`/`elif`/`else` branches, a `finally` import, a loop whose body and `else` both import without a `break`, and an exhaustive `match` whose cases all import, stay `checked`. A call inside a branch that does not import the name on its path is also refused when another branch of that statement imports it. A `global` assignment or `del` in a function called before the call, including through a wrapper call chain, rebinds the module name and is refused as `module name rebound` (or `module alias rebound`); a class body that does the same before the call is refused the same way. A module-level `del`, rebind or rebind after the import is refused as `module name shadowed`, as before. A wildcard `from ... import *` that can replace the name before the call stays refused as `module name shadowed`, including a nested wildcard; an explicit import after the wildcard still restores the binding and stays `checked`. Functions with a `global` rebind that are never called before the call stay `checked`.

#### Acorn 006 precision limit and deferred bodies

A lambda that reads the module when it is created under a wildcard and is called only after a restoring `import`, or a lazy generator that reads the module when it is created under a wildcard and is iterated only after a restoring `import`, is still refused as `unsupported_source`. A nested function or method defined after a function-local `import` inherits that binding. A class body inherits the enclosing function-local `import` only when the class body does not bind the name itself. Without a wildcard, a lambda, generator or comprehension body inside a function can close over a function-local `import` of the target module and stays `checked`. A class-body `import` does not bind a nested function, method, lambda, generator or comprehension scope; without a wildcard, those calls use the default module-bound model. When a wildcard `from ... import *` exists anywhere in the module, any matched call inside a lambda, generator or comprehension body is refused as `unsupported_source`, even if source order would be safe. The check does not prove when a deferred body runs or which binding applies at call or iteration time. A refusal is chosen over a wrong `checked`. Dynamic dispatch is also a precision limit. A call is indirect when it is any of these:

- a call on a subscript;
- a call on a `getattr` result;
- a call on an attribute of an object or class defined in the file;
- a call to `exec`, `eval`, `compile`, `setattr`, `globals()` or `locals()`;
- a decorator application or a decorator factory call;
- a function passed as an argument to a call;
- a function stored in a dict, list, set, tuple, frozenset, generator or namespace;
- `importlib` lookup plus an attribute call.

A rebind is any of these:

- a `global` assignment;
- a `del`;
- a module-level rebind;
- a `global` inside a class body;
- an `exec` or `eval` in the file that can assign the name.

A plain class attribute or method is not a rebind. If the file has an indirect call of any kind and a rebind of the audited module name or alias, every call to that name in that file is refused as `module name may be rebound through an indirect call` (or `module alias may be rebound through an indirect call`). Without such a rebind, the call stays `checked`.

Refused row:

```python
import sample
def swap(): global sample; sample = other
{'go': swap}['go'](); sample.f(10)
```

Clean row:

```python
import sample
class Holder: sample = other
{'go': lambda: 1}['go'](); sample.f(3)
```

A module alias imported inside a nested scope is refused as `module alias must be top-level` because only top-level aliases are supported. This is a known precision limit, not a bug.
