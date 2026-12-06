#!/usr/bin/env python3
"""Génère la chambre en fichiers 3D importables (COLLADA .dae et OBJ/MTL),
pour les versions de SketchUp sans console Ruby (iPad, Web).

Même géométrie que chambre.rb. Usage : python3 generer_modele.py
Produit chambre.dae, chambre.obj et chambre.mtl dans le dossier du script.
Repère : X = largeur, Y = longueur (porte -> fenêtre), Z = hauteur, en mètres.
"""
import math
import os
from xml.sax.saxutils import escape

W, D, H, EP = 3.00, 4.50, 2.60, 0.10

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
    def __init__(self, name):
        self.name, self.children = name, []  # children: Group ou (nom, mat, faces)

    def sub(self, name):
        g = Group(name)
        self.children.append(g)
        return g

    def box(self, name, x, y, z, w, d, h, mat):
        p = [(x + dx, y + dy, z + dz) for dz in (0, h) for dy in (0, d) for dx in (0, w)]
        # indices : 0..3 bas (x0y0, x1y0, x0y1, x1y1), 4..7 haut
        f = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
        self.children.append((name, mat, [[p[i] for i in q] for q in f]))

    def cyl(self, name, cx, cy, z, r, h, mat, seg=24):
        ring = [(cx + r * math.cos(2 * math.pi * i / seg), cy + r * math.sin(2 * math.pi * i / seg)) for i in range(seg)]
        bot = [(a, b, z) for a, b in ring]
        top = [(a, b, z + h) for a, b in ring]
        faces = [list(reversed(bot)), top]
        for i in range(seg):
            j = (i + 1) % seg
            faces.append([bot[i], bot[j], top[j], top[i]])
        self.children.append((name, mat, faces))


CELL, TE, TI, PROF = 0.335, 0.04, 0.02, 0.39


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


def build():
    e = Group('Chambre')
    e.box('Sol', 0, 0, -0.02, W, D, 0.02, 'sol')

    murs = e.sub('Murs')
    murs.box('Mur gauche', -EP, -EP, 0, EP, D + 2 * EP, H, 'mur')
    murs.box('Mur droit', W, -EP, 0, EP, D + 2 * EP, H, 'mur')
    fx0, fx1, fz0, fz1 = 0.45, W - 0.40, 0.88, 2.40
    murs.box('Fond - allège', 0, D, 0, W, EP, fz0, 'mur')
    murs.box('Fond - linteau', 0, D, fz1, W, EP, H - fz1, 'mur')
    murs.box('Fond - gauche', 0, D, fz0, fx0, EP, fz1 - fz0, 'mur')
    murs.box('Fond - droite', fx1, D, fz0, W - fx1, EP, fz1 - fz0, 'mur')
    px0, pl, ph = PORTE_X0, 0.83, 2.04
    px1 = px0 + pl
    # Niche à balai : ouverte sur le couloir, elle entre dans le coin de la chambre
    murs.box('Pilier niche/porte', NI_X1, -EP, 0, px0 - NI_X1, EP, H, 'mur')
    murs.box('Niche - côté', NI_X1, 0, 0, EP, NI_Y1 + EP, H, 'mur')
    murs.box('Niche - fond', 0, NI_Y1, 0, NI_X1, EP, H, 'mur')
    murs.box('Porte - droite', px1, -EP, 0, W - px1, EP, H, 'mur')
    murs.box('Porte - imposte', px0, -EP, ph, pl, EP, H - ph, 'mur')
    murs.box('Retombée plafond', W - 0.30, 0, H - 0.18, 0.30, D, 0.18, 'mur')

    porte = e.sub('Porte')
    porte.box('Vantail', px0, 0, 0, 0.04, pl - 0.02, ph - 0.01, 'porte')
    porte.box('Imposte vitrée', px0 - 0.005, 0.15, 1.35, 0.05, 0.50, 0.40, 'noir')
    porte.box('Chambranle G', px0 - 0.06, -0.01, 0, 0.06, 0.02, ph + 0.06, 'porte')
    porte.box('Chambranle D', px1, -0.01, 0, 0.06, 0.02, ph + 0.06, 'porte')
    porte.box('Chambranle H', px0 - 0.06, -0.01, ph, pl + 0.12, 0.02, 0.06, 'porte')

    fen = e.sub('Fenêtre')
    cad = 0.06
    fen.box('Cadre bas', fx0, D, fz0, fx1 - fx0, 0.06, cad, 'blanc')
    fen.box('Cadre haut', fx0, D, fz1 - cad, fx1 - fx0, 0.06, cad, 'blanc')
    fen.box('Cadre gauche', fx0, D, fz0, cad, 0.06, fz1 - fz0, 'blanc')
    fen.box('Cadre droit', fx1 - cad, D, fz0, cad, 0.06, fz1 - fz0, 'blanc')
    xm = (fx0 + fx1) / 2
    fen.box('Meneau', xm - cad / 2, D, fz0, cad, 0.06, fz1 - fz0, 'blanc')
    fen.box('Vitrage gauche', fx0 + cad, D + 0.03, fz0 + cad, xm - fx0 - 1.5 * cad, 0.01, fz1 - fz0 - 2 * cad, 'vitre')
    fen.box('Vitrage droit', xm + cad / 2, D + 0.03, fz0 + cad, fx1 - xm - 1.5 * cad, 0.01, fz1 - fz0 - 2 * cad, 'vitre')
    fen.box('Appui bois', fx0 - 0.05, D - 0.20, fz0 - 0.03, fx1 - fx0 + 0.10, 0.22, 0.03, 'pin')
    fen.box('Cache-tringle', fx0 - 0.10, D - 0.22, fz1, fx1 - fx0 + 0.20, 0.22, 0.10, 'blanc')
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

    couloir(e)
    appartement(e)
    return e


