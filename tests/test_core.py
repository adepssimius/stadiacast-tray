import json, os, sys, tempfile, threading, time, unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from stadiacast_tray.core import Receiver, Settings, explain, parse_controllers

EXE = os.path.expandvars(r"%LOCALAPPDATA%\Programs\stadiacast\stadiacast-1.4.0-windows-x86_64\stadiacast.exe")
CTL = {"display_state": "input", "ip": "192.0.2.1", "last_seen_s": 0.4, "battery_percent": 87, "gamepad": {"slot": 0}}


def wait(fn, t=25):
    end = time.time() + t
    while time.time() < end:
        if fn():
            return True
        time.sleep(0.3)
    return False


class Network(unittest.TestCase):
    def test_network_host(self):
        from stadiacast_tray.core import Settings, network_host

        for text, want in (
            ("", ""), ("192.0.2.7", "192.0.2.7"), ("192.168.50.0/24", "192.168.50.1"),
            ("192.168.50.77/24", "192.168.50.1"), ("192.168.50.*", "192.168.50.1"), ("172.16.*", "172.16.0.1"), ("192.168.50.8/32", "192.168.50.8"),
        ):
            self.assertEqual(network_host(text), want)
        for bad in ("*", "10.*.5.1", "192.168.50.0/99", "router", "1.2.3.4.*"):
            with self.assertRaises(ValueError):
                network_host(bad)
        cmd = Settings(controller_ip="192.168.50.*").command()
        self.assertEqual(cmd[cmd.index("--controller-ip") + 1], "192.168.50.1")
        self.assertNotIn("--controller-ip", Settings().command())


class Parse(unittest.TestCase):
    def test_states(self):
        for change, connected in (({}, True), ({"last_seen_s": 30}, False), ({"display_state": "idle"}, False)):
            c = parse_controllers({"controllers": {"c0": {**CTL, **change}}})[0]
            self.assertEqual(c.connected, connected)
        self.assertEqual((c.label, c.battery, c.pad), ("Controller 1", 87, "player 1"))

    def test_pad_error_and_missing(self):
        self.assertIn("boom", parse_controllers({"controllers": {"c0": {**CTL, "gamepad": {"error": "boom"}}}})[0].pad)
        self.assertEqual(parse_controllers({"controllers": {"c0": {}}})[0].connected, False)


class Fake(unittest.TestCase):
    def test_rumble_and_foreign_server(self):
        posts, doc = [], {"version": "1.4.0", "controllers": {"c0": CTL}}

        class H(BaseHTTPRequestHandler):
            def reply(self, code, d):
                self.send_response(code); self.end_headers(); self.wfile.write(json.dumps(d).encode())
            def do_GET(self): self.reply(200, doc)
            def do_POST(self):
                posts.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                self.reply(409, {"error": "no session"})
            def log_message(self, *a): pass

        srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        rx = Receiver(Settings(http_port=srv.server_port))
        self.assertEqual(rx.snapshot().headline(), "1 controller connected")
        self.assertEqual(rx.rumble("192.0.2.1"), "no session")
        self.assertEqual(posts[0]["controller"], "192.0.2.1")
        doc.clear(); doc["hello"] = 1
        self.assertEqual(rx.snapshot().state, "stopped")  # another program on the port
        srv.shutdown(); srv.server_close()


@unittest.skipUnless(os.path.exists(EXE), "needs stadiacast")
class Real(unittest.TestCase):
    def rx(self, extra):
        tmp = tempfile.mkdtemp()
        return Receiver(Settings(exe=EXE, gamepad="off", http_port=18080, log_dir=tmp, advertise_ip="127.0.0.1",
            extra_args=["--https-port", "18443", "--http-ports", "18080", "--udp-port", "41000",
                        "--game-udp-port", "41002", "--no-sntp", *extra]))

    def test_start_adopt_stop(self):
        rx = self.rx([])
        rx.start()
        try:
            self.assertTrue(wait(lambda: rx.snapshot().state == "running"), list(rx.output))
            other = self.rx([])
            other.start()
            self.assertIsNone(other.proc)
        finally:
            proc = rx.proc
            rx.stop()
        self.assertIsNotNone(proc.poll())
        self.assertEqual(rx.snapshot().state, "stopped")

    def test_failure_is_reported(self):
        rx = self.rx(["--clock-pin", "nonsense"])
        rx.start()
        self.assertTrue(wait(lambda: rx.snapshot().state == "failed"))
        self.assertTrue(rx.snapshot().error)
        print("error shown:", rx.error)

    def test_missing_exe(self):
        rx = Receiver(Settings(exe="", http_port=18081))
        rx.start()
        self.assertIn("Settings", rx.snapshot().error)


class Look(unittest.TestCase):
    def test_identity(self):
        known = {"S1": {"name": "Desk", "color": "wasabi"}}
        c = parse_controllers({"controllers": {"c0": CTL}}, {"c0": "S1"}, known)[0]
        self.assertEqual((c.title(), c.color, c.raw), ("Desk", "wasabi", "c0"))
        c = parse_controllers({"controllers": {"c0": CTL}}, {"c0": "S1"}, {"S1": {"color": "../x"}})[0]
        self.assertEqual(c.color, "")

    def test_explain(self):
        self.assertIn("port", explain("OSError: [WinError 10048] only one usage"))
        self.assertIn("ViGEmBus", explain("VIGEM_ERROR_BUS_NOT_FOUND"))

    def test_art(self):
        import tkinter as tk
        from stadiacast_tray.art import Art, dpad_sprite, INDEX
        from stadiacast_tray.core import COLORS
        self.assertEqual(dpad_sprite({"dpad_up", "dpad_left"}), "dpad_up_left")
        root = tk.Tk(); root.withdraw()
        for color in COLORS:
            for size in INDEX:
                a = Art(root, color, int(size))
                idle = len(a.find_all())
                a.show({"held": ["a", "l3", "dpad_up"], "lx": 32767, "ly": -32768, "l2": 128})
                self.assertEqual(len(a.find_all()), idle + 3)
        root.destroy()


unittest.main(verbosity=2)