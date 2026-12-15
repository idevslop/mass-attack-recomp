#!/usr/bin/env python3
"""Tests for the Kirby launcher and its RecompLauncher manifest."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"
ROOT = TOOLS.parent
sys.path.insert(0, str(TOOLS))

import launcher  # noqa: E402


class LauncherTests(unittest.TestCase):
    def test_manifest_has_launch_and_prepare(self) -> None:
        data = json.loads(
            (ROOT / "recomplauncher.json").read_text(encoding="utf-8")
        )
        self.assertEqual(data["format"], 1)
        self.assertEqual(
            data["inputs"][0]["check"]["ids"], ["TADE"]
        )
        dumps = {dump["crc32"] for dump in data["inputs"][0]["dumps"]}
        self.assertEqual(dumps, {"9a6e02f9"})
        self.assertEqual(
            data["prepare"]["program"], data["start"]["program"]
        )
        self.assertIn("--game={input:game}", data["prepare"]["args"])
        self.assertIn("--mods", data["prepare"]["args"])
        self.assertIn("{data}/mods", data["prepare"]["args"])
        self.assertTrue(data["prepare"]["keeps_copy"])
        self.assertIn(
            "{data}/build/build-state.json", data["prepare"]["done"][0]
        )
        self.assertIn("--rom={data}/build/input.nds", data["start"]["args"])
        self.assertIn("{data}/saves/kirby.sav", data["start"]["args"])
        self.assertIn("mods", data["folders"])
        self.assertTrue(
            any(action.get("id") == "mods" for action in data["actions"])
        )
        self.assertTrue(data["settings"])

    def test_prepare_namespace_without_mods_uses_default(self) -> None:
        work = Path("example") / "build"
        args = argparse.Namespace(game=None, rom=None, work=work)
        self.assertEqual(
            launcher.resolve_mods_dir(args, work),
            (work.parent / "mods").resolve(),
        )
        args.mods = Path("custom") / "mods"
        self.assertEqual(
            launcher.resolve_mods_dir(args, work),
            (Path("custom") / "mods").resolve(),
        )

    def test_savestate_policy_flags_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "launcher-settings.json"
            self.assertEqual(launcher.play.savestate_policy_flags(path), [])
            path.write_text(
                json.dumps({"autosave": "on", "autoload": "off"}),
                encoding="utf-8",
            )
            self.assertEqual(
                launcher.play.savestate_policy_flags(path),
                ["--autosave-on-exit"],
            )
            path.write_text(
                json.dumps({"autosave": True, "autoload": "true"}),
                encoding="utf-8",
            )
            self.assertEqual(
                launcher.play.savestate_policy_flags(path),
                ["--autosave-on-exit", "--autoload-on-start"],
            )
            path.write_text("not json", encoding="utf-8")
            self.assertEqual(launcher.play.savestate_policy_flags(path), [])

    def test_has_build_requires_manifest_and_runner(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            self.assertFalse(launcher.has_build(work))
            (work / "manifest.json").write_text("{}", encoding="utf-8")
            self.assertFalse(launcher.has_build(work))
            runner = launcher.built_runner(work)
            runner.parent.mkdir(parents=True)
            runner.write_bytes(b"")
            self.assertTrue(launcher.has_build(work))

    def test_build_needs_rebuild_after_launcher_change(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            self.assertFalse(launcher.build_needs_rebuild(work))

            (work / "manifest.json").write_text("{}", encoding="utf-8")
            (work / "input.nds").write_bytes(b"rom")
            runner = launcher.built_runner(work)
            runner.parent.mkdir(parents=True)
            runner.write_bytes(b"")

            # No build-state means this build predates the current launcher.
            self.assertTrue(launcher.build_needs_rebuild(work))

            state = {
                "version": launcher.LAUNCHER_VERSION,
                "codegen_sha1": launcher.codegen_identity(),
            }
            launcher.build_state_path(work).write_text(
                json.dumps(state), encoding="utf-8"
            )
            self.assertFalse(launcher.build_needs_rebuild(work))

            # A UI-only launcher change must not force a rebuild.
            state["launcher_sha1"] = "ui-only-launcher-change"
            launcher.build_state_path(work).write_text(
                json.dumps(state), encoding="utf-8"
            )
            self.assertFalse(launcher.build_needs_rebuild(work))

            # A codegen change must force a rebuild.
            state["codegen_sha1"] = "older-codegen"
            launcher.build_state_path(work).write_text(
                json.dumps(state), encoding="utf-8"
            )
            self.assertTrue(launcher.build_needs_rebuild(work))

    def test_codegen_identity_tracks_runner_patches(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            patch_dir = root / "patches" / "ndsrecomp"
            patch_dir.mkdir(parents=True)
            patch = patch_dir / "runtime_menu_core.inc"
            patch.write_text("menu v1", encoding="utf-8")
            saved = (
                launcher.ROOT,
                launcher.TOOLS,
                launcher.IS_FROZEN,
            )
            try:
                launcher.ROOT = root
                launcher.TOOLS = root / "tools"
                launcher.IS_FROZEN = True
                first = launcher.codegen_identity()
                patch.write_text("menu v2", encoding="utf-8")
                second = launcher.codegen_identity()
            finally:
                (
                    launcher.ROOT,
                    launcher.TOOLS,
                    launcher.IS_FROZEN,
                ) = saved
            self.assertNotEqual(first, second)

    def test_extract_zip_rom(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            import zipfile

            root = Path(folder)
            rom = root / "game.nds"
            rom.write_bytes(b"\x00" * 0x200)
            archive = root / "game.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                zf.write(rom, "game.nds")
            target = root / "build" / "input.nds"
            launcher.extract_zip_rom(archive, target)

            self.assertEqual(target.read_bytes(), rom.read_bytes())

    def test_validate_rom_accepts_usa_game_code(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            rom = Path(folder) / "game.nds"
            rom.write_bytes(b"\x00" * 0x200)
            data = bytearray(rom.read_bytes())
            data[0x0C:0x10] = b"TADE"
            rom.write_bytes(data)
            info = launcher.validate_rom(rom)

        self.assertEqual(info["game_code"], "TADE")
        self.assertEqual(info["region"], "USA")

    def test_validate_rom_rejects_europe_game_code(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            rom = Path(folder) / "game.nds"
            rom.write_bytes(b"\x00" * 0x200)
            data = bytearray(rom.read_bytes())
            data[0x0C:0x10] = b"TADP"
            rom.write_bytes(data)
            with self.assertRaises(SystemExit) as raised:
                launcher.validate_rom(rom)

        message = str(raised.exception)
        self.assertIn("Europe version", message)
        self.assertIn("USA version", message)
        self.assertIn("legally", message)

    def test_launchservices_argument_is_ignored(self) -> None:
        self.assertEqual(
            launcher.normalize_argv(["-psn_0_12345", "--help"]), ["--help"]
        )

    def test_system_exit_code_handles_strings(self) -> None:
        self.assertIsNone(launcher.system_exit_code(SystemExit(0)))
        self.assertIsNone(launcher.system_exit_code(SystemExit(None)))
        self.assertEqual(launcher.system_exit_code(SystemExit(2)), 2)
        self.assertEqual(
            launcher.system_exit_code(
                SystemExit("runner build failed with exit code 1")
            ),
            1,
        )

    def test_validate_rom_rejects_other_game(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            rom = Path(folder) / "game.nds"
            rom.write_bytes(b"\x00" * 0x200)
            data = bytearray(rom.read_bytes())
            data[0x0C:0x10] = b"XXXX"
            rom.write_bytes(data)
            with self.assertRaises(SystemExit):
                launcher.validate_rom(rom)


if __name__ == "__main__":
    unittest.main()
