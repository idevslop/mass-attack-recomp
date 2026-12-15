#!/usr/bin/env python3
"""Capture-based control remapping for the desktop launcher.

Keyboard rows listen for the next Tk keypress and store its SDL scancode.
Controller rows poll XInput on Windows and store the same button+1 or axis
encoding the runner expects, so players never have to type numeric codes.
"""

from __future__ import annotations

import ctypes
import math
import os
import tkinter as tk
from tkinter import ttk

import launcher_motion
from launcher_bindings import (
    BUTTONS,
    DEFAULT_KEYBOARD,
    DEFAULT_PAD,
    REMAP_INDICES,
    assign_remap_binding,
    keyboard_name,
    key_to_scancode,
    pad_name,
)

BG = "#0b0b0b"
PANEL = "#111111"
FIELD = "#050505"
LINE = "#2a2a2a"
INK = "#f2f2f2"
DIM = "#a8a8a8"
FAINT = "#6f6f6f"


class _XINPUT_GAMEPAD(ctypes.Structure):
    _fields_ = [
        ("wButtons", ctypes.c_ushort),
        ("bLeftTrigger", ctypes.c_ubyte),
        ("bRightTrigger", ctypes.c_ubyte),
        ("sThumbLX", ctypes.c_short),
        ("sThumbLY", ctypes.c_short),
        ("sThumbRX", ctypes.c_short),
        ("sThumbRY", ctypes.c_short),
    ]


class _XINPUT_STATE(ctypes.Structure):
    _fields_ = [
        ("dwPacketNumber", ctypes.c_ulong),
        ("Gamepad", _XINPUT_GAMEPAD),
    ]


_PAD_BUTTON_CODES = (
    (0x0001, 12),  # D-pad up
    (0x0002, 13),  # D-pad down
    (0x0004, 14),  # D-pad left
    (0x0008, 15),  # D-pad right
    (0x0010, 7),  # Start
    (0x0020, 5),  # Back
    (0x0040, 8),  # Left stick click
    (0x0080, 9),  # Right stick click
    (0x0100, 10),  # Left shoulder
    (0x0200, 11),  # Right shoulder
    (0x1000, 1),  # A
    (0x2000, 2),  # B
    (0x4000, 3),  # X
    (0x8000, 4),  # Y
)


def _pressed_button_code(pressed: int) -> int | None:
    for bit, code in _PAD_BUTTON_CODES:
        if pressed & bit:
            return code
    return None


def _axis_code(pad: _XINPUT_GAMEPAD) -> int | None:
    # SDL normalises stick Y as negative-up. XInput reports positive-up.
    if pad.sThumbLX < -20000:
        return 100
    if pad.sThumbLX > 20000:
        return 101
    if pad.sThumbLY > 20000:
        return 102
    if pad.sThumbLY < -20000:
        return 103
    if pad.sThumbRX < -20000:
        return 104
    if pad.sThumbRX > 20000:
        return 105
    if pad.sThumbRY > 20000:
        return 106
    if pad.sThumbRY < -20000:
        return 107
    if pad.bLeftTrigger > 128:
        return 109
    if pad.bRightTrigger > 128:
        return 111
    return None


def _pad_active(pad: _XINPUT_GAMEPAD) -> bool:
    return bool(
        pad.wButtons
        or abs(pad.sThumbLX) > 12000
        or abs(pad.sThumbLY) > 12000
        or abs(pad.sThumbRX) > 12000
        or abs(pad.sThumbRY) > 12000
        or pad.bLeftTrigger > 30
        or pad.bRightTrigger > 30
    )


