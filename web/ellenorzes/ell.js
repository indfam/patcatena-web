// Lapide – a gépi előkészítés kérdéseinek ellenőrzése a nyomtatott lap képével.
// Adatok: data/index.json, data/<kötet>/<Könyv>_<NN>.json (eszkozok/lapide_ellenorzes.py elokeszit).
// A válaszok a böngészőben maradnak (localStorage), és TSV-ként tölthetők le vagy menthetők a GitHub-tárolóba
// (ellenorzes/<kötet>/valasz/), ahonnan a lapide_valasz munkafolyamat elkészíti a tiszta szöveget.
"use strict";
const TAROLO = "indfam/patcatena-web";
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const KONYV = { Gen: "Ter", Ex: "Kiv", Lev: "Lev", Num: "Szám", Deut: "MTörv" };
const JEL = /«K(\d+)»(?:\{([^{}|]*)\|([^{}]*)\}|⟦([^⟧]*)⟧|⟪([^⟫]*)⟫)/g;

function tarKulcs(a) { return `lapide-ell:${a.kotet}:${a.konyv}_${String(a.fejezet).padStart(2, "0")}`; }
function betolt(a) { try { return JSON.parse(localStorage.getItem(tarKulcs(a)) || "{}"); } catch (e) { return {}; } }
function ment(a, v) { try { localStorage.setItem(tarKulcs(a), JSON.stringify(v)); } catch (e) { /* privát ablak */ } }
function nev(a) { return `${a.konyv}_${String(a.fejezet).padStart(2, "0")}`; }
function cimke(a) { return `${KONYV[a.konyv] || a.konyv} ${a.fejezet}`; }

async function json(u) { const r = await fetch(u, { cache: "no-cache" }); if (!r.ok) throw new Error(u); return r.json(); }

// ---- lista ----
async function lista() {
  document.title = "Lapide – latin szöveg ellenőrzése";
  let L = [];
  try { L = await json("data/index.json"); } catch (e) { /* még nincs előkészített fejezet */ }
  const sorok = L.map((x) => {
    const v = betolt(x); const kesz = Object.keys(v).length;
    let all = x.tiszta ? `<span class="allapot-kesz">feldolgozva</span>` :
      x.valaszok.length ? "válasz a GitHubon" : kesz >= x.kerdesek ? "megválaszolva (nincs elküldve)" :
      kesz ? `${kesz}/${x.kerdesek} megválaszolva` : "";
    return `<tr><td><a href="#${x.kotet}/${nev(x)}">${esc(cimke(x))}</a></td><td>${x.kotet.replace("v0", "")}. kötet</td>
      <td>${x.kerdesek}</td><td>${all}</td><td>${esc(x.keszult)}</td></tr>`;
  }).join("");
  $("#fo").innerHTML = `<h1>Lapide – a latin szöveg ellenőrzése</h1>
    <p class="bev">A gépi előkészítés (a nyers OCR, a lapide.org átírása és egy második OCR összevetése) után megmaradt
    kétes helyek, a nyomtatott lap képével. Minden kérdésnél válaszd ki a helyes alakot vagy írd be, majd mentsd a
    válaszokat a GitHubra. Új fejezet előkészítése:
    <a href="https://github.com/${TAROLO}/actions/workflows/lapide_elokeszit.yml" target="_blank" rel="noopener">Lapide: latin szöveg előkészítése</a>
    („Run workflow”, könyv és fejezetek megadásával).</p>
    ${L.length ? `<table class="lista"><thead><tr><th>Fejezet</th><th>Kötet</th><th>Kérdés</th><th>Állapot</th><th>Előkészítve</th></tr></thead>
    <tbody>${sorok}</tbody></table>` : `<p class="ures">Még nincs előkészített fejezet.</p>`}`;
}

// ---- egy fejezet ----
let A = null, V = {};

function kepUrl(n) { return A.kepurl.replace("{n4}", String(n).padStart(4, "0")); }
function lapN(lap) { const m = /^(\d+)([ab]?)$/.exec(lap || ""); return m ? { n: +m[1] + A.eltolas, h: m[2] || "a" } : null; }
const KEPEK = {};
function kep(n) {
  if (!KEPEK[n]) KEPEK[n] = new Promise((ok, hiba) => {
    const i = new Image(); i.onload = () => ok(i); i.onerror = hiba; i.src = kepUrl(n);
  });
  return KEPEK[n];
}

