#!/usr/bin/env python3
"""Static validation for the AURELIA OS image profile.

This does not replace an Ubuntu 26.04 live-build, Plasma runtime, Calamares
install test, or QEMU boot. It catches broken package names, JSON/YAML/INI
syntax, shell syntax, JavaScript syntax, malformed QML delimiters and missing
branding payloads before a multi-minute ISO build.
"""
from __future__ import annotations

import configparser
import json
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
INCLUDE = ROOT / "config" / "includes.chroot"
ERRORS: list[str] = []
CHECKS = 0
LEAN_FORBIDDEN = {
    "libreoffice",
    "libreoffice-writer",
    "libreoffice-calc",
    "kdeconnect",
    "filelight",
    "breeze-gtk-theme",
    "kde-config-gtk-style",
    "plasma-discover-notifier",
    "plasma-discover-backend-snap",
    "xorriso",
    "snapd",
}


def fail(message: str) -> None:
    ERRORS.append(message)


def passed(message: str) -> None:
    global CHECKS
    CHECKS += 1
    print(f"  ok  {message}")


def files(pattern: str = "*") -> list[Path]:
    result = []
    for path in ROOT.rglob(pattern):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT)
        if rel.parts and rel.parts[0] in {"build", "cache", "chroot", "binary", ".git"}:
            continue
        if any(part in {"build", "cache", "chroot", "binary"} for part in rel.parts):
            continue
        result.append(path)
    return sorted(result)


def check_json() -> None:
    for path in files("*.json"):
        try:
            json.loads(path.read_text(encoding="utf-8"))
            passed(f"JSON {path.relative_to(ROOT)}")
        except Exception as exc:  # noqa: BLE001 - report exact parser error
            fail(f"JSON {path.relative_to(ROOT)}: {exc}")


def check_yaml() -> None:
    for path in files("*.conf") + files("*.desc"):
        rel = path.relative_to(ROOT)
        if "etc/calamares" not in rel.parts:
            continue
        try:
            yaml.safe_load(path.read_text(encoding="utf-8"))
            passed(f"YAML {rel}")
        except Exception as exc:  # noqa: BLE001
            fail(f"YAML {rel}: {exc}")


def check_ini() -> None:
    names = {"kdeglobals", "plasmarc", "kwinrc", "theme.conf"}
    for path in files():
        rel = path.relative_to(ROOT)
        if path.suffix not in {".desktop", ".colors"} and path.name not in names:
            continue
        parser = configparser.ConfigParser(interpolation=None, strict=False)
        try:
            parser.read_string(path.read_text(encoding="utf-8"))
            passed(f"INI {rel}")
        except Exception as exc:  # noqa: BLE001
            fail(f"INI {rel}: {exc}")


