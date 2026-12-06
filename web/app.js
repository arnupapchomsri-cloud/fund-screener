"use strict";
const $ = s => document.querySelector(s);
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const has = v => typeof v === "number" && isFinite(v);
const fmt = (v, d = 2) => has(v) ? v.toLocaleString("en-US", {minimumFractionDigits: d, maximumFractionDigits: d}) : "–";
const pct = v => has(v) ? `<span class="${v > 0 ? "pos" : v < 0 ? "neg" : ""}">${fmt(v)}</span>` : "–";
const num = v => has(v) ? fmt(v) : "–";   // uncoloured: fees and volatility
const COLORS = ["#1c8a8f", "#d9822b", "#7b61c9", "#c4476b", "#4c8f3a", "#3977c4"];
const PERIODS = [["d1","1D"],["w1","1W"],["m1","1M"],["m3","3M"],["m6","6M"],["ytd","YTD"],["y1","1Y"],["y3","3Y p.a."],["y5","5Y p.a."],["y10","10Y p.a."]];
const FACETS = [["amc","บลจ."],["asset","ประเภทสินทรัพย์"],["region","ภูมิภาค"],["theme","ธีม"],["style","สไตล์"],["risk","ระดับความเสี่ยง"],["tax","ภาษี"],["hedge","ป้องกันค่าเงิน"],["div","ปันผล"]];
const COLS = [["code","กองทุน"],["amc","บลจ."],["risk","เสี่ยง"],["ter","TER %",1],["nav","NAV",1],["date","ณ วันที่"],["m1","1M",1],["ytd","YTD",1],["y1","1Y",1],["y3","3Y",1],["y5","5Y",1],["vol1","Vol 1Y",1],["mdd3","MDD 3Y",1],["aum","ขนาด (ลบ.)",1]];

let DATA, ROWS = [], BY = new Map(), MASTERS = {}, view = [], limit = 200;
let sort = {k: "aum", dir: -1};
const picked = new Map(FACETS.map(f => [f[0], new Set()]));
const selected = new Set();
const cache = new Map();

const store = {
  get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); return true; } catch { return false; } }
};
function load(url) {
  if (!cache.has(url)) cache.set(url, fetch(url).then(r => r.ok ? r.json() : null).catch(() => null));
  return cache.get(url);
}
const detail = r => load(`data/s/${r.pid}.json`);
async function navHistory(r) {
  const h = await load(`data/h/${r.k}.json`);
  if (!h) return null;
  let d = h.d0; const days = [d];
  for (const step of h.d) days.push(d += step);
  return {days, nav: h.nav, tri: h.tri || h.nav};
}
const EPOCH = 719163; // Python ordinal of 1970-01-01
const dstr = o => new Date((o - EPOCH) * 864e5).toISOString().slice(0, 10);

/* ---------- main table ---------- */
const values = (r, k) => [].concat(r[k] ?? []).filter(Boolean);
function matches(r, skip) {
  const q = $("#q").value.trim().toLowerCase();
  if (q) { if (!r._s.includes(q)) return false; }       // search reaches every class
  else {
    if ($("#prim").checked && !r.prim) return false;
    if ($("#retail").checked && !r.retail) return false;
  }
  const t = parseFloat($("#ter").value);
  if (has(t) && !(has(r.ter) && r.ter <= t)) return false;
  for (const [k, set] of picked) if (k !== skip && set.size && !values(r, k).some(v => set.has(v))) return false;
  return true;
}
function render() {
  view = ROWS.filter(r => matches(r));
  const {k, dir} = sort;
  view.sort((a, b) => {
    const x = a[k], y = b[k], nx = x == null || x === "", ny = y == null || y === "";
    if (nx || ny) return nx - ny;
    return (typeof x === "number" ? x - y : String(x).localeCompare(String(y))) * dir;
  });
  $("#count").textContent = `${view.length.toLocaleString()} จาก ${ROWS.length.toLocaleString()} share classes`;
  $("#thead").innerHTML = "<tr><th></th>" + COLS.map(c => `<th class="${c[2] ? "num" : ""}" data-k="${c[0]}">${c[1]}${sort.k === c[0] ? (sort.dir > 0 ? " ↑" : " ↓") : ""}</th>`).join("") + "</tr>";
  $("#tbody").innerHTML = view.slice(0, limit).map(r => `<tr>
    <td><input type="checkbox" data-sel="${r.k}" ${selected.has(r.k) ? "checked" : ""}></td>
    <td><button class="link code" data-open="${r.k}">${esc(r.code)}</button>${r.jump ? ' <span title="NAV มีการกระโดดผิดปกติ ตรวจสอบก่อนใช้">⚠</span>' : ""}<div class="name">${esc(r.nth || r.n)}</div></td>
    <td>${esc(r.amc)}</td><td>${esc(r.risk)}</td><td class="num">${fmt(r.ter)}</td><td class="num">${fmt(r.nav, 4)}</td>
    <td class="${r.old ? "neg" : ""}">${esc(r.date || "–")}</td>
    ${["m1","ytd","y1","y3","y5"].map(x => `<td class="num">${pct(r[x])}</td>`).join("")}<td class="num">${num(r.vol1)}</td><td class="num">${pct(r.mdd3)}</td>
    <td class="num">${has(r.aum) ? fmt(r.aum / 1e6, 0) : "–"}</td></tr>`).join("");
  $("#more").hidden = view.length <= limit;
  $("#nSel").textContent = selected.size;
}
function renderFacets() {
  const open = new Set([...document.querySelectorAll("#facets details[open]")].map(d => d.dataset.k));
  $("#facets").innerHTML = FACETS.map(([k, label]) => {
    const n = new Map();
    for (const r of ROWS) if (matches(r, k)) for (const v of values(r, k)) n.set(v, (n.get(v) || 0) + 1);
    for (const v of picked.get(k)) if (!n.has(v)) n.set(v, 0);
    const opts = [...n].sort((a, b) => b[1] - a[1]).map(([v, c]) =>
      `<label><input type="checkbox" data-f="${k}" value="${esc(v)}" ${picked.get(k).has(v) ? "checked" : ""}> ${esc(v)} <small>${c}</small></label>`).join("");
    return `<details data-k="${k}" ${open.has(k) ? "open" : ""}><summary>${label}${picked.get(k).size ? ` (${picked.get(k).size})` : ""}</summary><div class="opts">${opts}</div></details>`;
  }).join("");
}
const refresh = () => { limit = 200; render(); renderFacets(); };

