#!/usr/bin/env python3
"""Package the Mass Attack launcher as a single executable.

    python -m pip install -r requirements-launcher.txt
    python tools/build_launcher_exe.py

One program does both sides of RecompLauncher: `--prepare` builds from the
player's ROM and prints `progress ...` lines, `--play` starts the built game,
and no arguments opens the desktop window.

Windows uses Nuitka standalone: `MassAttackLauncher.exe` sits in a folder with
its Python/Tk runtime DLLs and packages, with no self-extracting onefile
bootloader (Microsoft Defender's ML heuristic repeatedly flags the latter as
`Trojan:Win32/Wacatac.B!ml`). The release folder copies those files beside the
toolchain and other app data.

Linux and macOS keep PyInstaller; the release scripts do not need Nuitka there.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
DIST = ROOT / "dist"
IS_WINDOWS = os.name == "nt"
IS_MACOS = sys.platform == "darwin"
LAUNCHER_NAME = "MassAttackLauncher.exe" if IS_WINDOWS else "MassAttackLauncher"


def release_version(value: str | None) -> str:
    if value:
        return value.strip().lstrip("v") or "0.0.0"
    try:
        tag = subprocess.check_output(
            ["git", "describe", "--tags", "--abbrev=0"],
            cwd=ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        return tag.lstrip("v") or "0.0.0"
    except (OSError, subprocess.CalledProcessError):
        return "0.0.0"


def numeric_version(value: str) -> str:
    """Windows file versions need four numeric parts."""
    core = value.strip().lstrip("v").split("-", 1)[0].split("+", 1)[0]
    parts = [
        str(int(piece)) if piece.isdigit() else "0"
        for piece in core.split(".")[:3]
    ]
    while len(parts) < 3:
        parts.append("0")
    return ".".join(parts) + ".0"


def write_version_file(version: str) -> Path:
    version_file = ROOT / "work" / "launcher-version.txt"
    version_file.parent.mkdir(parents=True, exist_ok=True)
    version_file.write_text(version + "\n", encoding="utf-8")
    return version_file


def ensure_tkinter() -> None:
    """Fail before packaging when the build Python cannot import Tk.

    ``launcher_ui`` imports ``tkinter`` at module import time. A PyInstaller
    build made with a Python that lacks Tk therefore succeeds, but the frozen
    GUI exits with ``ModuleNotFoundError: No module named 'tkinter'``.
    """
    try:
        import tkinter
    except Exception as error:
        raise SystemExit(
            "Tkinter is required to build the desktop launcher.\n"
            f"  {type(error).__name__}: {error}\n"
            "macOS: brew install python-tk@3.12 (match the build Python)\n"
            "Debian/Ubuntu: sudo apt-get install python3-tk\n"
            "Windows: use a python.org Python with the Tcl/Tk option.\n"
            "Rebuild with that interpreter after installing Tk."
        )
    print(f"tkinter: {tkinter.TkVersion}")


def verify_packaged_tk(launcher: Path) -> None:
    """Check that the frozen launcher can import Tk before publishing it."""
    result = subprocess.run(
        [str(launcher), "--check-tk"],
        cwd=ROOT,
        text=True,
        capture_output=True,
        timeout=120,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise SystemExit(
            "packaged launcher cannot import tkinter; refusing to publish it.\n"
            + (detail if detail else "no diagnostic output")
        )
    print(f"tkinter check: {(result.stdout or '').strip()}")


def build_windows_nuitka(version: str, version_file: Path) -> Path:
    try:
        import nuitka  # noqa: F401
    except ImportError:
        raise SystemExit(
            "Nuitka is missing. Run:\n"
            "  python -m pip install -r requirements-launcher.txt"
        )

    # Remove a stale onefile/onedir build so package_release.py cannot pick up
    # the old folder.
    for stale in (
        DIST / "MassAttackLauncher",
        DIST / "MassAttackLauncher.exe",
        DIST / "MassAttackLauncher.dist",
        DIST / "launcher_main.dist",
        DIST / "KirbyLauncher",
        DIST / "KirbyLauncher.exe",
    ):
        if stale.is_dir():
            shutil.rmtree(stale, ignore_errors=True)
        elif stale.is_file():
            try:
                stale.unlink()
            except OSError:
                pass
    DIST.mkdir(parents=True, exist_ok=True)

    numeric = numeric_version(version)
    command = [
        sys.executable,
        "-m",
        "nuitka",
        "--mode=standalone",
        "--assume-yes-for-downloads",
        "--enable-plugin=tk-inter",
        "--windows-console-mode=disable",
        f"--windows-icon-from-ico={ROOT / 'assets' / 'MassAttackLauncher.ico'}",
        "--company-name=idevslop",
        "--product-name=Mass Attack Recomp",
        f"--file-version={numeric}",
        f"--product-version={numeric}",
        "--file-description=Mass Attack Recomp Launcher",
        "--copyright=MIT License",
        f"--output-dir={DIST}",
        "--output-filename=MassAttackLauncher.exe",
        "--remove-output",
        "--include-package-data=certifi",
        f"--include-data-dir={ROOT / 'assets' / 'branding'}=assets/branding",
        f"--include-data-dir={ROOT / 'patches' / 'ndsrecomp'}=patches/ndsrecomp",
        f"--include-data-files={ROOT / 'assets' / 'MassAttackLauncher.ico'}=assets/MassAttackLauncher.ico",
        f"--include-data-files={version_file}=assets/launcher-version.txt",
    ]
    for module in (
        "launcher_ui",
        "launcher_update_ui",
        "launcher_remap",
        "launcher_bindings",
        "launcher_motion",
        "launcher_progress",
        "launcher_update",
    ):
        command.append(f"--include-module={module}")
    command.append(str(TOOLS / "launcher_main.py"))

    env = os.environ.copy()
    subprocess.run(command, cwd=ROOT, check=True, env=env)

    # Nuitka names the standalone folder after the entry script and puts the
    # requested executable name inside it. Rename it to the stable layout that
    # package_release.py copies into the release root.
    produced_dir = None
    for candidate in (
        DIST / "launcher_main.dist",
        DIST / "MassAttackLauncher.dist",
    ):
        if (candidate / LAUNCHER_NAME).is_file():
            produced_dir = candidate
            break
    if produced_dir is None:
        raise SystemExit(f"Nuitka did not create {DIST / 'launcher_main.dist'}")
    launcher_dir = DIST / "MassAttackLauncher"
    if launcher_dir.exists():
        shutil.rmtree(launcher_dir, ignore_errors=True)
    produced_dir.rename(launcher_dir)
    launcher = launcher_dir / LAUNCHER_NAME
    # `--remove-output` normally handles these, but a failed/interrupted build
    # can leave the main-module folders behind.
    for stem in ("MassAttackLauncher", "KirbyLauncher", "launcher_main"):
        for suffix in (".build", ".onefile-build"):
            leftover = DIST / f"{stem}{suffix}"
            if leftover.is_dir():
                shutil.rmtree(leftover, ignore_errors=True)
    return launcher


def pyinstaller_layout() -> str:
    """macOS uses the proven onefile app; Linux keeps the onedir folder."""
    return "--onefile" if IS_MACOS else "--onedir"


def macos_python_arches() -> set[str]:
    """Return the slices in the running macOS Python, if lipo is available."""
    try:
        output = subprocess.check_output(
            ["lipo", "-archs", str(Path(sys.executable).resolve())],
            text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return set()
    return set(output.split())


def build_pyinstaller(version_file: Path, universal: bool = False) -> Path:
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        raise SystemExit(
            "PyInstaller is missing. Run:\n"
            "  python -m pip install -r requirements-launcher.txt"
        )

    if IS_MACOS and universal:
        arches = macos_python_arches()
        if not {"x86_64", "arm64"}.issubset(arches):
            raise SystemExit(
                "A universal2 macOS release needs a universal2 Python. "
                f"{sys.executable} contains {sorted(arches) or 'unknown'} "
                "architectures; use the python.org macOS universal2 installer "
                "or run without --universal for a host-only build."
            )

    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        # macOS keeps the onefile launcher the 0.0.17 app used. Wrapping a
        # PyInstaller onedir folder in Contents/MacOS breaks the app bundle.
        pyinstaller_layout(),
        "--name",
        "MassAttackLauncher",
    ]
    if IS_MACOS and universal:
        command += ["--target-arch", "universal2"]
    if IS_MACOS:
        stale = DIST / "MassAttackLauncher"
        if stale.is_dir():
            shutil.rmtree(stale, ignore_errors=True)
        elif stale.is_file():
            stale.unlink()
    if IS_MACOS and (ROOT / "assets" / "MassAttackLauncher.icns").is_file():
        command += ["--icon", str(ROOT / "assets" / "MassAttackLauncher.icns")]
    command += [
        "--add-data",
        f"{ROOT / 'assets' / 'branding'}{';' if os.name == 'nt' else ':'}assets/branding",
        "--add-data",
        f"{ROOT / 'patches' / 'ndsrecomp'}{';' if os.name == 'nt' else ':'}patches/ndsrecomp",
        "--add-data",
        f"{ROOT / 'assets' / 'MassAttackLauncher.ico'}{';' if os.name == 'nt' else ':'}assets",
        "--add-data",
        f"{version_file}{';' if os.name == 'nt' else ':'}assets",
        "--paths",
        str(TOOLS),
        # launcher_ui imports these at module scope; collect them explicitly so
        # a future refactor cannot silently drop the GUI's Tk support.
        "--hidden-import",
        "tkinter",
        "--hidden-import",
        "tkinter.ttk",
        "--hidden-import",
        "tkinter.filedialog",
        "--hidden-import",
        "tkinter.font",
        "--hidden-import",
        "tkinter.messagebox",
        "--collect-all",
        "tkinter",
        # The frozen macOS app cannot rely on the host OpenSSL CA paths.
        "--hidden-import",
        "certifi",
        "--collect-data",
        "certifi",
        str(TOOLS / "launcher_main.py"),
    ]
    env = os.environ.copy()
    if IS_MACOS:
        env.setdefault("MACOSX_DEPLOYMENT_TARGET", "12.0")
    subprocess.run(command, cwd=ROOT, check=True, env=env)
    if IS_MACOS:
        return DIST / LAUNCHER_NAME
    return DIST / "MassAttackLauncher" / LAUNCHER_NAME


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--version",
        help="release tag embedded in the launcher; defaults to the latest git tag",
    )
    parser.add_argument(
        "--universal",
        action="store_true",
        help="build a universal2 macOS launcher (requires a universal2 Python)",
    )
    args = parser.parse_args(argv)
    if args.universal and not IS_MACOS:
        raise SystemExit("--universal is only supported for macOS builds")

    ensure_tkinter()
    version = release_version(args.version)
    version_file = write_version_file(version)

    if IS_WINDOWS:
        launcher = build_windows_nuitka(version, version_file)
    else:
        launcher = build_pyinstaller(version_file, args.universal)

    verify_packaged_tk(launcher)

    manifest = ROOT / "recomplauncher.json"
    if manifest.is_file():
        shutil.copy2(manifest, DIST / manifest.name)
    print(f"launcher: {launcher}")
    print(
        "put third_party/ndsrecomp, third_party/recomp-ui, the nested FreeBIOS "
        "images, tools/nds_recompile and toolchain/ next to the launcher "
        "(or use tools/package_release.py)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
