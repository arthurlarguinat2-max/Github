"""Ordinateurs, NAS, consoles… : réveil par le réseau (Wake-on-LAN) et présence."""
import re
import socket

from ..net import DeviceError, port_open
from .base import Driver

COMMON_PORTS = [22, 80, 443, 445, 3389, 5000, 8080, 548, 62078]


def send_magic_packet(mac, broadcast="255.255.255.255", port=9):
    digits = re.sub(r"[^0-9a-fA-F]", "", str(mac))
    if len(digits) != 12:
        raise DeviceError(f"adresse MAC invalide : {mac}")
    packet = b"\xff" * 6 + bytes.fromhex(digits) * 16
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            s.sendto(packet, (broadcast, int(port)))
    except OSError as e:
        raise DeviceError(f"envoi du paquet de réveil impossible ({e}). Sur iPad/iPhone, iOS peut "
                          "bloquer la diffusion réseau : essaie l'adresse de diffusion de ton réseau "
                          "(ex. 192.168.1.255)") from e
    return packet


class WakeOnLanDriver(Driver):
    type = "wol"
    label = "Ordinateur / Wake-on-LAN"
    description = "PC, NAS, console : allumage à distance et présence sur le réseau"
    fields = [
        {"name": "host", "label": "Adresse IP (pour savoir s'il est allumé)"},
        {"name": "mac", "label": "Adresse MAC", "required": True},
        {"name": "broadcast", "label": "Adresse de diffusion", "default": "255.255.255.255"},
        {"name": "check_port", "label": "Port testé pour la présence (auto si vide)"},
    ]
    capabilities = ["wake", "presence"]

    def state(self):
        host = self.cfg.get("host")
        if not host:
            return {"online": None}
        ports = [self.cfg["check_port"]] if self.cfg.get("check_port") else COMMON_PORTS
        return {"online": any(port_open(host, p, timeout=0.4) for p in ports)}

    def command(self, action, params=None):
        if action not in ("wake", "on"):
            self.unsupported(action)
        send_magic_packet(self.cfg["mac"], self.cfg.get("broadcast") or "255.255.255.255")
        return {"sent": True}


class NetworkDeviceDriver(Driver):
    """Tout appareil vu sur le réseau sans pilote dédié (téléphone, box, imprimante…) :
    on affiche s'il est connecté ou non."""
    type = "network"
    label = "Appareil réseau"
    description = "Téléphone, box, imprimante… : présence sur le Wi-Fi (connecté ou non)"
    fields = [
        {"name": "host", "label": "Adresse IP", "required": True},
        {"name": "check_port", "label": "Port testé (auto si vide)"},
    ]
    capabilities = ["presence"]
    probe_ports = ()

    def state(self):
        ports = [self.cfg["check_port"]] if self.cfg.get("check_port") else COMMON_PORTS
        return {"online": any(port_open(self.cfg["host"], p, timeout=0.4) for p in ports)}

    def command(self, action, params=None):
        self.unsupported(action)
