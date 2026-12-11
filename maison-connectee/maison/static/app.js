"use strict";
// Tableau de bord de la maison connectée — JavaScript sans dépendance.

const $ = (sel) => document.querySelector(sel);
const S = { devices: [], scenes: [], rules: [], drivers: [], tab: "devices", room: "" };
const ACTION_LABELS = { on: "Allumer", off: "Éteindre", toggle: "Inverser", brightness: "Luminosité (%)",
  color: "Couleur", wake: "Réveiller (WoL)", press: "Bouton", key: "Touche télé", app: "Lancer une appli" };
const TV_APPS = [["netflix", "Netflix"], ["youtube", "YouTube"], ["prime", "Prime Video"], ["disney", "Disney+"], ["spotify", "Spotify"]];
const openRemotes = new Set();
const DAYS = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"];
const SENSOR_LABELS = { temperature: ["🌡️", "°C"], humidity: ["💧", "%"], battery: ["🔋", "%"],
  power_w: ["⚡", " W"], power: ["⚡", " W"], energy: ["∑", " kWh"], illuminance_lux: ["☀️", " lx"],
  contact: ["🚪", ""], occupancy: ["🚶", ""], water_leak: ["🌊", ""], smoke: ["🔥", ""] };

// ---------- utilitaires ----------
function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (k === "class") node.className = v;
    else if (k in node && typeof v !== "string") node[k] = v;
    else node.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) if (c !== null && c !== undefined && c !== false)
    node.append(c instanceof Node ? c : document.createTextNode(String(c)));
  return node;
}

function toast(msg) {
  const t = $("#toast");
  t.textContent = msg; t.classList.add("show");
  clearTimeout(toast.timer); toast.timer = setTimeout(() => t.classList.remove("show"), 2800);
}

function token() {
  const fromUrl = new URLSearchParams(location.search).get("token");
  if (fromUrl) {
    localStorage.setItem("maison_token", fromUrl);
    history.replaceState(null, "", location.pathname);
  }
  return localStorage.getItem("maison_token") || "";
}

const OFFLINE_MSG = "Le serveur ne répond pas. Sur iPad : garde a-Shell ouvert à l'écran " +
  "(écran partagé avec Safari) ; s'il s'est arrêté, retape « python3 ipad.py » dans a-Shell.";

async function api(method, path, body) {
  let res;
  try {
    res = await fetch("/api" + path, {
      method, headers: { "Content-Type": "application/json", Authorization: "Bearer " + token() },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (e) {
    throw new Error(OFFLINE_MSG);  // « Load failed » / « Failed to fetch » : serveur injoignable
  }
  if (res.status === 401) {
    showLogin();
    throw new Error("connexion nécessaire");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || "erreur " + res.status);
  return data;
}

async function safe(fn) {
  try { return await fn(); } catch (e) { toast("⚠️ " + e.message); }
}

// ---------- connexion (code à 6 chiffres) ----------
let loginWaiters = [];
function showLogin() {
  $("#login").classList.remove("hidden");
  setTimeout(() => $("#login-code").focus(), 50);
  return new Promise((resolve) => loginWaiters.push(resolve));
}

$("#login-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const code = $("#login-code").value.trim();
  if (!code) return;
  let res;
  try {
    res = await fetch("/api/login", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ code }) });
  } catch (e) { $("#login-error").textContent = OFFLINE_MSG; return; }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) { $("#login-error").textContent = data.error || "code incorrect"; $("#login-code").select(); return; }
  localStorage.setItem("maison_token", data.token);
  $("#login-code").value = ""; $("#login-error").textContent = "";
  $("#login").classList.add("hidden");
  loginWaiters.splice(0).forEach((r) => r());
  start();
});

function showPairingCode() {
  safe(async () => {
    const [{ code }, info] = await Promise.all([api("GET", "/pairing-code"), api("GET", "/info")]);
    const url = ["localhost", "127.0.0.1"].includes(location.hostname) ? info.lan_url : location.origin;
    openDialog("Connecter un appareil", el("div", {},
      el("p", {}, "Sur l'iPad, l'iPhone ou l'ordinateur à connecter (même Wi-Fi), ouvre :"),
      el("p", { style: "text-align:center;font-weight:700;font-size:1.2rem" }, url),
      el("p", {}, "puis saisis ce code :"),
      el("div", { class: "big-code" }, code),
      el("p", { class: "muted" }, "Le code change dès qu'il a servi. Astuce iPad : Partager → « Sur l'écran d'accueil » pour l'ouvrir comme une app, en plein écran.")));
  });
}

