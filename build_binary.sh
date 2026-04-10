#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

python3 -m pip install --upgrade pip
python3 -m pip install -r requirements.txt -r requirements-build.txt

python3 -m PyInstaller \
  --noconfirm \
  --clean \
  --onefile \
  --windowed \
  --name video-clip-splitter \
  --collect-all yt_dlp \
  web_ui.py

echo "Build complete. Binary path: dist/video-clip-splitter"
