// Lapide-kereső: Commentaria in Scripturam Sacram – javított latin szöveg és magyar fordítás (statikus adatok + Pagefind).
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const V = new URL(import.meta.url).searchParams.get("v") || "";
const json = async (u) => { const r = await fetch(V ? `${u}?v=${V}` : u); if (!r.ok) throw new Error(u); return r.json(); };

let SZ = {}, pagefind = null;
const fejCache = new Map();

// ---- Beágyazás: magasság és görgetés ----
const jelezMagassag = () => parent !== window &&
  parent.postMessage({ type: "patcatena-magassag", h: document.documentElement.scrollHeight }, "*");
new ResizeObserver(jelezMagassag).observe(document.body);
function gorget(el) {
  if (!el) return;
  if (parent === window) { el.scrollIntoView({ block: "start", behavior: "smooth" }); return; }
  parent.postMessage({ type: "patcatena-gorget", y: Math.round(el.getBoundingClientRect().top + scrollY) }, "*");
}

const MODOK = ["hely", "tartalom", "szoveg"];
function mod(nev) {
  for (const m of MODOK) { $(`#tab-${m}`).setAttribute("aria-selected", m === nev); $(`#panel-${m}`).hidden = m !== nev; }
}
for (const m of MODOK) $(`#tab-${m}`).onclick = () => mod(m);

// ---- Latin hasáb kapcsolója (a választás böngészőnként megmarad) ----
const tarol = { get: (k) => { try { return localStorage.getItem(k); } catch { return null; } },
  set: (k, v) => { try { localStorage.setItem(k, v); } catch {} } };
function latinAllit(be) { $("#latin").checked = be; document.body.classList.toggle("csak-magyar", !be); jelezMagassag(); }
$("#latin").onchange = () => { tarol.set("lapide-latin", $("#latin").checked ? "1" : "0"); latinAllit($("#latin").checked); };
latinAllit(tarol.get("lapide-latin") !== "0");

const konyv = (k) => SZ.konyvek.find((x) => x.k === k);
const fejNev = (K, f) => K.k.startsWith("Elo") ? K.nev : f === "0" ? `${K.nev} – bevezetés` : f === "dox" ? `${K.nev} – doxologia` : `${K.nev}, ${f}. fejezet`;
const helyNev = (h) => {
  const [k, f, v] = h.split("."); const K = konyv(k);
  if (K.k.startsWith("Elo")) return `${K.szit} – bevezető anyag, ${v}.`;
  if (f === "0") return `${K.szit} – bevezetés`; if (f === "dox") return `${K.szit} – doxologia`;
  return v === "0" ? `${K.szit} ${f}. fejezet` : `${K.szit} ${f},${v}`;
};
function lapLink(kotet, lap) {
  const K = SZ.kotetek[kotet]; const m = /^([0-9]+|[ivxlc]+)([ab]?)$/.exec(lap || "");
  let n = null;
  if (K && m && K.terkep && K.terkep[m[1]] != null) n = K.terkep[m[1]];
  else if (K && m && K.eltolas != null && /^[0-9]+$/.test(m[1])) n = +m[1] + K.eltolas;
  if (n == null || n === 0) return `<span class="lap">${esc(lap || "")}</span>`;   // 0 = a szkennelésből hiányzó lap
  return `<a class="lap" href="https://archive.org/details/${K.ia}/page/n${n}/mode/1up" target="_blank" rel="noopener"
    title="A nyomtatott lap képe (archive.org)">${esc(lap)}</a>`;
}

