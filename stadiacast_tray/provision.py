"""Runs stadiacast-provision: finds controllers in setup mode and sends them Wi-Fi details."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import threading
from pathlib import Path

# A Bluetooth address, or the UUID macOS uses instead; then the advertised name, if any.
DEVICE = re.compile(r"^((?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}|[0-9A-Fa-f]{8}(?:-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12})(?:\s+(.*))?$")


def program(stadiacast: str) -> str:
    """stadiacast-provision ships next to stadiacast."""
    p = Path(stadiacast).with_name("stadiacast-provision" + Path(stadiacast).suffix) if stadiacast else None
    return str(p) if p and p.is_file() else ""


def parse_scan(text: str) -> list[tuple[str, str]]:
    """(address, name) of each device. Other Fast Pair devices, such as earbuds, can be listed too."""
    out = []
    for line in text.splitlines():
        m = DEVICE.match(line)
        if m:
            out.append((m[1], (m[2] or "").strip()))
    return out


def check(ssid: str, password: str) -> str:
    """What is wrong with the Wi-Fi details, or ''."""
    if not 1 <= len(ssid.encode()) <= 32:
        return "Enter the network name."
    if not 8 <= len(password.encode()) <= 63:
        return "A WPA2 password has 8 to 63 characters."
    return ""


def explain(text: str) -> str:
    """A plain sentence for what the tool reported."""
    if "did not join" in text:
        return "The controller couldn't join. Check the name and password. The network must be WPA2."
    if "was not found" in text:
        return "The controller is no longer in setup mode, or it's too far away."
    if "no sign of joining" in text:
        return "The controller didn't respond. Check that its light still blinks orange."
    if "dropped the Bluetooth link" in text:
        return "The controller dropped the Bluetooth link. Put it back in setup mode."
    if "Bluetooth:" in text:
        return "Bluetooth isn't working. Check that it's turned on."
    return "The controller couldn't be set up. Try again."


class Job:
    """One run of the tool. Callbacks arrive on a worker thread, and never after cancel()."""

    def __init__(self, command: list[str], on_done, on_line=None, password: str | None = None) -> None:
        self._cancelled = False
        self._on_done, self._on_line = on_done, on_line
        env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
        env.pop("STADIA_WIFI_PW", None)
        if password is not None:  # never on the command line, where other programs can read it
            env["STADIA_WIFI_PW"] = password
        self.proc = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="utf-8",
            errors="replace",
            env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        lines = []
        with self.proc.stdout as out:
            for line in out:
                lines.append(line.rstrip("\r\n"))
                if self._on_line and not self._cancelled:
                    self._on_line(lines[-1])
        code = self.proc.wait()
        if not self._cancelled:
            self._on_done(code, "\n".join(lines))

    def cancel(self) -> None:
        self._cancelled = True
        if self.proc.poll() is not None:
            return
        if sys.platform == "win32":  # the executable runs as a parent and a child
            subprocess.run(
                ["taskkill", "/PID", str(self.proc.pid), "/T", "/F"],
                capture_output=True,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        else:
            self.proc.terminate()


def scan(exe: str, on_done) -> Job:
    return Job([exe, "scan"], on_done)


def send(exe: str, address: str, ssid: str, password: str, on_done, on_line) -> Job:
    return Job([exe, "provision", f"--address={address}", f"--ssid={ssid}"], on_done, on_line, password)
