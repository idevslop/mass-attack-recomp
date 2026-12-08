#!/usr/bin/env python3
"""Render the README recompilation-coverage waffle.

The chart uses the player build manifest, so the function totals match a fresh
install instead of an older development build. Build the game with the launcher
first, then run:

    python tools/render_coverage.py

A different manifest can be passed with ``--manifest``. Each square represents
100 recompiled functions; the interpreter strip shows the residual entries
against the baseline from ``docs/coverage-audit.md``.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = Path.home() / "Games" / "Kirby Mass Attack" / "manifest.json"
DEFAULT_OUT = ROOT / "docs" / "recomp-coverage-mono.png"

PER_SQUARE = 100
COLS = 50
CELL = 17
BOX = 14
HEADER = 190
FOOTER = 260
MARGIN = 40

BG = (13, 17, 23)
FG = (230, 237, 243)
MUTED = (139, 148, 158)
CELL_OUTLINE = (55, 61, 69)
BAR_OUTLINE = (60, 66, 74)

# Deliberately spread across the grey range so adjacent categories stay
# legible in the monochrome waffle.
CATEGORIES = [
    ("boot block", (246, 246, 246)),
    ("ARM9 static overlays", (198, 198, 198)),
    ("decoded overlays 27/28", (140, 140, 140)),
    ("ARM9 main", (86, 86, 86)),
    ("ARM7 main + aliases", (38, 38, 38)),
]

BASELINE_ENTRIES = 29_411_340
REMAINING_ENTRIES = 517_458
WARM_ENTRIES = 9_217


def category(bank: str, kind: str) -> str | None:
    if bank == "kma_arm9_boot":
        return "boot block"
    if bank.endswith("_dec") or kind.endswith("_decoded"):
        return "decoded overlays 27/28"
    if bank.startswith("kma_arm9_ov"):
        return "ARM9 static overlays"
    if bank == "kma_arm9_main":
        return "ARM9 main"
    if bank.startswith("kma_arm7"):
        return "ARM7 main + aliases"
    return None


def font(size: int, bold: bool = False):
    names = [
        "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def load_totals(manifest_path: Path) -> tuple[dict[str, int], int]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    totals = {name: 0 for name, _ in CATEGORIES}
    banks = 0
    for image in manifest.get("images", []):
        kind = str(image.get("kind", ""))
        if kind.startswith("captured_"):
            continue
        name = category(str(image.get("bank", "")), kind)
        if name is None:
            continue
        functions = int(image.get("functions", 0))
        if functions <= 0:
            continue
        totals[name] += functions
        banks += 1
    if banks == 0:
        raise SystemExit(f"no static banks found in {manifest_path}")
    return totals, banks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--baseline-entries", type=int, default=BASELINE_ENTRIES)
    parser.add_argument("--remaining-entries", type=int, default=REMAINING_ENTRIES)
    parser.add_argument("--warm-entries", type=int, default=WARM_ENTRIES)
    args = parser.parse_args(argv)

    if not args.manifest.is_file():
        raise SystemExit(
            f"{args.manifest} is missing; build the game with the launcher "
            "or pass --manifest"
        )

    totals, banks = load_totals(args.manifest)
    total = sum(totals.values())
    squares = math.ceil(total / PER_SQUARE)
    rows = math.ceil(squares / COLS)
    removed = (
        (args.baseline_entries - args.remaining_entries)
        / args.baseline_entries
        * 100
    )

    width = MARGIN * 2 + COLS * CELL
    height = HEADER + rows * CELL + FOOTER
    image = Image.new("RGB", (width, height), BG)
    draw = ImageDraw.Draw(image)

    draw.text(
        (MARGIN, 30),
        "Kirby Mass Attack — static recompilation coverage",
        font=font(34, True),
        fill=FG,
    )
    draw.text(
        (MARGIN, 78),
        f"{banks} banks · {total:,} recompiled functions · "
        f"each square = {PER_SQUARE} functions",
        font=font(19),
        fill=MUTED,
    )
    draw.text(
        (MARGIN, 106),
        f"{args.baseline_entries:,} -> {args.remaining_entries:,} "
        f"interpreted entries ({removed:.1f}% removed)",
        font=font(19),
        fill=MUTED,
    )
    draw.text(
        (MARGIN, 134),
        f"Windows shard cache warm -> {args.warm_entries:,} interpreted entries",
        font=font(19),
        fill=MUTED,
    )

    # Cumulative ranges let each square map to exactly PER_SQUARE functions.
    order = [(name, totals[name], color) for name, color in CATEGORIES if totals[name]]
    ranges = []
    start = 0
    for name, count, color in order:
        ranges.append((name, start, start + count, color))
        start += count

    for index in range(squares):
        function_index = index * PER_SQUARE
        color = ranges[-1][3]
        for _, low, high, candidate in ranges:
            if low <= function_index < high:
                color = candidate
                break
        row, col = divmod(index, COLS)
        x = MARGIN + col * CELL
        y = HEADER + row * CELL
        draw.rectangle(
            [x, y, x + BOX - 1, y + BOX - 1],
            fill=color,
            outline=CELL_OUTLINE,
        )

    # Legend: explicit key, two columns so every category fits.
    legend_y = HEADER + rows * CELL + 34
    draw.text((MARGIN, legend_y - 24), "Key", font=font(16, True), fill=FG)
    column_width = (width - MARGIN * 2) // 2
    for index, (name, color) in enumerate(CATEGORIES):
        count = totals[name]
        if not count:
            continue
        column, row = index % 2, index // 2
        x = MARGIN + column * column_width
        y = legend_y + row * 27
        draw.rectangle(
            [x, y, x + 14, y + 14],
            fill=color,
            outline=CELL_OUTLINE,
        )
        label = f"{name} — {count:,} functions"
        draw.text((x + 22, y - 2), label, font=font(16), fill=FG)

    # Interpreter residual: 100 cells, the tail is what remains.
    strip_y = legend_y + 3 * 27 + 24
    draw.text((MARGIN, strip_y - 4), "interpreter", font=font(15), fill=MUTED)
    strip_x = MARGIN + 110
    cells = 100
    cell_w = (width - MARGIN * 2 - 110) // cells
    remaining = (
        args.remaining_entries / args.baseline_entries * cells
        if args.baseline_entries
        else 0
    )
    remaining_cells = max(1, round(remaining))
    for index in range(cells):
        # White is the native share; grey is what still runs in the
        # interpreter. The old chart had these two colours reversed.
        color = (54, 54, 54) if index >= cells - remaining_cells else (246, 246, 246)
        x = strip_x + index * cell_w
        draw.rectangle(
            [x, strip_y, x + cell_w - 2, strip_y + 12],
            fill=color,
            outline=BAR_OUTLINE,
        )
    draw.text(
        (MARGIN, strip_y + 26),
        "white = native · grey = remaining interpreter entries "
        "(~23k game code + runtime-written ITCM)",
        font=font(15),
        fill=MUTED,
    )

    args.out.parent.mkdir(parents=True, exist_ok=True)
    image.save(args.out, optimize=True)
    print(
        f"wrote {args.out} ({args.out.stat().st_size} bytes), "
        f"{total:,} functions, {banks} banks, {squares} squares"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