function fa() {
  $("#fa").innerHTML = SZ.konyvek.map((K) => `<p class="konyv">${esc(K.nev)}<span>${esc(K.lat)}</span></p>` +
    K.f.map((F) => {
      const nev = K.k.startsWith("Elo") ? "Ajánlás, jóváhagyások, Lapide élete, bevezetők, kánonok" : F.f === "0" ? "Bevezetés (Argumentum)" : F.f === "dox" ? "Doxologia" : `${F.f}. fejezet`;
      const egys = F.e.length > 1 ? F.e.map((e) => `<p class="egys"><a href="#e/${e.h}">${esc(e.c)}</a></p>`).join("") : "";
      return egys ? `<details><summary><a href="#f/${K.k}/${F.f}">${nev}</a></summary>${egys}</details>`
        : `<p class="fejsor"><a href="#f/${K.k}/${F.f}">${nev}</a></p>`;
    }).join("")).join("");
  const kesz = SZ.konyvek.map((K) => {
    const sz = K.f.filter((F) => /^\d+$/.test(F.f) && F.f !== "0").map((F) => +F.f);
    return sz.length ? `${K.szit} ${Math.min(...sz)}–${Math.max(...sz)}` : K.szit;
  }).join(", ");
  $("#allapot").textContent = `A feldolgozás folyamatban van; eddig elkészült: ${kesz} (${SZ.db} szakasz). A többi fejezet a fordítás haladtával jelenik meg.`;
  const opt = SZ.konyvek.map((K) => `<option value="${K.k}">${esc(K.nev)}</option>`).join("");
  $("#hkonyv").innerHTML = opt;
  $("#skonyv").innerHTML = `<option value="">mind</option>` + SZ.konyvek.map((K) => `<option value="${esc(K.nev)}">${esc(K.nev)}</option>`).join("");
}

async function fejAdat(k, f) {
  const kk = `${k}_${f}`;
  if (!fejCache.has(kk)) fejCache.set(kk, json(`data/${kk}.json`));
  return fejCache.get(kk);
}

function sorHTML(s, kotet) {
  return `<div class="sor ${s.t}"><p class="la" lang="la">${lapLink(kotet, s.lap)} ${esc(s.la)}</p><p class="hu">${esc(s.hu)}</p></div>`;
}

async function fejezet(k, f, jelolt) {
  const K = konyv(k); const F = K && K.f.find((x) => x.f === f);
  if (!F) { $("#eredmeny").innerHTML = `<p class="uzenet">Ez a fejezet még nincs feldolgozva.</p>`; return; }
  $("#eredmeny").innerHTML = `<p class="toltes">Betöltés…</p>`;
  const adat = await fejAdat(k, f);
  const lista = SZ.konyvek.flatMap((K2) => K2.f.map((F2) => [K2.k, F2.f]));
  const j = lista.findIndex(([a, b]) => a === k && b === f);
  const elozo = lista[j - 1], kov = lista[j + 1];
  const nyil = ([a, b], s) => `<a href="#f/${a}/${b}">${s}</a>`;
  $("#eredmeny").innerHTML = `<section class="fejezet"><p class="ut">${esc(K.lat)} · Vivès-kiadás, ${esc(K.kotet.replace("v0", ""))}. kötet</p>
    <h2 class="fejezetcim">${esc(fejNev(K, f))}</h2>
    <div class="hasabfej"><span>Latin (Vivès 1868)</span><span>Magyar (gépi fordítás)</span></div>
    ${adat.map((e) => `<article class="egyseg${e.h === jelolt ? " jelolt" : ""}" id="e_${e.h.replace(/\./g, "_")}">
      ${e.h.endsWith(".0") ? "" : `<p class="hely"><a href="#e/${e.h}">${esc(helyNev(e.h))}</a></p>`}
      ${e.s.map((s) => sorHTML(s, K.kotet)).join("")}</article>`).join("")}
    <div class="lapozo">${elozo ? nyil(elozo, "Előző fejezet") : ""}${kov ? nyil(kov, "Következő fejezet") : ""}</div></section>`;
  gorget(jelolt ? document.getElementById("e_" + jelolt.replace(/\./g, "_")) : $("#eredmeny"));
}

function versbol(k, fej, vers) {
  const K = konyv(k); if (!K) return null;
  const F = K.f.find((x) => x.f === String(fej)); if (!F) return null;
  let best = F.e[0];
  for (const e of F.e) if (e.v <= vers) best = e;
  return best.h;
}

