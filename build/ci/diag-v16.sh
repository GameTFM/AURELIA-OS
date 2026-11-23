#!/bin/bash
# Apply the layout, reload the shell, then capture the screen (woken first).
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ISO="$ROOT/build/ci/artifact/aurelia-1.0-solstice.iso"
LOG="$ROOT/build/ci/guest-session-v16.log"
taskkill //IM qemu-system-x86_64.exe //F >/dev/null 2>&1 || true
sleep 2
APPEND="boot=casper config live-media-path=/casper quiet splash console=ttyS0,115200 username=aurelia hostname=aurelia locale=en_US.UTF-8 keyboard-layouts=us" \
  bash "$ROOT/build/ci/boot-serial.sh" "$ISO" &
python "$ROOT/build/ci/guest-run.py" --port 5557 --out "$LOG" \
  --boot-timeout 780 --cmd-timeout 300 \
  --cmd 'sleep 110; uid=$(id -u); export XDG_RUNTIME_DIR=/run/user/$uid WAYLAND_DISPLAY=wayland-0 DISPLAY=:0 XAUTHORITY=$(ls /run/user/$uid/xauth_* 2>/dev/null | head -1); plasma-apply-lookandfeel --apply org.aurelia.solstice; echo "apply_rc=$?"; sleep 10; systemctl --user restart plasma-plasmashell.service; echo "restart_rc=$?"; sleep 40; echo "panels=$(grep -c "org.kde.panel" $HOME/.config/plasma-org.kde.plasma.desktop-appletsrc 2>/dev/null)"; systemctl --user is-active plasma-plasmashell.service' \
  --cmd 'sleep 5; echo READY_FOR_CAPTURE'
python - <<'PY'
import socket, time
try:
    s = socket.create_connection(("127.0.0.1", 5556), timeout=5)
    s.sendall(b"sendkey spc\n"); time.sleep(1); s.close(); print("WAKE_SENT")
except OSError as exc:
    print("WAKE_FAILED", exc)
PY
sleep 3
python "$ROOT/build/ci/qemu-screen.py" --port 5556 --out v16.png || true
echo DIAG16_DONE