# ---------------- Couloir, placard, niche et WC (devant la porte de la chambre, Y < 0) ----------------
# Disposition reconstituée d'après les photos ; dimensions estimées (aucune mesure).
# Le couloir longe le mur de la chambre (axe X). En sortant de la chambre :
#   - à gauche (X+), juste à côté : la porte du salon ;
#   - en face : le placard (penderie) ;
#   - à droite (X-) : la niche à balai (dans le coin de la chambre), la porte à imposte
#     vitrée des WC, puis la porte d'entrée au bout ; en face des WC, une porte (pièce non modélisée).
PORTE_X0 = 1.20                # porte de la chambre : X 1.20 .. 2.03
NI_X1, NI_Y1 = 0.80, 0.60      # niche à balai : X 0..0.80, Y -EP..0.60
CY0, CY1 = -1.00, -EP          # couloir : largeur 0.90 m
CX_E, CX_S = -1.00, 2.15       # porte d'entrée (X-) .. porte du salon (X+, à côté de la chambre)
PL_X0, PL_X1, PL_P = 1.10, 1.95, 0.70     # placard : en face de la porte de la chambre
WC_X0, WC_X1, WC_P = -1.00, -0.10, 1.20   # WC : derrière la porte à imposte, côté chambre (Y+)
PI_X0, PI_X1 = -0.88, -0.15               # porte à imposte vitrée : juste après la niche


