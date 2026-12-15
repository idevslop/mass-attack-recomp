#!/usr/bin/env python3
"""Package the Android APK's corresponding source snapshot.

The APK contains a GPL-3.0-or-later runner, a PolyForm recompiler and an LGPL
TinyCC. GPL/LGPL compliance needs the exact source and build scripts that
produced the binary, not just a link to a moving branch. This tool writes a
deterministic-enough source archive containing:

- the Android Java/JNI/ROM-extractor/APK build scripts;
- the ndsrecomp work tree used for libmain.so and libnds_recompile.so;
- the recomp-ui and rl_achievements sources the runner build may reference;
- the TinyCC source used for libtcc.so;
- the project notices, license texts and ndsrecomp patches.

It deliberately excludes SDK/NDK/platform-tools downloads, build directories,
binaries, ROMs, saves, extracted images, generated banks and signing keys.
SDL3 is zlib-licensed and is not bundled; the archive README names the exact
upstream release.
"""

from __future__ import annotations

import argparse
import io
import re
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ANDROID = ROOT / "work" / "android"
FRAMEWORK = ROOT / "work" / "decov5" / "framework"
DEFAULT_VERSION = "0.2.0"

INCLUDE_FILES = (
    ROOT / "LICENSE",
    ROOT / "THIRD_PARTY_NOTICES.md",
    ROOT / "README.md",
    ROOT / "docs" / "BUILDING.md",
    ROOT / "docs" / "verification.md",
    ROOT / "docs" / "qbe-on-device.md",
    ROOT / "docs" / "android-logs.md",
    ROOT / "docs" / "android-performance.md",
    ROOT / "docs" / "android-source.md",
    ANDROID / "build_apk.py",
    ANDROID / "build_jni.cpp",
    ANDROID / "build_libbuild.ps1",
    ANDROID / "build_qbe_libs.ps1",
    ANDROID / "build_tcc.ps1",
    ANDROID / "differential.py",
    ANDROID / "rom_extract.cpp",
    ANDROID / "clang-ondevice" / "clang_driver.cpp",
    ANDROID / "clang-ondevice" / "pgo_flush.c",
    ANDROID / "clang-ondevice" / "build_driver.sh",
    ANDROID / "clang-ondevice" / "win_bank_build.py",
    ANDROID / "pgo" / "kma.profdata.gz",
)
INCLUDE_TREES = (
    (ANDROID / "java", "work/android/java"),
    (ANDROID / "tcc-src" / "tinycc-mob", "work/android/tcc-src/tinycc-mob"),
    (ANDROID / "tools" / "ucpp", "work/android/tools/ucpp"),
    (ANDROID / "tools" / "cproc", "work/android/tools/cproc"),
    (ANDROID / "tools" / "qbe13", "work/android/tools/qbe13"),
    (ANDROID / "tcc-include", "work/android/tcc-include"),
    (FRAMEWORK / "ndsrecomp", "work/decov5/framework/ndsrecomp"),
    (FRAMEWORK / "recomp-ui", "work/decov5/framework/recomp-ui"),
    (FRAMEWORK / "rl_achievements", "work/decov5/framework/rl_achievements"),
    (ROOT / "licenses", "licenses"),
    (ROOT / "patches" / "ndsrecomp", "patches/ndsrecomp"),
)

EXCLUDE = re.compile(
    r"(^|/)("
    r"\.git|__pycache__|\.venv|build|out|dist|generated|perf-results|"
    r"logs|state|probe-live|live-overlay|firmware_banks|[Tt]est_data"
    r")(/|$)"
    r"|\.(pyc|pyo|nds|srl|sav|dsi|cia|3ds|cci|cxi|app|bin|rom|apk|so|exe|"
    r"dll|dylib|a|o|obj|lib|pdb|ilk|log|ndshp|jsonl|keystore)$"
    r"|(^|/)release-signing\.properties$",
    re.IGNORECASE,
)

