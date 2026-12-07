#!/usr/bin/env python3
"""Tests for the ROM patch mod loader."""

from __future__ import annotations

import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import mod_loader  # noqa: E402


def bps_encode(value: int) -> bytes:
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value == 0:
            out.append(0x80 | byte)
            break
        out.append(byte)
        value -= 1
    return bytes(out)


def make_bps(source: bytes, target: bytes) -> bytes:
    body = b"BPS1"
    body += bps_encode(len(source))
    body += bps_encode(len(target))
    body += bps_encode(0)
    body += bytes([1])  # TargetRead: the whole target is literal
    body += bps_encode(len(target))
    body += target
    body += struct.pack("<I", zlib.crc32(source) & 0xFFFFFFFF)
    body += struct.pack("<I", zlib.crc32(target) & 0xFFFFFFFF)
    body += struct.pack("<I", zlib.crc32(body) & 0xFFFFFFFF)
    return body


def make_bps_actions(source: bytes, target: bytes, actions: bytes) -> bytes:
    body = b"BPS1"
    body += bps_encode(len(source))
    body += bps_encode(len(target))
    body += bps_encode(0)
    body += actions
    body += struct.pack("<I", zlib.crc32(source) & 0xFFFFFFFF)
    body += struct.pack("<I", zlib.crc32(target) & 0xFFFFFFFF)
    body += struct.pack("<I", zlib.crc32(body) & 0xFFFFFFFF)
    return body


def make_ips(offset: int, data: bytes) -> bytes:
    return (
        b"PATCH"
        + offset.to_bytes(3, "big")
        + len(data).to_bytes(2, "big")
        + data
        + b"EOF"
    )


class ModLoaderTests(unittest.TestCase):
    def test_ips_patch(self) -> None:
        source = b"0123456789"
        target = mod_loader.apply_ips(source, make_ips(2, b"abc"))
        self.assertEqual(target, b"01abc56789")

    def test_ips_rle_and_extension(self) -> None:
        patch = b"PATCH" + (8).to_bytes(3, "big") + b"\x00\x00" + (
            3
        ).to_bytes(2, "big") + b"\x55" + b"EOF"
        self.assertEqual(
            mod_loader.apply_ips(b"short", patch), b"short\x00\x00\x00UUU"
        )

    def test_bps_patch(self) -> None:
        source = b"hello world"
        target = b"hello MOD world"
        self.assertEqual(
            mod_loader.apply_bps(source, make_bps(source, target)), target
        )

    def test_bps_source_and_target_copy(self) -> None:
        source = b"abcdefghij"
        target = b"abcdefabc"
        actions = (
            bytes([2]) + bps_encode(6) + bps_encode(0)  # SourceCopy
            + bytes([3]) + bps_encode(3) + bps_encode(0)  # TargetCopy
        )
        patch = make_bps_actions(source, target, actions)
        self.assertEqual(mod_loader.apply_bps(source, patch), target)

    def test_bps_rejects_wrong_source(self) -> None:
        patch = make_bps(b"abc", b"xyz")
        with self.assertRaises(SystemExit):
            mod_loader.apply_bps(b"wrong", patch)

    def test_discover_mods_respects_enabled_and_order(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            mods = Path(folder)
            first = mods / "first"
            first.mkdir()
            (first / "mod.toml").write_text(
                '[mod]\nname = "First"\norder = 2\n', encoding="utf-8"
            )
            (first / "one.ips").write_bytes(make_ips(0, b"x"))
            second = mods / "second"
            second.mkdir()
            (second / "mod.toml").write_text(
                '[mod]\nname = "Second"\norder = 1\n', encoding="utf-8"
            )
            (second / "two.bps").write_bytes(b"unused")
            disabled = mods / "disabled"
            disabled.mkdir()
            (disabled / ".disabled").write_text("", encoding="utf-8")
            (disabled / "no.ips").write_bytes(make_ips(0, b"x"))
            discovered = mod_loader.discover_mods(mods)
            names = [mod.name for mod in discovered]
            enabled = [mod.enabled for mod in discovered]
        self.assertEqual(names, ["disabled", "Second", "First"])
        self.assertEqual(enabled, [False, True, True])

    def test_apply_mods_layers_patches_and_keeps_source(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            mods = root / "mods"
            mod = mods / "demo"
            mod.mkdir(parents=True)
            (mod / "mod.toml").write_text(
                '[mod]\nname = "Demo"\n', encoding="utf-8"
            )
            (mod / "rom.ips").write_bytes(make_ips(1, b"XY"))
            source = root / "clean.nds"
            source.write_bytes(b"0123456789")
            destination = root / "patched.nds"

            result = mod_loader.apply_mods(source, destination, mods)

            self.assertEqual(source.read_bytes(), b"0123456789")
            self.assertEqual(destination.read_bytes(), b"0XY3456789")
            self.assertTrue(result.changed)
            self.assertEqual(result.applied, ["Demo"])

    def test_ensure_mods_folder_writes_readme_once(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            mods = Path(folder) / "mods"
            mod_loader.ensure_mods_folder(mods)
            readme = mods / "README.txt"
            self.assertTrue(readme.is_file())
            before = readme.read_text(encoding="utf-8")
            mod_loader.ensure_mods_folder(mods)
            self.assertEqual(readme.read_text(encoding="utf-8"), before)


if __name__ == "__main__":
    unittest.main()
