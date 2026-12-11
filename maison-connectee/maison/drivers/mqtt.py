"""Appareils MQTT : Zigbee2MQTT (capteurs, ampoules et prises Zigbee), ESPHome,
Tasmota en mode MQTT, etc. Nécessite le paquet facultatif « paho-mqtt ».

Mode Zigbee2MQTT : renseigner seulement le nom de l'appareil Zigbee ; les sujets
zigbee2mqtt/<nom> et zigbee2mqtt/<nom>/set sont utilisés automatiquement.
"""
import json
import threading
import time

from ..net import DeviceError
from .base import Driver

try:
    import paho.mqtt.client as paho
except ImportError:  # paquet facultatif
    paho = None


class _Broker:
    """Une connexion partagée par serveur MQTT, avec cache des derniers messages."""
    _all = {}
    _lock = threading.Lock()

    def __init__(self, host, port, user, password):
        if paho is None:
            raise DeviceError("MQTT indisponible : installe le paquet « paho-mqtt »")
        self.cache = {}
        self.topics = set()
        try:
            self.client = paho.Client(paho.CallbackAPIVersion.VERSION2)
        except AttributeError:  # paho-mqtt 1.x
            self.client = paho.Client()
        if user:
            self.client.username_pw_set(user, password or None)
        self.client.on_message = self._on_message
        self.client.on_connect = self._on_connect
        self.client.connect_async(host, int(port))
        self.client.loop_start()

    @classmethod
    def get(cls, host, port=1883, user=None, password=None):
        key = (host, int(port or 1883), user or "")
        with cls._lock:
            if key not in cls._all:
                cls._all[key] = cls(host, port or 1883, user, password)
            return cls._all[key]

    def _on_connect(self, client, *args):
        for topic in self.topics:
            client.subscribe(topic)

    def _on_message(self, client, userdata, msg):
        self.cache[msg.topic] = msg.payload.decode("utf-8", "replace")

    def subscribe(self, topic):
        if topic and topic not in self.topics:
            self.topics.add(topic)
            self.client.subscribe(topic)

    def publish(self, topic, payload):
        info = self.client.publish(topic, payload)
        if getattr(info, "rc", 0) not in (0, None):
            raise DeviceError("MQTT : publication impossible (serveur MQTT injoignable ?)")


class MqttDriver(Driver):
    type = "mqtt"
    label = "MQTT / Zigbee2MQTT"
    description = "Appareils Zigbee (via Zigbee2MQTT), ESPHome, tout appareil MQTT"
    fields = [
        {"name": "broker", "label": "Serveur MQTT (IP)", "required": True},
        {"name": "port", "label": "Port", "default": 1883},
        {"name": "user", "label": "Utilisateur MQTT"},
        {"name": "password", "label": "Mot de passe MQTT", "secret": True},
        {"name": "z2m_name", "label": "Nom Zigbee2MQTT (mode Zigbee)"},
        {"name": "state_topic", "label": "Sujet d'état (mode libre)"},
        {"name": "command_topic", "label": "Sujet de commande (mode libre)"},
        {"name": "payload_on", "label": "Message « allumé »", "default": "ON"},
        {"name": "payload_off", "label": "Message « éteint »", "default": "OFF"},
    ]

    def __init__(self, device, broker=None):
        super().__init__(device)
        self._broker = broker
        if self._broker is not None:
            self._broker.subscribe(self._state_topic)

    @property
    def broker(self):
        if self._broker is None:
            self._broker = _Broker.get(self.cfg["broker"], self.cfg.get("port") or 1883,
                                       self.cfg.get("user"), self.cfg.get("password"))
            self._broker.subscribe(self._state_topic)
        return self._broker

    @property
    def _z2m(self):
        return bool(self.cfg.get("z2m_name"))

    @property
    def _state_topic(self):
        return f"zigbee2mqtt/{self.cfg['z2m_name']}" if self._z2m else self.cfg.get("state_topic")

    @property
    def _command_topic(self):
        return f"zigbee2mqtt/{self.cfg['z2m_name']}/set" if self._z2m else self.cfg.get("command_topic")

    def get_capabilities(self):
        caps = ["switch"]
        if self._z2m:
            caps += ["brightness", "color", "sensor"] if self.cfg.get("light") else ["sensor"]
        return caps

    def state(self):
        raw = self.broker.cache.get(self._state_topic)
        if raw is None:
            return {"online": None}
        on_word = str(self.cfg.get("payload_on") or "ON").upper()
        try:
            data = json.loads(raw)
        except ValueError:
            data = raw
        if not isinstance(data, dict):
            return {"online": True, "on": str(data).strip().upper() == on_word}
        out = {"online": True}
        if "state" in data:
            out["on"] = str(data["state"]).upper() == on_word
        if "brightness" in data:
            out["brightness"] = self.to_pct(data["brightness"], 254)
        # Valeurs de capteurs Zigbee courantes
        for key in ("temperature", "humidity", "battery", "contact", "occupancy",
                    "illuminance_lux", "power", "energy", "water_leak", "smoke"):
            if key in data:
                out[key] = data[key]
        return out

    def command(self, action, params=None):
        params = params or {}
        topic = self._command_topic
        if not topic:
            raise DeviceError("aucun sujet de commande configuré")
        on, off = self.cfg.get("payload_on") or "ON", self.cfg.get("payload_off") or "OFF"
        if self._z2m:
            if action in ("on", "off", "toggle"):
                payload = {"state": {"on": "ON", "off": "OFF", "toggle": "TOGGLE"}[action]}
            elif action == "brightness":
                payload = {"state": "ON", "brightness": max(1, self.pct_to(params["value"], 254))}
            elif action == "color":
                payload = {"state": "ON", "color": {"hex": params["value"]}}
            else:
                self.unsupported(action)
            self.broker.publish(topic, json.dumps(payload))
        else:
            if action == "toggle":
                action = "off" if self.state().get("on") else "on"
            if action not in ("on", "off"):
                self.unsupported(action)
            self.broker.publish(topic, on if action == "on" else off)
        time.sleep(0.3)  # laisse le temps à l'appareil de publier son nouvel état
        return self.state()
