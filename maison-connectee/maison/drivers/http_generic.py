"""Pilote HTTP générique : pour tout appareil ayant une URL d'allumage/extinction.

Exemples : ESPHome (API web), Home Assistant webhook, box domotique, relais
maison… L'état est lu (facultatif) en cherchant un mot dans la réponse.
"""
from ..net import http
from .base import Driver


class HttpDriver(Driver):
    type = "http"
    label = "HTTP générique"
    description = "N'importe quel appareil pilotable par une URL"
    fields = [
        {"name": "on_url", "label": "URL pour allumer"},
        {"name": "off_url", "label": "URL pour éteindre"},
        {"name": "method", "label": "Méthode HTTP (GET, POST…)", "default": "GET"},
        {"name": "body", "label": "Corps de requête (facultatif)"},
        {"name": "status_url", "label": "URL d'état (facultatif)"},
        {"name": "on_keyword", "label": "Mot présent dans l'état quand c'est allumé", "default": "on"},
        {"name": "user", "label": "Utilisateur (facultatif)"},
        {"name": "password", "label": "Mot de passe (facultatif)", "secret": True},
    ]

    probe_ports = ()

    def get_capabilities(self):
        caps = []
        if self.cfg.get("on_url") or self.cfg.get("off_url"):
            caps.append("switch")
        if self.cfg.get("buttons"):
            caps.append("buttons")
        return caps

    def _call(self, url):
        method = (self.cfg.get("method") or "GET").upper()
        return http(method, url, body=self.cfg.get("body") or None, raw=True,
                    auth=(self.cfg.get("user"), self.cfg.get("password")))

    def state(self):
        if not self.cfg.get("status_url"):
            return {"online": None}
        text = http("GET", self.cfg["status_url"], raw=True,
                    auth=(self.cfg.get("user"), self.cfg.get("password")))
        keyword = (self.cfg.get("on_keyword") or "on").lower()
        return {"online": True, "on": keyword in text.lower()}

    def command(self, action, params=None):
        params = params or {}
        if action == "on" and self.cfg.get("on_url"):
            self._call(self.cfg["on_url"])
        elif action == "off" and self.cfg.get("off_url"):
            self._call(self.cfg["off_url"])
        elif action == "toggle":
            return self.toggle_via_state()
        elif action == "press":
            buttons = self.cfg.get("buttons") or {}
            if params.get("name") not in buttons:
                self.unsupported(f"press {params.get('name')}")
            self._call(buttons[params["name"]])
        else:
            self.unsupported(action)
        return self.state()
