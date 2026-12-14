"""Rendu photo-réaliste (Blender Cycles) d’un modèle converti par skp2obj.py.
Caméras, soleil et classement des murs/sols réglés pour le projet « Appart-2 » : à adapter pour un autre modèle.
OBJ=chemin/modele.obj python render_blender.py <vue> <qualité>  (pip install bpy numpy mapbox-earcut)
Usage : python render.py <vue> <qualité>   vue = aerien | sejour | chambre ; qualité = apercu | final
"""
import bpy, bmesh, math, os, sys
from mathutils import Vector

VIEW = sys.argv[1] if len(sys.argv) > 1 else 'aerien'
FINAL = len(sys.argv) > 2 and sys.argv[2] == 'final'

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.obj_import(filepath=os.environ.get('OBJ', 'out/appart.obj'), use_split_groups=True, use_split_objects=True)
sc = bpy.context.scene
objs = [o for o in sc.objects if o.type == 'MESH']

# --- Matériaux --------------------------------------------------------------------
def principled(name, color, rough=0.6, metal=0.0, coat=0.0, sheen=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*color, 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    b.inputs['Coat Weight'].default_value = coat
    b.inputs['Sheen Weight'].default_value = sheen
    return m, b

def parquet():
    m, b = principled('Parquet chêne', (0.45, 0.3, 0.18), 0.38)
    nt = m.node_tree; N = nt.nodes; L = nt.links
    tc = N.new('ShaderNodeTexCoord')
    mp = N.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (1, 1, 1)
    L.new(tc.outputs['Object'], mp.inputs['Vector'])
    brick = N.new('ShaderNodeTexBrick')
    brick.inputs['Scale'].default_value = 1.0
    brick.inputs['Brick Width'].default_value = 1.4
    brick.inputs['Row Height'].default_value = 0.19
    brick.inputs['Mortar Size'].default_value = 0.002
    brick.offset = 0.37
    brick.inputs['Color1'].default_value = (0.52, 0.36, 0.22, 1)
    brick.inputs['Color2'].default_value = (0.40, 0.26, 0.15, 1)
    brick.inputs['Mortar'].default_value = (0.12, 0.08, 0.05, 1)
    L.new(mp.outputs['Vector'], brick.inputs['Vector'])
    wave = N.new('ShaderNodeTexWave'); wave.wave_type = 'BANDS'; wave.bands_direction = 'X'
    wave.inputs['Scale'].default_value = 9
    wave.inputs['Distortion'].default_value = 7
    wave.inputs['Detail'].default_value = 4
    L.new(mp.outputs['Vector'], wave.inputs['Vector'])
    mix = N.new('ShaderNodeMix'); mix.data_type = 'RGBA'; mix.blend_type = 'MULTIPLY'
    mix.inputs['Factor'].default_value = 0.35
    L.new(brick.outputs['Color'], mix.inputs['A'])
    ramp = N.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].color = (0.7, 0.62, 0.55, 1)
    ramp.color_ramp.elements[1].color = (1, 1, 1, 1)
    L.new(wave.outputs['Fac'], ramp.inputs['Fac'])
    L.new(ramp.outputs['Color'], mix.inputs['B'])
    L.new(mix.outputs['Result'], b.inputs['Base Color'])
    bump = N.new('ShaderNodeBump'); bump.inputs['Strength'].default_value = 0.15
    L.new(brick.outputs['Fac'], bump.inputs['Height'])
    L.new(bump.outputs['Normal'], b.inputs['Normal'])
    return m

MAT = {
    'enduit': principled('Enduit blanc', (0.82, 0.8, 0.76), 0.92)[0],
    'arase': principled('Arase des murs', (0.06, 0.06, 0.065), 0.9)[0],
    'parquet': parquet(),
    'dalle': principled('Dalle pierre', (0.52, 0.5, 0.47), 0.75)[0],
    'chene': principled('Chêne clair', (0.55, 0.4, 0.26), 0.45)[0],
    'laque': principled('Laqué blanc', (0.85, 0.85, 0.83), 0.3)[0],
    'peau': principled('Peau', (0.62, 0.42, 0.32), 0.55)[0],
    'sol_ext': principled('Sol extérieur', (0.36, 0.42, 0.26), 0.95)[0],
    'plafond': principled('Plafond', (0.86, 0.85, 0.82), 0.95)[0],
}
REPLACE = {
    '_White_': principled('Linge blanc', (0.86, 0.85, 0.82), 0.85, sheen=0.4)[0],
    'ag-bank': principled('Plaid gris', (0.16, 0.165, 0.18), 0.9, sheen=0.6)[0],
    '[Color_M01]': principled('Plateau gris clair', (0.75, 0.75, 0.73), 0.4)[0],
    '_GreenYellow_': principled('Coussins vert anis', (0.46, 0.6, 0.16), 0.85, sheen=0.5)[0],
    'Pianosvart': principled('Laqué noir', (0.015, 0.015, 0.015), 0.12, coat=1.0)[0],
    'Mässing': principled('Laiton', (0.8, 0.62, 0.32), 0.28, metal=1.0)[0],
}
DEFAULT_BY_OBJECT = [('sketchup-download', 'chene'), ('Group#4', 'chene'), ('Kallax', 'laque'),
                     ('KALLAX', 'laque'), ('Group#1', 'laque'), ('Salvador', 'peau')]

