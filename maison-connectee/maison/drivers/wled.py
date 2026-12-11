"""Rubans et lampes LED sous WLED, API JSON locale."""
from ..net import DeviceError, base_url, get_json, http
from .base import Driver


class WledDriver(Driver):
    type = "wled"
    label = "WLED"
    description = "Rubans LED et lampes pilotés par un ESP sous WLED"
    capabilities = ["switch", "brightness", "color"]

    @property
    def _url(self):
        return base_url(self.cfg["host"])

    def state(self):
        data = get_json(f"{self._url}/json/state")
        out = {"online": True, "on": bool(data.get("on")),
               "brightness": self.to_pct(data.get("bri", 0), 255)}
        seg = (data.get("seg") or [{}])[0]
        col = (seg.get("col") or [[]])[0]
        if len(col) >= 3:
            out["color"] = self.rgb_to_hex(col)
        return out

    def command(self, action, params=None):
        params = params or {}
        if action == "on":
            body = {"on": True}
        elif action == "off":
            body = {"on": False}
        elif action == "toggle":
            body = {"on": "t"}
        elif action == "brightness":
            body = {"on": True, "bri": max(1, self.pct_to(params["value"], 255))}
        elif action == "color":
            body = {"on": True, "seg": [{"col": [self.hex_to_rgb(params["value"])]}]}
        else:
            self.unsupported(action)
        http("POST", f"{self._url}/json/state", body=body)
        return self.state()

    @classmethod
    def probe(cls, host, timeout=1.5):
        try:
            info = get_json(f"{base_url(host)}/json/info", timeout=timeout)
        except DeviceError:
            return None
        if isinstance(info, dict) and (info.get("brand") == "WLED" or "leds" in info and "ver" in info):
            return {"name": info.get("name") or "WLED", "config": {"host": host}, "model": "WLED"}
        return None
