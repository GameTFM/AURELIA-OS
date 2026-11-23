# Known issues

Status as of build 13 (2026-11-17).

## Open

1. **Apex maps a window only through XWayland.** Fixed on build 13 and
   confirmed by screenshot (`build/ci/v13-late.png`): with a real
   `XAUTHORITY`, `DISPLAY` and `libxcb-cursor0` (now shipped), the launcher's
   xcb path produces a full browser window — menus, tabs, address bar, status
   bar. Still open: under pure Wayland with software GL no window maps, and the
   page content area was blank in that capture, so web rendering is unverified.
   A desktop-launched Apex inherits the session's `DISPLAY`/`XAUTHORITY`; probes
   that start it from a bare serial shell do not, and will fall back to Wayland.
2. **Desktop panel and dock are configured but never drawn.** Measured on build
   13 (Plasma 6.6.7, past the 6.6.6 fix for KDE bug 512005):
   - the live session did not apply the layout at all — no appletsrc, no marker;
   - `plasma-apply-lookandfeel --apply` aborts with **rc=134** from a shell
     without the session display environment, which is why it silently never
     ran;
   - inside the session environment it returns **rc=0**, writes
     `~/.config/plasma-org.kde.plasma.desktop-appletsrc` with **2 panel
     containments**, and the desktop widgets and wallpaper render;
   - the panel surfaces still do not appear, and restarting
     `plasma-plasmashell` and the documented 512005 junk-panel repair
     (`new Panel; remove()`) both leave them invisible.
   Konsole renders normally in the same VM, so this is not a capture artifact.
   `aurelia-first-login` is hardened to log the apply, retry, and only mark
   success when a panel containment exists, but the drawing defect itself is
   open. Next: read plasmashell's journal for panel/layer-shell errors.
3. **Installer path untested.** Calamares configuration is corrected and the
   payload verifier checks it, but no installation to a disk has been run and no
   installed system has been booted.
4. **UEFI desktop unconfirmed.** UEFI reaches the live GRUB entry and the splash.
5. **Wi-Fi, audio, suspend, external displays, touchpad, webcam untested.** No
   physical hardware has been used.
6. **AI needs a provider.** No key is shipped; no provider exercised end to end.
7. **Gaming Mode unproven on real hardware.** No frame numbers are claimed.
8. **No GPU acceleration in the verification VM.** `card0` only, no `renderD128`.
9. **Backup/restore against a real repository.** Self-test passes; no real
   external destination used.

## Closed

- Live session without a wired link or DNS (build 11).
- KDE Welcome Center window (build 11).
- Installer autologin, colliding login-name preset, missing branding path,
  missing `grubcfg`, live account retained on the target (build 12).
- SDDM start job deleted on every boot (build 10, root cause 7).
- World-writable systemd units (build 10).
- Empty serial log after the GRUB rewrite (build 9).
