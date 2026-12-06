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
  H placard (vide)   K salon       I cuisine     J entrée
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
    'inox': ((185, 188, 190), 1.0), 'ecran': ((20, 22, 28), 1.0), 'verre_blanc': ((248, 248, 245), 0.85),
    'plante': ((60, 120, 60), 1.0), 'paillasson': ((120, 95, 60), 1.0),
}


class Group:
    """Groupe de pièces ; tf (facultatif) transforme les points du repère local en global."""

    def __init__(self, name, tf=None):
        self.name, self.children, self.tf = name, [], tf  # children: Group ou (nom, mat, faces)

    def sub(self, name):
        g = Group(name, self.tf)
        self.children.append(g)
        return g

    def place(self, name, x0, y0, rot=0, z0=0.0):
        """Sous-groupe dans son propre repère (u, v, z), posé en (x0, y0, z0) et tourné de rot degrés."""
        c, s = {0: (1, 0), 90: (0, 1), 180: (-1, 0), 270: (0, -1)}[rot]
        parent = self.tf

        def tf(u, v, z):
            p = (x0 + c * u - s * v, y0 + s * u + c * v, z0 + z)
            return parent(*p) if parent else p
        g = Group(name, tf)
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

    # Pas de sols : ton fichier SketchUp a déjà sa dalle (les deux sols superposés scintillaient).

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
    radiateur(e.place('Radiateur', fx1 - 0.05, D, 180), fx1 - fx0 - 0.10)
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


# ======================= Bibliothèque de meubles =======================
# Chaque meuble est construit dans son propre repère : u = longueur (le long du mur),
# v = profondeur (0 contre le mur, vers l'avant), z = hauteur. Group.place() le pose
# dans la pièce (origine + rotation de 0/90/180/270°). Un meuble = un composant SketchUp.

def poignee_barre(g, name, u, v, z, long_, vertical=False, mat='inox'):
    if vertical:
        g.box(name, u - 0.006, v, z, 0.012, 0.025, long_, mat)
    else:
        g.box(name, u, v, z - 0.006, long_, 0.025, 0.012, mat)


def radiateur(g, L, h=0.62, z0=0.12, ep=0.07):
    n = max(2, int(L / 0.05))
    pas = L / n
    for i in range(n):
        g.box(f'Élément {i + 1}', i * pas + 0.004, 0.035, z0 + 0.05, pas - 0.008, ep - 0.01, h - 0.10, 'blanc')
    g.box('Collecteur haut', 0, 0.045, z0 + h - 0.05, L, 0.04, 0.05, 'blanc')
    g.box('Collecteur bas', 0, 0.045, z0, L, 0.04, 0.05, 'blanc')
    for u in (0.10, L - 0.13):
        g.box('Console', u, 0, z0 + h - 0.12, 0.03, 0.04, 0.04, 'gris')
    g.cyl('Robinet thermostatique', -0.03, 0.06, z0 + 0.02, 0.018, 0.10, 'blanc', 12)


def canape(g, L=2.10, P=0.90, coul='canape'):
    acc, dos = 0.18, 0.20
    for u in (0.05, L - 0.09):
        for v in (0.05, P - 0.09):
            g.box('Pied', u, v, 0, 0.04, 0.04, 0.07, 'bois_fonce')
    g.box('Socle', 0, 0, 0.07, L, P, 0.16, coul)
    g.box('Accoudoir gauche', 0, 0, 0.23, acc, P, 0.40, coul)
    g.box('Accoudoir droit', L - acc, 0, 0.23, acc, P, 0.40, coul)
    g.box('Dossier', acc, 0, 0.23, L - 2 * acc, dos, 0.55, coul)
    n, gap = 3, 0.01
    w = (L - 2 * acc - (n + 1) * gap) / n
    for i in range(n):
        u = acc + gap + i * (w + gap)
        g.box(f'Coussin assise {i + 1}', u, dos + 0.02, 0.23, w, P - dos - 0.04, 0.17, coul)
        g.box(f'Coussin dossier {i + 1}', u, dos, 0.40, w, 0.16, 0.40, coul)
    g.box('Coussin déco', acc + 0.04, dos + 0.14, 0.40, 0.42, 0.12, 0.40, 'coussin')


