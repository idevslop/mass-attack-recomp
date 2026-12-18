# Building Mass Attack Recomp

This document is for contributors and users building from source. If you just
want to play, run an installer from the releases page; see the main [README](../README.md).

## Requirements

- Python 3.12.
- CMake 3.24+ and Ninja.
- A C++ compiler:
  - **Windows:** [LLVM-MinGW](https://github.com/mstorsjo/llvm-mingw/releases)
    targeting `x86_64-w64-windows-gnu`, with its `bin` directory on `PATH`.
    MSVC is not supported by the runner.
  - **Linux:** `clang++` or `g++`, plus the X11/Wayland/ALSA development
    packages used by SDL3.
  - **macOS:** Xcode Command Line Tools (`clang++`), CMake and Ninja.
- Git, with the pinned submodules checked out.

## Clone

```sh
git clone --recurse-submodules https://github.com/idevslop/mass-attack-recomp.git
cd mass-attack-recomp
git submodule update --init --recursive
```

## Python environment

```sh
python -m venv .venv
# Windows
.venv\Scripts\python -m pip install -r requirements-dev.txt
# Linux / macOS
.venv/bin/python -m pip install -r requirements-dev.txt
```

## Desktop launcher (recommended)

```sh
python tools/launcher.py
```

Pick the ROM, press **Build**, then **Play**. The launcher detects LLVM-MinGW,
SDL3 and the recompiler from the release folder, the checkout's
`work/toolchains` and `dist/*/toolchain` folders, the last successful
`build-info.json`, `PATH`, and common install locations. The desktop UI has no
compiler or SDL path fields.

The command-line modes are what a launcher calls:

```sh
python tools/launcher.py --prepare --game "Kirby Mass Attack.nds"
python tools/launcher.py --play -- --screen-layout separate --window-scale 2
```

## Manual ROM-only build

This is the path used by the release launcher. It needs only the game ROM:
FreeBIOS replaces the BIOS linker images and a generated firmware is used.

```sh
python tools/build_ndsrecomp.py "Kirby Mass Attack.nds" --rom-only ^
  --work work/ndsrecomp-rom
python tools/build_runner.py --work work/ndsrecomp-rom ^
  --toolchain "C:/path/to/llvm-mingw/bin" ^
  --sdl3-prefix work/toolchains/SDL3-devel-3.4.10/SDL3-3.4.10
python tools/play.py --work work/ndsrecomp-rom
```

`--rom-only` fills the runner's two BIOS linker slots from the bundled
BSD-licensed FreeBIOS images. The manifest marks the build as ROM-only, so
`play.py` selects FreeBIOS + generated firmware automatically.

Add `--overlays` to emit all 51 overlay banks. This takes a few minutes and
produces a larger build.

## Retail BIOS/firmware build (optional)

The default path uses your own ARM9/ARM7 BIOS dumps and a firmware image:

```sh
python tools/build_ndsrecomp.py "Kirby Mass Attack.nds"
```

Input identities:

| Input | SHA-1 |
|---|---|
| Kirby Mass Attack (USA, `TADE`) | `90052239cb1598da0a44ce70d516fb82bd1a83d5` |
| ARM9 BIOS | `bfaac75f101c135e32e2aaf541de6b1be4c8c62d` |
| ARM7 BIOS | `24f67bdea115a2c847c8813a262502ee1607b7df` |
| Firmware | `ae22de59fbf3f35ccfbeacaeba6fa87ac5e7b14b` |

Put the BIOS and firmware files under `bios/`; that directory is ignored by
Git. The verified firmware path expects the exact image above. A local `MACg`
firmware can be used with `--firmware-path` for development, but it is not
hash-verified.

Verify local inputs with:

```sh
python tools/verify_inputs.py --dir bios
```

## Coverage-guided banks (optional, diagnostic)

**Status: diagnostic only.** The launcher passes `--no-captured-banks`; the ARM9
boot block and compressed overlays 27/28 are materialized from the player's ROM,
and the remaining captured pages are one-shot data. See
[coverage-audit.md](coverage-audit.md). The commands below are for development.

The runner writes a Tier-3 coverage manifest under `work/ndsrecomp/state/`
when a play session exits cleanly. Ingest it and rebuild to compile code that
was actually interpreted:

```sh
python tools/ingest_coverage.py --work work/ndsrecomp --rebuild
```

To inspect the ingest report first:

```sh
python tools/ingest_coverage.py --work work/ndsrecomp
python tools/build_ndsrecomp.py "Kirby Mass Attack.nds" --overlays
python tools/build_runner.py --toolchain "C:/path/to/llvm-mingw/bin" ^
  --sdl3-prefix work/toolchains/SDL3-devel-3.4.10/SDL3-3.4.10
```

`build_ndsrecomp.py` reads `<work>/coverage-ingest` automatically:

- **Runtime aliases.** The cartridge header names an ARM7 load address, but the
  game relocates the sound CPU into WRAM. A bank is emitted at each observed
  runtime base, so the audio engine can run natively.
- **Interpreted spans.** The hottest span starts (default 2000 per bank) are
  added as seeds. `--span-seed-limit 0` uses every span and produces a much
  larger build.
- **Captured runtime pages.** The main ARM9 image is patched in place before
  some code runs, so a bank compiled from cartridge bytes fails its live-byte
  guard there. Captured pages are compiled as content-validated banks; the
  dispatcher picks the bank that matches live memory.
- **Overlay generations.** Captured page SHA-1s are matched against each
  overlay's bytes before seeds are applied.

Pass `--no-coverage` to ignore the ingest output, `--no-captured-banks` to skip
runtime-patched pages, or `--no-captured-overlays` for a smaller build.

## SDL3 runner

```sh
python tools/fetch_sdl3.py
python tools/build_runner.py --toolchain "C:/path/to/llvm-mingw/bin" ^
  --sdl3-prefix work/toolchains/SDL3-devel-3.4.10/SDL3-3.4.10
python tools/play.py
```

`build_runner.py` defaults to `--renderer auto`: the compute renderer is
enabled on Windows and Linux and software 3D is kept on macOS, whose OpenGL
implementation is below 4.3. Pass `--renderer software` to force software or
`--renderer compute` to require the accelerated path. The selected renderer is
recorded in `work/ndsrecomp/build-info.json`.

The runner accepts `--screen-layout side_by_side` for a single-window
side-by-side layout; stacked and separate two-window layouts remain available.

`--jobs` sizes both Ninja and ndsrecomp's compiler pool, including the
generated banks. The framework's upstream default caps generated compiles at
four processes, which can leave most of a desktop CPU idle on a first build.
The desktop launcher also generates independent banks with up to eight workers.

`play.py` reads the ROM path and bank layout from the generated manifest. It
saves to `work/ndsrecomp/state/kirby.sav` by default; add `--no-save` for a
clean run. Use `--freebios` for the FreeBIOS + generated-firmware direct-boot
path.

`work/<name>/runner` is a disposable build directory. `build_runner.py`
recreates it on every run, which also avoids stale CMake/Ninja or compiler
paths after the toolchain moves. If you invoke CMake directly and see a cached
`ninja.exe` path that no longer exists, delete that directory and rerun
`build_runner.py`.

`build_runner.py` copies `SDL3.dll`, `libc++.dll` and `libunwind.dll` next to
the runner and records the toolchain/SDL paths in
`work/ndsrecomp/build-info.json`, which `play.py` uses automatically. If the
window never opens, rerun `build_runner.py`; `play.py` reports `0xC0000135`
for a missing DLL.

## Packaging

Build the launcher:

```sh
python -m pip install -r requirements-launcher.txt
python tools/build_launcher_exe.py
```

The desktop launcher is a Tk application, so the build Python must be able to
`import tkinter`:

- macOS (Homebrew): `brew install python-tk@3.12` (match the build Python).
- Debian/Ubuntu: `sudo apt-get install python3-tk`.
- Windows: use a python.org Python with the Tcl/Tk option.

`tools/build_launcher_exe.py` fails before packaging when Tk is missing and
runs the frozen launcher's `--check-tk` self-test before reporting success.

On Windows this produces a Nuitka standalone folder at
`dist/MassAttackLauncher/` containing `MassAttackLauncher.exe` and its
Python/Tk runtime DLLs. It deliberately does not use a Nuitka onefile
self-extracting executable, which Windows Defender's ML heuristic flags as
`Trojan:Win32/Wacatac.B!ml`. `tools/package_release.py` copies the launcher
folder's contents into the release root. Linux builds
`dist/MassAttackLauncher/MassAttackLauncher` with PyInstaller (folder plus
`_internal/`); macOS builds the onefile `dist/MassAttackLauncher`. One program
does both sides: `--prepare` prints `progress ...` lines for launchers, and the
no-argument desktop window never shows a console (the GUI-subsystem launcher
keeps inherited stdout pipes).

Windows needs a C compiler for Nuitka; the Visual Studio Build Tools from
`windows-latest`, or a local VS 2022 install, are detected automatically.

Build the release folder, then turn it into a single-file installer. The same
step also writes the portable archive RecompLauncher uses for one-click setup
(Windows `.zip`, Linux `.tar.gz`, macOS `.zip`, with `recomplauncher.json` at
the top).

Windows (needs Inno Setup 6, or `INNO_SETUP_ISCC` pointing at `ISCC.exe`):

```sh
python tools/fetch_toolchain.py
python tools/build_overlay_toolchain.py
python tools/package_release.py ^
  --toolchain "work/toolchain/llvm-mingw/bin" ^
  --sdl3-prefix "work/toolchains/SDL3-devel-3.4.10/SDL3-3.4.10" ^
  --dir
python tools/build_installer.py --kind windows ^
  --release "dist/MassAttackRecomp-Windows-x64" ^
  --version v0.0.17 --arch x64
```

Linux (the `.run` installer is a self-extracting shell archive):

```sh
python tools/fetch_sdl3.py
python tools/package_release.py --sdl3-prefix work/toolchains/SDL3-3.4.10 --dir
python tools/build_installer.py --kind linux \
  --release "dist/MassAttackRecomp-Linux-x64" --version v0.0.11 --arch x64
```

macOS (needs `pkgbuild`, which ships with the Xcode command line tools, and a
universal2 Python for the launcher):

```sh
python tools/build_ndsrecomp.py --recompiler-only --universal
python tools/fetch_sdl3.py --universal
python tools/build_launcher_exe.py --version v0.0.11 --universal
python tools/package_release.py --sdl3-prefix work/toolchains/SDL3-3.4.10 \
  --out "dist/MassAttackRecomp-macOS-universal" --universal --dir
python tools/build_installer.py --kind macos \
  --release "dist/MassAttackRecomp-macOS-universal" --version v0.0.11 \
  --arch universal
```

The Python packaging step requires the python.org universal2 Python; a
Homebrew arm64-only or Intel-only Python can build the runner but cannot
produce the single universal2 launcher.

The installers are unsigned. Windows installs per-user under
`%LOCALAPPDATA%\Programs\Mass Attack Recomp`; Linux installs under
`~/.local/share/kirby-mass-attack-recomp`; macOS installs a `.app` bundle into
`/Applications`. On a non-macOS host, `--kind macos` writes a self-extracting
`.command` installer instead of a `.pkg`, because `pkgbuild` is macOS-only.

Tagged releases (`v*`) use `.github/workflows/release.yml`. It builds the Linux
`.run`, one universal2 macOS `.pkg` and Windows `.exe` installers and attaches
them to the GitHub release. Public repositories use the free standard runners.

### One-command local build

On the target OS (macOS, Linux or Windows), from the repo root:

```sh
sh scripts/build-installer.sh
```

macOS can double-click `BUILD-INSTALLER.command` instead, or run:

```sh
./BUILD-INSTALLER.command
```

The wrapper creates a virtual environment, installs the Python dependencies and
runs `tools/build_local_release.py`. It builds the recompiler, SDL3, launcher and
release folder, builds the native installer, and copies it to `~/Downloads`.
macOS needs the Xcode Command Line Tools; Linux needs the SDL3/X11/Wayland/ALSA
development packages; Windows needs Inno Setup and the LLVM-MinGW fetch. Use
`--version vX.Y.Z` to name the release and `--dry-run` to print the steps first.

## Release checklist

- **Commit and push the submodules before tagging.** The GitHub release
  workflow checks out the pinned `third_party/ndsrecomp` and
  `third_party/recomp-ui` commits, and `.gitmodules` sets `ignore = dirty`.
  Local framework changes left in those working trees (check
  `git -C third_party/ndsrecomp status --porcelain` and the same for
  `recomp-ui`) do not reach CI and make the local artifacts irreproducible.
  Commit them upstream, then commit the updated gitlinks here.
- Bump `LAUNCHER_VERSION` in `tools/launcher.py` **only** when the generated
  banks, the runner, the recompiler, or the seed/decoder logic changes. UI-only
  releases keep the value so players are not forced to rebuild. Current codegen
  version: `0.2.9`.
- On Windows, run `python tools/build_overlay_toolchain.py` before
  `tools/package_release.py`. The installer ships `overlay_toolchain/`; the
  launcher stages it beside the runner and passes `--live-overlay-*`. Linux and
  macOS skip it (TCC is not bundled).
- Rebuild `libbuild.so` with `powershell -File work/android/build_libbuild.ps1`
  after changing `build_jni.cpp`, then rebuild the Android runner module with
  `cmake --build work/android/runner-gles-build --target nds_runner`, and
  produce the release-signed APK with
  `python work/android/build_apk.py --ui --release --runner-lib work/android/runner-module-build/libmain.so`
  and the corresponding source archive with
  `python tools/package_android_source.py --version <version>`. Verify both
  with `aapt dump badging`, `apksigner verify --print-certs` and the archive
  contents check in `tests/test_package_android_source.py`.
- Update the README and version notes. Every release notes starts with the
  installer table from
  `python tools/release_notes.py --version vX.Y.Z --prepend-to <notes>`; it
  links each platform installer and notes that the `.zip`/`.tar.gz` assets are
  the RecompLauncher portable builds. The release workflow prepends the same
  table automatically.
- Tag `vX.Y.Z` and push; `.github/workflows/release.yml` builds the Windows,
  Linux and macOS installers plus the portable RecompLauncher archives and
  attaches them to the release.

## Verification

The headless smoke test drives the title → file select → Story Mode → Green
Grounds path, checks framebuffer transitions, exercises the star input,
confirms the SPU produces non-silent samples, and fails if interpreted ARM9
work regresses above a small ceiling:

```sh
python tools/smoke_test.py --toolchain "C:/path/to/llvm-mingw/bin"
```

Screenshots and a JSON result (including the live `tier3_entries9` count) are
written under `work/smoke/`.

## How it works

<p align="center">
  <img src="../assets/readme/pipeline.svg" alt="Native build and runtime pipeline" width="100%">
</p>

1. `tools/build_ndsrecomp.py` extracts ARM9/ARM7 and optional overlays, writes
   ndsrecomp TOML configs with image hashes and boot-trace seeds, builds
   `nds_recompile`, and emits C banks.
2. `tools/build_runner.py` builds the pinned ndsrecomp runner with the generated
   title banks, BIOS/FreeBIOS banks and the ROM SHA-1 gate.
3. The runner boots the cartridge through the firmware path. Recompiled banks
   execute the game; unbanked code falls back to the Tier-3 interpreter.
4. `tools/play.py` sets up the SDL3 runtime DLLs and opens the interactive
   window.

`progress.json` and `assets/readme/progress.svg` are maintainer milestone
tracking. They are not part of the player-facing README.

## Tools

| Tool | Purpose |
|---|---|
| `tools/inspect_nds.py` | Header, overlay and filesystem metadata |
| `tools/verify_inputs.py` | BIOS/firmware hash checks |
| `tools/boot_trace.py` | Static ARM9/ARM7 and overlay-init tracer |
| `tools/build_ndsrecomp.py` | Config generation, bank emission and recompiler build |
| `tools/kirby_runtime_seeds.py` | Bundled ARM7 runtime-alias seeds for first-run builds |
| `tools/ingest_coverage.py` | Ingest runner coverage manifests into build seeds |
| `tools/build_runner.py` | ndsrecomp runner build (headless or SDL3) |
| `tools/launcher.py` | Desktop launcher, ROM build and play modes |
| `tools/launcher_ui.py` | Themed Tkinter window for the desktop launcher |
| `tools/launcher_bindings.py` | NDS binding parsing, names and key mapping |
| `tools/launcher_remap.py` | Keyboard and XInput capture dialog |
| `tools/launcher_motion.py` | Shared animation timer and canvas widgets for the launcher (`KMA_REDUCED_MOTION=1` disables motion) |
| `tools/launcher_update.py` | GitHub release check and OS-aware installer download |
| `tools/launcher_update_ui.py` | Bottom-right update toast for the launcher |
| `tools/render_installer_art.py` | Renders the themed Inno Setup wizard artwork |
| `tools/subprocess_util.py` | Keeps helper processes off the desktop console |
| `tools/build_launcher_exe.py` | Packages `MassAttackLauncher` (Nuitka standalone on Windows, PyInstaller elsewhere) |
| `tools/build_overlay_toolchain.py` | Stages portable Python + TCC + recompiler for runtime shards (Windows) |
| `tools/build_installer.py` | Builds the Windows `.exe`, Linux `.run` and macOS `.pkg` installers plus the portable RecompLauncher archives |
| `tools/release_notes.py` | Builds the installer download table for release notes |
| `tools/make_rla_list.py` | Builds the Recomp Achievements events list from the Checklist |
| `tools/build_local_release.py` | One-command current-host release + installer build |
| `tools/package_release.py` | Portable release folder with toolchain and sources |
| `tools/fetch_toolchain.py` | Pinned LLVM-MinGW download for release packaging |
| `tools/save_tool.py` | Inspect, export, import and back up the 256 KiB save |
| `tools/fetch_sdl3.py` | Pinned SDL3 package download/build helper |
| `tools/play.py` | Interactive SDL3 launcher |
| `tools/smoke_test.py` | Headless end-to-end screen/input/audio smoke test |
| `tools/nds_image.py` | Shared ROM/FAT/FNT/overlay reader |
| `tools/render_charts.py` | Renders the internal milestone and pipeline SVGs |
| `tools/render_logo.py` | Renders the white ball mark, icons and hero (build-time only; ships static PNG/ICO) |

## Project layout

```text
.
├── assets/branding/      project mark, app icon sizes and README tile
├── assets/readme/        README hero, rule and screenshots
├── bios/                 local BIOS/firmware inputs (README only is tracked)
├── docs/                 plan, boot trace, bring-up and build notes
├── patches/ndsrecomp/    local build patches (menu, theme, window branding)
├── runtime/              native ROM model, memory bus, load plan, backend notes
├── tests/                native and Python tests
├── third_party/          pinned ndsrecomp and recomp-ui submodules
├── tools/                ROM, trace, bank, runner, chart and launcher tools
├── CMakeLists.txt        native core build
├── progress.json         internal milestone data
├── README.md
└── .github/workflows/    build and test matrix
```

## Further reading

- [Verification and acceptance gates](verification.md)
- [Bring-up notes](bringup.md)
- [Boot trace](boot-trace.md)
- [Plan](plan.md)
