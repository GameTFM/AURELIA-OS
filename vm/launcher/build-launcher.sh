#!/usr/bin/env bash
# Build AURELIA-OS-VM.exe, the AURELIA OS virtual machine launcher for Windows.
#
# Usage (Git Bash on Windows):
#   bash vm/launcher/build-launcher.sh [ISO] [OUTPUT.exe]
#
#   ISO         defaults to the newest build/ci/artifact/aurelia-1.0-build*.iso
#   OUTPUT.exe  defaults to ../AURELIA-OS-VM.exe (next to the repository)
#
# The script extracts casper/vmlinuz-* and casper/initrd.img-* from the ISO
# through the AURELIA-BUILD WSL distribution (override with WSL_DISTRO), then
# compiles vm/launcher/Launcher.cs with the .NET Framework csc.exe (override
# with CSC) and embeds the two boot files as AureliaPayload.vmlinuz and
# AureliaPayload.initrd. Run it again after every new ISO.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SRC="$ROOT/vm/launcher/Launcher.cs"
ISO="${1:-}"
OUT="${2:-$ROOT/../AURELIA-OS-VM.exe}"
WSL_DISTRO="${WSL_DISTRO:-AURELIA-BUILD}"
CSC="${CSC:-/c/Windows/Microsoft.NET/Framework64/v4.0.30319/csc.exe}"

if [ -z "$ISO" ]; then
    ISO="$(ls -1 "$ROOT"/build/ci/artifact/aurelia-1.0-build*.iso 2>/dev/null | sort -V | tail -1 || true)"
fi
if [ -z "$ISO" ] || [ ! -f "$ISO" ]; then
    echo "ISO not found. Pass the ISO path as the first argument." >&2
    exit 1
fi
ISO="$(cd "$(dirname "$ISO")" && pwd)/$(basename "$ISO")"
if [ ! -x "$CSC" ]; then
    echo "csc.exe not found at $CSC (set CSC=/path/to/csc.exe)." >&2
    exit 1
fi

win() { cygpath -w "$1"; }
wslpath_of() {
    local p drive rest
    p="$(cygpath -m "$1")"
    drive="$(printf '%s' "${p%%:*}" | tr 'A-Z' 'a-z')"
    rest="${p#*:/}"
    printf '/mnt/%s/%s' "$drive" "$rest"
}

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
mkdir -p "$WORK/boot"

echo "ISO:    $ISO"
echo "Output: $OUT"

# 1. Read the boot kernel and boot disk out of the ISO inside WSL.
WISO="$(wslpath_of "$ISO")"
WBOOT="$(wslpath_of "$WORK/boot")"
WE_SCRIPT="$WORK/extract-boot.sh"
cat > "$WE_SCRIPT" <<EOF
#!/bin/bash
set -e
ISO="$WISO"
OUT="$WBOOT"
M=/mnt/iso-aurelia-launcher
mkdir -p "\$M"
umount "\$M" 2>/dev/null || true
mount -o loop,ro "\$ISO" "\$M"
K=\$(ls "\$M"/casper/vmlinuz-* 2>/dev/null | head -1)
I=\$(ls "\$M"/casper/initrd.img-* 2>/dev/null | head -1)
if [ -z "\$K" ] || [ -z "\$I" ]; then
    echo "The ISO has no casper/vmlinuz-* or casper/initrd.img-*: \$ISO" >&2
    umount "\$M" || true
    exit 1
fi
cp "\$K" "\$OUT/vmlinuz"
cp "\$I" "\$OUT/initrd"
umount "\$M"
ls -l "\$OUT/vmlinuz" "\$OUT/initrd"
EOF
MSYS2_ARG_CONV_EXCL='*' MSYS_NO_PATHCONV=1 \
    wsl.exe -d "$WSL_DISTRO" -u root -- bash "$(wslpath_of "$WE_SCRIPT")"

# 2. Compile the launcher with the two boot files embedded.
mkdir -p "$(dirname "$OUT")"
"$CSC" -nologo -target:winexe -platform:anycpu -optimize+ \
    -out:"$(win "$OUT")" \
    -r:System.Windows.Forms.dll -r:System.Drawing.dll \
    -resource:"$(win "$WORK/boot/vmlinuz")",AureliaPayload.vmlinuz \
    -resource:"$(win "$WORK/boot/initrd")",AureliaPayload.initrd \
    "$(win "$SRC")"
echo "Built:  $OUT ($(stat -c %s "$OUT" 2>/dev/null || wc -c < "$OUT") bytes)"
sha256sum "$OUT" 2>/dev/null | cut -d' ' -f1 || true

# 3. Readiness report from the new exe (does not open a window).
CHECK="$WORK/check.txt"
if "$OUT" --check "$(win "$CHECK")" && [ -s "$CHECK" ]; then
    cat "$CHECK"
else
    echo "Warning: the exe could not find a ready ISO/QEMU from its location:" >&2
    cat "$CHECK" 2>/dev/null || true
fi
