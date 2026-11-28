#!/bin/bash
# Boot the AURELIA ISO through its own bootloader (no -kernel handoff) with the
# serial console on a TCP socket. The image's GRUB entries already carry
# console=ttyS0,115200, so this gives the same guest shell as boot-serial.sh
# while avoiding QEMU's linuxboot option ROM, which stalls on this host.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ISO="${ISO:-$ROOT/build/ci/artifact/aurelia-1.0-solstice.iso}"
QEMU="$ROOT/toolchain/qemu/qemu-system-x86_64.exe"
SERIAL_PORT="${SERIAL_PORT:-5557}"
ACCEL="${ACCEL:-tcg,thread=multi}"
CPU="${CPU:-max}"

[ -f "$ISO" ] || { echo "Missing: $ISO" >&2; exit 1; }

w() { cygpath -m "$1" 2>/dev/null || printf '%s' "$1"; }

exec "$QEMU" \
    -name AURELIA-Serial \
    -machine pc \
    -accel "$ACCEL" \
    -cpu "$CPU" \
    -m 4096 \
    -smp 2 \
    -drive "file=$(w "$ISO"),media=cdrom,readonly=on" \
    -boot order=d,menu=off \
    -device virtio-vga \
    -display egl-headless \
    -monitor tcp:127.0.0.1:5556,server,nowait \
    -serial "tcp:127.0.0.1:${SERIAL_PORT},server=on,wait=off" \
    -netdev user,id=net0 \
    -device e1000,netdev=net0 \
    -no-reboot \
    -L "$(w "$ROOT/toolchain/qemu/share")"
