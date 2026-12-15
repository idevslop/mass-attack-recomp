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

// Saves grid: AUTO (slot 0) plus the nine user slots 1..9, matching the
// Android grid. Previews are the "KMA1" thumbnail files the runner writes
// beside each slot (.preview): a 12-byte header (magic, width, height)
// followed by ARGB8888 words.
static constexpr int kKmaSaveSlotsShown = 10;
static constexpr uint32_t kKmaPreviewMagic = 0x4B4D4131u;

struct KmaSlotPreview {
    bool exists = false;
    bool has_preview = false;
    bool stat_valid = false;
    std::uintmax_t preview_size = 0;
    std::filesystem::file_time_type preview_mtime{};
    int width = 0;
    int height = 0;
    std::vector<uint32_t> pixels;
};

struct RuntimeMenuState {
    NdsFrontendOptions* options = nullptr;
    bool* running = nullptr;
    bool close_requested = false;
    unsigned apply_flags = 0;
    unsigned save_slot = 1;
    NdsScreenLayout previous_layout = NdsScreenLayout::Stacked;
    RecompRuntimeUi* ui = nullptr;

    bool saves_grid_active = false;
    int saves_focus = 0;           // 0 = tiles, 1 = autosave row, 2 = autoload
    int saves_selected = 1;        // tile index 0..9 while focus == 0
    bool saves_dialog = false;
    int saves_dialog_selected = 0;
    char saves_dialog_title[32] = {};
    const char* saves_dialog_actions[3] = {};
    int saves_dialog_action_count = 0;
    char saves_status[48] = {};
    unsigned saves_status_frames = 0;
    KmaSlotPreview saves_previews[kKmaSaveSlotsShown];
};

static void kma_persist_launcher_settings(const NdsFrontendOptions& options);
static RuntimeMenuState* g_kma_runtime_menu_state = nullptr;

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

// Slot picker labels. The shared runtime UI has no cell renderer, so the
// value column of the slot row is the only place that can tell the player
// which slots hold a state. Slot 0 is the reserved autosave. Labels are
// rebuilt from the slot metadata while the Saves page draws, so a save that
// completes with the menu open shows up without reopening it.
static char kKmaSlotLabels[NDS_SAVESTATE_SLOT_COUNT + 1][64];
static const char* kKmaSlotChoices[NDS_SAVESTATE_SLOT_COUNT + 1] = {};

static void kma_refresh_savestate_slot_labels(
    const NdsFrontendOptions& options) {
    for (unsigned slot = 0; slot <= NDS_SAVESTATE_SLOT_COUNT; ++slot) {
        const NdsSavestateSlotMetadata metadata =
            nds_savestate_slot_metadata(options.savestate_directory, slot);
        char* label = kKmaSlotLabels[slot];
        if (slot == NDS_SAVESTATE_AUTOSAVE_SLOT) {
            std::snprintf(label, sizeof(kKmaSlotLabels[slot]), "Auto - %s",
                          metadata.exists ? "saved" : "empty");
        } else {
            std::snprintf(label, sizeof(kKmaSlotLabels[slot]), "%u - %s", slot,
                          metadata.exists ? "saved" : "empty");
        }
        kKmaSlotChoices[slot] = label;
    }
}

