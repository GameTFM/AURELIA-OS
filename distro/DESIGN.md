# AURELIA Solstice — visual system

The three reference images are compositional targets, not assets to copy. The
result is an original AURELIA scene and layout built from KDE Plasma surfaces.

## Palette

| Token | Hex | Use |
|---|---|---|
| Midnight | `#090A0E` | Desktop, greeter, installer, boot |
| Champagne Gold | `#D6B878` | Accent, active state, small rules |
| Ivory | `#F4F0E7` | Primary type |
| Graphite | `#202127` | Cards and lifted surfaces |
| Warm Gray | `#85838A` | Muted type, metadata |
| Deep Ridge | `#10131D` | Wallpaper mountain layers |
| Pine | `#030509` | Foreground silhouettes |

The light wallpaper is the Ivory variant, not a second default theme: the
AURELIA global theme is intentionally midnight-first.

## Typography

- **Playfair Display** — large clock, weekday, calendar day. Editorial serif
  contrast against the technical UI. Bundled under OFL 1.1.
- **Inter** — panel, menu, card labels, dates, SDDM controls. Installed from
  Ubuntu's `fonts-inter`.
- Very wide tracking is used only for small all-caps labels (`SOLSTICE`,
  `CALENDAR`); the clock has restrained tracking so it remains readable.

## Composition mapping

| Element | AURELIA implementation |
|---|---|
| Plain wallpaper desktop | Original layered 4K mountain scene with pines, stars and a low gold sun |
| Bottom taskbar | One full-width, opaque bottom Plasma panel, ~4.4% of screen height, `fill`, not floating |
| Start button | AURELIA hexagon mark opens Kickoff in grid mode with real pinned applications and power/session controls |
| Pinned and running apps | Icon Tasks with pinned real desktop files; running windows get indicators |
| System tray | Stock KDE system tray (volume, brightness, network, battery, clipboard, hidden items) |
| Clock | Stock KDE digital clock: time above date; 12/24-hour and date format follow the locale |
| Show Desktop | Stock KDE Show Desktop strip at the right edge |
| Installer/sign-in/boot consistency | AURELIA SDDM greeter, Calamares branding, GRUB theme and 4K backgrounds |

The layout places no desktop widgets, so the first-login desktop looks like a
standard Windows taskbar desktop: wallpaper, one bar, no large cards. The
custom clock and calendar applets and the KDE media controller, notes, weather
and system monitor widgets stay installed for the widget explorer. Nothing is
fabricated: every placed applet is a real Plasma widget.

## Geometry

The layout script uses the screen geometry and round percentages:

| Surface | Geometry |
|---|---|
| Taskbar | bottom, 100% width, `fill`, opaque, not floating, height max(40 px, 4.4% of screen height) |

At 1920×1080 the taskbar is 48 px tall; at 1280×800 it is 40 px. The width
comes from `screenGeometry(0)` with a 1920×1080 fallback.

## Surfaces and interactions

- **Start button**: Kickoff favorites and all applications; real power and
  session actions.
- **Pinned applications**: Dolphin, Konsole, Kate, Gwenview, Apex, Discover,
  System Settings and System Monitor; each is a real desktop file.
- **Clock**: real local time and date from Plasma's digital clock; the format
  follows the locale.
- **System tray**: real hardware and status applets.
- **Installed but not placed**: `org.aurelia.clock`, `org.aurelia.calendar` and
  KDE's media controller, notes, weather and system monitor widgets.
- **Installer**: live-only launcher; removed from the installed root.
- **First login**: the look-and-feel package, including this layout, is applied
  when a new user's Plasma session starts.

## What is deliberately not done

- No copy of Windows assets, icons, fonts or wallpaper; only the taskbar
  arrangement is familiar.
- No fake data in clock, calendar, notes, media, network, battery or system
  status.
- No custom window manager, compositor or display server: KWin Wayland and
  Plasma are the actual desktop.
- No third-party global theme dependency; the color scheme, layout, applets,
  greeter and artwork are shipped in this tree.
