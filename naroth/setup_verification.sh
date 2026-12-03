#!/usr/bin/env bash
# Explicit one-time approval of the fixed local verification bundle.
set -euo pipefail
umask 077
src="$(cd -- "$(dirname -- "$0")" && pwd)"
base="$HOME/.local/share/seth-verification"
units="$HOME/.config/systemd/user"
mkdir -p "$base" "$units" "$HOME/.local/share/seth-updates"
for f in local_verification66.py synthesis65.py native_chat_adapter.py exploration_chat.py test_synthesis65.py test_chat65.py test_exploration_chat.py; do
    install -m 600 "$src/$f" "$base/$f"
done
cat > "$units/seth-verification.service" <<'EOF'
[Unit]
Description=Seth fixed local regression and website smoke check
[Service]
Type=oneshot
ExecStart=/usr/bin/python3 -I %h/.local/share/seth-verification/local_verification66.py
TimeoutStartSec=45
Nice=10
UMask=0077
NoNewPrivileges=true
EOF
cat > "$units/seth-verification.timer" <<'EOF'
[Unit]
Description=Periodic Seth local verification
[Timer]
OnStartupSec=30s
OnUnitInactiveSec=15min
AccuracySec=30s
[Install]
WantedBy=timers.target
EOF
systemctl --user daemon-reload
systemctl --user enable --now seth-verification.timer
systemctl --user start seth-verification.service || echo 'One or more checks failed or were unavailable; see verification.json.'
printf 'Automatic local checks installed. Results: %s\n' "$HOME/.local/share/seth-updates/verification.json"
