# Chambre — modélisation SketchUp (API Ruby)
# Usage : SketchUp > Extensions > Developer > Ruby Console (ou Fenêtre > Console Ruby)
#         puis : load "C:/chemin/vers/chambre.rb"   (ou copier-coller tout le fichier)
#
# Repère : X = largeur (gauche -> droite vu depuis la porte)
#          Y = profondeur (porte -> fenêtre)
#          Z = hauteur
# Toutes les dimensions sont en mètres et ESTIMÉES d'après la photo :
# ajustez les constantes ci-dessous avec vos vraies mesures.

module Chambre
  W  = 3.00   # largeur de la pièce
  D  = 4.50   # longueur de la pièce (porte -> fenêtre)
  H  = 2.60   # hauteur sous plafond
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

  # ---------- construction ----------
  def self.build
    @model = Sketchup.active_model
    @model.start_operation('Chambre', true)

    m = {
      mur:      mat('Mur blanc cassé',   [236, 232, 225]),
      sol:      mat('Parquet gris',      [170, 162, 152]),
      blanc:    mat('Blanc meuble',      [245, 245, 243]),
      pin:      mat('Pin',               [214, 172, 120]),
      matelas:  mat('Matelas gris',      [110, 108, 106]),
      couette:  mat('Couette crème',     [238, 232, 215]),
      oreiller: mat('Oreiller beige',    [222, 212, 185]),
      rideau:   mat('Rideau gris',       [150, 152, 155]),
      vitre:    mat('Vitre',             [170, 200, 220], 0.35),
      bureau:   mat('Plateau anthracite',[ 55,  57,  60]),
      gris:     mat('Tissu gris clair',  [175, 175, 175]),
      bleu:     mat('Boîte bleu-gris',   [110, 140, 160]),
      rouge:    mat('Boîte rouge',       [200,  35,  40]),
      fonce:    mat('Boîte gris foncé',  [ 80,  82,  85]),
      porte:    mat('Porte',             [205, 200, 185]),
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

    # Mur du fond avec baie (fenêtre)
    fx0, fx1, fz0, fz1 = 0.45, W - 0.55, 0.90, 2.40
    box(murs, 'Fond - allège',  0,   D, 0,   W,       EP, fz0,     m[:mur])
    box(murs, 'Fond - linteau', 0,   D, fz1, W,       EP, H - fz1, m[:mur])
    box(murs, 'Fond - gauche',  0,   D, fz0, fx0,     EP, fz1 - fz0, m[:mur])
    box(murs, 'Fond - droite',  fx1, D, fz0, W - fx1, EP, fz1 - fz0, m[:mur])

    # Mur côté porte avec ouverture
    px0, px1, ph = 0.10, 0.93, 2.04
    box(murs, 'Avant - gauche', 0,   -EP, 0,  px0,     EP, H,      m[:mur])
    box(murs, 'Avant - droite', px1, -EP, 0,  W - px1, EP, H,      m[:mur])
    box(murs, 'Avant - imposte',px0, -EP, ph, px1 - px0, EP, H - ph, m[:mur])

    # ----- Porte (ouverte, rabattue contre le mur gauche) -----
    box(e, 'Porte', 0.0, 0.0, 0.0, 0.04, px1 - px0, ph - 0.01, m[:porte])

    # ----- Fenêtre -----
    fen = sub(e, 'Fenêtre')
    cad = 0.06
    box(fen, 'Cadre bas',    fx0, D, fz0, fx1 - fx0, 0.06, cad, m[:blanc])
    box(fen, 'Cadre haut',   fx0, D, fz1 - cad, fx1 - fx0, 0.06, cad, m[:blanc])
    box(fen, 'Cadre gauche', fx0, D, fz0, cad, 0.06, fz1 - fz0, m[:blanc])
    box(fen, 'Cadre droit',  fx1 - cad, D, fz0, cad, 0.06, fz1 - fz0, m[:blanc])
    box(fen, 'Meneau',       (fx0 + fx1) / 2 - cad / 2, D, fz0, cad, 0.06, fz1 - fz0, m[:blanc])
    box(fen, 'Vitrage droit', (fx0 + fx1) / 2, D + 0.03, fz0 + cad, (fx1 - fx0) / 2 - cad, 0.01, fz1 - fz0 - 2 * cad, m[:vitre])
    # Battant gauche ouvert vers l'intérieur (pivoté à ~80°)
    batt = box(fen, 'Battant gauche (ouvert)', fx0 + cad, D - 0.04, fz0 + cad, (fx1 - fx0) / 2 - cad, 0.04, fz1 - fz0 - 2 * cad, m[:blanc])
    rot = Geom::Transformation.rotation(pt(fx0 + cad, D, 0), Z_AXIS, -80.degrees)
    batt.transform!(rot)
    box(fen, 'Appui de fenêtre', fx0 - 0.05, D - 0.18, fz0 - 0.03, fx1 - fx0 + 0.10, 0.20, 0.03, m[:pin])

    # Radiateur sous la fenêtre
    box(e, 'Radiateur', fx0 + 0.10, D - 0.10, 0.15, fx1 - fx0 - 0.20, 0.07, 0.60, m[:blanc])

    # Rideaux + tringle
    box(e, 'Tringle', fx0 - 0.15, D - 0.14, 2.45, fx1 - fx0 + 0.30, 0.02, 0.02, m[:fonce])
    box(e, 'Rideau gauche', fx0 + 0.65, D - 0.15, 0.60, 0.55, 0.04, 1.85, m[:rideau])
    box(e, 'Rideau droit',  fx1 - 0.65, D - 0.15, 0.60, 0.60, 0.04, 1.85, m[:rideau])

    # ----- Étagère à cases (type cube 4 x 5) contre le mur gauche -----
    et = sub(e, 'Étagère à cases')
    prof, te, ti, cell = 0.39, 0.04, 0.02, 0.335
    ncol, nrow = 4, 5
    ly = 2 * te + ncol * cell + (ncol - 1) * ti
    lz = 2 * te + nrow * cell + (nrow - 1) * ti
    y0 = D - 0.55 - ly
    box(et, 'Côté avant',  0, y0, 0, prof, te, lz, m[:blanc])
    box(et, 'Côté arrière',0, y0 + ly - te, 0, prof, te, lz, m[:blanc])
    box(et, 'Socle',       0, y0 + te, 0, prof, ly - 2 * te, te, m[:blanc])
    box(et, 'Dessus',      0, y0 + te, lz - te, prof, ly - 2 * te, te, m[:blanc])
    (1...ncol).each do |i|
      y = y0 + te + i * cell + (i - 1) * ti
      box(et, "Montant #{i}", 0, y, te, prof, ti, lz - 2 * te, m[:blanc])
    end
    (1...nrow).each do |j|
      z = te + j * cell + (j - 1) * ti
      box(et, "Tablette #{j}", 0, y0 + te, z, prof, ly - 2 * te, ti, m[:blanc])
    end
    # Boîtes de rangement (nil = case vide)  [rangée du bas -> haut][colonne porte -> fenêtre]
    boites = [
      [:bleu, :fonce, :bleu,  nil],
      [:bleu, :rouge, :bleu,  :fonce],
      [nil,   :bleu,  :fonce, :bleu],
      [:fonce, nil,   :fonce, :fonce],
      [nil,   nil,    :fonce, nil],
    ]
    boites.each_with_index do |row, j|
      row.each_with_index do |c, i|
        next unless c
        y = y0 + te + i * (cell + ti) + 0.01
        z = te + j * (cell + ti)
        box(et, "Boîte #{j + 1}-#{i + 1}", 0.03, y, z, 0.35, cell - 0.02, cell - 0.01, m[c])
      end
    end

    # ----- Lit 140 x 200 (tête contre le mur droit) -----
    lit = sub(e, 'Lit')
    ll, lw = 2.00, 1.40
    lx0, ly0 = W - 0.04 - ll, D - 0.45 - lw   # tête contre le mur droit
    hp = 0.30 # hauteur du cadre
    [[lx0, ly0], [lx0 + ll - 0.07, ly0], [lx0, ly0 + lw - 0.07], [lx0 + ll - 0.07, ly0 + lw - 0.07],
     [lx0 + ll / 2 - 0.035, ly0], [lx0 + ll / 2 - 0.035, ly0 + lw - 0.07]].each_with_index do |(x, y), i|
      box(lit, "Pied #{i + 1}", x, y, 0, 0.07, 0.07, hp, m[:pin])
    end
    box(lit, 'Longeron avant',  lx0, ly0, hp - 0.12, ll, 0.03, 0.12, m[:pin])
    box(lit, 'Longeron arrière',lx0, ly0 + lw - 0.03, hp - 0.12, ll, 0.03, 0.12, m[:pin])
    box(lit, 'Traverse pied',   lx0, ly0, hp - 0.12, 0.03, lw, 0.12, m[:pin])
    box(lit, 'Tête de lit',     lx0 + ll, ly0, 0, 0.04, lw, 0.65, m[:pin])
    box(lit, 'Sommier',         lx0 + 0.03, ly0 + 0.03, hp - 0.03, ll - 0.03, lw - 0.06, 0.03, m[:pin])
    box(lit, 'Matelas',         lx0, ly0, hp, ll, lw, 0.18, m[:matelas])
    box(lit, 'Couette',         lx0 - 0.02, ly0 - 0.03, hp + 0.18, ll * 0.85, lw + 0.06, 0.06, m[:couette])
    box(lit, 'Oreiller 1',      lx0 + ll - 0.45, ly0 + 0.10, hp + 0.18, 0.40, 0.60, 0.12, m[:oreiller])
    box(lit, 'Oreiller 2',      lx0 + ll - 0.45, ly0 + 0.75, hp + 0.18, 0.40, 0.60, 0.12, m[:oreiller])

    # ----- Table de chevet + lampe (coin fenêtre / mur droit) -----
    ch = sub(e, 'Chevet')
    cx0, cy0 = W - 0.42, D - 0.42
    box(ch, 'Caisson',  cx0, cy0, 0, 0.40, 0.40, 0.55, m[:blanc])
    cyl(ch, 'Lampe - pied',   cx0 + 0.20, cy0 + 0.20, 0.55, 0.06, 0.18, m[:pin], 12)
    cyl(ch, 'Lampe - abat-jour', cx0 + 0.20, cy0 + 0.20, 0.70, 0.11, 0.16, m[:blanc])

    # ----- Bureau contre le mur droit, côté porte -----
    bu = sub(e, 'Bureau')
    bw, bd, bz = 0.70, 1.45, 0.73
    bx0, by0 = W - bw, ly0 - bd - 0.05   # juste avant le lit
    box(bu, 'Plateau', bx0, by0, bz, bw, bd, 0.025, m[:bureau])
    [by0 + 0.08, by0 + bd - 0.12].each_with_index do |y, i|
      tr = sub(bu, "Tréteau #{i + 1}")
      box(tr, 'Montant A', bx0 + 0.08, y, 0, 0.04, 0.04, bz, m[:blanc])
      box(tr, 'Montant B', bx0 + bw - 0.12, y, 0, 0.04, 0.04, bz, m[:blanc])
      box(tr, 'Traverse',  bx0 + 0.08, y, bz - 0.05, bw - 0.16, 0.04, 0.05, m[:blanc])
      box(tr, 'Barre basse', bx0 + 0.08, y, 0.25, bw - 0.16, 0.04, 0.03, m[:blanc])
    end

    # ----- Chaise de bureau pivotante (tournée vers le bureau) -----
    cs = sub(e, 'Chaise')
    sx, sy = W - 1.05, by0 + 0.70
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
