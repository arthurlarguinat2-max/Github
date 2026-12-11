"""Ampoules Philips Hue via le pont (bridge) Hue, API locale v1.

Appairage : appuyer sur le gros bouton du pont puis, dans les 30 secondes,
cliquer « Appairer » dans l'interface. Chaque ampoule devient un appareil.
"""
from ..net import DeviceError, base_url, get_json, http
from .base import Driver


def _gamma(c):
    return ((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92


def _ungamma(c):
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def rgb_to_xy(rgb):
    r, g, b = (_gamma(v / 255) for v in rgb)
    x = r * 0.664511 + g * 0.154324 + b * 0.162028
    y = r * 0.283881 + g * 0.668433 + b * 0.047685
    z = r * 0.000088 + g * 0.072310 + b * 0.986039
    total = x + y + z
    if total == 0:
        return [0.3227, 0.329]
    return [round(x / total, 4), round(y / total, 4)]


def xy_to_rgb(xy):
    x, y = xy
    if y == 0:
        return [255, 255, 255]
    Y = 1.0
    X = (Y / y) * x
    Z = (Y / y) * (1 - x - y)
    r = X * 1.656492 - Y * 0.354851 - Z * 0.255038
    g = -X * 0.707196 + Y * 1.655397 + Z * 0.036152
    b = X * 0.051713 - Y * 0.121364 + Z * 1.011530
    rgb = [max(0.0, _ungamma(max(0.0, c))) for c in (r, g, b)]
    peak = max(rgb) or 1.0
    return [round(c / peak * 255) for c in rgb]


class HueDriver(Driver):
    type = "hue"
    label = "Philips Hue"
    description = "Ampoules Hue (via le pont Hue, après appairage)"
    fields = [
        {"name": "host", "label": "Adresse IP du pont", "required": True},
        {"name": "username", "label": "Clé d'appairage (remplie automatiquement)"},
        {"name": "light_id", "label": "Numéro de l'ampoule"},
    ]

    def get_capabilities(self):
        caps = ["switch"]
        if self.cfg.get("dimmable", True):
            caps.append("brightness")
        if self.cfg.get("color"):
            caps.append("color")
        return caps

    @property
    def _light_url(self):
        if not self.cfg.get("username") or not self.cfg.get("light_id"):
            raise DeviceError("pont Hue non appairé : utilise le bouton « Appairer »")
        return f"{base_url(self.cfg['host'])}/api/{self.cfg['username']}/lights/{self.cfg['light_id']}"

    def state(self):
        data = get_json(self._light_url)
        if isinstance(data, list):
            raise DeviceError(f"Hue : {data[0].get('error', {}).get('description', 'erreur')}")
        st = data.get("state", {})
        out = {"online": bool(st.get("reachable", True)), "on": bool(st.get("on"))}
        if "bri" in st:
            out["brightness"] = self.to_pct(st["bri"], 254)
        if "xy" in st:
            out["color"] = self.rgb_to_hex(xy_to_rgb(st["xy"]))
        return out

    def command(self, action, params=None):
        params = params or {}
        if action == "on":
            body = {"on": True}
        elif action == "off":
            body = {"on": False}
        elif action == "toggle":
            body = {"on": not self.state().get("on")}
        elif action == "brightness":
            body = {"on": True, "bri": max(1, self.pct_to(params["value"], 254))}
        elif action == "color":
            body = {"on": True, "xy": rgb_to_xy(self.hex_to_rgb(params["value"]))}
        else:
            self.unsupported(action)
        http("PUT", self._light_url + "/state", body=body)
        return self.state()

    @classmethod
    def probe(cls, host, timeout=1.5):
        try:
            cfg = get_json(f"{base_url(host)}/api/config", timeout=timeout)
        except DeviceError:
            return None
        if isinstance(cfg, dict) and cfg.get("bridgeid") and "modelid" in cfg:
            return {"name": cfg.get("name") or "Pont Philips Hue",
                    "config": {"host": host}, "model": "Pont Hue", "needs_pairing": True}
        return None

    @staticmethod
    def pair(host):
        """Crée une clé sur le pont (bouton du pont pressé) et liste les ampoules."""
        res = http("POST", f"{base_url(host)}/api", body={"devicetype": "maison_connectee#serveur"})
        item = res[0] if isinstance(res, list) and res else {}
        if "error" in item:
            if item["error"].get("type") == 101:
                raise DeviceError("appuie d'abord sur le bouton du pont Hue, puis réessaie dans les 30 s")
            raise DeviceError(f"Hue : {item['error'].get('description')}")
        username = item.get("success", {}).get("username")
        if not username:
            raise DeviceError("réponse d'appairage Hue inattendue")
        return username, HueDriver.list_lights(host, username)

    @staticmethod
    def list_lights(host, username):
        lights = get_json(f"{base_url(host)}/api/{username}/lights")
        if not isinstance(lights, dict):
            raise DeviceError("impossible de lister les ampoules Hue")
        out = []
        for light_id, light in lights.items():
            st = light.get("state", {})
            out.append({
                "name": light.get("name", f"Hue {light_id}"), "type": "hue",
                "config": {"host": host, "username": username, "light_id": str(light_id),
                           "dimmable": "bri" in st, "color": "xy" in st},
            })
        return out
