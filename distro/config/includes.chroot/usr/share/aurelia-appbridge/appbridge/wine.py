"""Wine process and prefix management.

AppBridge talks to Wine through argument lists only. It supports the distro
Wine, WineHQ builds and (experimentally) a Steam Proton runtime, and it records
which one an application was installed with.
"""
from __future__ import annotations

import os
import shutil
import tarfile
import time
from pathlib import Path

from . import util

PREFIX_TEMPLATE = ("drive_c", "dosdevices")
SAFE_INSTALL_TIMEOUT = 2400


def candidates() -> list[dict]:
    """Installed Wine runtimes, most preferred first."""
    found: list[dict] = []
    env_path = os.environ.get("APPBRIDGE_WINE", "").strip()
    if env_path and Path(env_path).exists():
        found.append({"path": env_path, "kind": "custom"})
    for name, kind in (("wine", "system"), ("wine-staging", "staging"), ("wine-stable", "winehq")):
        path = util.which(name)
        if path and all(item["path"] != path for item in found):
            found.append({"path": path, "kind": kind})
    for base in (Path("/opt/wine-stable/bin/wine"), Path("/opt/wine-staging/bin/wine")):
        if base.exists() and all(item["path"] != str(base) for item in found):
            found.append({"path": str(base), "kind": "winehq"})

    steam_roots = [
        Path.home() / ".steam/steam/steamapps/common",
        Path.home() / ".local/share/Steam/steamapps/common",
    ]
    for root in steam_roots:
        if not root.is_dir():
            continue
        for proton in sorted(root.glob("Proton*")):
            binary = proton / "files/bin/wine"
            if binary.exists():
                found.append({"path": str(binary), "kind": "proton", "name": proton.name})
    for item in found:
        item["version"] = version_of(item["path"])
        item["usable"] = bool(item["version"])
        item["experimental"] = item["kind"] == "proton"
    usable = [item for item in found if item["usable"] and not item["experimental"]]
    if usable:
        return usable + [item for item in found if item not in usable]
    return found


def version_of(path: str) -> str:
    result = util.run([path, "--version"], timeout=20)
    if not result.ok:
        return ""
    line = result.output.strip().splitlines()[0] if result.output.strip() else ""
    return line.replace("wine-", "").strip()


def resolve(settings: dict | None = None) -> dict | None:
    settings = settings or util.load_settings()
    configured = str(settings.get("wine_path") or "").strip()
    if configured and Path(configured).exists():
        return {"path": configured, "kind": "configured", "version": version_of(configured)}
    available = candidates()
    for item in available:
        if item.get("usable") and not item.get("experimental"):
            return item
    return available[0] if available else None


def prefix_for(app_id: str) -> Path:
    return util.prefixes_dir() / app_id


def is_prefix(path: Path) -> bool:
    return (path / "system.reg").exists() and (path / "drive_c").is_dir()


def _display_wrapper() -> list[str]:
    """Headless installs need a display server for Wine's own windows."""
    if os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
        return []
    if util.which("xvfb-run"):
        return ["xvfb-run", "-a", "-s", "-screen 0 1280x800x24"]
    return []


def runtime_dirs(wine: dict) -> list[str]:
    """Directories that hold wineserver/wineboot.

    Several distributions ship the Wine helper binaries in a private library
    directory instead of /usr/bin, so winetricks fails with "wineserver not
    found" unless that directory is on PATH.
    """
    candidates: list[Path] = []
    binary = str(wine.get("path") or "")
    if binary:
        candidates.append(Path(binary).parent)
    candidates.extend(Path(item) for item in (
        "/usr/lib/x86_64-linux-gnu/wine", "/usr/lib/i386-linux-gnu/wine",
        "/usr/lib/x86_64-linux-gnu/wine/bin", "/usr/lib/wine", "/usr/lib64/wine",
    ))
    found: list[str] = []
    for item in candidates:
        try:
            if item.is_dir() and str(item) not in found:
                found.append(str(item))
        except OSError:
            continue
    return found