async function rajzol(q, doboz) {
  const d = q.doboz; let n, x0, y0, cw, ch, box = null;
  const meret = d ? A.kepmeret[d.n] : null;
  if (d && meret) {
    const [W, H] = meret; n = d.n;
    x0 = d.x < W / 2 ? 0 : W / 2 - 20; cw = W / 2 + 20;
    y0 = Math.max(0, d.y - 7 * d.h); ch = Math.min(H, d.y + 8 * d.h) - y0;
    box = [d.x - x0, d.y - y0, d.w, d.h];
  } else {
    const L = lapN(A.sorok[q.sor].lap); if (!L) { doboz.innerHTML = `<p class="betolt">Nincs lapkép.</p>`; return; }
    n = L.n;
  }
  let im;
  try { im = await kep(n); } catch (e) { doboz.innerHTML = `<p class="betolt">A lapkép nem tölthető be (archive.org).</p>`; return; }
  const [W, H] = meret || [im.naturalWidth, im.naturalHeight];
  const f = im.naturalWidth / W;
  if (!box) {   // nincs pontos hely: a hasáb teljes magasságban
    const L = lapN(A.sorok[q.sor].lap);
    x0 = L.h === "b" ? W / 2 - 20 : 0; cw = W / 2 + 20; y0 = 0; ch = H;
  }
  const c = document.createElement("canvas");
  c.width = Math.round(cw * f); c.height = Math.round(ch * f);
  const g = c.getContext("2d");
  g.drawImage(im, x0 * f, y0 * f, cw * f, ch * f, 0, 0, c.width, c.height);
  if (box) {
    g.strokeStyle = "#d00000"; g.lineWidth = 3;
    g.strokeRect((box[0] - 6) * f, (box[1] - 6) * f, (box[2] + 12) * f, (box[3] + 12) * f);
  }
  doboz.innerHTML = ""; doboz.appendChild(c);
}

function sorSzoveg(q) {
  // a sor szövege: a kérdéses rész kiemelve, a többi jelölés egyszerűsítve
  return esc(A.sorok[q.sor].latin).replace(/«K(\d+)»(?:\{([^{}|]*)\|([^{}]*)\}|⟦([^⟧]*)⟧|⟪([^⟫]*)⟫)/g, (m, k, n, o, ny, org) => {
    const t = n != null ? `${n} | ${o}` : (ny != null ? ny : org);
    return +k === q.k ? `<mark>${t}</mark>` : `<span class="mas">${t}</span>`;
  });
}

const FAJTA = { ketes: "kétes", jegyzet: "jegyzet?", "nyomtatás": "csak a nyersben", bizonytalan: "csak a nyersben", org: "csak a lapide.org-ban" };

function valaszGombok(q) {
  if (q.jel === "ketes") return [["n", "Nyers: " + q.nyers], ["o", "lapide.org: " + q.org]];
  if (q.jel === "nyers") return [["=", "Marad"], ["-", "Törlendő"]];
  return [["=", "Betoldandó"], ["-", "Nem kell"]];
}

function kerdesHtml(q) {
  const s = A.sorok[q.sor]; const v = V[q.k];
  const sajat = v != null && !["n", "o", "=", "-"].includes(v) ? v : "";
  const gombok = valaszGombok(q).map(([k, t]) =>
    `<button type="button" data-v="${esc(k)}" aria-pressed="${v === k}">${esc(t.length > 60 ? t.slice(0, 57) + "…" : t)}</button>`).join("");
  const n = q.doboz ? q.doboz.n : (lapN(s.lap) || {}).n;
  return `<section class="kerdes${v != null ? " valaszolt" : ""}" id="K${q.k}" data-k="${q.k}">
    <div class="kfej"><span class="k">K${q.k}</span><span class="hely">${esc(s.hely)} · ${esc(s.tipus)} · ${esc(s.lap)}</span>
      <span class="fajta">${esc(FAJTA[q.fajta] || FAJTA[q.jel] || q.fajta)}</span></div>
    <div class="kep"><p class="betolt">Lapkép betöltése…</p></div>
    <p class="kepalatt">${q.doboz ? "Pirossal: a második OCR szerinti hely." : "A pontos hely nem ismert: a hasáb teljes képe."}
      ${n ? `<a href="https://archive.org/details/${A.ia}/page/n${n}/mode/1up" target="_blank" rel="noopener">A lap nagyban</a>` : ""}</p>
    <div class="szoveg" lang="la">${sorSzoveg(q)}</div>
    <dl class="valtozat">
      ${q.nyers ? `<dt>Nyers OCR</dt><dd lang="la">${esc(q.nyers)}</dd>` : ""}
      ${q.org ? `<dt>lapide.org</dt><dd lang="la">${esc(q.org)}</dd>` : ""}
      ${q.tess ? `<dt>Második OCR</dt><dd lang="la">${esc(q.tess)}</dd>` : ""}
    </dl>
    <div class="valasz">${gombok}
      <input type="text" lang="la" placeholder="Helyes szöveg…" value="${esc(sajat)}" class="${sajat ? "aktiv" : ""}" aria-label="Helyes szöveg (K${q.k})"></div>
  </section>`;
}

function allapot() {
  const db = A.kerdesek.filter((q) => V[q.k] != null).length;
  $("#szamlalo").textContent = `${db} / ${A.kerdesek.length} megválaszolva`;
  const tsv = valaszTsv();
  const fajl = `ellenorzes/${A.kotet}/valasz/${nev(A)}_valasz_${new Date().toISOString().slice(0, 16).replace(/[-:T]/g, "")}.tsv`;
  $("#github").href = `https://github.com/${TAROLO}/new/main?filename=${encodeURIComponent(fajl)}&value=${encodeURIComponent(tsv)}`;
}

