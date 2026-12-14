# Plume 🪶

Un petit langage de programmation aux **mots-clés français**, interprété en Python (aucune dépendance).

```
python3 plume.py                       # invite interactive
python3 plume.py exemples/bonjour.plm  # exécuter un programme
python3 -m unittest test_plume test_parite   # tests
```

## Éditeur dans le navigateur (iPhone)

`web/index.html` est un éditeur complet qui fonctionne hors ligne : coloration syntaxique,
barre de touches rapides (`si`, `pour`, `( )`, `" "`…), indentation automatique,
vérification de la syntaxe en direct, console avec `saisis()`, bouton Arrêter, programmes
enregistrés dans le navigateur, exemples et aide. Ouvre-le simplement dans Safari.

Il utilise `web/plume.js`, un portage JavaScript de l'interprète. `test_parite.py` vérifie que
les deux versions donnent exactement les mêmes résultats et les mêmes erreurs
(`node web/cli.js programme.plm` exécute un programme avec la version JavaScript).

## Aperçu

```plume
# Variables
soit nom = "Ada"
soit age = 36
age += 1

# Conditions (« sinon si » partage le même « fin »)
si age >= 18 et nom != "" alors
    affiche(nom, "est majeure")
sinon
    affiche("mineure")
fin

# Boucles
tant que age < 40 faire
    age += 1
fin

pour i dans intervalle(5) faire     # 0, 1, 2, 3, 4
    si i == 3 alors arrête fin       # existe aussi : continue
    affiche(i)
fin

# Fonctions (récursion, fermetures, fonctions anonymes)
fonction carre(x)
    retourne x * x
fin
soit doubles = applique(fonction(x) retourne x * 2 fin, [1, 2, 3])

# Listes et dictionnaires
soit l = [1, 2, 3]
l[0] = 10
soit planete = {nom: "Mars", lunes: 2}
planete.lunes += 1
affiche(planete["nom"])
```

## Référence

| Élément | Syntaxe |
|---|---|
| Valeurs | `12`, `3.5`, `"texte"`, `vrai`, `faux`, `rien`, `[…]`, `{clé: valeur}` |
| Opérateurs | `+ - * / %`, `== != < > <= >=`, `et ou non` |
| Déclaration / affectation | `soit x = …`, `x = …`, `x += …`, `x -= …` |
| Blocs | `si … alors … sinon si … sinon … fin`, `tant que … faire … fin`, `pour x dans … faire … fin` |
| Fonctions | `fonction nom(a, b) … fin`, `retourne …`, `fonction(x) … fin` (anonyme) |
| Commentaires | `# jusqu'à la fin de la ligne` |

Seuls `faux` et `rien` sont faux ; tout le reste (0, `""`, `[]`…) est vrai.
Chaque bloc (`si`, `tant que`, `pour`, fonction) a sa propre portée.

**Fonctions intégrées :** `affiche`, `saisis`, `longueur`, `texte`, `nombre`, `type`,
`intervalle`, `ajoute`, `retire`, `clés`, `contient`, `joint`, `découpe`, `majuscules`,
`minuscules`, `arrondi`, `racine`, `absolu`, `hasard`, `min`, `max`, `somme`,
`applique`, `filtre`, `trie`.

## Comment ça marche

Tout est dans `plume.py`, en quatre étages :

1. **Lexeur** (`decouper`) : texte → jetons (nombres, textes, noms, mots-clés, symboles).
2. **Analyseur** (`Analyseur`) : jetons → arbre syntaxique, par descente récursive
   (une méthode par niveau de priorité : `ou` → `et` → `non` → comparaison → somme → produit → unaire → suffixe).
3. **Arbre** : une dataclass par construction (`Si`, `Pour`, `Appel`, `Binaire`…).
4. **Interprète** (`Interprete`) : parcourt l'arbre. Les portées sont des `Environnement`
   chaînés, ce qui permet les fermetures. `retourne`/`arrête`/`continue` voyagent sous forme
   d'exceptions internes.

Les erreurs sont en français et indiquent la ligne, par exemple :
`Ligne 2 : la variable « b » n'existe pas (déclare-la avec « soit b = … »)`.
