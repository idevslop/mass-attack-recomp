#!/usr/bin/env python3
"""Configure and build the ndsrecomp runner for the generated Kirby banks.

The runner is a separate upstream CMake project. On Windows the verified
toolchain is LLVM-MinGW (Clang targeting x86_64-w64-windows-gnu); MSVC is not
supported by the runner sources. This script builds the headless runner by
default, which is enough to bring up the boot path and inspect the debug server.

Prerequisites:
    python tools/build_ndsrecomp.py <rom>      # generated banks + manifest
    git submodule update --init --recursive    # ndsrecomp + recomp-ui
    LLVM-MinGW bin directory on PATH, or --toolchain <dir>

Usage:
    python tools/build_runner.py --work work/ndsrecomp
    python tools/build_runner.py --work work/ndsrecomp --toolchain "C:/llvm-mingw/bin"
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from subprocess_util import no_window
from runtime_paths import data_root

ROOT = data_root()
DEFAULT_FRAMEWORK = ROOT / "third_party" / "ndsrecomp"
DEFAULT_UI = ROOT / "third_party" / "recomp-ui"
DEFAULT_WORK = ROOT / "work" / "ndsrecomp"
IS_WINDOWS = os.name == "nt"
IS_MACOS = sys.platform == "darwin"


def find_toolchain(explicit: Path | None) -> Path:
    candidates: list[Path] = []
    if explicit:
        candidates.append(explicit)
    on_path = (
        shutil.which("clang++.exe")
        or shutil.which("clang++")
        or shutil.which("g++")
    )
    if on_path:
        candidates.append(Path(on_path).parent)
    if os.name == "nt":
        candidates += [
            Path("C:/Program Files/LLVM/bin"),
            Path("C:/msys64/mingw64/bin"),
        ]
    for candidate in candidates:
        if (
            (candidate / "clang++").is_file()
            or (candidate / "clang++.exe").is_file()
            or (candidate / "g++").is_file()
        ):
            return candidate
    if os.name == "nt":
        raise SystemExit(
            "LLVM-MinGW not found. Install it and put its bin directory on PATH, "
            "or pass --toolchain <dir>. The runner does not build with MSVC."
        )
    raise SystemExit(
        "A C++ compiler was not found. Install clang++ or g++, or pass "
        "--toolchain <dir>."
    )


def compiler_paths(toolchain: Path) -> tuple[Path, Path]:
    if (toolchain / "clang++").is_file() or (toolchain / "clang++.exe").is_file():
        suffix = ".exe" if os.name == "nt" else ""
        return toolchain / f"clang{suffix}", toolchain / f"clang++{suffix}"
    return toolchain / "gcc", toolchain / "g++"


def check_toolchain(toolchain: Path) -> None:
    _, cxx = compiler_paths(toolchain)
    try:
        result = subprocess.run(
            [str(cxx), "--version"],
            capture_output=True,
            text=True,
            check=True,
            **no_window(),
        )
    except (OSError, subprocess.CalledProcessError) as error:
        detail = ""
        if isinstance(error, subprocess.CalledProcessError):
            detail = (error.stderr or error.stdout or "").strip()
        message = f"{cxx} could not run."
        if detail:
            message += "\n" + detail
        if sys.platform == "darwin":
            message += (
                "\n\nmacOS needs the Xcode Command Line Tools. Install them with:\n"
                "  xcode-select --install\n"
                "Then verify:\n"
                "  /usr/bin/clang++ --version\n"
                "If Xcode is installed but selected incorrectly, run:\n"
                "  sudo xcode-select --reset\n"
                "  sudo xcode-select -s /Library/Developer/CommandLineTools"
            )
        raise SystemExit(message)
    text = result.stdout.lower()
    if "windows-gnu" not in text and os.name == "nt":
        raise SystemExit(
            f"{cxx} is not targeting x86_64-w64-windows-gnu:\n{result.stdout}"
        )
    print(f"toolchain: {cxx}")


def normalize_staged_timestamps(root: Path) -> None:
    """Keep archive timestamps behind the generated build manifest.

    A CI-built release can carry file mtimes ahead of the player's clock. Ninja
    then regenerates ``build.ninja`` forever because its inputs are still newer
    than the manifest, ending in "still dirty after 100 tries".
    """
    stamp = time.time() - 60.0
    for path in root.rglob("*"):
        try:
            os.utime(path, (stamp, stamp))
        except OSError:
            pass
    try:
        os.utime(root, (stamp, stamp))
    except OSError:
        pass


def stage_source(source: Path, destination: Path) -> Path:
    """Copy a read-only release framework into the writable build tree.

    The macOS installer lives in /Applications, where the app bundle is not
    writable. Patching the framework and UI sources in place fails there, so
    build from a fresh copy under work/ instead.
    """
    if source.resolve() == destination.resolve():
        return destination
    if destination.exists():
        shutil.rmtree(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(
        source,
        destination,
        ignore=shutil.ignore_patterns(".git", "build", "out", "__pycache__", "*.pyc"),
    )
    normalize_staged_timestamps(destination)
    print(f"staged: {source} -> {destination}")
    return destination


def apply_live_overlay_patch(framework: Path) -> None:
    """Disable the bundled TCC live-overlay compiler on unsupported hosts.

    The upstream platform helper declares its tool paths only for Windows and
    Linux, but still compiles the code that uses those names on macOS. Guard
    that block so macOS builds with the static overlay banks.
    """
    source = framework / "runner" / "src" / "live_overlay_platform.cpp"
    if not source.is_file():
        return
    text = source.read_text(encoding="utf-8", errors="ignore")
    if "KMA macOS live-overlay guard" in text:
        return
    old = (
        '#else\n'
        '    return {};\n'
        '#endif\n'
        '    const auto script = toolchain / "compile_live_shards.py";'
    )
    new = (
        '#else\n'
        '    (void)exe_dir;\n'
        '    return {};\n'
        '#endif\n'
        '\n'
        '    // KMA macOS live-overlay guard: TCC is not bundled on macOS.\n'
        '#if defined(_WIN32) || defined(__linux__)\n'
        '    const auto script = toolchain / "compile_live_shards.py";'
    )
    if old not in text:
        return
    text = text.replace(old, new, 1)
    old_return = '        " --include-roots --min-hits 8";\n}'
    new_return = (
        '        " --include-roots --min-hits 8";\n'
        '#else\n'
        '    (void)exe_dir;\n'
        '    return {};\n'
        '#endif\n'
        '}'
    )
    text = text.replace(old_return, new_return, 1)
    source.write_text(text, encoding="utf-8")
    print("added macOS live-overlay guard")


def apply_runner_patch(framework: Path) -> None:
    source = framework / "runner" / "src" / "debug_server.cpp"
    if not source.is_file():
        raise SystemExit(f"runner sources not found under {framework}")
    text = source.read_text(encoding="utf-8", errors="ignore")
    guarded = re.search(
        r'#if defined\(NDS_ARM9_DYNARMIC\)\s*\r?\n'
        r'#include "arm9_native\.h"\s*\r?\n'
        r'#endif',
        text,
    )
    if not guarded:
        return
    # Edit the copy in place instead of `git apply`: a release ships the
    # framework sources without the submodule's .git directory.
    patched = (
        text[: guarded.start()]
        + '#include "arm9_native.h"'
        + text[guarded.end() :]
    )
    source.write_text(patched, encoding="utf-8")
    print("applied local headless debug-server patch")


DISPATCH_CACHE_MARKER = "// KMA shared-overlay dispatch guard"


def apply_dispatch_cache_patch(framework: Path) -> None:
    """Revalidate a shared-base miss when the resident overlay changes.

    An inactive candidate means a bank row exists, but its live bytes did not
    match at that instant (a different overlay generation is resident). The
    dispatcher used to cache that miss; the cache epoch only changes on bank
    registration, not when the game writes a new overlay, so the row stayed
    hidden after the correct generation loaded. Leave this miss uncached so the
    next entry revalidates. True no-row misses (BIOS) still cache normally.
    """
    source = framework / "runner" / "src" / "runtime_arm.cpp"
    if not source.is_file():
        return
    text = source.read_text(encoding="utf-8", errors="ignore")
    if DISPATCH_CACHE_MARKER in text:
        return
    anchor = re.compile(r"    slot = \{\};\r?\n    slot\.pc = pc;\r?\n")
    match = anchor.search(text)
    if not match:
        raise SystemExit("dispatch cache anchor not found")
    newline = "\r\n" if "\r\n" in text else "\n"
    guard = newline.join(
        [
            f"    {DISPATCH_CACHE_MARKER}",
            "    // Shared-base overlays swap at one address. Caching an inactive",
            "    // candidate would hide the row after the correct generation loads,",
            "    // because the epoch only changes on bank registration.",
            "    if (!hit && inactive_candidate) {",
            "        slot = {};",
            "        return nullptr;",
            "    }",
            "",
        ]
    )
    patched = text[: match.start()] + guard + text[match.start() :]
    source.write_text(patched, encoding="utf-8")
    print("applied shared-overlay dispatch cache guard")


BANK_DEBUG_MARKER = "# KMA bank debug-info trim"


def apply_bank_compile_patch(framework: Path) -> None:
    """Compile the generated banks without debug info.

    RelWithDebInfo makes clang emit line tables for hundreds of MB of
    generated C. Dropping -g for the bank target cuts first-build time and the
    runner binary size without changing generated code or optimisation.
    """
    source = framework / "runner" / "CMakeLists.txt"
    if not source.is_file():
        return
    text = source.read_text(encoding="utf-8", errors="ignore")
    if BANK_DEBUG_MARKER in text:
        return
    anchor = re.compile(
        r"ndsrecomp_limit_generated_compiles\(nds_banks\)\r?\n"
    )
    match = anchor.search(text)
    if not match:
        raise SystemExit("nds_banks compile anchor not found")
    newline = "\r\n" if "\r\n" in text else "\n"
    block = newline.join(
        [
            BANK_DEBUG_MARKER,
            "if(NOT MSVC)",
            "    target_compile_options(nds_banks PRIVATE -g0)",
            "endif()",
            "",
        ]
    )
    patched = text[: match.end()] + block + text[match.end() :]
    source.write_text(patched, encoding="utf-8")
    print("trimmed debug info from generated banks")


MENU_MARKER = "// KMA runtime settings menu"


def apply_fullscreen_target_patch(framework: Path) -> None:
    """Make separate-layout fullscreen target the bottom touch window."""
    source = framework / "runner" / "src" / "frontend.cpp"
    if not source.is_file():
        return
    text = source.read_text(encoding="utf-8", errors="replace")
    changed = False
    helper_anchor = (
        "bool set_window_fullscreen(SDL_Window* window, "
        "NdsFullscreenMode mode) {"
    )
    if "fullscreen_target(" not in text:
        helper = """// KMA separate-layout fullscreen follows the touch screen. The bottom