function csv(name, rows) {
  const cell = v => {
    let s = String(v ?? "");
    if (typeof v === "string" && /^[=+\-@\t\r]/.test(s)) s = "'" + s;   // no spreadsheet formulas
    return `"${s.replace(/"/g, '""')}"`;
  };
  save(name, "﻿" + rows.map(r => r.map(cell).join(",")).join("\n"), "text/csv");
}
function save(name, text, type) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], {type}));
  a.download = name; a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

/* ---------- panel + charts ---------- */
function panel(title, html) {
  $("#ptitle").textContent = title; $("#pbody").innerHTML = html; $("#overlay").hidden = false;
}
function chart(series, unit = "") {
  series = series.filter(s => s.points.length > 1);
  if (!series.length) return '<p class="dim">ไม่มีข้อมูลพอสำหรับกราฟ</p>';
  const W = 900, H = 280, L = 56, B = 22;
  let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
  for (const s of series) for (const [x, y] of s.points) { x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); }
  if (y0 === y1) { y0 -= 1; y1 += 1; }
  const X = x => L + (x - x0) / (x1 - x0 || 1) * (W - L - 6), Y = y => 6 + (y1 - y) / (y1 - y0) * (H - B - 12);
  let g = "";
  for (let i = 0; i <= 4; i++) {
    const v = y0 + (y1 - y0) * i / 4, x = x0 + (x1 - x0) * i / 4;
    g += `<line x1="${L}" x2="${W}" y1="${Y(v)}" y2="${Y(v)}"/><text x="${L - 6}" y="${Y(v) + 4}" text-anchor="end">${fmt(v)}${unit}</text>`;
    g += `<text x="${X(x)}" y="${H - 4}" text-anchor="${i === 0 ? "start" : i === 4 ? "end" : "middle"}">${dstr(Math.round(x))}</text>`;
  }
  const lines = series.map((s, i) => {
    const step = Math.max(1, Math.floor(s.points.length / 600));
    const p = s.points.filter((_, j) => j % step === 0 || j === s.points.length - 1);
    return `<polyline fill="none" stroke="${COLORS[i % 6]}" stroke-width="1.6" points="${p.map(q => X(q[0]).toFixed(1) + "," + Y(q[1]).toFixed(1)).join(" ")}"/>`;
  }).join("");
  return `<svg viewBox="0 0 ${W} ${H}">${g}${lines}</svg><div class="legend">${series.map((s, i) => `<span><i style="background:${COLORS[i % 6]}"></i>${esc(s.name)}</span>`).join("")}</div>`;
}
const RANGES = [["3M",91],["6M",183],["1Y",365],["3Y",1096],["5Y",1826],["10Y",3653]];
const rangeButtons = active => `<div class="row">${RANGES.map(r => `<button class="btn ${r[1] === active ? "on" : ""}" data-range="${r[1]}">${r[0]}</button>`).join("")}</div>`;
// Cumulative % change for several total-return series, all starting on the same date.
function rebased(list, span) {
  list = list.filter(s => s.h);
  if (!list.length) return [];
  const end = Math.max(...list.map(s => s.h.days.at(-1)));
  const start = Math.max(end - span, ...list.map(s => s.h.days[0]));
  return list.map(s => {
    let base; const points = [];
    s.h.days.forEach((d, i) => { if (d >= start) { base ??= s.h.tri[i]; points.push([d, (s.h.tri[i] / base - 1) * 100]); } });
    return {name: s.name, points};
  });
}

/* ---------- fund detail ---------- */
const table = (head, rows) => `<div class="wide"><table><tr>${head.map((h, i) => `<th class="${i ? "num" : ""}">${h}</th>`).join("")}</tr>${rows.map(r => `<tr>${r.map((c, i) => `<td class="${i ? "num" : ""}">${c}</td>`).join("")}</tr>`).join("")}</table></div>`;
const masterInfo = r => MASTERS[r.mkey];
const safeUrl = u => /^https?:\/\//.test(u || "") ? u : "";

