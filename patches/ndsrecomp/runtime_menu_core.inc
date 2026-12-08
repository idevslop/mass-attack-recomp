// KMA in-game settings menu (core model).
//
// This file is included inside the runner's anonymous namespace by
// tools/build_runner.py. It owns the items and the value/action callbacks; the
// presentation work lives in runtime_menu_apply.inc, which is included after
// FrontendPresentation is defined.

enum {
    kRuntimeApplyLayout         = 1u << 0,
    kRuntimeApplyWindowScale    = 1u << 1,
    kRuntimeApplyFullscreen     = 1u << 2,
    kRuntimeApplySampleScale    = 1u << 3,
    kRuntimeApplyTextureUpscale = 1u << 4,
    kRuntimeApplyVirtualStylus  = 1u << 5,
    kRuntimeApplyRelativeMouse  = 1u << 6,
};

struct RuntimeMenuState {
    NdsFrontendOptions* options = nullptr;
    bool* running = nullptr;
    bool close_requested = false;
    unsigned apply_flags = 0;
    NdsScreenLayout previous_layout = NdsScreenLayout::Stacked;
    RecompRuntimeUi* ui = nullptr;
};

static const char* const kKmaLayoutChoices[] = {
    "Stacked", "Side by side (one window)", "Separate windows"};
static const char* const kKmaFullscreenChoices[] = {
    "Windowed", "Borderless", "Exclusive"};
static const char* const kKmaTextureChoices[] = {"1x", "2x", "4x"};
static const int kKmaTextureValues[] = {1, 2, 4};
static const char* const kKmaAaChoices[] = {"Off", "2x", "4x", "8x"};
static const int kKmaAaValues[] = {0, 2, 4, 8};

static const char* const kKmaKeyboardChoices[] = {
    "Default", "WASD + J/K/U/I"};
static const char* const kKmaKeyboardLauncherLabels[] = {
    "Default (arrows + Z/X/S/A/Q/W)", "WASD + J/K/U/I"};
static constexpr NdsButtonBindings kKmaKeyboardPresets[] = {
    kNdsDefaultKeys,
    NdsButtonBindings{26, 22, 4, 7, 13, 14, 24, 12, 20, 8, 40, 42},
};

static const char* const kKmaPadChoices[] = {
    "Default", "Left stick", "Stick A/B", "Stick A/B/X/Y",
    "D-pad A/B", "D-pad A/B/X/Y"};
static const char* const kKmaPadLauncherLabels[] = {
    "D-pad + A/B/X/Y (default)",
    "Left stick + A/B/X/Y",
    "Left stick, swap A/B",
    "Left stick, swap A/B and X/Y",
    "D-pad, swap A/B",
    "D-pad, swap A/B and X/Y",
};
static constexpr NdsButtonBindings kKmaPadPresets[] = {
    kNdsDefaultPad,
    NdsButtonBindings{102, 103, 100, 101, 1, 2, 3, 4, 10, 11, 7, 5},
    NdsButtonBindings{102, 103, 100, 101, 2, 1, 3, 4, 10, 11, 7, 5},
    NdsButtonBindings{102, 103, 100, 101, 2, 1, 4, 3, 10, 11, 7, 5},
    NdsButtonBindings{12, 13, 14, 15, 2, 1, 3, 4, 10, 11, 7, 5},
    NdsButtonBindings{12, 13, 14, 15, 2, 1, 4, 3, 10, 11, 7, 5},
};

template <std::size_t N>
static int kma_bindings_index(const NdsButtonBindings& current,
                              const NdsButtonBindings (&presets)[N]) {
    for (std::size_t i = 0; i < N; ++i)
        if (current == presets[i]) return static_cast<int>(i);
    return -1;
}

static std::string kma_json_escape(const std::string& value) {
    std::string out;
    out.reserve(value.size());
    for (char c : value) {
        if (c == '"' || c == '\\') out.push_back('\\');
        out.push_back(c);
    }
    return out;
}