// window is the one the player draws on (and where the settings overlay is
// rendered), so it becomes the fullscreen/focused window while the top screen
// stays windowed.
SDL_Window* fullscreen_target(const FrontendPresentation& presentation) {
    if (presentation.separate && presentation.windows[1])
        return presentation.windows[1];
    return presentation.windows[0];
}

""" + helper_anchor
        if helper_anchor in text:
            text = text.replace(helper_anchor, helper, 1)
            changed = True
    old_block = """    // Fullscreen is applied only after both separate-layout windows have their
    // final placement. The primary combined/top window is deliberately the
    // sole target so the separate touch window remains usable.
    if (!set_window_fullscreen(presentation.windows[0], options.fullscreen)) {
        std::fprintf(stderr, "[sdl] fullscreen (%s) failed: %s\\n",
                     nds_fullscreen_mode_name(options.fullscreen),
                     SDL_GetError());
        destroy_presentation(presentation);
        return false;
    }
"""
    new_block = """    // Fullscreen is applied only after both separate-layout windows have their
    // final placement. In separate mode the bottom touch window is the target:
    // it becomes the fullscreen, focused window while the top screen stays
    // windowed and usable for reference.
    SDL_Window* fullscreen_window = fullscreen_target(presentation);
    if (!set_window_fullscreen(fullscreen_window, options.fullscreen)) {
        std::fprintf(stderr, "[sdl] fullscreen (%s) failed: %s\\n",
                     nds_fullscreen_mode_name(options.fullscreen),
                     SDL_GetError());
        destroy_presentation(presentation);
        return false;
    }
    if (options.fullscreen != NdsFullscreenMode::Off)
        SDL_RaiseWindow(fullscreen_window);
