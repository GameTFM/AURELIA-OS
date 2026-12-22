# Build status

## Current: build 18 — PASS, not published

Build 18 is build 17 with a new first-login desktop: a plain wallpaper and one
full-width bottom taskbar in the Windows arrangement (AURELIA Start button,
pinned and running icons, expanding spacer, system tray, clock with date,
Show Desktop). The large clock and calendar cards, the empty media card, the
global menu and the floating dock are no longer placed; the clock and calendar
applets stay installed.

| Field | Value |
|---|---|
| Command | `wsl -d AURELIA-BUILD -u root -- bash -lc 'cd /mnt/c/Users/karth/Downloads/AURELIA-OS && bash build/ci/final-build.sh'` |
| Result | `BUILD_EXIT=0` |
| Started | 2026-12-21T18:50:22-05:00 |
| ISO written | 2026-12-21 19:19 |
| Size | 2,509,209,600 bytes |
| SHA-256 | `2c7b21a736958e17176f58178a29e80915b49f270ae0ad9ea5212391b591b8d1` |
| Build log | `build/wsl-iso-build-18.log` |
| Post-build verifier | 27/27 PASS (`build/ci/verify-18.log`) |
| Kernel | 7.0.0-48-generic |
| Artifact | `build/ci/artifact/aurelia-1.0-build18.iso` + `.sha256` |

Booted live in QEMU WHPX: the desktop shows the wallpaper and the bottom
taskbar (`build/ci/b18-desktop.png`). The Windows launcher exe is rebuilt from
this ISO with `bash vm/launcher/build-launcher.sh`. The layout was first
tested in the build 17 guest with a fresh user config (`build/ci/win3.png`).
A full disk install was last run on build 16 with the three fixes patched in
the guest.

### Previous: build 17 — PASS, not published

Build 17 is build 16 plus the three installer fixes found during the build 16
disk test: the Calamares `slideshow` key, the `cracklib-runtime` password
dictionary and the explicit root `partitionLayout`. The rebuild also moved to
kernel 7.0.0-48-generic from the resolute archive.

| Field | Value |
|---|---|
| Command | `wsl -d AURELIA-BUILD -u root -- bash -lc 'cd /mnt/c/Users/karth/Downloads/AURELIA-OS && bash build/ci/final-build.sh'` |
| Result | `BUILD_EXIT=0` |
| Started | 2026-12-21T17:54:30-05:00 |
| ISO written | 2026-12-21 18:15 |
| Size | 2,509,209,600 bytes |
| SHA-256 | `c9f3705234872f6d2a83a568cdce3d8faba9328471862b70c7a5c6f5a79af35b` |
| Build log | `build/wsl-iso-build-17.log` |
| Payload verifier | `AURELIA payload verification OK` |
| Post-build verifier | 27/27 PASS (`build/ci/verify-17.log`) |
| Artifact | `build/ci/artifact/aurelia-1.0-build17.iso` + `.sha256` |

Checked in the live build 17 image (QEMU WHPX, 24 GiB blank disk): Calamares
starts and renders Welcome; the erase-disk queue already lists
`CreatePartitionTableJob` and `CreatePartitionJob`; the Users page shows green
checks with no password warning and the log has no `libpwquality` error
(`build/ci/w1.png`, `erase3.png`, `users4.png`). A complete install and first
boot were not repeated on build 17.

The Windows launcher `C:\Users\karth\Downloads\AURELIA-OS-VM.exe` is rebuilt
from this ISO with `bash vm/launcher/build-launcher.sh` (source in
`vm/launcher/`).

### Previous: build 16 — PASS, not published

Windows applications are in the image: Aurelia AppBridge, its Wine backend,
the EXE/MSI associations and the OOBE "Windows apps" page.

| Field | Value |
|---|---|
| Command | `wsl -d AURELIA-BUILD -u root -- bash -lc 'cd /mnt/c/Users/karth/Downloads/AURELIA-OS && bash build/ci/final-build.sh'` |
| Result | `BUILD_EXIT=0` |
| Started | 2026-11-28T12:21:51-05:00 |
| ISO written | 2026-11-28 15:52 |
| Size | 2,487,599,104 bytes |
| SHA-256 | `91dbe78902787b4deb2425f2671986b704ced1120b7ee93f9c163644126b6082` |
| Build log | `build/ci/iso-build-19.log` |
| Payload verifier | `AURELIA payload verification OK` |
| Static checks | `PASS: 301 static checks` (`distro/scripts/validate.py`) |
| Self-tests in the build | OOBE 15 screens OK, AppBridge self-test passed |
| Artifact | `/opt/aurelia/distro/live-image-amd64.hybrid.iso` + `.sha256`, re-checked with `sha256sum -c` |
| Copy for handing over | `build/ci/artifact/aurelia-1.0-build16.iso` + `.sha256` (same digest) |

### Previous: build 15 — PASS, published

