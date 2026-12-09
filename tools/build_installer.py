#!/usr/bin/env python3
"""Build a single-file installer from a packaged release folder.

    python tools/build_installer.py --kind windows --release dist/MassAttackRecomp-Windows-x64 --version v0.0.11
    python tools/build_installer.py --kind linux   --release dist/MassAttackRecomp-Linux-x64   --version v0.0.11
    python tools/build_installer.py --kind macos   --release dist/MassAttackRecomp-macOS-universal --version v0.0.11 --arch universal

Windows uses Inno Setup (ISCC), Linux writes a self-extracting .run, and macOS
uses pkgbuild to install a .app bundle. This is build-time packaging only; the
shipped app never runs this script.
"""

from __future__ import annotations

import argparse
import io
import os
import platform
import plistlib
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
APP_NAME = "Mass Attack Recomp"
# Stable installer/bundle IDs and Linux data paths. Do not rename these with
# the display name: they keep upgrades, saves and existing builds working.
APP_ID = "io.github.idevslop.kirby-mass-attack-recomp"
APP_SLUG = "kirby-mass-attack-recomp"


def release_version(value: str) -> str:
    return value[1:] if value.startswith("v") else value


def detect_arch() -> str:
    machine = platform.machine().lower()
    if machine in ("amd64", "x86_64"):
        return "x64"
    if machine in ("arm64", "aarch64"):
        return "arm64"
    return machine or "x64"


def run(command: list[str]) -> None:
    print("+", " ".join(command))
    subprocess.run(command, check=True)


def find_iscc() -> Path | None:
    explicit = os.environ.get("INNO_SETUP_ISCC")
    candidates = [Path(explicit)] if explicit else []
    found = shutil.which("iscc")
    if found:
        candidates.append(Path(found))
    for base in (
        os.environ.get("ProgramFiles(x86)"),
        os.environ.get("ProgramFiles"),
        os.environ.get("LOCALAPPDATA", "") + r"\Programs" if os.environ.get("LOCALAPPDATA") else None,
    ):
        if base:
            candidates.append(Path(base) / "Inno Setup 6" / "ISCC.exe")
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def build_windows(release: Path, out: Path, version: str, arch: str) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    iscc = find_iscc()
    if iscc is None:
        raise SystemExit(
            "Inno Setup 6 (ISCC.exe) was not found. Install it, put iscc on "
            "PATH, or set INNO_SETUP_ISCC."
        )
    script = ROOT / "installer" / "windows.iss"
    base = f"MassAttackRecomp-{version}-Windows-{arch}-Setup"
    run(
        [
            str(iscc),
            f"/DMyAppVersion={version}",
            f"/DMyReleaseDir={release}",
            f"/DMyOutputDir={out}",
            f"/DMyOutputBaseFilename={base}",
            str(script),
        ]
    )
    result = out / f"{base}.exe"
    if not result.is_file():
        raise SystemExit(f"Inno Setup did not produce {result}")
    return result


