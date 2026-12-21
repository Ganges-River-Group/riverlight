#!/usr/bin/env bash
# Installs Riverlight for the current user on Linux.
#   ./install.sh            install / update
#   ./install.sh --remove   uninstall
set -euo pipefail
SRC="$(cd "$(dirname "$0")/../.." && pwd)"
DEST="${XDG_DATA_HOME:-$HOME/.local/share}/riverlight"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
RULE=/etc/udev/rules.d/70-riverlight.rules

if [[ "${1:-}" == "--remove" ]]; then
  rm -rf "$DEST" "$APPS/riverlight.desktop"
  [[ -f $RULE ]] && sudo rm -f "$RULE" && sudo udevadm control --reload-rules
  echo "Removed. Settings remain in ~/.config/riverlight (delete it if you like)."
  exit 0
fi

command -v python3 >/dev/null || { echo "python3 is required (e.g. sudo apt install python3 python3-venv)"; exit 1; }
python3 -c 'import venv' 2>/dev/null || { echo "python3-venv is required (e.g. sudo apt install python3-venv)"; exit 1; }

echo "Copying app to $DEST"
mkdir -p "$DEST"
rm -rf "$DEST/web" "$DEST/peripherals"
cp -r "$SRC/app.py" "$SRC/delta.py" "$SRC/peripherals" "$SRC/web" "$SRC/requirements.txt" "$DEST/"
cp "$SRC/platform/linux/riverlight.png" "$DEST/"

echo "Creating Python environment"
python3 -m venv --clear "$DEST/.venv"
"$DEST/.venv/bin/python" -m pip install -q -r "$DEST/requirements.txt"
"$DEST/.venv/bin/python" -m pip uninstall -q -y pip  # only needed for setup

echo "Installing device permissions rule (needs sudo once)"
sudo install -m 0644 "$SRC/platform/linux/70-riverlight.rules" "$RULE"
sudo udevadm control --reload-rules
sudo udevadm trigger --subsystem-match=hidraw

mkdir -p "$APPS"
cat > "$APPS/riverlight.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=Riverlight
Comment=Battery, lighting and buttons for Razer and Logitech devices
Exec="$DEST/.venv/bin/python" -I "$DEST/app.py"
Icon=$DEST/riverlight.png
Terminal=false
Categories=Settings;HardwareSettings;
DESK
update-desktop-database "$APPS" 2>/dev/null || true

echo
echo "Done. Open 'Riverlight' from your app menu."
echo "If a device is not found, unplug and replug its receiver (or log out and back in)."
