"""Convertisseur expérimental .skp (SketchUp 2021+) -> .obj + .mtl.

Format déduit par analyse du fichier :
- le .skp = en-tête UTF-16 + archive zip ; la géométrie est dans model.dat ;
- model.dat = arbre de blocs (u16 étiquette, u32 longueur, contenu) ;
- identifiants d'entités = entiers little-endian de longueur variable (tag 0x05de) ;
- 0x1389/0x09c4 sommets (0x09c5 = 3 doubles, en pouces) ;
- 0x138a/0x0bb8 arêtes (0x0bb9 / 0x0bba = sommets) ;
- 0x138b/0x0dac faces : 0x0dae boucles (0x1194) d'arêtes orientées (0x0fa1 arête, 0x0fa2 sens),
  0x07d1 matériau recto, 0x0daf matériau verso ;
- 0x138c (groupes) et 0x138d (composants) : instances 0x1964, transformation 0x1966,
  définition 0x1967 (= identifiant des entités 0x1388 de la définition) ;
- 0x157c définitions (0x157d GUID, 0x157e nom, 0x1388 entités) ; 0x1f6 entités racines ; 0x1f7 matériaux.
"""
import io, re, struct, sys, zipfile, os
import numpy as np
import mapbox_earcut as earcut

INCH = 0.0254


def parse_seq(m, a, b):
    out, o = [], a
    while o < b:
        if o + 6 > b:
            return None
        tag, ln = struct.unpack_from('<HI', m, o)
        if o + 6 + ln > b:
            return None
        out.append((tag, o + 6, o + 6 + ln))
        o += 6 + ln
    return out if o == b else None


class Node:
    __slots__ = ('tag', 'a', 'b', 'm')

    def __init__(self, m, tag, a, b):
        self.m, self.tag, self.a, self.b = m, tag, a, b

    @property
    def raw(self):
        return self.m[self.a:self.b]

    def kids(self):
        seq = parse_seq(self.m, self.a, self.b) if self.b - self.a >= 6 else None
        return [Node(self.m, t, s, e) for t, s, e in seq] if seq else []

    def all(self, tag):
        return [k for k in self.kids() if k.tag == tag]

    def get(self, tag):
        for k in self.kids():
            if k.tag == tag:
                return k
        return None

    def int(self):
        return int.from_bytes(self.raw, 'little') if self.b > self.a else None

    def eid(self):
        """Identifiant d'entité : 0x07d0 > 0x05dc > 0x05de."""
        h = self.get(0x07d0)
        h = h.get(0x05dc) if h else self.get(0x05dc)
        h = h.get(0x05de) if h else None
        return h.int() if h else None

    def attr(self, tag):
        """Attribut dans l'en-tête 0x07d0 (ex. 0x07d1 matériau, 0x07d2 calque)."""
        h = self.get(0x07d0)
        k = h.get(tag) if h else None
        return k.int() if k else None


def load(path):
    d = open(path, 'rb').read()
    z = zipfile.ZipFile(io.BytesIO(d[d.find(b'PK\x03\x04'):]))
    return z


def material_colors(z):
    cols = {}
    for n in z.namelist():
        if not n.endswith('material.xml'):
            continue
        x = z.read(n).decode('utf8', 'replace')
        g = lambda k, dflt='0': (re.search(rf'\b{k}="([^"]*)"', x) or [None, dflt])[1]
        name = g('name', '')
        rgb = tuple(int(g(c, '200')) / 255 for c in ('colorRed', 'colorGreen', 'colorBlue'))
        alpha = float(g('trans', '1')) if g('useTrans') == '1' else 1.0
        tex = g('hasTexture') == '1'
        entry = {'rgb': rgb, 'alpha': alpha, 'texture': tex, 'dir': os.path.dirname(n)}
        cols[name] = entry
        cols.setdefault(os.path.basename(os.path.dirname(n)), entry)
        if tex:
            imgs = [k for k in z.namelist() if k.startswith(os.path.dirname(n) + '/') and k.lower().endswith(('.jpg', '.jpeg', '.png'))]
            if imgs:
                entry['image'] = imgs[0]
    return cols


