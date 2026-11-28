"""Real system integration for the AURELIA OOBE.

Everything here talks to the operating system: NetworkManager through nmcli,
udisks for read-only Windows volumes, KDE's own configuration files for
appearance and privacy, and the polkit-guarded helper for anything that needs
root. Nothing is simulated: a failure is returned as a failure.
"""
from __future__ import annotations

import configparser
import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import time
from pathlib import Path
from typing import Callable, Iterable

from . import state as st

Progress = Callable[[str], None]


# ----------------------------------------------------------------- utilities
def have(command: str) -> bool:
    return shutil.which(command) is not None


def run(command: list[str], timeout: int = 20, env: dict | None = None,
        input_text: str | None = None) -> tuple[int, str]:
    if not command or not shutil.which(command[0]):
        return 127, f"{command[0] if command else 'command'} is not installed"
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout,
                                check=False, env=env, input=input_text)
        return result.returncode, (result.stdout or result.stderr or "").strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, str(exc)


def home() -> Path:
    return Path.home()


def human_size(value: float) -> str:
    units = ["B", "KB", "MB", "GB", "TB"]
    size = float(value)
    for unit in units:
        if size < 1024 or unit == units[-1]:
            return f"{size:.0f} {unit}" if unit in {"B", "KB"} else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


def _split_nmcli(line: str) -> list[str]:
    fields = re.split(r"(?<!\\):", line)
    return [field.replace("\\:", ":").replace("\\\\", "\\") for field in fields]


# ------------------------------------------------------------------- network
def network_state() -> dict:
    info = {"ethernet": False, "ethernet_name": "", "wifi_available": False,
            "connected": False, "ssid": "", "state": "unknown", "interfaces": []}
    if not have("nmcli"):
        info["state"] = "NetworkManager is not installed"
        return info
    code, out = run(["nmcli", "-t", "-f", "STATE", "general"], timeout=8)
    if code == 0 and out:
        info["state"] = out.splitlines()[0]
    code, out = run(["nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device", "status"], timeout=10)
    if code != 0:
        return info
    for line in out.splitlines():
        parts = _split_nmcli(line)
        if len(parts) < 4:
            continue
        device, kind, device_state, connection = parts[:4]
        info["interfaces"].append({"device": device, "type": kind, "state": device_state})
        if kind == "ethernet" and device_state == "connected":
            info["ethernet"] = True
            info["ethernet_name"] = connection
        if kind == "wifi":
            info["wifi_available"] = True
            if device_state == "connected":
                info["connected"] = True
                info["ssid"] = connection
    return info