async function openFund(key, span = 365) {
  const r = BY.get(key);
  panel(`${r.code} · ${r.nth || r.n}`, '<p class="dim">กำลังโหลด…</p>');
  const [d, h] = await Promise.all([detail(r), navHistory(r)]);
  const c = d?.classes?.[r.cls] || {};
  const warn = [];
  if (r.old) warn.push(`NAV ล่าสุดคือ ${r.date} เก่ากว่ากองอื่นเกิน 14 วัน`);
  if (r.nodiv) warn.push("เป็น class จ่ายปันผลแต่ไม่พบประวัติปันผล ผลตอบแทนอาจต่ำกว่าจริง");
  if (r.jump) warn.push("NAV เคยเปลี่ยนเกิน 35% ในหนึ่งงวด อาจมีการแตกหน่วยหรือข้อมูลผิด");
  const periods = {"3 months":"m3","6 months":"m6","year to date":"ytd","1 year":"y1","3 years":"y3","5 years":"y5","10 years":"y10"};
  const off = c.official || {};
  const official = Object.entries(periods).filter(([p]) => Object.values(off).some(o => o[p] != null))
    .map(([p, k]) => [esc(p), pct(r[k]), ...["fund","bm","peer"].map(x => pct(off[x]?.[p]))]);
  const m = masterInfo(r);
  const bars = (title, obj) => obj ? `<h3>${title}</h3>${table(["", "%"], Object.entries(obj).sort((a, b) => b[1] - a[1]).map(([k, v]) => [esc(k), fmt(+v)]))}` : "";
  const fee = f => f ? `${fmt(f[0])} <small>(สูงสุด ${fmt(f[1])})</small>` : "–";
  const pf = d?.portfolio;
  $("#pbody").innerHTML = `
    <div>${[r.amc, r.asset, r.style, r.risk, r.tax, r.div, ...r.region, ...r.theme].filter(Boolean).map(t => `<span class="tag">${esc(t)}</span>`).join("")}</div>
    ${warn.map(w => `<div class="warn">${esc(w)}</div>`).join("")}
    <div class="row">
      <button class="btn" data-add="${r.k}">เพิ่มเข้าพอร์ต</button>
      <button class="btn" data-sel2="${r.k}">${selected.has(r.k) ? "เอาออกจากการเปรียบเทียบ" : "เลือกเปรียบเทียบ"}</button>
      <button class="btn" data-peers="${r.k}">หากองเทียบเคียง</button>
      ${safeUrl(c.factsheet) ? `<a href="${esc(c.factsheet)}" target="_blank" rel="noopener">Factsheet PDF</a>` : ""}
    </div>
    <h3>ผลตอบแทนจาก NAV ณ ${esc(r.date || "–")} (%)</h3>
    <div class="cards">${[...PERIODS, ["vol1","Vol 1Y"],["mdd1","MDD 1Y"],["mdd3","MDD 3Y"]].map(([k, l]) => `<div class="card"><small>${l}</small>${k === "vol1" ? num(r[k]) : pct(r[k])}</div>`).join("")}</div>
    <h3>ผลตอบแทนสะสม (บวกปันผลกลับ)</h3>${rangeButtons(span)}<div id="chart">${chart(rebased([{name: r.code, h}], span), "%")}</div>
    <h3>รายปีปฏิทิน (%)</h3>${table(["ปี", "%"], Object.entries(r.cal || {}).reverse().map(([y, v]) => [y, pct(v)]))}
    ${official.length ? `<h3>เทียบกับ factsheet ณ ${esc(c.perfAsof)} (%)</h3>${table(["ช่วง","คำนวณจาก NAV ล่าสุด","กองทุน","Benchmark","กลุ่มเดียวกัน"], official)}<small>คอลัมน์ NAV กับ factsheet คนละวันที่ จึงไม่ตรงกัน</small>` : ""}
    <h3>ค่าธรรมเนียม (% เก็บจริง)</h3>${table(["รายการ","%"], [["TER", fee(c.fees?.ter)], ["จัดการ", fee(c.fees?.mgmt)], ["ซื้อ", fee(c.fees?.front)], ["ขายคืน", fee(c.fees?.back)]])}
    ${c.stats ? `<h3>สถิติจาก factsheet</h3>${table(["", ""], Object.entries(c.stats).filter(e => e[1]).map(([k, v]) => [esc(k.replace(/_/g, " ")), esc(v)]))}` : ""}
    <h3>นโยบาย</h3><p>${esc(d?.policy)}</p>
    <p class="dim">Benchmark: ${esc(d?.benchmarks?.join(" + ") || "–")}<br>ป้องกันความเสี่ยงค่าเงิน: ${esc(d?.fxPolicy || "–")}<br>ISIN: ${esc(c.isin || "–")}</p>
    ${d?.alloc?.length ? `<h3>สัดส่วนสินทรัพย์</h3>${table(["สินทรัพย์","%"], d.alloc.map(a => [esc(a[0]), fmt(a[1])]))}` : ""}
    ${d?.top?.length ? `<h3>5 อันดับแรก (factsheet)</h3>${table(["หลักทรัพย์","%"], d.top.map(a => [esc(a[0]), fmt(a[1])]))}` : ""}
    ${pf?.rows?.length ? `<h3>พอร์ตเต็ม ณ ${esc(pf.asof)} (${pf.rows.length} จาก ${pf.count} รายการ)</h3>${table(["ผู้ออก / หลักทรัพย์","ประเภท","% NAV"], pf.rows.map(x => [esc(x[1] || x[3] || x[2]), esc(x[0]), fmt(x[4])]))}` : ""}
    ${r.feeder ? `<h3>กองแม่: ${esc(r.master)}</h3>${m ? bars("ประเทศ", m.country) + bars("กลุ่มธุรกิจ", m.sector) +
      `<p class="dim">Benchmark กองแม่: ${esc(m.benchmark || "–")} · ข้อมูล ณ ${esc(m.asof || "ไม่ระบุ")} ${safeUrl(m.source) ? `· <a href="${esc(m.source)}" target="_blank" rel="noopener">แหล่งที่มา</a>` : ""}</p>` : '<p class="dim">ยังไม่มีข้อมูลประเทศ/กลุ่มธุรกิจของกองแม่นี้</p>'}` : ""}
    ${c.dividends?.length ? `<h3>ปันผลล่าสุด</h3>${table(["วันปิดสมุด","บาท/หน่วย"], c.dividends.slice().reverse().map(x => [x[0], fmt(x[1], 4)]))}` : ""}`;
  $("#pbody").onclick = e => { const s = e.target.dataset.range; if (s) openFund(key, +s); };
}
// Same asset class, narrowed by the most specific tag that still leaves a few names.
function findPeers(key) {
  const r = BY.get(key);
  let pool = ROWS.filter(x => x.prim && x.retail && x.asset === r.asset && x.pid !== r.pid);
  for (const k of ["theme", "region"]) {
    const next = pool.filter(x => r[k].some(v => x[k].includes(v)));
    if (next.length >= 3) pool = next;
  }
  pool.sort((a, b) => (b.aum || 0) - (a.aum || 0));
  selected.clear(); [r, ...pool.slice(0, 5)].forEach(x => selected.add(x.k));
  render(); compareFunds();
}

