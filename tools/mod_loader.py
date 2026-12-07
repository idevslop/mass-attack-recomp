#!/usr/bin/env python3
"""Apply user mods to the ROM before the recompiler builds it.

A mod is one folder under ``<data>/mods``. It may contain an optional
``mod.toml`` and one or more ``.ips`` or ``.bps`` patches. Enabled mods are
applied in order to a pristine copy of the player's own ROM; the patched copy
is what the recompiler reads, so changing a mod forces a rebuild.

There are no official mods for Kirby Mass Attack yet. The folder and patch
loader are ready for ROM hacks and translation patches; they never ship game
data and never modify the player's original ROM file.

    python tools/mod_loader.py list --mods <data>/mods
    python tools/mod_loader.py apply --mods <data>/mods --in clean.nds --out patched.nds

``mod.toml`` is optional. Its ``[mod]`` table may set ``name``, ``version``,
``enabled``, ``order`` and an explicit ``patches`` list. Without it, every
``.ips``/``.bps`` in the folder is used, sorted by name. Add a ``.disabled``
file (or set ``enabled = false``) to turn a mod off without deleting it.
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import struct
import sys
import zlib

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10 launcher builds
    import tomli as tomllib
from dataclasses import dataclass, field
from pathlib import Path

PATCH_SUFFIXES = (".ips", ".bps")
UNSUPPORTED_SUFFIXES = (".xdelta", ".ups")
SUPPORTED_NOTE = "Convert .xdelta/.ups patches to .bps or .ips."

README = """Mass Attack Recomp mods

Each folder here is one mod. A mod can contain .ips or .bps patches. They are
applied in order to a pristine copy of your own ROM before the game is rebuilt,
so a mod changes the build, not your original file.

Optional mod.toml:

    [mod]
    name = "My mod"
    version = "1.0"
    enabled = true
    order = 0
    # patches = ["rom.bps"]

Without a mod.toml, every .ips/.bps in the folder is applied in name order.
To disable a mod, set enabled = false or add a file named .disabled. Changing
mods forces a rebuild on the next launch.

