#!/usr/bin/env python3
"""Inspect, export, import and back up the cartridge save.

The port uses a raw 256 KiB flash image at ``<work>/state/kirby.sav``. This
tool moves that image in and out without touching the loaded game:

    python tools/save_tool.py info
    python tools/save_tool.py export --out kirby-backup.sav
    python tools/save_tool.py export --out kirby-backup.dsv --format dsv
    python tools/save_tool.py import --in kirby-backup.dsv
    python tools/save_tool.py backup

Imported files can be raw 256 KiB `.sav` images, DeSmuME/DraStic `.dsv`
images with the standard 122-byte DeSmuME footer, or Action Replay Max DS
`.duc` files; the payload is extracted automatically. The previous save is
copied to a timestamped `.bak-*` file before an import overwrites it.
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import struct
from datetime import datetime
from pathlib import Path

from runtime_paths import data_root

ROOT = data_root()
DEFAULT_WORK = ROOT / "work" / "ndsrecomp"
SAVE_SIZE = 262144
DESMUME_COOKIE = b"|-DESMUME SAVE-|"
DESMUME_FOOTER_TEXT = (
    b"|<--Snip above here to create a raw sav by excluding this "
    b"DeSmuME savedata footer:"
)
DESMUME_FOOTER_SIZE = len(DESMUME_FOOTER_TEXT) + 24 + len(DESMUME_COOKIE)
# Kirby Mass Attack stores a 256 KiB FLASH save. These are the matching
# DeSmuME footer fields (FLASH 2Mbit, 3-byte addresses).
DESMUME_SAVE_TYPE = 5
DESMUME_ADDRESS_SIZE = 3


def resolve_save(work: Path, save: Path | None) -> Path:
    return save.resolve() if save else (work / "state" / "kirby.sav").resolve()


def detect_format(data: bytes) -> str:
    if len(data) == SAVE_SIZE:
        return "raw"
    if data.endswith(DESMUME_COOKIE) and len(data) >= DESMUME_FOOTER_SIZE:
        return "desmume-dsv"
    if b"wadogo" in data:
        return "action-replay-duc"
    return "unknown"


def describe(path: Path) -> dict:
    if not path.is_file():
        raise SystemExit(f"save not found: {path}")
    data = path.read_bytes()
    return {
        "path": str(path),
        "size": len(data),
        "format": detect_format(data),
        "sha1": hashlib.sha1(data).hexdigest(),
        "modified": datetime.fromtimestamp(path.stat().st_mtime).isoformat(
            timespec="seconds"
        ),
        "blank": all(value == 0xFF for value in data[:0x100]),
    }


def timestamped(path: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    candidate = path.with_name(f"{path.name}.bak-{stamp}")
    counter = 1
    while candidate.exists():
        candidate = path.with_name(f"{path.name}.bak-{stamp}-{counter}")
        counter += 1
    return candidate


def export_save(source: Path, destination: Path) -> Path:
    if not source.is_file():
        raise SystemExit(f"save not found: {source}")
    if source.resolve() == destination.resolve():
        raise SystemExit("source and destination are the same file")
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
    return destination


def desmume_dsv_payload(data: bytes) -> bytes | None:
    """Return the raw payload from a DeSmuME .dsv, or None if not a .dsv.

    A .dsv is the raw save followed by the 82-byte DeSmuME footer text, six
    little-endian u32 fields and the ``|-DESMUME SAVE-|`` cookie. The footer's
    ``padded_size`` field is where the raw save ends.
    """
    if len(data) < DESMUME_FOOTER_SIZE or not data.endswith(DESMUME_COOKIE):
        return None
    footer = data[-40:]
    if struct.unpack_from("<I", footer, 20)[0] != 0:
        return None
    _written, padded, _save_type, _address_size, _mem_size = struct.unpack_from(
        "<5I", footer, 0)
    if padded != SAVE_SIZE:
        raise SystemExit(
            f"DeSmuME .dsv raw save is {padded} bytes; expected {SAVE_SIZE}"
        )
    return data[:padded]


def write_desmume_dsv(source: Path, destination: Path) -> Path:
    """Write a raw 256 KiB save with the standard DeSmuME footer."""
    if not source.is_file():
        raise SystemExit(f"save not found: {source}")
    if source.resolve() == destination.resolve():
        raise SystemExit("source and destination are the same file")
    data = source.read_bytes()
    if len(data) != SAVE_SIZE:
        raise SystemExit(
            f"{source} is {len(data)} bytes; expected a {SAVE_SIZE}-byte save"
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    footer = struct.pack(
        "<6I",
        SAVE_SIZE,
        SAVE_SIZE,
        DESMUME_SAVE_TYPE,
        DESMUME_ADDRESS_SIZE,
        SAVE_SIZE,
        0,
    ) + DESMUME_COOKIE
    destination.write_bytes(data + DESMUME_FOOTER_TEXT + footer)
    return destination


def read_save_payload(path: Path) -> bytes:
    """Return the 256 KiB save payload from raw, .dsv or .duc input."""
    if not path.is_file():
        raise SystemExit(f"import file not found: {path}")
    data = path.read_bytes()
    if len(data) == SAVE_SIZE:
        return data
    dsv = desmume_dsv_payload(data)
    if dsv is not None:
        return dsv
    # Action Replay Max DS .duc files carry a small header before the raw
    # flash image. The game save itself starts at the "wadogo" magic.
    offset = data.find(b"wadogo")
    if offset >= 0 and len(data) - offset >= SAVE_SIZE:
        return data[offset : offset + SAVE_SIZE]
    raise SystemExit(
        f"{path} is {len(data)} bytes and does not contain a {SAVE_SIZE}-byte save"
    )


def import_save(source: Path, destination: Path) -> Path | None:
    payload = read_save_payload(source)
    backup = None
    if destination.is_file():
        backup = timestamped(destination)
        shutil.copy2(destination, backup)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(payload)
    return backup


def backup_save(source: Path) -> Path:
    if not source.is_file():
        raise SystemExit(f"save not found: {source}")
    destination = timestamped(source)
    shutil.copy2(source, destination)
    return destination


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=DEFAULT_WORK)
    parser.add_argument("--save", type=Path, help="override the save path")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("info", help="print size, format, SHA-1 and timestamp")
    export = sub.add_parser("export", help="copy the save to another path")
    export.add_argument("--out", type=Path, required=True)
    export.add_argument(
        "--format",
        choices=("raw", "dsv"),
        default="raw",
        help="raw .sav (default) or DeSmuME/DraStic .dsv",
    )
    import_ = sub.add_parser(
        "import", help="replace the save from raw, .dsv or .duc input")
    import_.add_argument("--in", dest="source", type=Path, required=True)
    sub.add_parser("backup", help="copy the save to a timestamped backup")

    args = parser.parse_args(argv)
    save = resolve_save(args.work, args.save)

    if args.command == "info":
        info = describe(save)
        for key, value in info.items():
            print(f"{key}: {value}")
        return 0
    if args.command == "export":
        if args.format == "dsv":
            destination = write_desmume_dsv(save, args.out.resolve())
            print(f"exported {save} -> {destination} (DeSmuME .dsv)")
        else:
            destination = export_save(save, args.out.resolve())
            print(f"exported {save} -> {destination}")
        return 0
    if args.command == "import":
        backup = import_save(args.source.resolve(), save)
        if backup:
            print(f"backed up previous save to {backup}")
        print(f"imported {args.source.resolve()} -> {save}")
        return 0
    if args.command == "backup":
        destination = backup_save(save)
        print(f"backed up {save} -> {destination}")
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
