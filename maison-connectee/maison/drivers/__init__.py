"""Registre des pilotes. Pour ajouter une marque : créer une sous-classe de
Driver et l'ajouter à DRIVERS."""
from ..net import DeviceError
from .base import Driver
from .http_generic import HttpDriver
from .hue import HueDriver
from .mqtt import MqttDriver
from .samsung_tv import SamsungTvDriver
from .shelly import ShellyDriver
from .tasmota import TasmotaDriver
from .tuya import TuyaDriver
from .wled import WledDriver
from .wol import NetworkDeviceDriver, WakeOnLanDriver

DRIVERS = {d.type: d for d in (ShellyDriver, TasmotaDriver, WledDriver, HueDriver, TuyaDriver,
                               SamsungTvDriver, MqttDriver, WakeOnLanDriver, HttpDriver,
                               NetworkDeviceDriver)}

# Ordre des tentatives d'identification lors d'un scan (du plus spécifique au plus général).
PROBE_ORDER = [SamsungTvDriver, ShellyDriver, WledDriver, HueDriver, TasmotaDriver]


def driver_for(device):
    cls = DRIVERS.get(device.get("type"))
    if cls is None:
        raise DeviceError(f"type d'appareil inconnu : {device.get('type')}")
    return cls(device)


def describe():
    return [{"type": d.type, "label": d.label, "description": d.description, "fields": d.fields}
            for d in DRIVERS.values()]


__all__ = ["DRIVERS", "PROBE_ORDER", "Driver", "DeviceError", "driver_for", "describe"]
