# Development status

Updated 2026-11-17 after build 13. This is the phase-level view; measured test
results live in `TEST_REPORT.md`, and the exact resume point is in
`CONTINUATION.md`.

## Phase position

| Phase (directive) | State | Evidence |
|---|---|---|
| 0 — Environment and initialization | **Done** | `DEVELOPMENT_ENVIRONMENT.md`, git history, CI harness |
| 1 — Architecture | **Done** | `ARCHITECTURE.md`, `DECISIONS.md`, `DESIGN_SYSTEM.md` |
| 2 — Bootable Linux foundation | **Done** | Build 12 ISO boots to a live session under BIOS |
| 3 — Hardware and system services | **Partial** | Wired networking and DNS verified; audio, display, power, Bluetooth unexercised |
| 4 — Aurelia desktop (Plasma) | **Partial** | SDDM, KWin 6.6.7 and plasmashell run; widgets and wallpaper render; the panel and dock are configured but not drawn |
| 5 — Core applications | **Present, not exercised** | Dolphin, Konsole, Kate, Discover, Gwenview, Ark, KCalc, Haruna, Kamoso, KOrganizer, Elisa, System Monitor installed |
| 6–8 — JARVIS (AI) | **Interface and provider plumbing only** | No provider key, no end-to-end inference run |
| 9 — Browser (Apex) | **Partial** | Real window maps under XWayland (`build/ci/v13-late.png`); page rendering unverified; no window under pure Wayland |
| 10 — Gaming | **Packages/services only** | GameMode/MangoHud/Gamescope wired; no measurement possible under TCG |
| 11 — Installer and migration | **Configured, not exercised** | Payload verifier passes 24/24; no disk installation run |
| 12 — Application ecosystem | **Partial** | Discover/Flatpak present; no store transaction run |
| 13 — Security and recovery | **Partial** | Recovery entries and backup self-test exist; no real restore, no encryption test |
| 14 — Visual polish | **In progress** | Solstice look-and-feel, SDDM/Plymouth/GRUB branding applied |
| 15 — Release engineering | **In progress** | Reproducible WSL build, SHA-256, verifier; no signed release |

## Active work

- **Build 13 shipped:** Apex presents a real window under XWayland, and the
  image is published as `aurelia-1.0-solstice-20261117`.
- **Open:** the panel and dock are written to the appletsrc (2 containments,
  `plasma-apply-lookandfeel` rc=0 with the session environment) but their
  surfaces are never drawn, even after a plasmashell restart or the KDE 512005
  junk-panel repair.
- Next measurement: plasmashell's journal for panel/layer-shell errors plus the
  panel config sections (`screen`, `panelVisibility`, geometry).

## Last known good

| Item | Value |
|---|---|
| Build | 13 (published) |
| ISO SHA-256 | `c53e313e18085b6c1c70e0828556bd5199d35f25e94529649f00b214e4243399` |
| Payload checks | 24/24 PASS |
| Live session | Plasma Wayland 6.6.7, wired network, DNS, no KDE Welcome |
| Apex | Window maps under XWayland; content unverified |
| Last install test | **never run** |

## Blocking defects

1. Panel and dock configured but not drawn.
2. Apex page rendering unverified; no window under pure Wayland.
3. No Calamares installation has ever been completed.

## Honest summary

A real, buildable, bootable and now downloadable distribution exists. It is not
yet a usable daily desktop: the taskbar layout does not draw, browser page
rendering is unconfirmed, and the installer has not installed anything.
