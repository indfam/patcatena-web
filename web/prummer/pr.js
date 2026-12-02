// Prümmer-kereső: Vademecum theologiae moralis – latin szöveg és magyar fordítás (statikus adatok + Pagefind).
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const V = new URL(import.meta.url).searchParams.get("v") || "";
const json = async (u) => { const r = await fetch(V ? `${u}?v=${V}` : u); if (!r.ok) throw new Error(u); return r.json(); };

let T = [], SZ = {}, TSZ = [], pagefind = null;
const szam = new Map();          // margószám → tétel
const csucsok = [];              // a szerkezet minden egysége, szülővel
const SZINTNEV = { 1: "traktátus", 2: "szakasz", 3: "kérdés", 4: "fejezet", 5: "cikkely", 6: "paragrafus" };

// ---- Beágyazás: magasság és görgetés ----
const jelezMagassag = () => parent !== window &&
  parent.postMessage({ type: "patcatena-magassag", h: document.documentElement.scrollHeight }, "*");
new ResizeObserver(jelezMagassag).observe(document.body);
function gorget(el) {
  if (!el) return;
  if (parent === window) { el.scrollIntoView({ block: "start", behavior: "smooth" }); return; }
  parent.postMessage({ type: "patcatena-gorget", y: Math.round(el.getBoundingClientRect().top + scrollY) }, "*");
}

// ---- Módváltás ----
const MODOK = ["temak", "szoveg", "szam"];
function mod(nev) {
  for (const m of MODOK) { $(`#tab-${m}`).setAttribute("aria-selected", m === nev); $(`#panel-${m}`).hidden = m !== nev; }
}
for (const m of MODOK) $(`#tab-${m}`).onclick = () => mod(m);

// ---- Szerkezet ----
function bejar(lista, szulo, pars) {
  for (const cs of lista) { cs.szulo = szulo; cs.pars = pars; csucsok.push(cs); bejar(cs.gy, cs, pars); }
}
const cimHu = (cs) => cs.hu || cs.la;
function traktatusCim(cs) {
  if (cs.sz !== 1 || /^Appendix/.test(cs.la)) return cimHu(cs);
  const i = trSorszam(cs) + (cs.pars === "II" ? 1 : 0);
  return i === 0 ? cimHu(cs) : `${cs.pars === "II" ? "II. rész, " : ""}${romai(i)}. traktátus: ${cimHu(cs)}`;
}
function trSorszam(cs) { const l = SZ.reszek.find((r) => r.pars === cs.pars).tr; return l.indexOf(cs); }
function romai(n) {
  const t = [[10, "X"], [9, "IX"], [5, "V"], [4, "IV"], [1, "I"]]; let s = "";
  for (const [v, r] of t) while (n >= v) { s += r; n -= v; }
  return s;
}
function utvonalaN(n) {
  const ut = [];
  let lista = SZ.reszek.flatMap((r) => r.tr);
  for (;;) {
    const cs = lista.find((c) => c.tol <= n && n <= c.ig);
    if (!cs) break;
    ut.push(cs); lista = cs.gy;
  }
  return ut;
}
const utHtml = (ut) => ut.map((cs) => `<a href="#e/${cs.sz}/${cs.tol}">${esc(traktatusCim(cs))}</a>`).join(" › ");

function fa() {
  const ag = (cs) => {
    const db = cs.ig - cs.tol + 1;
    const fej = `${esc(cs.sz === 1 ? traktatusCim(cs) : cimHu(cs))}<span class="tart">${cs.tol === cs.ig ? `${cs.tol}.` : `${cs.tol}–${cs.ig}.`} sz.</span>`;
    if (!cs.gy.length) return `<p class="level"><a href="#e/${cs.sz}/${cs.tol}">${fej}</a></p>`;
    return `<details><summary>${fej}<a class="nyit" href="#e/${cs.sz}/${cs.tol}">megnyitás</a></summary>${cs.gy.map(ag).join("")}</details>`;
  };
  $("#fa").innerHTML = SZ.reszek.map((r) =>
    `<p class="pars">${r.pars === "I" ? "I. rész" : "II. rész: A szentségekről"}</p>${r.tr.map(ag).join("")}`).join("");
  $("#allapot").textContent = SZ.kesz >= 949 ? "A teljes Vademecum magyar fordítással olvasható; a fejezeteknél a nagy Manuale megfelelő része is megnyitható (gépi latin szöveg)."
    : `A magyar fordítás a ${SZ.kesz}. számig készült el; a többi helyen egyelőre a gépi latin szöveg olvasható.`;
}

