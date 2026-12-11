import datetime
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fakes import FakeDevice, FakeSamsungTv, FakeTuyaCloud  # noqa: E402
from maison import discovery  # noqa: E402
from maison.drivers import DeviceError, driver_for  # noqa: E402
from maison.drivers.hue import HueDriver, rgb_to_xy, xy_to_rgb  # noqa: E402
from maison.drivers.mqtt import MqttDriver  # noqa: E402
from maison.drivers.samsung_tv import SamsungTvDriver  # noqa: E402
from maison.drivers.tuya import TuyaCloud  # noqa: E402
from maison.drivers.wol import send_magic_packet  # noqa: E402
from maison.hub import Hub  # noqa: E402
from maison.server import make_server  # noqa: E402
from maison.store import Store  # noqa: E402


class FakeDevicesMixin:
    kinds = ()

    def setUp(self):
        self.fakes = {k: FakeDevice(k) for k in self.kinds}

    def tearDown(self):
        for f in self.fakes.values():
            f.close()


class TestIdentification(FakeDevicesMixin, unittest.TestCase):
    kinds = ("shelly1", "shelly2", "tasmota", "wled", "hue")

    def test_each_device_is_recognised(self):
        expected = {"shelly1": "shelly", "shelly2": "shelly", "tasmota": "tasmota", "wled": "wled", "hue": "hue"}
        for kind, dtype in expected.items():
            found, info = discovery.identify(self.fakes[kind].host)
            self.assertEqual(found, dtype, kind)
            self.assertEqual(info["config"]["host"], self.fakes[kind].host)
        self.assertEqual(discovery.identify(self.fakes["shelly2"].host)[1]["config"]["gen"], 2)
        self.assertTrue(discovery.identify(self.fakes["hue"].host)[1]["needs_pairing"])
        self.assertTrue(discovery.identify(self.fakes["tasmota"].host)[1]["config"]["dimmable"])

    def test_unreachable_host_is_not_identified(self):
        self.assertEqual(discovery.identify("127.0.0.1:1", timeout=0.3), (None, None))


class TestDrivers(FakeDevicesMixin, unittest.TestCase):
    kinds = ("shelly1", "shelly2", "tasmota", "wled", "hue")

    def dev(self, kind, dtype, **cfg):
        return driver_for({"type": dtype, "config": {"host": self.fakes[kind].host, **cfg}})

    def test_shelly_gen1_and_gen2(self):
        for kind, gen in (("shelly1", 1), ("shelly2", 2)):
            d = self.dev(kind, "shelly", gen=gen)
            self.assertTrue(d.command("on")["on"])
            self.assertTrue(self.fakes[kind].on)
            self.assertFalse(d.command("toggle")["on"])
            self.assertFalse(d.command("off")["on"])
        self.assertIn("power_w", self.dev("shelly2", "shelly", gen=2).state())

    def test_tasmota(self):
        d = self.dev("tasmota", "tasmota", dimmable=True, color=True)
        self.assertTrue(d.command("on")["on"])
        self.assertEqual(d.command("brightness", {"value": 42})["brightness"], 42)
        self.assertEqual(d.command("color", {"value": "#00ff80"})["color"], "#00ff80")
        self.assertEqual(d.get_capabilities(), ["switch", "brightness", "color"])

    def test_wled(self):
        d = self.dev("wled", "wled")
        self.assertTrue(d.command("on")["on"])
        self.assertEqual(d.command("brightness", {"value": 100})["brightness"], 100)
        self.assertEqual(d.command("color", {"value": "#0000ff"})["color"], "#0000ff")
        self.assertFalse(d.command("toggle")["on"])
        with self.assertRaises(DeviceError):
            d.command("wake")

    def test_hue_pairing_and_control(self):
        host = self.fakes["hue"].host
        with self.assertRaisesRegex(DeviceError, "bouton"):
            HueDriver.pair(host)
        self.fakes["hue"].link_pressed = True
        username, lights = HueDriver.pair(host)
        self.assertEqual(username, "cle-secrete")
        self.assertEqual([l["name"] for l in lights], ["Plafonnier", "Veilleuse"])
        self.assertTrue(lights[0]["config"]["color"])
        self.assertFalse(lights[1]["config"]["color"])
        d = driver_for({"type": "hue", **lights[0]})
        self.assertTrue(d.command("on")["on"])
        self.assertEqual(d.command("brightness", {"value": 100})["brightness"], 100)

    def test_unpaired_hue_explains_what_to_do(self):
        with self.assertRaisesRegex(DeviceError, "Appairer"):
            driver_for({"type": "hue", "config": {"host": self.fakes["hue"].host}}).state()

    def test_unreachable_device_raises_device_error(self):
        with self.assertRaises(DeviceError):
            driver_for({"type": "wled", "config": {"host": "127.0.0.1:1"}}).state()


