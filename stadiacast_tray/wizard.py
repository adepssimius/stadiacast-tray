"""Add controller: setup mode, scan, Wi-Fi, connect, color, name."""

from __future__ import annotations

import time
import tkinter as tk

from . import provision, ui
from .art import best_size
from .core import COLORS
from .core import explain as explain_receiver

SCANS, SCAN_SECONDS = 3, 12  # the tool listens for 10 s; repeat while the user works through the steps


class AddController:
    def __init__(self, app) -> None:
        self.app = app
        self.job: provision.Job | None = None
        self.step = ""
        self.found: list[tuple[str, str]] = []
        self.address = ""
        self.controller = None
        self.color = ""
        self.ssid = tk.StringVar(value=app.settings.wifi_ssid)
        self.password = tk.StringVar()
        self.name = tk.StringVar()
        self.w = ui.window(app.root, "Add controller")
        self.w.protocol("WM_DELETE_WINDOW", self.close)
        self.w.bind("<Escape>", lambda e: self.close())
        s = lambda n: ui.px(self.w, n)  # noqa: E731
        self.w.geometry(f"{s(480)}x{s(410)}")
        self.f: tk.Frame | None = None
        self.start_scan()

    # ---- helpers
    def page(self, step: str, title: str) -> tk.Frame:
        if self.f:
            self.f.destroy()
        self.app.prune_arts()
        self.step = step
        self.f = ui.frame(self.w, padx=ui.px(self.w, 20), pady=ui.px(self.w, 18))
        self.f.pack(fill="both", expand=True)
        ui.heading(self.f, title, 14).pack(anchor="w", pady=(0, ui.px(self.w, 8)))
        return self.f

    def bar(self, *items) -> None:
        ui.buttons(self.f, *items).pack(side="bottom", fill="x")

    def add_note(self, text: str, color: str = ui.MUTED) -> tk.Label:
        n = ui.note(self.f, text, 390, color)
        n.pack(anchor="w", pady=(0, ui.px(self.w, 8)))
        return n

    def call(self, fn, *args) -> None:
        self.app.q.put((lambda: self.alive() and fn(*args), ()))

    def alive(self) -> bool:
        return self.app.wizard is self

    def run(self, start, *args) -> None:
        """Start a job; a tool that can't start counts as a failed run."""
        self.stop_job()
        try:
            self.job = start(*args)
        except OSError as e:
            args[-1 if start is provision.scan else -2](1, str(e))

    def stop_job(self) -> None:
        if self.job:
            job, self.job = self.job, None
            job._cancelled = True
            self.app.in_background(job.cancel)

    def close(self) -> None:
        if not self.alive():
            return
        self.app.wizard = None
        if self.job:
            self.job.cancel()
        self.password.set("")
        self.w.destroy()
        self.app.prune_arts()

    # ---- scan
    def start_scan(self) -> None:
        self.page("scan", "Put it in setup mode")
        self.add_note("1. Hold Stadia until the light goes out.\n2. Hold Y and press Stadia.\n3. Wait for the light to blink orange.")
        self.status = self.add_note("Scanning…", ui.INK)
        self.bar(("Cancel", self.close))
        self.exe = provision.program(self.app.settings.exe)
        if not self.exe:
            self.status.config(text="stadiacast-provision wasn't found next to Stadiacast. Check the program in Settings.")
            return
        self.deadline = time.monotonic() + SCANS * SCAN_SECONDS
        self.tick()
        self.scan_once(1)

    def tick(self) -> None:
        if self.alive() and self.step == "scan" and self.exe:
            left = max(1, round(self.deadline - time.monotonic()))
            self.status.config(text=f"Scanning… up to {left} seconds left")
            self.w.after(500, self.tick)

    def scan_once(self, n: int) -> None:
        self.run(provision.scan, self.exe, lambda code, text: self.call(self.scanned, n, code, text))

    def scanned(self, n: int, code: int, text: str) -> None:
        if self.step != "scan":
            return
        self.job = None
        self.found = provision.parse_scan(text)
        if self.found:
            self.address = self.found[0][0]
            self.show_found()
        elif code:
            self.show_none(provision.explain(text))
        elif n < SCANS:
            self.scan_once(n + 1)
        else:
            self.show_none("")

    def show_none(self, problem: str) -> None:
        self.page("none", "No controller found" if not problem else "Couldn't scan")
        if problem:
            self.add_note(problem)
        else:
            self.add_note("Check that the light blinks orange and the controller is close to this PC.")
            self.add_note("Blinking but not found? It may be on Bluetooth firmware, which can't use Wi-Fi.")
        self.bar(("Cancel", self.close), ("Scan again", self.start_scan))

    def show_found(self) -> None:
        n = len(self.found)
        self.page("found", "1 controller found" if n == 1 else f"{n} devices found")
        if n > 1:
            self.add_note("Choose your controller. Other Bluetooth devices can be listed too.")
        for address, name in self.found[:7]:
            on = address == self.address
            ui.Link(
                self.f,
                f"{'✓' if on else '○'}  {name or 'Unnamed device'}   {address}",
                lambda a=address: self.select(a),
                font=(ui.FONT, 10, "bold" if on else "normal"),
            ).pack(anchor="w", pady=ui.px(self.w, 2))
        self.bar(("Scan again", self.start_scan), ("Next", self.show_wifi))

    def select(self, address: str) -> None:
        self.address = address
        self.show_found()

    # ---- Wi-Fi
    def show_wifi(self, problem: str = "") -> None:
        self.page("wifi", "Choose its Wi-Fi")
        ui.note(self.f, "Network name").pack(anchor="w")
        first = ui.entry(self.f, self.ssid)
        first.pack(fill="x", pady=(0, ui.px(self.w, 12)))
        ui.note(self.f, "Password").pack(anchor="w")
        second = ui.entry(self.f, self.password, hide=True)
        second.pack(fill="x", pady=(0, ui.px(self.w, 12)))
        self.add_note("Needs WPA2. The password isn't saved.")
        if problem:
            self.add_note(problem, ui.INK)
        self.bar(("Scan again", self.start_scan), ("Connect", self.connect))
        first.box.bind("<Return>", lambda e: second.box.focus_set())
        second.box.bind("<Return>", lambda e: self.connect())
        (second if self.ssid.get() else first).box.focus_set()

    def connect(self) -> None:
        ssid, password = self.ssid.get(), self.password.get()
        problem = provision.check(ssid, password)
        if problem:
            self.show_wifi(problem)
            return
        self.before = {c.key or c.raw for c in self.app.snap.connected}
        if self.app.snap.state not in ("running", "starting"):
            self.app.in_background(self.app.rx.start)
        self.sent = self.done = False
        self.page("connect", "Connecting")
        self.status = self.add_note("")
        self.trouble = self.add_note("", ui.INK)
        self.bar(("Cancel", self.close))
        self.draw_progress()
        self.run(
            provision.send,
            self.exe,
            self.address,
            ssid,
            password,
            lambda code, text: self.call(self.provisioned, code, text),
            lambda line: self.call(self.progress, line),
        )

    def progress(self, line: str) -> None:
        if self.step == "connect" and line.startswith("Sent."):
            self.sent = True
            self.draw_progress()

    def draw_progress(self) -> None:
        rows = (
            (self.sent, "Wi-Fi details sent"),
            (self.done, "Controller left setup mode"),
            (False, "Waiting for Stadiacast"),
        )
        self.status.config(text="\n".join(f"{'✓' if ok else '○'}  {text}" for ok, text in rows))

    def provisioned(self, code: int, text: str) -> None:
        if self.step != "connect":
            return
        self.job = None
        if code or not any(line.startswith("Done:") for line in text.splitlines()):
            self.show_wifi(provision.explain(text))
            return
        self.password.set("")
        self.app.settings.wifi_ssid = self.ssid.get()
        self.app.save_settings()
        self.sent = self.done = True
        self.draw_progress()
        self.trouble.config(text="If nothing happens, press Stadia for about a second.")
        self.on_snapshot(self.app.snap)

    def on_snapshot(self, snap) -> None:
        """Called with every new state: moves on once a controller we didn't have before connects."""
        if self.step != "connect" or not self.done:
            return
        if snap.state == "failed":
            self.trouble.config(text="Stadiacast couldn't start. " + explain_receiver(snap.error))
            return
        for c in snap.connected:
            if c.key and c.key not in self.before and c.raw not in self.before:
                self.controller, self.color = c, c.color
                self.name.set(c.name)
                self.show_color()
                return

    # ---- color and name
    def show_color(self) -> None:
        self.page("color", "Which color is it?")
        self.add_note("Press a button on it to check.")
        ui.color_grid(self.app, self.f, self.controller, self.color, self.choose).pack()
        self.bar(("Skip", self.show_name), ("Next", self.show_name))

    def choose(self, color: str) -> None:
        self.color = color
        self.app.remember(self.controller, color=color)
        self.show_color()

    def big_art(self, live: bool = True) -> None:
        size = best_size(ui.px(self.w, 240))
        self.app.add_art(self.f, self.controller, self.color, size, live).pack(pady=(0, ui.px(self.w, 8)))

    def show_name(self) -> None:
        self.page("name", "Name it")
        self.big_art()
        ui.note(self.f, "Optional").pack(anchor="w")
        e = ui.entry(self.f, self.name)
        e.pack(fill="x")
        self.bar(("Back", self.show_color), ("Done", self.finish))
        e.box.bind("<Return>", lambda _e: self.finish())
        e.box.focus_set()

    def finish(self) -> None:
        self.app.remember(self.controller, name=self.name.get().strip()[:40])
        c = self.controller
        title = self.name.get().strip()[:40] or COLORS.get(self.color) or c.label
        self.page("done", f"{title} is ready")
        self.big_art()
        battery = f"{c.battery}%" if c.battery is not None else "battery unknown"
        self.add_note(f"{COLORS.get(self.color) or 'Color not chosen'} · {c.pad.capitalize()} · {battery}")
        self.bar(("Test rumble", lambda: self.app.rumble(c.ip)), ("Add another", self.again), ("Close", self.close))

    def again(self) -> None:
        self.controller, self.color = None, ""
        self.name.set("")
        self.start_scan()