def fauteuil(g, L=0.75, P=0.75):
    for u in (0.04, L - 0.08):
        for v in (0.04, P - 0.08):
            g.box('Pied', u, v, 0, 0.04, 0.04, 0.20, 'bois_fonce')
    g.box('Assise', 0, 0, 0.20, L, P, 0.12, 'oreiller')
    g.box('Coussin', 0.10, 0.16, 0.32, L - 0.20, P - 0.18, 0.10, 'oreiller')
    g.box('Dossier', 0, 0, 0.32, L, 0.16, 0.50, 'oreiller')
    g.box('Accoudoir gauche', 0, 0.16, 0.32, 0.10, P - 0.16, 0.24, 'oreiller')
    g.box('Accoudoir droit', L - 0.10, 0.16, 0.32, 0.10, P - 0.16, 0.24, 'oreiller')


def table_basse(g, L=1.10, P=0.60, H=0.42):
    for u in (0.02, L - 0.07):
        for v in (0.02, P - 0.07):
            g.box('Pied', u, v, 0, 0.05, 0.05, H - 0.04, 'bois_fonce')
    g.box('Ceinture avant', 0.02, 0.02, H - 0.10, L - 0.04, 0.02, 0.06, 'bois_fonce')
    g.box('Ceinture arrière', 0.02, P - 0.04, H - 0.10, L - 0.04, 0.02, 0.06, 'bois_fonce')
    g.box('Plateau - cadre avant', 0, 0, H - 0.04, L, 0.06, 0.04, 'bois_fonce')
    g.box('Plateau - cadre arrière', 0, P - 0.06, H - 0.04, L, 0.06, 0.04, 'bois_fonce')
    g.box('Plateau - cadre gauche', 0, 0.06, H - 0.04, 0.06, P - 0.12, 0.04, 'bois_fonce')
    g.box('Plateau - cadre droit', L - 0.06, 0.06, H - 0.04, 0.06, P - 0.12, 0.04, 'bois_fonce')
    g.box('Plateau verre', 0.06, 0.06, H - 0.02, L - 0.12, P - 0.12, 0.01, 'vitre')
    g.box('Tablette basse', 0.07, 0.07, 0.10, L - 0.14, P - 0.14, 0.02, 'bois_fonce')
    g.box('Magazines', 0.15, 0.15, 0.12, 0.30, 0.22, 0.03, 'bleu')


def meuble_tv(g, L=1.60, P=0.42, H=0.45):
    t = 0.02
    g.box('Socle', 0.03, 0.03, 0, L - 0.06, P - 0.06, 0.06, 'noir')
    g.box('Fond', 0, 0, 0.06, L, t, H - 0.06, 'bois_fonce')
    g.box('Dessous', 0, 0, 0.06, L, P, t, 'bois_fonce')
    g.box('Dessus', 0, 0, H - 0.025, L, P, 0.025, 'bois_fonce')
    for u in (0, L - t, L / 3 - t / 2, 2 * L / 3 - t / 2):
        g.box('Montant', u, 0, 0.06, t, P, H - 0.085, 'bois_fonce')
    g.box('Tablette niche', L / 3, t, 0.06 + (H - 0.06) / 2, L / 3, P - t, t, 'bois_fonce')
    for i, u0 in enumerate((0, 2 * L / 3)):
        g.box(f'Porte {i + 1}', u0 + 0.005, P, 0.065, L / 3 - 0.01, 0.018, H - 0.095, 'bois_fonce')
        g.box(f'Bouton {i + 1}', u0 + (L / 3 - 0.06 if i == 0 else 0.04), P + 0.018, H / 2, 0.02, 0.02, 0.02, 'laiton')
    g.box('Box internet', L / 3 + 0.08, 0.05, 0.08, 0.30, 0.18, 0.05, 'noir')
    g.box('Console', L / 3 + 0.05, 0.05, 0.08 + (H - 0.06) / 2, 0.36, 0.28, 0.08, 'blanc')


def television(g, L=1.30, H=0.75):
    g.box('Pied gauche', 0.15, 0.02, 0, 0.06, 0.22, 0.02, 'noir')
    g.box('Pied droit', L - 0.21, 0.02, 0, 0.06, 0.22, 0.02, 'noir')
    g.box('Montant gauche', 0.17, 0.11, 0.02, 0.02, 0.02, 0.07, 'noir')
    g.box('Montant droit', L - 0.19, 0.11, 0.02, 0.02, 0.02, 0.07, 'noir')
    g.box('Dos', 0.05, 0.06, 0.12, L - 0.10, 0.04, H - 0.10, 'fonce')
    g.box('Cadre', 0, 0.10, 0.07, L, 0.03, H, 'noir')
    g.box('Écran', 0.01, 0.13, 0.08, L - 0.02, 0.002, H - 0.02, 'ecran')


