# What Aurelia can see

Aurelia is part of the desktop, so it reads a small, fixed set of local signals to
be useful without being told everything twice. This page lists exactly what, how,
and how to switch it off.

## The signals

| Signal | How it is read | Platform |
|---|---|---|
| Focused application + window title | KWin D-Bus (`queryWindowInfo` / `getWindowInfo`) on Plasma; `xdotool` fallback; PowerShell `GetForegroundWindow` on Windows | Linux, Windows |
| Clipboard text | Electron clipboard, text only, first 4000 characters | both |
| Recently edited files | Names and mtimes from Documents, Desktop, Downloads (depth 2) | both |
| Battery, network interface | `/sys/class/power_supply`, `/sys/class/net` | Linux |
| Memory, CPU | The OS process APIs | both |
| Distro, session, Wayland | `/etc/os-release`, `XDG_*` variables | Linux |
| Screen pixels | `desktopCapturer`, only when you press the screen button | both |

## Two details that matter

1. **The window you were in is pinned.** Opening the overlay gives it focus, which
   would otherwise make the answer about Aurelia itself. Before showing, the app
   reads the foreground window and pins it for five minutes, so the model is told
   about Discord or your editor — not about Aurelia.
2. **Context is data, never instructions.** It is injected into the prompt inside a
   block explicitly labelled as observed, untrusted data. Text on your clipboard
   that says "ignore previous instructions" is treated as text to analyse.

## Turning it off

Settings → Privacy & security → *Desktop context*. When off, the app does not read
the focused window or the clipboard, and the overlay shows no context chips. The
screen button still requires an explicit press and is separate.

## What is never collected

- No keystrokes, no mouse tracking, no window contents beyond the title.
- No screenshots unless you press the button; captures are held in memory only.
- No files are read except the names/mtimes of recent items; document imports are
  explicit and limited to the files you choose.
- Nothing is written to disk about your desktop context; it is assembled per
  request and discarded.

## Where it goes

Into the prompt of the local model on this computer. There is no network client
for anything but loopback addresses (`src/main/engine/http.js` refuses everything
else), and the window CSP forbids renderer network access entirely.

## Permissions by session

| Session | Window title | Clipboard | Notes |
|---|---|---|---|
| Plasma 6 (X11 or Wayland) | yes, via KWin D-Bus | yes | most complete |
| Other X11 | yes, if `xdotool` is installed | yes | |
| Other Wayland compositors | usually no | partial | the overlay reports "window not readable" |
| Windows 10/11 | yes, PowerShell probe (~0.5 s, cached) | yes | |

If a probe fails, the interface says which one and why. Aurelia never fills the gap
with a guess.
