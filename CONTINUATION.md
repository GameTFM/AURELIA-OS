# Continuation checkpoint

Written 2026-11-17 after publishing build 13.

## Where things stand

Build 13 (`BUILD_EXIT=0`, verifier 24/24) is published as
`aurelia-1.0-solstice-20261117`. SHA-256:
`c53e313e18085b6c1c70e0828556bd5199d35f25e94529649f00b214e4243399`.

Resolved on build 13:

- **Apex maps a real window** through XWayland. The image ships
  `libxcb-cursor0`; the launcher sets `QT_QPA_PLATFORM=xcb` only when `DISPLAY`,
  a readable `XAUTHORITY` and `libxcb-cursor.so.0` are present. Verified by
  `build/ci/v13-late.png` (menus, tabs, address bar, status "Apex ready").

Still open:

- **Panel and dock are never drawn.** Measured, in order:
  1. A live session started with no appletsrc and no
     `~/.config/aurelia-solstice-applied` marker: the layout was never applied.
  2. `plasma-apply-lookandfeel --apply org.aurelia.solstice` from the serial
     shell exits **134** (no session display environment).
  3. With `XDG_RUNTIME_DIR`, `WAYLAND_DISPLAY=wayland-0`, `DISPLAY=:0` and
     `XAUTHORITY`, the same command exits **0**, writes
     `plasma-org.kde.plasma.desktop-appletsrc` and creates **2 panel
     containments**. Calendar, clock and media widgets render; wallpaper renders.
  4. The panels are still invisible, before and after
     `systemctl --user restart plasma-plasmashell.service`, and after appending
     the KDE 512005 junk-panel repair to a user-level copy of the theme.
- **Apex page content** was blank in the captured window.
- **Installer** still has never installed to a disk.

Source change already made, not yet in an ISO: `aurelia-first-login` logs to
`~/.config/aurelia-lookandfeel.log`, retries the apply once, and writes its
success marker only when a panel containment exists in the appletsrc.

## Next exact actions

1. Boot the build-13 ISO (`vm/run-vm.ps1` or `vm/run-vm.sh`) and, in the live
   session, apply the layout with the session environment (see `vm/README.md`).
2. Collect panel evidence in one batch:
   - `awk '/^\[Containments\]\[[0-9]+\]$/{sec=$0} /plugin=org.kde.panel/{print sec; print}' ~/.config/plasma-org.kde.plasma.desktop-appletsrc`
     and the following keys (`screen`, `panelVisibility`, geometry);
   - `journalctl --user -u plasma-plasmashell.service -n 600 | grep -iE 'panel|layer.?shell|error'`;
   - `qdbus6 org.kde.KWin /KWin org.kde.KWin.supportInformation | grep -i panel`.
3. Fix from that evidence, keep `distro/scripts/validate.py` green, rebuild with
   `build/ci/final-build.sh`, then `after-build-13.sh` (rename/copy for build 14)
   and publish only after the verifier passes.
4. Separately verify Apex page rendering, not just the window frame.
5. Then run Calamares against an empty virtual disk and boot the installed
   system.

## Test commands used in the guest

```bash
uid=$(id -u)
export XDG_RUNTIME_DIR=/run/user/$uid WAYLAND_DISPLAY=wayland-0
export DISPLAY=:0 XAUTHORITY=$(ls /run/user/$uid/xauth_* | head -1)
plasma-apply-lookandfeel --apply org.aurelia.solstice   # rc=0, 2 panels in config
systemctl --user restart plasma-plasmashell.service
apex https://example.com                                # xcb path, window maps
```

Note: the QEMU serial console accepts only one client per boot, so run each
evidence batch in a single `guest-run.py` invocation.
