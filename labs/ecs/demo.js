import { World, defineComponent } from './ecs.js';

{
// --- Composants -------------------------------------------------------------
const Pos = defineComponent('Position', { x: 'f32', y: 'f32' });
const Vel = defineComponent('Vitesse', { x: 'f32', y: 'f32' });
const Hue = defineComponent('Teinte', { h: 'f32' });
const Life = defineComponent('Vie', { t: 'f32', max: 'f32' });
const Glow = defineComponent('Excitée', { t: 'f32' });
const Dust = defineComponent('Poussière');
const Spark = defineComponent('Étincelle');

const world = new World();
const qDust = world.query([Pos, Vel, Dust]);
const qCalm = world.query([Pos, Dust], [Glow]);
const qGlow = world.query([Glow]);
const qLife = world.query([Life]);
const qMove = world.query([Pos, Vel]);
const qSpark = world.query([Vel, Spark]);
const qDraw = world.query([Pos, Hue]);

// --- État de la page -----------------------------------------------------------
const $ = (id) => document.getElementById(id);
const canvas = $('scene');
let W = 0, H = 0, dpr = 1;
let mode = 'attirer';
let target = 80000;
let paused = false;
let lastTouch = -1e9;
let time = 0;
const pointers = new Map(); // id -> { x, y }

// --- Création -------------------------------------------------------------------
function spawnDust(n) {
  for (let i = 0; i < n; i++) {
    world.create([Pos, Vel, Hue, Dust], (a, r) => {
      const p = a.get(Pos), v = a.get(Vel);
      p.x[r] = Math.random() * W;
      p.y[r] = Math.random() * H;
      v.x[r] = (Math.random() - 0.5) * 40;
      v.y[r] = (Math.random() - 0.5) * 40;
      a.get(Hue).h[r] = 0.55 + (p.x[r] / W) * 0.35;
    });
  }
}

function burst(x, y, n) {
  const hue = Math.random();
  for (let i = 0; i < n; i++) {
    const ang = Math.random() * Math.PI * 2;
    const speed = 80 + Math.random() * Math.random() * 700;
    const max = 0.8 + Math.random() * 1.4;
    world.create([Pos, Vel, Hue, Life, Spark], (a, r) => {
      a.get(Pos).x[r] = x; a.get(Pos).y[r] = y;
      a.get(Vel).x[r] = Math.cos(ang) * speed;
      a.get(Vel).y[r] = Math.sin(ang) * speed;
      a.get(Hue).h[r] = (hue + Math.random() * 0.12) % 1;
      const l = a.get(Life); l.t[r] = max; l.max[r] = max;
    });
  }
}

// --- Systèmes ---------------------------------------------------------------------
world.system('Population', (w) => {
  const n = qDust.count();
  if (n < target) spawnDust(Math.min(target - n, 20000));
  else if (n > target) {
    let extra = Math.min(n - target, 20000);
    for (const a of qDust) {
      for (let r = a.count - 1; r >= 0 && extra > 0; r--, extra--) w.cmd.destroy(a.entities[r]);
      if (extra === 0) break;
    }
  }
});

world.system('Forces', (w, dt) => {
  // Sans doigt sur l'écran depuis 3 s, un attracteur automatique fait vivre la scène.
  const pts = [...pointers.values()];
  if (!pts.length && time - lastTouch > 3) {
    const t = time * 0.45;
    pts.push({ x: W / 2 + Math.cos(t) * W * 0.28, y: H / 2 + Math.sin(t * 1.3) * H * 0.26, auto: true });
  }
  const k = mode === 'repousser' ? -1 : 1;
  const swirl = mode === 'tourbillon';
  const strength = 2600 * dt;
  for (const a of qDust) {
    const px = a.get(Pos).x, py = a.get(Pos).y, vx = a.get(Vel).x, vy = a.get(Vel).y;
    for (let r = 0; r < a.count; r++) {
      let ax = 0, ay = 0;
      for (let p = 0; p < pts.length; p++) {
        const dx = pts[p].x - px[r], dy = pts[p].y - py[r];
        const d = Math.sqrt(dx * dx + dy * dy) + 30;
        const f = strength / d;
        if (swirl) { ax += (dx * 0.35 - dy) * f / d; ay += (dy * 0.35 + dx) * f / d; }
        else { ax += dx * f * k / d; ay += dy * f * k / d; }
      }
      vx[r] = (vx[r] + ax * 60) * 0.985;
      vy[r] = (vy[r] + ay * 60) * 0.985;
    }
  }
  for (const a of qSpark) {
    const vx = a.get(Vel).x, vy = a.get(Vel).y;
    for (let r = 0; r < a.count; r++) { vy[r] += 420 * dt; vx[r] *= 0.99; vy[r] *= 0.99; }
  }
});

world.system('Mouvement', (w, dt) => {
  for (const a of qMove) {
    const px = a.get(Pos).x, py = a.get(Pos).y, vx = a.get(Vel).x, vy = a.get(Vel).y;
    for (let r = 0; r < a.count; r++) {
      let x = px[r] + vx[r] * dt, y = py[r] + vy[r] * dt;
      if (x < 0) { x = -x; vx[r] = -vx[r] * 0.6; } else if (x > W) { x = 2 * W - x; vx[r] = -vx[r] * 0.6; }
      if (y < 0) { y = -y; vy[r] = -vy[r] * 0.6; } else if (y > H) { y = 2 * H - y; vy[r] = -vy[r] * 0.6; }
      px[r] = x; py[r] = y;
    }
  }
});

// Les poussières touchées par un doigt gagnent le composant Excitée :
// elles changent d'archetype, et c'est ce qui les fait briller.
world.system('Excitation', (w) => {
  const pts = [...pointers.values()];
  if (!pts.length) return;
  const R2 = 70 * 70;
  for (const a of qCalm) {
    const px = a.get(Pos).x, py = a.get(Pos).y;
    for (let r = 0; r < a.count; r++) {
      for (let p = 0; p < pts.length; p++) {
        const dx = pts[p].x - px[r], dy = pts[p].y - py[r];
        if (dx * dx + dy * dy < R2) { w.cmd.add(a.entities[r], Glow, { t: 1 }); break; }
      }
    }
  }
});

world.system('Refroidissement', (w, dt) => {
  for (const a of qGlow) {
    const t = a.get(Glow).t;
    for (let r = 0; r < a.count; r++) if ((t[r] -= dt * 0.7) <= 0) w.cmd.remove(a.entities[r], Glow);
  }
});

world.system('Vieillissement', (w, dt) => {
  for (const a of qLife) {
    const t = a.get(Life).t;
    for (let r = 0; r < a.count; r++) if ((t[r] -= dt) <= 0) w.cmd.destroy(a.entities[r]);
  }
});

// --- Rendu WebGL2 -------------------------------------------------------------------
const gl = canvas.getContext('webgl2', { antialias: false, alpha: false, powerPreference: 'high-performance' });
let gpu = null, buf = new Float32Array(4 * 65536);

function setupGL() {
  const vs = `#version 300 es
  in vec2 aPos; in vec2 aCol;
  uniform vec2 uRes; uniform float uSize;
  out vec3 vCol;
  vec3 hsv(float h, float s, float v){ vec3 k = clamp(abs(mod(h*6.0+vec3(0,4,2),6.0)-3.0)-1.0,0.0,1.0); return v*mix(vec3(1),k,s); }
  void main(){
    gl_Position = vec4(aPos/uRes*2.0-1.0, 0, 1); gl_Position.y = -gl_Position.y;
    float b = aCol.y;
    gl_PointSize = uSize * (1.0 + b * 1.6);
    vCol = hsv(aCol.x, 0.85 - b * 0.45, 0.22 + b * 0.9);
  }`;
  const fs = `#version 300 es
  precision mediump float;
  in vec3 vCol; out vec4 o;
  void main(){ float d = length(gl_PointCoord - 0.5); float a = smoothstep(0.5, 0.0, d); o = vec4(vCol * a, 1); }`;
  const sh = (type, src) => {
    const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
    return s;
  };
  const prog = gl.createProgram();
  gl.attachShader(prog, sh(gl.VERTEX_SHADER, vs));
  gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, fs));
  gl.linkProgram(prog);
  gl.useProgram(prog);
  const vbo = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
  const aPos = gl.getAttribLocation(prog, 'aPos'), aCol = gl.getAttribLocation(prog, 'aCol');
  gl.enableVertexAttribArray(aPos); gl.vertexAttribPointer(aPos, 2, gl.FLOAT, false, 16, 0);
  gl.enableVertexAttribArray(aCol); gl.vertexAttribPointer(aCol, 2, gl.FLOAT, false, 16, 8);
  gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE);
  gpu = { prog, uRes: gl.getUniformLocation(prog, 'uRes'), uSize: gl.getUniformLocation(prog, 'uSize') };
}

