#!/usr/bin/env bash
# Sets up Riverlight on a Mac: Python environment + Riverlight.app (double-click to run).
# Run from anywhere:  bash platform/macos/install.sh
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
command -v python3 >/dev/null || { echo "python3 is required: install it from python.org or with 'brew install python'"; exit 1; }
python3 -m venv --clear "$ROOT/.venv"
"$ROOT/.venv/bin/python" -m pip install -q -r "$ROOT/requirements.txt"
"$ROOT/.venv/bin/python" -m pip uninstall -q -y pip  # only needed for setup

APP="$ROOT/Riverlight.app/Contents"
mkdir -p "$APP/MacOS" "$APP/Resources"
cp "$ROOT/platform/macos/icon.icns" "$APP/Resources/icon.icns"
cat > "$APP/MacOS/Riverlight" <<'SH'
#!/bin/bash
# Launches the dashboard that lives next to this .app (no Dock icon; use Quit in the window)
DIR="$(cd "$(dirname "$0")/../../.." && pwd)"
exec "$DIR/.venv/bin/python" -I "$DIR/app.py" >>"$DIR/.dashboard.log" 2>&1
SH
chmod +x "$APP/MacOS/Riverlight"
cat > "$APP/Info.plist" <<'PL'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>Riverlight</string>
  <key>CFBundleDisplayName</key><string>Riverlight</string>
  <!-- the original id, kept through the rename: macOS ties folder permissions to it -->
  <key>CFBundleIdentifier</key><string>local.peripherals.dashboard</string>
  <key>CFBundleExecutable</key><string>Riverlight</string>
  <key>CFBundleIconFile</key><string>icon</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleVersion</key><string>2.0</string>
  <key>LSUIElement</key><true/>
</dict></plist>
PL
touch "$ROOT/Riverlight.app"
echo "Done. Double-click Riverlight.app in $ROOT"
