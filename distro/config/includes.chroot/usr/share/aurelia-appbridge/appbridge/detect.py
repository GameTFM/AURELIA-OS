"""Compatibility detection.

Reads the installer itself (PE headers, imports, .NET metadata, MSI/MSIX
container), matches it against known profiles and produces the assessment the
installer prompt shows. No guessing is presented as certainty.
"""
from __future__ import annotations

import zipfile
from pathlib import Path

from . import catalog, pe

RUNTIME_IMPORTS = {
    "mscoree.dll": (".NET runtime", "dotnet"),
    "mscorlib.dll": (".NET runtime", "dotnet"),
    "vcruntime140.dll": ("Visual C++ 2015-2022 runtime", "vcrun2019"),
    "vcruntime140_1.dll": ("Visual C++ 2015-2022 runtime", "vcrun2019"),
    "msvcp140.dll": ("Visual C++ 2015-2022 runtime", "vcrun2019"),
    "msvcr120.dll": ("Visual C++ 2013 runtime", "vcrun2013"),
    "msvcp120.dll": ("Visual C++ 2013 runtime", "vcrun2013"),
    "msvcr110.dll": ("Visual C++ 2012 runtime", "vcrun2012"),
    "msvcr100.dll": ("Visual C++ 2010 runtime", "vcrun2010"),
    "msvcr90.dll": ("Visual C++ 2008 runtime", "vcrun2008"),
    "d3d9.dll": ("Direct3D 9", "dxvk"),
    "d3d10.dll": ("Direct3D 10", "dxvk"),
    "d3d10_1.dll": ("Direct3D 10.1", "dxvk"),
    "d3d11.dll": ("Direct3D 11", "dxvk"),
    "dxgi.dll": ("DirectX graphics infrastructure", "dxvk"),
    "d3d12.dll": ("Direct3D 12", "vkd3d-proton"),
    "d3dcompiler_47.dll": ("DirectX shader compiler", "dxvk"),
    "d3dx9_43.dll": ("DirectX 9 extensions", "d3dx9"),
    "xinput1_3.dll": ("XInput controllers", ""),
    "dinput8.dll": ("DirectInput controllers", ""),
    "mfplat.dll": ("Media Foundation", ""),
    "mfreadwrite.dll": ("Media Foundation", ""),
    "wmp.dll": ("Windows Media Player", ""),
}

ANTI_CHEAT_TOKENS = ("easyanticheat", "battleye", "vanguard", "denuvo", "xigncode", "gameguard")

PACKER_NAMES = {"7-zip", "nullsoft install system", "inno setup", "nsis", "installshield"}


class Assessment(dict):
    @property
    def rating(self) -> str:
        return self.get("rating", "unknown")


