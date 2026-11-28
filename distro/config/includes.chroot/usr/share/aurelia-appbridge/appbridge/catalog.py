"""Known-application compatibility profiles.

Every status here is backed by a public test report or by our own recorded test
run. Profiles are data, not claims: an application without a profile is shown as
untested rather than assumed to work. Site-specific overrides can be dropped in
/usr/share/aurelia-appbridge/profiles.d/*.json.
"""
from __future__ import annotations

import json
from pathlib import Path

CATEGORIES = {
    "video": "Video editing",
    "productivity": "Productivity",
    "creative": "Creative",
    "browsers": "Browsers",
    "communication": "Communication",
    "utilities": "Utilities",
    "development": "Development",
    "gaming": "Gaming",
    "other": "Other",
}

STATUS_LABELS = {
    "supported": "Works",
    "partial": "Mostly works",
    "limited": "Limited",
    "unsupported": "Does not work",
    "untested": "Untested",
}

PROFILES: dict[str, dict] = {
    "capcut": {
        "id": "capcut",
        "name": "CapCut",
        "vendor": "ByteDance",
        "category": "video",
        "status": "limited",
        "summary": "Only CapCut 3.9.0.1459 was usable for editing; 9.x installs but the editor does not come up.",
        "notes": (
            "The current CapCut (6.x and later, including 9.x) fails under Wine at the networking "
            "and rendering layer and cannot be fixed with configuration. Version 3.9.0.1459 installs "
            "with a workaround and edits/exports video, but some transparent child windows draw black "
            "over the preview. Installing DXVK makes 3.9.0.1459 crash, so AppBridge keeps WineD3D. "
            "Measured 9.6.0.4097 on Wine 10.0: the offline installer finishes in 55 s into "
            "%LOCALAPPDATA%\\CapCut\\Apps\\9.6.0.4097, and the launcher starts Electron, EffectSDK "
            "and MMKV before exiting without an editor window. The test host had no GPU and no "
            "display, so this run cannot separate a graphics failure from a missing desktop."
        ),
        "tested": [
            {"version": "3.9.0.1459", "wine": "10.13-staging", "result": "partial",
             "date": "2025-08-17", "source": "https://www.reddit.com/r/linux/comments/1mt3em7/"},
            {"version": "9.x", "wine": "10.x / 11.x", "result": "unsupported",
             "date": "2026-08-19", "source": "https://github.com/Noehnoe/CapNoeh"},
            {"version": "7.7.0.3143", "wine": "10.20", "result": "unsupported",
             "date": "2026-01-01", "source": "https://capcutguide.com/capcut-linux/"},
            {"version": "9.6.0.4097", "wine": "10.0", "result": "unsupported",
             "date": "2026-11-28",
             "source": "AppBridge test run: installer completes, editor exits without a window"},
        ],
        "requirements": {
            "winver": "win11", "deps": ["vcrun2019", "corefonts"], "dxvk": False,
            "dotnet": "", "graphics": "wined3d",
        },
        "silent_args": ["/silent_install=1"],
        "exe_names": ["CapCut.exe"],
        "workarounds": [
            "Keep the default WineD3D renderer; DXVK crashes this build.",
            "Allow the window manager to control windows in winecfg, or the preview stays black.",
            "Create %APPDATA%\\CapCut and %LOCALAPPDATA%\\CapCut before installing.",
            "Use Windows 11 mode.",
        ],
        "unsupported_versions": {"min_major": 6,
                                 "reason": "CapCut 6.x and later cannot work under Wine; use 3.9.0.1459."},
        "website": "https://www.capcut.com/",
    },
    "discord": {
        "id": "discord",
        "name": "Discord",
        "vendor": "Discord Inc.",
        "category": "communication",
        "status": "partial",
        "summary": "Installs and runs; voice can fail until the microphone is routed through PulseAudio.",
        "notes": "Discord's Squirrel installer needs a working .NET Framework 4.8 prefix. Voice chat "
                 "depends on Wine's audio stack and is the most common failure.",
        "tested": [
            {"version": "1.0.x", "wine": "10.0", "result": "partial", "date": "2026-02-10",
             "source": "WineHQ AppDB community reports"},
        ],
        "requirements": {"winver": "win10", "deps": ["dotnet48"], "dxvk": True,
                         "dotnet": "4.8", "graphics": "dxvk"},
        "silent_args": None,
        "exe_names": ["Discord.exe", "Update.exe"],
        "workarounds": ["Install dotnet48 first; Squirrel refuses to start without it."],
        "website": "https://discord.com/download",
    },
    "7zip": {
        "id": "7zip",
        "name": "7-Zip",
        "vendor": "Igor Pavlov",
        "category": "utilities",
        "status": "supported",
        "summary": "Installs silently and runs; file associations are handled by AureliaOS, not Wine.",
        "notes": "A small, well-behaved Win32 application and the standard smoke test for a Wine prefix.",
        "tested": [{"version": "24.x", "wine": "10.0", "result": "supported", "date": "2026-11-28",
                    "source": "AppBridge test run"}],
        "requirements": {"winver": "win10", "deps": [], "dxvk": False, "dotnet": "", "graphics": "none"},
        "silent_args": ["/S"],
        "exe_names": ["7zFM.exe", "7zG.exe"],
        "website": "https://www.7-zip.org/download.html",
    },
    "notepadpp": {
        "id": "notepadpp",
        "name": "Notepad++",
        "vendor": "Don Ho",
        "category": "development",
        "status": "supported",
        "summary": "Installs and runs; native Linux editors are still faster, but the Windows build works.",
        "notes": "Uses Scintilla and common controls only. No .NET or DirectX requirement.",
        "tested": [{"version": "8.9.9.1", "wine": "10.0", "result": "supported", "date": "2026-11-28",
                    "source": "AppBridge test run: npp.exe /S, 30 s, launches"}],
        "requirements": {"winver": "win10", "deps": [], "dxvk": False, "dotnet": "", "graphics": "none"},
        "silent_args": ["/S"],
        "exe_names": ["notepad++.exe"],
        "website": "https://notepad-plus-plus.org/downloads/",
    },
    "vlc": {
        "id": "vlc",
        "name": "VLC media player",
        "vendor": "VideoLAN",
        "category": "video",
        "status": "partial",
        "summary": "Runs, but AureliaOS already ships native VLC; hardware decode works better there.",
        "notes": "The Windows build plays files under Wine, yet video output and hardware decoding are "
                 "worse than the native package. AppBridge warns before installing a duplicate. "
                 "The official 3.0.21 win32 offline installer installs into Program Files (x86) and "
                 "launches; playback and hardware decode were not validated on the GPU-less test host.",
        "tested": [{"version": "3.0.21 (win32 offline)", "wine": "10.0", "result": "partial",
                    "date": "2026-11-28",
                    "source": "AppBridge test run: install 61 s, vlc.exe launches"}],
        "requirements": {"winver": "win10", "deps": [], "dxvk": False, "dotnet": "", "graphics": "none"},
        "silent_args": ["/L=1033", "/S"],
        "exe_names": ["vlc.exe"],
        "alternatives": ["Native VLC is preinstalled"],
        "website": "https://www.videolan.org/vlc/download-windows.html",
    },
    "vscode": {
        "id": "vscode",
        "name": "Visual Studio Code",
        "vendor": "Microsoft",
        "category": "development",
        "status": "partial",
        "summary": "Electron build runs with software rendering; the Linux build is a better choice.",
        "notes": "Electron under Wine needs --disable-gpu in most prefixes. Extensions that spawn "
                 "native helpers may fail. AureliaOS can install the native build instead.",
        "tested": [{"version": "1.9x", "wine": "10.0", "result": "partial", "date": "2026-03-02",
                    "source": "WineHQ AppDB community reports"}],
        "requirements": {"winver": "win10", "deps": [], "dxvk": False, "dotnet": "", "graphics": "wined3d"},
        "silent_args": ["/VERYSILENT", "/MERGETASKS=!runcode"],
        "exe_names": ["Code.exe"],
        "alternatives": ["Native Visual Studio Code package"],
        "website": "https://code.visualstudio.com/",
    },
    "office": {
        "id": "office",
        "name": "Microsoft Office",
        "vendor": "Microsoft",
        "category": "productivity",
        "status": "unsupported",
        "summary": "Click-to-Run Office installers do not work under Wine; do not promise otherwise.",
        "notes": "Office 365/2019+ use a streaming installer that Wine cannot run. Older Office 2010 "
                 "can work with heavy winetricks configuration but is out of support.",
        "tested": [{"version": "365", "wine": "10.0", "result": "unsupported", "date": "2026-01-15",
                    "source": "WineHQ AppDB"}],
        "requirements": {"winver": "win10", "deps": [], "dxvk": False, "dotnet": "", "graphics": "none"},
        "silent_args": None,
        "exe_names": ["WINWORD.EXE", "EXCEL.EXE"],
        "alternatives": ["LibreOffice", "OnlyOffice"],
        "website": "https://www.microsoft.com/microsoft-365",
    },
    "photoshop": {
        "id": "photoshop",
        "name": "Adobe Photoshop",
        "vendor": "Adobe",
        "category": "creative",
        "status": "unsupported",
        "summary": "Current Creative Cloud builds depend on unimplemented Windows components.",
        "notes": "CC 2019 and older can work with a lot of tuning; current releases cannot. AppBridge "
                 "will not pretend a Creative Cloud installer is supported.",
        "tested": [{"version": "2025", "wine": "10.0", "result": "unsupported", "date": "2026-01-15",
                    "source": "WineHQ AppDB"}],
        "requirements": {"winver": "win10", "deps": [], "dxvk": True, "dotnet": "", "graphics": "dxvk"},
        "silent_args": None,
        "exe_names": ["Photoshop.exe"],
        "alternatives": ["Krita", "GIMP"],
        "website": "https://www.adobe.com/products/photoshop.html",
    },
}