class Model:
    def __init__(self, path):
        self.z = load(path)
        self.m = m = self.z.read('model.dat')
        top = {t: Node(m, t, s, e) for t, s, e in parse_seq(m, 16, len(m))}
        # matériaux : id -> nom
        self.mat_names = {}
        for lst in top[0x1f7].kids():
            for wrap in lst.kids():
                for mt in wrap.all(0x32c8):
                    self.mat_names[mt.eid()] = mt.get(0x32cc).raw.decode('utf8', 'replace')
        self.colors = material_colors(self.z)
        # définitions : identifiant des entités -> (nom, entités)
        self.defs = {}
        sec = top[0x1f9].get(0x1770).get(0x1771)
        for d in sec.all(0x157c):
            ents = d.get(0x1388)
            self.defs[ents.eid()] = (d.get(0x157e).raw.decode('utf8', 'replace'), ents)
        self.root = top[0x1f6].get(0x1388)

    # --- géométrie d'un ensemble d'entités ---------------------------------
    def mesh(self, ents):
        verts = {}
        vs = ents.get(0x1389)
        for v in (vs.all(0x09c4) if vs else []):
            verts[v.eid()] = np.frombuffer(v.get(0x09c5).raw, '<f8')
        edges = {}
        es = ents.get(0x138a)
        for e in (es.all(0x0bb8) if es else []):
            edges[e.eid()] = (e.get(0x0bb9).int(), e.get(0x0bba).int())
        faces = []
        fs = ents.get(0x138b)
        for f in (fs.all(0x0dac) if fs else []):
            loops = []
            for lp in f.get(0x0dae).all(0x1194):
                pts = []
                for eu in lp.get(0x1195).all(0x0fa0):
                    a, b = edges[eu.get(0x0fa1).int()]
                    rev = eu.get(0x0fa2).int()
                    pts.append(verts[b if rev else a])
                loops.append(np.array(pts))
            plane = np.frombuffer(f.get(0x0dad).raw, '<f8')
            front = f.attr(0x07d1)
            back = f.get(0x0daf).int() if f.get(0x0daf) else None
            faces.append((loops, plane[:3], front, back))
        return faces

    def instances(self, ents):
        out = []
        for lst in (0x138c, 0x138d):
            node = ents.get(lst)
            if not node:
                continue
            for k in node.kids():
                inst = k if k.tag == 0x1964 else k.get(0x1964)
                if inst is None:
                    continue
                t = np.frombuffer(inst.get(0x1966).raw, '<f8')
                out.append((inst.get(0x1967).int(), t, inst.attr(0x07d1)))
        return out


def xform(t):
    """13 doubles : matrice 3x3 (colonnes = axes x, y, z), translation, échelle w."""
    M = np.eye(4)
    M[:3, 0] = t[0:3]
    M[:3, 1] = t[3:6]
    M[:3, 2] = t[6:9]
    M[:3, 3] = t[9:12]
    if t[12] not in (0, 1):
        M[:3, :] /= t[12]
    return M


def triangulate(loops, normal):
    n = normal / (np.linalg.norm(normal) or 1)
    u = np.cross(n, [0, 0, 1] if abs(n[2]) < 0.9 else [1, 0, 0])
    u /= np.linalg.norm(u)
    v = np.cross(n, u)
    pts = np.concatenate(loops)
    p2 = np.stack([pts @ u, pts @ v], 1)
    rings = np.cumsum([len(l) for l in loops]).astype(np.uint32)
    tri = earcut.triangulate_float64(p2, rings).reshape(-1, 3)
    # garde l'orientation de la normale du plan
    out = []
    for a, b, c in tri:
        if np.dot(np.cross(pts[b] - pts[a], pts[c] - pts[a]), n) < 0:
            b, c = c, b
        out.append((a, b, c))
    return pts, out


def export(model, objpath):
    lines, mtl = [], {}
    count = {'v': 0, 'tri': 0}
    used = set()

    def matname(mid):
        return model.mat_names.get(mid) if mid is not None else None

    def emit(ents, M, inherited, path):
        for loops, normal, front, back in model.mesh(ents):
            name = matname(front) or matname(back) or inherited or 'Defaut'
            pts, tris = triangulate(loops, normal)
            if not tris:
                continue
            P = (np.c_[pts, np.ones(len(pts))] @ M.T)[:, :3] * INCH
            used.add(name)
            lines.append(f'usemtl {safe(name)}')
            base = count['v'] + 1
            lines.extend(f'v {x:.5f} {z:.5f} {-y:.5f}' for x, y, z in P)  # Z haut -> Y haut
            flip = np.linalg.det(M[:3, :3]) < 0
            for a, b, c in tris:
                if flip:
                    b, c = c, b
                lines.append(f'f {base + a} {base + b} {base + c}')
            count['v'] += len(P)
            count['tri'] += len(tris)
        for guid, t, mid in model.instances(ents):
            if guid not in model.defs:
                continue
            name, sub = model.defs[guid]
            lines.append(f'g {safe(name)}')
            emit(sub, M @ xform(t), matname(mid) or inherited, path + [name])

    emit(model.root, np.eye(4), None, [])
    with open(objpath, 'w') as f:
        f.write(f'mtllib {os.path.basename(objpath)[:-4]}.mtl\n')
        f.write('\n'.join(lines) + '\n')
    with open(objpath[:-4] + '.mtl', 'w') as f:
        for name in sorted(used):
            c = model.colors.get(name, {'rgb': (0.8, 0.8, 0.8), 'alpha': 1})
            f.write(f'newmtl {safe(name)}\nKd {c["rgb"][0]:.4f} {c["rgb"][1]:.4f} {c["rgb"][2]:.4f}\nd {c["alpha"]:.3f}\n\n')
    return count, used


def safe(s):
    return re.sub(r'\s+', '_', s)


if __name__ == '__main__':
    mdl = Model(sys.argv[1])
    print('matériaux :', mdl.mat_names)
    print('définitions :', [n for n, _ in mdl.defs.values()])
    c, used = export(mdl, sys.argv[2])
    print(c, 'matériaux utilisés :', used)
