// ECS à base d'archetypes, données en colonnes (Structure of Arrays).
//
// - Une entité est un entier 32 bits : 20 bits d'index + 12 bits de génération.
//   Quand une entité meurt, son index est recyclé avec une génération +1 :
//   les anciennes références deviennent invalides au lieu de viser une autre entité.
// - Un archetype regroupe toutes les entités qui ont exactement les mêmes composants.
//   Chaque champ de chaque composant est un tableau typé contigu (Float32Array…).
// - Une requête garde en cache la liste des archetypes qui lui correspondent.
//   Les systèmes bouclent directement sur les colonnes : c'est ce qui rend l'ECS rapide.
// - Les changements de structure (créer, détruire, ajouter ou retirer un composant)
//   pendant une itération passent par world.cmd, appliqué entre deux systèmes.

const TYPES = {
  f32: Float32Array, f64: Float64Array,
  i8: Int8Array, i16: Int16Array, i32: Int32Array,
  u8: Uint8Array, u16: Uint16Array, u32: Uint32Array,
};

const INDEX_BITS = 20;
const INDEX_MASK = (1 << INDEX_BITS) - 1;
const GEN_MASK = (1 << (32 - INDEX_BITS)) - 1;
export const MAX_ENTITIES = 1 << INDEX_BITS;

let nextComponentId = 0;

/** Déclare un composant. Sans schéma, c'est un « tag » (aucune donnée). */
export function defineComponent(name, schema = {}) {
  const fields = Object.entries(schema).map(([key, type]) => {
    const Ctor = TYPES[type];
    if (!Ctor) throw new Error(`Type « ${type} » inconnu pour ${name}.${key}`);
    return { key, Ctor };
  });
  return Object.freeze({ id: nextComponentId++, name, fields, isTag: fields.length === 0 });
}

export const entityIndex = (e) => e & INDEX_MASK;
export const entityGeneration = (e) => (e >>> INDEX_BITS) & GEN_MASK;

function hasBit(mask, id) {
  const w = id >>> 5;
  return w < mask.length && (mask[w] & (1 << (id & 31))) !== 0;
}

function makeMask(components) {
  let max = 0;
  for (const c of components) max = Math.max(max, c.id);
  const mask = new Uint32Array((max >>> 5) + 1);
  for (const c of components) mask[c.id >>> 5] |= 1 << (c.id & 31);
  return mask;
}

function containsAll(mask, needed) {
  for (let i = 0; i < needed.length; i++) {
    if (needed[i] === 0) continue;
    if (i >= mask.length || (mask[i] & needed[i]) !== needed[i]) return false;
  }
  return true;
}

function containsAny(mask, other) {
  const n = Math.min(mask.length, other.length);
  for (let i = 0; i < n; i++) if (mask[i] & other[i]) return true;
  return false;
}

export class Archetype {
  constructor(id, components, capacity = 64) {
    this.id = id;
    this.components = components; // triés par id
    this.key = components.map((c) => c.id).join(',');
    this.mask = makeMask(components);
    this.count = 0;
    this.capacity = capacity;
    this.entities = new Uint32Array(capacity);
    this.stores = new Map(); // id de composant -> { champ: tableau typé }
    for (const c of components) {
      if (c.isTag) continue;
      const store = {};
      for (const f of c.fields) store[f.key] = new f.Ctor(capacity);
      this.stores.set(c.id, store);
    }
    this.edgeAdd = new Map(); // id de composant -> archetype voisin
    this.edgeRemove = new Map();
  }

  has(component) { return hasBit(this.mask, component.id); }

  /** Colonnes d'un composant : { x: Float32Array, y: Float32Array… }. À relire après une croissance. */
  get(component) { return this.stores.get(component.id); }

  get name() { return this.components.map((c) => c.name).join(' · ') || '(vide)'; }

  _grow() {
    const cap = this.capacity * 2;
    const ents = new Uint32Array(cap);
    ents.set(this.entities);
    this.entities = ents;
    for (const store of this.stores.values()) {
      for (const key in store) {
        const old = store[key];
        const arr = new old.constructor(cap);
        arr.set(old);
        store[key] = arr;
      }
    }
    this.capacity = cap;
  }