"""
    if old_block in text:
        text = text.replace(old_block, new_block, 1)
        changed = True
    if changed:
        source.write_text(text, encoding="utf-8")
        print("focused separate-window fullscreen on the bottom screen")


def apply_runtime_menu_patch(framework: Path, ui: Path) -> None:
    """Install the themed in-game settings menu and its monochrome theme.

    Both submodules are shipped unmodified, so every local change is applied
    here. The menu is split into a model include (items + callbacks) and a
    presentation include (windows/renderers) so it can live inside the runner's
    existing frontend translation unit without a second build target.
    """
    src = framework / "runner" / "src"
    if not src.is_dir():
        return
    patches = ROOT / "patches" / "ndsrecomp"
    for name in ("runtime_menu_core.inc", "runtime_menu_apply.inc"):
        source = patches / name
        if source.is_file():
            shutil.copy2(source, src / name)

    frontend = src / "frontend.cpp"
    if not frontend.is_file():
        return
    text = frontend.read_text(encoding="utf-8", errors="ignore")
    if MENU_MARKER not in text:
        start = text.find("constexpr const char* kRuntimeMouseSensitivityKey =")
        end = text.find("bool runtime_menu_key_input(SDL_Scancode scancode,",
                        start)
        if start >= 0 and end > start:
            text = (
                text[:start]
                + MENU_MARKER
                + " (installed by tools/build_runner.py).\n"
                + '#include "runtime_menu_core.inc"\n\n'
                + text[end:]
            )

        start = text.find(
            "    RuntimeMenuState runtime_menu_state{&options, &running, false};"
        )
        end = text.find("    if (!runtime_ui) {", start)
        if start >= 0 and end > start:
            text = (
                text[:start]
                + "    RuntimeMenuState runtime_menu_state{&options, &running, false};\n"
                + "    RecompRuntimeUi* runtime_ui =\n"
                + "        kma_create_runtime_menu(runtime_menu_state);\n"
                + text[end:]
            )

        anchor = "} // namespace\n\nint nds_run_interactive_frontend"
        if anchor in text:
            text = text.replace(
                anchor,
                '#include "runtime_menu_apply.inc"\n\n'
                + "} // namespace\n\nint nds_run_interactive_frontend",
                1,
            )

        text = text.replace(
            "    const bool virtual_stylus_available =\n",
            "    bool virtual_stylus_available =\n",
            1,
        )
        for old, new in (
            ("    const int bottom_logical_width = presentation.separate",
             "    int bottom_logical_width = presentation.separate"),
            ("    const int bottom_content_left =",
             "    int bottom_content_left ="),
            ("    const int top_content_left = presentation.separate",
             "    int top_content_left = presentation.separate"),
            ("    const NdsLogicalRect stacked_top_screen{",
             "    NdsLogicalRect stacked_top_screen{"),
            ("    const NdsLogicalRect stacked_bottom_touch{",
             "    NdsLogicalRect stacked_bottom_touch{"),
        ):
            text = text.replace(old, new, 1)

        apply_anchor = """        if (focus_release_pending) {
            if (!any_presentation_window_focused()) {
                release_relative_mouse();
                clear_tab_turbo();
            }
            focus_release_pending = false;
        }
"""
        apply_block = apply_anchor + """
        // Apply Esc-menu changes after the event queue, so a layout change has
        // finished consuming this frame's events before its windows die.
        if (runtime_menu_state.apply_flags) {
            if (runtime_menu_state.apply_flags & kRuntimeApplyLayout)
                release_relative_mouse();
            if ((runtime_menu_state.apply_flags &
                 kRuntimeApplyRelativeMouse) &&
                !options.relative_mouse_touch)
                release_relative_mouse();
            if ((runtime_menu_state.apply_flags & kRuntimeApplyVirtualStylus) &&
                !options.virtual_stylus.enabled)
                clear_virtual_stylus();
            const KmaRuntimeApplyResult menu_apply =
                kma_apply_runtime_menu_settings(
                    runtime_menu_state, presentation, virtual_stylus_available);
            if (menu_apply == KmaRuntimeApplyResult::Rebuilt ||
                menu_apply == KmaRuntimeApplyResult::Failed) {
                bottom_logical_width = presentation.separate
                    ? presentation.screen_widths[1]
                    : presentation.canvas_width;
                bottom_content_left =
                    (bottom_logical_width - kScreenWidth) / 2;
                top_content_left = presentation.separate
                    ? 0
                    : (presentation.canvas_width -
                       presentation.screen_widths[0]) / 2;
                stacked_top_screen = {top_content_left, 0,
                                      presentation.screen_widths[0],
                                      kScreenHeight};
                stacked_bottom_touch = {bottom_content_left, kScreenHeight,
                                        kScreenWidth, kScreenHeight};
                for (int screen = 0; screen < 2; ++screen)
                    presentation_window_focused[screen] =
                        presentation.windows[screen] &&
                        (SDL_GetWindowFlags(presentation.windows[screen]) &
                         SDL_WINDOW_INPUT_FOCUS) != 0;
                blend_cache.valid = false;
                mouse_down = false;
                touch_release_pending = false;
                nds_set_touch(0, 0, false);
                if (menu_apply == KmaRuntimeApplyResult::Rebuilt)
                    std::fprintf(stderr,
                                 "[sdl] presentation rebuilt: %s layout\\n",
                                 nds_screen_layout_name(options.screen_layout));
            }
        }
"""
        if apply_anchor in text:
            text = text.replace(apply_anchor, apply_block, 1)
        frontend.write_text(text, encoding="utf-8")
        print("added themed runtime settings menu")

    apply_recomp_ui_patch(ui)


WINDOW_BRANDING_MARKER = "// KMA window branding"


def apply_window_branding_patch(framework: Path) -> None:
    """Use the project name and mark in the runner's game windows."""
    src = framework / "runner" / "src"
    if not src.is_dir():
        return
    icon = ROOT / "patches" / "ndsrecomp" / "window_icon.inc"
    if icon.is_file():
        shutil.copy2(icon, src / "window_icon.inc")

    frontend = src / "frontend.cpp"
    if not frontend.is_file():
        return
    text = frontend.read_text(encoding="utf-8", errors="ignore")
    if WINDOW_BRANDING_MARKER in text:
        return

    anchor = (
        "SDL_Window* create_window(const char* title, int x, int y, int w, int h,"
    )
    if anchor not in text:
        return
    text = text.replace(
        anchor,
        WINDOW_BRANDING_MARKER
        + "\n"
        + '#include "window_icon.inc"\n\n'
        + anchor,
        1,
    )

    windows_anchor = """    } else {
        presentation.windows[1] = presentation.windows[0];
        presentation.renderers[1] = presentation.renderers[0];
    }
"""
    if windows_anchor in text:
        text = text.replace(
            windows_anchor,
            windows_anchor
            + """
    for (int screen = 0; screen < 2; ++screen)
        kma_set_window_icon(presentation.windows[screen]);
""",
            1,
        )

    text = text.replace(
        "ndsrecomp firmware preview", "Mass Attack Recomp"
    )
    text = text.replace(
        "ndsrecomp - Top Screen", "Mass Attack Recomp - Top Screen"
    )
    text = text.replace(
        "ndsrecomp - Bottom Screen", "Mass Attack Recomp - Bottom Screen"
    )
    text = text.replace(
        '"ndsrecomp - " + savestate_notice',
        '"Mass Attack Recomp - " + savestate_notice',
    )
    frontend.write_text(text, encoding="utf-8")
    print("added Mass Attack window title and icon")


WINDOW_SCALE_MARKER = "// KMA per-screen window scale"


