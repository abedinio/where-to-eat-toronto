{
// ---------------------------------------------------------------------------------------- helpers
const $ = (s, el = document) => el.querySelector(s);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const r0 = (x) => (x == null ? "—" : Math.round(x));
const todayISO = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
const daysSince = (iso) => (iso ? (Date.now() - new Date(iso + "T12:00:00").getTime()) / 864e5 : Infinity);
const km = (a, b, c, d) => { const R = 6371, p = Math.PI / 180, x = Math.sin((c - a) * p / 2) ** 2 + Math.cos(a * p) * Math.cos(c * p) * Math.sin((d - b) * p / 2) ** 2; return 2 * R * Math.asin(Math.sqrt(x)); };
const PRICE = ["", "$", "$$", "$$$", "$$$$"];
const MICH = { "2star": "Michelin ★★", "1star": "Michelin ★", bib: "Bib Gourmand", recommended: "Michelin Recommended" };
const LISTS = { michelin: "MICHELIN Guide", c100: "Canada's 100 Best", c100_new: "Canada's Best New", na50: "North America's 50 Best", la_liste: "La Liste", opentable: "OpenTable Top 100 Canada", foodism: "Foodism Toronto", toronto_life: "Toronto Life", c50bars: "Canada's 50 Best Bars", na50bars: "North America's 50 Best Bars", acbn: "Air Canada Best New Restaurants", michelin_award: "MICHELIN special awards" };
const XC = { c50bars: ["Canada's 50 Best Bars", "Canada 50 Bars"], na50bars: ["North America's 50 Best Bars", "N.A. 50 Bars"], acbn: ["Air Canada Best New Restaurants", "Air Canada Best New"], michelin_award: ["MICHELIN special award", "Michelin"] };
const xcText = ([l, d, k]) => l === "michelin_award" ? d : (k ? "#" + k : "") + (d ? (k ? " · " : "") + d : "");
const isAlc = (r) => r.alc === "yes" || r.v === "bar" || !!r.lq;
const GPRICE = { PRICE_LEVEL_INEXPENSIVE: 1, PRICE_LEVEL_MODERATE: 2, PRICE_LEVEL_EXPENSIVE: 3, PRICE_LEVEL_VERY_EXPENSIVE: 4 };
const store = { get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } }, set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} } };

// ---------------------------------------------------------------------------------------- state
const DEF = () => ({ q: "", cuisines: [], price: [], venue: [], diet: [], nb: "", dist: 0, open: "", at: "19:00", day: -1,
  knownHours: false, patio: false, res: false, groups: false, kids: false, dogs: false, wc: false, alc: false, late: false, byow: false, maker: false, delivery: false, takeaway: false, wifi: false,
  michelin: false, critic: false, isNew: false, trending: false, gem: false, hideWarn: false, hideClosed: false,
  hideChains: false, station: false, bike: false, classic: false, wiki: false, minConf: "", preset: "" });
let F = Object.assign(DEF(), store.get("wse.filters", {}));
let W = store.get("wse.weights", { crowd: 60, critic: 30, buzz: 10 });
let SORT = store.get("wse.sort", "score");
let SOON = [], ALL = [], META = {}, VIEW = [], PAGE = 40, ME = null, MAP = null, LIVE = new Map(), LIVE_OK = false, PROVIDERS = {};
const CMP = new Set();

// ---------------------------------------------------------------------------------------- scoring
function scored(r) {
  const L = LIVE.get(r.id);
  let cr = null;
  if (L) cr = Score.crowd(Object.fromEntries(Object.entries(L).filter(([k, v]) => v && v.rating != null).map(([k, v]) => [k, [v.rating, v.count]])));
  const u = Score.unified(cr ? cr.C : null, r.K ?? null, r.B ?? null, { crowd: W.crowd / 100, critic: W.critic / 100, buzz: W.buzz / 100 });
  const listed = !!(r.mi || r.c1);
  const conf = Score.confidence(cr ? cr.nEff : 0, cr ? Object.keys(cr.zs).length : 0, listed);
  const gp = L?.google?.priceLevel ? GPRICE[L.google.priceLevel] : null;
  return { cr, U: u ? u.U : null, label: u ? u.label : "No score yet", conf, price: gp || r.p, priceEst: !gp };
}
function annotate() { for (const r of ALL) r.$ = scored(r); }

// ---------------------------------------------------------------------------------------- filtering
function openState(r) {
  if (!F.open) return null;
  let when = new Date();
  if (F.open === "at") { const [h, m] = F.at.split(":").map(Number); when.setHours(h, m, 0, 0); if (F.day >= 0) when.setDate(when.getDate() + ((F.day - when.getDay() + 7) % 7)); }
  return Hours.isOpen(r.hrs, when);
}
function matches(r) {
  if (F.q) { const q = F.q.toLowerCase(); if (!(r.n.toLowerCase().includes(q) || (r.nb || "").toLowerCase().includes(q) || r.c.some((c) => c.toLowerCase().includes(q)) || (r.a || "").toLowerCase().includes(q))) return false; }
  if (F.cuisines.length && !r.c.some((c) => F.cuisines.includes(c))) return false;
  if (F.price.length && !F.price.includes(r.$.price)) return false;
  if (F.venue.length && !F.venue.includes(r.v)) return false;
  if (F.diet.length && !F.diet.every((d) => r.d.includes(d))) return false;
  if (F.nb && r.nb !== F.nb) return false;
  if (F.dist && ME && km(ME.lat, ME.lon, r.la, r.lo) > F.dist) return false;
  if (F.open) { const o = openState(r); if (o === false || (F.knownHours && o === null)) return false; }
  if (F.patio && !r.pa) return false;
  if (F.res && !["yes", "recommended", "required"].includes(r.res)) return false;
  if (F.groups && !r.g30) return false;
  if (F.kids && !r.kid) return false;
  if (F.dogs && !["yes", "outside", "leashed"].includes(r.dog)) return false;
  if (F.wc && !["yes", "limited"].includes(r.wc)) return false;
  if (F.alc && !isAlc(r)) return false;
  if (F.byow && !r.byo) return false;
  if (F.maker && !r.mk) return false;
  if (F.delivery && !["yes", "only"].includes(r.dl)) return false;
  if (F.takeaway && !["yes", "only"].includes(r.tk)) return false;
  if (F.wifi && r.wf !== "yes") return false;
  if (F.late && Hours.lateNight(r.hrs) !== true) return false;
  if (F.michelin && !r.mi) return false;
  if (F.critic && r.K == null && !r.ot) return false;
  if (F.isNew && !(r.nw && daysSince(r.fs) <= 183)) return false;
  if (F.trending && !(r.B >= 90)) return false;
  if (F.gem && !isGem(r)) return false;
  if (F.hideWarn && r.c6) return false;
  if (F.hideClosed && r.x12) return false;
  if (F.hideChains && r.ch) return false;
  if (F.station && !(r.sm <= 10)) return false;
  if (F.bike && !(r.bkm <= 5)) return false;
  if (F.classic && !isClassic(r)) return false;
  if (F.wiki && !r.wk) return false;
  if (F.minConf) { const order = { low: 0, medium: 1, high: 2 }; if (order[r.$.conf] < order[F.minConf]) return false; }
  return true;
}
const sinceYear = (r) => Math.min(r.wy ? +r.wy : 9999, r.sy || 9999);
const isClassic = (r) => sinceYear(r) <= 2010;
const isGem = (r) => r.$.cr && r.$.cr.C >= Score.CFG.hidden_gem_min_crowd && r.$.cr.nEff < Score.CFG.hidden_gem_max_reviews && r.K == null && !r.ch;
const evidence = (r) => (r.src?.length || 0) + (r.ae === "inspected" ? 1 : 0);
const SORTERS = {
  score: (a, b) => (b.$.U ?? -1) - (a.$.U ?? -1) || evidence(b) - evidence(a) || dist(a) - dist(b),
  critic: (a, b) => (b.K ?? -1) - (a.K ?? -1) || (b.ot ? 1 : 0) - (a.ot ? 1 : 0) || SORTERS.score(a, b),
  buzz: (a, b) => (b.B ?? -1) - (a.B ?? -1) || SORTERS.score(a, b),
  new: (a, b) => (b.fs || "").localeCompare(a.fs || ""),
  distance: (a, b) => dist(a) - dist(b),
  gap: (a, b) => Math.abs(gap(b) ?? -1) - Math.abs(gap(a) ?? -1),
  value: (a, b) => value(b) - value(a),
  name: (a, b) => a.n.localeCompare(b.n),
};
const dist = (r) => (ME ? km(ME.lat, ME.lon, r.la, r.lo) : 0);
const gap = (r) => (r.K != null && r.$.cr ? r.K - r.$.cr.C : null);
const value = (r) => (r.$.U != null && r.$.U >= Score.CFG.best_value_min_u ? r.$.U / (r.$.price || 2) : -1);