// ---- Egy tétel ----
function bekezdesek(s, latin) {
  return s.split(/\s*¶\s*/).filter(Boolean).map((p) => {
    const csakCim = p.replace(/\[[^\]]+\]/g, "").trim() === "";
    if (csakCim) return p.match(/\[[^\]]+\]/g).map((c) => `<p class="bel">${esc(c.slice(1, -1))}</p>`).join("");
    const jegyz = /^[¹²³⁴⁵]/.test(p);
    return `<p${jegyz ? ' class="jegyzet"' : ""}${latin ? ' lang="la"' : ""}>${manualeLinkek(esc(p)).replace(/\[([^\]]+)\]/g, '<span class="bel">$1</span>')}</p>`;
  }).join("");
}
const jel = (t) => t.jel || `${t.n}.`;
// A Manuale-hivatkozások („Manuale Theologiae Moralis c. művünk III. kötetében, 703. sz.”, „Man. theol. mor. III 703”)
// a beépített Manuale-olvasóra mutatnak
const TOM = { I: 1, II: 2, III: 3 };
function manualeLinkek(h) {
  if (!SZ.manuale) return h;
  return h
    .replace(/(Manuale Theologiae Moralis c\. műv\S* (I{1,3})\. kötetében, (?:a )?(\d+)\.(?: skk\.)? sz\.)/g,
      (m, egesz, k, n) => `<a href="#M/${TOM[k]}/${n}">${egesz}</a>`)
    .replace(/(Man(?:uale|uali|\.) [Tt]heol(?:ogiae)?\.? mor\.? (I{1,3}),? (?:n\. )?(\d+))/g,
      (m, egesz, k, n) => `<a href="#M/${TOM[k]}/${n}">${egesz}</a>`);
}
function bovebben(cs) {
  if (!cs || !cs.m || !cs.m.length || !SZ.manuale) return "";
  return `<p class="bovebben">Bővebben a <i>Manuale theologiae moralis</i> című nagy művében: ${cs.m.map(([tom, tol, ig]) =>
    `<a href="#M/${tom}/${tol}${ig > tol ? `-${ig}` : ""}">${romai(tom)}. kötet, ${tol}${ig > tol ? `–${ig}` : ""}. sz.</a>`).join("; ")}</p>`;
}

