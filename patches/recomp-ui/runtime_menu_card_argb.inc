/* KMA mobile-style settings card for the software ARGB renderer.
 *
 * Included in recomp_runtime_ui.c after render_toast_argb() and before
 * recomp_runtime_ui_render_argb8888(). Only used when the host sets
 * RECOMP_RUNTIME_UI_PRESENTATION_CARD_LAYOUT.
 */

static void recomp_runtime_ui_render_card_argb(
    RecompRuntimeUi *ui, void *pixels, int width, int height, int pitch) {
    LauncherTheme theme = launcher_theme_by_name(ui->config.theme);
    int scale = height / 224;
    if (scale < 1) scale = 1;
    const int margin = 6 * scale;
    int panel_w = 240 * scale;
    if (panel_w > width - margin * 2) panel_w = width - margin * 2;
    const int panel_h = height - margin * 2;
    const int panel_x = (width - panel_w) / 2;
    const int panel_y = margin;
    const int pad = 10 * scale;

#define KMA_RGB8(c) (((uint32_t)((c).r * 255.0f) << 16) | \
                     ((uint32_t)((c).g * 255.0f) << 8) | \
                     (uint32_t)((c).b * 255.0f))
    const uint32_t white = KMA_RGB8(theme.text);
    const uint32_t muted = KMA_RGB8(theme.text_muted);
    const uint32_t accent = KMA_RGB8(theme.accent2);
    const uint32_t panel = KMA_RGB8(theme.panel);
    const uint32_t control = KMA_RGB8(theme.control);
    const uint32_t selected = KMA_RGB8(theme.control_hovered);
    const uint32_t disabled = KMA_RGB8(theme.text_muted);
    const uint32_t border = KMA_RGB8(theme.border);

    const float dim = 130.0f * ui->dim / RECOMP_RUNTIME_UI_DEFAULT_DIM;
    rect(pixels, width, height, pitch, 0, 0, width, height, 0x000000,
         (unsigned)(dim > 255.0f ? 255.0f : dim));
    const unsigned panel_alpha =
        (unsigned)(255.0f * ui->opacity);
    rect(pixels, width, height, pitch, panel_x, panel_y, panel_w, panel_h,
         panel, panel_alpha);
    outline(pixels, width, height, pitch, panel_x, panel_y, panel_w, panel_h,
            scale, border);

    /* Header: a small monogram tile and the launcher title. */
    const int logo = 12 * scale;
    const int logo_x = panel_x + pad;
    const int logo_y = panel_y + pad;
    rect(pixels, width, height, pitch, logo_x, logo_y, logo, logo, control,
         255);
    outline(pixels, width, height, pitch, logo_x, logo_y, logo, logo, scale,
            border);
    draw_text(pixels, width, height, pitch, logo_x + 3 * scale,
              logo_y + 2 * scale, scale, accent, "K", logo_x + logo);
    const int title_x = logo_x + logo + 6 * scale;
    const char *title = ui->config.title ? ui->config.title
                                         : "MASS ATTACK RECOMP";
    const char *subtitle = ui->config.subtitle ? ui->config.subtitle
                                               : "SETTINGS";
    draw_text(pixels, width, height, pitch, title_x, logo_y + scale, scale,
              accent, title, panel_x + panel_w - pad);
    draw_text(pixels, width, height, pitch, title_x, logo_y + 9 * scale,
              scale, muted, subtitle, panel_x + panel_w - pad);

    const int separator_y = panel_y + pad + 18 * scale;
    rect(pixels, width, height, pitch, panel_x + pad, separator_y,
         panel_w - pad * 2, scale, border, 255);

    const int list_y = separator_y + 5 * scale;
    const int footer_y = panel_y + panel_h - 22 * scale;
    const int row_h = 18 * scale;
    int items_y = list_y;
    if (ui->in_section) {
        const int back_h = row_h - 2 * scale;
        rect(pixels, width, height, pitch, panel_x + pad, list_y,
             panel_w - pad * 2, back_h, control, 255);
        outline(pixels, width, height, pitch, panel_x + pad, list_y,
                panel_w - pad * 2, back_h, scale, border);
        draw_text(pixels, width, height, pitch, panel_x + pad + 6 * scale,
                  list_y + (back_h - 7 * scale) / 2, scale, muted, "< BACK",
                  panel_x + panel_w - pad - 80 * scale);
        const char *back_hint = "B / BACKSPACE";
        const int back_hint_w = text_width(back_hint, scale);
        draw_text(pixels, width, height, pitch,
                  panel_x + panel_w - pad - 6 * scale - back_hint_w,
                  list_y + (back_h - 7 * scale) / 2, scale, muted,
                  back_hint, panel_x + panel_w - pad);
        items_y += row_h;
    }
    int visible = (footer_y - items_y) / row_h;
    if (visible < 1) visible = 1;
    const size_t count = ui->in_section
        ? recomp_runtime_ui_page_entry_count(ui) : ui->section_count;
    const size_t selection = ui->in_section ? ui->row_index
                                            : ui->section_index;
    size_t first = 0;
    if (selection >= (size_t)visible)
        first = selection - (size_t)visible + 1;

    for (int line = 0; line < visible && first + (size_t)line < count; ++line) {
        const size_t index = first + (size_t)line;
        const int row_y = items_y + line * row_h;
        const int row_w = panel_w - pad * 2;
        const int row_inner_h = row_h - 2 * scale;
        const int text_y = row_y + (row_inner_h - 7 * scale) / 2;
        const int is_selected = index == selection;
        rect(pixels, width, height, pitch, panel_x + pad, row_y, row_w,
             row_inner_h, is_selected ? selected : control, 255);
        outline(pixels, width, height, pitch, panel_x + pad, row_y, row_w,
                row_inner_h, scale, is_selected ? accent : border);

        char folder[96] = "";
        const RecompRuntimeUiItem *item = ui->in_section
            ? recomp_runtime_ui_page_entry(ui, index, folder, sizeof(folder))
            : NULL;
        if (!ui->in_section || !item) {
            const char *name = ui->in_section ? folder : ui->sections[index];
            const uint32_t color = is_selected ? white : muted;
            draw_text(pixels, width, height, pitch, panel_x + pad + 6 * scale,
                      text_y, scale, color, name,
                      panel_x + panel_w - pad - 14 * scale);
            if (!ui->in_section) {
                char count_text[16];
                snprintf(count_text, sizeof(count_text), "%zu",
                         recomp_runtime_ui_section_item_count(ui, index));
                const int count_w = text_width(count_text, scale);
                draw_text(pixels, width, height, pitch,
                          panel_x + panel_w - pad - 14 * scale - count_w,
                          text_y, scale, is_selected ? accent : muted,
                          count_text, panel_x + panel_w - pad);
            }
            draw_text(pixels, width, height, pitch,
                      panel_x + panel_w - pad - 8 * scale, text_y, scale,
                      is_selected ? accent : muted, ">",
                      panel_x + panel_w - pad);
        } else {
            const int enabled = recomp_runtime_ui_item_enabled(ui, item);
            const uint32_t color = enabled
                ? (is_selected ? white : muted) : disabled;
            char value[96];
            item_value(ui, item, value, sizeof(value));
            const int value_w = text_width(value, scale);
            draw_text(pixels, width, height, pitch, panel_x + pad + 6 * scale,
                      text_y, scale, color, item->label,
                      panel_x + panel_w - pad - value_w - 12 * scale);
            draw_text(pixels, width, height, pitch,
                      panel_x + panel_w - pad - 6 * scale - value_w, text_y,
                      scale, is_selected && enabled ? accent : color, value,
                      panel_x + panel_w - pad);
        }
    }

    const char *help = "CHOOSE A SECTION";
    if (ui->in_section) {
        char folder[96];
        const RecompRuntimeUiItem *item = recomp_runtime_ui_page_entry(
            ui, ui->row_index, folder, sizeof(folder));
        if (item && item->description && *item->description)
            help = item->description;
        else if (!item && folder[0])
            help = "ENTER OPEN";
    }
    rect(pixels, width, height, pitch, panel_x + pad, footer_y - 4 * scale,
         panel_w - pad * 2, scale, border, 255);
    draw_text(pixels, width, height, pitch, panel_x + pad,
              footer_y + 3 * scale, scale, muted, help,
              panel_x + panel_w - pad);
    const char *close_hint = "ESC CLOSE";
    const int close_w = text_width(close_hint, scale);
    draw_text(pixels, width, height, pitch,
              panel_x + panel_w - pad - close_w,
              panel_y + panel_h - 8 * scale, scale, muted, close_hint,
              panel_x + panel_w - pad);
    if (ui->status_frames) {
        const int status_w = text_width(ui->status, scale);
        draw_text(pixels, width, height, pitch,
                  panel_x + panel_w - pad - status_w,
                  panel_y + panel_h - 12 * scale, scale, accent, ui->status,
                  panel_x + panel_w - pad);
        --ui->status_frames;
    }
#undef KMA_RGB8
    if (recomp_runtime_ui_toast_visible(ui))
        render_toast_argb(ui, pixels, width, height, pitch, scale);
}