// ---------- horloge ----------
function tick() {
  const now = new Date();
  $("#clock").textContent = now.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
  $("#date").textContent = now.toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" });
}

// ---------- boîte de dialogue ----------
function openDialog(title, body, onOk, okLabel = "Enregistrer") {
  const dlg = $("#dialog");
  $("#dialog-title").textContent = title;
  $("#dialog-body").replaceChildren(body);
  $("#dialog-error").textContent = "";
  $("#dialog-ok").textContent = okLabel;
  $("#dialog-ok").classList.toggle("hidden", !onOk);
  $("#dialog-form").querySelector('button[value="cancel"]').textContent = onOk ? "Annuler" : "Fermer";
  $("#dialog-form").onsubmit = async (ev) => {
    if (ev.submitter && ev.submitter.value === "cancel") return;
    ev.preventDefault();
    try { await onOk(); dlg.close(); if (S.tab === "devices") renderDevices(); } catch (e) { $("#dialog-error").textContent = e.message; }
  };
  dlg.showModal();
}

function field(label, input) { return el("div", {}, el("label", {}, label), input); }

// ---------- appareils ----------
function driverOf(type) { return S.drivers.find((d) => d.type === type) || { fields: [], label: type }; }

async function loadDevices() {
  const [devices, scenes] = await Promise.all([api("GET", "/devices"), api("GET", "/scenes")]);
  S.devices = devices; S.scenes = scenes;
  renderDevices();
}

async function runScene(s) {
  const res = await api("POST", `/scenes/${s.id}/run`);
  const ko = res.filter((r) => !r.ok);
  toast(ko.length ? `Scène lancée, ${ko.length} erreur(s) : ${ko[0].error}` : `« ${s.name} » lancée`);
  loadDevices();
}

async function groupCommand(action, room) {
  const res = await api("POST", "/group", { action, room: room || undefined });
  const ko = res.filter((r) => !r.ok).length;
  toast(`${res.length - ko} appareil(s) ${action === "off" ? "éteint(s)" : "allumé(s)"}` + (ko ? `, ${ko} injoignable(s)` : ""));
  loadDevices();
}

function renderDevices() {
  const active = document.activeElement;
  if (active && active.closest && active.closest("#device-list") && active.type === "range") return;
  if ($("#dialog").open) return;
  const rooms = [...new Set(S.devices.map((d) => d.room).filter(Boolean))].sort((a, b) => a.localeCompare(b, "fr"));
  if (S.room && !rooms.includes(S.room)) S.room = "";
  // Raccourcis de scènes
  $("#scene-bar").replaceChildren(...S.scenes.map((s) =>
    el("button", { type: "button", onclick: () => safe(() => runScene(s)) }, "▶ " + s.name)));
  // Filtre par pièce
  const chip = (label, value) => el("button", { type: "button", class: S.room === value ? "active" : "",
    onclick: () => { S.room = value; renderDevices(); } }, label);
  $("#room-chips").replaceChildren(...(rooms.length ? [chip("Toutes", ""), ...rooms.map((r) => chip(r, r))] : []));
  // Appareils groupés par pièce
  const groups = new Map();
  for (const d of S.devices) {
    const r = d.room || "Sans pièce";
    if (S.room && d.room !== S.room) continue;
    if (!groups.has(r)) groups.set(r, []);
    groups.get(r).push(d);
  }
  const rank = (r) => (r === "Réseau" ? 2 : r === "Sans pièce" ? 1 : 0);  // pièces, puis sans pièce, puis réseau
  const order = [...groups.keys()].sort((a, b) => rank(a) - rank(b) || a.localeCompare(b, "fr"));
  $("#device-list").replaceChildren(...order.map((r) => {
    const list = groups.get(r);
    const switches = list.filter((d) => (d.capabilities || []).includes("switch"));
    const anyOn = switches.some((d) => d.state && d.state.on);
    const room = r === "Sans pièce" ? null : r;
    return el("div", { class: "room" },
      el("div", { class: "room-head" },
        el("h3", {}, r, el("span", { class: "count" }, `${list.length}`)),
        switches.length && room ? el("button", { type: "button", class: "ghost small",
          onclick: () => safe(() => groupCommand(anyOn ? "off" : "on", room)) },
          anyOn ? "Tout éteindre" : "Tout allumer") : null),
      el("div", { class: "grid" }, ...list.map(deviceCard)));
  }));
  $("#no-devices").classList.toggle("hidden", S.devices.length > 0);
}

