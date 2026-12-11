"""Serveur web : API REST + tableau de bord (bibliothèque standard uniquement)."""
import hmac
import json
import logging
import mimetypes
import os
import re
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import __version__
from .drivers import DeviceError, describe

log = logging.getLogger("maison")
STATIC = os.path.join(os.path.dirname(__file__), "static")


class Pairing:
    """Code à 6 chiffres pour connecter une tablette ou un téléphone sans taper le jeton.

    Le code change après chaque connexion réussie. Après 5 essais faux, la connexion
    par code est bloquée 5 minutes et un nouveau code est tiré (anti-devinette).
    """
    MAX_FAILS = 5
    LOCK_SECONDS = 300

    def __init__(self):
        self._lock = threading.Lock()
        self.fails = 0
        self.locked_until = 0.0
        self.renew()

    def renew(self):
        self.code = f"{secrets.randbelow(10 ** 6):06d}"
        log.info("Code de connexion pour un nouvel appareil : %s", self.code)
        return self.code

    def check(self, given):
        given = str(given or "").strip().replace(" ", "")
        with self._lock:
            if time.time() < self.locked_until:
                raise ApiError(429, "trop d'essais : réessaie dans quelques minutes")
            if hmac.compare_digest(given.encode(), self.code.encode()):
                self.fails = 0
                self.renew()
                return True
            self.fails += 1
            if self.fails >= self.MAX_FAILS:
                self.fails = 0
                self.locked_until = time.time() + self.LOCK_SECONDS
                self.renew()
            return False


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


ROUTES = []


def route(method, pattern):
    def deco(fn):
        ROUTES.append((method, re.compile("^" + pattern + "$"), fn))
        return fn
    return deco


# -- appareils -------------------------------------------------------------------
@route("GET", "/api/devices")
def list_devices(h, body):
    return h.hub.devices()


@route("POST", "/api/devices")
def add_device(h, body):
    return h.hub.add_device(body)


@route("PUT", "/api/devices/(?P<id>[\\w-]+)")
def update_device(h, body, id):
    return h.hub.update_device(id, body) or h.not_found()


@route("DELETE", "/api/devices/(?P<id>[\\w-]+)")
def delete_device(h, body, id):
    return {"deleted": h.hub.remove_device(id)}


@route("GET", "/api/devices/(?P<id>[\\w-]+)/state")
def device_state(h, body, id):
    return h.hub.refresh(id)


@route("POST", "/api/devices/(?P<id>[\\w-]+)/command")
def device_command(h, body, id):
    return h.hub.command(id, body.get("action"), body.get("params"))


@route("POST", "/api/group")
def group_command(h, body):
    return h.hub.group_command(body.get("action"), body.get("room") or None)


@route("POST", "/api/refresh")
def refresh_all(h, body):
    h.hub.refresh_all(force=True)
    return h.hub.devices()


# -- découverte --------------------------------------------------------------------
_scan_state = {"running": False, "error": None}


@route("POST", "/api/scan")
def start_scan(h, body):
    if _scan_state["running"]:
        raise ApiError(409, "un scan est déjà en cours")
    _scan_state.update(running=True, error=None)

    def work():
        try:
            h.hub.scan(body.get("subnet") or None, add_all=bool(body.get("add_all")))
        except Exception as e:  # remonté à l'interface
            _scan_state["error"] = str(e)
        finally:
            _scan_state["running"] = False

    threading.Thread(target=work, daemon=True).start()
    return {"running": True}


@route("POST", "/api/scan/add-all")
def scan_add_all(h, body):
    if not h.hub.last_scan:
        raise ApiError(400, "lance d'abord un scan")
    return h.hub.add_scanned(h.hub.last_scan["devices"])


@route("GET", "/api/scan")
def scan_result(h, body):
    return {**_scan_state, "result": h.hub.last_scan}


@route("POST", "/api/hue/pair")
def hue_pair(h, body):
    if not body.get("host"):
        raise ApiError(400, "adresse du pont manquante")
    return h.hub.pair_hue(body["host"])


@route("POST", "/api/tuya/import")
def tuya_import(h, body):
    return h.hub.import_tuya(body.get("region"), body.get("access_id", ""), body.get("access_secret", ""))


@route("GET", "/api/drivers")
def drivers(h, body):
    return describe()


# -- scènes et automatisations ---------------------------------------------------
@route("GET", "/api/scenes")
def list_scenes(h, body):
    return h.hub.store.list("scenes")


@route("POST", "/api/scenes")
def add_scene(h, body):
    return h.hub.store.add("scenes", h.hub.validate_scene(body))


@route("PUT", "/api/scenes/(?P<id>[\\w-]+)")
def update_scene(h, body, id):
    current = h.hub.store.get("scenes", id) or h.not_found()
    return h.hub.store.update("scenes", id, h.hub.validate_scene({**current, **body}))


@route("DELETE", "/api/scenes/(?P<id>[\\w-]+)")
def delete_scene(h, body, id):
    return {"deleted": h.hub.store.remove("scenes", id)}


@route("POST", "/api/scenes/(?P<id>[\\w-]+)/run")
def run_scene(h, body, id):
    return h.hub.run_scene(id)


@route("GET", "/api/rules")
def list_rules(h, body):
    return h.hub.store.list("rules")