def apply_window_scale_patch(framework: Path) -> None:
    """Add fixed-size windows and separate top/bottom scale options."""
    src = framework / "runner" / "src"
    if not src.is_dir():
        return
    helper = ROOT / "patches" / "ndsrecomp" / "window_scale.inc"
    if helper.is_file():
        shutil.copy2(helper, src / "window_scale.inc")

    header = src / "frontend.h"
    if header.is_file():
        text = header.read_text(encoding="utf-8", errors="ignore")
        if "window_scale_top" not in text:
            anchor = "    uint8_t window_scale = 0;\n"
            if anchor in text:
                text = text.replace(
                    anchor,
                    anchor
                    + "    // Separate-layout per-screen scales. Zero inherits"
                    + " window_scale.\n"
                    + "    uint8_t window_scale_top = 0;\n"
                    + "    uint8_t window_scale_bottom = 0;\n",
                    1,
                )
                header.write_text(text, encoding="utf-8")
                print("added separate window-scale options")

    main_source = src / "main.cpp"
    if main_source.is_file():
        text = main_source.read_text(encoding="utf-8", errors="ignore")
        if "--window-scale-top" not in text:
            anchor = (
                '        } else if (a == "--window-scale" && i + 1 < argc) {\n'
                '            const std::string value = argv[++i];\n'
                "            if (value.size() != 1 || value[0] < '1' || "
                "value[0] > '8') {\n"
                '                std::fprintf(stderr, "invalid --window-scale '
                '(expected 1..8)\\n");\n'
                "                return 2;\n"
                "            }\n"
                "            frontend_options.window_scale = value[0] - '0';\n"
            )
            if anchor in text:
                extra = (
                    '        } else if (a == "--window-scale-top" && '
                    "i + 1 < argc) {\n"
                    '            const std::string value = argv[++i];\n'
                    "            if (value.size() != 1 || value[0] < '1' || "
                    "value[0] > '8') {\n"
                    '                std::fprintf(stderr, "invalid '
                    '--window-scale-top (expected 1..8)\\n");\n'
                    "                return 2;\n"
                    "            }\n"
                    "            frontend_options.window_scale_top = "
                    "value[0] - '0';\n"
                    '        } else if (a == "--window-scale-bottom" && '
                    "i + 1 < argc) {\n"
                    '            const std::string value = argv[++i];\n'
                    "            if (value.size() != 1 || value[0] < '1' || "
                    "value[0] > '8') {\n"
                    '                std::fprintf(stderr, "invalid '
                    '--window-scale-bottom (expected 1..8)\\n");\n'
                    "                return 2;\n"
                    "            }\n"
                    "            frontend_options.window_scale_bottom = "
                    "value[0] - '0';\n"
                )
                text = text.replace(anchor, anchor + extra, 1)
            text = text.replace(
                '"[--window-scale 1..8] "',
                '"[--window-scale 1..8] [--window-scale-top 1..8] '
                '[--window-scale-bottom 1..8] "',
                1,
            )
            main_source.write_text(text, encoding="utf-8")
            print("added separate window-scale CLI options")

    frontend = src / "frontend.cpp"
    if not frontend.is_file():
        return
    text = frontend.read_text(encoding="utf-8", errors="ignore")
    changed = False
    if "SDL_WINDOW_RESIZABLE" in text:
        text = text.replace(
            "SDL_WINDOW_RESIZABLE | SDL_WINDOW_ALLOW_HIGHDPI |",
            "SDL_WINDOW_ALLOW_HIGHDPI |",
            1,
        )
        text = text.replace(
            "SDL_WINDOW_RESIZABLE | SDL_WINDOW_ALLOW_HIGHDPI);",
            "SDL_WINDOW_ALLOW_HIGHDPI);",
            1,
        )
        changed = True
    if "window_scale.inc" not in text:
        anchor = "bool create_presentation(const NdsFrontendOptions& options,"
        if anchor in text:
            text = text.replace(
                anchor,
                WINDOW_SCALE_MARKER
                + "\n"
                + '#include "window_scale.inc"\n\n'
                + anchor,
                1,
            )
            changed = True

    old_sizing = """    NdsInitialWindowSize initial_size{
        presentation.screen_widths[0] * kWindowScale,
        presentation.screen_widths[1] * kWindowScale, first_height};
    if (options.window_scale) {
        SDL_Rect usable{};
        float coordinate_scale = 1.0f;
#if defined(NDS_HAVE_SDL3)
        const auto display = SDL_GetDisplayForWindow(presentation.windows[0]);
        SDL_GetDisplayUsableBounds(display, &usable);
        const float density = SDL_GetWindowPixelDensity(presentation.windows[0]);
        if (density > 0)
            coordinate_scale = SDL_GetWindowDisplayScale(presentation.windows[0]) / density;
#else
        const int display = SDL_GetWindowDisplayIndex(presentation.windows[0]);
        SDL_GetDisplayUsableBounds(display, &usable);
#endif
        initial_size = nds_initial_window_size(
            presentation.screen_widths[0], presentation.screen_widths[1],
            presentation.separate, options.window_scale, coordinate_scale,
            usable.w, usable.h);
        SDL_SetWindowSize(presentation.windows[0],
            presentation.separate ? initial_size.top_width
                : std::max(initial_size.top_width, initial_size.bottom_width),
            initial_size.height);
        SDL_SetWindowPosition(presentation.windows[0],
            SDL_WINDOWPOS_CENTERED, SDL_WINDOWPOS_CENTERED);
        if (presentation.separate && usable.w > 96) {
            const int pair_width = initial_size.top_width + initial_size.bottom_width + 32;
            SDL_SetWindowPosition(presentation.windows[0],
                usable.x + (usable.w - pair_width) / 2,
                usable.y + (usable.h - initial_size.height) / 2);
        }
        std::fprintf(stderr,
            "[sdl] initial window scale=%u dpi=%.3f top=%dx%d bottom=%dx%d\\n",
            options.window_scale, coordinate_scale, initial_size.top_width,
            initial_size.height, initial_size.bottom_width, initial_size.height);
    }
"""
    new_sizing = """    const uint8_t fallback_scale =
        options.window_scale ? options.window_scale : kWindowScale;
    const uint8_t top_scale = options.window_scale_top
        ? options.window_scale_top : fallback_scale;
    const uint8_t bottom_scale = options.window_scale_bottom
        ? options.window_scale_bottom : fallback_scale;
    int top_window_width = presentation.screen_widths[0] * top_scale;
    int top_window_height = kScreenHeight * top_scale;
    int bottom_window_width = presentation.screen_widths[1] * bottom_scale;
    int bottom_window_height = kScreenHeight * bottom_scale;
    if (options.window_scale || options.window_scale_top ||
        options.window_scale_bottom) {
        SDL_Rect usable{};
        float coordinate_scale = 1.0f;
#if defined(NDS_HAVE_SDL3)
        const auto display = SDL_GetDisplayForWindow(presentation.windows[0]);
        SDL_GetDisplayUsableBounds(display, &usable);
        const float density = SDL_GetWindowPixelDensity(presentation.windows[0]);
        if (density > 0)
            coordinate_scale =
                SDL_GetWindowDisplayScale(presentation.windows[0]) / density;
#else
        const int display = SDL_GetWindowDisplayIndex(presentation.windows[0]);
        SDL_GetDisplayUsableBounds(display, &usable);
#endif
        if (presentation.separate) {
            KmaWindowSize top{};
            KmaWindowSize bottom{};
            kma_fit_separate_pair(
                presentation.screen_widths[0], presentation.screen_widths[1],
                top_scale, bottom_scale, coordinate_scale, usable.w, usable.h,
                &top, &bottom);
            top_window_width = top.width;
            top_window_height = top.height;
            bottom_window_width = bottom.width;
            bottom_window_height = bottom.height;
            const int pair_width = top_window_width + bottom_window_width + 32;
            const int pair_height =
                std::max(top_window_height, bottom_window_height);
            SDL_SetWindowSize(presentation.windows[0], top_window_width,
                              top_window_height);
            SDL_SetWindowPosition(presentation.windows[0],
                usable.x + (usable.w - pair_width) / 2,
                usable.y + (usable.h - pair_height) / 2);
        } else {
            const NdsInitialWindowSize stacked = nds_initial_window_size(
                presentation.screen_widths[0], presentation.screen_widths[1],
                false, fallback_scale, coordinate_scale, usable.w, usable.h);
            top_window_width =
                std::max(stacked.top_width, stacked.bottom_width);
            top_window_height = stacked.height;
            SDL_SetWindowSize(presentation.windows[0], top_window_width,
                              top_window_height);
            SDL_SetWindowPosition(presentation.windows[0],
                SDL_WINDOWPOS_CENTERED, SDL_WINDOWPOS_CENTERED);
        }
        std::fprintf(stderr,
            "[sdl] initial window scale top=%u bottom=%u dpi=%.3f "
            "top=%dx%d bottom=%dx%d\\n",
            top_scale, bottom_scale, coordinate_scale, top_window_width,
            top_window_height, bottom_window_width, bottom_window_height);
    }
"""
    if old_sizing in text:
        text = text.replace(old_sizing, new_sizing, 1)
        changed = True
    old_bottom = """            top_x + initial_size.top_width + 32,
            top_y,
            initial_size.bottom_width,
            initial_size.height,
"""
    new_bottom = """            top_x + top_window_width + 32,
            top_y,
            bottom_window_width,
            bottom_window_height,
"""
    if old_bottom in text:
        text = text.replace(old_bottom, new_bottom, 1)
        changed = True
    if changed:
        frontend.write_text(text, encoding="utf-8")
        print("added fixed-size per-screen window scaling")


