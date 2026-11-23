# Build status

## Current: build 13 — PASS, published

| Field | Value |
|---|---|
| Command | `wsl -d AURELIA-BUILD -u root -- bash -lc 'cd /mnt/c/Users/karth/Downloads/AURELIA-OS && bash build/ci/final-build.sh'` |
| Result | `BUILD_EXIT=0` |
| Started | 2026-11-17T16:25:54-05:00 |
| ISO written | 2026-11-17 16:49 |
| Size | 2,475,753,472 bytes |
| SHA-256 | `c53e313e18085b6c1c70e0828556bd5199d35f25e94529649f00b214e4243399` |
| Build log | `build/wsl-iso-build-13.log` |
| Payload verifier | 24/24 PASS (`build/ci/verify-13.log`) |
| Live transcript | `build/ci/guest-session-v13.log` |
| Screenshots | `build/ci/v13-late.png` (Apex window), `v15-wake.png` (desktop widgets) |
| Artifact | `build/ci/artifact/aurelia-1.0-solstice.iso` + `.sha256` |
| Release | https://github.com/GameTFM/AURELIA-OS/releases/tag/aurelia-1.0-solstice-20261117 |

Build 13 fixed two build-system defects found while building 12: `final-build.sh`
did not sync the Apex desktop entry and icons, and `sync_file` stripped `\r` from
binary files, corrupting PNGs. It also ships `libxcb-cursor0` and the launcher
fix, which is what finally let Apex map a window.

The release publishes the ISO as six 400 MiB parts (GitHub's per-asset limit)
with `aurelia-1.0-solstice.iso.sha256`, `aurelia-1.0-solstice.iso.parts.sha256`
and `JOIN-THE-ISO.txt`.

## Build history

| Build | Size (bytes) | Verifier | Notable |
|---|---|---|---|
| 13 | 2,475,753,472 | 24/24 | Apex window maps under XWayland; `libxcb-cursor0` shipped; panels still absent |
| 12 | 2,473,328,640 | 24/24 | Installer corrected; Apex survives but no window; panel/dock absent |
| 11 | 2,473,328,640 | 21/21 | Wired networking + DNS; no Welcome window; Apex exit 255 |
| 10 | 2,475,753,472 | 19/19 | Desktop with panel/dock; network down; Apex EGL abort |

## Build pipeline

1. `build/ci/final-build.sh` syncs the distro tree, the validator, the
   NetworkManager policy, the Apex payload, the desktop package list and the
   Calamares modules into `/opt/aurelia/distro`.
2. `distro/scripts/build-iso.sh` runs `lb build` (live-build 3.0~a57) and writes
   `live-image-amd64.hybrid.iso`.
3. `build/ci/after-build-13.sh` copies the ISO, writes its SHA-256, runs
   `verify-iso.sh`, then the Apex/panel diagnostic boot.
4. `build/ci/publish-release.sh <iso> <tag> "<name>"` splits and uploads the
   release (already run for build 13).

## Next: build 14

Scope is limited to the desktop layout defect:

- the look-and-feel is applied (`plasma-apply-lookandfeel --apply` returns 0 and
  writes two panel containments), but the panel views are still not drawn;
- `aurelia-first-login` now logs the apply, retries, and writes its success
  marker only when a panel containment exists in the config.

Build 14 must not regress the 24 verified payload checks, the wired/DNS path,
the absent KDE Welcome window or the Apex window.