function deviceCard(d) {
  const st = d.state || {};
  const caps = d.capabilities || [];
  const run = (action, params) => safe(async () => {
    if (d.type === "samsung_tv" && !d.paired_hint) {
      d.paired_hint = true;
      toast("Si la télé demande d'autoriser « Maison », choisis Autoriser");
    }
    const state = await api("POST", `/devices/${d.id}/command`, { action, params });
    if (action === "wake") toast(`Paquet de réveil envoyé à ${d.name}`);
    if (action === "key") return;  // touche de télécommande : rien à redessiner
    d.state = { ...d.state, ...state };
    renderDevices();
  });
  const controls = [];
  if (caps.includes("switch")) {
    controls.push(el("div", { class: "row" }, el("span", {}, st.on ? "Allumé" : "Éteint"),
      el("input", { type: "checkbox", class: "switch", checked: !!st.on,
        onchange: (e) => run(e.target.checked ? "on" : "off") })));
  }
  if (caps.includes("brightness")) {
    controls.push(el("div", { class: "row" }, el("span", {}, "☀️"),
      el("input", { type: "range", min: 1, max: 100, value: st.brightness ?? 100,
        onchange: (e) => { e.target.blur(); run("brightness", { value: +e.target.value }); } })));
  }
  if (caps.includes("color")) {
    controls.push(el("div", { class: "row" }, el("span", {}, "🎨"),
      el("input", { type: "color", value: st.color || "#ffffff",
        onchange: (e) => run("color", { value: e.target.value }) })));
  }
  if (caps.includes("wake")) {
    controls.push(el("button", { type: "button", class: "ghost", onclick: () => run("wake") }, "⏻ Allumer à distance"));
  }
  if (caps.includes("apps")) {
    controls.push(el("div", { class: "apps" }, ...TV_APPS.map(([id, label]) =>
      el("button", { type: "button", class: "ghost small app-" + id, onclick: () => run("app", { id }) }, label))));
  }
  if (caps.includes("remote")) {
    const k = (name, label, cls = "") => el("button", { type: "button", class: "ghost " + cls,
      "aria-label": name, onclick: () => run("key", { name }) }, label);
    const pad = el("details", { class: "remote", open: openRemotes.has(d.id),
      ontoggle: (e) => e.target.open ? openRemotes.add(d.id) : openRemotes.delete(d.id) },
      el("summary", {}, "🎮 Télécommande"),
      el("div", { class: "remote-grid" },
        k("vol_up", "🔊 +"), k("up", "▲"), k("ch_up", "CH +"),
        k("left", "◀"), k("enter", "OK", "ok"), k("right", "▶"),
        k("vol_down", "🔉 −"), k("down", "▼"), k("ch_down", "CH −"),
        k("back", "↩ Retour"), k("home", "⌂ Accueil"), k("mute", "🔇"),
        k("source", "Source"), k("play", "▶︎ ❚❚"), k("guide", "Guide")));
    controls.push(pad);
  }
  if (caps.includes("buttons")) {
    controls.push(el("div", { class: "row" }, ...Object.keys(d.config.buttons || {}).map((name) =>
      el("button", { type: "button", class: "ghost small", onclick: () => run("press", { name }) }, name))));
  }
  const sensors = Object.entries(SENSOR_LABELS).filter(([k]) => st[k] !== undefined && st[k] !== null)
    .map(([k, [icon, unit]]) => el("span", {}, `${icon} ${typeof st[k] === "boolean" ? (st[k] ? "oui" : "non") : st[k] + unit}`));
  const dot = st.online === true ? "ok" : st.online === false ? "err" : "";
  const status = st.error ? st.error : st.online === true ? "En ligne" : st.online === false ? "Hors ligne" : "État inconnu";
  return el("div", { class: "card" + (st.on ? " on" : "") },
    el("div", { class: "head" },
      el("div", {}, el("div", { class: "name" }, d.name),
        el("div", { class: "meta" }, [d.room, driverOf(d.type).label].filter(Boolean).join(" · ")),
        el("div", { class: "meta" }, status)),
      el("div", { style: "display:flex;gap:6px" }, el("span", { class: "dot " + dot }),
        el("button", { type: "button", class: "ghost small", title: "Modifier", onclick: () => deviceForm(d) }, "⋯"))),
    sensors.length ? el("div", { class: "sensors", style: "margin-top:8px" }, sensors) : null,
    controls.length ? el("div", { class: "controls" }, controls) : null);
}