// ---- Manuale-olvasó (#M/<kötet>/<szám> vagy <tól>-<ig>) ----
const MAN = {};
async function manuale(tom) {
  if (!MAN[tom]) { const d = await json(`data/manuale${tom}.json`); MAN[tom] = { t: d, sz: new Map(d.map((x) => [x.n, x])) }; }
  return MAN[tom];
}
async function manualeLap(tom, tol, ig) {
  const M = await manuale(tom);
  // a keresett szám, vagy ha a gépi tagolás nem találta, az azt tartalmazó (megelőző) tétel
  const elotte = (n) => M.t.filter((x) => x.n <= n).pop() || M.t[0];
  const a = elotte(tol), b = elotte(Math.max(ig || tol, tol));
  let lista = M.t.slice(M.t.indexOf(a), M.t.indexOf(b) + 1);
  const csonka = lista.length > 30; if (csonka) lista = lista.slice(0, 30);
  const uj = lista[0].n !== tol ? `<p class="uzenet">A ${tol}. számot a gépi tagolás nem különítette el; a ${lista[0].n}. számban kell lennie.</p>` : "";
  const elozo = M.t[M.t.indexOf(lista[0]) - 1], kov = M.t[M.t.indexOf(lista[lista.length - 1]) + 1];
  const tetel = (x) => `<div class="tetel" id="m${x.n}"><p class="szam"><a href="#M/${tom}/${x.n}">${x.n}.</a><span>${x.lap ? `${x.lap}. oldal` : ""}</span></p>
    ${x.ut ? `<p class="ut" lang="la">${esc(x.ut)}</p>` : ""}<div class="la manuale" lang="la">${x.la.split(/\s*¶\s*/).filter(Boolean).map((p) =>
      `<p${p.startsWith("Jegyz.:") ? ' class="jegyzet"' : ""}>${esc(p)}</p>`).join("")}</div></div>`;
  $("#eredmeny").innerHTML = `<section class="egyseg"><h2 class="egysegcim">Manuale theologiae moralis, ${romai(tom)}. kötet</h2>
    <p class="ocrjel">Gépi szövegfelismerés, javítatlan latin szöveg (13. kiadás, 1955; a szöveg a 12. kiadásé). A számozás gépi;
    az idézés előtt a nyomtatott kiadásban ellenőrizendő.</p>${uj}${lista.map(tetel).join("")}
    ${csonka ? `<p class="uzenet">A szakasz folytatódik: <a href="#M/${tom}/${lista[lista.length - 1].n + 1}">tovább</a>.</p>` : ""}
    <div class="lapozo">${elozo ? `<a class="gomb" href="#M/${tom}/${elozo.n}">Előző szám</a>` : ""}<a class="gomb" href="javascript:history.back()">Vissza</a>${kov ? `<a class="gomb" href="#M/${tom}/${kov.n}">Következő szám</a>` : ""}</div></section>`;
  gorget($("#eredmeny"));
}

function tetelHtml(t) {
  const fej = `<p class="szam"><a href="#n/${t.n}">${jel(t)}</a>${t.lap ? `<span>${t.lap}. oldal</span>` : ""}</p>`;
  if (t.ocr) return `<div class="tetel" id="n${t.n}">${fej}<div class="ket-hasab ocr"><div class="la">
      <p class="ocrjel">Gépi szövegfelismerés, javítatlan latin szöveg – a magyar fordítás még nem készült el.</p>${bekezdesek(t.la, true)}</div></div></div>`;
  return `<div class="tetel" id="n${t.n}">${fej}<div class="ket-hasab">
    <div class="hu" lang="hu"><h3>Magyarul</h3>${bekezdesek(t.hu)}</div>
    <div class="la"><h3>Latinul</h3>${bekezdesek(t.la, true)}</div></div></div>`;
}

