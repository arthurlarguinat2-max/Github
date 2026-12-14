import { LoadingManager, Mesh, MeshStandardMaterial, Group, SRGBColorSpace } from 'three';
import { ColladaLoader } from 'three/examples/jsm/loaders/ColladaLoader.js';
import { OBJLoader } from 'three/examples/jsm/loaders/OBJLoader.js';
import { MTLLoader } from 'three/examples/jsm/loaders/MTLLoader.js';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { STLLoader } from 'three/examples/jsm/loaders/STLLoader.js';
import { FBXLoader } from 'three/examples/jsm/loaders/FBXLoader.js';
import { unzipSync } from 'three/examples/jsm/libs/fflate.module.js';
import { parseSkp } from './skp.js';

export const MODEL_EXT = ['skp', 'dae', 'obj', 'glb', 'gltf', 'stl', 'fbx'];
const PRIORITY = ['dae', 'glb', 'gltf', 'fbx', 'obj', 'skp', 'stl'];

const ext = (name) => name.split('.').pop().toLowerCase();
const base = (path) => decodeURIComponent(path.split(/[\\/]/).pop().split('?')[0]).toLowerCase();

/**
 * Charge un modèle à partir de fichiers choisis par l'utilisateur.
 * Accepte un .skp SketchUp 2021+ (lecture expérimentale), le modèle seul, le modèle + ses textures (et .mtl), ou un .zip qui contient le tout.
 * Renvoie { object, name, zUp } ; zUp indique un format dont l'axe vertical est souvent Z.
 */
export async function loadFiles(fileList) {
  const files = new Map(); // nom en minuscules -> { name, bytes }
  for (const f of fileList) {
    const bytes = new Uint8Array(await f.arrayBuffer());
    if (ext(f.name) === 'zip') {
      const entries = unzipSync(bytes);
      for (const [path, data] of Object.entries(entries)) {
        if (path.endsWith('/') || path.includes('__MACOSX')) continue;
        files.set(base(path), { name: path.split('/').pop(), bytes: data });
      }
    } else {
      files.set(f.name.toLowerCase(), { name: f.name, bytes });
    }
  }

  const candidates = [...files.values()].filter((f) => MODEL_EXT.includes(ext(f.name)));
  if (candidates.length === 0) {
    const names = [...files.values()].map((f) => f.name).join(', ');
    throw new Error(`Aucun modèle 3D reconnu dans : ${names}`);
  }
  candidates.sort((a, b) => PRIORITY.indexOf(ext(a.name)) - PRIORITY.indexOf(ext(b.name)));
  const main = candidates[0];

  // Les textures et fichiers annexes sont servis depuis la mémoire par leur nom.
  const urls = new Map();
  const urlFor = (key) => {
    if (!urls.has(key)) urls.set(key, URL.createObjectURL(new Blob([files.get(key).bytes])));
    return urls.get(key);
  };
  const missing = new Set();
  const manager = new LoadingManager();
  manager.setURLModifier((url) => {
    if (url.startsWith('blob:') || url.startsWith('data:')) return url;
    const key = base(url);
    if (files.has(key)) return urlFor(key);
    missing.add(key);
    return url;
  });

  const text = () => new TextDecoder().decode(main.bytes);
  const buffer = () => main.bytes.buffer.slice(main.bytes.byteOffset, main.bytes.byteOffset + main.bytes.byteLength);
  let object, zUp = false;
  const warnings = [];

  switch (ext(main.name)) {
    case 'skp': {
      const res = parseSkp(main.bytes);
      object = res.object;
      warnings.push(...res.warnings);
      break;
    }
    case 'dae': {
      object = new ColladaLoader(manager).parse(text(), '').scene;
      break;
    }
    case 'obj': {
      const loader = new OBJLoader(manager);
      const src = text();
      const lib = /^mtllib\s+(.+)$/m.exec(src);
      const mtlKey = lib ? base(lib[1].trim()) : [...files.keys()].find((k) => k.endsWith('.mtl'));
      if (mtlKey && files.has(mtlKey)) {
        const mtl = new MTLLoader(manager).parse(new TextDecoder().decode(files.get(mtlKey).bytes), '');
        mtl.preload();
        loader.setMaterials(mtl);
      }
      object = loader.parse(src);
      zUp = true;
      break;
    }
    case 'glb':
    case 'gltf': {
      const data = ext(main.name) === 'glb' ? buffer() : text();
      object = await new Promise((ok, ko) => new GLTFLoader(manager).parse(data, '', (g) => ok(g.scene), ko));
      break;
    }
    case 'stl': {
      const geo = new STLLoader(manager).parse(buffer());
      object = new Group();
      object.add(new Mesh(geo, new MeshStandardMaterial({ color: 0xe8e6e1, roughness: 0.85 })));
      zUp = true;
      break;
    }
    case 'fbx': {
      object = new FBXLoader(manager).parse(buffer(), '');
      break;
    }
  }

  // Laisse le temps aux textures de se charger.
  await new Promise((ok) => {
    if (!manager.itemsTotal || manager.itemsLoaded >= manager.itemsTotal) return setTimeout(ok, 50);
    manager.onLoad = ok;
    setTimeout(ok, 8000);
  });

  object.traverse((o) => {
    if (!o.isMesh) return;
    const mats = Array.isArray(o.material) ? o.material : [o.material];
    for (const m of mats) if (m?.map) m.map.colorSpace = SRGBColorSpace;
  });

  return { object, name: main.name, zUp, missing: [...missing], warnings };
}
