#!/usr/bin/env python3
"""Lapide: háromutas összevetés (nyers ABBYY-OCR + lapide.org + saját Tesseract-OCR) – a latin előkészítése emberi/
Claude-munka nélkül, csak a valódi kétes helyek maradnak.

  python3 eszkozok/lapide_harom.py ocr Lev 24 27 [--kotet v02] [-P 4]
      a fejezetek lapképeit letölti (forras/lapkep_<kotet>/), hasábonként Tesseracttal (lat) szópozíciós TSV-t készít
      (forras/tess_<kotet>/lNNNN_c.tsv). Ingyenes, gépi; egy kötet egy éjszaka alatt lefuttatható.
  python3 eszkozok/lapide_harom.py vazlat Lev 24 [--kotet v02]
      → munka/<kotet>_harom/Lev_24.tsv (hely, bek, tipus, lap, latin): a lapide_org.py javit vázlatához hasonló, de
      a nyers↔lapide.org eltéréseket a Tesseract-olvasat dönti el; margójegyzet, élőfej, lapszám automatikusan kiesik.
      Megmaradó jelek: {nyers|lapide.org} kétes; ⟦…⟧ csak a nyomtatásban (pl. lábjegyzet – a lapide.org-ból hiányzik);
      ⟪…⟫ csak a lapide.org-ban, a Tesseract sem látja. Minden jelölt helyhez sorszám: «K12».
      Mellé: Lev_24_kerdes.txt (a kétes helyek listája) és Lev_24_kerdes_NN.png (a lapkép kivágásai, sorszámmal),
      Lev_24_dontes.tsv (az automatikus döntések naplója).
  python3 eszkozok/lapide_harom.py valasz Lev 24      # <alap>_valasz.tsv (K<n> TAB n|o|=|-|szöveg) → <alap>_tiszta.tsv
      (ezen végezhető kézzel a szerkezeti javítás: sor törlése, típus, egységhatár – a Vulgata-szöveg sorai törlendők)
  python3 eszkozok/lapide_harom.py rogzit Lev 24      # <alap>_tiszta.tsv → v02/latin.tsv (+ a döntések a javítási naplóba);
      a magyar fordítás ezután külön: lapide_ir.magyar('v02', 'Lev.24.2', ['…', …])
"""
import os, re, sys, json, difflib, subprocess, urllib.request, unicodedata
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lapide_org as LO

GY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LD = os.path.join(GY, 'szovegek', 'lapide')
KOTET = {'v02': ('commentariainscr02lapi_0', 32, '26'),   # archive.org azonosító, lapeltolás, zip-könyvtár[, tárhely]
         'v15': ('commentariainscr15lapi', 16, '0', 'ia800709'),
         'v16': ('commentariainscr16lapi', 0, '2', 'ia802805'),
         'v21': ('commentariainscr21lapi', 50, '8', 'ia803200')}
URL = ('https://{s}.us.archive.org/BookReader/BookReaderImages.php?zip=/{z}/items/{a}/{a}_jp2.zip'
       '&file={a}_jp2/{a}_{n:04d}.jp2&id={a}&scale=1&rotate=0')
FEJ = re.compile(r'^(LEVITICUM|NUMERI|DEUTERONOMIUM|COMMENTARIA|CAP\.?|IN|LEV|NUM|DEUT)', re.I)


def norm(w):
    w = unicodedata.normalize('NFD', w.lower().replace('æ', 'ae').replace('œ', 'oe'))
    w = ''.join(c for c in w if not unicodedata.combining(c))
    return re.sub(r'[^0-9a-zא-תα-ω]', '', w.replace('j', 'i').replace('v', 'u'))


def lapok(konyv, fej, kotet):
    """A fejezet nyers egységeinek nyomtatott lapjai → levélszámok."""
    a, elt, z = KOTET[kotet][:3]
    L = set()
    for r in nyers_sorok(konyv, fej, kotet):
        m = re.match(r'(\d+)([ab])', r[3])
        if m: L.add(int(m.group(1)))
    return sorted(L), elt


def kep(kotet, n):
    a, elt, z = KOTET[kotet][:3]
    srv = KOTET[kotet][3] if len(KOTET[kotet]) > 3 else 'ia800601'
    d = os.path.join(LD, 'forras', f'lapkep_{kotet}'); os.makedirs(d, exist_ok=True)
    f = os.path.join(d, f'l{n:04d}.jpg')
    if not os.path.exists(f) or os.path.getsize(f) < 10000:
        with urllib.request.urlopen(URL.format(a=a, z=z, n=n, s=srv), timeout=120) as r:
            open(f, 'wb').write(r.read())
    return f


