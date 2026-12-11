"""Stockage JSON des appareils, scènes, automatisations et réglages.

Tout tient dans un seul fichier (par défaut data/maison.json), écrit de façon
atomique pour ne jamais le corrompre en cas de coupure de courant.
"""
import copy
import json
import os
import secrets
import threading
import uuid

DEFAULT = {"settings": {}, "devices": [], "scenes": [], "rules": []}


def new_id():
    return uuid.uuid4().hex[:10]


class Store:
    def __init__(self, path):
        self.path = path
        self._lock = threading.RLock()
        self._data = copy.deepcopy(DEFAULT)
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                loaded = json.load(f)
            for key, value in DEFAULT.items():
                self._data[key] = loaded.get(key, copy.deepcopy(value))
        if not self._data["settings"].get("token"):
            self._data["settings"]["token"] = secrets.token_urlsafe(24)
            self.save()

    # -- persistance -------------------------------------------------------
    def save(self):
        with self._lock:
            folder = os.path.dirname(os.path.abspath(self.path))
            os.makedirs(folder, exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._data, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)
            try:
                os.chmod(self.path, 0o600)  # contient le jeton et des mots de passe d'appareils
            except OSError:
                pass

    @property
    def token(self):
        return self._data["settings"]["token"]

    # -- collections génériques ---------------------------------------------
    def list(self, kind):
        with self._lock:
            return copy.deepcopy(self._data[kind])

    def get(self, kind, item_id):
        with self._lock:
            for item in self._data[kind]:
                if item["id"] == item_id:
                    return copy.deepcopy(item)
        return None

    def add(self, kind, item):
        with self._lock:
            item = copy.deepcopy(item)
            item.setdefault("id", new_id())
            if any(x["id"] == item["id"] for x in self._data[kind]):
                raise ValueError(f"identifiant déjà utilisé : {item['id']}")
            self._data[kind].append(item)
            self.save()
            return copy.deepcopy(item)

    def update(self, kind, item_id, changes):
        with self._lock:
            for item in self._data[kind]:
                if item["id"] == item_id:
                    changes = {k: v for k, v in changes.items() if k != "id"}
                    item.update(copy.deepcopy(changes))
                    self.save()
                    return copy.deepcopy(item)
        return None

    def remove(self, kind, item_id):
        with self._lock:
            before = len(self._data[kind])
            self._data[kind] = [x for x in self._data[kind] if x["id"] != item_id]
            if len(self._data[kind]) != before:
                self.save()
                return True
        return False