// Annualised volatility and maximum drawdown over the last `span` days of a daily series.
function riskOf(h, span) {
  if (!h) return {};
  const from = h.days.at(-1) - span;
  if (h.days[0] > from + 10) return {};
  const v = h.tri.filter((_, i) => h.days[i] >= from);
  if (v.length < 30) return {};
  const r = v.slice(1).map((x, i) => x / v[i] - 1), mean = r.reduce((a, b) => a + b, 0) / r.length;
  const perYear = r.length * 365.25 / span;
  let peak = v[0], mdd = 0;
  for (const x of v) { peak = Math.max(peak, x); mdd = Math.min(mdd, x / peak - 1); }
  return {vol: Math.sqrt(r.reduce((a, b) => a + (b - mean) ** 2, 0) / (r.length - 1) * perYear) * 100, mdd: mdd * 100,
          ann: ((v.at(-1) / v[0]) ** (365 / span) - 1) * 100};
}

/* ---------- comparison engine: a column is a weighted list of funds ---------- */
// items: [[row, weight]] with weights in any positive unit
async function profile(name, items) {
  items = items.filter(([r, w]) => r && w > 0);
  const total = items.reduce((s, x) => s + x[1], 0) || 1;
  const col = {name, items, stat: {}, perf: {}, assets: {}, geo: {}, sect: {}, theme: {}, hold: {}, cover: {assets: 0, geo: 0, sect: 0, hold: 0}, hedge: {}, sec: {}};
  const avg = k => {
    let s = 0, w = 0;
    for (const [r, x] of items) if (has(r[k])) { s += r[k] * x; w += x; }
    return w ? {v: s / w, cover: w / total} : null;
  };
  for (const k of ["ter", "vol1", "mdd3"]) col.stat[k] = avg(k);
  for (const [k] of PERIODS) col.perf[k] = avg(k);
  const add = (o, k, v) => { o[k] = (o[k] || 0) + v; };
  const details = await Promise.all(items.map(([r]) => detail(r)));
  const combined = await series(items);
  col.risk1 = items.length === 1 ? {vol: items[0][0].vol1} : riskOf(combined, 365);
  col.risk3 = items.length === 1 ? {mdd: items[0][0].mdd3} : riskOf(combined, 1096);
  items.forEach(([r, raw], i) => {
    const w = raw / total, d = details[i], m = masterInfo(r);
    if (d?.alloc?.length) { col.cover.assets += w; for (const [n, v] of d.alloc) if (has(v)) add(col.assets, n, v * w); }
    let geo = m?.country;
    if (!geo && !r.feeder && r.region.join() === "Thailand") geo = {Thailand: 100};
    if (geo) { col.cover.geo += w; for (const [n, v] of Object.entries(geo)) add(col.geo, n, +v * w); }
    if (m?.sector) { col.cover.sect += w; for (const [n, v] of Object.entries(m.sector)) add(col.sect, n, +v * w); }
    for (const t of r.theme) add(col.theme, t, 100 * w);
    add(col.hedge, r.hedge || "ไม่ระบุ", 100 * w);
    for (const k of ["alpha", "tracking_error"]) {
      const v = parseFloat(d?.classes?.[r.cls]?.stats?.[k]);
      if (Number.isFinite(v)) { const o = col.sec[k] || (col.sec[k] = {s: 0, w: 0}); o.s += v * w; o.w += w; }
    }
    const pf = d?.portfolio?.rows;
    const lines = pf?.length ? pf.map(x => [`${x[1] || x[3] || x[2]} · ${x[0]}`, x[4]]) : (d?.top || []);
    if (lines.length) { col.cover.hold += w; for (const [n, v] of lines) if (has(v)) add(col.hold, n, v * w); }
  });
  return col;
}
const TABS = [["over","ภาพรวม"],["perf","ผลตอบแทน"],["assets","สินทรัพย์"],["geo","ประเทศ"],["sect","กลุ่มธุรกิจและธีม"],["hold","หลักทรัพย์ที่ถือ"]];
function compareHtml(cols, tab, base) {
  const head = ["", ...cols.map((c, i) => esc(c.name) + (i === base ? " (ฐาน)" : ""))];
  const diff = (v, i, b, show) => base == null || i === base || !has(v) || !has(b) ? show(v) : `${v - b >= 0 ? "+" : ""}${fmt(v - b)}`;
  const line = (label, vals, show = pct) => [esc(label), ...vals.map((v, i) => diff(v, i, vals[base], show))];
  const stat = (label, get, show) => line(label, cols.map(c => get(c)?.v), show);
  const weights = (key, title, cov) => {
    const names = new Set(cols.flatMap(c => Object.keys(c[key])));
    const top = [...names].sort((a, b) => Math.max(...cols.map(c => c[key][b] || 0)) - Math.max(...cols.map(c => c[key][a] || 0))).slice(0, 40);
    const rows = top.map(n => [esc(n), ...cols.map((c, i) => {
      const v = c[key][n] || 0;
      if (base == null || i === base) return fmt(v);
      const text = `${v - (cols[base][key][n] || 0) >= 0 ? "+" : ""}${fmt(v - (cols[base][key][n] || 0))}`;
      return cov && Math.abs(c.cover[cov] - cols[base].cover[cov]) > .15 ? `<span class="dim" title="ความครอบคลุมของข้อมูลต่างกันมาก">${text}*</span>` : text;
    })]);
    if (cov) rows.unshift(["<i>สัดส่วนที่มีข้อมูล</i>", ...cols.map(c => fmt(c.cover[cov] * 100, 0) + "%")]);
    return `<h3>${title}</h3>${rows.length ? table(head, rows) : '<p class="dim">ยังไม่มีข้อมูล</p>'}${base != null && cov ? "<small>* สัดส่วนข้อมูลต่างจากฐานมาก อย่าตีความส่วนต่างตรง ๆ</small>" : ""}`;
  };
  if (tab === "over") {
    const info = (label, k) => [label, ...cols.map(c => esc([...new Set(c.items.flatMap(([r]) => values(r, k)))].slice(0, 6).join(", ") || "–"))];
    return table(head, [info("บลจ.","amc"), info("ความเสี่ยง","risk"), info("ประเภท","asset"), info("กองแม่","master"),
      stat("TER %", c => c.stat.ter, num), stat("1Y %", c => c.perf.y1), line("Vol 1Y %", cols.map(c => c.risk1.vol), num), line("MDD 3Y %", cols.map(c => c.risk3.mdd))]) +
      "<small>Vol และ MDD ของพอร์ตคำนวณจาก NAV รายวันรวมทั้งพอร์ต ถ้าประวัติไม่ครบช่วงจะแสดง –</small>";
  }
  if (tab === "perf") return table(head, PERIODS.map(([k, l]) => stat(l, c => c.perf[k]))) +
    "<small>พอร์ต: ค่าเฉลี่ยถ่วงน้ำหนักเฉพาะกองที่มีข้อมูลในช่วงนั้น</small><h3>รายปีปฏิทิน (เฉพาะกองเดี่ยว)</h3>" +
    table(head, [...new Set(cols.flatMap(c => c.items.length === 1 ? Object.keys(c.items[0][0].cal || {}) : []))].sort().reverse()
      .map(y => line(y, cols.map(c => c.items.length === 1 ? c.items[0][0].cal?.[y] : null))));
  if (tab === "assets") return weights("assets", "สัดส่วนสินทรัพย์ (%)", "assets");
  if (tab === "geo") return weights("geo", "ประเทศ / ภูมิภาค (%)", "geo");
  if (tab === "sect") return weights("sect", "กลุ่มธุรกิจ (%)", "sect") + weights("theme", "ธีมจากชื่อกอง (% ของพอร์ต)");
  return weights("hold", "หลักทรัพย์ที่ถือ (%)", "hold");
}
async function showCompare(title, cols, opts = {}) {
  let tab = opts.tab || "over", span = 365, base = opts.base ?? null;
  const hs = await Promise.all(cols.map(async c => ({name: c.name, h: await series(c.items)})));
  const draw = () => {
    $("#pbody").innerHTML = `${opts.controls || ""}
      <h3>ผลตอบแทนสะสม</h3>${rangeButtons(span)}${chart(rebased(hs, span), "%")}
      <div class="row">${TABS.map(([k, l]) => `<button class="btn ${k === tab ? "on" : ""}" data-tab="${k}">${l}</button>`).join("")}</div>
      ${opts.diff ? `<label>แสดงส่วนต่างจาก <select id="base"><option value="">— ไม่ใช้ —</option>${cols.map((c, i) => `<option value="${i}" ${i === base ? "selected" : ""}>${esc(c.name)}</option>`).join("")}</select></label>` : ""}
      ${compareHtml(cols, tab, base)}
      <div class="row"><button class="btn" id="ccsv">Export CSV (แท็บนี้)</button></div>`;
    if ($("#base")) $("#base").onchange = e => { base = e.target.value === "" ? null : +e.target.value; draw(); };
    $("#ccsv").onclick = () => csv(`compare-${tab}.csv`, [...$("#pbody").querySelectorAll("table tr")].map(tr => [...tr.children].map(td => td.textContent)));
    opts.bind?.();
  };
  panel(title, ""); draw();
  $("#pbody").onclick = e => {
    if (e.target.dataset.tab) { tab = e.target.dataset.tab; draw(); }
    if (e.target.dataset.range) { span = +e.target.dataset.range; draw(); }
  };
}
async function compareFunds() {
  const keys = [...selected].slice(0, 6);
  if (keys.length < 2) return panel("เปรียบเทียบกองทุน", "<p>ติ๊กเลือกกองในตารางอย่างน้อย 2 กอง (สูงสุด 6)</p>");
  panel("เปรียบเทียบกองทุน", '<p class="dim">กำลังโหลด…</p>');
  const cols = await Promise.all(keys.map(k => profile(BY.get(k).code, [[BY.get(k), 100]])));
  showCompare("เปรียบเทียบกองทุน", cols);
}
// Backtest: weights rebalanced daily, from the first date every holding has a NAV.
async function series(items) {
  const hs = await Promise.all(items.map(([r]) => navHistory(r)));
  if (!items.length || hs.some(h => !h)) return null;
  if (items.length === 1) return hs[0];
  const start = Math.max(...hs.map(h => h.days[0]));
  const days = [...new Set(hs.flatMap(h => h.days))].filter(d => d >= start).sort((a, b) => a - b);
  const total = items.reduce((s, x) => s + x[1], 0);
  const pos = hs.map(() => 0); let prev, v = 100; const tri = [];
  for (const d of days) {
    const now = hs.map((h, i) => { while (pos[i] + 1 < h.days.length && h.days[pos[i] + 1] <= d) pos[i]++; return h.tri[pos[i]]; });
    if (prev) v *= 1 + now.reduce((s, x, i) => s + (x / prev[i] - 1) * items[i][1] / total, 0);
    prev = now; tri.push(v);
  }
  return {days, tri};
}

