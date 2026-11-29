#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
py="$HOME/.local/share/seth-native-v49/app/.venv/bin/python"
if [[ -f "$HOME/.local/share/seth-native-v49/app/.system-python" ]]; then
  IFS= read -r py < "$HOME/.local/share/seth-native-v49/app/.system-python"
fi
if [[ ! -x "$py" ]] || ! "$py" -c 'import torch' >/dev/null 2>&1; then
  py="$PWD/.overnight-venv/bin/python"
  if [[ ! -x "$py" ]]; then python3 -m venv "$PWD/.overnight-venv"; fi
  if ! "$py" -c 'import torch' >/dev/null 2>&1; then
    "$py" -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.6.0
  fi
fi
# Keep the laptop awake during training, but never alter global sleep settings.
exec systemd-inhibit --what=sleep --mode=block --why="Seth overnight neural training" nice -n 10 "$py" overnight74.py "$@"