def scan_wifi() -> list[dict]:
    if not have("nmcli"):
        return []
    code, out = run(["nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "device", "wifi", "list",
                     "--rescan", "yes"], timeout=25)
    if code != 0:
        code, out = run(["nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "device", "wifi", "list"],
                        timeout=15)
    if code != 0:
        return []
    seen: dict[str, dict] = {}
    for line in out.splitlines():
        parts = _split_nmcli(line)
        if len(parts) < 4:
            continue
        active, ssid, signal_text, security = parts[:4]
        if not ssid:
            continue
        try:
            strength = int(signal_text)
        except ValueError:
            strength = 0
        secured = bool(security and security not in {"--", ""})
        entry = {"ssid": ssid, "signal": strength, "security": security,
                 "secured": secured, "active": active.strip() == "yes"}
        if ssid not in seen or entry["signal"] > seen[ssid]["signal"]:
            seen[ssid] = entry
    return sorted(seen.values(), key=lambda item: (not item["active"], -item["signal"]))


def wifi_connect(ssid: str, password: str = "") -> tuple[bool, str]:
    if not have("nmcli"):
        return False, "NetworkManager is not available on this system."
    command = ["nmcli", "--wait", "45", "device", "wifi", "connect", ssid]
    if password:
        command += ["password", password]
    code, out = run(command, timeout=70)
    if code == 0:
        return True, f"Connected to {ssid}."
    detail = out.strip().splitlines()[-1] if out.strip() else "NetworkManager refused the connection."
    return False, detail


# ------------------------------------------------------------------ hardware
def hardware_info() -> dict:
    info = {"cpu": "Unknown processor", "cores": os.cpu_count() or 0, "ram": "Unknown",
            "gpu": "Unknown graphics", "encrypted": False, "firmware": "BIOS",
            "gaming": have("gamemoded") or have("gamemode-simulate-game")}
    try:
        for line in Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="replace").splitlines():
            if line.lower().startswith("model name"):
                info["cpu"] = line.split(":", 1)[1].strip()
                break
    except OSError:
        pass
    try:
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            if line.startswith("MemTotal:"):
                info["ram"] = human_size(int(line.split()[1]) * 1024)
                break
    except (OSError, ValueError):
        pass
    if have("lspci"):
        code, out = run(["lspci"], timeout=10)
        if code == 0:
            for line in out.splitlines():
                lowered = line.lower()
                if "vga compatible controller" in lowered or "3d controller" in lowered:
                    info["gpu"] = line.split(":", 2)[-1].strip()
                    break
    try:
        listing = json.loads(_lsblk())
        for device in _walk_lsblk(listing.get("blockdevices", [])):
            if device.get("fstype") == "crypto_LUKS":
                info["encrypted"] = True
    except (ValueError, KeyError, TypeError):
        pass
    if Path("/sys/firmware/efi").exists():
        info["firmware"] = "UEFI"
    return info


def _lsblk() -> str:
    code, out = run(["lsblk", "-J", "-b", "-o", "NAME,PATH,FSTYPE,LABEL,SIZE,MOUNTPOINT,TYPE"], timeout=15)
    return out if code == 0 else "{}"


def _walk_lsblk(devices: Iterable[dict]) -> Iterable[dict]:
    for device in devices or []:
        yield device
        yield from _walk_lsblk(device.get("children") or [])


# --------------------------------------------------------- windows migration
def windows_volumes() -> list[dict]:
    """Find NTFS volumes and try to mount them read-only through udisks."""
    volumes: list[dict] = []
    try:
        listing = json.loads(_lsblk())
    except ValueError:
        return volumes
    for device in _walk_lsblk(listing.get("blockdevices", [])):
        fstype = (device.get("fstype") or "").lower()
        if fstype not in {"ntfs", "ntfs3", "fuseblk", "bitlocker"}:
            continue
        if device.get("type") != "part":
            continue
        entry = {
            "device": device.get("path") or f"/dev/{device.get('name')}",
            "label": (device.get("label") or "").strip() or "Windows volume",
            "fstype": fstype,
            "size": int(device.get("size") or 0),
            "mountpoint": (device.get("mountpoint") or "").strip(),
            "users": [],
            "error": "",
        }
        if fstype == "bitlocker":
            entry["error"] = "BitLocker volume: unlock it in Windows or with the recovery key first."
            volumes.append(entry)
            continue
        if not entry["mountpoint"]:
            entry["mountpoint"], entry["error"] = mount_readonly(entry["device"])
        if entry["mountpoint"]:
            entry["users"] = discover_windows_users(entry["mountpoint"])
        volumes.append(entry)
    return volumes


def mount_readonly(device: str) -> tuple[str, str]:
    if have("udisksctl"):
        code, out = run(["udisksctl", "mount", "-b", device, "--options", "ro"], timeout=60)
        if code == 0:
            match = re.search(r"at (.+?)\.?$", out.strip())
            if match:
                return match.group(1).strip(), ""
            return "", ""
        detail = out.strip().splitlines()[-1] if out.strip() else ""
    else:
        detail = "udisks is not installed"
    return "", f"Could not mount read-only: {detail or 'the volume is in use'}"


