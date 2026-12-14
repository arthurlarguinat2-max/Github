import {
  WebGLRenderer, Scene, PerspectiveCamera, DirectionalLight, Mesh, CircleGeometry, MeshStandardMaterial,
  MeshPhysicalMaterial, Box3, Vector3, Color, DoubleSide, Plane, EdgesGeometry, LineSegments, LineBasicMaterial,
  ACESFilmicToneMapping, PCFShadowMap, Group,
} from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { WebGLPathTracer } from 'three-gpu-pathtracer';
import { sunDirection, sunLight, makeSky } from './sun.js';
import { sampleHouse } from './sample.js';
import { loadFiles } from './load.js';

{
const $ = (id) => document.getElementById(id);
const canvas = $('view');
const fmt = new Intl.NumberFormat('fr-FR');

// --- Moteur ---------------------------------------------------------------------
const renderer = new WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: false });
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
renderer.toneMapping = ACESFilmicToneMapping;
renderer.toneMappingExposure = 1;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = PCFShadowMap;

const scene = new Scene();
const camera = new PerspectiveCamera(40, 1, 0.1, 2000);
const controls = new OrbitControls(camera, canvas);
controls.enableDamping = true;
controls.maxPolarAngle = Math.PI * 0.495;

const sun = new DirectionalLight(0xffffff, 3);
sun.castShadow = true;
const mobile = matchMedia('(pointer: coarse)').matches;
sun.shadow.mapSize.set(mobile ? 2048 : 4096, mobile ? 2048 : 4096);
sun.shadow.radius = 3;
scene.add(sun, sun.target);

const GROUNDS = { herbe: 0x7d965a, beton: 0xb3afa8, blanc: 0xf0efec };
const groundMat = new MeshStandardMaterial({ color: GROUNDS.herbe, roughness: 1 });
const ground = new Mesh(new CircleGeometry(1, 96), groundMat);
ground.rotation.x = -Math.PI / 2;
ground.receiveShadow = true;
scene.add(ground);

const section = new Plane(new Vector3(0, -1, 0), 1e9);
const clay = new MeshStandardMaterial({ name: 'Maquette', color: 0xf4f2ee, roughness: 0.92, side: DoubleSide });
const clayGlass = new MeshPhysicalMaterial({ name: 'Maquette verre', color: 0xe9f1f2, transmission: 1, roughness: 0.08, ior: 1.5, thickness: 0, side: DoubleSide });
const sketchMat = new MeshStandardMaterial({ name: 'Croquis', color: 0xffffff, roughness: 1, side: DoubleSide, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 });
const lineMat = new LineBasicMaterial({ color: 0x1b1d20 });

const state = { hour: 15.5, month: 6, north: 0, lat: 46, style: 'reel', ground: 'herbe', cut: 100, photo: false };
let model = null, modelHeight = 1, radius = 10, center = new Vector3();
let dirty = true, captureNext = false;

// --- Matériaux --------------------------------------------------------------------
const converted = new Map();
const isGlass = (m) => (m.transmission ?? 0) > 0 || (m.transparent && (m.opacity ?? 1) < 0.95);

/** Convertit les matériaux des fichiers (souvent Phong ou Lambert) en matériaux physiques. */
function toPBR(m) {
  if (!m) return clay;
  if (converted.has(m.uuid)) return converted.get(m.uuid);
  let out;
  if (m.isMeshStandardMaterial) {
    out = m;
  } else if (isGlass(m)) {
    const c = (m.color ?? new Color(0xffffff)).clone().lerp(new Color(0xffffff), 0.5);
    out = new MeshPhysicalMaterial({ name: m.name, color: c, transmission: 1, roughness: 0.03, ior: 1.5, thickness: 0, metalness: 0 });
  } else {
    out = new MeshStandardMaterial({
      name: m.name, color: m.color ?? new Color(0xdddddd), map: m.map ?? null,
      roughness: 0.82, metalness: 0, vertexColors: !!m.vertexColors,
      transparent: m.transparent && !!m.alphaMap, alphaMap: m.alphaMap ?? null,
    });
  }
  out.side = DoubleSide; // SketchUp exporte souvent des faces simples.
  converted.set(m.uuid, out);
  return out;
}

function prepareModel(obj) {
  obj.traverse((o) => {
    if (!o.isMesh) return;
    const mats = Array.isArray(o.material) ? o.material : [o.material];
    const real = mats.map(toPBR);
    o.userData.real = Array.isArray(o.material) ? real : real[0];
    o.userData.glass = real.map(isGlass);
    o.castShadow = !real.every(isGlass);
    o.receiveShadow = true;
  });
}

function applyStyle() {
  if (!model) return;
  model.traverse((o) => {
    if (!o.isMesh) return;
    const real = o.userData.real;
    const pick = (glass) => (state.style === 'reel' ? null : glass ? clayGlass : state.style === 'maquette' ? clay : sketchMat);
    if (state.style === 'reel') o.material = real;
    else o.material = Array.isArray(real) ? o.userData.glass.map(pick) : pick(o.userData.glass[0]);
    if (state.style === 'croquis' && !o.userData.edges) {
      const e = new LineSegments(new EdgesGeometry(o.geometry, 25), lineMat);
      e.userData.isEdge = true;
      o.add(e);
      o.userData.edges = e;
    }
    if (o.userData.edges) o.userData.edges.visible = state.style === 'croquis' && !state.photo;
  });
  dirty = true;
  if (state.photo) rebuildPhoto();
}

