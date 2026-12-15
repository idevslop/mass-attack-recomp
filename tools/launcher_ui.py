#!/usr/bin/env python3
"""Themed Tkinter front end for the Kirby Mass Attack launcher.

The palette and typography follow the rest of idevslop's projects: black
surfaces, thin white rules, monospace labels, and the supplied pixel mark.
Motion is limited to short intro fades and state changes driven by the shared
timer in launcher_motion, which stops when nothing is animating.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox, ttk

import launcher
import launcher_bindings
import launcher_motion
import launcher_progress
import launcher_remap
import launcher_update_ui

BG = "#0b0b0b"
PANEL = "#111111"
FIELD = "#050505"
LINE = "#2a2a2a"
INK = "#f2f2f2"
DIM = "#a8a8a8"
FAINT = "#6f6f6f"


def _font(root: tk.Misc) -> str:
    families = set(tkfont.families(root))
    for name in (
        "Cascadia Mono",
        "Cascadia Code",
        "Consolas",
        "DejaVu Sans Mono",
        "Courier New",
    ):
        if name in families:
            return name
    return "TkFixedFont"


def _center(root: tk.Tk) -> None:
    root.update_idletasks()
    width = root.winfo_width()
    height = root.winfo_height()
    x = max(0, (root.winfo_screenwidth() - width) // 2)
    y = max(0, (root.winfo_screenheight() - height) // 2)
    root.geometry(f"+{x}+{y}")


LAUNCHER_SIZE = (1440, 1000)
LAUNCHER_MIN_SIZE = (1100, 820)
DESKTOP_MARGIN = (96, 96)
MINIMUM_SIZE = (640, 480)


def _fit_window(
    screen_width: int, screen_height: int
) -> tuple[tuple[int, int], tuple[int, int]]:
    """Return an initial and minimum size that fit inside the display.

    The launcher used to open at 1440x1000 with a 1100x820 minimum, which is
    larger than the panel of a 1366x768 laptop or Chromebook. Shrink to the
    usable screen area and let the content scroll when the window is short.
    """
    available_width = max(MINIMUM_SIZE[0], screen_width - DESKTOP_MARGIN[0])
    available_height = max(MINIMUM_SIZE[1], screen_height - DESKTOP_MARGIN[1])
    size = (
        min(LAUNCHER_SIZE[0], available_width),
        min(LAUNCHER_SIZE[1], available_height),
    )
    minimum = (
        min(LAUNCHER_MIN_SIZE[0], available_width),
        min(LAUNCHER_MIN_SIZE[1], available_height),
    )
    return size, minimum


def _set_app_id() -> None:
    """Give Windows a stable taskbar identity instead of Python's."""
    if os.name != "nt":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "idevslop.mass-attack-recomp"
        )
    except Exception:
        pass


def _dark_title_bar(root: tk.Tk) -> None:
    if os.name != "nt":
        return
    try:
        import ctypes

        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        value = ctypes.c_int(1)
        for attribute in (20, 19):
            result = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value)
            )
            if result == 0:
                break
    except Exception:
        pass