def check_shell() -> None:
    shell_paths = []
    for candidate in [ROOT / "auto" / "config", ROOT / "auto" / "build", ROOT / "auto" / "clean"]:
        if candidate.exists():
            shell_paths.append(candidate)
    shell_paths += list((ROOT / "scripts").glob("*.sh"))
    shell_paths += list((ROOT / "config" / "hooks").rglob("*.hook.chroot"))
    shell_paths += [
        INCLUDE / "usr/libexec/aurelia/aurelia-flatpak-setup",
        INCLUDE / "usr/libexec/aurelia/aurelia-first-login",
        INCLUDE / "usr/libexec/aurelia/aurelia-installer",
        INCLUDE / "usr/bin/apex",
        INCLUDE / "usr/bin/aurelia-setup",
        INCLUDE / "usr/libexec/aurelia/aurelia-setup-first-run",
        INCLUDE / "usr/libexec/aurelia/aurelia-auto-theme",
        INCLUDE / "usr/libexec/aurelia/aurelia-firstboot-check",
        INCLUDE / "usr/libexec/aurelia/aurelia-boot-guard",
        INCLUDE / "usr/libexec/aurelia/aurelia-recovery",
        INCLUDE / "usr/libexec/aurelia/aurelia-update-guard",
        INCLUDE / "usr/bin/aurelia-backup",
        INCLUDE / "etc/grub.d/41_aurelia_recovery",
        INCLUDE / "usr/bin/aurelia-migration",
        INCLUDE / "usr/bin/aurelia-backup",
    ]
    for path in sorted(set(shell_paths)):
        if not path.exists():
            fail(f"shell script missing: {path.relative_to(ROOT)}")
            continue
        result = subprocess.run(
            ["bash", "-n", str(path)],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode:
            fail(f"shell {path.relative_to(ROOT)}: {result.stderr.strip()}")
        else:
            passed(f"shell {path.relative_to(ROOT)}")


def check_python() -> None:
    for path in files("*.py"):
        try:
            compile(path.read_text(encoding="utf-8"), str(path), "exec")
            passed(f"Python {path.relative_to(ROOT)}")
        except Exception as exc:  # noqa: BLE001
            fail(f"Python {path.relative_to(ROOT)}: {exc}")


def check_js() -> None:
    node = shutil.which("node")
    layouts = list(INCLUDE.rglob("org.kde.plasma.desktop-layout.js"))
    if not layouts:
        fail("no Plasma layout.js found")
        return
    if not node:
        fail("Node.js is required to check layout.js")
        return
    for path in layouts:
        result = subprocess.run(
            [node, "--check", str(path)],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode:
            fail(f"JavaScript {path.relative_to(ROOT)}: {result.stderr.strip()}")
        else:
            passed(f"JavaScript {path.relative_to(ROOT)}")


def strip_qml_strings_and_comments(source: str) -> str:
    out: list[str] = []
    i = 0
    state = "code"
    quote = ""
    while i < len(source):
        ch = source[i]
        nxt = source[i + 1] if i + 1 < len(source) else ""
        if state == "code":
            if ch == "/" and nxt == "/":
                state = "line-comment"
                i += 2
                continue
            if ch == "/" and nxt == "*":
                state = "block-comment"
                i += 2
                continue
            if ch in "\"'":
                state = "string"
                quote = ch
                i += 1
                continue
            out.append(ch)
            i += 1
        elif state == "line-comment":
            if ch == "\n":
                state = "code"
                out.append(ch)
            i += 1
        elif state == "block-comment":
            if ch == "*" and nxt == "/":
                state = "code"
                i += 2
            else:
                i += 1
        else:  # string
            if ch == "\\":
                i += 2
            elif ch == quote:
                state = "code"
                i += 1
            else:
                i += 1
    return "".join(out)


def check_qml() -> None:
    pairs = {")": "(", "]": "[", "}": "{"}
    for path in files("*.qml"):
        source = strip_qml_strings_and_comments(path.read_text(encoding="utf-8"))
        stack: list[str] = []
        problem = ""
        for ch in source:
            if ch in "([{":
                stack.append(ch)
            elif ch in ")]}":
                if not stack or stack[-1] != pairs[ch]:
                    problem = f"unmatched {ch}"
                    break
                stack.pop()
        if not problem and stack:
            problem = f"unclosed {stack[-1]}"
        if problem:
            fail(f"QML {path.relative_to(ROOT)}: {problem}")
        else:
            passed(f"QML delimiters {path.relative_to(ROOT)}")


def check_required_payload() -> None:
    required = [
        "usr/share/plasma/look-and-feel/org.aurelia.solstice/metadata.json",
        "usr/share/plasma/look-and-feel/org.aurelia.solstice/contents/defaults",
        "usr/share/plasma/look-and-feel/org.aurelia.solstice/contents/layouts/org.kde.plasma.desktop-layout.js",
        "usr/share/plasma/plasmoids/org.aurelia.clock/metadata.json",
        "usr/share/plasma/plasmoids/org.aurelia.clock/contents/ui/main.qml",
        "usr/share/plasma/plasmoids/org.aurelia.calendar/metadata.json",
        "usr/share/plasma/plasmoids/org.aurelia.calendar/contents/ui/main.qml",
        "usr/share/color-schemes/Aurelia.colors",
        "usr/share/wallpapers/AureliaSolstice/contents/images/3840x2160.png",
        "usr/share/wallpapers/AureliaIvory/contents/images/3840x2160.png",
        "usr/share/sddm/themes/aurelia/Main.qml",
        "usr/share/sddm/themes/aurelia/background.png",
        "usr/share/fonts/truetype/aurelia/PlayfairDisplay.ttf",
        "usr/share/fonts/truetype/aurelia/OFL.txt",
        "usr/share/applications/install-aurelia.desktop",
        "usr/share/applications/apex.desktop",
        "usr/share/apex/apex.py",
        "usr/bin/apex",
        "usr/share/aurelia-setup/aurelia-setup.py",
        "usr/share/aurelia-migration/aurelia_migration.py",
        "usr/share/aurelia-migration/aurelia-migration.py",
        "usr/share/aurelia-migration/app_catalog.json",
        "usr/share/aurelia-backup/aurelia_backup.py",
        "usr/share/aurelia-backup/aurelia-backup.py",
        "usr/bin/aurelia-setup",
        "usr/bin/aurelia-migration",
        "usr/bin/aurelia-backup",
        "usr/share/applications/aurelia-migration.desktop",
        "usr/share/applications/aurelia-backup.desktop",
        "usr/libexec/aurelia/aurelia-oobe-apply",
        "usr/libexec/aurelia/aurelia-oobe-rename",
        "usr/libexec/aurelia/aurelia-auto-theme",
        "etc/systemd/system/aurelia-oobe-rename.service",
        "usr/share/applications/aurelia-setup.desktop",
        "usr/share/aurelia-setup/oobe/__init__.py",
        "usr/share/aurelia-setup/oobe/app.py",
        "usr/share/aurelia-setup/oobe/pages.py",
        "usr/share/aurelia-setup/oobe/pages2.py",
        "usr/share/aurelia-setup/oobe/state.py",
        "usr/share/aurelia-setup/oobe/system.py",
        "usr/share/aurelia-setup/oobe/theme.py",
        "usr/bin/aurelia-appbridge",
        "usr/share/aurelia-appbridge/aurelia-appbridge.py",
        "usr/share/aurelia-appbridge/appbridge/__init__.py",
        "usr/share/aurelia-appbridge/appbridge/pe.py",
        "usr/share/aurelia-appbridge/appbridge/detect.py",
        "usr/share/aurelia-appbridge/appbridge/wine.py",
        "usr/share/aurelia-appbridge/appbridge/installer.py",
        "usr/share/aurelia-appbridge/appbridge/library.py",
        "usr/share/aurelia-appbridge/appbridge/ui.py",
        "usr/share/aurelia-appbridge/icons/windows-app.svg",
        "usr/share/applications/aurelia-appbridge.desktop",
        "usr/share/applications/aurelia-appbridge-installer.desktop",
        "usr/share/mime/packages/aurelia-appbridge.xml",
        "usr/libexec/aurelia/aurelia-firstboot-check",
        "usr/libexec/aurelia/aurelia-boot-guard",
        "usr/libexec/aurelia/aurelia-recovery",
        "usr/libexec/aurelia/aurelia-update-guard",
        "etc/apt/apt.conf.d/90aurelia-update-guard",
        "etc/systemd/system/aurelia-firstboot.service",
        "etc/systemd/system/aurelia-boot-guard.service",
        "etc/systemd/system/aurelia-boot-success.service",
        "etc/systemd/system/aurelia-recovery.service",
        "etc/grub.d/41_aurelia_recovery",
        "usr/share/plymouth/themes/aurelia/aurelia.plymouth",
        "usr/share/plymouth/themes/aurelia/aurelia.script",
        "usr/share/plymouth/themes/aurelia-light/aurelia-light.plymouth",
        "usr/share/plymouth/themes/aurelia-light/aurelia-light.script",
        "etc/xdg/autostart/aurelia-setup.desktop",
        "usr/share/icons/hicolor/512x512/apps/apex.png",
        "usr/libexec/aurelia/aurelia-setup-first-run",
        "usr/libexec/aurelia/aurelia-first-login",
        "usr/libexec/aurelia/aurelia-installer",
        "etc/calamares/settings.conf",
        "etc/calamares/branding/aurelia/branding.desc",
        "etc/calamares/modules/unpackfsc.conf",
        "etc/calamares/modules/bootloader.conf",
        "etc/calamares/modules/mount.conf",
        "etc/default/grub",
    ]
    for rel in required:
        path = INCLUDE / rel
        if path.is_file() and path.stat().st_size > 0:
            passed(f"payload {rel}")
        else:
            fail(f"missing or empty payload: {rel}")

    for rel in ["auto/config", "auto/build", "auto/clean"]:
        path = ROOT / rel
        if path.is_file():
            passed(f"live-build entrypoint {rel}")
        else:
            fail(f"missing live-build entrypoint: {rel}")


def check_branding_and_installer() -> None:
    branding = yaml.safe_load(
        (INCLUDE / "etc/calamares/branding/aurelia/branding.desc").read_text(encoding="utf-8")
    )
    if not isinstance(branding.get("style"), dict):
        fail("Calamares branding.desc must contain a style map")
    else:
        passed("Calamares 3.3 style map")
    if branding.get("componentName") != "aurelia":
        fail("Calamares componentName must be aurelia")
    else:
        passed("Calamares componentName")
    # Calamares 3.3 branding rejects a profile with no slideshow key and the
    # installer exits before the first page (build 16 regression).
    slideshow = branding.get("slideshow")
    if slideshow is None:
        fail("Calamares branding.desc must contain the required slideshow key")
    else:
        branding_dir = INCLUDE / "etc/calamares/branding/aurelia"
        entries = slideshow if isinstance(slideshow, list) else [slideshow]
        if not entries:
            fail("Calamares branding slideshow list must not be empty")
        for entry in entries:
            if not isinstance(entry, str) or not (branding_dir / entry).is_file():
                fail(f"Calamares branding slideshow asset is missing: {entry}")
                break
        else:
            passed("Calamares branding slideshow")

    settings = yaml.safe_load(
        (INCLUDE / "etc/calamares/settings.conf").read_text(encoding="utf-8")
    )
    sequence = settings.get("sequence", [])
    exec_steps = []
    for phase in sequence:
        if isinstance(phase, dict) and "exec" in phase:
            exec_steps.extend(phase["exec"])
    for required in ["partition", "mount", "unpackfsc", "bootloader", "umount"]:
        if required not in exec_steps:
            fail(f"Calamares sequence is missing {required}")
        else:
            passed(f"Calamares sequence {required}")
    if "unpackfs" in exec_steps:
        fail("Calamares sequence must use unpackfsc, not unpackfs")
    if settings.get("hide-back-and-next-during-exec") is None:
        fail("Calamares 3.3 requires hide-back-and-next-during-exec")
    if settings.get("quit-at-end") is None:
        fail("Calamares 3.3 requires quit-at-end")

    unpack = yaml.safe_load(
        (INCLUDE / "etc/calamares/modules/unpackfsc.conf").read_text(encoding="utf-8")
    )
    if unpack.get("source") != "/cdrom/casper/filesystem.squashfs":
        fail("unpackfsc source must be /cdrom/casper/filesystem.squashfs")
    if unpack.get("sourcefs") != "squashfs":
        fail("unpackfsc sourcefs must be squashfs")
    if unpack.get("destination") != "/":
        fail('unpackfsc destination must be "/" (not empty)')
    else:
        passed("unpackfsc flat configuration")

    # Calamares 3.3.14 queues only CreatePartitionTableJob for the default
    # erase-disk layout when partitionLayout is absent, so the install has no
    # root filesystem (build 16 install test).
    partition_conf = yaml.safe_load(
        (INCLUDE / "etc/calamares/modules/partition.conf").read_text(encoding="utf-8")
    )
    partition_layout = partition_conf.get("partitionLayout")
    if not isinstance(partition_layout, list) or not partition_layout:
        fail("Calamares partition.conf must declare partitionLayout")
    elif not any(
        isinstance(entry, dict) and entry.get("mountPoint") == "/" for entry in partition_layout
    ):
        fail("Calamares partitionLayout must contain a root partition at /")
    else:
        passed("Calamares explicit partition layout")

    users_conf = yaml.safe_load(
        (INCLUDE / "etc/calamares/modules/users.conf").read_text(encoding="utf-8")
    )
    libpwquality = (users_conf.get("passwordRequirements") or {}).get("libpwquality")
    if libpwquality and "cracklib-runtime" not in package_names():
        fail("Calamares libpwquality checks need cracklib-runtime in a package list")
    else:
        passed("Calamares password dictionary package present")

    layout = (
        INCLUDE / "usr/share/plasma/look-and-feel/org.aurelia.solstice/contents/layouts/org.kde.plasma.desktop-layout.js"
    ).read_text(encoding="utf-8")
    for token in ["org.kde.plasma.kickoff", "org.kde.plasma.icontasks", "org.kde.plasma.systemtray", "org.kde.plasma.digitalclock", "org.kde.plasma.showdesktop", "apex.desktop", "aurelia-logo"]:
        if token not in layout:
            fail(f"Plasma layout missing {token}")
        else:
            passed(f"Plasma layout token {token}")
    # The first-login desktop is a plain wallpaper with one full-width bottom
    # taskbar, like a standard Windows desktop. The large desktop cards (custom
    # clock and calendar, media controller, notes, weather, system monitor) and
    # the global menu are deliberately not placed by the layout script; the
    # applets stay installed and available from the widget explorer.
    for token in ["org.aurelia.clock", "org.aurelia.calendar", "org.kde.plasma.mediacontroller", "org.kde.plasma.appmenu", "org.kde.plasma.notes", "org.kde.plasma.weather", "org.kde.plasma.systemmonitor"]:
        if token in layout:
            fail(f"Plasma layout must not place {token}")
        else:
            passed(f"Plasma layout omits {token}")
    if "\"favorites\"" not in layout:
        fail("Plasma layout must configure Kickoff favorites")
    if "install-aurelia.desktop" in layout:
        fail("installer must not be pinned for installed users")


def check_images() -> None:
    try:
        from PIL import Image
    except Exception as exc:  # noqa: BLE001
        fail(f"Pillow unavailable, cannot verify images: {exc}")
        return
    expected = {
        "usr/share/wallpapers/AureliaSolstice/contents/images/3840x2160.png": (3840, 2160),
        "usr/share/wallpapers/AureliaIvory/contents/images/3840x2160.png": (3840, 2160),
        "usr/share/icons/hicolor/512x512/apps/apex.png": (512, 512),
        "usr/share/sddm/themes/aurelia/background.png": (1920, 1080),
        "etc/calamares/branding/aurelia/background.png": (1920, 1080),
        "boot/grub/themes/aurelia/background.png": (1920, 1080),
    }
    for rel, size in expected.items():
        path = INCLUDE / rel
        try:
            with Image.open(path) as image:
                actual = image.size
            if actual != size:
                fail(f"image {rel} is {actual}, expected {size}")
            else:
                passed(f"image {rel} {actual[0]}x{actual[1]}")
        except Exception as exc:  # noqa: BLE001
            fail(f"image {rel}: {exc}")


def package_names() -> list[str]:
    names: list[str] = []
    for path in sorted((ROOT / "config" / "package-lists").glob("*.list.chroot")):
        for line in path.read_text(encoding="utf-8").splitlines():
            entry = line.split("#", 1)[0].strip()
            if entry:
                names.append(entry.split()[0])
    return names


def check_lean_policy() -> None:
    names = package_names()
    blocked = sorted(set(names) & LEAN_FORBIDDEN)
    if blocked:
        fail(f"lean policy forbids: {', '.join(blocked)}")
    else:
        passed("lean package policy has no optional bloat packages")

    duplicates = sorted({name for name in names if names.count(name) > 1})
    if duplicates:
        fail(f"duplicate package entries: {', '.join(duplicates)}")
    else:
        passed("package lists contain no duplicate entries")

    config = (ROOT / "auto" / "config").read_text(encoding="utf-8")
    if "--apt-recommends false" not in config:
        fail("auto/config must disable APT recommends")
    else:
        passed("APT recommends are disabled")


def check_packages() -> None:
    index = ROOT / "build" / "package-index" / "available.txt"
    if not index.exists():
        print("  --  package index not present; package-name check skipped")
        return
    available = {line.strip() for line in index.read_text(encoding="utf-8").splitlines() if line.strip()}
    requested: set[str] = set()
    for path in (ROOT / "config" / "package-lists").glob("*.list.chroot"):
        for line in path.read_text(encoding="utf-8").splitlines():
            name = line.split("#", 1)[0].strip()
            if name:
                requested.add(name.split()[0])
    missing = sorted(requested - available)
    if missing:
        fail(f"package(s) absent from resolute archive: {', '.join(missing)}")
    else:
        passed(f"all {len(requested)} package names exist in resolute archive")


def check_apex() -> None:
    source = (INCLUDE / "usr/share/apex/apex.py").read_text(encoding="utf-8")
    for token in (
        "QWebEngineView",
        "QWebEngineProfile",
        "setUrlRequestInterceptor",
        "new_tab_html",
        "DownloadState",
        "apex.db",
        "unique_download_path",
        "downloadRequested",
    ):
        if token not in source:
            fail(f"Apex source is missing {token}")
        else:
            passed(f"Apex token {token}")
    launcher = (INCLUDE / "usr/bin/apex").read_text(encoding="utf-8")
    if "/usr/share/apex/apex.py" not in launcher:
        fail("Apex launcher does not invoke the installed application")
    else:
        passed("Apex launcher target")
    if "QTWEBENGINE_CHROMIUM_FLAGS" not in launcher:
        fail("Apex launcher lacks the software-rendering fallback")
    else:
        passed("Apex software-rendering fallback")


def check_setup_app() -> None:
    package = INCLUDE / "usr/share/aurelia-setup"
    entry = (package / "aurelia-setup.py").read_text(encoding="utf-8")
    modules = {path.name: path.read_text(encoding="utf-8") for path in (package / "oobe").glob("*.py")}
    everything = entry + "\n".join(modules.values())
    for token in ("SetupWindow", "STEPS", "aurelia-oobe-apply", "aurelia-setup-complete",
                  "recovery_name", "MIGRATION_APP", "BACKUP_APP"):
        if token not in everything:
            fail(f"AURELIA setup source is missing {token}")
        else:
            passed(f"AURELIA setup token {token}")
    # Fifteen screens, in order, each backed by a real page class.
    expected_pages = ("WelcomePage", "LanguagePage", "KeyboardPage", "NetworkPage", "LicensePage",
                      "AccountPage", "DevicePage", "ImportPage", "PersonalizePage", "PrivacyPage",
                      "AiPage", "GamingPage", "WindowsPage", "InstallPage", "FinishPage")
    for name in expected_pages:
        if f"class {name}" not in modules.get("pages.py", "") + modules.get("pages2.py", ""):
            fail(f"setup screen {name} is missing")
    for token in ("plasma-apply-colorscheme", "plasma-apply-wallpaperimage", "kxkbrc",
                  "plasma-localerc", "apply_privileged", "nmcli", "windows_volumes"):
        if token not in modules.get("system.py", ""):
            fail(f"setup system integration is missing {token}")
    if "chpasswd" in everything:
        fail("the unprivileged wizard must not hash passwords itself")
    else:
        passed("password hashing stays inside the privileged helper")
    if "hostnamectl" in everything:
        fail("the unprivileged wizard must delegate hostnamectl")
    else:
        passed("privileged hostname operation is delegated")
    # The persisted state must drop the in-memory password fields.
    if 'not k.startswith("_")' not in modules.get("state.py", ""):
        fail("state persistence does not drop in-memory secret fields")
    else:
        passed("state persistence drops in-memory secret fields")
    autostart = (INCLUDE / "etc/xdg/autostart/aurelia-setup.desktop").read_text(encoding="utf-8")
    if "aurelia-setup-first-run" not in autostart:
        fail("setup autostart does not use the live-session guard")
    else:
        passed("setup autostart live-session guard")
    first_run = (INCLUDE / "usr/libexec/aurelia/aurelia-setup-first-run").read_text(encoding="utf-8")
    for token in ("aurelia-setup-complete", "oobe-complete", "--auto"):
        if token not in first_run:
            fail(f"first-run guard is missing {token}")
        else:
            passed(f"first-run guard token {token}")
    settings_entry = (INCLUDE / "usr/share/applications/aurelia-setup.desktop").read_text(encoding="utf-8")
    if "--restart" not in settings_entry:
        fail("the Settings entry does not reopen the wizard")
    else:
        passed("setup can be reopened from Settings")
    rename_unit = (INCLUDE / "etc/systemd/system/aurelia-oobe-rename.service").read_text(encoding="utf-8")
    for token in ("Before=display-manager.service", "ConditionPathExists=/var/lib/aurelia/rename.json"):
        if token not in rename_unit:
            fail(f"login rename unit is missing {token}")
        else:
            passed(f"login rename unit token {token}")


def check_appbridge() -> None:
    package = INCLUDE / "usr/share/aurelia-appbridge"
    backend = {path.name: path.read_text(encoding="utf-8")
               for path in (package / "appbridge").glob("*.py")}
    everything = "\n".join(backend.values())
    for token in ("MZ", "PE\\0\\0", "BSJB", "mscoree.dll", "vcruntime140.dll", "d3d12.dll",
                  "msiexec", "regsvr32", "WINEPREFIX", "winetricks", "vkd3d-proton",
                  "is_root", "confirm", "bwrap", "unshare-net"):
        if token not in everything:
            fail(f"AppBridge backend is missing {token}")
        else:
            passed(f"AppBridge token {token}")
    if "shell=True" in everything:
        fail("AppBridge must never run a shell command string")
    else:
        passed("AppBridge uses argument lists only")
    if "os.system" in everything:
        fail("AppBridge must not use os.system")
    else:
        passed("AppBridge does not use os.system")
    if "Aurelia AppBridge never runs Windows installers as root" not in backend["util.py"]:
        fail("AppBridge lacks the root-install refusal")
    else:
        passed("AppBridge refuses root installs")
    catalog_source = backend["catalog.py"]
    for token in ("3.9.0.1459", "min_major", "unsupported", "7-Zip", "Notepad++"):
        if token not in catalog_source:
            fail(f"compatibility catalog is missing {token}")
        else:
            passed(f"compatibility catalog records {token}")
    desktop = (INCLUDE / "usr/share/applications/aurelia-appbridge-installer.desktop").read_text(encoding="utf-8")
    for token in ("MimeType=application/x-windows-installer;", "--install-file %f", "NoDisplay=true"):
        if token not in desktop:
            fail(f"installer handler is missing {token}")
        else:
            passed(f"installer handler token {token}")
    mime = (INCLUDE / "usr/share/mime/packages/aurelia-appbridge.xml").read_text(encoding="utf-8")
    for glob in ("*.exe", "*.msi", "*.msix", "*.bat", "*.cmd", "*.reg", "*.dll"):
        if glob not in mime:
            fail(f"MIME registration is missing {glob}")
        else:
            passed(f"MIME registration {glob}")
    setup = (INCLUDE / "usr/share/aurelia-setup/oobe")
    pages2 = (setup / "pages2.py").read_text(encoding="utf-8")
    system = (setup / "system.py").read_text(encoding="utf-8")
    for token in ("Your Windows apps, on AureliaOS.", "windows_compat", "Configure later"):
        if token not in pages2:
            fail(f"first-boot Windows page is missing {token}")
        else:
            passed(f"first-boot Windows page {token}")
    for token in ("install_windows_support", "WINDOWS_COMPONENTS", "winetricks"):
        if token not in system:
            fail(f"first-boot Windows component install is missing {token}")
        else:
            passed(f"first-boot Windows component install {token}")


def check_new_systems() -> None:
    backup = (INCLUDE / "usr/share/aurelia-backup/aurelia_backup.py").read_text(encoding="utf-8")
    for token in ("restic", "snapshots", "check_repository", "restore_windows_backup",
                  "FileHistory", "write_schedule", "encrypted", "password_file"):
        if token not in backup:
            fail(f"backup backend is missing {token}")
        else:
            passed(f"backup backend token {token}")
    migration = (INCLUDE / "usr/share/aurelia-migration/aurelia_migration.py").read_text(encoding="utf-8")
    for token in ("discover_installations", "mount_installation", "install_application",
                  "import_browser_data", "store_encrypted_passwords", "copy_file_groups",
                  "application", "Windows"):
        if token not in migration:
            fail(f"migration backend is missing {token}")
        else:
            passed(f"migration backend token {token}")
    boot = (INCLUDE / "usr/libexec/aurelia/aurelia-firstboot-check").read_text(encoding="utf-8")
    for token in ("oobe-complete", "zz-aurelia-firstboot.conf", "SDDM"):
        if token not in boot:
            fail(f"first-boot detector is missing {token}")
        else:
            passed(f"first-boot detector token {token}")
    recovery = (INCLUDE / "usr/libexec/aurelia/aurelia-recovery").read_text(encoding="utf-8")
    for token in ("forcefsck", "restic", "grub-install", "update-grub", "Safe Mode"):
        if token not in recovery:
            fail(f"recovery environment is missing {token}")
        else:
            passed(f"recovery environment token {token}")
    grub = (INCLUDE / "etc/grub.d/41_aurelia_recovery").read_text(encoding="utf-8")
    for token in ("aurelia-recovery", "aurelia-safe", "aurelia.recovery=1", "nomodeset"):
        if token not in grub:
            fail(f"GRUB recovery entries are missing {token}")
        else:
            passed(f"GRUB recovery token {token}")
    plymouth = (INCLUDE / "usr/share/plymouth/themes/aurelia/aurelia.plymouth").read_text(encoding="utf-8")
    if "ModuleName=script" not in plymouth:
        fail("Plymouth is not using the branded script module")
    else:
        passed("Plymouth script module")
    guard = (INCLUDE / "usr/libexec/aurelia/aurelia-update-guard").read_text(encoding="utf-8")
    for token in ("update-in-progress", "system-config-", "/var/backups/aurelia"):
        if token not in guard:
            fail(f"update guard is missing {token}")
        else:
            passed(f"update guard token {token}")
    users = yaml.safe_load((INCLUDE / "etc/calamares/modules/users.conf").read_text(encoding="utf-8"))
    # Calamares autologin applies to the installed account and would skip the
    # password prompt forever. The OOBE login is a separate first-boot drop-in.
    if users.get("doAutologin") is not False:
        fail("installer would autologin the installed user")
    else:
        passed("installer does not autologin the installed user")
    if "loginName" in (users.get("presets") or {}):
        fail("installer presets a login name that collides with the live account")
    else:
        passed("installer leaves the login name to the user")
    cleanup = (
        INCLUDE / "etc/calamares/modules/shellprocess-targetcleanup.conf"
    ).read_text(encoding="utf-8")
    for token in ("userdel -r aurelia", "sudoers.d/90-aurelia-live", "purge -y casper"):
        if token not in cleanup:
            fail(f"target cleanup is missing {token}")
        else:
            passed(f"target cleanup removes {token}")
    for script in (INCLUDE / "usr/share/aurelia-backup/aurelia_backup.py",
                   INCLUDE / "usr/share/aurelia-migration/aurelia_migration.py"):
        result = subprocess.run([sys.executable, str(script), "--self-test"], capture_output=True, text=True, check=False)
        if result.returncode:
            fail(f"self-test {script.relative_to(ROOT)}: {(result.stderr or result.stdout).strip()}")
        else:
            passed(f"self-test {script.relative_to(ROOT)}")


def main() -> int:
    print("AURELIA static validation")
    check_json()
    check_yaml()
    check_ini()
    check_shell()
    check_python()
    check_js()
    check_qml()
    check_required_payload()
    check_branding_and_installer()
    check_apex()
    check_setup_app()
    check_appbridge()
    check_new_systems()
    check_images()
    check_lean_policy()
    check_packages()

    print()
    if ERRORS:
        print(f"FAILED: {len(ERRORS)} problem(s), {CHECKS} checks passed")
        for error in ERRORS:
            print(f"  - {error}")
        return 1
    print(f"PASS: {CHECKS} static checks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