def apply_letterbox_patch(framework: Path) -> None:
    """Paint the unused window area black instead of dark grey.

    Fullscreen letterboxing (and any space beside the two screens) was cleared
    to RGB(20, 20, 20), which shows up as a grey frame around the game. Black
    surround reads as part of the display, especially on fullscreen and OLED
    panels.
    """
    src = framework / "runner" / "src"
    frontend = src / "frontend.cpp"
    if not frontend.is_file():
        return
    text = frontend.read_text(encoding="utf-8", errors="ignore")
    grey = "SDL_SetRenderDrawColor(renderer, 20, 20, 20, 255);"
    if grey not in text:
        return
    text = text.replace(
        grey, "SDL_SetRenderDrawColor(renderer, 0, 0, 0, 255);"
    )
    frontend.write_text(text, encoding="utf-8")
    print("painted the letterbox background black")


ACHIEVEMENTS_MARKER = "# KMA Recomp Achievements"


def apply_achievements_patch(framework: Path) -> None:
    """Build the Recomp Achievements SDK into the runner and hook vblank."""
    src = framework / "runner" / "src"
    if not src.is_dir():
        return
    patches = ROOT / "patches" / "ndsrecomp"
    for name in ("kma_achievements.cpp", "kma_achievements.h"):
        source = patches / name
        if source.is_file():
            shutil.copy2(source, src / name)

    # The runner CMake looks for the SDK beside the framework. A source build
    # has it there already; a staged work/framework needs a copy.
    sdk = framework.parent / "rl_achievements"
    if not (sdk / "CMakeLists.txt").is_file():
        source = ROOT / "third_party" / "rl_achievements"
        if source.is_dir():
            shutil.copytree(source, sdk, dirs_exist_ok=True)

    cmake = framework / "runner" / "CMakeLists.txt"
    if cmake.is_file():
        text = cmake.read_text(encoding="utf-8", errors="ignore")
        if ACHIEVEMENTS_MARKER not in text:
            text += f"""

{ACHIEVEMENTS_MARKER}
set(KMA_RL_ACH_DIR "${{CMAKE_CURRENT_SOURCE_DIR}}/../../rl_achievements")
if(EXISTS "${{KMA_RL_ACH_DIR}}/CMakeLists.txt")
  add_subdirectory("${{KMA_RL_ACH_DIR}}" "${{CMAKE_CURRENT_BINARY_DIR}}/rl_achievements")
  target_sources(nds_runner PRIVATE src/kma_achievements.cpp)
  target_link_libraries(nds_runner PRIVATE rl_achievements)
  target_include_directories(nds_runner PRIVATE "${{KMA_RL_ACH_DIR}}/include")
  target_compile_definitions(nds_runner PRIVATE KMA_ACHIEVEMENTS=1)
endif()
"""
            cmake.write_text(text, encoding="utf-8")
            print("added Recomp Achievements SDK to the runner")

    # A backup-chip data read is the save-file load signal. Without it a save
    # switch from a fresh file to a partial file can look like simultaneous
    # live unlocks, while legitimate multi-task completions must still fire.
    backup_header = src / "cart_backup.h"
    backup_source = src / "cart_backup.cpp"
    if backup_header.is_file() and backup_source.is_file():
        header_text = backup_header.read_text(encoding="utf-8", errors="ignore")
        backup_text = backup_source.read_text(encoding="utf-8", errors="ignore")
        changed = False
        if "nds_cart_backup_read_serial" not in header_text:
            anchor = (
                "uint8_t nds_cart_backup_spi_write(NdsCartBackup& chip, "
                "uint8_t value,\n"
                "                                  uint32_t pos, bool last);"
            )
            if anchor in header_text:
                header_text = header_text.replace(
                    anchor,
                    anchor
                    + "\n\n// Host-side count of backup-chip data-read commands.\n"
                    "uint64_t nds_cart_backup_read_serial();",
                    1,
                )
                changed = True
        if "g_backup_read_serial = 0" not in backup_text:
            namespace_anchor = "}  // namespace\n"
            if namespace_anchor in backup_text:
                backup_text = backup_text.replace(
                    namespace_anchor,
                    "// Count data-read commands so the achievement watcher can\n"
                    "// tell a save-file load from live play.\n"
                    "uint64_t g_backup_read_serial = 0;\n\n" + namespace_anchor,
                    1,
                )
                changed = True
        if "++g_backup_read_serial" not in backup_text:
            default_anchor = (
                "            default: chip.cmd = value; chip.addr = 0; break;"
            )
            if default_anchor in backup_text:
                backup_text = backup_text.replace(
                    default_anchor,
                    "            default:\n"
                    "                if (value == 0x03u || value == 0x0Bu)\n"
                    "                    ++g_backup_read_serial;\n"
                    "                chip.cmd = value; chip.addr = 0; break;",
                    1,
                )
                changed = True
        if "uint64_t nds_cart_backup_read_serial()" not in backup_text:
            reset_anchor = (
                "void nds_cart_backup_reset_command(NdsCartBackup& chip) {\n"
                "    chip.cmd = 0;\n"
                "    chip.status = 0;\n"
                "    chip.addr = 0;\n"
                "}"
            )
            if reset_anchor in backup_text:
                backup_text = backup_text.replace(
                    reset_anchor,
                    reset_anchor
                    + "\n\nuint64_t nds_cart_backup_read_serial() {\n"
                    "    return g_backup_read_serial;\n}",
                    1,
                )
                changed = True
        if changed:
            backup_header.write_text(header_text, encoding="utf-8")
            backup_source.write_text(backup_text, encoding="utf-8")
            print("added backup-read signal for achievements")

    io_source = src / "io.cpp"
    if io_source.is_file():
        text = io_source.read_text(encoding="utf-8", errors="ignore")
        changed = False
        if '#include "kma_achievements.h"' not in text:
            anchor = '#include "io.h"'
            if anchor in text:
                text = text.replace(
                    anchor,
                    anchor + '\n#include "kma_achievements.h"',
                    1,
                )
                changed = True
        old = "++g_counts.vblank9;"
        if old in text and "kma_achievements_frame();" not in text:
            text = text.replace(
                old,
                old + "\n    kma_achievements_frame();",
                1,
            )
            changed = True
        if changed:
            io_source.write_text(text, encoding="utf-8")
            print("hooked Recomp Achievements into vblank")

    # A successful save-state load must rebaseline the checklist watcher (and
    # mark later unlocks casual), not diff the restored RAM against the
    # pre-load save.
    frontend = src / "frontend.cpp"
    if frontend.is_file():
        text = frontend.read_text(encoding="utf-8", errors="ignore")
        changed = False
        if "kma_achievements.h" not in text:
            anchor = '#include "savestate_slots.h"'
            if anchor in text:
                text = text.replace(
                    anchor,
                    "#if defined(KMA_ACHIEVEMENTS)\n"
                    '#include "kma_achievements.h"\n'
                    "#endif\n" + anchor,
                    1,
                )
                changed = True
        load_branch = (
            "                    if (result.success &&\n"
            "                        state_command.action ==\n"
            "                            NdsSavestateSlotAction::Load) {\n"
        )
        hooked_branch = load_branch + (
            "#if defined(KMA_ACHIEVEMENTS)\n"
            "                        kma_achievements_state_loaded();\n"
            "#endif\n"
        )
        if load_branch in text and "kma_achievements_state_loaded();" not in text:
            text = text.replace(load_branch, hooked_branch, 1)
            changed = True
        if changed:
            frontend.write_text(text, encoding="utf-8")
            print("hooked Recomp Achievements into savestate loads")

    debug_source = src / "debug_server.cpp"
    if debug_source.is_file():
        text = debug_source.read_text(encoding="utf-8", errors="ignore")
        changed = False
        if "kma_achievements.h" not in text:
            anchor = '#include "savestate.h"'
            if anchor in text:
                text = text.replace(
                    anchor,
                    "#if defined(KMA_ACHIEVEMENTS)\n"
                    '#include "kma_achievements.h"\n'
                    "#endif\n" + anchor,
                    1,
                )
                changed = True
        debug_old = (
            '        if (!ok) return "{\\"error\\":\\"" + json_escape(error) + "\\"}";\n'
        )
        debug_new = debug_old + (
            "#if defined(KMA_ACHIEVEMENTS)\n"
            '        if (cmd == "state_load") kma_achievements_state_loaded();\n'
            "#endif\n"
        )
        if debug_old in text and "kma_achievements_state_loaded();" not in text:
            text = text.replace(debug_old, debug_new, 1)
            changed = True
        if changed:
            debug_source.write_text(text, encoding="utf-8")
            print("hooked Recomp Achievements into debug savestate loads")