function deviceForm(device = null, preset = {}) {
  const isNew = !device;
  const d = device || { type: preset.type || "shelly", name: preset.name || "", room: "", config: preset.config || {} };
  const typeSel = el("select", { disabled: !isNew },
    ...S.drivers.map((dr) => el("option", { value: dr.type, selected: dr.type === d.type }, dr.label)));
  const name = el("input", { value: d.name, required: true, placeholder: "ex. Lampe du salon" });
  const room = el("input", { value: d.room || "", placeholder: "ex. Salon", list: "rooms" });
  const roomList = el("datalist", { id: "rooms" }, ...[...new Set(S.devices.map((x) => x.room).filter(Boolean))]
    .map((r) => el("option", { value: r })));
  const fieldsBox = el("div");
  const desc = el("p", { class: "muted" });
  let inputs = {};
  const drawFields = () => {
    const dr = driverOf(typeSel.value);
    desc.textContent = dr.description || "";
    inputs = {};
    fieldsBox.replaceChildren(...dr.fields.map((f) => {
      const v = d.config[f.name] ?? (isNew ? f.default ?? "" : "");
      const input = el("input", { value: v, type: f.secret ? "password" : "text", required: !!f.required,
        autocomplete: "off" });
      inputs[f.name] = input;
      return field(f.label + (f.required ? " *" : ""), input);
    }));
  };
  typeSel.onchange = drawFields;
  drawFields();
  const extra = isNew ? null : el("div", { style: "margin-top:14px;display:flex;gap:8px" },
    el("button", { type: "button", class: "danger", onclick: () => safe(async () => {
      if (!confirm(`Supprimer « ${d.name} » ?`)) return;
      await api("DELETE", `/devices/${d.id}`); $("#dialog").close(); loadDevices();
    }) }, "Supprimer"));
  openDialog(isNew ? "Ajouter un appareil" : "Modifier l'appareil",
    el("div", {}, field("Type", typeSel), desc, field("Nom *", name), field("Pièce", room), roomList, fieldsBox, extra),
    async () => {
      const config = { ...d.config };
      for (const [k, input] of Object.entries(inputs)) {
        const v = input.value.trim();
        config[k] = v !== "" && !isNaN(v) && !/^0\d/.test(v) && !k.includes("password") && !["mac", "host"].includes(k) ? Number(v) : v;
      }
      const body = { type: typeSel.value, name: name.value.trim(), room: room.value.trim(), config };
      if (isNew) await api("POST", "/devices", body); else await api("PUT", `/devices/${d.id}`, body);
      toast(isNew ? "Appareil ajouté" : "Appareil modifié");
      await api("POST", "/refresh").then((list) => { S.devices = list; renderDevices(); });
    });
}

// ---------- découverte ----------
async function startScan(addAll = false) {
  await safe(async () => {
    await api("POST", "/scan", { subnet: $("#subnet").value.trim() || undefined, add_all: addAll });
    $("#start-scan").disabled = $("#scan-add-all").disabled = true;
    $("#scan-status").textContent = "Scan en cours… (20 à 40 secondes, laisse l'app ouverte)";
    S.scanAddAll = addAll;
    pollScan();
  });
}

function reportAdded(res) {
  const n = res.added.length;
  toast(n ? `${n} appareil(s) ajouté(s) au tableau de bord` : "Aucun nouvel appareil à ajouter");
  if (res.skipped.length) setTimeout(() => toast(`${res.skipped.length} à configurer à la main (ex. ${res.skipped[0].reason})`), 3000);
}

async function pollScan() {
  const res = await safe(() => api("GET", "/scan"));
  if (!res) return;
  if (res.running) { setTimeout(pollScan, 1500); return; }
  $("#start-scan").disabled = $("#scan-add-all").disabled = false;
  if (S.scanAddAll && res.result && res.result.added) { S.scanAddAll = false; reportAdded(res.result.added); }
  if (res.error) { $("#scan-status").textContent = "Échec : " + res.error; return; }
  renderScan(res.result);
}