// --- Modèle, cadrage -----------------------------------------------------------------
function setModel(obj, name, zUp) {
  if (model) scene.remove(model);
  const holder = new Group();
  if (zUp) obj.rotation.x = -Math.PI / 2;
  holder.add(obj);
  model = holder;
  prepareModel(model);
  scene.add(model);
  fitModel();
  applyStyle();
  let tris = 0;
  model.traverse((o) => { if (o.isMesh && !o.userData.isEdge) tris += o.geometry.index ? o.geometry.index.count / 3 : o.geometry.attributes.position.count / 3; });
  $('modelName').textContent = name;
  $('modelInfo').textContent = `${fmt.format(Math.round(tris))} triangles`;
}

function fitModel() {
  model.position.set(0, 0, 0);
  model.updateMatrixWorld(true);
  const box = new Box3();
  model.traverse((o) => { if (o.isMesh && !o.userData.isEdge) box.expandByObject(o); });
  if (box.isEmpty()) return;
  const c = box.getCenter(new Vector3());
  model.position.set(-c.x, -box.min.y, -c.z);
  model.updateMatrixWorld(true);
  const size = box.getSize(new Vector3());
  modelHeight = size.y;
  radius = Math.max(size.length() / 2, 0.5);
  center.set(0, size.y * 0.35, 0);
  ground.scale.setScalar(radius * 60);
  ground.position.y = -radius * 0.0005;
  camera.near = radius / 200;
  camera.far = radius * 150;
  const dist = radius / Math.sin((camera.fov * Math.PI) / 360) * 1.05;
  camera.position.copy(center).add(new Vector3(0.75, 0.28, 1).normalize().multiplyScalar(dist));
  camera.updateProjectionMatrix();
  controls.target.copy(center);
  controls.minDistance = radius * 0.05;
  controls.maxDistance = radius * 8;
  controls.update();
  applySun();
  applyCut();
}

// --- Soleil, ciel, sol, coupe -------------------------------------------------------
const DAYS = [21, 52, 80, 111, 141, 172, 202, 233, 264, 294, 325, 355];
let sky = null;

function applySun() {
  const { dir, altitude } = sunDirection(state.lat, DAYS[state.month - 1], state.hour, state.north);
  const l = sunLight(altitude);
  sun.intensity = l.intensity;
  sun.color.setRGB(...l.color);
  sun.position.copy(center).addScaledVector(dir, radius * 3);
  sun.target.position.copy(center);
  const cam = sun.shadow.camera;
  cam.left = cam.bottom = -radius * 1.3;
  cam.right = cam.top = radius * 1.3;
  cam.near = radius * 0.5;
  cam.far = radius * 6;
  cam.updateProjectionMatrix();
  sun.shadow.bias = -0.0004;
  sun.shadow.normalBias = radius * 0.002;
  const g = new Color(GROUNDS[state.ground]);
  const next = makeSky(dir, altitude, [g.r * 0.6, g.g * 0.6, g.b * 0.6]);
  scene.background = scene.environment = next;
  if (sky) sky.dispose();
  sky = next;
  $('sunInfo').textContent = altitude > 0
    ? `Soleil à ${Math.round(altitude)}° au-dessus de l’horizon`
    : 'Soleil couché';
  dirty = true;
  if (pt && state.photo) { pt.updateLights(); pt.updateEnvironment(); }
}

function applyCut() {
  const on = state.cut < 100 && !state.photo;
  section.constant = (state.cut / 100) * modelHeight + 0.001;
  renderer.clippingPlanes = on ? [section] : [];
  dirty = true;
}

// --- Rendu photo (path tracing) --------------------------------------------------
let pt = null;
const MAX_SAMPLES = 1500;

function rebuildPhoto() {
  if (!pt) return;
  status('Préparation du rendu photo…');
  requestAnimationFrame(() => setTimeout(() => {
    try {
      pt.setScene(scene, camera);
      status('');
    } catch (err) {
      console.error(err);
      status('Le rendu photo n’a pas pu démarrer sur cet appareil.', true);
      setPhoto(false);
    }
  }, 30));
}

function setPhoto(on) {
  state.photo = on;
  $('photo').setAttribute('aria-pressed', on);
  $('photo').textContent = on ? 'Revenir à l’aperçu' : 'Rendu photo';
  $('samples').hidden = !on;
  if (on && !pt) {
    pt = new WebGLPathTracer(renderer);
    pt.tiles.set(2, 2);
    pt.bounces = 6;
    pt.transmissiveBounces = 10;
    pt.filterGlossyFactor = 0.5;
    pt.minSamples = 1;
    pt.dynamicLowRes = true;
    pt.lowResScale = 0.25;
    pt.fadeDuration = 300;
    pt.renderScale = renderer.getPixelRatio() > 1.5 ? 0.6 : 1;
  }
  applyStyle(); // masque les arêtes du croquis et reconstruit la scène du path tracer
  applyCut();
  if (!on) dirty = true;
}

