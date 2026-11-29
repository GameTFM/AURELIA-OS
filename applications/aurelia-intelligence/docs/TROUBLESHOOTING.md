# Troubleshooting

Logs: `%APPDATA%\Aurelia Intelligence\logs\aurelia.log` (Windows) or
`~/.config/Aurelia Intelligence/logs/aurelia.log`. Settings → About opens both
the data folder and the log.

## "No local AI engine is answering"

The app could not reach Ollama, llama.cpp or LM Studio on loopback.

1. Is Ollama running? `curl http://127.0.0.1:11434/api/version`
2. Is it on a different port? Settings → AI engine → address.
3. Started Ollama but it exited? Run `ollama serve` in a terminal and read the
   error. On Windows, check the tray icon.
4. Only loopback addresses are accepted. `http://192.168.x.x:11434` is rejected
   by design.

## "The engine is running but has no models installed"

Ollama is up but empty. `ollama pull qwen3:4b`, or download from AI Models.

## Answers are extremely slow

Check the tokens/second in the message header and the model size on the Models
page. An 8B model on a 4-core laptop runs at a few tokens per second — that is
the hardware, not a bug. Options: a smaller model (3B/4B), a shorter context
window (Settings → AI engine), and closing other memory-heavy apps.

## The model loads, then the machine starts swapping

The model plus its context exceeds free RAM. Use a smaller quantisation or a
smaller model; keep `contextTokens` at 8192 or lower on 16 GB machines.

## Document import fails

- "No selectable text found in this PDF" — the PDF is a scan. OCR is not included.
- "Unsupported file type" — only PDF, DOCX, TXT, MD, CSV, JSON and source files.
- ".doc is not supported" — save as .docx or PDF.
- Very large files (> 40 MB) are refused with a message.

If embeddings fail, import still succeeds and search falls back to keyword mode;
the document row says which mode is active.

## Voice says "not installed"

whisper.cpp / Piper binaries and models are not bundled. See `VOICE.md` for the
exact folders. Use the *Open voice folder* button.

## "Database is locked" / "Vault is locked"

Your PIN lock is enabled. Enter the PIN on the lock screen. If the database is
encrypted and the PIN is lost, the data cannot be recovered — that is the design
of the encryption. Delete `vault.json` **only** to reset the lock on an
unencrypted database; it cannot decrypt an encrypted one.

## Nothing renders / blank window

Start with `npm run dev` to see DevTools. A blank window with no errors usually
means `npm run vendor` has not been run after `npm ci` (the Markdown and
highlighting modules are copied into `src/renderer/vendor`).

## Antivirus flags the installer

Electron apps are sometimes flagged when unsigned. Building your own installer
with `npm run dist` avoids a downloaded binary; code signing is not set up in this
repository.

## Reset

- Preferences: Settings → About → Reset settings.
- Conversations, memory, documents: Settings → Privacy → Delete all local data.
- Everything including the lock: close the app and remove the data folder.