// Flat launcher-settings.json value update. The launcher writes a simple
// top-level object; rewriting one key keeps every other setting (ROM path,
// BIOS folder, ...) untouched.
static void kma_set_json_string(std::string& text, const char* key,
                                const std::string& value) {
    const std::string needle = std::string("\"") + key + "\"";
    const std::string quoted = "\"" + kma_json_escape(value) + "\"";
    const size_t key_pos = text.find(needle);
    if (key_pos != std::string::npos) {
        const size_t colon = text.find(':', key_pos + needle.size());
        if (colon != std::string::npos) {
            size_t start = colon + 1;
            while (start < text.size() &&
                   std::isspace(static_cast<unsigned char>(text[start])))
                ++start;
            if (start < text.size() && text[start] == '"') {
                size_t end = start + 1;
                while (end < text.size()) {
                    if (text[end] == '\\') { end += 2; continue; }
                    if (text[end] == '"') break;
                    ++end;
                }
                if (end < text.size()) {
                    text.replace(start, end - start + 1, quoted);
                    return;
                }
            } else {
                size_t end = start;
                while (end < text.size() && text[end] != ',' &&
                       text[end] != '}' &&
                       !std::isspace(static_cast<unsigned char>(text[end])))
                    ++end;
                text.replace(start, end - start, quoted);
                return;
            }
        }
    }

    size_t close = text.rfind('}');
    if (close == std::string::npos) {
        text = "{\n}\n";
        close = text.rfind('}');
    }
    size_t last = close;
    while (last > 0 && std::isspace(static_cast<unsigned char>(text[last - 1])))
        --last;
    if (last > 0 && text[last - 1] != '{' && text[last - 1] != ',')
        text.insert(last, ",");
    close = text.rfind('}');
    text.insert(close, "\n  \"" + std::string(key) + "\": " + quoted + "\n");
}

static void kma_persist_launcher_settings(const NdsFrontendOptions& options) {
    std::string path = options.runtime_settings_path;
    if (path.empty()) {
        std::error_code cwd_error;
        const auto cwd = std::filesystem::current_path(cwd_error);
        if (cwd_error) return;
        path = (cwd / "launcher-settings.json").string();
    }
    const std::filesystem::path file(path);
    std::error_code error;
    if (!file.parent_path().empty()) {
        std::filesystem::create_directories(file.parent_path(), error);
        if (error) return;
    }

    std::string text;
    {
        std::ifstream in(file);
        std::string line;
        while (std::getline(in, line)) {
            text += line;
            text += '\n';
        }
    }
    if (text.find('{') == std::string::npos) text = "{\n}\n";

    const char* layout = options.screen_layout == NdsScreenLayout::Separate
        ? "separate"
        : options.screen_layout == NdsScreenLayout::SideBySide
            ? "side_by_side" : "stacked";
    const char* fullscreen = nds_fullscreen_mode_name(options.fullscreen);
    kma_set_json_string(text, "layout", layout);
    const uint8_t fallback_scale =
        options.window_scale ? options.window_scale : 2;
    kma_set_json_string(text, "window_scale",
                        std::to_string(fallback_scale));
    kma_set_json_string(text, "window_scale_top",
                        std::to_string(options.window_scale_top
                                           ? options.window_scale_top
                                           : fallback_scale));
    kma_set_json_string(text, "window_scale_bottom",
                        std::to_string(options.window_scale_bottom
                                           ? options.window_scale_bottom
                                           : fallback_scale));
    kma_set_json_string(text, "fullscreen", fullscreen ? fullscreen : "off");
    kma_set_json_string(text, "supersampling",
                        std::to_string(options.supersampling));
    kma_set_json_string(text, "texture_upscale",
                        std::to_string(options.texture_upscale));
    kma_set_json_string(text, "antialiasing",
                        std::to_string(options.antialiasing));
    kma_set_json_string(text, "virtual_stylus",
                        options.virtual_stylus.enabled ? "on" : "off");

    const int keyboard = kma_bindings_index(options.keyboard_bindings,
                                            kKmaKeyboardPresets);
    const int pad = kma_bindings_index(options.gamepad_bindings,
                                       kKmaPadPresets);
    kma_set_json_string(
        text, "keyboard_bindings",
        keyboard == 0 ? "" : nds_format_bindings(options.keyboard_bindings));
    kma_set_json_string(
        text, "gamepad_bindings",
        pad == 0 ? "" : nds_format_bindings(options.gamepad_bindings));
    kma_set_json_string(
        text, "keyboard_preset",
        keyboard >= 0 ? kKmaKeyboardLauncherLabels[keyboard] : "Custom");
    kma_set_json_string(
        text, "pad_preset",
        pad >= 0 ? kKmaPadLauncherLabels[pad] : "Custom");

    std::ofstream out(file, std::ios::trunc);
    if (out) out << text;
}