world.system('Rendu', () => {
  const total = qDraw.count();
  if (buf.length < total * 4) buf = new Float32Array(total * 6);
  let o = 0;
  for (const a of qDraw) {
    const px = a.get(Pos).x, py = a.get(Pos).y, h = a.get(Hue).h;
    const glow = a.has(Glow) ? a.get(Glow).t : null;
    const life = a.has(Life) ? a.get(Life) : null;
    for (let r = 0; r < a.count; r++) {
      buf[o++] = px[r]; buf[o++] = py[r];
      if (life) { buf[o++] = h[r]; buf[o++] = 0.35 + 0.65 * (life.t[r] / life.max[r]); }
      else if (glow) { buf[o++] = h[r] - 0.12 * glow[r]; buf[o++] = glow[r]; }
      else { buf[o++] = h[r]; buf[o++] = 0; }
    }
  }
  gl.viewport(0, 0, canvas.width, canvas.height);
  gl.clearColor(0.024, 0.02, 0.06, 1);
  gl.clear(gl.COLOR_BUFFER_BIT);
  gl.uniform2f(gpu.uRes, W, H);
  gl.uniform1f(gpu.uSize, Math.max(1.5, 1.6 * dpr));
  gl.bufferData(gl.ARRAY_BUFFER, buf.subarray(0, o), gl.STREAM_DRAW);
  gl.drawArrays(gl.POINTS, 0, total);
});

