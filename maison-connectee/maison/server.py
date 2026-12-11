"""Serveur web : API REST + tableau de bord (bibliothèque standard uniquement)."""
import hmac
import json
import logging
import mimetypes
import os
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import __version__
from .drivers import DeviceError, describe

log = logging.getLogger("maison")
STATIC = os.path.join(os.path.dirname(__file__), "static")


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


@route("POST", "/api/refresh")
def refresh_all(h, body):
    h.hub.refresh_all()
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
            h.hub.scan(body.get("subnet") or None)
        except Exception as e:  # remonté à l'interface
            _scan_state["error"] = str(e)
        finally:
            _scan_state["running"] = False

    threading.Thread(target=work, daemon=True).start()
    return {"running": True}


@route("GET", "/api/scan")
def scan_result(h, body):
    return {**_scan_state, "result": h.hub.last_scan}


@route("POST", "/api/hue/pair")
def hue_pair(h, body):
    if not body.get("host"):
        raise ApiError(400, "adresse du pont manquante")
    return h.hub.pair_hue(body["host"])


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


@route("GET", "/api/info")
def info(h, body):
    return {"version": __version__, "devices": len(h.hub.store.list("devices"))}


# -- gestionnaire HTTP -------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    hub = None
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
        self.end_headers()
        self.wfile.write(data)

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

    def _dispatch(self, method):
        url = urlparse(self.path)
        if not url.path.startswith("/api/"):
            if method != "GET":
                return self._send(405, {"error": "méthode non autorisée"})
            return self._static(url.path)
        query = parse_qs(url.query)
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


def make_server(hub, host="0.0.0.0", port=8080):
    handler = type("BoundHandler", (Handler,), {"hub": hub})
    return ThreadingHTTPServer((host, port), handler)
