#!/bin/bash
# Boot AURELIA's kernel with the serial console on a TCP socket instead of a
# file, so the live guest can be driven and inspected from the host. Used for
# interactive diagnosis of the live session (SDDM, networking, NOVAIR).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ISO="${ISO:-$ROOT/build/ci/artifact/aurelia-1.0-solstice.iso}"
KERNEL="${KERNEL:-$ROOT/build/ci/new-boot/vmlinuz-7.0.0-43-generic}"
INITRD="${INITRD:-$ROOT/build/ci/new-boot/initrd.img-7.0.0-43-generic}"
QEMU="$ROOT/toolchain/qemu/qemu-system-x86_64.exe"
SERIAL_PORT="${SERIAL_PORT:-5557}"
# TCG boots this image in 8-10 minutes; WHPX (when the host exposes it) boots
# in about a minute, which is the difference between one diagnostic per hour
# and one per few minutes.
ACCEL="${ACCEL:-tcg,thread=multi}"
CPU="${CPU:-max}"
DISPLAY_OPT="${DISPLAY_OPT:--display egl-headless}"
SMP="${SMP:-2}"
# wait=on holds the guest until the client connects, so no boot output is lost.
SERIAL_WAIT="${SERIAL_WAIT:-off}"
APPEND="${APPEND:-boot=casper config live-media-path=/casper quiet splash console=ttyS0,115200 systemd.show_status=1 username=aurelia hostname=aurelia locale=en_US.UTF-8 keyboard-layouts=us}"

for f in "$ISO" "$KERNEL" "$INITRD"; do
    [ -f "$f" ] || { echo "Missing: $f" >&2; exit 1; }
done

w() { cygpath -m "$1" 2>/dev/null || printf '%s' "$1"; }

exec "$QEMU" \
    -name AURELIA-Serial \
    -machine pc \
    -accel "$ACCEL" \
    -cpu "$CPU" \
    -m 4096 \
    -smp "$SMP" \
    -kernel "$(w "$KERNEL")" \
    -initrd "$(w "$INITRD")" \
    -append "$APPEND" \
    -drive "file=$(w "$ISO"),media=cdrom,readonly=on" \
    -device virtio-vga \
    $DISPLAY_OPT \
    -monitor tcp:127.0.0.1:5556,server,nowait \
    -serial "tcp:127.0.0.1:${SERIAL_PORT},server=on,wait=${SERIAL_WAIT}" \
    -netdev user,id=net0 \
    -device e1000,netdev=net0 \
    -no-reboot \
    -L "$(w "$ROOT/toolchain/qemu/share")"
