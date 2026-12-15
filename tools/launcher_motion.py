#!/usr/bin/env python3
"""Motion and canvas widgets for the desktop launcher.

Every animation runs from one Tk timer that stops as soon as nothing is
moving, so an idle launcher does no extra work. Set KMA_REDUCED_MOTION=1 to
turn motion off entirely; values then snap to their final state.
"""

from __future__ import annotations

import math
import os
import time
import tkinter as tk
from tkinter import font as tkfont
from typing import Callable

BG = "#0b0b0b"
PANEL = "#111111"
FIELD = "#050505"
LINE = "#2a2a2a"
INK = "#f2f2f2"
DIM = "#a8a8a8"
FAINT = "#6f6f6f"
PRESSED = "#cfcfcf"

FRAME_MS = 16
REDUCED = os.environ.get("KMA_REDUCED_MOTION", "") == "1"


def lerp_color(start: str, end: str, t: float) -> str:
    t = max(0.0, min(1.0, t))
    a = [int(start[i : i + 2], 16) for i in (1, 3, 5)]
    b = [int(end[i : i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def approach(value: float, target: float, dt: float, rate: float) -> float:
    """Move value toward target, frame-rate independent, snapping when close."""
    value += (target - value) * (1.0 - math.exp(-rate * dt))
    return target if abs(target - value) < 0.002 else value


class Motion:
    """A single timer that drives every registered animation step."""

    def __init__(self, root: tk.Misc) -> None:
        self.root = root
        self.enabled = not REDUCED
        self._jobs: dict[object, Callable[[float], bool]] = {}
        self._timer: str | None = None
        self._last = 0.0

    def run(self, key: object, step: Callable[[float], bool]) -> None:
        """Call step(dt) every frame until it returns False or is replaced."""
        self._jobs[key] = step
        if self._timer is None:
            self._last = time.monotonic()
            self._timer = self.root.after(FRAME_MS, self._tick)

    def stop(self, key: object) -> None:
        self._jobs.pop(key, None)

    def _tick(self) -> None:
        self._timer = None
        now = time.monotonic()
        dt = min(now - self._last, 0.1)
        self._last = now
        for key, step in list(self._jobs.items()):
            try:
                keep = step(dt)
            except tk.TclError:  # the widget was destroyed mid-animation
                keep = False
            if not keep and self._jobs.get(key) is step:
                del self._jobs[key]
        if self._jobs and self._timer is None:
            self._timer = self.root.after(FRAME_MS, self._tick)


class Eased:
    """A number that glides toward its target; call set() to animate it."""

    def __init__(
        self,
        motion: Motion,
        value: float = 0.0,
        rate: float = 12.0,
        on_change: Callable[[float], None] | None = None,
        on_settle: Callable[[], None] | None = None,
    ) -> None:
        self.motion = motion
        self.value = float(value)
        self.target = float(value)
        self.rate = rate
        self.on_change = on_change
        self.on_settle = on_settle
        self._key = object()

    def set(self, target: float) -> None:
        self.target = float(target)
        if not self.motion.enabled:
            self.value = self.target
            self._emit()
            self._settle()
        elif self.value != self.target:
            self.motion.run(self._key, self._step)

    def _emit(self) -> None:
        if self.on_change is not None:
            self.on_change(self.value)

    def _settle(self) -> None:
        if self.on_settle is not None:
            self.on_settle()

    def _step(self, dt: float) -> bool:
        self.value = approach(self.value, self.target, dt, self.rate)
        self._emit()
        if self.value == self.target:
            self._settle()
            return False
        return True


def fade_in(
    motion: Motion,
    widget: tk.Misc,
    option: str,
    color: str,
    *,
    start: str = BG,
    delay: int = 0,
    rate: float = 9.0,
) -> None:
    """Ease one colour option from the background up to its final colour."""
    widget.configure(**{option: start})
    eased = Eased(
        motion,
        0.0,
        rate,
        on_change=lambda v: widget.configure(
            **{option: lerp_color(start, color, v)}
        ),
    )
    widget.after(delay, lambda: eased.set(1.0))


def flash(
    motion: Motion,
    widget: tk.Misc,
    option: str,
    base: str,
    color: str,
    hold_ms: int = 300,
) -> None:
    """Briefly lift a colour option to `color`, then ease it back to `base`."""
    eased = Eased(
        motion,
        0.0,
        8.0,
        on_change=lambda v: widget.configure(**{option: lerp_color(base, color, v)}),
    )
    eased.set(1.0)
    widget.after(hold_ms, lambda: eased.set(0.0))


def fade_window(window: tk.Misc, motion: Motion) -> None:
    """Fade a top-level window in where the platform supports window alpha."""
    try:
        window.attributes("-alpha", 0.0)
    except tk.TclError:
        return
    eased = Eased(
        motion,
        0.0,
        10.0,
        on_change=lambda v: window.attributes("-alpha", max(0.01, v)),
    )
    window.after(30, lambda: eased.set(1.0))


class Pill(tk.Canvas):
    """Rectangular action button whose colours ease on hover and press."""

    def __init__(
        self,
        parent: tk.Misc,
        motion: Motion,
        text: str,
        font: tuple,
        *,
        solid: bool = False,
        command: Callable[[], None] | None = None,
    ) -> None:
        padx, pady = (18, 7) if solid else (12, 6)
        face = tkfont.Font(root=parent, font=font)
        width = face.measure(text) + 2 * padx + 2
        height = face.metrics("linespace") + 2 * pady
        super().__init__(
            parent,
            width=width,
            height=height,
            bg=BG,
            bd=0,
            highlightthickness=1,
            highlightbackground=BG,
            highlightcolor=DIM,
            cursor="hand2",
            takefocus=True,
        )
        self._solid = solid
        self._command = command
        self._size = (width, height)
        self._enabled = True
        self._pressed = False
        self._hover = Eased(motion, 0.0, 16.0, on_change=self._paint)
        self._rect = self.create_rectangle(
            0.5, 0.5, width - 0.5, height - 0.5, width=1
        )
        self._label = self.create_text(
            width / 2, height / 2, text=text, font=font
        )
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Return>", lambda _e: self._fire())
        self.bind("<space>", lambda _e: self._fire())
        self._paint(0.0)

    def set_command(self, command: Callable[[], None]) -> None:
        self._command = command

    def enable(self, flag: bool) -> None:
        self._enabled = flag
        self._pressed = False
        self.configure(cursor="hand2" if flag else "arrow")
        if not flag:
            self._hover.set(0.0)
        self._paint()

    def _enter(self, _event) -> None:
        if self._enabled:
            self._hover.set(1.0)

    def _leave(self, _event) -> None:
        self._pressed = False
        self._hover.set(0.0)
        self._paint()

    def _press(self, _event) -> None:
        if self._enabled:
            self._pressed = True
            self._paint()

    def _release(self, event) -> None:
        if not self._pressed:
            return
        self._pressed = False
        width, height = self._size
        inside = 0 <= event.x < width and 0 <= event.y < height
        self._paint()
        if inside:
            self._fire()

    def _fire(self) -> None:
        if self._enabled and self._command is not None:
            self._command()

    def _paint(self, t: float | None = None) -> None:
        if t is None:
            t = self._hover.value
        offset = 1 if self._pressed else 0
        if not self._enabled:
            fill, edge, ink = PANEL, LINE, FAINT
        elif self._solid:
            fill = PRESSED if self._pressed else lerp_color(INK, DIM, t)
            edge, ink = fill, BG
        elif self._pressed:
            fill, edge, ink = DIM, DIM, BG
        else:
            fill = lerp_color(PANEL, INK, t)
            edge = lerp_color(LINE, INK, t)
            ink = lerp_color(DIM, BG, t)
        self.itemconfigure(self._rect, fill=fill, outline=edge)
        self.itemconfigure(self._label, fill=ink)
        self.coords(self._label, self._size[0] / 2, self._size[1] / 2 + offset)


class Gauge(tk.Canvas):
    """Slim progress bar that glides to new values and sheens while busy."""

    def __init__(
        self, parent: tk.Misc, motion: Motion, length: int, thickness: int = 5
    ) -> None:
        super().__init__(
            parent,
            width=length,
            height=thickness,
            bg=BG,
            bd=0,
            highlightthickness=0,
        )
        self._motion = motion
        self._length = length
        self._thickness = thickness
        self._busy = False
        self._phase = 0.0
        self._shimmer_key = object()
        self._track = self.create_rectangle(
            0, 0, length - 1, thickness - 1, fill=FIELD, outline=LINE
        )
        self._fill = self.create_rectangle(
            1, 1, 1, thickness - 1, fill=INK, outline=""
        )
        self._sheen = self.create_rectangle(
            0, 0, 0, 0, fill=DIM, outline="", state="hidden"
        )
        self._value = Eased(motion, 0.0, 7.0, on_change=self._draw)

    def set(self, fraction: float) -> None:
        self._value.set(max(0.0, min(1.0, fraction)))

    def reset(self) -> None:
        self._value.value = 0.0
        self._value.target = 0.0
        self._draw(0.0)

    def busy(self, active: bool) -> None:
        self._busy = active
        if active and self._motion.enabled:
            self._motion.run(self._shimmer_key, self._shimmer)
        else:
            self._motion.stop(self._shimmer_key)
        self._draw()

    def _shimmer(self, dt: float) -> bool:
        self._phase = (self._phase + dt * 0.7) % 1.0
        self._draw()
        return True

    def _draw(self, value: float | None = None) -> None:
        if value is None:
            value = self._value.value
        span = self._length - 2
        end = 1 + span * value
        self.coords(self._fill, 1, 1, end, self._thickness - 1)
        self.itemconfigure(self._fill, state="normal" if value > 0 else "hidden")
        state = "hidden"
        if self._busy and value > 0:
            width = max(10.0, span * 0.2)
            x0 = 1 + (span + width) * self._phase - width
            left, right = max(1.0, x0), min(end, x0 + width)
            if right > left:
                self.coords(self._sheen, left, 1, right, self._thickness - 1)
                state = "normal"
        self.itemconfigure(self._sheen, state=state)


class Beacon(tk.Canvas):
    """Status square: solid when ready, pulsing while busy, hollow when idle."""

    def __init__(self, parent: tk.Misc, motion: Motion, size: int = 9) -> None:
        super().__init__(
            parent, width=size, height=size, bg=BG, bd=0, highlightthickness=0
        )
        self._motion = motion
        self._key = object()
        self._clock = 0.0
        self._square = self.create_rectangle(
            0.5, 0.5, size - 0.5, size - 0.5, fill=INK, outline=INK
        )

    def set(self, mode: str) -> None:
        self._motion.stop(self._key)
        if mode == "busy":
            if self._motion.enabled:
                self._motion.run(self._key, self._pulse)
            else:
                self._paint(INK, INK)
        elif mode == "hollow":
            self._paint(BG, DIM)
        else:
            self._paint(INK, INK)

    def _pulse(self, dt: float) -> bool:
        self._clock += dt
        wave = 0.5 + 0.5 * math.sin(self._clock * math.tau * 1.4)
        self._paint(lerp_color(FAINT, INK, wave), INK)
        return True

    def _paint(self, fill: str, edge: str) -> None:
        self.itemconfigure(self._square, fill=fill, outline=edge)


class Rule(tk.Canvas):
    """Header rule that draws outward from its centre when the window opens."""

    def __init__(self, parent: tk.Misc, motion: Motion) -> None:
        super().__init__(
            parent, height=9, bg=BG, bd=0, highlightthickness=0
        )
        self._grow = Eased(motion, 0.0, 6.0, on_change=lambda _v: self._draw())
        self._line = self.create_line(0, 4, 0, 4, fill=LINE, width=1)
        self._mark = self.create_line(0, 4, 0, 4, fill=INK, width=3)
        self.bind("<Configure>", lambda _e: self._draw())

    def grow(self, delay: int = 0) -> None:
        self.after(delay, lambda: self._grow.set(1.0))

    def _draw(self) -> None:
        mid = max(1, self.winfo_width()) / 2
        half = mid * self._grow.value
        self.coords(self._line, mid - half, 4, mid + half, 4)
        tick = min(28.0, half)
        self.coords(self._mark, mid - tick, 4, mid + tick, 4)