def discover_windows_users(root: str) -> list[dict]:
    base = Path(root) / "Users"
    if not base.is_dir():
        lowered = [path for path in Path(root).iterdir() if path.name.lower() == "users"] \
            if Path(root).is_dir() else []
        base = lowered[0] if lowered else base
    users: list[dict] = []
    if not base.is_dir():
        return users
    for entry in sorted(base.iterdir()):
        if not entry.is_dir() or entry.name in {"Public", "Default", "Default User", "All Users"}:
            continue
        folders = {name: str(entry / name) for name, _label in st.IMPORT_FOLDERS if (entry / name).is_dir()}
        bookmarks = find_browser_bookmarks(entry)
        if folders or bookmarks:
            users.append({"name": entry.name, "root": str(entry), "folders": folders,
                          "bookmarks": bookmarks})
    return users


def find_browser_bookmarks(user_root: Path) -> list[dict]:
    candidates = [
        ("Google Chrome", user_root / "AppData/Local/Google/Chrome/User Data/Default/Bookmarks"),
        ("Microsoft Edge", user_root / "AppData/Local/Microsoft/Edge/User Data/Default/Bookmarks"),
        ("Brave", user_root / "AppData/Local/BraveSoftware/Brave-Browser/User Data/Default/Bookmarks"),
    ]
    found = []
    for browser, path in candidates:
        if path.is_file():
            found.append({"browser": browser, "path": str(path)})
    firefox = user_root / "AppData/Roaming/Mozilla/Firefox/Profiles"
    if firefox.is_dir():
        for profile in firefox.iterdir():
            places = profile / "places.sqlite"
            if places.is_file():
                found.append({"browser": "Mozilla Firefox", "path": str(places)})
                break
    return found


def folder_size(path: str) -> int:
    if have("du"):
        code, out = run(["du", "-sb", path], timeout=25)
        if code == 0 and out:
            try:
                return int(out.split()[0])
            except ValueError:
                pass
    total = 0
    try:
        for current, _dirs, files in os.walk(path, onerror=lambda _e: None):
            for name in files:
                try:
                    total += (Path(current) / name).lstat().st_size
                except OSError:
                    continue
    except OSError:
        pass
    return total


def copy_imports(sources: list[tuple[str, str]], target: Path, progress: Progress,
                 cancelled: Callable[[], bool]) -> tuple[int, list[str]]:
    """Copy selected folders, preserving the Windows user/folder structure."""
    errors: list[str] = []
    copied = 0
    for source, label in sources:
        if cancelled():
            break
        destination = target / label
        progress(f"Copying {label}…")
        try:
            destination.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            errors.append(f"{label}: {exc}")
            continue
        for current, dirs, files in os.walk(source, onerror=lambda _e: None):
            if cancelled():
                break
            relative = Path(current).relative_to(source)
            out_dir = destination / relative
            try:
                out_dir.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                errors.append(f"{label}: {exc}")
                continue
            for name in files:
                if cancelled():
                    break
                src = Path(current) / name
                dst = out_dir / name
                try:
                    shutil.copy2(src, dst)
                    copied += src.stat().st_size
                except OSError as exc:
                    errors.append(f"{src.name}: {exc}")
    return copied, errors


def apex_bookmark_db() -> Path:
    base = Path(os.environ.get("XDG_DATA_HOME", home() / ".local" / "share"))
    path = base / "apex"
    path.mkdir(parents=True, exist_ok=True)
    return path / "apex.db"


