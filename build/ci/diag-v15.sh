#!/bin/bash
# Apply the look-and-feel inside the real session environment, then check panels.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ISO="$ROOT/build/ci/artifact/aurelia-1.0-solstice.iso"
LOG="$ROOT/build/ci/guest-session-v15.log"
taskkill //IM qemu-system-x86_64.exe //F >/dev/null 2>&1 || true
sleep 2
APPEND="boot=casper config live-media-path=/casper quiet splash console=ttyS0,115200 username=aurelia hostname=aurelia locale=en_US.UTF-8 keyboard-layouts=us" \
  bash "$ROOT/build/ci/boot-serial.sh" "$ISO" &
python "$ROOT/build/ci/guest-run.py" --port 5557 --out "$LOG" \
  --boot-timeout 780 --cmd-timeout 300 \
  --cmd 'sleep 110; uid=$(id -u); export XDG_RUNTIME_DIR=/run/user/$uid WAYLAND_DISPLAY=wayland-0; export DISPLAY=:0 XAUTHORITY=$(ls /run/user/$uid/xauth_* 2>/dev/null | head -1); plasma-apply-lookandfeel --apply org.aurelia.solstice; echo "rc=$?"; sleep 35; f=$HOME/.config/plasma-org.kde.plasma.desktop-appletsrc; echo "appletsrc=$(test -f $f && echo yes || echo no)"; echo "panels=$(grep -c "org.kde.panel" "$f" 2>/dev/null)"' \
  --cmd 'ps -eo cmd | grep -c "[p]lasmashell"; qdbus6 org.kde.KWin /KWin org.kde.KWin.supportInformation 2>/dev/null | grep -iE "^(Windows|  [A-Za-z].*:)" | head -20'
python "$ROOT/build/ci/qemu-screen.py" --port 5556 --out v15.png || true
echo DIAG15_DONE
