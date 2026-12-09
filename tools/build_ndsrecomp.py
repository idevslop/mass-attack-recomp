#!/usr/bin/env python3
"""Generate ndsrecomp title configs and recompiled banks from a ROM.

This is the first half of the native backend integration:

1. extract the ARM9/ARM7 images (and optionally every overlay) into work/,
2. write ndsrecomp TOML configs with the image SHA-1 and boot-trace seeds,
3. build the pinned nds_recompile tool,
4. emit C banks for the runner.

No ROM-derived output is written outside work/, which is ignored by Git.

Usage:
    python tools/build_ndsrecomp.py "Kirby Mass Attack.nds"
    python tools/build_ndsrecomp.py rom.nds --overlays
    python tools/build_ndsrecomp.py rom.nds --rom-only --work work/ndsrecomp-rom
    python tools/build_ndsrecomp.py rom.nds --skip-build --recompiler path
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import struct
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

from nds_image import NdsImage, Overlay
from subprocess_util import no_window
from runtime_paths import data_root
import kirby_boot_seeds
import kirby_overlay_seeds
import nds_lz

try:
    import kirby_main_seeds
except ImportError:  # pragma: no cover - data module is always packaged
    kirby_main_seeds = None

try:
    import kirby_runtime_seeds
except ImportError:  # pragma: no cover - data module is always packaged
    kirby_runtime_seeds = None

ROOT = data_root()
DEFAULT_FRAMEWORK = ROOT / "third_party" / "ndsrecomp"
DEFAULT_WORK = ROOT / "work" / "ndsrecomp"
MSVC_PATCH = ROOT / "patches" / "ndsrecomp" / "0001-arm-core-msvc-popcount.patch"
RUNNER_LICENSE_PATCH = (
    ROOT / "patches" / "ndsrecomp" / "0003-runner-mit-codegen-identity.patch"
)
FINDER_RE = re.compile(r"\[finder\] functions=(\d+) \(arm=(\d+) thumb=(\d+)\)")

# Kirby Mass Attack's ARM9 image ends with a backward-LZ descriptor. The boot
# loader expands it in place, overwriting most of the image and extending past
# its end. COVERAGE_WINDOW is the executed-code range the old capture used; the
# whole block is decoded, but only this window is compiled.
BOOT_WINDOW_BASE = 0x02004000
BOOT_WINDOW_END = 0x02056000
BOOT_ENTRY = 0x02037288


@dataclass
class ImageSpec:
    key: str
    name: str
    bank: str
    cpu: str
    isa: str
    base: int
    entry: int
    data: bytes
    seeds: list[tuple[int, str]]
    entry_mode: str = "arm"


def sha1(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


def seed_from_pointer(pointer: int) -> tuple[int, str]:
    return pointer & ~1, "thumb" if pointer & 1 else "arm"


def arm9_spec(image: NdsImage, seeds: list[tuple[int, str]]) -> ImageSpec:
    header = image.header["arm9"]
    data = image.arm9_data
    low = int(header["ram_address"])
    high = low + len(data)
    merged = list(seeds)
    if kirby_main_seeds is not None:
        merged += [
            (address, mode)
            for address, mode in kirby_main_seeds.seeds()
            if low <= address < high
        ]
    merged = list(dict.fromkeys(merged))
    return ImageSpec(
        key="arm9",
        name=f"{image.title} ARM9",
        bank="kma_arm9_main",
        cpu="arm9",
        isa="armv5te",
        base=low,
        entry=int(header["entry"]),
        data=data,
        seeds=merged,
    )


def arm7_spec(image: NdsImage, seeds: list[tuple[int, str]]) -> ImageSpec:
    header = image.header["arm7"]
    data = image.arm7_data
    return ImageSpec(
        key="arm7",
        name=f"{image.title} ARM7",
        bank="kma_arm7_main",
        cpu="arm7",
        isa="armv4t",
        base=int(header["ram_address"]),
        entry=int(header["entry"]),
        data=data,
        seeds=seeds,
    )


def boot_block_spec(image: NdsImage) -> ImageSpec | None:
    """Materialize the ARM9 block the boot loader expands in place.

    The cartridge ARM9 image ends with a backward-LZ descriptor. Decoding it
    yields code that exists nowhere in the cartridge bytes, which is why the
    old build needed a coverage playthrough. A fresh build now gets this bank
    directly from the player's ROM.

    Returns ``None`` for images that do not carry the expected descriptor.
    """
    arm9 = image.arm9_data
    base = image.arm9_base
    p = base + len(arm9)
    try:
        block, start, decoded = nds_lz.decompress_at(arm9, base, p)
    except (ValueError, IndexError, OverflowError):
        return None
    if block.header_len != 8:
        return None
    if start >= BOOT_WINDOW_END or p + block.dest_size < BOOT_WINDOW_END:
        return None
    prefix = arm9[
        BOOT_WINDOW_BASE - base:
        BOOT_WINDOW_BASE - base + max(0, start - BOOT_WINDOW_BASE)
    ]
    body = decoded[
        max(0, BOOT_WINDOW_BASE - start):
        BOOT_WINDOW_END - start
    ]
    data = prefix + body
    if len(data) != BOOT_WINDOW_END - BOOT_WINDOW_BASE:
        return None
    seeds = [
        (address, mode)
        for address, mode in kirby_boot_seeds.seeds()
        if BOOT_WINDOW_BASE <= address < BOOT_WINDOW_END
    ]
    if not seeds:
        return None
    return ImageSpec(
        key="arm9_boot",
        name=f"{image.title} ARM9 boot block",
        bank="kma_arm9_boot",
        cpu="arm9",
        isa="armv5te",
        base=BOOT_WINDOW_BASE,
        entry=BOOT_ENTRY,
        entry_mode="thumb",
        data=data,
        seeds=seeds,
    )


def _overlay_table_reserved(image: NdsImage) -> dict[int, int]:
    """Overlay id -> the table's last word (compression flag + file size).

    The retail table uses bit 24 for "compressed" and the low 24 bits for the
    file length/offset. The standard Overlay dataclass does not expose it.
    """
    try:
        offset = struct.unpack_from("<I", image.raw, 0x50)[0]
        size = struct.unpack_from("<I", image.raw, 0x54)[0]
    except struct.error:
        return {}
    result: dict[int, int] = {}
    for index in range(size // 0x20):
        base = offset + index * 0x20
        if base + 0x20 > len(image.raw):
            break
        values = struct.unpack_from("<8I", image.raw, base)
        result[values[0]] = values[7]
    return result


def compressed_overlay_specs(image: NdsImage) -> list[ImageSpec]:
    """Decode overlays whose table entry is an in-place backward-LZ block.

    The module loader expands these exactly like the ARM9 boot block: the
    overlay file ends with an 8/9-byte descriptor, and the output fills the
    overlay's RAM range. The decompressed bytes are the real code, so compiling
    the compressed file would only fail the live-byte guard.
    """
    reserved = _overlay_table_reserved(image)
    specs: list[ImageSpec] = []
    for overlay in image.overlays:
        flags = reserved.get(overlay.id, 0)
        if not (flags & 0x01000000):
            continue
        data = image.overlay_bytes(overlay)
        p = overlay.ram_address + (flags & 0xFFFFFF)
        try:
            block = nds_lz.read_block_header(data, overlay.ram_address, p)
            start, decoded = nds_lz.decompress(data, overlay.ram_address, block)
        except (ValueError, IndexError, OverflowError) as error:
            print(f"  skipping overlay {overlay.id:02d}: {error}")
            continue
        seeds: list[tuple[int, str]] = []
        for address in range(overlay.init_start, overlay.init_end, 4):
            offset = address - start
            if 0 <= offset <= len(decoded) - 4:
                pointer = int.from_bytes(decoded[offset:offset + 4], "little")
                if pointer and start <= (pointer & ~1) < start + len(decoded):
                    seeds.append(seed_from_pointer(pointer))
        for address, mode in kirby_overlay_seeds.seeds(overlay.id):
            if start <= address < start + len(decoded):
                seeds.append((address, mode))
        seeds = list(dict.fromkeys(seeds))
        entry, entry_mode = seeds[0] if seeds else (start, "thumb")
        specs.append(
            ImageSpec(
                key=f"overlay_{overlay.id:02d}_decoded",
                name=f"{image.title} overlay {overlay.id:02d} decoded",
                bank=f"kma_arm9_ov{overlay.id:02d}_dec",
                cpu="arm9",
                isa="armv5te",
                base=start,
                entry=entry,
                entry_mode=entry_mode,
                data=decoded,
                seeds=seeds,
            )
        )
        print(
            f"  decoded overlay {overlay.id:02d}: 0x{start:08X}.."
            f"0x{start + len(decoded):08X} ({len(decoded)} bytes, {len(seeds)} seeds)"
        )
    return specs


def overlay_spec(image: NdsImage, overlay: Overlay) -> ImageSpec:
    data = image.overlay_bytes(overlay)
    seeds = [
        seed_from_pointer(pointer)
        for pointer in image.overlay_init_pointers(overlay)
        if (pointer & ~1) != 0
        and overlay.ram_address <= (pointer & ~1) < overlay.ram_address + len(data)
    ]
    # Overlays 5-50 share one load base, so a fresh install cannot derive
    # their function entry points from the static image alone. The bundled
    # seed module carries only address/mode pairs, qualified by captured-page
    # SHA when it was generated; the bytes still come from the player's ROM.
    for address, mode in kirby_overlay_seeds.seeds(overlay.id):
        if overlay.ram_address <= address < overlay.ram_address + len(data):
            seeds.append((address, mode))
    seeds = list(dict.fromkeys(seeds))
    entry = seeds[0][0] if seeds else overlay.ram_address
    entry_mode = seeds[0][1] if seeds else "arm"
    return ImageSpec(
        key=f"overlay_{overlay.id:02d}",
        name=f"{image.title} overlay {overlay.id:02d}",
        bank=f"kma_arm9_ov{overlay.id:02d}",
        cpu="arm9",
        isa="armv5te",
        base=overlay.ram_address,
        entry=entry,
        data=data,
        seeds=seeds,
        entry_mode=entry_mode,
    )


def traced_seeds(image: NdsImage, cpu: str) -> list[tuple[int, str]]:
    """Reuse the static boot tracer as an additional seed source."""
    try:
        import boot_trace
    except Exception:
        return []
    if not boot_trace.HAVE_CAPSTONE:
        return []
    try:
        payload = boot_trace.analyze(image, skip_overlays=True, samples=0)
    except Exception:
        return []
    seeds: list[tuple[int, str]] = []
    for function in payload[cpu]["functions"]:
        if function["quality"] in ("clean", "indirect"):
            seeds.append((int(function["address"]), str(function["mode"])))
    return seeds


def load_seed_file(path: Path) -> tuple[list[tuple[int, str]], str | None]:
    """Read the generation-qualified seeds written by the coverage ingest."""
    try:
        import tomllib
    except ImportError:  # pragma: no cover - Python < 3.11
        return [], None
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return [], None
    seeds: list[tuple[int, str]] = []
    for entry in data.get("entry_point", []):
        addr = entry.get("addr")
        mode = entry.get("mode", "arm")
        if isinstance(addr, int) and mode in ("arm", "thumb"):
            seeds.append((addr, mode))
    rom_sha1 = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("# ROM SHA-1:"):
            rom_sha1 = line.split(":", 1)[1].strip()
            break
    return seeds, rom_sha1


def coverage_alias_specs(
    image: NdsImage, coverage_dir: Path, existing_bases: set[int]
) -> list[ImageSpec]:
    """Recompile the ARM7/ARM9 modules at runtime load bases from coverage.

    The cartridge header names one ARM7 load address, but the game relocates
    the sound CPU into WRAM. Without a bank at that runtime base every ARM7
    instruction is interpreted, which is what makes the audio stutter.
    `ingest_coverage_manifests.py` records those bases in
    `seeds/arm7_arm7_<base>.toml` alongside the observed entry points.
    """
    report_path = coverage_dir / "ingest-report.json"
    if not report_path.is_file():
        return []
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except Exception:
        return []
    if report.get("manifests_incomplete"):
        print("  coverage manifest was incomplete; alias banks are a lower bound")

    rom_sha1 = sha1(image.raw)
    firmware = {
        "arm7.bin": ("arm7", image.arm7_data, 7),
        "arm9.bin": ("arm9", image.arm9_data, 9),
    }
    specs: list[ImageSpec] = []
    for finding in report.get("rom_alias_findings", []):
        module = finding.get("module")
        if module not in firmware:
            continue
        cpu_name, data, cpu = firmware[module]
        try:
            base = int(str(finding["resident_base"]), 0)
        except (KeyError, ValueError):
            continue
        if base in existing_bases:
            continue
        seed_path = coverage_dir / "seeds" / f"arm{cpu}_arm{cpu}_{base:08x}.toml"
        seeds, seed_sha1 = load_seed_file(seed_path)
        if seed_sha1 and seed_sha1 != rom_sha1:
            print(f"  skipping {seed_path.name}: ROM SHA-1 mismatch")
            continue
        if not seeds:
            print(f"  skipping runtime base 0x{base:08X}: no coverage seeds")
            continue
        seeds = [
            (address, mode)
            for address, mode in seeds
            if base <= address < base + len(data)
        ]
        if not seeds:
            continue
        entry, entry_mode = seeds[0]
        specs.append(
            ImageSpec(
                key=f"arm{cpu}_runtime_{base:08x}",
                name=f"{image.title} ARM{cpu} runtime 0x{base:08X}",
                bank=f"kma_arm{cpu}_runtime_{base:08x}",
                cpu=cpu_name,
                isa="armv5te" if cpu == 9 else "armv4t",
                base=base,
                entry=entry,
                data=data,
                seeds=seeds,
                entry_mode=entry_mode,
            )
        )
        print(
            f"  coverage alias: {module} at 0x{base:08X} "
            f"({len(seeds)} seeds)"
        )
    return specs


def bundled_runtime_alias_specs(
    image: NdsImage, existing_bases: set[int]
) -> list[ImageSpec]:
    """Add the verified USA runtime-alias banks without a coverage run.

    A packaged install builds from the player's ROM before they have played a
    frame, so it has no coverage manifests. Without these banks the relocatable
    ARM7 sound engine is interpreted, which is the cutscene audio stutter and
    the 30 FPS cutscene slowdown. The bundled seed list is address-only and is
    gated by the exact verified ROM SHA-1.
    """
    if kirby_runtime_seeds is None:
        return []
    if sha1(image.raw) != kirby_runtime_seeds.ROM_SHA1:
        return []
    specs: list[ImageSpec] = []
    for base, entries in kirby_runtime_seeds.BASES.items():
        if base in existing_bases:
            continue
        data = image.arm7_data
        seeds = [
            (address, mode)
            for address, mode in entries
            if base <= address < base + len(data)
        ]
        if not seeds:
            continue
        entry, entry_mode = seeds[0]
        specs.append(
            ImageSpec(
                key=f"arm7_runtime_{base:08x}",
                name=f"{image.title} ARM7 runtime 0x{base:08X}",
                bank=f"kma_arm7_runtime_{base:08x}",
                cpu="arm7",
                isa="armv4t",
                base=base,
                entry=entry,
                data=data,
                seeds=seeds,
                entry_mode=entry_mode,
            )
        )
        print(
            f"  bundled alias: arm7 at 0x{base:08X} "
            f"({len(seeds)} seeds)"
        )
    return specs


def _captured_page_index(coverage_dir: Path) -> dict[int, set[str]]:
    """Map captured page address -> known SHA-1 prefixes."""
    index: dict[int, set[str]] = {}
    images_dir = coverage_dir / "images"
    if not images_dir.is_dir():
        return index
    pattern = re.compile(r"^kma_arm9_([0-9a-fA-F]{8})_([0-9a-fA-F]{8,40})\.bin$")
    for path in images_dir.glob("kma_arm9_*.bin"):
        match = pattern.match(path.name)
        if not match:
            continue
        address = int(match.group(1), 16)
        index.setdefault(address, set()).add(match.group(2).lower())
    return index


def _known_code_pages(
    spec: ImageSpec, captured: dict[int, set[str]]
) -> set[int]:
    """Pages in `spec` whose exact bytes are a captured executed page."""
    pages: set[int] = set()
    first = (spec.base + 0xFFF) & ~0xFFF
    for page in range(first, spec.base + len(spec.data) - 0xFFF, 0x1000):
        known = captured.get(page)
        if not known:
            continue
        offset = page - spec.base
        digest = sha1(spec.data[offset : offset + 0x1000])
        if any(digest.startswith(prefix) for prefix in known):
            pages.add(page)
    return pages


def merge_span_seeds(
    coverage_dir: Path, specs: list[ImageSpec], limit: int = 2000
) -> dict[str, int]:
    """Add the hottest interpreted-span starts to each fixed bank.

    `interpreted-ranges.json` records where the guest actually fell back to
    the interpreter. The start of each run is the highest-value seed: the
    finder walks forward from it, so one seed covers the whole body. Overlay
    banks are skipped when several overlay generations share a load base,
    unless the page bytes exactly match a captured executed page; then any
    aligned span start in that page is safe for that generation.
    """
    path = coverage_dir / "interpreted-ranges.json"
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    overlay_bases: dict[int, int] = {}
    for spec in specs:
        if spec.key.startswith("overlay_"):
            overlay_bases[spec.base] = overlay_bases.get(spec.base, 0) + 1
    captured = _captured_page_index(coverage_dir)
    added: dict[str, int] = {}
    for spec in specs:
        if spec.key.startswith("captured_"):
            continue
        shared_overlay = spec.key.startswith("overlay_") and overlay_bases.get(
            spec.base, 0
        ) > 1
        known_pages = _known_code_pages(spec, captured) if shared_overlay else set()
        if shared_overlay and not known_pages:
            continue
        spans = data.get(spec.cpu, [])
        candidates: dict[tuple[int, str], int] = {}
        for span in spans:
            try:
                start = int(str(span["start"]), 0)
            except (KeyError, ValueError):
                continue
            mode = str(span.get("mode", "arm"))
            if mode not in ("arm", "thumb"):
                continue
            if not (spec.base <= start < spec.base + len(spec.data)):
                continue
            if shared_overlay:
                # Only seed pages whose bytes are a captured executed page.
                if (start & ~0xFFF) not in known_pages:
                    continue
                if mode == "thumb" and start & 1:
                    continue
                if mode == "arm" and start & 3:
                    continue
            key = (start, mode)
            cost = int(span.get("entries", 0))
            candidates[key] = max(candidates.get(key, 0), cost)
        if not candidates:
            continue
        ranked = sorted(candidates.items(), key=lambda item: item[1], reverse=True)
        if limit > 0:
            ranked = ranked[:limit]
        total_cost = sum(candidates.values()) or 1
        kept_cost = sum(cost for _, cost in ranked)
        extra = [key for key, _ in ranked]
        if extra:
            spec.seeds = list(dict.fromkeys(spec.seeds + extra))
            added[spec.bank] = len(extra)
            print(
                f"  {spec.bank}: +{len(extra)} interpreted-span seeds "
                f"({kept_cost / total_cost * 100:.1f}% of interpreted cost)"
            )
    return added


def merge_generation_seeds(
    coverage_dir: Path, specs: list[ImageSpec], rom_sha1: str
) -> dict[str, int]:
    """Attach captured-bank seeds to the overlay whose bytes match the page.

    Overlays 5-50 share one load base, so an address-only span cannot name a
    generation. The ingest also writes one seed file per captured page SHA.
    When an overlay's page at that address hashes to the same value, the seeds
    are generation-safe for that overlay.
    """
    seeds_dir = coverage_dir / "seeds"
    if not seeds_dir.is_dir():
        return {}
    pattern = re.compile(r"^kma_arm9_([0-9a-fA-F]{8})_([0-9a-fA-F]{8,40})\.toml$")
    added: dict[str, int] = {}
    for spec in specs:
        if not spec.key.startswith("overlay_"):
            continue
        extra: list[tuple[int, str]] = []
        for path in seeds_dir.glob("kma_arm9_*.toml"):
            match = pattern.match(path.name)
            if not match:
                continue
            address = int(match.group(1), 16)
            page_sha = match.group(2).lower()
            offset = address - spec.base
            if offset < 0 or offset + 0x1000 > len(spec.data):
                continue
            if not sha1(spec.data[offset : offset + 0x1000]).startswith(page_sha):
                continue
            seeds, seed_rom = load_seed_file(path)
            if seed_rom and seed_rom != rom_sha1:
                continue
            extra += [
                (seed, mode)
                for seed, mode in seeds
                if spec.base <= seed < spec.base + len(spec.data)
            ]
        if extra:
            spec.seeds = list(dict.fromkeys(spec.seeds + extra))
            added[spec.bank] = len(extra)
            print(f"  {spec.bank}: +{len(extra)} generation-matched seeds")
    return added


def _capture_region_ok(cpu: str, base: int, size: int) -> bool:
    """Whether a captured page starts in a region the CPU can execute from."""
    end = base + size
    if cpu == "arm9":
        return (
            (base >= 0x00000000 and end <= 0x00008000)          # ITCM
            or (base >= 0x02000000 and end <= 0x02400000)       # main RAM
        )
    return (
        (base >= 0x02000000 and end <= 0x02400000)              # main RAM
        or (base >= 0x03000000 and end <= 0x03008000)           # shared WRAM
        or (base >= 0x03800000 and end <= 0x03810000)           # ARM7 WRAM
    )


def _capture_seeds_are_static(
    cpu: str,
    base: int,
    data: bytes,
    seeds: list[tuple[int, str]],
    fixed_specs: list[ImageSpec],
) -> bool:
    """True when every observed entry point is already covered by static bytes.

    This catches pages that straddle an overlay boundary: the executed code is
    static overlay code, while the rest of the 4 KiB page is BSS or leftover
    memory. The whole-page comparison in the caller is too strict for that.
    """
    for address, _mode in seeds:
        offset = address - base
        if offset < 0 or offset + 2 > len(data):
            return False
        matched = False
        for spec in fixed_specs:
            if spec.cpu != cpu:
                continue
            if not (spec.base <= address < spec.base + len(spec.data)):
                continue
            source = address - spec.base
            length = min(16, len(spec.data) - source, len(data) - offset)
            if length <= 0:
                continue
            if spec.data[source:source + length] == data[offset:offset + length]:
                matched = True
                break
        if not matched:
            return False
    return True


def coverage_captured_specs(
    coverage_dir: Path,
    fixed_specs: list[ImageSpec],
    rom_sha1: str,
    include_overlays: bool = False,
) -> list[ImageSpec]:
    """Add content-validated banks for runtime-patched code pages.

    The main ARM9 image is patched in place before some code runs. A bank
    compiled from the cartridge bytes then fails its live-byte guard and the
    address falls back to the interpreter. The ingest writes those captured
    pages (and their seeds) under `images/`; compile them as extra banks. The
    dispatcher's rank/validation contract picks whichever bank matches live
    memory, so overlapping ranges are safe.
    """
    images_dir = coverage_dir / "images"
    seeds_dir = coverage_dir / "seeds"
    if not images_dir.is_dir() or not seeds_dir.is_dir():
        return []
    try:
        import tomllib
    except ImportError:  # pragma: no cover - Python < 3.11
        return []

    specs: list[ImageSpec] = []
    skipped_static = 0
    skipped_invalid = 0
    for config_path in sorted(images_dir.glob("kma_*_*.toml")):
        image_path = config_path.with_suffix(".bin")
        if not image_path.is_file():
            continue
        try:
            config = tomllib.loads(config_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        program = config.get("program", {})
        try:
            base = int(program["load_address"])
            cpu = str(program["cpu"])
            entry = int(program.get("entry_pc", base))
        except (KeyError, TypeError, ValueError):
            continue
        data = image_path.read_bytes()
        stem = config_path.stem
        if not include_overlays and any(
            spec.key.startswith("overlay_")
            and spec.base <= base < spec.base + len(spec.data)
            for spec in fixed_specs
        ):
            # Overlay generations share a load base; their captured banks are
            # opt-in because static overlay banks plus generation seeds already
            # cover the common case.
            continue
        seeds, seed_rom = load_seed_file(seeds_dir / f"{stem}.toml")
        if seed_rom and seed_rom != rom_sha1:
            continue
        seeds = [
            (address, mode)
            for address, mode in seeds
            if base <= address < base + len(data)
        ]
        if not seeds:
            continue
        # Skip a capture that is byte-identical to a fixed bank: that bank
        # already owns it and a duplicate would only cost code size.
        if any(
            spec.cpu == cpu
            and base >= spec.base
            and base + len(data) <= spec.base + len(spec.data)
            and spec.data[base - spec.base : base - spec.base + len(data)] == data
            for spec in fixed_specs
        ):
            continue
        if _capture_seeds_are_static(cpu, base, data, seeds, fixed_specs):
            skipped_static += 1
            continue
        if not _capture_region_ok(cpu, base, len(data)):
            skipped_invalid += 1
            continue
        entry_mode = seeds[0][1]
        specs.append(
            ImageSpec(
                key=f"captured_{stem.removeprefix('kma_')}",
                name=f"{stem} captured runtime page",
                bank=f"kma_cap_{stem.removeprefix('kma_')}",
                cpu=cpu,
                isa=str(program.get("isa", "armv5te")),
                base=base,
                entry=entry,
                data=data,
                seeds=seeds,
                entry_mode=entry_mode,
            )
        )
    if specs or skipped_static or skipped_invalid:
        print(
            f"  captured runtime banks: {len(specs)} "
            f"(skipped {skipped_static} static, {skipped_invalid} invalid)"
        )
    return specs


def render_config(spec: ImageSpec) -> str:
    lines = [
        "[program]",
        f'name = "{spec.name}"',
        f'id = "{spec.bank}"',
        f'cpu = "{spec.cpu}"',
        f'isa = "{spec.isa}"',
        f"load_address = 0x{spec.base:08X}",
        f"size = 0x{len(spec.data):08X}",
        f"entry_pc = 0x{spec.entry:08X}",
        "",
        "[identity]",
        f'sha1 = "{sha1(spec.data)}"',
        "",
    ]
    seen: set[tuple[int, str]] = set()
    for address, mode in [(spec.entry, spec.entry_mode)] + spec.seeds:
        if (address, mode) in seen:
            continue
        seen.add((address, mode))
        lines += [
            "[[entry_point]]",
            f"addr = 0x{address:08X}",
            f'mode = "{mode}"',
            'kind = "static_trace"',
            "",
        ]
    return "\n".join(lines)


def find_recompiler(build_dir: Path) -> Path | None:
    names = ["nds_recompile.exe", "nds_recompile"]
    roots = [build_dir, build_dir / "Release", build_dir / "RelWithDebInfo"]
    for root in roots:
        for name in names:
            candidate = root / name
            if candidate.is_file():
                return candidate
    return None


def apply_msvc_patch(framework: Path) -> None:
    if os.name != "nt":
        return
    target = framework / "external" / "arm-recomp-core" / "common" / "interpreter_impl.h"
    if not target.is_file():
        raise RuntimeError(
            "arm-recomp-core submodule is missing; run "
            "`git submodule update --init --recursive`"
        )
    if "__builtin_popcount" not in target.read_text(encoding="utf-8", errors="ignore"):
        return
    if not MSVC_PATCH.is_file():
        raise RuntimeError(f"missing local patch: {MSVC_PATCH}")
    subprocess.run(
        ["git", "apply", str(MSVC_PATCH)],
        cwd=target.parents[1],
        check=True,
        **no_window(),
    )
    print("applied local MSVC popcount patch to arm-recomp-core")


def apply_runner_license_patch(framework: Path) -> None:
    """Keep PolyForm recompiler source out of the GPL-covered runner.

    runner/src/live_overlay.cpp used to include recompiler/src/codegen_identity.h,
    which is PolyForm Noncommercial 1.0.0. The runner needs only two values, so
    it now has an MIT-licensed copy under runner/src/ and
    tests/test_license_boundary.py keeps it in sync. Apply the patch to a fresh
    submodule; skip it when the local tree already carries the fix.
    """
    runner = framework / "runner" / "src"
    header = runner / "codegen_identity.h"
    overlay = runner / "live_overlay.cpp"
    if not overlay.is_file():
        return
    text = overlay.read_text(encoding="utf-8", errors="replace")
    local_include = re.search(
        r'^\s*#\s*include\s+"codegen_identity\.h"', text, re.MULTILINE)
    old_include = re.search(
        r'^\s*#\s*include\s*[<"][^>"]*'
        r'recompiler/src/codegen_identity\.h[>"]',
        text, re.MULTILINE)
    if header.is_file() and local_include and not old_include:
        return
    if header.is_file() or local_include:
        raise RuntimeError(
            "partial runner codegen-identity fix; restore runner/src/"
            "codegen_identity.h and live_overlay.cpp together")
    if not RUNNER_LICENSE_PATCH.is_file():
        raise RuntimeError(f"missing local patch: {RUNNER_LICENSE_PATCH}")
    subprocess.run(
        ["git", "apply", str(RUNNER_LICENSE_PATCH)],
        cwd=framework,
        check=True,
        **no_window(),
    )
    print("applied runner MIT codegen identity boundary patch")


def build_recompiler(
    framework: Path,
    build_dir: Path,
    jobs: int,
    generator: str | None,
    universal: bool = False,
) -> Path:
    apply_runner_license_patch(framework)
    apply_msvc_patch(framework)
    if not (framework / "recompiler" / "CMakeLists.txt").is_file():
        raise RuntimeError(f"ndsrecomp framework not found at {framework}")

    configure = [
        "cmake",
        "-S",
        str(framework / "recompiler"),
        "-B",
        str(build_dir),
        "-DCMAKE_BUILD_TYPE=Release",
    ]
    if generator:
        configure += ["-G", generator]
    if platform.system() == "Darwin":
        configure += ["-DCMAKE_OSX_DEPLOYMENT_TARGET=12.0"]
        if universal:
            configure += ["-DCMAKE_OSX_ARCHITECTURES=x86_64;arm64"]
    subprocess.run(configure, check=True, **no_window())

    build = [
        "cmake",
        "--build",
        str(build_dir),
        "--config",
        "Release",
        "--target",
        "nds_recompile",
        "--parallel",
        str(jobs),
    ]
    subprocess.run(build, check=True, **no_window())

    recompiler = find_recompiler(build_dir)
    if recompiler is None:
        raise RuntimeError(f"nds_recompile was not produced under {build_dir}")
    return recompiler


def emit_bank(
    recompiler: Path,
    config: Path,
    image: Path,
    out_dir: Path,
    bank: str,
    shards: int,
    validate: bool = True,
) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    command = [
        str(recompiler),
        "--config",
        str(config),
        "--bin",
        str(image),
        "--out",
        str(out_dir),
        "--bank",
        bank,
        "--shards",
        str(shards),
    ]
    if validate:
        command.append("--validate-live-bytes")
        # Straight-line guest code currently returns to the dispatcher after
        # every basic block. On the cutscene this is 22M of 29M dispatches.
        # Coalescing fall-through edges keeps the same live-byte validation
        # contract (the flag requires it) but emits direct gotos between
        # adjacent blocks, removing most of that dispatch cost.
        command.append("--coalesce-fallthroughs")
    result = subprocess.run(
        command, capture_output=True, text=True, **no_window()
    )
    if result.returncode != 0:
        tail = "\n".join((result.stdout + result.stderr).splitlines()[-30:])
        raise RuntimeError(f"{bank} failed:\n{tail}")
    match = FINDER_RE.search(result.stdout)
    stats = {
        "functions": int(match.group(1)) if match else None,
        "arm": int(match.group(2)) if match else None,
        "thumb": int(match.group(3)) if match else None,
    }
    return stats


def write_spec(work: Path, spec: ImageSpec) -> tuple[Path, Path]:
    # Runtime-alias banks reuse the extracted module image; writing a second
    # copy named after the alias would make it look like another ROM module to
    # the coverage ingest's alias resolver.
    if "_runtime_" in spec.key:
        image_path = work / "images" / f"{spec.cpu}.bin"
    else:
        image_path = work / "images" / f"{spec.key}.bin"
    config_path = work / "configs" / f"{spec.key}.toml"
    image_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.parent.mkdir(parents=True, exist_ok=True)
    if not image_path.is_file() or image_path.read_bytes() != spec.data:
        image_path.write_bytes(spec.data)
    config_path.write_text(render_config(spec), encoding="utf-8")
    return config_path, image_path


def platform_banks(
    recompiler: Path,
    framework: Path,
    bios_dir: Path,
    out_dir: Path,
    rom_only: bool = False,
) -> list[dict]:
    """Emit the BIOS and FreeBIOS banks the runner always lists."""
    records: list[dict] = []
    if rom_only:
        # The runner links g_dispatch_arm9_bios/g_dispatch_arm7_bios even when
        # --freebios is used. Build those two banks from the BSD FreeBIOS image
        # so a ROM-only install does not need retail BIOS dumps.
        for cpu in (9, 7):
            config = framework / "bios" / f"freebios{cpu}.toml"
            image = framework / "third_party" / "freebios" / f"drastic_bios_arm{cpu}.bin"
            if not config.is_file() or not image.is_file():
                raise RuntimeError(
                    f"ROM-only build needs {image}; initialize third_party/freebios"
                )
            print(f"  emitting arm{cpu}_bios (FreeBIOS placeholder)")
            stats = emit_bank(
                recompiler,
                config,
                image,
                out_dir,
                f"arm{cpu}_bios",
                1,
                validate=False,
            )
            records.append(
                {
                    "kind": "bios-placeholder",
                    "bank": f"arm{cpu}_bios",
                    "sha1": sha1(image.read_bytes()),
                    "size": image.stat().st_size,
                    **stats,
                }
            )
    else:
        for cpu, bios_name in ((9, "biosnds9.rom"), (7, "biosnds7.rom")):
            config = framework / "bios" / f"biosnds{cpu}.toml"
            image = bios_dir / bios_name
            if not config.is_file() or not image.is_file():
                print(f"  skipping arm{cpu}_bios (missing {image})")
                continue
            print(f"  emitting arm{cpu}_bios")
            stats = emit_bank(
                recompiler,
                config,
                image,
                out_dir,
                f"arm{cpu}_bios",
                1,
                validate=False,
            )
            records.append(
                {
                    "kind": "bios",
                    "bank": f"arm{cpu}_bios",
                    "sha1": sha1(image.read_bytes()),
                    "size": image.stat().st_size,
                    **stats,
                }
            )

    for cpu in (9, 7):
        config = framework / "bios" / f"freebios{cpu}.toml"
        image = framework / "third_party" / "freebios" / f"drastic_bios_arm{cpu}.bin"
        if not config.is_file() or not image.is_file():
            print(
                f"  skipping freebios_arm{cpu} "
                "(initialize third_party/freebios to generate it)"
            )
            continue
        print(f"  emitting freebios_arm{cpu}")
        stats = emit_bank(
            recompiler,
            config,
            image,
            out_dir,
            f"freebios_arm{cpu}",
            1,
            validate=False,
        )
        records.append(
            {
                "kind": "freebios",
                "bank": f"freebios_arm{cpu}",
                "sha1": sha1(image.read_bytes()),
                "size": image.stat().st_size,
                **stats,
            }
        )
    return records


def framework_identity(framework: Path) -> dict:
    version = "unknown"
    version_path = framework / "VERSION"
    if version_path.is_file():
        version = version_path.read_text(encoding="utf-8").strip()
    commit = "unknown"
    try:
        commit = subprocess.check_output(
            ["git", "-C", str(framework), "rev-parse", "HEAD"],
            text=True,
            stderr=subprocess.DEVNULL,
            **no_window(),
        ).strip()
    except Exception:
        pass
    return {"version": version, "commit": commit}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path, nargs="?")
    parser.add_argument("--work", type=Path, default=DEFAULT_WORK)
    parser.add_argument("--framework", type=Path, default=DEFAULT_FRAMEWORK)
    parser.add_argument("--overlays", action="store_true", help="also emit overlay banks")
    parser.add_argument(
        "--overlay-limit",
        type=int,
        default=0,
        help="limit overlay banks (0 = all)",
    )
    parser.add_argument("--jobs", type=int, default=max(1, os.cpu_count() or 2))
    parser.add_argument(
        "--bank-jobs",
        type=int,
        default=max(1, min(4, os.cpu_count() or 1)),
        help="parallel recompiler workers for bank generation (default 4)",
    )
    parser.add_argument("--generator", help="optional CMake generator")
    parser.add_argument("--skip-build", action="store_true")
    parser.add_argument(
        "--bios-dir",
        type=Path,
        default=ROOT / "bios",
        help="directory holding biosnds9.rom and biosnds7.rom",
    )
    parser.add_argument(
        "--skip-platform",
        action="store_true",
        help="do not emit the BIOS/FreeBIOS runner banks",
    )
    parser.add_argument(
        "--rom-only",
        action="store_true",
        help="build without retail BIOS dumps; use FreeBIOS placeholders",
    )
    parser.add_argument(
        "--coverage-dir",
        type=Path,
        help="coverage ingest output (default: <work>/coverage-ingest)",
    )
    parser.add_argument(
        "--no-coverage",
        action="store_true",
        help="ignore coverage ingest data and build only the declared images",
    )
    parser.add_argument(
        "--no-captured-banks",
        action="store_true",
        help="do not compile runtime-patched pages from the coverage images",
    )
    parser.add_argument(
        "--no-captured-overlays",
        action="store_true",
        help="skip captured overlay pages (smaller build)",
    )
    parser.add_argument(
        "--span-seed-limit",
        type=int,
        default=2000,
        help="hottest interpreted spans seeded per bank (0 = all)",
    )
    parser.add_argument(
        "--recompiler",
        type=Path,
        help="use an existing nds_recompile instead of building one",
    )
    parser.add_argument(
        "--recompiler-only",
        action="store_true",
        help="build nds_recompile and exit (no ROM needed, for release builds)",
    )
    parser.add_argument(
        "--universal",
        action="store_true",
        help="build a universal2 nds_recompile on macOS",
    )
    args = parser.parse_args(argv)
    if args.universal and platform.system() != "Darwin":
        raise SystemExit("--universal is only supported on macOS")

    work = args.work.resolve()
    framework = args.framework.resolve()
    work.mkdir(parents=True, exist_ok=True)

    if args.recompiler_only:
        print("building nds_recompile")
        recompiler = build_recompiler(
            framework,
            work / "build",
            args.jobs,
            args.generator,
            args.universal,
        )
        print(f"recompiler: {recompiler}")
        return 0

    if args.rom is None or not args.rom.is_file():
        parser.error(f"file not found: {args.rom}")

    image = NdsImage(args.rom)
    print(f"{image.title} ({image.game_code})")

    arm9_seeds = traced_seeds(image, "arm9")
    arm7_seeds = traced_seeds(image, "arm7")
    specs = [arm9_spec(image, arm9_seeds), arm7_spec(image, arm7_seeds)]
    boot_spec = boot_block_spec(image)
    if boot_spec is None:
        print("  ARM9 boot block: no backward-LZ descriptor (skipped)")
    else:
        specs.append(boot_spec)
        print(
            f"  ARM9 boot block: 0x{boot_spec.base:08X}.."
            f"0x{boot_spec.base + len(boot_spec.data):08X} "
            f"({len(boot_spec.data)} bytes, {len(boot_spec.seeds)} seeds)"
        )

    coverage_dir = (
        args.coverage_dir.resolve()
        if args.coverage_dir
        else work / "coverage-ingest"
    )
    alias_specs: list[ImageSpec] = []
    span_seeds: dict[str, int] = {}
    if not args.no_coverage:
        alias_specs = coverage_alias_specs(
            image, coverage_dir, {spec.base for spec in specs}
        )
        specs += alias_specs
        bundled = bundled_runtime_alias_specs(
            image, {spec.base for spec in specs}
        )
        alias_specs += bundled
        specs += bundled

    overlay_specs: list[ImageSpec] = []
    if args.overlays:
        reserved = _overlay_table_reserved(image)
        for overlay in image.overlays:
            if overlay.compressed or (reserved.get(overlay.id, 0) & 0x01000000):
                # Compressed overlays are emitted from their decoded bytes
                # below; compiling the compressed file cannot match live RAM.
                continue
            overlay_specs.append(overlay_spec(image, overlay))
            if args.overlay_limit and len(overlay_specs) >= args.overlay_limit:
                break
        overlay_specs += compressed_overlay_specs(image)

    if not args.no_coverage:
        span_seeds = merge_span_seeds(
            coverage_dir, specs + overlay_specs, args.span_seed_limit
        )
        generation_seeds = merge_generation_seeds(
            coverage_dir, specs + overlay_specs, sha1(image.raw)
        )
    else:
        generation_seeds = {}

    captured_specs: list[ImageSpec] = []
    if not args.no_coverage and not args.no_captured_banks:
        captured_specs = coverage_captured_specs(
            coverage_dir,
            specs + overlay_specs,
            sha1(image.raw),
            include_overlays=not args.no_captured_overlays,
        )
        specs += captured_specs

    if args.recompiler:
        recompiler = args.recompiler.resolve()
    elif args.skip_build:
        recompiler = find_recompiler(work / "build")
        if recompiler is None:
            raise SystemExit("--skip-build needs a previously built nds_recompile")
    else:
        print("progress 0.120 Building nds_recompile")
        print("building nds_recompile")
        recompiler = build_recompiler(
            framework,
            work / "build",
            args.jobs,
            args.generator,
            args.universal,
        )
    print(f"recompiler: {recompiler}")

    generated = work / "generated" / "title"
    # The runner globs this directory, so stale shards from a previous build
    # would otherwise be linked even after their seeds/specs were removed.
    if generated.exists():
        shutil.rmtree(generated)
    generated.mkdir(parents=True)
    records: list[dict] = []
    all_specs = specs + overlay_specs
    print("progress 0.200 Generating recompiled banks")
    tasks: list[tuple[int, ImageSpec, Path, Path, int]] = []
    for bank_index, spec in enumerate(all_specs):
        if spec.key.startswith("captured_"):
            # A single shard is emitted as "<bank>.c", which the runner's
            # title-bank glob does not pick up. Always emit at least two.
            shards = 4 if len(spec.data) > 0x20000 else 2
        elif spec.key.startswith("overlay_"):
            # Overlay 0 is ~1 MB / 16k functions; two shards make the runner
            # compile serial on one file. Split the big ones wider.
            shards = 8 if len(spec.data) > 0x40000 else 2
        else:
            shards = 8 if len(spec.data) > 0x40000 else 4
        config_path, image_path = write_spec(work, spec)
        tasks.append((bank_index, spec, config_path, image_path, shards))

    # Bank generation is independent per bank and subprocess-bound. Run several
    # recompilers at once so the first install is not serialized on one core.
    workers = max(1, min(args.bank_jobs, len(tasks)))
    print(f"  generating {len(tasks)} banks with {workers} workers")
    results: dict[int, tuple[ImageSpec, dict]] = {}
    completed = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            pool.submit(
                emit_bank,
                recompiler,
                config_path,
                image_path,
                generated,
                spec.bank,
                shards,
            ): (bank_index, spec)
            for bank_index, spec, config_path, image_path, shards in tasks
        }
        for future in as_completed(futures):
            bank_index, spec = futures[future]
            stats = future.result()
            results[bank_index] = (spec, stats)
            completed += 1
            progress = 0.200 + 0.300 * completed / max(1, len(tasks))
            print(f"  emitted {spec.bank}")
            print(
                f"progress {progress:.3f} Generating banks "
                f"({completed}/{len(tasks)})"
            )

    for bank_index in range(len(tasks)):
        spec, stats = results[bank_index]
        records.append(
            {
                "kind": spec.key,
                "bank": spec.bank,
                "sha1": sha1(spec.data),
                "size": len(spec.data),
                "base": spec.base,
                "entry": spec.entry,
                "seeds": len(spec.seeds) + 1,
                **stats,
            }
        )

    platform_generated = work / "generated" / "banks"
    platform_records: list[dict] = []
    if not args.skip_platform:
        platform_records = platform_banks(
            recompiler,
            framework,
            args.bios_dir.resolve(),
            platform_generated,
            rom_only=args.rom_only,
        )

    manifest = {
        "framework": framework_identity(framework),
        "rom": {
            "file": image.path.name,
            "path": str(image.path.resolve()),
            "title": image.title,
            "game_code": image.game_code,
            "sha1": sha1(image.raw),
        },
        "generated": str(generated),
        "platform_generated": str(platform_generated),
        "images": records,
        "platform_banks": platform_records,
        "overlay_count": len(overlay_specs),
        "coverage_aliases": [
            {"bank": spec.bank, "base": spec.base, "seeds": len(spec.seeds)}
            for spec in alias_specs
        ],
        "span_seeds": span_seeds,
        "generation_seeds": generation_seeds,
        "captured_banks": [spec.bank for spec in captured_specs],
        "rom_only": bool(args.rom_only),
    }
    manifest_path = work / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"wrote {manifest_path}")
    print(f"banks: {generated}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