def livres(g, u0, u1, v, z, h, seed):
    couls = ['rouge', 'bleu', 'fonce', 'blanc', 'carton', 'coussin', 'noir', 'oreiller']
    u, i = u0 + 0.01, 0
    while u < u1 - 0.05:
        k = (seed * 7 + i * 5) % 11
        ep = 0.02 + 0.005 * (k % 4)
        hh = h * (0.70 + 0.05 * (k % 5))
        if k == 3:                                    # un vide de temps en temps
            u += 0.08
        else:
            g.box(f'Livre {i + 1}', u, v, z, ep, 0.20, hh, couls[(seed + i) % len(couls)])
            u += ep + 0.002
        i += 1


def bibliotheque(g, L, P, H, nrow, mat='bois_fonce', seed=0, garnir=True):
    t = 0.02
    g.box('Côté gauche', 0, 0, 0, t, P, H, mat)
    g.box('Côté droit', L - t, 0, 0, t, P, H, mat)
    g.box('Dessus', t, 0, H - t, L - 2 * t, P, t, mat)
    g.box('Socle', t, 0.02, 0, L - 2 * t, P - 0.02, 0.06, mat)
    g.box('Fond', t, 0, 0.06, L - 2 * t, 0.008, H - 0.06 - t, mat)
    pas = (H - 0.06 - t) / nrow
    for j in range(nrow):
        z = 0.06 + j * pas
        g.box(f'Tablette {j + 1}', t, 0.008, z, L - 2 * t, P - 0.008, t, mat)
        if garnir:
            livres(g, t, L - t, 0.03, z + t, pas - t - 0.03, seed + j)


def casier(g, ncol, nrow, cell=0.335, P=0.39, mat='blanc', boites=None):
    """Étagère à cases type « cube » (bords 4 cm, séparations 2 cm)."""
    te, ti = 0.04, 0.02
    L = 2 * te + ncol * cell + (ncol - 1) * ti
    H = 2 * te + nrow * cell + (nrow - 1) * ti
    g.box('Côté gauche', 0, 0, 0, te, P, H, mat)
    g.box('Côté droit', L - te, 0, 0, te, P, H, mat)
    g.box('Socle', te, 0, 0, L - 2 * te, P, te, mat)
    g.box('Dessus', te, 0, H - te, L - 2 * te, P, te, mat)
    for i in range(1, ncol):
        g.box(f'Montant {i}', te + i * cell + (i - 1) * ti, 0, te, ti, P, H - 2 * te, mat)
    for j in range(1, nrow):
        g.box(f'Tablette {j}', te, 0, te + j * cell + (j - 1) * ti, L - 2 * te, P, ti, mat)
    for (i, j), c in (boites or {}).items():
        u = te + i * (cell + ti)
        z = te + j * (cell + ti)
        g.box(f'Boîte {j + 1}-{i + 1}', u + 0.01, 0.02, z, cell - 0.02, P - 0.03, cell - 0.01, c)
    return L, H


def treteau(g, name, u, P, H, mat='pin'):
    t = g
    t.box(name + ' montant avant', u, 0.05, 0, 0.04, 0.04, H, mat)
    t.box(name + ' montant arrière', u, P - 0.09, 0, 0.04, 0.04, H, mat)
    t.box(name + ' traverse haute', u, 0.05, H - 0.05, 0.04, P - 0.10, 0.05, mat)
    t.box(name + ' traverse basse', u, 0.05, 0.25, 0.04, P - 0.10, 0.03, mat)


def table_dj(g, L=1.20, P=0.60, H=0.73):
    treteau(g, 'Tréteau gauche', 0.08, P, H)
    treteau(g, 'Tréteau droit', L - 0.12, P, H)
    g.box('Plateau', 0, 0, H, L, P, 0.03, 'pin')
    z = H + 0.03
    g.box('Contrôleur DJ', 0.30, 0.12, z, 0.60, 0.35, 0.05, 'noir')
    for u in (0.42, 0.78):
        g.cyl('Jog', u, 0.33, z + 0.05, 0.07, 0.01, 'gris')
    g.box('Table de mixage', 0.555, 0.17, z + 0.05, 0.09, 0.20, 0.005, 'fonce')
    g.box('Ordinateur - base', 0.02, 0.30, z, 0.24, 0.22, 0.015, 'gris')
    g.box('Ordinateur - écran', 0.02, 0.50, z + 0.015, 0.24, 0.01, 0.20, 'noir')
    for u in (0.0, L - 0.16):
        g.box('Enceinte', u + 0.005, 0.02, z, 0.15, 0.18, 0.25, 'noir')
        g.cyl('Membrane', u + 0.08, 0.20, z + 0.10, 0.045, 0.004, 'fonce')
    g.box('Casque', 0.95, 0.30, z, 0.14, 0.16, 0.06, 'noir')


