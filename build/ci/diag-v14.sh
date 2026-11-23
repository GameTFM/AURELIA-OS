#!/bin/bash
# Does the look-and-feel apply on this image, and do panels appear once it does?
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ISO="$ROOT/build/ci/artifact/aurelia-1.0-solstice.iso"
LOG="$ROOT/build/ci/guest-session-v14.log"
taskkill //IM qemu-system-x86_64.exe //F >/dev/null 2>&1 || true
sleep 2
APPEND="boot=casper config live-media-path=/casper quiet splash console=ttyS0,115200 username=aurelia hostname=aurelia locale=en_US.UTF-8 keyboard-layouts=us" \
  bash "$ROOT/build/ci/boot-serial.sh" "$ISO" &
python "$ROOT/build/ci/guest-run.py" --port 5557 --out "$LOG" \
  --boot-timeout 780 --cmd-timeout 240 \
  --cmd 'sleep 110; systemctl is-active sddm; echo "marker=$(test -f $HOME/.config/aurelia-solstice-applied && echo yes || echo no)"; f=$HOME/.config/plasma-org.kde.plasma.desktop-appletsrc; echo "appletsrc=$(test -f $f && echo yes || echo no)"; grep -c "org.kde.panel" "$f" 2>/dev/null; cat $HOME/.config/aurelia-lookandfeel.log 2>/dev/null | tail -6' \
  --cmd 'plasma-apply-lookandfeel --apply org.aurelia.solstice; echo "rc=$?"; sleep 30; f=$HOME/.config/plasma-org.kde.plasma.desktop-appletsrc; ls -l "$f" 2>&1; echo "panels=$(grep -c "org.kde.panel" "$f" 2>/dev/null)"' \
  --cmd 'uid=$(id -u); export XDG_RUNTIME_DIR=/run/user/$uid DISPLAY=:0 XAUTHORITY=$(ls /run/user/$uid/xauth_* 2>/dev/null | head -1); getent hosts example.com || echo DNS_FAIL; QT_QPA_PLATFORM=xcb nohup apex https://example.com >/tmp/apex.log 2>&1 & sleep 55; pgrep -a -f "[a]pex.py" | head -2; tail -4 /tmp/apex.log'
python "$ROOT/build/ci/qemu-screen.py" --port 5556 --out v14.png || true
echo DIAG14_DONE
