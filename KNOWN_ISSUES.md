# Known issues

Status as of build 18 (2026-12-21).

## Open

1. **Apex maps a window only through XWayland.** Fixed on build 13 and
   confirmed by screenshot (`build/ci/v13-late.png`): with a real
   `XAUTHORITY`, `DISPLAY` and `libxcb-cursor0` (now shipped), the launcher's
   xcb path produces a full browser window — menus, tabs, address bar, status
   bar. Still open: under pure Wayland with software GL no window maps, and the
   page content area was blank in that capture, so web rendering is unverified.
   A desktop-launched Apex inherits the session's `DISPLAY`/`XAUTHORITY`; probes
   that start it from a bare serial shell do not, and will fall back to Wayland.
2. **Desktop panels did not draw in the VM on build 15; drawn since build 17.**
   On build 15 (Plasma 6.6.7, TCG) the shell wrote its appletsrc with 2 panel
   containments but no panel surface was composited, and Plasma's own default
   panel also failed to draw. Build 17 and build 18 boot to a drawn desktop
   (launcher test on build 17; `build/ci/b18-desktop.png` on build 18). Whether
   the change comes from the newer image or from running under WHPX instead of
   TCG was not isolated. A machine with a DRM render node was not tested.
3. **A complete install and first boot was not repeated on build 18.**
   Build 17 and build 18 ship the three installer fixes (verified on build 17:
   Calamares stays open, erase disk queues `CreatePartitionJob`, the Users page
   has no password-dictionary warning), but the full 30-job install and
   installed-system boot were only run on build 16 with those three fixes
   patched in the guest. Repeat the disk test on build 18.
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