class _XInput:
    def __init__(self) -> None:
        self.dll = None
        self.error = "Controller capture is only available on Windows."
        if os.name != "nt":
            return
        for name in ("xinput1_4.dll", "xinput1_3.dll", "xinput9_1_0.dll"):
            try:
                dll = ctypes.WinDLL(name)
                dll.XInputGetState.argtypes = [
                    ctypes.c_ulong,
                    ctypes.POINTER(_XINPUT_STATE),
                ]
                dll.XInputGetState.restype = ctypes.c_ulong
                self.dll = dll
                self.error = ""
                return
            except OSError:
                continue
        self.error = "XInput was not found; use a controller preset instead."

    @property
    def available(self) -> bool:
        return self.dll is not None

    def poll(self) -> tuple[int, _XINPUT_GAMEPAD] | None:
        if self.dll is None:
            return None
        for index in range(4):
            state = _XINPUT_STATE()
            if self.dll.XInputGetState(index, ctypes.byref(state)) == 0:
                return index, state.Gamepad
        return None


def _center(window: tk.Toplevel, parent: tk.Misc) -> None:
    window.update_idletasks()
    width = window.winfo_width()
    height = window.winfo_height()
    x = parent.winfo_rootx() + (parent.winfo_width() - width) // 2
    y = parent.winfo_rooty() + (parent.winfo_height() - height) // 2
    window.geometry(f"+{max(0, x)}+{max(0, y)}")


def _dark_title_bar(window: tk.Toplevel) -> None:
    if os.name != "nt":
        return
    try:
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
        value = ctypes.c_int(1)
        for attribute in (20, 19):
            result = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value)
            )
            if result == 0:
                break
    except Exception:
        pass


