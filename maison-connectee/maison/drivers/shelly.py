"""Prises et relais Shelly (génération 1 et génération 2/3/Plus/Pro), API HTTP locale."""
from ..net import DeviceError, base_url, get_json
from .base import Driver


class ShellyDriver(Driver):
    type = "shelly"
    label = "Shelly"
    description = "Prises, relais et modules Shelly (Gen1, Gen2, Plus, Pro)"
    fields = [
        {"name": "host", "label": "Adresse IP", "required": True},
        {"name": "channel", "label": "Canal (0 par défaut)", "default": 0},
        {"name": "user", "label": "Utilisateur (si protégé)"},
        {"name": "password", "label": "Mot de passe (si protégé)", "secret": True},
    ]
    capabilities = ["switch"]

    @property
    def _url(self):
        return base_url(self.cfg["host"])

    @property
    def _auth(self):
        return (self.cfg.get("user"), self.cfg.get("password"))

    @property
    def _gen(self):
        return int(self.cfg.get("gen", 1))

    @property
    def _ch(self):
        return int(self.cfg.get("channel", 0) or 0)

    def state(self):
        if self._gen >= 2:
            data = get_json(f"{self._url}/rpc/Switch.GetStatus?id={self._ch}", auth=self._auth)
            out = {"online": True, "on": bool(data.get("output"))}
            if "apower" in data:
                out["power_w"] = data["apower"]
            return out
        data = get_json(f"{self._url}/relay/{self._ch}", auth=self._auth)
        return {"online": True, "on": bool(data.get("ison"))}

    def command(self, action, params=None):
        if action not in ("on", "off", "toggle"):
            self.unsupported(action)
        if self._gen >= 2:
            if action == "toggle":
                get_json(f"{self._url}/rpc/Switch.Toggle?id={self._ch}", auth=self._auth)
            else:
                on = "true" if action == "on" else "false"
                get_json(f"{self._url}/rpc/Switch.Set?id={self._ch}&on={on}", auth=self._auth)
        else:
            get_json(f"{self._url}/relay/{self._ch}?turn={action}", auth=self._auth)
        return self.state()

    @classmethod
    def probe(cls, host, timeout=1.5):
        try:
            info = get_json(f"{base_url(host)}/shelly", timeout=timeout)
        except DeviceError:
            return None
        if not isinstance(info, dict):
            return None
        if info.get("gen", 1) >= 2 and ("id" in info or "app" in info):
            return {"name": info.get("name") or info.get("id") or "Shelly",
                    "config": {"host": host, "gen": int(info["gen"]), "channel": 0},
                    "model": info.get("model") or info.get("app")}
        if "type" in info and "mac" in info:
            return {"name": f"Shelly {info['type']}",
                    "config": {"host": host, "gen": 1, "channel": 0},
                    "model": info["type"]}
        return None
