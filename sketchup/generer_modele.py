#!/usr/bin/env python3
"""Génère l'appartement complet en fichiers 3D importables dans SketchUp pour iPad
(DXF et STL en millimètres ; aussi COLLADA .dae et OBJ/MTL).

Les murs, portes et hauteurs reprennent exactement le plan dessiné par l'utilisateur
(Appart-2.skp, mur entre G et C supprimé). Les meubles viennent des photos et vidéos.
Usage : python3 generer_modele.py  ->  appartement.dxf / .stl / .dae / .obj / .mtl

Repère (celui du plan) : X vers l'intérieur depuis la façade (X = 0, côté balcon),
Y le long de la façade, Z vers le haut, en mètres.
Pièces (lettres du plan) :
  A chambre   B chambre 2   C+G couloir   D WC   E rangement   F salle de bain
  H placard   K salon       I cuisine     J entrée
"""
import math
import os
from xml.sax.saxutils import escape

H = 2.75          # hauteur sous plafond (plan)
HP = 2.00         # hauteur des portes (plan)
EP = 0.15         # épaisseur des murs extérieurs (plan)

MATS = {
    'mur': ((236, 230, 215), 1.0), 'sol': ((170, 162, 152), 1.0),
    'blanc': ((245, 245, 243), 1.0), 'pin': ((214, 172, 120), 1.0),
    'matelas': ((110, 108, 106), 1.0), 'couette': ((238, 232, 215), 1.0),
    'oreiller': ((222, 212, 185), 1.0), 'coussin': ((40, 95, 110), 1.0),
    'rideau': ((150, 152, 155), 1.0), 'vitre': ((170, 200, 220), 0.35),
    'bureau': ((45, 47, 50), 1.0), 'noir': ((30, 30, 32), 1.0),
    'gris': ((175, 175, 175), 1.0), 'bleu': ((110, 140, 160), 1.0),
    'rouge': ((200, 35, 40), 1.0), 'fonce': ((80, 82, 85), 1.0),
    'porte': ((240, 238, 232), 1.0),
    'carrelage': ((70, 72, 75), 1.0), 'miroir': ((200, 215, 220), 1.0),
    'laiton': ((190, 160, 90), 1.0), 'carton': ((190, 160, 120), 1.0),
    'bois_fonce': ((105, 72, 45), 1.0), 'tapis': ((70, 70, 70), 1.0),
    'faience': ((235, 228, 205), 1.0), 'canape': ((225, 222, 215), 1.0),
}


class Group:
    """Groupe de pièces ; tf (facultatif) transforme les points du repère local en global."""

    def __init__(self, name, tf=None):
        self.name, self.children, self.tf = name, [], tf  # children: Group ou (nom, mat, faces)

    def sub(self, name):
        g = Group(name, self.tf)
        self.children.append(g)
        return g

    def _add(self, name, mat, faces):
        if self.tf:
            faces = [[self.tf(*p) for p in f] for f in faces]
        self.children.append((name, mat, faces))

    def box(self, name, x, y, z, w, d, h, mat):
        p = [(x + dx, y + dy, z + dz) for dz in (0, h) for dy in (0, d) for dx in (0, w)]
        # indices : 0..3 bas (x0y0, x1y0, x0y1, x1y1), 4..7 haut
        f = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
        self._add(name, mat, [[p[i] for i in q] for q in f])

    def rect(self, name, x0, y0, x1, y1, z0, z1, mat):
        self.box(name, x0, y0, z0, x1 - x0, y1 - y0, z1 - z0, mat)

    def cyl(self, name, cx, cy, z, r, h, mat, seg=24):
        ring = [(cx + r * math.cos(2 * math.pi * i / seg), cy + r * math.sin(2 * math.pi * i / seg)) for i in range(seg)]
        bot = [(a, b, z) for a, b in ring]
        top = [(a, b, z + h) for a, b in ring]
        faces = [list(reversed(bot)), top]
        for i in range(seg):
            j = (i + 1) % seg
            faces.append([bot[i], bot[j], top[j], top[i]])
        self._add(name, mat, faces)


