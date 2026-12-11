"""Petits utilitaires réseau (HTTP JSON, test de port) sans dépendance externe."""
import base64
import json
import socket
import urllib.error
import urllib.request


class DeviceError(Exception):
    """Erreur de communication avec un appareil."""


def http(method, url, body=None, timeout=3.0, auth=None, headers=None, raw=False):
    """Requête HTTP ; renvoie le JSON décodé (ou le texte si raw / non JSON)."""
    data = None
    hdrs = dict(headers or {})
    if body is not None:
        if isinstance(body, (dict, list)):
            data = json.dumps(body).encode()
            hdrs.setdefault("Content-Type", "application/json")
        elif isinstance(body, str):
            data = body.encode()
        else:
            data = body
    if auth and auth[0]:
        token = base64.b64encode(f"{auth[0]}:{auth[1] or ''}".encode()).decode()
        hdrs["Authorization"] = "Basic " + token
    req = urllib.request.Request(url, data=data, method=method, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            text = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        raise DeviceError(f"HTTP {e.code} sur {url}") from e
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise DeviceError(f"injoignable : {url} ({getattr(e, 'reason', e)})") from e
    if raw:
        return text
    try:
        return json.loads(text) if text.strip() else {}
    except ValueError:
        return text


def get_json(url, **kw):
    return http("GET", url, **kw)


def port_open(host, port, timeout=0.5):
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except OSError:
        return False


def base_url(host):
    host = str(host).strip().rstrip("/")
    return host if host.startswith(("http://", "https://")) else "http://" + host
