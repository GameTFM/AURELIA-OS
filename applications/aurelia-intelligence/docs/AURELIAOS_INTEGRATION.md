# AureliaOS integration

Aurelia Intelligence is AureliaOS's own assistant, kept in this repository so the
system and its assistant ship together. It is not a chat window you open: it is a
resident part of the desktop.

- It starts with the session and waits in the tray.
- `Ctrl+Space` opens a small overlay over whatever you are doing.
- The overlay already knows the focused window and clipboard, so the first thing
you type can be "fix this".
- It can look at the screen with a local vision model when you ask.
- It can act on the desktop through an allowlist, with approval.

The same source builds for Windows (the reference laptop) and for AureliaOS.

## Where it lives

```
applications/aurelia-intelligence/
├── electron/main.js              resident shell: overlay, tray, hotkey, CSP
├── src/main/
│   ├── context.js                desktop awareness (window, clipboard, machine)
│   ├── engine/                   ollama, llama.cpp/LM Studio, loopback HTTP guard
│   ├── services/                 chat, documents, memory, voice, automation,
│   │                             models, collaboration, security
│   ├── db.js                     SQLite (sql.js) with optional AES-256-GCM
│   ├── hardware.js               CPU/RAM/GPU detection and recommendations
│   └── prompts.js                modes + the action/memory tag protocol
├── src/preload/preload.js        the only bridge (explicit channel allowlist)
├── src/renderer/
│   ├── overlay.html / js/overlay.js   the Ctrl+Space surface
│   ├── index.html / js/views/         the full window
│   └── styles/                        Solstice tokens and layout
├── packaging/linux/              desktop entries, icon, systemd unit, autostart,
│                                 install/uninstall
└── tests/                        node:test backend suite
```

## Design system alignment

The UI reads AureliaOS "Solstice" values directly rather than inventing a theme:

| Token | Value | Source |
|---|---|---|
| Background | `#0a0b0f` | `Aurelia.colors` BackgroundNormal 20,21,28 |
| Text | `#f4f0e7` | ForegroundNormal 244,240,231 |
| Accent / focus | `#d6b878` | DecorationFocus 214,184,120 |
| Display face | Playfair Display | `/usr/share/fonts/truetype/aurelia/` (bundled copy in `assets/fonts/`) |
| UI face | Inter, then Segoe UI | same as the greeter |

Light mode keeps the same warm family. Motion is quiet, one transition per state
change, and `reduce motion` is honoured both from Settings and from the system
preference.

## Installing on AureliaOS

```sh
npm ci && npm run vendor && npm run dist:linux
sudo packaging/linux/install.sh
```

The installer places:

| File | Purpose |
|---|---|
| `/usr/lib/aurelia-intelligence/` | the application |
| `/usr/bin/aurelia-intelligence` | launcher (`--overlay`, `--hidden` supported) |
| `aurelia-intelligence.desktop` | menu entry, full window |
| `aurelia-intelligence-ask.desktop` | menu entry, overlay only |
| `aurelia-intelligence-autostart.desktop` | starts with the session, tray only |
| `aurelia-intelligence.service` | systemd user unit (`WantedBy=graphical-session.target`) |
| `icons/.../aurelia-intelligence.svg` | Solstice gold-ring icon |

The global shortcut is registered by the app itself (`Ctrl+Space` by default,
configurable in Settings → General → Global shortcut), so KDE's shortcut editor is
not required and the same code works on X11, Wayland and Windows.

## Optional ISO inclusion

The ISO build does not bundle Electron by default: the runtime is ~200 MB and the
project's rule is to install only what is needed. Two ways to include it:

1. **Baked in** — build the Linux app on the build host (`npm run dist:linux`
   inside a Linux environment), then run
   `bash build/ci/include-intelligence.sh` from the repository root. It copies the
   runtime into `distro/config/includes.chroot/opt/aurelia-intelligence/`, the
   launcher into `usr/bin/`, the two desktop entries, the autostart file, the
   systemd user unit and the icon. It does nothing — and the ISO build stays
   unchanged — when no Linux build exists, so a normal build never depends on it.
2. **Installed later** — keep the app out of the ISO and ship it as a package or
   an AppImage the user installs once, like the optional Windows compatibility
   components.

Either way the model is never in the ISO. The first-run experience should point at
`ollama pull`, exactly as the Home screen and AI Models page already do.

## What is already reusable

The backend is deliberately UI-independent, so an AureliaOS-native front end (Qt
or QML) could replace the renderer without touching inference:

- `EngineRegistry` — provider abstraction over Ollama/llama.cpp/LM Studio, plus the
  loopback-only HTTP client.
- `ChatService` — persistence, context assembly, summarisation, proposals.
- `MemoryService`, `DocumentService` + `retrieval` — the "local memory API" and
  "document processing API" from the design brief.
- `VoiceService` — whisper.cpp/Piper abstraction with explicit availability.
- `AutomationService` — the allowlisted, approval-gated action surface.

No Windows-only assumption is baked into those modules; only the settings-page
URIs and Start Menu discovery are Windows-specific and they degrade to
"unsupported" elsewhere.

## Roadmap hooks

- OOBE page: "Your assistant, on your machine" that offers to install Ollama and
  pull the recommended model, matching the existing optional Windows-support page.
- Ship `nomic-embed-text` reference and the recommended model in a first-run
  helper so documents work semantically out of the box.
- Replace the Electron window with a system-integrated surface (global shortcut,
  tray, KRunner runner) while keeping the same services.