// ---- Egység megnyitása (#e/<szint>/<első szám>) ----
const MAX = 25;
function egyseg(sz, tol, cel) {
  const cs = csucsok.find((c) => c.sz === sz && c.tol === tol);
  if (!cs) { $("#eredmeny").innerHTML = `<p class="uzenet">Nincs ilyen egység.</p>`; return; }
  const ut = [];
  for (let c = cs.szulo; c; c = c.szulo) ut.unshift(c);
  let tolN = cs.tol, igN = cs.ig;
  if (igN - tolN + 1 > MAX) {  // nagy egység: a gyermekek listája és a bevezető számok
    const elso = cs.gy.length ? cs.gy[0].tol - 1 : tolN + MAX - 1;
    igN = Math.min(elso, tolN + MAX - 1);
  }
  const tt = T.filter((t) => t.n >= tolN && t.n <= igN);
  const gy = cs.gy.length ? `<ul>${cs.gy.map((g) => `<li><a href="#e/${g.sz}/${g.tol}">${esc(cimHu(g))}</a>
    <span class="tart">${g.tol}–${g.ig}. sz.</span></li>`).join("")}</ul>` : "";
  $("#eredmeny").innerHTML = `<section class="egyseg">${ut.length ? `<p class="ut">${utHtml(ut)}</p>` : ""}
    <h2 class="egysegcim">${esc(cs.sz === 1 ? traktatusCim(cs) : cimHu(cs))}</h2>${cs.hu ? `<p class="lat-cim" lang="la">${esc(cs.la)}</p>` : ""}${bovebben(cs)}
    ${tt.map(tetelHtml).join("")}${gy}<div class="lapozo">${lapozo(cs)}</div></section>`;
  gorget(cel ? $(`#n${cel}`) : $("#eredmeny"));
}
function lapozo(cs) {
  const testver = csucsok.filter((c) => c.sz === cs.sz).sort((a, b) => a.tol - b.tol);
  const i = testver.indexOf(cs);
  const g = (j, s) => j < 0 || j >= testver.length ? `<button disabled>${s}</button>`
    : `<a class="gomb" href="#e/${testver[j].sz}/${testver[j].tol}">${s}</a>`;
  return g(i - 1, `Előző ${SZINTNEV[cs.sz]}`) + g(i + 1, `Következő ${SZINTNEV[cs.sz]}`);
}
function szamLap(n) {
  if (!szam.has(n)) { $("#eredmeny").innerHTML = `<p class="uzenet">Nincs ${n}. szám.</p>`; return; }
  const ut = utvonalaN(n);
  const cs = [...ut].reverse().find((c) => c.ig - c.tol + 1 <= MAX) || ut[ut.length - 1];
  if (cs && cs.ig - cs.tol + 1 <= MAX) { egyseg(cs.sz, cs.tol, n); return; }
  const t = szam.get(n);
  const elozo = T[T.indexOf(t) - 1], kov = T[T.indexOf(t) + 1];
  $("#eredmeny").innerHTML = `<section class="egyseg"><p class="ut">${utHtml(ut)}</p>${bovebben([...ut].reverse().find((c) => c.m && c.m.length))}${tetelHtml(t)}
    <div class="lapozo">${elozo ? `<a class="gomb" href="#n/${elozo.n}">Előző szám</a>` : ""}${kov ? `<a class="gomb" href="#n/${kov.n}">Következő szám</a>` : ""}</div></section>`;
  gorget($("#eredmeny"));
}
function szamLista() {
  $("#szamlista").innerHTML = csucsok.filter((c) => c.sz === 1).map((c) =>
    `<p><a href="#e/1/${c.tol}">${/^Appendix/.test(c.la) ? "Függ." : `${c.tol}–${c.ig}.`}</a> <span>${esc(traktatusCim(c))}</span></p>`).join("");
}