function renderScan(result) {
  if (!result) { $("#scan-status").textContent = "Lance un scan pour trouver les appareils de ton réseau."; return; }
  const list = result.devices;
  const pilotable = list.filter((x) => x.type).length;
  $("#scan-status").textContent = `${list.length} appareil(s) sur ${result.subnet}, dont ${pilotable} pilotable(s) directement — ` +
    new Date(result.time * 1000).toLocaleTimeString("fr-FR");
  const sorted = [...list].sort((a, b) => (!!b.type - !!a.type));
  const missing = list.filter((x) => !x.known_device && !x.this_machine && !x.needs_pairing).length;
  const addAll = missing ? el("button", { type: "button", style: "align-self:flex-start",
    onclick: () => safe(async () => { reportAdded(await api("POST", "/scan/add-all")); pollScan(); }) },
    `+ Tout ajouter au tableau de bord (${missing})`) : null;
  $("#scan-list").replaceChildren(...(addAll ? [addAll] : []), ...sorted.map((x) => {
    const title = x.name || x.hostname || x.hints[0] || "Appareil inconnu";
    const buttons = [];
    if (x.known_device) buttons.push(el("span", { class: "tag" }, "✓ déjà ajouté"));
    else if (x.needs_pairing) buttons.push(el("button", { type: "button", onclick: () => pairHue(x.ip) }, "Appairer le pont Hue"));
    else if (x.type) buttons.push(el("button", { type: "button",
      onclick: () => deviceForm(null, { type: x.type, name: x.name, config: x.config }) }, "Ajouter"));
    if (!x.known_device && !x.type && x.mac && !x.this_machine) buttons.push(el("button", { type: "button", class: "ghost small",
      onclick: () => deviceForm(null, { type: "wol", name: title, config: { host: x.ip, mac: x.mac } }) }, "Ajouter (allumage réseau)"));
    if (!x.known_device && !x.type && !x.this_machine) buttons.push(el("button", { type: "button", class: "ghost small",
      onclick: () => deviceForm(null, { type: "http", name: title, config: { on_url: `http://${x.ip}/` } }) }, "Ajouter (HTTP)"));
    return el("div", { class: "item" },
      el("div", { class: "info" },
        el("div", {}, el("b", {}, title), x.this_machine ? " (ce serveur)" : ""),
        el("div", { class: "muted", style: "font-size:.85rem" }, [x.ip, x.mac, x.hostname && x.hostname !== title ? x.hostname : ""].filter(Boolean).join(" · ")),
        el("div", {}, x.type ? el("span", { class: "tag hot" }, driverOf(x.type).label) : null,
          ...x.hints.map((h) => el("span", { class: "tag" }, h)),
          x.open_ports.length ? el("span", { class: "tag" }, "ports " + x.open_ports.join(", ")) : null)),
      el("div", { style: "display:flex;gap:6px;flex-wrap:wrap" }, buttons));
  }));
}

