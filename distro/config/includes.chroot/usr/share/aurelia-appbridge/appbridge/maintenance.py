"""Compatibility component inventory, updates and rollback."""
from __future__ import annotations

import re
import time
from pathlib import Path

from . import library, util, wine

TRACKED_PACKAGES = ("wine", "wine64", "winetricks", "dxvk", "mesa-vulkan-drivers",
                    "vulkan-tools", "bubblewrap")


def _package_version(name: str) -> str:
    if util.which("dpkg-query"):
        result = util.run(["dpkg-query", "-W", "-f=${Version}", name], timeout=10)
        if result.ok:
            return result.output.strip()
    return ""


def _apt_policy(name: str) -> dict:
    if not util.which("apt-cache"):
        return {}
    result = util.run(["apt-cache", "policy", name], timeout=15)
    if not result.ok:
        return {}
    installed = re.search(r"Installed:\s*(\S+)", result.output)
    candidate = re.search(r"Candidate:\s*(\S+)", result.output)
    return {"installed": installed.group(1) if installed else "",
            "candidate": candidate.group(1) if candidate else ""}


def _proton_installs() -> list[dict]:
    items = []
    for root in (Path.home() / ".steam/steam/steamapps/common",
                 Path.home() / ".local/share/Steam/steamapps/common"):
        if not root.is_dir():
            continue
        for proton in sorted(root.glob("Proton*")):
            vkd3d = list(proton.glob("files/lib*/wine/vkd3d-proton*"))
            vkd3d += list((proton / "files/lib64/wine").glob("*vkd3d*"))
            items.append({
                "name": proton.name,
                "path": str(proton),
                "wine": (proton / "files/bin/wine").exists(),
                "vkd3d_proton": bool(vkd3d),
                "vkd3d_files": [str(path) for path in vkd3d[:4]],
            })
    return items