def import_browser_bookmarks(files: list[dict], progress: Progress) -> tuple[int, list[str]]:
    """Import Chromium-family bookmarks into Apex's SQLite store."""
    imported = 0
    errors: list[str] = []
    rows: list[tuple[str, str]] = []
    for entry in files:
        path = Path(entry["path"])
        if entry["browser"] == "Mozilla Firefox":
            errors.append("Firefox stores bookmarks in places.sqlite; they were left untouched. "
                          "Export them as HTML and import later in Apex.")
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            errors.append(f"{entry['browser']}: {exc}")
            continue
        def walk(node: dict) -> None:
            if node.get("type") == "url" and node.get("url"):
                rows.append((node["url"], node.get("name") or node["url"]))
            for child in node.get("children") or []:
                walk(child)
        for root_name in ("bookmark_bar", "other", "synced"):
            if isinstance(data.get("roots", {}).get(root_name), dict):
                walk(data["roots"][root_name])
    if rows:
        progress("Importing browser bookmarks into Apex…")
        try:
            connection = sqlite3.connect(apex_bookmark_db())
            connection.execute(
                "CREATE TABLE IF NOT EXISTS bookmarks (url TEXT PRIMARY KEY, title TEXT, created_at TEXT)")
            for url, title in rows:
                connection.execute(
                    "INSERT OR IGNORE INTO bookmarks(url, title, created_at) VALUES (?, ?, ?)",
                    (url, title, time.strftime("%Y-%m-%dT%H:%M:%S")))
                imported += 1
            connection.commit()
            connection.close()
        except sqlite3.Error as exc:
            errors.append(f"Bookmarks: {exc}")
    return imported, errors


# --------------------------------------------------------------- appearance
def read_ini(path: Path) -> configparser.ConfigParser:
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        parser.read_string(path.read_text(encoding="utf-8"))
    except (OSError, configparser.Error):
        pass
    return parser


def write_ini(path: Path, parser: configparser.ConfigParser) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        parser.write(handle)


def set_ini(path: Path, section: str, values: dict[str, str]) -> None:
    parser = read_ini(path)
    if not parser.has_section(section):
        parser.add_section(section)
    for key, value in values.items():
        parser.set(section, key, value)
    write_ini(path, parser)


def config_dir() -> Path:
    return st.config_home()


def _edit_appletsrc(callback: Callable[[str], str]) -> bool:
    path = config_dir() / "plasma-org.kde.plasma.desktop-appletsrc"
    if not path.is_file():
        return False
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return False
    updated = callback(text)
    if updated == text:
        return False
    backup = path.with_suffix(".aurelia-backup")
    try:
        if not backup.exists():
            backup.write_text(text, encoding="utf-8")
        path.write_text(updated, encoding="utf-8")
    except OSError:
        return False
    return True


def apply_taskbar(state: dict) -> tuple[bool, str]:
    """Place the dock by writing the panel containment, like Plasma itself does."""
    alignment = {"center": "132", "left": "129", "autohide": "132"}.get(state.get("taskbar", "center"), "132")
    hiding = {"center": "none", "left": "none", "autohide": "autohide"}.get(state.get("taskbar", "center"), "none")

    def rewrite(text: str) -> str:
        output: list[str] = []
        section: list[str] = []
        is_panel = False

        def flush() -> None:
            if is_panel:
                kept = [line for line in section
                        if not re.match(r"^\s*(alignment|hiding)=", line)]
                kept.extend([f"alignment={alignment}", f"hiding={hiding}"])
                output.extend(kept)
            else:
                output.extend(section)
            section.clear()

        for line in text.splitlines():
            if line.startswith("["):
                flush()
                is_panel = False
                output.append(line)
                continue
            section.append(line)
            if line.strip() == "plugin=org.kde.panel":
                is_panel = True
        flush()
        return "\n".join(output) + ("\n" if text.endswith("\n") else "")

    if not _edit_appletsrc(rewrite):
        return False, "The dock position will be applied when the desktop creates its panel."
    return True, "Dock position and hiding written to the desktop panel configuration."


