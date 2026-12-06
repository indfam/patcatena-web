// Durandus-kereső: Rationale divinorum officiorum – magyar fordítás (statikus adatok + Pagefind).
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const V = new URL(import.meta.url).searchParams.get("v") || "";
const json = async (u) => { const r = await fetch(V ? `${u}?v=${V}` : u); if (!r.ok) throw new Error(u); return r.json(); };

let SZ = {}, S = [], pagefind = null;
const hely = new Map();

// ---- Beágyazás: magasság és görgetés ----
const jelezMagassag = () => parent !== window &&
  parent.postMessage({ type: "patcatena-magassag", h: document.documentElement.scrollHeight }, "*");
new ResizeObserver(jelezMagassag).observe(document.body);
function gorget(el) {
  if (!el) return;
  if (parent === window) { el.scrollIntoView({ block: "start", behavior: "smooth" }); return; }
  parent.postMessage({ type: "patcatena-gorget", y: Math.round(el.getBoundingClientRect().top + scrollY) }, "*");
}

const MODOK = ["tartalom", "szoveg"];
function mod(nev) {
  for (const m of MODOK) { $(`#tab-${m}`).setAttribute("aria-selected", m === nev); $(`#panel-${m}`).hidden = m !== nev; }
}
for (const m of MODOK) $(`#tab-${m}`).onclick = () => mod(m);

const kv = (k) => SZ.konyvek.find((x) => x.k === k);
const fcim = (k, f) => k === 0 ? "Előszó" : `${k}. könyv, ${f.c}. fejezet${f.cim ? ": " + f.cim : ""}`;
const kHely = (h) => { const [k, c, n] = h.split(".").map(Number); return k === 0 ? `Előszó ${n}.` : `${k}, ${c}, ${n}`; };

function fa() {
  $("#fa").innerHTML = SZ.konyvek.map((k) => {
    if (k.k === 0) return `<p class="konyv"><a href="#f/0/0">Előszó</a><span class="tart">${k.f[0].db} bekezdés</span></p>`;
    return `<p class="konyv">${esc(k.cim)}</p>` + k.f.map((f) =>
      `<p class="fej"><a href="#f/${k.k}/${f.c}">${f.c}. ${esc(f.cim || "fejezet")}</a><span class="tart">${f.db} bek.</span></p>`).join("");
  }).join("");
  $("#allapot").textContent = `A fordítás folyamatban van; eddig ${SZ.db} bekezdés olvasható magyarul. A még le nem fordított fejezetek nem jelennek meg.`;
  $("#skonyv").innerHTML = `<option value="">mind</option>` + SZ.konyvek.map((k) =>
    `<option value="${k.k === 0 ? "Előszó" : k.k + ". könyv"}">${k.k === 0 ? "Előszó" : k.k + ". könyv"}</option>`).join("");
}

function fejezet(k, c, jelolt) {
  const K = kv(k); if (!K) { $("#eredmeny").innerHTML = `<p class="uzenet">Ez a rész még nincs lefordítva.</p>`; return; }
  const i = K.f.findIndex((f) => f.c === c); const f = K.f[i];
  if (!f) { $("#eredmeny").innerHTML = `<p class="uzenet">Ez a fejezet még nincs lefordítva.</p>`; return; }
  const bek = S.filter((x) => x.h.startsWith(`${k}.${c}.`));
  const lista = SZ.konyvek.flatMap((K2) => K2.f.map((f2) => [K2.k, f2.c]));
  const j = lista.findIndex(([a, b]) => a === k && b === c);
  const elozo = lista[j - 1], kov = lista[j + 1];
  const nyil = ([a, b], s) => `<a href="#f/${a}/${b}">${s}</a>`;
  $("#eredmeny").innerHTML = `<section class="fejezet"><p class="ut">${esc(k === 0 ? "" : K.cim)}</p>
    <h2 class="fejezetcim">${esc(fcim(k, f))}</h2>
    ${bek.map((x) => { const n = x.h.split(".")[2];
      return `<p class="bek${x.h === jelolt ? " jelolt" : ""}" id="b${x.h.replace(/\./g, "_")}"><a class="sz" href="#h/${x.h}">${n}.</a>${esc(x.hu).replace(/\s*¶\s*/g, "</p><p class=\"bek\">")}</p>`; }).join("")}
    <div class="lapozo">${elozo ? nyil(elozo, "Előző fejezet") : ""}${kov ? nyil(kov, "Következő fejezet") : ""}</div></section>`;
  gorget(jelolt ? document.getElementById("b" + jelolt.replace(/\./g, "_")) : $("#eredmeny"));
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
  if (!r.results.length) { ki.innerHTML = `<p class="uzenet">Nincs találat erre: „${esc(q)}”. Próbálja más szóalakkal.</p>`; return; }
  const adat = await Promise.all(r.results.slice(0, 200).map((x) => x.data()));
  const ks = (h) => h.split(".").map((x) => x.padStart(4, "0")).join(".");
  adat.sort((a, b) => ks(a.meta.h) < ks(b.meta.h) ? -1 : 1);
  ki.innerHTML = `<p class="osszegzes">${r.results.length} bekezdés${r.results.length > 200 ? " (az első 200 látszik)" : ""}</p>` + adat.map((a) =>
    `<div class="talalat"><h4><a href="#h/${a.meta.h}">${esc(kHely(a.meta.h))}</a> <span>${esc(a.meta.cim.split(" · ")[1] || "")}</span></h4><p>${a.excerpt}</p></div>`).join("");
}

$("#urlap-szoveg").onsubmit = (ev) => {
  ev.preventDefault();
  const h = `#q/${encodeURIComponent($("#kerdes").value.trim())}`;
  if (location.hash === h) utvonal(); else location.hash = h;
};
$("#skonyv").onchange = () => { if (location.hash.startsWith("#q/")) utvonal(); };

// ---- Útvonalak: #f/<könyv>/<fejezet> · #h/<könyv.fejezet.bekezdés> · #q/szavak ----
async function utvonal() {
  const h = decodeURIComponent(location.hash.slice(1));
  const [tipus, ...resz] = h.split("/");
  const ertek = resz.join("/");
  if (tipus === "f" && resz.length >= 2) { mod("tartalom"); fejezet(+resz[0], +resz[1]); }
  else if (tipus === "h" && ertek) { mod("tartalom"); const [k, c] = ertek.split(".").map(Number); fejezet(k, c, ertek); }
  else if (tipus === "q" && ertek) { mod("szoveg"); $("#kerdes").value = ertek; await kereses(ertek); }
  else $("#eredmeny").innerHTML = "";
}
window.addEventListener("hashchange", utvonal);
[S, SZ] = await Promise.all([json("data/szoveg.json"), json("data/szerkezet.json")]);
for (const x of S) hely.set(x.h, x);
fa();
fetch("durandus_rationale_hu.pdf", { method: "HEAD" }).then((r) => { if (r.ok) $("#letoltes").hidden = false; }).catch(() => {});
utvonal();