  _push(entity) {
    if (this.count === this.capacity) this._grow();
    const row = this.count++;
    this.entities[row] = entity;
    for (const store of this.stores.values()) for (const key in store) store[key][row] = 0;
    return row;
  }

  /** Retire une ligne en y déplaçant la dernière. Renvoie l'entité déplacée, ou -1. */
  _swapRemove(row) {
    const last = --this.count;
    if (row === last) return -1;
    const moved = this.entities[last];
    this.entities[row] = moved;
    for (const store of this.stores.values()) for (const key in store) store[key][row] = store[key][last];
    return moved;
  }
}

export class Query {
  constructor(all, none) {
    this.all = makeMask(all);
    this.none = none.length ? makeMask(none) : null;
    this.archetypes = [];
  }

  _match(arch) {
    return containsAll(arch.mask, this.all) && !(this.none && containsAny(arch.mask, this.none));
  }

  /** Nombre total d'entités correspondantes. */
  count() {
    let n = 0;
    for (const a of this.archetypes) n += a.count;
    return n;
  }

  /** Parcourt les archetypes non vides. Le corps de la boucle travaille sur les colonnes. */
  *[Symbol.iterator]() {
    for (const a of this.archetypes) if (a.count > 0) yield a;
  }
}

/** File de changements de structure, appliquée par world.flush(). */
class CommandBuffer {
  constructor(world) { this.world = world; this.ops = []; }
  create(components, init) { this.ops.push(0, components, init); }
  destroy(e) { this.ops.push(1, e, null); }
  add(e, component, values) { this.ops.push(2, e, [component, values]); }
  remove(e, component) { this.ops.push(3, e, component); }
  get size() { return this.ops.length / 3; }
}

export class World {
  constructor() {
    this.generation = new Uint16Array(MAX_ENTITIES);
    this.archOf = new Int32Array(MAX_ENTITIES).fill(-1); // id d'archetype, -1 = mort
    this.rowOf = new Uint32Array(MAX_ENTITIES);
    this.free = new Uint32Array(MAX_ENTITIES);
    this.freeCount = 0;
    this.nextIndex = 0;
    this.alive = 0;
    this.archetypes = [];
    this.byKey = new Map();
    this.queries = [];
    this.systems = [];
    this.cmd = new CommandBuffer(this);
    this.root = this._archetype([]);
  }

  // --- Entités -------------------------------------------------------------

  /** Crée une entité. init(arch, row), facultatif, remplit directement les colonnes. */
  create(components = [], init) {
    let index;
    if (this.freeCount > 0) index = this.free[--this.freeCount];
    else {
      if (this.nextIndex >= MAX_ENTITIES) throw new Error('Trop d’entités');
      index = this.nextIndex++;
    }
    const e = ((this.generation[index] << INDEX_BITS) | index) >>> 0;
    const arch = this._archetype(components);
    const row = arch._push(e);
    this.archOf[index] = arch.id;
    this.rowOf[index] = row;
    this.alive++;
    if (init) init(arch, row);
    return e;
  }

  isAlive(e) {
    const i = e & INDEX_MASK;
    return this.archOf[i] !== -1 && this.generation[i] === ((e >>> INDEX_BITS) & GEN_MASK);
  }

  destroy(e) {
    if (!this.isAlive(e)) return false;
    const i = e & INDEX_MASK;
    this._detach(this.archetypes[this.archOf[i]], this.rowOf[i]);
    this.archOf[i] = -1;
    this.generation[i] = (this.generation[i] + 1) & GEN_MASK;
    this.free[this.freeCount++] = i;
    this.alive--;
    return true;
  }

  // --- Composants ------------------------------------------------------------

  has(e, component) {
    return this.isAlive(e) && this.archetypes[this.archOf[e & INDEX_MASK]].has(component);
  }

