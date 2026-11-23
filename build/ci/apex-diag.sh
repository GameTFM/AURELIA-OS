#!/bin/bash
# One boot that measures the two open defects on a freshly built image:
#  * Plasma version and whether the scripted panel containers exist;
#  * Apex through XWayland with DISPLAY, XAUTHORITY and libxcb-cursor0 present,
#    checked against KWin's own window list and a framebuffer screenshot.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ISO="${1:-$ROOT/build/ci/artifact/aurelia-1.0-solstice.iso}"
PREFIX="${2:-v13}"
LOG="$ROOT/build/ci/guest-session-$PREFIX.log"

APPEND="boot=casper config live-media-path=/casper quiet splash console=ttyS0,115200 username=aurelia hostname=aurelia locale=en_US.UTF-8 keyboard-layouts=us" \
    bash "$ROOT/build/ci/boot-serial.sh" "$ISO" &

python "$ROOT/build/ci/guest-run.py" --port 5557 --out "$LOG" \
    --boot-timeout 780 --cmd-timeout 240 \
    --cmd 'sleep 100; systemctl is-active sddm; plasmashell --version; kwin_wayland --version 2>/dev/null | head -1; dpkg -l libxcb-cursor0 2>/dev/null | tail -1; f=$HOME/.config/plasma-org.kde.plasma.desktop-appletsrc; echo "appletsrc=$(test -f $f && echo yes || echo no)"; grep -c "org.kde.panel" "$f" 2>/dev/null' \
    --cmd 'qdbus6 org.kde.KWin /KWin org.kde.KWin.supportInformation 2>/dev/null | sed -n "/Windows:/,/^$/p" | head -20' \
    --cmd 'uid=$(id -u); export XDG_RUNTIME_DIR=/run/user/$uid DISPLAY=:0 XAUTHORITY=$(ls /run/user/$uid/xauth_* 2>/dev/null | head -1); QT_QPA_PLATFORM=xcb nohup apex https://example.com >/tmp/apex-xcb.log 2>&1 & sleep 40; echo ---apexlog; tail -10 /tmp/apex-xcb.log; echo ---proc; pgrep -a -f "[a]pex.py" | head -2; echo ---windows; qdbus6 org.kde.KWin /KWin org.kde.KWin.supportInformation 2>/dev/null | grep -i -A6 "apex" | head -12'

python "$ROOT/build/ci/qemu-screen.py" --port 5556 --out "$PREFIX-apex.png" || true
echo "apex diagnostic complete: log=$LOG screenshot=$ROOT/build/ci/$PREFIX-apex.png"