def caisson_bas(g, name, u, w, P=0.60, H=0.87, tiroirs=False):
    g.box(name + ' corps', u, 0.02, 0.10, w, P - 0.04, H - 0.10, 'blanc')
    g.box(name + ' plinthe', u, 0.02, 0, w, P - 0.08, 0.10, 'fonce')
    if tiroirs:
        hs = [0.18, 0.27, 0.27]
        z = 0.10
        for k, hh in enumerate(reversed(hs)):
            g.box(f'{name} tiroir {k + 1}', u + 0.003, P - 0.02, z + 0.002, w - 0.006, 0.02, hh - 0.004, 'blanc')
            poignee_barre(g, f'{name} poignée {k + 1}', u + w / 2 - 0.08, P, z + hh - 0.04, 0.16)
            z += hh
    else:
        g.box(name + ' porte', u + 0.003, P - 0.02, 0.102, w - 0.006, 0.02, H - 0.104, 'blanc')
        poignee_barre(g, name + ' poignée', u + w / 2 - 0.08, P, H - 0.06, 0.16)


def frigo(g):
    """Réfrigérateur 60 x 62 cm, 1,80 m."""
    g.box('Frigo - corps', 0.0, 0.0, 0, 0.60, 0.62, 1.80, 'blanc')
    g.box('Frigo - porte haute', 0.003, 0.62, 0.62, 0.594, 0.02, 1.175, 'blanc')
    g.box('Frigo - porte basse', 0.003, 0.62, 0.01, 0.594, 0.02, 0.60, 'blanc')
    poignee_barre(g, 'Frigo - poignée haute', 0.55, 0.64, 0.70, 0.40, vertical=True)
    poignee_barre(g, 'Frigo - poignée basse', 0.55, 0.64, 0.30, 0.25, vertical=True)


def cuisiniere(g, P=0.60):
    """Cuisinière 60 cm (four + 4 foyers)."""
    cu = 0.0
    g.box('Cuisinière - corps', cu, 0.0, 0, 0.60, P, 0.90, 'blanc')
    g.box('Cuisinière - porte four', cu + 0.03, P, 0.15, 0.54, 0.02, 0.50, 'blanc')
    g.box('Cuisinière - hublot', cu + 0.09, P + 0.02, 0.25, 0.42, 0.002, 0.30, 'ecran')
    poignee_barre(g, 'Cuisinière - poignée', cu + 0.10, P + 0.02, 0.62, 0.40)
    g.box('Cuisinière - bandeau', cu, P - 0.01, 0.72, 0.60, 0.02, 0.16, 'gris')
    for k in range(4):
        g.cyl(f'Bouton {k + 1}', cu + 0.12 + k * 0.12, P + 0.015, 0.80, 0.018, 0.02, 'noir', 12)
    g.box('Table de cuisson', cu, 0.0, 0.90, 0.60, P, 0.01, 'noir')
    for k, (du, dv, r) in enumerate([(0.16, 0.16, 0.09), (0.44, 0.16, 0.07), (0.16, 0.44, 0.07), (0.44, 0.44, 0.09)]):
        g.cyl(f'Foyer {k + 1}', cu + du, dv, 0.91, r, 0.003, 'fonce')


def hotte(g):
    g.box('Hotte', 0, 0, 1.45, 0.60, 0.48, 0.12, 'inox')
    g.box('Hotte - cheminée', 0.18, 0, 1.57, 0.24, 0.25, H - 1.57, 'inox')


