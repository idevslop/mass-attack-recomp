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

    def test_nuitka_root_uses_the_executable_directory(self) -> None:
        from types import SimpleNamespace
        from unittest import mock

        with tempfile.TemporaryDirectory() as folder:
            exe_dir = Path(folder) / "release"
            exe_dir.mkdir()
            exe = exe_dir / "MassAttackLauncher.exe"
            exe.write_text("bin", encoding="utf-8")
            # Standalone's containing_dir is the executable dir's parent; it
            # must not become the install root when files are copied to root.
            compiled = SimpleNamespace(containing_dir=folder)
            with mock.patch.object(launcher, "_COMPILED", compiled), mock.patch.object(
                launcher, "_PYINSTALLER", False
            ), mock.patch.object(launcher.sys, "argv", [str(exe)]):
                self.assertEqual(
                    launcher._frozen_root(), exe_dir.resolve()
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

    def test_windows_nuitka_builds_standalone_folder(self) -> None:
        from unittest import mock

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            dist = root / "dist"
            dist.mkdir()
            stale = dist / "MassAttackLauncher.exe"
            stale.write_bytes(b"old onefile")
            version_file = root / "launcher-version.txt"
            version_file.write_text("0.2.1\n", encoding="utf-8")
            commands: list[list[str]] = []

            def fake_nuitka(command, **_kwargs):
                commands.append(command)
                output = dist / "launcher_main.dist"
                output.mkdir()
                (output / "MassAttackLauncher.exe").write_bytes(b"standalone")
                (output / "python312.dll").write_bytes(b"runtime")

            with mock.patch.object(
                build_launcher_exe, "DIST", dist
            ), mock.patch.dict(
                sys.modules, {"nuitka": mock.Mock()}
            ), mock.patch.object(
                build_launcher_exe.subprocess, "run", side_effect=fake_nuitka
            ):
                launcher = build_launcher_exe.build_windows_nuitka(
                    "0.2.1", version_file
                )

            self.assertEqual(
                launcher, dist / "MassAttackLauncher" / "MassAttackLauncher.exe"
            )
            self.assertTrue(launcher.is_file())
            self.assertTrue(
                (dist / "MassAttackLauncher" / "python312.dll").is_file()
            )
            self.assertFalse(stale.exists())
            self.assertFalse((dist / "launcher_main.dist").exists())
            self.assertEqual(len(commands), 1)
            command = commands[0]
            self.assertIn("--mode=standalone", command)
            self.assertNotIn("--mode=onefile", command)
            self.assertFalse(
                [arg for arg in command if arg.startswith("--onefile")]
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
