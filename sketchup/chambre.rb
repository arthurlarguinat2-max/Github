# Chambre — modélisation SketchUp (API Ruby)
# Usage : SketchUp > Extensions > Developer > Ruby Console (ou Fenêtre > Console Ruby)
#         puis : load "C:/chemin/vers/chambre.rb"   (ou copier-coller tout le fichier)
#
# Repère (vu depuis la porte) :
#   X = largeur   (mur gauche = étagères  ->  mur droit = bureau + tête de lit)
#   Y = longueur  (mur de la porte  ->  mur de la fenêtre)
#   Z = hauteur
# Dimensions en mètres. W et D sont mesurés ; le reste est estimé d'après les photos :
# ajustez les valeurs ci-dessous avec vos vraies mesures.

module Chambre
  W  = 3.00   # largeur de la pièce
  D  = 4.50   # longueur de la pièce (porte -> fenêtre)
  H  = 2.60   # hauteur sous plafond (estimée)
  EP = 0.10   # épaisseur des murs

  # ---------- outils ----------
  def self.mat(name, rgb, alpha = 1.0)
    m = @model.materials[name] || @model.materials.add(name)
    m.color = Sketchup::Color.new(*rgb)
    m.alpha = alpha
    m
  end

  def self.pt(x, y, z)
    Geom::Point3d.new(x.m, y.m, z.m)
  end

  # Pavé (x, y, z = coin bas ; w, d, h = dimensions en X, Y, Z)
  def self.box(parent, name, x, y, z, w, d, h, material = nil)
    g = parent.add_group
    g.name = name
    f = g.entities.add_face(pt(x, y, z), pt(x + w, y, z), pt(x + w, y + d, z), pt(x, y + d, z))
    f.reverse! if f.normal.z < 0
    f.pushpull(h.m)
    g.material = material if material
    g
  end

  # Cylindre vertical
  def self.cyl(parent, name, cx, cy, z, r, h, material = nil, seg = 24)
    g = parent.add_group
    g.name = name
    edges = g.entities.add_circle(pt(cx, cy, z), Z_AXIS, r.m, seg)
    f = g.entities.add_face(edges)
    f.reverse! if f.normal.z < 0
    f.pushpull(h.m)
    g.material = material if material
    g
  end

  def self.sub(parent, name)
    g = parent.add_group
    g.name = name
    g.entities
  end

  # Étagère à cases (type Kallax) contre le mur gauche, ouverte vers +X.
  # boites[rangée du bas -> haut][colonne côté porte -> côté fenêtre] = clé de matériau ou nil
  CELL, TE, TI, PROF = 0.335, 0.04, 0.02, 0.39
  def self.longueur_cases(n)
    2 * TE + n * CELL + (n - 1) * TI
  end

  def self.etagere(parent, name, y0, ncol, nrow, boites, m)
    et = sub(parent, name)
    ly = longueur_cases(ncol)
    lz = longueur_cases(nrow)
    box(et, 'Côté porte',   0, y0, 0, PROF, TE, lz, m[:blanc])
    box(et, 'Côté fenêtre', 0, y0 + ly - TE, 0, PROF, TE, lz, m[:blanc])
    box(et, 'Socle',        0, y0 + TE, 0, PROF, ly - 2 * TE, TE, m[:blanc])
    box(et, 'Dessus',       0, y0 + TE, lz - TE, PROF, ly - 2 * TE, TE, m[:blanc])
    (1...ncol).each do |i|
      box(et, "Montant #{i}", 0, y0 + TE + i * CELL + (i - 1) * TI, TE, PROF, TI, lz - 2 * TE, m[:blanc])
    end
    (1...nrow).each do |j|
      box(et, "Tablette #{j}", 0, y0 + TE, TE + j * CELL + (j - 1) * TI, PROF, ly - 2 * TE, TI, m[:blanc])
    end
    boites.each_with_index do |row, j|
      row.each_with_index do |c, i|
        next unless c
        y = y0 + TE + i * (CELL + TI) + 0.01
        z = TE + j * (CELL + TI)
        box(et, "Boîte #{j + 1}-#{i + 1}", 0.03, y, z, 0.35, CELL - 0.02, CELL - 0.01, m[c])
      end
    end
    ly
  end

  # ---------- construction ----------
  def self.build
    @model = Sketchup.active_model
    @model.start_operation('Chambre', true)

    m = {
      mur:      mat('Mur blanc cassé',   [236, 230, 215]),
      sol:      mat('Parquet gris',      [170, 162, 152]),
      blanc:    mat('Blanc meuble',      [245, 245, 243]),
      pin:      mat('Pin',               [214, 172, 120]),
      matelas:  mat('Matelas gris',      [110, 108, 106]),
      couette:  mat('Couette crème',     [238, 232, 215]),
      oreiller: mat('Oreiller beige',    [222, 212, 185]),
      coussin:  mat('Coussin bleu canard', [ 40,  95, 110]),
      rideau:   mat('Rideau gris',       [150, 152, 155]),
      vitre:    mat('Vitre',             [170, 200, 220], 0.35),
      bureau:   mat('Plateau anthracite',[ 45,  47,  50]),
      noir:     mat('Noir',              [ 30,  30,  32]),
      gris:     mat('Tissu gris clair',  [175, 175, 175]),
      bleu:     mat('Boîte bleu-gris',   [110, 140, 160]),
      rouge:    mat('Boîte rouge',       [200,  35,  40]),
      fonce:    mat('Boîte gris foncé',  [ 80,  82,  85]),
      porte:    mat('Porte',             [240, 238, 232]),
    }

    root = @model.active_entities.add_group
    root.name = 'Chambre'
    e = root.entities

    # ----- Sol -----
    box(e, 'Sol', 0, 0, -0.02, W, D, 0.02, m[:sol])

    # ----- Murs -----
    murs = sub(e, 'Murs')
    box(murs, 'Mur gauche', -EP, -EP, 0, EP, D + 2 * EP, H, m[:mur])
    box(murs, 'Mur droit',   W,  -EP, 0, EP, D + 2 * EP, H, m[:mur])

    # Mur de la fenêtre (fond) avec baie
    fx0, fx1, fz0, fz1 = 0.45, W - 0.40, 0.88, 2.40
    box(murs, 'Fond - allège',  0,   D, 0,   W,       EP, fz0,       m[:mur])
    box(murs, 'Fond - linteau', 0,   D, fz1, W,       EP, H - fz1,   m[:mur])
    box(murs, 'Fond - gauche',  0,   D, fz0, fx0,     EP, fz1 - fz0, m[:mur])
    box(murs, 'Fond - droite',  fx1, D, fz0, W - fx1, EP, fz1 - fz0, m[:mur])

    # Mur de la porte avec ouverture
    px0, pl, ph = 0.60, 0.83, 2.04   # distance au mur gauche, largeur, hauteur
    px1 = px0 + pl
    box(murs, 'Porte - gauche', 0,   -EP, 0,  px0,     EP, H,      m[:mur])
    box(murs, 'Porte - droite', px1, -EP, 0,  W - px1, EP, H,      m[:mur])
    box(murs, 'Porte - imposte',px0, -EP, ph, pl,      EP, H - ph, m[:mur])

    # Retombée de plafond le long du mur droit
    box(murs, 'Retombée plafond', W - 0.30, 0, H - 0.18, 0.30, D, 0.18, m[:mur])

    # ----- Porte (ouverte à 90°, gonds côté mur gauche) -----
    porte = sub(e, 'Porte')
    box(porte, 'Vantail', px0, 0.0, 0.0, 0.04, pl - 0.02, ph - 0.01, m[:porte])
    box(porte, 'Imposte vitrée', px0 - 0.005, 0.15, 1.35, 0.05, 0.50, 0.40, m[:noir])
    box(porte, 'Chambranle G', px0 - 0.06, -0.01, 0, 0.06, 0.02, ph + 0.06, m[:porte])
    box(porte, 'Chambranle D', px1,        -0.01, 0, 0.06, 0.02, ph + 0.06, m[:porte])
    box(porte, 'Chambranle H', px0 - 0.06, -0.01, ph, pl + 0.12, 0.02, 0.06, m[:porte])

    # ----- Fenêtre -----
    fen = sub(e, 'Fenêtre')
    cad = 0.06
    box(fen, 'Cadre bas',    fx0, D, fz0, fx1 - fx0, 0.06, cad, m[:blanc])
    box(fen, 'Cadre haut',   fx0, D, fz1 - cad, fx1 - fx0, 0.06, cad, m[:blanc])
    box(fen, 'Cadre gauche', fx0, D, fz0, cad, 0.06, fz1 - fz0, m[:blanc])
    box(fen, 'Cadre droit',  fx1 - cad, D, fz0, cad, 0.06, fz1 - fz0, m[:blanc])
    xm = (fx0 + fx1) / 2
    box(fen, 'Meneau', xm - cad / 2, D, fz0, cad, 0.06, fz1 - fz0, m[:blanc])
    box(fen, 'Vitrage gauche', fx0 + cad, D + 0.03, fz0 + cad, xm - fx0 - 1.5 * cad, 0.01, fz1 - fz0 - 2 * cad, m[:vitre])
    box(fen, 'Vitrage droit',  xm + cad / 2, D + 0.03, fz0 + cad, fx1 - xm - 1.5 * cad, 0.01, fz1 - fz0 - 2 * cad, m[:vitre])
    box(fen, 'Appui bois', fx0 - 0.05, D - 0.20, fz0 - 0.03, fx1 - fx0 + 0.10, 0.22, 0.03, m[:pin])
    box(fen, 'Cache-tringle', fx0 - 0.10, D - 0.22, fz1, fx1 - fx0 + 0.20, 0.22, 0.10, m[:blanc])

    # Radiateur sous la fenêtre
    box(e, 'Radiateur', fx0 + 0.05, D - 0.10, 0.12, fx1 - fx0 - 0.10, 0.07, 0.62, m[:blanc])

    # Rideaux (presque fermés)
    rl = (fx1 - fx0 + 0.20) / 2 - 0.05
    box(e, 'Rideau gauche', fx0 - 0.10,      D - 0.18, fz0 + 0.02, rl, 0.04, fz1 - fz0 - 0.02, m[:rideau])
    box(e, 'Rideau droit',  fx1 + 0.10 - rl, D - 0.18, fz0 + 0.02, rl, 0.04, fz1 - fz0 - 0.02, m[:rideau])

    # ----- Rangements le long du mur gauche (de la fenêtre vers la porte) -----
    # Grande étagère 3 x 4 cases, à ~40 cm du mur de la fenêtre
    grande = [
      [:fonce, :bleu,  nil  ],   # rangée du bas
      [:noir,  :rouge, :bleu],
      [:bleu,  nil,    :bleu],
      [nil,    nil,    :fonce],  # rangée du haut (tiroirs gris en haut à droite)
    ]
    y_grande = D - 0.40 - longueur_cases(3)
    etagere(e, 'Étagère haute 3x4', y_grande, 3, 4, grande, m)

    # Étagère basse 4 x 2 cases, juste avant
    basse = [
      [:bleu, nil, :rouge, :noir],  # rangée du bas
      [nil,   nil, :fonce, :rouge], # rangée du haut
    ]
    y_basse = y_grande - 0.02 - longueur_cases(4)
    etagere(e, 'Étagère basse 4x2', y_basse, 4, 2, basse, m)

    # Guéridon noir rond, à côté de l'étagère basse
    gu = sub(e, 'Guéridon')
    gx, gy, gr = 0.25, y_basse - 0.27, 0.23
    cyl(gu, 'Plateau', gx, gy, 0.52, gr, 0.02, m[:noir])
    cyl(gu, 'Tablette basse', gx, gy, 0.12, gr - 0.03, 0.015, m[:noir])
    4.times do |i|
      a = i * Math::PI / 2 + Math::PI / 4
      cyl(gu, "Pied #{i + 1}", gx + (gr - 0.05) * Math.cos(a), gy + (gr - 0.05) * Math.sin(a), 0, 0.015, 0.52, m[:noir], 8)
    end

    # ----- Lit 140 x 200 (tête contre le mur droit) -----
    lit = sub(e, 'Lit')
    ll, lw = 2.00, 1.40
    lx0, ly0 = W - 0.04 - ll, D - 0.55 - lw
    hp = 0.25 # hauteur du cadre
    [[lx0, ly0], [lx0 + ll - 0.07, ly0], [lx0, ly0 + lw - 0.07], [lx0 + ll - 0.07, ly0 + lw - 0.07],
     [lx0 + ll / 2 - 0.035, ly0], [lx0 + ll / 2 - 0.035, ly0 + lw - 0.07]].each_with_index do |(x, y), i|
      box(lit, "Pied #{i + 1}", x, y, 0, 0.07, 0.07, hp, m[:pin])
    end
    box(lit, 'Longeron porte',   lx0, ly0, hp - 0.12, ll, 0.03, 0.12, m[:pin])
    box(lit, 'Longeron fenêtre', lx0, ly0 + lw - 0.03, hp - 0.12, ll, 0.03, 0.12, m[:pin])
    box(lit, 'Traverse pied',    lx0, ly0, hp - 0.12, 0.03, lw, 0.12, m[:pin])
    box(lit, 'Tête de lit',      lx0 + ll, ly0, 0, 0.04, lw, 0.55, m[:pin])
    box(lit, 'Sommier',          lx0 + 0.03, ly0 + 0.03, hp - 0.03, ll - 0.03, lw - 0.06, 0.03, m[:pin])
    box(lit, 'Matelas',          lx0, ly0, hp, ll, lw, 0.18, m[:matelas])
    box(lit, 'Couette',          lx0 - 0.02, ly0 - 0.03, hp + 0.18, ll * 0.80, lw + 0.06, 0.06, m[:couette])
    box(lit, 'Coussin long',     lx0 + ll - 0.20, ly0 + 0.05, hp + 0.18, 0.20, lw - 0.10, 0.18, m[:coussin])
    box(lit, 'Oreiller 1',       lx0 + ll - 0.60, ly0 + 0.10, hp + 0.18, 0.40, 0.60, 0.12, m[:oreiller])
    box(lit, 'Oreiller 2',       lx0 + ll - 0.60, ly0 + 0.75, hp + 0.18, 0.40, 0.60, 0.12, m[:oreiller])

    # ----- Table de chevet + lampe (devant la fenêtre, côté mur droit) -----
    ch = sub(e, 'Chevet')
    cx0, cy0 = W - 0.85, D - 0.50
    box(ch, 'Caisson - fond',   cx0, cy0, 0.05, 0.38, 0.38, 0.02, m[:blanc])
    box(ch, 'Caisson - dessus', cx0, cy0, 0.48, 0.38, 0.38, 0.02, m[:blanc])
    box(ch, 'Caisson - tablette', cx0, cy0, 0.27, 0.38, 0.38, 0.02, m[:blanc])
    box(ch, 'Caisson - côté G', cx0, cy0, 0, 0.02, 0.38, 0.50, m[:blanc])
    box(ch, 'Caisson - côté D', cx0 + 0.36, cy0, 0, 0.02, 0.38, 0.50, m[:blanc])
    box(ch, 'Caisson - dos',    cx0, cy0 + 0.36, 0, 0.38, 0.02, 0.50, m[:blanc])
    cyl(ch, 'Lampe - pied',      cx0 + 0.19, cy0 + 0.19, 0.50, 0.05, 0.16, m[:pin], 12)
    cyl(ch, 'Lampe - abat-jour', cx0 + 0.19, cy0 + 0.19, 0.64, 0.10, 0.15, m[:blanc])

    # ----- Bureau contre le mur droit, dans le coin de la porte -----
    bu = sub(e, 'Bureau')
    bw, bd, bz = 0.75, 1.50, 0.73
    bx0, by0 = W - bw, 0.0
    box(bu, 'Plateau', bx0, by0, bz, bw, bd, 0.03, m[:bureau])
    [by0 + 0.10, by0 + bd - 0.14].each_with_index do |y, i|
      tr = sub(bu, "Tréteau #{i + 1}")
      box(tr, 'Montant A',   bx0 + 0.08, y, 0, 0.04, 0.04, bz, m[:pin])
      box(tr, 'Montant B',   bx0 + bw - 0.12, y, 0, 0.04, 0.04, bz, m[:pin])
      box(tr, 'Traverse',    bx0 + 0.08, y, bz - 0.05, bw - 0.16, 0.04, 0.05, m[:pin])
      box(tr, 'Barre basse', bx0 + 0.08, y, 0.25, bw - 0.16, 0.04, 0.03, m[:pin])
    end
    # Écran (contre le mur, tourné vers la chaise) + lampe de bureau
    box(bu, 'Écran',       W - 0.12, by0 + 0.30, bz + 0.13, 0.02, 0.60, 0.36, m[:noir])
    box(bu, 'Pied écran',  W - 0.16, by0 + 0.55, bz + 0.03, 0.12, 0.10, 0.12, m[:noir])
    cyl(bu, 'Lampe bureau - pied', W - 0.12, by0 + 1.00, bz + 0.03, 0.06, 0.01, m[:gris], 12)
    cyl(bu, 'Lampe bureau - tige', W - 0.12, by0 + 1.00, bz + 0.04, 0.008, 0.40, m[:gris], 8)
    cyl(bu, 'Lampe bureau - tête', W - 0.12, by0 + 0.95, bz + 0.40, 0.06, 0.08, m[:gris], 12)

    # ----- Chaise de bureau pivotante (tournée vers le bureau) -----
    cs = sub(e, 'Chaise')
    sx, sy = bx0 - 0.30, by0 + 0.70
    cyl(cs, 'Piètement', sx, sy, 0.04, 0.30, 0.03, m[:blanc])
    cyl(cs, 'Vérin',     sx, sy, 0.07, 0.03, 0.38, m[:blanc], 12)
    cyl(cs, 'Assise',    sx, sy, 0.45, 0.23, 0.06, m[:gris])
    box(cs, 'Dossier',   sx - 0.26, sy - 0.22, 0.55, 0.05, 0.44, 0.35, m[:gris])
    box(cs, 'Arceau',    sx - 0.28, sy - 0.02, 0.45, 0.02, 0.04, 0.50, m[:blanc])

    @model.commit_operation
    Sketchup.active_model.active_view.zoom_extents
    puts 'Chambre modélisée.'
  rescue => err
    @model.abort_operation
    puts "Erreur : #{err.message}"
    raise
  end
end

Chambre.build
