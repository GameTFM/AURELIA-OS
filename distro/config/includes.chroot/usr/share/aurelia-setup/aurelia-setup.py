#!/usr/bin/env python3
"""AureliaOS out-of-box experience.

Run automatically on the first start of an installed system by
aurelia-setup-first-run, or on demand from Settings → About this computer.

    aurelia-setup              normal first-boot run (no-op once completed)
    aurelia-setup --restart    open the wizard again and keep old answers
    aurelia-setup --auto       run from the autostart guard, resuming progress
    aurelia-setup --capture D  render every screen to PNG files (verification)

The wizard only writes to the user's own configuration. Account, hostname,
password hashing and system policy go through /usr/libexec/aurelia/aurelia-oobe-apply
through polkit, and the password is only ever passed in a mode-0600 file.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from oobe import app as oobe_app  # noqa: E402
from oobe import state as st  # noqa: E402

# Kept importable for the static validator and for anything that enumerates the
# flow without starting Qt. It mirrors the window's own titles so the flow cannot
# drift out of sync with this list again.
STEPS = list(oobe_app.STEP_TITLES)
SetupWindow = oobe_app.SetupWindow
MIGRATION_APP = st.MIGRATION_APP
BACKUP_APP = st.BACKUP_APP


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AureliaOS first-time setup")
    parser.add_argument("--version", action="store_true", help="print the version")
    parser.add_argument("--self-test", action="store_true", help="validate the flow without Qt")
    parser.add_argument("--restart", action="store_true", help="run setup again")
    parser.add_argument("--auto", action="store_true", help="started by the session guard")
    parser.add_argument("--capture", metavar="DIR", help="render every screen to PNG")
    args = parser.parse_args(argv)
    if args.version:
        print(st.APP_VERSION)
        return 0
    if args.self_test:
        return self_test()
    forwarded = [sys.argv[0]]
    if args.restart:
        forwarded.append("--restart")
    if args.auto:
        forwarded.append("--auto")
    if args.capture:
        forwarded += ["--capture", args.capture]
    return oobe_app.run(forwarded)


def self_test() -> int:
    failures = []
    if len(STEPS) != 15 or STEPS[-1] != "Ready":
        failures.append(f"the flow has {len(STEPS)} screens and ends at {STEPS[-1]!r}")
    if "Windows apps" not in STEPS:
        failures.append("the Windows application opt-in screen is missing")
    required = {"language", "keyboard", "device_name", "theme", "wallpaper", "taskbar",
                "animations", "privacy", "ai_scope", "gaming_mode", "import_mode"}
    missing = required - set(st.default_state())
    if missing:
        failures.append("state is missing " + ", ".join(sorted(missing)))
    if not st.ROOT_HELPER.endswith("aurelia-oobe-apply"):
        failures.append("the privileged helper path changed")
    for term in ("aurelia-setup-complete",):
        if term != st.MARKER_NAME:
            failures.append("the completion marker name changed")
    if failures:
        print("FAILED: " + "; ".join(failures))
        return 1
    print(f"AureliaOS OOBE self-test: {len(STEPS)} screens, state schema, helper and marker OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
