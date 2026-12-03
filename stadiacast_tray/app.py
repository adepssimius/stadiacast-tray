"""The tray app: Tk on the main thread, polling on a worker, the tray on its own thread."""

from __future__ import annotations

import os
import queue
import socket
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from . import autostart
from .art import Art, best_size
from .core import COLORS, GAMEPADS, Controller, Receiver, Settings, Snapshot, explain, home, network_host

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
MUTED = "#666666"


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
        self.rx = Receiver(self.settings)
        self.snap = Snapshot("stopped", [])
        self.q: queue.SimpleQueue = queue.SimpleQueue()
        self.quit_event = threading.Event()
        self.panel: tk.Toplevel | None = None
        self.settings_win: tk.Toplevel | None = None
        self.picker: tk.Toplevel | None = None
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
        self.panel = w = tk.Toplevel(self.root)
        w.title("Stadiacast")
        w.resizable(False, False)
        w.attributes("-topmost", True)
        w.protocol("WM_DELETE_WINDOW", self.hide_panel)
        w.bind("<Escape>", lambda e: self.hide_panel())
        self.body = ttk.Frame(w, padding=14)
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
        head = ttk.Frame(self.body)
        head.pack(fill="x")
        title = "Ready for a controller" if s.state == "running" and not s.connected else s.headline()
        ttk.Label(head, text=title, font=("Segoe UI", 13, "bold")).pack(side="left")
        dot = {"running": "#639922" if s.connected else "#ef9f27", "failed": "#e24b4a"}.get(s.state, "#888780")
        ttk.Label(head, text="●", foreground=dot).pack(side="right", padx=(40, 0))
        if s.error:
            ttk.Label(self.body, text=explain(s.error), wraplength=360, foreground=MUTED).pack(anchor="w", pady=(6, 0))
        if s.state == "running" and not s.connected:
            ttk.Label(self.body, text="Turn on a controller to connect it.", foreground=MUTED).pack(
                anchor="w", pady=(6, 0)
            )
        for i, c in enumerate(s.controllers):
            if i:
                ttk.Separator(self.body).pack(fill="x", pady=(12, 0))
            self.draw_controller(c)
        bar = ttk.Frame(self.body, padding=(0, 14, 0, 0))
        bar.pack(fill="x")
        on = s.state == "running"
        ttk.Button(
            bar,
            text="Stop" if on else "Try again" if s.state == "failed" else "Start",
            state="disabled" if s.state in ("starting", "stopping") else "normal",
            command=lambda: self.in_background(self.rx.stop if on else self.rx.start),
        ).pack(side="left")
        if s.state == "failed":
            ttk.Button(bar, text="Open logs", command=self.open_logs).pack(side="left", padx=(8, 0))
        ttk.Button(bar, text="Settings", command=self.show_settings).pack(side="left", padx=8)
        self.ask_color()
        self.place_panel()

    def draw_controller(self, c: Controller) -> None:
        row = ttk.Frame(self.body, padding=(0, 12, 0, 0))
        row.pack(fill="x")
        art = self.add_art(row, c, c.color, self.art_size, live=c.connected)
        art.pack(side="left")
        mid = ttk.Frame(row, padding=(12, 0))
        mid.pack(side="left", fill="x", expand=True)
        top = ttk.Frame(mid)
        top.pack(anchor="w")
        ttk.Label(top, text=c.title(), font=("Segoe UI", 11, "bold")).pack(side="left")
        if c.key:
            edit = ttk.Label(top, text="✎", foreground=MUTED, cursor="hand2")
            edit.pack(side="left", padx=6)
            edit.bind("<Button-1>", lambda e: self.rename(c))
            color = ttk.Label(mid, text=COLORS.get(c.color) or "Choose a color", foreground="#185fa5", cursor="hand2")
            color.pack(anchor="w")
            color.bind("<Button-1>", lambda e: self.pick_color(c))
        if c.connected:
            battery = f"{c.battery}%" if c.battery is not None else "unknown"
            ttk.Label(mid, text=c.pad.capitalize(), foreground=MUTED, wraplength=220).pack(anchor="w")
            ttk.Label(mid, text=f"Battery {battery} · Wi-Fi", foreground=MUTED).pack(anchor="w")
            ttk.Button(row, text="Test rumble", command=lambda: self.rumble(c.ip)).pack(side="right")
        else:
            ttk.Label(mid, text="Disconnected", foreground=MUTED).pack(anchor="w")

    def remember(self, c: Controller, **values) -> None:
        self.settings.controllers.setdefault(c.key, {}).update(values)
        try:
            self.settings.save()
        except OSError as e:
            messagebox.showerror("Stadiacast", str(e))

    def rename(self, c: Controller) -> None:
        name = simpledialog.askstring("Rename", "Controller name", initialvalue=c.name, parent=self.panel)
        if name is not None:
            self.remember(c, name=name.strip()[:40])

    # ---- color picker
    def ask_color(self) -> None:
        """Once per controller, and only while the panel is open, so it never interrupts a game."""
        for c in self.snap.connected:
            if c.key and not c.color and c.key not in self._asked and not self.picker:
                self._asked.add(c.key)
                self.root.after(150, self.pick_color, c)
                return

    def pick_color(self, c: Controller) -> None:
        if self.picker and self.picker.winfo_exists():
            self.picker.lift()
            return
        self.picker = w = tk.Toplevel(self.root)
        w.title("Controller color")
        w.resizable(False, False)
        w.attributes("-topmost", True)

        def close():
            w.destroy()
            self.picker = None
            self.prune_arts()

        w.protocol("WM_DELETE_WINDOW", close)
        w.bind("<Escape>", lambda e: close())
        f = ttk.Frame(w, padding=14)
        f.pack()
        ttk.Label(f, text="Which color is this controller?", font=("Segoe UI", 12, "bold")).grid(
            row=0, column=0, columnspan=3, sticky="w"
        )
        ttk.Label(f, text="Press a button on it to check you have the right one.", foreground=MUTED).grid(
            row=1, column=0, columnspan=3, sticky="w", pady=(2, 8)
        )

        def choose(color):
            self.remember(c, color=color)
            close()

        for i, (key, label) in enumerate(COLORS.items()):
            edge = "#378add" if key == c.color else "#c8c6be"
            tile = tk.Frame(f, highlightthickness=2, highlightbackground=edge, cursor="hand2", takefocus=1)
            tile.grid(row=2 + i // 3, column=i % 3, padx=4, pady=4)
            art = self.add_art(tile, c, key, self.tile_size)
            art.pack()
            text = tk.Label(tile, text=label, font=("Segoe UI", 9))
            text.pack(fill="x", pady=2)
            for part in (tile, art, text):
                part.bind("<Button-1>", lambda e, k=key: choose(k))
            tile.bind("<Return>", lambda e, k=key: choose(k))
    # ---- settings
    def show_settings(self) -> None:
        if self.settings_win and self.settings_win.winfo_exists():
            self.settings_win.lift()
            return
        self.settings_win = w = tk.Toplevel(self.root)
        w.title("Stadiacast settings")
        w.resizable(False, False)
        f = ttk.Frame(w, padding=14)
        f.pack()
        s, values = self.settings, {}
        rows = [
            ("exe", "Stadiacast program"),
            ("advertise_ip", "This PC's IP"),
            ("controller_ip", "Controller network"),
            ("dns_upstream", "Upstream DNS"),
            ("log_dir", "Log folder"),
        ]
        for i, (key, label) in enumerate(rows):
            values[key] = tk.StringVar(value=getattr(s, key))
            ttk.Label(f, text=label).grid(row=i, column=0, sticky="w", pady=3, padx=(0, 10))
            ttk.Entry(f, textvariable=values[key], width=46).grid(row=i, column=1)
            if key in ("exe", "log_dir"):

                def browse(v=values[key], d=key == "log_dir"):
                    p = filedialog.askdirectory(parent=w) if d else filedialog.askopenfilename(parent=w)
                    if p:
                        v.set(os.path.normpath(p))

                ttk.Button(f, text="Browse", command=browse).grid(row=i, column=2, padx=(6, 0))
        n = len(rows)
        values["gamepad"] = tk.StringVar(value=PAD_NAMES.get(s.gamepad, s.gamepad))
        ttk.Label(f, text="Virtual gamepad").grid(row=n, column=0, sticky="w", pady=3)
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
            ttk.Checkbutton(f, text=label, variable=values[key]).grid(row=j, column=1, sticky="w")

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

        ttk.Label(
            f,
            text="Controller network can be an IP, 192.168.50.0/24 or 192.168.50.*. It only finds the right network "
            "adapter: it doesn't limit or block controllers. Leave it empty if This PC's IP is set.",
            wraplength=380,
            foreground=MUTED,
        ).grid(row=n + 4, column=1, sticky="w", pady=(8, 0))
        ttk.Button(f, text="Save", command=save).grid(row=n + 5, column=1, sticky="e", pady=(12, 0))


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
