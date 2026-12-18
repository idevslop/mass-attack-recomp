#!/usr/bin/env python3
"""Build and launch Mass Attack Recomp from the player's own ROM.

Two command-line modes are what ``recomplauncher.json`` calls:

    MassAttackLauncher.exe --prepare --game game.nds --work <data>/build
    MassAttackLauncher.exe --play --work <data>/build --rom game.nds

Run it without arguments for the small desktop window: pick the ROM, build, and
play with the display/stylus settings saved beside the build.

The build path is intentionally the same as the repository tools:
``build_ndsrecomp.py --rom-only`` then ``build_runner.py``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
# A frozen build (PyInstaller or Nuitka) keeps its modules beside the executable
# or in an extraction directory. Keep the install root (and therefore work/,
# saves and launcher-settings.json) next to the executable instead, so those
# survive the process.
_COMPILED = globals().get("__compiled__")
_PYINSTALLER = bool(getattr(sys, "frozen", False))
IS_FROZEN = _PYINSTALLER or _COMPILED is not None


def executable_file() -> Path:
    if _PYINSTALLER:
        return Path(sys.executable).resolve()
    if IS_FROZEN:
        # Nuitka rewrites sys.argv[0] to the launcher executable path.
        return Path(sys.argv[0]).resolve()
    return Path(__file__).resolve()


def _frozen_root() -> Path:
    if _PYINSTALLER:
        return Path(sys.executable).resolve().parent
    # Nuitka standalone reports containing_dir as the parent of the folder that
    # holds the executable (the build's .dist parent), which breaks when the
    # release copies those files into the release root. argv[0] is the actual
    # launcher path for both Nuitka standalone and onefile builds.
    return Path(sys.argv[0]).resolve().parent


ROOT = _frozen_root() if IS_FROZEN else TOOLS.parent
sys.path.insert(0, str(TOOLS))

import build_ndsrecomp  # noqa: E402
import build_runner  # noqa: E402
import mod_loader  # noqa: E402
import play  # noqa: E402
import save_tool  # noqa: E402

IS_WINDOWS = os.name == "nt"
IS_MACOS = sys.platform == "darwin"
RUNNER_NAME = "nds_runner.exe" if IS_WINDOWS else "nds_runner"
RECOMPILER_NAME = "nds_recompile.exe" if IS_WINDOWS else "nds_recompile"

ROM_REGIONS = {
    "TADE": {
        "region": "USA",
        "languages": "En,Fr,Es",
        "sha1": "90052239cb1598da0a44ce70d516fb82bd1a83d5",
    },
}
EUROPE_ROM_MESSAGE = (
    "The Europe version of Kirby Mass Attack (TADP) is not supported: "
    "cutscenes and other content will not run correctly. Please acquire "
    "the USA version (TADE) legally and use that instead."
)
# Codegen version: bump ONLY when the generated banks, the runner, the
# recompiler, or the seed/decoder logic changes. UI-only launcher releases keep
# this value so they do not force a rebuild.
LAUNCHER_VERSION = "0.2.9"
# Files whose contents change the generated code. Frozen builds cover these with
# LAUNCHER_VERSION; source runs hash them directly.
CODEGEN_SOURCE_FILES = (
    "build_ndsrecomp.py",
    "build_runner.py",
    "kirby_runtime_seeds.py",
    "kirby_boot_seeds.py",
    "kirby_overlay_seeds.py",
    "kirby_main_seeds.py",
    "nds_lz.py",
    "nds_image.py",
)
# Fallback for source runs. Packaged builds read launcher-version.txt, which
# build_launcher_exe.py fills from the release tag.
APP_VERSION = "0.2.0"


def default_work() -> Path:
    """Default build folder for a packaged launcher.

    Keep generated build data in the player's profile instead of the install
    directory (which may be read-only, and which players may replace when
    updating). A source checkout keeps using the repository's work folder.
    """
    if IS_FROZEN:
        return Path.home() / "Games" / "Kirby Mass Attack"
    return ROOT / "work" / "launcher"


DEFAULT_WORK = default_work()
DEFAULT_SDL = ROOT / "work" / "toolchains" / "SDL3-devel-3.4.10" / "SDL3-3.4.10"

KEYBOARD_PRESETS = {
    "Default (arrows + Z/X/S/A/Q/W)": "",
    "WASD + J/K/U/I": "26,22,4,7,13,14,24,12,20,8,40,42",
}
PAD_PRESETS = {
    "D-pad + A/B/X/Y (default)": "",
    "Left stick + A/B/X/Y": "102,103,100,101,1,2,3,4,10,11,7,5",
    "Left stick, swap A/B": "102,103,100,101,2,1,3,4,10,11,7,5",
    "Left stick, swap A/B and X/Y": "102,103,100,101,2,1,4,3,10,11,7,5",
    "D-pad, swap A/B": "12,13,14,15,2,1,3,4,10,11,7,5",
    "D-pad, swap A/B and X/Y": "12,13,14,15,2,1,4,3,10,11,7,5",
}


def install_root() -> Path:
    """Release folder, or the repository when running from source."""
    return ROOT


def asset_path(relative: str) -> Path:
    """Locate a bundled asset in source, PyInstaller and Nuitka builds."""
    bases: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        bases.append(Path(meipass))
    module_dir = Path(__file__).resolve().parent
    # Nuitka keeps the source layout (tools/launcher.py) or flattens the module
    # next to the payload, so check both.
    bases += [module_dir, module_dir.parent]
    bases += [ROOT, Path(sys.argv[0]).resolve().parent]
    for base in bases:
        candidate = base / "assets" / relative
        if candidate.exists():
            return candidate
    return bases[0] / "assets" / relative


def app_version() -> str:
    """Version embedded by build_launcher_exe.py, or the source fallback."""
    try:
        value = asset_path("launcher-version.txt").read_text(
            encoding="utf-8"
        ).strip()
    except OSError:
        return APP_VERSION
    if not value:
        return APP_VERSION
    return value[1:] if value.startswith("v") else value


def settings_file() -> Path:
    data = os.environ.get("RECOMPLAUNCHER_DATA")
    if data:
        return Path(data) / "launcher-settings.json"
    return DEFAULT_WORK / "launcher-settings.json"


_LOG_STREAM = None


def set_log(path: Path) -> None:
    global _LOG_STREAM
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        _LOG_STREAM = path.open("a", encoding="utf-8")
    except OSError:
        _LOG_STREAM = None


def emit(message: str) -> None:
    # A windowed launcher has no console; the console builder does.
    if sys.stdout is not None:
        print(message, flush=True)
    if _LOG_STREAM is not None and not isinstance(sys.stdout, Tee):
        _LOG_STREAM.write(message + "\n")
        _LOG_STREAM.flush()


def emit_progress(fraction: float, message: str) -> None:
    """RecompLauncher reads `progress <0-1> <text>` lines as build progress."""
    emit(f"progress {max(0.0, min(1.0, fraction)):.3f} {message}")


def read_game_code(rom: Path) -> str | None:
    """Read the four-byte game code without loading the whole ROM."""
    try:
        with rom.open("rb") as handle:
            header = handle.read(0x10)
    except OSError:
        return None
    if len(header) < 0x10:
        return None
    return header[0x0C:0x10].decode("ascii", "replace")


def validate_rom(rom: Path) -> dict:
    if not rom.is_file():
        raise SystemExit(f"ROM not found: {rom}")
    data = rom.read_bytes()
    if len(data) < 0x200:
        raise SystemExit(f"{rom} is too small to be a Nintendo DS ROM")
    code = data[0x0C:0x10].decode("ascii", "replace")
    sha1 = hashlib.sha1(data).hexdigest()
    if code == "TADP":
        raise SystemExit(f"{rom}: {EUROPE_ROM_MESSAGE}")
    region = ROM_REGIONS.get(code)
    if region is None:
        raise SystemExit(
            f"{rom} is game code {code!r}; this build expects TADE (USA)"
        )
    if sha1 != region["sha1"]:
        emit(
            f"warning: ROM SHA-1 is {sha1}; the verified {region['region']} "
            f"dump is {region['sha1']}. The build will use the file anyway."
        )
    return {
        "game_code": code,
        "region": region["region"],
        "languages": region["languages"],
        "sha1": sha1,
        "path": str(rom.resolve()),
    }


def extract_zip_rom(source: Path, destination: Path) -> Path:
    """Extract the first .nds from a zip into the build folder."""
    try:
        with zipfile.ZipFile(source) as archive:
            names = [
                name
                for name in archive.namelist()
                if name.lower().endswith(".nds") and not name.endswith("/")
            ]
            if not names:
                raise SystemExit(f"{source} does not contain a .nds ROM")
            destination.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(names[0]) as reader, destination.open("wb") as writer:
                shutil.copyfileobj(reader, writer, length=1 << 20)
    except zipfile.BadZipFile:
        raise SystemExit(f"{source} is not a valid zip file")
    return destination


def search_roots() -> list[Path]:
    """Release folder plus, for a checkout, the repository root.

    A locally built ``dist/MassAttackLauncher.exe`` sits one level below the
    checkout, so its compiler/SDL/recompiler live in ``../work`` and
    ``../dist/*/toolchain`` rather than beside the exe. A packaged release has
    no such parent and simply searches its own folder.
    """
    roots: list[Path] = []
    install = install_root()
    roots.append(install)
    exe_dir = ROOT
    parent = exe_dir.parent
    if (parent / "third_party" / "ndsrecomp").is_dir() or (
        parent / "tools" / "build_runner.py"
    ).is_file():
        roots.append(parent)
    unique: list[Path] = []
    for root in roots:
        resolved = root.resolve()
        if resolved not in unique:
            unique.append(resolved)
    return unique


def _expanded_candidates(
    roots: list[Path], patterns: tuple[str, ...]
) -> list[Path]:
    candidates: list[Path] = []
    for root in roots:
        for pattern in patterns:
            candidates.extend(sorted(root.glob(pattern)))
    return candidates


def find_install_path(relative: str) -> Path | None:
    """Find a release payload (framework, UI, bios) in any search root."""
    for root in search_roots():
        candidate = root / relative
        if candidate.exists():
            return candidate.resolve()
    return None


def license_notice_files() -> list[Path]:
    """Return the bundled third-party notices for the About/Licenses view."""
    for root in search_roots():
        notice = root / "THIRD_PARTY_NOTICES.md"
        if not notice.is_file():
            continue
        files = [notice]
        licenses = root / "licenses"
        if licenses.is_dir():
            files.extend(
                sorted(path for path in licenses.iterdir() if path.is_file())
            )
        return files
    return []


def _last_build_paths(roots: list[Path], key: str) -> list[Path]:
    """Use the last successful build's recorded compiler/SDL when available."""
    paths: list[Path] = []
    for root in roots:
        for relative in (
            "work/ndsrecomp/build-info.json",
            "work/launcher/build-info.json",
        ):
            info = root / relative
            if not info.is_file():
                continue
            try:
                value = json.loads(info.read_text(encoding="utf-8")).get(key)
            except Exception:
                continue
            if value:
                path = Path(value)
                if not path.is_absolute():
                    path = root / path
                paths.append(path)
    return paths


def find_toolchain(explicit: Path | None) -> Path:
    candidates: list[Path] = []
    if explicit:
        candidates.append(explicit)
    roots = search_roots()
    # A packaged release's own compiler is always preferred over a stale path
    # recorded by an older build; the recorded path is the first fallback.
    candidates += [
        roots[0] / "toolchain" / "llvm-mingw" / "bin",
        roots[0] / "toolchain" / "bin",
    ]
    candidates += _last_build_paths(roots, "toolchain")
    if IS_WINDOWS:
        for root in roots:
            candidates += [
                root / "toolchain" / "llvm-mingw" / "bin",
                root / "toolchain" / "bin",
                root / "work" / "toolchain" / "llvm-mingw" / "bin",
                root / "work" / "toolchain" / "bin",
            ]
        candidates += _expanded_candidates(
            roots,
            (
                "work/toolchains/llvm-mingw*/bin",
                "work/toolchains/*llvm*/bin",
                "dist/*/toolchain/llvm-mingw/bin",
            ),
        )
        env = os.environ.get("LLVM_MINGW_BIN")
        if env:
            candidates.append(Path(env))
        local = os.environ.get("LOCALAPPDATA")
        candidates += [
            Path("C:/llvm-mingw/bin"),
            Path("C:/Program Files/llvm-mingw/bin"),
            Path("C:/Program Files/LLVM/bin"),
            Path("C:/msys64/mingw64/bin"),
        ]
        if local:
            candidates.append(Path(local) / "Programs" / "llvm-mingw" / "bin")
    else:
        for root in roots:
            candidates += [
                root / "toolchain" / "bin",
                root / "toolchain" / "llvm" / "bin",
            ]
        candidates += [
            Path("/usr/bin"),
            Path("/usr/local/bin"),
            Path("/opt/homebrew/bin"),
        ]
    found = (
        shutil.which("clang++.exe")
        or shutil.which("clang++")
        or shutil.which("g++")
    )
    if found:
        candidates.append(Path(found).parent)
    for candidate in candidates:
        for compiler in ("clang++", "clang++.exe", "g++"):
            if (candidate / compiler).is_file():
                return candidate.resolve()
    if IS_WINDOWS:
        packaged = install_root() / "toolchain" / "llvm-mingw" / "bin"
        raise SystemExit(
            "LLVM-MinGW was not found. Put its bin folder at "
            f"{packaged}, put it on PATH, or pass --toolchain. "
            "Searched the launcher folder, the checkout's work/toolchains "
            "and dist/*/toolchain, PATH, and common install folders."
        )
    raise SystemExit(
        "A C++ compiler was not found. Install clang++ or g++, or pass "
        "--toolchain with the directory containing it."
    )


