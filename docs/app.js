"use strict";
const $ = (id) => document.getElementById(id);
const TZ = "America/New_York";
const DAYS = ["Pazar", "Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi"];
const LS = { get(k) { try { return localStorage.getItem(k); } catch { return null; } },
             set(k, v) { try { localStorage.setItem(k, v); } catch { /* yok */ } } };
let D = null, INST = LS.get("inst") || "NQ", IS_LATEST = true;

// ---------------------------------------------------------------- yardımcılar
const isNum = (v) => typeof v === "number" && isFinite(v);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
function fmt(v, d = 2) { return isNum(v) ? v.toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d }) : "—"; }
function sfmt(v, d = 2, suf = "") { return isNum(v) ? (v > 0 ? "+" : "") + fmt(v, d) + suf : "—"; }
function cls(v, eps = 0) { return !isNum(v) ? "neu" : v > eps ? "pos" : v < -eps ? "neg" : "neu"; }
function dayName(iso) { const [y, m, d] = iso.split("-").map(Number); return DAYS[new Date(Date.UTC(y, m - 1, d)).getUTCDay()]; }
function shortDate(iso) { const [, m, d] = iso.split("-"); return `${d}.${m}`; }
function nyParts(date = new Date()) {
  const p = Object.fromEntries(new Intl.DateTimeFormat("en-CA", { timeZone: TZ, year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23" }).formatToParts(date).map((x) => [x.type, x.value]));
  return { date: `${p.year}-${p.month}-${p.day}`, time: `${p.hour}:${p.minute}:${p.second}` };
}
function nyOffsetMin(dateIso) {
  const probe = new Date(`${dateIso}T12:00:00Z`);
  const n = new Intl.DateTimeFormat("en-US", { timeZone: TZ, timeZoneName: "shortOffset" }).formatToParts(probe)
    .find((x) => x.type === "timeZoneName").value; // "GMT-5"
  const m = n.match(/GMT([+-]\d+)(?::(\d+))?/);
  return m ? Number(m[1]) * 60 + Math.sign(Number(m[1])) * Number(m[2] || 0) : -300;
}
function nyToDate(dateIso, hhmm) {
  const [y, mo, d] = dateIso.split("-").map(Number), [h, mi] = hhmm.split(":").map(Number);
  return new Date(Date.UTC(y, mo - 1, d, h, mi) - nyOffsetMin(dateIso) * 60000);
}
function countdown(ms) {
  if (ms <= 0) return "şimdi";
  const s = Math.floor(ms / 1000), h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), ss = s % 60;
  if (h >= 48) return `${Math.floor(h / 24)} gün`;
  return h ? `${h}s ${String(m).padStart(2, "0")}dk` : `${m}dk ${String(ss).padStart(2, "0")}sn`;
}
const KIND_PILL = (k) => k ? `<span class="pill ${["FOMC", "CPI", "NFP"].includes(k) ? "red" : "amber"}">${esc(k)}</span>` : "";
const inst = () => D.instruments?.[INST] || INST;

// ---------------------------------------------------------------- yükleme
async function getJSON(p) { const r = await fetch(p, { cache: "no-store" }); if (!r.ok) throw new Error(`${p}: ${r.status}`); return r.json(); }

async function init() {
  try {
    D = await getJSON("data/latest.json");
  } catch (e) {
    $("app").innerHTML = `<div class="card"><h2>Veri yok</h2><p class="muted">Henüz brifing üretilmemiş ya da yüklenemedi (${esc(e.message)}). GitHub Actions'taki “Daily brief” işini çalıştırın.</p></div>`;
    return;
  }
  try {
    const days = await getJSON("data/archive/index.json");
    $("archive").innerHTML = `<option value="latest">Son brifing</option>` +
      days.map((d) => `<option value="${d}">${d} ${dayName(d)}</option>`).join("");
  } catch { $("archive").classList.add("hidden"); }
  $("archive").onchange = async (e) => {
    const v = e.target.value;
    try { D = await getJSON(v === "latest" ? "data/latest.json" : `data/archive/${v}.json`); IS_LATEST = v === "latest"; render(); }
    catch (err) { alert("Yüklenemedi: " + err.message); }
  };
  render();
  tick(); setInterval(tick, 1000);
  setInterval(checkUpdate, 60000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) checkUpdate(); });
}
async function checkUpdate() {
  if (!IS_LATEST) return;
  try {
    const n = await getJSON("data/latest.json?t=" + Date.now());
    if (n.generated_at !== D.generated_at) { D = n; render(); }
  } catch { /* sessizce geç */ }
}

// ---------------------------------------------------------------- canlı saat + geri sayım
let NEXT = null;
function tick() {
  $("nyClock").textContent = nyParts().time;
  if (NEXT && $("nextCd")) $("nextCd").textContent = countdown(NEXT.at - Date.now());
  if (NEXT && NEXT.at < Date.now() - 60000) { NEXT = null; renderHero(); }
}
function findNext() {
  if (!IS_LATEST || !D.calendar) return null;
  const now = Date.now(), list = [];
  for (const r of [...(D.calendar.today || []), ...(D.calendar.week || [])])
    if (r.time && r.impact === "High") list.push({ at: new Date(r.ts).getTime(), title: r.title, kind: r.kind, date: r.date, time: r.time });
  for (const r of D.calendar.upcoming || [])
    list.push({ at: nyToDate(r.date, r.time).getTime(), title: r.title, kind: r.kind, date: r.date, time: r.time });
  return list.filter((x) => x.at > now - 60000).sort((a, b) => a.at - b.at)[0] || null;
}

// ---------------------------------------------------------------- render
function render() {
  $("dateText").textContent = `${D.date_text} · güncelleme ${D.generated_at.slice(11, 16)} NY`;
  renderBanner(); renderHero(); renderSummary(); renderTabs(); renderInst();
  renderBoard(); renderCOT(); renderCalendar(); renderRegime(); renderFed(); renderMacro(); renderStatus();
}
function renderInst() { renderExpected(); renderLevels(); renderSuperfib(); renderSeason(); renderEvents(); renderRegime(); }

function renderBanner() {
  const b = $("banner"), msgs = [];
  let kind = "info";
  if (D.sample) { msgs.push("ÖRNEK VERİ — bu sayfa rastgele üretilmiş test verisiyle doldu; gerçek rakamlar değildir."); kind = "warn"; }
  const todayNy = nyParts().date;
  if (IS_LATEST && D.date < todayNy && !D.sample && ![0, 6].includes(new Date(todayNy + "T12:00:00Z").getUTCDay())) { msgs.push(`Bu brifing ${D.date} tarihli; bugünkü çalışma henüz yapılmadı veya başarısız oldu.`); kind = "warn"; }
  if (IS_LATEST && D.date > todayNy) msgs.push(`Bu, ${D.date_text} için önceden hazırlanmış brifing.`);
  if (!IS_LATEST) msgs.push(`Arşiv görünümü: ${D.date_text}`);
  const st = D.calendar?.status;
  if (st && st.status !== "open") msgs.push(st.text);
  b.className = "banner " + kind + (msgs.length ? "" : " hidden");
  b.innerHTML = msgs.map(esc).join(" · ");
}

