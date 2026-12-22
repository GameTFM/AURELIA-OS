# AURELIA OS — project status

Last updated: 2026-12-21, after the build 18 rebuild.

Build 18 is built locally (`BUILD_EXIT=0`, 2,509,209,600 bytes, SHA-256
`2c7b21a736958e17176f58178a29e80915b49f270ae0ad9ea5212391b591b8d1`, 27/27
verifier checks) and is **not published**. Its first-login desktop is a plain
wallpaper with one full-width bottom taskbar: AURELIA Start button, pinned and
running icons, system tray, clock with date and Show Desktop. The large clock
and calendar cards, the empty media card, the global menu and the floating
dock are no longer placed. The build 18 live image boots to that desktop
(`build/ci/b18-desktop.png`). The full install test was not repeated on build
17 or build 18. Build 15 below is still the downloadable release. See
`BUILD_STATUS.md`.

Build 17 (`BUILD_EXIT=0`, 2,509,209,600 bytes, SHA-256
`c9f3705234872f6d2a83a568cdce3d8faba9328471862b70c7a5c6f5a79af35b`) adds the
three installer fixes to build 16: the Calamares `slideshow` key, the
`cracklib-runtime` password dictionary and the explicit root `partitionLayout`.
In its live image Calamares starts, erase disk queues `CreatePartitionJob` and
the password warning is gone.

Build 16 (`BUILD_EXIT=0`, 2,487,599,104 bytes, SHA-256
`91dbe78902787b4deb2425f2671986b704ced1120b7ee93f9c163644126b6082`) adds
Aurelia AppBridge for Windows applications.

## What AURELIA is

A real, installable Linux desktop distribution: Ubuntu 26.04 LTS "Resolute"
foundation, KDE Plasma 6 on Wayland, AURELIA's own Plasma look-and-feel, SDDM
greeter, Plymouth splash, wallpapers, icons, the Apex browser, the AURELIA
setup/OOBE, migration and backup tools, recovery entries and a hybrid BIOS/UEFI
ISO built with live-build + Casper.

## Current artifact — build 15 (downloadable)

| Field | Value |
|---|---|
| ISO | `build/ci/artifact/aurelia-1.0-solstice.iso` |
| Size | 2,475,753,472 bytes |
| SHA-256 | `a889ca44d0568a6054768591f77da37f8030b253c06722660c7031438822e118` |
| Build | build 15, `BUILD_EXIT=0` |
| Payload verifier | **25/25 PASS** (`build/ci/verify-15.log`) |
| Live transcript | `build/ci/guest-session-v20.log`, `v21`, `v22`, `v23` |
| Screenshots | `build/ci/v20-desktop.png`, `v21-desktop.png` |
| Build log | `build/wsl-iso-build-14.log` |
| Release | https://github.com/GameTFM/AURELIA-OS/releases/tag/aurelia-1.0-solstice-20261128 |

The release carries the ISO as six 400 MiB parts plus SHA-256 files for the ISO
and the parts, and `JOIN-THE-ISO.txt`. `vm/` boots the very same ISO locally and
verifies the sidecar hash before starting.

## Verified on build 15

| Area | State | Evidence |
|---|---|---|
| Clean ISO build in WSL | PASS | `BUILD_EXIT=0`, 2.47 GB image |
| Payload assertions | PASS 24/24 | `build/ci/verify-12.log` |
| Installer branding on Calamares' search path | PASS | verifier + `0990` |
| Installer does not autologin the installed user | PASS | verifier |
| Installer removes the live account from the target | PASS | verifier |
| Calamares sequence writes the target GRUB config | PASS (`grubcfg`) | verifier |
| SDDM + Plasma Wayland | PASS | `sddm` active, `kwin_wayland` 1199, `plasmashell` 1302 |
| Wired networking | PASS | `10.0.2.15/24`, default via `10.0.2.2` |
| DNS | PASS | `getent hosts example.com` succeeded |
| KDE Welcome window | PASS — absent | transcript + screenshots |
| Apex window (XWayland) | **PASS** — full browser window with menus, tabs, address bar | `build/ci/v13-late.png` |
| Apex page content | **UNVERIFIED** — content area blank in that capture | same |
| Panel/dock layout application | **PASS (config)** — both panel containments persisted by the shell alone, no helper interference | `build/ci/guest-session-v20.log` |
| Panel/dock visible | **FAIL** — surfaces still not composited in this VM; Plasma's own default panel does not draw either | `build/ci/v20-desktop.png`, `v21-desktop.png`, `guest-session-v21.log` |
| Shell crash on login | **FIXED** — the look-and-feel is no longer applied to the running shell | `guest-session-v22.log` (no SIGSEGV), `v20-desktop.png` renders |
| Reference-style desktop | **PASS** — weekday headline, date, time pill, calendar, now-playing render | `build/ci/v20-desktop.png` |