class TestMisc(unittest.TestCase):
    def test_magic_packet(self):
        packet = send_magic_packet("aa:bb:cc:dd:ee:ff", "127.0.0.1", 9)
        self.assertEqual(len(packet), 102)
        self.assertEqual(packet[:6], b"\xff" * 6)
        self.assertEqual(packet[6:12], bytes.fromhex("aabbccddeeff"))
        with self.assertRaises(DeviceError):
            send_magic_packet("pas-une-mac")

    def test_hue_color_round_trip(self):
        for rgb in ([255, 0, 0], [0, 255, 0], [0, 0, 255]):
            back = xy_to_rgb(rgb_to_xy(rgb))
            self.assertEqual(back.index(max(back)), rgb.index(255))

    def test_mqtt_zigbee2mqtt(self):
        class FakeBroker:
            def __init__(self):
                self.cache, self.sent, self.subs = {}, [], []

            def subscribe(self, topic):
                self.subs.append(topic)

            def publish(self, topic, payload):
                self.sent.append((topic, payload))
                self.cache["zigbee2mqtt/salon"] = json.dumps({"state": "ON", "brightness": 254, "temperature": 21.5})

        broker = FakeBroker()
        d = MqttDriver({"type": "mqtt", "config": {"broker": "x", "z2m_name": "salon"}}, broker=broker)
        self.assertEqual(broker.subs, ["zigbee2mqtt/salon"])
        self.assertEqual(d.state(), {"online": None})
        state = d.command("on")
        self.assertEqual(broker.sent[0], ("zigbee2mqtt/salon/set", '{"state": "ON"}'))
        self.assertEqual(state, {"online": True, "on": True, "brightness": 100, "temperature": 21.5})

    def test_scan_localhost(self):
        found = discovery.scan("127.0.0.1/32", ports=[1], use_ssdp=False)
        self.assertIsInstance(found, list)
        with self.assertRaises(ValueError):
            discovery.scan("10.0.0.0/8")


class HubTestBase(FakeDevicesMixin, unittest.TestCase):
    kinds = ("wled", "shelly1")

    def setUp(self):
        super().setUp()
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(os.path.join(self.tmp.name, "maison.json"))
        self.hub = Hub(self.store)

    def tearDown(self):
        super().tearDown()
        self.tmp.cleanup()


