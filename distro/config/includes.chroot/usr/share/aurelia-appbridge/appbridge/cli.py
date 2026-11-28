"""Command line surface for AppBridge.

The UI calls this module directly; the same operations are scriptable, which is
how the compatibility test suite drives real installers.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from . import catalog, detect, gpu, installer, library, maintenance, pe, sandbox, util, wine
from .util import emit

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_USAGE = 2
EXIT_NO_WINE = 3


def _parser():
    import argparse

    parser = argparse.ArgumentParser(prog="aurelia-appbridge", description="Aurelia AppBridge")
    parser.add_argument("--json", action="store_true", help="print machine-readable JSON")
    sub = parser.add_subparsers(dest="command")

    detect_cmd = sub.add_parser("detect", help="assess a Windows installer")
    detect_cmd.add_argument("file")

    install_cmd = sub.add_parser("install", help="install a Windows application")
    install_cmd.add_argument("file")
    install_cmd.add_argument("--id")
    install_cmd.add_argument("--profile")
    install_cmd.add_argument("--winver", choices=["win7", "win8", "win8.1", "win10", "win11"])
    install_cmd.add_argument("--deps", dest="deps", action="store_true", default=True)
    install_cmd.add_argument("--no-deps", dest="deps", action="store_false")
    install_cmd.add_argument("--dxvk", dest="dxvk", action="store_true")
    install_cmd.add_argument("--no-dxvk", dest="dxvk", action="store_false")
    install_cmd.set_defaults(dxvk=None)
    install_cmd.add_argument("--sandbox", choices=["standard", "isolated"])
    install_cmd.add_argument("--no-network", dest="network", action="store_false", default=True)
    install_cmd.add_argument("--home-files", action="store_true", default=False)
    install_cmd.add_argument("--interactive", dest="silent", action="store_false", default=None)
    install_cmd.add_argument("--confirm", action="store_true")

    sub.add_parser("list", help="list installed Windows applications")
    show_cmd = sub.add_parser("show")
    show_cmd.add_argument("app_id")

    launch_cmd = sub.add_parser("launch")
    launch_cmd.add_argument("app_id")

    uninstall_cmd = sub.add_parser("uninstall")
    uninstall_cmd.add_argument("app_id")
    uninstall_cmd.add_argument("--keep-prefix", action="store_true")
    uninstall_cmd.add_argument("--confirm", action="store_true")

    repair_cmd = sub.add_parser("repair")
    repair_cmd.add_argument("app_id")
    repair_cmd.add_argument("--confirm", action="store_true")

    env_cmd = sub.add_parser("env")
    env_cmd.add_argument("action", choices=["list", "create", "delete", "backup", "restore", "reset", "winver", "show"])
    env_cmd.add_argument("app_id", nargs="?")
    env_cmd.add_argument("value", nargs="?")
    env_cmd.add_argument("--confirm", action="store_true")

    sub.add_parser("components")
    sub.add_parser("updates")
    upgrade_cmd = sub.add_parser("upgrade")
    upgrade_cmd.add_argument("packages", nargs="*")
    upgrade_cmd.add_argument("--confirm", action="store_true")

    sub.add_parser("gpu")
    sub.add_parser("sandbox")

    settings_cmd = sub.add_parser("settings")
    settings_cmd.add_argument("assignment", nargs="?")

    sub.add_parser("profiles")

    open_cmd = sub.add_parser("ui")
    open_cmd.add_argument("--install-file")

    install_file = sub.add_parser("install-file", help="open the UI for one installer")
    install_file.add_argument("file")
    return parser


def _human_list(apps: list[dict]) -> str:
    if not apps:
        return "No Windows applications are installed."
    lines = []
    for app in apps:
        status = app.get("status", "untested")
        lines.append(f"{app['id']:<20} {app.get('name','')[:28]:<30} {status:<14} "
                     f"{app.get('winver',''):<6} {app.get('exe','')}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    command = args.command
    try:
        if command == "detect":
            result = detect.assess(args.file)
            emit(result) if args.json else print(json.dumps(result, indent=2, default=str))
            return EXIT_OK
        if command == "profiles":
            emit({"profiles": catalog.all_profiles(),
                  "categories": catalog.CATEGORIES}) if args.json else print(
                "\n".join(f"{p['id']:<12} {p['name']:<24} {p['status']}" for p in catalog.all_profiles()))
            return EXIT_OK
        if command == "install":
            def progress(payload):
                if args.json:
                    print(json.dumps({"progress": payload}), flush=True)
                else:
                    print(f"[{payload.get('percent', 0):>3}%] {payload.get('message','')}", flush=True)
            report = installer.install(
                args.file, app_id=args.id, profile_id=args.profile, winver=args.winver,
                install_deps=args.deps, dxvk=args.dxvk, sandbox_mode=args.sandbox,
                allow_network=args.network, home_files=args.home_files, silent=args.silent,
                confirm=args.confirm, progress=progress,
            )
            emit(report)
            return EXIT_OK if report.get("ok") else EXIT_FAIL
        if command == "list":
            apps = library.list_apps()
            emit({"apps": apps}) if args.json else print(_human_list(apps))
            return EXIT_OK
        if command == "show":
            record = library.load(args.app_id)
            if not record:
                return util.fail("Application is not installed.")
            emit(record) if args.json else print(json.dumps(record, indent=2))
            return EXIT_OK
        if command == "launch":
            result = library.launch(args.app_id)
            emit(result)
            return EXIT_OK if result.get("ok") else EXIT_FAIL
        if command == "uninstall":
            result = library.uninstall(args.app_id, args.keep_prefix)
            emit(result)
            return EXIT_OK if result.get("ok") else EXIT_FAIL
        if command == "repair":
            result = installer.repair(args.app_id, confirm=args.confirm)
            emit(result)
            return EXIT_OK if result.get("ok") else EXIT_FAIL
        if command == "env":
            return _environment(args)
        if command == "components":
            data = maintenance.components()
            emit(data) if args.json else print(json.dumps(data, indent=2, default=str))
            return EXIT_OK
        if command == "updates":
            data = maintenance.updates()
            emit(data) if args.json else print(json.dumps(data, indent=2))
            return EXIT_OK
        if command == "upgrade":
            packages = args.packages or maintenance.updates().get("updates", [])
            result = maintenance.upgrade(packages, confirm=args.confirm)
            emit(result)
            return EXIT_OK if result.get("ok") else EXIT_FAIL
        if command == "gpu":
            data = gpu.report()
            emit(data) if args.json else print(json.dumps(data, indent=2, default=str))
            return EXIT_OK
        if command == "sandbox":
            emit(sandbox.describe())
            return EXIT_OK
        if command == "settings":
            settings = util.load_settings()
            if not args.assignment:
                emit(settings) if args.json else print(json.dumps(settings, indent=2))
                return EXIT_OK
            if "=" not in args.assignment:
                return util.fail("Use key=value.")
            key, value = args.assignment.split("=", 1)
            if key not in util.default_settings():
                return util.fail(f"Unknown setting {key!r}")
            defaults = util.default_settings()
            if isinstance(defaults[key], bool):
                value = value.strip().lower() in {"1", "true", "yes", "on"}
            settings[key] = value
            util.save_settings(settings)
            emit(settings)
            return EXIT_OK
        if command in {"ui", "install-file"}:
            from .ui import run_ui

            return run_ui(getattr(args, "install_file", None))
        return EXIT_USAGE
    except PermissionError as exc:
        return util.fail(str(exc))
    except (installer.InstallError, FileNotFoundError, ValueError) as exc:
        return util.fail(str(exc))
    except KeyboardInterrupt:
        return 130


def _environment(args) -> int:
    action = args.action
    if action == "list":
        prefixes = []
        for path in sorted(util.prefixes_dir().iterdir()):
            if not path.is_dir():
                continue
            record = library.load(path.name)
            prefixes.append({
                "app_id": path.name,
                "exists": wine.is_prefix(path),
                "size": util.directory_size(path),
                "winver": (record or {}).get("winver", ""),
                "wine": (record or {}).get("wine_version", ""),
                "apps": (record or {}).get("name", ""),
            })
        emit({"environments": prefixes})
        return EXIT_OK
    if not args.app_id:
        return util.fail("An application id is required.")
    if action == "create":
        runtime = wine.resolve()
        if not runtime:
            return util.fail("Wine is not installed.")
        prefix = wine.prefix_for(args.app_id)
        result = wine.create_prefix(prefix, runtime, prefix.parent / f"{args.app_id}-prefix.log")
        emit({"ok": result.ok, "prefix": str(prefix), "output": result.output[-1000:]})
        return EXIT_OK if result.ok else EXIT_FAIL
    if action == "show":
        report = maintenance.environment_report(args.app_id)
        emit(report)
        return EXIT_OK if report.get("ok") else EXIT_FAIL
    if action == "delete":
        if not args.confirm:
            return util.fail("Deleting an environment requires --confirm.")
        record = library.load(args.app_id)
        if not record:
            return util.fail("Application is not installed.")
        import shutil

        shutil.rmtree(Path(record["prefix"]), ignore_errors=True)
        record["status"] = "broken"
        library.save(record)
        emit({"ok": True, "deleted": record["prefix"]})
        return EXIT_OK
    if action == "backup":
        emit(maintenance.backup_app(args.app_id))
        return EXIT_OK
    if action == "restore":
        result = maintenance.restore_app(args.app_id, args.value)
        emit(result)
        return EXIT_OK if result.get("ok") else EXIT_FAIL
    if action == "reset":
        if not args.confirm:
            return util.fail("Resetting an environment requires --confirm.")
        record = library.load(args.app_id)
        runtime = wine.resolve()
        if not record or not runtime:
            return util.fail("Application or Wine runtime missing.")
        log = library.app_dir(args.app_id) / "logs/prefix.log"
        result = wine.reset_prefix(Path(record["prefix"]), runtime, log)
        emit({"ok": result.ok, "output": result.output[-1200:]})
        return EXIT_OK if result.ok else EXIT_FAIL
    if action == "winver":
        if args.value not in {"win7", "win8", "win8.1", "win10", "win11"}:
            return util.fail("Use win7, win8, win8.1, win10 or win11.")
        record = library.load(args.app_id)
        runtime = wine.resolve()
        if not record or not runtime:
            return util.fail("Application or Wine runtime missing.")
        result = wine.set_winver(Path(record["prefix"]), runtime, args.value,
                                 library.app_dir(args.app_id) / "logs/prefix.log")
        if result.ok:
            record["winver"] = args.value
            library.save(record)
        emit({"ok": result.ok, "winver": args.value, "output": result.output[-500:]})
        return EXIT_OK if result.ok else EXIT_FAIL
    return EXIT_USAGE
