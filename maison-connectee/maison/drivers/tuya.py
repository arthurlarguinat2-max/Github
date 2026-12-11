"""Ampoules, prises et rubans Smart Life / Tuya (et marques blanches : Lidl Home,
Calex, Konyks, Avatto…), via l'API cloud officielle de Tuya.

Ces appareils chiffrent leurs échanges locaux avec une clé que seul le cloud Tuya
connaît : on passe donc par l'API « Tuya Cloud » (gratuite) avec un projet créé sur
https://platform.tuya.com, auquel on relie son compte Smart Life (voir le guide).
"""
import colorsys
import hashlib
import hmac
import json
import threading
import time

from ..net import DeviceError, http
from .base import Driver

REGIONS = {
    "eu": "https://openapi.tuyaeu.com",           # Europe centrale (choix par défaut en France)
    "weu": "https://openapi-weaz.tuyaeu.com",     # Europe de l'Ouest
    "us": "https://openapi.tuyaus.com",
    "cn": "https://openapi.tuyacn.com",
    "in": "https://openapi.tuyain.com",
}

ERRORS = {
    1004: "signature refusée : vérifie l'Access Secret",
    1010: "jeton expiré",
    1106: "accès refusé : le compte Smart Life est-il bien relié au projet ?",
    2009: "Access ID inconnu dans cette région : vérifie le centre de données",
    28841002: "l'abonnement gratuit « IoT Core » du projet a expiré : renouvelle-le sur platform.tuya.com",
    28841101: "l'API n'est pas activée pour ce projet : ajoute le service « IoT Core »",
}

SWITCH_CODES = ("switch_led", "switch_1", "switch", "led_switch")
BRIGHT_CODES = {"bright_value_v2": (10, 1000), "bright_value": (25, 255), "bright_value_1": (10, 1000)}
COLOUR_CODES = {"colour_data_v2": 1000, "colour_data": 255}


class TuyaCloud:
    """Client minimal de l'API Tuya OpenAPI (signature HMAC-SHA256), avec jeton mis en cache."""
    _clients = {}
    _lock = threading.Lock()

    def __init__(self, base_url, access_id, access_secret):
        self.base = base_url.rstrip("/")
        self.access_id = access_id
        self.secret = access_secret
        self.token = None
        self.token_expiry = 0.0
        self._token_lock = threading.Lock()

    @classmethod
    def get(cls, region, access_id, access_secret):
        base = REGIONS.get(region, region or REGIONS["eu"])
        key = (base, access_id, access_secret)
        with cls._lock:
            if key not in cls._clients:
                cls._clients[key] = cls(base, access_id, access_secret)
            return cls._clients[key]

    def _sign(self, method, path, body, token, t):
        content_hash = hashlib.sha256((body or "").encode()).hexdigest()
        string_to_sign = "\n".join([method, content_hash, "", path])
        payload = self.access_id + (token or "") + t + string_to_sign
        return hmac.new(self.secret.encode(), payload.encode(), hashlib.sha256).hexdigest().upper()

    def _request(self, method, path, query=None, body=None, token=None):
        if query:
            path = path + "?" + "&".join(f"{k}={v}" for k, v in sorted(query.items()))
        data = json.dumps(body, separators=(",", ":")) if body is not None else ""
        t = str(int(time.time() * 1000))
        headers = {"client_id": self.access_id, "t": t, "sign_method": "HMAC-SHA256", "nonce": "",
                   "sign": self._sign(method, path, data, token, t), "lang": "fr"}
        if token:
            headers["access_token"] = token
        if data:
            headers["Content-Type"] = "application/json"
        res = http(method, self.base + path, body=data or None, headers=headers, timeout=8)
        if not isinstance(res, dict):
            raise DeviceError("réponse Tuya inattendue")
        if not res.get("success"):
            code = res.get("code")
            raise DeviceError("Tuya : " + ERRORS.get(code, f"{res.get('msg', 'erreur')} (code {code})"))
        return res.get("result")

    def _ensure_token(self):
        with self._token_lock:
            if not self.token or time.time() > self.token_expiry - 60:
                result = self._request("GET", "/v1.0/token", {"grant_type": 1})
                self.token = result["access_token"]
                self.token_expiry = time.time() + int(result.get("expire_time", 7200))
            return self.token

    def call(self, method, path, query=None, body=None):
        try:
            return self._request(method, path, query, body, self._ensure_token())
        except DeviceError as e:
            if "jeton expiré" not in str(e):
                raise
            self.token = None  # jeton révoqué côté Tuya : on en redemande un
            return self._request(method, path, query, body, self._ensure_token())

    def list_devices(self):
        """Tous les appareils des comptes Smart Life reliés au projet."""
        devices, last = [], None
        for _ in range(20):  # 20 pages de 100 au maximum
            query = {"size": 100}
            if last:
                query["last_row_key"] = last
            page = self.call("GET", "/v1.0/iot-01/associated-users/devices", query) or {}
            devices += page.get("devices", [])
            last = page.get("last_row_key")
            if not page.get("has_more") or not last:
                break
        return devices

    def status(self, device_id):
        return {s["code"]: s["value"] for s in self.call("GET", f"/v1.0/devices/{device_id}/status") or []}

    def send(self, device_id, commands):
        return self.call("POST", f"/v1.0/devices/{device_id}/commands",
                         body={"commands": [{"code": c, "value": v} for c, v in commands]})


def detect_codes(status):
    """Déduit quelles fonctions l'appareil possède d'après les codes de son état."""
    cfg = {}
    for code in SWITCH_CODES:
        if code in status:
            cfg["switch_code"] = code
            break
    for code in BRIGHT_CODES:
        if code in status:
            cfg["bright_code"] = code
            break
    for code in COLOUR_CODES:
        if code in status:
            cfg["colour_code"] = code
            break
    return cfg


