// Tests de l'ECS : node --test labs/ecs/
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { World, defineComponent, entityIndex, entityGeneration } from './ecs.js';

const Pos = defineComponent('Position', { x: 'f32', y: 'f32' });
const Vel = defineComponent('Vitesse', { x: 'f32', y: 'f32' });
const Tag = defineComponent('Tag');

test('créer, lire, écrire', () => {
  const w = new World();
  const e = w.create([Pos]);
  assert.ok(w.isAlive(e));
  assert.deepEqual(w.get(e, Pos), { x: 0, y: 0 });
  w.set(e, Pos, { x: 3, y: 4 });
  assert.deepEqual(w.get(e, Pos), { x: 3, y: 4 });
  assert.equal(w.get(e, Vel), undefined);
});

test('ajouter et retirer garde les données', () => {
  const w = new World();
  const e = w.create([Pos]);
  w.set(e, Pos, { x: 1, y: 2 });
  w.add(e, Vel, { x: 5, y: 6 });
  w.add(e, Tag);
  assert.deepEqual(w.get(e, Pos), { x: 1, y: 2 });
  assert.deepEqual(w.get(e, Vel), { x: 5, y: 6 });
  assert.ok(w.has(e, Tag));
  w.remove(e, Vel);
  assert.ok(!w.has(e, Vel));
  assert.deepEqual(w.get(e, Pos), { x: 1, y: 2 });
});

test('le swap-remove met à jour l’entité déplacée', () => {
  const w = new World();
  const ents = [];
  for (let i = 0; i < 10; i++) {
    const e = w.create([Pos]);
    w.set(e, Pos, { x: i, y: -i });
    ents.push(e);
  }
  w.destroy(ents[2]);
  w.add(ents[5], Vel);
  for (let i = 0; i < 10; i++) {
    if (i === 2) continue;
    assert.deepEqual(w.get(ents[i], Pos), { x: i, y: -i }, `entité ${i}`);
  }
});

test('les générations invalident les anciennes références', () => {
  const w = new World();
  const a = w.create([Pos]);
  w.destroy(a);
  const b = w.create([Pos]);
  assert.equal(entityIndex(a), entityIndex(b));
  assert.equal(entityGeneration(b), entityGeneration(a) + 1);
  assert.ok(!w.isAlive(a));
  assert.ok(w.isAlive(b));
  assert.equal(w.destroy(a), false);
  assert.ok(w.isAlive(b));
});

test('requêtes avec all et none, mises à jour quand un archetype apparaît', () => {
  const w = new World();
  const moving = w.query([Pos, Vel]);
  const still = w.query([Pos], [Vel]);
  w.create([Pos]);
  w.create([Pos, Vel]);
  w.create([Pos, Vel, Tag]);
  assert.equal(moving.count(), 2);
  assert.equal(still.count(), 1);
});

test('croissance des colonnes au-delà de la capacité initiale', () => {
  const w = new World();
  const ents = [];
  for (let i = 0; i < 1000; i++) ents.push(w.create([Pos], (a, r) => { a.get(Pos).x[r] = i; }));
  assert.equal(w.get(ents[999], Pos).x, 999);
  assert.equal(w.get(ents[0], Pos).x, 0);
});

test('les commandes différées s’appliquent entre les systèmes', () => {
  const w = new World();
  const q = w.query([Pos]);
  for (let i = 0; i < 100; i++) w.create([Pos], (a, r) => { a.get(Pos).x[r] = i; });
  let seen = 0;
  w.system('détruit les pairs', (world) => {
    for (const a of q) {
      const x = a.get(Pos).x;
      for (let r = 0; r < a.count; r++) if (x[r] % 2 === 0) world.cmd.destroy(a.entities[r]);
    }
  });
  w.system('compte', () => { seen = q.count(); });
  w.step(1 / 60);
  assert.equal(seen, 50);
  assert.equal(w.alive, 50);
});

test('stress : opérations aléatoires cohérentes avec un modèle simple', () => {
  const w = new World();
  const model = new Map(); // entité -> { pos, vel? }
  let seed = 42;
  const rnd = () => ((seed = (seed * 1103515245 + 12345) >>> 0) / 2 ** 32);
  for (let step = 0; step < 20000; step++) {
    const keys = [...model.keys()];
    const r = rnd();
    if (r < 0.4 || keys.length === 0) {
      const e = w.create([Pos]);
      const x = Math.floor(rnd() * 1000);
      w.set(e, Pos, { x, y: x + 1 });
      model.set(e, { x, vel: false });
    } else {
      const e = keys[Math.floor(rnd() * keys.length)];
      if (r < 0.6) { w.destroy(e); model.delete(e); }
      else if (r < 0.8) { w.add(e, Vel); model.get(e).vel = true; }
      else { w.remove(e, Vel); model.get(e).vel = false; }
    }
  }
  assert.equal(w.alive, model.size);
  for (const [e, m] of model) {
    assert.deepEqual(w.get(e, Pos), { x: m.x, y: m.x + 1 });
    assert.equal(w.has(e, Vel), m.vel);
  }
});