function connectTuya() {
  const region = el("select", {}, ...[["eu", "Europe centrale (France : choix habituel)"], ["weu", "Europe de l'Ouest"],
    ["us", "Amérique"], ["cn", "Chine"], ["in", "Inde"]].map(([v, l]) => el("option", { value: v }, l)));
  const id = el("input", { autocomplete: "off", placeholder: "ex. 7x4y…" });
  const secret = el("input", { type: "password", autocomplete: "off" });
  const steps = el("ol", { class: "help" },
    el("li", {}, "Sur ", el("b", {}, "platform.tuya.com"), " (Safari), crée un compte développeur gratuit."),
    el("li", {}, "Cloud → Development → ", el("b", {}, "Create Cloud Project"), " : secteur « Smart Home », centre de données ",
      el("b", {}, "Central Europe"), "."),
    el("li", {}, "Copie l'", el("b", {}, "Access ID"), " et l'", el("b", {}, "Access Secret"), " (onglet Overview)."),
    el("li", {}, "Onglet Devices → ", el("b", {}, "Link App Account"), " → un QR code s'affiche : scanne-le avec l'app Smart Life ",
      "(Moi → icône de scan en haut). L'iPad ne pouvant pas filmer son propre écran : fais une capture d'écran du QR code ",
      "et cherche, dans l'écran de scan de Smart Life, une icône « photo / album » ; sinon, utilise un téléphone emprunté ",
      "en t'y connectant avec ", el("b", {}, "ton"), " compte Smart Life (déconnecte-toi ensuite)."),
    el("li", {}, "Reviens ici, colle les deux codes et valide : tes ampoules apparaissent."));
  openDialog("Connecter Smart Life / Tuya",
    el("div", {}, el("p", { class: "muted" }, "Les ampoules Smart Life chiffrent leurs échanges avec une clé que seul le cloud Tuya connaît : la maison passe donc par l'API officielle de Tuya (gratuite)."),
      steps, field("Centre de données", region), field("Access ID", id), field("Access Secret", secret)),
    async () => {
      if (!id.value.trim() || !secret.value.trim()) {
        throw new Error("Colle d'abord l'Access ID et l'Access Secret de ton projet Tuya (étapes 1 à 3 ci-dessus).");
      }
      const res = await api("POST", "/tuya/import", { region: region.value, access_id: id.value.trim(), access_secret: secret.value.trim() });
      toast(`${res.found} appareil(s) Smart Life trouvé(s), ${res.added.length} ajouté(s)`);
      showTab("devices");
    }, "Importer mes appareils");
}

function pairHue(host) {
  openDialog("Appairer le pont Philips Hue",
    el("p", {}, "1. Appuie sur le gros bouton rond au centre du pont Hue.", el("br"), "2. Dans les 30 secondes, clique sur « Appairer »."),
    async () => {
      const res = await api("POST", "/hue/pair", { host });
      toast(`${res.added.length} ampoule(s) Hue ajoutée(s)`);
      await loadDevices();
      pollScan();
    }, "Appairer");
}

// ---------- scènes ----------
async function loadScenes() {
  S.scenes = await api("GET", "/scenes");
  const devName = (id) => (S.devices.find((d) => d.id === id) || { name: "?" }).name;
  $("#scene-list").replaceChildren(...(S.scenes.length ? S.scenes.map((s) => el("div", { class: "card" },
    el("div", { class: "head" }, el("div", { class: "name" }, s.name),
      el("button", { type: "button", class: "ghost small", onclick: () => sceneForm(s) }, "⋯")),
    el("div", { class: "meta" }, s.actions.map((a) => `${devName(a.device_id)} : ${ACTION_LABELS[a.action] || a.action}` +
      (a.params && a.params.value !== undefined ? ` ${a.params.value}` : "")).join(" · ") || "aucune action"),
    el("div", { class: "controls" }, el("button", { type: "button", onclick: () => safe(async () => {
      const res = await api("POST", `/scenes/${s.id}/run`);
      const ko = res.filter((r) => !r.ok);
      toast(ko.length ? `Scène lancée, ${ko.length} erreur(s) : ${ko[0].error}` : `« ${s.name} » lancée`);
      loadDevices();
    }) }, "▶ Lancer")))) : [el("p", { class: "empty" }, "Aucune scène.")]));
}

function stepRow(step = {}) {
  const dev = el("select", {}, ...S.devices.map((d) => el("option", { value: d.id, selected: d.id === step.device_id }, d.name)));
  const action = el("select");
  const value = el("input", { placeholder: "valeur" });
  const drawActions = () => {
    const d = S.devices.find((x) => x.id === dev.value) || { capabilities: [] };
    const caps = d.capabilities;
    const acts = [];
    if (caps.includes("switch")) acts.push("on", "off", "toggle");
    if (caps.includes("brightness")) acts.push("brightness");
    if (caps.includes("color")) acts.push("color");
    if (caps.includes("wake")) acts.push("wake");
    if (caps.includes("buttons")) acts.push("press");
    if (caps.includes("apps")) acts.push("app");
    if (caps.includes("remote")) acts.push("key");
    action.replaceChildren(...acts.map((a) => el("option", { value: a, selected: a === step.action }, ACTION_LABELS[a])));
    drawValue();
  };
  const drawValue = () => {
    const a = action.value;
    value.type = a === "color" ? "color" : a === "brightness" ? "number" : "text";
    value.classList.toggle("hidden", !["brightness", "color", "press", "key", "app"].includes(a));
    value.placeholder = a === "app" ? "netflix, youtube, prime…" : a === "key" ? "vol_up, mute, home…" : "valeur";
    const p = step.params || {};
    value.value = p.value ?? p.name ?? p.id ?? (a === "color" ? "#ffffff" : a === "brightness" ? 50 : a === "app" ? "netflix" : "");
  };
  dev.onchange = drawActions; action.onchange = drawValue;
  drawActions();
  const row = el("div", { class: "step" }, dev, action, value,
    el("button", { type: "button", class: "ghost small", onclick: () => row.remove() }, "✕"));
  row.read = () => {
    const a = action.value;
    const params = a === "brightness" ? { value: +value.value } : a === "color" ? { value: value.value }
      : a === "press" || a === "key" ? { name: value.value.trim() } : a === "app" ? { id: value.value.trim().toLowerCase() } : undefined;
    return { device_id: dev.value, action: a, params };
  };
  return row;
}

