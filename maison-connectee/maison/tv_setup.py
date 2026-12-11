"""Assistant de connexion à la télé, entièrement dans le terminal (a-Shell compris).

    python3 -m maison tv                 cherche la télé sur le Wi-Fi et s'y connecte
    python3 -m maison tv 192.168.1.42    utilise cette adresse directement

Envoie Volume + puis Volume − (sans effet visible au final), enregistre la télé et
son autorisation dans le tableau de bord, et explique précisément ce qui bloque.
"""
import errno
import ipaddress
import socket

from . import discovery
from .drivers.samsung_tv import SamsungTvDriver
from .net import DeviceError, port_open

TV_PORTS = [8001, 8002]

HINT_NETWORK = """\
  • La télé est-elle ALLUMÉE (pas en veille) et sur le MÊME Wi-Fi que l'iPad ?
  • Coupe le VPN de l'iPad (Réglages → VPN) : il détourne le trafic du Wi-Fi.
  • Autorise a-Shell sur le réseau local : Réglages → Confidentialité et sécurité
    → Réseau local → a-Shell (activé). Sans ça, iOS bloque l'accès à la télé."""

HINT_TV_SETTINGS = """\
  • Sur la télé : Réglages → Général → Gestionnaire de périphériques externes
    → Gestionnaire de connexion → « Notification d'accès » : Utiliser la notification
    (et vérifie que « Maison » n'est pas dans la liste des appareils refusés)."""


def _explain(error):
    text = str(error)
    if isinstance(error, OSError) and error.errno in (errno.EHOSTUNREACH, errno.ENETUNREACH, errno.EPERM, 65):
        return "iOS bloque l'accès au réseau local.\n" + HINT_NETWORK
    if "injoignable" in text or "timed out" in text or "pas de réponse" in text:
        return "la télé ne répond pas.\n" + HINT_NETWORK
    if "refusée" in text or "autorise" in text.lower() or "Autoriser" in text:
        return text + "\n" + HINT_TV_SETTINGS
    return text


def find_tvs(subnet=None, log=print):
    subnet = subnet or discovery.default_subnet()
    me = discovery.local_ipv4()
    log(f"Adresse de cet iPad : {me}  —  recherche de la télé sur {subnet} (10 s environ)…")
    if me.startswith("127.") or me == "0.0.0.0":
        log("⚠️  Pas d'adresse Wi-Fi : l'iPad est-il connecté au Wi-Fi ?")
    found = discovery.scan(subnet, ports=TV_PORTS, use_ssdp=False)
    tvs = [d for d in found if d["type"] == "samsung_tv"]
    others = [d for d in found if d["type"] != "samsung_tv" and d["open_ports"]]
    for d in others:
        log(f"  {d['ip']} répond sur {d['open_ports']} mais n'est pas reconnu comme télé Samsung")
    return tvs


def connect(ip, store=None, hub=None, log=print, subnet=None):
    """Connecte la télé (IP connue ou recherchée). Renvoie le dict de l'appareil ou None."""
    if ip:
        try:
            ipaddress.ip_address(ip.split(":")[0])
        except ValueError:
            log(f"« {ip} » n'est pas une adresse IP (exemple : 192.168.1.42).")
            return None
        if not any(port_open(ip.split(":")[0], p, timeout=2) for p in TV_PORTS) and ":" not in ip:
            log(f"❌ Rien ne répond à l'adresse {ip} sur les ports de la télé (8001/8002) :")
            log(HINT_NETWORK)
            return None
        info = SamsungTvDriver.probe(ip, timeout=3)
        if not info:
            log(f"❌ {ip} répond, mais ne ressemble pas à une télé Samsung récente (2016 et après).")
            return None
        tvs = [{"ip": ip, "name": info["name"], "config": info["config"], "model": info.get("model")}]
    else:
        try:
            tvs = find_tvs(subnet, log)
        except OSError as e:
            log("❌ " + _explain(e))
            return None
        if not tvs:
            log("❌ Aucune télé Samsung trouvée.")
            log(HINT_NETWORK)
            log("  • Sinon, donne son adresse : sur la télé, Réglages → Général → Réseau →"
                " État du réseau → Paramètres IP, puis :  python3 -m maison tv 192.168.x.x")
            return None

    tv = tvs[0]
    log(f"✅ Télé trouvée : {tv['name']} ({tv.get('model') or 'Samsung'}) à l'adresse {tv['ip']}")
    driver = SamsungTvDriver({"config": dict(tv["config"])})
    log("👉 Regarde la télé : si elle demande d'autoriser « Maison », choisis AUTORISER (30 s)…")
    try:
        driver.send_keys("KEY_VOLUP", "KEY_VOLDOWN")
    except (DeviceError, OSError, socket.timeout) as e:
        log("❌ Connexion impossible : " + _explain(e))
        return None
    log("✅ Connectée ! La télé a reçu Volume + puis Volume −.")

    if store is None:
        return {"config": driver.cfg, "name": tv["name"]}
    existing = [d for d in store.list("devices")
                if d["type"] == "samsung_tv" and d["config"].get("host") == driver.cfg["host"]]
    if existing:
        store.update("devices", existing[0]["id"], {"config": {**existing[0]["config"], **driver.cfg}})
        log("La télé était déjà dans le tableau de bord : son autorisation est mise à jour.")
        return existing[0]
    device = hub.add_device({"type": "samsung_tv", "name": "Télé " + tv["name"].replace("Samsung", "").strip()
                             if tv["name"] else "Télé Samsung", "room": "Salon", "config": driver.cfg})
    log("La télé est ajoutée au tableau de bord (pièce « Salon »).")
    return device