def couloir(e):
    c = e.sub('Couloir')
    ph = 2.04
    yb = CY0 - EP                       # face arrière du mur côté placard/WC

    c.box('Sol couloir', CX_E, CY0, -0.02, CX_S - CX_E, CY1 - CY0, 0.02, 'sol')
    c.box('Sol niche', 0, -EP, -0.02, NI_X1, NI_Y1 + EP, 0.02, 'sol')
    c.box('Sol placard', PL_X0, yb - PL_P, -0.02, PL_X1 - PL_X0, PL_P + EP, 0.02, 'sol')

    m = c.sub('Murs couloir')
    # Côté chambre (Y+), à gauche de la niche, avec la porte à imposte
    m.box('Mur côté chambre 1', CX_E - EP, -EP, 0, PI_X0 - CX_E + EP, EP, H, 'mur')
    m.box('Mur côté chambre 2', PI_X1, -EP, 0, -EP - PI_X1, EP, H, 'mur')
    m.box('Mur côté chambre imposte', PI_X0, -EP, ph, PI_X1 - PI_X0, EP, H - ph, 'mur')
    # Côté placard / WC (Y-)
    pw0, pw1 = CX_E + 0.10, CX_E + 0.10 + 0.73   # porte en face des WC
    m.box('Mur face 1', CX_E - EP, yb, 0, pw0 - CX_E + EP, EP, H, 'mur')
    m.box('Mur face 2', pw1, yb, 0, PL_X0 - pw1, EP, H, 'mur')
    m.box('Mur face 3', PL_X1, yb, 0, CX_S + EP - PL_X1, EP, H, 'mur')
    m.box('Imposte porte face', pw0, yb, ph, pw1 - pw0, EP, H - ph, 'mur')
    m.box('Imposte placard', PL_X0, yb, ph, PL_X1 - PL_X0, EP, H - ph, 'mur')
    # Bouts du couloir avec porte d'entrée et porte du salon
    d0, d1 = CY0 + 0.035, CY0 + 0.035 + 0.83
    for name, x in (("Bout entrée", CX_E - EP), ('Bout salon', CX_S)):
        m.box(name + ' a', x, yb, 0, EP, d0 - yb, H, 'mur')
        m.box(name + ' b', x, d1, 0, EP, 0 - d1, H, 'mur')
        m.box(name + ' imposte', x, d0, ph, EP, d1 - d0, H - ph, 'mur')
    # Placard
    m.box('Placard - fond', PL_X0 - EP, yb - PL_P - EP, 0, PL_X1 - PL_X0 + 2 * EP, EP, H, 'mur')
    m.box('Placard - côté salon', PL_X1, yb - PL_P, 0, EP, PL_P, H, 'mur')
    m.box('Placard - côté WC', PL_X0 - EP, yb - PL_P, 0, EP, PL_P, H, 'mur')
    # WC (côté chambre ; le mur gauche de la chambre sépare WC et chambre)
    m.box('WC - fond', WC_X0 - EP, WC_P, 0, WC_X1 - WC_X0 + EP, EP, H, 'mur')
    m.box('WC - côté entrée', WC_X0 - EP, -EP, 0, EP, WC_P + EP, H, 'mur')

    # Portes (fermées)
    p = c.sub('Portes couloir')
    p.box('Porte chambre 2', CX_E - 0.06, d0, 0, 0.04, d1 - d0, ph - 0.01, 'porte')
    p.box('Porte salon', CX_S + 0.03, d0, 0, 0.04, d1 - d0, ph - 0.01, 'porte')
    p.box('Imposte vitrée SdB', pw0 + 0.15, yb + 0.025, 1.55, 0.40, 0.05, 0.35, 'vitre')
    p.box('Porte salle de bain', pw0, yb + 0.03, 0, pw1 - pw0, 0.04, ph - 0.01, 'porte')
    p.box('Porte WC (imposte)', PI_X0, -0.07, 0, PI_X1 - PI_X0, 0.04, ph - 0.01, 'porte')
    p.box('Imposte vitrée', PI_X0 + 0.15, -0.075, 1.55, 0.40, 0.05, 0.35, 'vitre')

    # Placard : tablette, tringle, carton, ventilateur, panneaux appuyés
    pl = c.sub('Placard')
    yf = yb - PL_P                      # fond du placard
    pl.box('Tablette', PL_X0, yf, 1.90, PL_X1 - PL_X0, 0.45, 0.02, 'blanc')
    pl.box('Tringle', PL_X0, yf + 0.30, 1.75, PL_X1 - PL_X0, 0.025, 0.025, 'laiton')
    pl.box('Carton', PL_X0 + 0.05, yf + 0.03, 1.92, 0.40, 0.38, 0.22, 'carton')
    pl.box('Panneaux appuyés', PL_X1 - 0.45, yf + 0.02, 0, 0.42, 0.08, 1.10, 'noir')
    pl.cyl('Ventilateur', PL_X0 + 0.20, yf + 0.20, 0, 0.12, 0.60, 'gris', 12)
    pl.cyl('Applique placard', PL_X0 + 0.02, yb - 0.35, 2.10, 0.15, 0.03, 'blanc')

    # Niche à balai : balai, étagère à chaussures, aspirateur
    c.cyl('Balai', 0.08, NI_Y1 - 0.05, 0, 0.012, 1.30, 'rouge', 8)
    c.box('Étagère à chaussures', NI_X1 - 0.30, 0.0, 0, 0.28, 0.58, 0.60, 'blanc')
    c.box('Aspirateur', 0.15, -0.05, 0, 0.25, 0.40, 0.25, 'rouge')

    # WC
    wc = c.sub('WC')
    wf = WC_P                           # mur du fond des WC
    xm = (WC_X0 + WC_X1) / 2
    wc.box('Sol carrelé', WC_X0, -EP, -0.015, WC_X1 - WC_X0, WC_P + EP, 0.02, 'carrelage')
    wc.box('Réservoir', xm - 0.18, wf - 0.17, 0.40, 0.36, 0.17, 0.42, 'blanc')
    wc.box('Cuvette', xm - 0.18, wf - 0.40, 0, 0.36, 0.30, 0.40, 'blanc')
    wc.cyl('Abattant', xm, wf - 0.33, 0.40, 0.18, 0.03, 'blanc')
    wc.box('Dérouleur encastré', WC_X1 - 0.01, wf - 0.55, 0.70, 0.01, 0.15, 0.15, 'blanc')
    wc.box('Lave-mains', WC_X0, wf - 0.85, 0.75, 0.25, 0.40, 0.12, 'blanc')
    wc.box('Miroir', WC_X0, wf - 0.90, 1.15, 0.01, 0.50, 0.38, 'miroir')
    wc.cyl('Plafonnier WC', xm, wf / 2, H - 0.06, 0.14, 0.05, 'blanc')