function apply() {
  annotate();
  VIEW = ALL.filter(matches).sort(SORTERS[SORT] || SORTERS.score);
  PAGE = 40;
  store.set("wse.filters", F); store.set("wse.weights", W); store.set("wse.sort", SORT);
  renderList(); renderMap(); renderFilterCount();
  if (LIVE_OK) fetchLive(VIEW.slice(0, 40));
}

// ---------------------------------------------------------------------------------------- list
function ring(U, size = 64) {
  if (U == null) return `<div class="ring none" role="img" aria-label="No score yet"><svg viewBox="0 0 36 36"><circle cx="18" cy="18" r="15.5" fill="none" stroke="var(--line)" stroke-width="3"/></svg><b>—</b></div>`;
  const pct = Math.max(0, Math.min(100, U));
  return `<div class="ring" role="img" aria-label="Score ${Math.round(U)} out of 100"><svg viewBox="0 0 36 36"><circle cx="18" cy="18" r="15.5" fill="none" stroke="var(--soft)" stroke-width="3.2"/><circle cx="18" cy="18" r="15.5" fill="none" stroke="${scoreColor(U)}" stroke-width="3.2" stroke-linecap="round" pathLength="100" stroke-dasharray="${pct} 100"/></svg><b>${Math.round(U)}</b></div>`;
}
function scoreColor(U) {
  if (U == null) return "#9a948c";
  return U >= 90 ? "#7f1d0e" : U >= 80 ? "#b8321a" : U >= 70 ? "#e0573a" : U >= 60 ? "#f08f6e" : "#f6c2ad";
}
const bar = (label, v, color) => `<span>${label}</span><span class="bar"><i style="width:${v == null ? 0 : Math.round(v)}%;background:${color}"></i></span><span class="v">${v == null ? "—" : Math.round(v)}</span>`;
function badges(r) {
  const b = [];
  if (r.mi) b.push(`<span class="bd mi">${esc(MICH[r.mi])}</span>`);
  if (r.na) b.push(`<span class="bd cr">N.A. 50 Best #${r.na}</span>`);
  if (r.c1) b.push(`<span class="bd cr">Canada 100 #${r.c1}</span>`);
  if (r.cn) b.push(`<span class="bd cr">Best New #${r.cn}</span>`);
  if (r.fo) b.push(`<span class="bd cr">Foodism #${r.fo}</span>`);
  if (r.ll) b.push(`<span class="bd cr">La Liste ${r.ll}</span>`);
  for (const x of r.xc || []) b.push(`<span class="bd ${x[0] === "michelin_award" ? "mi" : "cr"}">${esc(XC[x[0]][1] + " " + xcText(x))}</span>`);
  if (r.ot) b.push(`<span class="bd">OpenTable Top 100</span>`);
  if (r.B >= 90) b.push(`<span class="bd bz">Trending</span>`);
  if (r.nw && daysSince(r.fs) <= 183) b.push(`<span class="bd bz">New</span>`);
  if (r.$.cr && isGem(r)) b.push(`<span class="bd bz">Hidden gem</span>`);
  if (r.$.cr?.mixed) b.push(`<span class="bd warn">Mixed reviews</span>`);
  if (r.pa) b.push(`<span class="bd">Patio</span>`);
  if (isClassic(r)) b.push(`<span class="bd" title="${r.wy ? "Founded (Wikidata)" : "First DineSafe inspection on record"}">Since ${sinceYear(r)}</span>`);
  if (r.wk) b.push(`<span class="bd">Wikipedia</span>`);
  if (r.mk) b.push(`<span class="bd" title="AGCO manufacturer's licence at this address">${esc(r.mk.replace(" (OSM)", ""))}</span>`);
  if (r.byo) b.push(`<span class="bd" title="AGCO Bring-Your-Own Wine endorsement">BYOW</span>`);
  if (r.c6) b.push(`<span class="bd warn" title="Conditional pass in the last 6 months">⚠ Inspection</span>`);
  if (r.x12) b.push(`<span class="bd bad" title="Closed by DineSafe in the last 12 months">⛔ Closed by inspector (12 mo)</span>`);
  return b.join("");
}
function platformLine(r) {
  const L = LIVE.get(r.id);
  if (!L) return "";
  const out = [];
  if (L.google?.rating != null) out.push(`<span>★ ${L.google.rating.toFixed(1)} (${L.google.count.toLocaleString()}) · Google Maps</span>`);
  if (L.yelp?.rating != null) out.push(`<span>★ ${L.yelp.rating.toFixed(1)} (${L.yelp.count.toLocaleString()}) · Yelp</span>`);
  if (L.tripadvisor?.rating != null) out.push(`<span>● ${L.tripadvisor.rating.toFixed(1)} (${L.tripadvisor.count.toLocaleString()}) · Tripadvisor</span>`);
  return out.length ? `<div class="plat">${out.join("")}</div>` : "";
}
function card(r) {
  const s = r.$;
  const d = ME ? ` · ${dist(r).toFixed(1)} km` : "";
  const meta = [r.c.slice(0, 2).join(", ") || r.v, r.nb, r.$.price ? PRICE[r.$.price] + (s.priceEst ? " est." : "") : ""].filter(Boolean).map(esc).join(" · ");
  return `<li class="card" data-id="${esc(r.id)}" tabindex="0" aria-label="${esc(r.n)}, ${s.U == null ? "no score yet" : "score " + Math.round(s.U)}">
    ${ring(s.U)}
    <div class="row2"><h3>${esc(r.n)}</h3><p class="meta">${meta}${esc(d)}</p></div>
    <div class="row2"><div class="bars">${bar("Crowd", s.cr?.C, "var(--crowd)")}${bar("Critics", r.K, "var(--critic)")}${bar("Buzz", r.B, "var(--buzz)")}</div>
    <div class="badges">${badges(r)}</div>${platformLine(r)}</div>
    <label class="cmp" title="Add to compare"><input type="checkbox" data-cmp="${esc(r.id)}" ${CMP.has(r.id) ? "checked" : ""} aria-label="Compare ${esc(r.n)}"></label>
  </li>`;
}
function renderList() {
  const n = VIEW.length, scoredN = VIEW.filter((r) => r.$.U != null).length;
  $("#count").textContent = `${n.toLocaleString()} places · ${scoredN.toLocaleString()} with a score`;
  $("#list").innerHTML = n ? VIEW.slice(0, PAGE).map(card).join("") : `<li class="empty">Nothing matches these filters. Try removing one, or press Reset.</li>`;
  $("#more").hidden = PAGE >= n;
}

