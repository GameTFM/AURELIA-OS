# AURELIA in a virtual machine

A VM is the safest way to try AURELIA before touching a disk. The runners here
boot the **same hybrid ISO** that the build produces, verify its SHA-256, and
use the BIOS/virtio-vga configuration that has actually been tested.

## Windows launcher exe (AURELIA-OS-VM.exe)

For a one-click start on Windows, `vm/launcher/Launcher.cs` builds
`AURELIA-OS-VM.exe`. The exe shows a small window with the found ISO and QEMU,
a **Start AURELIA OS** button and a **Stop the virtual machine** button. Nothing
is installed and Windows is not changed; the live session signs in as `aurelia`.

Rebuild the exe after a new ISO (Git Bash on Windows):

```bash
bash vm/launcher/build-launcher.sh
bash vm/launcher/build-launcher.sh path/to/aurelia.iso path/to/AURELIA-OS-VM.exe
```

- The ISO defaults to the newest `build/ci/artifact/aurelia-1.0-build*.iso`; the
  exe defaults to `../AURELIA-OS-VM.exe` (next to the repository).
- The script reads `casper/vmlinuz-*` and `casper/initrd.img-*` from the ISO
  through the `AURELIA-BUILD` WSL distribution (`WSL_DISTRO` overrides it),
  compiles the C# source with the .NET Framework `csc.exe` (`CSC` overrides it)
  and embeds both files in the exe. On first start the exe unpacks them to
  `%LOCALAPPDATA%\AURELIA-OS-VM\boot`.
- The exe boots those files with QEMU `-kernel`/`-initrd` and attaches the ISO
  as a CD-ROM, because the ISO's own GRUB menu hangs on this host; the direct
  kernel boot reaches the live desktop.
- It looks for the ISO in `AURELIA-OS\build\ci\artifact` (build 17 first, then
  build 16, then the published ISOs) and for QEMU in `AURELIA-OS\toolchain\qemu`
  or `qemu\` beside the exe. `AURELIA-OS-VM.exe --check report.txt` writes a
  readiness report without opening a window.

## Requirements

| Item | Value |
|---|---|
| QEMU | 8.0 or newer; the repository bundles QEMU 11.1 in `toolchain/qemu` |
| RAM | 4 GB for the guest (8 GB host recommended) |
| Disk | none for a live session; 20 GB free for an install test |
| ISO | 2.4 GB, `aurelia-1.0-solstice.iso` |
| Acceleration | KVM on Linux, WHPX on Windows if enabled, otherwise TCG |

## Get the ISO

Build it locally:

```bash
cd distro && sudo scripts/install-build-deps.sh && sudo scripts/build-iso.sh
```

or use a published release asset. Keep the `.sha256` file beside the ISO; both
runners verify it and refuse to start on a mismatch.

## Run it

Windows (PowerShell):

```powershell
.\vm\run-vm.ps1
.\vm\run-vm.ps1 -Iso D:\images\aurelia-1.0-solstice.iso -MemoryMB 6144
.\vm\run-vm.ps1 -DiskGB 24          # attach an empty 24 GB disk for the installer
```

Linux/macOS:

```bash
./vm/run-vm.sh
./vm/run-vm.sh /images/aurelia-1.0-solstice.iso
DISK_GB=24 ./vm/run-vm.sh            # empty virtio disk for an install test
DISPLAY_BACKEND=sdl ./vm/run-vm.sh   # if the GTK window backend is unavailable
```

Close the window to power off. The live session's changes are discarded.

## What to expect

- GRUB, then the AURELIA Plymouth splash, then SDDM on the live image.
- The live session signs in automatically as `aurelia`; the installed system is
  meant to run the setup/OOBE instead.
- Calamares is on the live desktop for installation.
- With `-DiskGB`/`DISK_GB`, Calamares can install to the attached empty disk;
  the ISO itself is never modified.
- The image you are booting is build 13, SHA-256
  `c53e313e18085b6c1c70e0828556bd5199d35f25e94529649f00b214e4243399`; both
  runners refuse to start if the ISO beside the sidecar does not match.

## Test the current fixes inside the guest

The live session does not reliably apply the AURELIA layout on its own, so the
panel and dock do not appear by default. Open Konsole (or switch to a TTY) and
run:

```bash
uid=$(id -u)
export XDG_RUNTIME_DIR=/run/user/$uid WAYLAND_DISPLAY=wayland-0
plasma-apply-lookandfeel --apply org.aurelia.solstice
```

This returns 0 and writes two panel containments to
`~/.config/plasma-org.kde.plasma.desktop-appletsrc`. Restarting the shell
(`systemctl --user restart plasma-plasmashell`) keeps the panels configured but
they are still not drawn — that is the open defect, documented in
`../KNOWN_ISSUES.md`.

Apex now presents a real window, but only through XWayland. From Konsole in the
live session (which carries `DISPLAY` and `XAUTHORITY`):

```bash
apex https://example.com
```

The launcher selects `QT_QPA_PLATFORM=xcb` when `DISPLAY`, a readable
`XAUTHORITY` and `libxcb-cursor.so.0` are all present. If the window does not
appear, check `/tmp/apex.log` or run it with those variables set explicitly.

## Known limitations in a VM

These are measured, not hypothetical:

- **No GPU acceleration.** The VM exposes `virtio-vga` without a DRM render
  node, so Plasma and Qt use software rendering.
- **Apex maps its window only through XWayland** (`QT_QPA_PLATFORM=xcb` with a
  valid `XAUTHORITY`). Under pure Wayland with software GL the process runs but
  no window maps. Page rendering inside that window is not verified.
- **The top panel and dock do not appear** even after the layout is applied and
  the shell restarted; the desktop widgets and wallpaper render normally.
- **UEFI desktop is unverified.** The ISO's UEFI path reaches GRUB and the
  splash; the graphical session has only been confirmed under BIOS.

If your host exposes a real GPU to the guest, results will differ; report what
you observe rather than assuming the VM's software path is representative.
