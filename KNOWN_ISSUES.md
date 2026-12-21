# Known issues

Status as of build 17 (2026-12-21).

## Open

1. **Apex maps a window only through XWayland.** Fixed on build 13 and
   confirmed by screenshot (`build/ci/v13-late.png`): with a real
   `XAUTHORITY`, `DISPLAY` and `libxcb-cursor0` (now shipped), the launcher's
   xcb path produces a full browser window — menus, tabs, address bar, status
   bar. Still open: under pure Wayland with software GL no window maps, and the
   page content area was blank in that capture, so web rendering is unverified.
   A desktop-launched Apex inherits the session's `DISPLAY`/`XAUTHORITY`; probes
   that start it from a bare serial shell do not, and will fall back to Wayland.
2. **Desktop panel and dock are configured but not drawn in the VM.** Measured
   on build 15 (Plasma 6.6.7):
   - the crash that used to empty the desktop is fixed — applying the
     look-and-feel to the running shell caused `plasmashell` to die with
     `status=11/SEGV` before it saved any layout, and that apply is gone;
   - the shell now writes `~/.config/plasma-org.kde.plasma.desktop-appletsrc`
     itself, with **2 panel containments** (top bar + dock) and their applets;
   - no panel surface is composited. After stopping the shell and restarting it
     with no appletsrc, Plasma's **own default panel** also failed to draw, so
     the AURELIA layout is not the cause.
   The VM has no GPU (`card0` only, `egl: failed to create dri2 screen`, Xwayland
   "disabling glamor, falling back to sw") and Plasma 6.6 ships no X11 session
   (`/usr/share/xsessions` is empty), so there is no accelerated or X11 session
   to compare against. Next measurement: the panel view's layer-shell state on a
   machine with a DRM render node.
3. **A complete install and first boot was not repeated on build 17.**
   Build 17 ships the three installer fixes (Calamares stays open, erase disk
   queues `CreatePartitionJob`, the Users page has no password-dictionary
   warning), but the full 30-job install and installed-system boot were only
   run on build 16 with those three fixes patched in the guest. Repeat the disk
   test on build 17.
4. **UEFI desktop unconfirmed.** UEFI reaches the live GRUB entry and the splash.
5. **Wi-Fi, audio, suspend, external displays, touchpad, webcam untested.** No
   physical hardware has been used.
6. **AI needs a provider.** No key is shipped; no provider exercised end to end.
7. **Gaming Mode unproven on real hardware.** No frame numbers are claimed.
8. **No GPU acceleration in the verification VM.** `card0` only, no `renderD128`.
9. **Backup/restore against a real repository.** Self-test passes; no real
   external destination used.
10. **CapCut cannot be used.** The offline installer for 9.6.0.4097 completes
    (1.8 GB, per-user under `%LOCALAPPDATA%\CapCut`), but the editor starts its
    Electron shell and effect SDK, then exits without a window. Version
    3.9.0.1459 was usable with workarounds; current releases are not.
11. **No GPU in the AppBridge test host.** Windows applications could only be
    installed and started headless; preview, playback, hardware decoding and
    frame rates on Windows applications are unmeasured.
12. **UEFI install untested.** The disk test used BIOS (SeaBIOS) only.
13. **Installed-system first-boot setup not completed.** The installed system
    boots GRUB, the splash and the AURELIA Setup wizard (step 01 of 15), but
    the setup steps and the first login were not taken to the end.
14. **Interactive installers need a desktop.** An installer without a known
    silent switch waits for input; headless runs wait until the 40-minute
    installer timeout. AppBridge logs the command line before starting it so a
    hung install is identifiable.

## Closed

- Installer path untested (build 16, 2026-12-21): Calamares completed all 30
  jobs on a 24 GiB virtual disk and the installed system booted from the disk
  alone to the AURELIA Setup wizard. BIOS only, and only with the three source
  fixes applied in the guest; see `distro/VERIFICATION.md`.
- Live session without a wired link or DNS (build 11).
- KDE Welcome Center window (build 11).
- Installer autologin, colliding login-name preset, missing branding path,
  missing `grubcfg`, live account retained on the target (build 12).
- SDDM start job deleted on every boot (build 10, root cause 7).
- World-writable systemd units (build 10).
- Empty serial log after the GRUB rewrite (build 9).
