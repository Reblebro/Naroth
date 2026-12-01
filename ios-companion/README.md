# Seth.iOS 0.3.0 · private companion PWA

A mobile-first companion for Seth.main with **host-side** persistent observability, native-versus-Ollama chat, project report summaries, and staged automatic UI/server updates. This is a Home Screen web app, **not a native .ipa or a jailbreak**.

## What is new

- **Background collection on Pop!_OS:** a daemon thread samples host CPU and RAM every 10 seconds, NVIDIA GPU about every 30 seconds, and available Seth-Bridge project/updater snapshots about every 30 seconds, even with no iPhone connected. No polling is attempted while the *computer is powered down*.
- **Seven-day local retention:** a private SQLite database with bounded history. The UI fetches at most 240 grouped points per range (1, 3, 6, 12 or 24 hours) to avoid wasting phone battery and bandwidth. Raw logs, camera, microphone, GPS, keystrokes, and private conversations are not part of telemetry.
- **Fast UI polling:** a consolidated `/api/snapshot` replaces five independent network requests. GPU probes happen in the host monitor, not every time the phone refreshes.
- **Client health signals:** opt-in installation sends only fixed codes (app visible, slow link, update lifecycle and error occurrence), not full error text, IP addresses, hardware identifiers or device sensor data.
- **Managed GitHub updates:** an opt-in systemd timer checks the *private* Reblebro/Seth repository every 15 minutes via `gh api`. The updater uses a single immutable Git commit per release and enforces a strictly allowlisted SHA-256 manifest, stages source in versioned directories, validates Python and JS syntax, atomically switches the `current` symlink, requires three consecutive loopback health checks, and rolls back on failure.
- **Security:** loopback-only bridge, pairing token, same-origin POST validation, no command execution from phone messages, bounded JSON and no raw reports over API. No need to expose raw HTTP to the Internet.

## One-time local installation

From this `ios-companion` directory on the Pop!_OS computer that runs Seth:

```bash
bash install_service.sh
```

Creates user services `seth-ios.service` and `seth-ios-updater.timer` with host listening only on `127.0.0.1:8787`. The installer validates local release hashes before changing the service. The GitHub updater requires GitHub CLI (`gh`) signed into an account with access to Reblebro/Seth and a fully published `ios-companion` release manifest on `main`. If the repository isn't reachable, the installed app continues running; no changes are applied. The token remains at `~/.config/seth-ios/token` (0600). For manual pairing, inspect locally with `cat ~/.config/seth-ios/token` and never paste it into logs or GitHub.

By default the bridge looks for Seth's existing adapters in the parent directory or `~/Seth-Code` or `~/Seth`. Set `SETH_IOS_REPO` and `SETH_IOS_REPORT_DIR` in the local service environment if needed.

## iPhone XR

The phone must reach the bridge through an authenticated, private **HTTPS** address (for instance Tailscale Serve with both devices in the same tailnet). The bridge remains loopback only; this package does **not** deploy the private proxy or install a VPN. Open that HTTPS URL in Safari, use **Add to Home Screen**, open Seth, and paste the locally generated token into Settings. The web app checks for interface updates on open and every minute while visible, and updates when the Linux host has activated a newer deployment. Chat history stays on the device across app-shell updates; losing browser/site storage may erase it.

**iOS limitation:** Safari/WebKit may suspend the PWA in the background. No amount of JS/Service Worker polling guarantees continuous iPhone-side telemetry or unattended native executable updates. Seth.main collects host observations while running independently of the phone. For reliable system-level iPhone background APIs, a signed native app would be a separate project.

## Routes

- `GET /api/healthz`: minimal unauthenticated loopback health version (for rollback verification)
- `GET /api/snapshot`: authenticated consolidated overview, projects, diagnostics, 1h chart data and recent events
- `GET /api/telemetry?hours=1|3|6|12|24`: authenticated downsampled persisted history
- `GET /api/update`: authenticated deployment status
- `POST /api/chat`: authenticated existing Seth adapter (no shell commands)
- `POST /api/client-event`: authenticated fixed event-code allowlist, never arbitrary text

All private API responses have `Cache-Control: no-store`, and the service worker caches only its static app shell. Report age is displayed clearly to avoid treating old snapshots as live inference.

## Checks

```bash
python3 -m unittest discover -s tests -v
node --check app.js && node --check sw.js
python3 updater.py --check-only
```

The last check contacts the private GitHub repository; it is not required for local offline tests. Tests use mocks for the updater and do not modify the user's machine. Deployment to an iPhone, private HTTPS routing, and genuine local Seth inference have not been validated from this container.

**Update integrity caveat:** SHA-256 checks detect mismatched files in a release; the trusted identity is still the authenticated GitHub repository. A compromised repository or authenticated account could publish malicious changes. Automatic execution of signed-off server updates is opt-in via the installer; staged changes are never executed from phone input.