def environment(prefix: Path, wine: dict, extra: dict | None = None) -> dict:
    env = dict(os.environ)
    env.update({
        "WINEPREFIX": str(prefix),
        "WINEDEBUG": env.get("APPBRIDGE_WINEDEBUG", "-all"),
        "WINEARCH": "win64",
        "WINEDLLOVERRIDES": "winemenubuilder.exe=d",
        "WINE_LARGE_ADDRESS_AWARE": "1",
    })
    directories = runtime_dirs(wine)
    if directories:
        current = env.get("PATH", "")
        env["PATH"] = ":".join(directories + ([current] if current else []))
        for name in ("wineserver", "wineboot"):
            binary = next((str(Path(item) / name) for item in directories
                           if (Path(item) / name).is_file()), "")
            if binary:
                env[name.upper()] = binary
    if wine.get("kind") == "proton":
        env.setdefault("STEAM_COMPAT_DATA_PATH", str(prefix.parent))
        env.setdefault("STEAM_COMPAT_CLIENT_INSTALL_PATH", str(Path.home() / ".steam/steam"))
    if extra:
        env.update({str(key): str(value) for key, value in extra.items()})
    return env


def wine_command(wine: dict) -> list[str]:
    return _display_wrapper() + [wine["path"]]


def create_prefix(prefix: Path, wine: dict, log: Path, timeout: int = 300) -> util.Result:
    if is_prefix(prefix):
        return util.Result(0, "prefix already exists", [], 0.0)
    prefix.mkdir(parents=True, exist_ok=True)
    env = environment(prefix, wine, {"WINEDEBUG": "-all"})
    result = util.run(wine_command(wine) + ["wineboot", "--init"], timeout=timeout, env=env)
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(f"$ wineboot --init\n{result.output}\n", encoding="utf-8")
    if not is_prefix(prefix):
        shutil.rmtree(prefix, ignore_errors=True)
    return result


def run_wine(prefix: Path, wine: dict, args: list[str], log: Path,
             timeout: int = SAFE_INSTALL_TIMEOUT, extra_env: dict | None = None,
             background: bool = False):
    env = environment(prefix, wine, extra_env)
    command = wine_command(wine) + args
    if background:
        return util.popen_detached(command, env, log)
    log.parent.mkdir(parents=True, exist_ok=True)
    # Record the command before running it: a hung or killed installer must
    # still leave evidence of what was attempted.
    with log.open("a", encoding="utf-8") as handle:
        handle.write(f"\n--- {time.strftime('%Y-%m-%dT%H:%M:%S')} {' '.join(args)}\n")
        handle.flush()
    result = util.run(command, timeout=timeout, env=env)
    with log.open("a", encoding="utf-8") as handle:
        handle.write(result.output + "\n")
        handle.write(f"--- exit {result.code} after {result.duration:.1f}s\n")
    return result


def install_command(kind: str, installer: Path, silent_args: list[str]) -> list[str]:
    path = str(installer)
    if kind == "msi":
        return ["msiexec", "/i", path] + (["/qn"] if silent_args else [])
    if kind == "batch":
        return ["cmd", "/c", path]
    if kind == "registry":
        return ["regedit", "/S", path]
    if kind == "dll":
        return ["regsvr32", "/s", path]
    return [path] + silent_args


def deps_available() -> dict:
    return {
        "winetricks": util.which("winetricks"),
        "wine": util.which("wine"),
        "icotools": util.which("wrestool") and util.which("icotool"),
        "bwrap": util.which("bwrap"),
        "vulkaninfo": util.which("vulkaninfo"),
    }


def install_verbs(prefix: Path, wine: dict, verbs: list[str], log: Path,
                  timeout: int = 2400) -> list[dict]:
    """Install Windows runtime dependencies with winetricks (network required)."""
    results = []
    if not verbs:
        return results
    if not util.which("winetricks"):
        return [{"verb": verb, "ok": False, "output": "winetricks is not installed"} for verb in verbs]
    env = environment(prefix, wine, {"WINEDEBUG": "-all", "WINETRICKS_SUPER_QUIET": "1"})
    for verb in verbs:
        result = util.run(["winetricks", "-q", verb], timeout=timeout, env=env)
        with log.open("a", encoding="utf-8") as handle:
            handle.write(f"\n--- winetricks {verb} (exit {result.code})\n{result.output[-4000:]}\n")
        results.append({"verb": verb, "ok": result.ok, "output": result.output[-1500:]})
    return results


