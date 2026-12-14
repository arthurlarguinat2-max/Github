"""Tests de Plume : python3 -m unittest test_plume"""

import unittest

from plume import ErreurExecution, ErreurSyntaxe, Interprete


def lancer(source: str) -> list[str]:
    sortie: list[str] = []
    Interprete(sortie=sortie.append).executer_source(source)
    return sortie


class TestBases(unittest.TestCase):
    def test_arithmetique_et_priorites(self):
        self.assertEqual(lancer("affiche(2 + 3 * 4, (2 + 3) * 4, 10 / 4, 7 % 3, -2 * 3)"),
                         ["14 20 2.5 1 -6"])

    def test_textes(self):
        self.assertEqual(lancer('affiche("ab" + "cd", "ha" * 3, longueur("été"))'),
                         ["abcd hahaha 3"])

    def test_variables_et_affectations(self):
        self.assertEqual(lancer("soit x = 5\nx += 2\nx -= 1\naffiche(x)"), ["6"])

    def test_logique_court_circuit(self):
        # La droite n'est pas évaluée : pas d'erreur sur la variable inconnue.
        self.assertEqual(lancer("affiche(faux et inconnue, vrai ou inconnue, non rien)"),
                         ["faux vrai vrai"])

    def test_egalite_stricte_des_booleens(self):
        self.assertEqual(lancer("affiche(1 == vrai, 0 == faux, 1 == 1.0)"), ["faux faux vrai"])


class TestControle(unittest.TestCase):
    def test_si_sinon_si(self):
        src = """
        pour n dans [1, 5, 9] faire
            si n < 3 alors affiche("petit")
            sinon si n < 7 alors affiche("moyen")
            sinon affiche("grand")
            fin
        fin"""
        self.assertEqual(lancer(src), ["petit", "moyen", "grand"])

    def test_tant_que_arrete_continue(self):
        src = """
        soit i = 0
        tant que vrai faire
            i += 1
            si i == 2 alors continue fin
            si i > 4 alors arrête fin
            affiche(i)
        fin"""
        self.assertEqual(lancer(src), ["1", "3", "4"])

    def test_portee_des_blocs(self):
        src = """
        soit x = 1
        si vrai alors
            soit x = 2
            affiche(x)
        fin
        affiche(x)"""
        self.assertEqual(lancer(src), ["2", "1"])


class TestFonctions(unittest.TestCase):
    def test_recursion(self):
        src = """
        fonction fib(n)
            si n < 2 alors retourne n fin
            retourne fib(n - 1) + fib(n - 2)
        fin
        affiche(fib(15))"""
        self.assertEqual(lancer(src), ["610"])

    def test_fermeture(self):
        src = """
        fonction ajouteur(a)
            retourne fonction(b) retourne a + b fin
        fin
        soit plus10 = ajouteur(10)
        affiche(plus10(5))"""
        self.assertEqual(lancer(src), ["15"])

    def test_retourne_sans_valeur(self):
        src = """
        fonction f()
            retourne
        fin
        affiche(f())"""
        self.assertEqual(lancer(src), ["rien"])

    def test_ordre_superieur(self):
        src = "affiche(applique(fonction(x) retourne x * 2 fin, [1, 2, 3]))"
        self.assertEqual(lancer(src), ["[2, 4, 6]"])


class TestCollections(unittest.TestCase):
    def test_listes(self):
        src = """
        soit l = [3, 1, 2]
        ajoute(l, 0)
        l[0] = 9
        affiche(l, l[-1], trie(l), longueur(l))"""
        self.assertEqual(lancer(src), ["[9, 1, 2, 0] 0 [0, 1, 2, 9] 4"])

    def test_dictionnaires(self):
        src = """
        soit d = {nom: "Lune", "rayon": 1737}
        d.rayon += 1
        affiche(d.nom, d["rayon"], clés(d))"""
        self.assertEqual(lancer(src), ['Lune 1738 ["nom", "rayon"]'])

    def test_saut_de_ligne_separe_les_instructions(self):
        # « (2) » sur une nouvelle ligne n'est pas un appel de « x ».
        self.assertEqual(lancer("soit x = 1\n(2)\naffiche(x)"), ["1"])


class TestErreurs(unittest.TestCase):
    def verifie(self, source, classe, fragment, ligne=None):
        with self.assertRaises(classe) as ctx:
            lancer(source)
        self.assertIn(fragment, ctx.exception.message)
        if ligne is not None:
            self.assertEqual(ctx.exception.ligne, ligne)

    def test_variable_inconnue(self):
        self.verifie("soit a = 1\naffiche(b)", ErreurExecution, "« b » n'existe pas", 2)

    def test_bloc_non_ferme(self):
        self.verifie("si vrai alors\naffiche(1)", ErreurSyntaxe, "bloc non fermé")

    def test_alors_oublie(self):
        self.verifie("si vrai affiche(1) fin", ErreurSyntaxe, "« alors »", 1)

    def test_texte_plus_nombre(self):
        self.verifie('affiche("a" + 1)', ErreurExecution, "utilise texte(")

    def test_division_par_zero(self):
        self.verifie("soit x = 1 / 0", ErreurExecution, "division par zéro")

    def test_mauvais_nombre_arguments(self):
        self.verifie("fonction f(a) retourne a fin\nf(1, 2)", ErreurExecution,
                     "attend 1 argument(s)", 2)

    def test_recursion_infinie(self):
        self.verifie("fonction f() retourne f() fin\nf()", ErreurExecution, "récursion")

    def test_indice_hors_limites(self):
        self.verifie("soit l = [1]\naffiche(l[3])", ErreurExecution, "hors limites", 2)


if __name__ == "__main__":
    unittest.main()