int runtime_menu_get_value(void* context, const RecompRuntimeUiItem* item,
                           int* value_out) {
    auto* state = static_cast<RuntimeMenuState*>(context);
    if (!state || !state->options || !item || !value_out) return 0;
    const NdsFrontendOptions& options = *state->options;
    const char* key = item->key ? item->key : "";
    if (std::strcmp(key, "display.layout") == 0) {
        *value_out = options.screen_layout == NdsScreenLayout::Separate
            ? 2
            : options.screen_layout == NdsScreenLayout::SideBySide ? 1 : 0;
        return 1;
    }
    if (std::strcmp(key, "display.window_scale") == 0) {
        *value_out = options.window_scale ? options.window_scale : 2;
        return 1;
    }
    if (std::strcmp(key, "display.window_scale_top") == 0) {
        *value_out = options.window_scale_top
            ? options.window_scale_top
            : (options.window_scale ? options.window_scale : 2);
        return 1;
    }
    if (std::strcmp(key, "display.window_scale_bottom") == 0) {
        *value_out = options.window_scale_bottom
            ? options.window_scale_bottom
            : (options.window_scale ? options.window_scale : 2);
        return 1;
    }
    if (std::strcmp(key, "display.fullscreen") == 0) {
        *value_out = static_cast<int>(options.fullscreen);
        return 1;
    }
    if (std::strcmp(key, "display.supersampling") == 0) {
        *value_out = options.supersampling;
        return 1;
    }
    if (std::strcmp(key, "display.texture_upscale") == 0) {
        *value_out = options.texture_upscale;
        return 1;
    }
    if (std::strcmp(key, "display.antialiasing") == 0) {
        *value_out = options.antialiasing;
        return 1;
    }
    if (std::strcmp(key, "input.virtual_stylus") == 0) {
        *value_out = options.virtual_stylus.enabled ? 1 : 0;
        return 1;
    }
    if (std::strcmp(key, "input.relative_mouse") == 0) {
        *value_out = options.relative_mouse_touch ? 1 : 0;
        return 1;
    }
    if (std::strcmp(key, "input.mouse_sensitivity") == 0) {
        *value_out = options.relative_mouse_sensitivity;
        return 1;
    }
    if (std::strcmp(key, "input.keyboard_layout") == 0) {
        const int index = kma_bindings_index(options.keyboard_bindings,
                                             kKmaKeyboardPresets);
        *value_out = index < 0 ? 0 : index;
        return 1;
    }
    if (std::strcmp(key, "input.controller_layout") == 0) {
        const int index = kma_bindings_index(options.gamepad_bindings,
                                             kKmaPadPresets);
        *value_out = index < 0 ? 0 : index;
        return 1;
    }
    return 0;
}

