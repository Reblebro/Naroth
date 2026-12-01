#!/usr/bin/env bash
# Seth.iOS v0.3: user-initiated installation. Private loopback host, managed versioned releases.
set -euo pipefail
source_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
app="$HOME/.local/share/seth-ios"
units="$HOME/.config/systemd/user"
mkdir -p "$app/releases" "$app/updates" "$units" "$HOME/.config/seth-ios"
chmod 700 "$app" "$app/releases" "$app/updates" "$HOME/.config/seth-ios"
# Update the installed managed release only after verifying every source hash.
release="$app/releases/0.3.0-initial"
mkdir -p "$release"
python3 - "$source_dir" "$release" <<'PY'
import sys
from pathlib import Path
src,dst=map(Path,sys.argv[1:])
sys.path.insert(0,str(src))
import updater
manifest=updater.verify_manifest((src/updater.MANIFEST).read_bytes())
updater.verify_files(src,manifest)
for f in (*updater.ALLOWED,updater.MANIFEST):
    (dst/f).write_bytes((src/f).read_bytes())
    (dst/f).chmod(0o600)
updater.verify_files(dst,manifest)
PY
if [[ ! -e "$app/current" ]]; then
  ln -s "$release" "$app/current"
elif [[ -L "$app/current" ]]; then
  pointer="$app/.seth-next-$$"
  ln -s "$release" "$pointer"
  mv -Tf "$pointer" "$app/current"
else
  echo 'Existing unmanaged $app/current preserved. Refusing to replace.' >&2; exit 1
fi
cat > "$units/seth-ios.service" <<'UNIT'
[Unit]
Description=Seth.iOS v0.3 private bridge + host telemetry collector
After=network.target

[Service]
Type=simple
ExecStart=/usr/bin/python3 %h/.local/share/seth-ios/current/server.py --host 127.0.0.1 --port 8787
WorkingDirectory=%h/.local/share/seth-ios/current
Restart=on-failure
RestartSec=5
UMask=0077
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=default.target
UNIT
cat > "$units/seth-ios-updater.service" <<'UNIT'
[Unit]
Description=Seth.iOS pinned GitHub update check and atomic activation
After=network-online.target

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 %h/.local/share/seth-ios/current/updater.py
UMask=0077
NoNewPrivileges=true
PrivateTmp=true
TimeoutStartSec=200
UNIT
cat > "$units/seth-ios-updater.timer" <<'UNIT'
[Unit]
Description=Check for Seth.iOS updates every 15 minutes

[Timer]
OnBootSec=2min
OnUnitActiveSec=15min
RandomizedDelaySec=30s
Persistent=true
Unit=seth-ios-updater.service

[Install]
WantedBy=timers.target
UNIT
systemctl --user daemon-reload
systemctl --user enable --now seth-ios.service
systemctl --user restart seth-ios.service
systemctl --user enable --now seth-ios-updater.timer
printf 'Seth.iOS v0.3 installed on 127.0.0.1:8787; local host telemetry collects every 10s.\n'
printf 'A private HTTPS proxy is required for the iPhone; service worker updates its UI after host activation.\n'
printf 'GitHub source updates run via gh authentication and a 15-minute user timer.\n'
printf 'Pairing token: cat ~/.config/seth-ios/token (do not publish).\n'
