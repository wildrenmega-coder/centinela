{
"use strict";
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const RM = matchMedia("(prefers-reduced-motion: reduce)").matches;
const MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
const MESL = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"];
const loc = t => new Date((t - 5 * 3600) * 1000);
const hhmm = t => { const d = loc(t), h = d.getUTCHours(), m = d.getUTCMinutes(); return `${(h % 12) || 12}:${String(m).padStart(2, "0")} ${h < 12 ? "a. m." : "p. m."}`; };
const fecha = t => { const d = loc(t); return `${d.getUTCDate()} ${MESES[d.getUTCMonth()]}`; };
const pct = (x, d = 0) => (x * 100).toFixed(d).replace(".", ",") + " %";
const nf = n => Number(n).toLocaleString("es-CO");
const km = (a, b, c, d) => Math.hypot((a - c) * 111.2, (b - d) * 111.2 * Math.cos(c * Math.PI / 180));
const L_ = window.L;

const D = {};
const getJ = u => fetch(u).then(r => { if (!r.ok) throw new Error(u + " " + r.status); return r.json(); });
const getBlobURL = u => fetch(u).then(r => r.blob()).then(b => URL.createObjectURL(b));
const ready = Promise.all(["base_co", "ciudades", "subs", "resumen", "metricas", "eventos"].map(n => getJ(`data/${n}.json`)))
  .then(([b, c, s, r, m, e]) => { Object.assign(D, { base: b, cities: c, subs: s, res: r, met: m, evs: e }); D.byId = Object.fromEntries(s.map(x => [x.id, x])); });
const lazy = {}; const once = (k, f) => lazy[k] || (lazy[k] = f());

function nivel(p) {
  if (p >= D.met.umbral_rojo) return { k: "rojo", t: "Rojo", c: "#f76b6b" };
  if (p >= D.met.umbral_amarillo) return { k: "amarillo", t: "Amarillo", c: "#f5a524" };
  return { k: "verde", t: "Verde", c: "#3ecf8e" };
}

// ---------------- mapas (Leaflet, capas vectoriales propias) ----------------
const STY = {
  dia: { bg: "#aadaff", co: "#f2f0eb", otro: "#e4e2dd", borde: "#8f8fa0", dep: "#bdb8c9", agua: "#aadaff", rio: "#9ccff7", v1: "#f9d26e", v1c: "#e2b44c", v2: "#ffffff", v2c: "#d4d2cc", lbl: "#3c4043", st: "#16a05a", stc: "#ffffff" },
  noche: { bg: "#17263c", co: "#242f3e", otro: "#1c2533", borde: "#5a7088", dep: "#3a4a60", agua: "#17263c", rio: "#1d3350", v1: "#746855", v1c: "#2b2a25", v2: "#38414e", v2c: "#212a37", lbl: "#d59563", st: "#3ecf8e", stc: "#0f1720" }
};
function makeMap(el, opts = {}) {
  const map = L_.map(el, { zoomControl: false, attributionControl: false, preferCanvas: true, minZoom: 4, maxZoom: 12, zoomSnap: .25, worldCopyJump: false, ...opts.map });
  map.setView(opts.center || [4.6, -73.6], opts.zoom || 5.5);
  const st = { style: opts.style || "dia" };
  map.createPane("wx").style.zIndex = 450; map.getPane("wx").style.pointerEvents = "none";
  map.createPane("st").style.zIndex = 520;
  map.createPane("lbl").style.zIndex = 620; map.getPane("lbl").style.pointerEvents = "none";
  const R = L_.canvas({ padding: .3 }), RS = L_.canvas({ padding: .3, pane: "st" });
  const S = () => STY[st.style];
  const g = { pais: [], depto: [], mar: [], agua: [], rio: [], via1: [], via2: [] };
  for (const f of D.base.features) (g[f.properties.k] || []).push(f);
  const fc = a => ({ type: "FeatureCollection", features: a });
  const layers = {
    pais: L_.geoJSON(fc(g.pais), { renderer: R, interactive: false, style: f => ({ fillColor: f.properties.co ? S().co : S().otro, fillOpacity: 1, color: S().borde, weight: f.properties.co ? 1.4 : .8 }) }),
    agua: L_.geoJSON(fc([...g.mar, ...g.agua]), { renderer: R, interactive: false, style: () => ({ fillColor: S().agua, fillOpacity: 1, stroke: false }) }),
    depto: L_.geoJSON(fc(g.depto), { renderer: R, interactive: false, style: () => ({ fill: false, color: S().dep, weight: .8, dashArray: "4 3" }) }),
    rio: L_.geoJSON(fc(g.rio), { renderer: R, interactive: false, style: () => ({ color: S().rio, weight: 1.3 }) }),
    v2c: L_.geoJSON(fc(g.via2), { renderer: R, interactive: false, style: () => ({ color: S().v2c, weight: 2.6 }) }),
    v2: L_.geoJSON(fc(g.via2), { renderer: R, interactive: false, style: () => ({ color: S().v2, weight: 1.5 }) }),
    v1c: L_.geoJSON(fc(g.via1), { renderer: R, interactive: false, style: () => ({ color: S().v1c, weight: 3.6 }) }),
    v1: L_.geoJSON(fc(g.via1), { renderer: R, interactive: false, style: () => ({ color: S().v1, weight: 2.2 }) })
  };
  for (const k of ["pais", "agua", "depto", "rio", "v2c", "v2", "v1c", "v1"]) layers[k].addTo(map);
  const labels = L_.layerGroup().addTo(map);
  const drawLabels = () => {
    labels.clearLayers(); const z = map.getZoom(), b = map.getBounds().pad(.1);
    for (const c of D.cities) {
      if (!c.co) continue; const big = (c.pop || 0) > 900000, mid = (c.pop || 0) > 250000;
      if (!(big || (mid && z >= 6) || z >= 7.25) || !b.contains([c.lat, c.lon])) continue;
      const size = big ? 14 : mid ? 12.5 : 12;
      labels.addLayer(L_.marker([c.lat, c.lon], { pane: "lbl", interactive: false, keyboard: false, icon: L_.divIcon({ className: "", iconSize: [0, 0], html: `<span class="lbl" style="position:absolute;color:${S().lbl};font-size:${size}px">${esc(c.name)}</span>` }) }));
    }
  };
  map.on("zoomend moveend", drawLabels); drawLabels();
  const setStyle = s => { st.style = s; el.classList.toggle("night", s === "noche"); el.parentElement.classList.toggle("dia", s === "dia"); el.style.background = S().bg; for (const l of Object.values(layers)) l.setStyle(l.options.style); drawLabels(); map.fire("stylechange"); };
  const showVias = on => { for (const k of ["v2c", "v2", "v1c", "v1"]) on ? layers[k].addTo(map) : layers[k].remove(); };
  setStyle(st.style);
  return { map, R, RS, setStyle, showVias, st, S };
}
// capa de lienzo para nubes infrarrojas y rayos
const WxLayer = L_ ? L_.Layer.extend({
  initialize(o) { this.o = o || {}; this.state = {}; },
  onAdd(map) { this._map = map; this.c = L_.DomUtil.create("canvas"); this.c.style.position = "absolute"; map.getPane("wx").appendChild(this.c); map.on("moveend zoomend resize viewreset", this.reset, this); map.on("zoomstart", this.hide, this); this.reset(); },
  onRemove(map) { this.c.remove(); map.off("moveend zoomend resize viewreset", this.reset, this); map.off("zoomstart", this.hide, this); },
  hide() { this.c.style.opacity = 0; },
  reset() { const m = this._map, s = m.getSize(), d = Math.min(devicePixelRatio || 1, 2); L_.DomUtil.setPosition(this.c, m.containerPointToLayerPoint([0, 0])); this.c.width = s.x * d; this.c.height = s.y * d; this.c.style.width = s.x + "px"; this.c.style.height = s.y + "px"; this.dpr = d; this.c.style.opacity = 1; this.draw(); },
  set(st) { this.state = st; this.draw(); },
  draw() {
    const m = this._map; if (!m || !this.c) return; const c = this.c.getContext("2d"), S = this.state; c.setTransform(this.dpr, 0, 0, this.dpr, 0, 0); c.clearRect(0, 0, this.c.width, this.c.height);
    if (S.frame && S.ir) { const a = m.latLngToContainerPoint([S.ir.lat1, S.ir.lon0]), b = m.latLngToContainerPoint([S.ir.lat0, S.ir.lon1]); c.globalAlpha = .9; c.imageSmoothingEnabled = true; c.drawImage(S.frame, a.x, a.y, b.x - a.x, b.y - a.y); c.globalAlpha = 1; }
    if (S.flashes) for (const f of S.flashes) {
      const span = S.span || 1800, age = S.now - f[0]; if (age < 0 || age > span) continue; const p = m.latLngToContainerPoint([f[1], f[2]]);
      const a = 1 - age / span, r = age < 180 ? 4.5 : 2.6;
      if (age < 180) { c.fillStyle = "rgba(255,240,140,.35)"; c.beginPath(); c.arc(p.x, p.y, 7, 0, 7); c.fill(); }
      c.fillStyle = `rgba(255,214,0,${.3 + .7 * a})`; c.beginPath(); c.arc(p.x, p.y, r, 0, 7); c.fill();
    }
  }
}) : null;

// ---------------- infrarrojo ----------------
const LUT = (() => { const L = new Uint8ClampedArray(1024); const st = [[290, [120, 140, 155, 0]], [265, [130, 150, 165, 110]], [240, [214, 225, 233, 200]], [225, [120, 210, 255, 220]], [210, [155, 122, 255, 230]], [196, [255, 128, 205, 238]], [185, [255, 236, 246, 245]]];
  for (let v = 0; v < 256; v++) { const bt = 180 + v * .55; let c = [0, 0, 0, 0]; if (v === 255 || bt >= 290) c = [0, 0, 0, 0]; else if (bt <= 185) c = st[6][1]; else for (let i = 0; i < st.length - 1; i++) { const [a, ca] = st[i], [b, cb] = st[i + 1]; if (bt <= a && bt >= b) { const f = (a - bt) / (a - b); c = ca.map((x, j) => x + (cb[j] - x) * f); break; } } L.set(c, v * 4); } return L; })();
async function loadIR(ir) {
  if (!ir || !ir.n) return [];
  const blob = await fetch(ir.src).then(r => { if (!r.ok) throw 0; return r.blob(); }).catch(() => fetch(ir.src.split("?")[0]).then(r => r.blob()));
  const bmp = await createImageBitmap(blob);
  const cv = document.createElement("canvas"); cv.width = bmp.width; cv.height = bmp.height; const cx = cv.getContext("2d", { willReadFrequently: true }); cx.drawImage(bmp, 0, 0);
  const all = cx.getImageData(0, 0, cv.width, cv.height).data, out = [];
  for (let f = 0; f < ir.n; f++) { const c = document.createElement("canvas"); c.width = ir.w; c.height = ir.h; const x = c.getContext("2d"), im = x.createImageData(ir.w, ir.h);
    for (let i = 0; i < ir.w * ir.h; i++) { const v = all[(f * ir.w * ir.h + i) * 4]; im.data.set(LUT.subarray(v * 4, v * 4 + 4), i * 4); const px = i % ir.w, py = (i / ir.w) | 0, e = Math.min(px, py, ir.w - 1 - px, ir.h - 1 - py); if (e < 12) im.data[i * 4 + 3] *= e / 12; }
    x.putImageData(im, 0, 0); out.push(c); }
  return out;
}
const evCache = {};
const loadEvent = id => evCache[id] || (evCache[id] = getJ(`data/ev_${id}.json`).then(async ev => { ev.frames = await loadIR(ev.ir); return ev; }));
function win(ev, t, span = 1800) { const R = ev.rayos, lb = x => { let lo = 0, hi = R.length; while (lo < hi) { const m = (lo + hi) >> 1; if (R[m][0] < x) lo = m + 1; else hi = m; } return lo; }; return R.slice(lb(t - span), lb(t + 1e-6)); }

// ---------------- gráficos ----------------
function chartOn(svg, draw) { svg._d = draw; if (!svg._ro) { svg._ro = new ResizeObserver(() => svg._d && svg._d()); svg._ro.observe(svg); } draw(); }
function riskChart(svg, ev, id, o = {}) {
  chartOn(svg, () => {
    const W = svg.clientWidth, H = svg.clientHeight; if (!W || !H) return;
    const r = ev.riesgo[id], ob = ev.obs[id], n = r.length, i0 = o.i0 ?? 0, i1 = o.i1 ?? n - 1, L = 40, Rr = 30, T = 12, B = 26, h = H - T - B;
    const x = i => L + (i - i0) / Math.max(1, i1 - i0) * (W - L - Rr), y = p => T + h * (1 - p), om = Math.max(1, ...ob.slice(i0, i1 + 1));
    let s = ""; for (const p of [0, .5, 1]) s += `<line x1="${L}" x2="${W - Rr}" y1="${y(p)}" y2="${y(p)}" stroke="#2e2e2e"/><text x="${L - 6}" y="${y(p) + 4}" text-anchor="end" font-size="11.5" fill="#7a7a7a">${p * 100}%</text>`;
    s += `<line x1="${L}" x2="${W - Rr}" y1="${y(D.met.umbral_rojo)}" y2="${y(D.met.umbral_rojo)}" stroke="rgba(255,255,255,.3)" stroke-dasharray="4 4"/>`;
    for (let i = i0; i <= i1; i++) if (ob[i] > 0) { const bh = 5 + 28 * Math.sqrt(ob[i] / om); s += `<rect x="${x(i) - 1.5}" y="${T + h - bh}" width="3" height="${bh}" fill="#fff" opacity=".8"/>`; }
    let p = ""; for (let i = i0; i <= i1; i++) p += (i === i0 ? "M" : "L") + x(i).toFixed(1) + "," + y(r[i]).toFixed(1);
    s += `<path d="${p}L${x(i1)},${y(0)}L${x(i0)},${y(0)}Z" fill="rgba(62,207,142,.14)"/><path d="${p}" fill="none" stroke="#3ecf8e" stroke-width="2"/>`;
    const step = W < 520 ? 6 : 3;
    for (let i = i0; i <= i1; i++) { const d = loc(ev.t0 + i * ev.step); if (d.getUTCMinutes() === 0 && d.getUTCHours() % step === 0) { const hh = d.getUTCHours(); s += `<text x="${x(i)}" y="${H - 6}" text-anchor="middle" font-size="11.5" fill="#7a7a7a">${(hh % 12) || 12} ${hh < 12 ? "a. m." : "p. m."}</text>`; } }
    for (const m of ev.marcas || []) if (m.st === id) { const i = (m.t - ev.t0) / ev.step; if (i >= i0 && i <= i1) { const xi = x(i), end = xi > W - 150; s += `<line x1="${xi}" x2="${xi}" y1="${T}" y2="${T + h}" stroke="#f76b6b" stroke-width="2"/><text x="${xi + (end ? -6 : 6)}" y="${T + 13}" text-anchor="${end ? "end" : "start"}" font-size="12" font-weight="600" fill="#ff9a9a">${esc(m.txt)}</text>`; } }
    if (o.cursor != null) s += `<line x1="${x(o.cursor)}" x2="${x(o.cursor)}" y1="${T}" y2="${T + h}" stroke="rgba(255,255,255,.55)"/>`;
    svg.innerHTML = s;
  });
}
function barsChart(svg, vals, labels, opts = {}) {
  chartOn(svg, () => {
    const W = svg.clientWidth, H = svg.clientHeight; if (!W || !H) return;
    const mx = Math.max(1, ...vals), L = opts.L ?? 48, T = 10, B = 24, h = H - T - B, n = vals.length, bw = (W - L - 6) / n;
    let s = `<text x="${L - 6}" y="${T + 10}" text-anchor="end" font-size="11.5" fill="#7a7a7a">${nf(mx)}</text><text x="${L - 6}" y="${T + h}" text-anchor="end" font-size="11.5" fill="#7a7a7a">0</text><line x1="${L}" x2="${W - 6}" y1="${T + h + .5}" y2="${T + h + .5}" stroke="#2e2e2e"/>`;
    vals.forEach((v, i) => { if (v) { const bh = Math.max(1.5, h * v / mx); s += `<rect x="${(L + i * bw + .5).toFixed(1)}" y="${(T + h - bh).toFixed(1)}" width="${Math.max(1, bw - 1.2).toFixed(1)}" height="${bh.toFixed(1)}" rx="1" fill="${opts.color || "#3ecf8e"}"><title>${esc(labels[i])}: ${nf(v)}</title></rect>`; } });
    labels.forEach((d, i) => { if (d.endsWith("-01")) s += `<text x="${L + i * bw}" y="${H - 6}" font-size="11.5" fill="#7a7a7a">${MESL[+d.slice(5, 7) - 1]}</text>`; });
    svg.innerHTML = s;
  });
}
const blist = (el, rows, fmt = v => nf(v), color) => { const mx = Math.max(1e-9, ...rows.map(r => r[1])); el.innerHTML = rows.map(([k, v]) => `<div class="row"><span>${esc(k)}</span><div class="tr"><div class="fl" style="width:${Math.max(.5, 100 * Math.max(0, v) / mx).toFixed(1)}%${color ? ";background:" + color : ""}"></div></div><span class="num" style="text-align:right">${esc(fmt(v))}</span></div>`).join(""); };

// ---------------- INICIO ----------------
async function initInicio() {
  await ready; const M = D.met.modelos.centinela, r20 = D.met.modelos.regla_20km;
  $("#s1").textContent = pct(M.pod); $("#s2").textContent = pct(M.inicio_amarillo.pct); $("#s3").textContent = pct(M.far); $("#s4").textContent = nf(D.res.total_rayos);
  $("#s2t").textContent = `de las tormentas que llegaron a una subestación tras una hora sin rayos tuvieron alerta amarilla antes del primer rayo, ${M.inicio_amarillo.mediana_min} minutos antes en la mediana.`;
  $("#s3t").textContent = `de las alertas rojas fueron falsas alarmas, frente a ${pct(r20.far)} de la regla tradicional de 20 km.`;
  $("#lPer").textContent = `Partimos los 99 días en 6 bloques; cada bloque lo predijo un modelo entrenado solo con los otros. ${nf(D.met.filas.total)} momentos de ${nf(D.res.n_subs)} subestaciones.`;
  $("#bIA").textContent = `Entrenada con ${nf(D.res.total_rayos)} rayos de 99 días y probada con días que nunca vio.`;
  const ev = await loadEvent("nov23"); const b = ev.riesgo[ev.foco];
  riskChart($("#caseChart"), ev, ev.foco, { i0: ev.hero.i0s, i1: ev.hero.i1s });
  const iR = b.findIndex(p => p >= D.met.umbral_rojo);
  if (iR >= 0) { const tR = ev.t0 + iR * ev.step, mk = (ev.marcas[0] || {}).t; $("#caseTxt").textContent = `El satélite vio los primeros rayos a unos 7 km de Belén entre las 3:22 y las 3:25 p. m. Centinela habría puesto a Belén en alerta roja a las ${hhmm(tR)}${mk ? `, ${Math.round((mk - tR) / 60)} minutos antes de la falla` : ""}. No avisó antes del primer rayo: la tormenta se formó casi encima de la ciudad.`; }
  const M1 = makeMap($("#heroMap"), { zoom: innerWidth < 700 ? 4.6 : 5.6, center: [5.2, -73.6], map: { scrollWheelZoom: false, dragging: !L_.Browser.mobile } });
  addDensity(M1.map, .8); subsLayer(M1, () => {}, 2.6);
  $("#hfT").textContent = `${nf(D.res.total_rayos)} rayos y ${nf(D.res.n_subs)} subestaciones`;
  $("#hfS").textContent = "Mientras más rojo, más rayos cayeron entre el 1 de septiembre y el 8 de diciembre de 2026.";
  const M2 = makeMap($("#bentoMap"), { zoom: 4.4, center: [5, -74], map: { dragging: false, scrollWheelZoom: false, doubleClickZoom: false, boxZoom: false, keyboard: false, touchZoom: false }, style: "noche" }); addDensity(M2.map, .85);
}
async function addDensity(map, op) { const u = await once("dens", () => getBlobURL(D.res.dens.src)); const b = D.res.dens.bounds; return L_.imageOverlay(u, b, { opacity: op, pane: "wx", interactive: false }).addTo(map); }
function subsLayer(M, onClick, rad = 0) {
  const g = L_.layerGroup().addTo(M.map), mk = {};
  const paint = () => { const S = M.S(); for (const s of D.subs) { const m = mk[s.id]; if (!m) continue; m.setStyle({ fillColor: (M.col ? M.col(s) : s._c) || S.st, color: S.stc }); if (M.rad) m.setRadius(M.rad(s)); } };
  for (const s of D.subs) { const m = L_.circleMarker([s.lat, s.lon], { renderer: M.RS, pane: "st", radius: rad || (s.kvmax >= 500 ? 6 : s.kvmax >= 220 ? 5 : 4), weight: 1.6, fillOpacity: 1, fillColor: M.S().st, color: M.S().stc, bubblingMouseEvents: false });
    m.bindTooltip(`${esc(s.name)} · ${esc(s.kv)}`, { direction: "top", offset: [0, -6] }); m.on("click", () => onClick(s)); g.addLayer(m); mk[s.id] = m; }
  M.map.on("stylechange", paint); return { g, mk, paint };
}

// ---------------- EN VIVO ----------------
// Cuando el repositorio esté en GitHub Pages, aquí va su dirección para enlazar la versión que se actualiza sola.
const LIVE_URL = "https://wildrenmega-coder.github.io/centinela/";
const V = { a: null, hist: [], logs: [], ver: {}, retr: [], frames: [], ir: null, sel: null };
// Los datos en vivo salen de la rama "estado" del repositorio, que GitHub Actions actualiza cada 10 minutos.
const LIVE_RAW = "https://raw.githubusercontent.com/wildrenmega-coder/centinela/estado/vivo/";
const okJ = (r, n) => { if (!r.ok) throw new Error(n + " " + r.status); return r.json(); };
const getJv = n => fetch(`${LIVE_RAW}${n}.json`, { cache: "no-store" }).then(r => okJ(r, n))
  .then(j => { if (n === "ahora" && j && j.ir) j.ir.src = `${LIVE_RAW}nubes.png?v=${j.ir.scan}`; return j; })
  .catch(() => fetch(`data/vivo/${n}.json?v=${Date.now()}`, { cache: "no-store" }).then(r => okJ(r, n)))
  .catch(() => getJ(`data/vivo/${n}.json`));
async function loadLive() {
  const a = await getJv("ahora"); if (V.a && a.generado === V.a.generado) return false;
  const [h, l, v, r] = await Promise.all(["historial", "alertas", "verificacion", "reentrenos"].map(n => getJv(n).catch(() => null)));
  if (a.ir && (!V.ir || V.ir.scan !== a.ir.scan)) { try { V.frames = await loadIR(a.ir); V.ir = a.ir; } catch { V.frames = []; } }
  Object.assign(V, { a, hist: h || [], logs: l || [], ver: v || {}, retr: r || [] }); return true;
}
let liveP = null; const live = () => liveP || (liveP = loadLive().catch(e => { liveP = null; throw e; }));
const liveSub = i => { const x = V.a.subs[i]; return { p: x[0] / 1000, lvl: x[1], n: x[2], d: x[3] }; };
const LV = [{ t: "Normal", c: "#3ecf8e" }, { t: "Amarillo", c: "#f5a524" }, { t: "Rojo", c: "#f76b6b" }];
const ago = s => s < 90 ? "hace un momento" : s < 3600 ? `hace ${Math.round(s / 60)} min` : s < 86400 ? `hace ${Math.round(s / 3600)} h` : `hace ${Math.round(s / 86400)} días`;
const fresh = () => V.a && Date.now() / 1000 - V.a.generado < 25 * 60;
const cnt = () => { let r = 0, y = 0; for (const x of V.a.subs) { if (x[1] === 2) r++; else if (x[1] === 1) y++; } return [r, y]; };
function paintLiveBits() {
  if (!V.a) return; const [r, y] = cnt(), f = fresh();
  const b = $("#liveBadge"); if (b) b.textContent = f ? `Ahora: ${r} subestaciones en rojo y ${y} en amarillo` : "Riesgo de rayos en las subestaciones, cada 10 minutos";
  $("#topSt").textContent = f ? `En vivo · ${r} en rojo` : "382 subestaciones";
  const pl = $("#pLiveT"); if (pl) pl.textContent = f ? `En vivo: ${r} subestaciones en alerta roja y ${y} en amarilla. Actualizado ${ago(Date.now() / 1000 - V.a.generado)}.` : `Último cálculo en vivo: ${fecha(V.a.t)}, ${hhmm(V.a.t)}. Ver el detalle.`;
}
function startPolling() {
  if (startPolling.on) return; startPolling.on = true;
  setInterval(async () => { try { if (await loadLive()) { paintLiveBits(); if (vM) paintVivo(); } else if (vM) paintStatus(); } catch { } }, 60000);
}
live().then(() => { paintLiveBits(); startPolling(); }).catch(() => {});

let vM = null, vWx = null, vSL = null;
async function initVivo() {
  await ready; await live();
  vM = makeMap($("#vMap"), { style: "noche", zoom: innerWidth < 700 ? 4.8 : 5.7, center: [5.4, -74] });
  vM.col = s => LV[liveSub(D.subs.indexOf(s)).lvl].c;
  vM.rad = s => { const l = liveSub(D.subs.indexOf(s)).lvl; return l === 2 ? 7 : l === 1 ? 5.5 : 3.5; };
  vWx = new WxLayer().addTo(vM.map); vSL = subsLayer(vM, s => vShow(s));
  $("#vList").onclick = e => { const li = e.target.closest("li"); if (!li) return; const s = D.byId[li.dataset.id]; vM.map.flyTo([s.lat, s.lon], 10, { duration: RM ? 0 : .8 }); vShow(s); };
  $("#vList").onkeydown = e => { if (e.key === "Enter") e.target.closest("li")?.click(); };
  paintVivo();
}
function paintStatus() {
  const a = V.a, age = Date.now() / 1000 - a.generado, f = fresh();
  $("#vPill").className = "pill " + (f ? "ok" : "old");
  $("#vPillT").textContent = f ? `Actualizado ${ago(age)}` : `Copia del ${fecha(a.generado)}, ${hhmm(a.generado)}`;
  const nx = a.generado + 600 - Date.now() / 1000;
  $("#vSt").innerHTML = f ? `Satélite hasta las ${esc(hhmm(a.datos_hasta))} · próxima actualización ${nx > 60 ? "en unos " + Math.ceil(nx / 60) + " min" : "en cualquier momento"}`
    : `Esta copia no se actualiza sola.${LIVE_URL && !location.href.startsWith(LIVE_URL) ? ` <a href="${esc(LIVE_URL)}#vivo" target="_blank" rel="noopener">Abrir la versión en vivo</a>` : ""}`;
}
function paintVivo() {
  const a = V.a; if (!a || !vM) return; paintStatus(); paintLiveBits();
  const [r, y] = cnt(); $("#vk1").textContent = r; $("#vk2").textContent = y; $("#vk3").textContent = nf(a.n_rayos_hora ?? a.rayos.length);
  $("#vk4").textContent = `Versión ${a.modelo.version}`; $("#vk4d").textContent = `${a.modelo.arboles} árboles · sigue aprendiendo cada día`;
  $("#vTime").textContent = `${fecha(a.t)}, ${hhmm(a.t)}`;
  vWx.set({ frame: V.frames[0], ir: V.ir, flashes: a.rayos, now: a.datos_hasta - a.t, span: 3600 }); vSL.paint();
  const rows = D.subs.map((s, i) => ({ s, ...liveSub(i) })).filter(x => x.lvl > 0).sort((p, q) => q.p - p.p);
  $("#vList").innerHTML = rows.length ? rows.map(x => `<li role="option" tabindex="0" data-id="${esc(x.s.id)}" aria-selected="${x.s.id === V.sel}"><span><b style="font-weight:600">${esc(x.s.name)}</b></span><span class="lvl" style="color:${LV[x.lvl].c}"><span class="dot" style="background:${LV[x.lvl].c}"></span>${LV[x.lvl].t} ${pct(x.p)}</span><span class="z">${esc(x.s.depto)} · ${esc(x.s.kv)}</span><span class="z num">${x.n} rayos &lt;20 km</span></li>`).join("")
    : '<li class="vempty" style="cursor:default">Ninguna subestación en alerta. El modelo vuelve a revisar en 10 minutos.</li>';
  if (V.sel) vShow(D.byId[V.sel], true);
  // hoy
  const dias = Object.keys(a && V.ver || {}).sort(), hoy = dias[dias.length - 1], v = hoy && V.ver[hoy];
  if (v && v.positivas) { const [tp, fp, fn] = v.rojo; $("#vHoy").innerHTML = `<div class="big">${(tp / Math.max(1, tp + fp + fn)).toFixed(2).replace(".", ",")}</div><div>acierto (CSI) con la alerta roja. Detectó ${tp} de ${tp + fn} casos con rayo; ${fp} de ${tp + fp} alertas rojas fueron falsas alarmas.</div>`; }
  else if (v) $("#vHoy").textContent = `${nf(v.filas)} predicciones revisadas hoy, sin rayos a menos de 15 km de ninguna subestación.`;
  histChart($("#vHist"), V.hist.filter(h => h[0] > a.t - 86400));
  $("#vVer tbody").innerHTML = dias.slice().reverse().map(d => { const x = V.ver[d], [tp, fp, fn] = x.rojo; return `<tr><td>${esc(fecha(Date.parse(d + "T17:00:00Z") / 1000))}</td><td class="r">${nf(x.positivas)}</td><td class="r">${tp + fn ? pct(tp / (tp + fn)) : "—"}</td><td class="r">${tp + fp ? pct(fp / (tp + fp)) : "—"}</td><td class="r">${tp + fp + fn ? (tp / (tp + fp + fn)).toFixed(2).replace(".", ",") : "—"}</td></tr>`; }).join("") || '<tr><td colspan="5" class="t2">Todavía no hay predicciones con respuesta.</td></tr>';
  retrList($("#vRetr"), 4);
  // alertas nuevas (cuando una subestación sube de nivel)
  const prev = {}, nuevas = []; for (const e of V.logs) { const k = e[1], pv = prev[k]; if (!pv || pv[0] < e[0] - 600 || pv[1] < e[2]) nuevas.push(e); prev[k] = [e[0], e[2]]; }
  regInit();
}
function retrList(el, n) {
  if (!el) return; const R = (V.retr || []).slice().reverse().slice(0, n);
  el.innerHTML = R.length ? R.map(x => `<li><div class="h"><span>${esc(fecha(Date.parse(x.fecha) / 1000))} · versión ${x.version}</span><span class="tag ${x.aceptado ? "si" : "no"}">${x.aceptado ? "Aprobado" : x.candidato ? "Rechazado" : "En espera"}</span></div><p>${esc(x.motivo)}${x.candidato ? ` Árboles: ${x.arboles}.` : ""}</p></li>`).join("")
    : `<li><p>Primer examen: la madrugada del 11 de diciembre, cuando haya dos días de datos en vivo con respuesta (uno para estudiar y otro para el examen). Mientras tanto trabaja la versión 1, entrenada con 99 días.</p></li>`;
}
function vShow(s, keep) {
  const el = $("#vInfo"), i = D.subs.indexOf(s), x = liveSub(i), lv = LV[x.lvl]; V.sel = s.id; el.classList.add("open");
  el.innerHTML = `<button class="xbtn" aria-label="Cerrar">×</button><h4 style="margin:0 36px 2px 0">${esc(s.name)}</h4><div class="t2" style="font-size:13.5px">${esc(s.depto)} · ${esc(s.kv)}${s.operador ? " · " + esc(s.operador) : ""}</div>
   <dl><dt>Semáforo</dt><dd style="color:${lv.c};font-weight:600">${lv.t}</dd><dt>Riesgo en 30 min</dt><dd>${pct(x.p)}</dd><dt>Rayos a &lt;20 km (30 min)</dt><dd>${x.n}</dd><dt>Rayo más cercano</dt><dd>${x.d < 200 ? x.d.toFixed(1).replace(".", ",") + " km" : "ninguno a menos de 80 km"}</dd></dl>
   <p class="expl">${x.lvl === 2 ? "Rojo: es probable que caiga un rayo a menos de 15 km de esta subestación en los próximos 30 minutos (no necesariamente sobre ella)." : x.lvl === 1 ? "Amarillo: hay una tormenta cerca; conviene prepararse." : "Normal: no se espera un rayo a menos de 15 km en los próximos 30 minutos."}</p>
   <div class="acts2"><button class="btn" data-wx>Clima ahora</button>${verLinks(s)}${x.lvl ? `<a class="btn pri" href="#alertas" data-alert="${esc(s.id)}">Preparar aviso</a>` : ""}</div><div class="wxbox" data-wxo></div>`;
  el.querySelector(".xbtn").onclick = () => { el.classList.remove("open"); V.sel = null; if (vM && vM.selMk) { vM.map.removeLayer(vM.selMk); vM.selMk = null; } };
  el.querySelector("[data-wx]").onclick = () => climaAhora(s, x, el.querySelector("[data-wxo]"));
  const b = el.querySelector("[data-alert]"); if (b) b.onclick = () => { pendAlert = { id: s.id, lvl: x.lvl === 2 ? "rojo" : "amarillo", p: x.p, n: x.n }; };
  if (!keep) $$("#vList li").forEach(li => li.setAttribute("aria-selected", li.dataset.id === s.id));
  if (vM) { // marca bien cuál es la subestación elegida
    if (!vM.selMk) vM.selMk = L_.marker([s.lat, s.lon], { icon: L_.divIcon({ className: "selpin", html: "<i></i>", iconSize: [38, 38] }), interactive: false, keyboard: false, zIndexOffset: 1000 }).addTo(vM.map);
    vM.selMk.setLatLng([s.lat, s.lon]); vM.selMk.unbindTooltip(); vM.selMk.bindTooltip(esc(s.name), { permanent: true, direction: "top", offset: [0, -18], className: "seltip" }).openTooltip();
  }
}
let pendAlert = null;
function histChart(svg, rows) {
  chartOn(svg, () => {
    const W = svg.clientWidth, H = svg.clientHeight; if (!W || !H) return;
    if (!rows.length) { svg.innerHTML = `<text x="${W / 2}" y="${H / 2}" text-anchor="middle" font-size="14" fill="#7a7a7a">Se llena a medida que pasan las horas.</text>`; return; }
    const t1 = rows[rows.length - 1][0], t0 = t1 - 86400 + 600, L = 40, T = 10, B = 24, h = H - T - B, n = 144, bw = (W - L - 6) / n, mx = Math.max(4, ...rows.map(r => r[1] + r[2]));
    let s = `<text x="${L - 6}" y="${T + 10}" text-anchor="end" font-size="11.5" fill="#7a7a7a">${mx}</text><text x="${L - 6}" y="${T + h}" text-anchor="end" font-size="11.5" fill="#7a7a7a">0</text><line x1="${L}" x2="${W - 6}" y1="${T + h + .5}" y2="${T + h + .5}" stroke="#2e2e2e"/>`;
    for (const [t, r, y] of rows) { const i = Math.round((t - t0) / 600); if (i < 0) continue; const x = L + i * bw, hy = h * y / mx, hr = h * r / mx;
      if (y) s += `<rect x="${x.toFixed(1)}" y="${(T + h - hr - hy).toFixed(1)}" width="${Math.max(1, bw - .8).toFixed(1)}" height="${hy.toFixed(1)}" fill="#f5a524"><title>${hhmm(t)}: ${y} en amarillo</title></rect>`;
      if (r) s += `<rect x="${x.toFixed(1)}" y="${(T + h - hr).toFixed(1)}" width="${Math.max(1, bw - .8).toFixed(1)}" height="${hr.toFixed(1)}" fill="#f76b6b"><title>${hhmm(t)}: ${r} en rojo</title></rect>`; }
    for (let i = 0; i < n; i++) { const t = t0 + i * 600, d = loc(t); if (d.getUTCMinutes() === 0 && d.getUTCHours() % (W < 560 ? 6 : 3) === 0) { const hh = d.getUTCHours(); s += `<text x="${L + i * bw}" y="${H - 6}" text-anchor="middle" font-size="11.5" fill="#7a7a7a">${(hh % 12) || 12} ${hh < 12 ? "a. m." : "p. m."}</text>`; } }
    svg.innerHTML = s;
  });
}

// ---------------- RESUMEN ----------------
async function initPanel() {
  await ready; const R = D.res; paintLiveBits();
  $("#k1").textContent = nf(R.n_subs); $("#k2").textContent = nf(R.total_rayos); $("#k3").textContent = nf(R.rojas_total); $("#k3d").textContent = `y ${nf(R.amarillas_total)} amarillas, en 99 días`; $("#k4").textContent = `${R.dias_rayo_cerca} de ${R.n_dias}`;
  barsChart($("#dayChart"), R.por_dia.map(x => x[1]), R.por_dia.map(x => x[0]));
  blist($("#deptList"), R.por_depto.slice(0, 10));
  const top = [...D.subs].sort((a, b) => b.rayos - a.rayos).slice(0, 10);
  $("#topSubs tbody").innerHTML = top.map(s => `<tr><td>${esc(s.name)}</td><td>${esc(s.depto)}</td><td class="r">${s.dias}</td><td class="r">${nf(s.rayos)}</td></tr>`).join("");
  const logs = await once("logs", () => getJ("data/alertas.json"));
  $("#lastLogs tbody").innerHTML = logs.slice(-12).reverse().map(logRow).join("");
}
const lvlTag = l => l === 1 ? '<span class="lvl r"><span class="dot" style="background:#f76b6b"></span>Rojo</span>' : '<span class="lvl a"><span class="dot" style="background:#f5a524"></span>Amarillo</span>';
const logRow = ([t, si, l, p, n]) => { const s = D.subs[si]; return `<tr><td>${fecha(t)} ${hhmm(t)}</td><td>${lvlTag(l)}</td><td>${esc(s.name)}</td><td>${esc(s.depto)}</td><td class="r">${pct(p / 1000)}</td>${n != null ? `<td class="r">${n}</td>` : ""}</tr>`; };

// ---------------- MAPA ----------------
let natM = null;
async function initMapa() {
  await ready;
  natM = makeMap($("#natMap"), { zoom: innerWidth < 700 ? 4.8 : 5.8, center: [5.5, -74] });
  const dens = await addDensity(natM.map, .78);
  const SL = subsLayer(natM, s => showInfo(s));
  $$(".mlayers .seg button").forEach(b => b.onclick = () => { $$(".mlayers .seg button").forEach(x => x.setAttribute("aria-pressed", x === b)); natM.setStyle(b.dataset.s); });
  $("#lyDens").onchange = e => e.target.checked ? dens.addTo(natM.map) : dens.remove();
  $("#lySubs").onchange = e => e.target.checked ? SL.g.addTo(natM.map) : SL.g.remove();
  $("#lyVias").onchange = e => natM.showVias(e.target.checked);
  $("#zin").onclick = () => natM.map.zoomIn(); $("#zout").onclick = () => natM.map.zoomOut();
  const q = $("#mq"), res = $("#mres"); const norm = x => String(x).normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  q.oninput = () => { const v = norm(q.value.trim()); if (v.length < 2) { res.innerHTML = ""; return; }
    const hits = D.subs.filter(s => norm(s.name).includes(v) || norm(s.depto).includes(v)).slice(0, 8);
    res.innerHTML = hits.length ? hits.map(s => `<button data-id="${esc(s.id)}">${esc(s.name)} <small>${esc(s.depto)} · ${esc(s.kv)}</small></button>`).join("") : '<div class="t2" style="padding:8px 10px;font-size:14px">Sin resultados</div>'; };
  res.onclick = e => { const b = e.target.closest("button"); if (!b) return; const s = D.byId[b.dataset.id]; res.innerHTML = ""; q.value = s.name; natM.map.flyTo([s.lat, s.lon], 9, { duration: RM ? 0 : 1 }); showInfo(s); };
}
function showInfo(s) {
  const el = $("#minfo"); el.classList.add("open");
  el.innerHTML = `<button class="xbtn" aria-label="Cerrar">×</button><h4 style="margin:0 36px 2px 0">${esc(s.name)}</h4><div class="t2" style="font-size:13.5px">${esc(s.depto)} · ${esc(s.kv)}${s.operador ? " · " + esc(s.operador) : ""}</div>
   <dl><dt>Días con rayos a &lt;15 km</dt><dd>${s.dias} de 99</dd><dt>Rayos a &lt;15 km</dt><dd>${nf(s.rayos)}</dd><dt>Alertas rojas</dt><dd>${nf(s.rojas)}</dd><dt>Hora con más rayos</dt><dd>${esc(s.hora)}</dd></dl>
   <div style="display:flex;gap:8px;margin-top:12px"><a class="btn pri" href="#subestaciones" data-sel="${esc(s.id)}">Ver detalle</a></div>`;
  el.querySelector(".xbtn").onclick = () => el.classList.remove("open");
  el.querySelector("[data-sel]").onclick = () => { selSub = s.id; };
}

// ---------------- TORMENTAS ----------------
const T = { ev: null, t: 0, play: false, sel: null };
let evM = null, evWx = null, evSL = null;
async function initTormentas() {
  await ready;
  $("#evs").innerHTML = D.evs.map(e => `<button data-id="${esc(e.id)}" aria-pressed="false"><b>${esc(e.titulo)}</b><small>${esc(e.sub)}</small></button>`).join("");
  $("#evs").onclick = e => { const b = e.target.closest("button"); if (b) openEvent(b.dataset.id); };
  evM = makeMap($("#evMap"), { style: "noche", zoom: 8, center: [7.9, -72.5] });
  evWx = new WxLayer().addTo(evM.map);
  evSL = subsLayer(evM, s => { T.sel = s.id; render(); });
  $("#evRange").oninput = e => { T.t = +e.target.value * T.ev.step; T.play = false; setPlay(); render(); };
  $("#evPlay").onclick = () => { T.play = !T.play; if (T.play && T.t >= (T.ev.n - 1) * T.ev.step) T.t = 0; setPlay(); if (T.play) requestAnimationFrame(tick); };
  $("#rk").onclick = e => { const li = e.target.closest("li"); if (li) { T.sel = li.dataset.id; const s = D.byId[T.sel]; evM.map.panTo([s.lat, s.lon]); render(); } };
  $("#askNow").onclick = askNow;
  openEvent(D.evs[0].id);
}
function setPlay() { $("#evPlay").innerHTML = T.play ? '<svg viewBox="0 0 24 24" fill="currentColor"><rect x="6" y="5" width="4" height="14" rx="1"/><rect x="14" y="5" width="4" height="14" rx="1"/></svg>' : '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M7 4v16l13-8z"/></svg>'; $("#evPlay").setAttribute("aria-label", T.play ? "Pausar" : "Reproducir"); }
let tl = 0;
function tick(ts) { if (!T.play || location.hash.slice(1) !== "tormentas") return; if (ts - tl > 50) { T.t += RM ? 600 : 40; tl = ts; if (T.t >= (T.ev.n - 1) * T.ev.step) { T.t = (T.ev.n - 1) * T.ev.step; T.play = false; setPlay(); } render(); } requestAnimationFrame(tick); }
async function openEvent(id) {
  $$("#evs button").forEach(b => b.setAttribute("aria-pressed", b.dataset.id === id));
  const meta = D.evs.find(e => e.id === id); $("#evNote").textContent = meta.nota || "";
  const ev = await loadEvent(id); T.ev = ev; T.play = false; setPlay(); T.t = ev.inicio * ev.step; T.sel = ev.foco; $("#aiNow").textContent = "";
  evM.map.fitBounds(ev.vista, { animate: false });
  $("#evRange").max = ev.n - 1;
  const items = [], prev = {};
  for (let i = 0; i < ev.n; i++) for (const id2 of ev.st) { const lv = nivel(ev.riesgo[id2][i]).k; if (prev[id2] && lv !== prev[id2] && (lv === "rojo" || (lv === "amarillo" && prev[id2] === "verde"))) items.push({ i, t: ev.t0 + i * ev.step, id: id2, lv }); prev[id2] = lv; }
  ev.log = items; render();
}
function render() {
  const ev = T.ev; if (!ev) return; const i = Math.max(0, Math.min(ev.n - 1, Math.floor(T.t / ev.step)));
  let fi = 0; for (let k = 0; k < ev.ir.t.length; k++) if (ev.ir.t[k] <= T.t) fi = k;
  const fl = win(ev, T.t); evWx.set({ frame: ev.frames[fi], ir: ev.ir, flashes: fl, now: T.t });
  for (const s of D.subs) s._c = null; for (const id of ev.st) D.byId[id]._c = nivel(ev.riesgo[id][i]).c; evSL.paint();
  $("#evRange").value = i; $("#evTime").textContent = hhmm(ev.t0 + T.t);
  const rows = ev.st.map(id => ({ s: D.byId[id], p: ev.riesgo[id][i], n: fl.filter(f => km(f[1], f[2], D.byId[id].lat, D.byId[id].lon) < 15).length })).sort((a, b) => b.p - a.p).slice(0, 7);
  $("#rk").innerHTML = rows.map(r => { const lv = nivel(r.p); return `<li role="option" data-id="${esc(r.s.id)}" aria-selected="${r.s.id === T.sel}"><span><b style="font-weight:600">${esc(r.s.name)}</b></span><span class="lvl" style="color:${lv.c}"><span class="dot" style="background:${lv.c}"></span>${lv.t} ${pct(r.p)}</span><span class="z">${esc(r.s.depto)}</span><span class="z num">${r.n} rayos &lt;15 km, 30 min</span></li>`; }).join("");
  const done = ev.log.filter(x => x.i <= i);
  $("#alog").innerHTML = done.length ? done.slice(-14).reverse().map(x => `<li><b>${hhmm(x.t)}</b>${esc(D.byId[x.id].name)} pasa a ${x.lv}</li>`).join("") : "<li>Sin alertas todavía en este momento.</li>";
  const s = D.byId[T.sel] || D.byId[ev.foco]; $("#evChartT").textContent = `Riesgo en ${s.name} durante la tormenta`;
  riskChart($("#evChart"), ev, s.id, { cursor: i });
}

// ---------------- SUBESTACIONES ----------------
let selSub = null, sortK = "rayos", sortD = -1;
async function initSubs() {
  await ready; const dias = await once("sdias", () => getJ("data/subs_dias.json"));
  const deps = [...new Set(D.subs.map(s => s.depto))].sort(); $("#sdep").innerHTML += deps.map(d => `<option>${esc(d)}</option>`).join("");
  const draw = () => {
    const q = $("#sq").value.trim().toLowerCase(), dp = $("#sdep").value;
    const rows = D.subs.filter(s => (!q || s.name.toLowerCase().includes(q)) && (!dp || s.depto === dp)).sort((a, b) => { const x = sortK === "hora" ? a.hora_n : a[sortK], y = sortK === "hora" ? b.hora_n : b[sortK]; return (x > y ? 1 : x < y ? -1 : 0) * sortD; });
    $("#scount").textContent = `${rows.length} filas`;
    $("#stab tbody").innerHTML = rows.map(s => `<tr data-id="${esc(s.id)}" tabindex="0" aria-selected="${s.id === selSub}"><td><b style="font-weight:600">${esc(s.name)}</b></td><td>${esc(s.depto)}</td><td class="r">${esc(s.kv)}</td><td>${esc(s.operador || "—")}</td><td class="r">${s.dias}</td><td class="r">${nf(s.rayos)}</td><td class="r">${nf(s.rojas)}</td><td class="r">${esc(s.hora)}</td></tr>`).join("");
  };
  const detail = () => { const s = D.byId[selSub]; if (!s) return; $("#sdT").textContent = `Rayos por día a menos de 15 km de ${s.name}`; barsChart($("#sdC"), dias.c[D.subs.indexOf(s)], dias.dias, { L: 40 }); $$("#stab tbody tr").forEach(r => r.setAttribute("aria-selected", r.dataset.id === selSub)); };
  $("#sq").oninput = draw; $("#sdep").onchange = draw;
  $("#stab thead").onclick = e => { const th = e.target.closest("th"); if (!th) return; const k = th.dataset.k; sortD = sortK === k ? -sortD : (k === "name" || k === "depto" || k === "operador" ? 1 : -1); sortK = k; draw(); };
  $("#stab tbody").onclick = e => { const r = e.target.closest("tr"); if (r) { selSub = r.dataset.id; detail(); } };
  $("#stab tbody").onkeydown = e => { if (e.key === "Enter") { const r = e.target.closest("tr"); if (r) { selSub = r.dataset.id; detail(); } } };
  if (!selSub) selSub = [...D.subs].sort((a, b) => b.rayos - a.rayos)[0].id;
  draw(); detail(); initSubs.detail = detail;
}

// ---------------- ALERTAS ----------------
const PLANT = {
  rojo: { op: s => `ALERTA ROJA, subestación ${s.name} (${s.kv}).\nRayo probable a menos de 15 km en los próximos 30 minutos (riesgo {p}).\nVerifique pararrayos y descargadores, tenga lista la transferencia de carga y confirme recepción.`,
    cuad: s => `ALERTA ROJA cerca de ${s.name}, ${s.depto}.\nSuspendan trabajos a la intemperie y en altura en 15 km a la redonda. Busquen refugio en vehículo o edificación.\nEsperen 30 minutos sin rayos antes de volver.`,
    cc: s => `Rojo en ${s.name} (${s.depto}), riesgo {p}. {n} rayos a menos de 15 km en 30 min. Sugerido: prealistar maniobras de transferencia y avisar a la cuadrilla de turno.`,
    usr: s => `Aviso preventivo: por tormenta eléctrica en la zona de ${s.name} (${s.depto}) podría haber interrupciones del servicio en la próxima hora. Desconecte equipos sensibles. Le avisaremos cuando pase.` },
  amarillo: { op: s => `Alerta amarilla, subestación ${s.name}.\nHay tormenta acercándose (riesgo {p} en 30 min). Revise el estado de protecciones y esté atento a una alerta roja.`,
    cuad: s => `Alerta amarilla en la zona de ${s.name}. Tormenta cerca: planeen terminar trabajos a la intemperie y estén atentos.`,
    cc: s => `Amarillo en ${s.name} (${s.depto}), riesgo {p}. Seguimiento cada 10 minutos.`,
    usr: s => `Hay tormenta cerca de ${s.name}. Si se va la luz, desconecte equipos sensibles.` },
  fin: { op: s => `Fin de la alerta en ${s.name}: 30 minutos sin rayos a menos de 15 km. Puede volver a operación normal.`, cuad: s => `Fin de la alerta en la zona de ${s.name}. Pueden reanudar trabajos.`, cc: s => `${s.name}: vuelve a verde.`, usr: s => `La tormenta en la zona de ${s.name} ya pasó. Gracias por su paciencia.` }
};
let alertText = "";
async function initAlertas() {
  await ready;
  const top = [...D.subs].sort((a, b) => b.rayos - a.rayos);
  $("#aSub").innerHTML = top.map(s => `<option value="${esc(s.id)}">${esc(s.name)} (${esc(s.depto)})</option>`).join("");
  const upd = () => {
    const s = D.byId[$("#aSub").value], lv = $("#aLvl").value, who = $("#aWho").value, p = lv === "rojo" ? .78 : lv === "amarillo" ? .22 : .02;
    alertText = PLANT[lv][who](s).replace("{p}", pct(p)).replace("{n}", lv === "rojo" ? 6 : 0);
    $("#aMsg").innerHTML = `${esc(alertText)}<span class="tm">3:30 p. m.</span>`;
    const js = { evento: lv === "fin" ? "alerta.fin" : "alerta.cambio", nivel: lv, subestacion: { id: s.id, nombre: s.name, departamento: s.depto, tension: s.kv, lat: s.lat, lon: s.lon }, riesgo_30min: p, radio_km: 15, rayos_15km_30min: lv === "rojo" ? 6 : 0, fuente: "GOES-19 GLM + ABI", modelo: "centinela-hgb", emitida: "2026-11-23T15:30:00-05:00", vence: "2026-11-23T16:00:00-05:00", destinatario: who };
    $("#aJson").innerHTML = hl(JSON.stringify(js, null, 2), "json");
  };
  ["#aSub", "#aLvl", "#aWho"].forEach(id => $(id).onchange = upd); upd();
  initAlertas.apply = () => { if (!pendAlert) return; $("#aSub").value = pendAlert.id; $("#aLvl").value = pendAlert.lvl; pendAlert = null; upd(); }; initAlertas.apply();
  $("#aCopy").onclick = () => copy(alertText, $("#aCopy"));
  $("#aAI").onclick = async () => {
    const sample = await getSample(), btn = $("#aAI"); if (!sample) { $("#aNote").textContent = NOAI; return; }
    btn.disabled = true; $("#aNote").textContent = "Claude está redactando…";
    const who = $("#aWho").selectedOptions[0].textContent, s = D.byId[$("#aSub").value];
    try { const r = await sample(`Reescribe este mensaje de alerta de rayos para que lo lea: ${who}. Subestación ${s.name}, ${s.depto}. Español claro, máximo 60 palabras, sin emojis, sin asteriscos, sin inventar datos nuevos. Mensaje base:\n${alertText}`, { onText: ({ text }) => { $("#aMsg").innerHTML = `${esc(text)}<span class="tm">3:30 p. m.</span>`; }, cache: false });
      alertText = r.text; $("#aMsg").innerHTML = `${esc(r.text)}<span class="tm">3:30 p. m.</span>`; $("#aNote").textContent = "Redactado por Claude a partir de la plantilla."; }
    catch (e) { $("#aNote").textContent = e && e.code === "not_granted" ? NOAI : "No se pudo redactar ahora. Intenta de nuevo."; }
    btn.disabled = false;
  };
  const logs = await once("logs", () => getJ("data/alertas.json"));
  const deps = [...new Set(D.subs.map(s => s.depto))].sort(); $("#lDep").innerHTML += deps.map(d => `<option>${esc(d)}</option>`).join("");
  const draw = () => { const l = $("#lLvl").value, dp = $("#lDep").value; const rows = logs.filter(x => (!l || (l === "rojo" ? x[2] === 1 : x[2] === 2)) && (!dp || D.subs[x[1]].depto === dp));
    $("#logCount").textContent = `${nf(rows.length)} alertas`; $("#logTab tbody").innerHTML = rows.slice(-200).reverse().map(logRow).join(""); };
  $("#lLvl").onchange = draw; $("#lDep").onchange = draw; draw();
}
function copy(t, btn) { navigator.clipboard.writeText(t).then(() => { const o = btn.textContent; btn.textContent = "Copiado"; setTimeout(() => btn.textContent = o, 1400); }).catch(() => { btn.textContent = "No se pudo copiar"; }); }
document.addEventListener("click", e => { const b = e.target.closest("[data-copy]"); if (b) copy($("#" + b.dataset.copy).textContent, b); });
function hl(code, lang) {
  let s = esc(code);
  if (lang === "json") return s.replace(/(&quot;[^&]*?&quot;)(\s*:)?/g, (m, a, b) => b ? `<span class="tok-f">${a}</span>${b}` : `<span class="tok-s">${a}</span>`).replace(/\b(-?\d+(?:\.\d+)?)\b/g, '<span class="tok-n">$1</span>');
  const RX = /(&quot;.*?&quot;|&#39;.*?&#39;)|\b(import|from|def|return|for|in|if|else|elif|with|as|while|and|or|not|lambda|True|False|None|class|const|let|while)\b|\b(\d+(?:\.\d+)?)\b/g;
  return s.split("\n").map(line => { const i = line.indexOf("#"); const a = i >= 0 ? line.slice(0, i) : line, c = i >= 0 ? `<span class="tok-c">${line.slice(i)}</span>` : "";
    return a.replace(RX, (m, str, kw, n) => str ? `<span class="tok-s">${str}</span>` : kw ? `<span class="tok-k">${kw}</span>` : `<span class="tok-n">${n}</span>`) + c; }).join("\n");
}

// ---------------- ENTRENAMIENTO ----------------
async function initEntrenamiento() {
  await ready; const st = await once("pasos", () => getJ("data/pasos.json"));
  $("#toc").innerHTML = st.map((p, i) => `<a href="#entrenamiento" data-go="p${i}">${i + 1}. ${esc(p.titulo)}</a>`).join("");
  $("#toc").onclick = e => { const a = e.target.closest("[data-go]"); if (a) { e.preventDefault(); $("#" + a.dataset.go).scrollIntoView({ behavior: RM ? "auto" : "smooth" }); } };
  $("#stepsBox").innerHTML = st.map((p, i) => `<article class="step" id="p${i}"><h3><span class="n">${i + 1}</span>${esc(p.titulo)}</h3>${p.texto.map(t => `<p>${esc(t)}</p>`).join("")}
    <div class="codebox"><button class="btn cp" data-copy="c${i}">Copiar</button><pre class="code" id="c${i}">${hl(p.codigo, "py")}</pre></div>${p.resultado ? `<div class="res"><b>Resultado.</b> ${esc(p.resultado)}</div>` : ""}</article>`).join("");
}

// ---------------- MODELO ----------------
async function initModelo() {
  pruebaCard();
  await ready; const M = D.met, mm = M.modelos;
  $("#mPer").textContent = `Validación cruzada por bloques de tiempo: los 99 días (1 de septiembre al 8 de diciembre de 2026) en 6 bloques; cada bloque lo predijo un modelo entrenado con los otros cinco. ${nf(M.filas.total)} momentos de ${nf(D.res.n_subs)} subestaciones, ${nf(M.filas.positivas)} con rayo cerca en la media hora siguiente.`;
  const am = { ...mm.centinela.amarillo, inicio: mm.centinela.inicio_amarillo };
  const rows = [["Centinela, alerta roja", mm.centinela, 1], ["Centinela, alerta amarilla", am, 1], ["Modelo con solo rayos", mm.solo_rayos], ["Regla: rayo a menos de 20 km en los últimos 10 min", mm.regla_20km], ["Regla: rayo a menos de 40 km en los últimos 30 min", mm.regla_40km_30min]];
  $("#cmp tbody").innerHTML = rows.map(([n, m, b]) => `<tr${b ? ' style="background:rgba(62,207,142,.06)"' : ""}><td>${b ? "<b style='font-weight:600'>" + esc(n) + "</b>" : esc(n)}</td><td class="r">${pct(m.pod)}</td><td class="r">${pct(m.far)}</td><td class="r">${m.csi.toFixed(2).replace(".", ",")}</td><td class="r">${pct(m.inicio.pct)}</td><td class="r">${m.inicio.mediana_min ? m.inicio.mediana_min + " min" : "—"}</td></tr>`).join("");
  const imp = Object.entries(M.importancia).sort((a, b) => b[1] - a[1]), mx = Math.max(...imp.map(x => x[1]));
  blist($("#imp"), imp.map(([k, v]) => [k, Math.max(0, v) / mx * 100]), v => Math.round(v));
  live().then(() => retrList($("#mRetr"), 8)).catch(() => retrList($("#mRetr"), 8));
  blist($("#folds"), M.csi_por_bloque.map((v, i) => [`Bloque ${i + 1} (${M.bloques[i]})`, v]), v => v.toFixed(2).replace(".", ","));
}

// ---------------- SIMULADOR ----------------
const SIM = { lat: 6.3, lon: -75.75 };
function rng(seed) { let s = seed >>> 0; return () => { s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296; }; }
function simFeatures(model, st, P) {
  const R = rng(12345), N = Math.round(P.rate * 60), fl = [], a = P.from * Math.PI / 180, cl = Math.cos(P.lat * Math.PI / 180);
  for (let k = 0; k < N; k++) { const age = (k + .5) / N * 60, back = P.speed * age / 60; const g1 = Math.sqrt(-2 * Math.log(R() + 1e-9)) * Math.cos(2 * Math.PI * R()), g2 = Math.sqrt(-2 * Math.log(R() + 1e-9)) * Math.cos(2 * Math.PI * R());
    fl.push({ age, lat: P.lat + (Math.cos(a) * back + g2 * 5) / 111.2, lon: P.lon + (Math.sin(a) * back + g1 * 5) / (111.2 * cl) }); }
  const Tc = P.top + 273.15, Tenv = 291, Rc = 8, Ra = 32 + P.rate * 1.5, bt = d => d <= Rc ? Tc : Tc + (Tenv - Tc) * Math.min(1, Math.pow((d - Rc) / (Ra - Rc), .8));
  const pLat = P.lat + Math.cos(a) * P.speed * (40 / 60) / 111.2, pLon = P.lon + Math.sin(a) * P.speed * (40 / 60) / (111.2 * cl);
  const ring = [0, 10, 20, 40, 80], f = {}, ds = fl.map(x => ({ age: x.age, d: km(x.lat, x.lon, st.lat, st.lon) }));
  for (let r = 0; r < 4; r++) for (const [w, lab] of [[10, "10"], [30, "30"], [60, "60"]]) f[`n_${ring[r]}_${ring[r + 1]}km_${lab}m`] = ds.filter(x => x.age <= w && x.d >= ring[r] && x.d < ring[r + 1]).length;
  const d30 = ds.filter(x => x.age <= 30); f.dist_min_30m = d30.length ? Math.min(200, ...d30.map(x => x.d)) : 200;
  const n10 = ds.filter(x => x.age <= 10 && x.d < 80), pv = ds.filter(x => x.age > 10 && x.age <= 40 && x.d < 80);
  f.acercamiento_km = n10.length && pv.length ? n10.reduce((s, x) => s + x.d, 0) / n10.length - pv.reduce((s, x) => s + x.d, 0) / pv.length : NaN;
  const rel = fl.map(x => ({ age: x.age, dx: (x.lon - st.lon) * 111.2 * Math.cos(st.lat * Math.PI / 180), dy: (x.lat - st.lat) * 111.2 })).filter(x => Math.hypot(x.dx, x.dy) < 60);
  const A = rel.filter(x => x.age <= 10), B = rel.filter(x => x.age > 20 && x.age <= 30), cen = r => [r.reduce((s, x) => s + x.dx, 0) / r.length, r.reduce((s, x) => s + x.dy, 0) / r.length];
  f.dist_centro_tormenta = f.dist_proyectada_30m = f.velocidad_acercamiento_kmh = NaN;
  if (A.length) { const [ax, ay] = cen(A); f.dist_centro_tormenta = Math.hypot(ax, ay); if (B.length) { const [bx, by] = cen(B); f.dist_proyectada_30m = Math.hypot(ax + (ax - bx) * 1.5, ay + (ay - by) * 1.5); f.velocidad_acercamiento_kmh = (Math.hypot(bx, by) - Math.hypot(ax, ay)) * 3; } }
  f.region_30m = ds.filter(x => x.age <= 30 && x.d < 150).length; f.energia_40km_30m = Math.log1p(d30.filter(x => x.d < 40).length * model.meta.energia_med);
  const dc = km(P.lat, P.lon, st.lat, st.lon), dp = km(pLat, pLon, st.lat, st.lon);
  f.nube_min_10km = bt(Math.max(0, dc - 10)); f.nube_min_25km = bt(Math.max(0, dc - 25)); f.nube_min_50km = bt(Math.max(0, dc - 50));
  let cold = 0, vc = 0, sum = 0, n = 0;
  for (let i = 0; i < 9; i++) for (let j = 0; j < 9; j++) { const ox = (i - 4) / 4 * 25, oy = (j - 4) / 4 * 25; if (ox * ox + oy * oy > 625) continue; const b = bt(km(st.lat + oy / 111.2, st.lon + ox / (111.2 * Math.cos(st.lat * Math.PI / 180)), P.lat, P.lon)); cold += b < 235; vc += b < 220; sum += b; n++; }
  f.frac_fria_25km = cold / n; f.frac_muy_fria_25km = vc / n; f.nube_media_25km = sum / n; f.enfriamiento_60m = f.nube_min_25km - bt(Math.max(0, dp - 25)); f.enfriamiento_10km_60m = f.nube_min_10km - bt(Math.max(0, dp - 10));
  const L = model.meta.dsi; f.cape = P.cape; f.li = L.li[0] + L.li[1] * P.cape; f.ki = L.ki[0] + L.ki[1] * P.cape; f.tt = L.tt[0] + L.tt[1] * P.cape; f.si = L.si[0] + L.si[1] * P.cape;
  f.hora_sin = Math.sin(2 * Math.PI * P.hour / 24); f.hora_cos = Math.cos(2 * Math.PI * P.hour / 24);
  return { f, fl };
}
function predict(model, f) { let s = model.base; const x = model.features.map(k => f[k]); for (const t of model.trees) { let i = 0; while (!t[i][5]) { const [fi, th, ml, l, r] = t[i], v = x[fi]; i = (v == null || Number.isNaN(v)) ? (ml ? l : r) : (v <= th ? l : r); } s += t[i][6]; } return 1 / (1 + Math.exp(-s)); }
async function initSim() {
  await ready; const model = await once("modelo", () => getJ("data/modelo.json"));
  const M = makeMap($("#simMap"), { style: "noche", zoom: 8, center: [SIM.lat, SIM.lon] });
  const wx = new WxLayer().addTo(M.map), SL = subsLayer(M, () => {});
  const storm = L_.marker([SIM.lat, SIM.lon], { draggable: true, autoPan: true, icon: L_.divIcon({ className: "", iconSize: [0, 0], html: '<div style="position:absolute;left:-18px;top:-18px;width:36px;height:36px;border-radius:50%;background:#fff;box-shadow:0 0 0 10px rgba(255,255,255,.18),0 0 30px 14px rgba(170,140,255,.35);display:grid;place-items:center"><svg viewBox="0 0 24 24" width="18" height="18"><path d="M13.5 2 4.5 13.4h6L9.8 22l9.7-12.2h-6.1z" fill="#121212"/></svg></div>' }) }).addTo(M.map);
  const dirs = ["el norte", "el nororiente", "el oriente", "el suroriente", "el sur", "el suroccidente", "el occidente", "el noroccidente"];
  const run = () => {
    const ll = storm.getLatLng(); SIM.lat = ll.lat; SIM.lon = ll.lng;
    const P = { lat: ll.lat, lon: ll.lng, rate: +$("#sR").value, speed: +$("#sV").value, from: +$("#sH").value, top: +$("#sT").value, cape: +$("#sC").value, hour: +$("#sHr").value };
    $("#oR").textContent = P.rate; $("#oV").textContent = P.speed + " km/h"; $("#oH").textContent = dirs[Math.round(P.from / 45) % 8]; $("#oT").textContent = P.top + " °C"; $("#oC").textContent = nf(P.cape) + " J/kg"; $("#oHr").textContent = `${(P.hour % 12) || 12} ${P.hour < 12 ? "a. m." : "p. m."}`;
    const near = D.subs.map(s => ({ s, d: km(s.lat, s.lon, P.lat, P.lon) })).filter(x => x.d < 120).sort((a, b) => a.d - b.d).slice(0, 10);
    for (const s of D.subs) s._c = null; let fl = [];
    const res = near.map(({ s }) => { const r = simFeatures(model, s, P); fl = r.fl; const p = predict(model, r.f); s._c = nivel(p).c; return [s.name, p]; });
    if (!near.length) fl = simFeatures(model, { lat: P.lat, lon: P.lon }, P).fl;
    SL.paint(); wx.set({ flashes: fl.map(x => [-x.age * 60, x.lat, x.lon]), now: 0 });
    $("#simBars").innerHTML = res.length ? "" : '<p class="t2" style="margin:0">No hay subestaciones a menos de 120 km. Lleva la tormenta cerca de una.</p>';
    if (res.length) blist($("#simBars"), res.sort((a, b) => b[1] - a[1]), v => pct(v), null), $$("#simBars .fl").forEach((el, i) => { el.style.background = nivel(res[i][1]).c; });
  };
  storm.on("drag", run); ["sR", "sV", "sH", "sT", "sC", "sHr"].forEach(id => $("#" + id).oninput = run); run();
}

// ---------------- Claude ----------------
let sampleP = null;
const getSample = () => sampleP || (sampleP = (async () => { try { if (!window.claude?.use) await new Promise(r => setTimeout(r, 1500)); if (!window.claude?.use) return null; return await window.claude.use("sample"); } catch { return null; } })());
const NOAI = "Texto hecho con la plantilla. Dentro de Claude, Claude lo puede reescribir.";
function snap(ev, t) { const i = Math.max(0, Math.min(ev.n - 1, Math.floor(t / ev.step))), W = win(ev, t);
  return ev.st.map(id => { const s = D.byId[id], d = W.map(x => km(x[1], x[2], s.lat, s.lon)); return { subestacion: s.name, departamento: s.depto, tension: s.kv, riesgo_30min: +ev.riesgo[id][i].toFixed(3), semaforo: nivel(ev.riesgo[id][i]).t, rayos_menos_15km_30min: d.filter(x => x < 15).length, rayo_mas_cercano_km: d.length ? +Math.min(...d).toFixed(1) : null }; }).sort((a, b) => b.riesgo_30min - a.riesgo_30min).slice(0, 6); }
const SIS = () => `Eres el asistente de operación de Centinela, un prototipo académico (Universidad de Pamplona) que usa el satélite GOES-19 y un modelo de aprendizaje automático para estimar el riesgo de que caiga un rayo a menos de 15 km de ${D.res.n_subs} subestaciones de alta tensión de Colombia en los próximos 30 minutos. No es un sistema oficial de ningún operador de red. Semáforo: rojo si la probabilidad es mayor o igual a ${D.met.umbral_rojo}, amarillo si es mayor o igual a ${D.met.umbral_amarillo}. Caso real: el 23 de noviembre de 2026 hacia las 3:53 p. m. una descarga atmosférica dañó un equipo de protección del transformador principal de la subestación Belén (Cúcuta); CENS recuperó cerca de la mitad del servicio a las 4:29 p. m. y todo a las 11:10 p. m. Para lo que está pasando ahora usa estado_en_vivo y di a qué hora se calculó. Usa las herramientas para consultar datos antes de dar cifras; no inventes números. Responde en español sencillo, en párrafos cortos, sin títulos, asteriscos ni tablas; para pasos usa guiones al inicio de línea. Si das acciones de operación, aclara que son sugerencias y que las maniobras las decide personal autorizado del operador de red.`;
const norm = x => String(x).normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
const findSub = q => D.subs.find(s => norm(s.name) === norm(q)) || D.subs.find(s => norm(s.name).includes(norm(q)));
const TOOLS = () => [
  { name: "estado_en_vivo", description: "Semáforo en vivo (último cálculo cada 10 minutos con el satélite GOES-19): hora, versión del modelo, cuántas subestaciones están en rojo y amarillo y la lista de las que están en alerta con su riesgo, rayos a menos de 20 km en 30 min y rayo más cercano.", inputSchema: { type: "object", properties: {} },
    execute: async () => { await live(); const a = V.a, [r, y] = cnt(); return { calculado: `${fecha(a.t)} ${hhmm(a.t)}`, actualizado_hace: ago(Date.now() / 1000 - a.generado), es_copia_fija: !fresh(), modelo_version: a.modelo.version, arboles: a.modelo.arboles, en_rojo: r, en_amarillo: y, rayos_ultima_hora_colombia_y_alrededores: a.n_rayos_hora ?? a.rayos.length,
      en_alerta: D.subs.map((s, i) => ({ s, ...liveSub(i) })).filter(x => x.lvl > 0).sort((p, q) => q.p - p.p).slice(0, 30).map(x => ({ subestacion: x.s.name, departamento: x.s.depto, tension: x.s.kv, operador: x.s.operador || null, semaforo: LV[x.lvl].t, riesgo_30min: +x.p.toFixed(3), rayos_menos_20km_30min: x.n, rayo_mas_cercano_km: x.d < 200 ? x.d : null })) }; } },
  { name: "listar_tormentas", description: "Tormentas que se pueden consultar, con id y descripción.", inputSchema: { type: "object", properties: {} }, execute: () => D.evs.map(e => ({ id: e.id, titulo: e.titulo, descripcion: e.sub, nota: e.nota })) },
  { name: "consultar_momento", description: "Semáforo de las subestaciones de una tormenta en una hora (formato 24 h HH:MM, hora de Colombia).", inputSchema: { type: "object", properties: { tormenta: { type: "string" }, hora: { type: "string" } }, required: ["tormenta", "hora"] },
    execute: async ({ tormenta, hora }) => { const ev = await loadEvent(tormenta); const [h, m] = String(hora).split(":").map(Number); const d = loc(ev.t0); const t = (h * 3600 + (m || 0) * 60) - (d.getUTCHours() * 3600 + d.getUTCMinutes() * 60); if (t < 0 || t > ev.n * ev.step) throw new Error(`Fuera de la ventana: ${hhmm(ev.t0)} a ${hhmm(ev.t0 + ev.n * ev.step)}`); return { hora: hhmm(ev.t0 + t), subestaciones: snap(ev, t) }; } },
  { name: "buscar_subestacion", description: "Datos de una subestación por nombre: departamento, tensión, días con rayos a menos de 15 km, rayos, alertas rojas, hora con más rayos.", inputSchema: { type: "object", properties: { nombre: { type: "string" } }, required: ["nombre"] }, execute: ({ nombre }) => { const s = findSub(nombre); if (!s) throw new Error("No encontré esa subestación"); const { _c, ...r } = s; return r; } },
  { name: "resumen_nacional", description: "Totales nacionales, departamentos con más alertas rojas y las 15 subestaciones con más rayos cerca.", inputSchema: { type: "object", properties: {} }, execute: () => ({ subestaciones: D.res.n_subs, rayos: D.res.total_rayos, alertas_rojas: D.res.rojas_total, alertas_amarillas: D.res.amarillas_total, departamentos: D.res.por_depto.slice(0, 12), top: [...D.subs].sort((a, b) => b.rayos - a.rayos).slice(0, 15).map(s => ({ nombre: s.name, depto: s.depto, rayos: s.rayos, dias: s.dias })) }) },
  { name: "metricas_modelo", description: "Resultados de la validación del modelo y comparación con reglas simples. pod = detecta, far = falsas alarmas, csi = acierto, inicio = primeros rayos avisados.", inputSchema: { type: "object", properties: {} }, execute: () => D.met }
];
async function askNow() {
  const out = $("#aiNow"), btn = $("#askNow"), sample = await getSample(); if (!sample) { out.textContent = recomendacion(snap(T.ev, T.t)); return; }
  btn.disabled = true; out.textContent = "Pensando…"; const ev = T.ev, meta = D.evs.find(e => e.id === ev.id);
  try { const r = await sample(`${SIS()}\n\nTormenta: ${meta.titulo} (${meta.sub}). Hora de la repetición: ${hhmm(ev.t0 + T.t)}. Semáforo actual:\n${JSON.stringify(snap(ev, T.t))}\n\nDa una recomendación breve para el centro de control: qué vigilar, qué preparar y si conviene avisar a usuarios. Máximo 120 palabras.`, { onText: ({ text }) => { out.textContent = text; }, cache: false }); out.textContent = r.text; }
  catch (e) { out.textContent = e?.code === "not_granted" ? NOAI : e?.code === "rate_limited" ? "Muchas consultas seguidas. Intenta en un minuto." : "No se pudo obtener la recomendación."; }
  btn.disabled = false;
}
const chat = []; let busy = false;
async function initAsistente() {
  await ready; const f = $("#cform"), ta = $("#cin"); f.hidden = false;
  ta.oninput = () => { ta.style.height = "auto"; ta.style.height = Math.min(140, ta.scrollHeight) + "px"; };
  ta.onkeydown = e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); f.requestSubmit(); } };
  f.onsubmit = e => { e.preventDefault(); const q = ta.value.trim(); if (q) { ta.value = ""; ta.oninput(); send(q); } };
  $("#sugs").onclick = e => { const b = e.target.closest("button"); if (b) send(b.textContent); };
}
const addMsg = (c, t) => { const d = document.createElement("div"); d.className = "msg " + c; d.textContent = t; $("#msgs").append(d); d.scrollIntoView({ block: "end", behavior: RM ? "auto" : "smooth" }); return d; };
async function send(q) {
  if (busy) return; busy = true; $("#csend").disabled = true; addMsg("u", q); const a = addMsg("a", "Consultando los datos…");
  const sample = await getSample(); if (!sample) { try { a.textContent = await local(q); } catch (e) { console.error(e); a.textContent = "No pude consultar los datos ahora. Intenta de nuevo."; } busy = false; $("#csend").disabled = false; return; }
  const msgs = chat.length ? [...chat, { role: "user", content: q }] : [{ role: "user", content: `${SIS()}\n\nPregunta: ${q}` }];
  try { const r = await sample(msgs, { tools: TOOLS(), onText: ({ text }) => { a.textContent = text; }, cache: false }); a.textContent = r.text || "No tengo una respuesta para eso."; chat.push(msgs[msgs.length - 1], { role: "assistant", content: r.text || "" }); if (chat.length > 12) chat.splice(1, 2); }
  catch (e) { a.className = "msg note"; a.textContent = e?.code === "not_granted" ? NOAI : e?.code === "rate_limited" ? "Muchas consultas seguidas. Intenta en un minuto." : "No se pudo responder. Intenta de nuevo."; }
  busy = false; $("#csend").disabled = false;
}

