#!/usr/bin/env python3
"""Windowed entry point for running the launcher from source on Windows.

Run it with pythonw (or by double-clicking) so no console window opens.
The packaged MassAttackLauncher.exe is already a GUI-subsystem program.
"""

from __future__ import annotations

import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

import launcher  # noqa: E402

raise SystemExit(launcher.main())
