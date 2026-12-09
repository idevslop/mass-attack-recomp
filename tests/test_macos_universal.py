#!/usr/bin/env python3
"""Static checks for the single universal2 macOS release path."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class MacOSUniversalReleaseTests(unittest.TestCase):
    def test_build_tools_expose_universal_flags(self) -> None:
        for name in (
            "build_launcher_exe.py",
            "build_ndsrecomp.py",
            "fetch_sdl3.py",
            "package_release.py",
        ):
            source = (ROOT / "tools" / name).read_text(encoding="utf-8")
            self.assertIn("--universal", source, name)

        launcher = (ROOT / "tools" / "build_launcher_exe.py").read_text(
            encoding="utf-8"
        )
        self.assertIn('["--target-arch", "universal2"]', launcher)
        self.assertIn("universal2 Python", launcher)

        for name in ("build_ndsrecomp.py", "fetch_sdl3.py"):
            source = (ROOT / "tools" / name).read_text(encoding="utf-8")
            self.assertIn(
                "-DCMAKE_OSX_ARCHITECTURES=x86_64;arm64", source, name
            )

        package = (ROOT / "tools" / "package_release.py").read_text(
            encoding="utf-8"
        )
        self.assertIn("verify_universal", package)
        self.assertIn("find_ninja", package)

    def test_release_produces_one_universal_macos_asset(self) -> None:
        workflow = (ROOT / ".github" / "workflows" / "release.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("ARCH: universal", workflow)
        self.assertIn("macOS-${{ env.ARCH }}", workflow)
        self.assertIn("macOS release (universal)", workflow)
        self.assertIn("--universal", workflow)
        self.assertIn("lipo -archs", workflow)
        self.assertNotIn("macos-x64:", workflow)
        self.assertFalse(
            (ROOT / ".github" / "workflows" / "release-macos-arm64.yml").exists()
        )

        notes = (ROOT / "tools" / "release_notes.py").read_text(
            encoding="utf-8"
        )
        self.assertIn('("macOS universal", "macOS-universal.pkg", ".pkg")', notes)
        self.assertNotIn("macOS-arm64.pkg", notes)
        self.assertNotIn("macOS-x64.pkg", notes)


if __name__ == "__main__":
    unittest.main()
