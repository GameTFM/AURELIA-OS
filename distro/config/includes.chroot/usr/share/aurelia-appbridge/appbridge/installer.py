"""Installer orchestration: detect, create prefix, dependencies, install, integrate."""
from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path

from . import catalog, detect, library, pe, sandbox, util, wine

ALLOWED_VERBS = {
    "vcrun2008", "vcrun2010", "vcrun2012", "vcrun2013", "vcrun2016", "vcrun2019",
    "vcrun2022", "corefonts", "dotnet48", "dotnet472", "dotnet462", "d3dx9",
    "msls31", "gdiplus", "riched30", "w_sha2", "dxvk", "win10", "win11", "win7",
}

JUNK_EXE = ("unins", "uninstall", "setup", "installer", "update", "crash", "helper",
            "report", "vc_redist", "dxsetup", "notification")

# Wine creates these under Program Files itself; they are not the application.
WINE_BUILTIN_DIRS = {"windows nt", "common files", "internet explorer",
                     "windows media player", "windows mail", "windows photo viewer"}


class InstallError(Exception):
    pass


def _safe_id(assessment: dict, requested: str | None) -> str:
    if requested:
        if not util.valid_id(requested):
            raise InstallError("Application id must be lowercase letters, digits, dots or dashes.")
        return requested
    base = assessment.get("profile_id") or util.slugify(assessment.get("name", "windows-app"))
    candidate = base
    index = 2
    while library.record_path(candidate).exists() or wine.prefix_for(candidate).exists():
        candidate = f"{base}-{index}"
        index += 1
    return candidate


def _find_executable(prefix: Path, assessment: dict) -> str:
    roots = [prefix / "drive_c/Program Files", prefix / "drive_c/Program Files (x86)"]
    # Per-user installers (CapCut, Discord, VS Code) never touch Program Files.
    roots.extend(sorted((prefix / "drive_c/users").glob("*/AppData/Local")))
    wanted = [name.lower() for name in assessment.get("exe_names") or []]
    candidates: list[Path] = []
    for root in roots:
        if not root.is_dir():
            continue
        for current, dirs, files in os.walk(root, onerror=lambda _e: None):
            relative = Path(current).relative_to(root)
            if relative.parts and relative.parts[0].lower() in WINE_BUILTIN_DIRS | {"temp"}:
                dirs[:] = []
                continue
            for name in files:
                if not name.lower().endswith(".exe"):
                    continue
                lowered = name.lower()
                if any(token in lowered for token in JUNK_EXE):
                    continue
                candidates.append(Path(current) / name)
    if wanted:
        for name in wanted:
            matches = [path for path in candidates if path.name.lower() == name]
            if matches:
                return str(sorted(matches, key=lambda item: len(str(item)))[0])
        # The profile knows the program's name, so an unrelated executable is
        # not a substitute: report that nothing was found instead.
        return ""
    if not candidates:
        return ""
    return str(sorted(candidates, key=lambda item: item.stat().st_size, reverse=True)[0])