// ---------------------------------------------------------------------------------------- filters UI
function counts(key) { const c = {}; for (const r of ALL) for (const v of [].concat(r[key] || [])) c[v] = (c[v] || 0) + 1; return c; }
let CUIS = {}, NBS = [];
function chipGroup(name, items, sel, fmt = (x) => x) {
  return `<div class="chips">${items.map(([v, n]) => `<button type="button" class="chip" data-multi="${name}" data-v="${esc(v)}" aria-pressed="${sel.includes(v)}">${esc(fmt(v))}${n != null ? ` <small>${n.toLocaleString()}</small>` : ""}</button>`).join("")}</div>`;
}
function toggle(key, label, n) { return `<button type="button" class="chip" data-bool="${key}" aria-pressed="${!!F[key]}">${esc(label)}${n != null ? ` <small>${n.toLocaleString()}</small>` : ""}</button>`; }
function renderFilters() {
  const c = (pred) => ALL.filter(pred).length;
  const cuis = Object.entries(CUIS).sort((a, b) => b[1] - a[1]);
  const live = LIVE_OK ? "" : `<p class="note">Needs live crowd ratings (Phase 2 server with API keys).</p>`;
  $("#filterBody").innerHTML = `
  <fieldset><legend>Your weights</legend>
    <div class="slider"><label for="wC">Crowd</label><input id="wC" type="range" min="0" max="100" value="${W.crowd}" data-w="crowd"><span>${W.crowd}</span></div>
    <div class="slider"><label for="wK">Critics</label><input id="wK" type="range" min="0" max="100" value="${W.critic}" data-w="critic"><span>${W.critic}</span></div>
    <div class="slider"><label for="wB">Buzz</label><input id="wB" type="range" min="0" max="100" value="${W.buzz}" data-w="buzz"><span>${W.buzz}</span></div>
    <p class="note">Missing parts are skipped, not counted as zero. ${LIVE_OK ? "" : "Without live ratings the score uses critics and buzz only (“Open-data score”)."}</p></fieldset>
  <fieldset><legend>When</legend>
    <div class="chips">
      <button type="button" class="chip" data-open="" aria-pressed="${!F.open}">Any time</button>
      <button type="button" class="chip" data-open="now" aria-pressed="${F.open === "now"}">Open now</button>
      <button type="button" class="chip" data-open="at" aria-pressed="${F.open === "at"}">Open at…</button>
    </div>
    ${F.open === "at" ? `<div class="slider" style="grid-template-columns:1fr 1fr"><select id="day" aria-label="Day"><option value="-1">Today</option>${["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].map((d, i) => `<option value="${i}" ${F.day === i ? "selected" : ""}>${d}</option>`).join("")}</select><input id="at" type="time" value="${esc(F.at)}" aria-label="Time"></div>` : ""}
    <div class="chips">${toggle("knownHours", "Only places with known hours", c((r) => r.hrs))}${toggle("late", "Late night (open to 11pm+)")}</div>
    <p class="note">Hours come from OpenStreetMap and cover ${c((r) => r.hrs).toLocaleString()} places; unknown hours are kept unless you tick the box.</p></fieldset>
  <fieldset><legend>Where</legend>
    <select id="nb" aria-label="Neighbourhood"><option value="">All 158 neighbourhoods</option>${NBS.map((n) => `<option ${F.nb === n ? "selected" : ""}>${esc(n)}</option>`).join("")}</select>
    <div class="chips">${[0, 0.5, 1, 2, 5].map((d) => `<button type="button" class="chip" data-dist="${d}" aria-pressed="${F.dist === d}">${d ? d + " km" : "Any distance"}</button>`).join("")}</div>
    ${ME ? "" : `<p class="note">Distance needs “Near me”.</p>`}
    <div class="chips">${toggle("station", "≤ 10 min walk to subway/LRT", c((r) => r.sm <= 10))}${toggle("bike", "≤ 5 min walk to Bike Share", c((r) => r.bkm <= 5))}</div></fieldset>
  <fieldset><legend>Cuisine</legend>${chipGroup("cuisines", cuis, F.cuisines)}</fieldset>
  <fieldset><legend>Type</legend>${chipGroup("venue", Object.entries(counts("v")).sort((a, b) => b[1] - a[1]), F.venue, (v) => ({ restaurant: "Restaurant", cafe: "Café", bar: "Bar & pub", bakery: "Bakery", dessert: "Dessert", fast_food: "Fast food" }[v] || v))}</fieldset>
  <fieldset><legend>Price</legend>${chipGroup("price", [1, 2, 3, 4].map((p) => [p, null]), F.price, (p) => PRICE[p])}<p class="note">Estimated from venue type and critic lists until live Google price levels are available.</p></fieldset>
  <fieldset><legend>Diet</legend>${chipGroup("diet", ["vegetarian", "vegan", "halal", "gluten_free", "kosher"].map((d) => [d, c((r) => r.d.includes(d))]), F.diet, (d) => d.replace("_", "-"))}</fieldset>
  <fieldset><legend>Features</legend><div class="chips">
    ${toggle("patio", "Patio", c((r) => r.pa))}${toggle("res", "Takes reservations", c((r) => ["yes", "recommended", "required"].includes(r.res)))}
    ${toggle("groups", "Groups (30+ seats)", c((r) => r.g30))}${toggle("kids", "Kids", c((r) => r.kid))}
    ${toggle("dogs", "Dogs", c((r) => ["yes", "outside", "leashed"].includes(r.dog)))}${toggle("wc", "Wheelchair access", c((r) => ["yes", "limited"].includes(r.wc)))}
    ${toggle("alc", "Alcohol (incl. AGCO licence)", c(isAlc))}${toggle("byow", "Bring your own wine", c((r) => r.byo))}
    ${toggle("maker", "Brewery, winery or distillery", c((r) => r.mk))}${toggle("takeaway", "Takeaway", c((r) => ["yes", "only"].includes(r.tk)))}
    ${toggle("delivery", "Delivery", c((r) => ["yes", "only"].includes(r.dl)))}${toggle("wifi", "Wi-Fi", c((r) => r.wf === "yes"))}</div>
    <p class="note">Counts show how many places have the attribute in open data. OpenStreetMap coverage is partial, so a missing tag means “unknown”, not “no”.</p></fieldset>
  <fieldset><legend>Critics, buzz & discovery</legend><div class="chips">
    ${toggle("michelin", "Michelin", c((r) => r.mi))}${toggle("critic", "Any critic list", c((r) => r.K != null || r.ot))}
    ${toggle("isNew", "New (≤ 6 months)", c((r) => r.nw && daysSince(r.fs) <= 183))}${toggle("trending", "Trending", c((r) => r.B >= 90))}
    ${toggle("gem", "Hidden gems")}${toggle("classic", "Long-standing (since 2010 or earlier)", c(isClassic))}${toggle("wiki", "Has a Wikipedia article", c((r) => r.wk))}</div>${live}</fieldset>
  <fieldset><legend>Health inspections & chains</legend><div class="chips">
    ${toggle("hideWarn", "Hide ⚠ conditional pass (6 mo)", c((r) => r.c6))}${toggle("hideClosed", "Hide ⛔ closed by inspector (12 mo)", c((r) => r.x12))}
    ${toggle("hideChains", "Hide chains", c((r) => r.ch))}</div></fieldset>
  <fieldset><legend>Minimum confidence</legend><div class="chips">${["", "medium", "high"].map((v) => `<button type="button" class="chip" data-conf="${v}" aria-pressed="${F.minConf === v}">${v || "Any"}</button>`).join("")}</div></fieldset>`;
}
function renderFilterCount() {
  const d = DEF(); let n = 0;
  for (const k of Object.keys(d)) if (!["at", "day", "preset", "q"].includes(k) && JSON.stringify(F[k]) !== JSON.stringify(d[k])) n++;
  $("#fcount").hidden = !n; $("#fcount").textContent = n;
  document.querySelectorAll(".presets [data-preset]").forEach((b) => b.setAttribute("aria-pressed", F.preset === b.dataset.preset));
}

const PRESETS = {
  tonight: () => ({ open: "at", at: "19:00", day: -1, venue: ["restaurant"] }),
  lunch: () => ({ open: "at", at: "12:30", day: -1, venue: ["restaurant", "cafe", "fast_food"] }),
  brunch: () => ({ cuisines: ["Breakfast & Brunch", "Diner"], open: "at", at: "11:00", day: 0 }),
  late: () => ({ late: true }),
  critics: () => ({ critic: true }),
  new: () => ({ isNew: true }),
  patio: () => ({ patio: true }),
  classics: () => ({ classic: true }),
};

// ---------------------------------------------------------------------------------------- map
function initMap() {
  if (!window.maplibregl) { $("#map").innerHTML = `<p class="empty">Map library unavailable — the list view has everything.</p>`; return; }
  const dark = matchMedia("(prefers-color-scheme: dark)").matches && document.documentElement.dataset.theme !== "light";
  MAP = new maplibregl.Map({
    container: "map", attributionControl: false, center: [-79.39, 43.70], zoom: 10.3, minZoom: 9, maxZoom: 18,
    style: { version: 8, sources: {
      nb: { type: "geojson", data: "data/neighbourhoods.json" },
      pts: { type: "geojson", data: { type: "FeatureCollection", features: [] } },
      soon: { type: "geojson", data: { type: "FeatureCollection", features: [] } },
      osm: { type: "raster", tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"], tileSize: 256, maxzoom: 19, attribution: "© OpenStreetMap contributors" } },
      layers: [
        { id: "bg", type: "background", paint: { "background-color": dark ? "#151413" : "#efebe4" } },
        { id: "osm", type: "raster", source: "osm", layout: { visibility: "none" }, paint: { "raster-opacity": dark ? 0.55 : 0.9, "raster-saturation": -0.6 } },
        { id: "nb-fill", type: "fill", source: "nb", paint: { "fill-color": dark ? "#1f1d1b" : "#ffffff", "fill-opacity": ["case", ["boolean", ["feature-state", "sel"], false], 0.2, 0.75] } },
        { id: "nb-line", type: "line", source: "nb", paint: { "line-color": dark ? "#3a3632" : "#d6cfc4", "line-width": 0.8 } },
        { id: "pts", type: "circle", source: "pts", paint: {
          "circle-radius": ["interpolate", ["linear"], ["zoom"], 9, ["case", [">=", ["get", "s"], 0], 2.6, 1.2], 14, ["case", [">=", ["get", "s"], 0], 7, 4], 17, 10],
          "circle-color": ["step", ["get", "s"], "#a39d95", 0, "#f6c2ad", 60, "#f08f6e", 70, "#e0573a", 80, "#b8321a", 90, "#7f1d0e"],
          "circle-stroke-color": dark ? "#121110" : "#ffffff", "circle-stroke-width": ["interpolate", ["linear"], ["zoom"], 10, 0.2, 14, 1] } },
        { id: "soon", type: "circle", source: "soon", layout: { visibility: "none" }, paint: {
          "circle-radius": ["interpolate", ["linear"], ["zoom"], 9, 3.5, 14, 8], "circle-color": dark ? "#56b4e9" : "#0072b2",
          "circle-stroke-color": "#ffffff", "circle-stroke-width": 1.5 } },
      ] },
  });
  MAP.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-left");
  MAP.addControl(new maplibregl.AttributionControl({ compact: true, customAttribution: "Boundaries: City of Toronto (OGL)" }));
  const pop = new maplibregl.Popup({ closeButton: false, offset: 8 });
  MAP.on("mousemove", "pts", (e) => { MAP.getCanvas().style.cursor = "pointer"; const p = e.features[0].properties; pop.setLngLat(e.lngLat).setHTML(`<b>${esc(p.n)}</b><br>${p.s >= 0 ? "Score " + p.s : "No score yet"}`).addTo(MAP); });
  MAP.on("mouseleave", "pts", () => { MAP.getCanvas().style.cursor = ""; pop.remove(); });
  MAP.on("click", "pts", (e) => openDetail(e.features[0].properties.id));
  MAP.on("load", renderMap);
  MAP.on("load", renderSoon);
  MAP.on("click", "soon", (e) => { const p = e.features[0].properties; new maplibregl.Popup({ offset: 8 }).setLngLat(e.lngLat).setHTML(`<b>Opening soon${p.n ? ": " + esc(p.n) : ""}</b><br>${esc(p.a)}<br>${esc(p.src === "agco" ? "Liquor licence application · objections due " + (p.d || "?") : p.use + " · permit " + p.d)}`).addTo(MAP); });
  MAP.on("mouseenter", "soon", () => { MAP.getCanvas().style.cursor = "pointer"; });
  MAP.on("mouseleave", "soon", () => { MAP.getCanvas().style.cursor = ""; });
  const sl = $("#soonLayer");
  sl.onchange = () => { if (MAP.getLayer("soon")) MAP.setLayoutProperty("soon", "visibility", sl.checked ? "visible" : "none"); };
  const bm = $("#basemap");
  bm.checked = store.get("wse.basemap", false);   // OSM tiles: light personal use only (tile usage policy)
  const setBM = () => { if (!MAP.getLayer("osm")) return; MAP.setLayoutProperty("osm", "visibility", bm.checked ? "visible" : "none"); MAP.setPaintProperty("nb-fill", "fill-opacity", bm.checked ? 0.08 : 0.75); store.set("wse.basemap", bm.checked); };
  bm.onchange = setBM; MAP.on("load", setBM);
  $("#legend").innerHTML = [["#7f1d0e", "90+"], ["#b8321a", "80s"], ["#e0573a", "70s"], ["#f08f6e", "60s"], ["#f6c2ad", "<60"], ["#a39d95", "no score"]].map(([c, l]) => `<span><i style="background:${c}"></i>${l}</span>`).join("");
}
function renderSoon() {
  if (!MAP || !MAP.getSource("soon")) return;
  MAP.getSource("soon").setData({ type: "FeatureCollection", features: SOON.map((x) => ({ type: "Feature", geometry: { type: "Point", coordinates: [x.lo, x.la] }, properties: x })) });
}
function renderMap() {
  if (!MAP || !MAP.getSource("pts")) return;
  MAP.getSource("pts").setData({ type: "FeatureCollection", features: VIEW.map((r) => ({ type: "Feature", geometry: { type: "Point", coordinates: [r.lo, r.la] }, properties: { id: r.id, n: r.n, s: r.$.U == null ? -1 : Math.round(r.$.U) } })) });
}

// ---------------------------------------------------------------------------------------- detail
function why(r) {
  const s = r.$, bits = [];
  if (r.mi) bits.push(MICH[r.mi] + " 2026");
  if (r.na) bits.push(`#${r.na} on North America's 50 Best`);
  if (r.c1) bits.push(`#${r.c1} on Canada's 100 Best`);
  if (r.fo) bits.push(`#${r.fo} on Foodism's Toronto list`);
  for (const x of r.xc || []) bits.push(`${XC[x[0]][0]}: ${xcText(x)}${x[3] < 2026 ? ` (${x[3]})` : ""}`);
  if (s.cr) bits.push(`crowd ${Math.round(s.cr.C)} from ${s.cr.nEff.toLocaleString()} reviews`);
  if (r.n30) bits.push(`${r.n30} news mention${r.n30 > 1 ? "s" : ""} in 30 days`);
  if (r.nw && daysSince(r.fs) <= 365) bits.push(`first inspected ${r.fs} (new opening)`);
  if (Hours.isOpen(r.hrs) === true) bits.push("open now");
  if (r.pa) bits.push("has a patio");
  if (isClassic(r)) bits.push(`around since ${sinceYear(r)}`);
  if (r.pv) bits.push(`${r.pv.toLocaleString()} Wikipedia views in 30 days`);
  if (r.sm <= 10) bits.push(`${r.sm} min walk from ${r.st}`);
  return bits.length ? bits.join("; ") + "." : "No critic, buzz or live crowd signal yet: it's listed from open data only.";
}
function criticRows(r) {
  const rows = [];
  if (r.mi) rows.push(["MICHELIN Guide Toronto", MICH[r.mi], 2026]);
  if (r.na) rows.push(["North America's 50 Best", "#" + r.na, 2026]);
  if (r.c1) rows.push(["Canada's 100 Best", "#" + r.c1, 2026]);
  if (r.cn) rows.push(["Canada's Best New Restaurants", "#" + r.cn, 2026]);
  if (r.ll) rows.push(["La Liste", r.ll + " pts", 2025]);
  if (r.fo) rows.push(["Foodism Toronto", "#" + r.fo, 2026]);
  for (const x of r.xc || []) rows.push([XC[x[0]][0], xcText(x), x[3]]);
  if (r.ot) rows.push(["OpenTable Top 100 Canada (diner-voted)", "listed", 2026]);
  const links = Object.fromEntries((r.cl || []).map(([l, u]) => [l, u]));
  return rows.length ? `<table class="t"><tr><th>List</th><th>Distinction</th><th>Year</th></tr>${rows.map(([l, d, y]) => `<tr><td>${esc(l)}</td><td>${esc(d)}</td><td class="n">${y}</td></tr>`).join("")}</table>
    <p class="note">Sources: ${Object.entries(links).map(([l, u]) => `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(LISTS[l] || l)}</a>`).join(" · ")}</p>` : `<p class="note">Not on any critic list we track.</p>`;
}
function openDetail(id) {
  const r = ALL.find((x) => x.id === id); if (!r) return;
  const s = r.$, L = LIVE.get(r.id), q = encodeURIComponent(`${r.n} ${r.a || ""} Toronto`);
  const parts = [["Crowd", s.cr?.C, W.crowd, s.cr ? `90% interval ${r0(s.cr.lo)}–${r0(s.cr.hi)}` : LIVE_OK ? "no live rating found" : "needs live ratings (Phase 2)"],
    ["Critics", r.K, W.critic, r.K == null ? "not on a tracked list" : "best signal + breadth bonus, decayed by list age"],
    ["Buzz", r.B, W.buzz, r.B == null ? "no news, opening or list-entry signal" : Object.entries(r.bp || {}).map(([k, v]) => `${k.replace("_", " ")} z=${v.toFixed(2)}`).join(", ")]];
  const attrs = [["Patio", r.pa], ["Wheelchair", r.wc], ["Reservations", r.res], ["Takeaway", r.tk], ["Delivery", r.dl], ["Wi-Fi", r.wf], ["Drive-through", r.dt === "yes" ? "yes" : null],
    ["Alcohol", r.lq ? (r.lq === "tied house" ? "yes (AGCO licence, manufacturer's tied house)" : "yes (AGCO liquor licence)") : r.alc || (r.v === "bar" ? "yes (bar)" : null)],
    ["Bring your own wine", r.byo ? "yes (AGCO endorsement)" : null], ["Makes its own", r.mk], ["Dogs", r.dog], ["30+ seats", r.g30 ? "yes (City licence)" : null], ["Diet", r.d.join(", ")]].filter(([, v]) => v);
  const plat = L ? Object.entries(L).filter(([, v]) => v && v.rating != null).map(([p, v]) => `<tr><td>${{ google: "Google Maps", yelp: "Yelp", tripadvisor: "Tripadvisor" }[p]}</td><td class="n">${v.rating.toFixed(1)} ★</td><td class="n">${v.count.toLocaleString()} reviews</td><td>${v.url ? `<a href="${esc(v.url)}" target="_blank" rel="noopener">open</a>` : ""} ${p === "tripadvisor" ? "<small>(shown, not blended)</small>" : ""}</td></tr>`).join("") : "";
  $("#sheetBody").innerHTML = `
    <p class="meta">${esc([r.c.join(", ") || r.v, r.nb, r.$.price ? PRICE[r.$.price] + (s.priceEst ? " (est.)" : "") : ""].filter(Boolean).join(" · "))}</p>
    <h2 id="sheetTitle">${esc(r.n)}</h2>
    <p class="meta">${esc(r.a || "")}</p>
    <div class="big">${ring(s.U)}<div><b>${esc(s.label)}</b><br><span class="meta">Confidence: ${esc(s.conf)}</span><div class="badges">${badges(r)}</div></div></div>
    <p class="why"><b>Why this score:</b> ${esc(why(r))}</p>
    <table class="t"><tr><th>Part</th><th class="n">Score</th><th class="n">Weight</th><th>Notes</th></tr>${parts.map(([k, v, w, n]) => `<tr><td>${k}</td><td class="n">${r0(v)}</td><td class="n">${v == null ? "skipped" : w}</td><td>${esc(n)}</td></tr>`).join("")}</table>
    ${plat ? `<h3>Live ratings</h3><table class="t">${plat}</table><p class="note">Ratings fetched just now for this page and not stored. Each platform's own rating is shown as published.</p>` : ""}
    <h3>Critic lists</h3>${criticRows(r)}
    <h3>News & buzz</h3>${r.nl ? `<ul>${r.nl.map(([u, d, dt]) => `<li><a href="${esc(u)}" target="_blank" rel="noopener">${esc(d)}</a> <span class="meta">${esc(dt)}</span></li>`).join("")}</ul>` : `<p class="note">No tracked news mentions.</p>`}
    <h3>Health inspections (DineSafe)</h3>${r.hi ? `<table class="t"><tr><th>Date</th><th>Result</th><th class="n">Crucial</th><th class="n">Significant</th><th class="n">Minor</th></tr>${r.hi.slice().reverse().map(([d, st, c, sg, m]) => `<tr><td>${esc(d)}</td><td>${esc(st)}</td><td class="n">${c}</td><td class="n">${sg}</td><td class="n">${m}</td></tr>`).join("")}</table><p class="note">Inspections are a snapshot of food-safety compliance, not of food quality. <a href="https://www.toronto.ca/community-people/health-wellness-care/health-programs-advice/food-safety/dinesafe/" target="_blank" rel="noopener">City of Toronto DineSafe</a></p>` : `<p class="note">No DineSafe record linked.</p>`}
    <h3>Background</h3><dl class="kv">
      ${r.wy ? `<dt>Founded</dt><dd>${esc(r.wy)} <span class="meta">(Wikidata)</span></dd>` : ""}
      ${r.sy ? `<dt>Inspected since</dt><dd>${esc(r.sy)} <span class="meta">(DineSafe, records from 2001)</span></dd>` : ""}
      ${r.lsy ? `<dt>City licence since</dt><dd>${esc(r.lsy)} <span class="meta">(business licence)</span></dd>` : ""}
      ${r.et ? `<dt>Licensed as</dt><dd>${esc(r.et)}</dd>` : ""}
      ${r.wk ? `<dt>Wikipedia</dt><dd><a href="${esc(r.wk)}" target="_blank" rel="noopener">article</a>${r.pv != null ? ` · ${r.pv.toLocaleString()} views in 30 days` : ""}${r.tz != null ? ` · trend ${r.tz > 0 ? "+" : ""}${r.tz.toFixed(1)}σ` : ""}</dd>` : ""}
      ${r.bk ? `<dt>Bike Share</dt><dd>${esc(r.bk)} (~${r.bkm} min walk)</dd>` : ""}
      <dt>Rapid transit</dt><dd>${esc(r.st)} (~${r.sm} min walk)</dd></dl>
    <h3>Hours</h3>${r.hrs ? `<pre class="hrs">${esc(Hours.pretty(r.hrs))}</pre><p class="note">From OpenStreetMap; ${Hours.isOpen(r.hrs) === true ? "open now" : Hours.isOpen(r.hrs) === false ? "closed now" : "can't tell if open now"}.</p>` : `<p class="note">Unknown.</p>`}
    ${attrs.length ? `<h3>Details</h3><dl class="kv">${attrs.map(([k, v]) => `<dt>${k}</dt><dd>${esc(v === true ? "yes" : v)}</dd>`).join("")}</dl>` : ""}
    <h3>Links</h3><p>${r.web ? `<a href="${esc(r.web)}" target="_blank" rel="noopener">Website</a> · ` : ""}<a href="https://www.google.com/maps/search/?api=1&query=${q}" target="_blank" rel="noopener">Google Maps</a> · <a href="https://www.google.com/maps/dir/?api=1&destination=${r.la},${r.lo}" target="_blank" rel="noopener">Directions</a> · <a href="https://www.yelp.ca/search?find_desc=${encodeURIComponent(r.n)}&find_loc=${encodeURIComponent((r.a || "") + " Toronto")}" target="_blank" rel="noopener">Yelp</a>${r.ph ? ` · Phone ${esc(r.ph.replace(/(\d{3})(\d{3})(\d{4})/, "($1) $2-$3"))}` : ""}</p>
    <p class="note">Nearest rapid transit: ${esc(r.st)} (~${r.sm} min walk). Sources: ${esc((r.src || []).join(", "))}.</p>`;
  showSheet();
  if (MAP) MAP.easeTo({ center: [r.lo, r.la], zoom: Math.max(MAP.getZoom(), 14) });
}
let lastFocus = null;
function showSheet() { lastFocus = document.activeElement; $("#sheet").hidden = false; $("#closeSheet").focus(); }
function hideSheet() { $("#sheet").hidden = true; if (location.hash === "#about") history.replaceState(null, "", location.pathname); lastFocus?.focus?.(); }

// ---------------------------------------------------------------------------------------- compare / decide / about
function renderTray() {
  $("#compareTray").hidden = !CMP.size;
  $("#compareNames").textContent = [...CMP].map((id) => ALL.find((r) => r.id === id)?.n).join(" · ");
}
function openCompare() {
  const rs = [...CMP].map((id) => ALL.find((r) => r.id === id)).filter(Boolean);
  const row = (label, f) => `<tr><th>${label}</th>${rs.map((r) => `<td>${f(r)}</td>`).join("")}</tr>`;
  $("#sheetBody").innerHTML = `<h2 id="sheetTitle">Compare</h2><div class="scroll"><table class="t">
    <tr><th></th>${rs.map((r) => `<th>${esc(r.n)}</th>`).join("")}</tr>
    ${row("Score", (r) => `${r0(r.$.U)} <small class="meta">${esc(r.$.label)}</small>`)}${row("Crowd", (r) => r0(r.$.cr?.C))}${row("Critics", (r) => r0(r.K))}${row("Buzz", (r) => r0(r.B))}
    ${row("Confidence", (r) => esc(r.$.conf))}${row("Cuisine", (r) => esc(r.c.join(", ") || r.v))}${row("Price", (r) => (r.$.price ? PRICE[r.$.price] : "—") + (r.$.priceEst ? " est." : ""))}
    ${row("Neighbourhood", (r) => esc(r.nb))}${row("Lists", (r) => badges(r) || "—")}${row("Open now", (r) => ({ true: "yes", false: "no", null: "unknown" }[Hours.isOpen(r.hrs)]))}
    ${row("Patio", (r) => (r.pa ? "yes" : "—"))}${row("Last inspection", (r) => esc(r.ls ? `${r.ls} (${r.li})` : "—"))}${row("Transit", (r) => esc(`${r.sm} min to ${r.st}`))}
  </table></div>`;
  showSheet();
}
function decide() {
  const pool = VIEW.slice(0, 10);
  if (!pool.length) return;
  const w = pool.map((r) => (r.$.U ?? 50) ** 2), tot = w.reduce((a, b) => a + b, 0);
  let x = Math.random() * tot, pick = pool[0];
  for (let i = 0; i < pool.length; i++) { x -= w[i]; if (x <= 0) { pick = pool[i]; break; } }
  openDetail(pick.id);
  $("#sheetBody").insertAdjacentHTML("afterbegin", `<p class="live-bar"><b>Decided for you</b> from the top ${pool.length} matches (weighted by score²). Why this one: ${esc(why(pick))}</p>`);
}
function soonList(xs, title, note) {
  return xs.length ? `<h3>${esc(title)} (${xs.length})</h3><p class="note">${esc(note)}</p>
    <ol class="soon">${xs.map((x) => `<li><b>${esc(x.n || x.use)}</b> — ${esc(x.a)} <span class="meta">· ${esc(x.d || "")} · ${esc(x.st)}</span><br><span class="meta">${esc(x.desc)}</span></li>`).join("")}</ol>` : "";
}
function openSoon() {
  $("#sheetBody").innerHTML = `<h2 id="sheetTitle">Opening soon</h2>
    <p class="why">${SOON.length} early signs of an opening. Blue dots on the map.</p>
    ${soonList(SOON.filter((x) => x.src === "agco"), "New liquor licence applications (AGCO public notice)", "Applications for a new liquor sales licence in the City, open for public objections now.")}
    ${soonList(SOON.filter((x) => x.src !== "agco"), "Building permits", "Spaces with an active City building permit to become a restaurant, café or bakery, filed in the last 18 months, where no food premises has been inspected since.")}
    <p class="note">Sources: City of Toronto, Building Permits – Active Permits (OGL–Toronto), geocoded with the City's Address Points; AGCO Liquor Applications Undergoing Public Notice (Open Government Licence – Ontario). An application or permit is not a promise to open.</p>`;
  showSheet();
  if (MAP?.getLayer("soon")) { $("#soonLayer").checked = true; MAP.setLayoutProperty("soon", "visibility", "visible"); }
}
function hbars(rows, max, fmt = (v) => v.toLocaleString()) {
  max = max || Math.max(1, ...rows.map((r) => r[1]));
  return `<div class="hb">${rows.map(([l, v, note]) => `<span class="lbl" title="${esc(l)}">${esc(l)}</span><span class="trk"><i style="width:${(100 * v / max).toFixed(1)}%"></i></span><span class="num">${esc(fmt(v))}${note ? ` <small class="meta">${esc(note)}</small>` : ""}</span>`).join("")}</div>`;
}
const top = (obj, n) => Object.entries(obj).sort((a, b) => b[1] - a[1]).slice(0, n);
function openInsights() {
  const V = VIEW, n = V.length || 1, cnt = (f) => V.filter(f).length, pct = (k) => `${Math.round((100 * k) / n)}%`;
  const by = (key) => { const o = {}; for (const r of V) for (const v of [].concat(r[key] ?? [])) if (v != null) o[v] = (o[v] || 0) + 1; return o; };
  // new openings per month, last 24 months (first DineSafe inspection, no archive record)
  const months = []; const d0 = new Date(); d0.setDate(1);
  for (let i = 23; i >= 0; i--) { const d = new Date(d0.getFullYear(), d0.getMonth() - i, 1); months.push(`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`); }
  const nm = Object.fromEntries(months.map((m) => [m, 0]));
  for (const r of V) if (r.fs && r.fs.slice(0, 7) in nm) nm[r.fs.slice(0, 7)]++;
  const maxM = Math.max(1, ...Object.values(nm));
  // neighbourhood stats
  const nbAll = by("nb");
  const nbCrit = {}, nbWarn = {}, nbNew = {};
  for (const r of V) { if (!r.nb) continue; if (r.K != null) nbCrit[r.nb] = (nbCrit[r.nb] || 0) + 1; if (r.c6) nbWarn[r.nb] = (nbWarn[r.nb] || 0) + 1; if (r.nw) nbNew[r.nb] = (nbNew[r.nb] || 0) + 1; }
  const warnRate = Object.entries(nbAll).filter(([, v]) => v >= 40).map(([k, v]) => [k, Math.round((100 * (nbWarn[k] || 0)) / v)]).sort((a, b) => b[1] - a[1]).slice(0, 8);
  const decades = {}; for (const r of V) { const y = sinceYear(r); if (y < 9999) { const dd = y < 2005 ? "2001–2004" : y < 2010 ? "2005–09" : y < 2015 ? "2010–14" : y < 2020 ? "2015–19" : y < 2024 ? "2020–23" : "2024+"; decades[dd] = (decades[dd] || 0) + 1; } }
  const decOrder = ["2001–2004", "2005–09", "2010–14", "2015–19", "2020–23", "2024+"].filter((k) => decades[k]).map((k) => [k, decades[k]]);
  const wiki = V.filter((r) => r.pv).sort((a, b) => b.pv - a.pv).slice(0, 8).map((r) => [r.n, r.pv]);
  const scored = V.filter((r) => r.$.U != null).sort((a, b) => b.$.U - a.$.U).slice(0, 8).map((r) => [r.n, Math.round(r.$.U)]);
  const filtered = V.length !== ALL.length;
  $("#sheetBody").innerHTML = `<div class="ins"><h2 id="sheetTitle">Insights</h2>
  <p class="why">${filtered ? `For your current filters: <b>${V.length.toLocaleString()}</b> of ${ALL.length.toLocaleString()} places.` : `All ${ALL.length.toLocaleString()} places in the City of Toronto.`} Change the filters and reopen to compare.</p>
  <div class="kpis">
    <div class="kpi"><b>${cnt((r) => r.nw && daysSince(r.fs) <= 183).toLocaleString()}</b><span>new in the last 6 months</span></div>
    <div class="kpi"><b>${SOON.length}</b><span>opening soon (permits + liquor applications, citywide)</span></div>
    <div class="kpi"><b>${cnt((r) => r.K != null).toLocaleString()}</b><span>on a critic list</span></div>
    <div class="kpi"><b>${pct(cnt((r) => r.pa))}</b><span>have a patio</span></div>
    <div class="kpi"><b>${pct(cnt((r) => r.c6))}</b><span>⚠ conditional pass, 6 months</span></div>
    <div class="kpi"><b>${pct(cnt((r) => r.sm <= 10))}</b><span>≤ 10 min from subway/LRT</span></div>
  </div>
  <h3>New openings per month (first DineSafe inspection)</h3>
  <div class="cols" role="img" aria-label="New openings per month, last 24 months">${months.map((m) => `<i style="height:${(100 * nm[m] / maxM).toFixed(1)}%" title="${m}: ${nm[m]}"></i>`).join("")}</div>
  <div class="cols-x"><span>${months[0]}</span><span>${months[11]}</span><span>${months[23]}</span></div>
  <p class="note">The last month is partial. Places whose ID appears in the 2001–2023 DineSafe archive aren't counted as new.</p>
  <h3>Busiest neighbourhoods</h3>${hbars(top(nbAll, 10))}
  <h3>Most critic-listed neighbourhoods</h3>${Object.keys(nbCrit).length ? hbars(top(nbCrit, 8)) : `<p class="note">No critic-listed places in this selection.</p>`}
  <h3>Most new openings (12 months) by neighbourhood</h3>${Object.keys(nbNew).length ? hbars(top(nbNew, 8)) : `<p class="note">None in this selection.</p>`}
  <h3>Cuisine mix</h3>${hbars(top(by("c"), 12))}
  <h3>Highest share of ⚠ conditional passes (neighbourhoods with 40+ places)</h3>${warnRate.length ? hbars(warnRate, 100, (v) => v + "%") : `<p class="note">Not enough places in this selection.</p>`}
  <h3>How long they've been around (first inspection or founding year)</h3>${hbars(decOrder)}
  <h3>Top scores in this selection</h3>${scored.length ? hbars(scored, 100) : `<p class="note">No scored places.</p>`}
  <h3>Most-read on Wikipedia (last 30 days)</h3>${wiki.length ? hbars(wiki) : `<p class="note">No Wikipedia-linked places in this selection.</p>`}
  <p class="note">All figures are computed in your browser from the open data behind this dashboard.</p></div>`;
  showSheet();
}
function openAbout() {
  const st = META.critic_status || {};
  $("#sheetBody").innerHTML = `<div class="about"><h2 id="sheetTitle">About this dashboard</h2>
  <p>One place to decide where to eat in Toronto. Built ${esc(META.built)} from open data; ${(META.count || 0).toLocaleString()} food-service places inside the City of Toronto.</p>
  <h3>How the score works</h3><ul>
  <li><b>Crowd</b> (live only): each platform's rating is shrunk toward that platform's typical Toronto rating (Bayesian, by review count), turned into a z-score per platform, combined by inverse variance, then mapped to 0–100. Shown with a 90% interval.</li>
  <li><b>Critics</b>: the strongest listing (Michelin ★ 95, Bib 86, Recommended 78, N.A. 50 Best 94, Canada's 100 Best 70–95 by rank, La Liste ≥ 80, N.A. 50 Best Bars 90 / 80 for 51–100, Air Canada Best New 86, Canada's 50 Best Bars 68–88 by rank, Foodism 72) plus 2 points per extra list, decayed 15% per year of list age. No listing means <i>missing</i>, not zero.</li>
  <li><b>Buzz</b>: news momentum (last 30 days vs the 90-day rate, from GDELT and local food-media RSS), new openings (first DineSafe inspection within 6–12 months) and new critic entries.</li>
  <li><b>Unified</b> = weighted average of the parts that exist (default 60/30/10, adjustable). Without live ratings it is labelled <i>Open-data score</i>.</li>
  <li>Health inspections are not part of quality: they're shown as ⚠ / ⛔ badges with filters to hide them.</li></ul>
  <h3>Sources</h3><ul>
  <li>Overture Maps Places (release ${esc(META.overture_release || "")}; CDLA-Permissive-2.0 / Apache-2.0 by source; includes Foursquare-sourced records).</li>
  <li>© OpenStreetMap contributors, ODbL — cuisine, diet tags, hours, wheelchair, outdoor seating, reservations.</li>
  <li>City of Toronto open data (Open Government Licence – Toronto): DineSafe (inspections since ${esc(META.dinesafe_window_start)}), CaféTO, business licences (patio and seating conditions), 158 neighbourhoods, 25 wards, TTC GTFS.</li>
  <li>Critic facts entered by hand from public announcements: MICHELIN Guide Toronto & Region 2026, Canada's 100 Best 2026 (+ Best New), North America's 50 Best 2026, La Liste (2025 edition), OpenTable Top 100 Canada 2026, Foodism Toronto 2026, Canada's 50 Best Bars 2026, North America's 50 Best Bars 2026 (1–100), Air Canada's Best New Restaurants (2025 and 2026 Top 10), MICHELIN 2026 special awards. Only names, distinctions, ranks and years are stored.</li>
  <li>News: GDELT DOC 2.0 API and RSS headlines from Toronto food media — counts and links only, never article text.</li>
  <li>DineSafe historical archive 2001–2023 (“inspected since”, establishment type, and a stricter “new” flag), Building Permits – Active with Address Points (“opening soon”), Bike Share Toronto stations (all City of Toronto open data).</li>
  <li>AGCO open data (Open Government Licence – Ontario): liquor sales licences (licensed, Bring-Your-Own Wine endorsement), manufacturer licences (brewery, winery, distillery) and new liquor licence applications in public notice. ${(META.liquor_licensed || 0).toLocaleString()} places linked to a licence, ${(META.byow || 0).toLocaleString()} with BYOW.</li>
  <li>Wikidata (CC0) and Wikipedia page views (Wikimedia REST API): founding year, article link, and a page-view trend that stands in for Google Trends in the buzz score.</li></ul>
  <h3>Coverage and known gaps</h3><ul>
  <li>Critic rows linked to a place: ${st.linked || 0}; linked to several branches: ${st.ambiguous || 0}; outside the City: ${st.outside_city || 0}; not found in open data: ${st.unlinked || 0} (very new openings).</li>
  <li>Michelin 2026 “Recommended”: only the 11 new entries are included; the 54 returning ones weren't available from a public source we may use.</li>
  <li>Hours, wheelchair, dogs, kids, delivery, Wi-Fi and reservations come from OpenStreetMap and are patchy (only a handful of places are tagged for dogs or high chairs). Prices are estimates until live data is on.</li>
  <li>“New” means first DineSafe inspection in the window — an ownership change can also produce a new record.</li></ul>
  <h3>Limitations</h3><ul><li>Ratings reflect each platform's users and moderation, and can be gamed. Small counts are shrunk but still noisy.</li>
  <li>Critic lists cover a few hundred top-end places; most restaurants rely on crowd data.</li><li>Buzz favours distinctive names; generic names are excluded from news matching.</li>
  <li>DineSafe status is a snapshot of inspections, not a measure of food quality.</li><li>No live busyness, “trending on Google Maps”, TikTok or Instagram signals: no permitted API exists.</li></ul>
  <h3>Terms</h3><p>Not affiliated with Google, Yelp, Tripadvisor, OpenTable or Michelin. Live platform ratings (when enabled) are fetched on demand for a shortlist, shown with their attribution, and never stored; only platform IDs are kept. Tripadvisor ratings are shown beside the score, not blended into it.</p></div>`;
  showSheet();
}

// ---------------------------------------------------------------------------------------- live ratings (Phase 2)
async function probeLive() {
  try {
    const r = await fetch("api/status", { cache: "no-store" });
    if (!r.ok) return;
    const j = await r.json();
    PROVIDERS = j.providers || {};
    LIVE_OK = Object.values(PROVIDERS).some(Boolean);
    const bar = $("#liveBar");
    bar.hidden = false;
    bar.textContent = LIVE_OK ? `Live ratings on: ${Object.entries(PROVIDERS).filter(([, v]) => v).map(([k]) => k).join(", ")} — fetched for the top ${j.shortlist_n || 40} matches only, never stored.` : "Live ratings server found, but no API keys are set (see README).";
    if (LIVE_OK) apply();
  } catch { /* static hosting: Phase 1 only */ }
}
let liveBusy = false;
async function fetchLive(rows) {
  const ids = rows.map((r) => r.id).filter((id) => !LIVE.has(id));
  if (!ids.length || liveBusy) return;
  liveBusy = true;
  try {
    const res = await fetch("api/live", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ ids }) });
    const j = await res.json();
    for (const id of ids) LIVE.set(id, j.results?.[id] || {});
    if (j.note) $("#liveBar").textContent = j.note;
    annotate();
    VIEW.sort(SORTERS[SORT] || SORTERS.score);
    renderList(); renderMap();
  } catch (e) { $("#liveBar").textContent = "Live ratings unavailable right now."; }
  liveBusy = false;
}