def cuisine_lineaire(g, L=3.65):
    """Meubles de cuisine le long d'un mur : caissons, plan, évier, meubles hauts (u 0.60 .. L).
    Le frigo (u 0 .. 0.60), la cuisinière et la hotte (u 1.60 .. 2.20) sont des composants à part."""
    P, H = 0.60, 0.87
    # Caissons et équipements
    caisson_bas(g, 'Caisson 1', 0.60, 0.50, P, H, tiroirs=True)
    caisson_bas(g, 'Caisson 2', 1.10, 0.50, P, H)
    cu = 1.60                                       # emplacement de la cuisinière (composant à part)
    # Caisson + évier
    caisson_bas(g, 'Caisson 3', 2.20, 0.40, P, H)
    caisson_bas(g, 'Caisson évier', 2.60, 0.80, P, H)
    caisson_bas(g, 'Caisson 4', 3.40, L - 3.40, P, H)
    # Plan de travail (en deux morceaux, de part et d'autre de la cuisinière)
    g.box('Plan de travail gauche', 0.60, 0, H, 1.00, P + 0.02, 0.04, 'bureau')
    g.box('Plan de travail droit', 2.20, 0, H, L - 2.20, P + 0.02, 0.04, 'bureau')
    # Évier (posé sur le plan)
    eu = 2.70
    for nom, du, dv, lu, lv in [('avant', 0, 0.50, 0.60, 0.04), ('arrière', 0, 0.08, 0.60, 0.04),
                                ('gauche', 0, 0.12, 0.04, 0.38), ('milieu', 0.38, 0.12, 0.02, 0.38),
                                ('droit', 0.56, 0.12, 0.04, 0.38)]:
        g.box('Évier - bord ' + nom, eu + du, dv, H + 0.04, lu, lv, 0.005, 'inox')
    g.box('Évier - cuve', eu + 0.04, 0.12, H - 0.12, 0.34, 0.38, 0.165, 'fonce')
    g.box('Évier - égouttoir', eu + 0.40, 0.12, H + 0.045, 0.16, 0.38, 0.003, 'inox')
    g.cyl('Mitigeur', eu + 0.21, 0.06, H + 0.045, 0.025, 0.30, 'inox', 12)
    g.box('Bec', eu + 0.20, 0.06, H + 0.32, 0.02, 0.20, 0.02, 'inox')
    # Crédence, meubles hauts, hotte
    g.box('Crédence', 0.60, 0, H + 0.04, L - 0.60, 0.01, 0.59, 'faience')
    hz, hp = 1.50, 0.35
    for k, (u, w) in enumerate([(0.60, 0.50), (1.10, 0.50), (2.20, 0.40), (2.60, 0.80), (3.40, L - 3.40)]):
        g.box(f'Meuble haut {k + 1}', u, 0, hz, w, hp - 0.02, 0.70, 'blanc')
        g.box(f'Meuble haut {k + 1} porte', u + 0.003, hp - 0.02, hz + 0.002, w - 0.006, 0.02, 0.696, 'blanc')
        poignee_barre(g, f'Meuble haut {k + 1} poignée', u + w / 2 - 0.08, hp, hz + 0.05, 0.16)
    # Petits objets
    g.box('Bouilloire', 1.20, 0.15, H + 0.04, 0.16, 0.16, 0.24, 'noir')
    g.box('Planche à découper', 0.75, 0.05, H + 0.04, 0.40, 0.02, 0.28, 'pin')
    g.box('Micro-ondes', 3.42, 0.10, H + 0.04, 0.22, 0.40, 0.28, 'noir')


def baignoire(g, L=1.70, P=0.72, H=0.55):
    e = 0.08
    g.box('Tablier', 0, P - 0.02, 0, L, 0.02, H - 0.02, 'blanc')
    g.box('Fond', 0, 0, 0, L, P - 0.02, 0.12, 'blanc')
    g.box('Rebord arrière', 0, 0, 0.12, L, e, H - 0.12, 'blanc')
    g.box('Rebord avant', 0, P - e, 0.12, L, e - 0.02, H - 0.12, 'blanc')
    g.box('Rebord tête', 0, e, 0.12, e + 0.04, P - 2 * e, H - 0.12, 'blanc')
    g.box('Rebord pieds', L - e, e, 0.12, e, P - 2 * e, H - 0.12, 'blanc')
    g.box('Fond de cuve', e + 0.04, e, 0.12, L - 2 * e - 0.04, P - 2 * e, 0.005, 'blanc')
    g.cyl('Mitigeur bain', L - 0.25, 0.04, 0.75, 0.03, 0.08, 'inox', 12)
    g.box('Bec bain', L - 0.26, 0.04, 0.78, 0.02, 0.14, 0.02, 'inox')
    g.cyl('Douchette', L - 0.20, 0.03, 1.40, 0.035, 0.03, 'inox', 12)
    g.box('Barre de douche', L - 0.215, 0.0, 1.00, 0.015, 0.02, 0.90, 'inox')
    g.box('Tringle rideau', 0, P - 0.06, 2.00, L, 0.02, 0.02, 'inox')
    g.box('Rideau de douche', 0.80, P - 0.07, H, L - 0.80, 0.02, 2.00 - H, 'rideau')
    g.box('Faïence', 0, 0, H, L, 0.005, 1.25, 'faience')
    g.box('Flacons', 0.20, 0.01, H, 0.25, 0.06, 0.20, 'bleu')