def install(source: str | Path, *, app_id: str | None = None, profile_id: str | None = None,
            winver: str | None = None, install_deps: bool = True, dxvk: bool | None = None,
            sandbox_mode: str | None = None, allow_network: bool | None = None,
            home_files: bool | None = None, silent: bool | None = None,
            confirm: bool = False, progress=None) -> dict:
    """Install a Windows application into its own prefix. Returns a report dict."""
    util.ensure_user()
    source = Path(source).expanduser().resolve()
    if not source.is_file():
        raise InstallError(f"Installer not found: {source}")
    if not confirm:
        raise InstallError("Installation was not confirmed by the user.")
    assessment = detect.assess(source)
    if not assessment.get("can_install"):
        return {"ok": False, "stage": "detect", "assessment": assessment,
                "error": assessment.get("reasons", ["This file type cannot be installed."])[0]}
    if profile_id and profile_id != assessment.get("profile_id"):
        profile = catalog.get(profile_id)
        if not profile:
            raise InstallError(f"Unknown compatibility profile {profile_id!r}")
    settings = util.load_settings()
    runtime = wine.resolve(settings)
    if not runtime:
        return {"ok": False, "stage": "runtime", "assessment": assessment,
                "error": "Wine is not installed. Open AppBridge settings to install it."}

    target_id = _safe_id(assessment, app_id)
    directory = library.app_dir(target_id)
    directory.mkdir(parents=True, exist_ok=True)
    logs = directory / "logs"
    logs.mkdir(exist_ok=True)

    def step(phase: str, message: str, percent: int, extra: dict | None = None) -> None:
        if progress:
            payload = {"phase": phase, "message": message, "percent": percent}
            payload.update(extra or {})
            progress(payload)

    installed_installer = directory / "installers" / source.name
    installed_installer.parent.mkdir(parents=True, exist_ok=True)
    if installed_installer.resolve() != source:
        shutil.copy2(source, installed_installer)

    prefix = wine.prefix_for(target_id)
    winver = winver or settings.get("default_winver") or assessment.get("recommended_winver") or "win10"
    use_dxvk = assessment.get("dxvk", True) if dxvk is None else dxvk
    mode = sandbox_mode or settings.get("sandbox", "standard")
    network = settings.get("allow_network", True) if allow_network is None else allow_network
    home = settings.get("allow_home_files", False) if home_files is None else home_files

    report = {
        "ok": False, "app_id": target_id, "assessment": assessment, "wine": runtime,
        "prefix": str(prefix), "logs": [], "steps": [], "dependencies": [],
        "installed": False, "launched": False, "exe": "", "started": time.time(),
    }

    step("prefix", "Creating an isolated Windows environment", 8)
    prefix_result = wine.create_prefix(prefix, runtime, logs / "prefix.log")
    report["steps"].append({"id": "prefix", "ok": prefix_result.ok,
                            "output": prefix_result.output[-1200:]})
    if not wine.is_prefix(prefix):
        report.update({"stage": "prefix", "error": "Wine could not create the environment.",
                        "output": prefix_result.output[-2500:]})
        return report
    wine.set_winver(prefix, runtime, winver, logs / "prefix.log")

    deps = [verb for verb in assessment.get("deps", []) if verb in ALLOWED_VERBS]
    if deps and install_deps:
        for index, verb in enumerate(deps):
            step("dependency", f"Installing {verb}", 15 + index * 8)
            result = wine.install_verbs(prefix, runtime, [verb], logs / "dependencies.log")
            report["dependencies"].extend(result)
    elif deps:
        report["dependencies"] = [{"verb": verb, "ok": False, "skipped": True} for verb in deps]

    if use_dxvk and assessment.get("kind") in {"exe", "msi"}:
        step("graphics", "Preparing Direct3D translation", 45)
        report["dxvk"] = wine.install_dxvk(prefix, runtime, logs / "dependencies.log")

    step("install", "Running the vendor installer", 55)
    silent_args = [] if silent is False else list(assessment.get("silent_args") or [])
    command = wine.install_command(assessment["kind"], installed_installer, silent_args)
    if assessment["kind"] == "exe" and not silent_args:
        report["interactive"] = True
        step("install", "The installer needs your input in its own window", 55)
    result = wine.run_wine(prefix, runtime, command, logs / "install.log", timeout=wine.SAFE_INSTALL_TIMEOUT)
    report["installer_exit"] = result.code
    report["logs"].append(str(logs / "install.log"))
    report["steps"].append({"id": "install", "ok": result.ok, "exit": result.code})

    exe = _find_executable(prefix, assessment)
    report["exe"] = exe
    if result.code != 0 and not exe:
        report.update({"stage": "install", "error": "The installer failed and no application was found.",
                       "output": util.tail(logs / "install.log", 60)})
        return report

    icon = library.extract_icon(Path(exe) if exe else None, directory / "icon.png")
    version = catalog.display_version(source.name)
    record = {
        "id": target_id,
        "name": assessment.get("name") or source.stem,
        "vendor": assessment.get("vendor", ""),
        "category": assessment.get("category", "other"),
        "status": "installed" if exe else "install-failed",
        "rating": assessment.get("rating", "unknown"),
        "profile_id": assessment.get("profile_id", ""),
        "version": version,
        "source_file": str(installed_installer),
        "source_name": source.name,
        "prefix": str(prefix),
        "exe": exe,
        "args": [],
        "winver": winver,
        "wine_path": runtime.get("path", ""),
        "wine_version": runtime.get("version", ""),
        "deps": deps,
        "dxvk": use_dxvk,
        "graphics_mode": settings.get("graphics_mode", "balanced"),
        "sandbox": mode,
        "network": network,
        "home_files": home,
        "icon": icon,
        "installed_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "last_launched": "",
        "launch_count": 0,
        "notes": assessment.get("notes", ""),
        "installation_notes": [],
    }
    if not exe:
        record["installation_notes"].append("No executable was found; use Repair or pick the executable manually.")
    if report.get("interactive"):
        record["installation_notes"].append("The installer ran interactively.")
    library.save(record)
    if exe:
        record["desktop_entry"] = library.write_desktop_entry(record)
        library.save(record)
    report.update({"ok": bool(exe), "installed": bool(exe), "record": record,
                   "desktop_entry": record.get("desktop_entry", ""),
                   "logs": report["logs"] + [str(logs / "prefix.log")],
                   "duration": round(time.time() - report["started"], 1)})
    if not exe:
        report.update({"stage": "discover",
                       "error": "The installer finished but AppBridge could not find the program.",
                       "output": util.tail(logs / "install.log", 40)})
    step("done", "Installed" if exe else "Installed, but no executable was found", 100)
    return report


def repair(app_id: str, confirm: bool = False, progress=None) -> dict:
    util.ensure_user()
    if not confirm:
        raise InstallError("Repair was not confirmed by the user.")
    record = library.load(app_id)
    if not record:
        return {"ok": False, "error": "Application is not installed."}
    source = Path(record.get("source_file") or "")
    if not source.is_file():
        return {"ok": False, "error": "The original installer is no longer available.",
                "hint": "Reinstall the application from its installer."}
    prefix = Path(record["prefix"])
    runtime = wine.resolve() or {"path": record.get("wine_path", "wine"), "version": ""}
    logs = library.app_dir(app_id) / "logs"
    logs.mkdir(exist_ok=True)
    if progress:
        progress({"phase": "repair", "message": "Reinstalling runtime dependencies", "percent": 20})
    wine.install_verbs(prefix, runtime, [verb for verb in record.get("deps", [])
                                        if verb in ALLOWED_VERBS], logs / "repair.log")
    if progress:
        progress({"phase": "repair", "message": "Running the installer again", "percent": 60})
    profile = catalog.get(record.get("profile_id") or "") or {}
    silent = list(profile.get("silent_args") or [])
    command = wine.install_command(detect.file_kind(source), source, silent)
    result = wine.run_wine(prefix, runtime, command, logs / "repair.log", timeout=wine.SAFE_INSTALL_TIMEOUT)
    exe = _find_executable(prefix, {"exe_names": [Path(record.get("exe") or "").name]})
    if exe:
        record["exe"] = exe
        library.save(record)
    return {"ok": result.ok or bool(exe), "exit": result.code, "exe": exe,
            "log": str(logs / "repair.log")}