  add(e, component, values) {
    if (!this.isAlive(e)) return false;
    const i = e & INDEX_MASK;
    const from = this.archetypes[this.archOf[i]];
    if (!from.has(component)) {
      let to = from.edgeAdd.get(component.id);
      if (!to) {
        to = this._archetype([...from.components, component]);
        from.edgeAdd.set(component.id, to);
        to.edgeRemove.set(component.id, from);
      }
      this._move(i, from, to);
    }
    if (values) this.set(e, component, values);
    return true;
  }

  remove(e, component) {
    if (!this.isAlive(e)) return false;
    const i = e & INDEX_MASK;
    const from = this.archetypes[this.archOf[i]];
    if (!from.has(component)) return false;
    let to = from.edgeRemove.get(component.id);
    if (!to) {
      to = this._archetype(from.components.filter((c) => c !== component));
      from.edgeRemove.set(component.id, to);
      to.edgeAdd.set(component.id, from);
    }
    this._move(i, from, to);
    return true;
  }

  /** Lit un composant dans un objet simple (pratique, pas pour les boucles chaudes). */
  get(e, component) {
    if (!this.has(e, component)) return undefined;
    const i = e & INDEX_MASK;
    const store = this.archetypes[this.archOf[i]].get(component);
    const out = {};
    if (store) for (const key in store) out[key] = store[key][this.rowOf[i]];
    return out;
  }

  set(e, component, values) {
    if (!this.has(e, component)) return false;
    const i = e & INDEX_MASK;
    const store = this.archetypes[this.archOf[i]].get(component);
    if (store) for (const key in values) if (key in store) store[key][this.rowOf[i]] = values[key];
    return true;
  }

  // --- Requêtes, systèmes, commandes ----------------------------------------------

  query(all, none = []) {
    const q = new Query(all, none);
    for (const a of this.archetypes) if (q._match(a)) q.archetypes.push(a);
    this.queries.push(q);
    return q;
  }

  /** Ajoute un système à la suite. fn(world, dt). */
  system(name, fn) {
    this.systems.push({ name, fn, ms: 0 });
    return this;
  }

  /** Exécute tous les systèmes dans l'ordre et applique les commandes après chacun. */
  step(dt) {
    for (const s of this.systems) {
      const t0 = performance.now();
      s.fn(this, dt);
      this.flush();
      const ms = performance.now() - t0;
      s.ms = s.ms * 0.9 + ms * 0.1; // moyenne glissante
    }
  }

  flush() {
    const ops = this.cmd.ops;
    for (let k = 0; k < ops.length; k += 3) {
      const a = ops[k + 1], b = ops[k + 2];
      switch (ops[k]) {
        case 0: this.create(a, b); break;
        case 1: this.destroy(a); break;
        case 2: this.add(a, b[0], b[1]); break;
        case 3: this.remove(a, b); break;
      }
    }
    ops.length = 0;
  }

  // --- Interne ---------------------------------------------------------------

  _archetype(components) {
    const sorted = [...new Set(components)].sort((a, b) => a.id - b.id);
    const key = sorted.map((c) => c.id).join(',');
    let arch = this.byKey.get(key);
    if (arch) return arch;
    arch = new Archetype(this.archetypes.length, sorted);
    this.archetypes.push(arch);
    this.byKey.set(key, arch);
    for (const q of this.queries) if (q._match(arch)) q.archetypes.push(arch);
    return arch;
  }

  _detach(arch, row) {
    const moved = arch._swapRemove(row);
    if (moved !== -1) this.rowOf[moved & INDEX_MASK] = row;
  }

  _move(index, from, to) {
    const oldRow = this.rowOf[index];
    const newRow = to._push(from.entities[oldRow]);
    for (const [id, src] of from.stores) {
      const dst = to.stores.get(id);
      if (!dst) continue;
      for (const key in src) dst[key][newRow] = src[key][oldRow];
    }
    this._detach(from, oldRow);
    this.archOf[index] = to.id;
    this.rowOf[index] = newRow;
  }
}