# ---------------- Reste de l'appartement (d'après la vidéo ; dimensions estimées) ----------------
# Toutes les pièces à vivre donnent sur la même façade (Y = D, côté fenêtres), dans l'ordre :
#   chambre 2 (X-)  |  WC  |  ma chambre  |  salon  |  cuisine (X+)
# Derrière : le couloir, la salle de bain, le placard, puis l'entrée (porte d'entrée) côté cuisine.
SAL_X0, SAL_X1 = W + EP, 7.40        # salon (le mur droit de ma chambre est le mur TV)
CUI_X0, CUI_X1 = 7.50, 9.80          # cuisine + entrée
ENT_Y1 = 0.50                        # l'entrée va de CY0 à ENT_Y1, la cuisine de ENT_Y1+EP à D
CH2_X0 = -3.60                       # chambre 2 : de CH2_X0 au mur des WC / de ma chambre
SDB_Y0 = -2.90                       # salle de bain : de SDB_Y0 au mur du couloir


def mur_x(g, name, xa, xb, y, ouvertures=()):
    """Mur le long de X (Y de y à y+EP) ; ouvertures = [(x0, x1, z0, z1), ...]."""
    xs = xa
    for (o0, o1, z0, z1) in sorted(ouvertures):
        if o0 > xs:
            g.box(name, xs, y, 0, o0 - xs, EP, H, 'mur')
        if z0 > 0:
            g.box(name + ' allège', o0, y, 0, o1 - o0, EP, z0, 'mur')
        g.box(name + ' linteau', o0, y, z1, o1 - o0, EP, H - z1, 'mur')
        xs = o1
    if xb > xs:
        g.box(name, xs, y, 0, xb - xs, EP, H, 'mur')


def mur_y(g, name, ya, yb_, x, ouvertures=()):
    """Mur le long de Y (X de x à x+EP)."""
    ys = ya
    for (o0, o1, z0, z1) in sorted(ouvertures):
        if o0 > ys:
            g.box(name, x, ys, 0, EP, o0 - ys, H, 'mur')
        if z0 > 0:
            g.box(name + ' allège', x, o0, 0, EP, o1 - o0, z0, 'mur')
        g.box(name + ' linteau', x, o0, z1, EP, o1 - o0, H - z1, 'mur')
        ys = o1
    if yb_ > ys:
        g.box(name, x, ys, 0, EP, yb_ - ys, H, 'mur')