function sceneForm(scene = null) {
  if (!S.devices.length) { toast("Ajoute d'abord des appareils"); return; }
  const isNew = !scene;
  const s = scene || { name: "", actions: [] };
  const name = el("input", { value: s.name, required: true, placeholder: "ex. Soirée film" });
  const steps = el("div", {}, ...(s.actions.length ? s.actions : [{}]).map(stepRow));
  const extra = isNew ? null : el("button", { type: "button", class: "danger", style: "margin-top:12px",
    onclick: () => safe(async () => { if (!confirm("Supprimer cette scène ?")) return;
      await api("DELETE", `/scenes/${s.id}`); $("#dialog").close(); loadScenes(); }) }, "Supprimer");
  openDialog(isNew ? "Nouvelle scène" : "Modifier la scène",
    el("div", {}, field("Nom *", name), el("label", {}, "Actions (dans l'ordre)"), steps,
      el("button", { type: "button", class: "ghost small", onclick: () => steps.append(stepRow()) }, "+ action"), el("br"), extra),
    async () => {
      const body = { name: name.value.trim(), actions: [...steps.children].map((r) => r.read()) };
      if (isNew) await api("POST", "/scenes", body); else await api("PUT", `/scenes/${s.id}`, body);
      loadScenes();
    });
}

// ---------- automatismes ----------
async function loadRules() {
  S.rules = await api("GET", "/rules");
  const devName = (id) => (S.devices.find((d) => d.id === id) || { name: "?" }).name;
  const sceneName = (id) => (S.scenes.find((s) => s.id === id) || { name: "?" }).name;
  $("#rule-list").replaceChildren(...(S.rules.length ? S.rules.map((r) => {
    const t = r.trigger;
    const when = t.type === "time"
      ? `à ${t.at}, ${t.days.length === 7 ? "tous les jours" : t.days.map((i) => DAYS[i]).join(" ")}`
      : `quand ${devName(t.device_id)} : ${t.key} ${t.op || "="} ${t.value}`;
    return el("div", { class: "item" },
      el("div", { class: "info" }, el("b", {}, r.name), el("div", { class: "muted" }, `${when} → ${sceneName(r.scene_id)}`)),
      el("input", { type: "checkbox", class: "switch", checked: r.enabled !== false, title: "Activer",
        onchange: (e) => safe(() => api("PUT", `/rules/${r.id}`, { enabled: e.target.checked })) }),
      el("button", { type: "button", class: "ghost small", onclick: () => ruleForm(r) }, "⋯"));
  }) : [el("p", { class: "empty" }, "Aucun automatisme.")]));
}