def apply_user_choices(state: dict, progress: Progress) -> tuple[list[str], list[str]]:
    operations: list[str] = []
    errors: list[str] = []
    config = config_dir()

    locale = read_ini(config / "plasma-localerc")
    for section, values in {
        "Formats": {"LANG": state["language"], "LC_TIME": state["region"]},
        "Translations": {"LANGUAGE": state["language"].split(".")[0]},
    }.items():
        if not locale.has_section(section):
            locale.add_section(section)
        for key, value in values.items():
            locale.set(section, key, value)
    try:
        write_ini(config / "plasma-localerc", locale)
        operations.append(f"Language set to {state['language_name']} with {state['country']} formats.")
    except OSError as exc:
        errors.append(f"Language configuration: {exc}")

    try:
        set_ini(config / "kxkbrc", "Layout",
                {"Use": "true", "LayoutList": state["keyboard"], "Model": "pc105"})
        operations.append(f"Keyboard layout set to {state['keyboard']}.")
    except OSError as exc:
        errors.append(f"Keyboard configuration: {exc}")

    try:
        set_ini(config / "kdeglobals", "General",
                {"ColorScheme": "Aurelia" if state["theme"] != "light" else "BreezeLight",
                 "AccentColor": st.accent_rgb(state)})
        operations.append("Colour scheme and accent written to kdeglobals.")
    except OSError as exc:
        errors.append(f"Colour configuration: {exc}")

    scheme = "Aurelia" if state["theme"] != "light" else "BreezeLight"
    if state["theme"] == "auto":
        scheme = "Aurelia"
    if have("plasma-apply-colorscheme"):
        code, detail = run(["plasma-apply-colorscheme", scheme], timeout=30)
        if code == 0:
            operations.append(f"Applied the {scheme} colour scheme to the session.")
        else:
            errors.append(f"Colour scheme: {detail}")

    try:
        set_ini(config / "kwinrc", "KDE",
                {"AnimationDurationFactor": "0" if state["animations"] == "reduced" else "1"})
        operations.append("Motion preference written to Window Manager settings.")
    except OSError as exc:
        errors.append(f"Motion configuration: {exc}")

    try:
        set_ini(config / "kgeolocationrc", "General",
                {"Enabled": "true" if state["privacy"].get("location") else "false"})
        set_ini(config / "kcrashrc", "Global",
                {"AutoSubmit": "true" if state["privacy"].get("diagnostics") else "false"})
        operations.append("Location and crash-report permissions recorded.")
    except OSError as exc:
        errors.append(f"Privacy configuration: {exc}")

    wallpaper = st.wallpaper_path(state["wallpaper"])
    if Path(wallpaper).is_file():
        if have("plasma-apply-wallpaperimage"):
            code, detail = run(["plasma-apply-wallpaperimage", wallpaper], timeout=40)
            if code == 0:
                operations.append(f"Wallpaper set to {Path(wallpaper).stem}.")
            else:
                errors.append(f"Wallpaper: {detail}")
        else:
            errors.append("plasma-apply-wallpaperimage is missing; the wallpaper could not be applied.")
    else:
        errors.append(f"Wallpaper file is missing: {wallpaper}")

    ok, message = apply_taskbar(state)
    (operations if ok else errors).append(message)

    try:
        aurelia = st.aurelia_config_dir()
        (aurelia / "assistant.json").write_text(json.dumps({
            "enabled": bool(state["ai_enabled"]),
            "scope": state["ai_scope"],
            "provider": "",
            "configured_at": time.time(),
        }, indent=2) + "\n", encoding="utf-8")
        (aurelia / "gaming.json").write_text(json.dumps({
            "enabled": bool(state["gaming_enabled"]),
            "mode": state["gaming_mode"],
            "auto_detect": bool(state["gaming_detection"]),
            "pause_background": bool(state.get("gaming_background", True)),
            "configured_at": time.time(),
        }, indent=2) + "\n", encoding="utf-8")
        (aurelia / "privacy.json").write_text(json.dumps(state["privacy"], indent=2) + "\n",
                                              encoding="utf-8")
        (aurelia / "appbridge.json").write_text(json.dumps({
            "enabled": state.get("windows_compat") == "enable",
            "configured_at": time.time(),
        }, indent=2) + "\n", encoding="utf-8")
        (aurelia / "desktop.json").write_text(json.dumps({
            "theme": state["theme"], "accent": st.accent_hex(state),
            "wallpaper": state["wallpaper"], "taskbar": state["taskbar"],
            "animations": state["animations"], "device_name": state["device_name"],
        }, indent=2) + "\n", encoding="utf-8")
        for name in ("assistant.json", "gaming.json", "privacy.json", "desktop.json", "appbridge.json"):
            os.chmod(aurelia / name, 0o600)
        operations.append("Assistant, gaming and privacy preferences written for this account.")
    except OSError as exc:
        errors.append(f"Account preferences: {exc}")

    auto = config / "autostart" / "aurelia-auto-theme.desktop"
    if state["theme"] == "auto":
        try:
            auto.parent.mkdir(parents=True, exist_ok=True)
            auto.write_text(
                "[Desktop Entry]\nType=Application\nName=Aurelia automatic appearance\n"
                "Exec=/usr/libexec/aurelia/aurelia-auto-theme\nNoDisplay=true\n"
                "X-KDE-autostart-after=panel\n", encoding="utf-8")
            os.chmod(auto, 0o644)
            operations.append("Automatic appearance follows daylight at every sign-in.")
        except OSError as exc:
            errors.append(f"Automatic appearance: {exc}")
    elif auto.exists():
        try:
            auto.unlink()
        except OSError:
            pass

    if state["gaming_enabled"] and have("gamemoded"):
        code, detail = run(["systemctl", "--user", "enable", "--now", "gamemoded"], timeout=20)
        if code == 0:
            operations.append("GameMode service enabled for this account.")
        else:
            errors.append(f"GameMode: {detail}")

    for command in (["qdbus6", "org.kde.KWin", "/KWin", "reconfigure"],
                    ["qdbus6", "org.kde.plasmashell", "/PlasmaShell", "refreshCurrentShell"]):
        if have(command[0]):
            run(command, timeout=8)
    return operations, errors