async function pf() {
  if (!pagefind) {
    pagefind = await import(`./pagefind/pagefind.js${V ? "?v=" + V : ""}`);
    await pagefind.options({ excerptLength: 32 });
  }
  return pagefind;
}
async function kereses(q) {
  const ki = $("#eredmeny");
  ki.innerHTML = `<p class="toltes">Keresés…</p>`;
  const p = await pf();
  const filters = $("#skonyv").value ? { konyv: $("#skonyv").value } : {};
  const r = await p.search(q, { filters });
  if (!r.results.length) { ki.innerHTML = `<p class="uzenet">Nincs találat erre: „${esc(q)}”. Próbálja más szóalakkal vagy latinul.</p>`; return; }
  const adat = await Promise.all(r.results.slice(0, 200).map((x) => x.data()));
  const sor = Object.fromEntries(SZ.konyvek.map((K, i) => [K.k, i]));
  const ks = (h) => { const [k, f, v] = h.split("."); return [sor[k], f === "0" ? -1 : f === "dox" ? 1e6 : +f, +v || 0]; };
  adat.sort((a, b) => { const x = ks(a.meta.h), y = ks(b.meta.h); return x[0] - y[0] || x[1] - y[1] || x[2] - y[2]; });
  ki.innerHTML = `<p class="osszegzes">${r.results.length} szakasz${r.results.length > 200 ? " (az első 200 látszik)" : ""}</p>` + adat.map((a) =>
    `<div class="talalat"><h4><a href="#e/${a.meta.h}">${esc(helyNev(a.meta.h))}</a> <span>${esc(a.meta.cim.split(" · ").slice(1).join(" · "))}</span></h4><p>${a.excerpt}</p></div>`).join("");
}

$("#urlap-szoveg").onsubmit = (ev) => {
  ev.preventDefault();
  const h = `#q/${encodeURIComponent($("#kerdes").value.trim())}`;
  if (location.hash === h) utvonal(); else location.hash = h;
};
$("#skonyv").onchange = () => { if (location.hash.startsWith("#q/")) utvonal(); };
$("#urlap-hely").onsubmit = (ev) => {
  ev.preventDefault();
  const h = `#v/${$("#hkonyv").value}/${$("#hvers").value.trim().replace(/\s+/g, "")}`;
  if (location.hash === h) utvonal(); else location.hash = h;
};

// ---- Útvonalak: #v/Lev/16,21 · #f/Lev/16 · #e/Lev.16.21 · #q/szavak ----
async function utvonal() {
  const h = decodeURIComponent(location.hash.slice(1));
  const [tipus, ...resz] = h.split("/");
  const ertek = resz.join("/");
  if (tipus === "f" && resz.length >= 2) { mod("tartalom"); await fejezet(resz[0], resz[1]); }
  else if (tipus === "e" && ertek) { mod("tartalom"); const [k, f] = ertek.split("."); await fejezet(k, f, ertek); }
  else if (tipus === "v" && resz.length >= 2) {
    mod("hely"); $("#hkonyv").value = resz[0]; $("#hvers").value = resz[1];
    const m = /^(\d+)(?:[,:.](\d+))?/.exec(resz[1]);
    const egys = m && versbol(resz[0], +m[1], m[2] ? +m[2] : 0);
    if (!egys) { $("#eredmeny").innerHTML = `<p class="uzenet">Ennek a helynek a magyarázata még nincs feldolgozva.</p>`; return; }
    await fejezet(resz[0], String(+m[1]), m[2] ? egys : undefined);
  }
  else if (tipus === "q" && ertek) { mod("szoveg"); $("#kerdes").value = ertek; await kereses(ertek); }
  else $("#eredmeny").innerHTML = "";
}
window.addEventListener("hashchange", utvonal);
SZ = await json("data/szerkezet.json");
fa();
utvonal();
