/* KMA saves grid for the software ARGB renderer.
 *
 * Included in recomp_runtime_ui.c after runtime_menu_card_argb.inc. Draws the
 * same card-style panel as the settings menu, with a 5x2 grid of save slots
 * (AUTO + slots 1..9), each showing its slotNN.preview thumbnail, followed by
 * the autosave/autoload toggles and the action picker dialog.
 */

static void kma_saves_draw_preview(void *pixels, int width, int height,
                                   int pitch, int dx, int dy, int dw, int dh,
                                   const uint32_t *src, int sw, int sh) {
    if (!src || sw <= 0 || sh <= 0 || dw <= 0 || dh <= 0) return;
    for (int y = 0; y < dh; ++y) {
        const int py = dy + y;
        if (py < 0 || py >= height) continue;
        const int sy = (y * sh) / dh;
        uint32_t *row = (uint32_t *)((unsigned char *)pixels + py * pitch);
        for (int x = 0; x < dw; ++x) {
            const int px = dx + x;
            if (px < 0 || px >= width) continue;
            const int sx = (x * sw) / dw;
            row[px] = 0xff000000u | (src[sy * sw + sx] & 0x00ffffffu);
        }
    }
}

void recomp_runtime_ui_render_saves_grid_argb(
    const RecompRuntimeUiSavesGrid *grid, void *pixels, int width, int height,
    int pitch) {
    if (!grid || !pixels || width <= 0 || height <= 0) return;
    LauncherTheme theme = launcher_theme_by_name("kirby");
    int scale = height / 224;
    if (scale < 1) scale = 1;
    const int margin = 6 * scale;
    int panel_w = 240 * scale;
    if (panel_w > width - margin * 2) panel_w = width - margin * 2;
    const int panel_h = height - margin * 2;
    const int panel_x = (width - panel_w) / 2;
    const int panel_y = margin;
    const int pad = 10 * scale;

#define KMA_GRID_RGB8(c) (((uint32_t)((c).r * 255.0f) << 16) | \
                          ((uint32_t)((c).g * 255.0f) << 8) | \
                          (uint32_t)((c).b * 255.0f))
    const uint32_t white = KMA_GRID_RGB8(theme.text);
    const uint32_t muted = KMA_GRID_RGB8(theme.text_muted);
    const uint32_t accent = KMA_GRID_RGB8(theme.accent2);
    const uint32_t panel = KMA_GRID_RGB8(theme.panel);
    const uint32_t control = KMA_GRID_RGB8(theme.control);
    const uint32_t selected = KMA_GRID_RGB8(theme.control_hovered);
    const uint32_t disabled = KMA_GRID_RGB8(theme.text_muted);
    const uint32_t border = KMA_GRID_RGB8(theme.border);

    rect(pixels, width, height, pitch, 0, 0, width, height, 0x000000, 130);
    rect(pixels, width, height, pitch, panel_x, panel_y, panel_w, panel_h,
         panel, 255);
    outline(pixels, width, height, pitch, panel_x, panel_y, panel_w, panel_h,
            scale, border);

    /* Header. */
    const int logo = 12 * scale;
    const int logo_x = panel_x + pad;
    const int logo_y = panel_y + pad;
    rect(pixels, width, height, pitch, logo_x, logo_y, logo, logo, control, 255);
    outline(pixels, width, height, pitch, logo_x, logo_y, logo, logo, scale,
            border);
    draw_text(pixels, width, height, pitch, logo_x + 3 * scale,
              logo_y + 2 * scale, scale, accent, "K", logo_x + logo);
    const int title_x = logo_x + logo + 6 * scale;
    draw_text(pixels, width, height, pitch, title_x, logo_y + scale, scale,
              accent, "MASS ATTACK RECOMP", panel_x + panel_w - pad);
    draw_text(pixels, width, height, pitch, title_x, logo_y + 9 * scale, scale,
              muted, "SAVES", panel_x + panel_w - pad);
    const int separator_y = panel_y + pad + 18 * scale;
    rect(pixels, width, height, pitch, panel_x + pad, separator_y,
         panel_w - pad * 2, scale, border, 255);

    /* 5 columns x 2 rows: AUTO, 1..4 / 5..9. */
    const int cols = 5;
    const int inner_x = panel_x + pad;
    const int inner_w = panel_w - pad * 2;
    const int gap = 2 * scale;
    int tile_w = (inner_w - gap * (cols - 1)) / cols;
    if (tile_w < 8 * scale) tile_w = 8 * scale;
    const int preview_h = (tile_w * 3 + 2) / 4;
    const int label_h = 9 * scale;
    const int tile_h = preview_h + label_h;
    const int row_gap = 4 * scale;
    const int used_w = tile_w * cols + gap * (cols - 1);
    const int grid_x = inner_x + (inner_w - used_w) / 2;
    const int grid_y = separator_y + 6 * scale;
    const int slot_count = grid->slot_count < 10 ? grid->slot_count : 10;
    for (int i = 0; i < slot_count; ++i) {
        const int col = i % cols;
        const int row = i / cols;
        const int x = grid_x + col * (tile_w + gap);
        const int y = grid_y + row * (tile_h + row_gap);
        const int is_selected = grid->focus == 0 && grid->selected == i;
        rect(pixels, width, height, pitch, x, y, tile_w, preview_h, control,
             255);
        const RecompRuntimeUiSavesSlot *slot =
            grid->slots ? &grid->slots[i] : NULL;
        if (slot && slot->preview && slot->preview_width > 0 &&
            slot->preview_height > 0) {
            kma_saves_draw_preview(pixels, width, height, pitch, x, y, tile_w,
                                   preview_h, slot->preview,
                                   slot->preview_width, slot->preview_height);
        } else {
            const char *placeholder =
                (slot && slot->exists) ? "SAVED" : "EMPTY";
            const int tw = text_width(placeholder, scale);
            draw_text(pixels, width, height, pitch,
                      x + (tile_w - tw) / 2,
                      y + (preview_h - 7 * scale) / 2, scale, disabled,
                      placeholder, x + tile_w - scale);
        }
        rect(pixels, width, height, pitch, x, y + preview_h, tile_w, label_h,
             is_selected ? selected : control, 255);
        char label[8];
        if (i == 0)
            snprintf(label, sizeof(label), "AUTO");
        else
            snprintf(label, sizeof(label), "%d", i);
        const int lw = text_width(label, scale);
        draw_text(pixels, width, height, pitch, x + (tile_w - lw) / 2,
                  y + preview_h + (label_h - 7 * scale) / 2, scale,
                  is_selected ? white : muted, label, x + tile_w - scale);
        outline(pixels, width, height, pitch, x, y, tile_w, tile_h, scale,
                is_selected ? accent : border);
    }

    /* Autosave / autoload toggles. */
    const int toggle_y = grid_y + 2 * tile_h + row_gap + 5 * scale;
    const int toggle_h = 12 * scale;
    for (int t = 0; t < 2; ++t) {
        const int y = toggle_y + t * (toggle_h + 2 * scale);
        const int focused = grid->focus == 1 + t;
        rect(pixels, width, height, pitch, inner_x, y, inner_w, toggle_h,
             focused ? selected : control, 255);
        outline(pixels, width, height, pitch, inner_x, y, inner_w, toggle_h,
                scale, focused ? accent : border);
        const char *name =
            t == 0 ? "AUTOSAVE ON CLOSE" : "AUTOLOAD ON OPEN";
        const int on = t == 0 ? grid->autosave_on : grid->autoload_on;
        const char *value = on ? "ON" : "OFF";
        const int ty = y + (toggle_h - 7 * scale) / 2;
        draw_text(pixels, width, height, pitch, inner_x + 6 * scale, ty, scale,
                  focused ? white : muted, name, inner_x + inner_w - 6 * scale);
        const int vw = text_width(value, scale);
        draw_text(pixels, width, height, pitch,
                  inner_x + inner_w - 6 * scale - vw, ty, scale,
                  focused ? accent : (on ? white : muted), value,
                  inner_x + inner_w - 6 * scale);
    }

    /* Footer. */
    const int footer_y = panel_y + panel_h - 22 * scale;
    rect(pixels, width, height, pitch, panel_x + pad, footer_y - 4 * scale,
         panel_w - pad * 2, scale, border, 255);
    const char *status = grid->status;
    const char *help = (status && *status) ? status
        : grid->dialog ? "ENTER SELECT  B CANCEL"
        : grid->focus ? "ENTER TOGGLE  B BACK"
        : "ENTER OPEN  B BACK";
    draw_text(pixels, width, height, pitch, panel_x + pad,
              footer_y + 3 * scale, scale,
              (status && *status) ? accent : muted, help,
              panel_x + panel_w - pad - 58 * scale);
    const char *close_hint = "ESC CLOSE";
    const int close_w = text_width(close_hint, scale);
    draw_text(pixels, width, height, pitch,
              panel_x + panel_w - pad - close_w, footer_y + 3 * scale, scale,
              muted, close_hint, panel_x + panel_w - pad);

    /* Action picker dialog. */
    if (grid->dialog && grid->dialog_action_count > 0) {
        const int row_h = 14 * scale;
        const int dialog_w = (inner_w * 3) / 4;
        const int dialog_h =
            (18 + grid->dialog_action_count * row_h + 6) * scale;
        const int dx = (width - dialog_w) / 2;
        const int dy = (height - dialog_h) / 2;
        rect(pixels, width, height, pitch, dx, dy, dialog_w, dialog_h, panel,
             255);
        outline(pixels, width, height, pitch, dx, dy, dialog_w, dialog_h,
                scale, accent);
        draw_text(pixels, width, height, pitch, dx + 8 * scale, dy + 6 * scale,
                  scale, accent,
                  grid->dialog_title ? grid->dialog_title : "SELECT ACTION",
                  dx + dialog_w - 8 * scale);
        for (int i = 0; i < grid->dialog_action_count; ++i) {
            const int y = dy + 18 * scale + i * row_h;
            const int focused = grid->dialog_selected == i;
            rect(pixels, width, height, pitch, dx + 8 * scale, y,
                 dialog_w - 16 * scale, row_h - 2 * scale,
                 focused ? selected : control, 255);
            outline(pixels, width, height, pitch, dx + 8 * scale, y,
                    dialog_w - 16 * scale, row_h - 2 * scale, scale,
                    focused ? accent : border);
            const char *label = grid->dialog_actions &&
                                        grid->dialog_actions[i]
                                    ? grid->dialog_actions[i]
                                    : "";
            const int lw = text_width(label, scale);
            draw_text(pixels, width, height, pitch,
                      dx + 8 * scale +
                          (dialog_w - 16 * scale - lw) / 2,
                      y + ((row_h - 2 * scale) - 7 * scale) / 2, scale,
                      focused ? white : muted, label,
                      dx + dialog_w - 8 * scale);
        }
    }
#undef KMA_GRID_RGB8
}