# ------------------------------------------------------------------ privilege
def apply_privileged(state: dict, password: str, confirm: str, recovery_password: str) -> tuple[bool, list[str], list[str]]:
    payload = {
        "user": st.current_user(),
        "full_name": state["full_name"].strip(),
        "password": password,
        "password_confirm": confirm,
        "hostname": state["device_name"].strip(),
        "timezone": state["timezone"],
        "theme": "light" if state["theme"] == "light" else "dark",
        "picture": state.get("picture", ""),
        "recovery_admin": bool(state.get("recovery_admin")),
        "recovery_name": state.get("recovery_name", ""),
        "recovery_password": recovery_password,
        "login_name_new": state["login_name"],
        "license_version": state.get("license_version", ""),
        "privacy": state.get("privacy", {}),
        "ai_enabled": bool(state.get("ai_enabled")),
        "gaming_enabled": bool(state.get("gaming_enabled")),
        "gaming_mode": state.get("gaming_mode", "balanced"),
        "wallpaper": state.get("wallpaper", ""),
        "taskbar": state.get("taskbar", "center"),
        "animations": state.get("animations", "full"),
        "device_name": state.get("device_name", ""),
        "completed_at": time.time(),
    }
    handle = None
    try:
        import tempfile

        handle = tempfile.NamedTemporaryFile("w", prefix="aurelia-oobe-", suffix=".json", delete=False)
        json.dump(payload, handle)
        handle.close()
        os.chmod(handle.name, 0o600)
        command = [st.ROOT_HELPER, "--payload", handle.name]
        if os.geteuid() != 0:
            command = ["pkexec"] + command
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=420, check=False)
            code, stdout, stderr = result.returncode, result.stdout.strip(), result.stderr.strip()
        except (OSError, subprocess.TimeoutExpired) as exc:
            code, stdout, stderr = 1, "", str(exc)
    finally:
        if handle is not None:
            try:
                os.unlink(handle.name)
            except OSError:
                pass

    report: dict = {}
    if stdout:
        try:
            report = json.loads(stdout.splitlines()[-1])
        except ValueError:
            report = {}
    ok = bool(report.get("ok"))
    operations = list(report.get("operations") or [])
    errors = list(report.get("errors") or [])
    if not report:
        errors.append(stderr or stdout or
                      "The administrator operation returned no result; it may have been cancelled.")
    elif code != 0 and not errors:
        errors.append("The administrator helper reported a failure without detail.")
    return ok, operations, errors


