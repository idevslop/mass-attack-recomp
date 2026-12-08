// KMA in-game settings menu (presentation side).
//
// Included after FrontendPresentation and create_presentation(), but before
// nds_run_interactive_frontend(). Input callbacks only mutate the options and
// set apply flags; this is the single place that touches windows, renderers and
// sample targets, on the main thread, once per frame after event processing.

enum class KmaRuntimeApplyResult {
    None,
    Rebuilt,
    Failed,
};

static void kma_menu_status(RuntimeMenuState& state, const char* text) {
    if (state.ui) recomp_runtime_ui_set_status(state.ui, text);
}

static void kma_apply_window_scale(RuntimeMenuState& state,
                                   FrontendPresentation& presentation) {
    if (!presentation.windows[0]) return;
    const uint8_t fallback = state.options->window_scale
        ? state.options->window_scale : 2;
    const uint8_t top_scale = state.options->window_scale_top
        ? state.options->window_scale_top : fallback;
    const uint8_t bottom_scale = state.options->window_scale_bottom
        ? state.options->window_scale_bottom : fallback;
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
        SDL_SetWindowSize(presentation.windows[0], top.width, top.height);
        if (presentation.windows[1]) {
            SDL_SetWindowSize(presentation.windows[1], bottom.width,
                              bottom.height);
            int top_x = 0;
            int top_y = 0;
            SDL_GetWindowPosition(presentation.windows[0], &top_x, &top_y);
            SDL_SetWindowPosition(presentation.windows[1],
                                  top_x + top.width + 32, top_y);
        }
    } else if (presentation.side_by_side) {
        const int combined_width = presentation.screen_widths[0] +
                                   presentation.screen_widths[1];
        int scale = fallback;
        if (scale < 1) scale = 1;
        while (scale > 1 &&
               (combined_width * scale > usable.w ||
                kScreenHeight * scale > usable.h)) {
            --scale;
        }
        SDL_SetWindowSize(presentation.windows[0],
                          combined_width * scale,
                          kScreenHeight * scale);
    } else {
        const NdsInitialWindowSize size = nds_initial_window_size(
            presentation.screen_widths[0], presentation.screen_widths[1],
            false, fallback, coordinate_scale, usable.w, usable.h);
        SDL_SetWindowSize(presentation.windows[0],
                          std::max(size.top_width, size.bottom_width),
                          size.height);
    }
}

static void kma_apply_sample_scale(RuntimeMenuState& state,
                                   FrontendPresentation& presentation) {
    const uint8_t aa = state.options->antialiasing;
    const int aa_scale = presentation.gl_top ? 1 : aa >= 8 ? 4 :
                         aa >= 4 ? 3 : aa >= 2 ? 2 : 1;
    presentation.antialiasing = aa;
    presentation.configured_sample_scale =
        std::max<int>(state.options->supersampling, aa_scale);
    presentation.sample_scale = presentation.configured_sample_scale;

    for (int screen = 0; screen < 2; ++screen) {
        if (presentation.sample_targets[screen]) {
            SDL_DestroyTexture(presentation.sample_targets[screen]);
            presentation.sample_targets[screen] = nullptr;
        }
        if (screen == 0 && presentation.gl_top) continue;
        if (!presentation.renderers[screen]) continue;
        if (presentation.sample_scale <= 1) continue;
        presentation.sample_targets[screen] = SDL_CreateTexture(
            presentation.renderers[screen], SDL_PIXELFORMAT_ARGB8888,
            SDL_TEXTUREACCESS_TARGET,
            presentation.screen_widths[screen] * presentation.sample_scale,
            kScreenHeight * presentation.sample_scale);
        if (presentation.sample_targets[screen])
            set_texture_scale_nearest(presentation.sample_targets[screen]);
    }
}

static KmaRuntimeApplyResult kma_apply_runtime_menu_settings(
        RuntimeMenuState& state, FrontendPresentation& presentation,
        bool& virtual_stylus_available) {
    NdsFrontendOptions& options = *state.options;
    const unsigned flags = state.apply_flags;
    state.apply_flags = 0;

    if (flags & kRuntimeApplyWindowScale)
        kma_apply_window_scale(state, presentation);

    if (flags & kRuntimeApplyFullscreen) {
        SDL_Window* fullscreen_window = fullscreen_target(presentation);
        if (!set_window_fullscreen(fullscreen_window, options.fullscreen)) {
            std::fprintf(stderr, "[sdl] fullscreen (%s) failed: %s\n",
                         nds_fullscreen_mode_name(options.fullscreen),
                         SDL_GetError());
            kma_menu_status(state, "Fullscreen change failed");
        } else if (options.fullscreen != NdsFullscreenMode::Off) {
            SDL_RaiseWindow(fullscreen_window);
        }
    }

    if (flags & kRuntimeApplySampleScale)
        kma_apply_sample_scale(state, presentation);

    if (flags & kRuntimeApplyTextureUpscale)
        nds_texture_upscale_set_factor(options.texture_upscale);

    if (flags & kRuntimeApplyVirtualStylus) {
        virtual_stylus_available = options.virtual_stylus.enabled &&
            !(options.mph_prime_controls && options.relative_mouse_direct_aim);
    }

    if (!(flags & kRuntimeApplyLayout))
        return KmaRuntimeApplyResult::None;

#if defined(NDS_HAVE_COMPUTE_RENDERER)
    if (presentation.gl_top) {
        options.screen_layout = state.previous_layout;
        kma_menu_status(state, "Restart to change layout");
        return KmaRuntimeApplyResult::Failed;
    }
#endif
    FrontendPresentation fresh{};
    if (!create_presentation(options, fresh)) {
        destroy_presentation(fresh);
        options.screen_layout = state.previous_layout;
        kma_menu_status(state, "Layout change failed");
        return KmaRuntimeApplyResult::Failed;
    }
    destroy_presentation(presentation);
    presentation = fresh;
    return KmaRuntimeApplyResult::Rebuilt;
}
