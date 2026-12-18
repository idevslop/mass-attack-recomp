#!/usr/bin/env python3
"""Assemble a portable Mass Attack Recomp folder from this checkout.

    python tools/build_launcher_exe.py
    python tools/package_release.py --sdl3-prefix work/toolchains/SDL3-3.4.10

Windows receives the MinGW compiler toolchain in the release. Linux and macOS
release folders bundle SDL3, CMake and Ninja but use the host compiler
(clang++ or g++) at first build time.
"""

from __future__ import annotations

import argparse
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
IS_WINDOWS = os.name == "nt"
IS_MACOS = sys.platform == "darwin"
PLATFORM = "Windows" if IS_WINDOWS else ("macOS" if IS_MACOS else "Linux")
ARCH = "universal" if IS_MACOS else platform.machine().lower()
if ARCH in ("amd64", "x86_64"):
    ARCH = "x64"
elif ARCH in ("arm64", "aarch64"):
    ARCH = "arm64"
RUNNER_NAME = "MassAttackLauncher.exe" if IS_WINDOWS else "MassAttackLauncher"
RECOMPILER_NAME = "nds_recompile.exe" if IS_WINDOWS else "nds_recompile"


def copy_tree(source: Path, destination: Path) -> None:
    if not source.is_dir():
        return
    ignore = shutil.ignore_patterns(
        ".git",
        "build",
        "out",
        "work",
        "__pycache__",
        "*.pyc",
        "*.pdb",
        # Upstream test fixtures and user-supplied game data never belong in
        # a release. FreeBIOS images are .bin and must stay available to the
        # ROM-only build, so this list is deliberately extension-specific.
        "test_data",
        "*.rom",
        "*.nds",
        "*.srl",
        "*.dsi",
        "*.cia",
        "*.3ds",
        "*.cci",
        "*.cxi",
        "*.sav",
        "*.duc",
        "*.z64",
        "*.n64",
        "*.v64",
        "*.iso",
        "*.gba",
        "*.gbc",
        "*.gb",
    )
    shutil.copytree(source, destination, ignore=ignore, dirs_exist_ok=True)


def _path_size(path: Path) -> int:
    if not path.exists():
        return 0
    if path.is_dir():
        return sum(file.stat().st_size for file in path.rglob("*") if file.is_file())
    return path.stat().st_size


def _remove_path(path: Path) -> int:
    size = _path_size(path)
    if not path.exists():
        return 0
    if path.is_dir():
        shutil.rmtree(path)
    else:
        path.unlink()
    return size


LICENSE_FILE = re.compile(
    r"(?i)^(license|licence|copying|copyright|notice)(\..*)?$")


def preserve_toolchain_licenses(toolchain: Path) -> int:
    """Copy toolchain license files somewhere trimming cannot remove them.

    ``trim_windows_toolchain`` drops CMake's ``doc/`` tree (which contains
    CMake's own license and its bundled library notices) and the release may
    also trim LLVM/SDL docs. Keep a stable ``toolchain/licenses/`` copy so
    every desktop artifact carries the notices regardless of trimming.
    """
    destination = toolchain / "licenses"
    copied = 0
    if not toolchain.is_dir():
        return copied
    for component in ("llvm-mingw", "llvm", "cmake", "SDL3"):
        root = toolchain / component
        if not root.is_dir():
            continue
        for path in root.rglob("*"):
            if not path.is_file() or not LICENSE_FILE.match(path.name):
                continue
            relative = path.relative_to(root)
            if relative.parts and relative.parts[0].lower() == "licenses":
                continue
            target = destination / component / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists() or target.stat().st_size != path.stat().st_size:
                shutil.copy2(path, target)
                copied += 1
    return copied


