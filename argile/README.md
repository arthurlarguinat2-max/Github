# Argile — sculpture 3D à l'Apple Pencil

Petit jeu de modelage 3D pour iPad : une boule d'argile virtuelle à sculpter
avec l'Apple Pencil. Une seule page web (`index.html`, Three.js r128), sans
installation.

## Jouer

- Ouvre `index.html` dans Safari sur l'iPad (ou héberge le dossier, par ex. GitHub Pages),
  puis **Partager → Sur l'écran d'accueil** pour l'avoir en plein écran comme une app.
- Il faut une connexion la première fois (le moteur 3D vient de cdnjs).

## Commandes

| Geste | Action |
|---|---|
| Apple Pencil sur l'argile | Sculpter — la pression règle la force (et la taille, réglable) |
| Pencil hors de l'argile / 1 doigt | Tourner autour de la sculpture |
| 2 doigts | Pincer pour zoomer, glisser pour déplacer |
| Tape 2 doigts / 3 doigts | Annuler / rétablir |
| Survol du Pencil (iPad compatibles) | Cercle d'aperçu du pinceau |
| Souris | Clic gauche sculpte, clic droit tourne, molette zoome, 1–7 outils, X symétrie, Ctrl+Z |

Outils : Gonfler, Creuser, Lisser, Aplatir, Tirer, Pincer, Peindre.
Options : symétrie gauche-droite, matière (argile, céramique, métal),
« Plus de détails » (40 962 points), sculpter au doigt, export `.obj` avec couleurs.

## Défis

Six formes fantômes à reproduire (œuf, poire, bonhomme de neige, haltère,
champignon, tête de chat). Le score compare la surface sculptée à la forme cible
(champ de distance) : 50 % = ★, 70 % = ★★, 82 % = ★★★. Les records et la
sculpture libre sont gardés dans le navigateur (localStorage).