// ---------------- PROYECTO ----------------
async function initProyecto() {
  await ready;
  const sats = [["GOES-19 (GOES-Este), sensor de rayos GLM", "Destellos de rayo de día y de noche, con lugar y hora", "Cada 20 segundos", "Rayos alrededor de cada subestación, hacia dónde va la tormenta"], ["GOES-19, generador de imágenes ABI, banda 13", "Temperatura del tope de las nubes (infrarrojo)", "Cada 10 minutos (usamos una por hora en todo el país)", "Nubes de tormenta frías y si se están enfriando"], ["GOES-19, ABI, índices de estabilidad (DSI)", "CAPE, índice de elevación y otros índices del aire", "Cada hora", "Qué tan inestable está el aire"], ["GOES-18 (GOES-Oeste), sensor GLM", "Rayos sobre el Pacífico y el occidente de América", "Cada 20 segundos", "Lo probamos: no registró ningún rayo sobre Colombia, el país queda fuera de su vista"]];
  $("#satTab").innerHTML = sats.map(r => `<tr>${r.map(c => `<td>${esc(c)}</td>`).join("")}</tr>`).join("");
  $("#satNote").textContent = "Por eso hoy el único satélite que mide rayos de forma continua sobre Colombia es el GOES-19; Centinela combina tres de sus productos. Si se suman redes de sensores en tierra (por ejemplo la red colombiana de detección de rayos), el modelo puede recibir esa información como otra señal.";
}

