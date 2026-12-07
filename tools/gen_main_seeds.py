#!/usr/bin/env python3
"""Regenerate tools/kirby_main_seeds.py from a Tier-3 collection.

Reads the `tier3-by-bank.json` written by a development route, keeps the PCs
owned by the static ARM9 main image, and emits an address-only bundle. The
build still reads the bytes from the player's ROM.

Usage:
    python tools/gen_main_seeds.py <work>/probe-all/tier3-by-bank.json
"""
from __future__ import annotations

import argparse
import base64
import json
import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"


def pack(pairs: set[tuple[int, str]]) -> str:
    raw = bytearray()
    for address, mode in sorted(pairs):
        raw += struct.pack(
            "<I", address | (0x80000000 if mode == "thumb" else 0)
        )
    return base64.b64encode(zlib.compress(bytes(raw), 9)).decode("ascii")


def render(blob: str) -> str:
    lines = [
        '"""Address-only entry seeds for the static ARM9 main image.',
        "",
        "The cartridge's low 0x02000000-0x02004000 stub executes before the",
        "decoded boot block takes over, but the boot tracer does not reach all",
        "of its branches. This bundle carries observed entry points only (no",
        "game bytes); the bytes still come from the player's ROM.",
        '"""',
        "",
        "from __future__ import annotations",
        "",
        "import base64",
        "import struct",
        "import zlib",
        "",
        "_BLOB = (",
    ]
    for index in range(0, len(blob), 96):
        lines.append(f'    "{blob[index:index + 96]}"')
    lines += [
        ")",
        "",
        "",
        "def seeds() -> list[tuple[int, str]]:",
        "    raw = zlib.decompress(base64.b64decode(_BLOB))",
        "    result: list[tuple[int, str]] = []",
        "    for (value,) in struct.iter_unpack(\"<I\", raw):",
        "        thumb = bool(value & 0x80000000)",
        "        result.append((value & 0x7FFFFFFF, \"thumb\" if thumb else \"arm\"))",
        "    return result",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "report",
        type=Path,
        nargs="?",
        default=ROOT / "work" / "decov3" / "probe-all" / "tier3-by-bank.json",
    )
    parser.add_argument(
        "--flat",
        type=Path,
        default=None,
        help="all-tier3.json next to the report (preferred when present)",
    )
    parser.add_argument("--rom", type=Path, default=Path(
        "D:/Emulation/roms/nds/Kirby Mass Attack (USA) (En,Fr,Es).nds"
    ))
    parser.add_argument(
        "--out", type=Path, default=TOOLS / "kirby_main_seeds.py"
    )
    args = parser.parse_args(argv)
    if not args.report.is_file():
        raise SystemExit(f"report not found: {args.report}")
    flat_path = args.flat or (args.report.parent / "all-tier3.json")

    sys.path.insert(0, str(TOOLS))
    from nds_image import NdsImage  # noqa: E402

    image = NdsImage(str(args.rom))
    low = image.arm9_base
    high = low + len(image.arm9_data)

    if flat_path.is_file():
        rows = json.loads(flat_path.read_text(encoding="utf-8"))
        pairs = {
            (int(row["pc"]) & ~1, "thumb" if int(row["thumb"]) else "arm")
            for row in rows
            if low <= int(row["pc"]) < high
        }
    else:
        report = json.loads(args.report.read_text(encoding="utf-8"))
        bank_rows = report.get("banks", {}).get("kma_arm9_main")
        if not bank_rows:
            raise SystemExit("no Tier-3 rows for kma_arm9_main")
        pairs = {
            (int(row["pc"]) & ~1, "thumb" if int(row["thumb"]) else "arm")
            for row in bank_rows["top"]
            if low <= int(row["pc"]) < high
        }
    if not pairs:
        raise SystemExit("empty seed set")
    args.out.write_text(render(pack(pairs)), encoding="utf-8", newline="\n")
    print(f"wrote {args.out}: {len(pairs)} main seeds")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