# ======================= Plan (relevé dans Appart-2.skp) =======================
# Murs pleine hauteur (x0, y0, x1, y1). La façade (X 0..0.15) est construite à part, avec ses fenêtres.
MURS = [
    (0, -3.5, 7.1, -3.35), (0, 9.85, 6.1, 10),                         # bas, haut
    (0.15, 3.35, 4.45, 3.5), (4.45, 3.35, 7.1, 3.5),                   # A et H / K
    (6.95, -3.35, 7.1, -1.494), (6.95, -0.494, 7.1, 3.35),             # mur droit (bas)
    (0.15, 0, 5.0, 0.15),                                              # A / B
    (4.3, 0.15, 4.45, 1.4), (4.3, 2.3, 4.45, 3.35),                    # A / couloir
    (4.85, -3.35, 5.0, -1.394), (4.85, -0.494, 5.0, 0),                # B / C-F
    (5.95, 1.3, 6.05, 1.35), (6.05, 1.3, 6.95, 1.35),                  # D / G
    (4.45, 2.416, 4.55, 2.516), (5.45, 2.416, 6.95, 2.516),            # G / H
    (5.95, -1.494, 6.05, -0.194), (5.95, 0.706, 6.05, 1.3),            # C / D-E
    (6.05, -0.494, 6.95, -0.344),                                      # D / E
    (5.0, -1.644, 5.05, -1.494), (5.95, -1.644, 7.1, -1.494),          # F / C-E
    (6.95, 3.5, 7.1, 3.65), (6.95, 4.85, 7.1, 6.45),  # salon, côté droit
    (5.95, 6.3, 7.1, 6.45), (5.95, 6.3, 6.1, 8.35),
    (5.95, 8.35, 6.1, 8.66), (5.95, 9.66, 6.1, 10),                    # entrée, porte d'entrée
    (0.15, 8.2, 4.25, 8.35), (5.45, 8.2, 5.95, 8.35),                  # K / I-J
    (3.8, 8.35, 3.95, 8.419), (3.8, 9.25, 3.95, 9.85),                 # I / J
    (0.15, 6.5, 0.65, 7.0), (0.15, 8.0, 0.65, 8.2),                    # blocs le long de la façade (salon)
]
# Portes : (x0, y0, x1, y1) de l'ouverture, nom, vantail ?, imposte vitrée ?
PORTES = [
    ((4.3, 1.4, 4.45, 2.3), 'Porte chambre', True, True),
    ((4.85, -1.394, 5.0, -0.494), 'Porte chambre 2', True, False),
    ((5.05, -1.644, 5.95, -1.494), 'Porte salle de bain', True, True),
    ((5.95, -0.194, 6.05, 0.706), 'Porte WC', True, True),
    ((4.25, 8.2, 5.45, 8.35), 'Passage salon-entrée', False, False),
    ((3.8, 8.419, 3.95, 9.25), 'Porte cuisine', True, False),
    ((5.95, 8.66, 6.1, 9.66), "Porte d'entrée", True, False),
]
# Fenêtres de façade (X = 0) : nom, y0, y1, allège, haut
FENETRES = [
    ('Chambre 2', -2.70, -0.65, 0.88, 2.40),
    ('Chambre', 0.60, 2.95, 0.88, 2.40),
    ('Salon', 3.90, 6.20, 0.88, 2.40),
    ('Salon porte-fenêtre', 7.15, 7.95, 0.0, 2.40),
    ('Cuisine porte-fenêtre', 8.45, 9.20, 0.0, 2.40),
]
# Pièces : nom, (x0, y0, x1, y1), sol
PIECES = [
    ('A chambre', (0.15, 0.15, 4.3, 3.35), 'sol'),
    ('B chambre 2', (0.15, -3.35, 4.85, 0), 'sol'),
    ('C couloir', (5.0, -1.494, 5.95, 1.3), 'sol'),
    ('G couloir', (4.45, 1.3, 6.95, 2.416), 'sol'),
    ('D WC', (6.05, -0.344, 6.95, 1.3), 'carrelage'),
    ('E rangement', (6.05, -1.494, 6.95, -0.494), 'sol'),
    ('F salle de bain', (5.0, -3.35, 6.95, -1.644), 'carrelage'),
    ('H placard', (4.45, 2.516, 6.95, 3.35), 'sol'),
    ('K salon', (0.15, 3.5, 5.95, 8.2), 'sol'),
    ('K salon (renfoncement)', (5.95, 3.5, 6.95, 6.3), 'sol'),
    ('I cuisine', (0.15, 8.35, 3.8, 9.85), 'carrelage'),
    ('J entrée', (3.95, 8.35, 5.95, 9.85), 'sol'),
]