// ---------------- verificar: clima, noticias y operador ----------------
const OPER = [["norte de santander", "CENS", "https://www.cens.com.co"], ["santander", "ESSA", "https://www.essa.com.co"], ["antioquia", "EPM", "https://www.epm.com.co"],
  ["bogota", "Enel Colombia", "https://www.enel.com.co"], ["cundinamarca", "Enel Colombia", "https://www.enel.com.co"], ["valle del cauca", "Celsia", "https://www.celsia.com"],
  ["tolima", "Celsia", "https://www.celsia.com"], ["atlantico", "Air-e", "https://www.air-e.com"], ["magdalena", "Air-e", "https://www.air-e.com"], ["la guajira", "Air-e", "https://www.air-e.com"],
  ["bolivar", "Afinia", "https://www.afinia.com.co"], ["cordoba", "Afinia", "https://www.afinia.com.co"], ["sucre", "Afinia", "https://www.afinia.com.co"], ["cesar", "Afinia", "https://www.afinia.com.co"],
  ["caldas", "CHEC", "https://www.chec.com.co"], ["risaralda", "Energía de Pereira", "https://www.eep.com.co"], ["quindio", "EDEQ", "https://www.edeq.com.co"],
  ["boyaca", "EBSA", "https://www.ebsa.com.co"], ["huila", "Electrohuila", "https://www.electrohuila.com.co"], ["narino", "Cedenar", "https://www.cedenar.com.co"], ["casanare", "Enerca", "https://www.enerca.com.co"]];