function renderHero() {
  const c = D.calendar, it = c?.intensity;
  const lvl = it?.level ?? 0, reds = (c?.today || []).filter((r) => r.impact === "High").length;
  $("heroDay").innerHTML = `<div class="k">Günün haber yoğunluğu</div>
    <div class="v ${it?.level == null ? "amb" : lvl >= 3 ? "neg" : lvl === 2 ? "amb" : "pos"}">${esc(it?.label || "—")}</div>
    <div class="s">${reds} kırmızı başlık · ${esc(c?.status?.text || "")}</div>
    <div class="dots">${[1, 2, 3].map((i) => `<i class="${i <= lvl ? "on" + lvl : ""}"></i>`).join("")}</div>`;

  const R = D.regime;
  if (R && R.label) {
    const col = R.label === "Risk-On" ? "pos" : R.label === "Risk-Off" ? "neg" : "amb";
    const boxes = R.components.map((x) => `<i style="background:${x.signal > 0 ? "var(--green)" : x.signal < 0 ? "var(--red)" : "var(--line2)"}"></i>`).join("");
    $("heroRegime").innerHTML = `<div class="k">Makro ortam</div><div class="v ${col}">${R.label} <span class="mono small muted">${sfmt(R.score, 0)}/${R.max}</span></div>
      <div class="gauge">${boxes}</div><div class="s">${R.components.filter((x) => x.signal > 0).length} olumlu · ${R.components.filter((x) => x.signal < 0).length} olumsuz · ${R.asof} kapanışı</div>`;
  } else $("heroRegime").innerHTML = `<div class="k">Makro ortam</div><div class="empty">Hesaplanamadı</div>`;

  NEXT = findNext();
  if (NEXT) {
    const today = NEXT.date === nyParts().date;
    $("heroNext").innerHTML = `<div class="k">Sıradaki kırmızı haber</div>
      <div class="v"><span class="mono" id="nextCd">${countdown(NEXT.at - Date.now())}</span></div>
      <div class="s">${KIND_PILL(NEXT.kind)} ${esc(NEXT.title)}</div>
      <div class="s mono">${today ? "Bugün" : dayName(NEXT.date) + " " + shortDate(NEXT.date)} ${NEXT.time} NY</div>`;
  } else {
    const nx = D.fed?.next;
    $("heroNext").innerHTML = `<div class="k">Sıradaki kırmızı haber</div><div class="v muted">—</div>
      <div class="s">${IS_LATEST ? "Takvimde yaklaşan kırmızı haber yok." : "Arşiv görünümü"}</div>
      ${nx ? `<div class="s">Sonraki FOMC: <span class="mono">${nx.date}</span>${nx.sep ? " · SEP" : ""}</div>` : ""}`;
  }
}

function renderSummary() {
  $("summary").innerHTML = (D.summary || []).map((s) => `<li>${esc(s)}</li>`).join("") || `<li class="muted">Özet üretilemedi.</li>`;
}

function renderTabs() {
  const keys = Object.keys(D.instruments || { NQ: 1, ES: 1, GC: 1 });
  if (!keys.includes(INST)) INST = keys[0];
  $("instTabs").innerHTML = keys.map((k) => `<button class="tab ${k === INST ? "on" : ""}" data-k="${k}">${esc(D.instruments?.[k] || k)}</button>`).join("");
  $("instTabs").querySelectorAll(".tab").forEach((b) => b.onclick = () => { INST = b.dataset.k; LS.set("inst", INST); renderTabs(); renderInst(); });
}

