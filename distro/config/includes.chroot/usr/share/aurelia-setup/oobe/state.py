"""Setup state, catalogs and validation.

The state file never contains a password. It is written atomically with mode
0600 after every step so an interrupted setup resumes exactly where it stopped.
"""
from __future__ import annotations

import getpass
import json
import os
import re
import socket
import time
from pathlib import Path

APP_NAME = "AureliaOS Setup"
APP_VERSION = "3.0"
MARKER_NAME = "aurelia-setup-complete"
STATE_NAME = "setup-state.json"
CONFIG_DIR_NAME = "aurelia"
ICON_PATH = "/usr/share/icons/hicolor/512x512/apps/aurelia-logo.png"
ROOT_HELPER = "/usr/libexec/aurelia/aurelia-oobe-apply"
MIGRATION_APP = "/usr/bin/aurelia-migration"
BACKUP_APP = "/usr/bin/aurelia-backup"

LANGUAGES = [
    ("English (United States)", "en_US.UTF-8", "English"),
    ("English (United Kingdom)", "en_GB.UTF-8", "English"),
    ("English (India)", "en_IN.UTF-8", "English"),
    ("Español", "es_ES.UTF-8", "Spanish"),
    ("Français", "fr_FR.UTF-8", "French"),
    ("Deutsch", "de_DE.UTF-8", "German"),
    ("हिन्दी", "hi_IN.UTF-8", "Hindi"),
    ("Português (Brasil)", "pt_BR.UTF-8", "Portuguese"),
    ("日本語", "ja_JP.UTF-8", "Japanese"),
    ("中文（简体）", "zh_CN.UTF-8", "Chinese"),
]

COUNTRIES = [
    ("United States", "en_US.UTF-8", "America/New_York", "MM/DD/YYYY"),
    ("United Kingdom", "en_GB.UTF-8", "Europe/London", "DD/MM/YYYY"),
    ("India", "en_IN.UTF-8", "Asia/Kolkata", "DD/MM/YYYY"),
    ("Canada", "en_CA.UTF-8", "America/Toronto", "YYYY-MM-DD"),
    ("Australia", "en_AU.UTF-8", "Australia/Sydney", "DD/MM/YYYY"),
    ("Germany", "de_DE.UTF-8", "Europe/Berlin", "DD.MM.YYYY"),
    ("France", "fr_FR.UTF-8", "Europe/Paris", "DD/MM/YYYY"),
    ("Spain", "es_ES.UTF-8", "Europe/Madrid", "DD/MM/YYYY"),
    ("Netherlands", "nl_NL.UTF-8", "Europe/Amsterdam", "DD-MM-YYYY"),
    ("Japan", "ja_JP.UTF-8", "Asia/Tokyo", "YYYY/MM/DD"),
    ("Brazil", "pt_BR.UTF-8", "America/Sao_Paulo", "DD/MM/YYYY"),
    ("Singapore", "en_SG.UTF-8", "Asia/Singapore", "DD/MM/YYYY"),
]

KEYBOARDS = [
    ("English (US)", "us", "QWERTY"),
    ("English (UK)", "gb", "QWERTY"),
    ("English (India)", "in", "QWERTY"),
    ("Deutsch", "de", "QWERTZ"),
    ("Français", "fr", "AZERTY"),
    ("Español", "es", "QWERTY"),
    ("Português (Brasil)", "br", "QWERTY"),
    ("日本語", "jp", "QWERTY"),
]

THEMES = [
    ("dark", "Midnight", "AURELIA's deep forest-night palette."),
    ("light", "Ivory", "A bright, paper-white palette."),
    ("auto", "Automatic", "Follow the time of day from your location."),
]

ACCENTS = [
    ("Champagne", "214,184,120", "#D6B878"),
    ("Aurora", "73,183,228", "#49B7E4"),
    ("Sage", "134,201,164", "#86C9A4"),
    ("Ember", "214,120,96", "#D67860"),
    ("Orchid", "176,140,214", "#B08CD6"),
    ("Rose", "217,140,160", "#D98CA0"),
]