const operDe = s => { const d = norm(s.depto); return OPER.find(o => d === o[0]) || ["", "XM (operador del sistema)", "https://www.xm.com.co"]; };
const diaDe = t => loc(t).toISOString().slice(0, 10);
const masDias = (d, n) => new Date(Date.parse(d + "T12:00:00Z") + n * 86400000).toISOString().slice(0, 10);
function noticias(s, t) {
  let q = `subestación ${s.name} ${s.depto} (rayo OR apagón OR "sin luz" OR "sin energía")`;
  if (t) { const d = diaDe(t); q += ` after:${masDias(d, -1)} before:${masDias(d, 2)}`; }
  return `https://news.google.com/search?q=${encodeURIComponent(q)}&hl=es-419&gl=CO&ceid=CO:es-419`;
}
const rayosMapa = s => `https://www.lightningmaps.org/?lang=es#m=oss;t=3;s=0;o=0;b=;ts=0;y=${s.lat.toFixed(4)};x=${s.lon.toFixed(4)};z=10;d=2;dl=2;dc=0;`;
const verLinks = (s, t) => { const o = operDe(s); return `<a class="btn${t ? " mini" : ""}" href="https://www.lightningmaps.org/?lang=es#m=oss;t=3;s=0;o=0;b=;ts=0;y=${s.lat.toFixed(3)};x=${s.lon.toFixed(3)};z=10;d=2;dl=2;dc=0;" target="_blank" rel="noopener" title="Rayos de la red de sensores Blitzortung, independiente del satélite">Mapa de rayos</a><a class="btn${t ? " mini" : ""}" href="${noticias(s, t)}" target="_blank" rel="noopener">Noticias</a><a class="btn${t ? " mini" : ""}" href="${o[2]}" target="_blank" rel="noopener" title="Sitio oficial del operador de red">${esc(o[1])}</a>`; };
const WMO = { 0: "Despejado", 1: "Mayormente despejado", 2: "Parcialmente nublado", 3: "Nublado", 45: "Niebla", 48: "Niebla", 51: "Llovizna ligera", 53: "Llovizna", 55: "Llovizna fuerte", 61: "Lluvia ligera", 63: "Lluvia moderada", 65: "Lluvia fuerte", 80: "Chubascos ligeros", 81: "Chubascos moderados", 82: "Chubascos fuertes", 95: "Tormenta eléctrica", 96: "Tormenta eléctrica con granizo", 99: "Tormenta eléctrica con granizo" };
const wmo = c => WMO[c] ?? (c == null ? "sin dato" : "código " + c);
const mm = v => v == null ? "sin dato" : String(Math.round(v * 10) / 10).replace(".", ",") + " mm";
const FUENTE_WX = 'Estado del tiempo: <a href="https://open-meteo.com" target="_blank" rel="noopener">Open-Meteo</a>, estimado con modelos meteorológicos y observaciones para ese punto (no es una estación dentro de la subestación). Rayos: observación directa del satélite GOES-19 (NOAA). Para ver los rayos con otra fuente: "Mapa de rayos" (red Blitzortung).';
async function climaAhora(s, x, out) {
  out.innerHTML = "Consultando el clima…";
  try {
    const r = await fetch(`https://api.open-meteo.com/v1/forecast?latitude=${s.lat}&longitude=${s.lon}&current=temperature_2m,precipitation,weather_code,cloud_cover,is_day&timezone=America%2FBogota`).then(r => { if (!r.ok) throw 0; return r.json(); });
    const c = r.current;
    out.innerHTML = `<b>${esc(wmo(c.weather_code))}</b> · ${String(c.temperature_2m).replace(".", ",")} °C · lluvia ${mm(c.precipitation)} · nubes ${c.cloud_cover} % <span class="t3">(${esc(c.time.slice(11, 16))})</span><br>
      Satélite: ${x.n ? `${x.n} rayos a menos de 20 km en los últimos 30 min; el más cercano a ${x.d.toFixed(1).replace(".", ",")} km.` : x.d < 200 ? `ningún rayo a menos de 20 km en 30 min; el más cercano a ${x.d.toFixed(1).replace(".", ",")} km.` : "ningún rayo a menos de 80 km en los últimos 30 min."}
      <div class="src">${FUENTE_WX}</div>`;
  } catch { out.innerHTML = `No se pudo consultar el clima ahora. <a href="https://www.lightningmaps.org/?lang=es#m=oss;t=3;s=0;o=0;b=;ts=0;y=${s.lat};x=${s.lon};z=10;d=2;dl=2;dc=0;" target="_blank" rel="noopener">Ver mapa de rayos</a>`; }
}
async function climaHora(s, row) {
  const [t, , , , , res, dk] = row, d = diaDe(t), h = loc(t).getUTCHours(), pop = $("#wxPop");
  pop.classList.add("open");
  pop.innerHTML = `<button class="xbtn" aria-label="Cerrar">×</button><h4 style="margin:0 36px 4px 0">${esc(s.name)}, ${esc(fecha(t))} ${esc(hhmm(t))}</h4><div class="t2" style="font-size:13.5px">${esc(s.depto)}</div><div class="wxbox" id="wxPopO">Consultando el clima de esa hora…</div>`;
  pop.querySelector(".xbtn").onclick = () => pop.classList.remove("open");
  const sat = res === -1 ? "Todavía no han pasado los 30 minutos; el sistema lo revisa solo." : res === 1 ? `Sí: el satélite registró un rayo a ${String(dk).replace(".", ",")} km en los 30 minutos siguientes.` : dk != null ? `No a menos de 15 km: el rayo más cercano en esos 30 minutos cayó a ${String(dk).replace(".", ",")} km.` : "No: el satélite no registró rayos a menos de 80 km en esos 30 minutos.";
  const q = `latitude=${s.lat}&longitude=${s.lon}&hourly=precipitation,weather_code&timezone=America%2FBogota`;
  let H = null;
  for (const u of [`https://historical-forecast-api.open-meteo.com/v1/forecast?${q}&start_date=${d}&end_date=${d}`, `https://api.open-meteo.com/v1/forecast?${q}&past_days=5&forecast_days=1`]) {
    try { const r = await fetch(u).then(r => { if (!r.ok) throw 0; return r.json(); }); const k = r.hourly.time.indexOf(`${d}T${String(h).padStart(2, "0")}:00`); if (k >= 0 && r.hourly.weather_code[k] != null) { H = { r, k }; break; } } catch { }
  }
  const o = $("#wxPopO");
  const lin = H ? [0, 1].filter(j => H.r.hourly.time[H.k + j]).map(j => `${H.r.hourly.time[H.k + j].slice(11, 16)}: <b>${esc(wmo(H.r.hourly.weather_code[H.k + j]))}</b>, lluvia ${mm(H.r.hourly.precipitation[H.k + j])}`).join("<br>") : "No hay dato del clima para esa hora todavía.";
  o.innerHTML = `<b>¿Cayó el rayo a menos de 15 km?</b> ${sat}<br><br><b>Clima en esa zona</b><br>${lin}<div class="acts2">${verLinks(s, t)}</div><div class="src">${FUENTE_WX}</div>`;
}

