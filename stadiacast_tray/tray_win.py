"""Windows notification-area icon in plain ctypes. Runs its own message loop on a thread.

Other platforms need a class with the same surface: start(), update(), notify(), close().
"""

from __future__ import annotations

import ctypes as C
import struct
import threading
from ctypes import wintypes as W
from pathlib import Path

LRESULT = C.c_ssize_t
WNDPROC = C.WINFUNCTYPE(LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
user32 = C.WinDLL("user32", use_last_error=True)
shell32 = C.WinDLL("shell32", use_last_error=True)
kernel32 = C.WinDLL("kernel32", use_last_error=True)


class WNDCLASS(C.Structure):
    _fields_ = [
        ("style", W.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", C.c_int), ("cbWndExtra", C.c_int),
        ("hInstance", W.HINSTANCE), ("hIcon", W.HANDLE), ("hCursor", W.HANDLE), ("hbrBackground", W.HANDLE),
        ("lpszMenuName", W.LPCWSTR), ("lpszClassName", W.LPCWSTR),
    ]  # fmt: skip


class NOTIFYICONDATA(C.Structure):
    _fields_ = [
        ("cbSize", W.DWORD), ("hWnd", W.HWND), ("uID", W.UINT), ("uFlags", W.UINT),
        ("uCallbackMessage", W.UINT), ("hIcon", W.HANDLE), ("szTip", W.WCHAR * 128), ("dwState", W.DWORD),
        ("dwStateMask", W.DWORD), ("szInfo", W.WCHAR * 256), ("uVersion", W.UINT),
        ("szInfoTitle", W.WCHAR * 64), ("dwInfoFlags", W.DWORD), ("guidItem", C.c_byte * 16),
        ("hBalloonIcon", W.HANDLE),
    ]  # fmt: skip


class MENUITEMINFO(C.Structure):
    _fields_ = [
        ("cbSize", W.UINT), ("fMask", W.UINT), ("fType", W.UINT), ("fState", W.UINT), ("wID", W.UINT),
        ("hSubMenu", W.HMENU), ("hbmpChecked", W.HANDLE), ("hbmpUnchecked", W.HANDLE),
        ("dwItemData", C.c_size_t), ("dwTypeData", W.LPWSTR), ("cch", W.UINT), ("hbmpItem", W.HANDLE),
    ]  # fmt: skip


class BITMAPINFOHEADER(C.Structure):
    _fields_ = [
        ("biSize", W.DWORD), ("biWidth", W.LONG), ("biHeight", W.LONG), ("biPlanes", W.WORD),
        ("biBitCount", W.WORD), ("biCompression", W.DWORD), ("biSizeImage", W.DWORD),
        ("biXPelsPerMeter", W.LONG), ("biYPelsPerMeter", W.LONG), ("biClrUsed", W.DWORD),
        ("biClrImportant", W.DWORD),
    ]  # fmt: skip


def _sig(lib, name, res, *args):
    f = getattr(lib, name)
    f.restype, f.argtypes = res, list(args)
    return f


DefWindowProc = _sig(user32, "DefWindowProcW", LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
RegisterClass = _sig(user32, "RegisterClassW", W.ATOM, C.POINTER(WNDCLASS))
CreateWindow = _sig(
    user32, "CreateWindowExW", W.HWND, W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, C.c_int, C.c_int, C.c_int, C.c_int,
    W.HWND, W.HMENU, W.HINSTANCE, W.LPVOID,
)  # fmt: skip
DestroyWindow = _sig(user32, "DestroyWindow", W.BOOL, W.HWND)
GetMessage = _sig(user32, "GetMessageW", C.c_int, C.POINTER(W.MSG), W.HWND, W.UINT, W.UINT)
DispatchMessage = _sig(user32, "DispatchMessageW", LRESULT, C.POINTER(W.MSG))
PostMessage = _sig(user32, "PostMessageW", W.BOOL, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
PostQuit = _sig(user32, "PostQuitMessage", None, C.c_int)
RegisterMessage = _sig(user32, "RegisterWindowMessageW", W.UINT, W.LPCWSTR)
LoadImage = _sig(user32, "LoadImageW", W.HANDLE, W.HINSTANCE, W.LPCWSTR, W.UINT, C.c_int, C.c_int, W.UINT)
CreateMenu = _sig(user32, "CreatePopupMenu", W.HMENU)
AppendMenu = _sig(user32, "AppendMenuW", W.BOOL, W.HMENU, W.UINT, C.c_size_t, W.LPCWSTR)
DestroyMenu = _sig(user32, "DestroyMenu", W.BOOL, W.HMENU)
TrackMenu = _sig(user32, "TrackPopupMenu", C.c_int, W.HMENU, W.UINT, C.c_int, C.c_int, C.c_int, W.HWND, C.c_void_p)
SetForeground = _sig(user32, "SetForegroundWindow", W.BOOL, W.HWND)
GetCursorPos = _sig(user32, "GetCursorPos", W.BOOL, C.POINTER(W.POINT))
GetModuleHandle = _sig(kernel32, "GetModuleHandleW", W.HMODULE, W.LPCWSTR)
SetItemInfo = _sig(user32, "SetMenuItemInfoW", W.BOOL, W.HMENU, W.UINT, W.BOOL, C.POINTER(MENUITEMINFO))
gdi32 = C.WinDLL("gdi32", use_last_error=True)
DeleteObject = _sig(gdi32, "DeleteObject", W.BOOL, W.HANDLE)
CreateDIB = _sig(
    gdi32, "CreateDIBSection", W.HANDLE, W.HDC, C.POINTER(BITMAPINFOHEADER), W.UINT, C.POINTER(C.c_void_p),
    W.HANDLE, W.DWORD,
)  # fmt: skip
NotifyIcon = _sig(shell32, "Shell_NotifyIconW", W.BOOL, W.DWORD, C.POINTER(NOTIFYICONDATA))

WM_DESTROY, WM_CLOSE, WM_LBUTTONUP, WM_RBUTTONUP = 2, 0x10, 0x202, 0x205
WM_TRAY, WM_UPDATE, WM_NOTIFY_USER = 0x8001, 0x8002, 0x8003
NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP, NIF_INFO = 1, 2, 4, 16
COLORS = {"on": (46, 204, 113), "idle": (240, 180, 40), "off": (140, 140, 140), "error": (231, 76, 60)}


def write_ico(path: Path, dot: tuple[int, int, int], n: int = 32) -> None:
    """A 32-bit gamepad glyph with a coloured status dot, drawn 4x4 supersampled."""

    def shade(x: float, y: float) -> tuple[int, int, int, int]:
        if (x - 25) ** 2 + (y - 25) ** 2 <= 36:
            return (*dot, 255)
        if (x - 25) ** 2 + (y - 25) ** 2 <= 56:
            return (0, 0, 0, 0)
        body = 7 <= x <= 25 and 7 <= y <= 18 or any(
            ((x - cx) / 6.5) ** 2 + ((y - 16) / 9.5) ** 2 <= 1 for cx in (7, 25)
        )
        hole = any((x - cx) ** 2 + (y - 13) ** 2 <= 6 for cx in (9, 23))
        return (235, 235, 235, 255) if body and not hole else (40, 40, 40, 255) if hole else (0, 0, 0, 0)

    rows = bytearray()
    for py in reversed(range(n)):
        for px in range(n):
            s = [shade(px + (i + 0.5) / 4, py + (j + 0.5) / 4) for i in range(4) for j in range(4)]
            a = sum(v[3] for v in s)
            r, g, b = (sum(v[k] * v[3] for v in s) // a if a else 0 for k in range(3))
            rows += bytes((b, g, r, a // 16))
    mask = bytes(n * n // 8)
    head = struct.pack("<IiiHHIIiiII", 40, n, n * 2, 1, 32, 0, len(rows) + len(mask), 0, 0, 0, 0)
    size = len(head) + len(rows) + len(mask)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(struct.pack("<HHHBBBBHHII", 0, 1, 1, n, n, 0, 0, 1, 32, size, 22) + head + rows + mask)


class Tray:
    """``menu`` returns [(text, action or None, swatch rgb or None, submenu or None)]; text '-' is a separator.

    Actions and ``on_click`` are called on the tray thread; the app queues them to Tk.
    """

    def __init__(self, icon_dir: Path, menu, on_click) -> None:
        self.menu, self.on_click = menu, on_click
        self.hwnd = None
        self.failure: Exception | None = None
        self._icon_dir = icon_dir
        self._icons: dict[str, int] = {}
        self._look = ("off", "Stadiacast")
        self._balloon = ("", "")
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> None:
        self._thread.start()
        self._ready.wait(10)
        if self.failure:
            raise self.failure

    def update(self, color: str, tip: str) -> None:
        if (color, tip) != self._look:
            self._look = (color, tip)
            PostMessage(self.hwnd, WM_UPDATE, 0, 0)

    def notify(self, title: str, text: str) -> None:
        self._balloon = (title, text)
        PostMessage(self.hwnd, WM_NOTIFY_USER, 0, 0)

    def close(self) -> None:
        PostMessage(self.hwnd, WM_CLOSE, 0, 0)
        self._thread.join(3)

    def _data(self, flags: int) -> NOTIFYICONDATA:
        d = NOTIFYICONDATA(cbSize=C.sizeof(NOTIFYICONDATA), hWnd=self.hwnd, uID=1, uFlags=flags)
        d.uCallbackMessage = WM_TRAY
        d.hIcon = self._icons[self._look[0]]
        d.szTip = self._look[1][:127]
        return d

    def _show(self, how: int) -> bool:
        return bool(NotifyIcon(how, C.byref(self._data(NIF_MESSAGE | NIF_ICON | NIF_TIP))))

    def _run(self) -> None:
        try:
            for name, rgb in COLORS.items():
                p = self._icon_dir / f"{name}.ico"
                write_ico(p, rgb)
                self._icons[name] = LoadImage(None, str(p), 1, 0, 0, 0x10)
                if not self._icons[name]:
                    raise C.WinError(C.get_last_error())
            self._taskbar = RegisterMessage("TaskbarCreated")
            self._proc = WNDPROC(self._wndproc)  # kept alive
            hinst = GetModuleHandle(None)
            wc = WNDCLASS(lpfnWndProc=self._proc, hInstance=hinst, lpszClassName="StadiacastTray")
            if not RegisterClass(C.byref(wc)):
                raise C.WinError(C.get_last_error())
            self.hwnd = CreateWindow(0, "StadiacastTray", "StadiacastTray", 0, 0, 0, 0, 0, None, None, hinst, None)
            if not self.hwnd:
                raise C.WinError(C.get_last_error())
            if not self._show(NIM_ADD):
                raise OSError("Windows refused the tray icon")
        except Exception as e:
            self.failure = e
            return
        finally:
            self._ready.set()
        msg = W.MSG()
        while GetMessage(C.byref(msg), None, 0, 0) > 0:
            DispatchMessage(C.byref(msg))

    def _wndproc(self, hwnd, msg, wp, lp):
        if msg == WM_TRAY:
            if lp == WM_LBUTTONUP:
                self.on_click()
            elif lp == WM_RBUTTONUP:
                self._popup()
            return 0
        if msg == WM_UPDATE:
            self._show(NIM_MODIFY)
            return 0
        if msg == WM_NOTIFY_USER:
            d = self._data(NIF_INFO)
            d.szInfoTitle, d.szInfo = self._balloon[0][:63], self._balloon[1][:255]
            NotifyIcon(NIM_MODIFY, C.byref(d))
            return 0
        if msg == WM_CLOSE:
            NotifyIcon(NIM_DELETE, C.byref(self._data(0)))
            DestroyWindow(hwnd)
            return 0
        if msg == WM_DESTROY:
            PostQuit(0)
            return 0
        if msg == getattr(self, "_taskbar", -1):  # Explorer restarted
            self._show(NIM_ADD)
            return 0
        return DefWindowProc(hwnd, msg, wp, lp)

    def _popup(self) -> None:
        actions: dict[int, object] = {}
        bitmaps: list[int] = []
        menu = self._build(self.menu(), actions, bitmaps)
        pt = W.POINT()
        GetCursorPos(C.byref(pt))
        SetForeground(self.hwnd)  # or the menu does not close on an outside click
        chosen = TrackMenu(menu, 0x100 | 0x2 | 0x20, pt.x, pt.y, 0, self.hwnd, None)
        PostMessage(self.hwnd, 0, 0, 0)
        DestroyMenu(menu)  # submenus included
        for b in bitmaps:
            DeleteObject(b)
        if chosen in actions:
            actions[chosen]()

    def _build(self, items, actions, bitmaps):
        menu = CreateMenu()
        for pos, (text, action, swatch, sub) in enumerate(items):
            text = text.replace("&", "&&")
            if text == "-":
                AppendMenu(menu, 0x800, 0, None)
            elif sub:
                AppendMenu(menu, 0x10, self._build(sub, actions, bitmaps), text)
            else:
                ident = len(actions) + 1 if action else 0
                if action:
                    actions[ident] = action
                AppendMenu(menu, 0 if action else 2, ident, text)
            if swatch:
                bitmap = make_swatch(swatch)
                if bitmap:
                    bitmaps.append(bitmap)
                    info = MENUITEMINFO(cbSize=C.sizeof(MENUITEMINFO), fMask=0x80, hbmpItem=bitmap)
                    SetItemInfo(menu, pos, True, C.byref(info))
        return menu


def make_swatch(rgb: tuple[int, int, int], n: int = 16):
    """A round color chip with a gray edge, as a premultiplied 32-bit bitmap."""
    head = BITMAPINFOHEADER(biSize=C.sizeof(BITMAPINFOHEADER), biWidth=n, biHeight=-n, biPlanes=1, biBitCount=32)
    bits = C.c_void_p()
    handle = CreateDIB(None, C.byref(head), 0, C.byref(bits), None, 0)
    if not handle:
        return None
    px = bytearray()
    for y in range(n):
        for x in range(n):
            d = ((x + 0.5 - n / 2) ** 2 + (y + 0.5 - n / 2) ** 2) ** 0.5
            a = max(0.0, min(1.0, n / 2 - 1 - d + 0.5))
            r, g, b = (136, 135, 128) if d > n / 2 - 2.2 else rgb
            px += bytes((round(b * a), round(g * a), round(r * a), round(255 * a)))
    C.memmove(bits, bytes(px), len(px))
    return handle