def trim_windows_toolchain(toolchain: Path) -> int:
    """Drop components a Windows release never uses.

    The full LLVM-MinGW package ships every target sysroot, LLDB, clangd,
    formatters and analysis tools, plus CMake's GUI/docs/ctest/cpack. The
    launcher only needs the x86_64 compiler, linker, archiver, resource tools,
    CMake's modules and the x86_64 SDL3 development tree.
    """
    removed = 0
    llvm = toolchain / "llvm-mingw"
    cmake = toolchain / "cmake"
    sdl3 = toolchain / "SDL3"

    for name in (
        "aarch64-w64-mingw32",
        "i686-w64-mingw32",
        "armv7-w64-mingw32",
        "arm64ec-pc-windows-gnu",
        "arm64ec-w64-mingw32",
        "arm64ec-w64-mingw32uwp",
        "python",
        "busybox",
    ):
        removed += _remove_path(llvm / name)

    for name in ("libear", "libscanbuild"):
        removed += _remove_path(llvm / "lib" / name)

    # The clang resource directory is versioned (lib/clang/23 today); pick up
    # whatever version the pinned toolchain ships instead of hard-coding it.
    clang_root = llvm / "lib" / "clang"
    if clang_root.is_dir():
        for version_dir in clang_root.iterdir():
            if not version_dir.is_dir():
                continue
            removed += _remove_path(version_dir / "lib" / "linux")
            removed += _remove_path(version_dir / "bin")
            removed += _remove_path(version_dir / "share")
            windows_libs = version_dir / "lib" / "windows"
            if windows_libs.is_dir():
                for path in windows_libs.iterdir():
                    if path.name != "libclang_rt.builtins-x86_64.a":
                        removed += _remove_path(path)

    removed += _remove_path(llvm / "include" / "ddk")

    bin_dir = llvm / "bin"
    if bin_dir.is_dir():
        remove_prefixes = (
            "aarch64-",
            "i686-",
            "armv7-",
            "arm64ec-",
            "thumbv7-",
            "lldb",
            "clangd",
            "clang-tidy",
            "clang-format",
            "clang-check",
            "clang-apply-replacements",
            "clang-rename",
            "clang-scan-deps",
            "llvm-config",
            "llvm-as",
            "llvm-dis",
            "llvm-link",
            "llvm-cov",
            "llvm-profdata",
            "llvm-bcanalyzer",
            "llvm-dwarfdump",
            "llvm-mca",
            "llvm-pdbutil",
            "llvm-readelf",
            "llvm-size",
            "llvm-symbolizer",
            "scan-build",
            "scan-view",
            "widl",
        )
        remove_names = {
            "opt.exe",
            "llc.exe",
            "llvm-rc.exe",
            "llvm-lib.exe",
            "mingw32-make.exe",
            "clang.dll",
            "libclang.dll",
            "liblldb.dll",
            "libomp.dll",
        }
        for path in list(bin_dir.iterdir()):
            name = path.name.lower()
            if name.startswith(remove_prefixes):
                removed += _remove_path(path)
            elif name in remove_names or name.startswith(("libpython", "libclang_rt.")):
                removed += _remove_path(path)

    for name in ("doc", "man"):
        removed += _remove_path(cmake / name)
    for name in (
        "cmake-gui.exe",
        "cpack.exe",
        "ctest.exe",
        "cmcldeps.exe",
    ):
        removed += _remove_path(cmake / "bin" / name)
    for name in ("aclocal", "bash-completion", "emacs", "vim"):
        removed += _remove_path(cmake / "share" / name)
    removed += _remove_path(cmake / "share" / "cmake-4.5" / "Help")

    removed += _remove_path(sdl3 / "i686-w64-mingw32")
    return removed


def find_recompiler(explicit: Path | None) -> Path | None:
    candidates = []
    if explicit:
        candidates.append(explicit)
    for root in (
        ROOT / "work" / "ndsrecomp" / "build" / "Release",
        ROOT / "work" / "ndsrecomp" / "build" / "RelWithDebInfo",
        ROOT / "work" / "ndsrecomp" / "build",
    ):
        candidates.append(root / RECOMPILER_NAME)
    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    return None


def find_cmake() -> Path | None:
    # Prefer the pip-installed portable CMake data tree so a Linux/macOS
    # release is self-contained. Do not copy /usr.
    try:
        import cmake  # type: ignore

        root = Path(cmake.__file__).resolve().parent / "data"
        if (root / "bin").is_dir():
            return root
    except ImportError:
        pass
    if IS_WINDOWS:
        found = shutil.which("cmake")
        return Path(found).resolve().parent.parent if found else None
    return None


def find_ninja(explicit: Path | None = None) -> Path | None:
    if explicit is not None:
        return explicit
    # The pip wheel carries the matching Ninja binary in package data; a
    # system Ninja may be single-architecture even in a universal release.
    try:
        import ninja  # type: ignore

        candidate = Path(ninja.BIN_DIR) / ("ninja.exe" if IS_WINDOWS else "ninja")
        if candidate.is_file():
            return candidate
    except (ImportError, AttributeError):
        pass
    found = shutil.which("ninja")
    return Path(found) if found else None