// --- Interface ----------------------------------------------------------------------
const fmt = new Intl.NumberFormat('fr-FR');

function resize() {
  dpr = Math.min(window.devicePixelRatio || 1, 2);
  W = canvas.clientWidth; H = canvas.clientHeight;
  canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr);
}

function toLocal(ev) {
  const b = canvas.getBoundingClientRect();
  return { x: ev.clientX - b.left, y: ev.clientY - b.top };
}

canvas.addEventListener('pointerdown', (ev) => {
  canvas.setPointerCapture(ev.pointerId);
  const p = toLocal(ev);
  pointers.set(ev.pointerId, p);
  lastTouch = time;
  burst(p.x, p.y, 600);
});
canvas.addEventListener('pointermove', (ev) => {
  if (!pointers.has(ev.pointerId)) return;
  pointers.set(ev.pointerId, toLocal(ev));
  lastTouch = time;
});
const up = (ev) => { pointers.delete(ev.pointerId); lastTouch = time; };
canvas.addEventListener('pointerup', up);
canvas.addEventListener('pointercancel', up);

for (const b of document.querySelectorAll('[data-mode]')) {
  b.addEventListener('click', () => {
    mode = b.dataset.mode;
    for (const o of document.querySelectorAll('[data-mode]')) o.setAttribute('aria-pressed', o === b);
  });
}

const slider = $('count');
const showTarget = () => { $('countOut').textContent = $('titleCount').textContent = fmt.format(target); };
slider.addEventListener('input', () => { target = +slider.value; showTarget(); });

$('fireworks').addEventListener('click', () => {
  for (let i = 0; i < 6; i++) burst(W * (0.15 + Math.random() * 0.7), H * (0.15 + Math.random() * 0.5), 2500);
});
$('pause').addEventListener('click', () => {
  paused = !paused;
  $('pause').textContent = paused ? 'Reprendre' : 'Pause';
});
$('panelToggle').addEventListener('click', () => {
  const hidden = document.body.classList.toggle('collapsed');
  $('panelToggle').textContent = hidden ? 'Afficher le panneau' : 'Masquer';
  $('panelToggle').setAttribute('aria-expanded', !hidden);
});

let fps = 60, hudTimer = 0;
function updateHud() {
  $('fps').textContent = Math.round(fps);
  $('alive').textContent = fmt.format(world.alive);
  $('archCount').textContent = world.archetypes.filter((a) => a.count > 0).length;
  const maxMs = Math.max(4, ...world.systems.map((s) => s.ms));
  $('systems').innerHTML = world.systems.map((s) =>
    `<li><span>${s.name}</span><i style="width:${(s.ms / maxMs * 100).toFixed(1)}%"></i><b>${s.ms.toFixed(2)} ms</b></li>`).join('');
  $('archs').innerHTML = world.archetypes.filter((a) => a.count > 0).sort((a, b) => b.count - a.count).map((a) =>
    `<li><span>${a.components.map((c) => c.name).join(' · ')}</span><b>${fmt.format(a.count)}</b></li>`).join('');
}

// --- Boucle -----------------------------------------------------------------------
if (!gl) {
  $('nogl').hidden = false;
} else {
  setupGL();
  resize();
  new ResizeObserver(resize).observe(canvas);
  if (matchMedia('(pointer: coarse)').matches) { target = 60000; slider.value = target; }
  showTarget();
  let last = performance.now();
  const frame = (now) => {
    const dt = Math.min((now - last) / 1000, 1 / 30);
    last = now;
    fps = fps * 0.95 + (1 / Math.max((now - (frame.prev ?? now - 16)) / 1000, 1e-3)) * 0.05;
    frame.prev = now;
    if (!paused) { time += dt; world.step(dt); }
    if ((hudTimer += 1 / 60) > 0.25) { hudTimer = 0; updateHud(); }
    requestAnimationFrame(frame);
  };
  requestAnimationFrame(frame);
}
}
