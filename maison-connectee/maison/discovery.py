"""Découverte des appareils du réseau local.

1. Balayage des ports courants sur toutes les adresses du sous-réseau.
2. Annonces SSDP/UPnP (télés, box, enceintes, pont Hue, imprimantes…).
3. Table ARP du système pour les adresses MAC.
4. Identification fine des appareils pilotables (Shelly, Tasmota, WLED, Hue).
"""
import ipaddress
import re
import socket
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

from .drivers import PROBE_ORDER
from .net import port_open

# port -> indice sur la nature de l'appareil
PORT_HINTS = {
    80: None, 443: None, 8080: None,
    22: "Linux / SSH", 445: "Partage Windows / NAS", 548: "Mac (AFP)",
    3389: "PC Windows (bureau à distance)", 5000: "NAS Synology",
    554: "Caméra IP (RTSP)", 8009: "Chromecast / Google TV", 8008: "Chromecast / Google TV",
    1400: "Enceinte Sonos", 7000: "Apple TV / AirPlay", 62078: "iPhone / iPad",
    9100: "Imprimante", 631: "Imprimante (IPP)", 8123: "Home Assistant",
    1883: "Serveur MQTT", 8443: None, 9123: "Freebox", 55443: "Ampoule Yeelight",
    6668: "Appareil Smart Life / Tuya", 8001: "TV Samsung", 8002: "TV Samsung", 4343: "Freebox", 8060: "Roku",
}
SCAN_PORTS = list(PORT_HINTS)


def local_ipv4():
    """Adresse IPv4 de la machine sur le réseau local (aucun paquet n'est envoyé)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def default_subnet():
    return str(ipaddress.ip_network(local_ipv4() + "/24", strict=False))


def read_arp_table():
    """{ip: mac} depuis /proc/net/arp (Linux) ou la commande arp -a."""
    table = {}
    try:
        with open("/proc/net/arp") as f:
            next(f)
            for line in f:
                parts = line.split()
                if len(parts) >= 4 and parts[3] != "00:00:00:00:00:00":
                    table[parts[0]] = parts[3].lower()
        return table
    except OSError:
        pass
    try:
        out = subprocess.run(["arp", "-a"], capture_output=True, text=True, timeout=5).stdout
    except Exception:  # pas de commande arp (iPad, conteneur…) : on s'en passe
        return table
    for m in re.finditer(r"\(?(\d+\.\d+\.\d+\.\d+)\)?\s+(?:at\s+)?([0-9a-fA-F]{1,2}(?:[:-][0-9a-fA-F]{1,2}){5})", out):
        mac = ":".join(p.zfill(2) for p in re.split("[:-]", m.group(2))).lower()
        table[m.group(1)] = mac
    return table


def ssdp_search(timeout=2.5):
    """Envoie une requête SSDP M-SEARCH ; renvoie {ip: {server, location, st}}."""
    msg = ("M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\n"
           'MAN: "ssdp:discover"\r\nMX: 2\r\nST: ssdp:all\r\n\r\n').encode()
    found = {}
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP) as s:
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
        s.settimeout(0.5)
        try:
            s.sendto(msg, ("239.255.255.250", 1900))
        except OSError:
            return found
        end = time.time() + timeout
        while time.time() < end:
            try:
                data, (ip, _) = s.recvfrom(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            headers = {}
            for line in data.decode("utf-8", "replace").split("\r\n")[1:]:
                if ":" in line:
                    k, v = line.split(":", 1)
                    headers[k.strip().lower()] = v.strip()
            entry = found.setdefault(ip, {"server": "", "location": "", "st": []})
            entry["server"] = entry["server"] or headers.get("server", "")
            entry["location"] = entry["location"] or headers.get("location", "")
            if headers.get("st"):
                entry["st"].append(headers["st"])
    return found


def ssdp_hint(info):
    text = (info.get("server", "") + " " + " ".join(info.get("st", []))).lower()
    for needle, label in (("ipbridge", "Pont Philips Hue"), ("sonos", "Enceinte Sonos"),
                          ("roku", "Roku"), ("samsung", "TV Samsung"), ("webos", "TV LG"),
                          ("bravia", "TV Sony"), ("dial", "TV / box (DIAL)"),
                          ("mediarenderer", "Lecteur multimédia"), ("internetgatewaydevice", "Box Internet"),
                          ("printer", "Imprimante"), ("freebox", "Freebox"), ("livebox", "Livebox"),
                          ("synology", "NAS Synology"), ("wemo", "Prise Belkin Wemo")):
        if needle in text:
            return label
    return "Appareil UPnP" if text.strip() else None


def _scan_host(ip, ports, timeout):
    return ip, [p for p in ports if port_open(ip, p, timeout)]


def _reverse_dns(ip):
    try:
        return socket.gethostbyaddr(ip)[0]
    except OSError:
        return ""


def identify(ip, timeout=1.5, open_ports=None):
    """Essaie chaque pilote ; renvoie (type, infos) pour le premier qui reconnaît l'hôte."""
    for cls in PROBE_ORDER:
        if open_ports is not None and not set(cls.probe_ports) & set(open_ports):
            continue
        try:
            info = cls.probe(ip, timeout=timeout)
        except Exception:  # un appareil exotique ne doit jamais faire échouer le scan
            info = None
        if info:
            return cls.type, info
    return None, None


def scan(subnet=None, ports=None, timeout=0.4, workers=128, use_ssdp=True, progress=None):
    """Scanne le sous-réseau et renvoie la liste des appareils trouvés."""
    net = ipaddress.ip_network(subnet or default_subnet(), strict=False)
    if net.num_addresses > 4096:
        raise ValueError("sous-réseau trop grand (maximum /20)")
    ports = ports or SCAN_PORTS
    hosts = [str(h) for h in net.hosts()] or [str(net.network_address)]
    me = local_ipv4()

    ssdp = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        ssdp_future = pool.submit(ssdp_search) if use_ssdp else None
        results = {}
        for n, (ip, open_ports) in enumerate(pool.map(lambda h: _scan_host(h, ports, timeout), hosts), 1):
            if open_ports:
                results[ip] = open_ports
            if progress and n % 16 == 0:
                progress(n, len(hosts))
        if ssdp_future:
            ssdp = {ip: v for ip, v in ssdp_future.result().items()
                    if ipaddress.ip_address(ip) in net}

    arp = read_arp_table()
    candidates = sorted(set(results) | set(ssdp) | {ip for ip in arp if ipaddress.ip_address(ip) in net},
                        key=ipaddress.ip_address)

    def build(ip):
        open_ports = results.get(ip, [])
        hints = [PORT_HINTS[p] for p in open_ports if PORT_HINTS.get(p)]
        if ip in ssdp and ssdp_hint(ssdp[ip]):
            hints.insert(0, ssdp_hint(ssdp[ip]))
        dtype, info = (None, None)
        if any(p in open_ports for p in (80, 8080, 8001, 8002)) or ip in ssdp:
            dtype, info = identify(ip, open_ports=open_ports if open_ports else [80])
        return {
            "ip": ip, "mac": arp.get(ip, ""), "hostname": _reverse_dns(ip),
            "open_ports": open_ports, "hints": list(dict.fromkeys(hints)),
            "ssdp": ssdp.get(ip), "this_machine": ip == me,
            "type": dtype, "name": (info or {}).get("name"), "model": (info or {}).get("model"),
            "config": (info or {}).get("config"),
            "needs_pairing": bool((info or {}).get("needs_pairing")),
        }

    with ThreadPoolExecutor(max_workers=32) as pool:
        return list(pool.map(build, candidates))
