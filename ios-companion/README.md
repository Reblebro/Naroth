# Seth.iOS v0.4.0 · private, fast companion

A Home Screen progressive web app (PWA), **not** a native iOS app or a jailbreak. This version extends v0.3 rather than replacing conversations or changing the updater's file allowlist. It connects to the existing local Seth.main chat adapters and displays bounded status summaries.

## What's improved

- **Faster host data with honest timestamps:** CPU and RAM every **2 seconds**, NVIDIA GPU every **10 seconds**, structured project reports every **30 seconds** while the Pop!_OS service is running. GPU history stores a reading only when actually sampled; live GPU values show the age of their last measurement. These are *host* readings, not iPhone CPU/GPU metrics.
- **Lower frontend overhead:** while visible, the iPhone requests a consolidated dashboard about every **3 seconds**. Seth.main caches report summaries for 35 seconds, reuses its GPU readings, and returns chart history in no more than 240 buckets. No synthetic missing values.
- **Opt-in phone observations:** after pairing, enabling **Settings → Phone diagnostics sharing** lets the visible PWA upload aggregate readings at most every **5 seconds**: CSS viewport size, pixel ratio, Home Screen mode, online status, measured API request duration, approximate browser frame callback frequency, site-storage quota/usage estimates, service-worker status, fixed capability *availability* booleans, and counts of observed errors. These aren't system process metrics, precise broadband throughput, or guaranteed hardware specifications.
- **Optional short motion test:** one user-initiated, ten-second test asks iOS for sensor permission when required, computes an aggregate acceleration RMS on the phone, and sends only that aggregate/count if sharing stays enabled. No raw motion sequence is transmitted or stored. No background sensor capture.
- **Private, revocable telemetry:** off by default, strict JSON schema, no raw user agent, identity, IP address, GPS, camera, microphone, messages, photo library, other apps' data or paths in the telemetry payload. SQLite local to Seth.main with a seven-day retention policy; a Settings action stops sharing and erases saved phone samples. One paired phone is supported; latest sample wins if multiple share the token.
- **Auto-update compatibility:** version 0.4 keeps the exact v0.3 release file allowlist and manifest schema so the **already installed v0.3 updater can fetch and activate this release**. New server files are not introduced as runtime dependencies. Updater stages pinned GitHub commit files with SHA-256 validation, syntax checks and rollback after failed health probes. The 15-minute timer still must be installed and running on Seth.main.

## Installation and connectivity

On the Pop!_OS computer hosting Seth.main, from this directory:

```bash
bash install_service.sh
```

This installs a loopback-only (`127.0.0.1:8787`) user service and a GitHub-backed 15-minute update timer. It is a **one-time local action**, not something ChatGPT can remotely run on your PC. Existing v0.3 managed installs should upgrade through the GitHub updater, if installed and healthy. Current updates do **not** add or configure the private HTTPS endpoint needed by an iPhone.

The XR must reach the bridge using a **private HTTPS endpoint** (e.g. a properly authenticated private tunnel), not an open unauthenticated Internet port. Pair using the local token stored at `~/.config/seth-ios/token` (permissions 0600); do not put that token on GitHub or in screenshots. Open the private URL in Safari and use **Add to Home Screen**. HTTPS is required for installable PWA behavior. Saved chats remain on the phone across normal service-worker updates but could be lost if the user clears site data.

## Phone observability boundaries

| Reading | PWA v0.4 | Notes |
|---|---|---|
| Browser viewport, display scaling, standalone mode | Yes | While visible; no unique identifier |
| Request duration, connection status, update state | Yes | Real request timing, not guaranteed ICMP ping |
| PWA storage usage/quota | When supported | Estimates for this origin, not whole-device disk use |
| Browser render callback frequency | When supported | Estimate, not a hardware refresh-rate promise |
| Camera/location/motion API availability | Yes | Availability only; actual access requires permission |
| Motion acceleration aggregate | Optional | Explicit 10-second permission-based session |
| Other app data, iOS system CPU, message history, iOS background daemon | No | Requires different supported iOS capability or separate signed native app; not unlocked by a website |

Safari and iOS can suspend a PWA in the background. **Five-second phone sharing and 3-second UI refresh run only while the page is visible**, not 24/7. Seth.main's independent host collector continues while the PC and service are running. A separate native iOS companion with explicit user permissions would be necessary for more reliable phone-side background operation.

## API (bearer token, same-origin for POST)

- `GET /api/snapshot`: cached host overview + projects + status + phone summary; no raw logs.
- `GET /api/phone`: latest opted-in phone aggregate and server-receipt age.
- `POST /api/phone-sample`: 2 KB closed-schema limited phone measurements, one accepted at most every five seconds.
- `POST /api/phone-clear`: explicit `{ "confirm": true }` deletes saved phone samples.
- Existing chat, diagnostic, event, updater, telemetry and static routes remain.

`/api/healthz` intentionally returns minimal unpaired loopback health to validate rollbacks. Browser storage and permissions are not remotely inspectable by ChatGPT unless you intentionally share the observations or provide a connected source. The phone data stays in your Seth.main environment.

## Validation

```bash
python3 -m unittest discover -s tests -v
node --check app.js
node --check sw.js
```

Automated tests include malformed samples, authenticated endpoints, storage erase, pinned updater rollback, and compatibility with the previous release. These tests and a local server check do **not** prove iPhone XR deployment, physical iOS permissions, a live HTTPS tunnel, or live Seth inference.