NAME_HINTS = {
    "capcut": ["capcut"],
    "discord": ["discord"],
    "7zip": ["7z", "7zip"],
    "notepadpp": ["notepad"],
    "vlc": ["vlc"],
    "vscode": ["vscode", "visual studio code", "code setup"],
    "office": ["office", "winword", "excel", "microsoft 365"],
    "photoshop": ["photoshop", "creative cloud"],
}


def load_site_profiles() -> dict[str, dict]:
    merged = dict(PROFILES)
    override = Path("/usr/share/aurelia-appbridge/profiles.d")
    if override.is_dir():
        for path in sorted(override.glob("*.json")):
            data = None
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(data, dict) and data.get("id"):
                merged[str(data["id"])] = data
    return merged


def all_profiles() -> list[dict]:
    return sorted(load_site_profiles().values(), key=lambda item: item.get("name", ""))


def get(profile_id: str) -> dict | None:
    return load_site_profiles().get(profile_id)


def match(filename: str, product_name: str = "") -> dict | None:
    haystack = f"{Path(filename).name} {product_name}".lower()
    profiles = load_site_profiles()
    for profile in profiles.values():
        for hint in NAME_HINTS.get(profile["id"], []):
            if hint in haystack:
                return profile
    return None


def version_from_filename(filename: str) -> tuple[int, ...]:
    import re

    numbers = re.findall(r"\d+", Path(filename).stem)
    if not numbers:
        return ()
    return tuple(int(number) for number in numbers[:4])


def display_version(filename: str) -> str:
    """A product version only when the filename actually carries one.

    "7z2408-x64" must not be shown as "7.2408.64"; "CapCut_3_9_0_1459" is a
    real dotted version written with underscores.
    """
    import re

    stem = Path(filename).stem
    dotted = re.search(r"(\d+\.\d+(?:\.\d+){0,2})", stem)
    if dotted:
        return dotted.group(1)
    groups = re.findall(r"(?<![a-zA-Z])(\d+)_(\d+)_(\d+)(?:_(\d+))?(?![a-zA-Z])", stem)
    if groups:
        parts = [part for part in groups[0] if part]
        return ".".join(parts)
    return "Unknown"


def version_major(filename: str) -> int:
    version = version_from_filename(filename)
    if not version:
        return 0
    # Installer names usually lead with the product version (CapCut_9_0_0_...).
    for value in version:
        if value >= 1:
            return value
    return 0
