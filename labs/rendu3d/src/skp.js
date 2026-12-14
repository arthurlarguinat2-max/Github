// Lecture expérimentale des fichiers SketchUp .skp récents (format 2021 et plus).
//
// Format déduit par analyse d'un fichier SketchUp 2026 (iPad) :
// - en-tête UTF-16 « SketchUp Model {version} », puis une archive zip ;
// - la géométrie est dans model.dat : un arbre de blocs (u16 étiquette, u32 longueur, contenu) ;
// - identifiant d'une entité : entier little-endian de longueur variable (0x07d0 > 0x05dc > 0x05de) ;
// - 0x1389 > 0x09c4 sommets (0x09c5 : 3 doubles en pouces) ;
// - 0x138a > 0x0bb8 arêtes (0x0bb9, 0x0bba : sommets) ;
// - 0x138b > 0x0dac faces : 0x0dad plan, 0x0dae > 0x1194 boucles d'arêtes orientées
//   (0x0fa0 : 0x0fa1 arête, 0x0fa2 sens), 0x07d1 matériau recto, 0x0daf matériau verso ;
// - 0x138c (groupes) et 0x138d (composants) : instances 0x1964, transformation 0x1966 (13 doubles),
//   définition 0x1967 (= identifiant des entités 0x1388 de la définition) ;
// - 0x1f9 > 0x1770 > 0x1771 > 0x157c définitions (0x157e nom) ; 0x1f6 entités du modèle ; 0x1f7 matériaux.
import { Group, Mesh, BufferGeometry, Float32BufferAttribute, MeshStandardMaterial, Matrix4, Vector3, Vector2, Color, ShapeUtils } from 'three';
import { unzipSync } from 'three/examples/jsm/libs/fflate.module.js';

const INCH = 0.0254;
const utf8 = new TextDecoder();

class Node {
  constructor(view, tag, a, b) { this.v = view; this.tag = tag; this.a = a; this.b = b; }

  kids() {
    if (this._kids !== undefined) return this._kids;
    this._kids = parseSeq(this.v, this.a, this.b) ?? [];
    return this._kids;
  }

  get(tag) { return this.kids().find((k) => k.tag === tag) ?? null; }
  all(tag) { return this.kids().filter((k) => k.tag === tag); }
  bytes() { return new Uint8Array(this.v.buffer, this.v.byteOffset + this.a, this.b - this.a); }
  text() { return utf8.decode(this.bytes()); }

  int() {
    let n = 0;
    for (let i = this.b - 1; i >= this.a; i--) n = n * 256 + this.v.getUint8(i);
    return n;
  }

  doubles() {
    const out = [];
    for (let o = this.a; o + 8 <= this.b; o += 8) out.push(this.v.getFloat64(o, true));
    return out;
  }

  eid() {
    let h = this.get(0x07d0);
    h = h ? h.get(0x05dc) : this.get(0x05dc);
    h = h ? h.get(0x05de) : null;
    return h ? h.int() : null;
  }

  attr(tag) {
    const h = this.get(0x07d0);
    const k = h ? h.get(tag) : null;
    return k ? k.int() : null;
  }
}

function parseSeq(view, a, b) {
  if (b - a < 6) return null;
  const out = [];
  let o = a;
  while (o < b) {
    if (o + 6 > b) return null;
    const tag = view.getUint16(o, true), len = view.getUint32(o + 2, true);
    if (o + 6 + len > b) return null;
    out.push(new Node(view, tag, o + 6, o + 6 + len));
    o += 6 + len;
  }
  return o === b ? out : null;
}

function materialColors(files) {
  const cols = new Map();
  for (const [path, data] of Object.entries(files)) {
    if (!path.endsWith('material.xml')) continue;
    const x = utf8.decode(data);
    const g = (k, d = '0') => (new RegExp(`\\b${k}="([^"]*)"`).exec(x) || [0, d])[1];
    const entry = {
      color: new Color(+g('colorRed', 200) / 255, +g('colorGreen', 200) / 255, +g('colorBlue', 200) / 255),
      alpha: g('useTrans') === '1' ? +g('trans', 1) : 1,
    };
    const name = g('name', '').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&');
    cols.set(name, entry);
    const dir = path.split('/').slice(-2, -1)[0];
    if (!cols.has(dir)) cols.set(dir, entry);
  }
  return cols;
}

