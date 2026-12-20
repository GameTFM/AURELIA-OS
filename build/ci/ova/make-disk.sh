#!/bin/bash
# Turn the AURELIA live ISO into a self-booting disk image.
#
# usage: make-disk.sh <aurelia.iso> <out.raw> [sizeMiB]
#
# The ISO's own boot code only works from a CD-ROM (its GRUB core image looks
# for its config on the CD device), so a plain copy of the ISO onto a disk stops
# at the GRUB prompt. This builds an ordinary MBR disk instead: one ext4
# partition holding the ISO's live payload plus a GRUB core in the 1 MiB gap
# that finds the partition by its label or UUID, so it boots from any device
# and any hypervisor.
set -euo pipefail

ISO="$1"
OUT="$2"
SIZE_MB="${3:-3400}"
LABEL="AURELIA_OS"
FS_UUID="a11e1a05-7c0e-4b15-9a6e-4f0c5d2d15e0"
SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
ISO_MNT=/mnt/aurelia-iso
DISK_MNT=/mnt/aurelia-disk
GAP_BYTES=1048576

mkdir -p "$ISO_MNT" "$DISK_MNT"
mountpoint -q "$ISO_MNT" && umount "$ISO_MNT"
mount -o loop,ro "$ISO" "$ISO_MNT"
trap 'mountpoint -q "$DISK_MNT" && umount "$DISK_MNT" || true; umount "$ISO_MNT" || true' EXIT

rm -f "$OUT"
truncate -s "${SIZE_MB}M" "$OUT"

# MBR with a single Linux partition starting at 1 MiB, leaving room for GRUB.
python3 - "$OUT" "$SIZE_MB" <<'PY'
import struct, sys
path, size_mb = sys.argv[1], int(sys.argv[2])
total = size_mb * 1024 * 1024 // 512
start = 1048576 // 512
sectors = total - start
mbr = bytearray(512)
entry = struct.pack('<B3sB3sII', 0x80, b'\x00\x00\x00', 0x83, b'\x00\x00\x00', start, sectors)
mbr[446:462] = entry
mbr[510:512] = b'\x55\xaa'
with open(path, 'r+b') as f:
    f.seek(0)
    f.write(mbr)
print('partition: start=%d sectors=%d' % (start, sectors))
PY

PART_LOOP=$(losetup -f --show -o "$GAP_BYTES" "$OUT")
echo "partition loop: $PART_LOOP"
mkfs.ext4 -q -F -L "$LABEL" -U "$FS_UUID" -m 1 -d "$ISO_MNT" "$PART_LOOP"
mount "$PART_LOOP" "$DISK_MNT"

mkdir -p "$DISK_MNT/boot/grub"
cat > "$DISK_MNT/boot/grub/grub.cfg" <<'CFG'
set timeout=15
set default=0

menuentry "AURELIA OS - live" {
    linux /casper/vmlinuz-7.0.0-44-generic boot=casper live-media-path=/casper quiet splash no_timer_check username=aurelia hostname=aurelia locale=en_US.UTF-8 keyboard-layouts=us console=ttyS0,115200
    initrd /casper/initrd.img-7.0.0-44-generic
}

menuentry "AURELIA OS - live (fail-safe mode)" {
    linux /casper/vmlinuz-7.0.0-44-generic boot=casper live-media-path=/casper quiet splash no_timer_check username=aurelia hostname=aurelia locale=en_US.UTF-8 keyboard-layouts=us memtest noapic noapm nodma nomce nolapic nomodeset nosmp nosplash vga=normal console=ttyS0,115200
    initrd /casper/initrd.img-7.0.0-44-generic
}
CFG

sync
umount "$DISK_MNT"
losetup -d "$PART_LOOP"

# The MBR boot code and core image in the 1 MiB gap.
bash "$SCRIPT_DIR/fix-boot.sh" "$OUT"

echo "wrote $OUT ($(stat -c%s "$OUT") bytes)"