class RemapDialog(tk.Toplevel):
    def __init__(
        self,
        parent: tk.Misc,
        mono: str,
        keyboard: tuple[int, ...],
        gamepad: tuple[int, ...],
        on_save,
        motion: launcher_motion.Motion,
    ) -> None:
        super().__init__(parent)
        self.title("Remap controls")
        self.configure(bg=BG)
        self.resizable(False, False)
        self.transient(parent)
        self.mono = mono
        self.on_save = on_save
        self.motion = motion
        self.key_values = tuple(keyboard)
        self.pad_values = tuple(gamepad)
        self.key_vars = [tk.StringVar(self) for _ in BUTTONS]
        self.pad_vars = [tk.StringVar(self) for _ in BUTTONS]
        self.key_buttons: dict[int, ttk.Button] = {}
        self.pad_buttons: dict[int, ttk.Button] = {}
        self.value_labels: dict[tuple[str, int], tk.Label] = {}
        self._pulse_label: tk.Label | None = None
        self._pulse_key = object()
        self.capture_kind: str | None = None
        self.capture_index: int | None = None
        self._key_handler = None
        self._poll_id = None
        self._last_buttons = 0
        self._needs_release = False
        self._xinput = _XInput()
        self._status = tk.StringVar(
            self, value="Select an action, then press BIND."
        )
        self._pad_status = tk.StringVar(self, value="")
        self._build()
        self._refresh()
        self._update_pad_status()
        _center(self, parent)
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self.grab_set()
        _dark_title_bar(self)
        self.focus_force()
        self._schedule_poll(100)
        launcher_motion.fade_window(self, motion)

    def _build(self) -> None:
        outer = ttk.Frame(self, padding=(20, 18, 20, 14))
        outer.pack(fill="both", expand=True)
        tk.Label(
            outer,
            text="REMAP CONTROLS",
            bg=BG,
            fg=INK,
            font=(self.mono, 18, "bold"),
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            outer,
            text=(
                "Only L, R and Start are used in-game. Press BIND, then the key "
                "or controller input."
            ),
            bg=BG,
            fg=DIM,
            font=(self.mono, 10),
            anchor="w",
        ).pack(fill="x", pady=(2, 0))
        ttk.Separator(outer, orient="horizontal").pack(fill="x", pady=(14, 12))

        self.notebook = ttk.Notebook(outer)
        self.notebook.pack(fill="both", expand=True)
        keyboard_page = ttk.Frame(self.notebook, padding=(14, 12))
        pad_page = ttk.Frame(self.notebook, padding=(14, 12))
        self.notebook.add(keyboard_page, text=" KEYBOARD ")
        self.notebook.add(pad_page, text=" CONTROLLER ")

        self._build_page(keyboard_page, "key", show_pad_status=False)
        self._build_page(pad_page, "pad", show_pad_status=True)

        tk.Label(
            outer,
            textvariable=self._status,
            bg=BG,
            fg=DIM,
            font=(self.mono, 9),
            anchor="w",
        ).pack(fill="x", pady=(12, 0))

        footer = ttk.Frame(outer)
        footer.pack(fill="x", pady=(10, 0))
        ttk.Button(
            footer,
            text="RESTORE DEFAULTS",
            style="Small.TButton",
            command=self._restore,
        ).pack(side="left")
        ttk.Button(
            footer,
            text="CANCEL",
            style="Small.TButton",
            command=self._cancel,
        ).pack(side="right")
        ttk.Button(
            footer,
            text="SAVE",
            style="Primary.TButton",
            command=self._save,
        ).pack(side="right", padx=(0, 8))

    def _build_page(self, page: ttk.Frame, kind: str, show_pad_status: bool) -> None:
        if show_pad_status:
            tk.Label(
                page,
                textvariable=self._pad_status,
                bg=BG,
                fg=FAINT,
                font=(self.mono, 9, "bold"),
                anchor="w",
            ).pack(fill="x", pady=(0, 8))
        body = ttk.Frame(page)
        body.pack(fill="both", expand=True)
        self._build_rows(body, kind, REMAP_INDICES)

    def _build_rows(
        self, page: ttk.Frame, kind: str, indices: tuple[int, ...]
    ) -> None:
        page.columnconfigure(1, weight=1)
        tk.Label(
            page,
            text="ACTION",
            bg=BG,
            fg=FAINT,
            font=(self.mono, 8, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="w", pady=(0, 4))
        tk.Label(
            page,
            text="BINDING",
            bg=BG,
            fg=FAINT,
            font=(self.mono, 8, "bold"),
            anchor="w",
        ).grid(row=0, column=1, sticky="w", padx=(8, 0), pady=(0, 4))

        variables = self.key_vars if kind == "key" else self.pad_vars
        buttons = self.key_buttons if kind == "key" else self.pad_buttons
        for row, index in enumerate(indices, start=1):
            tk.Label(
                page,
                text=BUTTONS[index],
                bg=BG,
                fg=DIM,
                font=(self.mono, 10),
                anchor="w",
                width=8,
            ).grid(row=row, column=0, sticky="w", pady=3)
            value = tk.Label(
                page,
                textvariable=variables[index],
                bg=FIELD,
                fg=INK,
                font=(self.mono, 10),
                anchor="w",
                padx=9,
                pady=5,
                highlightbackground=LINE,
                highlightthickness=1,
                width=18,
            )
            value.grid(row=row, column=1, sticky="ew", padx=(8, 10), pady=3)
            self.value_labels[(kind, index)] = value
            bind = ttk.Button(
                page,
                text="BIND",
                style="Small.TButton",
                width=6,
                command=lambda i=index: self._begin(kind, i),
            )
            bind.grid(row=row, column=2, padx=(0, 4), pady=3)
            ttk.Button(
                page,
                text="CLEAR",
                style="Ghost.TButton",
                width=6,
                command=lambda i=index: self._clear(kind, i),
            ).grid(row=row, column=3, pady=3)
            buttons[index] = bind

    def _refresh(self) -> None:
        for variable, code in zip(self.key_vars, self.key_values):
            variable.set(keyboard_name(code))
        for variable, code in zip(self.pad_vars, self.pad_values):
            variable.set(pad_name(code))

    def _update_pad_status(self) -> None:
        if not self._xinput.available:
            self._pad_status.set("CONTROLLER CAPTURE UNAVAILABLE")
            return
        found = self._xinput.poll()
        if found is None:
            self._pad_status.set("NO CONTROLLER DETECTED")
        else:
            self._pad_status.set(f"CONTROLLER {found[0] + 1} CONNECTED")

    def _begin(self, kind: str, index: int) -> None:
        self._end_capture()
        if kind == "pad":
            found = self._xinput.poll() if self._xinput.available else None
            if found is None:
                self._pick_pad(index)
                return
            self._needs_release = _pad_active(found[1])
            self._last_buttons = found[1].wButtons
        self.capture_kind = kind
        self.capture_index = index
        buttons = self.key_buttons if kind == "key" else self.pad_buttons
        buttons[index].configure(text="PRESS...")
        self._start_pulse(self.value_labels[(kind, index)])
        if kind == "key":
            self._status.set(f"Press a key for {BUTTONS[index]}. Esc cancels.")
            self._key_handler = self.bind("<KeyPress>", self._on_key, add="+")
            self.after(0, self.focus_force)
        else:
            if self._needs_release:
                self._status.set(
                    f"Release the controller, then bind {BUTTONS[index]}."
                )
            else:
                self._status.set(
                    f"Press a button or move a stick for {BUTTONS[index]}. Esc cancels."
                )
            self._schedule_poll(16)

    def _on_key(self, event: tk.Event) -> str:
        if self.capture_kind != "key" or self.capture_index is None:
            return "break"
        if event.keysym == "Escape":
            self._end_capture("Remap cancelled.")
            return "break"
        code = key_to_scancode(event.keysym)
        if code is None:
            self._status.set(
                f"{event.keysym} has no SDL scancode; try another key."
            )
            return "break"
        index = self.capture_index
        self.key_values = assign_remap_binding(self.key_values, index, code)
        self._end_capture(f"{BUTTONS[index]} = {keyboard_name(code)}.")
        self._refresh()
        return "break"

    def _pick_pad(self, index: int) -> None:
        button = self.pad_buttons[index]
        menu = tk.Menu(
            self,
            tearoff=0,
            bg=PANEL,
            fg=INK,
            activebackground=INK,
            activeforeground=BG,
            font=(self.mono, 10),
            bd=1,
            relief="solid",
        )
        options: list[tuple[str, int] | None] = [
            ("Unbound", 0),
            None,
            ("A", 1),
            ("B", 2),
            ("X", 3),
            ("Y", 4),
            None,
            ("D-Pad Up", 12),
            ("D-Pad Down", 13),
            ("D-Pad Left", 14),
            ("D-Pad Right", 15),
            None,
            ("LB", 10),
            ("RB", 11),
            ("Back", 5),
            ("Start", 7),
            ("Guide", 6),
            ("Left Stick Click", 8),
            ("Right Stick Click", 9),
            None,
            ("Left Stick Left", 100),
            ("Left Stick Right", 101),
            ("Left Stick Up", 102),
            ("Left Stick Down", 103),
            ("Right Stick Left", 104),
            ("Right Stick Right", 105),
            ("Right Stick Up", 106),
            ("Right Stick Down", 107),
            ("Left Trigger", 109),
            ("Right Trigger", 111),
        ]
        for option in options:
            if option is None:
                menu.add_separator()
            else:
                label, code = option
                menu.add_command(
                    label=label,
                    command=lambda c=code: self._assign_pad(index, c),
                )
        self._status.set(
            "No controller detected. Choose a control from the list."
        )
        try:
            menu.tk_popup(
                button.winfo_rootx(),
                button.winfo_rooty() + button.winfo_height(),
            )
        finally:
            menu.grab_release()
            menu.destroy()

    def _assign_pad(self, index: int, code: int) -> None:
        self.pad_values = assign_remap_binding(self.pad_values, index, code)
        self._refresh()
        self._status.set(f"{BUTTONS[index]} = {pad_name(code)}.")

    def _clear(self, kind: str, index: int) -> None:
        self._end_capture()
        if kind == "key":
            self.key_values = assign_remap_binding(self.key_values, index, 0)
        else:
            self.pad_values = assign_remap_binding(self.pad_values, index, 0)
        self._refresh()
        self._status.set(f"{BUTTONS[index]} unbound.")

    def _restore(self) -> None:
        self._end_capture()
        self.key_values = DEFAULT_KEYBOARD
        self.pad_values = DEFAULT_PAD
        self._refresh()
        self._status.set("Default keyboard and controller layouts restored.")

    def _start_pulse(self, label: tk.Label) -> None:
        self._stop_pulse()
        if not self.motion.enabled:
            return
        self._pulse_label = label
        clock = [0.0]

        def step(dt: float) -> bool:
            clock[0] += dt
            wave = 0.5 + 0.5 * math.sin(clock[0] * math.tau * 1.6)
            label.configure(
                highlightbackground=launcher_motion.lerp_color(LINE, INK, wave)
            )
            return True

        self.motion.run(self._pulse_key, step)

    def _stop_pulse(self) -> None:
        self.motion.stop(self._pulse_key)
        if self._pulse_label is not None:
            try:
                self._pulse_label.configure(highlightbackground=LINE)
            except tk.TclError:
                pass
            self._pulse_label = None

    def _end_capture(self, message: str | None = None) -> None:
        self._stop_pulse()
        if self._key_handler is not None:
            try:
                self.unbind("<KeyPress>", self._key_handler)
            except tk.TclError:
                pass
            self._key_handler = None
        if self.capture_kind == "key" and self.capture_index is not None:
            button = self.key_buttons.get(self.capture_index)
            if button is not None:
                button.configure(text="BIND")
        elif self.capture_kind == "pad" and self.capture_index is not None:
            button = self.pad_buttons.get(self.capture_index)
            if button is not None:
                button.configure(text="BIND")
        self.capture_kind = None
        self.capture_index = None
        self._needs_release = False
        if message is not None:
            self._status.set(message)

    def _schedule_poll(self, delay: int) -> None:
        if self._poll_id is not None:
            try:
                self.after_cancel(self._poll_id)
            except tk.TclError:
                pass
        self._poll_id = self.after(delay, self._poll)

    def _poll(self) -> None:
        self._poll_id = None
        if not self.winfo_exists():
            return
        delay = 100
        if self._xinput.available:
            found = self._xinput.poll()
            if found is None:
                self._pad_status.set("NO CONTROLLER DETECTED")
            else:
                self._pad_status.set(f"CONTROLLER {found[0] + 1} CONNECTED")
                if self.capture_kind == "pad" and self.capture_index is not None:
                    delay = 16
                    self._poll_capture(found[1])
        if self.winfo_exists():
            self._schedule_poll(delay)

    def _poll_capture(self, pad: _XINPUT_GAMEPAD) -> None:
        if self._needs_release:
            if not _pad_active(pad):
                self._needs_release = False
                self._status.set("Ready. Press a button or move a stick.")
            self._last_buttons = pad.wButtons
            return
        pressed = pad.wButtons & ~self._last_buttons
        self._last_buttons = pad.wButtons
        code = _pressed_button_code(pressed)
        if code is None:
            code = _axis_code(pad)
        if code is None:
            return
        index = self.capture_index
        if index is None:
            return
        self.pad_values = assign_remap_binding(self.pad_values, index, code)
        self._end_capture(f"{BUTTONS[index]} = {pad_name(code)}.")
        self._refresh()

    def _save(self) -> None:
        self._end_capture()
        self.on_save(self.key_values, self.pad_values)
        self._close()

    def _cancel(self) -> None:
        self._close()

    def _close(self) -> None:
        self._end_capture()
        if self._poll_id is not None:
            try:
                self.after_cancel(self._poll_id)
            except tk.TclError:
                pass
            self._poll_id = None
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.destroy()


def open_remap(
    parent: tk.Misc,
    mono: str,
    keyboard: tuple[int, ...],
    gamepad: tuple[int, ...],
    motion: launcher_motion.Motion,
) -> tuple[tuple[int, ...], tuple[int, ...]] | None:
    result: dict[str, tuple[tuple[int, ...], tuple[int, ...]]] = {}

    def save(keys: tuple[int, ...], pads: tuple[int, ...]) -> None:
        result["value"] = (keys, pads)

    dialog = RemapDialog(parent, mono, keyboard, gamepad, save, motion)
    parent.wait_window(dialog)
    return result.get("value")
