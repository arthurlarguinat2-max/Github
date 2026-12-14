import { Group, Mesh, BoxGeometry, CylinderGeometry, IcosahedronGeometry, MeshStandardMaterial, MeshPhysicalMaterial } from 'three';

// Maison d'exemple (en mètres), affichée tant qu'aucun fichier n'est ouvert.
export function sampleHouse() {
  const g = new Group();
  g.name = 'Maison d’exemple';
  const mat = {
    enduit: new MeshStandardMaterial({ name: 'Enduit blanc', color: 0xf1eee8, roughness: 0.9 }),
    beton: new MeshStandardMaterial({ name: 'Béton', color: 0xb9b5ad, roughness: 0.85 }),
    bois: new MeshStandardMaterial({ name: 'Bardage bois', color: 0x8a5a36, roughness: 0.7 }),
    deck: new MeshStandardMaterial({ name: 'Terrasse', color: 0xa77a52, roughness: 0.8 }),
    cadre: new MeshStandardMaterial({ name: 'Menuiseries', color: 0x2b2c2e, roughness: 0.5, metalness: 0.6 }),
    verre: new MeshPhysicalMaterial({ name: 'Verre', color: 0xdfeff2, transmission: 1, roughness: 0.03, ior: 1.5, thickness: 0.02, metalness: 0 }),
    eau: new MeshPhysicalMaterial({ name: 'Eau', color: 0x48b6cf, roughness: 0.05, transmission: 0.55, ior: 1.33, thickness: 1 }),
    tronc: new MeshStandardMaterial({ name: 'Tronc', color: 0x5a4130, roughness: 1 }),
    feuillage: new MeshStandardMaterial({ name: 'Feuillage', color: 0x4f7a3a, roughness: 0.95, flatShading: true }),
  };
  const box = (m, sx, sy, sz, x, y, z) => {
    const b = new Mesh(new BoxGeometry(sx, sy, sz), m);
    b.position.set(x, y, z);
    g.add(b);
    return b;
  };

  // Rez-de-chaussée
  box(mat.beton, 12.4, 0.3, 8.4, 0, 0.15, 0);
  box(mat.enduit, 12, 2.7, 0.3, 0, 1.65, -4);
  box(mat.enduit, 0.3, 2.7, 8, -6, 1.65, 0);
  box(mat.enduit, 0.3, 2.7, 8, 6, 1.65, 0);
  box(mat.verre, 11.6, 2.7, 0.04, 0, 1.65, 3.9);
  for (let i = 0; i <= 4; i++) box(mat.cadre, 0.08, 2.7, 0.12, -5.8 + i * 2.9, 1.65, 3.9);
  box(mat.cadre, 11.7, 0.08, 0.12, 0, 2.96, 3.9);

  // Plancher, étage en porte-à-faux en bardage bois, toit
  box(mat.beton, 12.4, 0.3, 8.4, 0, 3.15, 0);
  box(mat.bois, 10, 2.9, 9, 2, 4.75, 1);
  box(mat.cadre, 8.2, 1.5, 0.06, 2, 4.85, 5.52);
  box(mat.verre, 8, 1.3, 0.04, 2, 4.85, 5.56);
  box(mat.cadre, 0.06, 1.3, 4.2, -3.02, 4.85, 1);
  box(mat.verre, 0.04, 1.1, 4, -3.06, 4.85, 1);
  box(mat.enduit, 10.4, 0.25, 9.4, 2, 6.33, 1);

  // Terrasse et piscine
  box(mat.deck, 8, 0.15, 4.2, -2, 0.08, 6.3);
  box(mat.beton, 4.2, 0.2, 0.4, 4.4, 0.1, 4.8);
  box(mat.beton, 4.2, 0.2, 0.4, 4.4, 0.1, 12.2);
  box(mat.beton, 0.4, 0.2, 7.8, 2.5, 0.1, 8.5);
  box(mat.beton, 0.4, 0.2, 7.8, 6.3, 0.1, 8.5);
  box(mat.eau, 3.4, 0.06, 7, 4.4, 0.08, 8.5);

  // Arbres
  for (const [x, z, s] of [[-9.5, -2, 1.1], [-8.5, 6, 0.9], [10, -5, 1.2], [10.5, 3, 0.8], [-3, -9, 1]]) {
    const t = new Mesh(new CylinderGeometry(0.12 * s, 0.18 * s, 2.6 * s, 8), mat.tronc);
    t.position.set(x, 1.3 * s, z);
    g.add(t);
    const f = new Mesh(new IcosahedronGeometry(1.7 * s, 1), mat.feuillage);
    f.position.set(x, 3.4 * s, z);
    f.scale.y = 1.2;
    g.add(f);
  }
  return g;
}