// ---------------- historial de predicciones ----------------
const REG = { dias: [], rows: [], n: 150, ini: false };
async function regDias() {
  const vivo = await fetch(`${LIVE_RAW}registro/dias.json?v=${Math.floor(Date.now() / 60000)}`, { cache: "no-store" }).then(r => r.ok ? r.json() : {}).catch(() => ({}));
  const pr = await getJ("data/prueba/resumen.json").catch(() => null);
  const dias = [...Object.keys(vivo).sort().reverse().map(d => ({ d, f: "vivo" })), ...(pr ? pr.por_dia.map(x => x.fecha).filter(d => !vivo[d]).sort().reverse().map(d => ({ d, f: "prueba" })) : [])];
  const cambio = dias.length !== REG.dias.length, selv = $("#rDia").value, sel = REG.dias[+selv];
  REG.dias = dias;
  if (cambio) {
    $("#rDia").innerHTML = dias.length ? `<option value="todo">Todo el historial (${dias.length} días)</option>` + dias.map((x, i) => `<option value="${i}">${esc(fecha(Date.parse(x.d + "T17:00:00Z") / 1000))} ${x.d.slice(0, 4)} · ${x.f === "vivo" ? "en vivo" : "prueba"}</option>`).join("") : "<option>Esperando la primera revisión…</option>";
    const k = selv === "todo" ? "todo" : sel ? String(Math.max(0, dias.findIndex(x => x.d === sel.d))) : "0"; $("#rDia").value = dias.length ? k : "";
    $("#regCount").textContent = `${dias.length} días`;
  }
  return cambio;
}
const PASO = 300;
async function regInit() {
  if (REG.ini) return; REG.ini = true;
  await regDias();
  $("#rDia").onchange = () => regLoad(); ["#rLvl", "#rRes"].forEach(id => $(id).onchange = () => regDraw()); $("#rQ").oninput = () => regDraw();
  $("#rMas").onclick = () => regMas(1000); $("#rTodo").onclick = () => regMas(1e9);
  $("#rTab").onclick = e => { const b = e.target.closest("[data-wxr]"); if (b) { const r = REG.R[+b.dataset.wxr]; climaHora(D.subs[r[1]], r); } };
  // al bajar con el dedo se van cargando más filas solas
  if ("IntersectionObserver" in window) new IntersectionObserver(es => { if (es.some(e => e.isIntersecting) && REG.R && REG.shown < REG.R.length) regMas(PASO); }, { rootMargin: "600px" }).observe($("#rMuestra"));
  regLoad();
  // se actualiza solo: días nuevos y resultados nuevos cada 2 minutos
  setInterval(async () => { const c = await regDias(); const v = $("#rDia").value, x = REG.dias[+v]; if (c && v === "todo") regLoad(true); else if (x?.f === "vivo") regLoad(true); }, 120000);
}
const regDia = async x => x.f === "vivo"
  ? fetch(`${LIVE_RAW}registro/${x.d}.json?v=${Math.floor(Date.now() / 60000)}`, { cache: "no-store" }).then(r => r.json()).catch(() => [])
  : once("pm" + x.d.slice(0, 7), () => getJ(`data/prueba/${x.d.slice(0, 7)}.json`)).then(m => (m[x.d] || []).map(([t, si, l, p, y, dk]) => [t, si, l, p, null, y, dk])).catch(() => []);