## Defects remaining after build 15

| Area | State | Evidence |
|---|---|---|
| Panel and dock drawn on screen | **FAIL, environment-level** | The shell persists 2 panel containments by itself. In this GPU-less Wayland VM no panel surface is composited, and after `plasmashell` was restarted with no appletsrc Plasma's own single default panel did not draw either, so the AURELIA layout is not the cause. `card0` only, `egl: failed to create dri2 screen`, Xwayland falls back to software. Plasma 6.6 ships no X11 session to compare against. |
| Apex under pure Wayland | **FAIL** | Without `DISPLAY`/`XAUTHORITY` the launcher stays on Wayland and no window maps; xcb is the working path on this image. |

## Build 16 must

1. Measure the panel view's layer-shell state under a GPU-backed session; if only
   the VM fails, document that instead of changing the layout again.
2. Confirm Apex page rendering, not just the window frame.

## Installer disk test — build 16 (2026-12-21)

Run on the build 16 ISO in QEMU (TCG, BIOS, 4 GB RAM, 24 GiB virtual disk),
with three source fixes applied by hand in the live guest because the ISO was
not rebuilt: the `slideshow` key, the explicit root `partitionLayout` and the
`cracklib-runtime` package. The package could not be added to the ISO, so the
password dictionary warning stayed in this run.

| Check | Result | Evidence |
|---|---|---|
| Calamares pages, Welcome to Finish | **PASS** — Welcome, Location, Keyboard, Partitions, Users, Summary, Install, Finish | `build/ci/w1.png`, `erase3.png`, `users4.png`, `install4.png` |
| Partition created on erase disk | **PASS** — `/dev/sda1` 24575 MiB ext4, mounted on the target | session log jobs 4–7 |
| Unpack filesystems | **PASS** — `unsquashfs` finished in about 4 minutes on a raw disk | session log job 10 |
| Target cleanup | **PASS** — `userdel -r aurelia`, casper packages purged, live SDDM drop-in and installer launcher removed | session log jobs 16, 27 |
| Bootloader | **PASS** — `grub-install --target=i386-pc /dev/sda`, `grub-mkconfig -o /boot/grub/grub.cfg` | session log job 29 |
| All jobs finished | **PASS** — 30 of 30; Finish page shows "All done." | `build/ci/install4.png` |
| Installed system boots from disk alone | **PASS** — GRUB theme menu, Plymouth splash, then AURELIA Setup wizard (01 / 15) | `build/ci/grub.png`, `boot1.png`, `boot6.png` |
| Installed root contents (read-only mount in WSL) | **PASS** — user `aureliau` (uid 1000) in `sudo`, hashed password, no `aurelia` account, no casper/live packages, no `/etc/casper.conf`, `fstab` and `grub.cfg` use UUID `1594d6c3-…` | `build/ci/wsl-check.tmp.sh` |
| First-boot setup wizard completed | **NOT RUN** — wizard shown, steps not taken | `build/ci/boot6.png` |
| UEFI install | **NOT RUN** — BIOS only | — |

## Not yet verified

- A full disk install and installed-system boot on the rebuilt build 18 ISO
  (Calamares start, the partition queue and the password check were verified
  on build 17), and any UEFI install.
- Completing the AURELIA Setup wizard on the installed system.
- UEFI desktop (UEFI reaches GRUB and the splash; desktop not confirmed).
- Wi-Fi, audio, suspend, external displays, physical GPUs.
- AI providers, gaming metrics, backup to real media.

Nothing in the "not yet verified" list may be reported as working.
