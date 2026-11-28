"""Installed Windows applications, desktop entries and launching."""
from __future__ import annotations

import os
import shutil
import time
from pathlib import Path

from . import catalog, gpu, sandbox, util, wine

GENERIC_ICON = "/usr/share/aurelia-appbridge/icons/windows-app.svg"

DESKTOP_CATEGORIES = {
    "video": "AudioVideo;Video;",
    "productivity": "Office;",
    "creative": "Graphics;",
    "browsers": "Network;WebBrowser;",
    "communication": "Network;Chat;",
    "utilities": "Utility;",
    "development": "Development;",
    "gaming": "Game;",
    "other": "Utility;",
}


def app_dir(app_id: str) -> Path:
    return util.apps_dir() / app_id


def record_path(app_id: str) -> Path:
    return app_dir(app_id) / "app.json"


def load(app_id: str) -> dict | None:
    if not util.valid_id(app_id):
        return None
    data = util.read_json(record_path(app_id))
    if not isinstance(data, dict):
        return None
    return data


def save(record: dict) -> dict:
    if not util.valid_id(record.get("id", "")):
        raise ValueError("invalid application id")
    util.atomic_write_json(record_path(record["id"]), record)
    return record


def list_apps() -> list[dict]:
    items = []
    for path in sorted(util.apps_dir().glob("*/app.json")):
        data = util.read_json(path)
        if isinstance(data, dict) and data.get("id"):
            prefix = Path(data.get("prefix") or "")
            data["prefix_exists"] = bool(prefix and wine.is_prefix(prefix))
            data["status_label"] = catalog.STATUS_LABELS.get(data.get("status", "untested"), "Untested")
            items.append(data)
    items.sort(key=lambda item: item.get("name", "").lower())
    return items


def remove_desktop_entry(app_id: str) -> None:
    path = Path.home() / ".local/share/applications" / f"aurelia-appbridge-{app_id}.desktop"
    try:
        path.unlink()
    except OSError:
        pass