def structure(e):
    m = e.sub('Murs')
    for i, (x0, y0, x1, y1) in enumerate(MURS):
        m.rect(f'Mur {i + 1}', x0, y0, x1, y1, 0, H, 'mur')
    # Façade avec ses ouvertures
    ys = -3.35
    for nom, o0, o1, z0, z1 in sorted(FENETRES, key=lambda f: f[1]):
        m.rect('Façade', 0, ys, EP, o0, 0, H, 'mur')
        if z0 > 0:
            m.rect('Façade allège ' + nom, 0, o0, EP, o1, 0, z0, 'mur')
        m.rect('Façade linteau ' + nom, 0, o0, EP, o1, z1, H, 'mur')
        ys = o1
    m.rect('Façade', 0, ys, EP, 9.85, 0, H, 'mur')

    s = e.sub('Sols')
    s.rect('Dalle', 0, -3.5, 7.1, 6.45, -0.10, -0.01, 'sol')
    s.rect('Dalle', 0, 6.45, 6.1, 10.0, -0.10, -0.01, 'sol')
    for nom, (x0, y0, x1, y1), mat in PIECES:
        s.rect('Sol ' + nom, x0, y0, x1, y1, -0.01, 0, mat)

    p = e.sub('Portes')
    for (x0, y0, x1, y1), nom, vantail, imposte in PORTES:
        p.rect('Linteau ' + nom, x0, y0, x1, y1, HP, H, 'mur')
        if not vantail:
            continue
        if x1 - x0 < y1 - y0:          # mur orienté selon Y
            xm = (x0 + x1) / 2
            p.rect(nom, xm - 0.02, y0 + 0.01, xm + 0.02, y1 - 0.01, 0, HP - 0.01, 'porte')
            if imposte:
                ym = (y0 + y1) / 2
                p.rect(nom + ' imposte vitrée', xm - 0.025, ym - 0.20, xm + 0.025, ym + 0.20, 1.55, 1.90, 'vitre')
        else:
            ym = (y0 + y1) / 2
            p.rect(nom, x0 + 0.01, ym - 0.02, x1 - 0.01, ym + 0.02, 0, HP - 0.01, 'porte')
            if imposte:
                xm = (x0 + x1) / 2
                p.rect(nom + ' imposte vitrée', xm - 0.20, ym - 0.025, xm + 0.20, ym + 0.025, 1.55, 1.90, 'vitre')

    f = e.sub('Fenêtres')
    for nom, y0, y1, z0, z1 in FENETRES:
        x = 0.05
        f.rect(nom + ' cadre bas', x, y0, x + 0.06, y1, z0, z0 + 0.05, 'blanc')
        f.rect(nom + ' cadre haut', x, y0, x + 0.06, y1, z1 - 0.05, z1, 'blanc')
        f.rect(nom + ' cadre G', x, y0, x + 0.06, y0 + 0.05, z0, z1, 'blanc')
        f.rect(nom + ' cadre D', x, y1 - 0.05, x + 0.06, y1, z0, z1, 'blanc')
        if y1 - y0 > 1.2:
            ym = (y0 + y1) / 2
            f.rect(nom + ' meneau', x, ym - 0.03, x + 0.06, ym + 0.03, z0, z1, 'blanc')
        f.rect(nom + ' vitrage', x + 0.025, y0 + 0.05, x + 0.035, y1 - 0.05, z0 + 0.05, z1 - 0.05, 'vitre')

    b = e.sub('Balcon')
    b.rect('Dalle balcon', -1.5, -3.5, 0, 10.0, -0.12, -0.02, 'sol')
    b.rect('Garde-corps', -1.5, -3.5, -1.45, 10.0, -0.02, 1.0, 'blanc')


# ======================= Chambre (A) =======================
# Meubles décrits dans le repère de la chambre (comme avant) : u = largeur (0..WA, de la cloison
# avec la chambre 2 vers le mur du salon), v = profondeur (0 au mur de la porte -> DA à la façade).
WA, DA = 3.20, 4.15
CELL, TE, TI, PROF = 0.335, 0.04, 0.02, 0.39


def tf_chambre(u, v, z):
    return (4.30 - v, 0.15 + u, z)


def lc(n):
    return 2 * TE + n * CELL + (n - 1) * TI


def etagere(parent, name, y0, ncol, nrow, boites):
    et = parent.sub(name)
    ly, lz = lc(ncol), lc(nrow)
    et.box('Côté porte', 0, y0, 0, PROF, TE, lz, 'blanc')
    et.box('Côté fenêtre', 0, y0 + ly - TE, 0, PROF, TE, lz, 'blanc')
    et.box('Socle', 0, y0 + TE, 0, PROF, ly - 2 * TE, TE, 'blanc')
    et.box('Dessus', 0, y0 + TE, lz - TE, PROF, ly - 2 * TE, TE, 'blanc')
    for i in range(1, ncol):
        et.box(f'Montant {i}', 0, y0 + TE + i * CELL + (i - 1) * TI, TE, PROF, TI, lz - 2 * TE, 'blanc')
    for j in range(1, nrow):
        et.box(f'Tablette {j}', 0, y0 + TE, TE + j * CELL + (j - 1) * TI, PROF, ly - 2 * TE, TI, 'blanc')
    for j, row in enumerate(boites):
        for i, c in enumerate(row):
            if c:
                et.box(f'Boîte {j + 1}-{i + 1}', 0.03, y0 + TE + i * (CELL + TI) + 0.01, TE + j * (CELL + TI),
                       0.35, CELL - 0.02, CELL - 0.01, c)