// ---------------------------------------------------------------- beklenen hareket
function renderExpected() {
  const e = D.expected?.[INST], el = $("expectedCard");
  if (!e) { el.innerHTML = `<h2>Beklenen hareket — ${esc(inst())}</h2><div class="empty">Veri yok.</div>`; return; }
  const dec = INST === "GC" ? 1 : 2, hasMid = !!e.levels_midnight;
  const rows = [];
  const L = e.levels, M = e.levels_midnight || [];
  [...L].reverse().forEach((l, i) => { const m = M[L.length - 1 - i]; rows.push(`<tr><td>+${l.k}σ</td><td class="up">${fmt(l.up, dec)}</td>${hasMid ? `<td class="up">${fmt(m?.up, dec)}</td>` : ""}</tr>`); });
  rows.push(`<tr class="ref"><td>Referans</td><td>${fmt(e.ref, dec)}</td>${hasMid ? `<td>${fmt(e.midnight_open, dec)}</td>` : ""}</tr>`);
  L.forEach((l, i) => rows.push(`<tr><td>−${l.k}σ</td><td class="dn">${fmt(l.dn, dec)}</td>${hasMid ? `<td class="dn">${fmt(M[i]?.dn, dec)}</td>` : ""}</tr>`));
  const c = e.calib;
  el.innerHTML = `<h2>Beklenen hareket — ${esc(inst())}<span class="pill blue">${esc(e.iv_name)} ${fmt(e.iv, 2)}</span></h2>
    <div class="stat-row">
      <div class="stat"><div class="k">1σ günlük</div><div class="v">±${fmt(e.sigma_pct, 2)}%</div><div class="s">≈ ±${fmt(e.sigma_pts, dec === 1 ? 1 : 0)} puan</div></div>
      <div class="stat"><div class="k">Son fiyat</div><div class="v">${fmt(e.last, dec)}</div><div class="s ${cls(e.move_sigma)}">${isNum(e.move_sigma) ? sfmt(e.move_sigma, 2, "σ") + " önceki kapanışa göre" : "—"}</div></div>
      <div class="stat"><div class="k">ATR(14)</div><div class="v">${fmt(e.atr14, dec === 1 ? 1 : 0)}</div><div class="s">%${fmt(e.atr14_pct, 2)} · dünkü aralık ${fmt(e.yday_range_sigma, 2)}σ</div></div>
      <div class="stat"><div class="k">Implied / gerçekleşen</div><div class="v ${isNum(e.iv_rv) ? (e.iv_rv < 1 ? "amb" : "") : ""}">${fmt(e.iv_rv, 2)}×</div><div class="s">20g gerçekleşen vol %${fmt(e.rv20, 1)}</div></div>
    </div>
    <div class="cols" style="margin-top:14px">
      <div><table class="ladder"><thead><tr><th></th><th class="r">Önceki kapanış (${shortDate(e.ref_date)})</th>${hasMid ? `<th class="r">00:00 açılışı</th>` : ""}</tr></thead><tbody>${rows.join("")}</tbody></table></div>
      <div>
        <h3 style="margin-top:0">Bu σ gerçekte ne kadar tutuyor? (son 5 yıl)</h3>
        ${c ? `<div class="kv">
          <div class="k">Kapanışın ±1σ içinde kaldığı günler</div><div class="v">%${fmt(c.within1, 1)}</div>
          <div class="k">Kapanışın ±2σ içinde kaldığı günler</div><div class="v">%${fmt(c.within2, 1)}</div>
          <div class="k">Ortalama gün aralığı (high−low)</div><div class="v">${fmt(c.range_sigma_mean, 2)}σ</div>
          <div class="k">Medyan gün aralığı</div><div class="v">${fmt(c.range_sigma_median, 2)}σ</div>
          <div class="k">Günlerin %80'inde aralık şundan küçük</div><div class="v">${fmt(c.range_sigma_p80, 2)}σ</div>
          <div class="k">Örnek sayısı</div><div class="v">${c.n}</div></div>
          <div class="note">Normal dağılımda ±1σ içinde kalma oranı %68'dir. Oran bunun üstündeyse implied vol hareketi abartıyor demektir; σ seviyelerini buna göre yorumla. σ = ${esc(e.iv_name)} ÷ √252, ${e.iv_date} kapanışı.</div>` : `<div class="empty">Kalibrasyon için yeterli veri yok.</div>`}
      </div>
    </div>`;
}

// ---------------------------------------------------------------- seviyeler
function renderLevels() {
  const L = D.levels?.[INST] || {}, e = D.expected?.[INST], el = $("levelsCard");
  const dec = INST === "GC" ? 1 : 2;
  const names = { pmh: "Önceki ay yükseği", pml: "Önceki ay düşüğü", pwh: "Önceki hafta yükseği (PWH)", pwl: "Önceki hafta düşüğü (PWL)",
    pdh: "Önceki gün yükseği (PDH)", pdl: "Önceki gün düşüğü (PDL)", asia_high: "Asya yükseği", asia_low: "Asya düşüğü",
    london_high: "Londra yükseği", london_low: "Londra düşüğü", midnight_open: "Gece yarısı açılışı (00:00)",
    open_0830: "08:30 açılışı", session_open: "Seans açılışı (18:00)" };
  const items = Object.entries(names).filter(([k]) => isNum(L[k])).map(([k, n]) => ({ n, p: L[k] }));
  const last = e?.last;
  if (isNum(last)) items.push({ n: "Son fiyat", p: last, now: true });
  items.sort((a, b) => b.p - a.p);
  el.innerHTML = `<h2>Seviyeler — ${esc(INST)}</h2>` + (items.length ? items.map((x) => `<div class="lvl ${x.now ? "now" : ""}"><span>${esc(x.n)}</span>
      <span class="dist">${!x.now && isNum(last) ? sfmt(x.p - last, dec === 1 ? 1 : 0) : ""}</span><span class="p">${fmt(x.p, dec)}</span></div>`).join("") +
    `<div class="note">Seanslar NY saatiyle: Asya 20:00–24:00, Londra 02:00–05:00. PDH/PDL önceki CME seansı (18:00–17:00). Uzaklık = seviye − son fiyat.</div>`
    : `<div class="empty">Gün içi veri yok.</div>`);
}

// ---------------------------------------------------------------- takvim
function renderCalendar() {
  const c = D.calendar, el = $("calendarCard");
  if (!c) { el.innerHTML = `<h2>Takvim</h2><div class="empty">Takvim alınamadı.</div>`; return; }
  const now = Date.now();
  const group = (rows) => { const g = []; for (const r of rows) { const last = g[g.length - 1];
      if (last && last.date === r.date && last.time === r.time && last.kind && last.kind === r.kind) last.items.push(r);
      else g.push({ date: r.date, time: r.time, kind: r.kind, impact: r.impact, ts: r.ts, items: [r] }); } return g; };
  const evHtml = (g, showDay) => {
    const past = IS_LATEST && g.time && new Date(g.ts).getTime() < now - 30 * 60000;
    const sub = g.items.map((r) => `<div class="meta">${esc(r.title)}${r.forecast || r.previous ? ` · <span class="mono">bkl ${esc(r.forecast || "—")} / önc ${esc(r.previous || "—")}</span>` : ""}</div>`).join("");
    const t = g.impact === "Holiday" ? `<span class="pill gray">Tatil</span>` : esc(g.time || "Gün boyu");
    return `<div class="ev ${past ? "past" : ""}"><div class="t">${showDay ? `<div class="small muted">${dayName(g.date).slice(0, 3)} ${shortDate(g.date)}</div>` : ""}${t}</div>
      <div><div class="ttl">${esc(g.kind && g.items.length > 1 ? g.items[0].title.replace(/^(Core |Final |Prelim |Advance )/, "") : g.items[0].title)}</div>${g.items.length > 1 || g.items[0].forecast || g.items[0].previous ? sub : ""}</div>
      <div>${g.impact === "Holiday" ? "" : KIND_PILL(g.kind) || `<span class="pill red">Kırmızı</span>`}</div></div>`;
  };
  const today = group(c.today), week = group(c.week);
  el.innerHTML = `<h2>Takvim <span class="small dim" style="text-transform:none;letter-spacing:0">NY saati · kırmızı + gri</span></h2>
    <h3 style="margin-top:0">Bugün</h3>${today.length ? today.map((g) => evHtml(g, false)).join("") : `<div class="empty">Bugün kırmızı/gri haber yok.</div>`}
    <h3>Haftanın kalanı</h3>${week.length ? week.map((g) => evHtml(g, true)).join("") : `<div class="empty">Kayıt yok.</div>`}
    ${c.upcoming?.length ? `<details><summary>Sonraki haftalar (${c.upcoming.length})</summary>${c.upcoming.map((r) =>
      `<div class="ev"><div class="t"><div class="small muted">${dayName(r.date).slice(0, 3)} ${shortDate(r.date)}</div>${esc(r.time)}</div><div><div class="ttl">${esc(r.title)}</div></div><div>${KIND_PILL(r.kind)}${r.sep ? ` <span class="pill blue">SEP</span>` : ""}</div></div>`).join("")}</details>` : ""}
    ${!c.has_feed ? `<div class="note amb">Forex Factory takvimi alınamadı; yalnızca planlı yayın tarihleri gösteriliyor.</div>` : ""}`;
}

// ---------------------------------------------------------------- rejim
function renderRegime() {
  const R = D.regime, el = $("regimeCard");
  if (!R) { el.innerHTML = `<h2>Makro ortam</h2><div class="empty">Hesaplanamadı.</div>`; return; }
  const comp = R.components.map((x) => `<div class="comp"><div class="sig ${x.signal > 0 ? "p" : x.signal < 0 ? "n" : "z"}">${x.signal > 0 ? "+" : x.signal < 0 ? "−" : x.signal === 0 ? "0" : "?"}</div>
    <div><div>${esc(x.name)}</div><div class="small dim">${esc(x.rule)}</div></div><div class="d">${esc(x.detail || "veri yok")}</div></div>`).join("");
  const H = R.history?.[INST] || {};
  const row = (lab, name) => { const a = H[lab]?.d1 || {}, b = H[lab]?.d5 || {};
    const star = a.significant ? ` <span class="pill green" title="|z|≥2 veya |t|≥2">anlamlı</span>` : "";
    return `<tr class="${lab === R.label ? "ref" : ""}"><td>${name}${lab === R.label ? " ◂" : ""}${star}</td><td class="r mono">${a.n ?? "—"}</td>
      <td class="r mono">${isNum(a.up) ? "%" + fmt(a.up, 1) : "—"}</td><td class="r mono ${cls(a.mean)}">${sfmt(a.mean, 2, "%")}</td><td class="r mono ${cls(b.mean)}">${sfmt(b.mean, 2, "%")}</td></tr>`; };
  const tr = R.trail || [];
  const W = 300, Hh = 36, bw = tr.length ? W / tr.length : 0;
  const bars = tr.map((t, i) => { const r = t.n ? t.s / t.n : 0, h = Math.abs(r) * (Hh / 2);
    return `<rect x="${(i * bw).toFixed(1)}" y="${r >= 0 ? Hh / 2 - h : Hh / 2}" width="${Math.max(bw - 1, 1).toFixed(1)}" height="${Math.max(h, 0.8)}" fill="${r >= 0.5 ? "var(--green)" : r <= -0.3 ? "var(--red)" : "var(--amber)"}" opacity=".85"/>`; }).join("");
  el.innerHTML = `<h2>Makro ortam <span class="pill ${R.label === "Risk-On" ? "green" : R.label === "Risk-Off" ? "red" : "amber"}">${esc(R.label)} ${sfmt(R.score, 0)}/${R.max}</span></h2>
    ${comp}
    <h3>Son 60 gün</h3><svg class="chart" viewBox="0 0 ${W} ${Hh}" preserveAspectRatio="none" style="height:36px">${bars}<line x1="0" x2="${W}" y1="${Hh / 2}" y2="${Hh / 2}" stroke="var(--line2)"/></svg>
    <h3>Geçmişte bu rejimden sonra — ${esc(INST)}</h3>
    <table><thead><tr><th>Rejim</th><th class="r">n</th><th class="r">Ertesi gün ↑</th><th class="r">Ort. 1g</th><th class="r">Ort. 5g</th></tr></thead>
    <tbody>${row("Risk-On", "Risk-On")}${row("Nötr", "Nötr")}${row("Risk-Off", "Risk-Off")}${row("all", "Tüm günler")}</tbody></table>
    <div class="note">${R.since}'dan beri, her günün skoru yalnızca o güne kadarki veriyle hesaplandı ve ertesi günün getirisiyle karşılaştırıldı. “Anlamlı” etiketi yoksa fark şans eseri olabilir.</div>`;
}

