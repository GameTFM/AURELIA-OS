# Offline verification

The point of this app is that it works with the network unplugged. This is the
checklist to prove it on a real machine.

## Setup once (needs internet)

1. Install Ollama and `npm ci` if running from source.
2. `ollama pull qwen3:4b` (or choose a size for your RAM).
3. Optional: install whisper.cpp + Piper (see `VOICE.md`).

## The test sequence

| # | Step | Pass looks like |
|---|---|---|
| 0 | Press `Ctrl+Space` over another app | Overlay appears over that window and its first line names the real focused window and title |
| 1 | Install the app | Shortcut appears; first launch opens Home with the engine chip reading `No engine running` or the engine name |
| 2 | Download a local model | AI Models shows real byte progress and the model in *Installed* |
| 3 | **Disconnect Wi-Fi / unplug Ethernet** | The Offline badge stays; nothing in the app changes |
| 4 | Start the application | Window opens, no error toast |
| 5 | New conversation | Composer accepts text; model selector shows the installed model |
| 6 | Generate an answer | Tokens stream in; the message header shows tokens/second |
| 7 | Restart the app | Conversation still listed in the sidebar |
| 8 | Verify history | The full message text is there, with the same model name |
| 9 | Import a PDF | Documents lists it with page count and passage count |
| 10 | Ask about the PDF | The answer quotes content from the file; the message shows a retrieval pill |
| 11 | Voice (if installed) | Speech transcribes and the reply is spoken; both local |
| 12 | Verify no cloud API | See below |
| 13 | Desktop context accuracy | Copy an error, reopen the overlay: the chip says "clipboard · N chars" and the answer can explain the error without pasting it |
| 14 | Turn context off | Settings → Privacy → Desktop context off; reopen the overlay: no window or clipboard chips, and answers no longer mention them |

## Proving there is no cloud call

Two independent checks, both structural rather than promises:

```sh
# 1. The only HTTP client refuses non-loopback hosts (unit test)
npm test -- --test-name-pattern "loopback"
```

```text
# 2. The renderer cannot make network requests at all: the window's
#    Content-Security-Policy is connect-src 'none'.
```

With the network unplugged, steps 4–11 either work or explain precisely which
local component is missing. A cloud fallback cannot happen because no code path
exists: `src/main/engine/http.js` rejects every non-loopback URL and is the only
module that performs requests.

## What has been measured so far

- `npm test` — 13/13 passing on Windows 11 (storage, encryption, memory,
  document indexing, real PDF extraction, retrieval, tag parsing, automation
  validation, loopback guard).
- Desktop app smoke boot — window loads, database opens, zero renderer errors.
- Real PDF extraction, retrieval, encryption and the desktop-context pinning —
  covered by `npm test`.
- Overlay boot, context chips and the global shortcut — observed via the app's
  own capture (`--overlay --smoke`).
- Real model inference — measured on this machine: `qwen3:0.6b` at 51.6 tok/s in
  `scripts/verify-inference.js`, `qwen2.5:1.5b` at 29.3 tok/s in the overlay, both
  grounded in the real focused window.

Everything else in the table above must be confirmed on the target machine; a
checklist item that has not been run is not a pass.
