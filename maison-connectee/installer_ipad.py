"""Installe (ou met à jour) la maison connectée sur un iPad, sans ordinateur.

Dans Pythonista ou a-Shell, cette commande suffit (voir le guide) :
    import urllib.request; exec(urllib.request.urlopen("https://raw.githubusercontent.com/arthurlarguinat2-max/Github/claude/amazing-hawking-xl1l8v/maison-connectee/installer_ipad.py").read())

Le dossier maison-connectee est créé dans « Documents » de l'app. Tes réglages
(dossier data/) sont conservés lors d'une mise à jour.
"""
import io
import os
import tarfile
import urllib.request

BRANCH = "claude/amazing-hawking-xl1l8v"
URL = f"https://codeload.github.com/arthurlarguinat2-max/Github/tar.gz/refs/heads/{BRANCH}"
DEST = os.path.join(os.path.expanduser("~"), "Documents", "maison-connectee")


def install(url=URL, dest=DEST):
    print("Téléchargement…")
    with urllib.request.urlopen(url, timeout=60) as r:
        data = r.read()
    count = 0
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        for member in tar.getmembers():
            parts = member.name.split("/")
            if len(parts) < 3 or parts[1] != "maison-connectee" or not member.isfile():
                continue
            rel = parts[2:]
            if rel[0] == "data" or ".." in rel:
                continue  # ne jamais écraser les réglages, ni sortir du dossier
            target = os.path.join(dest, *rel)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with tar.extractfile(member) as src, open(target, "wb") as out:
                out.write(src.read())
            count += 1
    print(f"{count} fichiers installés dans {dest}")
    print("Étape suivante :")
    print("  • Pythonista : ouvre maison-connectee/ipad.py et touche ▶")
    print("  • a-Shell    : cd ~/Documents/maison-connectee && python3 ipad.py")
    return count


install()
