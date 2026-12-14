# Rendu 3D pour modèles SketchUp

Outil web de rendu d'architecture : ouvre un fichier SketchUp ou un modèle exporté et règle le soleil, le style et la coupe.

- Formats : `.skp` SketchUp 2021+ (lecture expérimentale, couleurs sans textures), `.dae` (Collada), `.obj` (+ `.mtl`), `.fbx`,
  `.glb` / `.gltf`, `.stl`, ou un `.zip` contenant le modèle et ses textures.
  Le lecteur `.skp` (`src/skp.js`) vient d’une analyse du format binaire ; s'il échoue, exporter depuis SketchUp.
- Soleil réel calculé selon l'heure, la date, la latitude et l'orientation du nord, avec ombres portées et ciel assorti.
- Styles : réaliste (matériaux du fichier convertis en PBR), maquette blanche, croquis (arêtes noires).
- Coupe horizontale pour voir l'intérieur.
- Rendu photo par path tracing (three-gpu-pathtracer, version WebGL), progressif, et capture d'image.

## Construire

```sh
npm install
npm run build   # produit dist/index.html + dist/app.js
```

Code : `src/main.js` (scène, interface), `src/load.js` (import des fichiers), `src/sun.js` (position du soleil, ciel),
`src/sample.js` (maison d'exemple affichée au démarrage).

## Outils hors navigateur (`tools/`)

- `skp2obj.py` : même lecteur `.skp` en Python, qui écrit un `.obj` + `.mtl` en mètres (Y vers le haut).
- `render_blender.py` : rendu photo-réaliste avec Blender Cycles (`pip install bpy`), matériaux d'architecture
  (parquet procédural, enduit, laiton, laqué), soleil + ciel physique, vues aérienne et intérieures.
