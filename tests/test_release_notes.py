#!/usr/bin/env python3
"""Tests for the release downloads table."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import release_notes  # noqa: E402


class ReleaseNotesTests(unittest.TestCase):
    def test_table_links_every_installer(self) -> None:
        table = release_notes.download_table("v0.0.18")
        for suffix in (
            "Windows-x64-Setup.exe",
            "Linux-x64.run",
            "macOS-universal.pkg",
            "Android-arm64.apk",
        ):
            self.assertIn(
                f"https://github.com/idevslop/mass-attack-recomp/releases/"
                f"download/v0.0.18/MassAttackRecomp-0.0.18-{suffix}",
                table,
            )
        self.assertIn("RecompLauncher", table)
        self.assertIn("`.zip`", table)
        self.assertIn("`.tar.gz`", table)
        self.assertIn("THIRD_PARTY_NOTICES.md", table)
        self.assertIn("licenses/", table)

    def test_version_without_v_is_normalized(self) -> None:
        table = release_notes.download_table("0.0.18")
        self.assertIn("/download/v0.0.18/", table)
        self.assertIn("MassAttackRecomp-0.0.18-Windows-x64-Setup.exe", table)

    def test_missing_assets_are_omitted(self) -> None:
        assets = {
            "MassAttackRecomp-0.1.0-Windows-x64-Setup.exe",
            "MassAttackRecomp-0.1.0-Linux-x64.run",
            "MassAttackRecomp-0.1.0-macOS-universal.pkg",
            "MassAttackRecomp-0.1.0-Android-arm64.apk",
        }
        table = release_notes.download_table("v0.1.0", assets=assets)
        self.assertIn("Windows-x64-Setup.exe", table)
        self.assertIn("macOS-universal.pkg", table)
        self.assertNotIn("macOS-x64.pkg", table)
        self.assertNotIn("macOS-arm64.pkg", table)
        self.assertNotIn("macOS Apple Silicon", table)


if __name__ == "__main__":
    unittest.main()
