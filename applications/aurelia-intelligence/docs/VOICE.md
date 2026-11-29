# Voice

Speech recognition uses **whisper.cpp**; speech output uses **Piper**. Both are
local binaries with local model files. No audio is uploaded, and recordings are
deleted after transcription.

The app captures 16 kHz mono PCM in the renderer (via WebAudio), encodes a WAV in
memory, and hands it to the whisper process. That is why no ffmpeg is required.

## Install whisper.cpp (speech → text)

1. Download a whisper.cpp release for your platform (the Windows builds include
   `whisper-cli.exe`; older releases call it `main.exe` — both are detected).
2. Put `whisper-cli.exe` in `<app data>/voice/whisper/`.
3. Put a model there too, for example `ggml-base.en.bin` (~140 MB) or
   `ggml-small.en.bin` (~470 MB, more accurate, slower).
4. Voice → Refresh. The recognition card turns green.

Environment override: `AURELIA_WHISPER=/path/to/whisper-cli`.

Accuracy scales with the model. `base.en` is the practical default on a laptop.

## Install Piper (text → speech)

1. Download the Piper Windows release; put `piper.exe` in `<app data>/voice/piper/`.
2. Download an `.onnx` voice (for example `en_US-amy-medium.onnx`) plus its
   `.onnx.json` into the same folder.
3. Voice → Refresh, then pick a voice in Settings → Voice (or leave empty to use
   the first one found).

Environment override: `AURELIA_PIPER=/path/to/piper`.

Speaking rate is passed to Piper as `--length_scale` (inverse of speed), clamped
to a sane range.

## Using it

- **Voice page**: click the orb, speak, click again. The transcript appears; press
  *Ask Aurelia* to send it to a voice-mode conversation and hear the reply.
- **Chat composer**: the microphone button does push-to-talk into the text box.
- **Auto-speak**: Settings → Voice plays every answer.
- **Wake word**: experimental. While the Voice page is open, Aurelia records short
  windows, transcribes them locally and looks for the phrase. It is CPU-heavy and
  off by default.

## If a card says "Not installed"

That is the truthful state: the binary or model was not found. The card lists the
exact folder to use and what it looked for. Aurelia never substitutes a cloud
speech service.