class TestHub(HubTestBase):
    def test_devices_scenes_and_persistence(self):
        led = self.hub.add_device({"type": "wled", "name": "Ruban", "room": "Salon",
                                   "config": {"host": self.fakes["wled"].host}})
        plug = self.hub.add_device({"type": "shelly", "name": "Prise", "config": {"host": self.fakes["shelly1"].host,
                                                                                   "password": "secret"}})
        self.assertEqual(led["capabilities"], ["switch", "brightness", "color"])
        self.assertEqual(plug["config"]["password"], "••••••")
        scene = self.store.add("scenes", self.hub.validate_scene({"name": "Soirée", "actions": [
            {"device_id": led["id"], "action": "color", "params": {"value": "#ff8800"}},
            {"device_id": plug["id"], "action": "on"}]}))
        results = self.hub.run_scene(scene["id"])
        self.assertTrue(all(r["ok"] for r in results))
        self.assertTrue(self.fakes["shelly1"].on)
        self.assertEqual(self.fakes["wled"].color, [255, 136, 0])
        # le masque du mot de passe ne l'écrase pas
        self.hub.update_device(plug["id"], {"config": {"password": "••••••"}})
        self.assertEqual(Store(self.store.path).get("devices", plug["id"])["config"]["password"], "secret")
        self.assertEqual(Store(self.store.path).token, self.store.token)

    def test_validation(self):
        with self.assertRaises(ValueError):
            self.hub.add_device({"type": "inconnu", "name": "x"})
        with self.assertRaises(ValueError):
            self.hub.add_device({"type": "wled", "name": "x", "config": {}})
        with self.assertRaises(ValueError):
            self.hub.validate_rule({"name": "r", "trigger": {"type": "time", "at": "25:99"}, "scene_id": "x"})

    def test_offline_device_reports_error_state(self):
        d = self.hub.add_device({"type": "wled", "name": "Absent", "config": {"host": "127.0.0.1:1"}})
        state = self.hub.refresh(d["id"])
        self.assertFalse(state["online"])
        self.assertIn("injoignable", state["error"])

    def test_time_rule_fires_once_per_minute(self):
        plug = self.hub.add_device({"type": "shelly", "name": "P", "config": {"host": self.fakes["shelly1"].host}})
        scene = self.store.add("scenes", {"name": "On", "actions": [{"device_id": plug["id"], "action": "on"}]})
        self.store.add("rules", self.hub.validate_rule({"name": "Matin", "scene_id": scene["id"],
                                                         "trigger": {"type": "time", "at": "07:30", "days": [0]}}))
        monday = datetime.datetime(2026, 12, 7, 7, 30, 10)
        self.assertEqual(len(self.hub.check_rules(monday)), 1)
        self.assertEqual(len(self.hub.check_rules(monday + datetime.timedelta(seconds=20))), 0)
        self.assertEqual(len(self.hub.check_rules(monday + datetime.timedelta(days=1))), 0)  # mardi exclu
        self.hub._pool.shutdown(wait=True)
        self.assertTrue(self.fakes["shelly1"].on)

    def test_state_rule_fires_on_rising_edge(self):
        sensor = self.hub.add_device({"type": "wled", "name": "S", "config": {"host": self.fakes["wled"].host}})
        scene = self.store.add("scenes", {"name": "x", "actions": []})
        self.store.add("rules", self.hub.validate_rule({"name": "Chaud", "scene_id": scene["id"], "trigger": {
            "type": "state", "device_id": sensor["id"], "key": "temperature", "op": ">", "value": 25}}))
        seq = [20, 26, 27, 22, 30]
        fired = []
        for t in seq:
            self.hub.states[sensor["id"]] = {"temperature": t}
            fired.append(len(self.hub.check_rules()))
        self.assertEqual(fired, [0, 1, 0, 0, 1])


