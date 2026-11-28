"""Optional per-application isolation with bubblewrap.

Wine is not a sandbox: a Windows application sees the whole prefix and, unless
isolated, the user's home directory. AppBridge therefore offers an opt-in
bubblewrap profile. If the kernel refuses unprivileged user namespaces (common
on newer Ubuntu with AppArmor restrictions) the launch reports that instead of
pretending the app is isolated.
"""
from __future__ import annotations

import os
from pathlib import Path

from . import util

_AVAILABLE: bool | None = None


def available() -> bool:
    global _AVAILABLE
    if _AVAILABLE is not None:
        return _AVAILABLE
    if not util.which("bwrap"):
        _AVAILABLE = False
        return _AVAILABLE
    probe = util.run(["bwrap", "--ro-bind", "/usr", "/usr", "--proc", "/proc",
                      "--dev", "/dev", "--unshare-pid", "--die-with-parent", "true"], timeout=15)
    _AVAILABLE = probe.ok
    return _AVAILABLE


def reason_unavailable() -> str:
    if not util.which("bwrap"):
        return "bubblewrap is not installed."
    return ("The kernel blocked unprivileged user namespaces, so isolated mode cannot start. "
            "Applications run unsandboxed when isolation is disabled.")


def wrapped(command: list[str], prefix: Path, allow_network: bool,
            allow_home_files: bool) -> tuple[list[str], list[str]]:
    """Return (argv, notes). The caller keeps the real command visible in logs."""
    notes: list[str] = []
    if not available():
        return command, [reason_unavailable()]
    home = Path.home()
    argv = [
        "bwrap",
        "--ro-bind", "/usr", "/usr",
        "--symlink", "usr/bin", "/bin",
        "--symlink", "usr/sbin", "/sbin",
        "--symlink", "usr/lib", "/lib",
        "--symlink", "usr/lib64", "/lib64",
        "--ro-bind", "/etc", "/etc",
        "--ro-bind", "/sys", "/sys",
        "--ro-bind-try", "/run/udev", "/run/udev",
        "--proc", "/proc",
        "--dev", "/dev",
        "--tmpfs", "/tmp",
        "--bind", str(prefix), str(prefix),
        "--setenv", "HOME", str(prefix / "drive_c/users" / os.environ.get("USER", "user")),
        "--unshare-pid",
        "--die-with-parent",
        "--new-session",
    ]
    dri = Path("/dev/dri")
    if dri.exists():
        argv.extend(["--dev-bind", str(dri), str(dri)])
    for socket_dir in ("/tmp/.X11-unix",):
        if Path(socket_dir).exists():
            argv.extend(["--ro-bind", socket_dir, socket_dir])
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime and Path(runtime).exists():
        for name in ("wayland-0", "pulse", "pipewire-0"):
            source = Path(runtime) / name
            if source.exists():
                argv.extend(["--bind", str(source), str(source)])
    if allow_home_files:
        for name in ("Documents", "Downloads", "Pictures", "Videos", "Music"):
            source = home / name
            if source.exists():
                argv.extend(["--bind", str(source), str(source)])
    else:
        notes.append("The home folder is not mounted; import files through the application dialog.")
    if not allow_network:
        argv.append("--unshare-net")
        notes.append("Network access is blocked for this application.")
    return argv + command, notes


def describe() -> dict:
    return {
        "available": available(),
        "path": util.which("bwrap") or "",
        "reason": "" if available() else reason_unavailable(),
        "default": util.load_settings().get("sandbox", "standard"),
        "caveat": "Wine is not a security boundary; isolated mode reduces what the app can see.",
    }