def build_linux(release: Path, out: Path, version: str, arch: str) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    header = """#!/bin/sh
set -eu

APP_NAME="Mass Attack Recomp"
APP_SLUG="kirby-mass-attack-recomp"
PREFIX="${XDG_DATA_HOME:-$HOME/.local/share}/$APP_SLUG"
BIN_DIR="$HOME/.local/bin"
DESKTOP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
PAYLOAD_LINE=__PAYLOAD_LINE__

usage() {
    cat <<EOF
$APP_NAME installer

Usage: $0 [--uninstall] [--help]

Installs under $PREFIX and creates $BIN_DIR/$APP_SLUG.
EOF
}

uninstall_app() {
    rm -rf "$PREFIX"
    rm -f "$BIN_DIR/$APP_SLUG"
    rm -f "$DESKTOP_DIR/$APP_SLUG.desktop"
    printf 'Removed %s from %s\\n' "$APP_NAME" "$PREFIX"
}

case "${1:-}" in
    --uninstall) uninstall_app; exit 0 ;;
    -h|--help) usage; exit 0 ;;
    "") ;;
    *) printf 'Unknown option: %s\\n' "$1" >&2; usage >&2; exit 64 ;;
esac

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT HUP INT TERM
printf 'Installing %s...\\n' "$APP_NAME"
tail -n +"$PAYLOAD_LINE" "$0" | tar -xz -C "$TMP_DIR"

mkdir -p "$PREFIX" "$BIN_DIR" "$DESKTOP_DIR"
cp -a "$TMP_DIR/." "$PREFIX/"
chmod +x "$PREFIX/MassAttackLauncher"
for tool in tools/nds_recompile toolchain/bin/ninja toolchain/cmake/bin/cmake; do
    if [ -f "$PREFIX/$tool" ]; then
        chmod +x "$PREFIX/$tool"
    fi
done
ln -sf "$PREFIX/MassAttackLauncher" "$BIN_DIR/$APP_SLUG"

cat > "$DESKTOP_DIR/$APP_SLUG.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=$APP_NAME
Comment=Native PC port of Mass Attack
Exec="$BIN_DIR/$APP_SLUG"
Icon=$PREFIX/assets/branding/mass-attack-app-256.png
Terminal=false
Categories=Game;
DESKTOP
chmod +x "$DESKTOP_DIR/$APP_SLUG.desktop"

cat > "$PREFIX/uninstall.sh" <<UNINSTALL
#!/bin/sh
rm -rf "$PREFIX"
rm -f "$BIN_DIR/$APP_SLUG"
rm -f "$DESKTOP_DIR/$APP_SLUG.desktop"
UNINSTALL
chmod +x "$PREFIX/uninstall.sh"

printf 'Installed to %s\\n' "$PREFIX"
printf 'Run: %s\\n' "$BIN_DIR/$APP_SLUG"
case ":$PATH:" in
    *":$BIN_DIR:"*) ;;
    *) printf 'Note: add %s to PATH to run it from a terminal.\\n' "$BIN_DIR" ;;
esac
"""
    payload = io.BytesIO()
    with tarfile.open(fileobj=payload, mode="w:gz", compresslevel=9) as archive:
        for item in sorted(release.iterdir()):
            archive.add(item, arcname=item.name)
    header = header.replace("__PAYLOAD_LINE__", "0")
    payload_line = header.count("\n") + 1
    header = header.replace("PAYLOAD_LINE=0", f"PAYLOAD_LINE={payload_line}")
    if header.count("\n") + 1 != payload_line:
        raise RuntimeError("installer header line count changed")
    result = out / f"MassAttackRecomp-{version}-Linux-{arch}.run"
    result.write_bytes(header.encode("utf-8") + payload.getvalue())
    result.chmod(0o755)
    return result


def make_macos_app(release: Path, destination: Path, version: str) -> Path:
    """Assemble the .app bundle that pkgbuild installs into /Applications."""
    app = destination / f"{APP_NAME}.app"
    macos = app / "Contents" / "MacOS"
    resources = app / "Contents" / "Resources"
    shutil.copytree(release, macos)
    resources.mkdir(parents=True)
    icon_png = ROOT / "assets" / "branding" / "mass-attack-app-256.png"
    if icon_png.is_file():
        from PIL import Image

        with Image.open(icon_png) as image:
            image.save(resources / "AppIcon.icns")
    info = {
        "CFBundleName": APP_NAME,
        "CFBundleDisplayName": APP_NAME,
        "CFBundleIdentifier": APP_ID,
        "CFBundleVersion": version,
        "CFBundleShortVersionString": version,
        "CFBundlePackageType": "APPL",
        "CFBundleExecutable": "MassAttackLauncher",
        "CFBundleIconFile": "AppIcon",
        "LSMinimumSystemVersion": "13.0",
        "LSApplicationCategoryType": "public.app-category.games",
        "NSHighResolutionCapable": True,
    }
    (app / "Contents" / "Info.plist").write_bytes(plistlib.dumps(info))
    (app / "Contents" / "PkgInfo").write_text("APPL????", encoding="ascii")
    return app


def build_macos_command(release: Path, out: Path, version: str, arch: str) -> Path:
    """Self-extracting macOS installer for hosts without pkgbuild."""
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="kma-mac-command-") as temporary:
        payload_root = Path(temporary)
        app = make_macos_app(release, payload_root, version)
        payload = io.BytesIO()
        with tarfile.open(fileobj=payload, mode="w:gz", compresslevel=9) as archive:
            archive.add(app, arcname=app.name)

        header = """#!/bin/sh
set -eu

APP_NAME="Mass Attack Recomp"
APP_BUNDLE="$APP_NAME.app"
PAYLOAD_LINE=__PAYLOAD_LINE__

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT HUP INT TERM
printf 'Installing %s...\\n' "$APP_NAME"
tail -n +"$PAYLOAD_LINE" "$0" | tar -xz -C "$TMP_DIR"

APP="$TMP_DIR/$APP_BUNDLE"
chmod +x "$APP/Contents/MacOS/MassAttackLauncher"
for tool in tools/nds_recompile toolchain/bin/ninja toolchain/cmake/bin/cmake; do
    if [ -f "$APP/Contents/MacOS/$tool" ]; then
        chmod +x "$APP/Contents/MacOS/$tool"
    fi
done

if [ -w /Applications ]; then
    DEST="/Applications/$APP_BUNDLE"
    rm -rf "$DEST"
    cp -R "$APP" /Applications/
else
    mkdir -p "$HOME/Applications"
    DEST="$HOME/Applications/$APP_BUNDLE"
    rm -rf "$DEST"
    cp -R "$APP" "$HOME/Applications/"
fi
xattr -dr com.apple.quarantine "$DEST" 2>/dev/null || true
printf 'Installed %s\\n' "$DEST"
open "$DEST"
"""
        header = header.replace("__PAYLOAD_LINE__", "0")
        payload_line = header.count("\n") + 1
        header = header.replace("PAYLOAD_LINE=0", f"PAYLOAD_LINE={payload_line}")
        if header.count("\n") + 1 != payload_line:
            raise RuntimeError("installer header line count changed")
        result = out / f"MassAttackRecomp-{version}-macOS-{arch}-Installer.command"
        result.write_bytes(header.encode("utf-8") + payload.getvalue())
        result.chmod(0o755)
        return result


