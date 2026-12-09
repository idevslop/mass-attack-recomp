#!/usr/bin/env python3
"""Build the current release and installer on this host.

Run this on macOS or Linux (Windows also works when Inno Setup and LLVM-MinGW
are available):

    python tools/build_local_release.py

It builds the recompiler, SDL3, launcher and release folder, builds the native
installer, and copies the installer to ``~/Downloads``.
"""

from __future__ import annotations

import argparse
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
DIST = ROOT / "dist"


def host_kind() -> tuple[str, str]:
    if sys.platform == "darwin":
        return "macos", "macOS"
    if sys.platform.startswith("linux"):
        return "linux", "Linux"
    if os.name == "nt":
        return "windows", "Windows"
    raise SystemExit(f"unsupported host platform: {sys.platform}")


def host_arch() -> str:
    machine = platform.machine().lower()
    if machine in ("amd64", "x86_64"):
        return "x64"
    if machine in ("arm64", "aarch64"):
        return "arm64"
    return machine or "x64"


def git_version() -> str:
    try:
        value = subprocess.check_output(
            ["git", "describe", "--tags", "--abbrev=0"],
            cwd=ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        return value or "0.0.0"
    except (OSError, subprocess.CalledProcessError):
        return "0.0.0"


def run(command: list[str], env: dict[str, str], dry_run: bool) -> None:
    print("+", " ".join(command), flush=True)
    if dry_run:
        return
    subprocess.run(command, cwd=ROOT, env=env, check=True)


def find_sdl_prefix() -> Path | None:
    tools = str(TOOLS)
    if tools not in sys.path:
        sys.path.insert(0, tools)
    import fetch_sdl3

    root = ROOT / "work" / "toolchains"
    if not root.is_dir():
        return None
    for entry in sorted(root.iterdir()):
        if entry.is_dir():
            prefix = fetch_sdl3.find_prefix(entry)
            if prefix is not None:
                return prefix
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", help="release tag; defaults to the latest git tag")
    parser.add_argument("--jobs", type=int, default=max(1, os.cpu_count() or 2))
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--no-downloads",
        action="store_true",
        help="leave the installer in dist/ instead of copying it to Downloads",
    )
    args = parser.parse_args(argv)

    kind, label = host_kind()
    arch = host_arch()
    release_arch = "universal" if kind == "macos" else arch
    version = args.version or git_version()
    python = sys.executable

    if kind == "macos":
        try:
            slices = set(
                subprocess.check_output(
                    ["lipo", "-archs", str(Path(python).resolve())],
                    text=True,
                ).split()
            )
        except (OSError, subprocess.CalledProcessError):
            slices = set()
        if not {"x86_64", "arm64"}.issubset(slices):
            raise SystemExit(
                "macOS release builds are universal2 now. Use the python.org "
                "macOS universal2 installer for the active Python, or run "
                "tools/build_runner.py for a host-only development build."
            )

    env = os.environ.copy()
    # Make pip-installed cmake/ninja and the active venv visible to the child
    # build tools. On Windows the pip console scripts live in Scripts/.
    bin_dirs = [Path(python).parent]
    if os.name == "nt":
        bin_dirs.append(Path(python).parent / "Scripts")
    env["PATH"] = os.pathsep.join(str(directory) for directory in bin_dirs) + os.pathsep + env.get("PATH", "")

    print(f"host: {label} {arch}")
    print(f"release: {label} {release_arch}")
    print(f"version: {version}")

    run(
        [
            python,
            "tools/build_ndsrecomp.py",
            "--recompiler-only",
            "--work",
            "work/ndsrecomp",
            "--jobs",
            str(args.jobs),
        ]
        + (["--universal"] if kind == "macos" else []),
        env,
        args.dry_run,
    )

    if kind == "windows":
        run(
            [
                python,
                "tools/fetch_toolchain.py",
                "--out",
                "work/toolchain/llvm-mingw",
            ],
            env,
            args.dry_run,
        )

    run(
        [python, "tools/fetch_sdl3.py"]
        + (["--universal"] if kind == "macos" else []),
        env,
        args.dry_run,
    )
    prefix = find_sdl_prefix() if not args.dry_run else Path("work/toolchains/SDL3-3.4.10")
    if prefix is None:
        raise SystemExit("SDL3 was built but its CMake prefix was not found")
    print(f"SDL3: {prefix}")

    run(
        [python, "tools/build_launcher_exe.py", "--version", version]
        + (["--universal"] if kind == "macos" else []),
        env,
        args.dry_run,
    )
    if kind == "windows":
        run([python, "tools/build_overlay_toolchain.py"], env, args.dry_run)

    release = DIST / f"MassAttackRecomp-{version}-{label}-{release_arch}"
    package = [
        python,
        "tools/package_release.py",
        "--out",
        str(release),
        "--sdl3-prefix",
        str(prefix),
        "--dir",
    ]
    if kind == "windows":
        package += ["--toolchain", "work/toolchain/llvm-mingw/bin"]
    if kind == "macos":
        package += ["--universal"]
    run(package, env, args.dry_run)

    if args.dry_run:
        print(
            f"+ build_installer --kind {kind} --release {release} "
            f"--arch {release_arch}"
        )
        return 0

    tools = str(TOOLS)
    if tools not in sys.path:
        sys.path.insert(0, tools)
    import build_installer

    installer_version = build_installer.release_version(version)
    if kind == "windows":
        installer = build_installer.build_windows(
            release, DIST, installer_version, arch
        )
    elif kind == "linux":
        installer = build_installer.build_linux(release, DIST, installer_version, arch)
    else:
        installer = build_installer.build_macos(
            release, DIST, installer_version, release_arch
        )
    print(f"installer: {installer}")

    if not args.no_downloads:
        downloads = Path.home() / "Downloads"
        downloads.mkdir(parents=True, exist_ok=True)
        target = downloads / installer.name
        shutil.copy2(installer, target)
        print(f"copied: {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
