#!/usr/bin/env python3
"""Build the desktop runner headlessly for CI without a cartridge ROM.

The normal launcher generates banks from the player's ROM on first run. CI has
no ROM, so this script substitutes zero-length BIOS/freebios dispatch tables and
builds the real runner sources, including the compute renderer when SDL3 is
available. It catches CMake, patch, shader and link regressions without
requiring or shipping any game data.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import build_runner as br  # noqa: E402

STUB_BANKS = (
    "arm9_bios",
    "arm7_bios",
    "freebios_arm9",
    "freebios_arm7",
)


def write_stub_banks(target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    for name in STUB_BANKS:
        (target / f"{name}.c").write_text(
            '#include "runtime_arm.h"\n', encoding="ascii")
        (target / f"{name}_dispatch.c").write_text(
            '#include "runtime_arm.h"\n'
            f"const NdsDispatchEntry g_dispatch_{name}[] = "
            "{{0, 0, 0, 0}};\n"
            f"const unsigned g_dispatch_{name}_len = 0;\n",
            encoding="ascii",
        )


def apply_patches(framework: Path, ui: Path) -> None:
    br.apply_runner_patch(framework)
    br.apply_dispatch_cache_patch(framework)
    br.apply_bank_compile_patch(framework)
    br.apply_live_overlay_patch(framework)
    br.apply_fullscreen_target_patch(framework)
    br.apply_runtime_menu_patch(framework, ui)
    br.apply_window_branding_patch(framework)
    br.apply_window_scale_patch(framework)
    br.apply_letterbox_patch(framework)
    br.apply_achievements_patch(framework)
    br.apply_worker_priority_patch(framework)
    br.apply_compute_shader_patch(framework)
    br.apply_side_by_side_patch(framework)

    # A stale patch anchor must fail the CI build rather than silently
    # shipping a featureless runner.
    checks = (
        (framework / "runner" / "src" / "frontend.h", "SideBySide"),
        (framework / "runner" / "src" / "frontend.cpp", "side_by_side"),
        (framework / "runner" / "src" / "gpu3d.cpp",
         "SDL_SetCurrentThreadPriority"),
        (framework / "runner" / "vendor" / "melonds"
         / "GPU3D_Compute_shaders.h", "return uint(z0);"),
    )
    for path, needle in checks:
        if needle not in path.read_text(encoding="utf-8", errors="replace"):
            raise SystemExit(f"desktop patch missing {needle!r} in {path}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path,
                        default=ROOT / "work" / "ci-runner")
    parser.add_argument("--toolchain", type=Path)
    parser.add_argument("--sdl3-prefix", type=Path)
    parser.add_argument("--renderer", choices=("software", "compute"),
                        default="compute")
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args(argv)

    work = args.work.resolve()
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    framework = br.stage_source(
        (ROOT / "third_party" / "ndsrecomp").resolve(),
        work / "framework" / "ndsrecomp")
    ui = br.stage_source(
        (ROOT / "third_party" / "recomp-ui").resolve(),
        work / "framework" / "recomp-ui")
    apply_patches(framework, ui)

    bank_dir = work / "generated" / "banks"
    write_stub_banks(bank_dir)

    toolchain = br.find_toolchain(args.toolchain)
    br.check_toolchain(toolchain)
    clang, clangxx = br.compiler_paths(toolchain)
    build_dir = work / "runner"
    configure = [
        "cmake",
        "-S", str(framework / "runner"),
        "-B", str(build_dir),
        "-G", "Ninja",
        "-DCMAKE_BUILD_TYPE=Release",
        f"-DCMAKE_C_COMPILER={clang.as_posix()}",
        f"-DCMAKE_CXX_COMPILER={clangxx.as_posix()}",
        "-DNDS_BOOTSTRAP_FIRMWARE=ON",
        f"-DNDS_ENABLE_COMPUTE_RENDERER={'ON' if args.renderer == 'compute' else 'OFF'}",
        f"-DNDS_GENERATED_DIR={bank_dir.as_posix()}",
        f"-DNDS_RECOMP_UI_ROOT={ui.as_posix()}",
        f"-DNDSRECOMP_COMPILE_JOBS={max(1, args.jobs)}",
    ]
    if args.sdl3_prefix is not None:
        prefix = args.sdl3_prefix.resolve()
        config_dir = br.sdl3_config_dir(prefix)
        configure += ["-DNDS_SDL_BACKEND=SDL3"]
        if config_dir is not None:
            configure.append(f"-DSDL3_DIR={config_dir.as_posix()}")
        elif args.renderer == "compute":
            raise SystemExit(
                f"SDL3Config.cmake not found under {prefix}")
        else:
            configure.append(f"-DCMAKE_PREFIX_PATH={prefix.as_posix()}")
    else:
        configure.append("-DNDS_SDL_BACKEND=NONE")
        if args.renderer == "compute":
            raise SystemExit("--renderer compute requires --sdl3-prefix")

    subprocess.run(configure, check=True)
    subprocess.run(
        ["cmake", "--build", str(build_dir), "--target", "nds_runner",
         "--parallel", str(args.jobs)],
        check=True,
    )
    print(f"headless runner built: {build_dir / 'nds_runner'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