def chambre(root):
    e = Group('Chambre (A)', tf_chambre)
    root.children.append(e)
    W, D = WA, DA
    fx0, fx1, fz0, fz1 = 0.45, W - 0.40, 0.88, 2.40
    e.box('Retombée plafond', W - 0.30, 0, H - 0.18, 0.30, D, 0.18, 'mur')
    e.box('Appui bois', fx0 - 0.05, D - 0.20, fz0 - 0.03, fx1 - fx0 + 0.10, 0.22, 0.03, 'pin')
    e.box('Cache-tringle', fx0 - 0.10, D - 0.22, fz1, fx1 - fx0 + 0.20, 0.22, 0.10, 'blanc')
    e.box('Radiateur', fx0 + 0.05, D - 0.10, 0.12, fx1 - fx0 - 0.10, 0.07, 0.62, 'blanc')
    rl = (fx1 - fx0 + 0.20) / 2 - 0.05
    e.box('Rideau gauche', fx0 - 0.10, D - 0.18, fz0 + 0.02, rl, 0.04, fz1 - fz0 - 0.02, 'rideau')
    e.box('Rideau droit', fx1 + 0.10 - rl, D - 0.18, fz0 + 0.02, rl, 0.04, fz1 - fz0 - 0.02, 'rideau')

    grande = [['fonce', 'bleu', None], ['noir', 'rouge', 'bleu'], ['bleu', None, 'bleu'], [None, None, 'fonce']]
    y_grande = D - 0.40 - lc(3)
    etagere(e, 'Étagère haute 3x4', y_grande, 3, 4, grande)
    basse = [['bleu', None, 'rouge', 'noir'], [None, None, 'fonce', 'rouge']]
    y_basse = y_grande - 0.02 - lc(4)
    etagere(e, 'Étagère basse 4x2', y_basse, 4, 2, basse)

    gu = e.sub('Guéridon')
    gx, gy, gr = 0.25, y_basse - 0.27, 0.23
    gu.cyl('Plateau', gx, gy, 0.52, gr, 0.02, 'noir')
    gu.cyl('Tablette basse', gx, gy, 0.12, gr - 0.03, 0.015, 'noir')
    for i in range(4):
        a = i * math.pi / 2 + math.pi / 4
        gu.cyl(f'Pied {i + 1}', gx + (gr - 0.05) * math.cos(a), gy + (gr - 0.05) * math.sin(a), 0, 0.015, 0.52, 'noir', 8)

    lit = e.sub('Lit')
    ll, lw = 2.00, 1.40
    lx0, ly0 = W - 0.04 - ll, D - 0.55 - lw
    hp = 0.25
    pieds = [(lx0, ly0), (lx0 + ll - 0.07, ly0), (lx0, ly0 + lw - 0.07), (lx0 + ll - 0.07, ly0 + lw - 0.07),
             (lx0 + ll / 2 - 0.035, ly0), (lx0 + ll / 2 - 0.035, ly0 + lw - 0.07)]
    for i, (x, y) in enumerate(pieds):
        lit.box(f'Pied {i + 1}', x, y, 0, 0.07, 0.07, hp, 'pin')
    lit.box('Longeron porte', lx0, ly0, hp - 0.12, ll, 0.03, 0.12, 'pin')
    lit.box('Longeron fenêtre', lx0, ly0 + lw - 0.03, hp - 0.12, ll, 0.03, 0.12, 'pin')
    lit.box('Traverse pied', lx0, ly0, hp - 0.12, 0.03, lw, 0.12, 'pin')
    lit.box('Tête de lit', lx0 + ll, ly0, 0, 0.04, lw, 0.55, 'pin')
    lit.box('Sommier', lx0 + 0.03, ly0 + 0.03, hp - 0.03, ll - 0.03, lw - 0.06, 0.03, 'pin')
    lit.box('Matelas', lx0, ly0, hp, ll, lw, 0.18, 'matelas')
    lit.box('Couette', lx0 - 0.02, ly0 - 0.03, hp + 0.18, ll * 0.80, lw + 0.06, 0.06, 'couette')
    lit.box('Coussin long', lx0 + ll - 0.20, ly0 + 0.05, hp + 0.18, 0.20, lw - 0.10, 0.18, 'coussin')
    lit.box('Oreiller 1', lx0 + ll - 0.60, ly0 + 0.10, hp + 0.18, 0.40, 0.60, 0.12, 'oreiller')
    lit.box('Oreiller 2', lx0 + ll - 0.60, ly0 + 0.75, hp + 0.18, 0.40, 0.60, 0.12, 'oreiller')

    ch = e.sub('Chevet')
    cx0, cy0 = W - 0.85, D - 0.50
    ch.box('Caisson - fond', cx0, cy0, 0.05, 0.38, 0.38, 0.02, 'blanc')
    ch.box('Caisson - dessus', cx0, cy0, 0.48, 0.38, 0.38, 0.02, 'blanc')
    ch.box('Caisson - tablette', cx0, cy0, 0.27, 0.38, 0.38, 0.02, 'blanc')
    ch.box('Caisson - côté G', cx0, cy0, 0, 0.02, 0.38, 0.50, 'blanc')
    ch.box('Caisson - côté D', cx0 + 0.36, cy0, 0, 0.02, 0.38, 0.50, 'blanc')
    ch.box('Caisson - dos', cx0, cy0 + 0.36, 0, 0.38, 0.02, 0.50, 'blanc')
    ch.cyl('Lampe - pied', cx0 + 0.19, cy0 + 0.19, 0.50, 0.05, 0.16, 'pin', 12)
    ch.cyl('Lampe - abat-jour', cx0 + 0.19, cy0 + 0.19, 0.64, 0.10, 0.15, 'blanc')

    bu = e.sub('Bureau')
    bw, bd, bz = 0.75, 1.50, 0.73
    bx0, by0 = W - bw, 0.0
    bu.box('Plateau', bx0, by0, bz, bw, bd, 0.03, 'bureau')
    for i, y in enumerate([by0 + 0.10, by0 + bd - 0.14]):
        tr = bu.sub(f'Tréteau {i + 1}')
        tr.box('Montant A', bx0 + 0.08, y, 0, 0.04, 0.04, bz, 'pin')
        tr.box('Montant B', bx0 + bw - 0.12, y, 0, 0.04, 0.04, bz, 'pin')
        tr.box('Traverse', bx0 + 0.08, y, bz - 0.05, bw - 0.16, 0.04, 0.05, 'pin')
        tr.box('Barre basse', bx0 + 0.08, y, 0.25, bw - 0.16, 0.04, 0.03, 'pin')
    bu.box('Écran', W - 0.12, by0 + 0.30, bz + 0.13, 0.02, 0.60, 0.36, 'noir')
    bu.box('Pied écran', W - 0.16, by0 + 0.55, bz + 0.03, 0.12, 0.10, 0.12, 'noir')
    bu.cyl('Lampe bureau - pied', W - 0.12, by0 + 1.00, bz + 0.03, 0.06, 0.01, 'gris', 12)
    bu.cyl('Lampe bureau - tige', W - 0.12, by0 + 1.00, bz + 0.04, 0.008, 0.40, 'gris', 8)
    bu.cyl('Lampe bureau - tête', W - 0.12, by0 + 0.95, bz + 0.40, 0.06, 0.08, 'gris', 12)

    cs = e.sub('Chaise')
    sx, sy = bx0 - 0.30, by0 + 0.70
    cs.cyl('Piètement', sx, sy, 0.04, 0.30, 0.03, 'blanc')
    cs.cyl('Vérin', sx, sy, 0.07, 0.03, 0.38, 'blanc', 12)
    cs.cyl('Assise', sx, sy, 0.45, 0.23, 0.06, 'gris')
    cs.box('Dossier', sx - 0.26, sy - 0.22, 0.55, 0.05, 0.44, 0.35, 'gris')
    cs.box('Arceau', sx - 0.28, sy - 0.02, 0.45, 0.02, 0.04, 0.50, 'blanc')


