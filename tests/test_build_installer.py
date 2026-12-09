#!/usr/bin/env python3
"""Tests for the single-file installer builder."""

from __future__ import annotations

import io
import plistlib
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"
ROOT = TOOLS.parent
sys.path.insert(0, str(TOOLS))

import build_installer  # noqa: E402


class InstallerTests(unittest.TestCase):
    def test_windows_installer_shows_third_party_notice(self) -> None:
        script = (ROOT / "installer" / "windows.iss").read_text(
            encoding="utf-8")
        self.assertIn("LicenseFile=LICENSE-AND-NOTICE.txt", script)
        notice = (ROOT / "installer" / "LICENSE-AND-NOTICE.txt").read_text(
            encoding="utf-8")
        self.assertIn("PolyForm", notice)
        self.assertIn("GPL-3.0-or-later", notice)
        self.assertIn("No ROMs", notice)

    def test_release_version_strips_v(self) -> None:
        self.assertEqual(build_installer.release_version("v1.2.3"), "1.2.3")
        self.assertEqual(build_installer.release_version("1.2.3"), "1.2.3")

    def test_linux_run_is_self_extracting(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            release = Path(folder) / "release"
            release.mkdir()
            (release / "MassAttackLauncher").write_text("#!/bin/sh\n", encoding="utf-8")
            (release / "README.md").write_text("test\n", encoding="utf-8")
            (release / "assets").mkdir()
            out = Path(folder) / "out"

            result = build_installer.build_linux(release, out, "1.2.3", "x64")

            self.assertEqual(result.name, "MassAttackRecomp-1.2.3-Linux-x64.run")
            data = result.read_bytes()
            lines = data.split(b"\n")
            marker = next(
                index
                for index, line in enumerate(lines)
                if line.startswith(b"PAYLOAD_LINE=")
            )
            payload_line = int(lines[marker].split(b"=", 1)[1])
            payload = b"\n".join(lines[payload_line - 1 :])
            with tarfile.open(fileobj=io.BytesIO(payload), mode="r:gz") as archive:
                names = set(archive.getnames())

        header = b"\n".join(lines[: payload_line - 1]).decode("utf-8")
        self.assertIn("--uninstall", header)
        self.assertIn("Mass Attack Recomp", header)
        self.assertIn("MassAttackLauncher", names)
        self.assertIn("README.md", names)
        self.assertIn("assets", names)

    def test_macos_command_installer_is_self_extracting(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            release = Path(folder) / "release"
            release.mkdir()
            (release / "MassAttackLauncher").write_text("bin", encoding="utf-8")
            out = Path(folder) / "out"

            result = build_installer.build_macos_command(
                release, out, "1.2.3", "universal"
            )

            self.assertEqual(
                result.name,
                "MassAttackRecomp-1.2.3-macOS-universal-Installer.command",
            )
            data = result.read_bytes()
            lines = data.split(b"\n")
            marker = next(
                index
                for index, line in enumerate(lines)
                if line.startswith(b"PAYLOAD_LINE=")
            )
            payload_line = int(lines[marker].split(b"=", 1)[1])
            payload = b"\n".join(lines[payload_line - 1 :])
            with tarfile.open(fileobj=io.BytesIO(payload), mode="r:gz") as archive:
                names = set(archive.getnames())

        self.assertIn(
            "Mass Attack Recomp.app/Contents/MacOS/MassAttackLauncher", names
        )
        self.assertIn(b'open "$DEST"', data)

    def test_macos_app_bundle_layout(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            release = Path(folder) / "release"
            release.mkdir()
            (release / "MassAttackLauncher").write_text("bin", encoding="utf-8")
            (release / "toolchain").mkdir()
            destination = Path(folder) / "payload"
            destination.mkdir()

            app = build_installer.make_macos_app(release, destination, "1.2.3")

            self.assertEqual(app.name, "Mass Attack Recomp.app")
            self.assertTrue((app / "Contents/MacOS/MassAttackLauncher").is_file())
            self.assertTrue((app / "Contents/MacOS/toolchain").is_dir())
            self.assertTrue((app / "Contents/Resources/AppIcon.icns").is_file())
            info = plistlib.loads((app / "Contents/Info.plist").read_bytes())

        self.assertEqual(info["CFBundleExecutable"], "MassAttackLauncher")
        self.assertEqual(info["CFBundleIdentifier"], build_installer.APP_ID)
        self.assertEqual(info["CFBundleShortVersionString"], "1.2.3")

    def _release(self, folder: str) -> Path:
        release = Path(folder) / "release"
        release.mkdir()
        (release / "MassAttackLauncher.exe").write_text("bin", encoding="utf-8")
        (release / "recomplauncher.json").write_text("{}", encoding="utf-8")
        (release / "THIRD_PARTY_NOTICES.md").write_text(
            "notices", encoding="utf-8")
        licenses = release / "licenses"
        licenses.mkdir()
        (licenses / "GPL-3.0-or-later.txt").write_text(
            "gpl", encoding="utf-8")
        assets = release / "assets"
        assets.mkdir()
        (assets / "icon.png").write_text("png", encoding="utf-8")
        return release

    def test_windows_portable_zip_has_manifest_at_root(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            release = self._release(folder)
            out = Path(folder) / "out"
            out.mkdir()
            result = build_installer.build_windows_zip(
                release, out, "1.2.3", "x64"
            )
            with zipfile.ZipFile(result) as archive:
                names = set(archive.namelist())
        self.assertEqual(result.name, "MassAttackRecomp-1.2.3-Windows-x64.zip")
        self.assertIn("MassAttackLauncher.exe", names)
        self.assertIn("recomplauncher.json", names)
        self.assertIn("assets/icon.png", names)
        self.assertIn("THIRD_PARTY_NOTICES.md", names)
        self.assertIn("licenses/GPL-3.0-or-later.txt", names)
        self.assertNotIn("release/MassAttackLauncher.exe", names)

    def test_linux_portable_tar_has_manifest_at_root(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            release = self._release(folder)
            out = Path(folder) / "out"
            out.mkdir()
            result = build_installer.build_linux_tar(
                release, out, "1.2.3", "x64"
            )
            with tarfile.open(result) as archive:
                names = set(archive.getnames())
        self.assertEqual(result.name, "MassAttackRecomp-1.2.3-Linux-x64.tar.gz")
        self.assertIn("MassAttackLauncher.exe", names)
        self.assertIn("recomplauncher.json", names)
        self.assertIn("assets/icon.png", names)
        self.assertIn("THIRD_PARTY_NOTICES.md", names)
        self.assertIn("licenses/GPL-3.0-or-later.txt", names)

    def test_macos_portable_zip_has_app_and_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            release = self._release(folder)
            out = Path(folder) / "out"
            out.mkdir()
            result = build_installer.build_macos_zip(
                release, out, "1.2.3", "universal"
            )
            with zipfile.ZipFile(result) as archive:
                names = set(archive.namelist())
        self.assertEqual(
            result.name, "MassAttackRecomp-1.2.3-macOS-universal.zip"
        )
        self.assertIn("recomplauncher.json", names)
        self.assertTrue(
            any(
                name.startswith("Mass Attack Recomp.app/Contents/")
                for name in names
            )
        )
        self.assertIn(
            "Mass Attack Recomp.app/Contents/MacOS/THIRD_PARTY_NOTICES.md",
            names,
        )
        self.assertIn(
            "Mass Attack Recomp.app/Contents/MacOS/licenses/"
            "GPL-3.0-or-later.txt",
            names,
        )


if __name__ == "__main__":
    unittest.main()
