#!/usr/bin/env python3
"""Tests for the themed in-game settings menu patch."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import build_runner  # noqa: E402

FRONTEND = '''#include "frontend.h"
constexpr const char* kRuntimeMouseSensitivityKey =
    "input.mouse_sensitivity";
struct RuntimeMenuState {
    NdsFrontendOptions* options = nullptr;
    bool* running = nullptr;
    bool close_requested = false;
};
void runtime_menu_save(void* context) {}
bool runtime_menu_key_input(SDL_Scancode scancode,
                            RecompRuntimeUiInput* input) {
    return false;
}
int frame() {
    RuntimeMenuState runtime_menu_state{&options, &running, false};
    static const RecompRuntimeUiItem runtime_menu_items[] = {
        {kRuntimeMouseSensitivityKey, "Input", "Mouse sensitivity",
         "Prime Controls relative aim speed.",
         RECOMP_RUNTIME_UI_INT, 10, 400, 1, nullptr, 0, nullptr},
    };
    RecompRuntimeUiConfig runtime_menu_config{};
    runtime_menu_config.title = "Metroid Prime Hunters";
    RecompRuntimeUi* runtime_ui =
        recomp_runtime_ui_create(&runtime_menu_config);
    if (!runtime_ui) {
        std::fprintf(stderr, "unavailable\\n");
    }
    const bool virtual_stylus_available =
        false;
    const int bottom_logical_width = presentation.separate
        ? 1 : 2;
    const int bottom_content_left = 0;
    const int top_content_left = presentation.separate
        ? 0 : 1;
    const NdsLogicalRect stacked_top_screen{
        0, 0, 0, 0};
    const NdsLogicalRect stacked_bottom_touch{
        0, 0, 0, 0};
        if (focus_release_pending) {
            if (!any_presentation_window_focused()) {
                release_relative_mouse();
                clear_tab_turbo();
            }
            focus_release_pending = false;
        }
}
} // namespace

int nds_run_interactive_frontend(const NdsFrontendOptions& initial_options) {
}
'''

THEME = '''static inline LauncherTheme launcher_theme_default(void) { return {}; }
// Pick a built-in theme by name ("psx" -> PlayStation).
static inline LauncherTheme launcher_theme_by_name(const char* name) {
    return launcher_theme_default();
}
'''

RUNTIME = '''void render(void) {
    rect(pixels,width,height,pitch,panel_x,panel_y,panel_w,panel_h,panel,
         (unsigned)(238.0f * ui->opacity));
    outline(pixels,width,height,pitch,panel_x,panel_y,panel_w,panel_h,
            scale,accent);
    const char *help = "UP/DOWN SELECT  LEFT/RIGHT CHANGE  ENTER ACCEPT";
}
'''

CARD_HEADER = '''#define RECOMP_RUNTIME_UI_HAS_TEXT 1

enum {
    RECOMP_RUNTIME_UI_PRESENTATION_TOUCH_FRIENDLY = UINT32_C(1) << 0,
};
'''

CARD_RUNTIME = '''void recomp_runtime_ui_render_argb8888(RecompRuntimeUi *ui, void *pixels,
                                       int width, int height, int pitch) {
    if (!ui || !pixels || width <= 0 || height <= 0 || pitch < width * 4)
        return;
    if (!ui->open) return;
    LauncherTheme theme = launcher_theme_by_name(ui->config.theme);
}
'''

FULLSCREEN_FRONTEND = '''struct FrontendPresentation {
    bool separate = false;
    SDL_Window* windows[2]{};
};

bool set_window_fullscreen(SDL_Window* window, NdsFullscreenMode mode) {
    return true;
}

bool create_presentation(const NdsFrontendOptions& options,
                         FrontendPresentation& presentation) {
    // Fullscreen is applied only after both separate-layout windows have their
    // final placement. The primary combined/top window is deliberately the
    // sole target so the separate touch window remains usable.
    if (!set_window_fullscreen(presentation.windows[0], options.fullscreen)) {
        std::fprintf(stderr, "[sdl] fullscreen (%s) failed: %s\\n",
                     nds_fullscreen_mode_name(options.fullscreen),
                     SDL_GetError());
        destroy_presentation(presentation);
        return false;
    }
    return true;
}
'''


class RuntimeMenuPatchTests(unittest.TestCase):
    def test_shipped_patch_has_the_saves_page(self) -> None:
        # The desktop build replaces the framework copy with this file, so a
        # Saves section that only exists in the submodule never ships.
        text = (
            Path(__file__).resolve().parent.parent
            / "patches"
            / "ndsrecomp"
            / "runtime_menu_core.inc"
        ).read_text(encoding="utf-8")
        for key in (
            "saves.slot",
            "saves.save",
            "saves.load",
            "saves.autosave",
            "saves.autoload",
        ):
            self.assertIn(key, text)
        self.assertIn("kma_refresh_savestate_slot_labels", text)
        self.assertIn("runtime_menu_visibility_changed", text)
        self.assertIn('"autosave"', text)
        self.assertIn('"autoload"', text)

    def test_patch_is_idempotent_and_installs_the_menu(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            framework = root / "third_party" / "ndsrecomp"
            src = framework / "runner" / "src"
            src.mkdir(parents=True)
            frontend = src / "frontend.cpp"
            frontend.write_text(FRONTEND, encoding="utf-8")

            ui = root / "third_party" / "recomp-ui"
            (ui / "src" / "common").mkdir(parents=True)
            (ui / "src" / "common" / "launcher_theme.h").write_text(
                THEME, encoding="utf-8"
            )
            (ui / "src" / "common" / "recomp_runtime_ui.c").write_text(
                RUNTIME, encoding="utf-8"
            )

            build_runner.apply_runtime_menu_patch(framework, ui)
            first = frontend.read_text(encoding="utf-8")
            build_runner.apply_runtime_menu_patch(framework, ui)
            second = frontend.read_text(encoding="utf-8")

            self.assertEqual(first, second)
            self.assertIn('#include "runtime_menu_core.inc"', first)
            self.assertIn('#include "runtime_menu_apply.inc"', first)
            self.assertIn("kma_create_runtime_menu(runtime_menu_state)", first)
            self.assertNotIn("Metroid Prime Hunters", first)
            self.assertIn("bool virtual_stylus_available =", first)
            self.assertEqual(
                first.count("kma_apply_runtime_menu_settings("), 1
            )
            self.assertTrue((src / "runtime_menu_core.inc").is_file())
            self.assertTrue((src / "runtime_menu_apply.inc").is_file())

            theme = (ui / "src" / "common" / "launcher_theme.h").read_text(
                encoding="utf-8"
            )
            self.assertIn("launcher_theme_kirby", theme)
            runtime = (ui / "src" / "common" / "recomp_runtime_ui.c").read_text(
                encoding="utf-8"
            )
            self.assertIn('strcmp(ui->config.theme, "kirby")', runtime)
            self.assertIn("UP/DOWN  LEFT/RIGHT  ENTER", runtime)

    def test_card_layout_patch_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            ui = Path(folder) / "third_party" / "recomp-ui"
            (ui / "src" / "common").mkdir(parents=True)
            (ui / "src" / "common" / "launcher_theme.h").write_text(
                THEME, encoding="utf-8")
            header = ui / "src" / "recomp_runtime_ui.h"
            header.write_text(CARD_HEADER, encoding="utf-8")
            runtime = ui / "src" / "common" / "recomp_runtime_ui.c"
            runtime.write_text(CARD_RUNTIME, encoding="utf-8")

            build_runner.apply_recomp_ui_patch(ui)
            first_header = header.read_text(encoding="utf-8")
            first_runtime = runtime.read_text(encoding="utf-8")
            build_runner.apply_recomp_ui_patch(ui)
            second_header = header.read_text(encoding="utf-8")
            second_runtime = runtime.read_text(encoding="utf-8")

            self.assertEqual(first_header, second_header)
            self.assertEqual(first_runtime, second_runtime)
            self.assertIn("RECOMP_RUNTIME_UI_PRESENTATION_CARD_LAYOUT",
                          first_header)
            self.assertIn("#define RECOMP_RUNTIME_UI_HAS_CARD_LAYOUT 1",
                          first_header)
            self.assertIn('#include "runtime_menu_card_argb.inc"',
                          first_runtime)
            self.assertEqual(
                first_runtime.count("recomp_runtime_ui_render_card_argb("), 1)
            inc = ui / "src" / "common" / "runtime_menu_card_argb.inc"
            self.assertTrue(inc.is_file())
            self.assertIn("static void recomp_runtime_ui_render_card_argb",
                          inc.read_text(encoding="utf-8"))

    def test_saves_grid_hooks_and_renderer_are_installed(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            framework = root / "third_party" / "ndsrecomp"
            src = framework / "runner" / "src"
            src.mkdir(parents=True)
            grid_snippets = """