# ======================= Autres pièces (coordonnées du plan) =======================
def chambre2(root):
    c = root.sub('Chambre 2 (B)')
    c.rect('Radiateur', 0.15, -2.55, 0.22, -0.80, 0.12, 0.74, 'blanc')
    c.rect('Sac', 0.40, -3.20, 0.75, -2.70, 0, 0.35, 'bleu')


def couloir(root):
    c = root.sub('Couloir (C+G)')
    c.rect('Étagère à chaussures', 6.67, 1.45, 6.95, 2.03, 0, 0.60, 'blanc')
    c.rect('Aspirateur', 6.55, 2.08, 6.95, 2.33, 0, 0.25, 'rouge')
    c.cyl('Balai', 6.90, 2.37, 0, 0.012, 1.30, 'rouge', 8)
    c.cyl('Plafonnier couloir', 5.47, 0.0, H - 0.06, 0.14, 0.05, 'blanc')
    c.cyl('Plafonnier couloir 2', 5.70, 1.86, H - 0.06, 0.14, 0.05, 'blanc')


def placard(root):
    p = root.sub('Placard (H)')
    p.rect('Tablette', 4.45, 2.90, 6.95, 3.35, 1.90, 1.92, 'blanc')
    p.rect('Tringle', 4.45, 3.05, 6.95, 3.075, 1.75, 1.775, 'laiton')
    p.rect('Carton', 4.60, 2.95, 5.00, 3.33, 1.92, 2.14, 'carton')
    p.rect('Panneaux appuyés', 6.40, 3.25, 6.82, 3.33, 0, 1.10, 'noir')
    p.cyl('Ventilateur', 6.65, 2.85, 0, 0.12, 0.60, 'gris', 12)


def wc(root):
    w = root.sub('WC (D)')
    xm = 6.50
    w.rect('Réservoir', xm - 0.18, 1.13, xm + 0.18, 1.30, 0.40, 0.82, 'blanc')
    w.rect('Cuvette', xm - 0.18, 0.83, xm + 0.18, 1.13, 0, 0.40, 'blanc')
    w.cyl('Abattant', xm, 0.92, 0.40, 0.18, 0.03, 'blanc')
    w.rect('Dérouleur encastré', 6.94, 0.75, 6.95, 0.90, 0.70, 0.85, 'blanc')
    w.rect('Lave-mains', 6.70, -0.28, 6.95, 0.12, 0.75, 0.87, 'blanc')
    w.rect('Miroir', 6.94, -0.33, 6.95, 0.17, 1.15, 1.53, 'miroir')
    w.cyl('Plafonnier WC', xm, 0.48, H - 0.06, 0.14, 0.05, 'blanc')


