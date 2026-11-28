"""Shared plumbing for Aurelia AppBridge.

Everything that touches the system goes through here: no shell strings, no
argument interpolation, atomic JSON, advisory locks and log files.
"""
from __future__ import annotations

import contextlib
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

APP_NAME = "Aurelia AppBridge"
VERSION = "1.0"
CONFIG_NAME = "appbridge"


def is_root() -> bool:
    return os.geteuid() == 0


def data_root() -> Path:
    base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    path = base / "aurelia" / CONFIG_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def config_root() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    path = base / "aurelia" / CONFIG_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def apps_dir() -> Path:
    path = data_root() / "apps"
    path.mkdir(parents=True, exist_ok=True)
    return path


def prefixes_dir() -> Path:
    path = data_root() / "prefixes"
    path.mkdir(parents=True, exist_ok=True)
    return path


def backups_dir() -> Path:
    path = data_root() / "backups"
    path.mkdir(parents=True, exist_ok=True)
    return path


def installers_dir() -> Path:
    path = data_root() / "installers"
    path.mkdir(parents=True, exist_ok=True)
    return path


def settings_path() -> Path:
    return config_root() / "settings.json"


def which(command: str) -> str | None:
    return shutil.which(command)


def human_size(value: float) -> str:
    units = ("B", "KB", "MB", "GB", "TB")
    size = float(max(0, value))
    for unit in units:
        if size < 1024 or unit == units[-1]:
            return f"{size:.0f} {unit}" if unit in {"B", "KB"} else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


def slugify(value: str, fallback: str = "app") -> str:
    text = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    compact = re.sub(r"-+", "-", text)[:48].strip("-")
    return compact or fallback


ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9._-]{1,63}$")


def valid_id(value: str) -> bool:
    return bool(ID_PATTERN.match(value or ""))


def atomic_write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(payload, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    os.chmod(temp, 0o600)
    temp.replace(path)


def read_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


@dataclass
class Result:
    code: int
    output: str
    command: list[str]
    duration: float

    @property
    def ok(self) -> bool:
        return self.code == 0


def run(command: Sequence[str], timeout: int = 60, env: dict | None = None,
        cwd: Path | None = None, input_text: str | None = None) -> Result:
    """Run a command without a shell. Missing binaries are a clean error."""
    argv = [str(part) for part in command]
    if not argv or not which(argv[0]):
        return Result(127, f"{argv[0] if argv else 'command'} is not installed", argv, 0.0)
    started = time.monotonic()
    try:
        completed = subprocess.run(
            argv, capture_output=True, text=True, timeout=timeout, check=False,
            env=env, cwd=str(cwd) if cwd else None, input=input_text,
        )
        output = (completed.stdout or "") + (completed.stderr or "")
        return Result(completed.returncode, output.strip(), argv, time.monotonic() - started)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return Result(1, str(exc), argv, time.monotonic() - started)


def popen_detached(command: Sequence[str], env: dict | None, log_path: Path) -> subprocess.Popen:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    handle = log_path.open("ab")
    handle.write(f"\n--- {time.strftime('%Y-%m-%dT%H:%M:%S')} {list(command)}\n".encode())
    handle.flush()
    return subprocess.Popen(
        [str(part) for part in command],
        stdout=handle, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
        env=env, start_new_session=True, close_fds=True,
    )


@contextlib.contextmanager
def locked(name: str):
    """Advisory lock so two installs cannot write one app record at once."""
    lock_path = data_root() / f".{name}.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    handle = lock_path.open("w")
    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        yield
    finally:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        finally:
            handle.close()


def tail(path: Path, lines: int = 80) -> str:
    try:
        content = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    return "\n".join(content[-lines:])


def directory_size(path: Path) -> int:
    total = 0
    for current, _dirs, files in os.walk(path, onerror=lambda _e: None):
        for name in files:
            try:
                total += (Path(current) / name).lstat().st_size
            except OSError:
                continue
    return total


def default_settings() -> dict:
    return {
        "wine_path": "",
        "default_winver": "win10",
        "graphics_mode": "balanced",
        "dxvk": True,
        "sandbox": "standard",
        "allow_network": True,
        "allow_home_files": False,
        "theme": "dark",
        "show_unsupported": True,
    }


def load_settings() -> dict:
    settings = default_settings()
    stored = read_json(settings_path(), {})
    if isinstance(stored, dict):
        for key, value in stored.items():
            if key in settings:
                settings[key] = value
    return settings


def save_settings(settings: dict) -> None:
    filtered = {key: value for key, value in settings.items() if key in default_settings()}
    atomic_write_json(settings_path(), filtered)


def emit(payload) -> None:
    print(json.dumps(payload, ensure_ascii=False, default=str))


def fail(message: str, code: int = 1) -> int:
    emit({"ok": False, "error": message})
    return code


def ensure_user() -> None:
    """Installing as root would hand the whole machine to an installer."""
    if is_root():
        raise PermissionError("Aurelia AppBridge never runs Windows installers as root.")
