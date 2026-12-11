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


# ---------------------------------------------------------------------------
# Faux cloud Tuya : vérifie la signature HMAC comme le vrai service.
import base64  # noqa: E402
import hashlib  # noqa: E402
import hmac  # noqa: E402
import socketserver  # noqa: E402
import struct  # noqa: E402


class FakeTuyaCloud:
    ACCESS_ID = "fakeaccessid"
    SECRET = "fakesecret123"

    def __init__(self):
        self.devices = {
            "bf_salon": {"name": "Ampoule salon", "category": "dj", "status": {
                "switch_led": False, "work_mode": "white", "bright_value_v2": 500,
                "colour_data_v2": '{"h":0,"s":1000,"v":1000}'}},
            "bf_prise": {"name": "Prise chambre", "category": "cz", "status": {"switch_1": True, "cur_power": 125}},
            "bf_capteur": {"name": "Capteur porte", "category": "mcs", "status": {"doorcontact_state": False}},
        }
        self.commands = []
        self.token_requests = 0
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _json(self, obj):
                data = json.dumps(obj).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _handle(self, method):
                n = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(n).decode() if n else ""
                token = self.headers.get("access_token", "")
                string_to_sign = method + "\n" + hashlib.sha256(body.encode()).hexdigest() + "\n\n" + self.path
                expected = hmac.new(fake.SECRET.encode(), (fake.ACCESS_ID + token + self.headers.get("t", "")
                                    + self.headers.get("nonce", "") + string_to_sign).encode(),
                                    hashlib.sha256).hexdigest().upper()
                if self.headers.get("client_id") != fake.ACCESS_ID:
                    return self._json({"success": False, "code": 2009, "msg": "clientId is invalid"})
                if self.headers.get("sign") != expected:
                    return self._json({"success": False, "code": 1004, "msg": "sign invalid"})
                url = urlparse(self.path)
                if url.path == "/v1.0/token":
                    fake.token_requests += 1
                    return self._json({"success": True, "result": {"access_token": "tok-ok", "expire_time": 7200, "uid": "u1"}})
                if token != "tok-ok":
                    return self._json({"success": False, "code": 1010, "msg": "token invalid"})
                if url.path == "/v1.0/iot-01/associated-users/devices":
                    devs = [{"id": i, "name": d["name"], "category": d["category"],
                             "status": [{"code": c, "value": v} for c, v in d["status"].items()]}
                            for i, d in fake.devices.items()]
                    return self._json({"success": True, "result": {"devices": devs, "has_more": False}})
                parts = url.path.split("/")
                if len(parts) == 5 and parts[2] == "devices" and parts[3] in fake.devices:
                    dev = fake.devices[parts[3]]
                    if parts[4] == "status":
                        return self._json({"success": True, "result": [{"code": c, "value": v} for c, v in dev["status"].items()]})
                    if parts[4] == "commands" and method == "POST":
                        for cmd in json.loads(body)["commands"]:
                            fake.commands.append((parts[3], cmd["code"], cmd["value"]))
                            value = cmd["value"]
                            dev["status"][cmd["code"]] = json.dumps(value) if isinstance(value, dict) else value
                        return self._json({"success": True, "result": True})
                self._json({"success": False, "code": 1108, "msg": "uri path invalid"})

            def do_GET(self):
                self._handle("GET")

            def do_POST(self):
                self._handle("POST")

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


# ---------------------------------------------------------------------------
# Fausse télé Samsung : API REST /api/v2/ + télécommande WebSocket sur le même port.
class FakeSamsungTv:
    def __init__(self, give_token="7654321", refuse=False):
        self.power = "on"
        self.keys = []
        self.apps = []
        self.tokens_seen = []
        self.give_token = give_token
        self.refuse = refuse
        fake = self

        class H(socketserver.StreamRequestHandler):
            def handle(self):
                head = b""
                while b"\r\n\r\n" not in head:
                    chunk = self.request.recv(1024)
                    if not chunk:
                        return
                    head += chunk
                lines = head.split(b"\r\n\r\n")[0].decode().split("\r\n")
                path = lines[0].split(" ")[1]
                headers = {l.split(":", 1)[0].lower(): l.split(":", 1)[1].strip() for l in lines[1:] if ":" in l}
                if headers.get("upgrade", "").lower() == "websocket":
                    return self.websocket(path, headers)
                info = {"type": "Samsung SmartTV", "name": "[TV] Samsung 7 Series",
                        "device": {"type": "Samsung SmartTV", "name": "[TV] Samsung 7 Series", "modelName": "QE55Q70",
                                   "PowerState": fake.power, "wifiMac": "a0:b1:c2:d3:e4:f5", "TokenAuthSupport": "false"}}
                body = json.dumps(info).encode()
                self.request.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: "
                                     + str(len(body)).encode() + b"\r\nConnection: close\r\n\r\n" + body)

            def websocket(self, path, headers):
                accept = base64.b64encode(hashlib.sha1((headers["sec-websocket-key"]
                                          + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
                self.request.sendall(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                                      f"Sec-WebSocket-Accept: {accept}\r\n\r\n").encode())
                q = parse_qs(urlparse(path).query)
                fake.tokens_seen.append(q.get("token", [None])[0])
                if fake.refuse:
                    msg = {"event": "ms.channel.unauthorized"}
                else:
                    msg = {"event": "ms.channel.connect", "data": {"id": "x", "token": fake.give_token}}
                payload = json.dumps(msg).encode()
                self.request.sendall(bytes([0x81, len(payload)]) + payload if len(payload) < 126 else
                                     bytes([0x81, 126]) + struct.pack("!H", len(payload)) + payload)
                while True:
                    try:
                        b1, b2 = self.rfile.read(2)
                    except ValueError:
                        return
                    n = b2 & 0x7F
                    if n == 126:
                        n = struct.unpack("!H", self.rfile.read(2))[0]
                    mask = self.rfile.read(4)
                    data = bytes(b ^ mask[i % 4] for i, b in enumerate(self.rfile.read(n)))
                    if b1 & 0x0F == 0x8:
                        return
                    m = json.loads(data)
                    if m["method"] == "ms.remote.control":
                        key = m["params"]["DataOfCmd"]
                        fake.keys.append(key)
                        if key == "KEY_POWER":
                            fake.power = "standby" if fake.power == "on" else "on"
                    elif m["params"]["event"] == "ed.apps.launch":
                        fake.apps.append(m["params"]["data"]["appId"])

        class Server(socketserver.ThreadingTCPServer):
            daemon_threads = True
            allow_reuse_address = True

        self.server = Server(("127.0.0.1", 0), H)
        self.host = f"127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
