"""Vérifie que l'interprète JavaScript (web/plume.js) se comporte comme plume.py.

    python3 -m unittest test_parite      (nécessite Node.js, sinon les tests sont ignorés)
"""

import glob
import os
import shutil
import subprocess
import sys
import unittest

ICI = os.path.dirname(os.path.abspath(__file__))
NODE = shutil.which("node")

# Petits programmes qui couvrent les recoins : nombres, textes, erreurs…
EXTRAITS = [
    "affiche(1 / 3, 10 / 4, 7 % 3, -7 % 3, 7 % -3, 5.5 % 2, 0.1 + 0.2)",
    "affiche(0.00001, 0.0001, 100000000.0 * 1000000000.0, 2 * 0.5, 1 - 0.9)",
    "affiche(arrondi(2.5), arrondi(-2.5), arrondi(3.14159, 2), racine(16), racine(2))",
    'affiche("été" + "!", longueur("été"), "ab" * 3, "ab" * 0, majuscules("plume"))',
    'affiche(découpe("a,b,c", ","), joint([1, "x", vrai], "-"), contient("plume", "lu"))',
    'affiche(nombre("42"), nombre(" 3.5 "), nombre("1e3"), texte([1, "a", rien]))',
    "affiche(1 == vrai, 0 == faux, [1, [2]] == [1, [2]], {a: 1} == {a: 1}, 1 != 2)",
    "affiche(min(3, 1, 2), max([4, 9, 2]), somme([1, 2, 3.5]), trie([3, 1, 2]), trie([\"b\", \"a\"]))",
    "affiche(intervalle(3), intervalle(2, 5), intervalle(10, 0, -3))",
    "soit l = [1, 2, 3]\naffiche(retire(l), retire(l, 0), l, l * 2)",
    'soit d = {nom: "x", 2: "deux"}\nd.n = 1\nd.n += 1\naffiche(d, clés(d), d[2], type(d))',
    "affiche(type(1), type(\"\"), type(vrai), type(rien), type([]), type(affiche), affiche)",
    "fonction f() fin\naffiche(f, f(), fonction() fin)",
    'soit s = ""\npour c dans "abc" faire s = c + s fin\naffiche(s, "plume"[-1])',
    "affiche(non 0, non rien, 0 et 1, rien ou \"défaut\", vrai et faux)",
    # Erreurs
    'affiche("a" + 1)',
    "affiche(1 / 0)",
    "affiche(inconnue)",
    "soit l = [1]\nl[5] = 2",
    "affiche(racine(-1))",
    'affiche(découpe("abc", ""))',
    "affiche(trie([1, \"a\"]))",
    "affiche(nombre(\"abc\"))",
    "affiche(retire([]))",
    "affiche(longueur(5))",
    "affiche(5(1))",
    "fonction f(a) retourne a fin\nf()",
    "fonction f() retourne f() fin\nf()",
    "arrête",
    "retourne 1",
    "si vrai alors",
    "si vrai affiche(1) fin",
    'affiche("pas fini)',
    "soit 3 = 4",
    "affiche(1 @ 2)",
    "affiche(majuscules(3))",
    "affiche({a: 1}.b)",
]


def lancer(commande, source, entree=""):
    r = subprocess.run(commande + [source], input=entree, capture_output=True, text=True, timeout=60)
    return r.returncode, r.stdout, r.stderr


@unittest.skipUnless(NODE, "Node.js n'est pas installé")
class TestParite(unittest.TestCase):
    def comparer(self, source, entree=""):
        # On passe le programme par un fichier temporaire pour les deux.
        chemin = os.path.join(ICI, ".parite_tmp.plm")
        with open(chemin, "w", encoding="utf-8") as f:
            f.write(source)
        try:
            attendu = lancer([sys.executable, os.path.join(ICI, "plume.py")], chemin, entree)
            obtenu = lancer([NODE, os.path.join(ICI, "web", "cli.js")], chemin, entree)
        finally:
            os.remove(chemin)
        self.assertEqual(obtenu, attendu, f"différence pour :\n{source}")

    def test_extraits(self):
        for source in EXTRAITS:
            with self.subTest(source=source):
                self.comparer(source)

    def test_exemples(self):
        for chemin in sorted(glob.glob(os.path.join(ICI, "exemples", "*.plm"))):
            if "devine" in chemin:
                continue  # utilise le hasard
            with self.subTest(exemple=os.path.basename(chemin)):
                with open(chemin, encoding="utf-8") as f:
                    self.comparer(f.read())

    def test_saisie(self):
        self.comparer('soit n = saisis("Ton nom ? ")\naffiche("Bonjour", n)\n'
                      'affiche(nombre(saisis()) * 2)', "Ada\n21\n")


if __name__ == "__main__":
    unittest.main()
