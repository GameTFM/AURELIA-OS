# AURELIA OS — project status

Last updated: 2026-11-17, after build 13 (published).

## What AURELIA is

A real, installable Linux desktop distribution: Ubuntu 26.04 LTS "Resolute"
foundation, KDE Plasma 6 on Wayland, AURELIA's own Plasma look-and-feel, SDDM
greeter, Plymouth splash, wallpapers, icons, the Apex browser, the AURELIA
setup/OOBE, migration and backup tools, recovery entries and a hybrid BIOS/UEFI
ISO built with live-build + Casper.

## Current artifact — build 13 (downloadable)

| Field | Value |
|---|---|
| ISO | `build/ci/artifact/aurelia-1.0-solstice.iso` |
| Size | 2,475,753,472 bytes |
| SHA-256 | `c53e313e18085b6c1c70e0828556bd5199d35f25e94529649f00b214e4243399` |
| Build | build 13, `BUILD_EXIT=0` |
| Payload verifier | **24/24 PASS** (`build/ci/verify-13.log`) |
| Live transcript | `build/ci/guest-session-v13.log` |
| Screenshots | `build/ci/v13-late.png`, `build/ci/v15-wake.png` |
| Build log | `build/wsl-iso-build-13.log` |
| Release | https://github.com/GameTFM/AURELIA-OS/releases/tag/aurelia-1.0-solstice-20261117 |

The release carries the ISO as six 400 MiB parts plus SHA-256 files for the ISO
and the parts, and `JOIN-THE-ISO.txt`. `vm/` boots the very same ISO locally and
verifies the sidecar hash before starting.

## Verified on build 13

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
| Panel/dock layout application | **PASS (config)** — `plasma-apply-lookandfeel` rc=0, 2 panel containments written | `build/ci/guest-session-v15.log` |
| Panel/dock visible | **FAIL** — no panel or dock drawn, before or after a shell restart | `build/ci/v15-wake.png`, `v16.png`, `v17.png` |

## Defects remaining after build 13

| Area | State | Evidence |
|---|---|---|
| Panel and dock drawn on screen | **FAIL, cause narrowed** | Live session never applied the layout (no appletsrc, no marker); the apply aborts rc=134 without the session environment. With the environment it succeeds (rc=0, two panel containments) and desktop widgets render, but panel surfaces stay invisible. A shell restart and the KDE 512005 junk-panel repair both failed to show them. |
| Apex under pure Wayland | **FAIL** | Without `DISPLAY`/`XAUTHORITY` the launcher stays on Wayland and no window maps; xcb is the working path on this image. |

## Build 14 must

1. Make the panel and dock surfaces draw. Next measurement: plasmashell's journal
   for panel/layer-shell errors after an apply, plus the panel sections of the
   appletsrc (`screen`, `panelVisibility`, geometry).
2. Confirm Apex page rendering, not just the window frame.

## Not yet verified

- Calamares installation to a disk and first boot of the installed system.
- UEFI desktop (UEFI reaches GRUB and the splash; desktop not confirmed).
- Wi-Fi, audio, suspend, external displays, physical GPUs.
- AI providers, gaming metrics, backup to real media.

Nothing in the "not yet verified" list may be reported as working.