def _lipo_arches(path: Path) -> set[str]:
    try:
        output = subprocess.check_output(
            ["lipo", "-archs", str(path)], text=True
        )
    except (OSError, subprocess.CalledProcessError):
        return set()
    return set(output.split())


def verify_universal(release: Path) -> None:
    """Fail if the macOS release payload is not universal2."""
    required = [
        release / "MassAttackLauncher",
        release / "tools" / "nds_recompile",
        release / "toolchain" / "cmake" / "bin" / "cmake",
        release / "toolchain" / "bin" / "ninja",
    ]
    sdl = sorted((release / "toolchain" / "SDL3").rglob("libSDL3*.dylib"))
    if sdl:
        required.append(sdl[0])
    missing = [path for path in required if not path.is_file()]
    if missing:
        raise SystemExit(
            "universal macOS release is missing: "
            + ", ".join(str(path.relative_to(release)) for path in missing)
        )
    bad = []
    for path in required:
        arches = _lipo_arches(path)
        if not {"x86_64", "arm64"}.issubset(arches):
            bad.append(
                f"{path.relative_to(release)}: {sorted(arches) or 'unknown'}"
            )
    if bad:
        raise SystemExit(
            "macOS universal build contains non-universal files:\n  "
            + "\n  ".join(bad)
        )
    print("verified universal2 launcher, recompiler, SDL3, CMake and Ninja")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        default=DIST / f"MassAttackRecomp-{PLATFORM}-{ARCH}",
    )
    parser.add_argument("--toolchain", type=Path, help="compiler bin directory")
    parser.add_argument("--sdl3-prefix", type=Path, help="SDL3 CMake prefix")
    parser.add_argument("--cmake-root", type=Path, help="CMake install root")
    parser.add_argument(
        "--overlay-toolchain",
        type=Path,
        default=ROOT / "work" / "overlay-toolchain",
        help="staged live-overlay compiler folder (Windows)",
    )
    parser.add_argument("--ninja", type=Path, help="ninja executable")
    parser.add_argument("--recompiler", type=Path)
    parser.add_argument("--zip", action="store_true", help="write a .zip")
    parser.add_argument("--tar", action="store_true", help="write a .tar.gz")
    parser.add_argument(
        "--dir",
        action="store_true",
        help="assemble the folder only; installers are built from it",
    )
    parser.add_argument(
        "--universal",
        action="store_true",
        help="verify the macOS payload is universal2",
    )
    args = parser.parse_args(argv)
    if args.universal and not IS_MACOS:
        raise SystemExit("--universal is only supported for macOS builds")

    if sum((bool(args.zip), bool(args.tar), bool(args.dir))) > 1:
        raise SystemExit("choose only one of --zip, --tar or --dir")
    make_tar = args.tar or (
        not args.zip and not args.dir and not IS_WINDOWS and not IS_MACOS
    )

    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)

    launcher_dir = DIST / "MassAttackLauncher"
    launcher_file = DIST / RUNNER_NAME
    if IS_WINDOWS and launcher_file.is_file():
        # Legacy Nuitka onefile build: keep supporting an existing single exe.
        shutil.copy2(launcher_file, out / launcher_file.name)
    elif (launcher_dir / RUNNER_NAME).is_file():
        # Nuitka standalone on Windows and PyInstaller --onedir on Linux:
        # copy the launcher exe and its runtime files into the release root.
        copy_tree(launcher_dir, out)
    elif launcher_file.is_file():
        # One-file launcher from an older script.
        shutil.copy2(launcher_file, out / launcher_file.name)
    else:
        raise SystemExit(
            f"missing dist/MassAttackLauncher/{RUNNER_NAME} or "
            f"dist/{RUNNER_NAME}; run tools/build_launcher_exe.py first"
        )
    if not (out / "recomplauncher.json").is_file():
        shutil.copy2(ROOT / "recomplauncher.json", out / "recomplauncher.json")
    for name in ("README.md", "LICENSE", "THIRD_PARTY_NOTICES.md"):
        if (ROOT / name).is_file():
            shutil.copy2(ROOT / name, out / name)
    if (ROOT / "licenses").is_dir():
        copy_tree(ROOT / "licenses", out / "licenses")

    if IS_WINDOWS:
        live = args.overlay_toolchain.resolve()
        if (live / "compile_live_shards.py").is_file():
            copy_tree(live, out / "overlay_toolchain")
            print(f"overlay toolchain: {live}")
        else:
            print(
                "overlay toolchain: not staged; runtime-shard compilation "
                "stays disabled"
            )

    copy_tree(ROOT / "docs", out / "docs")
    copy_tree(ROOT / "assets" / "readme", out / "assets" / "readme")
    copy_tree(ROOT / "assets" / "branding", out / "assets" / "branding")
    icon = ROOT / "assets" / "MassAttackLauncher.ico"
    if icon.is_file():
        shutil.copy2(icon, out / "assets" / icon.name)

    copy_tree(ROOT / "third_party" / "ndsrecomp", out / "third_party" / "ndsrecomp")
    copy_tree(ROOT / "third_party" / "recomp-ui", out / "third_party" / "recomp-ui")
    copy_tree(ROOT / "third_party" / "rl_achievements", out / "third_party" / "rl_achievements")
    copy_tree(ROOT / "patches", out / "patches")

    recompiler = find_recompiler(args.recompiler)
    if recompiler:
        tools_dir = out / "tools"
        tools_dir.mkdir(exist_ok=True)
        target = tools_dir / RECOMPILER_NAME
        shutil.copy2(recompiler, target)
        target.chmod(target.stat().st_mode | 0o111)
        print(f"recompiler: {recompiler}")
    else:
        print(f"warning: {RECOMPILER_NAME} not found; build it first")

    if args.toolchain:
        root = args.toolchain.resolve()
        root = root.parent if root.name.lower() == "bin" else root
        if IS_WINDOWS:
            copy_tree(root, out / "toolchain" / "llvm-mingw")
        else:
            copy_tree(root, out / "toolchain" / "llvm")
        print(f"toolchain: {root}")

    if args.sdl3_prefix:
        source = args.sdl3_prefix.resolve()
        copy_tree(source, out / "toolchain" / "SDL3")
        print(f"SDL3: {source}")

    cmake_root = args.cmake_root.resolve() if args.cmake_root else find_cmake()
    if cmake_root and (cmake_root / "bin").is_dir():
        copy_tree(cmake_root, out / "toolchain" / "cmake")
        print(f"CMake: {cmake_root}")

    ninja = find_ninja(args.ninja)
    if ninja and ninja.is_file():
        bin_dir = out / "toolchain" / "bin"
        bin_dir.mkdir(parents=True, exist_ok=True)
        target = bin_dir / ("ninja.exe" if IS_WINDOWS else "ninja")
        shutil.copy2(ninja, target)
        target.chmod(target.stat().st_mode | 0o111)
        print(f"Ninja: {ninja}")

    if (out / "toolchain").is_dir():
        preserved = preserve_toolchain_licenses(out / "toolchain")
        if preserved:
            print(f"toolchain licenses: {preserved} files")

    if IS_WINDOWS:
        trimmed = trim_windows_toolchain(out / "toolchain")
        if trimmed:
            print(f"trimmed: {trimmed / (1024 * 1024):.1f} MB")

    if IS_WINDOWS:
        if not (out / "toolchain" / "llvm-mingw" / "bin").is_dir():
            (out / "toolchain").mkdir(exist_ok=True)
            (out / "toolchain" / "README.txt").write_text(
                "Put your LLVM-MinGW install here as toolchain/llvm-mingw "
                "(with bin/clang++.exe) and the SDL3 development package as "
                "toolchain/SDL3. The launcher builds the game from your ROM at "
                "first start.\n",
                encoding="utf-8",
            )
    else:
        (out / "toolchain").mkdir(exist_ok=True)
        (out / "toolchain" / "README.txt").write_text(
            "This release uses the host C++ compiler (clang++ or g++), CMake "
            "and Ninja to build the game from your ROM on first start. SDL3 is "
            "bundled under toolchain/SDL3. Install Xcode Command Line Tools on "
            "macOS, or clang/g++ and CMake/Ninja on Linux if they are not "
            "already present.\n",
            encoding="utf-8",
        )

    if args.universal:
        verify_universal(out)

    print(f"release: {out}")
    if args.dir:
        return 0
    if make_tar:
        archive = shutil.make_archive(str(out), "gztar", root_dir=out)
        print(f"tar: {archive}")
    else:
        archive = shutil.make_archive(str(out), "zip", root_dir=out)
        print(f"zip: {archive}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
