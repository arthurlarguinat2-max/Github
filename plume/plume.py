#!/usr/bin/env python3
"""Plume : un petit langage de programmation aux mots-clés français.

Usage :
    python3 plume.py              # ouvre l'invite interactive (REPL)
    python3 plume.py fichier.plm  # exécute un programme

Architecture classique en trois étages :
    texte --(Lexeur)--> jetons --(Analyseur)--> arbre --(Interprète)--> résultat
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from typing import Any


# ═══════════════════════════════════════════════════════════════════
#  Erreurs
# ═══════════════════════════════════════════════════════════════════

class ErreurPlume(Exception):
    def __init__(self, message: str, ligne: int | None = None):
        self.message = message
        self.ligne = ligne
        super().__init__(str(self))

    def __str__(self) -> str:
        if self.ligne is not None:
            return f"Ligne {self.ligne} : {self.message}"
        return self.message


class ErreurSyntaxe(ErreurPlume):
    pass


class ErreurExecution(ErreurPlume):
    pass


# ═══════════════════════════════════════════════════════════════════
#  1. Lexeur : découpe le texte en jetons
# ═══════════════════════════════════════════════════════════════════

MOTS_CLES = {
    "soit", "si", "alors", "sinon", "fin", "tant", "que", "faire",
    "pour", "dans", "fonction", "retourne", "arrête", "continue",
    "et", "ou", "non", "vrai", "faux", "rien",
}
# Variantes sans accent acceptées.
ALIAS = {"arrete": "arrête"}

SYMBOLES = [
    "==", "!=", "<=", ">=", "+=", "-=",
    "+", "-", "*", "/", "%", "<", ">", "=",
    "(", ")", "[", "]", "{", "}", ",", ":", ".",
]


@dataclass
class Jeton:
    type: str          # NOMBRE, TEXTE, NOM, MOT, SYMBOLE, FIN_FICHIER
    valeur: Any
    ligne: int
    saut_avant: bool = False   # un retour à la ligne précède-t-il ce jeton ?

    def est(self, type_: str, valeur: Any = None) -> bool:
        return self.type == type_ and (valeur is None or self.valeur == valeur)


def decouper(source: str) -> list[Jeton]:
    jetons: list[Jeton] = []
    i, ligne, saut = 0, 1, True

    def ajouter(type_: str, valeur: Any) -> None:
        nonlocal saut
        jetons.append(Jeton(type_, valeur, ligne, saut))
        saut = False

    while i < len(source):
        c = source[i]

        if c == "\n":
            ligne += 1
            saut = True
            i += 1
        elif c in " \t\r":
            i += 1
        elif c == "#":  # commentaire jusqu'à la fin de la ligne
            while i < len(source) and source[i] != "\n":
                i += 1
        elif c in "0123456789":
            debut = i
            while i < len(source) and source[i] in "0123456789":
                i += 1
            if i + 1 < len(source) and source[i] == "." and source[i + 1] in "0123456789":
                i += 1
                while i < len(source) and source[i] in "0123456789":
                    i += 1
                ajouter("NOMBRE", float(source[debut:i]))
            else:
                ajouter("NOMBRE", int(source[debut:i]))
        elif c == '"':
            i += 1
            morceaux = []
            ligne_debut = ligne
            while i < len(source) and source[i] != '"':
                if source[i] == "\\" and i + 1 < len(source):
                    i += 1
                    morceaux.append({"n": "\n", "t": "\t", '"': '"', "\\": "\\"}
                                    .get(source[i], "\\" + source[i]))
                else:
                    if source[i] == "\n":
                        ligne += 1
                    morceaux.append(source[i])
                i += 1
            if i >= len(source):
                raise ErreurSyntaxe("texte non terminé (il manque un \")", ligne_debut)
            i += 1
            ajouter("TEXTE", "".join(morceaux))
        elif c.isalpha() or c == "_":
            debut = i
            while i < len(source) and (source[i].isalnum() or source[i] == "_"):
                i += 1
            mot = source[debut:i]
            mot = ALIAS.get(mot, mot)
            ajouter("MOT" if mot in MOTS_CLES else "NOM", mot)
        else:
            for s in SYMBOLES:
                if source.startswith(s, i):
                    ajouter("SYMBOLE", s)
                    i += len(s)
                    break
            else:
                raise ErreurSyntaxe(f"caractère inattendu « {c} »", ligne)

    jetons.append(Jeton("FIN_FICHIER", None, ligne, True))
    return jetons


# ═══════════════════════════════════════════════════════════════════
#  2. Arbre syntaxique
# ═══════════════════════════════════════════════════════════════════

@dataclass
class Noeud:
    ligne: int = field(default=0, kw_only=True)

# Expressions
@dataclass
class Litteral(Noeud):
    valeur: Any

@dataclass
class Variable(Noeud):
    nom: str

@dataclass
class Unaire(Noeud):
    op: str
    operande: Noeud

@dataclass
class Binaire(Noeud):
    gauche: Noeud
    op: str
    droite: Noeud

@dataclass
class Logique(Noeud):
    gauche: Noeud
    op: str            # "et" / "ou" (court-circuit)
    droite: Noeud

@dataclass
class Appel(Noeud):
    fonction: Noeud
    arguments: list[Noeud]

@dataclass
class Indice(Noeud):
    objet: Noeud
    indice: Noeud

@dataclass
class ListeLit(Noeud):
    elements: list[Noeud]

@dataclass
class DicoLit(Noeud):
    paires: list[tuple[Noeud, Noeud]]

@dataclass
class FonctionLit(Noeud):
    nom: str | None
    parametres: list[str]
    corps: list[Noeud]

# Instructions
@dataclass
class Declaration(Noeud):
    nom: str
    valeur: Noeud

@dataclass
class Affectation(Noeud):
    cible: Noeud       # Variable ou Indice
    op: str            # "=", "+=", "-="
    valeur: Noeud

@dataclass
class Si(Noeud):
    condition: Noeud
    alors: list[Noeud]
    sinon: list[Noeud]

@dataclass
class TantQue(Noeud):
    condition: Noeud
    corps: list[Noeud]

@dataclass
class Pour(Noeud):
    variable: str
    iterable: Noeud
    corps: list[Noeud]

@dataclass
class Retourne(Noeud):
    valeur: Noeud | None

@dataclass
class Arrete(Noeud):
    pass

@dataclass
class Continue(Noeud):
    pass

@dataclass
class ExprInstr(Noeud):
    expression: Noeud


# ═══════════════════════════════════════════════════════════════════
#  3. Analyseur : transforme les jetons en arbre
# ═══════════════════════════════════════════════════════════════════

class Analyseur:
    def __init__(self, jetons: list[Jeton]):
        self.jetons = jetons
        self.pos = 0

    # ── outils ────────────────────────────────────────────────────
    @property
    def courant(self) -> Jeton:
        return self.jetons[self.pos]

    def avancer(self) -> Jeton:
        j = self.jetons[self.pos]
        if j.type != "FIN_FICHIER":
            self.pos += 1
        return j

    def voit(self, type_: str, valeur: Any = None) -> bool:
        return self.courant.est(type_, valeur)

    def accepte(self, type_: str, valeur: Any = None) -> bool:
        if self.voit(type_, valeur):
            self.avancer()
            return True
        return False

    def attend(self, type_: str, valeur: Any = None, contexte: str = "") -> Jeton:
        if self.voit(type_, valeur):
            return self.avancer()
        attendu = f"« {valeur} »" if valeur else type_.lower()
        trouve = self._decrire(self.courant)
        suite = f" {contexte}" if contexte else ""
        raise ErreurSyntaxe(f"j'attendais {attendu}{suite}, mais j'ai trouvé {trouve}",
                            self.courant.ligne)

    @staticmethod
    def _decrire(j: Jeton) -> str:
        if j.type == "FIN_FICHIER":
            return "la fin du fichier"
        if j.type == "TEXTE":
            return f'le texte "{j.valeur}"'
        return f"« {j.valeur} »"

    # ── programme et blocs ────────────────────────────────────────
    def programme(self) -> list[Noeud]:
        instrs = []
        while not self.voit("FIN_FICHIER"):
            instrs.append(self.instruction())
        return instrs

    def bloc(self, *terminaisons: str) -> list[Noeud]:
        """Lit des instructions jusqu'à l'un des mots-clés de terminaison."""
        instrs = []
        while not any(self.voit("MOT", t) for t in terminaisons):
            if self.voit("FIN_FICHIER"):
                attendus = " ou ".join(f"« {t} »" for t in terminaisons)
                raise ErreurSyntaxe(f"bloc non fermé : il manque {attendus}",
                                    self.courant.ligne)
            instrs.append(self.instruction())
        return instrs

    # ── instructions ──────────────────────────────────────────────
    def instruction(self) -> Noeud:
        j = self.courant
        if j.type == "MOT":
            if j.valeur == "soit":
                return self.declaration()
            if j.valeur == "si":
                self.avancer()
                return self.suite_si(j.ligne)
            if j.valeur == "tant":
                return self.tant_que()
            if j.valeur == "pour":
                return self.pour()
            if j.valeur == "fonction" and self.jetons[self.pos + 1].type == "NOM":
                self.avancer()
                nom = self.avancer().valeur
                f = self.fonction_suite(nom, j.ligne)
                return Declaration(nom, f, ligne=j.ligne)
            if j.valeur == "retourne":
                self.avancer()
                valeur = None
                if not self.courant.saut_avant and not self._fin_de_bloc():
                    valeur = self.expression()
                return Retourne(valeur, ligne=j.ligne)
            if j.valeur == "arrête":
                self.avancer()
                return Arrete(ligne=j.ligne)
            if j.valeur == "continue":
                self.avancer()
                return Continue(ligne=j.ligne)

        expr = self.expression()
        for op in ("=", "+=", "-="):
            if self.accepte("SYMBOLE", op):
                if not isinstance(expr, (Variable, Indice)):
                    raise ErreurSyntaxe("on ne peut affecter qu'à une variable ou un élément",
                                        j.ligne)
                return Affectation(expr, op, self.expression(), ligne=j.ligne)
        return ExprInstr(expr, ligne=j.ligne)

    def _fin_de_bloc(self) -> bool:
        return self.voit("FIN_FICHIER") or self.voit("MOT", "fin") or self.voit("MOT", "sinon")

    def declaration(self) -> Noeud:
        ligne = self.avancer().ligne
        nom = self.attend("NOM", contexte="après « soit »").valeur
        self.attend("SYMBOLE", "=", f"après « soit {nom} »")
        return Declaration(nom, self.expression(), ligne=ligne)

    def suite_si(self, ligne: int) -> Noeud:
        condition = self.expression()
        self.attend("MOT", "alors", "après la condition du « si »")
        alors = self.bloc("sinon", "fin")
        sinon: list[Noeud] = []
        if self.accepte("MOT", "sinon"):
            if self.voit("MOT", "si"):          # « sinon si » partage le même « fin »
                ligne_ss = self.avancer().ligne
                sinon = [self.suite_si(ligne_ss)]
                return Si(condition, alors, sinon, ligne=ligne)
            sinon = self.bloc("fin")
        self.attend("MOT", "fin", "pour fermer le « si »")
        return Si(condition, alors, sinon, ligne=ligne)

    def tant_que(self) -> Noeud:
        ligne = self.avancer().ligne
        self.attend("MOT", "que", "après « tant »")
        condition = self.expression()
        self.attend("MOT", "faire", "après la condition du « tant que »")
        corps = self.bloc("fin")
        self.avancer()
        return TantQue(condition, corps, ligne=ligne)

    def pour(self) -> Noeud:
        ligne = self.avancer().ligne
        var = self.attend("NOM", contexte="après « pour »").valeur
        self.attend("MOT", "dans", f"après « pour {var} »")
        iterable = self.expression()
        self.attend("MOT", "faire", "dans la boucle « pour »")
        corps = self.bloc("fin")
        self.avancer()
        return Pour(var, iterable, corps, ligne=ligne)

    def fonction_suite(self, nom: str | None, ligne: int) -> FonctionLit:
        self.attend("SYMBOLE", "(", "pour ouvrir les paramètres")
        params: list[str] = []
        if not self.voit("SYMBOLE", ")"):
            while True:
                params.append(self.attend("NOM", contexte="comme paramètre").valeur)
                if not self.accepte("SYMBOLE", ","):
                    break
        self.attend("SYMBOLE", ")", "pour fermer les paramètres")
        corps = self.bloc("fin")
        self.avancer()
        return FonctionLit(nom, params, corps, ligne=ligne)

    # ── expressions (du moins prioritaire au plus prioritaire) ───
    def expression(self) -> Noeud:
        return self.ou()

    def ou(self) -> Noeud:
        g = self.et()
        while self.voit("MOT", "ou"):
            ligne = self.avancer().ligne
            g = Logique(g, "ou", self.et(), ligne=ligne)
        return g

    def et(self) -> Noeud:
        g = self.non()
        while self.voit("MOT", "et"):
            ligne = self.avancer().ligne
            g = Logique(g, "et", self.non(), ligne=ligne)
        return g

    def non(self) -> Noeud:
        if self.voit("MOT", "non"):
            ligne = self.avancer().ligne
            return Unaire("non", self.non(), ligne=ligne)
        return self.comparaison()

    def comparaison(self) -> Noeud:
        g = self.somme()
        while self.courant.type == "SYMBOLE" and self.courant.valeur in ("==", "!=", "<", ">", "<=", ">="):
            op = self.avancer()
            g = Binaire(g, op.valeur, self.somme(), ligne=op.ligne)
        return g

    def somme(self) -> Noeud:
        g = self.produit()
        while self.courant.type == "SYMBOLE" and self.courant.valeur in ("+", "-"):
            op = self.avancer()
            g = Binaire(g, op.valeur, self.produit(), ligne=op.ligne)
        return g

    def produit(self) -> Noeud:
        g = self.unaire()
        while self.courant.type == "SYMBOLE" and self.courant.valeur in ("*", "/", "%"):
            op = self.avancer()
            g = Binaire(g, op.valeur, self.unaire(), ligne=op.ligne)
        return g

    def unaire(self) -> Noeud:
        if self.voit("SYMBOLE", "-"):
            ligne = self.avancer().ligne
            return Unaire("-", self.unaire(), ligne=ligne)
        return self.suffixe()

    def suffixe(self) -> Noeud:
        expr = self.primaire()
        while True:
            # Un « ( » ou « [ » en début de ligne commence une nouvelle instruction.
            if self.courant.saut_avant:
                break
            if self.voit("SYMBOLE", "("):
                ligne = self.avancer().ligne
                args = self.liste_expressions(")")
                expr = Appel(expr, args, ligne=ligne)
            elif self.voit("SYMBOLE", "["):
                ligne = self.avancer().ligne
                idx = self.expression()
                self.attend("SYMBOLE", "]", "pour fermer l'indice")
                expr = Indice(expr, idx, ligne=ligne)
            elif self.voit("SYMBOLE", "."):
                ligne = self.avancer().ligne
                cle = self.attend("NOM", contexte="après « . »").valeur
                expr = Indice(expr, Litteral(cle, ligne=ligne), ligne=ligne)
            else:
                break
        return expr

    def liste_expressions(self, fermeture: str) -> list[Noeud]:
        elements: list[Noeud] = []
        while not self.voit("SYMBOLE", fermeture):
            elements.append(self.expression())
            if not self.accepte("SYMBOLE", ","):
                break
        self.attend("SYMBOLE", fermeture)
        return elements

    def primaire(self) -> Noeud:
        j = self.courant
        if j.type in ("NOMBRE", "TEXTE"):
            self.avancer()
            return Litteral(j.valeur, ligne=j.ligne)
        if j.type == "NOM":
            self.avancer()
            return Variable(j.valeur, ligne=j.ligne)
        if j.type == "MOT":
            if j.valeur in ("vrai", "faux", "rien"):
                self.avancer()
                return Litteral({"vrai": True, "faux": False, "rien": None}[j.valeur],
                                ligne=j.ligne)
            if j.valeur == "fonction":
                self.avancer()
                return self.fonction_suite(None, j.ligne)
        if j.est("SYMBOLE", "("):
            self.avancer()
            e = self.expression()
            self.attend("SYMBOLE", ")", "pour fermer la parenthèse")
            return e
        if j.est("SYMBOLE", "["):
            self.avancer()
            return ListeLit(self.liste_expressions("]"), ligne=j.ligne)
        if j.est("SYMBOLE", "{"):
            self.avancer()
            paires = []
            while not self.voit("SYMBOLE", "}"):
                if self.courant.type == "NOM":   # {nom: 1} équivaut à {"nom": 1}
                    cle_j = self.avancer()
                    cle: Noeud = Litteral(cle_j.valeur, ligne=cle_j.ligne)
                else:
                    cle = self.expression()
                self.attend("SYMBOLE", ":", "entre la clé et la valeur")
                paires.append((cle, self.expression()))
                if not self.accepte("SYMBOLE", ","):
                    break
            self.attend("SYMBOLE", "}", "pour fermer le dictionnaire")
            return DicoLit(paires, ligne=j.ligne)
        raise ErreurSyntaxe(f"expression attendue, mais j'ai trouvé {self._decrire(j)}", j.ligne)


# ═══════════════════════════════════════════════════════════════════
#  4. Interprète : exécute l'arbre
# ═══════════════════════════════════════════════════════════════════

class Environnement:
    """Une portée : variables locales + lien vers la portée englobante."""

    def __init__(self, parent: Environnement | None = None):
        self.vars: dict[str, Any] = {}
        self.parent = parent

    def declarer(self, nom: str, valeur: Any) -> None:
        self.vars[nom] = valeur

    def trouver(self, nom: str) -> Environnement | None:
        env: Environnement | None = self
        while env is not None:
            if nom in env.vars:
                return env
            env = env.parent
        return None

    def lire(self, nom: str, ligne: int) -> Any:
        env = self.trouver(nom)
        if env is None:
            raise ErreurExecution(f"la variable « {nom} » n'existe pas "
                                  f"(déclare-la avec « soit {nom} = … »)", ligne)
        return env.vars[nom]

    def modifier(self, nom: str, valeur: Any, ligne: int) -> None:
        env = self.trouver(nom)
        if env is None:
            raise ErreurExecution(f"la variable « {nom} » n'existe pas "
                                  f"(déclare-la avec « soit {nom} = … »)", ligne)
        env.vars[nom] = valeur


# Signaux de contrôle (exceptions internes, jamais vues par l'utilisateur)
class _Retour(Exception):
    def __init__(self, valeur: Any):
        self.valeur = valeur

class _Arret(Exception):
    pass

class _Suite(Exception):
    pass


@dataclass
class Fonction:
    nom: str | None
    parametres: list[str]
    corps: list[Noeud]
    fermeture: Environnement

    def __repr__(self) -> str:
        return f"<fonction {self.nom or 'anonyme'}>"


@dataclass
class Native:
    nom: str
    code: Any

    def __repr__(self) -> str:
        return f"<fonction native {self.nom}>"


def nom_type(v: Any) -> str:
    if v is None:
        return "rien"
    if isinstance(v, bool):
        return "booléen"
    if isinstance(v, (int, float)):
        return "nombre"
    if isinstance(v, str):
        return "texte"
    if isinstance(v, list):
        return "liste"
    if isinstance(v, dict):
        return "dictionnaire"
    if isinstance(v, (Fonction, Native)):
        return "fonction"
    return "inconnu"


def en_texte(v: Any, imbrique: bool = False) -> str:
    if v is None:
        return "rien"
    if v is True:
        return "vrai"
    if v is False:
        return "faux"
    if isinstance(v, float):
        if v.is_integer() and abs(v) < 1e16:
            return str(int(v))
        return repr(v)
    if isinstance(v, str):
        return f'"{v}"' if imbrique else v
    if isinstance(v, list):
        return "[" + ", ".join(en_texte(e, True) for e in v) + "]"
    if isinstance(v, dict):
        return "{" + ", ".join(f"{en_texte(k, True)}: {en_texte(e, True)}"
                               for k, e in v.items()) + "}"
    return repr(v)


def est_vrai(v: Any) -> bool:
    """Seuls « faux » et « rien » sont faux ; tout le reste est vrai."""
    return v is not None and v is not False


class Interprete:
    def __init__(self, sortie=None, entree=None):
        self.sortie = sortie or (lambda texte: print(texte))
        self.entree = entree or input
        self.globales = Environnement()
        self.profondeur = 0
        sys.setrecursionlimit(max(sys.getrecursionlimit(), 20000))
        self._installer_natives()

    # ── fonctions fournies par le langage ─────────────────────────
    def _installer_natives(self) -> None:
        import math
        import random

        def verifie(condition: bool, message: str) -> None:
            if not condition:
                raise ErreurExecution(message)

        def est_nombre(v):
            return isinstance(v, (int, float)) and not isinstance(v, bool)

        def est_entier(v):
            return (isinstance(v, int) and not isinstance(v, bool)) or \
                (isinstance(v, float) and v.is_integer())

        def liste_(nom, l):
            verifie(isinstance(l, list), f"{nom}() attend une liste, pas un {nom_type(l)}")

        def texte_(nom, t):
            verifie(isinstance(t, str), f"{nom}() attend un texte, pas un {nom_type(t)}")

        def nombre_(nom, n):
            verifie(est_nombre(n), f"{nom}() attend un nombre, pas un {nom_type(n)}")

        def comparables(nom, l):
            verifie(all(est_nombre(e) for e in l) or all(isinstance(e, str) for e in l),
                    f"{nom}() ne peut comparer que des éléments du même type")

        def affiche(*args):
            self.sortie(" ".join(en_texte(a) for a in args))

        def saisis(question=""):
            return self.entree(en_texte(question))

        def longueur(x):
            if isinstance(x, (str, list, dict)):
                return len(x)
            raise ErreurExecution(f"longueur() n'accepte pas un {nom_type(x)}")

        def nombre(x):
            if est_nombre(x):
                return x
            if isinstance(x, bool):
                raise ErreurExecution("impossible de convertir un booléen en nombre")
            erreur = ErreurExecution(f"impossible de convertir {en_texte(x, True)} en nombre")
            if not isinstance(x, str):
                raise erreur
            try:
                f = float(x.strip())
            except ValueError:
                raise erreur
            verifie(math.isfinite(f), erreur.message)
            return int(f) if f.is_integer() else f

        def intervalle(a, b=None, pas=1):
            if b is None:
                a, b = 0, a
            verifie(all(est_entier(v) for v in (a, b, pas)), "intervalle() attend des nombres entiers")
            verifie(pas != 0, "le pas de intervalle() ne peut pas être 0")
            return list(range(int(a), int(b), int(pas)))

        def ajoute(l, valeur):
            liste_("ajoute", l)
            l.append(valeur)
            return l

        def retire(l, position=-1):
            liste_("retire", l)
            verifie(len(l) > 0, "impossible de retirer d'une liste vide")
            verifie(est_entier(position) and -len(l) <= position < len(l),
                    f"indice {en_texte(position)} hors limites (longueur {len(l)})")
            return l.pop(int(position))

        def cles(d):
            verifie(isinstance(d, dict), f"clés() attend un dictionnaire, pas un {nom_type(d)}")
            return list(d.keys())

        def contient(conteneur, valeur):
            if isinstance(conteneur, str):
                texte_("contient", valeur)
                return valeur in conteneur
            if isinstance(conteneur, list):
                return any(Interprete._egal(e, valeur) for e in conteneur)
            if isinstance(conteneur, dict):
                return valeur in conteneur
            raise ErreurExecution(f"contient() n'accepte pas un {nom_type(conteneur)}")

        def joint(l, separateur=""):
            liste_("joint", l)
            return en_texte(separateur).join(en_texte(e) for e in l)

        def decoupe(t, separateur=" "):
            texte_("découpe", t)
            texte_("découpe", separateur)
            verifie(separateur != "", "découpe() : le séparateur ne peut pas être vide")
            return t.split(separateur)

        def majuscules(t):
            texte_("majuscules", t)
            return t.upper()

        def minuscules(t):
            texte_("minuscules", t)
            return t.lower()

        def arrondi(x, chiffres=0):
            # 2.5 → 3 et -2.5 → -3 (pas l'arrondi « bancaire » de Python)
            nombre_("arrondi", x)
            verifie(est_entier(chiffres), "arrondi() attend un nombre entier de chiffres")
            f = 10 ** int(chiffres)
            r = math.copysign(math.floor(abs(x) * f + 0.5), x) / f
            r = r + 0.0  # -0.0 → 0.0
            return int(r) if r.is_integer() else r

        def racine(x):
            nombre_("racine", x)
            verifie(x >= 0, "racine() n'accepte pas un nombre négatif")
            r = math.sqrt(x)
            return int(r) if r.is_integer() else r

        def absolu(x):
            nombre_("absolu", x)
            return abs(x)

        def hasard(a, b):
            verifie(est_entier(a) and est_entier(b), "hasard() attend deux nombres entiers")
            verifie(a <= b, "hasard(a, b) demande a ≤ b")
            return random.randint(int(a), int(b))

        def extremum(nom, choix, args):
            l = args[0] if len(args) == 1 and isinstance(args[0], list) else list(args)
            verifie(len(l) > 0, f"{nom}() a besoin d'au moins une valeur")
            comparables(nom, l)
            return choix(l)

        def somme(l):
            liste_("somme", l)
            verifie(all(est_nombre(e) for e in l), "somme() n'additionne que des nombres")
            return sum(l)

        def applique(f, l):
            liste_("applique", l)
            return [self.appeler(f, [e], 0) for e in l]

        def filtre(f, l):
            liste_("filtre", l)
            return [e for e in l if est_vrai(self.appeler(f, [e], 0))]

        def trie(l):
            liste_("trie", l)
            comparables("trie", l)
            return sorted(l)

        natives = {
            "affiche": affiche,
            "saisis": saisis,
            "longueur": longueur,
            "texte": lambda x: en_texte(x),
            "nombre": nombre,
            "type": nom_type,
            "intervalle": intervalle,
            "ajoute": ajoute,
            "retire": retire,
            "clés": cles,
            "cles": cles,
            "contient": contient,
            "joint": joint,
            "découpe": decoupe,
            "decoupe": decoupe,
            "majuscules": majuscules,
            "minuscules": minuscules,
            "arrondi": arrondi,
            "racine": racine,
            "absolu": absolu,
            "hasard": hasard,
            "min": lambda *a: extremum("min", min, a),
            "max": lambda *a: extremum("max", max, a),
            "somme": somme,
            "applique": applique,
            "filtre": filtre,
            "trie": trie,
        }
        for nom, code in natives.items():
            self.globales.declarer(nom, Native(nom, code))

    # ── exécution ─────────────────────────────────────────────────
    def executer_source(self, source: str) -> Any:
        arbre = Analyseur(decouper(source)).programme()
        dernier = None
        try:
            for instr in arbre:
                dernier = self.executer(instr, self.globales)
        except _Retour:
            raise ErreurExecution("« retourne » utilisé en dehors d'une fonction")
        except (_Arret, _Suite):
            raise ErreurExecution("« arrête » ou « continue » utilisé en dehors d'une boucle")
        except RecursionError:
            self.profondeur = 0
            raise ErreurExecution("trop d'appels imbriqués (récursion infinie ?)")
        return dernier

    def executer_bloc(self, instrs: list[Noeud], env: Environnement) -> None:
        for instr in instrs:
            self.executer(instr, env)

    def executer(self, n: Noeud, env: Environnement) -> Any:
        if isinstance(n, ExprInstr):
            return self.evaluer(n.expression, env)
        if isinstance(n, Declaration):
            valeur = self.evaluer(n.valeur, env)
            env.declarer(n.nom, valeur)
            return None
        if isinstance(n, Affectation):
            return self.affecter(n, env)
        if isinstance(n, Si):
            branche = n.alors if est_vrai(self.evaluer(n.condition, env)) else n.sinon
            self.executer_bloc(branche, Environnement(env))
            return None
        if isinstance(n, TantQue):
            while est_vrai(self.evaluer(n.condition, env)):
                try:
                    self.executer_bloc(n.corps, Environnement(env))
                except _Arret:
                    break
                except _Suite:
                    continue
            return None
        if isinstance(n, Pour):
            iterable = self.evaluer(n.iterable, env)
            if isinstance(iterable, dict):
                iterable = list(iterable.keys())
            elif isinstance(iterable, str):
                iterable = list(iterable)
            elif isinstance(iterable, list):
                iterable = list(iterable)   # copie : modifier la liste pendant la boucle est sûr
            else:
                raise ErreurExecution(f"impossible de parcourir un {nom_type(iterable)}", n.ligne)
            for element in iterable:
                portee = Environnement(env)
                portee.declarer(n.variable, element)
                try:
                    self.executer_bloc(n.corps, portee)
                except _Arret:
                    break
                except _Suite:
                    continue
            return None
        if isinstance(n, Retourne):
            raise _Retour(None if n.valeur is None else self.evaluer(n.valeur, env))
        if isinstance(n, Arrete):
            raise _Arret()
        if isinstance(n, Continue):
            raise _Suite()
        raise ErreurExecution(f"instruction inconnue {type(n).__name__}", n.ligne)

    def affecter(self, n: Affectation, env: Environnement) -> None:
        valeur = self.evaluer(n.valeur, env)
        if n.op != "=":
            actuelle = self.evaluer(n.cible, env)
            valeur = self.operation(actuelle, n.op[0], valeur, n.ligne)
        if isinstance(n.cible, Variable):
            env.modifier(n.cible.nom, valeur, n.ligne)
        else:
            assert isinstance(n.cible, Indice)
            objet = self.evaluer(n.cible.objet, env)
            cle = self.evaluer(n.cible.indice, env)
            if isinstance(objet, list):
                objet[self.position(objet, cle, n.ligne)] = valeur
            elif isinstance(objet, dict):
                objet[cle] = valeur
            else:
                raise ErreurExecution(f"impossible de modifier un élément d'un {nom_type(objet)}",
                                      n.ligne)

    def position(self, sequence: list | str, i: Any, ligne: int) -> int:
        if not isinstance(i, int) or isinstance(i, bool):
            raise ErreurExecution(f"un indice doit être un nombre entier, pas un {nom_type(i)}", ligne)
        if not -len(sequence) <= i < len(sequence):
            raise ErreurExecution(f"indice {i} hors limites (longueur {len(sequence)})", ligne)
        return i

    def evaluer(self, n: Noeud, env: Environnement) -> Any:
        if isinstance(n, Litteral):
            return n.valeur
        if isinstance(n, Variable):
            return env.lire(n.nom, n.ligne)
        if isinstance(n, Logique):
            g = self.evaluer(n.gauche, env)
            if n.op == "et":
                return self.evaluer(n.droite, env) if est_vrai(g) else g
            return g if est_vrai(g) else self.evaluer(n.droite, env)
        if isinstance(n, Unaire):
            v = self.evaluer(n.operande, env)
            if n.op == "non":
                return not est_vrai(v)
            if not isinstance(v, (int, float)) or isinstance(v, bool):
                raise ErreurExecution(f"impossible de rendre négatif un {nom_type(v)}", n.ligne)
            return -v
        if isinstance(n, Binaire):
            return self.operation(self.evaluer(n.gauche, env), n.op,
                                  self.evaluer(n.droite, env), n.ligne)
        if isinstance(n, ListeLit):
            return [self.evaluer(e, env) for e in n.elements]
        if isinstance(n, DicoLit):
            return {self.evaluer(k, env): self.evaluer(v, env) for k, v in n.paires}
        if isinstance(n, Indice):
            objet = self.evaluer(n.objet, env)
            cle = self.evaluer(n.indice, env)
            if isinstance(objet, (list, str)):
                return objet[self.position(objet, cle, n.ligne)]
            if isinstance(objet, dict):
                if cle not in objet:
                    raise ErreurExecution(f"la clé {en_texte(cle, True)} n'existe pas", n.ligne)
                return objet[cle]
            raise ErreurExecution(f"impossible d'indexer un {nom_type(objet)}", n.ligne)
        if isinstance(n, FonctionLit):
            return Fonction(n.nom, n.parametres, n.corps, env)
        if isinstance(n, Appel):
            f = self.evaluer(n.fonction, env)
            args = [self.evaluer(a, env) for a in n.arguments]
            return self.appeler(f, args, n.ligne)
        raise ErreurExecution(f"expression inconnue {type(n).__name__}", n.ligne)

    def appeler(self, f: Any, args: list[Any], ligne: int) -> Any:
        if isinstance(f, Native):
            try:
                return f.code(*args)
            except ErreurExecution as e:
                e.ligne = e.ligne or ligne
                raise
            except TypeError:
                raise ErreurExecution(f"mauvais arguments pour {f.nom}()", ligne)
            except (ValueError, AttributeError) as e:
                raise ErreurExecution(f"{f.nom}() : {e}", ligne)
        if not isinstance(f, Fonction):
            raise ErreurExecution(f"un {nom_type(f)} n'est pas une fonction", ligne)
        if len(args) != len(f.parametres):
            raise ErreurExecution(
                f"{f.nom or 'la fonction'}() attend {len(f.parametres)} argument(s), "
                f"mais en a reçu {len(args)}", ligne)
        self.profondeur += 1
        if self.profondeur > 400:
            self.profondeur = 0
            raise ErreurExecution("trop d'appels imbriqués (récursion infinie ?)", ligne)
        portee = Environnement(f.fermeture)
        for nom, valeur in zip(f.parametres, args):
            portee.declarer(nom, valeur)
        try:
            self.executer_bloc(f.corps, portee)
        except _Retour as r:
            return r.valeur
        except (_Arret, _Suite):
            raise ErreurExecution("« arrête » ou « continue » utilisé en dehors d'une boucle", ligne)
        finally:
            self.profondeur = max(0, self.profondeur - 1)
        return None

    def operation(self, a: Any, op: str, b: Any, ligne: int) -> Any:
        if op == "==":
            return self._egal(a, b)
        if op == "!=":
            return not self._egal(a, b)

        nombres = all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (a, b))
        textes = isinstance(a, str) and isinstance(b, str)

        if op == "+":
            if nombres or textes:
                return a + b
            if isinstance(a, list) and isinstance(b, list):
                return a + b
            if isinstance(a, str) or isinstance(b, str):
                raise ErreurExecution(
                    f"impossible d'ajouter un {nom_type(a)} et un {nom_type(b)} "
                    f"(astuce : utilise texte(…) pour convertir)", ligne)
        elif op == "*" and isinstance(a, (str, list)) and isinstance(b, int) and not isinstance(b, bool):
            return a * b
        elif op in ("<", ">", "<=", ">=") and (nombres or textes):
            return {"<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b}[op]
        elif nombres:
            if op == "-":
                return a - b
            if op == "*":
                return a * b
            if op in ("/", "%") and b == 0:
                raise ErreurExecution("division par zéro", ligne)
            if op == "/":
                r = a / b
                return int(r) if r.is_integer() else r
            if op == "%":
                return a % b
        raise ErreurExecution(f"opération « {op} » impossible entre un {nom_type(a)} "
                              f"et un {nom_type(b)}", ligne)

    @staticmethod
    def _egal(a: Any, b: Any) -> bool:
        if isinstance(a, bool) != isinstance(b, bool):
            return False
        return a == b


# ═══════════════════════════════════════════════════════════════════
#  5. Point d'entrée : fichier ou invite interactive
# ═══════════════════════════════════════════════════════════════════

def repl() -> None:
    print("Plume 0.1 — tape du code, « quitter » pour sortir.")
    interp = Interprete()
    tampon: list[str] = []
    while True:
        try:
            ligne = input("... " if tampon else "plume> ")
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if not tampon and ligne.strip() == "quitter":
            return
        tampon.append(ligne)
        source = "\n".join(tampon)
        try:
            resultat = interp.executer_source(source)
            if resultat is not None:
                print(en_texte(resultat, True))
            tampon = []
        except ErreurSyntaxe as e:
            if "bloc non fermé" in e.message or "fin du fichier" in e.message:
                continue   # instruction incomplète : on lit la ligne suivante
            print(f"Erreur de syntaxe — {e}")
            tampon = []
        except ErreurExecution as e:
            print(f"Erreur — {e}")
            tampon = []


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        repl()
        return 0
    try:
        with open(argv[1], encoding="utf-8") as f:
            source = f.read()
    except OSError as e:
        print(f"Impossible d'ouvrir {argv[1]} : {e.strerror}", file=sys.stderr)
        return 1
    try:
        Interprete().executer_source(source)
    except ErreurSyntaxe as e:
        print(f"Erreur de syntaxe — {e}", file=sys.stderr)
        return 1
    except ErreurExecution as e:
        print(f"Erreur — {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