def _desktop_quote(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def write_desktop_entry(record: dict) -> str:
    app_id = record["id"]
    target = Path.home() / ".local/share/applications" / f"aurelia-appbridge-{app_id}.desktop"
    target.parent.mkdir(parents=True, exist_ok=True)
    icon = record.get("icon") if Path(record.get("icon") or "").is_file() else GENERIC_ICON
    categories = DESKTOP_CATEGORIES.get(record.get("category", "other"), "Utility;")
    mime = ";".join(record.get("mime_types") or [])
    lines = [
        "[Desktop Entry]",
        "Type=Application",
        "Version=1.5",
        f"Name={_desktop_quote(record.get('name', app_id))}",
        f"Comment={_desktop_quote('Windows application running in a ' + (record.get('winver', 'win10')) + ' Wine environment')}",
        f"Exec=/usr/bin/aurelia-appbridge launch {app_id}",
        "Terminal=false",
        "StartupNotify=true",
        f"Categories={categories.rstrip(';')};",
        f"Icon={icon}",
        f"Keywords=windows;wine;appbridge;{_desktop_quote(record.get('vendor', ''))};",
        "X-Aurelia-AppBridge=true",
    ]
    if record.get("wm_class"):
        lines.append(f"StartupWMClass={record['wm_class']}")
    if mime:
        lines.append(f"MimeType={mime};")
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.chmod(target, 0o644)
    if util.which("update-desktop-database"):
        util.run(["update-desktop-database", str(target.parent)], timeout=20)
    return str(target)


def extract_icon(exe: Path | None, destination: Path) -> str:
    if not exe or not exe.is_file():
        return GENERIC_ICON
    if not (util.which("wrestool") and util.which("icotool")):
        return GENERIC_ICON
    destination.parent.mkdir(parents=True, exist_ok=True)
    ico = destination.with_suffix(".ico")
    # wrestool streams binary data, so it must write straight to a file.
    import subprocess

    try:
        with ico.open("wb") as handle:
            proc = subprocess.run(["wrestool", "-x", "-t14", "-o", "-", str(exe)],
                                  stdout=handle, stderr=subprocess.DEVNULL, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        ico.unlink(missing_ok=True)
        return GENERIC_ICON
    if proc.returncode != 0 or ico.stat().st_size < 64:
        ico.unlink(missing_ok=True)
        return GENERIC_ICON
    out_dir = destination.parent / "icon-extract"
    out_dir.mkdir(exist_ok=True)
    result = util.run(["icotool", "-x", "-o", str(out_dir), str(ico)], timeout=30)
    if not result.ok:
        return GENERIC_ICON
    pngs = sorted(out_dir.glob("*.png"), key=lambda path: path.stat().st_size, reverse=True)
    if not pngs:
        return GENERIC_ICON
    shutil.copy2(pngs[0], destination)
    shutil.rmtree(out_dir, ignore_errors=True)
    return str(destination)


def launch(app_id: str) -> dict:
    util.ensure_user()
    record = load(app_id)
    if not record:
        return {"ok": False, "error": "Application is not installed."}
    runtime = wine.resolve()
    if not runtime:
        return {"ok": False, "error": "Wine is not installed. Install it from AppBridge settings."}
    prefix = Path(record["prefix"])
    exe = Path(record.get("exe") or "")
    if not wine.is_prefix(prefix):
        return {"ok": False, "error": "The Wine environment is missing. Use Repair to rebuild it."}
    if not exe.is_file():
        return {"ok": False, "error": f"The application executable is missing: {exe}"}

    settings = util.load_settings()
    mode = record.get("graphics_mode") or settings.get("graphics_mode", "balanced")
    extra = gpu.mode_environment(mode, bool(record.get("dxvk", True)))
    command = wine.wine_command(runtime) + [str(exe)] + list(record.get("args") or [])
    notes = []
    if record.get("sandbox") == "isolated":
        command, notes = sandbox.wrapped(command, prefix, bool(record.get("network", True)),
                                         bool(record.get("home_files", False)))
        if not sandbox.available():
            return {"ok": False, "error": sandbox.reason_unavailable(),
                    "hint": "Disable isolated mode in the application settings."}
    log = app_dir(app_id) / "logs" / f"run-{time.strftime('%Y%m%d-%H%M%S')}.log"
    env = wine.environment(prefix, runtime, extra)
    env.pop("WINEDEBUG", None)
    try:
        process = util.popen_detached(command, env, log)
    except OSError as exc:
        return {"ok": False, "error": str(exc)}
    record["last_launched"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    record["launch_count"] = int(record.get("launch_count", 0)) + 1
    save(record)
    return {"ok": True, "pid": process.pid, "log": str(log), "notes": notes,
            "isolated": record.get("sandbox") == "isolated"}


def uninstall(app_id: str, keep_prefix: bool = False, keep_installer: bool = False) -> dict:
    util.ensure_user()
    record = load(app_id)
    if not record:
        return {"ok": False, "error": "Application is not installed."}
    removed = []
    prefix = Path(record.get("prefix") or "")
    if not keep_prefix and prefix.exists():
        shutil.rmtree(prefix, ignore_errors=True)
        removed.append(str(prefix))
    remove_desktop_entry(app_id)
    directory = app_dir(app_id)
    if directory.exists():
        if keep_installer:
            for item in directory.iterdir():
                if item.name != "installers":
                    shutil.rmtree(item, ignore_errors=True) if item.is_dir() else item.unlink(missing_ok=True)
        else:
            shutil.rmtree(directory, ignore_errors=True)
        removed.append(str(directory))
    return {"ok": True, "removed": removed, "prefix_kept": keep_prefix}


def set_graphics(app_id: str, mode: str, dxvk: bool | None = None) -> dict:
    if mode not in gpu.MODES:
        return {"ok": False, "error": f"Unknown graphics mode {mode!r}"}
    record = load(app_id)
    if not record:
        return {"ok": False, "error": "Application is not installed."}
    record["graphics_mode"] = mode
    if dxvk is not None:
        record["dxvk"] = bool(dxvk)
    save(record)
    return {"ok": True, "record": record}


def set_permissions(app_id: str, network: bool | None = None, home_files: bool | None = None,
                    sandbox_mode: str | None = None) -> dict:
    record = load(app_id)
    if not record:
        return {"ok": False, "error": "Application is not installed."}
    if network is not None:
        record["network"] = bool(network)
    if home_files is not None:
        record["home_files"] = bool(home_files)
    if sandbox_mode in {"standard", "isolated"}:
        record["sandbox"] = sandbox_mode
    save(record)
    return {"ok": True, "record": record}