def find_sdl_prefix(explicit: Path | None) -> Path:
    candidates: list[Path] = []
    if explicit:
        candidates.append(explicit)
    roots = search_roots()
    candidates += [
        roots[0] / "toolchain" / "SDL3",
        roots[0] / "SDL3",
    ]
    candidates += _last_build_paths(roots, "sdl3_prefix")
    for root in roots:
        candidates += [
            root / "toolchain" / "SDL3",
            root / "SDL3",
            root
            / "work"
            / "toolchains"
            / "SDL3-devel-3.4.10"
            / "SDL3-3.4.10",
        ]
    candidates += _expanded_candidates(
        roots,
        (
            "work/toolchains/SDL3*/SDL3*",
            "work/toolchains/sdl3*/SDL3*",
            "toolchain/SDL3*",
            "dist/*/toolchain/SDL3",
        ),
    )
    candidates.append(DEFAULT_SDL)
    for candidate in candidates:
        if not candidate.exists():
            continue
        if (
            any(candidate.rglob("SDL3Config.cmake"))
            or any(candidate.rglob("SDL3.dll"))
            or any(candidate.rglob("libSDL3.so*"))
            or any(candidate.rglob("libSDL3*.dylib"))
        ):
            return candidate.resolve()
    raise SystemExit(
        "SDL3 development files were not found. Put them under "
        f"{install_root() / 'toolchain' / 'SDL3'}, put them in the checkout's "
        "work/toolchains, or pass --sdl3-prefix."
    )