def apply_recomp_ui_patch(ui: Path) -> None:
    """Add the launcher-matching monochrome theme to recomp-ui."""
    theme = ui / "src" / "common" / "launcher_theme.h"
    snippet_source = ROOT / "patches" / "ndsrecomp" / "launcher_theme_kirby.inc"
    if theme.is_file() and snippet_source.is_file():
        text = theme.read_text(encoding="utf-8", errors="ignore")
        if "launcher_theme_kirby" not in text:
            snippet = snippet_source.read_text(encoding="utf-8")
            comment = "// Pick a built-in theme by name"
            function = (
                "static inline LauncherTheme launcher_theme_by_name"
                "(const char* name) {"
            )
            if comment in text and function in text:
                text = text.replace(comment, snippet + "\n" + comment, 1)
                branch = (
                    function
                    + "\n    if (name && (name[0] == 'k' || name[0] == 'K') &&"
                    + "\n        (name[1] == 'i' || name[1] == 'I'))"
                    + "\n        return launcher_theme_kirby();"
                )
                text = text.replace(function, branch, 1)
                theme.write_text(text, encoding="utf-8")
                print("added Kirby monochrome runtime theme")

    header = ui / "src" / "recomp_runtime_ui.h"
    if header.is_file():
        text = header.read_text(encoding="utf-8", errors="ignore")
        if "is_visible" not in text:
            anchor = """    int (*set_text)(void *context, const RecompRuntimeUiItem *item,
                    const char *value);
"""
            if anchor in text:
                text = text.replace(
                    anchor,
                    anchor
                    + """    /*
     * Optional row filter for hosts whose items depend on another setting.
     * Returning 0 removes the row from its section and page.
     */
    int (*is_visible)(void *context, const RecompRuntimeUiItem *item);
""",
                    1,
                )
                text = text.replace(
                    "#define RECOMP_RUNTIME_UI_HAS_TEXT 1",
                    "#define RECOMP_RUNTIME_UI_HAS_TEXT 1\n"
                    "#define RECOMP_RUNTIME_UI_HAS_VISIBILITY 1",
                    1,
                )
                header.write_text(text, encoding="utf-8")
                print("added runtime menu row visibility")
        if "RECOMP_RUNTIME_UI_PRESENTATION_CARD_LAYOUT" not in text:
            anchor = """enum {
    RECOMP_RUNTIME_UI_PRESENTATION_TOUCH_FRIENDLY = UINT32_C(1) << 0,
};"""
            replacement = """enum {
    RECOMP_RUNTIME_UI_PRESENTATION_TOUCH_FRIENDLY = UINT32_C(1) << 0,
    /*
     * Centred, single-column card with full-width rows. Opt-in: the default
     * desktop/TV layout stays unchanged.
     */
    RECOMP_RUNTIME_UI_PRESENTATION_CARD_LAYOUT = UINT32_C(1) << 1,
};"""
            if anchor in text:
                text = text.replace(anchor, replacement, 1)
                text = text.replace(
                    "#define RECOMP_RUNTIME_UI_HAS_TEXT 1",
                    "#define RECOMP_RUNTIME_UI_HAS_TEXT 1\n"
                    "#define RECOMP_RUNTIME_UI_HAS_CARD_LAYOUT 1",
                    1,
                )
                header.write_text(text, encoding="utf-8")
                print("added runtime menu card layout flag")

    runtime = ui / "src" / "common" / "recomp_runtime_ui.c"
    card_source = ROOT / "patches" / "recomp-ui" / "runtime_menu_card_argb.inc"
    if runtime.is_file() and card_source.is_file():
        card_target = runtime.parent / "runtime_menu_card_argb.inc"
        card_text = card_source.read_text(encoding="utf-8")
        if not card_target.is_file() or card_target.read_text(
                encoding="utf-8") != card_text:
            card_target.write_text(card_text, encoding="utf-8")
        text = runtime.read_text(encoding="utf-8", errors="ignore")
        changed = False
        include = '#include "runtime_menu_card_argb.inc"'
        if include not in text:
            anchor = (
                "void recomp_runtime_ui_render_argb8888(RecompRuntimeUi *ui, "
                "void *pixels,\n"
                "                                       int width, int height, "
                "int pitch) {"
            )
            if anchor in text:
                text = text.replace(anchor, include + "\n\n" + anchor, 1)
                changed = True
        branch_anchor = (
            "    if (!ui->open) return;\n"
            "    LauncherTheme theme = "
            "launcher_theme_by_name(ui->config.theme);\n"
        )
        if "recomp_runtime_ui_render_card_argb" not in text:
            if branch_anchor in text:
                branch = (
                    "    if (!ui->open) return;\n"
                    "    if (ui->config.presentation_flags &\n"
                    "        RECOMP_RUNTIME_UI_PRESENTATION_CARD_LAYOUT) {\n"
                    "        recomp_runtime_ui_render_card_argb(\n"
                    "            ui, pixels, width, height, pitch);\n"
                    "        return;\n"
                    "    }\n"
                    "    LauncherTheme theme = "
                    "launcher_theme_by_name(ui->config.theme);\n"
                )
                text = text.replace(branch_anchor, branch, 1)
                changed = True
        if changed:
            runtime.write_text(text, encoding="utf-8")
            print("added mobile-style runtime menu card")
    if runtime.is_file():
        text = runtime.read_text(encoding="utf-8", errors="ignore")
        changed = False
        if "recomp_runtime_ui_item_visible" not in text:
            enabled_anchor = """int recomp_runtime_ui_item_enabled(const RecompRuntimeUi *ui,
                                   const RecompRuntimeUiItem *item) {
    if (!ui->config.callbacks.is_enabled) return 1;
    return ui->config.callbacks.is_enabled(ui->config.callbacks.context, item) != 0;
}
"""
            if enabled_anchor in text:
                text = text.replace(
                    enabled_anchor,
                    enabled_anchor
                    + """
int recomp_runtime_ui_item_visible(const RecompRuntimeUi *ui,
                                   const RecompRuntimeUiItem *item) {
    if (!ui->config.callbacks.is_visible) return 1;
    return ui->config.callbacks.is_visible(ui->config.callbacks.context, item) != 0;
}
""",
                    1,
                )
            count_anchor = """    for (size_t i = 0; i < ui->config.item_count; ++i)
        if (same_text(ui->config.items[i].section, ui->sections[section])) ++count;
"""
            if count_anchor in text:
                text = text.replace(
                    count_anchor,
                    """    for (size_t i = 0; i < ui->config.item_count; ++i)
        if (same_text(ui->config.items[i].section, ui->sections[section]) &&
            recomp_runtime_ui_item_visible(ui, &ui->config.items[i]))
            ++count;
""",
                    1,
                )
            item_anchor = """        if (!same_text(ui->config.items[i].section, ui->sections[section])) continue;
        if (found++ == row) return &ui->config.items[i];
"""
            if item_anchor in text:
                text = text.replace(
                    item_anchor,
                    """        if (!same_text(ui->config.items[i].section, ui->sections[section])) continue;
        if (!recomp_runtime_ui_item_visible(ui, &ui->config.items[i])) continue;
        if (found++ == row) return &ui->config.items[i];
""",
                    1,
                )
            walk_anchor = """        const int rel = path_relation(item_path(&ui->config.items[i]), page, &rest);
        if (rel == 0) continue;
"""
            if walk_anchor in text:
                text = text.replace(
                    walk_anchor,
                    """        const int rel = path_relation(item_path(&ui->config.items[i]), page, &rest);
        if (rel == 0) continue;
        if (rel == 1 &&
            !recomp_runtime_ui_item_visible(ui, &ui->config.items[i]))
            continue;
""",
                    1,
                )
            changed = True
            print("added runtime menu row filtering")
        old_help = (
            'const char *help = "UP/DOWN SELECT  LEFT/RIGHT CHANGE  '
            'ENTER ACCEPT";'
        )
        new_help = 'const char *help = "UP/DOWN  LEFT/RIGHT  ENTER";'
        if old_help in text:
            text = text.replace(old_help, new_help, 1)
            changed = True
        old_outline = (
            "    outline(pixels,width,height,pitch,panel_x,panel_y,panel_w,"
            "panel_h,\n            scale,accent);"
        )
        new_outline = (
            "    outline(pixels,width,height,pitch,panel_x,panel_y,panel_w,"
            "panel_h,\n"
            '            scale, ui->config.theme && strcmp(ui->config.theme, '
            '"kirby") == 0\n'
            "                       ? border : accent);"
        )
        if old_outline in text:
            text = text.replace(old_outline, new_outline, 1)
            changed = True
        old_panel = (
            "    rect(pixels,width,height,pitch,panel_x,panel_y,panel_w,panel_h,"
            "panel,\n         (unsigned)(238.0f * ui->opacity));"
        )
        new_panel = (
            "    const unsigned panel_alpha = ui->config.theme &&\n"
            '        strcmp(ui->config.theme, "kirby") == 0\n'
            "            ? (unsigned)(255.0f * ui->opacity)\n"
            "            : (unsigned)(238.0f * ui->opacity);\n"
            "    rect(pixels,width,height,pitch,panel_x,panel_y,panel_w,panel_h,"
            "panel,panel_alpha);"
        )
        if old_panel in text:
            text = text.replace(old_panel, new_panel, 1)
            changed = True
        if changed:
            runtime.write_text(text, encoding="utf-8")
            print("themed the runtime menu presentation")


