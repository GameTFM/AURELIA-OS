# AURELIA OS 1.0 “Solstice”

**Repository:** [GameTFM/AURELIA-OS](https://github.com/GameTFM/AURELIA-OS)

AURELIA OS is an original **Ubuntu 26.04 LTS-based desktop distribution** with
KDE Plasma 6.6 on Wayland, a clean desktop with one full-width Windows-style
taskbar, and a branded SDDM/Calamares/GRUB path. It uses
APT and Flatpak, GRUB, the Ubuntu Linux kernel, and live-build/Casper.

The earlier bespoke AURELIA kernel and software desktop are preserved as the
legacy research track. They are not the base of the current distribution.

> **Status: the Ubuntu/KDE image builds in CI and boots to the live Plasma
> desktop under BIOS QEMU; UEFI reaches GRUB and the graphical boot splash.**
> The 2.4 GB hybrid ISO is produced by the `ubuntu:26.04` GitHub Actions
> workflow. Calamares is configured but a complete disk installation and
> installed-system boot have not been exercised yet. Read
> [`distro/VERIFICATION.md`](distro/VERIFICATION.md) for the exact evidence and
> open gaps before calling this a finished release.

## Download

| What | Download |
|---|---|
| **AureliaOS 1.0 “Solstice” — VM / live image** (build 15, 2.4 GB in six parts) | [Release `aurelia-1.0-solstice-20261128`](https://github.com/GameTFM/AURELIA-OS/releases/tag/aurelia-1.0-solstice-20261128) |
| **AureliaOS 1.0 “Solstice” — one-click VM appliance** (`.ova`, build 15, 2.4 GB in two parts) | [Release `aurelia-1.0-solstice-appliance`](https://github.com/GameTFM/AURELIA-OS/releases/tag/aurelia-1.0-solstice-appliance) |
| **Aurelia Intelligence — official Windows app** (`.exe`, 145 MB, unsigned) | [Aurelia-Intelligence-Setup-1.0.0.exe](https://github.com/GameTFM/AURELIA-OS/releases/download/aurelia-intelligence-1.0.0/Aurelia-Intelligence-Setup-1.0.0.exe) |

The image is the same one `vm/` boots: download the six `aurelia-1.0-solstice.iso.part-*`
files, join them, verify the SHA-256 and then run it in QEMU or write it to USB —
see [Get the image](#get-the-image). The appliance puts that same live payload on
a **bootable disk** inside an `.ova`: join its two parts, import the result and
start it — nothing has to be attached afterwards. It carries the ISO's own
kernel, initrd and `filesystem.squashfs` on an ext4 partition with GRUB in the
master boot record, next to a blank 20 GiB disk for the installer. A plain copy
of the ISO onto a virtual disk was tried first and stops at the GRUB prompt,
because that boot block only works from a CD-ROM. The appliance was boot-tested
to the desktop under QEMU/BIOS. The `.exe` is the assistant only, for
Windows 10/11 x64, and needs a local model host such as Ollama; it is unsigned,
so SmartScreen warns on first run. Every release ships its own `*.sha256`.

## Stack

| Component | Choice |
|---|---|
| Base | Ubuntu 26.04 LTS `resolute`, amd64 |
| Desktop | KDE Plasma 6.6.x |
| Session | Wayland (`plasma.desktop`); SDDM greeter uses Xorg |
| Packages | APT + Flatpak/Flathub |
| Bootloader | GRUB 2 (BIOS/UEFI packages, `shim-signed`) |
| Installer | Calamares 3.3.14 with `unpackfsc` |
| Browser | Apex 1.0, a PyQt6 interface on Qt WebEngine |
| First login | AURELIA Setup, 17 resumable OOBE screens |
| Kernel | Ubuntu `linux-image-generic` |
| Tooling | C++, Python, Bash, QML/JavaScript |
| ISO builder | live-build with Casper |
| Assistant | Aurelia Intelligence: local models, desktop-aware `Ctrl+Space` overlay, tray-resident |

## Latest verified build

Build 15 (`a889ca44d0568a6054768591f77da37f8030b253c06722660c7031438822e118`,
2,475,753,472 bytes) has a verified 25/25 payload, boots to the AURELIA Plasma
6.6.7 session with wired networking and DNS, and shows no KDE Welcome window.
The desktop now comes up with the reference-style weekday headline, calendar
card and now-playing corner (`build/ci/v20-desktop.png`); the installer
configuration is checked, but no disk installation has been run.

Build 18 (2,509,209,600 bytes, SHA-256
`2c7b21a736958e17176f58178a29e80915b49f270ae0ad9ea5212391b591b8d1`) is the
newest local image: the three installer fixes plus the new plain desktop with
one full-width bottom taskbar (`build/ci/b18-desktop.png`). It is not published.

Apex now presents a real browser window on a machine without a DRM render node:
the image ships `libxcb-cursor0`, and the launcher takes the XWayland path when
`DISPLAY`, a readable `XAUTHORITY` and the cursor library are all present
(screenshot: `build/ci/v13-late.png`). Page rendering inside that window is not
verified yet.

Build 15 also fixes the crash that used to leave the session empty: applying the
look-and-feel to a running Plasma 6.6 shell killed `plasmashell` with SIGSEGV
before it saved its layout. The shell now builds the layout itself and persists
both panel containments. The panel *surfaces* still do not appear in the
GPU-less verification VM — Plasma's own default panel does not draw there
either, and Plasma 6.6 ships no X11 session to compare — so panel visibility is
unverified rather than claimed. See `PROJECT_STATUS.md` and `KNOWN_ISSUES.md`.

## Get the image

The Ubuntu/KDE ISO is published as a split GitHub release:
[AURELIA OS 1.0 “Solstice”, build 15](https://github.com/GameTFM/AURELIA-OS/releases/tag/aurelia-1.0-solstice-20261128).
Download all six `aurelia-1.0-solstice.iso.part-*` files plus
`aurelia-1.0-solstice.iso.sha256`, `aurelia-1.0-solstice.iso.parts.sha256` and
`JOIN-THE-ISO.txt`, join the parts, then verify the result before writing it to
USB:

```bash
cat aurelia-1.0-solstice.iso.part-* > aurelia-1.0-solstice.iso
sha256sum -c aurelia-1.0-solstice.iso.sha256
```

The verified SHA-256 is
`a889ca44d0568a6054768591f77da37f8030b253c06722660c7031438822e118`
(2,475,753,472 bytes), which is the value in the release's
`aurelia-1.0-solstice.iso.sha256`. Prefer testing in a VM first — `vm/` boots exactly this
image and checks its hash. The Windows downloader stages an existing local
build, or fetches an ISO from a URL you supply while verifying its SHA-256. It
will not silently fall back to the legacy demo.

```powershell
.\download-aurelia.cmd
.\download-aurelia.cmd -Url <published-iso-url> -Sha256 <sha256>
.\download-aurelia.cmd -Legacy
```

The third form copies the 5.5 MB legacy custom-kernel image from `build/` and
is explicitly labelled as the legacy demo, not the Ubuntu/KDE release.

## Try it in a virtual machine

`vm/` contains a real QEMU runner for Windows and Linux/macOS. It verifies the
ISO's SHA-256, picks an available accelerator (KVM, WHPX or TCG) and boots the
same BIOS configuration that has been tested. Pass `-DiskGB`/`DISK_GB` to attach
an empty disk and exercise the installer without touching your own storage.

```powershell
.\vm\run-vm.ps1
.\vm\run-vm.ps1 -DiskGB 24
```

```bash
./vm/run-vm.sh
DISK_GB=24 ./vm/run-vm.sh
```

See [`vm/README.md`](vm/README.md) for requirements and the limitations that
apply inside a VM (software rendering, the two open defects above).

## Apex browser package

Apex ships inside the ISO, and can also be built as a normal Debian package for
Ubuntu 26.04:

```bash
bash packaging/apex/build-deb.sh
sudo apt install ./build/ci/artifact/apex_1.0.0_amd64.deb
```

It is a real Qt WebEngine application, not a Brave build: `brave-core` is a full
Chromium fork that this environment cannot compile, so Brave informs the product
model (blocking and privacy defaults) rather than the code. See
[`packaging/apex/README.md`](packaging/apex/README.md).

> Apex presents a window through XWayland (`QT_QPA_PLATFORM=xcb` with a valid
> `XAUTHORITY` and `libxcb-cursor0`); under pure Wayland with software GL no
> window maps, and page rendering is unverified. Do not treat the package as a
> finished browser yet; see `KNOWN_ISSUES.md`.

## Windows installer (Legacy Alpha)

The verified legacy AURELIA kernel is available as a per-user Windows VM
installer:

[AURELIA-Setup.exe](https://github.com/GameTFM/AURELIA-OS/releases/download/v1.0.0-legacy-alpha/AURELIA-Setup.exe)

It installs to `%LOCALAPPDATA%\AURELIA OS`, includes QEMU 11.1 and the 5.5 MB
kernel ISO, creates desktop and Start Menu shortcuts, and launches a real
AURELIA desktop in a virtual machine. It is unsigned and is **not** the
Ubuntu/KDE release. There is no bare-metal installation yet.

## Build

The image profile only builds on Ubuntu 26.04:

```bash
cd distro
sudo scripts/install-build-deps.sh
sudo scripts/build-iso.sh
```

Expected artifacts:

```text
distro/live-image-amd64.hybrid.iso
distro/live-image-amd64.hybrid.iso.sha256
distro/build/live-build.log
```

The current Windows host cannot run this build. The GitHub Actions workflow at
[`.github/workflows/aurelia-iso.yml`](.github/workflows/aurelia-iso.yml) builds
inside an `ubuntu:26.04` container and uploads the ISO, checksum and build log.
Several runs have completed; the latest artifact is the one described in
[`distro/VERIFICATION.md`](distro/VERIFICATION.md).

Static validation:

```bash
cd distro
python3 scripts/validate.py
```

## Desktop

- **Wallpaper** — original 3840×2160 Solstice mountains with framing pines and a
  low champagne sun, plus an ivory variant.
- **Taskbar** — one full-width bottom Plasma panel, like a Windows taskbar:
  AURELIA Start button (Kickoff, grid mode with pinned apps), pinned and
  running application icons (Icon Tasks), expanding spacer, system tray,
  digital clock with time and date, and a Show Desktop strip.
- **Desktop** — plain wallpaper, no desktop widgets. The custom
  `org.aurelia.clock` and `org.aurelia.calendar` applets and the KDE media
  controller, notes, weather and system monitor widgets stay installed and can
  be added from the widget explorer.
- **Apex** — an original tabbed browser with a new-tab page, search,
  bookmarks, history, downloads, private windows, settings, real permission
  prompts and a tracker deny-list, built on Qt WebEngine.
- **First login** — installed systems open the 17-screen AURELIA OOBE;
  the live ISO skips it and uses Calamares instead.
- **Windows migration** — scan a mounted Windows install or a supported backup,
  choose files, review app compatibility, import Apex bookmarks/history, and
  optionally store an exported password CSV in an encrypted vault. The source
  is mounted read-only and Windows executables are never treated as installed.
- **Backup & Restore** — restic-backed encrypted incremental snapshots to local,
  network and restic/rclone repositories, with verification, scheduling,
  selective restore and Windows File History import.
- **Boot and recovery** — branded GRUB and Plymouth script themes, first-boot
  detection through a scoped systemd service, Safe Mode / Recovery GRUB entries,
  a real text recovery console and a pre-update configuration archive.
- **Start menu** — Kickoff in grid mode with real pinned apps and native
  power/session actions.
- **Dock** — floating, centered, fit-content Plasma panel with Icon Tasks.
- **Instance branding** — AURELIA SDDM greeter, Calamares installer, GRUB theme
  and first-login global theme application.
- **Installer** — Calamares with `unpackfsc`, GRUB, SDDM, initramfs refresh and
  live-cleanup steps.

The image is deliberately lean. It does not preinstall an office suite, KDE
Connect, Filelight, a GTK theme bridge, an update notifier or build-only ISO
tools. Plasma Discover is the single APT/Flatpak software center; no Snap
package or Snap backend is requested, and optional apps can be installed from
there.

The Start menu is standard Kickoff, not a bespoke replacement. Weather is the
real KDE Weather widget and remains empty until configured; there is no stock
Reminders widget, so the release does not invent one. Battery, volume, Wi-Fi,
Bluetooth and quick settings come from the Plasma system tray. See
[`distro/DESIGN.md`](distro/DESIGN.md) for the visual mapping and
[`distro/README.md`](distro/README.md) for limitations.

## Repository layout

```text
windows-installer/  per-user Windows VM installer for the legacy kernel
distro/        current distribution: live-build, Plasma theme/applets,
               SDDM, Calamares, GRUB, Flatpak, artwork, docs and tests
kernel/        legacy AURELIA freestanding kernel and its desktop/apps
bootloader/    legacy Limine configuration
scripts/       legacy kernel build and QEMU drivers
tools/         legacy image/font/account/QEMU tooling
assets/        legacy kernel assets
documentation/ legacy kernel status, limitations and milestone evidence
build/         legacy kernel build output (ignored)
```

## Legacy AURELIA kernel

The custom higher-half kernel, Limine BIOS ISO, software compositor, window
manager and fifteen in-kernel applications remain in the repository as a
separate research track. It still builds:

```bash
python scripts/build.py
python scripts/run.py
```

The legacy demo login is `aurelia` / `solstice`; it is unrelated to the
installed Ubuntu user's password. The legacy documents — including its ring-3
test, paging work and BIOS-only limitations — are in
[`documentation/STATUS.md`](documentation/STATUS.md),
[`documentation/LIMITATIONS.md`](documentation/LIMITATIONS.md) and
[`documentation/MILESTONE-REPORT.md`](documentation/MILESTONE-REPORT.md).

## Design identity

Midnight `#090A0E` · Champagne Gold `#D6B878` · Ivory `#F4F0E7` · Graphite
`#202127` · Warm Gray `#85838A`. The artwork, AURELIA mark, theme and applets are
original work, not copies of Windows assets. Ubuntu, KDE, Calamares and Breeze
remain the property of their upstream projects; AURELIA is not affiliated with
them.