def hasab_koz(im):
    """A két hasáb közti fehér sáv x-helye (a lap középső ötödében a legkevesebb festékű oszlop)."""
    W, H = im.size
    g = im.convert('L').crop((int(W * 0.38), int(H * 0.12), int(W * 0.62), int(H * 0.9))).point(lambda v: 1 if v < 140 else 0)
    px = g.load(); gw, gh = g.size
    col = [sum(px[x, y] for y in range(0, gh, 3)) for x in range(gw)]
    sm = [sum(col[max(0, i - 7):i + 8]) for i in range(gw)]
    return int(W * 0.38) + min(range(gw), key=lambda i: (sm[i], abs(i - gw // 2)))


def ocr_level(kotet, n):
    from PIL import Image
    d = os.path.join(LD, 'forras', f'tess_{kotet}'); os.makedirs(d, exist_ok=True)
    ki = [os.path.join(d, f'l{n:04d}_{c}.tsv') for c in (0, 1)]
    if all(os.path.exists(f) for f in ki):
        return
    im = Image.open(kep(kotet, n))
    W, H = im.size
    g = hasab_koz(im)
    for c, (x0, x1) in enumerate([(0, g + 20), (g - 20, W)]):
        tmp = os.path.join(d, f'_t{n}_{c}.png')
        im.crop((x0, 0, x1, H)).save(tmp)
        out = subprocess.run(['tesseract', tmp, 'stdout', '-l', 'lat', '--psm', '4', 'tsv'],
                             capture_output=True, text=True).stdout
        os.remove(tmp)
        with open(ki[c], 'w', encoding='utf-8') as o:
            o.write(f'#x0={x0}\n' + out)


def tess_szavak(kotet, n):
    """Egy levél szavai olvasási sorrendben, (szó, levél, x, y, w, h, kategória). Kategória: test | margo | fej | kicsi."""
    S = []
    for c in (0, 1):
        f = os.path.join(LD, 'forras', f'tess_{kotet}', f'l{n:04d}_{c}.tsv')
        if not os.path.exists(f):
            continue
        L = open(f, encoding='utf-8').read().split('\n')
        x0 = int(L[0].split('=')[1])
        W = []
        for l in L[2:]:
            r = l.split('\t')
            if len(r) < 12 or r[0] != '5' or not r[11].strip():
                continue
            W.append(dict(t=r[11], x=int(r[6]) + x0, y=int(r[7]), w=int(r[8]), h=int(r[9]),
                          sor=(r[2], r[3], r[4]), conf=float(r[10])))
        if not W:
            continue
        hs = sorted(w['h'] for w in W if len(norm(w['t'])) >= 3)
        hmed = hs[len(hs) // 2] if hs else 30
        # a hasáb törzsének vízszintes határai: a sorkezdetek/sorvégek tömegéből
        sorok = {}
        for w in W:
            sorok.setdefault(w['sor'], []).append(w)
        kezd = sorted(min(x['x'] for x in s) for s in sorok.values() if len(s) >= 4)
        veg = sorted(max(x['x'] + x['w'] for x in s) for s in sorok.values() if len(s) >= 4)
        bal = kezd[len(kezd) // 5] - 40 if kezd else 0
        jobb = veg[len(veg) * 4 // 5] + 40 if veg else 10 ** 6
        ytop = min(w['y'] for w in W)
        for w in W:
            k = 'test'
            if w['x'] + w['w'] < bal + 30 or w['x'] > jobb - 30:
                k = 'margo'
            elif w['y'] < ytop + 1.5 * hmed and (FEJ.match(w['t']) or re.fullmatch(r'\d{2,3}', w['t'])):
                k = 'fej'
            elif w['h'] < .8 * hmed and len(norm(w['t'])) >= 3:
                k = 'kicsi'
            S.append((w['t'], n, w['x'], w['y'], w['w'], w['h'], k))
    return S


def _sorszam(s):
    s = re.sub(r'[^A-Z ]', ' ', s.upper()).split()
    s = ' '.join(w for w in s if w != 'CAPUT')
    for k, v in SORSZAM.items():
        if v == s:
            return k
    return None


def _lemma_kezdet(s):
    """„— 9, SINGULI PER TURMAS … —” alakú lemmakezdet versszáma (különben None)."""
    m = re.match(r'^[—–-]?\s*(\d{1,2})[.,]\s+(.*)', s)
    if not m:
        return None
    t = m.group(2)
    t = t[:t.index('—')] if '—' in t[:90] else t[:40]
    b = re.findall(r'[A-Za-zÆŒæœ]', t)
    if len(b) >= 4 and sum(c.isupper() for c in b) >= .55 * len(b):
        return int(m.group(1))
    return None


def _lemma_vers(szov, konyv, fej, v, elozo):
    """A lemma OCR-es versszámának ellenőrzése a Vulgatával: ha a lemma szavai nem abban a versben vannak, a fejezet
    (az előző lemmánál nem korábbi) legjobban egyező verse."""
    t = re.sub(r'^[—–-]?\s*\d{1,2}[.,]\s+', '', szov)
    t = t[:t.index('—')] if '—' in t else t[:60]
    lw = [norm(x) for x in re.findall(r"[A-Za-zÆŒæœ]{3,}", t)][:6]
    if not lw:
        return v
    def pont(vv):
        vw = {norm(x) for x in _vulgata(konyv, fej, [vv])}
        return sum(x in vw for x in lw)
    if pont(v) >= .6 * len(lw):
        return v
    jo = max(range(max(1, elozo), 61), key=lambda vv: (pont(vv), -abs(vv - v)))
    return jo if pont(jo) >= max(2, .6 * len(lw)) else v


def nyers_atcimkez(konyv, kotet):
    """A nyers tagolás fejezethatárai a „CAPUT <sorszám>” címsorokból (a gépi tagolás helyenként elcsúszik):
    hely → (sorrend szerinti) új hely. A „⟨CAPUT n⟩” pótsorok nem számítanak; a puszta „CAPUT” a következő fejezet."""
    ki, akt, lemv = [], None, None
    for l in open(os.path.join(LD, 'munka', f'{kotet}_latin_nyers.tsv'), encoding='utf-8'):
        r = l.rstrip('\n').split('\t')
        if not r[0].startswith(konyv + '.'):
            continue
        k, f, v = r[0].split('.')
        if f == '0' or f == 'dox':
            ki.append(r); continue
        if v == '0' and not (r[2] == 'cim' and re.match(r'\s*CAPUT\b', r[4]) and not r[4].startswith('⟨')):
            # a fejezetkezdő blokkban a gépi tagolás nem bontotta versekre a magyarázatot: lemmák keresése
            r = list(r)
            if akt is None:
                akt = int(f)
            lv = _lemma_kezdet(r[4]) if r[2] != 'cim' else None
            if lv:
                lv = _lemma_vers(r[4], konyv, akt, lv, lemv or 0)
                lemv = lv
                # a lemma egységes alakban („2. SINGULI …”), hogy a vázlat lemmaként kezelje
                r[4] = re.sub(r'^[—–-]?\s*\d{1,2}[.,]\s+', f'{lv}. ', r[4])
            r[0] = f'{k}.{akt}.{lemv or 0}'
            if r[4].startswith('⟨CAPUT'):
                continue
            ki.append(r); continue
        if r[2] == 'cim' and re.match(r'\s*CAPUT\b', r[4]) and not r[4].startswith('⟨'):
            n = _sorszam(r[4])
            akt = n if n else (akt + 1 if akt else int(f))
            lemv = None
        elif akt is None:
            akt = int(f)
        r = list(r)
        r[0] = f'{k}.{akt}.{v}' if not (r[2] == 'cim' and re.match(r'\s*CAPUT\b', r[4])) or r[4].startswith('⟨') \
            else f'{k}.{akt}.0'
        if r[4].startswith('⟨CAPUT'):
            continue
        ki.append(r)
    return ki


NYERS = {}


def nyers_sorok(konyv, fej, kotet):
    if (konyv, kotet) not in NYERS:
        NYERS[(konyv, kotet)] = nyers_atcimkez(konyv, kotet)
    sorok = []
    for r in NYERS[(konyv, kotet)]:
        if re.match(rf'{konyv}\.{fej}\.', r[0]) or re.match(rf'{konyv}\.{fej + 1}\.0$', r[0]) or \
                (fej == 1 and r[0] == f'{konyv}.0.0'):
            sorok.append(r)
    return sorok


def _illeszt(a, b):
    """a, b normalizált szólisták → a-index → b-index (egyező és azonos hosszú csere-blokkok)."""
    m = {}
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == 'equal' or (op == 'replace' and i2 - i1 == j2 - j1):
            for i, j in zip(range(i1, i2), range(j1, j2)):
                m[i] = j
    return m


def _hasonlo(a, b):
    return difflib.SequenceMatcher(None, norm(a), norm(b)).ratio()


ROMAI_OCR = re.compile(r'^[ivxlcmtrunhy1l|!\']+[.,;:]?$', re.I)


def _dp(A, B, kusz=.55):
    """Két rövid szólista fuzzy illesztése (Needleman–Wunsch): [(i|None, j|None), …]."""
    n, m = len(A), len(B)
    S = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        for j in range(m + 1):
            if i == 0 or j == 0:
                continue
            r = difflib.SequenceMatcher(None, LO.norm(A[i - 1]), LO.norm(B[j - 1])).ratio()
            S[i][j] = max(S[i - 1][j], S[i][j - 1], S[i - 1][j - 1] + (r if r >= kusz else -1))
    ki, i, j = [], n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0:
            r = difflib.SequenceMatcher(None, LO.norm(A[i - 1]), LO.norm(B[j - 1])).ratio()
            if r >= kusz and abs(S[i][j] - (S[i - 1][j - 1] + r)) < 1e-9:
                ki.append((i - 1, j - 1)); i -= 1; j -= 1; continue
        if i > 0 and (j == 0 or S[i][j] == S[i - 1][j]):
            ki.append((i - 1, None)); i -= 1
        else:
            ki.append((None, j - 1)); j -= 1
    return ki[::-1]


def _szavak(szovegek):
    """Szövegek → (szavak, forrás-index, utánuk álló írásjelek); a sorvégi elválasztást összevonja."""
    w, hova, utan, fel = [], [], [], None
    for k, s in enumerate(szovegek):
        for x in s.split():
            if not LO.norm(x):
                if utan: utan[-1] += ' ' + x
                continue
            if fel is not None:
                x = fel + x; fel = None
            if re.search(r'[a-zæœ]-$', x, re.I) and not x.endswith('--'):
                fel = x[:-1]; continue
            w.append(x); hova.append(k); utan.append('')
    if fel is not None:
        w.append(fel + '-'); hova.append(len(szovegek) - 1); utan.append('')
    return w, hova, utan


def _elozo_ngram(kotet):
    G = set()
    f = os.path.join(LD, kotet, 'latin.tsv')
    if os.path.exists(f):
        for l in open(f, encoding='utf-8'):
            z = [norm(x) for x in l.split('\t')[-1].split() if norm(x)]
            G |= {tuple(z[i:i + 4]) for i in range(len(z) - 3)}
    return G


ROMAI_JEL = {'x': ['X'], 'v': ['V'], 'y': ['V'], 'i': ['I'], '1': ['I'], 'l': ['I', 'L'], 'r': ['I'], 't': ['I'],
             '!': ['I'], '|': ['I'], 'j': ['I'], 'u': ['II', 'V', 'III'], 'n': ['II', 'IV'], 'm': ['III', 'II', 'IV'],
             'h': ['II'], 'c': ['C'], 'd': ['D'], 'w': ['VI', 'IV']}
SZAM_CSERE = {('4', '1'), ('9', '2'), ('5', '3'), ('6', '8'), ('3', '8'), ('0', '6'), ('9', '8')}
HEBER = re.compile(r'[\u0590-\u05ff]')
GOROG = re.compile(r'[\u0370-\u03ff\u1f00-\u1fff]')


def _romai_alak(n):
    alak = {''}
    for c in re.sub(r'[\s.,;:)]', '', n).lower():
        if c not in ROMAI_JEL:
            return set()
        alak = {a + b for a in alak for b in ROMAI_JEL[c]}
        if len(alak) > 2000:
            return set()
    return alak


def _szam_egyezik(n, o):
    """n (nyers OCR) és o (lapide.org) számok/római számok: o-t ki lehet-e olvasni n ismert OCR-tévesztéseiből."""
    ns, os_ = n.split(), o.split()
    if len(ns) != len(os_):
        return False
    for a, b in zip(ns, os_):
        a0, b0 = re.sub(r'[.,;:)]', '', a), re.sub(r'[.,;:)]', '', b)
        if a0 == b0:
            continue
        if b0.isdigit() and a0.isdigit() and len(a0) == len(b0):
            if all(x == y or (x, y) in SZAM_CSERE for x, y in zip(a0, b0)):
                continue
            return False
        if LO.ROMAI.match(b) and b0.upper() in _romai_alak(a0):
            continue
        if not re.search(r'\d', a0 + b0) and not LO.ROMAI.match(b) and \
                difflib.SequenceMatcher(None, LO.norm(a0), LO.norm(b0)).ratio() >= .6:
            continue
        return False
    return True


def _dont(n, o, t):
    """org | org! | nyers | kerdes"""
    if HEBER.search(o) and not HEBER.search(n):
        return 'org'
    if GOROG.search(n + o):
        return 'kerdes'
    if t and norm(t) == norm(o):
        return 'org'
    szam = bool(re.search(r'\d', n + o)) or any(LO.ROMAI.match(x) for x in o.split())
    if szam:
        return 'org!' if _szam_egyezik(n, o) else 'kerdes'
    if t and norm(t) == norm(n) and len(norm(n)) >= 4:
        return 'nyers'
    if difflib.SequenceMatcher(None, LO.norm(n), LO.norm(o)).ratio() >= .5 or len(LO.norm(o)) <= 3:
        return 'org'
    return 'kerdes'


def _nagy(nw, ow, i1, i2, j1, j2, mely=0):
    """Nagy csere-blokk: előbb durvább kulccsal (szókezdet) horgonyoz, a közöket fuzzy DP-vel illeszti."""
    if i2 <= i1 or j2 <= j1:
        return [('del', [i], []) for i in range(i1, i2)] + [('ins', [], [j]) for j in range(j1, j2)]
    if (i2 - i1) * (j2 - j1) <= 6000:
        ki = []
        for a, b in _dp(nw[i1:i2], ow[j1:j2]):
            if a is not None and b is not None: ki.append(('rep', [i1 + a], [j1 + b]))
            elif a is not None: ki.append(('del', [i1 + a], []))
            else: ki.append(('ins', [], [j1 + b]))
        return ki
    if mely >= 2:
        return [('del', [i], []) for i in range(i1, i2)] + [('ins', [], [j]) for j in range(j1, j2)]
    k = 3 if mely == 0 else 2
    sm = difflib.SequenceMatcher(None, [LO.norm(w)[:k] for w in nw[i1:i2]], [LO.norm(w)[:k] for w in ow[j1:j2]],
                                 autojunk=False)
    ki = []
    for op, a1, a2, b1, b2 in sm.get_opcodes():
        if op == 'equal' and a2 - a1 >= 2:
            ki += [('rep', [i1 + a], [j1 + b]) for a, b in zip(range(a1, a2), range(b1, b2))]
        else:
            ki += _nagy(nw, ow, i1 + a1, i1 + a2, j1 + b1, j1 + b2, mely + 1)
    return ki


def _athelyez(L2, nw, ow, n2t):
    """Áthelyezett szövegrész: a nyersben (a nyomtatás rendjében, Tesseracttal igazolva) törölt nagy blokkot a
    lapide.org máshová tett, azonos tartalmú betoldásával párosítja; a nyers helyén marad, a betoldás kiesik."""
    ins = {}
    for k, (op, I, J) in enumerate(L2):
        if op == 'ins':
            for j in J: ins[j] = k
    if not ins:
        return L2
    jl = sorted(ins)
    jk = [LO.norm(ow[j])[:3] for j in jl]
    torol_j, csere = set(), {}
    for k, (op, I, J) in enumerate(L2):
        if op != 'del' or len(I) < 8 or sum(i in n2t for i in I) < .6 * len(I):
            continue
        ik = [LO.norm(nw[i])[:3] for i in I]
        sm = difflib.SequenceMatcher(None, ik, jk, autojunk=False)
        mb = [m for m in sm.get_matching_blocks() if m.size >= 2]
        if sum(m.size for m in mb) < .5 * len(I):
            continue
        j0, j1 = jl[mb[0].b], jl[mb[-1].b + mb[-1].size - 1] + 1
        if any(j not in ins or j in torol_j for j in range(j0, j1)):
            continue
        csere[k] = _nagy(nw, ow, I[0], I[-1] + 1, j0, j1)
        torol_j |= set(range(j0, j1))
    ki = []
    for k, (op, I, J) in enumerate(L2):
        if k in csere:
            ki += csere[k]
        elif op == 'ins':
            J2 = [j for j in J if j not in torol_j]
            if J2: ki.append(('ins', [], J2))
        else:
            ki.append((op, I, J))
    return ki


def _sorillesztes(nw, hova, ow, ohova):
    """Bekezdésenkénti illesztés: minden nyers sorhoz a lapide.org legjobban egyező bekezdésének egy szakaszát
    rendeli (szókezdet-hármasok alapján, sorrendtől függetlenül), és csak azon belül illeszt szavanként.
    Így a lapide.org eltérő bekezdéssorrendje vagy áthelyezett részei nem okoznak hamis törlést/betoldást."""
    kul = lambda w: LO.norm(w)[:3]
    sorok = {}
    for i, k in enumerate(hova):
        sorok.setdefault(k, []).append(i)
    par = {}
    for j, p in enumerate(ohova):
        par.setdefault(p, []).append(j)
    ptri = {p: {tuple(kul(ow[j]) for j in J[x:x + 3]) for x in range(len(J) - 2)} for p, J in par.items()}
    span = {}
    for k, I in sorok.items():
        if len(I) < 4:
            continue
        tri = {tuple(kul(nw[i]) for i in I[x:x + 3]) for x in range(len(I) - 2)}
        if not tri:
            continue
        best = max(par, key=lambda p: len(tri & ptri[p]))
        if len(tri & ptri[best]) < .3 * len(tri):
            continue
        J = par[best]
        sm = difflib.SequenceMatcher(None, [kul(nw[i]) for i in I], [kul(ow[j]) for j in J], autojunk=False)
        mb = [m for m in sm.get_matching_blocks() if m.size >= 2]
        if not mb:
            continue
        span[k] = [best, J[mb[0].b], J[mb[-1].b + mb[-1].size - 1] + 1]
    # rövid nyers sorok (pl. „Menander:”) a két szomszéd közti hézagba
    for k in sorted(sorok):
        if k in span or len(sorok[k]) >= 4:
            continue
        a = max((x for x in span if x < k), default=None)
        b = min((x for x in span if x > k), default=None)
        if a is not None and b is not None and span[a][0] == span[b][0] and 0 < span[b][1] - span[a][2] <= 40:
            span[k] = [span[a][0], span[a][2], span[b][1]]
    # hézagok kitöltése (a nyersből kimaradt sorok a lapide.org-ból betoldásként jönnek)
    ks = sorted(span)
    for a, b in zip(ks, ks[1:]):
        if span[a][0] == span[b][0] and 0 < span[b][1] - span[a][2] <= 40:
            span[a][2] = span[b][1]
    for p, J in par.items():
        ki = sorted(k for k in span if span[k][0] == p)
        if not ki:
            continue
        foglalt = set()
        for k in span:
            if span[k][0] == p:
                foglalt |= set(range(span[k][1], span[k][2]))
        f, l = ki[0], ki[-1]
        if 0 < span[f][1] - J[0] <= 40 and not foglalt & set(range(J[0], span[f][1])):
            span[f][1] = J[0]
        if 0 < J[-1] + 1 - span[l][2] <= 40 and not foglalt & set(range(span[l][2], J[-1] + 1)):
            span[l][2] = J[-1] + 1
    lep = []
    for k in sorted(sorok):
        I = sorok[k]
        if k not in span:
            lep += [('del', [i], []) for i in I]
            continue
        _, j1, j2 = span[k]
        i1, i2 = I[0], I[-1] + 1
        sm = difflib.SequenceMatcher(None, [LO.norm(w) for w in nw[i1:i2]], [LO.norm(w) for w in ow[j1:j2]], autojunk=False)
        for op, a1, a2, b1, b2 in sm.get_opcodes():
            a1, a2, b1, b2 = a1 + i1, a2 + i1, b1 + j1, b2 + j1
            if op == 'equal':
                lep += [('eq', [i], [j]) for i, j in zip(range(a1, a2), range(b1, b2))]
            elif op == 'replace' and a2 - a1 <= 3 and b2 - b1 <= 3:
                lep.append(('rep', list(range(a1, a2)), list(range(b1, b2))))
            else:
                lep += _nagy(nw, ow, a1, a2, b1, b2)
    return lep


def _parosit(L2, nw, ow):
    """Szomszédos törlés + betoldás, ha a két szöveg hasonló (pl. kiskapitális lemma vagy vers): szavankénti párosítás."""
    ki, k = [], 0
    while k < len(L2):
        if k + 1 < len(L2) and {L2[k][0], L2[k + 1][0]} == {'del', 'ins'}:
            d = L2[k] if L2[k][0] == 'del' else L2[k + 1]
            i_ = L2[k + 1] if L2[k][0] == 'del' else L2[k]
            a = ''.join(LO.norm(nw[i]) for i in d[1]); b = ''.join(LO.norm(ow[j]) for j in i_[2])
            if a and b and difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() >= .6 and \
                    d[1] == list(range(d[1][0], d[1][-1] + 1)) and i_[2] == list(range(i_[2][0], i_[2][-1] + 1)):
                ki += _nagy(nw, ow, d[1][0], d[1][-1] + 1, i_[2][0], i_[2][-1] + 1)
                k += 2; continue
        ki.append(L2[k]); k += 1
    return ki


VULG = None


def _vulgata(konyv, fej, versek):
    global VULG
    if VULG is None:
        VULG = {}
        for s in open(os.path.join(GY, 'biblia', 'vulgata.tsv'), encoding='utf-8').read().splitlines()[1:]:
            k, f, v, sz = s.split('\t')
            if k in ('Lev', 'Szám', 'MTörv', 'Ter', 'Kiv'):
                VULG[(k, int(f), int(v))] = sz
    kk = {'Deut': 'MTörv', 'Num': 'Szám', 'Gen': 'Ter', 'Ex': 'Kiv'}.get(konyv, konyv)
    w = []
    for v in versek:
        w += [x for x in re.findall(r"[A-Za-zÆŒæœ]+", VULG.get((kk, fej, v), ''))]
    return w


def _nagybetus(s):
    w = [x for x in re.findall(r"[A-Za-zÆŒæœ]{2,}", s)]
    return w and sum(x.isupper() for x in w) >= .5 * len(w)


def _lemma_javit(szov, konyv, fej, vers):
    """Kiskapitális lemma (a lapide.org-ból hiányzik): a szavakat a Vulgata szövegéhez igazítjuk."""
    m = re.match(r'\s*((\d+|\S{1,3}?)(\s*[,.]?\s*(et\s+)?\d+)*\.)\s+', szov)
    elo, test = '', szov
    if m:
        szamok = [int(x) for x in re.findall(r'\d+', m.group(1))]
        if szamok and all(vers - 3 <= x <= vers + 3 for x in szamok):
            versek = list(range(min(szamok), max(szamok) + 1))
            elo = m.group(1)
        else:
            versek = [vers]; elo = f'{vers}.'
        test = szov[m.end():]
    else:
        versek = [vers - 1, vers, vers + 1]
    V = _vulgata(konyv, fej, versek)
    Vn = [norm(x) for x in V]
    ki, p, egy, ossz = [], 0, 0, 0
    bizonytalan = []
    test = re.sub(r'^(\d+\s+)?COMME\s*NTARIA\s+(IN\s+)?(\.\.|LEVITICUM\W*|NUMEROS\W*|DEUTERONOMIUM\W*)?\s*', '', test)
    for tok in test.split():
        m2 = re.match(r'^(\W*)([^\W\d_]+|[^\s]+?)(\W*)$', tok)
        a, w, z = (m2.group(1), m2.group(2), m2.group(3)) if m2 else ('', tok, '')
        nwn = norm(w)
        if len(nwn) < 2 or '(' in a or not re.fullmatch(r'[^\W\d_]+', w) or (w.islower() and len(w) > 3) or \
                nwn == 'etc':
            ki.append(tok); continue
        ossz += 1
        best, bj = 0, None
        for j in list(range(p, min(len(Vn), p + 4))) + list(range(len(Vn))):
            r = difflib.SequenceMatcher(None, nwn, Vn[j]).ratio()
            if r > best + (0 if j >= p and j < p + 4 else .15):
                best, bj = r, j
        if bj is not None and best >= .6:
            egy += 1
            if best < .75:
                bizonytalan.append(f'{w}→{V[bj].upper()}')
            vv = lambda s: s.replace('ae', 'e').replace('mt', 'nt').replace('md', 'nd')
            if re.fullmatch(r'[A-Z]+', w) and vv(Vn[bj]) == vv(nwn):
                ki.append(tok)          # Lapide helyesírása (JUBILEUM, DUNTAXAT)
            else:
                ki.append(a + V[bj].upper() + z)
            p = bj + 1
        else:
            ki.append(tok)
    return (elo + ' ' if elo else '') + ' '.join(ki).replace('|', ''), (egy / ossz if ossz >= 3 or (elo and ossz) else 0), bizonytalan


KONYVCIM = {'Lev': 'LEVITICUM', 'Num': 'NUMEROS', 'Deut': 'DEUTERONOMIUM'}
EGY = ['', 'PRIMUM', 'SECUNDUM', 'TERTIUM', 'QUARTUM', 'QUINTUM', 'SEXTUM', 'SEPTIMUM', 'OCTAVUM', 'NONUM']
SORSZAM = {**{k: EGY[k] for k in range(1, 10)}, 10: 'DECIMUM', 11: 'UNDECIMUM', 12: 'DUODECIMUM',
           **{k: 'DECIMUM ' + EGY[k - 10] for k in range(13, 20)},
           **{20 + k: ('VIGESIMUM ' + EGY[k]).strip() for k in range(10)},
           **{30 + k: ('TRIGESIMUM ' + EGY[k]).strip() for k in range(10)}}


SZOTAR = None


def _szotar():
    global SZOTAR
    if SZOTAR is None:
        SZOTAR = set()
        for f in (os.path.join(LD, 'v02', 'latin.tsv'), os.path.join(GY, 'biblia', 'vulgata.tsv'),
                  os.path.join(LO.FORRAS, 'szoveg.tsv')):
            if os.path.exists(f):
                for w in re.findall(r"[^\W\d_]+", open(f, encoding='utf-8').read()):
                    SZOTAR.add(norm(w))
    return SZOTAR


def _szavankent(I, nw, utan, T, n2t):
    """Csak a nyersben álló szakasz szavai: ha a nyers szó nincs a szótárban, de a Tesseract-olvasat igen, azt vesszük."""
    sz, ki, jo, ossz = _szotar(), [], 0, 0
    for i in I:
        w = nw[i]
        core = norm(w)
        if not core or not re.search(r'[^\W\d_]', w):
            ki.append(w + utan[i]); continue
        ossz += 1
        if core in sz:
            jo += 1; ki.append(w + utan[i]); continue
        t = T[n2t[i]][0] if i in n2t else ''
        if t and norm(t) in sz and _hasonlo(norm(t), core) >= .5:
            jo += 1; ki.append(t + utan[i]); continue
        ki.append(w + utan[i])
    return ' '.join(ki), (jo / ossz if ossz else 0)


def vazlat(konyv, fej, kotet='v02'):
    lapl, elt = lapok(konyv, fej, kotet)
    T = []
    for p in lapl:
        T += tess_szavak(kotet, p + elt)
    # a Tesseract sorvégi elválasztásait is összevonjuk
    T2, i = [], 0
    while i < len(T):
        t = T[i]
        if re.search(r'[a-zæœ]-$', t[0], re.I) and i + 1 < len(T):
            T2.append((t[0][:-1] + T[i + 1][0],) + t[1:]); i += 2
        else:
            T2.append(t); i += 1
    T = T2
    tn = [norm(t[0]) for t in T]
    org, okat, szak = [], [], 'komm'
    for pid, tt, s in LO.bekezdesek(os.path.join(LO.FORRAS, LO.FAJL[konyv].format(fej))):
        if tt == 'cim':
            szak = {'synopsis': 'syn', 'vulgate-text': 'vulg'}.get(pid, 'komm')
        else:
            org.append(s); okat.append(szak)
    # a könyv záró doxológiája (a lapide.org-on külön lap) az utolsó fejezethez
    elotag = LO.FAJL[konyv].split('_')[0] + '_'
    dox = [f for f in os.listdir(LO.FORRAS) if f.startswith(elotag) and 'doxologia' in f.lower()]
    if dox and not os.path.exists(os.path.join(LO.FORRAS, LO.FAJL[konyv].format(fej + 1))):
        for pid, tt, s in LO.bekezdesek(os.path.join(LO.FORRAS, dox[0])):
            if tt != 'cim':
                org.append(s); okat.append('dox')
    ow, ohova, outan = _szavak(org)
    NY = nyers_sorok(konyv, fej, kotet)
    sorok = [[r[0], r[1], r[2], r[3], []] for r in NY]
    nw, hova, utan = _szavak([r[4] for r in NY])
    n2t = _illeszt([norm(w) for w in nw], tn)
    o2t = _illeszt([norm(w) for w in ow], tn)
    ELO = _elozo_ngram(kotet)
    kerd, dont = [], []

    def kerdes(szoveg, tj, ok):
        kerd.append((len(kerd) + 1, szoveg, T[tj] if tj is not None and tj < len(T) else None, ok))
        return f'«K{len(kerd)}»'

    def tpos(idx):
        for i in idx:
            if i in n2t: return n2t[i]
        return None

    # szerkesztési lépések: ('eq'|'rep', [i], [j]), ('del', [i…], []), ('ins', [], [j…])
    lep = _sorillesztes(nw, hova, ow, ohova)
    # az egymást követő del/ins lépések összevonása
    L2 = []
    for x in lep:
        if L2 and x[0] in ('del', 'ins') and L2[-1][0] == x[0] and (x[0] == 'ins' or hova[L2[-1][1][-1]] == hova[x[1][0]]):
            L2[-1] = (x[0], L2[-1][1] + x[1], L2[-1][2] + x[2])
        else:
            L2.append(x)
    L2 = _parosit(L2, nw, ow)
    # a következő fejezet címe után álló sorok (cím, összefoglaló, Vulgata) a következő fejezethez tartoznak
    kov = None
    for k, s in enumerate(sorok):
        if s[0] == f'{konyv}.{fej + 1}.0' and re.search(r'\bCAPUT\b', NY[k][4]):
            kov = k; break
    if kov is not None:
        L2 = [x for x in L2 if not (x[1] and hova[x[1][0]] >= kov)]
    utolso = 0
    elozo_i = None
    for op, I, J in L2:
        if I: utolso = hova[I[0]]; elozo_i = I[-1]
        cel = sorok[utolso][4]
        h = sorok[utolso][0]
        if op == 'eq':
            cel.append(LO._igazit(nw[I[0]], ow[J[0]]) + outan[J[0]])
        elif op == 'rep':
            n, o = ' '.join(nw[i] for i in I), ' '.join(ow[j] for j in J)
            tj = tpos(I)
            t = ' '.join(T[tj + k][0] for k in range(max(len(I), len(J))) if tj + k < len(T)) if tj is not None else ''
            if not LO._ketes(n, o):
                cel.append(' '.join(LO._igazit(n, ow[j]) + outan[j] for j in J)); continue
            d = _dont(n, o, t)
            if d == 'org':
                cel.append(LO._igazit(n, o) + outan[J[-1]]); dont.append((h, n, o, t, 'lapide.org'))
            elif d == 'org!':
                cel.append(o + outan[J[-1]]); dont.append((h, n, o, t, 'lapide.org (szám: OCR-alak)'))
            elif d == 'nyers':
                cel.append(n + utan[I[-1]]); dont.append((h, n, o, t, 'nyers (Tesseract egyezik)'))
            else:
                cel.append(kerdes(f'{{{n}|{o}}} Tesseract: {t!r}', tj, 'ketes') + '{%s|%s}' % (n, o) + outan[J[-1]])
        elif op == 'del':
            szov = ' '.join(nw[i] + utan[i] for i in I)
            kat = [T[n2t[i]][6] for i in I if i in n2t]
            tal = len(kat) / len(I)
            z = [norm(nw[i]) for i in I]
            g = [tuple(z[k:k + 4]) for k in range(len(z) - 3)]
            if g and sum(x in ELO for x in g) >= .6 * len(g):
                dont.append((h, szov, '', '', 'kiesik: az előző fejezetben már megvan')); continue
            if kat and kat.count('margo') + kat.count('fej') >= .6 * len(kat):
                dont.append((h, szov, '', '', 'kiesik: margó/élőfej')); continue
            if re.fullmatch(r'\(\d\)[.,;:]?', szov.strip()):
                cel.append(szov); dont.append((h, szov, '', '', 'lábjegyzetjel marad')); continue
            m = re.fullmatch(r'(\d+)\.', szov.strip())
            if m and sorok[utolso][2] == 'lemma' and not [x for x in cel if not x.startswith('«')]:
                v = h.split('.')[2]
                cel.append(v + '.'); dont.append((h, szov, '', '', f'versszám a helyből: {v}.')); continue
            if re.fullmatch(r'[\d\W]*', szov) and not re.fullmatch(r'\(\d\)', szov.strip()) or \
               re.fullmatch(r'(\S+\s+){0,3}cap\.\s*[XVIL]+\.?', szov.strip(), re.I) or \
               (FEJ.match(szov) and len(I) <= 4 and tal < .5):
                dont.append((h, szov, '', '', 'kiesik: lapszám/élőfej')); continue
            if not [x for x in cel if not x.startswith('«')] or re.match(r'\s*\d+[\d ,.et]*\.\s+[A-Z]', szov):
                fo, sep, mar = szov.partition('—')
                v = int(h.split('.')[2])
                jav, ar, biz = _lemma_javit(fo.strip(), konyv, fej, v) if _nagybetus(fo) and len(fo) < 400 else ('', 0, [])
                if ar >= .6:
                    if biz:   # bizonytalan szócsere: kérdés, a javított alak a lapide.org helyén
                        cel.append(kerdes(f'lemma (Vulgata): {", ".join(biz)}', tpos(I), 'ketes') +
                                   '{%s|%s}' % (fo.strip(), jav) + (' —' if sep else ''))
                    else:
                        cel.append(jav + (' —' if sep else ''))
                    dont.append((h, fo.strip(), '', '', f'lemma a Vulgatához igazítva: {jav}'))
                    if sep and sorok[utolso][2] != 'jegyzet':
                        sorok[utolso][2] = 'lemma'
                    if not mar.strip():
                        continue
                    szov = mar.strip()
            szov, arany = _szavankent([i for i in I], nw, utan, T, n2t) if szov == ' '.join(nw[i] + utan[i] for i in I) \
                else (szov, 0)
            tipus = 'jegyzet' if re.match(r'\(\d\)', szov) or (kat and kat.count('kicsi') >= .5 * len(kat)) else \
                ('nyomtatás' if tal >= .6 else 'bizonytalan')
            cel.append(kerdes(f'csak a nyersben ({tipus}): {szov[:150]}', tpos(I), tipus) + '⟦' + szov + '⟧')
        else:
            szov = ' '.join(ow[j] + outan[j] for j in J)
            p = tpos([elozo_i]) if elozo_i is not None else None
            talalt = 0
            if p is not None:
                q = p + 1
                for j in J:
                    for x in range(q, min(len(T), q + 6)):
                        if _hasonlo(T[x][0], ow[j]) >= .75:
                            talalt += 1; q = x + 1; break
            if talalt >= .7 * len(J):
                cel.append(szov); dont.append((h, '', szov, '', 'betoldva: lapide.org + Tesseract'))
            else:
                tj = next((o2t[j] for j in J if j in o2t), None)
                cel.append(kerdes(f'csak a lapide.org-ban: {szov[:150]}', tj, 'org') + '⟪' + szov + '⟫')
    # a fejezet eleje: a lapide.org összefoglalójából és a fejezetszámból új .0 egység; a Vulgata-szöveg és az előtte
    # álló (előző fejezetbeli) sorok kiesnek
    dom = {}
    for op, I, J in lep:
        if op in ('eq', 'rep') and I and J:
            dom.setdefault(hova[I[0]], []).append(okat[ohova[J[0]]])
    elso = next((k for k in range(len(sorok)) if dom.get(k) and dom[k].count('komm') > .5 * len(dom[k])
                 and sorok[k][0] != f'{konyv}.{fej}.0'), 0)
    doxk = next((k for k in range(len(sorok)) if dom.get(k) and dom[k].count('dox') > .5 * len(dom[k])), None)
    if doxk is not None:
        for k in range(doxk, len(sorok)):
            sorok[k][0] = f'{konyv}.dox.0'
    def kommk(k):
        return dom.get(k) and dom[k].count('komm') + dom[k].count('dox') > .5 * len(dom[k])
    tor = [k for k in range(len(sorok)) if k < elso or (sorok[k][0] == f'{konyv}.{fej}.0' and not kommk(k)) or
           (dom.get(k) and not kommk(k)) or
           (sorok[k][0].startswith(f'{konyv}.{fej + 1}.') and not kommk(k)) or not ''.join(sorok[k][4]).strip()]
    for k in range(len(sorok)):   # a .0 egységbe tagolt magyarázat (pl. az 1. vers lemmája) a következő egységhez
        if sorok[k][0] == f'{konyv}.{fej}.0' and k not in tor:
            sorok[k][0] = next((s[0] for s in sorok[k + 1:] if s[0] != f'{konyv}.{fej}.0'), f'{konyv}.{fej}.1')
    for k in tor:
        dont.append((sorok[k][0], ' '.join(sorok[k][4])[:200], '', '', 'kiesik: fejezetcím/összefoglaló/Vulgata-szöveg'))
    lap0 = sorok[elso][3] if sorok else ''
    syn = ' '.join(org[k] for k in range(len(org)) if okat[k] == 'syn')
    marad = [s for k, s in enumerate(sorok) if k not in set(tor)]
    bev = [s for s in marad if s[0] == f'{konyv}.0.0']
    if bev:
        bev.insert(0, [f'{konyv}.0.0', 0, 'cim', bev[0][3], [f'COMMENTARIA IN {KONYVCIM.get(konyv, konyv.upper())}. ARGUMENTUM.']])
    sorok = bev + [[f'{konyv}.{fej}.0', 1, 'cim', lap0, [f'CAPUT {SORSZAM[fej]}.']],
                   [f'{konyv}.{fej}.0', 2, 'cim', lap0, [f'SYNOPSIS CAPITIS. {syn}']]] + \
        [s for s in marad if s[0] != f'{konyv}.0.0']
    # versszám a lemma elejéről (a nyers tagolás néha rossz egységbe teszi)
    akt = None
    for s in sorok:
        if s[0].endswith('.dox.0') or s[0].endswith('.0.0') or s[0] == f'{konyv}.{fej}.0' and s[2] == 'cim':
            continue
        x = ' '.join(s[4])
        x2 = re.sub(r'«K\d+»\{([^|{}]*)\|([^{}]*)\}', lambda m: m.group(2) if re.match(r'\d', m.group(2)) else m.group(1), x)
        x2 = re.sub(r'«K\d+»|[⟦⟪⟧⟫]', '', x2)
        m = re.match(r'\s*(\d+)(?:\s*[,.]?\s*(?:et\s+)?\d+)*\.\s+(\S+\s+){0,2}[A-ZÆŒ]{3,}', x2)
        v0 = int(s[0].split('.')[2])
        if m and 1 <= int(m.group(1)) <= 60 and (akt is None or akt <= int(m.group(1)) <= akt + 15):
            akt = int(m.group(1)); s[2] = 'lemma' if s[2] != 'jegyzet' else s[2]
        elif akt is None:
            akt = v0
        s[0] = f'{konyv}.{fej}.{akt}'
    # csak a megmaradt sorokban lévő kérdések, újraszámozva
    szoveg = '\n'.join(' '.join(s[4]) for s in sorok)
    marad = [k for k in kerd if f'«K{k[0]}»' in szoveg]
    uj = {k[0]: i + 1 for i, k in enumerate(marad)}
    for s in sorok:
        s[4] = [re.sub(r'«K(\d+)»', lambda m: f'«K{uj[int(m.group(1))]}»', x) for x in s[4]]
    kerd = [(uj[k[0]],) + tuple(k[1:]) for k in marad]
    D = os.path.join(LD, 'munka', f'{kotet}_harom'); os.makedirs(D, exist_ok=True)
    alap = os.path.join(D, f'{konyv}_{fej:02d}')
    with open(alap + '.tsv', 'w', encoding='utf-8') as o:
        o.write('hely\tbek\ttipus\tlap\tlatin\n')
        for h, b, t, lap, s in sorok:
            o.write(f'{h}\t{b}\t{t}\t{lap}\t{" ".join(s)}\n')
    with open(alap + '_dontes.tsv', 'w', encoding='utf-8') as o:
        o.write('hely\tnyers\tlapide_org\ttesseract\tdontes\n')
        for x in dont:
            o.write('\t'.join(x) + '\n')
    with open(alap + '_kerdes.txt', 'w', encoding='utf-8') as o:
        for k, s, t, ok in kerd:
            o.write(f'K{k}\t{"lev " + str(t[1]) if t else "?"}\t{s}\n')
    with open(alap + '_kerdes.json', 'w', encoding='utf-8') as o:
        json.dump([{'k': k, 'leiras': s, 'fajta': ok,
                    'tess': (t[0] if t else ''), 'doboz': ({'n': t[1], 'x': t[2], 'y': t[3], 'w': t[4], 'h': t[5]} if t else None)}
                   for k, s, t, ok in kerd], o, ensure_ascii=False)
    if os.environ.get('LAPIDE_KIVAGAS', '1') != '0':
        kivagas(kotet, kerd, alap)
    print(f'{konyv} {fej}: {len(sorok)} bekezdés, {len(dont)} automatikus döntés, {len(kerd)} kérdés → {alap}.tsv',
          file=sys.stderr)


def kivagas(kotet, kerd, alap):
    from PIL import Image, ImageDraw
    for f in os.listdir(os.path.dirname(alap)):
        if f.startswith(os.path.basename(alap) + '_kerdes_') and f.endswith('.png'):
            os.remove(os.path.join(os.path.dirname(alap), f))
    lapok = [x for x in kerd if x[2]]
    for b in range(0, len(lapok), 8):
        kepek = []
        for k, s, t, ok in lapok[b:b + 8]:
            _, n, x, y, w, h, _ = t
            im = Image.open(kep(kotet, n))
            W = im.size[0]
            cx0 = 0 if x < W // 2 else W // 2 - 20
            c = im.crop((cx0, max(0, y - 2 * h - 10), cx0 + W // 2 + 20, y + 3 * h + 10)).convert('RGB')
            d = ImageDraw.Draw(c)
            d.rectangle((x - cx0 - 4, 2 * h + 6, x - cx0 + w + 4, 3 * h + 14), outline=(220, 0, 0), width=3)
            d.rectangle((0, 0, 110, 34), fill=(255, 255, 255)); d.text((6, 8), f'K{k}', fill=(220, 0, 0))
            kepek.append(c.resize((c.size[0] * 2 // 3, c.size[1] * 2 // 3)))
        H = sum(i.size[1] + 6 for i in kepek)
        o = Image.new('RGB', (max(i.size[0] for i in kepek), H), 'white')
        yy = 0
        for i in kepek:
            o.paste(i, (0, yy)); yy += i.size[1] + 6
        o.save(f'{alap}_kerdes_{b // 8 + 1:02d}.png')


def valasz(konyv, fej, kotet='v02'):
    """A kérdésekre adott válaszok (<alap>_valasz.tsv: K<n> TAB n|o|=|-|szöveg) → <alap>_tiszta.tsv.
    n = nyers, o = lapide.org, = = a jelölt szöveg marad (⟦⟧/⟪⟫), - = törlés, egyéb = a beírt szöveg."""
    alap = os.path.join(LD, 'munka', f'{kotet}_harom', f'{konyv}_{fej:02d}')
    V = {}
    f = alap + '_valasz.tsv'
    if os.path.exists(f):
        for l in open(f, encoding='utf-8'):
            if l.strip() and not l.startswith('#'):
                k, v = (l.rstrip('\n').split('\t', 1) + [''])[:2]
                V[k.strip().lstrip('K')] = v
    hiany = []

    def csere(m):
        k, bal, ket, kozep, jobb = m.group(1), m.group(2), m.group(3), m.group(4), m.group(5)
        if ket is not None:
            n, o = ket.split('|', 1)
        else:
            n = o = kozep
        v = V.get(k)
        if v is None:
            hiany.append(k); return m.group(0)
        return {'n': n, 'o': o, '=': kozep if kozep is not None else o, '-': ''}.get(v, v)
    minta = re.compile(r'«K(\d+)»(?:(\{)([^{}]*)\}|⟦([^⟧]*)⟧|⟪([^⟫]*)⟫)')

    def csere2(m):
        k = m.group(1)
        if m.group(2):
            return csere(type('M', (), {'group': lambda s, i: (m.group(0), k, '{', m.group(3), None, None)[i]})())
        kozep = m.group(4) if m.group(4) is not None else m.group(5)
        return csere(type('M', (), {'group': lambda s, i: (m.group(0), k, None, None, kozep, None)[i]})())
    ki = []
    for l in open(alap + '.tsv', encoding='utf-8'):
        r = l.rstrip('\n').split('\t')
        if len(r) == 5 and r[0] != 'hely':
            r[4] = re.sub(r'\s+', ' ', minta.sub(csere2, r[4])).strip()
            r[4] = re.sub(r'\s+([,.;:])', r'\1', r[4])
        ki.append('\t'.join(r))
    open(alap + '_tiszta.tsv', 'w', encoding='utf-8').write('\n'.join(ki) + '\n')
    if hiany:
        print('megválaszolatlan:', ' '.join('K' + x for x in hiany), file=sys.stderr)
    print(f'→ {alap}_tiszta.tsv', file=sys.stderr)


LIG_KIVETEL = re.compile(r'^(israel|laert|aer$|aere|aeri|poet|poem|michael|raphael|ismael|nathanael|misael|aloe|noe$|joel|'
                         r'coeperunt?$)', re.I)


def ligatura(s):
    """ae/oe → æ/œ a latin szavakban (a Vivès-kiadás következetesen ligatúrát szed), a hiátusos szavak kivételével."""
    def w(m):
        x = m.group(0)
        if LIG_KIVETEL.match(x) or not re.search(r'ae|oe', x, re.I):
            return x
        return re.sub(r'(ae|oe|Ae|Oe|AE|OE)', lambda d: {'ae': 'æ', 'oe': 'œ', 'Ae': 'Æ', 'Oe': 'Œ',
                                                                       'AE': 'Æ', 'OE': 'Œ'}[d.group(1)], x)
    return re.sub(r'[A-Za-z]+', w, s)


def javitasok_ir(konyv, fej, kotet, sorok, alap):
    """Az automatikus szám- és nyers-döntések a javitasok.tsv-be; a hely a végleges egység (a szöveg alapján)."""
    jf = os.path.join(LD, kotet, 'javitasok.tsv')
    vers = lambda h: int(h.split('.')[2])
    with open(jf, 'a', encoding='utf-8') as o:
        for l in open(alap + '_dontes.tsv', encoding='utf-8').read().split('\n')[1:]:
            r = l.split('\t')
            if len(r) == 5 and r[1] and r[2] and re.match(r'lapide.org \(szám|nyers', r[4]):
                jav = ligatura(r[2])
                jo = [s for s in sorok if jav.rstrip(',.;:') in s[4]]
                if not jo:
                    continue
                s = min(jo, key=lambda s: (s[0] != r[0], abs(vers(s[0]) - vers(r[0]))))
                o.write(f'{s[0]}\t{s[1]}\t{r[1]}\t{jav}\thárom forrás (nyers OCR, lapide.org, Tesseract): {r[4]}\n')


def rogzit(konyv, fej, kotet='v02'):
    """<alap>_tiszta.tsv (kézi szerkezeti javítás után) → hozzáfűzés a <kotet>/latin.tsv-hez; a javítási naplóba az
    automatikus szám-, kétes- és törlési döntések és a válaszok. Üres sorok kimaradnak, a bek újraszámozódik."""
    alap = os.path.join(LD, 'munka', f'{kotet}_harom', f'{konyv}_{fej:02d}')
    lf = os.path.join(LD, kotet, 'latin.tsv')
    meglevo = {l.split('\t', 1)[0] for l in open(lf, encoding='utf-8')}
    sorok, szam = [], {}
    R = [l.rstrip('\n').split('\t') for l in open(alap + '_tiszta.tsv', encoding='utf-8')]
    R = [r for r in R if len(r) == 5 and r[0] != 'hely' and r[4].strip()]
    # lábjegyzet („(1) Hebr. …”) a jelét tartalmazó sor után, annak egységébe
    k = 0
    kesz = set()
    while k < len(R):
        m = re.match(r'\((\d)\)\s+[^\W\d]', R[k][4])
        if m and id(R[k]) not in kesz:
            kesz.add(id(R[k]))
            jel = f'({m.group(1)})'
            j = next((j for j in range(k - 1, max(-1, k - 30), -1) if jel in R[j][4] and not R[j][4].startswith(jel)), None)
            r = R.pop(k)
            r[2] = 'jegyzet'
            if j is not None:
                r[0] = R[j][0]
                R.insert(j + 1, r)
                k = j + 2
                # a lábjegyzet miatt kettévágott bekezdés összeillesztése
                continue
            R.insert(k, r)
        k += 1
    for r in R:
        assert r[0] not in meglevo, f'{r[0]} már megvan'
        assert not re.search(r'«K\d+»|[⟦⟪]|\{[^}]*\|[^}]*\}|[\[\]]', r[4]), (r[0], r[4][:80])
        assert r[2] in ('cim', 'lemma', 'szoveg', 'jegyzet'), r[:3]
        r[4] = ligatura(r[4]).strip()
        r[4] = re.sub(r'[,.]?\s*\((\d)\)\s*([,.;:])', r' (\1)\2', r[4])   # „statuam, (1),” → „statuam (1),”
        # lap- vagy hasábhatáron kettévágott bekezdés összevonása
        if sorok and sorok[-1][0] == r[0] and (r[2] == 'szoveg' or r[2] == 'lemma' and sorok[-1][2] == 'lemma') \
                and sorok[-1][2] != 'jegyzet' and \
                (not re.search(r'[.!?»):;]$', sorok[-1][4]) or re.match(r'[a-zæœ]', r[4])):
            p = sorok[-1]
            sorok[-1] = (p[0], p[1], p[2], p[3], p[4] + ' ' + r[4])
            continue
        if r[2] == 'szoveg' and len(sorok) >= 2 and sorok[-1][2] == 'jegyzet' and sorok[-2][0] == r[0] == sorok[-1][0] \
                and sorok[-2][2] != 'jegyzet' and not re.search(r'[.!?»):;]$', sorok[-2][4]):
            p, jg = sorok[-2], sorok[-1]
            sorok[-2] = (p[0], p[1], p[2], p[3], p[4] + ' ' + r[4])
            continue
        szam[r[0]] = szam.get(r[0], 0) + 1
        sorok.append((r[0], szam[r[0]], r[2], r[3], r[4]))
    if '--proba' in sys.argv:
        for s in sorok:
            print('\t'.join(map(str, s)))
        return
    with open(lf, 'a', encoding='utf-8') as o:
        for s in sorok:
            o.write('\t'.join(map(str, s)) + '\n')
    javitasok_ir(konyv, fej, kotet, sorok, alap)
    print(f'{len(sorok)} sor → {lf}', file=sys.stderr)


if __name__ == '__main__':
    a = sys.argv[1:]
    kotet = a[a.index('--kotet') + 1] if '--kotet' in a else 'v02'
    if a and a[0] == 'ocr':
        P = int(a[a.index('-P') + 1]) if '-P' in a else 4
        konyv, f1, f2 = a[1], int(a[2]), int(a[3])
        lev = set()
        for f in range(f1, f2 + 1):
            L, elt = lapok(konyv, f, kotet)
            lev |= {p + elt for p in L}
        with ThreadPoolExecutor(P) as ex:
            list(ex.map(lambda n: ocr_level(kotet, n), sorted(lev)))
        print(f'{len(lev)} levél kész', file=sys.stderr)
    elif a and a[0] == 'vazlat':
        vazlat(a[1], int(a[2]), kotet)
    elif a and a[0] == 'valasz':
        valasz(a[1], int(a[2]), kotet)
    elif a and a[0] == 'rogzit':
        rogzit(a[1], int(a[2]), kotet)
    else:
        print(__doc__)
