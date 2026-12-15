#!/usr/bin/env python3
"""Small bottom-right update toast for the Kirby launcher."""

from __future__ import annotations

import queue
import threading
import time
import webbrowser
from pathlib import Path
import tkinter as tk
from tkinter import ttk

import launcher
import launcher_motion
import launcher_update

BG = "#0b0b0b"
PANEL = "#111111"
LINE = "#2a2a2a"
INK = "#f2f2f2"
DIM = "#a8a8a8"
FAINT = "#6f6f6f"
ERROR = "#e27070"
SLIDE_PX = 56


def schedule_update_check(
    root: tk.Tk,
    work: Path,
    current_version: str,
    mono: str,
    motion: launcher_motion.Motion,
) -> None:
    """Check GitHub off the Tk thread and show a toast when newer."""
    results: queue.Queue = queue.Queue()

    def worker() -> None:
        last_error: Exception | None = None
        for _ in range(2):
            try:
                results.put((launcher_update.check_latest(current_version), None))
                return
            except Exception as error:  # network, API or asset selection
                last_error = error
                time.sleep(1.5)
        results.put((None, last_error))

    threading.Thread(target=worker, daemon=True).start()

    def poll() -> None:
        try:
            release, error = results.get_nowait()
        except queue.Empty:
            root.after(250, poll)
            return
        if error is not None:
            launcher.emit(f"update check: {error}")
            return
        if release is not None:
            launcher.emit(f"update available: v{release.version}")
            UpdateToast(root, Path(work), current_version, mono, release, motion)
        else:
            launcher.emit(f"update check: v{current_version} is current")

    root.after(250, poll)


class UpdateToast:
    def __init__(
        self,
        root: tk.Tk,
        work: Path,
        current_version: str,
        mono: str,
        release: launcher_update.ReleaseInfo,
        motion: launcher_motion.Motion,
    ) -> None:
        self.root = root
        self.work = work
        self.current_version = current_version
        self.mono = mono
        self.release = release
        self.downloading = False
        self.downloaded: Path | None = None
        self.cancel: threading.Event | None = None
        self.closed = False
        self.events: queue.Queue = queue.Queue()

        self.frame = tk.Frame(
            root,
            bg=PANEL,
            highlightbackground=LINE,
            highlightthickness=1,
        )
        self.frame.place(relx=1.0, rely=1.0, anchor="se", x=-18, y=-18)
        self.frame.lift()
        self._slide = launcher_motion.Eased(
            motion,
            0.0,
            9.0,
            on_change=self._place,
            on_settle=self._settled,
        )
        self._place(0.0)
        self._slide.set(1.0)
        tk.Frame(self.frame, bg=INK, height=2).pack(fill="x")
        inner = tk.Frame(self.frame, bg=PANEL)
        inner.pack(fill="both", expand=True, padx=16, pady=13)

        header = tk.Frame(inner, bg=PANEL)
        header.pack(fill="x")
        tk.Label(
            header,
            text="UPDATE AVAILABLE",
            bg=PANEL,
            fg=INK,
            font=(mono, 11, "bold"),
            anchor="w",
        ).pack(side="left")
        ttk.Button(
            header,
            text="\u00d7",
            style="Ghost.TButton",
            command=self.close,
        ).pack(side="right")

        self.body = tk.Label(
            inner,
            text=(
                f"Mass Attack Recomp {release.version} is available.\n"
                f"You are using {current_version}."
            ),
            bg=PANEL,
            fg=DIM,
            font=(mono, 10),
            justify="left",
            anchor="w",
            wraplength=340,
        )
        self.body.pack(fill="x", pady=(7, 10))

        buttons = tk.Frame(inner, bg=PANEL)
        buttons.pack(fill="x")
        self.install_button = ttk.Button(
            buttons,
            text="UPDATE NOW",
            style="Primary.TButton",
            command=self.start_download,
        )
        self.install_button.pack(side="left")
        self.notes_button = ttk.Button(
            buttons,
            text="RELEASE NOTES",
            style="Small.TButton",
            command=self.release_notes,
        )
        self.notes_button.pack(side="left", padx=(8, 0))

        self.progress = launcher_motion.Gauge(inner, motion, length=300)
        self.status = tk.Label(
            inner,
            text="",
            bg=PANEL,
            fg=FAINT,
            font=(mono, 9),
            justify="left",
            anchor="w",
            wraplength=340,
        )
        self.error = tk.Label(
            inner,
            text="",
            bg=PANEL,
            fg=ERROR,
            font=(mono, 9),
            justify="left",
            anchor="w",
            wraplength=340,
        )
        self.root.after(100, self._poll)

    def _place(self, value: float) -> None:
        offset = -18 + (1.0 - value) * SLIDE_PX
        self.frame.place_configure(y=int(round(offset)))

    def _settled(self) -> None:
        if self.closed:
            self.frame.destroy()

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        if self.cancel is not None:
            self.cancel.set()
        self._slide.set(0.0)

    def release_notes(self) -> None:
        webbrowser.open(self.release.html_url)

    def start_download(self) -> None:
        if self.downloading or self.downloaded is not None or self.closed:
            return
        self.downloading = True
        self.install_button.state(["disabled"])
        self.error.configure(text="")
        self.error.pack_forget()
        self.status.configure(text="Downloading update...")
        self.status.pack(fill="x", pady=(9, 0))
        self.progress.reset()
        self.progress.busy(True)
        self.progress.pack(fill="x", pady=(8, 0))
        self.cancel = threading.Event()

        def worker() -> None:
            try:
                path = launcher_update.download(
                    self.release,
                    self.work / "updates",
                    lambda fraction, read, total: self.events.put(
                        ("progress", fraction, read, total)
                    ),
                    self.cancel,
                )
            except Exception as error:
                self.events.put(("error", error))
            else:
                self.events.put(("done", path))

        threading.Thread(target=worker, daemon=True).start()

    def _poll(self) -> None:
        if self.closed:
            return
        while True:
            try:
                event = self.events.get_nowait()
            except queue.Empty:
                break
            kind = event[0]
            if kind == "progress":
                _, fraction, read, total = event
                self.progress.set(fraction)
                if total:
                    message = (
                        f"Downloading update... {read / 1048576:.1f} / "
                        f"{total / 1048576:.1f} MB"
                    )
                else:
                    message = f"Downloading update... {read / 1048576:.1f} MB"
                self.status.configure(text=message)
            elif kind == "error":
                self.downloading = False
                self.progress.busy(False)
                self.install_button.configure(text="TRY AGAIN")
                self.install_button.state(["!disabled"])
                self.status.configure(text="Download failed.")
                self.error.configure(text=str(event[1]))
                self.error.pack(fill="x", pady=(6, 0))
            elif kind == "done":
                self.downloading = False
                self.downloaded = Path(event[1])
                self.progress.busy(False)
                self.progress.set(1.0)
                self.status.configure(
                    text="Downloaded. The launcher will close while the installer runs."
                )
                self.install_button.configure(
                    text="INSTALL AND RESTART", command=self.install
                )
                self.install_button.state(["!disabled"])
        # Keep draining the worker queue for the whole lifetime of the toast.
        # The first poll runs before the user clicks UPDATE NOW; stopping it
        # there was why the progress bar never moved.
        self.root.after(100, self._poll)

    def install(self) -> None:
        if self.downloaded is None:
            return
        path = self.downloaded
        self.closed = True
        self.root.destroy()
        try:
            launcher_update.install(path)
        except Exception as error:
            launcher.emit(f"update install: {error}")