// ---- Tárgyszótár és szöveges keresés ----
function tszLista() {
  const kat = [...new Set(TSZ.map((x) => x.kat))];
  $("#tszlista").innerHTML = `<div class="tszkat">${kat.map((k) => `<h4>${esc(k)}</h4><p>${TSZ.filter((x) => x.kat === k)
    .map((x) => `<a href="#t/${x.i}">${esc(x.t)}</a>`).join("")}</p>`).join("")}</div>`;
  const trs = csucsok.filter((c) => c.sz === 1);
  $("#straktatus").innerHTML = `<option value="">mind</option>` + trs.map((c) => `<option>${esc(c.hu)}</option>`).join("");
}
const kisbetu = (s) => s.toLocaleLowerCase("hu").trim();
function tszKeres(q) {
  const k = kisbetu(q);
  return TSZ.find((x) => kisbetu(x.t) === k || x.sz.some((s) => kisbetu(s) === k));
}
async function pf() {
  if (!pagefind) {
    pagefind = await import(`./pagefind/pagefind.js${V ? "?v=" + V : ""}`);
    await pagefind.options({ excerptLength: 32 });
  }
  return pagefind;
}
async function kereses(q, tsz) {
  const ki = $("#eredmeny");
  ki.innerHTML = `<p class="toltes">Keresés…</p>`;
  const p = await pf();
  const filters = $("#straktatus").value ? { traktatus: $("#straktatus").value } : {};
  const kerdesek = tsz ? [...new Set([tsz.t, ...tsz.sz, ...tsz.la])] : [q];
  const valaszok = await Promise.all(kerdesek.map((x) => p.search(x, { filters })));
  const egyedi = new Map();
  for (const r of valaszok) for (const x of r.results) if (!egyedi.has(x.id)) egyedi.set(x.id, x);
  const fej = tsz ? `<p class="tszfej">Tárgyszó: <b>${esc(tsz.t)}</b> (${esc(tsz.kat)}) · keresve: ${kerdesek.map(esc).join(", ")}</p>` : "";
  if (!egyedi.size) { ki.innerHTML = fej + `<p class="uzenet">Nincs találat erre: „${esc(q)}”. Próbálja más szóalakkal vagy latinul.</p>`; return; }
  const lista = [...egyedi.values()];
  const adat = await Promise.all(lista.slice(0, 200).map((x) => x.data()));
  adat.sort((a, b) => +a.meta.n - +b.meta.n);
  ki.innerHTML = fej + `<p class="osszegzes">${lista.length} szám${lista.length > 200 ? " (az első 200 látszik)" : ""}</p>` + adat.map((a) => {
    const n = +a.meta.n, t = szam.get(n), ut = utvonalaN(n);
    const hely = ut.slice(-2).map(cimHu).join(" › ");
    return `<div class="talalat"><h4><a href="#n/${n}">${t ? jel(t) : n + "."}</a> <span>${esc(hely)}${t && t.ocr ? " · latin (gépi szöveg)" : ""}</span></h4>
      <p>${a.excerpt}</p></div>`;
  }).join("");
}

// ---- Útvonalak: #e/<szint>/<szám> · #n/<szám> · #q/szavak · #t/<tárgyszó> ----
$("#urlap-szoveg").onsubmit = (ev) => {
  ev.preventDefault();
  const h = `#q/${encodeURIComponent($("#kerdes").value.trim())}`;
  if (location.hash === h) utvonal(); else location.hash = h;
};
$("#urlap-szam").onsubmit = (ev) => {
  ev.preventDefault();
  const h = `#n/${parseInt($("#szam").value, 10)}`;
  if (location.hash === h) utvonal(); else location.hash = h;
};
async function utvonal() {
  const h = decodeURIComponent(location.hash.slice(1));
  const [tipus, ...resz] = h.split("/");
  const ertek = resz.join("/");
  if (tipus === "e" && resz.length >= 2) { mod("temak"); egyseg(+resz[0], +resz[1]); }
  else if (tipus === "M" && resz.length >= 2) {
    const [a, b] = resz[1].split("-").map(Number);
    await manualeLap(+resz[0], a, b || a);
  }
  else if (tipus === "n" && ertek) { mod("szam"); $("#szam").value = ertek; szamLap(+ertek); }
  else if (tipus === "t" && TSZ[+ertek]) { mod("szoveg"); $("#kerdes").value = TSZ[+ertek].t; await kereses(TSZ[+ertek].t, TSZ[+ertek]); }
  else if (tipus === "q" && ertek) { mod("szoveg"); $("#kerdes").value = ertek; await kereses(ertek, tszKeres(ertek)); }
  else $("#eredmeny").innerHTML = "";
}
window.addEventListener("hashchange", utvonal);
$("#straktatus").onchange = () => { if (location.hash.startsWith("#q/") || location.hash.startsWith("#t/")) utvonal(); };

[T, SZ, TSZ] = await Promise.all([json("data/tetelek.json"), json("data/szerkezet.json"), json("data/targyszotar.json")]);
for (const t of T) szam.set(t.n, t);
for (const r of SZ.reszek) bejar(r.tr, null, r.pars);
fa();
tszLista();
szamLista();
utvonal();
