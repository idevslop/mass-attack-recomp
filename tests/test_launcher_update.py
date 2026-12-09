#!/usr/bin/env python3
"""Tests for GitHub update checking and OS-aware asset selection."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import build_launcher_exe  # noqa: E402
import launcher  # noqa: E402
import launcher_update  # noqa: E402

ASSETS = [
    {
        "name": "MassAttackRecomp-0.0.13-Linux-x64.run",
        "browser_download_url": "https://example/linux.run",
        "digest": "sha256:abc",
        "size": 10,
    },
    {
        "name": "MassAttackRecomp-0.0.13-macOS-arm64.pkg",
        "browser_download_url": "https://example/mac-arm64.pkg",
        "digest": "sha256:def",
        "size": 20,
    },
    {
        "name": "MassAttackRecomp-0.0.13-macOS-x64.pkg",
        "browser_download_url": "https://example/mac-x64.pkg",
        "digest": "sha256:ghi",
        "size": 30,
    },
    {
        "name": "MassAttackRecomp-0.0.13-macOS-universal.pkg",
        "browser_download_url": "https://example/mac-universal.pkg",
        "digest": "sha256:mno",
        "size": 35,
    },
    {
        "name": "MassAttackRecomp-0.0.13-Windows-x64-Setup.exe",
        "browser_download_url": "https://example/windows.exe",
        "digest": "sha256:jkl",
        "size": 40,
    },
]


class UpdateTests(unittest.TestCase):
    def test_version_comparison(self) -> None:
        self.assertEqual(launcher_update.version_parts("v0.0.13"), (0, 0, 13))
        self.assertTrue(launcher_update.is_newer("0.0.13", "0.0.12"))
        self.assertFalse(launcher_update.is_newer("0.0.12", "0.0.12"))
        self.assertFalse(launcher_update.is_newer("main", "0.0.12"))

    def test_ssl_context_is_available(self) -> None:
        # The frozen macOS app must not depend on the host OpenSSL CA paths.
        self.assertIsNotNone(launcher_update._ssl_context())

    def test_asset_selection_is_os_aware(self) -> None:
        windows = launcher_update.select_asset(ASSETS, "Windows", "AMD64")
        linux = launcher_update.select_asset(ASSETS, "Linux", "x86_64")
        mac_arm = launcher_update.select_asset(ASSETS, "Darwin", "arm64")
        mac_x64 = launcher_update.select_asset(ASSETS, "Darwin", "x86_64")

        self.assertEqual(windows[0], "MassAttackRecomp-0.0.13-Windows-x64-Setup.exe")
        self.assertEqual(linux[0], "MassAttackRecomp-0.0.13-Linux-x64.run")
        self.assertEqual(
            mac_arm[0], "MassAttackRecomp-0.0.13-macOS-universal.pkg"
        )
        self.assertEqual(
            mac_x64[0], "MassAttackRecomp-0.0.13-macOS-universal.pkg"
        )

    def test_missing_platform_asset_returns_none(self) -> None:
        only_windows = [
            asset for asset in ASSETS if "Windows" in asset["name"]
        ]
        self.assertIsNone(
            launcher_update.select_asset(only_windows, "Darwin", "arm64")
        )

    def test_release_version_strips_v(self) -> None:
        self.assertEqual(build_launcher_exe.release_version("v0.0.13"), "0.0.13")
        self.assertEqual(build_launcher_exe.release_version("0.0.13"), "0.0.13")

    def test_app_version_fallback(self) -> None:
        self.assertTrue(launcher.app_version())


if __name__ == "__main__":
    unittest.main()
