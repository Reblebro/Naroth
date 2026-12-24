# Seth.Mobile v0.7.2 | Seth.Main development connector

This release adds a **durable, authenticated, bounded development-observation handoff**. It does not grant the phone shell access or autonomous permission to generate/promote code. Existing v0.6 installation and previous update paths are retained, with the same 11-file release allowlist.

## Trusted division of responsibility

- **Phone PWA:** creates an explicit request ID; stores at most one retryable request ID locally; shows durable server receipts and real Seth.Main experimental status. No code execution, private files, offline fabricated inference or automatic sensitive-data upload.
- **Seth.Mobile host bridge:** validates bearer authentication and strict task schemas; deduplicates requests transactionally in private SQLite; records queue, processing, completion, failure, cancellation, expiry and interrupted-after-restart states. The bridge worker supports exactly `inspect_mobile_source` and `observe_self_development`, both read-only observations.
- **Seth.Main:** existing `self_develop96.py` performs candidate generation and independent sandbox evaluation separately. The mobile bridge only reads a configured `last.json` result and makes no claim of live reasoning or independent candidate improvement. Optional Waypoint recording uses Seth.Main's `topics.create/note/checkpoint` with content-addressed, sanitized evidence only.
- **Releases:** GitHub's commit-pinned activation channel remains separate from `main`, staging, code tests and phone installation. No experimental receipt is promoted as a production update.

### Integration configuration

`SETH_SELFDEV_STATE` is an **optional local environment variable** pointing to Seth.Main's owner-selected experiment state folder. Without it, the dashboard honestly displays `not_configured`.

`SETH_MOBILE_WAYPOINT_DB` is an **optional local environment variable** pointing to the owner's existing trusted Waypoint database. The host bridge writes notes through the existing `topics.py` implementation and records checkpoint identifiers. Without it, Waypoint recording is marked `not_configured`. Neither path can be supplied in an HTTP request.

`GET /api/dev/status` returns capabilities, recent sanitized receipts and a historical Seth.Main controller observation. `GET /api/dev/task?id=<32 lowercase hex>` returns a single receipt. `POST /api/dev/task` accepts **only** `{ "request_id": "<32 lowercase hex>", "kind": "inspect_mobile_source"|"observe_self_development" }`; duplicate IDs return the existing receipt and a conflicting kind is rejected. `POST /api/dev/cancel` cancels **queued** requests only. All routes require the existing pairing bearer token. POSTs also enforce same-origin checks and strict JSON body sizes. Task receipt IDs are not passwords or device identity credentials; existing pairing is still a shared-token model.

The worker executes read-only source inspection or reads a sanitized, historical existing `self_develop96` receipt. It never starts `self_develop96`, invokes Ollama, runs arbitrary user commands, modifies source, writes release manifests or changes active model settings.

Tasks expire after 24 hours if not processed, and terminal receipts are pruned after seven days. Unexpected host restarts mark interrupted tasks as `interrupted` rather than silently replaying them. The PWA stores one unsensitive retryable request ID so an uncertain HTTP delivery can be retried with the same ID; unpairing removes local pending state. Offline cancellations cannot guarantee host-side cancellation until acknowledged.

## Test and deployment truth

The local suite includes HTTP and idempotency tests, controller receipt sanitation, opt-in Waypoint contract checks, update integrity, previous-updater compatibility, and source inventory verification. This is a manually developed connector, **not** a model-generated repair. Real coding-agent candidate evaluation, Docker/Bubblewrap sandbox execution, a live owner-host connection, and iPhone XR installation remain unverified. The PWA cannot run continuously while iOS suspends it. Private HTTPS exposure must be configured by the owner.

Run the existing test commands in the prior README and the new `tests/test_development_bridge.py` coverage. An observed self-development receipt is historical evidence, not proof of current inference.

---

# Seth.Mobile / Seth.iOS v0.6.0: verified self-inspection and pinned release activation

This is an experimental **private PWA companion**, not a native iOS app.
It cannot read private data from other iPhone applications, control iOS, or run continuously while suspended.
The local Seth.Main host must be running and reachable over private HTTPS for the phone to connect.

## Architecture improvement