def lavabo_colonne(g, L=0.55, P=0.45):
    g.box('Colonne', L / 2 - 0.09, 0.02, 0, 0.18, 0.18, 0.72, 'blanc')
    g.box('Vasque - corps', 0, 0, 0.72, L, P, 0.14, 'blanc')
    g.box('Vasque - creux', 0.06, 0.12, 0.80, L - 0.12, P - 0.18, 0.065, 'gris')
    g.cyl('Mitigeur', L / 2, 0.06, 0.86, 0.022, 0.14, 'inox', 12)
    g.box('Bec', L / 2 - 0.01, 0.06, 0.97, 0.02, 0.10, 0.02, 'inox')
    g.box('Miroir', -0.05, 0.0, 1.10, L + 0.10, 0.01, 0.60, 'miroir')
    g.box('Tablette', 0, 0.0, 1.02, L, 0.12, 0.015, 'verre_blanc')
    g.cyl('Gobelet', 0.10, 0.06, 1.035, 0.03, 0.10, 'bleu', 12)
    g.box('Porte-serviette', L + 0.05, 0.0, 0.95, 0.04, 0.06, 0.02, 'inox')
    g.box('Serviette', L + 0.05, 0.02, 0.55, 0.04, 0.30, 0.40, 'coussin')


def wc_suspendu(g):
    """WC posé au sol avec réservoir (u = 0.36 de large, v vers l'avant)."""
    w = 0.36
    g.box('Réservoir', 0, 0, 0.40, w, 0.17, 0.40, 'blanc')
    g.box('Couvercle réservoir', -0.01, -0.005, 0.80, w + 0.02, 0.18, 0.02, 'blanc')
    g.cyl('Bouton chasse', w / 2, 0.085, 0.82, 0.03, 0.01, 'inox', 12)
    g.box('Pied', w / 2 - 0.10, 0.12, 0, 0.20, 0.30, 0.30, 'blanc')
    g.cyl('Cuvette', w / 2, 0.42, 0.22, 0.18, 0.18, 'blanc')
    g.box('Cuvette arrière', 0.02, 0.17, 0.22, w - 0.04, 0.25, 0.18, 'blanc')
    g.cyl('Abattant', w / 2, 0.42, 0.40, 0.19, 0.025, 'blanc')
    g.box('Couvercle relevé', 0.01, 0.18, 0.425, w - 0.02, 0.02, 0.42, 'blanc')
    g.box('Brosse WC', w + 0.08, 0.02, 0, 0.10, 0.10, 0.38, 'gris')


def lave_mains(g, L=0.40, P=0.25):
    g.box('Lave-mains', 0, 0, 0.75, L, P, 0.12, 'blanc')
    g.box('Creux', 0.05, 0.08, 0.80, L - 0.10, P - 0.12, 0.071, 'gris')
    g.cyl('Robinet', L / 2, 0.04, 0.87, 0.018, 0.12, 'inox', 12)
    g.box('Bec', L / 2 - 0.008, 0.04, 0.96, 0.016, 0.08, 0.016, 'inox')
    g.box('Siphon', L / 2 - 0.03, 0.05, 0.45, 0.06, 0.06, 0.30, 'inox')
    g.box('Miroir', 0.0, 0.0, 1.10, L, 0.01, 0.40, 'miroir')
    g.box('Savon', 0.04, 0.03, 0.87, 0.06, 0.06, 0.14, 'coussin')


def meuble_chaussures(g, L=0.77, P=0.39, H=1.47, nrow=4):
    bibliotheque(g, L, P, H, nrow, mat='blanc', garnir=False)
    pas = (H - 0.08) / nrow
    for j in range(nrow - 1):
        z = 0.08 + j * pas
        for k in range(int((L - 0.06) / 0.23)):
            u = 0.05 + k * 0.23
            g.box(f'Chaussure {j + 1}-{k + 1}a', u, 0.05, z, 0.09, 0.28, 0.10, ['noir', 'blanc', 'bleu', 'carton'][(j + k) % 4])
            g.box(f'Chaussure {j + 1}-{k + 1}b', u + 0.10, 0.05, z, 0.09, 0.28, 0.10, ['noir', 'blanc', 'bleu', 'carton'][(j + k) % 4])


def portemanteau(g):
    g.cyl('Pied', 0, 0, 0, 0.20, 0.025, 'noir', 24)
    g.cyl('Mât', 0, 0, 0.025, 0.018, 1.75, 'noir', 12)
    g.cyl('Tête', 0, 0, 1.775, 0.03, 0.03, 'noir', 12)
    for k, (u0, v0, lu, lv) in enumerate([(0, -0.01, 0.14, 0.02), (-0.14, -0.01, 0.14, 0.02),
                                          (-0.01, 0, 0.02, 0.14), (-0.01, -0.14, 0.02, 0.14)]):
        g.box(f'Patère {k + 1}', u0, v0, 1.62, lu, lv, 0.02, 'noir')
    g.box('Manteau', 0.08, -0.20, 0.90, 0.10, 0.40, 0.72, 'fonce')
    g.box('Sac', -0.20, -0.12, 1.10, 0.06, 0.26, 0.30, 'carton')


