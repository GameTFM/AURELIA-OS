#!/bin/bash
# Rebuild the appliance disk's GRUB boot block deterministically.
#
# usage: fix-boot.sh <disk.raw>
#
# grub-install's generated core image drops into the rescue prompt on this
# image, so the core is built here with the modules the config actually needs
# (ext2 to read the ext4 partition, part_msdos for the table, search_label and
# search_fs_uuid to locate the partition). An embedded early config finds the
# partition by its ext4 label and falls back to its filesystem UUID, so GRUB
# works whichever BIOS drive number the disk gets.
set -euo pipefail

IMG="$1"
WORK=/tmp/aurelia-boot
rm -rf "$WORK"
mkdir -p "$WORK"
CORE="$WORK/core.img"
EARLY="$WORK/early.cfg"
cp /usr/lib/grub/i386-pc/boot.img "$WORK/boot.img"

# Partition 1 start LBA from the MBR partition entry.
START_LBA=$(python3 - "$IMG" <<'PY'
import struct, sys
with open(sys.argv[1], 'rb') as f:
    mbr = f.read(512)
print(struct.unpack_from('<I', mbr, 446 + 8)[0])
PY
)
if [ "$START_LBA" -eq 0 ]; then
    echo "no partition 1 in $IMG" >&2
    exit 1
fi

PART=$(losetup -f --show -o $((START_LBA * 512)) "$IMG")
LOOP=""
trap '[ -n "$LOOP" ] && losetup -d "$LOOP" 2>/dev/null || true; losetup -d "$PART" 2>/dev/null || true' EXIT

LABEL=$(blkid -s LABEL -o value "$PART" || true)
UUID=$(blkid -s UUID -o value "$PART" || true)
if [ -z "$LABEL" ] || [ -z "$UUID" ]; then
    echo "partition at LBA $START_LBA has no ext4 label/UUID" >&2
    exit 1
fi

cat > "$EARLY" <<CFG
if search --no-floppy --label --set=root $LABEL; then
    set prefix=(\$root)/boot/grub
else
    search --no-floppy --fs-uuid --set=root $UUID
    set prefix=(\$root)/boot/grub
fi
CFG

grub-mkimage -O i386-pc -o "$CORE" -p /boot/grub -c "$EARLY" \
    biosdisk part_msdos ext2 iso9660 normal linux configfile \
    search search_fs_uuid search_label boot echo test

LOOP=$(losetup -f --show "$IMG")
/usr/lib/grub/i386-pc/grub-bios-setup -d "$WORK" -b boot.img -c core.img "$LOOP"

echo "partition 1: label=$LABEL uuid=$UUID"
echo "core size: $(stat -c%s "$CORE") bytes"
echo "installed to $IMG"
