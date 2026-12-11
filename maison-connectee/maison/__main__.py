"""Point d'entrée : python -m maison [serve|scan|tv|token]"""
import argparse
import json
import logging
import os

from . import __version__, discovery
from .hub import Hub
from .server import make_server
from .store import Store

DEFAULT_DATA = os.environ.get("MAISON_DATA", os.path.join(os.getcwd(), "data", "maison.json"))


def main(argv=None):
    p = argparse.ArgumentParser(prog="maison", description="Maison connectée : pilote tous tes appareils du réseau local.")
    p.add_argument("--data", default=DEFAULT_DATA, help="fichier de données (défaut : data/maison.json)")
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd")
    s = sub.add_parser("serve", help="lancer le serveur et le tableau de bord (défaut)")
    s.add_argument("--host", default=os.environ.get("MAISON_HOST", "0.0.0.0"))
    s.add_argument("--port", type=int, default=int(os.environ.get("MAISON_PORT", "8080")))
    s.add_argument("--poll", type=int, default=15, help="intervalle de lecture des états (s)")
    sc = sub.add_parser("scan", help="scanner le réseau et afficher les appareils trouvés")
    sc.add_argument("--subnet", help="ex. 192.168.1.0/24 (détecté automatiquement sinon)")
    sc.add_argument("--json", action="store_true")
    tv = sub.add_parser("tv", help="trouver la télé Samsung et s'y connecter (sans navigateur)")
    tv.add_argument("ip", nargs="?", help="adresse IP de la télé (recherchée automatiquement sinon)")
    tv.add_argument("--subnet", help="ex. 192.168.1.0/24")
    sub.add_parser("token", help="afficher le jeton d'accès au tableau de bord")
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    cmd = args.cmd or "serve"

    if cmd == "scan":
        subnet = args.subnet or discovery.default_subnet()
        print(f"Scan de {subnet}…")
        found = discovery.scan(subnet)
        if args.json:
            print(json.dumps(found, indent=2, ensure_ascii=False))
            return
        for d in found:
            label = d["name"] or d["hostname"] or ", ".join(d["hints"]) or "appareil inconnu"
            kind = f"[{d['type']}]" if d["type"] else ""
            print(f"  {d['ip']:<16} {d['mac'] or '':<18} {kind:<10} {label}  ports {d['open_ports']}")
        print(f"{len(found)} appareil(s) trouvé(s).")
        return

    store = Store(args.data)
    if cmd == "tv":
        from .tv_setup import connect
        device = connect(args.ip, store=store, hub=Hub(store), subnet=args.subnet)
        if device:
            print("\nTu peux maintenant lancer  python3 ipad.py  : la télé est dans le tableau de bord.")
        return
    if cmd == "token":
        print(store.token)
        return

    hub = Hub(store, poll_interval=args.poll)
    hub.start()
    server = make_server(hub, args.host, args.port)
    ip = discovery.local_ipv4()
    print(f"Maison connectée {__version__}")
    print(f"  Tableau de bord : http://{ip}:{args.port}/")
    print(f"  Code iPad/tél.  : {server.RequestHandlerClass.pairing.code}  (à saisir sur la page, change après usage)")
    print(f"  Lien direct     : http://{ip}:{args.port}/?token={store.token}")
    print(f"  Données         : {os.path.abspath(args.data)}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nArrêt.")
    finally:
        hub.stop()
        server.server_close()


if __name__ == "__main__":
    main()