def copy_sdl3_runtime(prefix: Path, runner: Path) -> None:
    if IS_WINDOWS:
        candidates = list(prefix.rglob("SDL3.dll"))
        if not candidates:
            print(f"warning: SDL3.dll was not found under {prefix}")
            return
        preferred = next(
            (path for path in candidates if "x86_64-w64-mingw32" in path.parts),
            candidates[0],
        )
        target = runner.parent / "SDL3.dll"
        shutil.copy2(preferred, target)
        print(f"SDL3 runtime: {target}")
        return

    if IS_MACOS:
        candidates = list(prefix.rglob("libSDL3*.dylib"))
        preferred = next(
            (path for path in candidates if path.name == "libSDL3.dylib"),
            candidates[0] if candidates else None,
        )
        target_name = "libSDL3.dylib"
    else:
        candidates = list(prefix.rglob("libSDL3.so*"))
        preferred = next(
            (path for path in candidates if path.name == "libSDL3.so.0"),
            candidates[0] if candidates else None,
        )
        target_name = "libSDL3.so.0"
    if preferred is None:
        print(f"warning: an SDL3 shared library was not found under {prefix}")
        return
    target = runner.parent / target_name
    shutil.copy2(preferred, target)
    alias = runner.parent / ("libSDL3.dylib" if IS_MACOS else "libSDL3.so")
    if alias != target and not alias.exists():
        try:
            alias.symlink_to(target_name)
        except OSError:
            shutil.copy2(target, alias)
    print(f"SDL3 runtime: {target}")


