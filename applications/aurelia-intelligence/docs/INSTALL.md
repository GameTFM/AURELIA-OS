# Installing Aurelia Intelligence

Aurelia Intelligence is the application. The **model** is separate: it comes from
Ollama (or a GGUF file). Installing the app without a model is fine — it opens,
explains what is missing and does not pretend to think.

## Windows 10 / 11

### From the installer

1. Run `Aurelia Intelligence Setup 1.0.0.exe` (built with `npm run dist`).
2. It installs per user (no administrator prompt), adds Start Menu and desktop
   shortcuts, and can be uninstalled from Settings → Apps.
3. Install the engine (next section), then launch the app.

### From source

```powershell
git clone <repo>; cd AURELIA-OS/applications/aurelia-intelligence
npm ci
npm run vendor
npm start
```

Node.js 20 or newer is required for development only; the packaged app carries
its own runtime.

## AureliaOS / Linux

```sh
npm ci
npm run vendor
npm run dist:linux          # release/linux-unpacked + AppImage
sudo packaging/linux/install.sh
```

`install.sh` puts the app in `/usr/lib/aurelia-intelligence`, links
`/usr/bin/aurelia-intelligence`, installs the desktop entry and the icon. Use
`PREFIX=$HOME/.local ./install.sh` for a user-local install, or
`pkexec packaging/linux/install.sh` from a graphical session.

Remove it with `sudo packaging/linux/uninstall.sh`; your conversations and models
are left in place.

## The engine (required for any answer)

Pick one. Ollama is the simplest.

### Ollama

- Windows: `winget install Ollama.Ollama` or the installer from ollama.com
- AureliaOS/Debian: `curl -fsSL https://ollama.com/install.sh | sh`

Then download a model once:

```sh
ollama pull qwen3:4b      # ~2.6 GB, good default for 16-32 GB machines
```

Ollama listens on `http://127.0.0.1:11434`. Aurelia finds it automatically
(Settings → AI engine shows the address and a Test connection button).

### llama.cpp

Download a llama.cpp Windows/Linux release, keep `llama-server` next to the app
data (`…/models/llama/`), then in **AI Models → Local GGUF models** import a
`.gguf` file and press Launch. Aurelia starts the server on `127.0.0.1:8080` and
switches to it.

### LM Studio

Enable its local server (default `http://127.0.0.1:1234`) and load a model.
Select "LM Studio" in Settings → AI engine if automatic detection picks another
engine.

## Voice (optional)

See [`VOICE.md`](VOICE.md). Nothing else in the app depends on it.

## Where data lives

| Platform | Path |
|---|---|
| Windows | `%APPDATA%\Aurelia Intelligence` |
| Linux | `~/.config/Aurelia Intelligence` |

Inside: `aurelia.db` (SQLite), `documents/` (extracted text), `models/`,
`voice/`, `logs/aurelia.log`. Settings → About shows the exact paths and opens
the folder.

## First run

1. The Home screen reports `No engine running` until Ollama answers.
2. AI Models → download the recommended model (the app detects your RAM and GPU).
3. Settings → AI engine → choose the active model.
4. Start a chat. Disconnect the network: it keeps working.
