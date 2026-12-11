"""Télés Samsung Smart TV (Tizen, 2016 et après) : télécommande réseau locale.

Première connexion : la télé affiche « Autoriser Maison ? » → choisir Autoriser.
Le jeton reçu est enregistré, la question ne revient plus.
Allumage : si la télé est en veille réseau, on envoie la touche Power ; si elle est
complètement éteinte, on la réveille par Wake-on-LAN (activer sur la télé :
Réglages → Général → Réseau → Réglages experts → « Allumer avec mobile »).
"""
import base64
import json
import time

from ..net import DeviceError, get_json
from ..ws import WebSocket
from .base import Driver
from .wol import send_magic_packet

KEYS = {
    "power": "KEY_POWER", "vol_up": "KEY_VOLUP", "vol_down": "KEY_VOLDOWN", "mute": "KEY_MUTE",
    "ch_up": "KEY_CHUP", "ch_down": "KEY_CHDOWN", "up": "KEY_UP", "down": "KEY_DOWN",
    "left": "KEY_LEFT", "right": "KEY_RIGHT", "enter": "KEY_ENTER", "back": "KEY_RETURN",
    "home": "KEY_HOME", "source": "KEY_SOURCE", "menu": "KEY_MENU", "info": "KEY_INFO",
    "play": "KEY_PLAY", "pause": "KEY_PAUSE", "stop": "KEY_STOP", "guide": "KEY_GUIDE",
    **{str(i): f"KEY_{i}" for i in range(10)},
}
APPS = {
    "netflix": ("Netflix", "3201907018807"),
    "youtube": ("YouTube", "111299001912"),
    "prime": ("Prime Video", "3201910019365"),
    "disney": ("Disney+", "3201901017640"),
    "spotify": ("Spotify", "3201606009684"),
}
CLIENT_NAME = base64.b64encode(b"Maison").decode()


def split_host(host):
    host = str(host).strip()
    if host.count(":") == 1:  # « IP:port » : port personnalisé, connexion non chiffrée
        ip, port = host.split(":")
        return ip, int(port), int(port), False
    return host, 8001, None, None