def aspirateur(g):
    g.box('Corps', 0, 0, 0.04, 0.38, 0.24, 0.22, 'rouge')
    for u in (0.05, 0.30):
        for v in (0.0, 0.22):
            g.cyl('Roue', u, v + 0.01, 0, 0.04, 0.04, 'noir', 12)
    g.cyl('Tube', 0.36, 0.12, 0.05, 0.018, 0.80, 'inox', 12)
    g.box('Brosse', 0.30, 0.02, 0, 0.12, 0.20, 0.04, 'noir')


# ======================= Autres pièces (coordonnées du plan) =======================
def chambre2(root):
    c = root.sub('Chambre 2 (B)')
    radiateur(c.place('Radiateur', 0.15, -0.80, 270), 1.75)
    s = c.sub('Sac de voyage')
    s.rect('Sac', 0.40, -3.20, 0.75, -2.70, 0, 0.32, 'bleu')
    s.rect('Poignée', 0.55, -3.10, 0.60, -2.80, 0.32, 0.36, 'noir')


def couloir(root):
    c = root.sub('Couloir (C+G)')
    meuble_chaussures(c.place('Étagère à chaussures', 6.95, 1.45, 90), L=0.58, P=0.28, H=0.60, nrow=2)
    aspirateur(c.place('Aspirateur', 6.55, 2.08, 0))
    b = c.sub('Balai')
    b.cyl('Manche', 6.90, 2.37, 0.04, 0.012, 1.26, 'rouge', 8)
    b.rect('Brosse', 6.82, 2.33, 6.95, 2.41, 0, 0.05, 'noir')
    for i, (x, y) in enumerate([(5.47, 0.0), (5.70, 1.86)]):
        p = c.sub(f'Plafonnier couloir {i + 1}')
        p.cyl('Socle', x, y, H - 0.02, 0.15, 0.02, 'blanc')
        p.cyl('Globe', x, y, H - 0.08, 0.13, 0.06, 'verre_blanc')


def wc(root):
    w = root.sub('WC (D)')
    wc_suspendu(w.place('WC', 6.68, 1.30, 180))
    lave_mains(w.place('Lave-mains', 6.95, -0.28, 90))
    d = w.sub('Dérouleur')
    d.rect('Support', 6.94, 0.75, 6.95, 0.90, 0.70, 0.85, 'inox')
    d.cyl('Rouleau', 6.885, 0.825, 0.72, 0.055, 0.11, 'blanc', 16)
    p = w.sub('Plafonnier WC')
    p.cyl('Socle', 6.50, 0.48, H - 0.02, 0.14, 0.02, 'blanc')
    p.cyl('Globe', 6.50, 0.48, H - 0.07, 0.12, 0.05, 'verre_blanc')


def salle_de_bain(root):
    b = root.sub('Salle de bain (F)')
    baignoire(b.place('Baignoire', 5.0, -3.35, 0))
    lavabo_colonne(b.place('Lavabo', 6.95, -2.45, 90))
    t = b.sub('Tapis de bain')
    t.rect('Tapis', 5.55, -2.55, 6.15, -2.15, 0, 0.01, 'coussin')
    k = b.sub('Panier à linge')
    k.cyl('Panier', 5.25, -2.40, 0, 0.17, 0.55, 'pin')


