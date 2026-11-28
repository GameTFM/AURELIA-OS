# Continuation checkpoint

Written 2026-11-28 after publishing build 15.

## Where things stand

Build 15 (`BUILD_EXIT=0`, verifier **25/25**) is published as
`aurelia-1.0-solstice-20261128`. SHA-256:
`a889ca44d0568a6054768591f77da37f8030b253c06722660c7031438822e118`.
ISO size: 2,475,753,472 bytes.

Resolved on build 15:

- **The black desktop.** `aurelia-first-login` used to run
  `plasma-apply-lookandfeel --apply` against the live session. Journal from the
  build-15 test boot: `plasma-plasmashell.service: Main process exited,
  code=killed, status=11/SEGV`, then a restart loop. A shell that dies during
  startup never writes `plasma-org.kde.plasma.desktop-appletsrc`, so every
  session came up empty. The helper no longer touches a running shell; it waits
  for it and records `appletsrc`/panel counts in
  `~/.config/aurelia-lookandfeel.log`.
- **Panel creation order.** The layout places wallpaper and desktop widgets
  first and the top bar and dock last, which keeps the panels clear of the
  6.5–6.6 loss of a scripted panel when desktop widgets are added in the same
  pass. Both containments now persist (`build/ci/guest-session-v20.log`).
- **Reference-style desktop.** Playfair weekday headline with letterspaced
  caps, small-caps date, hairline rule with a rounded time pill, slim top bar,
  centred floating dock, calendar bottom left, now-playing bottom right
  (`build/ci/v20-desktop.png`).

Still open:

- **Panel surfaces are not composited in the verification VM.** The config is
  right and the shell survives; the VM has no GPU (`card0` only, `egl: failed to
  create dri2 screen`) and Plasma 6.6 has no X11 session to compare. A restarted
  shell with no appletsrc failed to draw Plasma's own default panel as well, so
  this is the session, not the layout. Measure the panel view's layer-shell state
  on hardware with a DRM render node before changing the layout again.
- **Apex page content** inside the verified window is still unverified.
- **Calamares install to disk** and the installed-system boot are untested.
- **UEFI desktop**, Wi-Fi, audio, suspend, external displays, webcams, AI
  providers, gaming metrics and backup to real media are all unverified.

## How to rebuild and verify

```bash
# build (WSL, as root; the distribution is already root)
wsl -d AURELIA-BUILD -u root -- bash -lc \
  'cd /mnt/c/Users/karth/Downloads/AURELIA-OS && bash build/ci/final-build.sh'

# 25 payload assertions against the built tree
wsl -d AURELIA-BUILD -u root -- bash -lc \
  'cd /opt/aurelia/distro && bash /mnt/c/Users/karth/Downloads/AURELIA-OS/build/ci/verify-iso.sh'

# boot it, report the helper result and screenshot the desktop
KERNEL=.../build/ci/new-boot/vmlinuz-7.0.0-44-generic \
INITRD=.../build/ci/new-boot/initrd.img-7.0.0-44-generic \
  bash build/ci/diag-v20.sh

# publish (splits into 400 MiB parts, then uploads)
bash build/ci/publish-release.sh build/ci/artifact/aurelia-1.0-solstice.iso \
  <tag> "<release name>"
```

Two facts about the serial harness that cost hours to learn: the TCP serial
chardev discards everything written before a client attaches (boot with
`SERIAL_WAIT=on` and attach first), and `-kernel` boots on this host while the
ISO's own GRUB entry stalls at a blank blue GRUB screen.