// ---------------------------------------------------------------- SuperFib
const SF_TF = { M: "Aylık", W: "Haftalık", D: "Günlük" };
let SF_MODE = LS.get("sfmode") || "strength";
function sfPrep(S) {
  const W = S.weights;
  S.levels.forEach((l) => {
    l.parts = { M: W.M * Math.max(l.zM, 0), W: W.W * Math.max(l.zW, 0), D: W.D * Math.max(l.zD, 0) };
    l.lead = l.lead || Object.keys(l.parts).sort((a, b) => l.parts[b] - l.parts[a])[0];
  });
}
function sfLadder(S, dec, last) {
  const Wd = 620, Ht = 560, top = 12, bot = 24, x0 = 56, xc = 250, xp = 268, x1 = 560;
  const P = S.profile, lo = P.px[0], hi = P.px[P.px.length - 1];
  const y = (p) => top + (hi - p) / (hi - lo) * (Ht - top - bot);
  const f0 = (v) => Math.round(v).toLocaleString("en-US");
  let s = `<svg class="chart sf-ladder" viewBox="0 0 ${Wd} ${Ht}"><defs><clipPath id="sfcp"><rect x="${x0}" y="${top}" width="${Wd - x0}" height="${Ht - top - bot}"/></clipPath></defs>`;
  const span = hi - lo, step = span > 8000 ? 1000 : span > 3000 ? 500 : span > 1200 ? 200 : span > 400 ? 50 : 10;
  for (let p = Math.ceil(lo / step) * step; p <= hi; p += step)
    s += `<line x1="${x0}" x2="${x1}" y1="${y(p)}" y2="${y(p)}" stroke="var(--line)"/><text x="${x0 - 6}" y="${y(p) + 3}" text-anchor="end">${f0(p)}</text>`;
  const tot = P.px.map((_, i) => P.M[i] + P.W[i] + P.D[i]), mx = Math.max(...tot) || 1, k = (x1 - xp) / mx;
  const area = (a, b, col) => { let d = "";
    P.px.forEach((p, i) => d += (i ? "L" : "M") + (xp + a[i] * k).toFixed(1) + " " + y(p).toFixed(1));
    for (let i = P.px.length - 1; i >= 0; i--) d += "L" + (xp + b[i] * k).toFixed(1) + " " + y(P.px[i]).toFixed(1);
    return `<path d="${d}Z" fill="${col}" opacity=".8"/>`; };
  const z0 = P.px.map(() => 0), a1 = P.M, a2 = P.M.map((v, i) => v + P.W[i]);
  s += `<g clip-path="url(#sfcp)">` + area(z0, a1, "var(--sf-m)") + area(a1, a2, "var(--sf-w)") + area(a2, tot, "var(--sf-d)");
  const n = S.recent.length, bw = (xc - x0 - 8) / Math.max(n, 1);
  S.recent.forEach((b, i) => { const x = x0 + 6 + i * bw + bw / 2, col = b.c >= b.o ? "var(--green)" : "var(--red)";
    s += `<line x1="${x}" x2="${x}" y1="${y(b.h)}" y2="${y(b.l)}" stroke="${col}"/><rect x="${x - bw * .32}" y="${Math.min(y(b.o), y(b.c))}" width="${bw * .64}" height="${Math.max(1, Math.abs(y(b.o) - y(b.c)))}" fill="${col}"/>`; });
  s += `</g>`;
  const placed = [];
  S.levels.filter((l) => l.rank <= 12).forEach((l) => { const yy = y(l.px);
    s += `<line x1="${x0}" x2="${x1}" y1="${yy}" y2="${yy}" stroke="var(--sf-${l.lead.toLowerCase()})" stroke-width="${l.rank <= 4 ? 1.8 : 1}" stroke-dasharray="${l.rank <= 4 ? "" : "4 3"}"/>`;
    if (placed.every((q) => Math.abs(q - yy) > 12)) { placed.push(yy); s += `<text x="${x1 + 4}" y="${yy + 3}" style="fill:var(--text);font-weight:600">${f0(l.px)}</text>`; } });
  const yc = y(S.close);
  s += `<line x1="${x0}" x2="${x1}" y1="${yc}" y2="${yc}" stroke="var(--text)" stroke-width="1.2"/><text x="${x0 + 5}" y="${yc - 5}" style="fill:var(--text)">kapanış ${f0(S.close)}</text>`;
  if (isNum(last) && last > lo && last < hi && Math.abs(last - S.close) / S.close > 0.0005) {
    const yl = y(last);
    s += `<line x1="${x0}" x2="${x1}" y1="${yl}" y2="${yl}" stroke="var(--blue)" stroke-dasharray="2 3"/><text x="${xc - 4}" y="${yl - 4}" text-anchor="end" style="fill:var(--blue)">son ${f0(last)}</text>`;
  }
  s += `<text x="${x0 + 6}" y="${Ht - 6}">son ${n} seans</text><text x="${xp}" y="${Ht - 6}">zaman dilimine göre seviye yoğunluğu</text></svg>`;
  return s + `<div class="legend"><span><i style="background:var(--sf-m)"></i>Aylık (×3)</span><span><i style="background:var(--sf-w)"></i>Haftalık (×2)</span><span><i style="background:var(--sf-d)"></i>Günlük (×1)</span></div>`;
}
function renderSuperfib() {
  const S = D.superfib?.[INST], el = $("superfibCard");
  if (!S?.levels?.length) { el.innerHTML = `<h2>SuperFib bölgeleri — ${esc(INST)}</h2><div class="empty">Hesaplanamadı.</div>`; return; }
  sfPrep(S);
  const dec = INST === "GC" ? 1 : 2, last = D.expected?.[INST]?.last;
  const ref = isNum(last) ? last : S.close;
  const major = S.levels.filter((l) => l.rank <= 12);
  const above = major.filter((l) => l.px > ref).sort((a, b) => a.px - b.px)[0];
  const below = major.filter((l) => l.px < ref).sort((a, b) => b.px - a.px)[0];
  const mtop = S.levels.filter((l) => l.lead === "M").sort((a, b) => b.zM - a.zM)[0];
  const dist = (l) => sfmt((l.px / ref - 1) * 100, 2, "%");
  const tile = (k, l, cl, extra = "") => l ? `<div class="stat"><div class="k">${k}</div><div class="v ${cl}">${fmt(l.px, dec)}</div>
    <div class="s">${dist(l)} · sıra ${l.rank} · ${SF_TF[l.lead].toLowerCase()} ağırlıklı${extra}</div></div>` : "";
  const maxScore = Math.max(...S.levels.map((l) => l.score));
  let L = S.levels.slice();
  if (SF_MODE === "monthly") L = L.filter((l) => l.lead === "M");
  const row = (l) => {
    const bar = ["M", "W", "D"].map((t) => `<span style="width:${l.parts[t] / maxScore * 100}%;background:var(--sf-${t.toLowerCase()})"></span>`).join("");
    const chips = ["M", "W", "D"].map((t) => `<span class="sfchip ${t} ${l["z" + t] >= 1 ? "on" : ""}" title="${SF_TF[t]}: bölgeye seviye yansıtan ${l["n" + t]} bar · z ${fmt(l["z" + t], 2)}">${{ M: "A", W: "H", D: "G" }[t]} ${l["n" + t]}</span>`).join("");
    const src = (l["src" + l.lead] || [])[0];
    return `<tr><td class="r mono dim">${l.rank}</td><td><div class="mono" style="font-weight:600">${fmt(l.px, dec)}</div><div class="mono small ${l.px > ref ? "pos" : "neg"}">${dist(l)}</div></td>
      <td><span class="mono">${l.score.toFixed(1)}</span><div class="sfbar">${bar}</div></td>
      <td><div class="sfchips">${chips}</div><div class="small" style="color:var(--sf-${l.lead.toLowerCase()});margin-top:3px">${SF_TF[l.lead]} ağırlıklı</div></td>
      <td class="small muted">${src ? `${esc(src.bar)}: ${esc(src.ratio)}` : ""}</td></tr>`; };
  let body;
  if (SF_MODE === "price") {
    L.sort((a, b) => b.px - a.px);
    const i = L.findIndex((l) => l.px < ref);
    body = L.map(row);
    body.splice(i < 0 ? L.length : i, 0, `<tr class="sfhere"><td></td><td colspan="4">son fiyat ${fmt(ref, dec)} · üstte direnç, altta destek</td></tr>`);
    body = body.join("");
  } else body = L.map(row).join("");
  const btn = (m, t) => `<button class="tab sm ${SF_MODE === m ? "on" : ""}" data-m="${m}">${t}</button>`;
  el.innerHTML = `<h2>SuperFib bölgeleri — ${esc(inst())} <span class="small dim" style="text-transform:none;letter-spacing:0">${S.as_of} kapanışı · tamamlanmış barlar · her güncellemede yeniden hesaplanır</span></h2>
    <div class="stat-row">
      <div class="stat"><div class="k">Son kapanış</div><div class="v">${fmt(S.close, dec)}</div><div class="s">${S.as_of} · aralık ${fmt(S.low, dec)}–${fmt(S.high, dec)}</div></div>
      ${tile("En yakın güçlü direnç", above, "neg")}${tile("En yakın güçlü destek", below, "pos")}${tile("En yoğun aylık yığın", mtop, "", mtop ? ` · ${mtop.nM} aylık bar` : "")}
    </div>
    <div class="sf-cols" style="margin-top:14px">
      <div>${sfLadder(S, dec, last)}</div>
      <div>
        <div class="sf-modes">${btn("strength", "Güce göre")}${btn("price", "Fiyata göre")}${btn("monthly", "Sadece aylık ağırlıklı")}</div>
        <div class="tbl sf-tbl"><table><thead><tr><th class="r">#</th><th>Bölge</th><th>Güç</th><th>Zaman dilimi (bar)</th><th>En yakın kaynak</th></tr></thead><tbody>${body}</tbody></table></div>
        <div class="note">Her bölge ≈ ${fmt(S.zone_width, 0)} puan genişliğinde. Dolu çip = o zaman dilimi orada kendi ortalamasının belirgin üstünde yığılıyor (z ≥ 1); sayı, bölgeye seviye yansıtan ayrı bar sayısı (A = aylık, H = haftalık, G = günlük).</div>
      </div>
    </div>
    <details><summary>Nasıl hesaplanıyor?</summary><div class="note">
      Her tamamlanmış günlük, haftalık ve aylık bar Fib seviyeleri yansıtır: aralığın %50'si, high'ın 0.5×–6× üstü ve low'un 0.25×–6× altı (çeyrek adımlarla).
      Günlük barlar son 30/60/90 günden, haftalık son 1/2/3 yıldan, aylık son 4/5/6 yıldan; kısa penceredeki bar 3 kata kadar sayılır.
      Her fiyatta ±%${S.tol_pct} içindeki seviyeler (yakın olan daha çok) zaman dilimine göre ayrı sayılır ve o dilimin ±%${S.band_pct} bant ortalamasıyla karşılaştırılır.
      Güç = 3 × aylık fazla + 2 × haftalık fazla + 1 × günlük fazla. Bölgeler en az %0.30 aralıklı tepe noktalarıdır.
      Bu hesap: ${S.bars.M} aylık, ${S.bars.W} haftalık, ${S.bars.D} günlük bar bant içine ${S.n_levels.M}, ${S.n_levels.W}, ${S.n_levels.D} seviye koydu.
      Veri Yahoo Finance sürekli kontratı; orijinal site Databento kullandığı için rakamlar birkaç puan farklı olabilir.<br>
      <span class="amb">Orijinal sitedeki 2013–2026 testinde yığılmış bölgeler kontrol fiyatlarına göre yalnızca ~1 puan daha sık sekti (%49,4 vs %48,3) ve aylık &gt; haftalık &gt; günlük sırası görülmedi. Yüksek sıra “izlenecek yer” demektir, kendi başına ölçülmüş bir avantaj değildir.</span>
    </div></details>`;
  el.querySelectorAll(".sf-modes .tab").forEach((b) => b.onclick = () => { SF_MODE = b.dataset.m; LS.set("sfmode", SF_MODE); renderSuperfib(); });
}