class SamsungTvDriver(Driver):
    type = "samsung_tv"
    label = "Télé Samsung"
    description = "Smart TV Samsung : allumer, éteindre, volume, chaînes, télécommande, applis"
    fields = [
        {"name": "host", "label": "Adresse IP de la télé", "required": True},
        {"name": "mac", "label": "Adresse MAC (pour l'allumer quand elle est éteinte)"},
    ]
    capabilities = ["switch", "remote", "apps"]
    probe_ports = (8001, 8002)

    def _endpoints(self):
        ip, http_port, ws_port, tls = split_host(self.cfg["host"])
        if ws_port is None:
            secure = self.cfg.get("token_auth", True)
            ws_port, tls = (8002, True) if secure else (8001, False)
        return ip, http_port, ws_port, tls

    def info(self, timeout=2.0):
        ip, http_port, _, _ = self._endpoints()
        data = get_json(f"http://{ip}:{http_port}/api/v2/", timeout=timeout)
        if not isinstance(data, dict):
            raise DeviceError("réponse inattendue de la télé")
        return data

    def state(self):
        try:
            dev = self.info().get("device", {})
        except DeviceError:
            return {"online": False, "on": False}
        power = dev.get("PowerState")
        if dev.get("wifiMac") and not self.cfg.get("mac"):
            self.cfg["mac"] = dev["wifiMac"]
            self.config_changed = True
        return {"online": True, "on": power in (None, "on")}

    # -- WebSocket -----------------------------------------------------------
    def _session(self):
        ip, _, ws_port, tls = self._endpoints()
        token = self.cfg.get("token")
        path = f"/api/v2/channels/samsung.remote.control?name={CLIENT_NAME}"
        if token:
            path += f"&token={token}"
        ws = WebSocket(ip, ws_port, path, tls=tls, timeout=5)
        # Sans jeton, la télé attend que quelqu'un touche « Autoriser » : on patiente 30 s.
        ws.settimeout(5 if token else 30)
        try:
            msg = json.loads(ws.recv())
        except (DeviceError, ValueError) as e:
            ws.close()
            raise DeviceError("la télé n'a pas répondu : accepte la demande « Maison » sur l'écran "
                              "de la télé, puis réessaie") from e
        event = msg.get("event")
        if event == "ms.channel.unauthorized":
            ws.close()
            raise DeviceError("connexion refusée par la télé : autorise « Maison » dans Réglages → "
                              "Général → Gestionnaire de périphériques externes")
        new_token = (msg.get("data") or {}).get("token")
        if new_token and new_token != token:
            self.cfg["token"] = str(new_token)
            self.config_changed = True
        return ws

    def send_keys(self, *keys):
        ws = self._session()
        try:
            for key in keys:
                ws.send(json.dumps({"method": "ms.remote.control", "params": {
                    "Cmd": "Click", "DataOfCmd": key, "Option": "false", "TypeOfRemote": "SendRemoteKey"}}))
                time.sleep(0.15)
        finally:
            ws.close()

    def launch_app(self, app_id):
        ws = self._session()
        try:
            ws.send(json.dumps({"method": "ms.channel.emit", "params": {
                "event": "ed.apps.launch", "to": "host",
                "data": {"appId": app_id, "action_type": "DEEP_LINK"}}}))
            time.sleep(0.2)
        finally:
            ws.close()

    # -- actions -------------------------------------------------------------
    def _wake(self):
        mac = self.cfg.get("mac")
        if not mac:
            raise DeviceError("télé éteinte et adresse MAC inconnue : allume-la une fois à la main, "
                              "elle sera détectée automatiquement")
        ip = split_host(self.cfg["host"])[0]
        errors = 0
        for target in ("255.255.255.255", ip):  # diffusion + envoi direct (si iOS bloque la diffusion)
            try:
                send_magic_packet(mac, target)
            except DeviceError:
                errors += 1
        if errors == 2:
            raise DeviceError("impossible d'envoyer le signal de réveil à la télé")

    def command(self, action, params=None):
        params = params or {}
        if action == "toggle":
            action = "off" if self.state().get("on") else "on"
        if action == "on":
            st = self.state()
            if st["online"] and not st["on"]:
                self.send_keys("KEY_POWER")   # veille réseau
            elif not st["online"]:
                self._wake()
            return {"online": True, "on": True}
        if action == "off":
            if self.state().get("on"):
                self.send_keys("KEY_POWER")
            return {"on": False}
        if action == "key":
            name = str(params.get("name", ""))
            key = KEYS.get(name) or (name if name.startswith("KEY_") else None)
            if not key:
                raise DeviceError(f"touche inconnue : {name}")
            self.send_keys(key)
            return {}
        if action == "app":
            app = str(params.get("id", ""))
            app_id = APPS[app][1] if app in APPS else app
            if not app_id.isdigit():
                raise DeviceError(f"application inconnue : {app}")
            self.launch_app(app_id)
            return {"on": True}
        self.unsupported(action)

    @classmethod
    def probe(cls, host, timeout=1.5):
        ip, http_port, _, _ = split_host(host)
        try:
            data = get_json(f"http://{ip}:{http_port}/api/v2/", timeout=timeout)
        except DeviceError:
            return None
        dev = data.get("device", {}) if isinstance(data, dict) else {}
        if "samsung" not in (str(data.get("type", "")) + str(dev.get("type", ""))).lower():
            return None
        cfg = {"host": host, "token_auth": str(dev.get("TokenAuthSupport", "true")).lower() == "true"}
        if dev.get("wifiMac"):
            cfg["mac"] = dev["wifiMac"]
        name = str(dev.get("name") or data.get("name") or "Télé Samsung").replace("[TV]", "").strip()
        return {"name": name or "Télé Samsung",
                "config": cfg, "model": dev.get("modelName") or "Samsung TV"}
