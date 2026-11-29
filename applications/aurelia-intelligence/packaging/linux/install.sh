#!/bin/sh
# Install Aurelia Intelligence into an AureliaOS (or any) system prefix.
#
#   ./install.sh                 install to /usr (needs root: use pkexec)
#   PREFIX=$HOME/.local ./install.sh
#
# Expects a Linux build in release/linux-unpacked (see scripts/build-linux.sh).
set -eu

PREFIX="${PREFIX:-/usr}"
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
APP_DIR="$HERE/../../release/linux-unpacked"
LIB_DIR="$PREFIX/lib/aurelia-intelligence"

if [ ! -x "$APP_DIR/aurelia-intelligence" ]; then
  echo "No Linux build found at $APP_DIR" >&2
  echo "Run: npm ci && npm run vendor && npx electron-builder --linux dir" >&2
  exit 1
fi

echo "Installing Aurelia Intelligence to $PREFIX"
install -d "$LIB_DIR"
cp -a "$APP_DIR"/. "$LIB_DIR"/
install -d "$PREFIX/bin"
ln -sf "../lib/aurelia-intelligence/aurelia-intelligence" "$PREFIX/bin/aurelia-intelligence"

install -d "$PREFIX/share/applications"
install -m 644 "$HERE/aurelia-intelligence.desktop" "$PREFIX/share/applications/aurelia-intelligence.desktop"
install -m 644 "$HERE/aurelia-intelligence-ask.desktop" "$PREFIX/share/applications/aurelia-intelligence-ask.desktop"

# Resident assistant: start with the session, keep it in the tray.
install -d "$PREFIX/lib/systemd/user"
install -m 644 "$HERE/aurelia-intelligence.service" "$PREFIX/lib/systemd/user/aurelia-intelligence.service"
install -d "$PREFIX/share/xdg/autostart" 2>/dev/null || true
install -d "$PREFIX/share/applications" 
install -m 644 "$HERE/aurelia-intelligence-autostart.desktop" "$PREFIX/share/applications/aurelia-intelligence-autostart.desktop" 2>/dev/null || true

install -d "$PREFIX/share/icons/hicolor/scalable/apps"
install -m 644 "$HERE/aurelia-intelligence.svg" "$PREFIX/share/icons/hicolor/scalable/apps/aurelia-intelligence.svg"

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$PREFIX/share/applications" >/dev/null 2>&1 || true
fi

# Chromium sandbox: Electron's setuid helper must stay root-owned.
if [ "$(id -u)" = "0" ] && [ -e "$LIB_DIR/chrome-sandbox" ]; then
  chown root:root "$LIB_DIR/chrome-sandbox" 2>/dev/null || true
  chmod 4755 "$LIB_DIR/chrome-sandbox" 2>/dev/null || true
fi

if [ "$(id -u)" != "0" ] && command -v systemctl >/dev/null 2>&1; then
  systemctl --user daemon-reload 2>/dev/null || true
  systemctl --user enable --now aurelia-intelligence.service 2>/dev/null \
    || echo "Start it once from the menu; it will then persist in the tray."
fi

echo "Installed."
echo "  aurelia-intelligence           open the full window"
echo "  aurelia-intelligence --overlay ask about the current window (also Ctrl+Space)"
echo "AI models are not bundled: install Ollama and pull a model once, then it works offline."
