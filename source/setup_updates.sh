#!/usr/bin/env bash
# Explicit one-time installation of a download-only service.
set -euo pipefail
umask 077
src="$(cd -- "$(dirname -- "$0")" && pwd)"
for c in gh python3 systemctl xdg-open; do command -v "$c" >/dev/null; done
if [[ ! "$HOME" =~ ^/[a-zA-Z0-9_./-]+$ ]]; then
    echo 'Unsupported home path for desktop launcher' >&2; exit 1
fi
python3 -c 'import ast,sys; ast.parse(open(sys.argv[1]).read())' "$src/release_updater.py"
gh auth status --hostname github.com >/dev/null 2>&1 || { echo 'GitHub CLI is not authenticated.' >&2; exit 1; }
base="$HOME/.local/share/seth-updater"
updates="$HOME/.local/share/seth-updates"
units="$HOME/.config/systemd/user"
mkdir -p "$base" "$updates" "$units" "$HOME/.local/share/applications"
install -m 600 "$src/release_updater.py" "$base/release_updater.py"
cat > "$units/seth-updater.service" <<'EOF'
[Unit]
Description=Seth update download and verification
[Service]
Type=oneshot
ExecStart=/usr/bin/python3 %h/.local/share/seth-updater/release_updater.py
TimeoutStartSec=300
Nice=10
UMask=0077
NoNewPrivileges=true
EOF
cat > "$units/seth-updater.timer" <<'EOF'
[Unit]
Description=Check Seth's announced update channel
[Timer]
OnStartupSec=20s
OnUnitInactiveSec=5min
AccuracySec=15s
[Install]
WantedBy=timers.target
EOF
cat > "$HOME/.local/share/applications/seth-updates.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Seth Updates
Comment=Open staged packages and update status
Exec=xdg-open "$updates"
Icon=system-software-update
Terminal=false
Categories=Utility;
EOF
systemctl --user daemon-reload
systemctl --user enable --now seth-updater.timer
if ! systemctl --user start seth-updater.service; then
    echo 'First update check failed; the timer will retry.' >&2
fi
printf 'Seth Updates is in your application launcher. Packages are staged, not activated.\n'