- **Self-inspection:** `python3 updater.py --inspect . --baseline /path/to/known/source` produces an auditable, machine-readable, SHA-256-bound inventory of allowed source files, top-level Python functions/classes, dependencies, and a baseline diff. It does not run or promote generated modifications.
- **Candidate test gate:** `--isolated-tests` *only* runs the candidate-owned regression suite inside Linux Bubblewrap with no network or home directory. With no Bubblewrap, reports `unavailable_no_bubblewrap`; there is no unsandboxed fallback. Candidate tests are not independent held-out acceptance tests, and a passing suite is not authorization to deploy.
- **Read-only phone diagnostics:** Authenticated `GET /api/self-audit` exposes the verified release checkpoint and collector readiness for eventual Seth.Main/Waypoint consumers. No arbitrary source files, credentials, private paths, or remote commands are served.
- **Runtime integrity:** The health/readiness gates verify the hashes of every allowlisted app file against its release manifest, rather than merely checking file presence. The check is CPU-only and does not launch GPU tools or run tests on each request.
- **Explicit activation:** The v0.6 updater reads `ios-companion/activation-channel.json` on main and fetches the exact *announced commit*, verifying version and sequence plus all SHA-256 file hashes before activation. Unannounced GitHub commits are not new releases. The older v0.5.2 updater will still recognize the initial v0.6 manifest, after which further updates use the pinned channel. This relies on authenticated GitHub repository access, not an independent publisher signature.
- **No intelligence substitution:** Native Seth and optional Ollama remain explicitly separate; nothing in this release upgrades neural weights or uses an external model silently.

## Continuous integration

The checked-in `.github/workflows/seth-mobile.yml` verifies the mobile source
independently on GitHub runner(s) for changes to this subsystem. It runs the
Python regression suite, JS syntax and offline-cache tests, and a read-only
integrity inspection. A GitHub workflow configuration existing in source is not
proof that a run was triggered or succeeded; check Actions separately.

## Acceptance criteria

`python3 -m unittest discover -s tests -q`, `node --check app.js`,
`node --check sw.js`, and `bash -n install_service.sh`. The source-audit
CLI also verifies the manifest and can compare the previous release.
A verified candidate, healthy runtime, source update, and installed iPhone
are four distinct states. No phone installation or local live engine integration
has been confirmed in this environment.

## Limitations

`GET /api/self-audit` is observation, not autonomous code generation. The next
step for self-development is to integrate it with Seth.Main's existing local
coding-agent experiments, independent test suites, Waypoints, and a reviewed
promotion policy. Do not treat candidate-owned tests as independent proof of
correctness. See the version history below.

---

# Seth.iOS v0.5.2: self-healing verified cache and privacy-safe pairing

A private Progressive Web App companion for the existing Seth.main project. It is not a native iOS app and does not grant system-level iPhone access. All sensor sharing remains opt-in and only runs while the PWA is visible. Seth.main keeps collecting host measurements when the PWA is closed, provided its user service is running.

## v0.5.2 repairs

- **Verified cache self-repair:** if iOS evicts an offline app file, the service worker re-downloads and SHA-256-verifies the *complete* current release before using it; if verification fails or the host is offline, it returns a clear 503 rather than mixing unchecked assets with an older version. Concurrent repairs share one request sequence.
- **Pairing race protection:** late replies from a pairing attempt can no longer restore a token after unpairing or after a newer pairing attempt. Failed pairing restores the previous connection state, rather than leaving the UI falsely paired.
- **Private chat deletion:** clearing a conversation also invalidates any unanswered chat request; delayed responses do not recreate deleted entries.
- **Honest host consent status:** disabling phone sharing and unpairing explicitly distinguish confirmed host-side revocation from a failed/offline request. Local collection stops immediately either way.
- **Cross-tab privacy:** other open Seth.iOS tabs respond to localStorage unpair, consent and chat-deletion changes instead of continuing to collect or restoring a cleared session.

## v0.5.1 repairs

- `/api/healthz` now fails closed when the collector has not been started, instead of indicating readiness merely because the web process is alive.
- Automatic release activation now restores the previous release even if restarting the service throws an exception or times out.
- Phone diagnostics now require an explicit, persistent Seth.main-side consent gate. Revoking sharing disables further uploads, including requests sent by an out-of-date browser tab; erasing the record also revokes consent in the same SQLite transaction. After upgrading from v0.5, the new PWA re-enables host collection only when this device's saved sharing choice was opted in.
- Late responses are discarded when the user unpairs or changes account/consent, avoiding stale dashboard reconnection and chat-history reappearance.
- All permissions remain scoped to the PWA; no iOS system-wide access or unsanctioned background sensor collection was added.

## Existing v0.5 capabilities

