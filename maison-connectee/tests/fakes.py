"""Faux appareils HTTP qui imitent les API locales réelles, pour les tests."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse


class FakeDevice:
    def __init__(self, kind):
        self.kind = kind
        self.on = False
        self.bri = 128
        self.color = [255, 0, 0]
        self.paired = False
        self.link_pressed = False
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _json(self, obj, status=200):
                data = json.dumps(obj).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _body(self):
                n = int(self.headers.get("Content-Length") or 0)
                return json.loads(self.rfile.read(n) or b"{}")

            def do_GET(self):
                fake.handle(self, "GET", None)

            def do_POST(self):
                fake.handle(self, "POST", self._body())

            def do_PUT(self):
                fake.handle(self, "PUT", self._body())

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.host = f"127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    # ------------------------------------------------------------------
    def handle(self, h, method, body):
        url = urlparse(h.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        getattr(self, "_" + self.kind)(h, method, url.path, q, body)

    def _shelly1(self, h, method, path, q, body):
        if path == "/shelly":
            return h._json({"type": "SHSW-1", "mac": "AABBCCDDEEFF", "auth": False})
        if path == "/relay/0":
            if "turn" in q:
                self.on = {"on": True, "off": False, "toggle": not self.on}[q["turn"]]
            return h._json({"ison": self.on})
        h._json({}, 404)

    def _shelly2(self, h, method, path, q, body):
        if path == "/shelly":
            return h._json({"id": "shellyplus1pm-abc", "gen": 2, "model": "SNSW-001P16EU", "name": "Prise bureau"})
        if path == "/rpc/Switch.Set":
            self.on = q["on"] == "true"
            return h._json({"was_on": not self.on})
        if path == "/rpc/Switch.Toggle":
            self.on = not self.on
            return h._json({})
        if path == "/rpc/Switch.GetStatus":
            return h._json({"id": 0, "output": self.on, "apower": 12.5 if self.on else 0})
        h._json({}, 404)

    def _tasmota(self, h, method, path, q, body):
        if path != "/cm":
            return h._json({}, 404)
        cmd = q.get("cmnd", "")
        word, _, arg = cmd.partition(" ")
        if word == "Status" and arg == "0":
            return h._json({"Status": {"DeviceName": "Ampoule cuisine", "FriendlyName": ["Tasmota"]},
                            "StatusSTS": {"POWER": "ON" if self.on else "OFF", "Dimmer": self.bri,
                                          "Color": "FF0000"}})
        if word == "POWER":
            self.on = {"on": True, "off": False, "toggle": not self.on}[arg.lower()]
        elif word == "Dimmer":
            self.bri = int(arg)
        elif word == "Color":
            self.color = [int(arg[i:i + 2], 16) for i in (0, 2, 4)]
        hexcol = "".join(f"{c:02X}" for c in self.color)
        h._json({"POWER": "ON" if self.on else "OFF", "Dimmer": self.bri, "Color": hexcol})

    def _wled(self, h, method, path, q, body):
        if path == "/json/info":
            return h._json({"ver": "0.14.0", "name": "Ruban TV", "brand": "WLED", "leds": {"count": 60}})
        if path == "/json/state":
            if method == "POST":
                if body.get("on") == "t":
                    self.on = not self.on
                elif "on" in body:
                    self.on = body["on"]
                self.bri = body.get("bri", self.bri)
                if "seg" in body:
                    self.color = body["seg"][0]["col"][0]
                return h._json({"success": True})
            return h._json({"on": self.on, "bri": self.bri, "seg": [{"col": [self.color, [0, 0, 0]]}]})
        h._json({}, 404)

    def _hue(self, h, method, path, q, body):
        if path == "/api/config":
            return h._json({"name": "Philips hue", "bridgeid": "001788FFFE000000", "modelid": "BSB002"})
        if path == "/api" and method == "POST":
            if not self.link_pressed:
                return h._json([{"error": {"type": 101, "description": "link button not pressed"}}])
            self.paired = True
            return h._json([{"success": {"username": "cle-secrete"}}])
        if path == "/api/cle-secrete/lights":
            return h._json({"1": {"name": "Plafonnier", "state": {"on": self.on, "bri": self.bri, "xy": [0.3, 0.3], "reachable": True}},
                            "2": {"name": "Veilleuse", "state": {"on": False, "bri": 10, "reachable": True}}})
        if path == "/api/cle-secrete/lights/1":
            return h._json({"name": "Plafonnier", "state": {"on": self.on, "bri": self.bri, "xy": [0.3, 0.3], "reachable": True}})
        if path == "/api/cle-secrete/lights/1/state" and method == "PUT":
            self.on = body.get("on", self.on)
            self.bri = body.get("bri", self.bri)
            return h._json([{"success": {}}])
        if path.startswith("/api/"):
            return h._json([{"error": {"type": 1, "description": "unauthorized user"}}])
        h._json({}, 404)