def _style(root: tk.Tk, mono: str) -> ttk.Style:
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
    root.configure(bg=BG)
    root.option_add("*TCombobox*Listbox.background", FIELD)
    root.option_add("*TCombobox*Listbox.foreground", INK)
    root.option_add("*TCombobox*Listbox.selectBackground", INK)
    root.option_add("*TCombobox*Listbox.selectForeground", BG)
    root.option_add("*TCombobox*Listbox.font", (mono, 10))

    style.configure(".", background=BG, foreground=INK, fieldbackground=FIELD)
    style.configure("TFrame", background=BG)
    style.configure("TLabel", background=BG, foreground=INK, font=(mono, 11))
    style.configure(
        "Title.TLabel", background=BG, foreground=INK, font=(mono, 26, "bold")
    )
    style.configure(
        "Subtitle.TLabel", background=BG, foreground=DIM, font=(mono, 11)
    )
    style.configure("Hint.TLabel", background=BG, foreground=FAINT, font=(mono, 10))
    style.configure(
        "Status.TLabel", background=BG, foreground=INK, font=(mono, 18, "bold")
    )
    style.configure(
        "TButton",
        background=PANEL,
        foreground=INK,
        bordercolor=LINE,
        focusthickness=0,
        focuscolor=INK,
        padding=(12, 6),
        font=(mono, 10, "bold"),
    )
    style.map(
        "TButton",
        background=[("active", INK), ("pressed", DIM)],
        foreground=[("active", BG), ("pressed", BG)],
        bordercolor=[("active", INK), ("pressed", INK)],
    )
    style.configure(
        "Primary.TButton",
        background=INK,
        foreground=BG,
        bordercolor=INK,
        padding=(18, 7),
    )
    style.map(
        "Primary.TButton",
        background=[("active", DIM), ("pressed", "#cfcfcf")],
        foreground=[("active", BG), ("pressed", BG)],
    )
    style.configure(
        "Small.TButton",
        padding=(8, 4),
        font=(mono, 10, "bold"),
    )
    style.configure(
        "Ghost.TButton",
        background=PANEL,
        foreground=DIM,
        bordercolor=PANEL,
        lightcolor=PANEL,
        darkcolor=PANEL,
        padding=(6, 4),
        font=(mono, 9),
    )
    style.map(
        "Ghost.TButton",
        background=[("active", PANEL), ("pressed", PANEL)],
        foreground=[("active", INK), ("pressed", INK)],
    )
    style.configure(
        "TEntry",
        fieldbackground=FIELD,
        foreground=INK,
        insertcolor=INK,
        bordercolor=LINE,
        lightcolor=LINE,
        darkcolor=LINE,
        padding=6,
    )
    style.map("TEntry", bordercolor=[("focus", INK)])
    style.configure(
        "TCombobox",
        fieldbackground=FIELD,
        background=PANEL,
        foreground=INK,
        arrowcolor=INK,
        bordercolor=LINE,
        lightcolor=LINE,
        darkcolor=LINE,
        padding=4,
    )
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", FIELD)],
        foreground=[("readonly", INK)],
        selectbackground=[("readonly", FIELD)],
        selectforeground=[("readonly", INK)],
        bordercolor=[("focus", INK)],
    )
    style.configure(
        "Horizontal.TSeparator", background=LINE, darkcolor=LINE, lightcolor=LINE
    )
    style.configure(
        "TNotebook",
        background=BG,
        borderwidth=0,
        tabmargins=(0, 0, 0, 0),
    )
    style.configure(
        "TNotebook.Tab",
        background=PANEL,
        foreground=DIM,
        borderwidth=0,
        padding=(14, 7),
        font=(mono, 10, "bold"),
    )
    style.map(
        "TNotebook.Tab",
        background=[("selected", INK)],
        foreground=[("selected", BG)],
    )
    style.configure(
        "Vertical.TScrollbar",
        background=PANEL,
        troughcolor=BG,
        bordercolor=BG,
        arrowcolor=DIM,
    )
    return style