def file_kind(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".msi":
        return "msi"
    if suffix == ".msix" or suffix == ".appx":
        return "msix"
    if suffix in {".bat", ".cmd"}:
        return "batch"
    if suffix == ".reg":
        return "registry"
    if suffix == ".dll":
        return "dll"
    if suffix in {".exe", ".com"}:
        return "exe"
    return "unknown"


def _requirements_from_imports(imports: list[str]) -> tuple[list[str], list[str]]:
    needs: list[str] = []
    labels: list[str] = []
    for library in imports:
        entry = RUNTIME_IMPORTS.get(library)
        if not entry:
            continue
        label, verb = entry
        if label not in labels:
            labels.append(label)
        if verb and verb not in needs:
            needs.append(verb)
    return needs, labels


def _msix_manifest(path: Path) -> dict:
    try:
        with zipfile.ZipFile(path) as archive:
            for name in archive.namelist():
                if name.lower().endswith("appxmanifest.xml"):
                    data = archive.read(name)[:12000].decode("utf-8", "replace")
                    return {"manifest": name, "excerpt": data[:600]}
    except (OSError, ValueError, zipfile.BadZipFile):
        pass
    return {}


def _apply_profile(result: Assessment, profile: dict, path: Path) -> None:
    result.update({
        "profile_id": profile["id"],
        "name": profile.get("name", result["name"]),
        "vendor": profile.get("vendor", ""),
        "category": profile.get("category", "other"),
        "status": profile.get("status", "untested"),
        "summary": profile.get("summary", ""),
        "notes": profile.get("notes", ""),
        "recommended_winver": profile.get("requirements", {}).get("winver", "win10"),
        "dxvk": bool(profile.get("requirements", {}).get("dxvk", True)),
        "silent_args": list(profile.get("silent_args") or []),
        "exe_names": list(profile.get("exe_names") or []),
        "workarounds": list(profile.get("workarounds") or []),
        "alternatives": list(profile.get("alternatives") or []),
        "tested": list(profile.get("tested") or []),
        "website": profile.get("website", ""),
        "deps": list(dict.fromkeys(result["deps"] + list(profile.get("requirements", {}).get("deps") or []))),
    })
    if profile.get("requirements", {}).get("dotnet"):
        result["dotnet"] = profile["requirements"]["dotnet"]
    result["rating"] = {"supported": "good", "partial": "limited", "limited": "limited",
                        "unsupported": "unsupported", "untested": "unknown"}.get(
        profile.get("status", "untested"), "unknown")
    result["reasons"].append(profile.get("summary", ""))

    unsupported = profile.get("unsupported_versions") or {}
    major = catalog.version_major(path.name)
    if unsupported and major and major >= int(unsupported.get("min_major", 999)):
        result["rating"] = "unsupported"
        result["status"] = "unsupported"
        result["reasons"].append(unsupported.get("reason", "This version is known not to work."))


def assess(path: str | Path) -> Assessment:
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(str(path))
    kind = file_kind(path)
    profile = catalog.match(path.name)
    applied = ""
    size = path.stat().st_size
    result = Assessment({
        "file": str(path), "filename": path.name, "kind": kind, "size": size,
        "profile_id": profile["id"] if profile else "",
        "name": profile["name"] if profile else _clean_name(path),
        "vendor": profile.get("vendor", "") if profile else "",
        "category": profile.get("category", "other") if profile else "other",
        "architecture": "", "bits": 0, "subsystem": "", "dotnet": "",
        "requirements": [], "requirement_labels": [], "warnings": [], "reasons": [],
        "rating": "unknown", "status": "untested", "summary": "",
        "recommended_winver": "win10", "dxvk": True, "deps": [], "silent_args": [],
        "exe_names": [], "workarounds": [], "alternatives": [], "notes": "",
        "tested": [], "website": "", "pe": {}, "msix": {},
    })

    if kind in {"exe", "dll"}:
        try:
            info = pe.parse(path)
        except pe.PEError as exc:
            result["warnings"].append(f"Could not read the Windows headers: {exc}")
            result["rating"] = "unsupported"
            result["reasons"].append("The file is not a valid Windows PE image.")
            return result
        result["pe"] = info.as_dict()
        if not profile:
            hint = info.product_name or info.file_description
            if hint.strip().lower() in PACKER_NAMES:
                # Self-extracting wrappers carry the packer's own version
                # resource; it says nothing about the application inside.
                hint = ""
            if hint:
                profile = catalog.match(path.name, hint)
                if profile:
                    _apply_profile(result, profile, path)
                    applied = profile["id"]
        result["architecture"] = info.machine
        result["bits"] = info.bits
        result["subsystem"] = info.subsystem
        if info.dotnet:
            result["dotnet"] = info.dotnet_version or "present"
        needs, labels = _requirements_from_imports(info.imports)
        result["deps"] = needs
        result["requirements"] = labels
        result["requirement_labels"] = labels
        if info.bits == 32:
            result["warnings"].append("32-bit installer: Wine's WoW64 mode handles it on 64-bit systems.")
        if info.is_driver:
            result["rating"] = "unsupported"
            result["reasons"].append("Kernel drivers cannot run under Wine.")
        marker = _scan_anti_cheat(path)
        if marker:
            result["rating"] = "unsupported"
            result["reasons"].append(
                f"{marker} anti-cheat software is embedded in this installer and cannot run under Wine.")
    elif kind == "msi":
        result["architecture"] = "unknown"
        result["warnings"].append("MSI installers are run with Wine's msiexec; 64-bit components depend on the prefix.")
    elif kind == "msix":
        result["msix"] = _msix_manifest(path)
        result["rating"] = "unsupported"
        result["reasons"].append("MSIX/AppX packages are not supported by Wine; use the vendor's EXE installer.")
    elif kind == "batch":
        result["architecture"] = "unknown"
        result["warnings"].append("Batch files run inside a Wine prefix with cmd.exe; review the script first.")
    elif kind == "registry":
        result["architecture"] = "unknown"
        result["warnings"].append("Registry files are merged into a prefix with regedit.")
    elif kind == "dll":
        result["architecture"] = "unknown"

    if profile and applied != profile["id"]:
        _apply_profile(result, profile, path)

    # Anything without a profile stays honestly untested; the install is allowed
    # but the prompt says so.
    if not result["reasons"]:
        if result["rating"] == "unknown":
            result["reasons"].append("No tested profile exists for this application; install at your own risk.")
        else:
            result["reasons"].append("Basic Windows application; no special runtime detected.")

    result["install_command"] = _install_command(kind)
    result["can_install"] = kind in {"exe", "msi", "batch", "registry", "dll"}
    return result


def _scan_anti_cheat(path: Path, limit: int = 4 * 1024 * 1024) -> str:
    """Look for anti-cheat markers in the installer header section."""
    try:
        with path.open("rb") as handle:
            chunk = handle.read(limit).lower()
    except OSError:
        return ""
    for token in ANTI_CHEAT_TOKENS:
        if token.encode() in chunk:
            return {"easyanticheat": "Easy Anti-Cheat", "battleye": "BattlEye",
                    "vanguard": "Riot Vanguard", "denuvo": "Denuvo",
                    "xigncode": "XIGNCODE", "gameguard": "GameGuard"}.get(token, token)
    return ""


def _clean_name(path: Path) -> str:
    stem = path.stem
    for suffix in ("Setup", "setup", "Installer", "installer", "x64", "x86", "win64", "win32"):
        stem = stem.replace(suffix, " ")
    cleaned = " ".join(part for part in stem.replace("_", " ").replace("-", " ").split()
                       if not part.isdigit())
    return cleaned.title() or path.stem


def _install_command(kind: str) -> str:
    return {
        "msi": "msiexec /i",
        "exe": "installer",
        "batch": "cmd /c",
        "registry": "regedit /S",
        "dll": "regsvr32",
    }.get(kind, "")
