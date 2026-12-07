#!/usr/bin/env python3
"""Build the installer download table for release notes.

Every release starts with this table, followed by a short note that the
`.zip`/`.tar.gz` assets are the portable RecompLauncher builds.

    python tools/release_notes.py --version v0.0.18
    python tools/release_notes.py --version v0.0.18 --prepend-to notes.md
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

DEFAULT_REPO = "idevslop/mass-attack-recomp"
PLATFORMS = (
    ("Windows x64", "Windows-x64-Setup.exe", "setup"),
    ("Linux x64", "Linux-x64.run", ".run"),
    ("macOS Apple Silicon", "macOS-arm64.pkg", ".pkg"),
    ("macOS Intel", "macOS-x64.pkg", ".pkg"),
    ("Android arm64", "Android-arm64.apk", "APK"),
)


def download_table(
    version: str,
    repo: str = DEFAULT_REPO,
    assets: set[str] | None = None,
) -> str:
    tag = version if version.startswith("v") else f"v{version}"
    core = tag.lstrip("v")
    base = f"https://github.com/{repo}/releases/download/{tag}"
    lines = [
        "## Downloads",
        "",
        "| Platform | Installer |",
        "| --- | --- |",
    ]
    for label, suffix, kind in PLATFORMS:
        asset = f"MassAttackRecomp-{core}-{suffix}"
        if assets is not None and asset not in assets:
            continue
        lines.append(f"| **{label}** | [Download {kind}]({base}/{asset}) |")
    lines += [
        "",
        "> The `.zip` and `.tar.gz` files are the portable builds for "
        "**RecompLauncher** Easy Setup. RecompLauncher picks the right one "
        "automatically; use the installers above for a manual install.",
        "",
        "> Third-party notices and license texts are included with every "
        "download; see `THIRD_PARTY_NOTICES.md` and `licenses/` in the "
        "installed folder or archive.",
        "",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True, help="release tag, e.g. v0.0.18")
    parser.add_argument("--repo", default=DEFAULT_REPO)
    parser.add_argument(
        "--assets",
        type=Path,
        help="only list platforms whose asset exists in this directory",
    )
    parser.add_argument(
        "--prepend-to",
        type=Path,
        help="prepend the table to this notes file (skipped if already present)",
    )
    parser.add_argument("--out", type=Path, help="write the table to this file")
    args = parser.parse_args(argv)

    assets = None
    if args.assets is not None:
        assets = {path.name for path in args.assets.rglob("*") if path.is_file()}
        tag = args.version if args.version.startswith("v") else f"v{args.version}"
        core = tag.lstrip("v")
        present = {
            asset
            for _, suffix, _ in PLATFORMS
            if (asset := f"MassAttackRecomp-{core}-{suffix}") in assets
        }
        missing = {
            f"MassAttackRecomp-{core}-{suffix}"
            for _, suffix, _ in PLATFORMS
        } - present
        if missing:
            print("omitting missing assets: " + ", ".join(sorted(missing)),
                  file=sys.stderr)
        assets = present

    table = download_table(args.version, args.repo, assets)
    if args.prepend_to is not None:
        existing = args.prepend_to.read_text(encoding="utf-8")
        if existing.startswith("## Downloads"):
            print(f"{args.prepend_to} already starts with the download table")
            return 0
        args.prepend_to.write_text(table + existing, encoding="utf-8")
        print(f"prepended downloads table to {args.prepend_to}")
    if args.out is not None:
        args.out.write_text(table, encoding="utf-8")
        print(f"wrote {args.out}")
    if args.prepend_to is None and args.out is None:
        print(table, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