class TuyaDriver(Driver):
    type = "tuya"
    label = "Smart Life / Tuya"
    description = "Ampoules, prises et rubans Smart Life, Tuya, Lidl Home… (via le cloud Tuya)"
    fields = [
        {"name": "device_id", "label": "Identifiant de l'appareil (ID virtuel)", "required": True},
        {"name": "region", "label": "Centre de données (eu, weu, us, cn, in)", "default": "eu"},
        {"name": "access_id", "label": "Access ID du projet Tuya", "required": True},
        {"name": "access_secret", "label": "Access Secret du projet Tuya", "required": True, "secret": True},
    ]

    # Le forfait gratuit Tuya limite le nombre d'appels : on lit l'état toutes les 5 min
    # (et juste après chaque commande).
    poll_interval = 300
    probe_ports = ()

    def __init__(self, device, cloud=None):
        super().__init__(device)
        self._cloud = cloud

    @property
    def cloud(self):
        if self._cloud is None:
            self._cloud = TuyaCloud.get(self.cfg.get("region") or "eu", self.cfg["access_id"],
                                        self.cfg["access_secret"])
        return self._cloud

    def get_capabilities(self):
        caps = ["switch"]
        if self.cfg.get("bright_code"):
            caps.append("brightness")
        if self.cfg.get("colour_code"):
            caps.append("color")
        return caps

    def _remember_codes(self, status):
        codes = detect_codes(status)
        if any(self.cfg.get(k) != v for k, v in codes.items()):
            self.cfg.update(codes)
            self.config_changed = True  # le hub enregistrera les fonctions détectées

    @staticmethod
    def _colour(value):
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except ValueError:
                return None
        return value if isinstance(value, dict) else None

    def state(self):
        st = self.cloud.status(self.cfg["device_id"])
        self._remember_codes(st)
        out = {"online": True}
        sw = self.cfg.get("switch_code")
        if sw in st:
            out["on"] = bool(st[sw])
        bc = self.cfg.get("bright_code")
        if bc in st:
            lo, hi = BRIGHT_CODES[bc]
            out["brightness"] = max(1, round((int(st[bc]) - lo) * 100 / (hi - lo))) if hi > lo else 0
        cc = self.cfg.get("colour_code")
        colour = self._colour(st.get(cc)) if cc else None
        if colour and st.get("work_mode") == "colour":
            scale = COLOUR_CODES[cc]
            r, g, b = colorsys.hsv_to_rgb((colour.get("h", 0) % 360) / 360, colour.get("s", 0) / scale, 1.0)
            out["color"] = self.rgb_to_hex([r * 255, g * 255, b * 255])
            out["brightness"] = max(1, round(colour.get("v", 0) * 100 / scale))
        for code, key in (("cur_power", "power_w"), ("va_temperature", "temperature"),
                          ("va_humidity", "humidity"), ("battery_percentage", "battery")):
            if code in st:
                out[key] = st[code] / 10 if code == "cur_power" else st[code]
        return out

    def command(self, action, params=None):
        params = params or {}
        dev_id = self.cfg["device_id"]
        if not self.cfg.get("switch_code"):
            self.state()  # première utilisation : détecte les fonctions de l'appareil
        sw = self.cfg.get("switch_code") or "switch_led"
        if action in ("on", "off"):
            cmds = [(sw, action == "on")]
        elif action == "toggle":
            cmds = [(sw, not self.state().get("on"))]
        elif action == "brightness" and self.cfg.get("bright_code"):
            pct = max(1, min(100, int(float(params["value"]))))
            st = self.cloud.status(dev_id)
            cc = self.cfg.get("colour_code")
            colour = self._colour(st.get(cc)) if cc else None
            if colour and st.get("work_mode") == "colour":
                scale = COLOUR_CODES[cc]
                colour["v"] = max(1, round(pct * scale / 100))
                cmds = [(sw, True), (cc, colour)]
            else:
                lo, hi = BRIGHT_CODES[self.cfg["bright_code"]]
                cmds = [(sw, True), ("work_mode", "white"),
                        (self.cfg["bright_code"], round(lo + (hi - lo) * pct / 100))]
        elif action == "color" and self.cfg.get("colour_code"):
            cc = self.cfg["colour_code"]
            scale = COLOUR_CODES[cc]
            r, g, b = (c / 255 for c in self.hex_to_rgb(params["value"]))
            h, s, v = colorsys.rgb_to_hsv(r, g, b)
            cmds = [(sw, True), ("work_mode", "colour"),
                    (cc, {"h": round(h * 360), "s": round(s * scale), "v": max(round(scale / 10), round(v * scale))})]
        else:
            self.unsupported(action)
        self.cloud.send(dev_id, cmds)
        time.sleep(0.4)  # le cloud met un instant à refléter le nouvel état
        return self.state()


def import_devices(region, access_id, access_secret, cloud=None):
    """Liste les appareils du compte Smart Life relié et prépare leur configuration."""
    cloud = cloud or TuyaCloud.get(region, access_id, access_secret)
    out = []
    for d in cloud.list_devices():
        status = {s["code"]: s["value"] for s in d.get("status", []) if "code" in s}
        codes = detect_codes(status)
        if not codes.get("switch_code"):
            continue  # capteurs, télécommandes IR… pas encore gérés
        out.append({
            "name": d.get("name") or d.get("product_name") or "Appareil Tuya",
            "type": "tuya",
            "config": {"device_id": d["id"], "region": region, "access_id": access_id,
                       "access_secret": access_secret, **codes},
        })
    return out


__all__ = ["TuyaCloud", "TuyaDriver", "import_devices", "REGIONS"]