// ── Saves grid model ─────────────────────────────────────────────────
static void kma_refresh_saves_previews(RuntimeMenuState& state) {
    if (!state.options) return;
    const std::string& dir = state.options->savestate_directory;
    for (int slot = 0; slot < kKmaSaveSlotsShown; ++slot) {
        KmaSlotPreview& preview = state.saves_previews[slot];
        preview.exists = !dir.empty() &&
            nds_savestate_slot_metadata(dir, static_cast<unsigned>(slot))
                .exists;
        char name[32];
        std::snprintf(name, sizeof(name), "slot%02d.preview", slot);
        bool file_present = false;
        std::uintmax_t file_size = 0;
        std::filesystem::file_time_type file_time{};
        if (!dir.empty()) {
            const std::filesystem::path path =
                std::filesystem::path(dir) / name;
            std::error_code ec;
            if (std::filesystem::is_regular_file(path, ec) && !ec) {
                file_present = true;
                file_size = std::filesystem::file_size(path, ec);
                if (ec) file_size = 0;
                file_time = std::filesystem::last_write_time(path, ec);
                if (ec) file_time = {};
            }
        }
        if (!file_present) {
            preview.has_preview = false;
            preview.stat_valid = false;
            preview.pixels.clear();
            preview.width = preview.height = 0;
            continue;
        }
        if (preview.stat_valid && preview.has_preview &&
            preview.preview_size == file_size &&
            preview.preview_mtime == file_time)
            continue;
        preview.stat_valid = true;
        preview.preview_size = file_size;
        preview.preview_mtime = file_time;
        preview.has_preview = false;
        preview.pixels.clear();
        preview.width = preview.height = 0;
        if (file_size < 12 || file_size > (4u << 20)) continue;
        const std::string path =
            (std::filesystem::path(dir) / name).string();
        std::FILE* file = std::fopen(path.c_str(), "rb");
        if (!file) continue;
        uint32_t header[3] = {};
        bool ok = std::fread(header, sizeof(uint32_t), 3, file) == 3 &&
                  header[0] == kKmaPreviewMagic;
        const uint32_t w = ok ? header[1] : 0;
        const uint32_t h = ok ? header[2] : 0;
        if (ok && (w == 0 || h == 0 || w > 1024 || h > 1024 ||
                   static_cast<uint64_t>(w) * h > (1u << 20) ||
                   file_size != 12u +
                       static_cast<uint64_t>(w) * h * sizeof(uint32_t)))
            ok = false;
        if (ok) {
            preview.pixels.resize(static_cast<size_t>(w) * h);
            ok = std::fread(preview.pixels.data(), sizeof(uint32_t),
                            preview.pixels.size(), file) ==
                 preview.pixels.size();
        }
        std::fclose(file);
        if (ok) {
            preview.width = static_cast<int>(w);
            preview.height = static_cast<int>(h);
            preview.has_preview = true;
        } else {
            preview.pixels.clear();
        }
    }
}

static void kma_saves_set_status(RuntimeMenuState& state, const char* text) {
    std::snprintf(state.saves_status, sizeof(state.saves_status), "%s",
                  text ? text : "");
    state.saves_status_frames = 150;
}

static void kma_saves_toggle(RuntimeMenuState& state, int focus) {
    if (focus == 1)
        nds_frontend_set_autosave_enabled(!nds_frontend_autosave_enabled());
    else if (focus == 2)
        nds_frontend_set_autoload_enabled(!nds_frontend_autoload_enabled());
    else
        return;
    if (state.options) kma_persist_launcher_settings(*state.options);
}

static const char* const kKmaActionSave = "SAVE STATE";
static const char* const kKmaActionLoad = "LOAD STATE";
static const char* const kKmaActionCancel = "CANCEL";

static void kma_saves_open_dialog(RuntimeMenuState& state) {
    const int slot = state.saves_selected;
    const bool exists = slot >= 0 && slot < kKmaSaveSlotsShown &&
                        state.saves_previews[slot].exists;
    if (slot == 0)
        std::snprintf(state.saves_dialog_title,
                      sizeof(state.saves_dialog_title), "AUTO SLOT");
    else
        std::snprintf(state.saves_dialog_title,
                      sizeof(state.saves_dialog_title), "SLOT %d", slot);
    int count = 0;
    if (slot != 0) state.saves_dialog_actions[count++] = kKmaActionSave;
    if (exists) state.saves_dialog_actions[count++] = kKmaActionLoad;
    state.saves_dialog_actions[count++] = kKmaActionCancel;
    state.saves_dialog_action_count = count;
    state.saves_dialog_selected = 0;
    state.saves_dialog = true;
}

static void kma_saves_run_dialog_action(RuntimeMenuState& state) {
    if (!state.saves_dialog || state.saves_dialog_selected < 0 ||
        state.saves_dialog_selected >= state.saves_dialog_action_count)
        return;
    const char* action =
        state.saves_dialog_actions[state.saves_dialog_selected];
    const unsigned slot = static_cast<unsigned>(state.saves_selected);
    if (std::strcmp(action, kKmaActionSave) == 0) {
        state.save_slot = slot;
        nds_frontend_request_savestate(0, slot);
        kma_saves_set_status(state, "SAVING STATE...");
        state.saves_dialog = false;
    } else if (std::strcmp(action, kKmaActionLoad) == 0) {
        state.save_slot = slot;
        nds_frontend_request_savestate(1, slot);
        state.saves_dialog = false;
        state.saves_grid_active = false;
        state.close_requested = true;
    } else {
        state.saves_dialog = false;
    }
}

