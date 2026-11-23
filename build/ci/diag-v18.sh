#!/bin/bash
# Collect the panel configuration and plasmashell panel log lines after an apply.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ISO="$ROOT/build/ci/artifact/aurelia-1.0-solstice.iso"
LOG="$ROOT/build/ci/guest-session-v18.log"
taskkill //IM qemu-system-x86_64.exe //F >/dev/null 2>&1 || true
sleep 2
APPEND="boot=casper config live-media-path=/casper quiet splash console=ttyS0,115200 username=aurelia hostname=aurelia locale=en_US.UTF-8 keyboard-layouts=us" \
  bash "$ROOT/build/ci/boot-serial.sh" "$ISO" &
python "$ROOT/build/ci/guest-run.py" --port 5557 --out "$LOG" \
  --boot-timeout 780 --cmd-timeout 300 \
  --cmd "sleep 110; uid=\$(id -u); export XDG_RUNTIME_DIR=/run/user/\$uid WAYLAND_DISPLAY=wayland-0 DISPLAY=:0 XAUTHORITY=\$(ls /run/user/\$uid/xauth_* 2>/dev/null | head -1); plasma-apply-lookandfeel --apply org.aurelia.solstice; sleep 15; systemctl --user restart plasma-plasmashell.service; sleep 35; f=\$HOME/.config/plasma-org.kde.plasma.desktop-appletsrc; echo '---panelcfg'; awk '/^\[Containments\]\[[0-9]+\]\$/{sec=\$0} /plugin=org.kde.panel/{print sec; print}' \$f; sed -n '/plugin=org.kde.panel/,+8p' \$f | head -30" \
  --cmd 'export XDG_RUNTIME_DIR=/run/user/$(id -u); journalctl --user -u plasma-plasmashell.service -n 600 2>/dev/null | grep -iE "panel|layer.?shell|no such|unknown" | tail -25; echo ---kwin; qdbus6 org.kde.KWin /KWin org.kde.KWin.supportInformation 2>/dev/null | grep -icE "panel"'
python - <<'PY'
import socket, time
try:
    s = socket.create_connection(("127.0.0.1", 5556), timeout=5)
    s.sendall(b"sendkey spc\n"); time.sleep(1); s.close(); print("WAKE_SENT")
except OSError as exc:
    print("WAKE_FAILED", exc)
PY
sleep 3
python "$ROOT/build/ci/qemu-screen.py" --port 5556 --out v18.png || true
echo DIAG18_DONE