/** Lit un .skp et renvoie { object, warnings }. Lève une erreur si le format n'est pas reconnu. */
export function parseSkp(bytes) {
  let zipStart = -1;
  for (let i = 0; i < Math.min(bytes.length - 4, 4096); i++) {
    if (bytes[i] === 0x50 && bytes[i + 1] === 0x4b && bytes[i + 2] === 3 && bytes[i + 3] === 4) { zipStart = i; break; }
  }
  if (zipStart < 0) throw new Error('Ce .skp vient d’une version de SketchUp antérieure à 2021 : son format n’est pas lisible ici. Réenregistre-le avec une version récente, ou exporte-le en .dae, .obj ou .glb.');
  const files = unzipSync(bytes.subarray(zipStart));
  const data = files['model.dat'];
  if (!data) throw new Error('Ce fichier .skp ne contient pas de modèle lisible.');
  const view = new DataView(data.buffer, data.byteOffset, data.byteLength);
  const top = new Map((parseSeq(view, 16, data.byteLength) ?? []).map((n) => [n.tag, n]));
  const warnings = [];
  if (!top.has(0x1f6)) throw new Error('Structure de .skp inconnue : ce fichier n’a pas pu être lu.');

  const names = new Map();
  for (const lst of top.get(0x1f7)?.kids() ?? []) {
    for (const wrap of lst.kids()) {
      for (const mt of wrap.all(0x32c8)) names.set(mt.eid(), mt.get(0x32cc)?.text() ?? '');
    }
  }
  const colors = materialColors(files);

  const defs = new Map();
  const defList = top.get(0x1f9)?.get(0x1770)?.get(0x1771)?.all(0x157c) ?? [];
  for (const d of defList) {
    const ents = d.get(0x1388);
    if (ents) defs.set(ents.eid(), { name: d.get(0x157e)?.text() ?? '', ents });
  }

  // Géométrie accumulée par matériau, en coordonnées du monde (mètres, Y vers le haut).
  const buckets = new Map();
  const bucket = (name) => {
    if (!buckets.has(name)) buckets.set(name, []);
    return buckets.get(name);
  };
  const cache = new Map();
  let failedFaces = 0;

  function faces(ents) {
    if (cache.has(ents)) return cache.get(ents);
    const verts = new Map();
    for (const v of ents.get(0x1389)?.all(0x09c4) ?? []) verts.set(v.eid(), v.get(0x09c5).doubles());
    const edges = new Map();
    for (const e of ents.get(0x138a)?.all(0x0bb8) ?? []) edges.set(e.eid(), [e.get(0x0bb9).int(), e.get(0x0bba).int()]);
    const out = [];
    for (const f of ents.get(0x138b)?.all(0x0dac) ?? []) {
      try {
        const loops = f.get(0x0dae).all(0x1194).map((lp) => lp.get(0x1195).all(0x0fa0).map((eu) => {
          const [a, b] = edges.get(eu.get(0x0fa1).int());
          return verts.get(eu.get(0x0fa2).int() ? b : a);
        }));
        const n = f.get(0x0dad).doubles();
        const back = f.get(0x0daf);
        out.push({ loops, normal: new Vector3(n[0], n[1], n[2]), front: f.attr(0x07d1), back: back ? back.int() : null });
      } catch {
        failedFaces++;
      }
    }
    // Triangulation dans le plan de la face (fait une seule fois par définition).
    for (const face of out) {
      const n = face.normal.clone().normalize();
      const u = new Vector3().crossVectors(n, Math.abs(n.z) < 0.9 ? new Vector3(0, 0, 1) : new Vector3(1, 0, 0)).normalize();
      const w = new Vector3().crossVectors(n, u);
      const pts = face.loops.flat().map((p) => new Vector3(p[0], p[1], p[2]));
      const to2 = (p) => new Vector2(p.dot(u), p.dot(w));
      let k = 0;
      const rings = face.loops.map((l) => pts.slice(k, (k += l.length)).map(to2));
      const tris = ShapeUtils.triangulateShape(rings[0], rings.slice(1));
      face.pts = pts;
      face.tris = tris.map(([a, b, c]) => {
        const ab = new Vector3().subVectors(pts[b], pts[a]), ac = new Vector3().subVectors(pts[c], pts[a]);
        return ab.cross(ac).dot(n) < 0 ? [a, c, b] : [a, b, c];
      });
    }
    cache.set(ents, out);
    return out;
  }

  function instances(ents) {
    const out = [];
    for (const lst of [0x138c, 0x138d]) {
      for (const k of ents.get(lst)?.kids() ?? []) {
        const inst = k.tag === 0x1964 ? k : k.get(0x1964);
        if (!inst) continue;
        const t = inst.get(0x1966)?.doubles();
        const ref = inst.get(0x1967)?.int();
        if (!t || t.length < 12) continue;
        const M = new Matrix4().set(
          t[0], t[3], t[6], t[9],
          t[1], t[4], t[7], t[10],
          t[2], t[5], t[8], t[11],
          0, 0, 0, t[12] || 1,
        );
        out.push({ ref, M, mat: inst.attr(0x07d1) });
      }
    }
    return out;
  }

  const p = new Vector3();
  function emit(ents, M, inherited, depth) {
    if (depth > 40) return;
    const flip = M.determinant() < 0;
    for (const f of faces(ents)) {
      const name = names.get(f.front) || names.get(f.back) || inherited || '';
      const arr = bucket(name);
      const world = f.pts.map((q) => {
        p.copy(q).applyMatrix4(M);
        return [p.x * INCH, p.z * INCH, -p.y * INCH];
      });
      for (const [a, b, c] of f.tris) {
        const [i, j, k] = flip ? [a, c, b] : [a, b, c];
        arr.push(...world[i], ...world[j], ...world[k]);
      }
    }
    for (const inst of instances(ents)) {
      const d = defs.get(inst.ref);
      if (!d) continue;
      emit(d.ents, M.clone().multiply(inst.M), names.get(inst.mat) || inherited, depth + 1);
    }
  }
  emit(top.get(0x1f6).get(0x1388), new Matrix4(), null, 0);

  const group = new Group();
  for (const [name, arr] of buckets) {
    if (!arr.length) continue;
    const geo = new BufferGeometry();
    geo.setAttribute('position', new Float32BufferAttribute(arr, 3));
    geo.computeVertexNormals();
    const c = colors.get(name);
    const mat = new MeshStandardMaterial({ name: name || 'Par défaut', color: c ? c.color : new Color(0xf2f0ec), roughness: 0.85 });
    if (c && c.alpha < 0.95) { mat.transparent = true; mat.opacity = c.alpha; }
    const mesh = new Mesh(geo, mat);
    mesh.name = name || 'Par défaut';
    group.add(mesh);
  }
  if (!group.children.length) throw new Error('Aucune face trouvée dans ce .skp.');
  if (failedFaces) warnings.push(`${failedFaces} face(s) n’ont pas pu être lues.`);
  return { object: group, warnings };
}
