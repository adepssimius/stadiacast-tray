"""Open at sign-in: the per-user Run key on Windows. Changed only from the Settings window."""

from __future__ import annotations

import sys
from pathlib import Path

KEY, NAME = r"Software\Microsoft\Windows\CurrentVersion\Run", "StadiacastTray"
SUPPORTED = sys.platform == "win32"


def command() -> str:
    exe = Path(sys.executable)
    quiet = exe.with_name("pythonw.exe")
    launcher = Path(__file__).resolve().parents[1] / "Stadiacast Tray.pyw"
    return f'"{quiet if quiet.is_file() else exe}" "{launcher}"'


def enabled() -> bool:
    if not SUPPORTED:
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as k:
            winreg.QueryValueEx(k, NAME)
            return True
    except OSError:
        return False


def set_enabled(on: bool) -> None:
    if not SUPPORTED or (not on and not enabled()):
        return
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, KEY) as k:
        if on:
            winreg.SetValueEx(k, NAME, 0, winreg.REG_SZ, command())
        else:
            winreg.DeleteValue(k, NAME)