static void kma_fill_saves_grid_model(
    RuntimeMenuState& state, RecompRuntimeUiSavesGrid& model,
    RecompRuntimeUiSavesSlot (&slots)[kKmaSaveSlotsShown]) {
    kma_refresh_saves_previews(state);
    for (int i = 0; i < kKmaSaveSlotsShown; ++i) {
        const KmaSlotPreview& preview = state.saves_previews[i];
        slots[i].exists = preview.exists ? 1 : 0;
        slots[i].is_auto = i == 0 ? 1 : 0;
        slots[i].preview_width = preview.has_preview ? preview.width : 0;
        slots[i].preview_height = preview.has_preview ? preview.height : 0;
        slots[i].preview = preview.has_preview ? preview.pixels.data() : nullptr;
    }
    model.slots = slots;
    model.slot_count = kKmaSaveSlotsShown;
    model.selected = state.saves_selected;
    model.focus = state.saves_focus;
    model.autosave_on = nds_frontend_autosave_enabled() ? 1 : 0;
    model.autoload_on = nds_frontend_autoload_enabled() ? 1 : 0;
    model.dialog = state.saves_dialog ? 1 : 0;
    model.dialog_title = state.saves_dialog_title;
    model.dialog_actions = state.saves_dialog_actions;
    model.dialog_action_count = state.saves_dialog_action_count;
    model.dialog_selected = state.saves_dialog_selected;
    model.status = state.saves_status_frames ? state.saves_status : nullptr;
}

static bool kma_ui_in_saves_section(RecompRuntimeUi* ui) {
    if (!ui) return false;
    RecompRuntimeUiRowView row{};
    if (!recomp_runtime_ui_view_row(ui, 0, &row) || !row.item) return false;
    const char* key = row.item->key ? row.item->key : "";
    return std::strncmp(key, "saves.", 6) == 0;
}

static void kma_runtime_menu_grid_sync(RuntimeMenuState* state) {
    if (!state) return;
    if (!state->ui || !recomp_runtime_ui_is_open(state->ui)) {
        state->saves_grid_active = false;
        state->saves_dialog = false;
        return;
    }
    if (kma_ui_in_saves_section(state->ui)) {
        if (!state->saves_grid_active) {
            state->saves_grid_active = true;
            state->saves_dialog = false;
            state->saves_focus = 0;
            int selected = static_cast<int>(state->save_slot);
            if (selected < 0 || selected >= kKmaSaveSlotsShown) selected = 1;
            state->saves_selected = selected;
            state->saves_status_frames = 0;
            state->saves_status[0] = '\0';
            kma_refresh_saves_previews(*state);
        }
    } else {
        state->saves_grid_active = false;
        state->saves_dialog = false;
    }
}