/* ---------- portfolios (kept in this browser) ---------- */
let draft = store.get("draft", {name: "", items: []});     // items: [[key, weight, share-class code]]
const saved = () => store.get("portfolios", []);
const persist = () => store.set("draft", draft);
// Keys can shift when a scheme adds a class, so entries are matched by class code first.
const BYCODE = new Map();
const resolve = i => BYCODE.get(i[2]) || BY.get(i[0]);
const rowsOf = p => p.items.map(i => [resolve(i), +i[1]]).filter(x => x[0]);
const validPortfolio = p => p && typeof p.name === "string" && Array.isArray(p.items) && p.items.every(i => Array.isArray(i) && typeof i[0] === "string" && has(+i[1]));
function addToPortfolio(key) {
  const r = BY.get(key);
  if (!draft.items.some(i => resolve(i) === r)) draft.items.push([key, 10, r.code]);
  persist();
}
async function openPortfolio() {
  const list = saved(), items = rowsOf(draft);
  const total = items.reduce((s, x) => s + x[1], 0);
  panel("จำลองพอร์ต", `
    <div class="warn">พอร์ตเก็บในเบราว์เซอร์ของเครื่องนี้เท่านั้น ใช้ "ส่งออกไฟล์" หรือ "คัดลอกลิงก์" เพื่อสำรองหรือส่งให้ทีม</div>
    <div class="row"><input id="pname" placeholder="ชื่อพอร์ต" value="${esc(draft.name)}">
      <button class="btn" id="psave">บันทึก</button><button class="btn" id="pnew">พอร์ตใหม่</button>
      <button class="btn" id="plink">คัดลอกลิงก์</button><button class="btn" id="pexport">ส่งออกไฟล์</button>
      <label class="btn">นำเข้าไฟล์<input type="file" id="pimport" accept=".json" hidden></label></div>
    <div class="row"><input id="padd" list="codes" placeholder="พิมพ์รหัสกองแล้วกด Enter"><datalist id="codes">${ROWS.map(r => `<option value="${esc(r.code)}">`).join("")}</datalist>
      <button class="btn" id="pequal">น้ำหนักเท่ากัน</button><span class="${Math.abs(total - 100) > .01 ? "neg" : "dim"}">รวม ${fmt(total)}% (คำนวณโดยปรับเป็น 100%)</span></div>
    ${draft.items.map((i, n) => { const r = resolve(i); return `<div class="row"><input type="number" min="0" step="1" style="width:80px" data-w="${n}" value="${+i[1]}">% <b>${esc(r?.code || i[2] || i[0])}</b> <span class="dim">${esc(r?.nth || "ไม่พบกองนี้ในข้อมูลแล้ว")}</span><button class="link" data-del="${n}">ลบ</button></div>`; }).join("")}
    <div id="sim"></div>
    <h3>พอร์ตที่บันทึกไว้ (เลือกได้สูงสุด 4 เพื่อเปรียบเทียบ)</h3>
    ${list.map((p, n) => `<div class="row"><input type="checkbox" data-pick="${n}"> <b>${esc(p.name)}</b> <small>${p.items.length} กอง</small>
      <button class="link" data-load="${n}">เปิด</button><button class="link" data-copy="${n}">คัดลอก</button><button class="link" data-rm="${n}">ลบ</button></div>`).join("") || '<p class="dim">ยังไม่มี</p>'}
    <div class="row"><label><input type="checkbox" id="withDraft" checked> รวมพอร์ตที่กำลังแก้</label>
      <label><input type="checkbox" id="withSel"> รวมกองที่ติ๊กในตาราง</label><button class="btn" id="pcompare">เปรียบเทียบ</button></div>`);
  const again = () => { persist(); openPortfolio(); };
  $("#pname").oninput = e => { draft.name = e.target.value; persist(); };
  $("#psave").onclick = () => {
    if (!draft.name.trim() || !draft.items.length) return alert("ใส่ชื่อและเลือกกองก่อน");
    const next = saved().filter(p => p.name !== draft.name).concat([structuredClone(draft)]);
    if (!store.set("portfolios", next)) return alert("เบราว์เซอร์ไม่อนุญาตให้บันทึก");
    again();
  };
  $("#pnew").onclick = () => { draft = {name: "", items: []}; again(); };
  $("#pequal").onclick = () => { draft.items.forEach(i => i[1] = +(100 / draft.items.length).toFixed(2)); again(); };
  $("#padd").onchange = e => { const r = BYCODE.get(e.target.value.trim()); if (r) { addToPortfolio(r.k); openPortfolio(); } };
  $("#plink").onclick = async () => {
    const url = location.href.split("#")[0] + "#p=" + encodeURIComponent(JSON.stringify(draft));
    try { await navigator.clipboard.writeText(url); alert("คัดลอกแล้ว"); } catch { prompt("คัดลอกลิงก์นี้", url); }
  };
  $("#pexport").onclick = () => save("portfolios.json", JSON.stringify({portfolios: saved(), draft}, null, 1), "application/json");
  $("#pimport").onchange = async e => {
    try {
      const j = JSON.parse(await e.target.files[0].text());
      const incoming = [].concat(j.portfolios || []).filter(validPortfolio);
      if (!incoming.length) throw 0;
      const names = new Set(saved().map(p => p.name));
      incoming.forEach(p => { while (names.has(p.name)) p.name += " (นำเข้า)"; names.add(p.name); });
      store.set("portfolios", saved().concat(incoming)); openPortfolio();
    } catch { alert("ไฟล์ไม่ถูกต้อง"); }
  };
  $("#pbody").onclick = e => {
    const d = e.target.dataset;
    if (d.del != null) { draft.items.splice(+d.del, 1); again(); }
    if (d.load != null) { draft = structuredClone(saved()[+d.load]); again(); }
    if (d.copy != null) {
      const src = saved()[+d.copy], names = new Set(saved().map(p => p.name));
      let name = src.name + " (สำเนา)"; while (names.has(name)) name += " (สำเนา)";
      store.set("portfolios", saved().concat([{...structuredClone(src), name}])); openPortfolio();
    }
    if (d.rm != null && confirm("ลบพอร์ตนี้?")) { store.set("portfolios", saved().filter((_, n) => n !== +d.rm)); openPortfolio(); }
    if (d.range) simulate(+d.range);
  };
  document.querySelectorAll("[data-w]").forEach(el => el.onchange = () => { draft.items[+el.dataset.w][1] = Math.max(0, +el.value || 0); again(); });
  $("#pcompare").onclick = async () => {
    const chosen = [...document.querySelectorAll("[data-pick]:checked")].map(el => saved()[+el.dataset.pick]).map(p => [p.name, rowsOf(p)]);
    if ($("#withDraft").checked && items.length) chosen.unshift([(draft.name || "พอร์ตที่กำลังแก้"), items]);
    if ($("#withSel").checked) selected.forEach(k => chosen.push([BY.get(k).code, [[BY.get(k), 100]]]));
    if (chosen.length < 2) return alert("เลือกอย่างน้อย 2 รายการ");
    const cols = await Promise.all(chosen.slice(0, 4).map(c => profile(...c)));
    showCompare("เปรียบเทียบพอร์ต", cols, {diff: true, base: 0});
  };
  simulate(365);
}
async function simulate(span) {
  const items = rowsOf(draft).filter(x => x[1] > 0), el = $("#sim");
  if (!el) return;
  if (!items.length) return void (el.innerHTML = "");
  const [col, h] = await Promise.all([profile(draft.name || "พอร์ต", items), series(items)]);
  const rf = store.get("rf", 2);
  const r1 = riskOf(h, 365), r3 = riskOf(h, 1096);
  const sharpe = o => has(o?.vol) && o.vol > 0 ? (o.ann - rf) / o.vol : null;
  const secAvg = k => col.sec[k] ? col.sec[k].s / col.sec[k].w : null;
  const secCov = k => col.sec[k] ? col.sec[k].w : 0;
  const card = (l, o) => `<div class="card"><small>${l}</small>${pct(o?.v)}${o && o.cover < .999 ? `<small>มีข้อมูล ${fmt(o.cover * 100, 0)}%</small>` : ""}</div>`;
  const mix = (t, o, cov) => `<h3>${t}${cov != null ? ` <small>(มีข้อมูล ${fmt(cov * 100, 0)}%)</small>` : ""}</h3>${table(["", "%"], Object.entries(o).sort((a, b) => b[1] - a[1]).slice(0, 12).map(([k, v]) => [esc(k), fmt(v)]))}`;
  el.innerHTML = `<div class="cards"><div class="card"><small>TER</small>${num(col.stat.ter?.v)}</div>${PERIODS.slice(2).map(([k, l]) => card(l, col.perf[k])).join("")}<div class="card"><small>Vol 1Y</small>${num(col.risk1.vol)}</div><div class="card"><small>MDD 3Y</small>${pct(col.risk3.mdd)}</div>
    <div class="card"><small>Sharpe 1Y</small>${num(sharpe(r1))}</div><div class="card"><small>Sharpe 3Y</small>${num(sharpe(r3))}</div>
    <div class="card"><small>Alpha (ถ่วงน้ำหนัก)</small>${num(secAvg("alpha"))}${secCov("alpha") && secCov("alpha") < .999 ? `<small>มีข้อมูล ${fmt(secCov("alpha") * 100, 0)}%</small>` : ""}</div>
    <div class="card"><small>Tracking error (ถ่วงน้ำหนัก)</small>${num(secAvg("tracking_error"))}${secCov("tracking_error") && secCov("tracking_error") < .999 ? `<small>มีข้อมูล ${fmt(secCov("tracking_error") * 100, 0)}%</small>` : ""}</div></div>
    <div class="row"><label>Risk-free <input type="number" id="rf" step="0.1" style="width:70px" value="${rf}">% ต่อปี (ใช้คำนวณ Sharpe)</label></div>
    <small class="dim">Sharpe = (ผลตอบแทนต่อปี − Risk-free) ÷ ความผันผวน คำนวณจาก NAV ของพอร์ตที่ปรับน้ำหนักรายวัน · Alpha และ Tracking error เป็นค่าเฉลี่ยถ่วงน้ำหนักของตัวเลขที่แต่ละกองรายงานใน factsheet ไม่ใช่ค่าของพอร์ตจริงเทียบ benchmark</small>
    <h3>ทดสอบย้อนหลังจาก NAV (ปรับน้ำหนักทุกวัน)</h3>${rangeButtons(span)}${chart(rebased([{name: draft.name || "พอร์ต", h}], span), "%")}
    ${mix("การป้องกันค่าเงิน", col.hedge)}${mix("สินทรัพย์", col.assets, col.cover.assets)}${mix("ประเทศ", col.geo, col.cover.geo)}${mix("กลุ่มธุรกิจ", col.sect, col.cover.sect)}${mix("หลักทรัพย์รวมสูงสุด", col.hold, col.cover.hold)}`;
  $("#rf").onchange = e => { store.set("rf", Math.max(0, +e.target.value || 0)); simulate(span); };
}

