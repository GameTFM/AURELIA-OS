#!/usr/bin/env python3
"""Aurelia AppBridge entry point.

Without arguments it opens the interface; `--install-file PATH` opens the
installer prompt for a double-clicked Windows file.
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from appbridge import cli  # noqa: E402


if __name__ == "__main__":
    argv = sys.argv[1:]
    if argv and argv[0] in {"--install-file", "--ui"}:
        from appbridge.ui import run_ui

        path = argv[1] if argv[0] == "--install-file" and len(argv) > 1 else None
        sys.exit(run_ui(path))
    sys.exit(cli.main(argv))