@route("POST", "/api/rules")
def add_rule(h, body):
    return h.hub.store.add("rules", h.hub.validate_rule(body))


@route("PUT", "/api/rules/(?P<id>[\\w-]+)")
def update_rule(h, body, id):
    current = h.hub.store.get("rules", id) or h.not_found()
    return h.hub.store.update("rules", id, h.hub.validate_rule({**current, **body}))


@route("DELETE", "/api/rules/(?P<id>[\\w-]+)")
def delete_rule(h, body, id):
    return {"deleted": h.hub.store.remove("rules", id)}


@route("GET", "/api/pairing-code")
def pairing_code(h, body):
    """Affiche le code (depuis un appareil déjà connecté) pour en connecter un autre."""
    return {"code": h.pairing.code}


@route("GET", "/api/info")
def info(h, body):
    from .discovery import local_ipv4
    port = h.server.server_address[1]
    return {"version": __version__, "devices": len(h.hub.store.list("devices")),
            "lan_url": f"http://{local_ipv4()}:{port}"}


# -- gestionnaire HTTP -------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    hub = None
    pairing = None
    server_version = "MaisonConnectee/" + __version__

    def log_message(self, fmt, *args):
        log.debug("%s - %s", self.address_string(), fmt % args)

    def not_found(self):
        raise ApiError(404, "introuvable")

    def _send(self, status, payload, ctype="application/json; charset=utf-8"):
        data = payload if isinstance(payload, bytes) else json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        try:
            self.end_headers()
            self.wfile.write(data)
        except ConnectionError:
            # Le navigateur est parti avant la réponse (page rechargée, app en arrière-plan) :
            # rien d'anormal, on n'affiche pas d'erreur.
            self.close_connection = True

    def _authorized(self, query):
        token = self.hub.store.token
        given = self.headers.get("Authorization", "")
        given = given[7:] if given.startswith("Bearer ") else (query.get("token") or [""])[0]
        return hmac.compare_digest(given.encode(), token.encode())

    def _static(self, path):
        name = "index.html" if path in ("", "/") else path.lstrip("/")
        full = os.path.realpath(os.path.join(STATIC, name))
        if not full.startswith(os.path.realpath(STATIC) + os.sep) or not os.path.isfile(full):
            return self._send(404, {"error": "introuvable"})
        with open(full, "rb") as f:
            ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
            if ctype.startswith("text/") or ctype.endswith(("javascript", "json")):
                ctype += "; charset=utf-8"
            self._send(200, f.read(), ctype)

    def _login(self):
        """Échange le code à 6 chiffres (ou le jeton complet) contre le jeton d'accès."""
        try:
            length = min(int(self.headers.get("Content-Length") or 0), 10_000)
            body = json.loads(self.rfile.read(length) or b"{}")
            given = str(body.get("code", "")).strip()
            token = self.hub.store.token
            if hmac.compare_digest(given.encode(), token.encode()) or self.pairing.check(given):
                return self._send(200, {"token": token})
            return self._send(403, {"error": "code incorrect"})
        except ApiError as e:
            return self._send(e.status, {"error": str(e)})
        except (ValueError, AttributeError):
            return self._send(400, {"error": "requête invalide"})

    def _dispatch(self, method):
        url = urlparse(self.path)
        if not url.path.startswith("/api/"):
            if method != "GET":
                return self._send(405, {"error": "méthode non autorisée"})
            return self._static(url.path)
        query = parse_qs(url.query)
        if url.path == "/api/login" and method == "POST":
            return self._login()
        if not self._authorized(query):
            return self._send(401, {"error": "jeton d'accès manquant ou invalide"})
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if length > 1_000_000:
                raise ApiError(413, "requête trop grande")
            raw = self.rfile.read(length) if length else b""
            body = json.loads(raw) if raw.strip() else {}
            if not isinstance(body, dict):
                raise ApiError(400, "objet JSON attendu")
            for m, pattern, fn in ROUTES:
                match = pattern.match(url.path)
                if match and m == method:
                    return self._send(200, fn(self, body, **match.groupdict()))
            raise ApiError(404, "route inconnue")
        except ApiError as e:
            self._send(e.status, {"error": str(e)})
        except json.JSONDecodeError:
            self._send(400, {"error": "JSON invalide"})
        except KeyError as e:
            self._send(404, {"error": f"introuvable : {e}"})
        except (ValueError, RuntimeError) as e:
            self._send(400, {"error": str(e)})
        except DeviceError as e:
            self._send(502, {"error": str(e)})
        except ConnectionError:
            self.close_connection = True  # client déconnecté pendant la lecture de la requête
        except Exception as e:
            log.exception("erreur interne")
            self._send(500, {"error": f"erreur interne : {e}"})

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def do_PUT(self):
        self._dispatch("PUT")

    def do_DELETE(self):
        self._dispatch("DELETE")


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        """Une connexion coupée par le navigateur est normale : on ne la signale pas."""
        import sys
        if isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            return
        log.exception("erreur sur une connexion avec %s", client_address[0])


def make_server(hub, host="0.0.0.0", port=8080):
    handler = type("BoundHandler", (Handler,), {"hub": hub, "pairing": Pairing()})
    return Server((host, port), handler)
