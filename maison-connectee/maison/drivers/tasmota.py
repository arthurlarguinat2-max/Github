"""Appareils sous firmware Tasmota (prises, ampoules, relais flashés), API HTTP /cm."""
import urllib.parse

from ..net import DeviceError, base_url, get_json
from .base import Driver


class TasmotaDriver(Driver):
    type = "tasmota"
    label = "Tasmota"
    description = "Prises, ampoules et relais avec le firmware libre Tasmota"
    fields = [
        {"name": "host", "label": "Adresse IP", "required": True},
        {"name": "relay", "label": "Numéro de relais (1 par défaut)", "default": 1},
        {"name": "user", "label": "Utilisateur web (si protégé)"},
        {"name": "password", "label": "Mot de passe web (si protégé)", "secret": True},
    ]

    def get_capabilities(self):
        caps = ["switch"]
        if self.cfg.get("dimmable"):
            caps.append("brightness")
        if self.cfg.get("color"):
            caps.append("color")
        return caps

    def _cmd(self, command, host=None, timeout=3.0):
        query = {"cmnd": command}
        if self.cfg.get("user"):
            query["user"] = self.cfg["user"]
            query["password"] = self.cfg.get("password", "")
        url = f"{base_url(host or self.cfg['host'])}/cm?{urllib.parse.urlencode(query)}"
        data = get_json(url, timeout=timeout)
        if not isinstance(data, dict):
            raise DeviceError("réponse Tasmota inattendue")
        if "WARNING" in data:
            raise DeviceError(f"Tasmota : {data['WARNING']}")
        return data

    @property
    def _power_key(self):
        relay = int(self.cfg.get("relay", 1) or 1)
        return "POWER" if relay == 1 else f"POWER{relay}"

    def _parse(self, data):
        out = {"online": True}
        key = self._power_key
        if key not in data and key == "POWER":
            key = "POWER1"
        if key in data:
            out["on"] = str(data[key]).upper() == "ON"
        if "Dimmer" in data:
            out["brightness"] = int(data["Dimmer"])
        if isinstance(data.get("Color"), str) and len(data["Color"]) >= 6 and "," not in data["Color"]:
            out["color"] = "#" + data["Color"][:6].lower()
        return out

    def state(self):
        data = self._cmd("State")
        return self._parse(data)

    def command(self, action, params=None):
        params = params or {}
        key = self._power_key
        if action in ("on", "off", "toggle"):
            self._cmd(f"{key} {action}")
        elif action == "brightness":
            self._cmd(f"Dimmer {max(0, min(100, int(float(params['value']))))}")
        elif action == "color":
            self._cmd(f"Color {str(params['value']).lstrip('#')}")
        else:
            self.unsupported(action)
        return self.state()

    @classmethod
    def probe(cls, host, timeout=1.5):
        try:
            data = cls({"config": {"host": host}})._cmd("Status 0", host=host, timeout=timeout)
        except (DeviceError, KeyError):
            return None
        status = data.get("Status")
        if not isinstance(status, dict):
            return None
        sts = data.get("StatusSTS", {})
        name = status.get("DeviceName") or (status.get("FriendlyName") or ["Tasmota"])[0]
        return {"name": name,
                "config": {"host": host, "relay": 1,
                           "dimmable": "Dimmer" in sts,
                           "color": "Color" in sts and "," not in str(sts.get("Color"))},
                "model": "Tasmota"}
