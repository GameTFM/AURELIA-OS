# Changelog

## 2026-11-17 — build 13, published live ISO, Apex window verified

- Build 13 passes and is published as
  `aurelia-1.0-solstice-20261117`, split into six 400 MiB ISO parts with ISO
  and per-part SHA-256 files and join instructions. Verifier 24/24 PASS.
- Apex now maps a real window on a GPU-less machine: the build ships
  `libxcb-cursor0` and the launcher's xcb path requires `DISPLAY`, a readable
  `XAUTHORITY` and the cursor library. Confirmed by screenshot with menus,
  tabs and address bar; page rendering inside the window is still unverified.
- Build-system fixes: `final-build.sh` syncs `apex.desktop` and its icons, and
  `sync_file` no longer strips `\r` from binary payloads (which had corrupted
  PNGs).
- `aurelia-first-login` now logs the layout apply to
  `~/.config/aurelia-lookandfeel.log`, retries once, and writes its success
  marker only when a panel containment is actually present.
- Panel/dock defect narrowed with real measurements: the live session never
  applied the layout (`plasma-apply-lookandfeel` exits 134 without the session
  environment); with the environment it succeeds and writes two panel
  containments, but the panel surfaces still are not drawn.

## 2026-11-16 — Apex rename, standalone package, VM kit

- The browser is renamed **Apex** across the payload: executable, desktop entry,
  icons, KDE default browser, look-and-feel favourites, launcher path, build sync
  list, validators and documentation. Static validation still passes 203 checks.
- Added `packaging/apex/`, which builds a real `apex_1.0.0_amd64.deb` from the
  same payload the ISO ships (verified with `dpkg-deb --info/--contents`).
- Added `vm/` with Windows and Linux/macOS QEMU runners that verify the ISO
  checksum, choose an available accelerator and can attach a disk for installer
  testing.
- Recorded that `brave-core` is not the browser's code base: it is a full
  Chromium fork that this build environment cannot compile, and Apex remains a
  Qt WebEngine application. Brave is used as a product reference only.

## 2026-11-10 — build 12 (verified)

- Payload verifier **24/24 PASS**, including the installer checks: branding on
  Calamares' search path, no installed-user autologin, live account removed from
  the target, `grubcfg` present.
- Live session: SDDM active, KWin and plasmashell running, `10.0.2.15/24` with a
  default route and working DNS, no KDE Welcome window.
- Apex: the XWayland fallback keeps the process alive (no exit 255, no Wayland
  disconnect) but **no window appears**; still not a working browser.
- Desktop: the top panel and dock are missing in both build-12 screenshots
  (~4 minutes apart). Build 10's panel-and-dock capture was much later in its
  session, so this is unresolved timing-vs-regression; confirm with a late
  capture in build 13.
- `final-build.sh` now syncs `scripts/validate.py`; without it the WSL build ran
  the previous validator and the first build 12 attempt failed on the old
  autologin assertion.
- The CI harness is now tracked in git (`.gitignore` keeps artifacts and logs
  out while allowing `build/ci/*.sh` and `*.py`).

## 2026-11-08 — build 11 (verified)

- **Live networking and DNS verified.** `ens3:ethernet:connected`, address
  `10.0.2.15/24`, default route via `10.0.2.2`, and `example.com` resolving to
  `2606:4700:10::ac42:93f3` through `systemd-resolved` on link `ens3`.
- **KDE Welcome Center gone** from the live session (`NO_WELCOME_WINDOW`;
  package absent, verifier asserts it).
- Payload verifier now 21/21 (wired policy, Welcome absence, branding and
  installer checks added).
- Apex still aborts without a render node; the launcher's software-GL exports
  did not help because Qt's Wayland EGL path needs a GBM device. Build 12 adds
  an XWayland fallback for that case; it is not yet verified.

## 2026-11-08 — installer corrections (build 12, not yet built)

- Calamares branding mirrored to `/usr/share/calamares/branding/aurelia`; the
  profile in `/etc/calamares/branding` was never on the search path.
- Installer autologin disabled and the `aurelia` login-name preset removed; it
  collided with the live account already present in the target.
- Target cleanup now deletes the live account, its NOPASSWD sudoers entry,
  autologin drop-ins, OOBE markers and the casper/live-boot packages.
- `grubcfg` added to the exec sequence; EFI boot entry renamed from `ubuntu` to
  `aurelia`.
- The static validator asserted the old autologin behaviour; it now asserts the
  opposite and checks the cleanup tokens (203 checks pass).

## 2026-11-08 — build 11 (in progress)

- Fix live wired networking. Ubuntu's
  `/usr/lib/NetworkManager/conf.d/10-globally-managed-devices.conf` sets
  `unmanaged-devices=*,except:type:wifi,...` because netplan owns Ethernet on
  server images. AURELIA ships no netplan, so NetworkManager never managed
  `ens3` and the live session had no address and no DNS. The distribution now
  ships that path with an empty list.
- Fix Apex aborting without a DRM render node. The launcher set Chromium's
  swiftshader flags but not Qt's, so Qt failed first with
  `libEGL warning: egl: failed to create dri2 screen`. It now exports
  `LIBGL_ALWAYS_SOFTWARE`, `QT_QUICK_BACKEND=software` and `QT_OPENGL=software`
  only when `/dev/dri/renderD128` is absent.
- Remove `plasma-welcome`. KDE's Welcome Center autostarted on the live desktop
  and ignored a `Hidden=true` autostart override; nothing depends on the package
  and AURELIA has its own setup experience.
- One-boot live verification harness (`build/ci/live-verify.sh`): desktop,
  NetworkManager link, DNS, stray windows and Apex in the real session.

## 2026-11-08 — build 10

- **The AURELIA desktop starts.** Root cause 7: `aurelia-recovery.service` was
  `WantedBy=multi-user.target` and declared `Conflicts=display-manager.service`.
  systemd resolves conflicts while building the transaction, before the unit's
  `ConditionKernelCommandLine` is evaluated, so every normal boot got a stop job
  for the display manager and `sddm.service/start` was deleted. The recovery GRUB
  entry now boots with `systemd.mask=sddm.service` and the service stops the
  display manager from `ExecStartPre` instead.
- Unit files were world-writable (`0777`) in the image because the payload comes
  from a Windows worktree. `0960` now normalises them to `0644`; `0990` and the
  ISO verifier fail if that regresses. A writable systemd unit is a local
  root-escalation path.
- Debug-boot harness: `systemd.log_level=debug systemd.log_target=console` with
  `-serial file:` writes the full boot transaction to `build/ci/serial.log`.
- `guest-run.py` rewritten twice: it now proves a shell by running a probe, and
  it waits for a marker on its own line so command output is not lost in the
  echoed command.
- Docs: root causes 7–9 in `distro/VERIFICATION.md`, status rows in
  `distro/TESTING.md`.

## 2026-11-08 — build 9

- Serial console restored: the regenerated GRUB config had dropped
  `console=ttyS0`, so every post-GRUB boot wrote an empty `serial.log`.
- SDDM drop-in clears the inherited `Conflicts=plymouth-quit-wait.service`.
- Payload verifier 16/16 PASS. The desktop still did not start (root cause 7 was
  not yet known).