def salle_de_bain(root):
    b = root.sub('Salle de bain (F)')
    b.rect('Baignoire', 5.0, -3.35, 6.70, -2.63, 0, 0.55, 'blanc')
    b.rect('Faïence', 5.0, -3.35, 6.95, -3.34, 0.55, 1.75, 'faience')
    b.rect('Rideau de douche', 5.0, -2.66, 6.70, -2.64, 0.55, 2.00, 'blanc')
    b.rect('Lavabo', 6.50, -2.45, 6.95, -1.90, 0.78, 0.93, 'blanc')
    b.rect('Miroir', 6.94, -2.50, 6.95, -1.85, 1.15, 1.70, 'miroir')


def salon(root):
    s = root.sub('Salon (K)')
    # Mur TV : la cloison avec la chambre (Y = 3.5)
    s.rect('Meuble TV', 1.90, 3.50, 3.50, 3.92, 0, 0.45, 'bois_fonce')
    s.rect('Télévision', 2.05, 3.60, 3.35, 3.65, 0.50, 1.25, 'noir')
    s.cyl('Applique 1', 1.40, 3.55, 1.90, 0.12, 0.08, 'blanc')
    s.cyl('Applique 2', 4.00, 3.55, 1.90, 0.12, 0.08, 'blanc')
    # Étagères perpendiculaires au mur TV (en séparation, vers le canapé)
    s.rect('Étagère bois 1', 4.40, 3.50, 4.75, 4.60, 0, 1.50, 'bois_fonce')
    s.rect('Étagère bois 2', 4.40, 4.62, 4.75, 5.42, 0, 1.10, 'bois_fonce')
    s.rect('Tapis', 1.70, 4.20, 3.70, 5.60, 0, 0.01, 'tapis')
    s.rect('Table basse', 2.15, 4.40, 3.25, 5.00, 0, 0.42, 'bois_fonce')
    s.rect('Table basse - verre', 2.20, 4.45, 3.20, 4.95, 0.42, 0.43, 'vitre')
    s.rect('Canapé - assise', 1.65, 5.40, 3.75, 6.30, 0, 0.45, 'canape')
    s.rect('Canapé - dossier', 1.65, 6.10, 3.75, 6.30, 0.45, 0.85, 'canape')
    s.rect('Plaid', 2.30, 5.50, 3.60, 6.10, 0.45, 0.49, 'fonce')
    s.rect('Fauteuil', 0.45, 4.20, 1.15, 4.90, 0, 0.80, 'oreiller')
    s.rect('Radiateur', 0.15, 4.10, 0.22, 6.00, 0.12, 0.74, 'blanc')
    s.rect('Étagère blanche', 5.56, 6.70, 5.95, 7.47, 0, 1.47, 'blanc')
    t = s.sub('Table DJ')
    t.rect('Plateau', 6.30, 5.05, 6.90, 6.25, 0.73, 0.76, 'pin')
    for yy in (5.10, 6.16):
        t.rect('Tréteau', 6.35, yy, 6.85, yy + 0.04, 0, 0.73, 'pin')
    t.rect('Contrôleur DJ', 6.45, 5.35, 6.80, 5.95, 0.76, 0.81, 'noir')


def cuisine(root):
    k = root.sub('Cuisine (I)')
    # En longueur le long du mur du fond (Y = 9.85), porte-fenêtre côté balcon
    x0, x1 = 0.15, 3.80
    k.rect('Plan de travail - caissons', x0, 9.25, x1, 9.85, 0, 0.87, 'blanc')
    k.rect('Plan de travail', x0, 9.25, x1, 9.85, 0.87, 0.91, 'bureau')
    k.rect('Cuisinière', 1.60, 9.25, 2.20, 9.85, 0, 0.92, 'blanc')
    k.rect('Meubles hauts', 0.60, 9.50, 3.40, 9.85, 1.50, 2.20, 'blanc')
    k.rect('Hotte', 1.60, 9.40, 2.20, 9.85, 1.40, 1.50, 'gris')
    k.rect('Faïence', x0, 9.84, x1, 9.85, 0.91, 1.50, 'faience')


def entree(root):
    n = root.sub('Entrée (J)')
    n.rect('Étagère à chaussures', 4.10, 9.46, 4.87, 9.85, 0, 1.47, 'blanc')
    n.cyl('Portemanteau', 5.65, 9.85 - 0.30, 0, 0.02, 1.75, 'noir', 8)
    n.cyl('Portemanteau - pied', 5.65, 9.85 - 0.30, 0, 0.18, 0.03, 'noir', 16)
    n.rect('Tableau électrique', 3.95, 9.35, 4.03, 9.75, 1.40, 1.90, 'gris')


def build():
    root = Group('Appartement')
    structure(root)
    chambre(root)
    chambre2(root)
    couloir(root)
    placard(root)
    wc(root)
    salle_de_bain(root)
    salon(root)
    cuisine(root)
    entree(root)
    return root