/* ---------- start ---------- */
function bind() {
  let timer;
  $("#q").oninput = () => { clearTimeout(timer); timer = setTimeout(refresh, 200); };
  ["#prim", "#retail", "#ter"].forEach(s => $(s).onchange = refresh);
  $("#facets").onchange = e => { const s = picked.get(e.target.dataset.f); e.target.checked ? s.add(e.target.value) : s.delete(e.target.value); refresh(); };
  $("#clear").onclick = () => { $("#q").value = $("#ter").value = ""; picked.forEach(s => s.clear()); refresh(); };
  $("#thead").onclick = e => { const k = e.target.dataset.k; if (!k) return; sort = {k, dir: sort.k === k ? -sort.dir : ["code","amc","risk"].includes(k) ? 1 : -1}; render(); };
  $("#tbody").onclick = e => { if (e.target.dataset.open) openFund(e.target.dataset.open); };
  $("#tbody").onchange = e => { const k = e.target.dataset.sel; if (k) { e.target.checked ? selected.add(k) : selected.delete(k); $("#nSel").textContent = selected.size; } };
  $("#more").onclick = () => { limit += 200; render(); };
  $("#cmpBtn").onclick = compareFunds;
  $("#portBtn").onclick = openPortfolio;
  $("#csvBtn").onclick = () => {
    const keys = ["code","sch","nth","n","amc","asset","style","risk","tax","div","hedge","master","ter","nav","date",...PERIODS.map(p => p[0]),"vol1","mdd3","aum"];
    csv("funds.csv", [keys, ...view.map(r => keys.map(k => r[k] ?? ""))]);
  };
  $("#themeBtn").onclick = () => {
    const dark = document.documentElement.dataset.theme ? document.documentElement.dataset.theme === "dark" : matchMedia("(prefers-color-scheme:dark)").matches;
    document.documentElement.dataset.theme = dark ? "light" : "dark"; store.set("theme", document.documentElement.dataset.theme);
  };
  $("#railBtn").onclick = () => $("#rail").classList.toggle("open");
  $("main").addEventListener("click", () => $("#rail").classList.remove("open"));
  const close = () => { $("#overlay").hidden = true; $("#pbody").onclick = null; render(); };
  $("#pclose").onclick = close;
  $("#overlay").addEventListener("mousedown", e => { if (e.target.id === "overlay") close(); });
  addEventListener("keydown", e => { if (e.key === "Escape") close(); });
  // buttons inside the fund panel
  $("#pbody").addEventListener("click", e => {
    const d = e.target.dataset;
    if (d.add) { addToPortfolio(d.add); e.target.textContent = "เพิ่มแล้ว ✓"; }
    if (d.sel2) { selected.has(d.sel2) ? selected.delete(d.sel2) : selected.add(d.sel2); $("#nSel").textContent = selected.size; e.target.textContent = selected.has(d.sel2) ? "เลือกแล้ว ✓" : "เลือกเปรียบเทียบ"; }
    if (d.peers) findPeers(d.peers);
  });
}
(async function () {
  const theme = store.get("theme"); if (theme) document.documentElement.dataset.theme = theme;
  [DATA, MASTERS] = await Promise.all([load("data/funds.json"), load("data/masters.json")]);
  if (!DATA) return void ($("#asof").textContent = "โหลดข้อมูลไม่สำเร็จ");
  MASTERS ||= {};
  ROWS = DATA.rows;
  for (const r of ROWS) {
    r._s = [r.code, r.sch, r.n, r.nth, r.master].join(" ").toLowerCase();
    BY.set(r.k, r); BYCODE.set(r.code, r);
  }
  $("#asof").textContent = `NAV ล่าสุด ${DATA.asof} · factsheet ดึงเมื่อ ${DATA.factsheet || "–"} · อัปเดตเว็บ ${DATA.built}`;
  bind(); refresh();
  if (location.hash.startsWith("#p=")) {
    try {
      const p = JSON.parse(decodeURIComponent(location.hash.slice(3)));
      if (validPortfolio(p)) { draft = p; persist(); openPortfolio(); }
    } catch { /* ignore a broken link */ }
    history.replaceState(null, "", location.pathname);
  }
})();
