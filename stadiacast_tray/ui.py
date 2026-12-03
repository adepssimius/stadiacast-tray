"""The app's look: black on white, text buttons, underlines. Only controllers have color."""

from __future__ import annotations

import tkinter as tk

BG, INK, MUTED, FAINT = "#ffffff", "#111111", "#666666", "#b0b0b0"
FONT = "Segoe UI"


def px(w: tk.Misc, n: float) -> int:
    return round(n * w.winfo_fpixels("1i") / 96)


def window(root: tk.Misc, title: str, topmost: bool = True) -> tk.Toplevel:
    w = tk.Toplevel(root, bg=BG)
    w.title(title)
    w.resizable(False, False)
    w.attributes("-topmost", topmost)
    return w


def frame(parent, **kw) -> tk.Frame:
    return tk.Frame(parent, bg=BG, **kw)


def heading(parent, text: str, size: int = 13) -> tk.Label:
    return tk.Label(parent, text=text, bg=BG, fg=INK, font=(FONT, size, "bold"), anchor="w", justify="left")


def note(parent, text: str, width: int = 340, color: str = MUTED) -> tk.Label:
    return tk.Label(
        parent, text=text, bg=BG, fg=color, font=(FONT, 9), anchor="w", justify="left", wraplength=px(parent, width)
    )


class Link(tk.Frame):
    """A text button; the main one is bold and underlined. Works with Tab, Enter and Space."""

    def __init__(self, parent, text: str, command, main: bool = False, enabled: bool = True, font=None, color=INK) -> None:
        super().__init__(parent, bg=BG, cursor="hand2" if enabled else "arrow", takefocus=int(enabled))
        self.command, self.enabled = command, enabled
        self.label = tk.Label(
            self, text=text, bg=BG, fg=color if enabled else FAINT, font=font or (FONT, 9, "bold" if main else "normal")
        )
        self.label.pack()
        self.line_color = INK if main and enabled else BG
        self.line = tk.Frame(self, bg=self.line_color, height=max(1, px(parent, 1)))
        self.line.pack(fill="x")
        for part in (self, self.label):
            part.bind("<Button-1>", self.press)
        self.bind("<Return>", self.press)
        self.bind("<space>", self.press)
        self.bind("<FocusIn>", lambda e: self.line.config(bg=INK))
        self.bind("<FocusOut>", lambda e: self.line.config(bg=self.line_color))

    def press(self, _event=None) -> str:
        if self.enabled:
            self.command()
        return "break"


def entry(parent, var: tk.StringVar, width: int = 40, hide: bool = False) -> tk.Frame:
    """A text box that is only an underline; its .box is the tk.Entry."""
    f = frame(parent)
    f.box = tk.Entry(
        f, textvariable=var, width=width, show="•" if hide else "", relief="flat", bd=0, highlightthickness=0,
        bg=BG, fg=INK, insertbackground=INK, selectbackground=INK, selectforeground=BG, font=(FONT, 10),
    )  # fmt: skip
    f.box.pack(fill="x", pady=px(parent, 2))
    tk.Frame(f, bg=INK, height=max(1, px(parent, 1))).pack(fill="x")
    return f


def check(parent, text: str, var: tk.BooleanVar) -> tk.Checkbutton:
    return tk.Checkbutton(
        parent, text=text, variable=var, bg=BG, fg=INK, activebackground=BG, activeforeground=INK, selectcolor=BG,
        highlightthickness=0, bd=0, font=(FONT, 9), anchor="w",
    )  # fmt: skip


def buttons(parent, *items) -> tk.Frame:
    """(text, command) pairs spread across the bottom; the last is the main one."""
    bar = frame(parent)
    for i, (text, command) in enumerate(items):
        bar.columnconfigure(i, weight=1)
        last = i == len(items) - 1
        side = "w" if i == 0 and (not last or len(items) == 1) else "e" if last else ""
        Link(bar, text, command, main=last).grid(row=0, column=i, sticky=side)
    return bar


def color_grid(app, parent, c, selected: str, choose) -> tk.Frame:
    from .core import COLORS

    grid = frame(parent)
    for i, (key, label) in enumerate(COLORS.items()):
        on = key == selected
        cell = frame(grid, cursor="hand2", takefocus=1)
        cell.grid(row=i // 3, column=i % 3, padx=px(parent, 4), pady=px(parent, 4))
        art = app.add_art(cell, c, key, app.tile_size)
        art.pack()
        text = tk.Label(cell, text=label, bg=BG, fg=INK if on else MUTED, font=(FONT, 9, "bold" if on else "normal"))
        text.pack()
        line = tk.Frame(cell, bg=INK if on else BG, height=max(1, px(parent, 2)), width=px(parent, 60))
        line.pack()
        for part in (cell, art, text):
            part.bind("<Button-1>", lambda e, k=key: choose(k))
        cell.bind("<Return>", lambda e, k=key: choose(k))
        cell.bind("<space>", lambda e, k=key: choose(k))
        cell.bind("<FocusIn>", lambda e, x=line: x.config(bg=INK))
        cell.bind("<FocusOut>", lambda e, x=line, s=on: x.config(bg=INK if s else BG))
    return grid


def ask_text(root, title: str, value: str, on_save) -> tk.Toplevel:
    w = window(root, "Stadiacast")
    f = frame(w, padx=px(w, 20), pady=px(w, 18))
    f.pack()
    heading(f, title).pack(anchor="w")
    var = tk.StringVar(value=value)
    e = entry(f, var, 32)
    e.pack(fill="x", pady=px(w, 12))

    def save(_event=None):
        on_save(var.get().strip()[:40])
        w.destroy()

    buttons(f, ("Cancel", w.destroy), ("Save", save)).pack(fill="x")
    e.box.bind("<Return>", save)
    w.bind("<Escape>", lambda _e: w.destroy())
    e.box.focus_force()
    return w