WINDOWS_COMPONENTS = [
    "wine", "wine64", "winetricks", "icoutils", "cabextract", "bubblewrap",
    "vulkan-tools", "mesa-vulkan-drivers", "dxvk",
]


def install_windows_support(state: dict, progress: Progress) -> list[str]:
    """Install the compatibility components the person opted into.

    Only the runtime needed to open an installer is fetched here; Windows
    runtimes such as .NET or the Visual C++ redistributables are installed per
    application by AppBridge, so a first boot does not download everything.
    """
    if state.get("windows_compat") != "enable":
        return []
    if have("wine") and have("winetricks"):
        progress("Wine and winetricks are already installed.")
        return []
    progress("Installing Wine and the compatibility components…")
    env = dict(os.environ, DEBIAN_FRONTEND="noninteractive")
    command = ["apt-get", "install", "-y"] + WINDOWS_COMPONENTS
    if os.geteuid() != 0:
        command = ["pkexec"] + command
    code, detail = run(command, timeout=3600, env=env)
    if code != 0:
        return ["Windows application support: " +
                (detail.splitlines()[-1] if detail else "apt-get failed")]
    progress("Wine compatibility components installed.")
    return []


def install_apps(selected: list[tuple[str, str, str, str]], progress: Progress) -> list[str]:
    errors: list[str] = []
    apt_packages = [item[2] for item in selected if item[1] == "apt"]
    flatpak_ids = [item[2] for item in selected if item[1] == "flatpak"]
    if apt_packages:
        progress("Installing " + ", ".join(apt_packages) + " with apt…")
        env = dict(os.environ, DEBIAN_FRONTEND="noninteractive")
        command = ["apt-get", "install", "-y"] + apt_packages
        if os.geteuid() != 0:
            command = ["pkexec"] + command
        code, detail = run(command, timeout=2400, env=env)
        if code != 0:
            errors.append("Application installation: " + (detail.splitlines()[-1] if detail else "apt-get failed"))
        else:
            progress("Installed: " + ", ".join(apt_packages))
    if flatpak_ids:
        if not have("flatpak"):
            errors.append("Flatpak is not installed; the selected Flathub apps were not installed.")
            return errors
        run(["flatpak", "remote-add", "--user", "--if-not-exists", "flathub",
             "https://flathub.org/repo/flathub.flatpakrepo"], timeout=180)
        for app_id in flatpak_ids:
            progress("Installing " + app_id + " from Flathub…")
            code, detail = run(["flatpak", "install", "--user", "-y", "flathub", app_id], timeout=3600)
            if code != 0:
                errors.append(f"{app_id}: {detail.splitlines()[-1] if detail else 'install failed'}")
    return errors


def notify(title: str, body: str) -> None:
    if have("notify-send"):
        run(["notify-send", "-a", "AureliaOS", "-i", st.ICON_PATH, title, body], timeout=8)


def open_settings(module: str) -> bool:
    for command in (["systemsettings", module], ["kcmshell6", module]):
        if have(command[0]):
            try:
                subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return True
            except OSError:
                continue
    return False


def open_app(path: str) -> bool:
    if not Path(path).is_file():
        return False
    try:
        subprocess.Popen([path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except OSError:
        return False


def write_completion_marker(state: dict) -> tuple[bool, str]:
    marker = st.marker_path()
    try:
        marker.write_text(json.dumps({
            "completed_at": time.time(),
            "user": st.current_user(),
            "device_name": state.get("device_name", ""),
            "theme": state.get("theme", "dark"),
            "wallpaper": state.get("wallpaper", ""),
            "version": st.APP_VERSION,
        }, indent=2) + "\n", encoding="utf-8")
        os.chmod(marker, 0o600)
        return True, ""
    except OSError as exc:
        return False, str(exc)