function ruleForm(rule = null) {
  if (!S.scenes.length) { toast("Crée d'abord une scène"); return; }
  const isNew = !rule;
  const r = rule || { name: "", enabled: true, trigger: { type: "time", at: "07:30", days: [0, 1, 2, 3, 4] }, scene_id: S.scenes[0].id };
  const t = r.trigger;
  const name = el("input", { value: r.name, required: true, placeholder: "ex. Réveil en douceur" });
  const type = el("select", {}, el("option", { value: "time", selected: t.type === "time" }, "À une heure précise"),
    el("option", { value: "state", selected: t.type === "state" }, "Quand un appareil change"));
  const at = el("input", { type: "time", value: t.at || "07:30" });
  const days = el("div", { class: "days" }, ...DAYS.map((label, i) => el("label", {},
    el("input", { type: "checkbox", value: i, checked: (t.days || [0, 1, 2, 3, 4, 5, 6]).includes(i) }), label)));
  const dev = el("select", {}, ...S.devices.map((d) => el("option", { value: d.id, selected: d.id === t.device_id }, d.name)));
  const key = el("input", { value: t.key || "on", placeholder: "on, temperature, contact, online…" });
  const op = el("select", {}, ...["=", "!=", ">", "<", ">=", "<="].map((o) => el("option", { selected: o === (t.op || "=") }, o)));
  const value = el("input", { value: t.value ?? "true", placeholder: "true, false, 25…" });
  const timeBox = el("div", {}, field("Heure", at), field("Jours", days));
  const stateBox = el("div", {}, field("Appareil", dev), field("Propriété surveillée", key),
    el("div", { style: "display:grid;grid-template-columns:90px 1fr;gap:8px" }, field("Condition", op), field("Valeur", value)));
  const sync = () => { timeBox.classList.toggle("hidden", type.value !== "time"); stateBox.classList.toggle("hidden", type.value !== "state"); };
  type.onchange = sync; sync();
  const scene = el("select", {}, ...S.scenes.map((s) => el("option", { value: s.id, selected: s.id === r.scene_id }, s.name)));
  const extra = isNew ? null : el("button", { type: "button", class: "danger", style: "margin-top:12px",
    onclick: () => safe(async () => { if (!confirm("Supprimer cet automatisme ?")) return;
      await api("DELETE", `/rules/${r.id}`); $("#dialog").close(); loadRules(); }) }, "Supprimer");
  openDialog(isNew ? "Nouvel automatisme" : "Modifier l'automatisme",
    el("div", {}, field("Nom *", name), field("Déclencheur", type), timeBox, stateBox, field("Scène à lancer", scene), extra),
    async () => {
      const parseVal = (v) => v === "true" ? true : v === "false" ? false : v !== "" && !isNaN(v) ? Number(v) : v;
      const trigger = type.value === "time"
        ? { type: "time", at: at.value, days: [...days.querySelectorAll("input:checked")].map((c) => +c.value) }
        : { type: "state", device_id: dev.value, key: key.value.trim() || "on", op: op.value, value: parseVal(value.value.trim()) };
      const body = { name: name.value.trim(), trigger, scene_id: scene.value, enabled: r.enabled !== false };
      if (isNew) await api("POST", "/rules", body); else await api("PUT", `/rules/${r.id}`, body);
      loadRules();
    });
}

// ---------- navigation ----------
function showTab(tab) {
  S.tab = tab;
  document.querySelectorAll("nav button").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
  document.querySelectorAll("main > section").forEach((s) => s.classList.toggle("hidden", s.id !== "tab-" + tab));
  if (tab === "devices") safe(loadDevices);
  if (tab === "scan") pollScan();
  if (tab === "scenes") safe(loadScenes);
  if (tab === "rules") safe(async () => { await loadScenes(); await loadRules(); });
}

document.querySelectorAll("nav button").forEach((b) => b.addEventListener("click", () => showTab(b.dataset.tab)));
$("#all-off").addEventListener("click", () => {
  if (confirm("Éteindre tous les appareils de la maison ?")) safe(() => groupCommand("off"));
});
$("#pair-device").addEventListener("click", showPairingCode);
$("#add-device").addEventListener("click", () => deviceForm());
$("#start-scan").addEventListener("click", () => startScan(false));
$("#scan-add-all").addEventListener("click", () => startScan(true));
$("#connect-tuya").addEventListener("click", connectTuya);
$("#add-scene").addEventListener("click", () => sceneForm());
$("#add-rule").addEventListener("click", () => ruleForm());
$("#refresh").addEventListener("click", () => safe(async () => {
  S.devices = await api("POST", "/refresh"); renderDevices(); toast("États actualisés");
}));

let started = false;
async function start() {
  try { S.drivers = await api("GET", "/drivers"); } catch (e) { return; }  // l'écran de connexion s'affiche
  showTab(S.tab);
  if (started) return;
  started = true;
  setInterval(() => { if (S.tab === "devices" && !$("#dialog").open && document.visibilityState === "visible") safe(loadDevices); }, 5000);
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible" && S.tab === "devices") safe(loadDevices); });
}

tick(); setInterval(tick, 10000);
token();
start();