def find_recompiler(explicit: Path | None, work: Path) -> Path | None:
    candidates: list[Path] = []
    if explicit:
        candidates.append(explicit)
    roots = search_roots()
    for root in roots:
        candidates += [
            root / "tools" / RECOMPILER_NAME,
            root / "work" / "ndsrecomp" / "build" / "Release" / RECOMPILER_NAME,
            root
            / "work"
            / "ndsrecomp"
            / "build"
            / "RelWithDebInfo"
            / RECOMPILER_NAME,
            root / "work" / "ndsrecomp" / "build" / RECOMPILER_NAME,
        ]
    candidates += [
        work / "build" / "Release" / RECOMPILER_NAME,
        work / "build" / "RelWithDebInfo" / RECOMPILER_NAME,
        work / "build" / RECOMPILER_NAME,
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    return None


def launcher_identity() -> str:
    """Fingerprint the launcher so a new release rebuilds the game."""
    paths: list[Path] = []
    if IS_FROZEN:
        paths.append(executable_file())
    else:
        paths.append(Path(__file__))
        paths += [
            TOOLS / "build_ndsrecomp.py",
            TOOLS / "build_runner.py",
            TOOLS / "kirby_runtime_seeds.py",
            TOOLS / "play.py",
            TOOLS / "save_tool.py",
            TOOLS / "subprocess_util.py",
        ]
    digest = hashlib.sha1()
    for path in paths:
        if path.is_file():
            digest.update(path.read_bytes())
    return digest.hexdigest()


def _hash_tree(digest, directory: Path, label: str) -> None:
    """Fold every file under ``directory`` into ``digest`` in sorted order."""
    if not directory.is_dir():
        return
    for path in sorted(directory.rglob("*")):
        if not path.is_file():
            continue
        digest.update(label.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.relative_to(directory).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")


def codegen_identity() -> str:
    """Fingerprint the inputs that change the generated code or runner.

    Deliberately excludes the launcher executable and UI modules: a UI-only
    release must not force a rebuild. Frozen builds cover the Python codegen
    modules with LAUNCHER_VERSION; source runs hash them directly. The
    recompiler binary is not hashed because builds need not be bit-identical;
    bump LAUNCHER_VERSION when the recompiler/framework changes.

    The runner patches (for example the in-game Saves menu) are hashed in
    every mode. They are copied into the runner sources by build_runner.py, so
    a patch-only change must still invalidate an existing build instead of
    silently keeping the old runner.
    """
    digest = hashlib.sha1()
    digest.update(LAUNCHER_VERSION.encode("utf-8"))
    if not IS_FROZEN:
        for name in CODEGEN_SOURCE_FILES:
            path = TOOLS / name
            if path.is_file():
                digest.update(path.read_bytes())
    else:
        # The packaged tools directory mirrors the code that was compiled into
        # the launcher; hash the runner builder so its changes invalidate a
        # build even when LAUNCHER_VERSION is unchanged.
        for name in ("build_runner.py", "build_ndsrecomp.py"):
            path = ROOT / "tools" / name
            if path.is_file():
                digest.update(path.read_bytes())
    # Patches are applied to the runner sources at build time. Hash both the
    # runner patches and the UI card patch.
    _hash_tree(digest, ROOT / "patches" / "ndsrecomp", "patches/ndsrecomp")
    _hash_tree(digest, ROOT / "patches" / "recomp-ui", "patches/recomp-ui")
    version = ROOT / "third_party" / "ndsrecomp" / "VERSION"
    if version.is_file():
        digest.update(version.read_bytes())
    return digest.hexdigest()


def build_state_path(work: Path) -> Path:
    return work / "build-state.json"


def load_build_state(work: Path) -> dict | None:
    path = build_state_path(work)
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def built_runner(work: Path) -> Path:
    return work / "runner" / RUNNER_NAME


def overlay_toolchain_source() -> Path | None:
    """Locate the staged live-overlay compiler beside the release or checkout."""
    candidates: list[Path | None] = [find_install_path("overlay_toolchain")]
    for root in search_roots():
        candidates += [
            root / "work" / "overlay-toolchain",
            root / "work" / "overlay-toolchain-ci",
        ]
    for candidate in candidates:
        if candidate and (candidate / "compile_live_shards.py").is_file():
            return candidate
    return None


def stage_overlay_toolchain(work: Path) -> None:
    """Copy the live-overlay compiler next to the runner, if available.

    The runner looks for `overlay_toolchain/` beside `nds_runner.exe`. The
    release ships it at the install root; a source checkout stages it under
    `work/overlay-toolchain`. It is skipped on macOS, where TCC is not bundled.
    """
    if IS_MACOS:
        return
    source = overlay_toolchain_source()
    if source is None:
        return
    destination = work / "runner" / "overlay_toolchain"
    if destination.resolve() == source.resolve():
        return
    source_version = source / "VERSION.json"
    destination_version = destination / "VERSION.json"
    if (
        destination_version.is_file()
        and source_version.is_file()
        and destination_version.read_bytes() == source_version.read_bytes()
    ):
        return
    if destination.exists():
        shutil.rmtree(destination, ignore_errors=True)
    shutil.copytree(source, destination)
    emit(f"live-overlay toolchain: {destination}")


def has_build(work: Path) -> bool:
    """Whether `work` holds the launcher's expected built runner."""
    return (work / "manifest.json").is_file() and built_runner(work).is_file()


def build_is_current(state: dict | None, rom_sha1: str | None, work: Path) -> bool:
    if not state:
        return False
    if state.get("version") != LAUNCHER_VERSION:
        return False
    if state.get("codegen_sha1") != codegen_identity():
        return False
    if rom_sha1 and state.get("rom_sha1") != rom_sha1:
        return False
    if not (work / "manifest.json").is_file():
        return False
    if not (work / "input.nds").is_file():
        return False
    return (work / "runner" / RUNNER_NAME).is_file()


def build_needs_rebuild(work: Path) -> bool:
    """True when an existing build used different codegen inputs."""
    if not has_build(work):
        return False
    return not build_is_current(load_build_state(work), None, work)


def resolve_mods_dir(args: argparse.Namespace, work: Path) -> Path:
    """Return the mods folder, tolerating callers that never set ``mods``."""
    return (getattr(args, "mods", None) or (work.parent / "mods")).resolve()


def prepare(args: argparse.Namespace) -> int:
    work = (args.work or DEFAULT_WORK).resolve()
    work.mkdir(parents=True, exist_ok=True)
    base_rom = work / "input-base.nds"
    copied_rom = work / "input.nds"
    state = load_build_state(work)
    source = (args.game or args.rom)
    if source is not None:
        source = source.resolve()

    if source is not None and source.suffix.lower() == ".zip":
        emit_progress(0.01, "Extracting the ROM from the zip")
        source = extract_zip_rom(source, base_rom)
    if source is not None:
        if source.resolve() != base_rom.resolve():
            emit_progress(0.03, "Keeping a clean copy of the ROM")
            shutil.copy2(source, base_rom)
        source = base_rom
    elif not base_rom.is_file():
        if copied_rom.is_file():
            # Older builds kept only the build copy; treat it as the clean one.
            shutil.copy2(copied_rom, base_rom)
        else:
            raise SystemExit(
                "--prepare needs --game <rom> for the first build"
            )

    # The clean copy is always the input; mods are layered onto the build copy
    # so re-running prepare never applies a patch twice.
    validate_rom(base_rom)
    mods_dir = resolve_mods_dir(args, work)
    mod_loader.ensure_mods_folder(mods_dir)
    emit_progress(0.04, "Applying mods")
    mod_result = mod_loader.apply_mods(base_rom, copied_rom, mods_dir)
    if mod_result.applied:
        emit("mods: " + ", ".join(mod_result.applied))
    elif mod_result.patches:
        emit("mods: " + ", ".join(mod_result.patches))
    info = validate_rom(copied_rom)
    rom_sha1 = info["sha1"]

    if not getattr(args, "force", False) and build_is_current(
        state, rom_sha1, work
    ):
        emit("build is current")
        emit("progress 1 Already built")
        return 0

    source = copied_rom
    root = install_root()
    # A packaged release keeps its compiler and build tools beside the exe.
    # Put them on PATH before looking for clang++/cmake/ninja. A locally built
    # dist exe also looks at the checkout's packaged toolchains.
    bundled: list[Path] = []
    for candidate_root in search_roots():
        bundled += [
            candidate_root / "toolchain" / "cmake" / "bin",
            candidate_root / "toolchain" / "bin",
            candidate_root / "toolchain" / "llvm-mingw" / "bin",
        ]
    bundled += _expanded_candidates(
        search_roots(),
        (
            "dist/*/toolchain/cmake/bin",
            "dist/*/toolchain/bin",
            "dist/*/toolchain/llvm-mingw/bin",
        ),
    )
    paths = [str(path) for path in bundled if path.is_dir()]
    if paths:
        os.environ["PATH"] = os.pathsep.join(paths + [os.environ.get("PATH", "")])
    toolchain = find_toolchain(args.toolchain)
    sdl = find_sdl_prefix(args.sdl3_prefix)
    recompiler = find_recompiler(args.recompiler, work)

    emit(f"ROM: {source}")
    emit(f"game: {info['game_code']} ({info['region']}) / {info['sha1']}")
    emit(f"work: {work}")
    emit(f"toolchain: {toolchain}")
    emit(f"SDL3: {sdl}")
    emit_progress(
        0.02, f"ROM checked: {info['game_code']} ({info['region']})"
    )

    bios_dir = find_install_path("bios") or (root / "bios")
    generate = [
        str(source),
        "--rom-only",
        "--work",
        str(work),
        "--bios-dir",
        str(bios_dir),
        # Bank generation is independent per overlay; the tool's conservative
        # default is 4 workers, which leaves desktop CPUs idle on first build.
        "--bank-jobs",
        str(max(1, min(8, args.jobs))),
    ]
    if args.overlays:
        generate.append("--overlays")
    if args.no_coverage:
        generate.append("--no-coverage")
    # Captured pages are diagnostic-only now: the hot runtime code is
    # materialized from the ROM (boot block + compressed overlays), and the
    # remaining captured pages are one-shot data. Never compile them into a
    # player's fresh build.
    generate.append("--no-captured-banks")
    if recompiler is not None:
        generate += ["--recompiler", str(recompiler)]
    framework = find_install_path("third_party/ndsrecomp")
    ui = find_install_path("third_party/recomp-ui")
    if framework is None:
        raise SystemExit(
            "release folder is incomplete: missing third_party/ndsrecomp. "
            "Run tools/package_release.py, or use the source checkout."
        )
    if ui is None:
        raise SystemExit(
            "release folder is incomplete: missing third_party/recomp-ui. "
            "Run tools/package_release.py, or use the source checkout."
        )
    generate += ["--framework", str(framework)]
    emit("generating banks")
    emit_progress(0.10, "Generating recompiled banks")
    if args.dry_run:
        emit("would run build_ndsrecomp: " + " ".join(generate))
    else:
        # A build that is cut short must never look finished.
        build_state_path(work).unlink(missing_ok=True)
        try:
            build_ndsrecomp.main(generate)
        except SystemExit as error:
            code = system_exit_code(error)
            if code is not None:
                return code

    emit("building runner")
    emit_progress(0.55, "Building the native runner")
    runner = [
        "--work",
        str(work),
        "--toolchain",
        str(toolchain),
        "--sdl3-prefix",
        str(sdl),
        "--jobs",
        str(args.jobs),
    ]
    if args.dry_run:
        emit("would run build_runner: " + " ".join(runner))
        return 0
    runner += ["--framework", str(framework)]
    runner += ["--ui", str(ui)]
    try:
        build_runner.main(runner)
    except SystemExit as error:
        code = system_exit_code(error)
        if code is not None:
            return code

    stage_overlay_toolchain(work)

    build_state_path(work).write_text(
        json.dumps(
            {
                "version": LAUNCHER_VERSION,
                "codegen_sha1": codegen_identity(),
                "launcher_sha1": launcher_identity(),
                "game_code": info["game_code"],
                "region": info["region"],
                "rom_sha1": info["sha1"],
                "mods": mod_result.applied,
                "mod_patches": mod_result.patches,
                "toolchain": str(toolchain),
                "sdl3": str(sdl),
                "built_utc": datetime.now(timezone.utc).isoformat(
                    timespec="seconds"
                ),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    emit("build complete")
    emit("progress 1 Build complete")
    return 0


def play_game(args: argparse.Namespace, extra: list[str]) -> int:
    work = (args.work or DEFAULT_WORK).resolve()
    manifest_path = work / "manifest.json"
    if not manifest_path.is_file():
        raise SystemExit(f"{manifest_path} is missing; run --prepare first")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    copied = work / "input.nds"
    if copied.is_file():
        # The build copy is the one that may carry enabled mod patches; always
        # play the ROM the current build was actually made from.
        rom = copied
    else:
        rom = args.rom or args.game
        if rom is not None and rom.suffix.lower() == ".zip":
            rom = copied
        if rom is None:
            rom = Path(manifest["rom"]["path"])
    save = args.save_path or (work / "state" / "kirby.sav")
    runtime_settings = ["--runtime-settings-path", str(settings_file().resolve())]
    if any(part == "--runtime-settings-path" for part in extra):
        runtime_settings = []
    # The in-game Saves page persists the session policy in the launcher
    # settings; turn it back into runner flags for this launch.
    savestate_policy = [
        flag
        for flag in play.savestate_policy_flags(settings_file())
        if flag not in extra
    ]
    stage_overlay_toolchain(work)
    live_args: list[str] = []
    live_toolchain = work / "runner" / "overlay_toolchain"
    if (
        not IS_MACOS
        and os.environ.get("KMA_LIVE_OVERLAY", "1") != "0"
        and (live_toolchain / "compile_live_shards.py").is_file()
    ):
        # The ITCM IRQ handler and shared-base pages are written at runtime;
        # the bundled TCC tier compiles them once into the player's cache.
        live_args = [
            "--live-overlay-enable",
            "--live-overlay-auto",
            "--live-overlay-cache",
            str(work / "live-overlay"),
            "--live-overlay-activation-delay-ms",
            "30000",
            "--live-overlay-auto-delay-ms",
            "30000",
        ]
    command = [
        "--work",
        str(work),
        "--rom",
        str(rom),
        "--freebios",
        "--save-path",
        str(save),
        "--",
    ] + runtime_settings + savestate_policy + live_args + extra
    if args.dry_run:
        command.insert(command.index("--"), "--dry-run")
    return play.main(command)


class Tee:
    def __init__(self, callback):
        self.callback = callback

    def write(self, text: str) -> int:
        if text:
            self.callback(text)
        return len(text)

    def flush(self) -> None:
        pass


def ensure_output_streams() -> None:
    """Make print() safe in the Windows windowed build.

    A GUI-subsystem executable has no console. If RecompLauncher supplied
    pipes, keep them so ``--prepare`` progress still streams; otherwise
    discard output and rely on launcher.log.
    """
    for name in ("stdout", "stderr"):
        stream = getattr(sys, name)
        if stream is not None:
            try:
                os.fstat(stream.fileno())
                continue
            except (OSError, ValueError, AttributeError):
                pass
        setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))


def gui() -> int:
    """Open the themed desktop launcher."""
    import launcher_ui

    return launcher_ui.run()


def normalize_argv(argv: list[str]) -> list[str]:
    """Drop LaunchServices process-serial arguments from a macOS app launch."""
    return [argument for argument in argv if not argument.startswith("-psn_")]


def system_exit_code(error: SystemExit) -> int | None:
    """Convert a SystemExit payload without assuming it is an integer."""
    if error.code is None or error.code == 0:
        return None
    if isinstance(error.code, int):
        return error.code
    emit(str(error.code))
    return 1


def main(argv: list[str] | None = None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    argv = normalize_argv(argv)
    ensure_output_streams()
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--prepare", action="store_true", help="build from the ROM")
    mode.add_argument("--play", action="store_true", help="launch the built game")
    parser.add_argument("--game", type=Path, help="the player's .nds ROM")
    parser.add_argument("--rom", type=Path, help="alias for --game")
    parser.add_argument("--work", type=Path, help="build directory")
    parser.add_argument(
        "--mods",
        type=Path,
        help="mods folder (default: the data folder's mods)",
    )
    parser.add_argument("--toolchain", type=Path, help="LLVM-MinGW bin directory")
    parser.add_argument("--sdl3-prefix", type=Path, help="SDL3 CMake prefix")
    parser.add_argument("--recompiler", type=Path, help="prebuilt nds_recompile")
    parser.add_argument("--jobs", type=int, default=max(1, os.cpu_count() or 2))
    parser.add_argument(
        "--no-overlays", action="store_false", dest="overlays", help="skip overlay banks"
    )
    parser.add_argument("--no-coverage", action="store_true")
    parser.add_argument("--save-path", type=Path)
    parser.add_argument(
        "--force", action="store_true", help="rebuild even when the build is current"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="print the build/launch commands only"
    )
    parser.add_argument(
        "--check-tk",
        action="store_true",
        help="verify Tkinter is available (packaging diagnostic)",
    )
    parser.add_argument(
        "extra",
        nargs=argparse.REMAINDER,
        help="runner arguments after -- (display, stylus, bindings)",
    )
    args, unknown = parser.parse_known_args(argv)

    if args.check_tk:
        try:
            import tkinter
        except Exception as error:
            print(
                f"tkinter unavailable: {type(error).__name__}: {error}",
                file=sys.stderr,
            )
            return 1
        print(f"tkinter {tkinter.TkVersion}")
        return 0

    log_base = (
        Path(os.environ["RECOMPLAUNCHER_DATA"])
        if os.environ.get("RECOMPLAUNCHER_DATA")
        else (args.work or DEFAULT_WORK)
    )
    set_log(log_base / "logs" / "launcher.log")

    try:
        if args.prepare:
            if unknown:
                parser.error("unrecognized arguments: " + " ".join(unknown))
            return prepare(args)
        if args.play:
            extra = list(args.extra)
            if extra and extra[0] == "--":
                extra = extra[1:]
            # RecompLauncher appends the chosen settings to start.args; accept
            # those runner options without requiring a literal "--".
            extra = list(unknown) + extra
            return play_game(args, extra)
        if unknown:
            parser.error("unrecognized arguments: " + " ".join(unknown))
        return gui()
    except SystemExit:
        raise
    except Exception as error:
        emit(f"error: {type(error).__name__}: {error}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
