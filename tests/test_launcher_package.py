#!/usr/bin/env python3
"""Tests for launcher packaging paths and version metadata."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import build_launcher_exe  # noqa: E402
import launcher  # noqa: E402
import runtime_paths  # noqa: E402


class LauncherPackagingTests(unittest.TestCase):
    def test_numeric_version_pads_to_four_parts(self) -> None:
        self.assertEqual(
            build_launcher_exe.numeric_version("v0.0.18"), "0.0.18.0"
        )
        self.assertEqual(
            build_launcher_exe.numeric_version("0.0.18-rc2"), "0.0.18.0"
        )
        self.assertEqual(build_launcher_exe.numeric_version("1.2"), "1.2.0.0")
        self.assertEqual(build_launcher_exe.numeric_version("v2"), "2.0.0.0")

    def test_source_data_root_is_the_repository(self) -> None:
        self.assertEqual(
            runtime_paths.data_root().resolve(), TOOLS.parent.resolve()
        )

    def test_license_notices_are_discoverable(self) -> None:
        files = launcher.license_notice_files()
        names = {path.name for path in files}
        self.assertIn("THIRD_PARTY_NOTICES.md", names)
        self.assertIn("PolyForm-Noncommercial-1.0.0.txt", names)
        self.assertIn("GPL-3.0-or-later.txt", names)
        self.assertIn("Apache-2.0.txt", names)

    def test_nuitka_root_uses_the_onefile_directory(self) -> None:
        from types import SimpleNamespace
        from unittest import mock

        with tempfile.TemporaryDirectory() as folder:
            compiled = SimpleNamespace(containing_dir=folder)
            with mock.patch.object(launcher, "_COMPILED", compiled), mock.patch.object(
                launcher, "_PYINSTALLER", False
            ):
                self.assertEqual(
                    launcher._frozen_root(), Path(folder).resolve()
                )

    def test_macos_pyinstaller_is_onefile(self) -> None:
        from unittest import mock

        with mock.patch.object(build_launcher_exe, "IS_MACOS", True):
            self.assertEqual(
                build_launcher_exe.pyinstaller_layout(), "--onefile"
            )
        with mock.patch.object(build_launcher_exe, "IS_MACOS", False):
            self.assertEqual(
                build_launcher_exe.pyinstaller_layout(), "--onedir"
            )

    def test_frozen_data_root_prefers_the_release_folder(self) -> None:
        from unittest import mock

        with tempfile.TemporaryDirectory() as folder:
            release = Path(folder) / "release"
            (release / "third_party" / "ndsrecomp").mkdir(parents=True)
            (release / "patches" / "ndsrecomp").mkdir(parents=True)
            exe = release / "MassAttackLauncher"
            exe.write_text("bin", encoding="utf-8")
            with mock.patch.object(
                runtime_paths, "_PYINSTALLER", True
            ), mock.patch.object(
                runtime_paths, "_COMPILED", None
            ), mock.patch.object(
                runtime_paths.sys, "executable", str(exe)
            ):
                self.assertEqual(
                    runtime_paths.data_root().resolve(), release.resolve()
                )


if __name__ == "__main__":
    unittest.main()
