#!/usr/bin/env bash
set -euo pipefail
root="$(cd -- "$(dirname -- "$0")" && pwd)"
if [[ ( "$root" != "$HOME/Downloads/seth-native-v49" && "$root" != "$HOME/Downloads/seth-native-v49/naroth" ) || ! "$HOME" =~ ^/[a-zA-Z0-9_./-]+$ ]]; then
    echo 'Run from the existing ~/Downloads/seth-native-v49 checkout.' >&2
    exit 1
fi
for name in collaboration_room.py collaboration_mailbox.py activity_monitor.py report_bridge.py; do
    test -f "$root/$name"
done
for cmd in systemctl python3 gh dropbox xdg-open; do
    command -v "$cmd" >/dev/null || { echo "Missing $cmd" >&2; exit 1; }
done
units="$HOME/.config/systemd/user"
mkdir -p "$units" "$HOME/.local/bin" "$HOME/.local/share/applications" "$HOME/Dropbox/Seth-Bridge"
umask 077
backup="$(mktemp -d "$units/seth-backup-XXXXXX")"
for name in seth-room.service seth-mailbox.service seth-mailbox.timer seth-activity.service seth-activity.timer seth-bridge.service seth-stack.target; do
    if [[ -f "$units/$name" ]]; then cp -L -- "$units/$name" "$backup/$name"; fi
done
cat > "$units/seth-room.service" <<'EOF'
[Unit]
Description=Seth Collaboration Room
PartOf=seth-stack.target

[Service]
Type=simple
ExecStart=/usr/bin/python3 %h/Downloads/seth-native-v49/collaboration_room.py
Restart=on-failure
RestartSec=5
Nice=10
UMask=0077

[Install]
WantedBy=default.target
EOF
cat > "$units/seth-mailbox.service" <<'EOF'
[Unit]
Description=Seth GitHub Mailbox
PartOf=seth-stack.target

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 %h/Downloads/seth-native-v49/collaboration_mailbox.py --destination %h/Dropbox/Seth-Bridge
TimeoutStartSec=40
Nice=10
UMask=0077
EOF
cat > "$units/seth-mailbox.timer" <<'EOF'
[Unit]
Description=Seth GitHub Polling
PartOf=seth-stack.target

[Timer]
OnBootSec=10s
OnUnitInactiveSec=60s
AccuracySec=5s

[Install]
WantedBy=timers.target
EOF
cat > "$units/seth-activity.service" <<'EOF'
[Unit]
Description=Seth Activity Collector
PartOf=seth-stack.target

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 %h/Downloads/seth-native-v49/activity_monitor.py collect
TimeoutStartSec=20
Nice=10
UMask=0077
EOF
cat > "$units/seth-activity.timer" <<'EOF'
[Unit]
Description=Seth Activity History
PartOf=seth-stack.target

[Timer]
OnBootSec=5s
OnUnitInactiveSec=60s
AccuracySec=5s

[Install]
WantedBy=timers.target
EOF
cat > "$units/seth-bridge.service" <<'EOF'
[Unit]
Description=Seth Selected Anubis Report Bridge
PartOf=seth-stack.target
ConditionPathExists=%h/Downloads/Anubis-V28-Retest.log

[Service]
Type=simple
ExecStart=/usr/bin/python3 %h/Downloads/seth-native-v49/report_bridge.py --project anubis --log %h/Downloads/Anubis-V28-Retest.log --destination %h/Dropbox/Seth-Bridge --watch 30
Restart=on-failure
RestartSec=10
Nice=10
UMask=0077

[Install]
WantedBy=default.target
EOF
cat > "$units/seth-stack.target" <<'EOF'
[Unit]
Description=Seth Collaboration Session
Wants=seth-room.service seth-mailbox.timer seth-activity.timer seth-bridge.service

[Install]
WantedBy=default.target
EOF
cat > "$HOME/.local/bin/seth-launch" <<'EOF'
#!/usr/bin/env bash
dropbox start >/dev/null 2>&1 || true
systemctl --user start seth-stack.target seth-room.service seth-mailbox.timer seth-activity.timer seth-bridge.service || exit 1
exec xdg-open http://127.0.0.1:8766/
EOF
chmod 700 "$HOME/.local/bin/seth-launch"
cat > "$HOME/.local/share/applications/seth.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Seth
Comment=Open the local Seth collaboration room
Exec="$HOME/.local/bin/seth-launch"
Icon=applications-development
Terminal=false
Categories=Development;Utility;
StartupNotify=false
EOF
chmod 644 "$HOME/.local/share/applications/seth.desktop"
if command -v xdg-user-dir >/dev/null; then
    desktop="$(xdg-user-dir DESKTOP)"
    if [[ -n "$desktop" && "$desktop" != "$HOME" && -d "$desktop" ]]; then
        cp -- "$HOME/.local/share/applications/seth.desktop" "$desktop/Seth.desktop"
        chmod 755 "$desktop/Seth.desktop"
    fi
fi
if [[ "$root" == "$HOME/Downloads/seth-native-v49/naroth" ]]; then
    for unit in seth-room.service seth-mailbox.service seth-activity.service seth-bridge.service; do
        sed -i 's@%h/Downloads/seth-native-v49/@%h/Downloads/seth-native-v49/naroth/@g' "$units/$unit"
    done
fi
dropbox start || true
dropbox autostart y
systemctl --user daemon-reload
systemctl --user enable seth-stack.target
systemctl --user start seth-stack.target
systemctl --user restart seth-room.service seth-mailbox.timer seth-activity.timer seth-bridge.service
systemctl --user start seth-mailbox.service seth-activity.service || echo 'A collector failed; check the room status.'
printf 'Seth installed. Previous service settings: %s\n' "$backup"
printf 'Search for Seth in the application launcher, or open http://127.0.0.1:8766/.\n'
"$HOME/.local/bin/seth-launch"
