#!/bin/bash
# Copy the theme into the user's local look-and-feel path, append the KDE 512005
# repair, reapply it, reload the shell and capture the screen. No root needed.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ISO="$ROOT/build/ci/artifact/aurelia-1.0-solstice.iso"
LOG="$ROOT/build/ci/guest-session-v17.log"
taskkill //IM qemu-system-x86_64.exe //F >/dev/null 2>&1 || true
sleep 2
APPEND="boot=casper config live-media-path=/casper quiet splash console=ttyS0,115200 username=aurelia hostname=aurelia locale=en_US.UTF-8 keyboard-layouts=us" \
  bash "$ROOT/build/ci/boot-serial.sh" "$ISO" &
python "$ROOT/build/ci/guest-run.py" --port 5557 --out "$LOG" \
  --boot-timeout 780 --cmd-timeout 300 \
  --cmd "sleep 110; uid=\$(id -u); export XDG_RUNTIME_DIR=/run/user/\$uid WAYLAND_DISPLAY=wayland-0 DISPLAY=:0 XAUTHORITY=\$(ls /run/user/\$uid/xauth_* 2>/dev/null | head -1); d=\$HOME/.local/share/plasma/look-and-feel; mkdir -p \$d; rm -rf \$d/org.aurelia.solstice; cp -a /usr/share/plasma/look-and-feel/org.aurelia.solstice \$d/; printf '\nvar aureliaRepair = new Panel;\naureliaRepair.remove();\n' >> \$d/org.aurelia.solstice/contents/layouts/org.kde.plasma.desktop-layout.js; tail -3 \$d/org.aurelia.solstice/contents/layouts/org.kde.plasma.desktop-layout.js; plasma-apply-lookandfeel --apply org.aurelia.solstice; echo \"apply_rc=\$?\"; sleep 10; systemctl --user restart plasma-plasmashell.service; sleep 45; echo \"panels=\$(grep -c 'org.kde.panel' \$HOME/.config/plasma-org.kde.plasma.desktop-appletsrc 2>/dev/null)\"; systemctl --user is-active plasma-plasmashell.service" \
  --cmd 'sleep 5; echo READY'
python - <<'PY'
import socket, time
try:
    s = socket.create_connection(("127.0.0.1", 5556), timeout=5)
    s.sendall(b"sendkey spc\n"); time.sleep(1); s.close(); print("WAKE_SENT")
except OSError as exc:
    print("WAKE_FAILED", exc)
PY
sleep 3
python "$ROOT/build/ci/qemu-screen.py" --port 5556 --out v17.png || true
echo DIAG17_DONE
