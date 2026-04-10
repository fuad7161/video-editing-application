#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN_SRC="$ROOT_DIR/dist/video-clip-splitter"
ICON_SRC="$ROOT_DIR/assets/video-clip-splitter.svg"

BIN_DEST_DIR="$HOME/.local/bin"
BIN_DEST="$BIN_DEST_DIR/video-clip-splitter"
ICON_DEST_DIR="$HOME/.local/share/icons/hicolor/scalable/apps"
ICON_DEST="$ICON_DEST_DIR/video-clip-splitter.svg"
PIXMAP_DIR="$HOME/.local/share/pixmaps"
PIXMAP_ICON="$PIXMAP_DIR/video-clip-splitter.svg"
DESKTOP_DIR="$HOME/.local/share/applications"
DESKTOP_FILE="$DESKTOP_DIR/video-clip-splitter.desktop"

if [[ ! -x "$BIN_SRC" ]]; then
  echo "Binary not found at $BIN_SRC"
  echo "Build it first with ./build_binary.sh"
  exit 1
fi

if [[ ! -f "$ICON_SRC" ]]; then
  echo "Icon file not found at $ICON_SRC"
  exit 1
fi

mkdir -p "$BIN_DEST_DIR" "$ICON_DEST_DIR" "$PIXMAP_DIR" "$DESKTOP_DIR"

cp "$BIN_SRC" "$BIN_DEST"
chmod +x "$BIN_DEST"
cp "$ICON_SRC" "$ICON_DEST"
cp "$ICON_SRC" "$PIXMAP_ICON"
chmod 644 "$ICON_DEST" "$PIXMAP_ICON"

cat > "$DESKTOP_FILE" <<EOF
[Desktop Entry]
Type=Application
Name=Video Clip Splitter
Comment=Split YouTube videos into clips from time ranges
Exec=$BIN_DEST
Icon=$PIXMAP_ICON
Terminal=false
Categories=AudioVideo;Video;
Keywords=video;clip;splitter;youtube;ffmpeg;
StartupNotify=true
EOF

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$DESKTOP_DIR" || true
fi

if command -v gtk-update-icon-cache >/dev/null 2>&1; then
  gtk-update-icon-cache -f -t "$HOME/.local/share/icons/hicolor" || true
fi

echo "Launcher installed."
echo "Search for: Video Clip Splitter"
echo "Desktop file: $DESKTOP_FILE"