There are no official Kirby Mass Attack mods yet. Do not put a ROM in this
folder; patches are applied to the copy the launcher already made.
"""


@dataclass
class Mod:
    name: str
    path: Path
    enabled: bool = True
    order: int = 0
    patches: list[Path] = field(default_factory=list)


@dataclass
class ApplyResult:
    applied: list[str]
    patches: list[str]
    sha1: str
    changed: bool


def ensure_mods_folder(mods_dir: Path) -> Path:
    mods_dir.mkdir(parents=True, exist_ok=True)
    readme = mods_dir / "README.txt"
    if not readme.is_file():
        readme.write_text(README, encoding="utf-8")
    return mods_dir


def _metadata(folder: Path) -> dict:
    path = folder / "mod.toml"
    if not path.is_file():
        return {}
    try:
        with path.open("rb") as handle:
            data = tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError) as error:
        raise SystemExit(f"{path}: {error}") from error
    section = data.get("mod", data)
    if not isinstance(section, dict):
        raise SystemExit(f"{path}: [mod] must be a table")
    return section


def discover_mods(mods_dir: Path) -> list[Mod]:
    """Return mods in application order. Missing folders are not an error."""
    if not mods_dir.is_dir():
        return []
    mods: list[Mod] = []
    for folder in sorted(mods_dir.iterdir(), key=lambda item: item.name.lower()):
        if not folder.is_dir() or folder.name.startswith("."):
            continue
        meta = _metadata(folder)
        name = str(meta.get("name", folder.name))
        enabled_value = meta.get(
            "enabled", not (folder / ".disabled").exists())
        if not isinstance(enabled_value, bool):
            raise SystemExit(f"{folder / 'mod.toml'}: enabled must be true or false")
        enabled = enabled_value
        try:
            order = int(meta.get("order", 0))
        except (TypeError, ValueError):
            raise SystemExit(f"{folder / 'mod.toml'}: order must be an integer")
        explicit = meta.get("patches")
        patches: list[Path] = []
        if isinstance(explicit, str):
            explicit = [explicit]
        if isinstance(explicit, list):
            for item in explicit:
                path = folder / str(item)
                if not path.is_file():
                    raise SystemExit(f"{folder.name}: missing patch {item}")
                patches.append(path)
        else:
            patches = sorted(
                (
                    path
                    for path in folder.iterdir()
                    if path.is_file() and path.suffix.lower() in PATCH_SUFFIXES
                ),
                key=lambda path: path.name.lower(),
            )
            unsupported = sorted(
                (
                    path
                    for path in folder.iterdir()
                    if path.is_file()
                    and path.suffix.lower() in UNSUPPORTED_SUFFIXES
                ),
                key=lambda path: path.name.lower(),
            )
            if unsupported and not patches:
                raise SystemExit(
                    f"{folder.name}: {unsupported[0].name} is not supported; "
                    f"{SUPPORTED_NOTE}"
                )
        mods.append(
            Mod(
                name=name,
                path=folder,
                enabled=enabled,
                order=order,
                patches=patches,
            )
        )
    return sorted(mods, key=lambda mod: (mod.order, mod.name.lower()))


def apply_ips(source: bytes, patch: bytes) -> bytes:
    """Apply an IPS patch. Records beyond the source extend it with zeroes."""
    if not patch.startswith(b"PATCH"):
        raise SystemExit("invalid IPS patch: missing PATCH header")
    target = bytearray(source)
    offset = 5
    while offset + 3 <= len(patch):
        if patch[offset : offset + 3] == b"EOF":
            break
        if offset + 5 > len(patch):
            raise SystemExit("invalid IPS patch: truncated record header")
        address = int.from_bytes(patch[offset : offset + 3], "big")
        size = int.from_bytes(patch[offset + 3 : offset + 5], "big")
        offset += 5
        if size == 0:
            if offset + 3 > len(patch):
                raise SystemExit("invalid IPS patch: truncated RLE record")
            count = int.from_bytes(patch[offset : offset + 2], "big")
            value = patch[offset + 2]
            offset += 3
            end = address + count
            if end > len(target):
                target.extend(b"\x00" * (end - len(target)))
            target[address:end] = bytes([value]) * count
        else:
            if offset + size > len(patch):
                raise SystemExit("invalid IPS patch: truncated data record")
            end = address + size
            if end > len(target):
                target.extend(b"\x00" * (end - len(target)))
            target[address:end] = patch[offset : offset + size]
            offset += size
    return bytes(target)


def _bps_number(data: bytes, offset: int, limit: int) -> tuple[int, int]:
    value = 0
    shift = 1
    while True:
        if offset >= limit:
            raise SystemExit("invalid BPS patch: truncated number")
        byte = data[offset]
        offset += 1
        value += (byte & 0x7F) * shift
        if byte & 0x80:
            return value, offset
        shift <<= 7
        value += shift


def _bps_signed(data: bytes, offset: int, limit: int) -> tuple[int, int]:
    value, offset = _bps_number(data, offset, limit)
    return (-(value >> 1) if value & 1 else value >> 1), offset


def apply_bps(source: bytes, patch: bytes) -> bytes:
    """Apply a BPS patch, including its source/target/patch CRC checks."""
    if not patch.startswith(b"BPS1"):
        raise SystemExit("invalid BPS patch: missing BPS1 header")
    if len(patch) < 16:
        raise SystemExit("invalid BPS patch: too short")
    body_end = len(patch) - 12
    source_crc = struct.unpack_from("<I", patch, body_end)[0]
    target_crc = struct.unpack_from("<I", patch, body_end + 4)[0]
    patch_crc = struct.unpack_from("<I", patch, body_end + 8)[0]
    if zlib.crc32(patch[:-4]) & 0xFFFFFFFF != patch_crc:
        raise SystemExit("invalid BPS patch: patch CRC mismatch")
    if zlib.crc32(source) & 0xFFFFFFFF != source_crc:
        raise SystemExit("BPS patch does not match this ROM (source CRC)")
    offset = 4
    source_size, offset = _bps_number(patch, offset, body_end)
    target_size, offset = _bps_number(patch, offset, body_end)
    metadata_size, offset = _bps_number(patch, offset, body_end)
    offset += metadata_size
    if source_size != len(source):
        raise SystemExit(
            f"BPS patch expects a {source_size}-byte ROM, got {len(source)}"
        )
    target = bytearray()
    source_relative = 0
    target_relative = 0
    while len(target) < target_size:
        if offset >= body_end:
            raise SystemExit("invalid BPS patch: truncated action")
        action = patch[offset]
        offset += 1
        length, offset = _bps_number(patch, offset, body_end)
        if length <= 0:
            raise SystemExit("invalid BPS patch: zero-length action")
        if action == 0:  # SourceRead
            start = len(target)
            if start + length > source_size:
                raise SystemExit("invalid BPS patch: source read out of range")
            target.extend(source[start : start + length])
        elif action == 1:  # TargetRead
            end = offset + length
            if end > body_end:
                raise SystemExit("invalid BPS patch: truncated literal")
            target.extend(patch[offset:end])
            offset = end
        elif action == 2:  # SourceCopy
            delta, offset = _bps_signed(patch, offset, body_end)
            source_relative += delta
            end = source_relative + length
            if source_relative < 0 or end > source_size:
                raise SystemExit("invalid BPS patch: source copy out of range")
            target.extend(source[source_relative:end])
            source_relative = end
        elif action == 3:  # TargetCopy
            delta, offset = _bps_signed(patch, offset, body_end)
            target_relative += delta
            if target_relative < 0:
                raise SystemExit("invalid BPS patch: target copy out of range")
            for _ in range(length):
                if target_relative >= len(target):
                    raise SystemExit(
                        "invalid BPS patch: target copy reads ahead")
                target.append(target[target_relative])
                target_relative += 1
        else:
            raise SystemExit(f"invalid BPS patch: unknown action {action}")
    if len(target) != target_size:
        raise SystemExit("invalid BPS patch: target size mismatch")
    if zlib.crc32(target) & 0xFFFFFFFF != target_crc:
        raise SystemExit("invalid BPS patch: target CRC mismatch")
    return bytes(target)


def apply_patch(source: bytes, patch: Path) -> bytes:
    suffix = patch.suffix.lower()
    data = patch.read_bytes()
    if suffix == ".ips":
        return apply_ips(source, data)
    if suffix == ".bps":
        return apply_bps(source, data)
    raise SystemExit(f"{patch}: unsupported patch format; {SUPPORTED_NOTE}")


def apply_mods(source: Path, destination: Path, mods_dir: Path) -> ApplyResult:
    """Apply enabled mods from ``mods_dir`` to ``source``.

    The original ``source`` is never modified. If no mod changes the ROM, the
    destination is a plain copy. The returned SHA-1 is of the destination.
    """
    if not source.is_file():
        raise SystemExit(f"ROM not found: {source}")
    original = source.read_bytes()
    data = original
    applied: list[str] = []
    patches: list[str] = []
    for mod in discover_mods(mods_dir):
        if not mod.enabled:
            continue
        changed = False
        for patch in mod.patches:
            data = apply_patch(data, patch)
            patches.append(f"{mod.name}/{patch.name}")
            changed = True
        if changed:
            applied.append(mod.name)
    if source.resolve() == destination.resolve() and data is not original:
        raise SystemExit("mods would overwrite the clean ROM; choose another output")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if data is original:
        if source.resolve() != destination.resolve():
            shutil.copy2(source, destination)
    else:
        destination.write_bytes(data)
    return ApplyResult(
        applied=applied,
        patches=patches,
        sha1=hashlib.sha1(data).hexdigest(),
        changed=bool(patches),
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mods", type=Path, required=True)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="list discovered mods")
    apply_parser = sub.add_parser("apply", help="apply mods to a ROM copy")
    apply_parser.add_argument("--in", dest="source", type=Path, required=True)
    apply_parser.add_argument("--out", dest="destination", type=Path, required=True)
    args = parser.parse_args(argv)

    if args.command == "list":
        mods = discover_mods(args.mods)
        if not mods:
            print(f"no mods in {args.mods}")
            return 0
        for mod in mods:
            state = "on" if mod.enabled else "off"
            patches = ", ".join(path.name for path in mod.patches) or "no patches"
            print(f"{state:3} order={mod.order:3} {mod.name}: {patches}")
        return 0
    result = apply_mods(args.source, args.destination, args.mods)
    if result.applied:
        print("applied: " + ", ".join(result.applied))
    else:
        print("no enabled mod patches; copied the ROM unchanged")
    print(f"sha1: {result.sha1}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