def baie(g, name, x0, x1, z0, z1, y=D):
    """Châssis + vitrage dans le mur de façade."""
    g.box(name + ' cadre bas', x0, y, z0, x1 - x0, 0.06, 0.05, 'blanc')
    g.box(name + ' cadre haut', x0, y, z1 - 0.05, x1 - x0, 0.06, 0.05, 'blanc')
    g.box(name + ' cadre G', x0, y, z0, 0.05, 0.06, z1 - z0, 'blanc')
    g.box(name + ' cadre D', x1 - 0.05, y, z0, 0.05, 0.06, z1 - z0, 'blanc')
    g.box(name + ' vitrage', x0 + 0.05, y + 0.03, z0 + 0.05, x1 - x0 - 0.1, 0.01, z1 - z0 - 0.1, 'vitre')


def appartement(e):
    a = e.sub('Appartement')
    ph = 2.04
    yb = CY0 - EP

    # ---- Sols ----
    a.box('Sol salon', SAL_X0, CY0, -0.02, SAL_X1 - SAL_X0, D - CY0, 0.02, 'sol')
    a.box('Sol coin salon', CX_S + EP, CY0, -0.02, SAL_X0 - CX_S - EP, -EP - CY0, 0.02, 'sol')
    a.box('Sol entrée', CUI_X0, CY0, -0.02, CUI_X1 - CUI_X0, ENT_Y1 - CY0, 0.02, 'sol')
    a.box('Sol cuisine', CUI_X0, ENT_Y1 + EP, -0.02, CUI_X1 - CUI_X0, D - ENT_Y1 - EP, 0.02, 'carrelage')
    a.box('Sol chambre 2', CH2_X0, CY0, -0.02, CX_E - EP - CH2_X0, D - CY0, 0.02, 'sol')
    a.box('Sol salle de bain', WC_X0, SDB_Y0, -0.02, PL_X0 - EP - WC_X0, yb - SDB_Y0, 0.02, 'carrelage')

    m = a.sub('Murs appartement')
    # Façade côté fenêtres (ma chambre a déjà la sienne)
    mur_x(m, 'Façade chambre 2', CH2_X0 - EP, -EP, D, [(CH2_X0 + 0.45, -0.75, 0.88, 2.40)])
    mur_x(m, 'Façade salon', W + EP, CUI_X0, D, [(3.60, 5.90, 0.88, 2.40), (6.10, 6.95, 0.0, 2.40)])
    mur_x(m, 'Façade cuisine', CUI_X0, CUI_X1 + EP, D, [(7.80, 8.70, 0.95, 2.40), (8.85, 9.65, 0.0, 2.40)])
    # Murs arrière
    mur_x(m, 'Mur arrière chambre 2', CH2_X0 - EP, CX_E - EP, yb)
    mur_x(m, 'Mur arrière salon', CX_S + EP, CUI_X0, yb)
    mur_x(m, 'Mur arrière entrée', CUI_X0, CUI_X1 + EP, yb, [(8.75, 9.60, 0.0, 2.10)])
    # Pignons
    mur_y(m, 'Pignon chambre 2', yb, D + EP, CH2_X0 - EP)
    mur_y(m, 'Pignon cuisine', yb, D + EP, CUI_X1)
    # Salon / entrée+cuisine (passage vers l'entrée + passe-plat)
    mur_y(m, 'Mur salon/cuisine', yb, D, SAL_X1, [(CY0 + 0.05, CY0 + 0.95, 0.0, ph), (2.00, 2.70, 1.00, 1.50)])
    # Entrée / cuisine
    mur_x(m, 'Mur entrée/cuisine', CUI_X0, CUI_X1, ENT_Y1, [(7.70, 8.50, 0.0, ph)])
    # Salle de bain
    mur_y(m, 'SdB - côté chambre 2', SDB_Y0 - EP, yb, WC_X0 - EP)
    mur_x(m, 'SdB - fond', WC_X0 - EP, PL_X0, SDB_Y0 - EP)
    mur_y(m, 'SdB - côté placard', SDB_Y0, yb - PL_P - EP, PL_X0 - EP)

    # ---- Fenêtres ----
    f = a.sub('Fenêtres appartement')
    baie(f, 'Chambre 2', CH2_X0 + 0.45, -0.75, 0.88, 2.40)
    baie(f, 'Salon', 3.60, 5.90, 0.88, 2.40)
    baie(f, 'Salon porte-fenêtre', 6.10, 6.95, 0.0, 2.40)
    baie(f, 'Cuisine', 7.80, 8.70, 0.95, 2.40)
    baie(f, 'Cuisine porte-fenêtre', 8.85, 9.65, 0.0, 2.40)
    a.box("Porte d'entrée", 8.75, yb + 0.03, 0, 0.85, 0.05, 2.09, 'porte')
    a.box('Balcon - dalle', W + EP, D + EP, -0.15, CUI_X1 - W, 1.20, 0.13, 'sol')
    a.box('Balcon - garde-corps', W + EP, D + EP + 1.15, 0, CUI_X1 - W, 0.05, 1.00, 'blanc')

    # ---- Salon ----
    s = a.sub('Salon')
    tx = SAL_X0
    s.box('Meuble TV', tx, 1.40, 0, 0.42, 1.60, 0.45, 'bois_fonce')
    s.box('Télévision', tx + 0.10, 1.55, 0.50, 0.05, 1.30, 0.75, 'noir')
    s.cyl('Applique 1', tx + 0.05, 1.00, 1.90, 0.12, 0.08, 'blanc')
    s.cyl('Applique 2', tx + 0.05, 3.40, 1.90, 0.12, 0.08, 'blanc')
    s.box('Étagère bois 1', tx, 0.10, 0, 0.35, 1.10, 1.50, 'bois_fonce')
    s.box('Étagère bois 2', tx, -0.90, 0, 0.35, 0.80, 1.10, 'bois_fonce')
    s.box('Tapis', 4.00, 1.30, 0, 1.40, 2.00, 0.01, 'tapis')
    s.box('Table basse', 4.20, 1.75, 0, 0.60, 1.10, 0.42, 'bois_fonce')
    s.box('Table basse - verre', 4.25, 1.80, 0.42, 0.50, 1.00, 0.01, 'vitre')
    s.box('Canapé - assise', 5.30, 1.20, 0, 0.90, 2.10, 0.45, 'canape')
    s.box('Canapé - dossier', 6.00, 1.20, 0.45, 0.20, 2.10, 0.40, 'canape')
    s.box('Plaid', 5.40, 1.80, 0.45, 0.60, 1.30, 0.04, 'fonce')
    s.box('Fauteuil', 3.70, 3.60, 0, 0.70, 0.70, 0.80, 'oreiller')
    s.box('Étagère blanche', 4.60, CY0, 0, 0.77, 0.39, 1.47, 'blanc')
    t = s.sub('Table DJ')
    t.box('Plateau', 5.60, CY0 + 0.05, 0.73, 1.20, 0.60, 0.03, 'pin')
    for xx in (5.65, 6.71):
        t.box('Tréteau', xx, CY0 + 0.10, 0, 0.04, 0.50, 0.73, 'pin')
    t.box('Contrôleur DJ', 5.75, CY0 + 0.15, 0.76, 0.60, 0.35, 0.05, 'noir')

    # ---- Entrée ----
    en = a.sub('Entrée')
    en.box('Étagère à chaussures', CUI_X1 - 0.39, -0.60, 0, 0.39, 0.77, 1.47, 'blanc')
    en.cyl('Portemanteau', 8.20, CY0 + 0.35, 0, 0.02, 1.75, 'noir', 8)
    en.cyl('Portemanteau - pied', 8.20, CY0 + 0.35, 0, 0.18, 0.30, 'noir', 16)
    en.box('Tableau électrique', CUI_X0 + 0.01, -0.20, 1.40, 0.08, 0.40, 0.50, 'gris')

    # ---- Cuisine (en longueur, fenêtre + porte-fenêtre au fond) ----
    k = a.sub('Cuisine')
    ky0, ky1 = ENT_Y1 + EP, D - 0.95   # s'arrête avant la porte-fenêtre
    kx = CUI_X1 - 0.60
    k.box('Plan de travail - caissons', kx, ky0 + 0.30, 0, 0.60, ky1 - ky0 - 0.30, 0.87, 'blanc')
    k.box('Plan de travail', kx, ky0 + 0.30, 0.87, 0.60, ky1 - ky0 - 0.30, 0.04, 'bureau')
    k.box('Cuisinière', kx, ky0 + 0.30, 0, 0.60, 0.60, 0.91, 'blanc')
    k.box('Meubles hauts', CUI_X1 - 0.35, ky0 + 0.30, 1.50, 0.35, 2.40, 0.70, 'blanc')
    k.box('Hotte', CUI_X1 - 0.45, ky0 + 0.30, 1.40, 0.45, 0.60, 0.10, 'gris')
    k.box('Faïence', CUI_X1 - 0.01, ky0 + 0.30, 0.91, 0.01, ky1 - ky0 - 0.30, 0.59, 'faience')
    k.box('Radiateur cuisine', 7.85, D - 0.10, 0.15, 0.80, 0.07, 0.60, 'blanc')

    # ---- Chambre 2 (vide) ----
    c2 = a.sub('Chambre 2')
    c2.box('Sac', CH2_X0 + 0.30, 3.60, 0, 0.50, 0.35, 0.35, 'bleu')
    c2.box('Radiateur chambre 2', CH2_X0 + 0.55, D - 0.10, 0.12, 2.10, 0.07, 0.62, 'blanc')

    # ---- Salle de bain ----
    b = a.sub('Salle de bain')
    bx0, bx1 = WC_X0, PL_X0 - EP
    b.box('Baignoire', bx0, SDB_Y0, 0, 1.70, 0.72, 0.55, 'blanc')
    b.box('Faïence', bx0, SDB_Y0, 0.55, 1.70, 0.01, 1.20, 'faience')
    b.box('Lavabo', bx1 - 0.45, SDB_Y0 + 0.85, 0.78, 0.45, 0.55, 0.15, 'blanc')
    b.box('Miroir', bx1 - 0.01, SDB_Y0 + 0.80, 1.15, 0.01, 0.65, 0.55, 'miroir')
    b.box('Rideau de douche', bx0 + 1.65, SDB_Y0, 0.55, 0.02, 0.72, 1.45, 'blanc')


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
    out = ['solid chambre\n']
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
    out.append('endsolid chambre\n')
    with open(path, 'w', encoding='ascii') as fh:
        fh.write(''.join(out))