async function regLoad(quiet) {
  const v = $("#rDia").value, x = REG.dias[+v];
  if (v !== "todo" && !x) { $("#rTab tbody").innerHTML = '<tr><td colspan="7" class="t2">Todavía no hay predicciones guardadas. Se llena solo en la próxima actualización (cada 10 minutos).</td></tr>'; $("#rMas").hidden = $("#rTodo").hidden = true; return; }
  if (!quiet) { $("#rTab tbody").innerHTML = `<tr><td colspan="7" class="t2">Cargando${v === "todo" ? " todo el historial (puede tardar unos segundos)" : ""}…</td></tr>`; $("#rMuestra").textContent = ""; }
  REG.rows = v === "todo" ? (await Promise.all(REG.dias.map(regDia))).flat() : await regDia(x);
  regDraw(quiet);
}
function regFila(r, k) {
  const [t, si_, lv, p, , res, dk] = r, s = D.subs[si_];
  const tag = lv === 2 ? lvlTag(1) : lv === 1 ? lvlTag(2) : '<span class="lvl" style="color:var(--t2)">Sin alerta</span>';
  const out = res === 1 ? `<span class="rz si">✓ Sí, a ${String(dk).replace(".", ",")} km</span>` : res === 0 ? `<span class="rz no">✗ No${dk != null ? ` (el más cerca a ${String(dk).replace(".", ",")} km)` : ""}</span>` : `<span class="rz pd">Pendiente (${esc(hhmm(t + 1800))})</span>`;
  return `<tr><td>${esc(fecha(t))} ${esc(hhmm(t))}</td><td>${tag}</td><td>${esc(s.name)}</td><td>${esc(s.depto)}</td><td class="r">${pct(p / 1000)}</td><td>${out}</td><td><span style="display:inline-flex;gap:4px"><button class="btn mini" data-wxr="${k}">Clima</button><a class="btn mini" href="${rayosMapa(s)}" target="_blank" rel="noopener">Rayos</a><a class="btn mini" href="${noticias(s, t)}" target="_blank" rel="noopener">Noticias</a></span></td></tr>`;
}
function regDraw(keep) {
  const l = $("#rLvl").value, rs = $("#rRes").value, q = norm($("#rQ").value.trim());
  REG.R = REG.rows.filter(r => (l === "" ? r[2] > 0 : r[2] === +l) && (rs === "" || r[5] === +rs) && (!q || norm(D.subs[r[1]].name).includes(q))).sort((a, b) => b[0] - a[0] || b[3] - a[3]);
  const al = REG.rows.filter(r => r[2] === 2), si = al.filter(r => r[5] === 1).length, no = al.filter(r => r[5] === 0).length, pe = al.filter(r => r[5] === -1).length, fa = REG.rows.filter(r => r[2] === 0).length;
  $("#rSum").innerHTML = al.length ? `Alertas rojas: <b>${nf(al.length)}</b>. Cayó el rayo en <b style="color:var(--g)">${nf(si)}</b>${si + no ? ` (${pct(si / (si + no))})` : ""}, no cayó en <b>${nf(no)}</b>${pe ? `, faltan por revisar ${nf(pe)}` : ""}. Rayos sin alerta (fallas): ${nf(fa)}.` : "Sin alertas rojas.";
  const n = keep ? Math.max(PASO, REG.shown || 0) : PASO;
  REG.shown = 0; $("#rTab tbody").innerHTML = REG.R.length ? "" : '<tr><td colspan="7" class="t2">Nada con estos filtros.</td></tr>';
  regMas(n);
}
function regMas(k) {
  const a = REG.shown, b = Math.min(REG.R.length, a + k);
  if (b > a) { let html = ""; for (let i = a; i < b; i++) html += regFila(REG.R[i], i); $("#rTab tbody").insertAdjacentHTML("beforeend", html); }
  REG.shown = b;
  const resta = REG.R.length - b;
  $("#rMas").hidden = $("#rTodo").hidden = resta <= 0;
  $("#rMas").textContent = `Ver ${nf(Math.min(1000, resta))} más`; $("#rTodo").textContent = `Ver todo (${nf(REG.R.length)})`;
  $("#rMuestra").textContent = REG.R.length ? `Mostrando ${nf(b)} de ${nf(REG.R.length)}` : "";
}