static bool kma_runtime_menu_grid_input(RuntimeMenuState* state,
                                        RecompRuntimeUiInput input,
                                        bool pressed, bool repeat) {
    if (!state || !state->ui || !recomp_runtime_ui_is_open(state->ui))
        return false;
    if (!state->saves_grid_active) {
        kma_runtime_menu_grid_sync(state);
        if (!state->saves_grid_active) return false;
    }
    if (!pressed) return true;  // consume key-up while the grid owns input

    if (state->saves_dialog) {
        const int count = state->saves_dialog_action_count;
        if (count <= 0) {
            state->saves_dialog = false;
            return true;
        }
        if (input == RECOMP_RUNTIME_UI_INPUT_UP ||
            input == RECOMP_RUNTIME_UI_INPUT_LEFT) {
            state->saves_dialog_selected =
                (state->saves_dialog_selected + count - 1) % count;
        } else if (input == RECOMP_RUNTIME_UI_INPUT_DOWN ||
                   input == RECOMP_RUNTIME_UI_INPUT_RIGHT) {
            state->saves_dialog_selected =
                (state->saves_dialog_selected + 1) % count;
        } else if (input == RECOMP_RUNTIME_UI_INPUT_ACCEPT) {
            if (!repeat) kma_saves_run_dialog_action(*state);
        } else if (input == RECOMP_RUNTIME_UI_INPUT_BACK ||
                   input == RECOMP_RUNTIME_UI_INPUT_TOGGLE) {
            if (!repeat) state->saves_dialog = false;
        }
        return true;
    }

    if (input == RECOMP_RUNTIME_UI_INPUT_TOGGLE) {
        if (!repeat) {
            recomp_runtime_ui_handle_input(
                state->ui, RECOMP_RUNTIME_UI_INPUT_TOGGLE, 1, 0);
            state->saves_grid_active = false;
        }
        return true;
    }
    if (input == RECOMP_RUNTIME_UI_INPUT_BACK) {
        if (!repeat) {
            recomp_runtime_ui_handle_input(
                state->ui, RECOMP_RUNTIME_UI_INPUT_BACK, 1, 0);
            state->saves_grid_active = false;
        }
        return true;
    }

    if (state->saves_focus == 0) {
        const int row = state->saves_selected / 5;
        int col = state->saves_selected % 5;
        if (input == RECOMP_RUNTIME_UI_INPUT_LEFT) {
            col = (col + 4) % 5;
        } else if (input == RECOMP_RUNTIME_UI_INPUT_RIGHT) {
            col = (col + 1) % 5;
        } else if (input == RECOMP_RUNTIME_UI_INPUT_UP) {
            if (row > 0) {
                state->saves_selected -= 5;
            } else {
                state->saves_focus = 2;
            }
            return true;
        } else if (input == RECOMP_RUNTIME_UI_INPUT_DOWN) {
            if (row < 1) {
                state->saves_selected += 5;
            } else {
                state->saves_focus = 1;
            }
            return true;
        } else if (input == RECOMP_RUNTIME_UI_INPUT_ACCEPT) {
            if (!repeat) kma_saves_open_dialog(*state);
            return true;
        }
        state->saves_selected = row * 5 + col;
        return true;
    }

    if (state->saves_focus == 1) {
        if (input == RECOMP_RUNTIME_UI_INPUT_UP) {
            state->saves_focus = 0;
            state->saves_selected = 5 + (state->saves_selected % 5);
        } else if (input == RECOMP_RUNTIME_UI_INPUT_DOWN) {
            state->saves_focus = 2;
        } else if ((input == RECOMP_RUNTIME_UI_INPUT_LEFT ||
                    input == RECOMP_RUNTIME_UI_INPUT_RIGHT ||
                    input == RECOMP_RUNTIME_UI_INPUT_ACCEPT) && !repeat) {
            kma_saves_toggle(*state, 1);
        }
        return true;
    }

    // focus == 2: autoload row.
    if (input == RECOMP_RUNTIME_UI_INPUT_UP) {
        state->saves_focus = 1;
    } else if (input == RECOMP_RUNTIME_UI_INPUT_DOWN) {
        state->saves_focus = 0;
        state->saves_selected = state->saves_selected % 5;
    } else if ((input == RECOMP_RUNTIME_UI_INPUT_LEFT ||
                input == RECOMP_RUNTIME_UI_INPUT_RIGHT ||
                input == RECOMP_RUNTIME_UI_INPUT_ACCEPT) && !repeat) {
        kma_saves_toggle(*state, 2);
    }
    return true;
}

