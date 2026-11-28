# Test report

Environment: Windows host, WSL2 `AURELIA-BUILD` (Ubuntu 26.04) for builds, QEMU
TCG (no hardware virtualisation) for live boots.

## AppBridge (Windows applications) — measured 2026-11-28

Run in WSL2 `AURELIA-BUILD` (Ubuntu 26.04) as an unprivileged user, with Wine
10.0 (`10.0~repack-12ubuntu1`, WoW64), winetricks 20250102, `xvfb-run` for a
display. **The host has no GPU and no desktop**, so nothing here measures
rendering performance, hardware decoding or an interactive install.

| Test | Result | Evidence |
|---|---|---|
| PE reader: headers, imports, version resource | PASS — `7z.exe` x86/windows-gui, imports `advapi32…user32`; `npp.exe` product name "Notepad++" | direct `pe.parse()` run |
| Profile match from the installer's product name | PASS — `npp.exe` resolves to `notepadpp` (`/S`, no DXVK) | `detect.assess()` |
| 7-Zip 24.08 install + launch | PASS — 29.3 s, `7zFM.exe` found, desktop entry written, process stays alive | `apps/7zip/logs/install.log` |
| Notepad++ 8.9.9.1 install + launch | PASS — 30.4 s, `notepad++.exe` found, desktop entry with `Categories=Development;`, PID alive | `apps/notepadpp/logs/install.log` |
| VLC 3.0.21 (official win32 offline) install + launch | PASS — 61.4 s, `Program Files (x86)/VideoLAN/VLC/vlc.exe`, PID alive | `apps/vlc/logs/install.log` |
| VLC wrong/other 44.9 MB build | **FAIL, reported honestly** — installer exits 0 without writing files; AppBridge records `install-failed`, no bogus executable | `apps/vlc/logs/install.log` |
| DXVK through winetricks | PASS after fixing a missing `wineserver` on `PATH` — dxvk 3.2 installed into a test prefix | `install_dxvk()` run |
| CapCut 9.6.0.4097 install | PASS — 54.7 s installer, 1.8 GB in `%LOCALAPPDATA%\CapCut\Apps\9.6.0.4097` | `apps/capcut/logs/install.log` |
| CapCut 9.6.0.4097 launch | **FAIL** — launcher and editor start Electron, EffectSDK and MMKV, then exit with no editor window | `/tmp/capcut-run2.log` (226 lines) |

CapCut import, timeline, preview, audio, export, GPU, effects and fonts were **not
tested**: the editor never reached a usable window. Discord and VS Code were not
exercised in this round. No claim is made that any of these applications is
"fully working".

## Build 15 — measured 2026-11-28

| Test | Result | Evidence |
|---|---|---|
| Clean ISO build | PASS (`BUILD_EXIT=0`) | `build/wsl-iso-build-14.log` |
| ISO size / hash | 2,475,753,472 bytes, `a889ca44…` | `build/ci/artifact/*.sha256` |
| Payload verifier | PASS 25/25 | `build/ci/verify-15.log` |
| Live boot to a shell | PASS | `build/ci/guest-session-v20.log` |
| Session survives login | **PASS** — no `plasmashell` SIGSEGV after the look-and-feel apply was removed | `guest-session-v22.log` |
| Desktop renders | PASS — wallpaper, weekday headline, date, time pill, calendar, now-playing | `build/ci/v20-desktop.png` |
| Panel containments persisted | PASS — 2, written by the shell alone | `guest-session-v20.log` |
| Panel/dock visible | **FAIL** — no panel surface composited; Plasma's own default panel also stayed invisible after a shell restart with no appletsrc | `v20-desktop.png`, `v21-desktop.png`, `guest-session-v21.log` |
| X11 comparison | **NOT AVAILABLE** — Plasma 6.6 ships no X11 session (`/usr/share/xsessions` empty) | `guest-session-v23.log` |
| ISO published | PASS — `RELEASE_DONE aurelia-1.0-solstice-20261128` | `build/ci/publish-15.log` |

## Build 13 — measured 2026-11-17