// --- Interface ----------------------------------------------------------------
function status(msg, error = false) {
  const el = $('status');
  el.hidden = !msg;
  el.textContent = msg;
  el.classList.toggle('error', error);
}

const MONTHS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'];
const hourText = (h) => `${Math.floor(h)} h ${String(Math.round((h % 1) * 60)).padStart(2, '0')}`;
const outputs = {
  hour: () => hourText(state.hour),
  month: () => `21 ${MONTHS[state.month - 1]}`,
  north: () => `${state.north}°`,
  lat: () => `${state.lat}°`,
  cut: () => (state.cut >= 100 ? 'Aucune' : `${Math.round((state.cut / 100) * modelHeight * 10) / 10} m`),
};

let sunQueued = false;
for (const key of Object.keys(outputs)) {
  const input = $(key);
  input.value = state[key];
  $(key + 'Out').textContent = outputs[key]();
  input.addEventListener('input', () => {
    state[key] = +input.value;
    $(key + 'Out').textContent = outputs[key]();
    if (key === 'cut') return applyCut();
    if (!sunQueued) { sunQueued = true; requestAnimationFrame(() => { sunQueued = false; applySun(); }); }
  });
}

function segmented(groupId, key, onChange) {
  for (const b of document.querySelectorAll(`#${groupId} button`)) {
    b.addEventListener('click', () => {
      state[key] = b.dataset.v;
      for (const o of document.querySelectorAll(`#${groupId} button`)) o.setAttribute('aria-pressed', o === b);
      onChange();
    });
  }
}
segmented('styleSeg', 'style', applyStyle);
segmented('groundSeg', 'ground', () => {
  groundMat.color.set(GROUNDS[state.ground]);
  applySun();
  if (state.photo) pt.updateMaterials();
});

$('photo').addEventListener('click', () => setPhoto(!state.photo));
$('reframe').addEventListener('click', () => { if (model) fitModel(); });
$('rotate').addEventListener('click', () => {
  if (!model) return;
  const inner = model.children[0];
  inner.rotation.x += Math.PI / 2;
  fitModel();
  if (state.photo) rebuildPhoto();
});
$('capture').addEventListener('click', () => { captureNext = true; dirty = true; });
$('closeShot').addEventListener('click', () => { $('shot').hidden = true; });
$('panelToggle').addEventListener('click', () => {
  const hidden = document.body.classList.toggle('collapsed');
  $('panelToggle').textContent = hidden ? 'Réglages' : 'Masquer';
  $('panelToggle').setAttribute('aria-expanded', !hidden);
  requestAnimationFrame(resize);
});

async function openFiles(list) {
  if (!list || !list.length) return;
  status('Chargement du modèle…');
  try {
    const { object, name, zUp, missing, warnings } = await loadFiles(list);
    converted.clear();
    setModel(object, name, zUp);
    if (state.photo) rebuildPhoto();
    const notes = [...warnings];
    if (missing.length) notes.push(`Textures introuvables : ${missing.slice(0, 4).join(', ')}${missing.length > 4 ? '…' : ''}. Ajoute-les avec le modèle, ou dans un .zip.`);
    status(notes.join(' '));
    if (notes.length) setTimeout(() => status(''), 7000);
  } catch (err) {
    console.error(err);
    status(err.message || 'Ce fichier n’a pas pu être lu.', true);
  }
}
$('file').addEventListener('change', (e) => { openFiles(e.target.files); e.target.value = ''; });
window.addEventListener('dragover', (e) => e.preventDefault());
window.addEventListener('drop', (e) => { e.preventDefault(); openFiles(e.dataTransfer.files); });

function resize() {
  const w = canvas.clientWidth, h = canvas.clientHeight;
  if (!w || !h) return;
  renderer.setSize(w, h, false);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  dirty = true;
  if (pt && state.photo) pt.updateCamera();
}
const ro = new ResizeObserver(resize);
ro.observe(canvas);

controls.addEventListener('change', () => {
  dirty = true;
  if (pt && state.photo) pt.updateCamera();
});

function capture() {
  const url = canvas.toDataURL('image/png');
  $('shotImg').src = url;
  $('shot').hidden = false;
}

// --- Démarrage -------------------------------------------------------------------
setModel(sampleHouse(), 'Maison d’exemple', false);
resize();

function frame() {
  requestAnimationFrame(frame);
  controls.update();
  if (state.photo && pt) {
    pt.pausePathTracing = pt.samples >= MAX_SAMPLES;
    pt.renderSample();
    $('samples').textContent = `${fmt.format(Math.floor(pt.samples))} passes${pt.samples >= MAX_SAMPLES ? ' · terminé' : ''}`;
    if (captureNext) { captureNext = false; capture(); }
  } else if (dirty) {
    dirty = false;
    renderer.render(scene, camera);
    if (captureNext) { captureNext = false; capture(); }
  }
}
requestAnimationFrame(frame);
}
