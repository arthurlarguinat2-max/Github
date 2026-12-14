import { Vector3, DataTexture, RGBAFormat, HalfFloatType, EquirectangularReflectionMapping, LinearFilter, DataUtils } from 'three';

const RAD = Math.PI / 180;

/**
 * Direction du soleil (repère three.js : y en haut, nord = -z quand orientation = 0).
 * lat en degrés, day = jour de l'année (1–365), hour = heure solaire, north = rotation du nord en degrés.
 */
export function sunDirection(lat, day, hour, north) {
  const phi = lat * RAD;
  const decl = 23.44 * RAD * Math.sin((2 * Math.PI * (284 + day)) / 365);
  const H = 15 * RAD * (hour - 12);
  const sinAlt = Math.sin(phi) * Math.sin(decl) + Math.cos(phi) * Math.cos(decl) * Math.cos(H);
  const alt = Math.asin(Math.max(-1, Math.min(1, sinAlt)));
  // Azimut compté depuis le nord, vers l'est.
  const az = Math.atan2(-Math.cos(decl) * Math.sin(H), Math.sin(decl) * Math.cos(phi) - Math.cos(decl) * Math.sin(phi) * Math.cos(H));
  const a = az + north * RAD;
  const dir = new Vector3(Math.cos(alt) * Math.sin(a), Math.sin(alt), -Math.cos(alt) * Math.cos(a));
  return { dir, altitude: alt / RAD, azimuth: ((az / RAD) + 360) % 360 };
}

const mix = (a, b, t) => a + (b - a) * t;
const smooth = (e0, e1, x) => { const t = Math.max(0, Math.min(1, (x - e0) / (e1 - e0))); return t * t * (3 - 2 * t); };

/** Couleur et intensité de la lumière directe selon la hauteur du soleil. */
export function sunLight(altitude) {
  const day = smooth(-2, 12, altitude);
  const warm = 1 - smooth(4, 35, altitude);
  return {
    intensity: 3.2 * day,
    color: [1, mix(0.97, 0.72, warm), mix(0.92, 0.5, warm)],
  };
}

/** Ciel en texture équirectangulaire (demi-flottants), utilisable par le rendu normal et le path tracer. */
export function makeSky(dir, altitude, ground = [0.32, 0.3, 0.27]) {
  const W = 256, Hh = 128;
  const data = new Uint16Array(W * Hh * 4);
  const day = smooth(-6, 10, altitude);
  const warm = 1 - smooth(2, 30, altitude);
  const zenith = [mix(0.02, 0.09, day), mix(0.03, 0.28, day), mix(0.07, 0.95, day)];
  const horizon = [mix(0.05, mix(0.72, 1.15, warm), day), mix(0.05, mix(0.82, 0.7, warm), day), mix(0.09, mix(1.1, 0.5, warm), day)];
  const g = ground.map((c) => c * mix(0.05, 1, day));
  for (let j = 0; j < Hh; j++) {
    const v = (j + 0.5) / Hh;
    const lat = (v - 0.5) * Math.PI;
    const y = Math.sin(lat), cl = Math.cos(lat);
    for (let i = 0; i < W; i++) {
      const ang = ((i + 0.5) / W - 0.5) * 2 * Math.PI;
      const x = Math.cos(ang) * cl, z = Math.sin(ang) * cl;
      let r, gg, b;
      if (y >= 0) {
        const t = Math.pow(1 - y, 5);
        r = mix(zenith[0], horizon[0], t); gg = mix(zenith[1], horizon[1], t); b = mix(zenith[2], horizon[2], t);
      } else {
        const t = smooth(0, -0.08, y);
        r = mix(horizon[0] * 0.8, g[0], t); gg = mix(horizon[1] * 0.8, g[1], t); b = mix(horizon[2] * 0.8, g[2], t);
      }
      // Halo autour du soleil (le disque lui-même est porté par la lumière directionnelle).
      const c = Math.max(0, x * dir.x + y * dir.y + z * dir.z);
      const halo = (Math.pow(c, 24) * 0.9 + Math.pow(c, 4) * 0.12) * day;
      r += halo * 1.0; gg += halo * mix(0.9, 0.65, warm); b += halo * mix(0.75, 0.4, warm);
      const k = (j * W + i) * 4;
      data[k] = DataUtils.toHalfFloat(r);
      data[k + 1] = DataUtils.toHalfFloat(gg);
      data[k + 2] = DataUtils.toHalfFloat(b);
      data[k + 3] = DataUtils.toHalfFloat(1);
    }
  }
  const tex = new DataTexture(data, W, Hh, RGBAFormat, HalfFloatType);
  tex.mapping = EquirectangularReflectionMapping;
  tex.magFilter = tex.minFilter = LinearFilter;
  tex.needsUpdate = true;
  return tex;
}
