"""The tray app: Tk on the main thread, polling on a worker, the tray on its own thread."""

from __future__ import annotations

import os
import queue
import socket
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import autostart, ui
from .art import Art, best_size
from .core import (
    COLORS,
    GAMEPADS,
    Controller,
    Receiver,
    Settings,
    Snapshot,
    explain,
    find_stadiacast,
    home,
    network_host,
)
from .ui import MUTED, px
from .wizard import AddController

PAD_NAMES = {
    "vigem": "Xbox 360 (ViGEmBus)",
    "ojd": "Xbox (OpenJoystickDriver)",
    "uinput": "Xbox 360",
    "uhid": "Wired Stadia Controller",
    "dualsense": "DualSense",
    "off": "Off",
}
SWATCHES = {
    "clearly-white": (241, 239, 232),
    "just-black": (44, 44, 42),
    "wasabi": (200, 222, 170),
    "night-blue": (38, 60, 92),
    "ghost": (200, 205, 210),
}
LOW_BATTERY = 15


def make_tray(*args):
    if sys.platform == "win32":
        from .tray_win import Tray

        return Tray(*args)
    raise SystemExit("Only the Windows tray is implemented so far.")


def open_path(path: str) -> None:
    if sys.platform == "win32":
        os.startfile(path)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path])


