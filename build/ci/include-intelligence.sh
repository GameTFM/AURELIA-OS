#!/bin/sh
# Bake Aurelia Intelligence into the ISO payload.
#
# Run from the repository root, on a Linux build host, after producing a Linux
# build:
#
#   cd applications/aurelia-intelligence
#   npm ci && npm run vendor && npm run dist:linux
#   cd ../.. && bash build/ci/include-intelligence.sh
#
# If no build exists the script exits 0 without touching the ISO, so the normal
# build never depends on it.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
APP="$ROOT/applications/aurelia-intelligence"
SRC="$APP/release/linux-unpacked"
INC="$ROOT/distro/config/includes.chroot"

if [ ! -x "$SRC/aurelia-intelligence" ]; then
  echo "No Linux build at $SRC — nothing to include."
  echo "Build it with: (cd applications/aurelia-intelligence && npm ci && npm run vendor && npm run dist:linux)"
  exit 0
fi

echo "Including Aurelia Intelligence in the ISO payload"
install -d "$INC/opt/aurelia-intelligence"
cp -a "$SRC"/. "$INC/opt/aurelia-intelligence"/

install -d "$INC/usr/bin"
cat > "$INC/usr/bin/aurelia-intelligence" <<'LAUNCHER'
#!/bin/sh
# Aurelia Intelligence: the assistant built into AureliaOS.
exec /opt/aurelia-intelligence/aurelia-intelligence "$@"
LAUNCHER
chmod 755 "$INC/usr/bin/aurelia-intelligence"

install -d "$INC/usr/share/applications"
install -m 644 "$APP/packaging/linux/aurelia-intelligence.desktop" "$INC/usr/share/applications/"
install -m 644 "$APP/packaging/linux/aurelia-intelligence-ask.desktop" "$INC/usr/share/applications/"
install -m 644 "$APP/packaging/linux/aurelia-intelligence-autostart.desktop" "$INC/usr/share/applications/"

install -d "$INC/usr/lib/systemd/user"
install -m 644 "$APP/packaging/linux/aurelia-intelligence.service" "$INC/usr/lib/systemd/user/"

install -d "$INC/usr/share/icons/hicolor/scalable/apps"
install -m 644 "$APP/packaging/linux/aurelia-intelligence.svg" "$INC/usr/share/icons/hicolor/scalable/apps/"

# Electron needs its setuid sandbox helper to stay root-owned in the image.
if [ -e "$INC/opt/aurelia-intelligence/chrome-sandbox" ]; then
  chown 0:0 "$INC/opt/aurelia-intelligence/chrome-sandbox" 2>/dev/null || true
  chmod 4755 "$INC/opt/aurelia-intelligence/chrome-sandbox" 2>/dev/null || true
fi

echo "Done. The ISO now carries the assistant; models still come from Ollama at first run."
