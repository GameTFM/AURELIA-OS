# Models

Aurelia Intelligence has no model of its own. It runs whichever local model you
install, and it tells you what will actually fit on your machine.

## What the app measures

At startup it reads the CPU model and thread count, total and free memory, and
the GPU through Windows CIM (or `lspci`-free defaults on Linux). From that it
recommends a size class and shows the reasoning on the Models page. On the
reference machine (Dell Latitude 7420, i7-1185G7, 32 GB, Iris Xe) it recommends
Qwen 3 8B and notes that inference runs on the CPU.

## Suggested models

| Model | Download | Fits comfortably on | Good at |
|---|---|---|---|
| `qwen3:1.7b` | ~1.4 GB | 8 GB | quick answers, low-memory machines |
| `llama3.2:3b` | ~2.0 GB | 8 GB | everyday chat, short replies |
| `phi4-mini` | ~2.5 GB | 8 GB | maths and small code tasks |
| `qwen3:4b` | ~2.6 GB | 16 GB | best balance for a laptop |
| `gemma3:4b` | ~3.3 GB | 16 GB | writing quality |
| `qwen3:8b` | ~5.2 GB | 24 GB | stronger reasoning and code |
| `qwen3:14b` | ~9.3 GB | 48 GB | quality over speed |
| `nomic-embed-text` | ~0.3 GB | 4 GB | embeddings for document search |

Sizes are the quantised (Q4) downloads Ollama uses by default.

## Installing a model

Two ways, both real:

- **In the app**: AI Models → Recommended → Download. Progress is reported by the
  Ollama daemon (`/api/pull`), not simulated.
- **In a terminal**: `ollama pull qwen3:4b`.

Removing a model deletes its files through `/api/delete`. Unloading removes it
from memory (`keep_alive: 0`) without deleting anything.

## Speed expectations

Measured on the reference machine with Ollama 10.x-era builds and CPU inference:

| Model | Rough speed |
|---|---|
| 1.7B Q4 | 15–25 tok/s |
| 3B–4B Q4 | 6–14 tok/s |
| 8B Q4 | 3–6 tok/s |

Integrated graphics do not accelerate Ollama on this class of machine. A
llama.cpp build with Vulkan can offload a little, but the honest expectation is
CPU speed. Aurelia shows the real tokens/second of each response in the message
header.

## Context and memory

Settings → AI engine sets the context window (default 8192 tokens) and the
temperature. Every message costs memory; 8192 is a sensible default for 32 GB and
4096 for 8–16 GB. Long conversations are summarised automatically once they pass
the threshold, so the model keeps the thread without exhausting the window.

## GGUF files

AI Models → Local GGUF models registers a `.gguf` file you already have. Press
Launch and Aurelia spawns `llama-server` on `127.0.0.1:8080` with your thread
count and an 8k context, then uses it as the active engine. If `llama-server` is
missing the app says so and where to put it — it does not silently fall back to
something else.

## Embeddings

Document search uses embeddings when an embedding model is configured
(Settings → Embedding model, default `nomic-embed-text`). If it is missing,
import still works and retrieval falls back to keyword scoring — the UI labels
the mode per document so you always know which one ran.
