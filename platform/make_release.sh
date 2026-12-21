#!/usr/bin/env bash
# Builds dist/Riverlight-{macos,windows,linux}.zip to copy onto other computers.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"
rm -rf dist && mkdir -p dist
COMMON="app.py delta.py peripherals/__init__.py peripherals/razer.py peripherals/logi.py peripherals/sync.py web requirements.txt README.md LICENSE LICENSES NOTICE"
for os in macos windows linux; do
  zip -qr "dist/Riverlight-$os.zip" $COMMON "platform/$os" -x '*/__pycache__/*' '*.DS_Store'
done
ls -lh dist