class TestServer(HubTestBase):
    def setUp(self):
        super().setUp()
        self.server = make_server(self.hub, "127.0.0.1", 0)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        super().tearDown()

    def call(self, method, path, body=None, token=True):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + self.store.token
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_auth_required(self):
        self.assertEqual(self.call("GET", "/api/devices", token=False)[0], 401)
        self.assertEqual(self.call("GET", "/api/devices")[0], 200)

    def test_dashboard_is_served(self):
        with urllib.request.urlopen(self.base + "/") as r:
            self.assertIn(b"Maison", r.read())
        with urllib.request.urlopen(self.base + "/app.js") as r:
            self.assertIn("javascript", r.headers["Content-Type"])
        with self.assertRaises(urllib.error.HTTPError):
            urllib.request.urlopen(self.base + "/../store.py")

    def test_full_flow(self):
        status, dev = self.call("POST", "/api/devices", {"type": "wled", "name": "Ruban",
                                                          "config": {"host": self.fakes["wled"].host}})
        self.assertEqual(status, 200)
        status, state = self.call("POST", f"/api/devices/{dev['id']}/command", {"action": "on"})
        self.assertEqual((status, state["on"]), (200, True))
        status, scene = self.call("POST", "/api/scenes", {"name": "Off", "actions": [
            {"device_id": dev["id"], "action": "off"}]})
        self.assertEqual(status, 200)
        self.assertTrue(self.call("POST", f"/api/scenes/{scene['id']}/run")[1][0]["ok"])
        self.assertFalse(self.fakes["wled"].on)
        status, rule = self.call("POST", "/api/rules", {"name": "Nuit", "scene_id": scene["id"],
                                                         "trigger": {"type": "time", "at": "23:00"}})
        self.assertEqual((status, rule["trigger"]["days"]), (200, list(range(7))))
        self.assertEqual(self.call("PUT", f"/api/rules/{rule['id']}", {"enabled": False})[1]["enabled"], False)
        self.assertEqual(len(self.call("GET", "/api/drivers")[1]), 10)
        self.assertEqual(self.call("DELETE", f"/api/devices/{dev['id']}")[1], {"deleted": True})

    def test_login_with_pairing_code(self):
        pairing = self.server.RequestHandlerClass.pairing
        login = lambda code: self.call("POST", "/api/login", {"code": code}, token=False)
        code = pairing.code
        self.assertEqual(login("123"), (403, {"error": "code incorrect"}))
        status, data = login(code)
        self.assertEqual((status, data["token"]), (200, self.store.token))
        self.assertNotEqual(pairing.code, code)          # le code ne sert qu'une fois
        self.assertEqual(login(code)[0], 403)
        self.assertEqual(login(self.store.token)[0], 200)  # le jeton complet marche aussi
        self.assertEqual(self.call("GET", "/api/pairing-code")[1], {"code": pairing.code})
        self.assertEqual(self.call("GET", "/api/pairing-code", token=False)[0], 401)

    def test_login_locks_after_too_many_attempts(self):
        pairing = self.server.RequestHandlerClass.pairing
        for _ in range(pairing.MAX_FAILS - 1):
            self.call("POST", "/api/login", {"code": "x"}, token=False)
        self.assertEqual(self.call("POST", "/api/login", {"code": "x"}, token=False)[0], 403)
        # bloqué, même avec le bon code (le jeton complet reste accepté)
        self.assertEqual(self.call("POST", "/api/login", {"code": pairing.code}, token=False)[0], 429)
        self.assertEqual(self.call("POST", "/api/login", {"code": self.store.token}, token=False)[0], 200)

    def test_group_command_by_room(self):
        mk = lambda kind, dtype, room: self.call("POST", "/api/devices", {
            "type": dtype, "name": kind, "room": room, "config": {"host": self.fakes[kind].host}})[1]
        mk("wled", "wled", "Salon")
        mk("shelly1", "shelly", "Bureau")
        res = self.call("POST", "/api/group", {"action": "on", "room": "Salon"})[1]
        self.assertEqual(len(res), 1)
        self.assertTrue(self.fakes["wled"].on)
        self.assertFalse(self.fakes["shelly1"].on)
        self.assertEqual(len(self.call("POST", "/api/group", {"action": "on"})[1]), 2)
        self.assertTrue(self.fakes["shelly1"].on)
        self.call("POST", "/api/group", {"action": "off"})
        self.assertFalse(self.fakes["wled"].on or self.fakes["shelly1"].on)
        self.assertEqual(self.call("POST", "/api/group", {"action": "wake"})[0], 400)

    def test_client_disconnect_is_silent(self):
        import contextlib
        import io
        import socket
        import struct
        import time
        port = self.server.server_address[1]
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            for path in ("/api/devices", "/app.js"):
                for _ in range(10):
                    s = socket.create_connection(("127.0.0.1", port))
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
                    s.sendall(f"GET {path} HTTP/1.1\r\nHost: x\r\nAuthorization: Bearer {self.store.token}\r\n\r\n".encode())
                    s.close()
            time.sleep(1)
        self.assertNotIn("Traceback", err.getvalue())
        self.assertEqual(self.call("GET", "/api/devices")[0], 200)  # le serveur répond toujours

    def test_errors_are_reported(self):
        self.assertEqual(self.call("POST", "/api/devices", {"type": "wled", "name": ""})[0], 400)
        self.assertEqual(self.call("POST", "/api/devices/nope/command", {"action": "on"})[0], 404)
        d = self.call("POST", "/api/devices", {"type": "wled", "name": "A", "config": {"host": "127.0.0.1:1"}})[1]
        self.assertEqual(self.call("POST", f"/api/devices/{d['id']}/command", {"action": "on"})[0], 502)