| Field | Value |
|---|---|
| Command | `wsl -d AURELIA-BUILD -u root -- bash -lc 'cd /mnt/c/Users/karth/Downloads/AURELIA-OS && bash build/ci/final-build.sh'` |
| Result | `BUILD_EXIT=0` |
| Started | 2026-11-27T21:24:52-05:00 |
| ISO written | 2026-11-27 21:42 |
| Size | 2,475,753,472 bytes |
| SHA-256 | `a889ca44d0568a6054768591f77da37f8030b253c06722660c7031438822e118` |
| Build log | `build/wsl-iso-build-14.log` |
| Payload verifier | 25/25 PASS (`build/ci/verify-15.log`) |
| Live transcript | `build/ci/guest-session-v20.log`, `guest-session-v21.log`, `guest-session-v22.log`, `guest-session-v23.log` |
| Screenshots | `build/ci/v20-desktop.png`, `v21-desktop.png` (restyled desktop) |
| Artifact | `build/ci/artifact/aurelia-1.0-solstice.iso` + `.sha256` |
| Release | https://github.com/GameTFM/AURELIA-OS/releases/tag/aurelia-1.0-solstice-20261128 |

Build 15 carries the reference-style desktop and the fix for the black desktop:

1. **The live shell was being killed.** `aurelia-first-login` ran
   `plasma-apply-lookandfeel --apply org.aurelia.solstice` against the running
   session. Journal: `plasma-plasmashell.service: Main process exited,
   code=killed, status=11/SEGV`. A shell that dies during startup never writes
   `plasma-org.kde.plasma.desktop-appletsrc`, which is why every login produced
   an empty or black desktop. The helper no longer touches the running shell; it
   waits for it and records what it produced.
2. **Panels are created last.** The layout now places the wallpaper and desktop
   widgets first and the top bar and dock afterwards, so the 6.5–6.6 behaviour
   that dropped a scripted panel when desktop widgets were added in the same pass
   cannot reach them. Both panel containments are now persisted (verified: 2).
3. **Reference composition.** Transparent Playfair weekday headline with
   letterspaced caps, small-caps date, hairline rule with a rounded time pill
   (`org.aurelia.clock`), slim top bar, centred floating dock, calendar bottom
   left, now-playing bottom right.

## Open: panel surfaces

The shell saves both panel containments, but this VM's software-rendered
Wayland session composites neither of them, and it also failed to draw Plasma's
own default panel after `plasmashell` was restarted with no `appletsrc`. That
rules out the AURELIA layout as the cause and points at the session: the guest
has no GPU (`card0` only, `egl: failed to create dri2 screen`, Xwayland
"disabling glamor, falling back to sw"). Plasma 6.6 ships no X11 session
(`/usr/share/xsessions` is empty), so an X11 comparison is not available on this
image. Next measurement: `kwin_wayland`'s window list and layer-shell state for
the panel views on hardware with a real GPU driver.

## Build history

| Build | Size (bytes) | Verifier | Notable |
|---|---|---|---|
| 15 | 2,475,753,472 | 25/25 | Shell crash fixed; reference-style desktop renders; panels persisted, still not composited in the VM |
| 13 | 2,475,753,472 | 24/24 | Apex window maps under XWayland; `libxcb-cursor0` shipped; panels absent |
| 12 | 2,473,328,640 | 24/24 | Installer corrected; Apex survives but no window; panel/dock absent |
| 11 | 2,473,328,640 | 21/21 | Wired networking + DNS; no Welcome window; Apex exit 255 |
| 10 | 2,475,753,472 | 19/19 | Desktop with panel/dock; network down; Apex EGL abort |

## Build pipeline

1. `build/ci/final-build.sh` syncs the distro tree (including the clock widget,
   the layout, `plasmarc`, the look-and-feel defaults and the first-login
   helper), the validator, the NetworkManager policy, the Apex payload, the
   desktop package list and the Calamares modules into `/opt/aurelia/distro`.
2. `distro/scripts/build-iso.sh` runs `lb build` (live-build 3.0~a57) and writes
   `live-image-amd64.hybrid.iso`.
3. `build/ci/verify-iso.sh` runs 25 payload assertions against the built tree.
4. `build/ci/publish-release.sh <iso> <tag> "<name>"` splits and uploads the
   release.

## Diagnostics

`build/ci/boot-serial.sh` boots the image with the serial console on a TCP
socket; `diag-v20.sh`–`diag-v23.sh` drive it with `guest-run.py` and capture the
framebuffer through the QEMU monitor. Two properties of that plumbing matter:
the serial chardev drops output written before a client attaches (so boots use
`SERIAL_WAIT=on`), and `-kernel` boots on this host while the ISO's own GRUB does
not.

## Next: build 17

- Windows applications: the measured installs (7-Zip, Notepad++, VLC) were run
  against Wine 10.0 on the build host, not from a booted image; boot the ISO and
  repeat one install to prove the shipped Wine packaging and the AppBridge
  association path.
- CapCut 9.x installs but its editor never opens a window (see
  `KNOWN_ISSUES.md`); it is catalogued unsupported. Re-test only when a build
  under 6.0 is available or a DXVK/wine change is worth measuring.
- No GPU is available here, so preview, export, GPU modes and VKD3D are
  unverified and must stay described as such.
- Panel surfaces: compare the panel view's layer-shell state under a GPU-backed
  session; if the VM is the only failing environment, document that rather than
  changing the layout again.
- Apex page content still unverified (window maps, content area blank).
- Calamares install to disk and the installed-system boot are still untested.
