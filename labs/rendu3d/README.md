# Rendu 3D pour modèles SketchUp

Outil web de rendu d'architecture : ouvre un modèle exporté de SketchUp et règle le soleil, le style et la coupe.

- Formats : `.dae` (Collada), `.obj` (+ `.mtl`), `.fbx`, `.glb` / `.gltf`, `.stl`, ou un `.zip` contenant le modèle et ses textures.
  Le `.skp` ne se lit pas directement : dans SketchUp, Fichier › Exporter › Modèle 3D.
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