def install_dxvk(prefix: Path, wine: dict, log: Path) -> dict:
    """Prefer the distro DXVK payload; fall back to winetricks only if allowed."""
    payload = _distro_dxvk()
    if payload:
        # A distro payload is built for the host architecture; only the 64-bit
        # system32 directory may receive it. 32-bit prefixes are handled by
        # winetricks, which picks the matching build.
        system32 = prefix / "drive_c/windows/system32"
        copied = []
        if system32.is_dir():
            for name, source in payload.items():
                try:
                    shutil.copy2(source, system32 / name)
                    copied.append(name)
                except OSError:
                    continue
        if copied:
            overrides = ";".join(f"{name}=native" for name in sorted(set(copied)))
            run_wine(prefix, wine, ["reg", "add", r"HKCU\Software\Wine\DllOverrides",
                                    "/v", "dxvk", "/t", "REG_SZ", "/d", overrides, "/f"],
                     log, timeout=60)
            return {"ok": True, "source": "distro", "files": len(copied),
                    "output": "DXVK DLLs installed from the distribution package."}
    if not util.which("winetricks"):
        return {"ok": False, "source": "none",
                "output": "DXVK is not available locally and winetricks is not installed."}
    results = install_verbs(prefix, wine, ["dxvk"], log, timeout=1800)
    return {"ok": bool(results and results[0]["ok"]), "source": "winetricks",
            "output": results[0]["output"] if results else ""}


def _distro_dxvk() -> dict[str, Path]:
    directories = [
        Path("/usr/lib/x86_64-linux-gnu/dxvk"),
        Path("/usr/lib/dxvk"),
        Path("/usr/lib/wine/dxvk"),
        Path("/usr/share/dxvk"),
    ]
    wanted = ("d3d9.dll", "d3d10core.dll", "d3d11.dll", "dxgi.dll")
    for directory in directories:
        if not directory.is_dir():
            continue
        payload = {name: directory / name for name in wanted if (directory / name).is_file()}
        if payload:
            return payload
    return {}


def _set_dll_overrides(prefix: Path, wine: dict, dlls: list[str], log: Path) -> None:
    unique = sorted({name for name in dlls if name.endswith(".dll")})
    if not unique:
        return
    value = ";".join(f"{name}=n" for name in unique)
    run_wine(prefix, wine, ["reg", "add", r"HKCU\Software\Wine\DllOverrides", "/v", "dxvk",
                            "/t", "REG_SZ", "/d", value, "/f"], log, timeout=60)


def set_winver(prefix: Path, wine: dict, winver: str, log: Path) -> util.Result:
    allowed = {"win7", "win8", "win8.1", "win10", "win11"}
    if winver not in allowed:
        raise ValueError(f"unsupported Windows version {winver!r}")
    return run_wine(prefix, wine, ["reg", "add", r"HKCU\Software\Wine", "/v", "Version",
                                   "/t", "REG_SZ", "/d", winver, "/f"], log, timeout=60)


def backup(prefix: Path, destination: Path) -> dict:
    if not is_prefix(prefix):
        raise FileNotFoundError("prefix does not exist")
    destination.parent.mkdir(parents=True, exist_ok=True)
    started = time.time()
    with tarfile.open(destination, "w:gz") as archive:
        archive.add(prefix, arcname="prefix")
    return {"path": str(destination), "size": destination.stat().st_size,
            "seconds": round(time.time() - started, 1)}


def restore(archive: Path, prefix: Path) -> dict:
    if not archive.is_file():
        raise FileNotFoundError(str(archive))
    if not tarfile.is_tarfile(archive):
        raise ValueError("backup is not a tar archive")
    staging = prefix.with_name(prefix.name + ".restore")
    if staging.exists():
        shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "r:gz") as tar:
        members = [member for member in tar.getmembers()
                   if not member.name.startswith("/") and ".." not in Path(member.name).parts]
        tar.extractall(staging, members=members, filter="data")
    payload = staging / "prefix" if (staging / "prefix").is_dir() else staging
    if not is_prefix(payload):
        shutil.rmtree(staging, ignore_errors=True)
        raise ValueError("backup does not contain a Wine prefix")
    if prefix.exists():
        shutil.rmtree(prefix, ignore_errors=True)
    payload.rename(prefix)
    shutil.rmtree(staging, ignore_errors=True)
    return {"prefix": str(prefix)}


def list_backups(app_id: str) -> list[dict]:
    items = []
    for path in sorted(util.backups_dir().glob(f"{app_id}-*.tar.gz"), reverse=True):
        stat = path.stat()
        items.append({"path": str(path), "size": stat.st_size,
                      "created": time.strftime("%Y-%m-%d %H:%M", time.localtime(stat.st_mtime))})
    return items


def reset_prefix(prefix: Path, wine: dict, log: Path) -> util.Result:
    if prefix.exists():
        shutil.rmtree(prefix, ignore_errors=True)
    return create_prefix(prefix, wine, log)