function valaszTsv() {
  return `# ${cimke(A)} (${A.kotet}) – válaszok, ${new Date().toISOString().slice(0, 10)}\n` +
    A.kerdesek.filter((q) => V[q.k] != null).map((q) => `K${q.k}\t${String(V[q.k]).replace(/[\t\n]/g, " ")}`).join("\n") + "\n";
}

function beallit(k, v) {
  if (v == null || v === "") delete V[k]; else V[k] = v;
  ment(A, V);
  const el = document.getElementById("K" + k);
  el.classList.toggle("valaszolt", V[k] != null);
  el.querySelectorAll("button[data-v]").forEach((b) => b.setAttribute("aria-pressed", String(V[k] === b.dataset.v)));
  const inp = el.querySelector("input");
  if (["n", "o", "=", "-"].includes(V[k]) || V[k] == null) { if (document.activeElement !== inp) inp.value = ""; inp.classList.remove("aktiv"); }
  else inp.classList.add("aktiv");
  allapot();
}

async function fejezet(kotet, f) {
  try { A = await json(`data/${kotet}/${f}.json`); } catch (e) {
    $("#fo").innerHTML = `<p class="ures">Ez a fejezet nincs előkészítve. <a href="#">Vissza a listához</a></p>`; return;
  }
  V = betolt(A);
  document.title = `${cimke(A)} – Lapide-ellenőrzés`;
  $("#fo").innerHTML = `<h1><a href="#">Lapide-ellenőrzés</a> · ${esc(cimke(A))}</h1>
    <p class="bev">Előkészítve: ${esc(A.keszult)}. „Nyers” = az archive.org OCR-je, „lapide.org” = a javított átírás
    (néha kihagy vagy betold), „második OCR” = saját olvasat. Csak a nyomtatott lap számít.</p>
    <div class="sav"><span class="szamlalo" id="szamlalo"></span>
      <span class="gombok">
        <a class="gomb fo" id="github" target="_blank" rel="noopener" title="Új fájl a GitHub-tárolóban a válaszokkal; ott „Commit changes”">Mentés a GitHubra</a>
        <button type="button" id="letolt">Letöltés (TSV)</button>
        <button type="button" id="masol">Másolás</button>
        <button type="button" id="kovetkezo">Következő megválaszolatlan</button>
      </span></div>
    ${A.kerdesek.length ? A.kerdesek.map(kerdesHtml).join("") : `<p class="ures">Ebben a fejezetben nincs kérdés: a vázlat válasz nélkül rögzíthető.</p>`}
    <p class="megj">A válaszok ebben a böngészőben megmaradnak. A „Mentés a GitHubra” új fájlt nyit a ${TAROLO} tárolóban
    (bejelentkezés kell); a „Commit changes” után a tiszta szöveg automatikusan elkészül.</p>`;
  allapot();
  $("#letolt").onclick = () => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([valaszTsv()], { type: "text/tab-separated-values" }));
    a.download = `${nev(A)}_valasz.tsv`; a.click();
  };
  $("#masol").onclick = async () => { try { await navigator.clipboard.writeText(valaszTsv()); $("#masol").textContent = "Másolva"; } catch (e) { /* */ } };
  $("#kovetkezo").onclick = () => {
    const q = A.kerdesek.find((x) => V[x.k] == null);
    if (q) document.getElementById("K" + q.k).scrollIntoView({ behavior: "smooth" });
  };
  // lapképek lustán, ahogy a kérdés a képernyőre ér
  const fig = new IntersectionObserver((es) => es.forEach((en) => {
    if (!en.isIntersecting) return; fig.unobserve(en.target);
    const q = A.kerdesek.find((x) => x.k === +en.target.dataset.k);
    rajzol(q, en.target.querySelector(".kep"));
  }), { rootMargin: "600px" });
  document.querySelectorAll(".kerdes").forEach((el) => fig.observe(el));
}

function utvonal() {
  const m = /^#(v\d\d)\/(\w+_\d+)$/.exec(location.hash);
  if (m) fejezet(m[1], m[2]); else { A = null; lista(); }
  window.scrollTo(0, 0);
}
$("#fo").addEventListener("click", (e) => {
  const b = e.target.closest(".kerdes button[data-v]"); if (!b || !A) return;
  const k = +b.closest(".kerdes").dataset.k;
  beallit(k, V[k] === b.dataset.v ? null : b.dataset.v);
});
$("#fo").addEventListener("input", (e) => {
  if (e.target.tagName !== "INPUT" || !A) return;
  beallit(+e.target.closest(".kerdes").dataset.k, e.target.value.trim() || null);
});
window.addEventListener("hashchange", utvonal);
utvonal();
