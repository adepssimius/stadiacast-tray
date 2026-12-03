"""Platform-neutral part: settings, the receiver process, and its local HTTP API."""

from __future__ import annotations

import ipaddress
import json
import os
import shutil
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from collections import deque
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

COLORS = {
    "clearly-white": "Clearly White",
    "just-black": "Just Black",
    "wasabi": "Wasabi",
    "night-blue": "Night Blue",
    "ghost": "Ghost Transparent",
}
STALE_S = 8.0  # a connected controller is heard from every 1.5 s
GAMEPADS = {
    "win32": ["vigem", "off"],
    "darwin": ["ojd", "off"],
}.get(sys.platform, ["uinput", "uhid", "dualsense", "off"])


def find_stadiacast(folders: list[Path] | None = None) -> str:
    """The newest stadiacast in the usual install folders, else one on PATH, else "". Never looks in Downloads."""
    name = "stadiacast.exe" if sys.platform == "win32" else "stadiacast"
    if folders is None:
        env = os.environ.get
        folders = [
            Path(env("LOCALAPPDATA") or Path.home()) / "Programs" / "stadiacast",
            Path(env("ProgramFiles") or "/opt") / "stadiacast",
            Path(env("SystemDrive", "") + "/") / "Stadiacast",
        ]
    for folder in folders:
        found = []
        for pattern in (name, f"*/{name}"):
            try:
                found += [p for p in folder.glob(pattern) if p.is_file()]
            except OSError:
                pass
        if found:
            return str(max(found, key=lambda p: p.stat().st_mtime))
    return shutil.which("stadiacast") or ""


def network_host(text: str) -> str:
    """One address for an IPv4 address, a CIDR (192.168.50.0/24) or a trailing wildcard (192.168.50.*); raises ValueError.

    Stadiacast takes a single address, and only to find its network interface; it is not a filter.
    """
    text = text.strip()
    if not text:
        return ""
    if "*" in text:
        parts = text.split(".")
        fixed = [p for p in parts if p != "*"]
        if not fixed or len(parts) > 4 or parts != fixed + ["*"] * (len(parts) - len(fixed)):
            raise ValueError(f"{text}: wildcards go at the end, as in 192.168.50.*")
        text = ".".join(fixed + ["0"] * (4 - len(fixed))) + f"/{8 * len(fixed)}"
    if "/" not in text:
        return str(ipaddress.IPv4Address(text))
    net = ipaddress.IPv4Network(text, strict=False)
    return str(net[1] if net.num_addresses > 2 else net[0])


def home() -> Path:
    if os.environ.get("STADIACAST_TRAY_HOME"):
        return Path(os.environ["STADIACAST_TRAY_HOME"])
    if sys.platform == "win32":
        return Path(os.environ["APPDATA"]) / "StadiacastTray"
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/StadiacastTray"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "stadiacast-tray"


@dataclass
class Settings:
    exe: str = ""
    advertise_ip: str = ""
    controller_ip: str = ""
    dns_upstream: str = ""
    gamepad: str = GAMEPADS[0]
    log_dir: str = ""
    http_port: int = 80
    start_receiver: bool = True
    notify: bool = True
    wifi_ssid: str = ""  # the last network a controller was added to; never its password
    extra_args: list[str] | None = None
    # serial number -> {"name": ..., "color": ...}
    controllers: dict = field(default_factory=dict)

    @classmethod
    def load(cls) -> Settings:
        try:
            raw = json.loads((home() / "config.json").read_text("utf-8-sig"))
        except (OSError, ValueError):
            raw = {}
        if not isinstance(raw, dict):
            raw = {}
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in raw.items() if k in known})

    def save(self) -> None:
        home().mkdir(parents=True, exist_ok=True)
        tmp = home() / "config.json.tmp"
        tmp.write_text(json.dumps(asdict(self), indent=2), "utf-8")
        tmp.replace(home() / "config.json")

    def command(self) -> list[str]:
        cmd = [self.exe, "--preset", "live", "--gamepad", self.gamepad]
        for flag, value in (
            ("--dns-upstream", self.dns_upstream),
            ("--advertise-ip", self.advertise_ip),
            ("--controller-ip", network_host(self.controller_ip)),
            ("--log-dir", self.log_dir),
        ):
            if value:
                cmd += [flag, value]
        return cmd + list(self.extra_args or [])


@dataclass
class Controller:
    label: str
    ip: str
    connected: bool
    battery: int | None
    pad: str
    raw: str = ""  # the receiver's own label, such as c0
    key: str = ""  # serial number, once known
    name: str = ""
    color: str = ""  # a COLORS key, or "" until the user picks one
    input: dict | None = field(default=None, compare=False)  # changes constantly; not part of equality

    def title(self) -> str:
        return self.name or COLORS.get(self.color) or self.label

    def line(self) -> str:
        battery = f"{self.battery}%" if self.battery is not None else "battery unknown"
        return f"{self.title()}: {battery}" if self.connected else f"{self.title()}: disconnected"


def parse_controllers(doc: dict, keys: dict | None = None, known: dict | None = None) -> list[Controller]:
    out = []
    for label, c in sorted((doc.get("controllers") or {}).items()):
        pad = c.get("gamepad") or {}
        if pad.get("error"):
            text = f"gamepad error: {pad['error']}"
        elif pad:
            text = f"player {pad['slot'] + 1}" if isinstance(pad.get("slot"), int) else "gamepad ready"
        else:
            text = "no virtual gamepad"
        key = (keys or {}).get(label, "")
        mine = (known or {}).get(key) or {}
        color = mine.get("color") or ""
        seen = c.get("last_seen_s")
        out.append(
            Controller(
                label=f"Controller {int(label[1:]) + 1}" if label[:1] == "c" and label[1:].isdigit() else label,
                ip=c.get("ip") or "",
                connected=c.get("display_state") in ("ready", "input") and seen is not None and seen < STALE_S,
                battery=c.get("battery_percent"),
                pad=text,
                raw=label,
                key=key,
                name=mine.get("name") or "",
                color=color if color in COLORS else "",
                input=c.get("input"),
            )
        )
    return out


