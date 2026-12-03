"""Controller artwork (CC0, steb-git/stadiacon-inputoverlay) drawn with live input on a Tk canvas."""

from __future__ import annotations

import json
import tkinter as tk
from pathlib import Path

ASSETS = Path(__file__).parent / "assets"
TILE = "#ffffff"
INDEX = json.loads((ASSETS / "sprites.json").read_text("utf-8"))
BUTTONS = {
    "a": "a", "b": "b", "x": "x", "y": "y", "l1": "lb", "r1": "rb", "menu": "menu", "options": "options",
    "stadia": "stadia", "assistant": "assistant", "capture": "capture",
}  # fmt: skip
STICKS = {"l": (513, 602), "r": (1190, 602)}  # in the artwork's own 2032-wide coordinates
TRAVEL = 40


def best_size(want: float) -> int:
    return min((int(s) for s in INDEX), key=lambda s: abs(s - want))


def dpad_sprite(held: set[str]) -> str | None:
    v = "up" if "dpad_up" in held else "down" if "dpad_down" in held else ""
    h = "left" if "dpad_left" in held else "right" if "dpad_right" in held else ""
    parts = [p for p in (v, h) if p]
    return "dpad_" + "_".join(parts) if parts else None


class Pack:
    """The sprites of one color at one size."""

    _cache: dict = {}

    def __init__(self, color: str, size: int) -> None:
        sheet = tk.PhotoImage(file=str(ASSETS / f"{color}-{size}.png"))
        self.size, self.at, self.img = size, {}, {}
        for name, (x, y, w, h, dx, dy) in INDEX[str(size)].items():
            self.img[name] = crop(sheet, x, y, w, h)
            self.at[name] = (dx, dy)

    @classmethod
    def get(cls, color: str, size: int) -> Pack:
        key = (color or "clearly-white", size)
        if key not in cls._cache:
            cls._cache[key] = cls(*key)
        return cls._cache[key]


def crop(src: tk.PhotoImage, x: int, y: int, w: int, h: int) -> tk.PhotoImage:
    out = tk.PhotoImage(width=w, height=h)
    out.tk.call(out, "copy", src, "-from", x, y, x + w, y + h, "-to", 0, 0)
    return out


class Art(tk.Canvas):
    def __init__(self, parent, color: str, size: int) -> None:
        self.pack_ = Pack.get(color, size)
        body = self.pack_.img["body"]
        self.pad = max(4, size // 24)
        super().__init__(
            parent,
            width=size + 2 * self.pad,
            height=body.height() + 2 * self.pad,
            bg=TILE,
            highlightthickness=0,
        )
        self._shown: object = ()
        self.show(None)

    def show(self, report: dict | None) -> None:
        """Draw a ``/_input`` report; None draws the idle controller."""
        r = report or {}
        held = frozenset(r.get("held") or ())
        values = tuple(int(r.get(k) or 0) for k in ("lx", "ly", "rx", "ry", "l2", "r2"))
        if (held, values) == self._shown:
            return
        self._shown = (held, values)
        self._keep = []  # Tk does not hold on to the cropped triggers
        self.delete("all")
        self._put("body")
        lx, ly, rx, ry, l2, r2 = values
        for name, v in (("lt", l2), ("rt", r2)):
            if v > 0:
                img = self.pack_.img[name]
                part = crop(img, 0, 0, img.width(), max(1, round(img.height() * min(v, 255) / 255)))
                self._keep.append(part)
                self._put(name, part)
        for button, sprite in BUTTONS.items():
            if button in held:
                self._put(sprite)
        dpad = dpad_sprite(held)
        if dpad:
            self._put(dpad)
        k = self.pack_.size / 2032
        for side, x, y in (("l", lx, ly), ("r", rx, ry)):
            sx, sy = STICKS[side]
            img = self.pack_.img["stick_down" if side + "3" in held else "stick"]
            self.create_image(
                self.pad + round((sx + TRAVEL * x / 32768) * k),
                self.pad + round((sy - TRAVEL * y / 32768) * k),  # up is positive
                image=img,
                anchor="nw",
            )

    def _put(self, name: str, img: tk.PhotoImage | None = None) -> None:
        dx, dy = self.pack_.at[name]
        self.create_image(self.pad + dx, self.pad + dy, image=img or self.pack_.img[name], anchor="nw")