// ---------------------------------------------------------------------------------------- events
function bind() {
  let t;
  $("#q").value = F.q;
  $("#q").addEventListener("input", (e) => { clearTimeout(t); t = setTimeout(() => { F.q = e.target.value.trim(); apply(); }, 180); });
  $("#searchForm").addEventListener("submit", (e) => e.preventDefault());
  $("#sort").value = SORT;
  $("#sort").addEventListener("change", (e) => { SORT = e.target.value; apply(); });
  $("#more").addEventListener("click", () => { PAGE += 40; renderList(); if (LIVE_OK) fetchLive(VIEW.slice(PAGE - 40, PAGE)); });
  const drawer = $("#drawer");
  $("#filtersBtn").addEventListener("click", () => { drawer.hidden = !drawer.hidden; $("#filtersBtn").setAttribute("aria-expanded", !drawer.hidden); if (!drawer.hidden) { renderFilters(); $("#closeDrawer").focus(); } });
  $("#closeDrawer").addEventListener("click", () => { drawer.hidden = true; $("#filtersBtn").setAttribute("aria-expanded", "false"); $("#filtersBtn").focus(); });
  drawer.addEventListener("click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    if (b.dataset.multi) { const k = b.dataset.multi, raw = b.dataset.v, v = k === "price" ? Number(raw) : raw; F[k] = F[k].includes(v) ? F[k].filter((x) => x !== v) : [...F[k], v]; }
    else if (b.dataset.bool) F[b.dataset.bool] = !F[b.dataset.bool];
    else if ("open" in b.dataset) F.open = b.dataset.open;
    else if ("dist" in b.dataset) F.dist = Number(b.dataset.dist);
    else if ("conf" in b.dataset) F.minConf = b.dataset.conf;
    else return;
    F.preset = ""; apply(); renderFilters();
  });
  drawer.addEventListener("input", (e) => {
    if (e.target.dataset.w) { W[e.target.dataset.w] = Number(e.target.value); e.target.nextElementSibling.textContent = e.target.value; clearTimeout(t); t = setTimeout(apply, 120); }
  });
  drawer.addEventListener("change", (e) => {
    if (e.target.id === "nb") F.nb = e.target.value;
    else if (e.target.id === "at") F.at = e.target.value;
    else if (e.target.id === "day") F.day = Number(e.target.value);
    else return;
    apply();
  });
  document.querySelector(".presets").addEventListener("click", (e) => {
    const p = e.target.closest("[data-preset]")?.dataset.preset; if (!p) return;
    F = Object.assign(DEF(), { q: F.q }, p === "reset" || F.preset === p ? {} : PRESETS[p](), { preset: p === "reset" || F.preset === p ? "" : p });
    if (p === "critics") SORT = "critic"; else if (p === "new") SORT = "new"; else if (SORT === "critic" || SORT === "new") SORT = "score";
    $("#sort").value = SORT; apply(); if (!$("#drawer").hidden) renderFilters();
  });
  const list = $("#list");
  list.addEventListener("click", (e) => {
    const cb = e.target.closest("[data-cmp]");
    if (cb) { const id = cb.dataset.cmp; if (cb.checked) { if (CMP.size >= 3) { cb.checked = false; return; } CMP.add(id); } else CMP.delete(id); renderTray(); return; }
    if (e.target.closest(".cmp")) return;
    const c = e.target.closest(".card"); if (c) openDetail(c.dataset.id);
  });
  list.addEventListener("keydown", (e) => { if ((e.key === "Enter" || e.key === " ") && e.target.classList.contains("card")) { e.preventDefault(); openDetail(e.target.dataset.id); } });
  list.addEventListener("mouseover", (e) => { const c = e.target.closest(".card"); if (c && MAP?.getSource("pts")) { const r = ALL.find((x) => x.id === c.dataset.id); if (r) hl(r); } });
  $("#closeSheet").addEventListener("click", hideSheet);
  $("#sheet").addEventListener("click", (e) => { if (e.target.id === "sheet") hideSheet(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") { if (!$("#sheet").hidden) hideSheet(); else if (!$("#drawer").hidden) $("#closeDrawer").click(); } });
  $("#compareGo").addEventListener("click", openCompare);
  $("#compareClear").addEventListener("click", () => { CMP.clear(); renderTray(); renderList(); });
  $("#decide").addEventListener("click", decide);
  $("#insightsBtn").addEventListener("click", openInsights);
  $("#soonBtn").addEventListener("click", openSoon);
  $("#aboutLink").addEventListener("click", (e) => { e.preventDefault(); history.replaceState(null, "", "#about"); openAbout(); });
  window.addEventListener("hashchange", () => { if (location.hash === "#about") openAbout(); });
  $("#nearMe").addEventListener("click", () => {
    if (!navigator.geolocation) { $("#nearMe").textContent = "Location unavailable"; return; }
    $("#nearMe").textContent = "Locating…";
    navigator.geolocation.getCurrentPosition((p) => {
      ME = { lat: p.coords.latitude, lon: p.coords.longitude }; $("#nearMe").textContent = "Near me ✓";
      if (!F.dist) F.dist = 2; SORT = "distance"; $("#sort").value = SORT; apply();
      MAP?.easeTo({ center: [ME.lon, ME.lat], zoom: 13.5 });
    }, () => { $("#nearMe").textContent = "Location blocked"; }, { timeout: 10000 });
  });
  const lay = $(".layout"); lay.dataset.view = "list";
  for (const [id, v] of [["#tabList", "list"], ["#tabMap", "map"]]) $(id).addEventListener("click", () => { lay.dataset.view = v; $("#tabList").setAttribute("aria-selected", v === "list"); $("#tabMap").setAttribute("aria-selected", v === "map"); if (v === "map") MAP?.resize(); });
}
let hlMarker = null;
function hl(r) { if (!window.maplibregl) return; if (!hlMarker) hlMarker = new maplibregl.Marker({ color: "#d9381e", scale: 0.7 }); hlMarker.setLngLat([r.lo, r.la]).addTo(MAP); }

// ---------------------------------------------------------------------------------------- boot
async function boot() {
  bind();
  initMap();
  try {
    const [res, meta, soon] = await Promise.all([fetch("data/restaurants.json"), fetch("data/meta.json").then((r) => r.json()).catch(() => ({})),
      fetch("data/opening_soon.json").then((r) => r.json()).catch(() => [])]);
    META = meta; SOON = soon; renderSoon();
    const total = Number(res.headers.get("content-length")) || 0;
    const reader = res.body.getReader(); const chunks = []; let got = 0;
    for (;;) { const { done, value } = await reader.read(); if (done) break; chunks.push(value); got += value.length; $("#sub").textContent = `Toronto · loading ${(got / 1e6).toFixed(1)}${total ? " of " + (total / 1e6).toFixed(1) : ""} MB of open data…`; }
    ALL = JSON.parse(new TextDecoder().decode(await new Blob(chunks).arrayBuffer()));
  } catch (e) { $("#sub").textContent = "Couldn't load the data file."; return; }
  for (const r of ALL) { r.c ||= []; r.d ||= []; }
  CUIS = counts("c"); NBS = [...new Set(ALL.map((r) => r.nb).filter(Boolean))].sort();
  $("#sub").textContent = `Toronto · ${ALL.length.toLocaleString()} places from open data · built ${META.built || ""}`;
  apply();
  if (location.hash === "#about") openAbout();
  probeLive();
}
boot();
}
