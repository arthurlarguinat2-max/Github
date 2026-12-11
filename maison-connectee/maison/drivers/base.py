"""Interface commune à tous les pilotes d'appareils.

Vocabulaire d'actions partagé (l'interface et les automatisations ne
connaissent que lui) :
    on / off / toggle          allumer, éteindre, inverser
    brightness {value: 0-100}  luminosité
    color {value: "#rrggbb"}   couleur
    wake                       réveil réseau (Wake-on-LAN)
    press {name: ...}          bouton personnalisé (pilote HTTP générique)

État renvoyé par state() : un dict, par ex. {"online": True, "on": True, "brightness": 40}.
"""
from ..net import DeviceError


class Driver:
    type = ""
    label = ""
    description = ""
    # Champs de configuration proposés dans le formulaire d'ajout.
    fields = [{"name": "host", "label": "Adresse IP", "required": True}]
    capabilities = []
    probe_ports = (80, 8080)   # le scan n'essaie ce pilote que si l'un de ces ports répond
    poll_interval = 0          # secondes minimum entre deux lectures d'état (0 = à chaque tour)
    config_changed = False     # mis à True si le pilote apprend quelque chose à enregistrer

    def __init__(self, device):
        self.device = device
        self.cfg = device.get("config", {})

    # -- à implémenter -----------------------------------------------------
    def state(self):
        raise NotImplementedError

    def command(self, action, params=None):
        raise NotImplementedError

    @classmethod
    def probe(cls, host, timeout=1.5):
        """Renvoie {"name": ..., "config": {...}} si l'hôte est reconnu, sinon None."""
        return None

    # -- aides ---------------------------------------------------------------
    def get_capabilities(self):
        return list(self.capabilities)

    def toggle_via_state(self):
        current = self.state().get("on")
        return self.command("off" if current else "on")

    def unsupported(self, action):
        raise DeviceError(f"action « {action} » non prise en charge par {self.label}")

    @staticmethod
    def pct_to(value, maximum):
        value = max(0, min(100, int(float(value))))
        return round(value * maximum / 100)

    @staticmethod
    def to_pct(value, maximum):
        return round(int(value) * 100 / maximum) if maximum else 0

    @staticmethod
    def hex_to_rgb(value):
        value = str(value).lstrip("#")
        if len(value) != 6:
            raise DeviceError("couleur attendue au format #rrggbb")
        return [int(value[i:i + 2], 16) for i in (0, 2, 4)]

    @staticmethod
    def rgb_to_hex(rgb):
        return "#" + "".join(f"{max(0, min(255, int(c))):02x}" for c in rgb[:3])