| Test | Result | Evidence |
|---|---|---|
| Clean ISO build | PASS (`BUILD_EXIT=0`) | `build/wsl-iso-build-13.log` |
| ISO size / hash | 2,475,753,472 bytes, `c53e313e…` | `build/ci/artifact/*.sha256` |
| Payload verifier | PASS 24/24 | `build/ci/verify-13.log` |
| `libxcb-cursor0` shipped | PASS (`0.1.6-1`) | `build/ci/guest-session-v13.log` |
| KWin / Plasma | PASS (`kwin` 6.6.7) | same |
| Apex under XWayland | **PASS** — window maps, full browser chrome | `build/ci/v13-late.png`, `guest-session-v13.log` |
| Apex page content | **UNVERIFIED** — content area blank | same |
| Layout apply with session env | PASS — rc=0, appletsrc written, 2 panel containments | `build/ci/guest-session-v15.log` |
| Layout apply from bare shell | **FAIL** — `plasma-apply-lookandfeel` rc=134 | `build/ci/guest-session-v14.log` |
| Panel/dock visible | **FAIL** — absent after apply and after shell restart; 512005 junk-panel repair ineffective | `v15-wake.png`, `v16.png`, `v17.png` |
| Desktop widgets / wallpaper | PASS — calendar, clock, media card render | `build/ci/v15-wake.png` |
| DNS | PASS (`getent hosts example.com`) | `guest-session-v14.log` |
| ISO published | PASS — `RELEASE_DONE aurelia-1.0-solstice-20261117` | `build/ci/publish-13.log` |

## Build 12 — measured 2026-11-10

| Test | Result | Evidence |
|---|---|---|
| Clean ISO build | PASS (`BUILD_EXIT=0`) | `build/wsl-iso-build-12.log` |
| ISO size / hash | 2,473,328,640 bytes, `0988eaaa…` | `build/ci/artifact/*.sha256` |
| Payload verifier | PASS 24/24 | `build/ci/verify-12.log` |
| Installer branding path | PASS | verifier |
| Installer autologin disabled | PASS | verifier |
| Installer removes live account | PASS | verifier |
| Installer generates target GRUB config | PASS (`grubcfg`) | verifier |
| SDDM / Plasma Wayland | PASS (`kwin_wayland` 1199, `plasmashell` 1302) | `build/ci/guest-session-v12.log` |
| Wired IPv4 / route | PASS (`10.0.2.15/24`, via `10.0.2.2`) | same |
| DNS | PASS (`getent hosts example.com`) | same |
| KDE Welcome window | PASS — absent | screenshots |
| Apex process | PASS — survives 45 s, no Wayland disconnect | same |
| Apex window | **FAIL** — no window in either screenshot | `v12-screen.png`, `v12-late.png` |
| Desktop panel / dock | **UNRESOLVED** — absent in both captures ~4 min apart; build 10's were captured much later, so timing is not excluded | same |

## Diagnostics — 2026-11-15 (build 12 image, no rebuild)

| Test | Result | Evidence |
|---|---|---|
| Control: ordinary KDE window renders | **PASS** — Konsole window visible | `build/ci/v12-diag4.png` |
| Apex, Wayland + software GL | Process alive, Qt builds menus, **no window** | `build/ci/v12-diag3.png`, `v12-diag3.log` |
| Apex, XWayland | **Aborts**: `could not connect to display :0`; xcb plugin needs `libxcb-cursor0` | `build/ci/v12-diag2.log` |
| Panel count via D-Bus | **Not available** — Plasma 6.6 has no `PlasmaShell.evaluateScript` | `build/ci/v12-diag3.log` |
| Applets config during session | **Absent** (`~/.config/plasma-org.kde.plasma.desktop-appletsrc`) | `v12-diag2.log`, `v12-diag4.log` |

## Build 11

| Test | Result |
|---|---|
| Clean ISO build | PASS, 2,473,328,640 bytes, `7456f31f…` |
| Payload verifier | PASS 21/21 |
| Networking / DNS | PASS |
| KDE Welcome window | PASS — absent |
| Apex | FAIL — exit 255, Wayland connection broke |

## Build 10

| Test | Result |
|---|---|
| Clean ISO build | PASS, 2,475,753,472 bytes, `351c8949…` |
| Payload verifier | PASS 19/19 |
| SDDM + Plasma desktop (panel, dock, calendar) | PASS, `live10-screen.png` |
| Wired link / DNS | FAIL (`ens3 DOWN`, `DNS_FAIL`) |
| Apex | FAIL (EGL abort) |

## Not run

Calamares install to a disk, installed-system boot, UEFI desktop, Wi-Fi, audio,
suspend, external displays, AI providers, gaming frame metrics, backup to real
media. These are unverified and must not be reported as working.