def run() -> int:
    _set_app_id()
    root = tk.Tk()
    root.title("Mass Attack Recomp")
    size, minimum = _fit_window(
        root.winfo_screenwidth(), root.winfo_screenheight()
    )
    root.geometry(f"{size[0]}x{size[1]}")
    root.minsize(*minimum)
    mono = _font(root)
    _style(root, mono)
    motion = launcher_motion.Motion(root)
    reveal: list[tuple[tk.Misc, str, str]] = []

    settings_path = launcher.settings_file().resolve()
    settings: dict = {}
    if settings_path.is_file():
        try:
            settings = json.loads(settings_path.read_text(encoding="utf-8"))
        except Exception:
            settings = {}

    rom_var = tk.StringVar(value=settings.get("rom", ""))
    work_var = tk.StringVar(value=settings.get("work", str(launcher.DEFAULT_WORK)))
    layout_var = tk.StringVar(value=settings.get("layout", "stacked"))
    scale_var = tk.StringVar(value=settings.get("window_scale", "2"))
    top_scale_var = tk.StringVar(value=settings.get("window_scale_top", "2"))
    bottom_scale_var = tk.StringVar(
        value=settings.get("window_scale_bottom", "2")
    )
    fullscreen_var = tk.StringVar(value=settings.get("fullscreen", "off"))
    supersample_var = tk.StringVar(value=settings.get("supersampling", "1"))
    upscale_var = tk.StringVar(
        value=settings.get(
            "texture_upscale", "1" if sys.platform == "darwin" else "2"
        )
    )
    aa_var = tk.StringVar(value=settings.get("antialiasing", "0"))
    stylus_var = tk.StringVar(value=settings.get("virtual_stylus", "on"))
    keyboard_var = tk.StringVar(value=settings.get("keyboard_bindings", ""))
    gamepad_var = tk.StringVar(value=settings.get("gamepad_bindings", ""))
    keyboard_preset_var = tk.StringVar(
        value=settings.get("keyboard_preset", "Default (arrows + Z/X/S/A/Q/W)")
    )
    pad_preset_var = tk.StringVar(
        value=settings.get("pad_preset", "D-pad + A/B/X/Y (default)")
    )

    logo = None
    try:
        logo = tk.PhotoImage(
            file=str(
                launcher.asset_path("branding/mass-attack-symbol-96.png")
            )
        )
        if os.name != "nt":
            root.iconphoto(True, logo)
    except tk.TclError:
        logo = None
    if os.name == "nt":
        # Use the multi-size .ico for the window itself. iconphoto() with the
        # 96px symbol scales poorly into a 16px titlebar and can render as a
        # blank white block; iconbitmap() picks the real 16px frame.
        try:
            icon = str(launcher.asset_path("MassAttackLauncher.ico"))
            root.iconbitmap(icon)
            root.iconbitmap(default=icon)
        except tk.TclError:
            pass

    shell = ttk.Frame(root)
    shell.pack(fill="both", expand=True)
    shell.rowconfigure(0, weight=1)
    shell.columnconfigure(0, weight=1)
    canvas = tk.Canvas(shell, bg=BG, highlightthickness=0, bd=0)
    canvas.grid(row=0, column=0, sticky="nsew")
    sidebar = ttk.Scrollbar(shell, orient="vertical", command=canvas.yview)
    sidebar.grid(row=0, column=1, sticky="ns")
    sidebar.grid_remove()
    canvas.configure(yscrollcommand=sidebar.set)
    outer = ttk.Frame(canvas, padding=(24, 20, 24, 14))
    outer_window = canvas.create_window((0, 0), window=outer, anchor="nw")

    sync_pending = False

    def request_sync(_event=None) -> None:
        nonlocal sync_pending
        if sync_pending:
            return
        sync_pending = True
        canvas.after_idle(sync_scroll)

    def sync_scroll() -> None:
        nonlocal sync_pending
        sync_pending = False
        viewport_width = canvas.winfo_width()
        viewport_height = canvas.winfo_height()
        if viewport_width <= 1 or viewport_height <= 1:
            return
        content_height = max(outer.winfo_reqheight(), viewport_height)
        canvas.itemconfigure(
            outer_window, width=viewport_width, height=content_height
        )
        canvas.configure(
            scrollregion=(0, 0, viewport_width, content_height)
        )
        if outer.winfo_reqheight() > viewport_height:
            sidebar.grid()
        else:
            sidebar.grid_remove()
            canvas.yview_moveto(0.0)

    canvas.bind("<Configure>", request_sync)
    # Content can grow after the first layout pass (the display grid rebuilds
    # when the layout changes), so watch every child resize as well.
    root.bind_all("<Configure>", request_sync, add="+")

    def on_mousewheel(event) -> None:
        # Leave text and list scrolling to their own widgets.
        if isinstance(event.widget, (tk.Text, tk.Listbox)):
            return
        number = getattr(event, "num", None)
        if number == 4:
            canvas.yview_scroll(-1, "units")
        elif number == 5:
            canvas.yview_scroll(1, "units")
        elif getattr(event, "delta", 0):
            canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")

    root.bind_all("<MouseWheel>", on_mousewheel)
    root.bind_all("<Button-4>", on_mousewheel)
    root.bind_all("<Button-5>", on_mousewheel)
    outer.columnconfigure(0, weight=1)

    header = ttk.Frame(outer)
    header.grid(row=0, column=0, sticky="ew")
    header.columnconfigure(1, weight=1)
    if logo is not None:
        ttk.Label(header, image=logo, background=BG).grid(
            row=0, column=0, rowspan=3, padx=(0, 18), sticky="w"
        )
    title_label = ttk.Label(header, text="MASS ATTACK", style="Title.TLabel")
    title_label.grid(row=0, column=1, sticky="w")
    subtitle_label = ttk.Label(header, text="RECOMP", style="Subtitle.TLabel")
    subtitle_label.grid(row=1, column=1, sticky="w")
    hint_label = ttk.Label(
        header,
        text="Nintendo DS / native static recompilation",
        style="Hint.TLabel",
    )
    hint_label.grid(row=2, column=1, sticky="w")
    reveal.extend(
        [
            (title_label, "foreground", INK),
            (subtitle_label, "foreground", DIM),
            (hint_label, "foreground", FAINT),
        ]
    )
    header_rule = launcher_motion.Rule(outer, motion)
    header_rule.grid(row=1, column=0, sticky="ew", pady=(12, 12))
    header_rule.grow(delay=60)

    content = ttk.Frame(outer)
    content.grid(row=2, column=0, sticky="nsew")
    content.columnconfigure(0, weight=0, minsize=360)
    content.columnconfigure(1, weight=1)
    outer.rowconfigure(2, weight=4)
    left = ttk.Frame(content)
    left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
    right = ttk.Frame(content)
    right.grid(row=0, column=1, sticky="nsew")

    def panel(parent: tk.Misc, title: str) -> tk.Frame:
        box = tk.Frame(
            parent,
            bg=PANEL,
            highlightbackground=LINE,
            highlightthickness=1,
        )
        box.pack(fill="x", pady=(0, 12))
        heading = tk.Label(
            box,
            text=title,
            bg=PANEL,
            fg=DIM,
            font=(mono, 10, "bold"),
            anchor="w",
        )
        heading.pack(fill="x", padx=12, pady=(10, 0))
        reveal.append((box, "highlightbackground", LINE))
        reveal.append((heading, "fg", DIM))
        body = tk.Frame(box, bg=PANEL)
        body.pack(fill="both", expand=True, padx=12, pady=(8, 12))
        return body

    def field(
        parent: tk.Misc,
        text: str,
        variable: tk.StringVar,
        browse=None,
    ) -> ttk.Entry:
        tk.Label(
            parent, text=text, bg=PANEL, fg=DIM, font=(mono, 10), anchor="w"
        ).pack(fill="x", pady=(0, 2))
        row = tk.Frame(parent, bg=PANEL)
        row.pack(fill="x", pady=(0, 8))
        entry = ttk.Entry(row, textvariable=variable)
        entry.pack(side="left", fill="x", expand=True)
        if browse is not None:
            ttk.Button(
                row, text="...", style="Small.TButton", width=3, command=browse
            ).pack(side="left", padx=(6, 0))
        return entry

    def combo_row(
        parent: tk.Misc,
        text: str,
        variable: tk.StringVar,
        values: list[str],
        width: int = 18,
    ) -> ttk.Combobox:
        row = tk.Frame(parent, bg=PANEL)
        row.pack(fill="x", pady=(0, 8))
        tk.Label(
            row, text=text, bg=PANEL, fg=DIM, font=(mono, 10), anchor="w"
        ).pack(side="left")
        combo = ttk.Combobox(
            row,
            textvariable=variable,
            values=values,
            width=width,
            state="readonly",
        )
        combo.pack(side="right")
        return combo

    def option_grid(parent: tk.Misc, pairs: list[tuple]) -> tk.Frame:
        grid = tk.Frame(parent, bg=PANEL)
        grid.pack(fill="x")
        for index, (text, variable, values) in enumerate(pairs):
            column, row = divmod(index, 4)
            tk.Label(
                grid,
                text=text,
                bg=PANEL,
                fg=DIM,
                font=(mono, 10),
                anchor="w",
            ).grid(row=row, column=column * 2, sticky="w", pady=3, padx=(0, 6))
            ttk.Combobox(
                grid,
                textvariable=variable,
                values=values,
                width=15,
                state="readonly",
            ).grid(
                row=row,
                column=column * 2 + 1,
                sticky="w",
                pady=3,
                padx=(0, 18),
            )
        return grid

    def current_work() -> Path:
        return (
            Path(work_var.get())
            if work_var.get().strip()
            else launcher.DEFAULT_WORK
        )

    def has_build() -> bool:
        return launcher.has_build(current_work())

    def needs_rebuild() -> bool:
        """True when a build exists but was made by another launcher build."""
        return launcher.build_needs_rebuild(current_work())

    game = panel(left, "01  GAME")
    field(game, "MASS ATTACK ROM (USA)", rom_var, lambda: browse_rom())
    field(game, "BUILD FOLDER", work_var, lambda: browse_dir(work_var))
    tk.Label(
        game,
        text="Compiler, SDL3 and the recompiler are detected automatically.",
        bg=PANEL,
        fg=FAINT,
        font=(mono, 10),
        anchor="w",
    ).pack(fill="x", pady=(2, 8))

    display = panel(right, "03  DISPLAY")
    display_grid = tk.Frame(display, bg=PANEL)
    display_grid.pack(fill="x")

    def render_display_grid(*_) -> None:
        for child in display_grid.winfo_children():
            child.destroy()
        pairs = [("Screen layout", layout_var,
                  ["stacked", "side_by_side", "separate"])]
        if layout_var.get() == "separate":
            pairs += [
                ("Top scale", top_scale_var, ["1", "2", "3", "4"]),
                ("Bottom scale", bottom_scale_var, ["1", "2", "3", "4"]),
            ]
        else:
            pairs.append(("Window scale", scale_var, ["1", "2", "3", "4"]))
        pairs += [
            ("Fullscreen", fullscreen_var, ["off", "borderless", "exclusive"]),
            ("Supersampling", supersample_var, ["1", "2", "3", "4"]),
            ("Texture upscale", upscale_var, ["1", "2", "4"]),
            ("Anti-aliasing", aa_var, ["0", "2", "4", "8"]),
            ("Virtual stylus", stylus_var, ["on", "off"]),
        ]
        option_grid(display_grid, pairs)

    tk.Label(
        display,
        text="Scale options follow the selected layout.",
        bg=PANEL,
        fg=FAINT,
        font=(mono, 10),
        anchor="w",
    ).pack(fill="x", pady=(4, 0))
    # Rebuild after the combobox event finishes; destroying the widget that
    # triggered the variable change from inside the same callback is unsafe.
    layout_var.trace_add(
        "write", lambda *_: display.after_idle(render_display_grid)
    )
    render_display_grid()

    controls = panel(right, "04  CONTROLS")
    keyboard_combo = combo_row(
        controls,
        "Keyboard layout",
        keyboard_preset_var,
        list(launcher.KEYBOARD_PRESETS) + ["Custom"],
        width=30,
    )
    pad_combo = combo_row(
        controls,
        "Controller layout",
        pad_preset_var,
        list(launcher.PAD_PRESETS) + ["Custom"],
        width=30,
    )
    tk.Label(
        controls,
        text=(
            "Only L, R and Start are used in-game.\n"
            "Everything else is touch-screen."
        ),
        bg=PANEL,
        fg=FAINT,
        font=(mono, 10),
        anchor="w",
        justify="left",
    ).pack(fill="x", pady=(0, 8))
    remap_row = tk.Frame(controls, bg=PANEL)
    remap_row.pack(fill="x")
    ttk.Button(
        remap_row,
        text="REMAP CONTROLS",
        style="Small.TButton",
        command=lambda: open_remap_dialog(),
    ).pack(side="left")
    ttk.Button(
        remap_row,
        text="RESET",
        style="Small.TButton",
        command=lambda: reset_controls(),
    ).pack(side="right")

    saves = panel(left, "02  SAVE DATA")
    save_row = tk.Frame(saves, bg=PANEL)
    save_row.pack(fill="x")
    ttk.Button(
        save_row, text="BACK UP SAVE", style="Small.TButton", command=lambda: on_backup()
    ).pack(side="left")
    ttk.Button(
        save_row, text="IMPORT SAVE", style="Small.TButton", command=lambda: on_import()
    ).pack(side="left", padx=(8, 0))
    tk.Label(
        saves,
        text="Imports accept .sav and .duc; the old save is backed up first.",
        bg=PANEL,
        fg=FAINT,
        font=(mono, 10),
        anchor="w",
    ).pack(fill="x", pady=(8, 0))

    actions = ttk.Frame(outer)
    actions.grid(row=3, column=0, sticky="ew", pady=(2, 10))
    button_font = (mono, 10, "bold")
    build_button = launcher_motion.Pill(actions, motion, "BUILD", button_font)
    build_button.pack(side="left")
    play_button = launcher_motion.Pill(
        actions, motion, "PLAY", button_font, solid=True
    )
    rebuild_button = launcher_motion.Pill(
        actions,
        motion,
        "REBUILD",
        button_font,
        command=lambda: on_build(),
    )
    progress_frame = ttk.Frame(actions)
    progress = launcher_motion.Gauge(progress_frame, motion, length=150)
    progress.pack(side="left")
    eta_var = tk.StringVar(value="")
    tk.Label(
        progress_frame,
        textvariable=eta_var,
        bg=BG,
        fg=DIM,
        font=(mono, 9, "bold"),
        width=10,
        anchor="e",
    ).pack(side="left", padx=(8, 0))
    status_var = tk.StringVar(value="READY")
    status_label = tk.Label(
        actions,
        textvariable=status_var,
        bg=BG,
        fg=DIM,
        font=(mono, 10, "bold"),
    )
    status_label.pack(side="right")
    beacon = launcher_motion.Beacon(actions, motion)
    beacon.pack(side="right", padx=(0, 8))

    log_box = tk.Frame(
        outer, bg=PANEL, highlightbackground=LINE, highlightthickness=1
    )
    log_box.grid(row=4, column=0, sticky="nsew")
    outer.rowconfigure(4, weight=1)
    log_heading = tk.Label(
        log_box,
        text="05  LOG",
        bg=PANEL,
        fg=DIM,
        font=(mono, 10, "bold"),
        anchor="w",
    )
    log_heading.pack(fill="x", padx=12, pady=(10, 0))
    reveal.append((log_box, "highlightbackground", LINE))
    reveal.append((log_heading, "fg", DIM))
    log_frame = tk.Frame(log_box, bg=PANEL)
    log_frame.pack(fill="both", expand=True, padx=12, pady=(8, 12))
    log = tk.Text(
        log_frame,
        height=9,
        wrap="word",
        bg=FIELD,
        fg="#bdbdbd",
        insertbackground=INK,
        relief="flat",
        highlightthickness=1,
        highlightbackground=LINE,
        font=(mono, 10),
        padx=10,
        pady=8,
    )
    scroll = ttk.Scrollbar(log_frame, orient="vertical", command=log.yview)
    log.configure(yscrollcommand=scroll.set)
    log.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y")

    def open_licenses() -> None:
        files = launcher.license_notice_files()
        if not files:
            messagebox.showinfo(
                "Licenses",
                "Third-party notices were not found in this installation.",
                parent=root,
            )
            return
        window = tk.Toplevel(root)
        window.title("Mass Attack Recomp - Licenses")
        window.configure(bg=BG)
        window.geometry("900x700")
        frame = ttk.Frame(window)
        frame.pack(fill="both", expand=True, padx=12, pady=12)
        body = tk.Text(
            frame,
            wrap="word",
            bg=FIELD,
            fg=INK,
            insertbackground=INK,
            relief="flat",
            padx=10,
            pady=8,
            font=(mono, 9),
        )
        scroll = ttk.Scrollbar(frame, orient="vertical", command=body.yview)
        body.configure(yscrollcommand=scroll.set)
        chunks = []
        for path in files:
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError as error:
                text = f"(could not read {path}: {error})"
            chunks.append(f"===== {path.name} =====\n\n{text}")
        body.insert("1.0", "\n\n".join(chunks))
        body.configure(state="disabled")
        body.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        ttk.Button(window, text="CLOSE", command=window.destroy).pack(
            pady=(0, 12)
        )

    def open_mods_folder() -> None:
        work = Path(work_var.get()) if work_var.get().strip() else launcher.DEFAULT_WORK
        mods = (work.parent / "mods").resolve()
        launcher.mod_loader.ensure_mods_folder(mods)
        if os.name == "nt":
            os.startfile(mods)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(mods)])
        else:
            subprocess.Popen(["xdg-open", str(mods)])

    def open_logs_folder() -> None:
        work = Path(work_var.get()) if work_var.get().strip() else launcher.DEFAULT_WORK
        logs = (work / "logs").resolve()
        logs.mkdir(parents=True, exist_ok=True)
        if os.name == "nt":
            os.startfile(logs)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(logs)])
        else:
            subprocess.Popen(["xdg-open", str(logs)])

    footer = ttk.Frame(outer)
    footer.grid(row=5, column=0, sticky="ew", pady=(10, 0))
    ttk.Label(footer, text="IDEVSLOP / OS", style="Hint.TLabel").pack(side="left")
    ttk.Button(
        footer, text="MODS", command=open_mods_folder
    ).pack(side="left", padx=(12, 0))
    ttk.Button(
        footer, text="LOGS", command=open_logs_folder
    ).pack(side="left", padx=(12, 0))
    ttk.Button(
        footer, text="LICENSES", command=open_licenses
    ).pack(side="left", padx=(12, 0))
    ttk.Label(
        footer,
        text=f"v{launcher.app_version()}",
        style="Hint.TLabel",
    ).pack(side="right")

    progress_running = False
    progress_buffer = ""
    progress_fraction = 0.0
    progress_start = 0.0
    progress_tick_id = None

    def update_eta() -> None:
        if not progress_running:
            eta_var.set("")
            return
        elapsed = max(0.0, time.monotonic() - progress_start)
        eta_var.set(launcher_progress.format_eta(elapsed, progress_fraction))

    def set_build_progress(fraction: float) -> None:
        nonlocal progress_fraction
        # The launcher's early milestones can arrive slightly out of order.
        progress_fraction = max(progress_fraction, fraction)
        progress.set(progress_fraction)
        update_eta()

    def handle_progress_line(line: str) -> None:
        parts = line.strip().split(maxsplit=2)
        if len(parts) < 2 or parts[0] != "progress":
            return
        try:
            fraction = float(parts[1])
        except ValueError:
            return
        fraction = max(0.0, min(1.0, fraction))
        root.after(0, lambda f=fraction: set_build_progress(f))

    def progress_tick() -> None:
        nonlocal progress_tick_id
        if not progress_running:
            return
        update_eta()
        progress_tick_id = root.after(1000, progress_tick)

    def append(text: str) -> None:
        nonlocal progress_buffer
        log.insert("end", text)
        log.see("end")
        try:
            lines = int(log.index("end-1c").split(".")[0])
            if lines > 3000:
                log.delete("1.0", "500.0")
        except tk.TclError:
            pass
        if launcher._LOG_STREAM is not None:
            launcher._LOG_STREAM.write(text)
            launcher._LOG_STREAM.flush()
        if not progress_running:
            progress_buffer = ""
            return
        progress_buffer += text
        while "\n" in progress_buffer:
            line, progress_buffer = progress_buffer.split("\n", 1)
            handle_progress_line(line)

    def browse_rom() -> None:
        path = filedialog.askopenfilename(
            title="Select Kirby Mass Attack ROM (USA)",
            filetypes=[
                ("Nintendo DS ROM", "*.nds *.zip"),
                ("All files", "*.*"),
            ],
        )
        if path:
            rom_var.set(path)
            if launcher.read_game_code(Path(path)) == "TADP":
                messagebox.showwarning(
                    "Kirby Mass Attack",
                    launcher.EUROPE_ROM_MESSAGE,
                    parent=root,
                )

    def browse_dir(variable: tk.StringVar) -> None:
        path = filedialog.askdirectory()
        if path:
            variable.set(path)

    def apply_keyboard_preset(*_) -> None:
        value = launcher.KEYBOARD_PRESETS.get(keyboard_preset_var.get())
        if value is not None:
            keyboard_var.set(value)

    def apply_pad_preset(*_) -> None:
        value = launcher.PAD_PRESETS.get(pad_preset_var.get())
        if value is not None:
            gamepad_var.set(value)

    def mark_keyboard_custom(*_) -> None:
        if keyboard_var.get() not in launcher.KEYBOARD_PRESETS.values():
            keyboard_preset_var.set("Custom")

    def mark_pad_custom(*_) -> None:
        if gamepad_var.get() not in launcher.PAD_PRESETS.values():
            pad_preset_var.set("Custom")

    keyboard_combo.bind("<<ComboboxSelected>>", apply_keyboard_preset)
    pad_combo.bind("<<ComboboxSelected>>", apply_pad_preset)
    keyboard_var.trace_add("write", mark_keyboard_custom)
    gamepad_var.trace_add("write", mark_pad_custom)

    def sync_control_presets() -> None:
        for label, value in launcher.KEYBOARD_PRESETS.items():
            if keyboard_var.get() == value:
                keyboard_preset_var.set(label)
                break
        else:
            keyboard_preset_var.set("Custom")
        for label, value in launcher.PAD_PRESETS.items():
            if gamepad_var.get() == value:
                pad_preset_var.set(label)
                break
        else:
            pad_preset_var.set("Custom")

    def reset_controls() -> None:
        keyboard_preset_var.set("Default (arrows + Z/X/S/A/Q/W)")
        pad_preset_var.set("D-pad + A/B/X/Y (default)")
        keyboard_var.set("")
        gamepad_var.set("")

    def open_remap_dialog() -> None:
        try:
            key_values = launcher_bindings.parse_keyboard(keyboard_var.get())
            pad_values = launcher_bindings.parse_pad(gamepad_var.get())
        except ValueError:
            key_values = launcher_bindings.DEFAULT_KEYBOARD
            pad_values = launcher_bindings.DEFAULT_PAD
        result = launcher_remap.open_remap(
            root, mono, key_values, pad_values, motion
        )
        if result is None:
            return
        key_values, pad_values = result
        keyboard_var.set(
            launcher_bindings.save_text(
                key_values, launcher_bindings.DEFAULT_KEYBOARD
            )
        )
        gamepad_var.set(
            launcher_bindings.save_text(pad_values, launcher_bindings.DEFAULT_PAD)
        )
        sync_control_presets()

    def current_save() -> Path:
        work = Path(work_var.get()) if work_var.get().strip() else launcher.DEFAULT_WORK
        return (work / "state" / "kirby.sav").resolve()

    def on_backup() -> None:
        try:
            path = launcher.save_tool.backup_save(current_save())
            append(f"backed up save to {path}\n")
        except SystemExit as error:
            append(f"\n{error}\n")

    def on_import() -> None:
        path = filedialog.askopenfilename(
            title="Import a Kirby Mass Attack save",
            filetypes=[
                ("Kirby Mass Attack save", "*.sav *.dsv *.duc"),
                ("All files", "*.*"),
            ],
        )
        if not path:
            return
        try:
            backup = launcher.save_tool.import_save(Path(path), current_save())
            if backup:
                append(f"previous save backed up to {backup}\n")
            append(f"imported {path}\n")
        except SystemExit as error:
            append(f"\n{error}\n")

    def snapshot() -> dict:
        # Preserve keys the launcher does not own, such as the in-game Saves
        # page's autosave/autoload policy written while the game was running.
        data: dict = {}
        try:
            data = json.loads(settings_path.read_text(encoding="utf-8"))
        except Exception:
            data = {}
        data.update(
            {
                "rom": rom_var.get(),
                "work": work_var.get(),
                "layout": layout_var.get(),
                "window_scale": scale_var.get(),
                "window_scale_top": top_scale_var.get(),
                "window_scale_bottom": bottom_scale_var.get(),
                "fullscreen": fullscreen_var.get(),
                "supersampling": supersample_var.get(),
                "texture_upscale": upscale_var.get(),
                "antialiasing": aa_var.get(),
                "virtual_stylus": stylus_var.get(),
                "keyboard_bindings": keyboard_var.get(),
                "gamepad_bindings": gamepad_var.get(),
                "keyboard_preset": keyboard_preset_var.get(),
                "pad_preset": pad_preset_var.get(),
            }
        )
        return data

    def save_settings() -> None:
        settings_path.parent.mkdir(parents=True, exist_ok=True)
        settings_path.write_text(json.dumps(snapshot(), indent=2), encoding="utf-8")

    def refresh_from_disk() -> None:
        """Pick up Esc-menu changes the runner wrote while it was open."""
        try:
            data = json.loads(settings_path.read_text(encoding="utf-8"))
        except Exception:
            return
        rom_var.set(data.get("rom", rom_var.get()))
        work_var.set(data.get("work", work_var.get()))
        layout_var.set(data.get("layout", layout_var.get()))
        scale_var.set(data.get("window_scale", scale_var.get()))
        top_scale_var.set(
            data.get("window_scale_top", top_scale_var.get())
        )
        bottom_scale_var.set(
            data.get("window_scale_bottom", bottom_scale_var.get())
        )
        fullscreen_var.set(data.get("fullscreen", fullscreen_var.get()))
        supersample_var.set(data.get("supersampling", supersample_var.get()))
        upscale_var.set(data.get("texture_upscale", upscale_var.get()))
        aa_var.set(data.get("antialiasing", aa_var.get()))
        stylus_var.set(data.get("virtual_stylus", stylus_var.get()))
        keyboard_var.set(data.get("keyboard_bindings", keyboard_var.get()))
        gamepad_var.set(data.get("gamepad_bindings", gamepad_var.get()))
        sync_control_presets()

    def extra_args() -> list[str]:
        args = [
            "--screen-layout",
            layout_var.get(),
            "--window-scale",
            scale_var.get(),
            "--window-scale-top",
            top_scale_var.get(),
            "--window-scale-bottom",
            bottom_scale_var.get(),
            "--fullscreen",
            fullscreen_var.get(),
            "--supersampling",
            supersample_var.get(),
            "--texture-upscale",
            upscale_var.get(),
            "--antialiasing",
            aa_var.get(),
            "--virtual-stylus",
            stylus_var.get(),
        ]
        if keyboard_var.get().strip():
            args += ["--keyboard-bindings", keyboard_var.get().strip()]
        if gamepad_var.get().strip():
            args += ["--gamepad-bindings", gamepad_var.get().strip()]
        return args

    def update_action_buttons(*_) -> None:
        built = has_build()
        stale = built and needs_rebuild()
        if built:
            build_button.pack_forget()
            if not play_button.winfo_manager():
                play_button.pack(side="left", padx=(0, 8))
            if not rebuild_button.winfo_manager():
                rebuild_button.pack(side="left")
            play_button.enable(not stale)
            rebuild_button.enable(True)
        else:
            play_button.pack_forget()
            rebuild_button.pack_forget()
            if not build_button.winfo_manager():
                build_button.pack(side="left")
            build_button.enable(True)
        if stale:
            status_var.set("REBUILD REQUIRED")
            beacon.set("hollow")
        elif built:
            status_var.set("READY")
            beacon.set("ready")
        else:
            status_var.set("BUILD REQUIRED")
            beacon.set("hollow")

    def run_task(task, label: str, show_progress: bool = False) -> None:
        nonlocal progress_running, progress_buffer, progress_fraction
        nonlocal progress_start, progress_tick_id
        build_button.enable(False)
        play_button.enable(False)
        rebuild_button.enable(False)
        status_var.set(label)
        beacon.set("busy")
        progress_running = show_progress
        if show_progress:
            progress_buffer = ""
            progress_fraction = 0.0
            progress_start = time.monotonic()
            progress.reset()
            progress.busy(True)
            eta_var.set("ETA --:--")
            progress_frame.pack(side="right", padx=(10, 0))
            progress_tick_id = None
            progress_tick()
        else:
            progress_frame.pack_forget()

        def done() -> None:
            nonlocal progress_running, progress_tick_id
            progress_running = False
            if progress_tick_id is not None:
                try:
                    root.after_cancel(progress_tick_id)
                except tk.TclError:
                    pass
                progress_tick_id = None
            progress.busy(False)
            progress_frame.pack_forget()
            eta_var.set("")
            refresh_from_disk()
            update_action_buttons()
            launcher_motion.flash(
                motion, log_box, "highlightbackground", LINE, INK
            )

        def worker() -> None:
            try:
                with contextlib.redirect_stdout(launcher.Tee(append)):
                    with contextlib.redirect_stderr(launcher.Tee(append)):
                        task()
            except SystemExit as error:
                append(f"\n{error}\n")
            except Exception as error:  # pragma: no cover - GUI path
                append(f"\n{type(error).__name__}: {error}\n")
            finally:
                root.after(0, done)

        threading.Thread(target=worker, daemon=True).start()

    def on_build() -> None:
        rom = rom_var.get().strip()
        if not rom:
            messagebox.showerror(
                "Kirby Mass Attack",
                "Select a USA ROM first.",
                parent=root,
            )
            return
        if launcher.read_game_code(Path(rom)) == "TADP":
            messagebox.showerror(
                "Kirby Mass Attack",
                launcher.EUROPE_ROM_MESSAGE,
                parent=root,
            )
            return
        args = argparse.Namespace(
            game=Path(rom),
            rom=None,
            work=Path(work_var.get()) if work_var.get().strip() else None,
            mods=None,
            toolchain=None,
            sdl3_prefix=None,
            recompiler=None,
            jobs=max(1, os.cpu_count() or 2),
            overlays=True,
            no_coverage=False,
            force=True,
            dry_run=False,
        )
        save_settings()
        append("building...\n")
        run_task(
            lambda: launcher.prepare(args), "BUILDING", show_progress=True
        )

    def on_play() -> None:
        if not has_build():
            messagebox.showerror(
                "Kirby Mass Attack",
                "No build found. Press BUILD first.",
                parent=root,
            )
            return
        if needs_rebuild():
            messagebox.showwarning(
                "Kirby Mass Attack",
                "The recompiler or generated-bank inputs changed. Rebuild the "
                "game before playing so the new runner and banks are used.",
                parent=root,
            )
            rebuild_button.focus_set()
            return
        save_settings()
        args = argparse.Namespace(
            game=None,
            rom=Path(rom_var.get()) if rom_var.get().strip() else None,
            work=Path(work_var.get()) if work_var.get().strip() else None,
            save_path=None,
            no_save=False,
            dry_run=False,
        )
        append("starting...\n")
        run_task(lambda: launcher.play_game(args, extra_args()), "RUNNING")

    build_button.set_command(on_build)
    play_button.set_command(on_play)
    work_var.trace_add("write", update_action_buttons)
    update_action_buttons()
    root.update_idletasks()
    _dark_title_bar(root)
    _center(root)
    for index, (widget, option, color) in enumerate(reveal):
        launcher_motion.fade_in(
            motion, widget, option, color, delay=40 + index * 55
        )
    launcher_motion.fade_window(root, motion)
    launcher_update_ui.schedule_update_check(
        root, current_work(), launcher.app_version(), mono, motion
    )
    root.mainloop()
    return 0
