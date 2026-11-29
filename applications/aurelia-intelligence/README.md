# Aurelia Intelligence

**The assistant that is part of AureliaOS, not a chat site in a window.**

It knows what you are doing. Press your shortcut over any application and it can
already see the focused window, the window title, what is on your clipboard and
the state of the machine — so "fix this error" or "what am I looking at" works
without pasting anything. On request it can look at the screen with a local
vision model, and it can act on the desktop with your approval.

Everything runs on your computer. There is no account, no API key, no cloud
provider, and no code path that can reach one.

## How it behaves

| Surface | What it does |
|---|---|
| **Overlay** (`Ctrl+Space`) | Small panel over the current window: context chips, suggested actions, streaming answer. Appears where you are, stays out of the way. |
| **Tray** | Resident. Ask, open the full window, jump to models or settings, lock, quit. |
| **Desktop context** | Focused app + window title (pinned before the overlay takes focus), clipboard contents, recent files, battery, network, distro/session. |
| **Screen** | One button sends a screenshot to a local vision model. Never automatic. |
| **Actions** | Open apps, search files, create folders, move files, open settings — previewed, approved, logged. No shell. |
| **Full window** | Conversations, projects, documents, memory, voice, models, settings. |

## What it runs on

Ollama (primary), a llama.cpp `llama-server`, or LM Studio — whichever answers on
loopback. GGUF files can be imported and launched by the app. On the reference
laptop (Dell Latitude 7420, 32 GB, Iris Xe) inference is CPU-bound; the app shows
the real tokens/second of every reply.

## Install

**AureliaOS / Linux**

```sh
npm ci && npm run vendor && npm run dist:linux
sudo packaging/linux/install.sh
```

That installs the app, the menu entries, the icon, a systemd user service and an
autostart entry, so it starts with your session and waits in the tray.

**Windows**

```sh
npm ci && npm run vendor && npm run start   # development
npm run dist                                # NSIS installer in release/
```

Then install the engine once:

```sh
ollama pull qwen3:4b
```

After that, disconnect the network: the assistant still works.

**Command line**

| Flag | Effect |
|---|---|
| `--overlay` | Open straight into the hotkey panel |
| `--hidden` | Start resident in the tray only (used by the autostart entry) |
| `--ask="…"` | Open the overlay with that question already running (scripts, launchers) |
| `--smoke` | Boot, verify the renderer and database, print a report, quit |

## Verified on this machine

Measured on the reference laptop (i7-1185G7, 32 GB, no GPU, Ollama 0.40.19):

| What | Result |
|---|---|
| `npm test` | 15/15 |
| `qwen3:0.6b` via `scripts/verify-inference.js` | streamed answer, 51.6 tok/s, grounded in the focused window and clipboard |
| `qwen2.5:1.5b` in the overlay | 29.3 tok/s, named the real Discord window, quoted the clipboard error exactly |
| Packaged build | boots with 0 renderer errors, reads context, registers `Ctrl+Space` |

![Overlay answering with the real focused window](assets/screenshots/answer.png)
![Clipboard error explained without pasting it](assets/screenshots/clipboard.png)

What has *not* been verified (screen understanding, voice, Linux packaging) is
listed in [`docs/STATUS.md`](docs/STATUS.md).

## Documentation

- [`docs/STATUS.md`](docs/STATUS.md) — what was measured, and what was not
- [`docs/AURELIAOS_INTEGRATION.md`](docs/AURELIAOS_INTEGRATION.md) — how it plugs into the OS
- [`docs/DESKTOP_AWARENESS.md`](docs/DESKTOP_AWARENESS.md) — exactly what it can see, and how to turn it off
- [`docs/INSTALL.md`](docs/INSTALL.md)
- [`docs/MODELS.md`](docs/MODELS.md)
- [`docs/VOICE.md`](docs/VOICE.md)
- [`docs/OFFLINE_TESTING.md`](docs/OFFLINE_TESTING.md)
- [`docs/TROUBLESHOOTING.md`](docs/TROUBLESHOOTING.md)

## Tests

```sh
npm test
```

## Honest limits

- Desktop context is read through OS APIs that differ per session: KWin over
  D-Bus on Plasma, PowerShell on Windows, `xdotool` as a fallback. When a session
  forbids it, the overlay says "window not readable" instead of guessing.
- Screen understanding needs a vision-capable local model (for example
  `qwen2.5vl` or `llava`). Without one, the screen button reports that.
- Clipboard reading is limited to text.
- Speed is CPU-class on integrated graphics; nothing here promises otherwise.
- Voice needs whisper.cpp and Piper installed separately.

## Licence

MIT for the application code. Playfair Display is bundled under the SIL Open Font
License (`assets/fonts/OFL.txt`).