WALLPAPERS = [
    ("AureliaSolstice", "Solstice", "The default lake at first light.", "default"),
    ("AureliaAurora", "Aurora", "Green fire over a still lake.", "nature"),
    ("AureliaMidnight", "Midnight", "A quiet ridge under a full field of stars.", "night"),
    ("AureliaMountains", "Mountains", "Layered peaks in morning haze.", "nature"),
    ("AureliaAbstract", "Abstract", "Soft light in slow motion.", "abstract"),
    ("AureliaIvory", "Ivory", "Warm paper light, made for daylight.", "light"),
]
WALLPAPER_ROOT = Path("/usr/share/wallpapers")

TASKBAR_MODES = [
    ("center", "Centered", "Icons gathered at the middle of the screen."),
    ("left", "Left aligned", "Icons start at the left edge, like a classic desktop."),
    ("autohide", "Auto-hide", "The dock steps aside until you need it."),
]

PRIVACY_ITEMS = [
    ("location", "Location services", "Let apps ask for your approximate position. Off by default.", "system"),
    ("diagnostics", "Diagnostic data", "Send anonymous crash reports to help fix defects.", "system"),
    ("recommendations", "Personalised recommendations", "Use local usage patterns to suggest apps and files.", "local"),
    ("analytics", "Usage analytics", "Count which built-in apps are opened. Never leaves this computer.", "local"),
    ("microphone", "Microphone for apps", "Allow applications to request the microphone.", "system"),
    ("camera", "Camera for apps", "Allow applications to request the camera.", "system"),
    ("updates", "Automatic security updates", "Install security fixes in the background.", "system"),
    ("firewall", "Firewall", "Block unsolicited incoming connections.", "system"),
    ("encryption", "Device encryption", "Protect the disk if the computer is lost. Applies when the disk supports it.", "readonly"),
]

AI_SCOPES = [
    ("on-device", "On this computer only", "Answers use local files and settings. No network requests."),
    ("ask", "Ask before each request", "Aurelia checks with you whenever an answer needs a provider."),
    ("off", "Keep the assistant off", "You can enable it later in Settings."),
]

GAMING_MODES = [
    ("balanced", "Balanced", "Full desktop responsiveness with light background trimming."),
    ("performance", "Performance", "Favour the active game, pause background indexing while playing."),
]

OPTIONAL_APPS = [
    ("VLC media player", "apt", "vlc", "Video and audio playback for almost every format."),
    ("GIMP", "apt", "gimp", "Photo editing and image composition."),
    ("LibreOffice", "apt", "libreoffice", "Writer, Calc, Impress and the rest of the office suite."),
    ("Thunderbird", "apt", "thunderbird", "Email, calendar and newsgroups."),
    ("Krita", "apt", "krita", "Digital painting and illustration."),
    ("KeePassXC", "apt", "keepassxc", "Local, encrypted password database."),
    ("Spotify", "flatpak", "com.spotify.Client", "Music streaming (installed from Flathub)."),
    ("Steam", "flatpak", "com.valvesoftware.Steam", "Games and the Steam library (Flathub)."),
]

IMPORT_FOLDERS = [
    ("Documents", "Documents"),
    ("Downloads", "Downloads"),
    ("Pictures", "Pictures"),
    ("Videos", "Videos"),
    ("Desktop", "Desktop"),
    ("Music", "Music"),
]

LICENSE_VERSION = "2026-11"


def config_home() -> Path:
    path = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    path.mkdir(parents=True, exist_ok=True)
    return path


def aurelia_config_dir() -> Path:
    path = config_home() / CONFIG_DIR_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def marker_path() -> Path:
    return aurelia_config_dir() / MARKER_NAME


def state_path() -> Path:
    return aurelia_config_dir() / STATE_NAME


def current_user() -> str:
    return getpass.getuser()


def current_full_name() -> str:
    try:
        import pwd

        return pwd.getpwnam(current_user()).pw_gecos.split(",")[0] or current_user().capitalize()
    except (ImportError, KeyError):
        return current_user().capitalize()


def wallpaper_path(identifier: str) -> str:
    if identifier.startswith("/"):
        return identifier
    candidate = WALLPAPER_ROOT / identifier / "contents" / "images" / "3840x2160.png"
    return str(candidate)


