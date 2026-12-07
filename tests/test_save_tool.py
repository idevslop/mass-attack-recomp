#!/usr/bin/env python3
"""Tests for the cartridge save import/export tool."""

from __future__ import annotations

import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import save_tool  # noqa: E402


class SaveToolTests(unittest.TestCase):
    def test_export_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            save = root / "state" / "kirby.sav"
            save.parent.mkdir(parents=True)
            data = bytes(index & 0xFF for index in range(save_tool.SAVE_SIZE))
            save.write_bytes(data)
            exported = save_tool.export_save(save, root / "backup.sav")

            self.assertEqual(exported.read_bytes(), data)
            info = save_tool.describe(save)
            self.assertEqual(info["size"], save_tool.SAVE_SIZE)
            self.assertEqual(info["sha1"], hashlib.sha1(data).hexdigest())

    def test_import_validates_size_and_backs_up(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            save = root / "kirby.sav"
            save.write_bytes(b"\x11" * save_tool.SAVE_SIZE)
            incoming = root / "incoming.sav"
            incoming.write_bytes(b"\x22" * save_tool.SAVE_SIZE)

            backup = save_tool.import_save(incoming, save)

            self.assertIsNotNone(backup)
            self.assertEqual(backup.read_bytes(), b"\x11" * save_tool.SAVE_SIZE)
            self.assertEqual(save.read_bytes(), b"\x22" * save_tool.SAVE_SIZE)

    def test_import_rejects_wrong_size(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            incoming = root / "incoming.sav"
            incoming.write_bytes(b"\x00" * 0x100)
            with self.assertRaises(SystemExit):
                save_tool.import_save(incoming, root / "kirby.sav")

    def test_import_accepts_duc_header(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            payload = b"wadogo-00-1f" + b"\x44" * (
                save_tool.SAVE_SIZE - len(b"wadogo-00-1f")
            )
            source = root / "save.duc"
            source.write_bytes(b"ARDS" + b"\x00" * 496 + payload)
            destination = root / "kirby.sav"

            save_tool.import_save(source, destination)

            self.assertEqual(destination.read_bytes(), payload)

    def test_backup_is_timestamped_and_distinct(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            save = Path(folder) / "kirby.sav"
            save.write_bytes(b"\x33" * save_tool.SAVE_SIZE)
            first = save_tool.backup_save(save)
            second = save_tool.backup_save(save)

            self.assertTrue(first.is_file())
            self.assertTrue(second.is_file())
            self.assertNotEqual(first, second)

    def test_desmume_dsv_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            save = root / "kirby.sav"
            raw = bytes(index & 0xFF for index in range(save_tool.SAVE_SIZE))
            save.write_bytes(raw)

            dsv = save_tool.write_desmume_dsv(save, root / "kirby.dsv")
            data = dsv.read_bytes()

            self.assertEqual(
                save_tool.DESMUME_FOOTER_SIZE,
                82 + 24 + 16,
            )
            self.assertEqual(len(data), save_tool.SAVE_SIZE + 122)
            self.assertTrue(data.endswith(save_tool.DESMUME_COOKIE))
            self.assertEqual(save_tool.detect_format(data), "desmume-dsv")
            self.assertEqual(save_tool.read_save_payload(dsv), raw)

    def test_import_accepts_desmume_dsv(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "kirby.sav"
            raw = b"\x55" * save_tool.SAVE_SIZE
            source.write_bytes(raw)
            dsv = save_tool.write_desmume_dsv(source, root / "kirby.dsv")
            destination = root / "imported.sav"

            save_tool.import_save(dsv, destination)

            self.assertEqual(destination.read_bytes(), raw)

    def test_describe_reports_format(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            raw = root / "kirby.sav"
            raw.write_bytes(b"\x00" * save_tool.SAVE_SIZE)
            self.assertEqual(save_tool.describe(raw)["format"], "raw")

            dsv = save_tool.write_desmume_dsv(raw, root / "kirby.dsv")
            self.assertEqual(save_tool.describe(dsv)["format"], "desmume-dsv")


if __name__ == "__main__":
    unittest.main()