int runtime_menu_set_value(void* context, const RecompRuntimeUiItem* item,
                           int value) {
    auto* state = static_cast<RuntimeMenuState*>(context);
    if (!state || !state->options || !item) return 0;
    NdsFrontendOptions& options = *state->options;
    const char* key = item->key ? item->key : "";
    if (std::strcmp(key, "display.layout") == 0) {
        if (value < 0 || value > 2) return 0;
        state->previous_layout = options.screen_layout;
        options.screen_layout = value == 2 ? NdsScreenLayout::Separate
            : value == 1 ? NdsScreenLayout::SideBySide
                         : NdsScreenLayout::Stacked;
        state->apply_flags |= kRuntimeApplyLayout;
        return 1;
    }
    if (std::strcmp(key, "display.window_scale") == 0) {
        if (value < 1 || value > 8) return 0;
        options.window_scale = static_cast<uint8_t>(value);
        state->apply_flags |= kRuntimeApplyWindowScale;
        return 1;
    }
    if (std::strcmp(key, "display.window_scale_top") == 0) {
        if (value < 1 || value > 8) return 0;
        options.window_scale_top = static_cast<uint8_t>(value);
        state->apply_flags |= kRuntimeApplyWindowScale;
        return 1;
    }
    if (std::strcmp(key, "display.window_scale_bottom") == 0) {
        if (value < 1 || value > 8) return 0;
        options.window_scale_bottom = static_cast<uint8_t>(value);
        state->apply_flags |= kRuntimeApplyWindowScale;
        return 1;
    }
    if (std::strcmp(key, "display.fullscreen") == 0) {
        if (value < 0 || value > 2) return 0;
        options.fullscreen = static_cast<NdsFullscreenMode>(value);
        state->apply_flags |= kRuntimeApplyFullscreen;
        return 1;
    }
    if (std::strcmp(key, "display.supersampling") == 0) {
        if (value < 1 || value > 4) return 0;
        options.supersampling = static_cast<uint8_t>(value);
        state->apply_flags |= kRuntimeApplySampleScale;
        return 1;
    }
    if (std::strcmp(key, "display.texture_upscale") == 0) {
        if (value != 1 && value != 2 && value != 4) return 0;
        options.texture_upscale = static_cast<uint8_t>(value);
        state->apply_flags |= kRuntimeApplyTextureUpscale;
        return 1;
    }
    if (std::strcmp(key, "display.antialiasing") == 0) {
        if (value != 0 && value != 2 && value != 4 && value != 8) return 0;
        options.antialiasing = static_cast<uint8_t>(value);
        state->apply_flags |= kRuntimeApplySampleScale;
        return 1;
    }
    if (std::strcmp(key, "input.virtual_stylus") == 0) {
        options.virtual_stylus.enabled = value != 0;
        state->apply_flags |= kRuntimeApplyVirtualStylus;
        return 1;
    }
    if (std::strcmp(key, "input.relative_mouse") == 0) {
        options.relative_mouse_touch = value != 0;
        state->apply_flags |= kRuntimeApplyRelativeMouse;
        return 1;
    }
    if (std::strcmp(key, "input.mouse_sensitivity") == 0) {
        if (value < 10 || value > 400) return 0;
        options.relative_mouse_sensitivity = static_cast<uint16_t>(value);
        return 1;
    }
    if (std::strcmp(key, "input.keyboard_layout") == 0) {
        constexpr int count =
            static_cast<int>(sizeof(kKmaKeyboardPresets) /
                             sizeof(kKmaKeyboardPresets[0]));
        if (value < 0 || value >= count) return 0;
        options.keyboard_bindings = kKmaKeyboardPresets[value];
        return 1;
    }
    if (std::strcmp(key, "input.controller_layout") == 0) {
        constexpr int count =
            static_cast<int>(sizeof(kKmaPadPresets) /
                             sizeof(kKmaPadPresets[0]));
        if (value < 0 || value >= count) return 0;
        options.gamepad_bindings = kKmaPadPresets[value];
        options.custom_gamepad_bindings = value != 0;
        return 1;
    }
    return 0;
}

int runtime_menu_run_action(void* context, const RecompRuntimeUiItem* item) {
    auto* state = static_cast<RuntimeMenuState*>(context);
    if (!state || !item) return 0;
    if (std::strcmp(item->key, "system.resume") == 0) {
        state->close_requested = true;
        return 1;
    }
    if (std::strcmp(item->key, "system.quit") == 0) {
        if (state->running) *state->running = false;
        return 1;
    }
    return 0;
}

int runtime_menu_is_visible(void* context, const RecompRuntimeUiItem* item) {
    auto* state = static_cast<RuntimeMenuState*>(context);
    if (!state || !state->options || !item) return 1;
    const char* key = item->key ? item->key : "";
    const bool separate =
        state->options->screen_layout == NdsScreenLayout::Separate;
    if (std::strcmp(key, "display.window_scale") == 0)
        return separate ? 0 : 1;
    if (std::strcmp(key, "display.window_scale_top") == 0 ||
        std::strcmp(key, "display.window_scale_bottom") == 0)
        return separate ? 1 : 0;
    return 1;
}

int runtime_menu_is_enabled(void* context, const RecompRuntimeUiItem* item) {
    auto* state = static_cast<RuntimeMenuState*>(context);
    if (!state || !state->options || !item) return 0;
    const char* key = item->key ? item->key : "";
    if (std::strcmp(key, "input.mouse_sensitivity") == 0)
        return state->options->relative_mouse_touch ? 1 : 0;
    const bool separate =
        state->options->screen_layout == NdsScreenLayout::Separate;
    if (std::strcmp(key, "display.window_scale") == 0)
        return separate ? 0 : 1;
    if (std::strcmp(key, "display.window_scale_top") == 0 ||
        std::strcmp(key, "display.window_scale_bottom") == 0)
        return separate ? 1 : 0;
    return 1;
}

void runtime_menu_save(void* context) {
    auto* state = static_cast<RuntimeMenuState*>(context);
    if (!state || !state->options) return;
    kma_persist_launcher_settings(*state->options);
}