class TestTuya(unittest.TestCase):
    def setUp(self):
        self.cloud = FakeTuyaCloud()
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(os.path.join(self.tmp.name, "maison.json"))
        self.hub = Hub(self.store)
        TuyaCloud._clients.clear()

    def tearDown(self):
        self.cloud.close()
        self.tmp.cleanup()

    def import_all(self):
        return self.hub.import_tuya(self.cloud.url, FakeTuyaCloud.ACCESS_ID, FakeTuyaCloud.SECRET)

    def test_wrong_secret_is_explained(self):
        with self.assertRaisesRegex(DeviceError, "Access Secret"):
            self.hub.import_tuya(self.cloud.url, FakeTuyaCloud.ACCESS_ID, "mauvais")

    def test_import_and_control_bulb(self):
        res = self.import_all()
        self.assertEqual(res["found"], 2)  # le capteur de porte n'est pas (encore) pilotable
        names = {d["name"]: d for d in res["added"]}
        bulb, plug = names["Ampoule salon"], names["Prise chambre"]
        self.assertEqual(bulb["capabilities"], ["switch", "brightness", "color"])
        self.assertEqual(plug["capabilities"], ["switch"])
        self.assertEqual(bulb["config"]["access_secret"], "••••••")
        self.assertEqual(self.import_all()["added"], [])  # pas de doublon au 2e import

        self.assertTrue(self.hub.command(bulb["id"], "on")["on"])
        self.assertTrue(self.cloud.devices["bf_salon"]["status"]["switch_led"])
        st = self.hub.command(bulb["id"], "brightness", {"value": 100})
        self.assertEqual((st["brightness"], self.cloud.devices["bf_salon"]["status"]["bright_value_v2"]), (100, 1000))
        st = self.hub.command(bulb["id"], "color", {"value": "#00ff00"})
        self.assertEqual(st["color"], "#00ff00")
        self.assertEqual(json.loads(self.cloud.devices["bf_salon"]["status"]["colour_data_v2"]),
                         {"h": 120, "s": 1000, "v": 1000})
        st = self.hub.command(bulb["id"], "brightness", {"value": 50})  # en mode couleur : garde la couleur
        self.assertEqual((st["brightness"], st["color"]), (50, "#00ff00"))
        self.assertFalse(self.hub.command(plug["id"], "toggle")["on"])
        self.assertEqual(self.hub.refresh(plug["id"])["on"], False)
        self.assertEqual(self.cloud.token_requests, 1)  # le jeton est réutilisé

    def test_polling_is_throttled(self):
        bulb = self.import_all()["added"][0]
        self.hub.refresh_all()
        before = len(self.cloud.commands), self.hub.states[bulb["id"]]["updated"]
        self.hub.refresh_all()  # trop tôt : pas de nouvel appel au cloud
        self.assertEqual(self.hub.states[bulb["id"]]["updated"], before[1])
        self.hub.refresh_all(force=True)
        self.assertGreater(self.hub.states[bulb["id"]]["updated"], before[1])