const uint32_t* overlay() {
    recomp_runtime_ui_render_argb8888(
        ui, surface.data(), width, height, width * sizeof(uint32_t));
    return surface.data();
}
void keys() {
    if (true) {
                if (known && runtime_ui &&
                    recomp_runtime_ui_handle_input(
                        runtime_ui, menu_input, event.type == SDL_KEYDOWN,
                        event.key.repeat)) {
                    finish_runtime_menu_input(was_open);
                    continue;
                }
    }
}
void pad() {
    if (true) {
                if (runtime_menu_controller_input(button, &menu_input) &&
                    runtime_ui &&
                    recomp_runtime_ui_handle_input(
                        runtime_ui, menu_input,
                        event.type == SDL_CONTROLLERBUTTONDOWN, false)) {
                    finish_runtime_menu_input(was_open);
                    continue;
                }
    }
}
} // namespace
"""
            frontend = src / "frontend.cpp"
            frontend.write_text(
                FRONTEND.replace("} // namespace\n", grid_snippets, 1),
                encoding="utf-8",
            )

            ui = root / "third_party" / "recomp-ui"
            (ui / "src" / "common").mkdir(parents=True)
            (ui / "src" / "common" / "launcher_theme.h").write_text(
                THEME, encoding="utf-8"
            )
            (ui / "src" / "common" / "recomp_runtime_ui.c").write_text(
                CARD_RUNTIME, encoding="utf-8"
            )
            header = ui / "src" / "recomp_runtime_ui.h"
            header.write_text(
                CARD_HEADER + "\n#ifdef __cplusplus\n}\n#endif\n",
                encoding="utf-8",
            )

            build_runner.apply_runtime_menu_patch(framework, ui)
            first_frontend = frontend.read_text(encoding="utf-8")
            build_runner.apply_runtime_menu_patch(framework, ui)
            second_frontend = frontend.read_text(encoding="utf-8")
            self.assertEqual(first_frontend, second_frontend)
            self.assertEqual(
                first_frontend.count("kma_runtime_menu_grid_input("), 2
            )
            self.assertEqual(
                first_frontend.count("kma_runtime_menu_grid_sync("), 2
            )
            self.assertIn(
                "kma_runtime_menu_render_argb8888(", first_frontend
            )
            self.assertNotIn(
                "    recomp_runtime_ui_render_argb8888(\n"
                "        ui, surface.data()",
                first_frontend,
            )

            inc = ui / "src" / "common" / "runtime_menu_saves_grid_argb.inc"
            self.assertTrue(inc.is_file())
            runtime = (ui / "src" / "common" / "recomp_runtime_ui.c").read_text(
                encoding="utf-8"
            )
            self.assertIn('#include "runtime_menu_saves_grid_argb.inc"',
                          runtime)
            header_text = header.read_text(encoding="utf-8")
            self.assertIn("RECOMP_RUNTIME_UI_HAS_SAVES_GRID", header_text)
            self.assertIn("recomp_runtime_ui_render_saves_grid_argb",
                          header_text)

    def test_fullscreen_targets_bottom_window_in_separate_mode(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            framework = Path(folder) / "third_party" / "ndsrecomp"
            src = framework / "runner" / "src"
            src.mkdir(parents=True)
            frontend = src / "frontend.cpp"
            frontend.write_text(FULLSCREEN_FRONTEND, encoding="utf-8")

            build_runner.apply_fullscreen_target_patch(framework)
            first = frontend.read_text(encoding="utf-8")
            build_runner.apply_fullscreen_target_patch(framework)
            second = frontend.read_text(encoding="utf-8")

            self.assertEqual(first, second)
            self.assertIn(
                "fullscreen_target(const FrontendPresentation& presentation)",
                first)
            self.assertIn("return presentation.windows[1];", first)
            self.assertIn(
                "SDL_Window* fullscreen_window = fullscreen_target(presentation);",
                first,
            )
            self.assertIn("SDL_RaiseWindow(fullscreen_window);", first)
            self.assertEqual(first.count("fullscreen_target("), 2)


if __name__ == "__main__":
    unittest.main()