def build_macos(release: Path, out: Path, version: str, arch: str) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    pkgbuild = shutil.which("pkgbuild")
    if pkgbuild is None:
        print("pkgbuild not found; writing a self-extracting .command installer")
        return build_macos_command(release, out, version, arch)

    with tempfile.TemporaryDirectory(prefix="kma-pkg-") as temporary:
        payload_root = Path(temporary)
        make_macos_app(release, payload_root, version)

        result = out / f"MassAttackRecomp-{version}-macOS-{arch}.pkg"
        run(
            [
                pkgbuild,
                "--root",
                str(payload_root),
                "--identifier",
                APP_ID,
                "--version",
                version,
                "--install-location",
                "/Applications",
                str(result),
            ]
        )
        if not result.is_file():
            raise SystemExit(f"pkgbuild did not produce {result}")
        return result


def _zip_tree(
    root: Path, target: Path, extra: dict[str, Path] | None = None
) -> None:
    """Zip a folder at its top level, optionally adding extra root files."""
    with zipfile.ZipFile(
        target, "w", zipfile.ZIP_DEFLATED, compresslevel=6
    ) as archive:
        for path in sorted(root.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(root).as_posix())
        for arcname, source in (extra or {}).items():
            archive.write(source, arcname)


def build_windows_zip(
    release: Path, out: Path, version: str, arch: str
) -> Path:
    """Portable folder for RecompLauncher Easy Setup."""
    target = out / f"MassAttackRecomp-{version}-Windows-{arch}.zip"
    _zip_tree(release, target)
    return target


def build_linux_tar(
    release: Path, out: Path, version: str, arch: str
) -> Path:
    """Portable tarball for RecompLauncher Easy Setup."""
    target = out / f"MassAttackRecomp-{version}-Linux-{arch}.tar.gz"
    with tarfile.open(target, "w:gz", compresslevel=6) as archive:
        for item in sorted(release.iterdir()):
            archive.add(item, arcname=item.name)
    return target


def build_macos_zip(
    release: Path, out: Path, version: str, arch: str
) -> Path:
    """Portable .app zip for RecompLauncher Easy Setup."""
    target = out / f"MassAttackRecomp-{version}-macOS-{arch}.zip"
    with tempfile.TemporaryDirectory(prefix="kma-mac-zip-") as temporary:
        root = Path(temporary)
        make_macos_app(release, root, version)
        manifest = release / "recomplauncher.json"
        if not manifest.is_file():
            manifest = ROOT / "recomplauncher.json"
        _zip_tree(root, target, {"recomplauncher.json": manifest})
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kind", required=True, choices=("windows", "linux", "macos"))
    parser.add_argument("--release", required=True, type=Path)
    parser.add_argument("--out", type=Path, default=DIST)
    parser.add_argument("--version", default="0.0.0")
    parser.add_argument("--arch", default=detect_arch())
    args = parser.parse_args(argv)

    release = args.release.resolve()
    if not release.is_dir():
        raise SystemExit(f"release folder not found: {release}")
    launcher = (
        "MassAttackLauncher.exe" if args.kind == "windows" else "MassAttackLauncher"
    )
    if not (release / launcher).is_file():
        raise SystemExit(f"release folder has no {launcher}: {release}")

    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    version = release_version(args.version)
    arch = args.arch

    if args.kind == "windows":
        result = build_windows(release, out, version, arch)
        portable = build_windows_zip(release, out, version, arch)
    elif args.kind == "linux":
        result = build_linux(release, out, version, arch)
        portable = build_linux_tar(release, out, version, arch)
    else:
        result = build_macos(release, out, version, arch)
        portable = build_macos_zip(release, out, version, arch)
    print(f"installer: {result}")
    print(f"portable: {portable}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