class TestSamsungTv(unittest.TestCase):
    def setUp(self):
        self.tv = FakeSamsungTv()
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(os.path.join(self.tmp.name, "maison.json"))
        self.hub = Hub(self.store)

    def tearDown(self):
        self.tv.close()
        self.tmp.cleanup()

    def test_probe(self):
        dtype, info = discovery.identify(self.tv.host)
        self.assertEqual(dtype, "samsung_tv")
        self.assertEqual(info["config"]["mac"], "a0:b1:c2:d3:e4:f5")
        self.assertIsNone(discovery.identify(self.tv.host, open_ports=[22])[0])

    def test_terminal_assistant(self):
        from maison.tv_setup import connect
        lines = []
        dev = connect(self.tv.host, store=self.store, hub=self.hub, log=lines.append)
        self.assertEqual(dev["room"], "Salon")
        self.assertEqual(self.store.list("devices")[0]["config"]["token"], "7654321")
        self.assertEqual(self.tv.keys, ["KEY_VOLUP", "KEY_VOLDOWN"])
        connect(self.tv.host, store=self.store, hub=self.hub, log=lines.append)
        self.assertEqual(len(self.store.list("devices")), 1)
        self.tv.refuse = True
        self.assertIsNone(connect(self.tv.host, store=self.store, hub=self.hub, log=lines.append))
        self.assertIn("Gestionnaire de périphériques externes", "\n".join(lines))
        self.assertIsNone(connect("pas-une-ip", log=lines.append))

    def test_remote_token_and_power(self):
        tv = self.hub.add_device({"type": "samsung_tv", "name": "Télé", "config": {"host": self.tv.host}})
        self.assertEqual(tv["capabilities"], ["switch", "remote", "apps"])
        self.hub.command(tv["id"], "key", {"name": "vol_up"})
        # le jeton donné par la télé est enregistré, jamais renvoyé à l'interface, puis réutilisé
        self.assertEqual(self.store.get("devices", tv["id"])["config"]["token"], "7654321")
        self.assertNotIn("token", self.hub.devices()[0]["config"])
        self.hub.command(tv["id"], "app", {"id": "netflix"})
        self.assertEqual(self.tv.tokens_seen, [None, "7654321"])
        self.assertEqual(self.tv.apps, ["3201907018807"])
        self.assertEqual(self.tv.keys, ["KEY_VOLUP"])
        self.assertFalse(self.hub.command(tv["id"], "off")["on"])
        self.assertEqual(self.tv.power, "standby")
        self.assertFalse(self.hub.refresh(tv["id"])["on"])
        self.hub.command(tv["id"], "off")  # déjà en veille : ne doit PAS la rallumer
        self.assertEqual(self.tv.power, "standby")
        self.hub.command(tv["id"], "on")
        self.assertEqual(self.tv.power, "on")
        with self.assertRaises(DeviceError):
            self.hub.command(tv["id"], "key", {"name": "inconnue"})

    def test_refused_and_unreachable(self):
        self.tv.refuse = True
        d = driver_for({"type": "samsung_tv", "config": {"host": self.tv.host}})
        with self.assertRaisesRegex(DeviceError, "Gestionnaire"):
            d.command("key", {"name": "mute"})
        off = SamsungTvDriver({"config": {"host": "127.0.0.1:1"}})
        self.assertEqual(off.state(), {"online": False, "on": False})
        with self.assertRaisesRegex(DeviceError, "MAC"):
            off.command("on")



class TestAddAllFromScan(unittest.TestCase):
    def setUp(self):
        self.tv = FakeSamsungTv()
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(os.path.join(self.tmp.name, "maison.json"))
        self.hub = Hub(self.store)

    def tearDown(self):
        self.tv.close()
        self.tmp.cleanup()

    def scan_result(self):
        _, info = discovery.identify(self.tv.host)
        return [
            {"ip": self.tv.host, "type": "samsung_tv", "name": info["name"], "config": info["config"],
             "hints": ["TV Samsung"], "open_ports": [8001], "hostname": ""},
            {"ip": "127.0.0.1", "type": None, "config": None, "hints": ["iPhone / iPad"],
             "open_ports": [62078], "hostname": "iPhone-de-Arthur.home"},
            {"ip": "127.0.0.2", "type": None, "config": None, "hints": [], "open_ports": [], "hostname": ""},
            {"ip": "127.0.0.3", "type": "hue", "config": {"host": "127.0.0.3"}, "needs_pairing": True,
             "hints": [], "open_ports": [80], "hostname": ""},
            {"ip": "127.0.0.4", "this_machine": True, "type": None, "hints": [], "open_ports": [8080], "hostname": ""},
        ]

    def test_everything_is_added_once(self):
        items = self.scan_result()
        res = self.hub.add_scanned(items)
        by_name = {d["name"]: d for d in res["added"]}
        self.assertEqual(set(by_name), {"Samsung 7 Series", "iPhone-de-Arthur", "Appareil 127.0.0.2"})
        self.assertEqual(by_name["Samsung 7 Series"]["type"], "samsung_tv")
        phone = by_name["iPhone-de-Arthur"]
        self.assertEqual((phone["type"], phone["room"], phone["config"]["check_port"]), ("network", "Réseau", 62078))
        self.assertEqual(len(res["skipped"]), 1)  # le pont Hue demande un appairage
        self.assertTrue(all(i.get("known_device") for i in items[:3]))
        self.assertEqual(self.hub.add_scanned(self.scan_result())["added"], [])  # pas de doublon
        self.assertEqual(self.hub.refresh(phone["id"])["online"], False)


if __name__ == "__main__":
    unittest.main()