def write_dxf(root, path):
    def ascii_name(s):
        import unicodedata
        s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode()
        return ''.join(ch if ch.isalnum() else '_' for ch in s)

    out = ['0\nSECTION\n2\nHEADER\n9\n$ACADVER\n1\nAC1009\n9\n$INSUNITS\n70\n4\n0\nENDSEC\n',
           '0\nSECTION\n2\nENTITIES\n']
    for path_names, _, mat, f in iter_faces(root):
        layer = ascii_name(path_names[1] if len(path_names) > 1 else 'Chambre')
        quads = [f] if len(f) == 4 else [(a, b, c, c) for a, b, c in triangles(f)]
        for q in quads:
            out.append(f'0\n3DFACE\n8\n{layer}\n62\n{ACI[mat]}\n')
            for k, p in enumerate(q):
                x, y, z = (v * MM for v in p)
                out.append(f'1{k}\n{x:.2f}\n2{k}\n{y:.2f}\n3{k}\n{z:.2f}\n')
    out.append('0\nENDSEC\n0\nEOF\n')
    with open(path, 'w', encoding='ascii') as fh:
        fh.write(''.join(out))


if __name__ == '__main__':
    here = os.path.dirname(os.path.abspath(__file__))
    room = build()
    write_dae(room, os.path.join(here, 'chambre.dae'))
    write_obj(room, os.path.join(here, 'chambre.obj'), os.path.join(here, 'chambre.mtl'))
    write_stl(room, os.path.join(here, 'chambre.stl'))
    write_dxf(room, os.path.join(here, 'chambre.dxf'))
    print('chambre.dae, .obj/.mtl, .stl et .dxf générés.')
