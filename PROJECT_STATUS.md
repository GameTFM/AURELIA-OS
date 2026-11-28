# AURELIA OS — project status

Last updated: 2026-11-28, after build 15 (published).

Build 16 is built locally (`BUILD_EXIT=0`, 2,487,599,104 bytes, SHA-256
`91dbe78902787b4deb2425f2671986b704ced1120b7ee93f9c163644126b6082`) and is
**not published**; it adds Aurelia AppBridge for Windows applications. Build 15
below is still the downloadable release. See `BUILD_STATUS.md`.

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

## Not yet verified

- Calamares installation to a disk and first boot of the installed system.
- UEFI desktop (UEFI reaches GRUB and the splash; desktop not confirmed).
- Wi-Fi, audio, suspend, external displays, physical GPUs.
- AI providers, gaming metrics, backup to real media.

Nothing in the "not yet verified" list may be reported as working.