# ---------------- export COLLADA ----------------
def write_dae(root, path):
    geoms, counter = [], [0]

    def node_xml(item, depth):
        ind = '  ' * depth
        if isinstance(item, Group):
            inner = ''.join(node_xml(c, depth + 1) for c in item.children)
            counter[0] += 1
            return f'{ind}<node id="n{counter[0]}" name="{escape(item.name)}">\n{inner}{ind}</node>\n'
        name, mat, faces = item
        gid = f'g{len(geoms)}'
        geoms.append((gid, name, mat, faces))
        counter[0] += 1
        return (f'{ind}<node id="n{counter[0]}" name="{escape(name)}"><instance_geometry url="#{gid}">'
                f'<bind_material><technique_common><instance_material symbol="m" target="#mat_{mat}"/>'
                f'</technique_common></bind_material></instance_geometry></node>\n')

    nodes = node_xml(root, 3)
    out = ['<?xml version="1.0" encoding="utf-8"?>\n',
           '<COLLADA xmlns="http://www.collada.org/2005/11/COLLADASchema" version="1.4.1">\n',
           '  <asset><unit name="meter" meter="1"/><up_axis>Z_UP</up_axis></asset>\n',
           '  <library_effects>\n']
    for k, ((r, g, b), a) in MATS.items():
        out.append(f'    <effect id="fx_{k}"><profile_COMMON><technique sid="t"><lambert>'
                   f'<diffuse><color>{r/255:.4f} {g/255:.4f} {b/255:.4f} 1</color></diffuse>'
                   f'<transparency><float>{a}</float></transparency>'
                   f'</lambert></technique></profile_COMMON></effect>\n')
    out.append('  </library_effects>\n  <library_materials>\n')
    for k in MATS:
        out.append(f'    <material id="mat_{k}" name="{k}"><instance_effect url="#fx_{k}"/></material>\n')
    out.append('  </library_materials>\n  <library_geometries>\n')
    for gid, name, mat, faces in geoms:
        verts, idx, tris = [], {}, []
        for f in faces:
            ids = []
            for v in f:
                key = tuple(round(c, 6) for c in v)
                if key not in idx:
                    idx[key] = len(verts)
                    verts.append(key)
                ids.append(idx[key])
            for i in range(1, len(ids) - 1):
                tris += [ids[0], ids[i], ids[i + 1]]
        pos = ' '.join(f'{c:.5f}' for v in verts for c in v)
        out.append(
            f'    <geometry id="{gid}" name="{escape(name)}"><mesh>'
            f'<source id="{gid}-p"><float_array id="{gid}-pa" count="{3 * len(verts)}">{pos}</float_array>'
            f'<technique_common><accessor source="#{gid}-pa" count="{len(verts)}" stride="3">'
            f'<param name="X" type="float"/><param name="Y" type="float"/><param name="Z" type="float"/>'
            f'</accessor></technique_common></source>'
            f'<vertices id="{gid}-v"><input semantic="POSITION" source="#{gid}-p"/></vertices>'
            f'<triangles material="m" count="{len(tris) // 3}"><input semantic="VERTEX" source="#{gid}-v" offset="0"/>'
            f'<p>{" ".join(map(str, tris))}</p></triangles></mesh></geometry>\n')
    out.append('  </library_geometries>\n  <library_visual_scenes>\n    <visual_scene id="scene" name="Chambre">\n')
    out.append(nodes)
    out.append('    </visual_scene>\n  </library_visual_scenes>\n'
               '  <scene><instance_visual_scene url="#scene"/></scene>\n</COLLADA>\n')
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(''.join(out))


# ---------------- export OBJ ----------------
def write_obj(root, path_obj, path_mtl):
    lines, n = [f'mtllib {os.path.basename(path_mtl)}\n'], [0]

    def walk(item, prefix):
        if isinstance(item, Group):
            for c in item.children:
                walk(c, prefix + [item.name])
            return
        name, mat, faces = item
        lines.append(f'o {"/".join(prefix + [name]).replace(" ", "_")}\nusemtl {mat}\n')
        for f in faces:
            for v in f:
                lines.append('v %.5f %.5f %.5f\n' % v)
            lines.append('f ' + ' '.join(str(n[0] + i + 1) for i in range(len(f))) + '\n')
            n[0] += len(f)

    walk(root, [])
    with open(path_obj, 'w', encoding='utf-8') as fh:
        fh.write(''.join(lines))
    with open(path_mtl, 'w', encoding='utf-8') as fh:
        for k, ((r, g, b), a) in MATS.items():
            fh.write(f'newmtl {k}\nKd {r/255:.4f} {g/255:.4f} {b/255:.4f}\nd {a}\n\n')


# ---------------- export STL / DXF (importables dans SketchUp pour iPad) ----------------
MM = 1000.0  # ces deux formats sont écrits en millimètres

# Couleurs AutoCAD (ACI) approchées pour chaque matériau
ACI = {'mur': 255, 'sol': 253, 'blanc': 7, 'pin': 41, 'matelas': 251, 'couette': 255,
       'oreiller': 51, 'coussin': 140, 'rideau': 9, 'vitre': 151, 'bureau': 250, 'noir': 250,
       'gris': 9, 'bleu': 152, 'rouge': 1, 'fonce': 251, 'porte': 7,
       'carrelage': 250, 'miroir': 254, 'laiton': 42, 'carton': 32,
       'bois_fonce': 22, 'tapis': 251, 'faience': 51, 'canape': 254}


