# v0.66 Automatic verification

GitHub Actions regression workflows are committed on main and seth-extra/workspace-ui. The brain workflow runs synthesis, chat, exploration and updater tests; the website workflow runs telemetry and six isolated host/chat smoke tests. Hosted runner status has not been verified. The first website workflow commit preceded the smoke-test file, so an initial run could fail; the subsequent commit contains it.

Locally, setup_verification.sh explicitly installs a fixed, user-approved test bundle and systemd user timer. Every 15 minutes it reruns the 30 existing v0.65/v0.62 tests from that copy and checks the running localhost:8766 home/chat HTML endpoints. Results are atomically written to ~/.local/share/seth-updates/verification.json. No messages are submitted or saved, no report is exported, no staged download is executed, and no live code or model is replaced. The local test bundle is intentionally fixed, while hosted CI tests new revisions. No laptop activation or live inference has been verified.

Container recheck: 30 existing brain/chat tests and 12 website telemetry tests passed, and their Git blob hashes matched. New website smoke tests and the local timer require their first execution. No neural training in this version.