def components() -> dict:
    runtime = wine.resolve()
    winetricks = ""
    if util.which("winetricks"):
        result = util.run(["winetricks", "--version"], timeout=20)
        winetricks = result.output.strip().splitlines()[0] if result.output.strip() else "installed"
    dxvk_dll_dirs = [path for path in (
        Path("/usr/lib/x86_64-linux-gnu/dxvk"), Path("/usr/lib/dxvk"),
        Path("/usr/share/dxvk")) if path.is_dir()]
    return {
        "wine": runtime or {},
        "wine_alternatives": wine.candidates(),
        "winetricks": {"installed": bool(util.which("winetricks")), "version": winetricks},
        "dxvk": {
            "package": _package_version("dxvk"),
            "setup_tool": util.which("dxvk-setup") or "",
            "local_dlls": [str(path) for path in dxvk_dll_dirs],
            "note": "Direct3D 9/10/11 translation. Installed into a prefix on demand.",
        },
        "vkd3d": {
            "distro_package": _package_version("vkd3d-proton") or "",
            "available": bool(_proton_installs()),
            "proton": _proton_installs(),
            "note": "Direct3D 12 requires VKD3D-Proton, which ships with Proton. "
                    "Ubuntu does not package it separately, so AppBridge reports it as unavailable "
                    "unless Steam Proton is installed.",
        },
        "sandbox": {"bwrap": util.which("bwrap") or ""},
        "fonts": {"wine_fonts": _package_version("fonts-wine")},
        "mono": {"package": _package_version("wine-mono") or _package_version("libwine")},
        "checked_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }


def updates() -> dict:
    packages = []
    for name in TRACKED_PACKAGES:
        policy = _apt_policy(name)
        installed = policy.get("installed") or _package_version(name)
        candidate = policy.get("candidate", "")
        packages.append({
            "name": name,
            "installed": installed,
            "candidate": candidate,
            "update_available": bool(candidate and installed and candidate != installed
                                     and candidate != "(none)"),
        })
    return {
        "packages": packages,
        "updates": [item["name"] for item in packages if item["update_available"]],
        "wine_alternatives": wine.candidates(),
        "note": "Updates come from the AureliaOS archive; AppBridge never swaps Wine builds silently.",
    }


COMPONENT_PACKAGES = ["wine", "wine64", "winetricks", "icoutils", "cabextract",
                      "bubblewrap", "vulkan-tools", "mesa-vulkan-drivers", "dxvk"]


def install_components(confirm: bool = False) -> dict:
    """Install the runtime AppBridge needs, once, with explicit consent."""
    if not confirm:
        return {"ok": False, "error": "Installing compatibility components requires confirmation."}
    if not util.which("pkexec"):
        return {"ok": False, "error": "pkexec is unavailable, so AppBridge cannot request administrator rights."}
    command = ["pkexec", "apt-get", "install", "-y"] + COMPONENT_PACKAGES
    result = util.run(command, timeout=3600)
    return {"ok": result.ok, "command": command, "output": result.output[-4000:],
            "packages": COMPONENT_PACKAGES,
            "wine": wine.resolve() if result.ok else {}}


def upgrade(packages: list[str], confirm: bool = False) -> dict:
    if not confirm:
        return {"ok": False, "error": "Upgrading components requires confirmation."}
    allowed = [name for name in packages if name in TRACKED_PACKAGES]
    if not allowed:
        return {"ok": False, "error": "No tracked compatibility packages selected."}
    if not util.which("pkexec"):
        return {"ok": False, "error": "pkexec is unavailable, so AppBridge cannot request administrator rights."}
    command = ["pkexec", "apt-get", "install", "--only-upgrade", "-y"] + allowed
    result = util.run(command, timeout=1800)
    return {"ok": result.ok, "command": command, "output": result.output[-4000:],
            "packages": allowed}


def switch_wine(app_id: str, wine_path: str, confirm: bool = False) -> dict:
    record = library.load(app_id)
    if not record:
        return {"ok": False, "error": "Application is not installed."}
    if not Path(wine_path).exists():
        return {"ok": False, "error": "That Wine binary does not exist."}
    if not confirm:
        return {"ok": False, "error": "Changing the Wine build can break an existing prefix.",
                "requires_confirmation": True}
    record["wine_path"] = wine_path
    record["wine_version"] = wine.version_of(wine_path)
    record["installation_notes"] = list(record.get("installation_notes", [])) + [
        f"Wine switched to {wine_path} on {time.strftime('%Y-%m-%d')}. Back up the environment first."
    ]
    library.save(record)
    return {"ok": True, "record": record}


def backup_app(app_id: str) -> dict:
    record = library.load(app_id)
    if not record:
        return {"ok": False, "error": "Application is not installed."}
    prefix = Path(record["prefix"])
    destination = util.backups_dir() / f"{app_id}-{time.strftime('%Y%m%d-%H%M%S')}.tar.gz"
    info = wine.backup(prefix, destination)
    record["last_backup"] = info["path"]
    library.save(record)
    return {"ok": True, **info}


def restore_app(app_id: str, archive: str | None = None) -> dict:
    record = library.load(app_id)
    if not record:
        return {"ok": False, "error": "Application is not installed."}
    backups = wine.list_backups(app_id)
    chosen = Path(archive) if archive else (Path(backups[0]["path"]) if backups else None)
    if not chosen:
        return {"ok": False, "error": "No environment backup exists for this application."}
    try:
        info = wine.restore(chosen, Path(record["prefix"]))
    except (OSError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "restored": str(chosen), **info}


def environment_report(app_id: str) -> dict:
    record = library.load(app_id)
    if not record:
        return {"ok": False, "error": "Application is not installed."}
    prefix = Path(record["prefix"])
    return {
        "ok": True,
        "prefix": str(prefix),
        "exists": wine.is_prefix(prefix),
        "size": util.directory_size(prefix) if prefix.exists() else 0,
        "size_human": util.human_size(util.directory_size(prefix)) if prefix.exists() else "0 B",
        "winver": record.get("winver", ""),
        "wine": record.get("wine_path", ""),
        "backups": wine.list_backups(app_id),
        "record": record,
    }