def copy_mingw_runtime(toolchain: Path, runner: Path) -> None:
    if not IS_WINDOWS:
        return
    for name in ("libc++.dll", "libunwind.dll", "libwinpthread-1.dll"):
        source = toolchain / name
        if source.is_file():
            target = runner.parent / name
            shutil.copy2(source, target)
            print(f"MinGW runtime: {target}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=DEFAULT_WORK)
    parser.add_argument("--framework", type=Path, default=DEFAULT_FRAMEWORK)
    parser.add_argument("--ui", type=Path, default=DEFAULT_UI)
    parser.add_argument("--toolchain", type=Path)
    parser.add_argument("--jobs", type=int, default=max(1, os.cpu_count() or 2))
    parser.add_argument(
        "--sdl3-prefix",
        type=Path,
        help="SDL3 development prefix; omit for a headless runner",
    )
    args = parser.parse_args(argv)

    work = args.work.resolve()
    framework = args.framework.resolve()
    ui = args.ui.resolve()
    manifest_path = work / "manifest.json"
    if not manifest_path.is_file():
        raise SystemExit(
            f"{manifest_path} is missing; run tools/build_ndsrecomp.py first"
        )
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    rom_sha1 = manifest["rom"]["sha1"]
    title_dir = Path(manifest["generated"])
    platform_dir = Path(manifest["platform_generated"])
    if not title_dir.is_dir() or not platform_dir.is_dir():
        raise SystemExit("generated bank directories are missing; rerun build_ndsrecomp")

    game_config = work / "game.toml"
    if not game_config.is_file():
        game_config.write_text(
            "\n".join(
                [
                    "[game]",
                    f'sha1 = "{rom_sha1}"',
                    "",
                    "[system]",
                    'startup_mode = "automatic"',
                    "",
                    "[cartridge]",
                    'save_type = "flash"',
                    "save_size = 262144",
                    "",
                    "[display]",
                    'screen_layout = "stacked"',
                    "",
                ]
            ),
            encoding="utf-8",
        )

    if not (ui / "src" / "common" / "recomp_runtime_ui.c").is_file():
        raise SystemExit(
            f"recomp-ui not found at {ui}; run "
            "`git submodule update --init --recursive`"
        )

    # Patch a writable copy so an installed app bundle never needs to be
    # modified (macOS installs under /Applications, which is read-only).
    staging = work / "framework"
    framework = stage_source(framework, staging / "ndsrecomp")
    ui = stage_source(ui, staging / "recomp-ui")
    shutil.rmtree(work / "runner", ignore_errors=True)

    toolchain = find_toolchain(args.toolchain)
    check_toolchain(toolchain)
    clang, clangxx = compiler_paths(toolchain)

    apply_runner_patch(framework)
    apply_dispatch_cache_patch(framework)
    apply_bank_compile_patch(framework)
    apply_live_overlay_patch(framework)
    apply_fullscreen_target_patch(framework)
    apply_runtime_menu_patch(framework, ui)
    apply_window_branding_patch(framework)
    apply_window_scale_patch(framework)
    apply_letterbox_patch(framework)
    apply_achievements_patch(framework)
    build_dir = work / "runner"
    configure = [
        "cmake",
        "-S",
        str(framework / "runner"),
        "-B",
        str(build_dir),
        "-G",
        "Ninja",
        # The generated bank directory is globbed by CMake. Its automatic
        # CONFIGURE_DEPENDS verification can loop forever with the bundled
        # CMake/Ninja pair ("build.ninja still dirty"). This script configures
        # explicitly on every build, so the regeneration rule is redundant.
        "-DCMAKE_SUPPRESS_REGENERATION=ON",
        "-DCMAKE_BUILD_TYPE=RelWithDebInfo",
        f"-DCMAKE_C_COMPILER={clang}",
        f"-DCMAKE_CXX_COMPILER={clangxx}",
        "-DNDS_BOOTSTRAP_FIRMWARE=ON",
        "-DNDS_ENABLE_COMPUTE_RENDERER=OFF",
        f"-DNDS_GENERATED_DIR={platform_dir}",
        f"-DNDS_TITLE_BANK_DIR={title_dir}",
        f"-DNDS_TITLE_ROM_SHA1={rom_sha1}",
        f"-DNDS_RECOMP_UI_ROOT={ui}",
    ]
    if args.sdl3_prefix:
        configure += [
            "-DNDS_SDL_BACKEND=SDL3",
            f"-DCMAKE_PREFIX_PATH={args.sdl3_prefix.resolve()}",
        ]
    else:
        configure += ["-DNDS_SDL_BACKEND=NONE"]
    if IS_MACOS:
        configure += ["-DCMAKE_OSX_DEPLOYMENT_TARGET=12.0"]

    env = os.environ.copy()
    env["PATH"] = str(toolchain) + os.pathsep + env.get("PATH", "")
    print("progress 0.560 Configuring the native runner")
    print("configuring runner")
    subprocess.run(configure, check=True, env=env, **no_window())
    print("progress 0.580 Building the native runner")
    print("building nds_runner")
    build = subprocess.Popen(
        [
            "cmake",
            "--build",
            str(build_dir),
            "--target",
            "nds_runner",
            "--parallel",
            str(args.jobs),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        env=env,
        **no_window(),
    )
    assert build.stdout is not None
    for line in build.stdout:
        print(line, end="", flush=True)
        match = re.search(r"\[(\d+)/(\d+)\]", line)
        if match:
            current = int(match.group(1))
            total = max(1, int(match.group(2)))
            progress = 0.580 + 0.400 * current / total
            print(
                f"progress {progress:.3f} Building the native runner "
                f"({current}/{total})"
            )
    if build.wait() != 0:
        raise SystemExit(f"runner build failed with exit code {build.returncode}")

    candidates = [
        build_dir / "nds_runner.exe",
        build_dir / "nds_runner",
        build_dir / "Release" / "nds_runner.exe",
    ]
    runner = next((path for path in candidates if path.is_file()), None)
    if runner is None:
        raise SystemExit(f"nds_runner was not produced under {build_dir}")
    copy_mingw_runtime(toolchain, runner)
    if args.sdl3_prefix:
        copy_sdl3_runtime(args.sdl3_prefix.resolve(), runner)
    build_info = {
        "platform": sys.platform,
        "runner": str(runner),
        "toolchain": str(toolchain),
        "sdl3_prefix": str(args.sdl3_prefix.resolve()) if args.sdl3_prefix else None,
        "built_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    (work / "build-info.json").write_text(
        json.dumps(build_info, indent=2), encoding="utf-8"
    )
    print(f"runner: {runner}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