// ---------------- prueba de 5 meses ----------------
const csi3 = c => c[0] / Math.max(1, c[0] + c[1] + c[2]);
async function pruebaCard() {
  const box = $("#pruebaBox"); if (!box || box.dataset.ok) return;
  let r; try { r = await once("prueba", () => getJ("data/prueba/resumen.json")); } catch { box.innerHTML = '<div class="card pn" style="margin-bottom:14px"><h4>Prueba día a día de 5 meses</h4><p class="t2" style="margin:0">Se está calculando en GitHub con los datos del satélite de junio a diciembre de 2026. Cuando termine, los resultados aparecen aquí solos.</p></div>'; return; }
  box.dataset.ok = 1;
  const f2 = x => x.toFixed(2).replace(".", ","), R = r.rojo, G = r.regla, P = r.por_dia;
  const roll = (k, i) => { const w = P.slice(Math.max(0, i - 6), i + 1), c = [0, 1, 2].map(j => w.reduce((a, x) => a + x[k][j], 0)); return csi3(c); };
  const W = 1000, Hh = 200, n = P.length, X = i => i / Math.max(1, n - 1) * W, Y = v => Hh - v * Hh;
  const line = k => P.map((x, i) => `${X(i).toFixed(1)},${Y(roll(k, i)).toFixed(1)}`).join(" ");
  const meses = [...new Set(P.map(x => x.fecha.slice(0, 7)))].map(m => ({ m, i: P.findIndex(x => x.fecha.startsWith(m)) }));
  const MES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
  box.innerHTML = `<div class="card pn" style="margin-bottom:14px"><h4>Prueba día a día: ${esc(fecha(Date.parse(r.desde + "T17:00:00Z") / 1000))} a ${esc(fecha(Date.parse(r.hasta + "T17:00:00Z") / 1000))} de 2026 <span class="pill">${r.dias} días</span></h4>
   <p class="t2" style="font-size:14px;margin:0 0 12px">Cada semana se entrenó un modelo nuevo solo con los días anteriores y se le pidió predecir, cada 10 minutos, los 7 días siguientes, sin saber lo que iba a pasar. Después se comparó cada predicción con lo que vio el satélite: si cayó o no un rayo a menos de 15 km en los 30 minutos siguientes.</p>
   <div class="kpis" style="margin-bottom:10px"><div class="card kpi"><div class="l">Acierto (CSI) de la IA</div><div class="v">${f2(csi3(R))}</div><div class="d">Regla de 20 km: ${f2(csi3(G))}</div></div>
    <div class="card kpi"><div class="l">Detecta</div><div class="v">${pct(R[0] / Math.max(1, R[0] + R[2]))}</div><div class="d">de los casos con rayo tenían alerta roja</div></div>
    <div class="card kpi"><div class="l">Falsas alarmas</div><div class="v">${pct(R[1] / Math.max(1, R[0] + R[1]))}</div><div class="d">Regla de 20 km: ${pct(G[1] / Math.max(1, G[0] + G[1]))}</div></div>
    <div class="card kpi"><div class="l">Casos con rayo</div><div class="v">${nf(R[0] + R[2])}</div><div class="d">subestación y momento con rayo a &lt;15 km</div></div></div>
   <div style="position:relative;height:200px"><svg viewBox="0 0 ${W} ${Hh}" preserveAspectRatio="none" style="width:100%;height:100%;overflow:visible" role="img" aria-label="Acierto semanal de la IA y de la regla de 20 km">
    ${[.25, .5, .75].map(v => `<line x1="0" x2="${W}" y1="${Y(v)}" y2="${Y(v)}" stroke="rgba(255,255,255,.08)"/>`).join("")}
    <polyline points="${line("regla")}" fill="none" stroke="rgba(255,255,255,.55)" stroke-width="2" vector-effect="non-scaling-stroke"/><polyline points="${line("rojo")}" fill="none" stroke="#3ecf8e" stroke-width="2.5" vector-effect="non-scaling-stroke"/></svg></div>
   <div style="position:relative;height:18px;font-size:12px;color:var(--t3)">${meses.map(x => `<span style="position:absolute;left:${(X(x.i) / W * 100).toFixed(1)}%">${MES[+x.m.slice(5) - 1]}</span>`).join("")}</div>
   <div class="legend"><span><i style="background:var(--g)"></i>IA (promedio de 7 días)</span><span><i style="background:rgba(255,255,255,.55)"></i>Regla de 20 km</span><span class="t3">Arriba es mejor. 0,50 = de cada 2 aciertos hay 1 error (falla o falsa alarma).</span></div>
   <p class="t3" style="font-size:13px;margin:8px 0 0">Las predicciones de cada día de la prueba están en "En vivo", Historial de predicciones, con los días marcados "prueba". Con estos ${r.dias + 30} días de historial se entrenó el modelo que ahora está en uso.</p></div>`;
}

