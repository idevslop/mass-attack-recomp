#!/usr/bin/env python3
"""Launch the generated Kirby runner with SDL3 presentation.

Run tools/build_ndsrecomp.py and tools/build_runner.py first. The ROM path is
read from the generated manifest, so no game data is stored in this script.

Usage:
    python tools/play.py
    python tools/play.py --freebios
    python tools/play.py --rom "Kirby Mass Attack.nds"
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from subprocess_util import no_window
from runtime_paths import data_root

ROOT = data_root()
DEFAULT_WORK = ROOT / "work" / "ndsrecomp"
DEFAULT_SDL = (
    ROOT / "work" / "toolchains" / "SDL3-devel-3.4.10" / "SDL3-3.4.10"
)
IS_WINDOWS = os.name == "nt"
IS_MACOS = sys.platform == "darwin"
RUNNER_NAME = "nds_runner.exe" if IS_WINDOWS else "nds_runner"


def savestate_policy_flags(path: Path) -> list[str]:
    """Start flags for the session savestate policy saved by the in-game menu.

    The Esc menu writes `autosave` / `autoload` into launcher-settings.json;
    the runner only knows the flags, so turn them back into arguments here.
    """
    try:
        settings = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []

    def enabled(key: str) -> bool:
        value = settings.get(key)
        if isinstance(value, bool):
            return value
        return isinstance(value, str) and value.strip().lower() in {
            "on",
            "true",
            "1",
        }

    flags: list[str] = []
    if enabled("autosave"):
        flags.append("--autosave-on-exit")
    if enabled("autoload"):
        flags.append("--autoload-on-start")
    return flags


def find_toolchain(explicit: Path | None) -> Path | None:
    if explicit:
        return explicit
    on_path = shutil.which("clang++.exe") or shutil.which("clang++") or shutil.which("g++")
    if on_path:
        return Path(on_path).parent
    return None


def find_sdl_bin(prefix: Path | None) -> Path | None:
    if not prefix:
        return None
    if IS_WINDOWS:
        candidates = list(prefix.rglob("SDL3.dll"))
        for dll in candidates:
            if "x86_64-w64-mingw32" in dll.parts:
                return dll.parent
        return candidates[0].parent if candidates else None
    pattern = "libSDL3*.dylib" if IS_MACOS else "libSDL3.so*"
    candidates = list(prefix.rglob(pattern))
    return candidates[0].parent if candidates else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=DEFAULT_WORK)
    parser.add_argument("--rom", type=Path)
    parser.add_argument("--bios", type=Path, default=ROOT / "bios")
    parser.add_argument(
        "--firmware",
        type=Path,
        default=ROOT / "bios" / "firmware-MACg.bin",
        help="firmware image for the firmware boot path",
    )
    parser.add_argument(
        "--freebios",
        action="store_true",
        help="use FreeBIOS + generated firmware and direct boot",
    )
    parser.add_argument("--toolchain", type=Path, help="LLVM-MinGW bin directory")
    parser.add_argument(
        "--sdl3-prefix",
        type=Path,
        default=None,
        help="SDL3 CMake prefix (read from build-info.json by default)",
    )
    parser.add_argument("--no-save", action="store_true", help="do not persist a save file")
    parser.add_argument("--save", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument(
        "--save-path",
        type=Path,
        help="save file path (default: <work>/state/kirby.sav)",
    )
    parser.add_argument("--dry-run", action="store_true", help="print the command only")
    parser.add_argument(
        "extra",
        nargs=argparse.REMAINDER,
        help="extra runner arguments after --",
    )
    args = parser.parse_args(argv)

    work = args.work.resolve()
    manifest_path = work / "manifest.json"
    if not manifest_path.is_file():
        raise SystemExit(f"{manifest_path} is missing; run tools/build_ndsrecomp.py")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    build_info_path = work / "build-info.json"
    build_info = (
        json.loads(build_info_path.read_text(encoding="utf-8"))
        if build_info_path.is_file()
        else {}
    )
    runner = work / "runner" / RUNNER_NAME
    if not runner.is_file():
        alt = work / "runner" / ("nds_runner" if IS_WINDOWS else "nds_runner.exe")
        if alt.is_file():
            runner = alt
        else:
            raise SystemExit(f"{runner} is missing; run tools/build_runner.py")
    rom = args.rom.resolve() if args.rom else Path(manifest["rom"].get("path", ""))
    if not rom.is_file():
        raise SystemExit(f"ROM not found: {rom} (pass --rom)")
    bios = args.bios.resolve()
    use_freebios = args.freebios or bool(manifest.get("rom_only"))
    if use_freebios:
        # The FreeBIOS path ignores the dump directory, but the runner still
        # writes generated-identity.bin there. Keep it in the build's state
        # folder so a release does not need a writable bios/ folder.
        bios = (work / "state").resolve()
        bios.mkdir(parents=True, exist_ok=True)
    else:
        for name in ("biosnds9.rom", "biosnds7.rom"):
            if not (bios / name).is_file():
                raise SystemExit(
                    f"missing BIOS: {bios / name} "
                    "(use a ROM-only build or pass --freebios)"
                )

    command = [
        str(runner),
        str(bios),
        "1000000000",
        "--rom",
        str(rom),
        "--config",
        str(work / "game.toml"),
        "--interactive",
    ]
    if use_freebios:
        command += ["--freebios", "--generated-firmware", "--boot", "direct"]
    else:
        firmware = args.firmware.resolve()
        if not firmware.is_file():
            raise SystemExit(
                f"missing firmware: {firmware} (or pass --freebios)"
            )
        command += ["--boot", "firmware", "--firmware-path", str(firmware)]

    if not args.no_save:
        save_path = args.save_path
        if save_path is None:
            state = work / "state"
            state.mkdir(parents=True, exist_ok=True)
            save_path = state / "kirby.sav"
        save_path = save_path.resolve()
        save_path.parent.mkdir(parents=True, exist_ok=True)
        command += ["--save-path", str(save_path)]
    else:
        command.append("--no-save")

    extra = list(args.extra)
    if extra and extra[0] == "--":
        extra = extra[1:]
    policy = [
        flag
        for flag in savestate_policy_flags(work / "launcher-settings.json")
        if flag not in extra
    ]
    command += policy + extra

    env = os.environ.copy()
    toolchain = args.toolchain
    if toolchain is None and build_info.get("toolchain"):
        toolchain = Path(build_info["toolchain"])
    sdl_prefix = args.sdl3_prefix
    if sdl_prefix is None and build_info.get("sdl3_prefix"):
        sdl_prefix = Path(build_info["sdl3_prefix"])
    if sdl_prefix is None:
        sdl_prefix = DEFAULT_SDL
    toolchain = find_toolchain(toolchain)
    sdl_bin = find_sdl_bin(sdl_prefix)
    paths = [str(path) for path in (sdl_bin, toolchain) if path]
    if paths:
        if IS_WINDOWS:
            env["PATH"] = os.pathsep.join(paths + [env.get("PATH", "")])
        else:
            key = "DYLD_LIBRARY_PATH" if IS_MACOS else "LD_LIBRARY_PATH"
            env[key] = os.pathsep.join(
                [str(runner.parent)] + paths + [env.get(key, "")]
            )

    if IS_WINDOWS:
        missing = [
            name
            for name in ("SDL3.dll", "libc++.dll", "libunwind.dll")
            if not (runner.parent / name).is_file()
        ]
        if missing:
            print(
                "warning: runner runtime files are missing: "
                + ", ".join(missing)
                + "\n         rebuild with tools/build_runner.py"
            )

    print("launching", runner)
    print("ROM:", rom)
    print("boot:", "FreeBIOS + generated firmware" if use_freebios else "retail firmware")
    print("controls: arrows, Z=A, X=B, S=X, A=Y, Q=L, W=R, Enter=Start")
    print("bottom-screen mouse = touch, Esc = settings")
    if args.dry_run:
        print("command:", " ".join(f'"{part}"' if " " in part else part for part in command))
        return 0
    # The runner writes every diagnostic to stderr (fps and frame split,
    # governor, savestate, dispatch misses, device model). An exported report
    # that only captures this script's stdout therefore contains the five
    # lines above and nothing usable. Merge the streams, and keep a durable
    # copy of the combined log next to the build.
    log_path = work / "play-last.log"
    print("log:", log_path, flush=True)
    # Runner output carries UTF-8 (arrows, box drawing) that a Windows console
    # code page cannot encode; never let a diagnostic character kill the run.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    sys.stdout.flush()
    with open(log_path, "w", encoding="utf-8", errors="replace") as log_file:
        proc = subprocess.Popen(
            command,
            cwd=work,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            **no_window(),
        )
        assert proc.stdout is not None
        for line in proc.stdout:
            sys.stdout.write(line)
            sys.stdout.flush()
            log_file.write(line)
            log_file.flush()
        result = proc.wait()
    if result != 0:
        unsigned = result & 0xFFFFFFFF
        print(f"runner exited with {result} (0x{unsigned:08X})")
        if IS_WINDOWS and unsigned == 0xC0000135:
            print(
                "Windows reported a missing DLL. Run tools/build_runner.py "
                "again so the MinGW runtime and SDL3 DLLs are copied next to nds_runner.exe."
            )
    print("log saved to", log_path)
    return result


if __name__ == "__main__":
    raise SystemExit(main())