- **Real readiness probes:** a valid web server response alone no longer establishes a healthy deployment. `/api/healthz` responds 503 when an installed collector is stalled; the new authenticated `/api/readiness` checks live collector samples and required app shell assets. The current updater verifies three consecutive readiness checks before activation, otherwise restores the previous release.
- **Dynamic freshness, not cached optimism:** the host API measures the age of the latest CPU/RAM collection and NVIDIA GPU measurement on every request. A stopped collector is reported as stale even if the web server is still responding.
- **Atomic offline shell:** the service worker downloads the entire same-version app shell, verifies every browser asset against the release manifest SHA-256 digests before activation, keeps old caches until the new worker is ready, and serves coherent cached assets rather than mixing HTML/JS from different releases. No private API responses are cached.
- **Adaptive mobile refresh:** host dashboard every ~2 seconds while visible, diagnostics ~4 seconds, other tabs ~8 seconds; automatic retry backs off to at most one minute on failure. Refreshes pause while iOS suspends the page. UI compares its own version to the reported Seth.main version and attempts a service worker update when mismatched.
- **Repair-friendly installer:** locally installed files are SHA-256 verified before switching, existing release files are not overwritten, accidental downgrades are blocked, and failed startup readiness restores the prior managed release.
- **Existing v0.4 compatibility:** release file allowlist and manifest schema are unchanged. The published v0.4 updater can stage and activate v0.5, using the v0.5 `/api/healthz` health gate to detect collector failures. Subsequent releases use the stronger authenticated readiness probe.

## Existing features preserved

- Host CPU and RAM samples every 2 seconds, NVIDIA GPU every 10 seconds, project report refresh every 30 seconds.
- Bounded, seven-day local SQLite telemetry with chart downsampling and measured timestamps.
- Phone-side performance/viewport/connection observations only when the owner enables sharing; raw phone data such as photos, location, messages, or other apps is not collected.
- Separate local saved histories and drafts for native Seth and optional Ollama chat; conversations stay stored on the phone across ordinary service worker updates.
- Private pairing via a locally stored token, same-origin POST checks, fixed allowed endpoints, and no automatic execution of chat messages.

## Installation

The local Linux owner may run `bash install_service.sh` from the `ios-companion` directory to install a loopback-only user service (`127.0.0.1:8787`) and 15-minute GitHub update timer. Authentication to the private GitHub repository using the GitHub CLI is required for that timer. The installer does **not** create the private HTTPS reverse proxy or automatically install the PWA on the iPhone XR; those require separate owner-controlled setup. The updater downloads pinned source at a Git commit, checks the release SHA-256 manifest, stages files privately, runs syntax checks, restarts the service, and rolls back when readiness fails. Digest checks protect against accidental mismatch, not against a compromised repository publisher.

A Home Screen PWA must be served via HTTPS. Safari/iOS does not guarantee continuous phone-side background collection. Phone telemetry is opt-in, revocable, and stored locally on Seth.main. The bridge cannot access full iOS system telemetry or the user's other apps without a supported separate signed/native component and appropriate permissions.

## API

`GET /api/healthz`: minimal unpaired health (503 if installed collector is stale)

`GET /api/readiness`: authenticated activation readiness (503 if collector/assets unhealthy)

`GET /api/snapshot`: combined host overview, recent chart history, projects, updater, phone summary

`GET /api/phone`, `POST /api/phone-consent`, `POST /api/phone-sample`, `POST /api/phone-clear`: optional phone telemetry

`POST /api/chat`: named engine only, never execute the response

All other existing telemetry, project, version, and diagnostics routes remain compatible.

## Tests

```bash
python3 -m unittest discover -s tests -v
node --check app.js
node --check sw.js
bash -n install_service.sh
```

Tests prove local behavior, not that this package is currently deployed to the user's laptop, linked to a private HTTPS endpoint, or running on their iPhone.


## Seth.Main v97 managed integration (v0.7.2)

The mobile install remains **loopback only** and a **PWA**, not a native iOS app.
The managed release copies only the signed-off 11-file allowlist. A separate
0600 operator-owned configuration survives both updates and rollback. No
model downloads, Docker runs, arbitrary commands or public exposure occur when
configuring the link.

After Seth.Main is available locally, the owner may configure it once:

```sh
python3 ~/.local/share/seth-ios/current/server.py --configure-integration \
  --main-source "$HOME/Seth" --selfdev-state "$HOME/seth-development" \
  --waypoint-db "$HOME/.local/share/seth-native/source-waypoints.sqlite"
python3 ~/.local/share/seth-ios/current/server.py --integration-status
```

These sample paths must be replaced with actual operator-selected paths.
The read-only status command neither executes code nor scans sensitive files.
Optional `--allow-review-requests` permits only an inert, durable review *intent*: 
no trusted host supervisor has been configured to execute phone-submitted tasks.
After changing the integration file, restart the user service to update the
legacy chat module import path.

The `GET /api/dev/status` contract distinguishes authenticated HTTP from model
availability and treats v97's `last.json` plus `summary.json` as historical
evidence. An `active.json` marker alone never establishes live activity.
Real Waypoint writes use the configured Seth.Main topics/waypoints modules and
read back the canonical checkpoint; the same stable evidence produces no new
knowledge checkpoint on immediate retries. Missing modules fail closed.

**Limits:** No independently supervised heartbeat; no native iPhone installation
evidence; no unrestricted phone control; no direct mobile-triggered code execution.