def iter_faces(root):
    def walk(item, path):
        if isinstance(item, Group):
            for c in item.children:
                yield from walk(c, path + [item.name])
            return
        name, mat, faces = item
        for f in faces:
            yield path, name, mat, f
    yield from walk(root, [])


def triangles(f):
    for i in range(1, len(f) - 1):
        yield f[0], f[i], f[i + 1]


def write_stl(root, path):
    out = ['solid appartement\n']
    for _, _, _, f in iter_faces(root):
        for a, b, c in triangles(f):
            u = [b[i] - a[i] for i in range(3)]
            v = [c[i] - a[i] for i in range(3)]
            n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
            ln = math.sqrt(sum(x * x for x in n)) or 1.0
            out.append('facet normal %.6f %.6f %.6f\n outer loop\n' % tuple(x / ln for x in n))
            for p in (a, b, c):
                out.append('  vertex %.2f %.2f %.2f\n' % tuple(x * MM for x in p))
            out.append(' endloop\nendfacet\n')
    out.append('endsolid appartement\n')
    with open(path, 'w', encoding='ascii') as fh:
        fh.write(''.join(out))


def write_dxf(root, path):
    """DXF R12 où chaque objet (mur, meuble, porte, fenêtre, sol) est un bloc à un seul niveau.
    SketchUp importe chaque bloc comme un composant séparé et nommé : un toucher le
    sélectionne, on peut le déplacer, le tourner, le supprimer ou l'éclater pour le modifier.
    Chaque pièce de l'appartement a son calque (balise)."""
    import unicodedata

    def ascii_name(s):
        s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode()
        return ''.join(ch if ch.isalnum() else '_' for ch in s).strip('_') or 'Objet'

    used = set()

    def block_name(s):
        base, n = ascii_name(s)[:26], 1
        name = base
        while name.upper() in used:
            n += 1
            name = f'{base}_{n}'
        used.add(name.upper())
        return name

    def points(item):
        if isinstance(item, Group):
            for c in item.children:
                yield from points(c)
        else:
            for f in item[2]:
                yield from f

    def pt(code, p):
        x, y, z = (v * MM for v in p)
        return f'1{code}\n{x:.2f}\n2{code}\n{y:.2f}\n3{code}\n{z:.2f}\n'

    def faces_dxf(mat, faces, layer):
        out = []
        for f in faces:
            quads = [f] if len(f) == 4 else [(a, b, c, c) for a, b, c in triangles(f)]
            for q in quads:
                out.append(f'0\n3DFACE\n8\n{layer}\n62\n{ACI[mat]}\n')
                out.extend(pt(k, p) for k, p in enumerate(q))
        return out

    blocks = []

    def faces_of(item):
        if isinstance(item, Group):
            for c in item.children:
                yield from faces_of(c)
        else:
            for f in item[2]:
                yield item[1], f

    def insert(item, layer):
        """Un objet = un bloc à un seul niveau (ses morceaux sont des faces simples)."""
        pts = list(points(item))
        if not pts:
            return []
        base = tuple(min(p[i] for p in pts) for i in range(3))
        name = block_name(item.name if isinstance(item, Group) else item[0])
        blocks.append(f'0\nBLOCK\n8\n{layer}\n2\n{name}\n70\n0\n' + pt(0, base) + f'3\n{name}\n')
        for mat, f in faces_of(item):
            blocks.extend(faces_dxf(mat, [f], layer))
        blocks.append(f'0\nENDBLK\n8\n{layer}\n')
        # Coordonnées absolues : point de base = point d'insertion.
        return [f'0\nINSERT\n8\n{layer}\n2\n{name}\n' + pt(0, base)]

    # Chaque meuble, mur, sol, porte ou fenêtre est un composant posé directement dans le modèle ;
    # la pièce à laquelle il appartient est donnée par son calque (balise).
    entities = []
    for room in root.children:
        layer = ascii_name(room.name if isinstance(room, Group) else room[0])
        objets = room.children if isinstance(room, Group) else [room]
        for obj in objets:
            entities.extend(insert(obj, layer))

    out = ['0\nSECTION\n2\nHEADER\n9\n$ACADVER\n1\nAC1009\n9\n$INSUNITS\n70\n4\n0\nENDSEC\n',
           '0\nSECTION\n2\nBLOCKS\n'] + blocks + ['0\nENDSEC\n', '0\nSECTION\n2\nENTITIES\n'] + entities
    out.append('0\nENDSEC\n0\nEOF\n')
    with open(path, 'w', encoding='ascii') as fh:
        fh.write(''.join(out))


if __name__ == '__main__':
    here = os.path.dirname(os.path.abspath(__file__))
    root = build()
    base = os.path.join(here, 'appartement')
    write_dae(root, base + '.dae')
    write_obj(root, base + '.obj', base + '.mtl')
    write_stl(root, base + '.stl')
    write_dxf(root, base + '.dxf')
    print('appartement.dae, .obj/.mtl, .stl et .dxf générés.')