README = """# Mass Attack Recomp {version} -- Android corresponding source

This archive is the source snapshot for the Android APK
`MassAttackRecomp-{version}-Android-arm64.apk`. It is provided to satisfy the
GPL-3.0-or-later and LGPL-2.1-or-later source obligations for the binaries in
that APK.

## What is included

- `work/android/java/`: Android UI and activities.
- `work/android/build_jni.cpp`, `rom_extract.cpp`, `build_apk.py`: the
  on-device recompiler/TCC build service, ROM extractor and APK assembler.
  `build_libbuild.ps1` links the service, extractor and QBE objects into
  `libbuild.so`.
- `work/android/tcc-src/tinycc-mob/`: TinyCC source used by `libtcc.so`.
- `work/android/tools/ucpp/`, `cproc/`, `qbe13/`: the preprocessor, C front
  end and ARM64 code generator linked into `libbuild.so` for the on-device
  QBE build pipeline.
- `work/android/clang-ondevice/clang_driver.cpp`: the `dlopen`ed clang
  frontend used for the hot banks, `pgo_flush.c` (profile flushing for the
  training run), `build_driver.sh` (driver build against the pinned Termux
  clang/libLLVM) and `win_bank_build.py` (host reproduction of the on-device
  `-cc1` invocation).
- `work/android/pgo/kma.profdata.gz`: the sparse clang PGO hotness map
  (generated function names, CFG hashes and counters; no ROM bytes) that the
  APK applies to the hot banks.
- `work/decov5/framework/ndsrecomp/`: the runner and recompiler source used
  for `libmain.so` and `libnds_recompile.so`, including its licenses and
  third-party attribution.
- `work/decov5/framework/recomp-ui/` and `rl_achievements/`: the UI and
  achievements sources referenced by the runner build.
- `licenses/`, `THIRD_PARTY_NOTICES.md`, `LICENSE`, and
  `patches/ndsrecomp/`.
- `docs/verification.md`, `docs/qbe-on-device.md`, and the Android build,
  log-export and performance notes describing how the APK was produced and
  verified.

## What is not included

- SDL3. The APK uses SDL3 3.4.10 (zlib license); fetch that exact upstream
  release separately.
- The Android SDK, NDK r28c, CMake, Ninja and the host JDK. Use the same
  toolchain versions named in the release build notes.
- ROMs, saves, BIOS/firmware dumps, extracted images, generated banks, the
  release keystore and the APK's signing password.
- Prebuilt `.so`/`.apk` files and build directories, including the Termux
  clang/libLLVM/libc++ libraries the app downloads at runtime. Those packages
  are pinned by version and SHA-256 in `ToolchainInstaller.java`; the driver
  source and its build script are included.
- The prebuilt clang driver `.so` is generated by `build_driver.sh`; the APK
  ships the result, not the binary, in this source archive.

## Build outline

1. Extract this archive into the project root so the `work/` paths line up.
2. Install JDK 11+, Android SDK platform 35, build-tools 35.0.0 and NDK r28c.
3. Fetch SDL3 3.4.10 and build the arm64 `libSDL3.so`, or point
   `build_apk.py`'s `SDL_LIB` at it.
4. Build the Android runner module from `work/decov5/framework/ndsrecomp`
   with the NDK and the release renderer flags:
   `-DNDS_ENABLE_COMPUTE_RENDERER=ON -DNDS_ACCELERATED_RENDERER=COMPUTE
   -DNDS_USE_GLES=ON`. The APK build expects the resulting `libmain.so`,
   which links `libGLESv3.so` and `libEGL.so`.
5. Build `/libbuild.so`, `libnds_recompile.so` and `libtcc.so` with the NDK.
6. Run `python work/android/build_apk.py --ui --runner-lib <libmain.so>`
   to assemble an unsigned/debug-signed APK. The release APK was signed with
   the project's private release key, which is intentionally not included.

The exact ROM-independent config metadata the app copies into its private files
directory is generated from the user's ROM on-device; it is not part of this
source archive.
"""


def archive_name(path: Path) -> str:
    return path.as_posix()


def should_include(path: Path, base: Path) -> bool:
    try:
        relative = path.relative_to(base)
    except ValueError:
        relative = path
    name = archive_name(relative)
    return not EXCLUDE.search(name)


def add_file(tar: tarfile.TarFile, path: Path, arcname: str) -> None:
    info = tar.gettarinfo(str(path), arcname=arcname)
    info.uid = 0
    info.gid = 0
    info.uname = "root"
    info.gname = "root"
    info.mode = 0o644
    with path.open("rb") as handle:
        tar.addfile(info, handle)


def add_text(tar: tarfile.TarFile, name: str, text: str) -> None:
    data = text.encode("utf-8")
    info = tarfile.TarInfo(name)
    info.size = len(data)
    info.mode = 0o644
    info.uid = 0
    info.gid = 0
    info.uname = "root"
    info.gname = "root"
    tar.addfile(info, io.BytesIO(data))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", default=DEFAULT_VERSION)
    parser.add_argument("--out", type=Path)
    parser.add_argument(
        "--include-sdl3",
        action="store_true",
        help="also include the SDL3 source tree (large)",
    )
    args = parser.parse_args(argv)

    out = args.out or (
        ROOT / "dist"
        / f"MassAttackRecomp-{args.version}-Android-source.tar.gz"
    )
    out = out.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)

    trees = list(INCLUDE_TREES)
    if args.include_sdl3:
        trees.append((
            ANDROID / "sdl3-src" / "SDL3-3.4.10",
            "work/android/sdl3-src/SDL3-3.4.10",
        ))

    count = 0
    with tarfile.open(out, "w:gz", compresslevel=9) as tar:
        add_text(tar, "README-ANDROID-SOURCE.md",
                 README.format(version=args.version))
        for path in INCLUDE_FILES:
            if path.is_file():
                add_file(tar, path, path.relative_to(ROOT).as_posix())
                count += 1
        for source, prefix in trees:
            if not source.is_dir():
                print(f"warning: missing source tree {source}", file=sys.stderr)
                continue
            for path in sorted(source.rglob("*")):
                if not path.is_file():
                    continue
                if not should_include(path, source):
                    continue
                add_file(tar, path, f"{prefix}/{path.relative_to(source).as_posix()}")
                count += 1
    size = out.stat().st_size
    print(f"Android source archive: {out} ({count} files, "
          f"{size / (1024 * 1024):.1f} MiB)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
