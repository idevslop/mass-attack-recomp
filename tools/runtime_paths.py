#!/usr/bin/env python3
"""Locate bundled tools and data in source, PyInstaller and Nuitka builds.

Nuitka does not set ``sys.frozen``. In standalone mode it keeps modules and
bundled data beside the executable; in onefile mode it flattens modules beside
the unpacked payload. ``Path(__file__).parent`` therefore covers both layouts.
PyInstaller extracts data to ``_MEIPASS``.
A source checkout keeps the repository root above ``tools/``.
"""

from __future__ import annotations

import sys
from pathlib import Path

_COMPILED = globals().get("__compiled__")
_PYINSTALLER = bool(getattr(sys, "frozen", False))


def _frozen_dir() -> Path | None:
    """Directory the launcher was started from in a frozen build."""
    if _PYINSTALLER:
        return Path(sys.executable).resolve().parent
    if _COMPILED is not None:
        # Nuitka rewrites argv[0] to the launcher executable path.
        return Path(sys.argv[0]).resolve().parent
    return None


def data_root() -> Path:
    """Directory that contains ``third_party/`` and ``patches/``."""
    if _PYINSTALLER or _COMPILED is not None:
        # A packaged release keeps the framework, patches and SDK beside the
        # executable (or in the .app's Contents/MacOS). Prefer that over the
        # PyInstaller/Nuitka extraction folder so the achievements SDK and
        # the build patches are found together.
        frozen = _frozen_dir()
        if frozen is not None:
            for candidate in (frozen, frozen.parent):
                if (candidate / "third_party" / "ndsrecomp").is_dir():
                    return candidate
                if (candidate / "patches" / "ndsrecomp").is_dir():
                    return candidate
        if _PYINSTALLER:
            return Path(sys._MEIPASS)
        here = Path(__file__).resolve().parent
        # Nuitka usually flattens modules beside the payload, but keep the
        # source layout working if that changes.
        for candidate in (here, here.parent):
            if (candidate / "patches" / "ndsrecomp").is_dir():
                return candidate
            if (candidate / "third_party" / "ndsrecomp").is_dir():
                return candidate
        return here
    return Path(__file__).resolve().parents[1]
