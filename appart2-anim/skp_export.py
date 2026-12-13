import sys, struct, json, re, os
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tlv.py')).read())
xdir = sys.argv[2]
def find(n, t):
    for x in n or []:
        if x[0] == t: return x
def kids(n, t): return [x for x in (n or []) if x[0] == t]
def raw(x): return d[x[1]:x[2]]
def ival(x): return int.from_bytes(raw(x), 'little')
def eid(sub):
    e = find(sub, 0x7d0)
    p = find(e[3], 0x5dc) if e else find(sub, 0x5dc)
    return ival(find(p[3], 0x5de)) if p else None
def emat(sub):
    e = find(sub, 0x7d0); m = find(e[3], 0x7d1) if e else None
    return ival(m) if m else None
top = root[0][3]
# materials
mats = {}
for m in kids(find(find(top, 0x1f7)[3], 0x30d4)[3][0][3], 0x32c8):
    mid = ival(find(find(m[3], 0x5dc)[3], 0x5de)); name = raw(find(m[3], 0x32cc)).decode('utf8', 'replace')
    mats[mid] = name
colors = {}
for f in os.listdir(os.path.join(xdir, 'materials')):
    p = os.path.join(xdir, 'materials', f, 'material.xml')
    if not os.path.exists(p): continue
    s = open(p, encoding='utf8', errors='replace').read()
    m = re.search(r'name="([^"]*)"[^>]*colorRed="(\d+)" colorGreen="(\d+)" colorBlue="(\d+)"', s)
    nm = m.group(1).replace('&lt;', '<').replace('&gt;', '>')
    colors[nm] = '#%02x%02x%02x' % tuple(int(m.group(i)) for i in (2, 3, 4))
matname = {k: v for k, v in mats.items()}
def color_of(mid):
    if mid is None or mid not in mats: return None
    n = mats[mid]
    for k, c in colors.items():
        if k.strip('<>') == n.strip('_<>') or k == n: return c
    return None
defs = {}
for x in kids(find(find(top, 0x1f9)[3], 0x1770)[3][1][3], 0x157c):
    ents = find(x[3], 0x1388)[3]
    defs[eid(ents)] = (raw(find(x[3], 0x157e)).decode('utf8', 'replace'), ents)
IN = 0.0254
def xf_apply(M, p):
    r = M
    x = p[0]*r[0] + p[1]*r[3] + p[2]*r[6] + r[9]
    y = p[0]*r[1] + p[1]*r[4] + p[2]*r[7] + r[10]
    z = p[0]*r[2] + p[1]*r[5] + p[2]*r[8] + r[11]
    w = r[12] or 1
    return (x/w, y/w, z/w)
def compose(A, B):  # A after B : p -> A(B(p))
    o = xf_apply(A, B[9:12])
    ax = [xf_apply(A, (B[0], B[1], B[2]))[i] - xf_apply(A, (0, 0, 0))[i] for i in range(3)]
    ay = [xf_apply(A, (B[3], B[4], B[5]))[i] - xf_apply(A, (0, 0, 0))[i] for i in range(3)]
    az = [xf_apply(A, (B[6], B[7], B[8]))[i] - xf_apply(A, (0, 0, 0))[i] for i in range(3)]
    return ax + ay + az + list(o) + [1.0]
I = [1,0,0, 0,1,0, 0,0,1, 0,0,0, 1.0]
def faces_of(ents, M, inherit, out, depth=0):
    if depth > 12: return
    verts = {eid(v[3]): struct.unpack('<3d', raw(find(v[3], 0x9c5))) for v in kids(find(ents, 0x1389)[3] if find(ents, 0x1389) else [], 0x9c4)}
    edges = {}
    for e in kids(find(ents, 0x138a)[3] if find(ents, 0x138a) else [], 0xbb8):
        edges[eid(e[3])] = (ival(find(e[3], 0xbb9)), ival(find(e[3], 0xbba)))
    for f in kids(find(ents, 0x138b)[3] if find(ents, 0x138b) else [], 0xdac):
        loops = []
        for lp in kids(find(f[3], 0xdae)[3], 0x1194):
            pts = []
            for u in kids(find(lp[3], 0x1195)[3], 0xfa0):
                ed = edges.get(ival(find(u[3], 0xfa1)))
                if not ed: pts = None; break
                rev = raw(find(u[3], 0xfa2)) == b'\x01'
                v = ed[1] if rev else ed[0]
                pts.append(v)
            if not pts: continue
            loops.append([round(c * IN, 4) for v in pts for c in xf_apply(M, verts[v])])
        if not loops: continue
        c = color_of(emat(f[3])) or inherit
        out.append({'c': c, 'l': loops})
    for holder in (0x138c, 0x138d):
        h = find(ents, holder)
        if not h: continue
        for w in h[3]:
            inst = w if w[0] == 0x1964 else find(w[3], 0x1964)
            if not inst: continue
            ref = ival(find(inst[3], 0x1967)); M2 = list(struct.unpack('<13d', raw(find(inst[3], 0x1966))))
            if ref in defs:
                faces_of(defs[ref][1], compose(M, M2), color_of(emat(inst[3])) or inherit, out, depth + 1)
rootents = find(find(top, 0x1f6)[3], 0x1388)[3]
objs = []
base = []; faces_of({**{}, 'x': 0} and [x for x in rootents if x[0] != 0x138c], I, None, base)
objs.append({'name': 'structure', 'f': base})
for inst in kids(find(rootents, 0x138c)[3], 0x1964):
    ref = ival(find(inst[3], 0x1967)); M2 = list(struct.unpack('<13d', raw(find(inst[3], 0x1966))))
    o = []; faces_of(defs[ref][1], M2, color_of(emat(inst[3])), o)
    objs.append({'name': defs[ref][0], 'f': o})
for o in objs: print(o['name'], len(o['f']), {c for c in (f['c'] for f in o['f'])})
json.dump(objs, open(sys.argv[3], 'w'), separators=(',', ':'))