class App:
    def __init__(self) -> None:
        self.settings = Settings.load()
        if not os.path.isfile(self.settings.exe):
            self.settings.exe = find_stadiacast() or self.settings.exe
        self.rx = Receiver(self.settings)
        self.snap = Snapshot("stopped", [])
        self.q: queue.SimpleQueue = queue.SimpleQueue()
        self.quit_event = threading.Event()
        self.panel: tk.Toplevel | None = None
        self.settings_win: tk.Toplevel | None = None
        self.picker: tk.Toplevel | None = None
        self.wizard: AddController | None = None
        self.arts: dict[str, list[Art]] = {}
        self._asked: set[str] = set()
        self._low: set[str] = set()
        self._drawn = None
        self._known: dict[str, str] = {}
        self._seen_first = False
        self.root = tk.Tk()
        self.root.withdraw()
        self.art_size = best_size(160 * self.root.winfo_fpixels("1i") / 96)
        self.tile_size = best_size(120 * self.root.winfo_fpixels("1i") / 96)
        ttk.Style().theme_use("vista" if sys.platform == "win32" else "default")
        self.tray = make_tray(home() / "icons", self.menu, self.post(self.toggle_panel))
        self.tray.start()
        if sys.platform == "win32":
            self.root.iconbitmap(default=str(home() / "icons" / "on.ico"))
        threading.Thread(target=self.poll, daemon=True).start()
        threading.Thread(target=self.poll_input, daemon=True).start()
        if self.settings.start_receiver:
            self.in_background(self.rx.start)
        self.root.after(100, self.pump)

    # ---- threads
    def post(self, fn, *args):
        return lambda: self.q.put((fn, args))

    def in_background(self, fn, *args) -> None:
        threading.Thread(target=fn, args=args, daemon=True).start()

    def poll(self) -> None:
        while not self.quit_event.is_set():
            self.q.put((self.apply, (self.rx.snapshot(),)))
            self.quit_event.wait(1.0)

    def poll_input(self) -> None:
        """Fast updates, only while artwork is on screen."""
        while not self.quit_event.is_set():
            if not self.arts:
                self.quit_event.wait(0.3)
                continue
            doc = self.rx.live()
            if doc is not None:
                reports = {label: c.get("input") for label, c in doc["controllers"].items()}
                self.q.put((self.show_input, (reports,)))
            self.quit_event.wait(0.05)

    def show_input(self, reports: dict) -> None:
        for raw, arts in self.arts.items():
            for art in arts:
                if art.winfo_exists():
                    art.show(reports.get(raw))

    def add_art(self, parent, c: Controller, color: str, size: int, live: bool = True) -> Art:
        art = Art(parent, color, size)
        if live:
            self.arts.setdefault(c.raw, []).append(art)
        return art

    def prune_arts(self) -> None:
        self.arts = {k: left for k, v in self.arts.items() if (left := [a for a in v if a.winfo_exists()])}

    def pump(self) -> None:
        while not self.q.empty():
            fn, args = self.q.get()
            fn(*args)
        if not self.quit_event.is_set():
            self.root.after(40 if self.arts else 100, self.pump)

    # ---- state
    def apply(self, snap: Snapshot) -> None:
        old, self.snap = self.snap, snap
        color = (
            "error" if snap.state == "failed" else "off" if snap.state != "running" else "on" if snap.connected else "idle"
        )
        lines = [snap.headline()] + [c.line() for c in snap.connected]
        self.tray.update(color, "\n".join(lines))
        now = {c.ip or c.label: c.title() for c in snap.connected}
        if self.settings.notify:
            if self._seen_first:
                new = [c for c in snap.connected if (c.ip or c.label) not in self._known]
                gone = [label for key, label in self._known.items() if key not in now]
                if new:
                    self.tray.notify("Controller connected", "\n".join(c.line() for c in new))
                elif gone and snap.state == "running":
                    self.tray.notify("Controller disconnected", "\n".join(gone))
            for c in snap.connected:
                low = c.battery is not None and c.battery <= LOW_BATTERY
                if low and c.raw not in self._low:
                    self.tray.notify("Controller battery low", c.line())
                (self._low.add if low else self._low.discard)(c.raw)
            if snap.state == "failed" and old.state != "failed":
                self.tray.notify("Stadiacast couldn't start", explain(snap.error))
        self._known, self._seen_first = now, True
        if self.wizard:
            self.wizard.on_snapshot(snap)
        if self.panel:
            self.draw_panel()

    def menu(self):
        """(text, action or None, swatch rgb or None, submenu or None)"""
        s = self.snap
        items = [(s.headline(), None, None, None)]
        for c in s.controllers:
            text = f"{c.line()}, {c.pad}" if c.connected else c.line()
            items.append((text, self.post(self.show_panel), SWATCHES.get(c.color), None))
        items += [("-", None, None, None), ("Show controllers", self.post(self.show_panel), None, None)]
        items.append(("Add controller", self.post(self.add_controller), None, None))
        if s.connected:
            sub = [(c.title(), self.post(self.rumble, c.ip), SWATCHES.get(c.color), None) for c in s.connected]
            items.append(("Test rumble", None, None, sub))
        items.append(("-", None, None, None))
        if s.state in ("running", "starting", "stopping"):
            stop = None if s.state == "stopping" else lambda: self.in_background(self.rx.stop)
            items.append(("Stop Stadiacast", stop, None, None))
        else:
            items.append(("Start Stadiacast", lambda: self.in_background(self.rx.start), None, None))
        items += [
            ("Settings", self.post(self.show_settings), None, None),
            ("Open logs", self.post(self.open_logs), None, None),
            ("-", None, None, None),
            ("Quit", self.post(self.quit), None, None),
        ]
        return items

    # ---- actions
    def rumble(self, ip: str) -> None:
        def work():
            error = self.rx.rumble(ip)
            if error:
                self.q.put((self.tray.notify, ("Rumble test failed", error)))

        self.in_background(work)

    def open_logs(self) -> None:
        path = self.settings.log_dir
        if path and os.path.isdir(path):
            open_path(path)
        else:
            messagebox.showinfo("Stadiacast", "No log folder yet. Choose one in Settings.")

    def quit(self) -> None:
        if self.quit_event.is_set():
            return
        self.quit_event.set()
        if self.wizard:
            self.wizard.close()
        if self.rx.proc is not None:  # one we adopted keeps running
            self.rx.stop()
        self.tray.close()
        self.root.destroy()

    # ---- controllers panel
    def toggle_panel(self) -> None:
        self.hide_panel() if self.panel else self.show_panel()

    def hide_panel(self) -> None:
        if self.panel:
            self.panel.destroy()
        self.panel = None
        self.prune_arts()

    def show_panel(self) -> None:
        if self.panel:
            self.panel.lift()
            return
        self.panel = w = ui.window(self.root, "Stadiacast")
        w.protocol("WM_DELETE_WINDOW", self.hide_panel)
        w.bind("<Escape>", lambda e: self.hide_panel())
        self.body = ui.frame(w, padx=px(w, 20), pady=px(w, 18))
        self.body.pack(fill="both", expand=True)
        self._drawn = None
        self.draw_panel()
        w.focus_force()

    def place_panel(self) -> None:
        w = self.panel
        w.update_idletasks()
        size = (w.winfo_reqwidth(), w.winfo_reqheight())
        if size != getattr(w, "placed_size", None):
            w.placed_size = size
            x = w.winfo_screenwidth() - size[0] - 24
            y = w.winfo_screenheight() - size[1] - round(110 * w.winfo_fpixels("1i") / 96)
            w.geometry(f"+{x}+{max(0, y)}")

    def draw_panel(self) -> None:
        if self._drawn == self.snap:
            return
        self._drawn = self.snap
        for child in self.body.winfo_children():
            child.destroy()
        self.prune_arts()
        s = self.snap
        n = len(s.connected)
        title = "Ready for a controller" if s.state == "running" and not n else s.headline()
        ui.heading(self.body, title, 14).pack(anchor="w")
        if s.error:
            ui.note(self.body, explain(s.error)).pack(anchor="w", pady=(px(self.body, 6), 0))
        if s.state == "running" and not n:
            ui.note(self.body, "Turn on a controller to connect it.").pack(anchor="w", pady=(px(self.body, 6), 0))
        for c in s.controllers:
            self.draw_controller(c)
        on = s.state == "running"
        bar = ui.frame(self.body)
        bar.pack(fill="x", pady=(px(self.body, 18), 0))
        ui.Link(
            bar,
            "Stop" if on else "Try again" if s.state == "failed" else "Start",
            lambda: self.in_background(self.rx.stop if on else self.rx.start),
            enabled=s.state not in ("starting", "stopping"),
        ).pack(side="left", padx=(0, px(bar, 24)))
        if s.state == "failed":
            ui.Link(bar, "Open logs", self.open_logs).pack(side="left", padx=(0, px(bar, 24)))
        ui.Link(bar, "Settings", self.show_settings).pack(side="left", padx=(0, px(bar, 24)))
        ui.Link(bar, "Add controller", self.add_controller, main=True).pack(side="right")
        self.ask_color()
        self.place_panel()

    def draw_controller(self, c: Controller) -> None:
        row = ui.frame(self.body)
        row.pack(fill="x", pady=(px(self.body, 14), 0))
        art = self.add_art(row, c, c.color, self.art_size, live=c.connected)
        art.pack(side="left")
        mid = ui.frame(row)
        mid.pack(side="left", padx=px(row, 14))
        name = (ui.FONT, 11, "bold")
        if c.key:
            ui.Link(mid, c.title(), lambda: self.rename(c), font=name).pack(anchor="w")
            art.config(cursor="hand2")
            art.bind("<Button-1>", lambda e: self.pick_color(c))
        else:
            ui.heading(mid, c.title(), 11).pack(anchor="w")
        if c.connected:
            battery = f"{c.battery}%" if c.battery is not None else "battery unknown"
            ui.note(mid, f"{c.pad.capitalize()} · {battery}", 220).pack(anchor="w")
        else:
            ui.note(mid, "Disconnected").pack(anchor="w")
        if c.key:
            ui.Link(mid, "Change color" if c.color else "Choose a color", lambda: self.pick_color(c), color=MUTED).pack(anchor="w")
        if c.connected:
            ui.Link(mid, "Test rumble", lambda: self.rumble(c.ip), color=MUTED).pack(anchor="w")

    def add_controller(self) -> None:
        if self.wizard:
            self.wizard.w.lift()
            self.wizard.w.focus_force()
        else:
            self.wizard = AddController(self)

    def save_settings(self) -> None:
        try:
            self.settings.save()
        except OSError as e:
            messagebox.showerror("Stadiacast", str(e))
    def remember(self, c: Controller, **values) -> None:
        self.settings.controllers.setdefault(c.key, {}).update(values)
        self.save_settings()

    def rename(self, c: Controller) -> None:
        ui.ask_text(self.root, "Controller name", c.name, lambda name: self.remember(c, name=name))
    # ---- color picker
    def ask_color(self) -> None:
        """Once per controller, and only while the panel is open, so it never interrupts a game."""
        if self.wizard:
            return
        for c in self.snap.connected:
            if c.key and not c.color and c.key not in self._asked and not self.picker:
                self._asked.add(c.key)
                self.root.after(150, self.pick_color, c)
                return

    def pick_color(self, c: Controller) -> None:
        if self.picker and self.picker.winfo_exists():
            self.picker.lift()
            return
        self.picker = w = ui.window(self.root, "Controller color")
        def close():
            w.destroy()
            self.picker = None
            self.prune_arts()

        w.protocol("WM_DELETE_WINDOW", close)
        w.bind("<Escape>", lambda e: close())
        f = ui.frame(w, padx=px(w, 20), pady=px(w, 18))
        f.pack()
        ui.heading(f, "Which color is it?", 14).pack(anchor="w")
        ui.note(f, "Press a button on it to check.").pack(anchor="w", pady=(px(w, 4), px(w, 8)))

        def choose(color):
            self.remember(c, color=color)
            close()

        ui.color_grid(self, f, c, c.color, choose).pack()
    # ---- settings
    def show_settings(self) -> None:
        if self.settings_win and self.settings_win.winfo_exists():
            self.settings_win.lift()
            return
        self.settings_win = w = ui.window(self.root, "Stadiacast settings", topmost=False)
        f = ui.frame(w, padx=px(w, 20), pady=px(w, 18))
        f.pack()
        ui.heading(f, "Settings", 14).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, px(w, 8)))
        s, values = self.settings, {}
        rows = [
            ("exe", "Stadiacast program"),
            ("advertise_ip", "This PC's IP"),
            ("controller_ip", "Controller network"),
            ("dns_upstream", "Upstream DNS"),
            ("log_dir", "Log folder"),
        ]
        for i, (key, label) in enumerate(rows, 1):
            values[key] = tk.StringVar(value=getattr(s, key))
            ui.note(f, label).grid(row=i, column=0, sticky="w", pady=px(w, 4), padx=(0, px(w, 14)))
            ui.entry(f, values[key], 46).grid(row=i, column=1, sticky="ew")
            if key in ("exe", "log_dir"):

                def browse(v=values[key], d=key == "log_dir"):
                    p = filedialog.askdirectory(parent=w) if d else filedialog.askopenfilename(parent=w)
                    if p:
                        v.set(os.path.normpath(p))

                ui.Link(f, "Browse", browse).grid(row=i, column=2, padx=(px(w, 12), 0))
        n = len(rows) + 1
        values["gamepad"] = tk.StringVar(value=PAD_NAMES.get(s.gamepad, s.gamepad))
        ui.note(f, "Virtual gamepad").grid(row=n, column=0, sticky="w", pady=px(w, 4))
        ttk.Combobox(f, textvariable=values["gamepad"], values=[PAD_NAMES[g] for g in GAMEPADS], state="readonly", width=28).grid(
            row=n, column=1, sticky="w"
        )
        for j, (key, label) in enumerate(
            (
                ("start_receiver", "Start Stadiacast with the app"),
                ("sign_in", "Open at sign-in"),
                ("notify", "Notify on connect and low battery"),
            ),
            n + 1,
        ):
            if key == "sign_in" and not autostart.SUPPORTED:
                continue
            values[key] = tk.BooleanVar(value=autostart.enabled() if key == "sign_in" else getattr(s, key))
            ui.check(f, label, values[key]).grid(row=j, column=1, sticky="w")

        def save():
            chosen = {k: (v.get().strip() if isinstance(v.get(), str) else v.get()) for k, v in values.items()}
            sign_in = chosen.pop("sign_in", False)
            chosen["gamepad"] = {v: k for k, v in PAD_NAMES.items()}.get(chosen["gamepad"], s.gamepad)
            try:
                network_host(chosen["controller_ip"])
            except ValueError as e:
                messagebox.showerror("Stadiacast", f"Controller network: {e}", parent=w)
                return
            for key, v in chosen.items():
                setattr(s, key, v)
            try:
                s.save()
                autostart.set_enabled(sign_in)
            except OSError as e:
                messagebox.showerror("Stadiacast", str(e), parent=w)
                return
            w.destroy()
            if self.snap.state == "running":
                messagebox.showinfo("Stadiacast", "Saved. Stop and start Stadiacast to apply the changes.")

        ui.note(
            f,
            "Controller network can be an IP, 192.168.50.0/24 or 192.168.50.*. It only finds the right network "
            "adapter: it doesn't limit or block controllers. Leave it empty if This PC's IP is set.",
        ).grid(row=n + 4, column=1, sticky="w", pady=(8, 0))
        ui.Link(f, "Cancel", w.destroy).grid(row=n + 5, column=0, sticky="w", pady=(px(w, 14), 0))
        ui.Link(f, "Save", save, main=True).grid(row=n + 5, column=1, columnspan=2, sticky="e", pady=(px(w, 14), 0))


def single_instance() -> socket.socket | None:
    s = socket.socket()
    if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
        s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    try:
        s.bind(("127.0.0.1", int(os.environ.get("STADIACAST_TRAY_LOCK", "47653"))))
        s.listen(1)
    except OSError:
        s.close()
        return None
    return s


def main() -> None:
    lock = single_instance()
    if lock is None:
        return
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    app = App()
    app.root.mainloop()
    lock.close()