RecompRuntimeUi* kma_create_runtime_menu(RuntimeMenuState& state) {
    static const RecompRuntimeUiItem items[] = {
        {"display.layout", "Display", "Screen layout",
         "Stacked, one-window side by side, or separate windows.",
         RECOMP_RUNTIME_UI_CHOICE,
         0, 2, 1, kKmaLayoutChoices, 3, nullptr},
        {"display.window_scale", "Display", "Window scale",
         "Stacked-layout window size.", RECOMP_RUNTIME_UI_INT,
         1, 4, 1, nullptr, 0, nullptr},
        {"display.window_scale_top", "Display", "Top scale",
         "Separate-layout top size.", RECOMP_RUNTIME_UI_INT,
         1, 4, 1, nullptr, 0, nullptr},
        {"display.window_scale_bottom", "Display", "Bottom scale",
         "Separate-layout bottom size.", RECOMP_RUNTIME_UI_INT,
         1, 4, 1, nullptr, 0, nullptr},
        {"display.fullscreen", "Display", "Fullscreen",
         "Windowed or fullscreen.", RECOMP_RUNTIME_UI_CHOICE,
         0, 2, 1, kKmaFullscreenChoices, 3, nullptr},
        {"display.supersampling", "Display", "Supersampling",
         "Higher internal sample scale.", RECOMP_RUNTIME_UI_INT,
         1, 4, 1, nullptr, 0, nullptr},
        {"display.texture_upscale", "Display", "Texture upscale",
         "Sharper decoded textures.", RECOMP_RUNTIME_UI_CHOICE,
         1, 4, 1, kKmaTextureChoices, 3, kKmaTextureValues},
        {"display.antialiasing", "Display", "Anti-aliasing",
         "Smoother 3D edges.", RECOMP_RUNTIME_UI_CHOICE,
         0, 8, 1, kKmaAaChoices, 4, kKmaAaValues},

        {"input.virtual_stylus", "Controls", "Virtual stylus",
         "Keyboard or pad touch pointer.", RECOMP_RUNTIME_UI_BOOL,
         0, 1, 1, nullptr, 0, nullptr},
        {"input.relative_mouse", "Controls", "Mouse touch",
         "Relative mouse touch input.", RECOMP_RUNTIME_UI_BOOL,
         0, 1, 1, nullptr, 0, nullptr},
        {"input.mouse_sensitivity", "Controls", "Mouse sensitivity",
         "Relative pointer speed.", RECOMP_RUNTIME_UI_INT,
         10, 400, 10, nullptr, 0, nullptr},
        {"input.keyboard_layout", "Controls", "Keyboard layout",
         "L/R/Start preset (others unused).", RECOMP_RUNTIME_UI_CHOICE,
         0, 1, 1, kKmaKeyboardChoices, 2, nullptr},
        {"input.controller_layout", "Controls", "Controller layout",
         "L/R/Start preset (others unused).", RECOMP_RUNTIME_UI_CHOICE,
         0, 5, 1, kKmaPadChoices, 6, nullptr},

        {"system.resume", "System", "Resume game",
         "Close settings and return.", RECOMP_RUNTIME_UI_ACTION,
         0, 0, 0, nullptr, 0, nullptr},
        {"system.quit", "System", "Quit",
         "Close the runner.", RECOMP_RUNTIME_UI_ACTION,
         0, 0, 0, nullptr, 0, nullptr},
    };

    RecompRuntimeUiConfig config{};
    config.title = "MASS ATTACK RECOMP";
    config.subtitle = "SETTINGS";
    config.items = items;
    config.item_count = sizeof(items) / sizeof(items[0]);
    config.callbacks.context = &state;
    config.callbacks.get_value = runtime_menu_get_value;
    config.callbacks.set_value = runtime_menu_set_value;
    config.callbacks.run_action = runtime_menu_run_action;
    config.callbacks.is_enabled = runtime_menu_is_enabled;
    config.callbacks.is_visible = runtime_menu_is_visible;
    config.callbacks.save = runtime_menu_save;
    config.theme = "kirby";
    config.accept_label = "A / Enter";
    config.back_label = "B / Backspace";
    config.navigation_flags = RECOMP_RUNTIME_UI_NAVIGATION_SKIP_DISABLED;
#if defined(RECOMP_RUNTIME_UI_HAS_CARD_LAYOUT)
    config.presentation_flags |=
        RECOMP_RUNTIME_UI_PRESENTATION_CARD_LAYOUT;
#endif

    RecompRuntimeUi* ui = recomp_runtime_ui_create(&config);
    state.ui = ui;
    return ui;
}
