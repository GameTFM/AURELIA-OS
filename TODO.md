# TODO

Ordered by what blocks a usable release. Nothing is marked done without a log or
screenshot.

## Done

- [x] Build 11: wired device connected with an IPv4 address and working DNS
      (`ens3:ethernet:connected`, `10.0.2.15`, `example.com` resolved).
- [x] Build 11: no KDE Welcome window on the live desktop.
- [x] Installer: branding on Calamares' search path, no installed-user autologin,
      live account and casper packages removed from the target, `grubcfg` and
      AURELIA EFI entry configured (source-validated, 203 checks).
- [x] Build 16 disk install (BIOS, 24 GiB virtual disk, guest patched with the
      `slideshow`, `cracklib-runtime` and `partitionLayout` source fixes):
      Calamares finished all 30 jobs; all pages from Welcome to "All done."
      rendered (`build/ci/w1.png`, `erase3.png`, `users4.png`, `install4.png`).
- [x] Installed system booted from the disk alone: GRUB theme menu, Plymouth
      splash, then the AURELIA Setup wizard (`build/ci/grub.png`, `boot1.png`,
      `boot6.png`). Disk check in WSL: account `aureliau` in `sudo`, no live
      `aurelia` account, no casper packages, `/etc/casper.conf` and installer
      launcher removed, `fstab` and `grub.cfg` use the root UUID.

## Now

- [ ] Build 12: confirm the payload verifier passes the new installer checks and
      the live session still boots to Plasma with networking.
- [ ] Build 12: verify whether Apex's XWayland fallback starts and loads a page
      without a render node. If it still fails, capture the full Qt log with
      `QT_LOGGING_RULES=qt.qpa.*=true` and reconsider the renderer path.

## Next

- [x] Rebuild the ISO with the three installer fixes: build 17
      (`build/ci/artifact/aurelia-1.0-build17.iso`, 27/27 verifier checks). In
      the live image Calamares starts, erase disk queues the partition job and
      the password dictionary warning is gone.
- [x] Build 18: first-login desktop is a plain wallpaper with one full-width
      bottom taskbar (`build/ci/artifact/aurelia-1.0-build18.iso`, 27/27
      verifier checks, `build/ci/b18-desktop.png`). Clock/calendar cards,
      empty media card, global menu and floating dock are no longer placed.
- [ ] Repeat the full disk install and installed-system boot on build 18.
- [ ] UEFI install under OVMF (the disk test was BIOS only).
- [ ] UEFI desktop under OVMF with a persistent variable store.
- [ ] Verify the AURELIA setup/OOBE flow as the first installed login: the
      wizard appears at first boot (step 01 of 15, `build/ci/boot6.png`), but
      the steps were not completed.
- [ ] Verify Software (Discover) installs and removes a real package.
- [ ] Verify migration import and a restic backup/restore to real media.

## Later

- [ ] Physical hardware pass: Wi-Fi, Bluetooth, audio, webcam, touchpad, battery,
      suspend/resume, external display.
- [ ] Gaming: real Steam/Proton title with MangoHud measurements.
- [ ] AI: provider configured, streaming, cancellation, history, sharing prompt.
- [ ] Security review: firewall, app sandboxing, disk encryption, update signing.
