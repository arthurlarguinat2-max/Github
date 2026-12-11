"""Cœur du système : appareils, cache d'état, scènes et automatisations."""
import datetime
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from . import discovery
from .drivers import DRIVERS, DeviceError, driver_for
from .drivers.hue import HueDriver

log = logging.getLogger("maison")

ACTIONS = {"on", "off", "toggle", "brightness", "color", "wake", "press", "key", "app"}
HIDDEN_KEYS = {"token"}  # jamais renvoyés à l'interface


class Hub:
    def __init__(self, store, poll_interval=15):
        self.store = store
        self.poll_interval = poll_interval
        self.states = {}           # device_id -> dernier état connu
        self.last_scan = None
        self._scan_lock = threading.Lock()
        self._stop = threading.Event()
        self._fired = {}           # rule_id -> minute du dernier déclenchement horaire
        self._prev_values = {}     # rule_id -> dernière valeur observée (règles sur état)
        self._pool = ThreadPoolExecutor(max_workers=16)

    # -- appareils -------------------------------------------------------------
    def validate_device(self, device):
        if device.get("type") not in DRIVERS:
            raise ValueError(f"type inconnu : {device.get('type')}")
        if not str(device.get("name", "")).strip():
            raise ValueError("le nom est obligatoire")
        cfg = device.setdefault("config", {})
        for field in DRIVERS[device["type"]].fields:
            if field.get("required") and not str(cfg.get(field["name"], "")).strip():
                raise ValueError(f"champ obligatoire manquant : {field['label']}")
        device.setdefault("room", "")
        return device

    def add_device(self, device):
        device = {k: v for k, v in device.items() if k not in ("capabilities", "state")}
        device = self.validate_device(device)
        return self.public_device(self.store.add("devices", device))

    def update_device(self, device_id, changes):
        current = self.store.get("devices", device_id)
        if current is None:
            return None
        changes = {k: v for k, v in changes.items() if k not in ("capabilities", "state", "id")}
        merged = {**current, **changes}
        if "config" in changes:
            # un mot de passe laissé vide dans le formulaire = inchangé
            merged["config"] = {**current.get("config", {}),
                                **{k: v for k, v in changes["config"].items() if v != "••••••"}}
        self.validate_device(merged)
        return self.public_device(self.store.update("devices", device_id, merged))

    def remove_device(self, device_id):
        self.states.pop(device_id, None)
        return self.store.remove("devices", device_id)

    def public_device(self, device):
        """Copie sans les secrets, avec capacités et dernier état."""
        cls = DRIVERS.get(device.get("type"))
        secret = {f["name"] for f in (cls.fields if cls else []) if f.get("secret")}
        cfg = {k: ("••••••" if k in secret and v else v) for k, v in device.get("config", {}).items()
               if k not in HIDDEN_KEYS}
        try:
            caps = driver_for(device).get_capabilities()
        except DeviceError:
            caps = []
        return {**device, "config": cfg, "capabilities": caps,
                "state": self.states.get(device["id"], {})}

    def devices(self):
        return [self.public_device(d) for d in self.store.list("devices")]

    def _save_learned(self, device, driver):
        """Enregistre ce que le pilote a appris (jeton de la télé, fonctions détectées…)."""
        if driver.config_changed:
            self.store.update("devices", device["id"], {"config": driver.cfg})
            driver.config_changed = False

    def refresh(self, device_id):
        device = self.store.get("devices", device_id)
        if device is None:
            raise KeyError(device_id)
        driver = None
        try:
            driver = driver_for(device)
            state = driver.state()
        except DeviceError as e:
            state = {"online": False, "error": str(e)}
        if driver is not None:
            self._save_learned(device, driver)
        state["updated"] = time.time()
        self.states[device_id] = state
        return state

    def refresh_all(self, force=False):
        now = time.time()
        ids = []
        for d in self.store.list("devices"):
            interval = getattr(DRIVERS.get(d.get("type")), "poll_interval", 0)
            last = self.states.get(d["id"], {}).get("updated", 0)
            if force or not interval or now - last >= interval:
                ids.append(d["id"])
        list(self._pool.map(self.refresh, ids))

    def command(self, device_id, action, params=None):
        if action not in ACTIONS:
            raise ValueError(f"action inconnue : {action}")
        device = self.store.get("devices", device_id)
        if device is None:
            raise KeyError(device_id)
        driver = driver_for(device)
        try:
            state = driver.command(action, params or {}) or {}
        finally:
            self._save_learned(device, driver)
        state = {**self.states.get(device_id, {}), **state, "updated": time.time()}
        state.pop("error", None)
        self.states[device_id] = state
        log.info("%s ← %s %s", device["name"], action, params or "")
        return state

    def group_command(self, action, room=None):
        """Même action sur tous les appareils interrupteurs d'une pièce (ou de toute la maison)."""
        if action not in ("on", "off"):
            raise ValueError("action de groupe attendue : on ou off")
        targets = [d for d in self.store.list("devices")
                   if (not room or d.get("room") == room)
                   and "switch" in driver_for(d).get_capabilities()]

        def one(d):
            try:
                self.command(d["id"], action)
                return {"device_id": d["id"], "ok": True}
            except (DeviceError, KeyError, ValueError) as e:
                return {"device_id": d["id"], "ok": False, "error": str(e)}
        return list(self._pool.map(one, targets))

    # -- découverte ------------------------------------------------------------
    @staticmethod
    def _scan_name(item):
        name = item.get("name") or (item.get("hostname") or "").split(".")[0]
        return name or (item["hints"][0] if item.get("hints") else f"Appareil {item['ip']}")

    def add_scanned(self, items):
        """Ajoute au tableau de bord tous les appareils d'un scan qui n'y sont pas encore.

        Les appareils reconnus (télé, prises…) sont ajoutés avec leur pilote ; les autres
        (téléphones, box…) comme « Appareil réseau », rangés dans la pièce « Réseau ».
        """
        known = {str(d.get("config", {}).get("host", "")) for d in self.store.list("devices")}
        added, skipped = [], []
        for item in items:
            if item.get("this_machine") or item["ip"] in known:
                continue
            if item.get("needs_pairing"):
                skipped.append({"ip": item["ip"], "reason": "appairage nécessaire (bouton Appairer)"})
                continue
            if item.get("type") and item.get("config"):
                device = {"type": item["type"], "name": self._scan_name(item), "room": "",
                          "config": dict(item["config"])}
            else:
                cfg = {"host": item["ip"]}
                if item.get("open_ports"):
                    cfg["check_port"] = item["open_ports"][0]
                device = {"type": "network", "name": self._scan_name(item), "room": "Réseau", "config": cfg}
            try:
                added.append(self.add_device(device))
                known.add(item["ip"])
            except ValueError as e:
                skipped.append({"ip": item["ip"], "reason": str(e)})
        for item in items:
            if item["ip"] in known:
                item["known_device"] = item.get("known_device") or True
        return {"added": added, "skipped": skipped}

    def scan(self, subnet=None, add_all=False):
        if not self._scan_lock.acquire(blocking=False):
            raise RuntimeError("un scan est déjà en cours")
        try:
            known = {}
            for d in self.store.list("devices"):
                host = str(d.get("config", {}).get("host", ""))
                if host:
                    known[host] = d["id"]
            found = discovery.scan(subnet)
            for item in found:
                item["known_device"] = known.get(item["ip"])
            self.last_scan = {"time": time.time(), "subnet": subnet or discovery.default_subnet(),
                              "devices": found}
            if add_all:
                self.last_scan["added"] = self.add_scanned(found)
            return self.last_scan
        finally:
            self._scan_lock.release()

    def import_tuya(self, region, access_id, access_secret):
        from .drivers.tuya import import_devices
        if not access_id or not access_secret:
            raise ValueError("Access ID et Access Secret obligatoires")
        found = import_devices(region or "eu", access_id.strip(), access_secret.strip())
        known = {d["config"].get("device_id") for d in self.store.list("devices") if d["type"] == "tuya"}
        added = [self.add_device({**dev, "room": ""}) for dev in found if dev["config"]["device_id"] not in known]
        return {"found": len(found), "added": added}

    def pair_hue(self, host):
        username, lights = HueDriver.pair(host)
        existing = {(d["config"].get("host"), d["config"].get("light_id"))
                    for d in self.store.list("devices") if d["type"] == "hue"}
        added = []
        for light in lights:
            if (host, light["config"]["light_id"]) not in existing:
                added.append(self.add_device({**light, "room": ""}))
        return {"username": username, "added": added}

    # -- scènes ----------------------------------------------------------------
    def validate_scene(self, scene):
        if not str(scene.get("name", "")).strip():
            raise ValueError("le nom de la scène est obligatoire")
        for step in scene.get("actions", []):
            if step.get("action") not in ACTIONS:
                raise ValueError(f"action inconnue : {step.get('action')}")
            if self.store.get("devices", step.get("device_id")) is None:
                raise ValueError(f"appareil inconnu : {step.get('device_id')}")
        scene.setdefault("actions", [])
        return scene

    def run_actions(self, actions):
        results = []
        for step in actions:
            if step.get("delay"):
                time.sleep(min(float(step["delay"]), 60))
            try:
                self.command(step["device_id"], step["action"], step.get("params"))
                results.append({"device_id": step["device_id"], "ok": True})
            except (DeviceError, KeyError, ValueError) as e:
                results.append({"device_id": step.get("device_id"), "ok": False, "error": str(e)})
        return results

    def run_scene(self, scene_id):
        scene = self.store.get("scenes", scene_id)
        if scene is None:
            raise KeyError(scene_id)
        log.info("Scène « %s »", scene["name"])
        return self.run_actions(scene["actions"])

    # -- automatisations -------------------------------------------------------
    def validate_rule(self, rule):
        if not str(rule.get("name", "")).strip():
            raise ValueError("le nom de l'automatisation est obligatoire")
        trig = rule.get("trigger") or {}
        if trig.get("type") == "time":
            datetime.datetime.strptime(str(trig.get("at", "")), "%H:%M")
            trig["days"] = [int(d) for d in trig.get("days", list(range(7)))]
        elif trig.get("type") == "state":
            if self.store.get("devices", trig.get("device_id")) is None:
                raise ValueError("appareil déclencheur inconnu")
            trig.setdefault("key", "on")
        else:
            raise ValueError("déclencheur attendu : « time » ou « state »")
        if not rule.get("scene_id") and not rule.get("actions"):
            raise ValueError("indique une scène à lancer ou des actions")
        if rule.get("scene_id") and self.store.get("scenes", rule["scene_id"]) is None:
            raise ValueError("scène inconnue")
        rule.setdefault("enabled", True)
        return rule

    def _execute_rule(self, rule):
        log.info("Automatisation « %s »", rule["name"])
        if rule.get("scene_id"):
            self.run_scene(rule["scene_id"])
        if rule.get("actions"):
            self.run_actions(rule["actions"])

    @staticmethod
    def _matches(value, expected):
        if isinstance(expected, bool) or isinstance(value, bool):
            return bool(value) == bool(expected) if value is not None else False
        try:
            return float(value) == float(expected)
        except (TypeError, ValueError):
            return str(value).lower() == str(expected).lower()

    @staticmethod
    def _compare(value, op, expected):
        if value is None:
            return False
        if op in (None, "", "=", "=="):
            return Hub._matches(value, expected)
        if op == "!=":
            return not Hub._matches(value, expected)
        try:
            v, e = float(value), float(expected)
        except (TypeError, ValueError):
            return False
        return {">": v > e, "<": v < e, ">=": v >= e, "<=": v <= e}.get(op, False)

    def check_rules(self, now=None):
        """Évalue les automatisations ; renvoie la liste des règles déclenchées."""
        now = now or datetime.datetime.now()
        minute = now.strftime("%Y-%m-%d %H:%M")
        fired = []
        for rule in self.store.list("rules"):
            if not rule.get("enabled", True):
                continue
            trig = rule["trigger"]
            if trig["type"] == "time":
                if (trig["at"] == now.strftime("%H:%M") and now.weekday() in trig.get("days", range(7))
                        and self._fired.get(rule["id"]) != minute):
                    self._fired[rule["id"]] = minute
                    fired.append(rule)
            elif trig["type"] == "state":
                value = self.states.get(trig["device_id"], {}).get(trig.get("key", "on"))
                hit = self._compare(value, trig.get("op"), trig.get("value", True))
                previous = self._prev_values.get(rule["id"])
                self._prev_values[rule["id"]] = hit
                if hit and previous is False:   # front montant uniquement
                    fired.append(rule)
        for rule in fired:
            self._pool.submit(self._execute_rule, rule)
        return fired

    # -- boucle de fond --------------------------------------------------------
    def start(self):
        threading.Thread(target=self._loop, name="maison-loop", daemon=True).start()

    def stop(self):
        self._stop.set()

    def _loop(self):
        last_poll = 0.0
        while not self._stop.is_set():
            if time.time() - last_poll >= self.poll_interval:
                try:
                    self.refresh_all()
                except Exception:
                    log.exception("échec du rafraîchissement")
                last_poll = time.time()
            try:
                self.check_rules()
            except Exception:
                log.exception("échec des automatisations")
            self._stop.wait(5)
