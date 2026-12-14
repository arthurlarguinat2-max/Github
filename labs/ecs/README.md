# ECS à archetypes + démo de particules

Laboratoire indépendant du jeu (Godot ignore ce dossier grâce à `labs/.gdignore`).

- `ecs.js` : le moteur ECS (aucune dépendance).
  - Entités sur 32 bits : 20 bits d'index + 12 bits de génération (références périmées détectées).
  - Archetypes en colonnes de tableaux typés (`Float32Array`…), suppression par *swap-remove*.
  - Graphe d'archetypes (`edgeAdd` / `edgeRemove`) pour ajouter ou retirer un composant sans recherche.
  - Requêtes `all` / `none` mises en cache, mises à jour quand un archetype apparaît.
  - `world.cmd` : changements de structure différés, appliqués entre deux systèmes.
  - `world.system(nom, fn)` + `world.step(dt)` : ordonnanceur avec temps moyen par système.
- `demo.js` + `index.html` : jusqu'à 300 000 particules rendues en WebGL2, pilotées au doigt.
- `ecs.test.mjs` : tests (`node --test` dans ce dossier).

## Utilisation

```js
import { World, defineComponent } from './ecs.js';

const Pos = defineComponent('Position', { x: 'f32', y: 'f32' });
const Vel = defineComponent('Vitesse', { x: 'f32', y: 'f32' });

const world = new World();
const moving = world.query([Pos, Vel]);
world.create([Pos, Vel], (a, r) => { a.get(Vel).x[r] = 10; });

world.system('Mouvement', (w, dt) => {
  for (const a of moving) {
    const p = a.get(Pos), v = a.get(Vel);
    for (let r = 0; r < a.count; r++) { p.x[r] += v.x[r] * dt; p.y[r] += v.y[r] * dt; }
  }
});

world.step(1 / 60);
```

Lancer la démo en local : `python3 -m http.server` dans ce dossier, puis ouvrir http://localhost:8000.