static void kma_runtime_menu_render_argb8888(RecompRuntimeUi* ui,
                                             void* pixels, int width,
                                             int height, int pitch) {
    RuntimeMenuState* state = g_kma_runtime_menu_state;
    if (state && state->ui == ui && state->saves_grid_active) {
        RecompRuntimeUiSavesGrid model{};
        RecompRuntimeUiSavesSlot slots[kKmaSaveSlotsShown]{};
        kma_fill_saves_grid_model(*state, model, slots);
        recomp_runtime_ui_render_saves_grid_argb(&model, pixels, width, height,
                                                 pitch);
        if (state->saves_status_frames > 0) {
            --state->saves_status_frames;
            if (state->saves_status_frames == 0) state->saves_status[0] = '\0';
        }
        return;
    }
    recomp_runtime_ui_render_argb8888(ui, pixels, width, height, pitch);
}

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
    // Session savestate policy. Android stores these per app; the desktop
    // launcher reads them back and passes the matching start flags.
    kma_set_json_string(text, "autosave",
                        nds_frontend_autosave_enabled() ? "on" : "off");
    kma_set_json_string(text, "autoload",
                        nds_frontend_autoload_enabled() ? "on" : "off");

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
    if (std::strcmp(key, "saves.slot") == 0) {
        // This callback draws the picker row, so refreshing here keeps the
        // labels and the load-enabled state current without a timer.
        kma_refresh_savestate_slot_labels(options);
        *value_out = static_cast<int>(state->save_slot);
        return 1;
    }
    if (std::strcmp(key, "saves.autosave") == 0) {
        *value_out = nds_frontend_autosave_enabled() ? 1 : 0;
        return 1;
    }
    if (std::strcmp(key, "saves.autoload") == 0) {
        *value_out = nds_frontend_autoload_enabled() ? 1 : 0;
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
    if (std::strcmp(key, "saves.slot") == 0) {
        if (value < 0 ||
            static_cast<unsigned>(value) > NDS_SAVESTATE_SLOT_COUNT)
            return 0;
        state->save_slot = static_cast<unsigned>(value);
        kma_refresh_savestate_slot_labels(options);
        return 1;
    }
    if (std::strcmp(key, "saves.autosave") == 0) {
        nds_frontend_set_autosave_enabled(value != 0);
        return 1;
    }
    if (std::strcmp(key, "saves.autoload") == 0) {
        nds_frontend_set_autoload_enabled(value != 0);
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
    if (std::strcmp(item->key, "saves.save") == 0) {
        nds_frontend_request_savestate(0, state->save_slot);
        if (state->ui)
            recomp_runtime_ui_set_status(state->ui, "Saving state\u2026");
        // Leave the footer on the request text; returning handled would
        // replace it with "Done" before the capture finishes.
        return 0;
    }
    if (std::strcmp(item->key, "saves.load") == 0) {
        nds_frontend_request_savestate(1, state->save_slot);
        state->close_requested = true;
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
    if (std::strcmp(key, "saves.save") == 0 ||
        std::strcmp(key, "saves.load") == 0) {
        const std::string& dir = state->options->savestate_directory;
        if (dir.empty()) return 0;
        if (std::strcmp(key, "saves.save") == 0)
            return state->save_slot != NDS_SAVESTATE_AUTOSAVE_SLOT;
        return nds_savestate_slot_metadata(dir, state->save_slot).exists
            ? 1 : 0;
    }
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

void runtime_menu_visibility_changed(void* context, int open) {
    auto* state = static_cast<RuntimeMenuState*>(context);
    if (!state || !state->options) return;
    // Opening the menu (or closing/rebuilding it) refreshes the picker labels
    // so a state saved by the F-keys or the autosave shows up immediately.
    if (!open) {
        state->saves_grid_active = false;
        state->saves_dialog = false;
    }
    (void)open;
    kma_refresh_savestate_slot_labels(*state->options);
}

RecompRuntimeUi* kma_create_runtime_menu(RuntimeMenuState& state) {
    g_kma_runtime_menu_state = &state;
    if (state.options)
        kma_refresh_savestate_slot_labels(*state.options);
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

        {"saves.slot", "Saves", "State slot",
         "Slot used by save and load; Auto is written on close.",
         RECOMP_RUNTIME_UI_CHOICE,
         0, static_cast<int>(NDS_SAVESTATE_SLOT_COUNT), 1,
         kKmaSlotChoices, NDS_SAVESTATE_SLOT_COUNT + 1, nullptr},
        {"saves.save", "Saves", "Save state",
         "Write the selected slot (Shift+F1-F12).", RECOMP_RUNTIME_UI_ACTION,
         0, 0, 0, nullptr, 0, nullptr},
        {"saves.load", "Saves", "Load state",
         "Read the selected slot (F1-F12).", RECOMP_RUNTIME_UI_ACTION,
         0, 0, 0, nullptr, 0, nullptr},
        {"saves.autosave", "Saves", "Autosave on close",
         "Save the session when the app closes.", RECOMP_RUNTIME_UI_BOOL,
         0, 1, 1, nullptr, 0, nullptr},
        {"saves.autoload", "Saves", "Autoload on open",
         "Load the session autosave at start.", RECOMP_RUNTIME_UI_BOOL,
         0, 1, 1, nullptr, 0, nullptr},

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
    config.callbacks.visibility_changed = runtime_menu_visibility_changed;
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