// ---------------------------------------------------------------- sezonsallık
function fanSvg(f) {
  const W = 560, H = 200, P = { l: 38, r: 10, t: 12, b: 22 }, n = f.avg.length;
  const vals = [...f.p25, ...f.p75, ...f.avg].filter(isNum);
  let lo = Math.min(0, ...vals), hi = Math.max(0, ...vals); const pad = (hi - lo) * 0.1 || 0.5; lo -= pad; hi += pad;
  const x = (i) => P.l + (i / (n - 1)) * (W - P.l - P.r), y = (v) => P.t + (1 - (v - lo) / (hi - lo)) * (H - P.t - P.b);
  const band = f.p75.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("") +
    f.p25.map((v, i) => [i, v]).reverse().map(([i, v]) => `L${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("") + "Z";
  const line = f.avg.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("");
  const step = (hi - lo) > 8 ? 2 : (hi - lo) > 4 ? 1 : 0.5, ticks = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) ticks.push(+v.toFixed(2));
  const end = f.avg[n - 1], ec = end >= 0 ? "var(--green)" : "var(--red)";
  return `<svg class="chart" viewBox="0 0 ${W} ${H}">
    ${ticks.map((v) => `<line x1="${P.l}" x2="${W - P.r}" y1="${y(v)}" y2="${y(v)}" stroke="${v === 0 ? "var(--line2)" : "var(--line)"}" stroke-dasharray="${v === 0 ? "" : "2 3"}"/><text x="${P.l - 6}" y="${y(v) + 3}" text-anchor="end">${v > 0 ? "+" : ""}${v}%</text>`).join("")}
    ${[0, 5, 10, 15, 20, 25, 30].filter((i) => i < n).map((i) => `<text x="${x(i)}" y="${H - 6}" text-anchor="middle">${i === 0 ? "bugün" : "+" + i + "g"}</text>`).join("")}
    <line x1="${x(20)}" x2="${x(20)}" y1="${P.t}" y2="${H - P.b}" stroke="var(--blue)" stroke-dasharray="3 3" opacity=".5"/>
    <path d="${band}" fill="var(--violet)" opacity=".24"/>
    <path d="${line}" fill="none" stroke="var(--violet)" stroke-width="2.2"/>
    <circle cx="${x(n - 1)}" cy="${y(end)}" r="3.5" fill="${ec}"/></svg>
    <div class="legend"><span><i style="background:var(--violet)"></i>${f.n} yılın ortalama yolu</span><span><i style="background:var(--violet);opacity:.35;height:8px"></i>Yılların yarısı bu bantta kaldı</span></div>`;
}
function heatColor(v) {
  if (!isNum(v)) return "transparent";
  const a = Math.min(Math.abs(v) / 8, 1) * 0.75 + 0.08;
  return v >= 0 ? `rgba(62,207,142,${a.toFixed(2)})` : `rgba(242,85,90,${a.toFixed(2)})`;
}
function renderSeason() {
  const S = D.seasonality?.[INST], el = $("seasonCard");
  if (!S) { el.innerHTML = `<h2>Sezonsallık</h2><div class="empty">Veri yok.</div>`; return; }
  const f20 = S.forward?.["20"], f5 = S.forward?.["5"], w = S.weekday, fan = S.fan, H = S.heat;
  const M = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"];
  const head = f20 ? `Son <b>${f20.n}</b> yılda bugünden sonraki <b>20 işlem gününde</b> ${esc(INST)} ortalama
    <b class="${cls(f20.mean)}">${sfmt(f20.mean, 2, "%")}</b> hareket etti; yükseliş oranı <b>%${fmt(f20.up, 0)}</b> (medyan ${sfmt(f20.median, 2, "%")}).` : "";
  const heat = H ? `<div class="tbl"><table class="heat"><thead><tr><th></th>${M.map((m, i) => `<th class="${i + 1 === H.month ? "cur" : ""}">${m}</th>`).join("")}</tr></thead><tbody>
    ${H.rows.map((r) => `<tr><td class="y">${r.y}</td>${r.r.map((v, i) => `<td class="${i + 1 === H.month ? "cur" : ""}" style="background:${heatColor(v)}" title="${r.y} ${M[i]}: ${isNum(v) ? sfmt(v, 1, "%") : "—"}">${isNum(v) ? (v > 0 ? "+" : "") + v.toFixed(1) : ""}</td>`).join("")}</tr>`).join("")}
    <tr><td class="y" style="color:var(--text)">Ort.</td>${H.avg.map((a, i) => `<td class="${i + 1 === H.month ? "cur" : ""}" style="background:${heatColor(a.mean)};font-weight:600">${isNum(a.mean) ? (a.mean > 0 ? "+" : "") + a.mean.toFixed(1) : ""}</td>`).join("")}</tr>
    <tr><td class="y">↑ %</td>${H.avg.map((a, i) => `<td class="${i + 1 === H.month ? "cur" : ""}" style="color:var(--muted)">${isNum(a.up) ? a.up : ""}</td>`).join("")}</tr>
    </tbody></table></div>` : "";
  el.innerHTML = `<h2>Sezonsallık — ${esc(INST)}</h2>
    ${head ? `<div class="big-line">${head}</div>` : ""}
    <div class="season-cols">
      <div><h3 style="margin-top:0">Bugünden sonra ne oluyor? (30 işlem günü)</h3>${fan ? fanSvg(fan) : `<div class="empty">Yeterli veri yok.</div>`}
        <div class="note">Her geçmiş yılda bugünün tarihinden başlayıp sıfırdan çizildi. Bant darsa eğilim tutarlı, genişse ortalama yanıltıcı olabilir. Mavi kesikli çizgi = 20. gün.</div></div>
      <div><h3 style="margin-top:0">Aylık getiriler (%)</h3>${heat}
        <div class="note">Yeşil = o ay yükseliş, kırmızı = düşüş; renk koyuluğu büyüklüğü gösterir. Mavi çerçeve = içinde bulunduğumuz ay. “↑ %” = o ayın yükseldiği yılların oranı.</div></div>
    </div>
    <div class="note" style="margin-top:12px">${f5 ? `Sonraki 5 gün: ${sfmt(f5.mean, 2, "%")} ort., %${fmt(f5.up, 0)} yükseliş. ` : ""}${w ? `${esc(w.name)} günleri: %${fmt(w.up, 1)} yükseliş (tüm günler %${fmt(w.all_up, 1)}).` : ""} Sezonsallık bir eğilimdir, kural değildir.</div>`;
}

// ---------------------------------------------------------------- basit okuma
const VW = (v) => v === 1 ? "Bullish" : v === -1 ? "Bearish" : v === 0 ? "Nötr" : "—";
const vchip = (v) => `<span class="vchip b${v ?? "n"}">${v === 1 ? "▲" : v === -1 ? "▼" : v === 0 ? "■" : ""} ${VW(v)}</span>`;
function renderBoard() {
  const B = D.board, el = $("boardCard");
  if (!B?.rows?.length) { el.classList.add("hidden"); return; }
  el.classList.remove("hidden");
  const ks = Object.keys(D.instruments || {});
  el.innerHTML = `<h2>Basit okuma <span class="small dim" style="text-transform:none;letter-spacing:0">her satır ayrı bir faktör · tek başına sinyal değil</span></h2>
    <div class="tbl"><table class="board"><thead><tr><th></th>${ks.map((k) => `<th>${esc(k)} <span class="tally">${B.tally?.[k]?.bull ?? 0}▲ ${B.tally?.[k]?.bear ?? 0}▼</span></th>`).join("")}</tr></thead>
    <tbody>${B.rows.map((r) => `<tr><td class="f">${esc(r.name)}</td>${ks.map((k) => { const c = r.cells[k] || {}; return `<td>${vchip(c.v)}<span class="why">${esc(c.why || "")}</span></td>`; }).join("")}</tr>`).join("")}</tbody></table></div>`;
}

// ---------------------------------------------------------------- COT
function sparkSvg(arr, w = 160, h = 34) {
  if (!arr?.length) return "";
  const lo = Math.min(0, ...arr), hi = Math.max(0, ...arr), y = (v) => h - 2 - ((v - lo) / ((hi - lo) || 1)) * (h - 4);
  const pts = arr.map((v, i) => `${(i / (arr.length - 1) * w).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}"><line x1="0" x2="${w}" y1="${y(0)}" y2="${y(0)}" stroke="var(--line2)" stroke-dasharray="2 3"/><polyline points="${pts}" fill="none" stroke="var(--blue)" stroke-width="1.6"/></svg>`;
}
function renderCOT() {
  const C = D.cot || {}, el = $("cotCard"), ks = Object.keys(C).filter((k) => C[k]);
  if (!ks.length) { el.innerHTML = `<h2>Kurumsallar ne yapıyor? (COT)</h2><div class="empty">COT verisi alınamadı.</div>`; return; }
  const num = (v) => isNum(v) ? v.toLocaleString("tr-TR") : "—";
  const g = (x) => `<div class="kv small" style="margin-top:6px"><div class="k">${esc(x.name)}</div><div class="v">${x.net > 0 ? "net uzun" : "net kısa"} ${num(Math.abs(x.net))}</div>
      <div class="k">1 hafta / 4 hafta değişim</div><div class="v"><span class="${cls(x.chg1)}">${x.chg1 > 0 ? "+" : ""}${num(x.chg1)}</span> / <span class="${cls(x.chg4)}">${x.chg4 > 0 ? "+" : ""}${num(x.chg4)}</span></div>
      <div class="k">3 yıllık endeks</div><div class="v">${fmt(x.index, 0)}/100</div></div>`;
  el.innerHTML = `<h2>Kurumsallar ne yapıyor? (COT) <span class="small dim" style="text-transform:none;letter-spacing:0">CFTC · rapor tarihi ${esc(C[ks[0]].date)} · haftalık, genelde cuma yayınlanır</span></h2>
    <div class="grid" style="margin:0;grid-template-columns:repeat(${ks.length},1fr)">${ks.map((k) => { const c = C[k]; return `<div class="grp">
      <div class="t">${esc(D.instruments?.[k] || k)} ${vchip(c.verdict)}</div>
      <div class="small" style="color:#d3d8e3">${esc(c.text)}</div>
      ${c.warn ? `<div class="small amb" style="margin-top:6px">⚠ ${esc(c.warn)}</div>` : ""}
      <div style="margin-top:8px">${sparkSvg(c.main.trail)}<div class="small dim">${esc(c.main.name)} · son 26 hafta net pozisyon</div></div>
      ${g(c.main)}${g(c.second)}</div>`; }).join("")}</div>
    <details><summary>COT nasıl okunur?</summary><div class="note">
      <b>Net pozisyon</b> = uzun − kısa kontrat. Artı ise grup yükselişe, eksi ise düşüşe oynuyor.<br>
      <b>3 yıllık endeks (0–100)</b>: Bugünkü net pozisyon son 3 yılın aralığında nerede? 100 = 3 yılın en uzun hali, 0 = en kısa hali. Ham sayıdan daha anlamlıdır, çünkü hisse vadelilerinde bazı gruplar yapısal olarak hep uzun ya da hep kısadır.<br>
      <b>Karar kuralı:</b> Endeks 60 üstü ve son 4 haftada artıyorsa Bullish; 40 altı ve azalıyorsa Bearish; diğer durumlar Nötr. Endeks 90 üstü/10 altı “aşırı” kabul edilir: kalabalık pozisyonlar ters dönüşe açıktır.<br>
      <b>Sınırlar:</b> Veri genelde salı gününün pozisyonudur ve cuma yayınlanır, yani 3–10 gün eskidir. Günlük işlem için değil, haftalık arka plan için kullan.</div></details>`;
}
// ---------------------------------------------------------------- Fed
function renderFed() {
  const F = D.fed, el = $("fedCard");
  if (!F) { el.innerHTML = `<h2>Fed</h2><div class="empty">Veri yok.</div>`; return; }
  const nx = F.next;
  const V = F.verdict;
  el.innerHTML = `<h2>Fed ${V ? vchip(V.verdict) : ""}</h2>
    ${V ? `<div class="big-line" style="font-size:14px">${esc(V.text)}</div>` : ""}
    <div class="stat-row"><div class="stat"><div class="k">Politika faizi</div><div class="v">${fmt(F.lower, 2)}–${fmt(F.upper, 2)}%</div><div class="s">EFFR ${fmt(F.effr, 2)}%</div></div>
    ${nx ? `<div class="stat"><div class="k">Sonraki FOMC</div><div class="v">${nx.days === 0 ? "BUGÜN" : nx.days + " gün"}</div><div class="s">${shortDate(nx.date)} ${dayName(nx.date)} 14:00${nx.sep ? " · SEP/dot plot" : ""}</div></div>` : ""}</div>
    ${F.futures?.length ? `<h3>Toplantı bazlı fiyatlama (fed funds futures)</h3>
    <table><thead><tr><th>Karar</th><th class="r">Değişim</th><th class="r">Toplam</th></tr></thead><tbody>${F.futures.map((m) =>
      `<tr><td><span class="mono">${shortDate(m.date)}.${m.date.slice(2, 4)}</span>${m.sep ? ` <span class="pill blue">SEP</span>` : ""}<div class="small muted">${esc(m.text)}</div></td>
      <td class="r mono ${cls(m.chg_bp, 2)}">${sfmt(m.chg_bp, 1, " bp")}</td><td class="r mono ${cls(m.cum_bp, 2)}">${sfmt(m.cum_bp, 1, " bp")}</td></tr>`).join("")}</tbody></table>
    <div class="note">CME FedWatch ile aynı yöntem: kontrat fiyatından ay ortalaması faiz, oradan toplantı sonrası faiz. EFFR ${fmt(F.effr, 2)}% baz alındı; küçük farklar normal.</div>
    <details><summary>Tahvil bazlı kaba gösterge</summary>` : ""}
    <h3>Piyasa ne fiyatlıyor? (kaba gösterge)</h3>
    <div class="kv">
      <div class="k">3 aylık T-bill − EFFR</div><div class="v ${cls(F.spread3m_bp, 15)}">${sfmt(F.spread3m_bp, 0, " bp")}</div>
      <div class="k" style="grid-column:1/3;color:var(--text)">${esc(F.read3m || "—")}</div>
      <div class="k">2Y faiz − EFFR</div><div class="v ${cls(F.spread2y_bp, 25)}">${sfmt(F.spread2y_bp, 0, " bp")}</div>
      <div class="k" style="grid-column:1/3;color:var(--text)">${esc(F.read2y || "—")}${isNum(F.cuts_2y) && Math.abs(F.cuts_2y) >= 0.5 ? ` · ≈ ${fmt(Math.abs(F.cuts_2y), 1)} adet 25 bp ${F.cuts_2y > 0 ? "indirim" : "artırım"}` : ""}</div>
    </div>
    <div class="note">Bu, tahvil faizlerinden türetilmiş yaklaşık bir okuma; vade primi içerir. Karşılaştırma için <a href="https://www.cmegroup.com/markets/interest-rates/cme-fedwatch-tool.html" target="_blank" rel="noopener" style="color:var(--blue)">CME FedWatch</a>. Veri tarihi ${F.effr_date || "—"}.</div>${F.futures?.length ? "</details>" : ""}`;
}

// ---------------------------------------------------------------- makro tablo
function renderMacro() {
  const rows = D.snapshot || [], el = $("macroCard");
  el.innerHTML = `<h2>Makro tablo</h2>` + (rows.length ? `<table><thead><tr><th></th><th class="r">Değer</th><th class="r">1g</th><th class="r">5g</th><th class="r" title="Son 1 yıldaki yüzdelik dilim">1y %</th></tr></thead><tbody>${rows.map((r) => {
    const u = r.kind === "rate" ? " bp" : "%", d = r.kind === "rate" ? 0 : 1;
    return `<tr title="${esc(r.note || "")} · ${r.date}"><td>${esc(r.label)}</td><td class="r mono">${fmt(r.value, 2)}${r.kind === "rate" ? "%" : ""}</td>
      <td class="r mono ${cls(r.chg1)}">${sfmt(r.chg1, d, u)}</td><td class="r mono ${cls(r.chg5)}">${sfmt(r.chg5, d, u)}</td>
      <td class="r mono">${isNum(r.pct1y) ? fmt(r.pct1y, 0) : "—"}</td></tr>`; }).join("")}</tbody></table>
    <div class="note">1y % = değerin son bir yıl içindeki yüzdelik dilimi (100 = yılın en yükseği). Faiz satırlarında değişim baz puan.</div>` : `<div class="empty">Veri yok.</div>`);
}

// ---------------------------------------------------------------- olay istatistikleri
function renderEvents() {
  const E = D.events || {}, el = $("eventsCard"), todayK = D.calendar?.kinds_today || [];
  const keys = Object.keys(E);
  const rows = keys.map((k) => { const s = E[k].stats?.[INST] || {};
    if (!s.absmean) return `<tr><td>${esc(E[k].name)}</td><td colspan="7" class="dim">yetersiz veri (n=${s.n ?? 0})</td></tr>`;
    const hot = todayK.includes(k);
    return `<tr class="${hot ? "ref" : ""}" style="${hot ? "background:var(--panel2)" : ""}"><td>${KIND_PILL(k)} ${esc(E[k].name)} <span class="dim small mono">${E[k].time}</span>${hot ? ` <span class="pill red">BUGÜN</span>` : ""}</td>
      <td class="r mono">${s.n}</td><td class="r mono">±${fmt(s.absmean, 2)}%</td><td class="r mono dim">±${fmt(s.base_absmean, 2)}%</td>
      <td class="r mono ${s.ratio >= 1.3 ? "neg" : s.ratio >= 1.1 ? "amb" : ""}">${fmt(s.ratio, 2)}×</td><td class="r mono">${fmt(s.range, 2)}% <span class="dim">/ ${fmt(s.base_range, 2)}</span></td>
      <td class="r mono">%${fmt(s.up, 0)}</td><td class="r mono">%${fmt(s.big_share, 0)}</td></tr>`; }).join("");
  const det = keys.map((k) => { const s = E[k].stats?.[INST]; return s?.last?.length ? `<div class="small" style="margin:4px 0"><b>${esc(k)}</b> <span class="mono">${s.last.map((x) => `<span class="${cls(x.r)}">${shortDate(x.d)}.${x.d.slice(2, 4)} ${sfmt(x.r, 2, "%")}</span>`).join(" · ")}</span></div>` : ""; }).join("");
  const rrows = keys.map((k) => { const s = E[k].reaction?.[INST] || {};
    if (!s.absmean) return "";
    const hot = todayK.includes(k);
    return `<tr style="${hot ? "background:var(--panel2)" : ""}"><td>${KIND_PILL(k)} <span class="dim small mono">${E[k].time}</span>${hot ? ` <span class="pill red">BUGÜN</span>` : ""}</td>
      <td class="r mono">${s.n}</td><td class="r mono">±${fmt(s.absmean, 2)}%</td><td class="r mono dim">±${fmt(s.base_absmean, 2)}%</td>
      <td class="r mono ${s.ratio >= 1.5 ? "neg" : s.ratio >= 1.15 ? "amb" : ""}">${fmt(s.ratio, 2)}×</td><td class="r mono">${fmt(s.range, 2)}% <span class="dim">/ ${fmt(s.base_range, 2)}</span></td>
      <td class="r mono">%${fmt(s.up, 0)}</td><td class="r mono">${isNum(s.continue) ? "%" + fmt(s.continue, 0) : "—"}</td></tr>`; }).join("");
  const rsince = keys.map((k) => E[k].reaction?.[INST]?.from).find(Boolean);
  el.innerHTML = `<h2>Haber günü istatistikleri — ${esc(INST)}</h2>
    ${rrows ? `<h3 style="margin-top:0">Açıklama anı: ilk 2 saat${rsince ? ` <span class="dim" style="text-transform:none;letter-spacing:0">(${rsince}'den beri, saatlik veri)</span>` : ""}</h3>
    <div class="tbl"><table><thead><tr><th>Olay</th><th class="r">n</th><th class="r">2 saatte hareket</th><th class="r">Normal gün aynı saat</th><th class="r">Kat</th><th class="r">Aralık / normal</th><th class="r">Yukarı</th><th class="r" title="İlk 2 saatin yönü 17:00'ye kadar devam etti mi?">Yön devam</th></tr></thead><tbody>${rrows}</tbody></table></div>
    <div class="note">Hareket, açıklama saatini içeren saatlik barın açılışından (08:30 için 08:00, FOMC için 14:00) 2 saat sonrasına kadar ölçülür. “Yön devam” = ilk 2 saatin yönü günün kalanında (17:00'ye kadar) sürdü mü; %50 civarı yazı-tura demektir.</div>
    <h3>Tüm gün (kapanıştan kapanışa)</h3>` : ""}
    ${keys.length ? `<div class="tbl"><table><thead><tr><th>Olay</th><th class="r">n</th><th class="r">Ort. hareket</th><th class="r">Normal gün</th><th class="r">Kat</th><th class="r">Aralık / normal</th><th class="r">Yukarı</th><th class="r" title="Normal günün 2 katından büyük hareket">Büyük gün</th></tr></thead><tbody>${rows}</tbody></table></div>
      <details><summary>Son olay günleri (kapanıştan kapanışa)</summary>${det}</details>` : ""}
    <div class="note">Hareket = kapanıştan kapanışa mutlak değişim; aralık = (yüksek − düşük) ÷ önceki kapanış. FOMC: 2021'den beri, diğerleri 2014'ten beri.
    ${D.has_fred_key ? "" : `<br><span class="amb">FRED API anahtarı tanımlı olmadığı için sadece FOMC istatistiği var. README'deki adımla ücretsiz anahtar eklenince CPI, NFP, PPI, PCE, GDP ve perakende satışlar da gelir.</span>`}</div>`;
}

// ---------------------------------------------------------------- durum
function renderStatus() {
  const S = D.status || {}, src = Object.entries(S.sources || {});
  const bad = src.filter(([, v]) => v !== "ok").length;
  $("statusCard").innerHTML = `<h2>Veri durumu <span class="pill ${bad ? "amber" : "green"}">${src.length - bad}/${src.length} kaynak</span></h2>
    <div class="status-grid">${src.map(([k, v]) => `<span class="pill ${v === "ok" ? "" : "amber"}">${esc(k)}</span>`).join("")}</div>
    ${S.errors?.length ? `<details><summary>${S.errors.length} uyarı</summary><div class="err">${S.errors.map(esc).join("\n")}</div></details>` : ""}
    <div class="note">Oluşturulma: ${esc(D.generated_at)} (NY).</div>`;
}

init();
