"""Lanceur « iPad seul » : le serveur tourne sur l'iPad lui-même.

- Pythonista 3 (App Store, payant) : ouvre ce fichier et touche ▶. Le tableau de bord
  s'affiche en plein écran DANS Pythonista, et l'iPad ne se met plus en veille : tant
  que l'app reste ouverte, les automatismes fonctionnent (mode tablette murale).
- a-Shell (App Store, gratuit) :  cd ~/Documents/maison-connectee && python3 ipad.py
  puis ouvre Safari en écran partagé (Split View) à côté d'a-Shell, sur l'adresse affichée.

Limite d'iOS : une app en arrière-plan est vite mise en pause. Si tu quittes l'app (ou si
l'iPad se verrouille), le tableau de bord ne répond plus jusqu'à ce que tu la rouvres.
"""
import json
import os
import sys
import threading
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from maison import __version__, discovery  # noqa: E402
from maison.hub import Hub  # noqa: E402
from maison.server import make_server  # noqa: E402
from maison.store import Store  # noqa: E402

PORT = 8080
DATA = os.path.join(HERE, "data", "maison.json")


def already_running(port):
    """Pythonista garde l'interpréteur entre deux lancements : réutilise le serveur existant."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/manifest.json", timeout=1) as r:
            return "Maison" in json.loads(r.read()).get("name", "")
    except Exception:
        return False


def start_server(port=PORT):
    store = Store(DATA)
    if already_running(port):
        return store, None
    hub = Hub(store)
    hub.start()
    server = make_server(hub, "0.0.0.0", port)
    threading.Thread(target=server.serve_forever, name="maison-http", daemon=True).start()
    return store, server


def pythonista_available():
    try:
        import ui  # noqa: F401  (module propre à Pythonista)
        return True
    except ImportError:
        return False


def run_pythonista(store):
    import console
    import ui
    console.set_idle_timer_disabled(True)  # l'iPad ne se verrouille plus tout seul
    view = ui.WebView(name="Maison")
    view.background_color = "#0f172a"
    view.load_url(f"http://127.0.0.1:{PORT}/?token={store.token}")
    view.present("fullscreen", hide_title_bar=False)
    view.wait_modal()  # bloque jusqu'à la fermeture de la fenêtre
    console.set_idle_timer_disabled(False)


def main():
    import logging
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    store, server = start_server()
    ip = discovery.local_ipv4()
    print(f"Maison connectée {__version__} — serveur actif sur l'iPad")
    print(f"  Sur cet iPad      : http://localhost:{PORT}/?token={store.token}")
    print(f"  Autres appareils  : http://{ip}:{PORT}/  (code : bouton 📱 Connecter un appareil)")
    if pythonista_available():
        run_pythonista(store)
        print("Tableau de bord fermé. Relance le script pour le rouvrir (le serveur reste actif "
              "tant que Pythonista est ouvert).")
        return
    print("\n=== Pour ouvrir le tableau de bord ===")
    print("1. Mets Safari en écran partagé à côté d'a-Shell (bouton ••• en haut de l'écran).")
    print(f"2. Dans Safari, tape :   localhost:{PORT}")
    if server:
        print(f"3. Saisis le code :      {server.RequestHandlerClass.pairing.code}")
    print("Laisse a-Shell ouvert à l'écran (Ctrl-C pour arrêter).")
    try:
        while True:  # petites attentes : a-Shell transmet alors bien Ctrl-C
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    if server:  # arrêt complet, sinon a-Shell garde Python bloqué en arrière-plan
        server.RequestHandlerClass.hub.stop()
        server.shutdown()
        server.server_close()
    print("Arrêt. Tu peux taper une autre commande (ex. : python3 -m maison tv).")


if __name__ == "__main__":
    main()