def salon(root):
    s = root.sub('Salon (K)')
    meuble_tv(s.place('Meuble TV', 1.90, 3.50, 0))
    television(s.place('Télévision', 2.05, 3.53, 0, z0=0.45))
    for i, x in enumerate((1.40, 4.00)):
        a = s.sub(f'Applique {i + 1}')
        a.rect('Platine', x - 0.06, 3.50, x + 0.06, 3.52, 1.84, 1.96, 'blanc')
        a.cyl('Globe', x, 3.62, 1.86, 0.10, 0.10, 'verre_blanc')
    bibliotheque(s.place('Étagère bois 1', 4.75, 3.50, 90), 1.10, 0.35, 1.50, 4, seed=1)
    bibliotheque(s.place('Étagère bois 2', 4.75, 4.62, 90), 0.80, 0.35, 1.10, 3, seed=5)
    t = s.sub('Tapis')
    t.rect('Tapis', 1.70, 4.20, 3.70, 5.60, 0, 0.012, 'tapis')
    t.rect('Bordure', 1.75, 4.25, 3.65, 4.30, 0.012, 0.014, 'gris')
    t.rect('Bordure', 1.75, 5.50, 3.65, 5.55, 0.012, 0.014, 'gris')
    table_basse(s.place('Table basse', 2.15, 4.40, 0))
    canape(s.place('Canapé', 3.75, 6.30, 180))
    p = s.sub('Plaid')
    p.rect('Plaid', 2.40, 5.55, 3.40, 6.10, 0.40, 0.43, 'fonce')
    fauteuil(s.place('Fauteuil', 0.40, 4.95, 270))
    radiateur(s.place('Radiateur', 0.15, 6.00, 270), 1.90)
    L, Hh = casier(s.place('Étagère blanche', 5.95, 6.70, 90), 2, 4,
                   boites={(0, 0): 'bleu', (1, 1): 'carton', (0, 3): 'fonce'})
    table_dj(s.place('Table DJ', 6.90, 5.05, 90))
    pl = s.sub('Plante')
    pl.cyl('Pot', 0.50, 3.80, 0, 0.16, 0.30, 'fonce')
    pl.cyl('Terre', 0.50, 3.80, 0.30, 0.15, 0.01, 'bois_fonce')
    for k in range(5):
        a = 2 * math.pi * k / 5
        pl.box(f'Feuillage {k + 1}', 0.50 + 0.10 * math.cos(a) - 0.09, 3.80 + 0.10 * math.sin(a) - 0.09,
               0.35 + 0.08 * k, 0.18, 0.18, 0.45, 'plante')


def cuisine(root):
    k = root.sub('Cuisine (I)')
    # Repère de la cuisine : u = 0 au mur de l'entrée (X 3.80), vers la façade ; dos au mur Y 9.85.
    frigo(k.place('Frigo', 3.80, 9.85, 180))
    cuisiniere(k.place('Cuisinière', 3.80 - 1.60, 9.85, 180))
    hotte(k.place('Hotte', 3.80 - 1.60, 9.85, 180))
    cuisine_lineaire(k.place('Meubles de cuisine', 3.80, 9.85, 180), L=3.65)


def entree(root):
    n = root.sub('Entrée (J)')
    meuble_chaussures(n.place('Étagère à chaussures', 4.87, 9.85, 180))
    portemanteau(n.place('Portemanteau', 5.62, 9.55, 0))
    p = n.sub('Paillasson')
    p.rect('Paillasson', 5.35, 8.85, 5.92, 9.45, 0, 0.015, 'paillasson')
    t = n.sub('Tableau électrique')
    t.rect('Coffret', 3.95, 9.35, 4.03, 9.75, 1.40, 1.90, 'blanc')
    t.rect('Porte', 4.03, 9.36, 4.04, 9.74, 1.41, 1.89, 'gris')
    m = n.sub('Miroir entrée')
    m.rect('Miroir', 5.94, 8.40, 5.95, 8.60, 1.10, 1.80, 'miroir')


def build():
    root = Group('Appartement')
    structure(root)
    chambre(root)
    chambre2(root)
    couloir(root)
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
def _palette_aci():
    """Palette AutoCAD (ACI) telle que SketchUp la lit : 10-249 = 24 teintes x 5 luminosités x 2 saturations."""
    import colorsys
    pal = {1: (255, 0, 0), 2: (255, 255, 0), 3: (0, 255, 0), 4: (0, 255, 255), 5: (0, 0, 255),
           6: (255, 0, 255), 7: (255, 255, 255), 8: (128, 128, 128), 9: (192, 192, 192)}
    for i in range(10, 250):
        h = ((i // 10) - 1) * 15 / 360
        j = i % 10
        r, g, b = colorsys.hsv_to_rgb(h, 1, 1)
        if j % 2:                                   # teinte pâle
            r, g, b = (r + 1) / 2, (g + 1) / 2, (b + 1) / 2
        k = (1.0, 0.8, 0.6, 0.5, 0.3)[j // 2]
        pal[i] = tuple(round(255 * c * k) for c in (r, g, b))
    for i, v in zip(range(250, 256), (51, 91, 132, 173, 214, 255)):
        pal[i] = (v, v, v)
    return pal


def _aci_proche(rgb):
    pal = _palette_aci()
    return min(pal, key=lambda i: sum((a - b) ** 2 for a, b in zip(pal[i], rgb)))


# Couleur AutoCAD la plus proche de chaque matériau (le DXF R12 n'a que cette palette)
ACI = {nom: _aci_proche(rgb) for nom, (rgb, _) in MATS.items()}
# Retouches : pour les couleurs sombres peu saturées, la plus proche « en chiffres » tire vers l'olive ou le bleu-vert.
ACI.update({'mur': 255, 'couette': 255, 'bois_fonce': 37, 'carrelage': 251, 'tapis': 251, 'faience': 51})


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