// ---------------- asistente sin Claude ----------------
function recomendacion(rows) {
  const r = rows.filter(x => x.semaforo === "Rojo"), y = rows.filter(x => x.semaforo === "Amarillo");
  if (!r.length && !y.length) return "Sin subestaciones en alerta en este momento de la tormenta. Mantener la vigilancia normal y revisar de nuevo en 10 minutos.";
  const L = [];
  if (r.length) L.push(`Rojo en ${r.map(x => `${x.subestacion} (${x.departamento}, riesgo ${pct(x.riesgo_30min)}, ${x.rayos_menos_15km_30min} rayos a <15 km)`).join("; ")}. Prealistar maniobras de transferencia de carga, suspender trabajos a la intemperie a 15 km a la redonda y confirmar que el operador de turno recibió la alerta.`);
  if (y.length) L.push(`Amarillo en ${y.map(x => x.subestacion).join(", ")}: avisar a las cuadrillas cercanas y revisar en 10 minutos.`);
  if (r.length >= 2) L.push("Con varias subestaciones en rojo, conviene avisar a los usuarios de la zona de una posible interrupción.");
  return L.join("\n\n") + "\n\n(Recomendación hecha con reglas a partir del semáforo; dentro de Claude la redacta Claude.)";
}
async function local(q) {
  const n = norm(q), has = (...w) => w.some(x => n.includes(x));
  try { await live(); } catch { }
  const enVivo = () => { if (!V.a) return null; return D.subs.map((s, i) => ({ s, ...liveSub(i) })).filter(x => x.lvl > 0).sort((a, b) => b.p - a.p); };
  const hora = V.a ? `${fecha(V.a.t)} a las ${hhmm(V.a.t)}` : "";
  const s = D.subs.filter(x => norm(x.name).length > 3 && n.includes(norm(x.name))).sort((a, b) => b.name.length - a.name.length)[0];
  if (has("redact", "aviso", "mensaje")) {
    const L = enVivo() || [], dep = D.subs.map(x => x.depto).find(d => n.includes(norm(d)));
    const t = s || (L.find(x => x.lvl === 2 && (!dep || x.s.depto === dep)) || {}).s || D.subs.find(x => !dep || x.depto === dep);
    return `Aviso para usuarios (${t.depto}):\n\nPor tormenta eléctrica cerca de la subestación ${t.name}, podrían presentarse interrupciones del servicio de energía en las próximas horas. Desconecte equipos sensibles, evite estar a la intemperie durante la tormenta y reporte daños a su empresa de energía. Le informaremos cuando pase el riesgo.\n\n(Plantilla de Centinela; revísela con el operador antes de publicarla.)`;
  }
  if (s) {
    const i = D.subs.indexOf(s), x = V.a ? liveSub(i) : null;
    let t = `${s.name} (${s.depto}, ${s.kv}).`;
    if (x) t += `\n\nAhora (${hora}): ${LV[x.lvl].t.toLowerCase()}, riesgo de rayo a menos de 15 km en 30 min de ${pct(x.p)}. ${x.n ? `${x.n} rayos a menos de 20 km en los últimos 30 min.` : x.d < 200 ? `El rayo más cercano en 30 min cayó a ${x.d.toFixed(1).replace(".", ",")} km.` : "Sin rayos a menos de 80 km en 30 min."}`;
    t += `\n\nEntre el 1 de septiembre y el 8 de diciembre tuvo rayos a menos de 15 km en ${s.dias} días (${nf(s.rayos)} rayos) y ${nf(s.rojas)} alertas rojas; la hora con más rayos fue ${s.hora}.`;
    if (norm(s.name).startsWith("belen")) t += "\n\nEl 23 de noviembre de 2026, hacia las 3:53 p. m., una descarga dañó un equipo de protección del transformador principal de Belén (Cúcuta). El satélite vio los primeros rayos a unos 7 km entre las 3:22 y las 3:25 p. m. Puedes repetir esa tormenta en la sección Tormentas.";
    return t;
  }
  if (has("departament")) return "Departamentos con más alertas rojas entre el 1 de septiembre y el 8 de diciembre:\n" + D.res.por_depto.slice(0, 8).map(([d, c], k) => `${k + 1}. ${d}: ${nf(c)}`).join("\n");
  if (has("confiab", "acierto", "regla", "precis", "funciona", "modelo", "prueba", "bien")) {
    const m = D.met.modelos, f2 = v => v.toFixed(2).replace(".", ",");
    let t = `Validación del entrenamiento (99 días, bloques de tiempo): acierto (CSI) ${f2(m.centinela.csi)} contra ${f2(m.regla_20km.csi)} de la regla de 20 km; detecta ${pct(m.centinela.pod)} de los casos con rayo y ${pct(m.centinela.far)} de las alertas rojas son falsas alarmas.`;
    const pr = await once("prueba", () => getJ("data/prueba/resumen.json")).catch(() => null);
    if (pr) t += `\n\nPrueba día a día sin ver el futuro (${pr.dias} días, ${pr.desde} a ${pr.hasta}): CSI ${f2(csi3(pr.rojo))} contra ${f2(csi3(pr.regla))} de la regla de 20 km.`;
    const dd = Object.keys(V.ver || {}).sort();
    if (dd.length) { const c = [0, 1, 2].map(j => dd.reduce((a, d) => a + V.ver[d].rojo[j], 0)); t += `\n\nEn vivo desde el ${dd[0]}: CSI ${f2(csi3(c))}; cayó el rayo en ${nf(c[0])} de ${nf(c[0] + c[1])} alertas rojas.`; }
    return t + "\n\nCSI = aciertos / (aciertos + fallas + falsas alarmas). 1 sería perfecto.";
  }
  if (has("ahora", "riesgo", "alerta", "vivo", "peligro", "hoy", "rojo")) {
    const L = enVivo(); if (!L) return "No pude cargar el semáforo en vivo ahora.";
    const r = L.filter(x => x.lvl === 2), y = L.filter(x => x.lvl === 1);
    if (!L.length) return `A las ${hora} ninguna subestación está en alerta.`;
    return `Semáforo del ${hora}: ${r.length} en rojo y ${y.length} en amarillo.\n\n` + r.slice(0, 10).map(x => `• ${x.s.name} (${x.s.depto}): ${pct(x.p)}, ${x.n} rayos a menos de 20 km`).join("\n") + (r.length > 10 ? `\n… y ${r.length - 10} más.` : "") + "\n\nRojo = es probable un rayo a menos de 15 km en los próximos 30 minutos.";
  }
  return "Puedo responder con los datos del panel: el riesgo de ahora (\"¿qué subestaciones están en riesgo?\"), una subestación por su nombre (\"¿cómo está Belén?\"), los departamentos con más alertas, qué tan confiable es el modelo o redactar un aviso para usuarios.";
}

// ---------------- rutas ----------------
const APP = { vivo: ["En vivo", initVivo], panel: ["Resumen", initPanel], mapa: ["Mapa", initMapa], tormentas: ["Tormentas", initTormentas], subestaciones: ["Subestaciones", initSubs], alertas: ["Entrega de alertas", initAlertas], entrenamiento: ["Entrenamiento", initEntrenamiento], modelo: ["Modelo y pruebas", initModelo], simulador: ["Simulador", initSim], asistente: ["Asistente", initAsistente], proyecto: ["Acerca y fuentes", initProyecto] };
const started = {};
function route() {
  let p = location.hash.slice(1); const isApp = !!APP[p]; if (!isApp) p = "inicio";
  $("#landing").classList.toggle("on", !isApp); $("#app").classList.toggle("on", isApp);
  $("#sheet").classList.remove("open"); $("#mas").setAttribute("aria-expanded", "false");
  if (isApp) { $$("#app .page").forEach(s => s.classList.toggle("on", s.dataset.page === p)); $("#crumb").textContent = APP[p][0];
    $$(".side a.it, .tabbar a").forEach(a => a.getAttribute("href") === "#" + p ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current")); }
  $("#cform").hidden = p !== "asistente" || !started.asistente;
  if (p !== "tormentas") T.play = false;
  scrollTo(0, 0);
  const fn = isApp ? APP[p][1] : initInicio;
  if (!started[p]) { started[p] = true; fn().then(() => { if (p === "asistente") $("#cform").hidden = location.hash.slice(1) !== "asistente"; }).catch(e => { console.error(e); const n = document.createElement("p"); n.className = "t2"; n.style.padding = "0 24px"; n.textContent = "No se pudieron cargar los datos de esta sección. Recarga la página."; (isApp ? $(`.page[data-page="${p}"]`) : $("#landing")).append(n); }); }
  else { const m = { mapa: natM, tormentas: evM, vivo: vM }[p]; if (m) setTimeout(() => m.map.invalidateSize(), 50); if (p === "alertas" && initAlertas.apply) initAlertas.apply(); if (p === "subestaciones" && initSubs.detail) initSubs.detail(); }
}
$("#mas").onclick = () => { const o = $("#sheet").classList.toggle("open"); $("#mas").setAttribute("aria-expanded", o); };
addEventListener("hashchange", route); route();
}