def default_state() -> dict:
    now = time.time()
    return {
        "version": 3,
        "step": 0,
        "started_at": now,
        "language": LANGUAGES[0][1],
        "language_name": LANGUAGES[0][0],
        "country": COUNTRIES[0][0],
        "region": COUNTRIES[0][1],
        "timezone": COUNTRIES[0][2],
        "date_format": COUNTRIES[0][3],
        "keyboard": KEYBOARDS[0][1],
        "network": {"ssid": "", "skipped": False, "connected": False},
        "license_accepted": False,
        "license_version": "",
        "full_name": current_full_name(),
        "login_name": current_user(),
        "picture": "",
        "recovery_admin": False,
        "recovery_name": "",
        "device_name": socket.gethostname() or "aurelia-laptop",
        "import_mode": "new",
        "import_folders": [],
        "import_bookmarks": False,
        "windows_root": "",
        "theme": "dark",
        "accent": "Champagne",
        "accent_custom": "",
        "wallpaper": "AureliaSolstice",
        "taskbar": "center",
        "animations": "full",
        "privacy": {
            "location": False,
            "diagnostics": False,
            "recommendations": True,
            "analytics": False,
            "microphone": True,
            "camera": True,
            "updates": True,
            "firewall": True,
            "encryption": False,
        },
        "ai_enabled": True,
        "ai_scope": "on-device",
        "gaming_enabled": True,
        "gaming_mode": "balanced",
        "gaming_detection": True,
        "gaming_background": True,
        "windows_compat": "enable",
        "optional_apps": [],
        "tour": True,
        "completed": False,
        "completed_at": 0,
    }


def load_state() -> dict:
    state = default_state()
    try:
        data = json.loads(state_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if isinstance(data, dict):
        for key, value in data.items():
            if key not in state or key in {"version"}:
                continue
            if key == "privacy" and isinstance(value, dict):
                state["privacy"].update({k: bool(v) for k, v in value.items() if k in state["privacy"]})
            elif isinstance(state[key], dict) and isinstance(value, dict):
                state[key].update(value)
            else:
                state[key] = value
    return state


def save_state(state: dict, step: int | None = None) -> None:
    if step is not None:
        state["step"] = step
    path = state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    # Underscore keys are in-memory only (the password and recovery password).
    payload = {k: v for k, v in state.items() if not k.startswith("_")}
    temp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    os.chmod(temp, 0o600)
    temp.replace(path)


def reset_state() -> None:
    try:
        state_path().unlink()
    except OSError:
        pass


def is_complete() -> bool:
    return marker_path().is_file() or Path("/var/lib/aurelia/oobe-complete").is_file()


def password_score(password: str) -> tuple[int, str]:
    score = 0
    if len(password) >= 8:
        score += 1
    if len(password) >= 14:
        score += 1
    if re.search(r"[A-Z]", password) and re.search(r"[a-z]", password):
        score += 1
    if re.search(r"\d", password) and re.search(r"[^A-Za-z0-9]", password):
        score += 1
    labels = ["Too weak", "Weak", "Fair", "Strong", "Excellent"]
    return min(score, 4), labels[min(score, 4)]


def validate_password(password: str, confirm: str) -> tuple[bool, str]:
    if len(password) < 8:
        return False, "Use at least 8 characters."
    if any(ord(char) < 32 for char in password):
        return False, "The password contains an unsupported control character."
    if password != confirm:
        return False, "The two passwords do not match."
    return True, ""


def validate_login(name: str) -> tuple[bool, str]:
    if not re.match(r"^[a-z_][a-z0-9_-]{2,31}$", name or ""):
        return False, "Use 3–32 lowercase letters, digits, underscores or hyphens, starting with a letter."
    return True, ""


def validate_device_name(name: str) -> tuple[bool, str]:
    if not name:
        return False, "Enter a device name."
    if len(name) > 63:
        return False, "Keep the name to 63 characters or fewer."
    if not re.match(r"^[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?$", name):
        return False, "Use letters, digits or hyphens; start and end with a letter or digit."
    return True, ""


def accent_rgb(state: dict) -> str:
    if state.get("accent") == "Custom" and state.get("accent_custom"):
        value = state["accent_custom"].lstrip("#")
        if len(value) == 6:
            return ",".join(str(int(value[index:index + 2], 16)) for index in (0, 2, 4))
    for name, rgb, _hex in ACCENTS:
        if name == state.get("accent"):
            return rgb
    return ACCENTS[0][1]


def accent_hex(state: dict) -> str:
    red, green, blue = (int(part) for part in accent_rgb(state).split(","))
    return f"#{red:02x}{green:02x}{blue:02x}"