for o in objs:
    for slot in o.material_slots:
        if slot.material and slot.material.name in REPLACE:
            slot.material = REPLACE[slot.material.name]
    if o.name.startswith('appart'):
        # Murs et sols du fichier : classement face par face.
        me = o.data
        for k in ('enduit', 'arase', 'parquet', 'dalle'):
            me.materials.append(MAT[k])
        base = len(me.materials) - 4
        for p in me.polygons:
            c = o.matrix_world @ p.center
            up = abs((o.matrix_world.to_3x3() @ p.normal).z) > 0.9
            if up and c.z > 2.7:
                p.material_index = base + 1
            elif up and c.z < 0.05:
                p.material_index = base + (3 if c.x < -0.02 else 2)
            else:
                p.material_index = base
        continue
    for prefix, key in DEFAULT_BY_OBJECT:
        if prefix in o.name:
            for slot in o.material_slots:
                if slot.material and slot.material.name.startswith('Defaut'):
                    slot.material = MAT[key]
    for slot in o.material_slots:
        if slot.material and slot.material.name.startswith('Defaut'):
            slot.material = MAT['laque']

for o in objs:
    for p in o.data.polygons:
        p.use_smooth = False

# --- Décor : sol extérieur, plafond pour les vues intérieures ------------------------------
def box(name, lo, hi, mat):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me)
    ob.location = [(a + b) / 2 for a, b in zip(lo, hi)]
    ob.scale = [b - a for a, b in zip(lo, hi)]
    me.materials.append(mat)
    sc.collection.objects.link(ob)
    return ob

box('Terrain', (-60, -60, -0.35), (60, 60, -0.12), MAT['sol_ext'] if VIEW != 'aerien' else MAT['dalle'])
if VIEW != 'aerien':
    box('Plafond', (-0.02, -3.52, 2.75), (8.72, 10.02, 2.95), MAT['plafond'])

# --- Soleil et ciel ---------------------------------------------------------------
SUN = {'aerien': (28, 250), 'sejour': (22, 262), 'chambre': (24, 255)}[VIEW]  # élévation, azimut (deg, depuis le nord +y, sens horaire)
elev, azim = map(math.radians, SUN)
to_sun = Vector((math.sin(azim) * math.cos(elev), math.cos(azim) * math.cos(elev), math.sin(elev)))
sun = bpy.data.lights.new('Soleil', 'SUN')
sun.energy = 4.5
sun.angle = math.radians(0.6)
sun.color = (1.0, 0.9, 0.78)
so = bpy.data.objects.new('Soleil', sun)
so.rotation_euler = (-to_sun).to_track_quat('-Z', 'Y').to_euler()
sc.collection.objects.link(so)

world = bpy.data.worlds.new('Ciel'); sc.world = world; world.use_nodes = True
N = world.node_tree.nodes; bg = N['Background']
sky = N.new('ShaderNodeTexSky')
types = [i.identifier for i in sky.bl_rna.properties['sky_type'].enum_items]
sky.sky_type = 'NISHITA' if 'NISHITA' in types else types[-1]
for attr, val in (('sun_disc', False), ('sun_elevation', elev), ('sun_rotation', math.pi / 2 - azim + math.pi), ('altitude', 50), ('air_density', 1.2), ('dust_density', 2.0)):
    if hasattr(sky, attr):
        setattr(sky, attr, val)
world.node_tree.links.new(sky.outputs['Color'], bg.inputs['Color'])
bg.inputs['Strength'].default_value = 0.3 if VIEW == 'aerien' else 0.75

# --- Caméras ---------------------------------------------------------------------------
CAMS = {
    'aerien': ((12.2, -9.0, 12.5), (3.7, 3.0, -0.4), 30, (1600, 1200)),
    'sejour': ((5.55, 3.75, 1.5), (0.0, 6.9, 1.05), 17, (1600, 1067)),
    'chambre': ((4.05, 0.38, 1.45), (1.0, 2.75, 0.55), 17, (1600, 1067)),
}
pos, tgt, lens, res = CAMS[VIEW]
cam = bpy.data.cameras.new('Camera'); cam.lens = lens; cam.clip_start = 0.05
co = bpy.data.objects.new('Camera', cam)
co.location = pos
co.rotation_euler = (Vector(tgt) - Vector(pos)).to_track_quat('-Z', 'Y').to_euler()
sc.collection.objects.link(co); sc.camera = co
if VIEW != 'aerien':
    cam.shift_y = 0.04

# --- Rendu -----------------------------------------------------------------------------
sc.render.engine = 'CYCLES'
cy = sc.cycles
cy.device = 'CPU'
cy.samples = (256 if VIEW != 'aerien' else 160) if FINAL else 24
cy.use_adaptive_sampling = True
cy.adaptive_threshold = 0.015
cy.use_denoising = True
cy.max_bounces = 10
cy.diffuse_bounces = 6
cy.caustics_reflective = cy.caustics_refractive = False
cy.sample_clamp_indirect = 8
scale = 1.0 if FINAL else 0.4
sc.render.resolution_x, sc.render.resolution_y = res
sc.render.resolution_percentage = int(scale * 100)
vs = sc.view_settings
vs.view_transform = 'AgX'
looks = [i.identifier for i in vs.bl_rna.properties['look'].enum_items]
vs.look = next((l for l in looks if 'Medium High' in l), 'None')
vs.exposure = {'aerien': -0.1, 'sejour': 1.75, 'chambre': 1.55}[VIEW]
sc.render.image_settings.file_format = 'PNG'
sc.render.filepath = f'//renders/{VIEW}-{"final" if FINAL else "apercu"}.png'
bpy.ops.render.render(write_still=True)
print('OK', sc.render.filepath, 'sky', sky.sky_type)