@dataclass
class Snapshot:
    state: str  # stopped | starting | running | stopping | failed
    controllers: list[Controller]
    error: str = ""

    @property
    def connected(self) -> list[Controller]:
        return [c for c in self.controllers if c.connected]

    def headline(self) -> str:
        if self.state != "running":
            return {"failed": "Stadiacast couldn't start"}.get(self.state, f"Stadiacast {self.state}")
        n = len(self.connected)
        return "No controllers connected" if not n else f"{n} controller{'s' * (n > 1)} connected"


def explain(error: str) -> str:
    """A plain sentence for the failures a user can fix; otherwise the last line of the output."""
    low = error.lower()
    if "vigem" in low:
        return "The ViGEmBus driver isn't working. Install it, or turn the virtual gamepad off in Settings."
    if any(s in low for s in ("10048", "address already in use", "in use", "only one usage")):
        return "Another program is using a port Stadiacast needs. Close it and try again."
    if any(s in low for s in ("10013", "permission denied", "forbidden")):
        return "Windows wouldn't let Stadiacast open a port it needs."
    if "10049" in low:
        return "This PC doesn't have the IP address in Settings."
    return (error.strip().splitlines() or [""])[-1][:240]


class Receiver:
    """Starts, watches and stops Stadiacast. A receiver that already runs is adopted, not duplicated."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.proc: subprocess.Popen | None = None
        self.output: deque[str] = deque(maxlen=300)
        self.error = ""
        self._keys: dict[str, str] = {}
        self._stopping = False
        self._lock = threading.RLock()
        # Never send loopback requests through a system proxy.
        self._http = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def _call(self, path: str, body: dict | None = None, timeout: float = 2.0) -> dict:
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.settings.http_port}{path}",
            data=None if body is None else json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
            method="GET" if body is None else "POST",
        )
        with self._http.open(req, timeout=timeout) as r:
            doc = json.loads(r.read())
        if not isinstance(doc, dict):
            raise ValueError("unexpected reply")
        return doc

    def live(self) -> dict | None:
        """The live state, or None unless it is Stadiacast that answers on the port."""
        try:
            doc = self._call("/_input")
        except (OSError, ValueError):
            return None
        return doc if "controllers" in doc and "version" in doc else None

    def snapshot(self) -> Snapshot:
        doc = self.live()
        if doc is not None:
            self.error = ""
            keys = self._identify(doc)
            found = parse_controllers(doc, keys, self.settings.controllers)
            return Snapshot("stopping" if self._stopping else "running", found)
        with self._lock:
            if self.proc is not None:
                code = self.proc.poll()
                if code is None:
                    return Snapshot("stopping" if self._stopping else "starting", [])
                if not self._stopping:
                    tail = [line for line in self.output if line.strip()][-3:]
                    self.error = "\n".join(tail) or f"stadiacast exited with code {code}"
                self.proc = None
            self._stopping = False
        return Snapshot("failed" if self.error else "stopped", [], self.error)

    def _identify(self, doc: dict) -> dict[str, str]:
        """Serial numbers by label. They are only in the long /_status, so it is read once per controller."""
        labels = set(doc["controllers"])
        self._keys = {k: v for k, v in self._keys.items() if k in labels}
        if labels - set(self._keys):
            try:
                status = self._call("/_status").get("controllers") or {}
            except (OSError, ValueError):
                return self._keys
            for label in labels:
                serial = (status.get(label) or {}).get("serial")
                if serial:
                    self._keys[label] = str(serial)
        return self._keys

    def start(self) -> None:
        with self._lock:
            if self.proc is not None and self.proc.poll() is None:
                return
            if self.live() is not None:
                return
            self.error = ""
            self._keys.clear()
            self._stopping = False
            self.output.clear()
            s = self.settings
            if not s.exe or not Path(s.exe).is_file():
                self.error = "Choose stadiacast in Settings first."
                return
            try:
                self.proc = subprocess.Popen(
                    s.command(),
                    cwd=str(Path(s.exe).parent),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    encoding="utf-8",
                    errors="replace",
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except (OSError, ValueError) as e:
                self.error = str(e)
                return
            threading.Thread(target=self._drain, args=(self.proc,), daemon=True).start()

    def _drain(self, proc: subprocess.Popen) -> None:
        for line in proc.stdout:
            self.output.append(line.rstrip())

    def stop(self, timeout: float = 10.0) -> None:
        """Clean shutdown through the API, which also ends the DNS and SNTP helpers."""
        self._stopping = True
        try:
            if self.live() is not None:
                self._call("/_shutdown", {})
        except (OSError, ValueError):
            pass
        proc = self.proc
        if proc is None:
            return
        try:
            proc.wait(timeout)
        except subprocess.TimeoutExpired:
            # Last resort, and only for the process tree we started ourselves.
            if sys.platform == "win32":
                subprocess.run(
                    ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                    capture_output=True,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
            else:
                proc.terminate()

    def rumble(self, ip: str) -> str:
        """Test rumble; returns an error message or ''."""
        try:
            self._call("/_rumble", {"left": 40000, "right": 40000, "ms": 700, "controller": ip})
            return ""
        except urllib.error.HTTPError as e:
            try:
                return str(json.loads(e.read()).get("error", e))
            except ValueError:
                return str(e)
        except (OSError, ValueError) as e:
            return str(e)
