#!/usr/bin/env python3
"""Lapide – a latin szöveg gépi előkészítése (A) és az ellenőrző lap adatai (B).

A GitHub Actions munkafolyamatai futtatják a nyilvános indfam/patcatena-web tárolóban (lásd web/deploy/lapide_*.yml),
de helyben is futtatható. A háromutas összevetést (nyers OCR + lapide.org + saját Tesseract) a lapide_harom.py végzi;
ez a szkript csak összefogja, és az eredményt az ellenőrző lapnak szóló JSON-ba írja.

  elokeszit <Könyv> <fejezetek> [--kotet v02] [-P 4]
      Pl. „elokeszit Num 2-5” vagy „elokeszit Deut 1,3,7”. Letölti a lapide.org megfelelő lapjait és a lapképeket,
      Tesseracttal elolvassa őket, elkészíti a vázlatot, és kiírja:
        ellenorzes/<kötet>/<Könyv>_<NN>.json   – sorok jelölésekkel + kérdések (a lapkép-kivágás koordinátáival)
        ellenorzes/<kötet>/vazlat/<Könyv>_<NN>.tsv – a vázlat (a válaszok feldolgozásához)
        ellenorzes/index.json                   – az előkészített fejezetek listája
  valasz <válaszfájl> [--kotet v02]
      A lapon mentett „<Könyv>_<NN>_valasz*.tsv” alapján elkészíti az ellenorzes/<kötet>/tiszta/<Könyv>_<NN>_tiszta.tsv-t
      (a szerkezeti javítás és a rögzítés – rogzit – ezután kézzel/Claude-dal történik).
  atvesz <patcatena-web klón> <Könyv> <fejezetek> [--kotet v02]
      A GitHubon készült vázlat, döntések és tiszta szöveg átmásolása a helyi munka/<kötet>_harom/ mappába.
"""
import datetime, glob, json, os, re, shutil, sys, time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lapide_harom as H
import lapide_org as LO

GY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ELL = os.path.join(GY, 'ellenorzes')
JEL = re.compile(r'«K(\d+)»(?:\{([^{}|]*)\|([^{}]*)\}|⟦([^⟧]*)⟧|⟪([^⟫]*)⟫)')
ELOTAG = {'Lev': '03', 'Num': '04', 'Deut': '05'}


def fejezetek(s):
    ki = []
    for d in s.replace(' ', '').split(','):
        if '-' in d:
            a, b = d.split('-'); ki += list(range(int(a), int(b) + 1))
        elif d:
            ki.append(int(d))
    return ki


def kepmeret(kotet, n):
    from PIL import Image
    with Image.open(H.kep(kotet, n)) as im:
        return im.size


def export(konyv, fej, kotet):
    alap = os.path.join(H.LD, 'munka', f'{kotet}_harom', f'{konyv}_{fej:02d}')
    sorok = []
    for l in open(alap + '.tsv', encoding='utf-8').read().split('\n')[1:]:
        r = l.split('\t')
        if len(r) == 5:
            sorok.append({'hely': r[0], 'bek': r[1], 'tipus': r[2], 'lap': r[3], 'latin': r[4]})
    kerd = {q['k']: q for q in json.load(open(alap + '_kerdes.json', encoding='utf-8'))}
    kerdesek, meret = [], {}
    for i, s in enumerate(sorok):
        for m in JEL.finditer(s['latin']):
            k = int(m.group(1)); q = kerd.get(k, {})
            if m.group(2) is not None:
                jel, ny, org = 'ketes', m.group(2), m.group(3)
            elif m.group(4) is not None:
                jel, ny, org = 'nyers', m.group(4), ''
            else:
                jel, ny, org = 'org', '', m.group(5)
            d = q.get('doboz')
            if d and d['n'] not in meret:
                meret[d['n']] = kepmeret(kotet, d['n'])
            kerdesek.append({'k': k, 'sor': i, 'jel': jel, 'nyers': ny, 'org': org, 'tess': q.get('tess', ''),
                             'fajta': q.get('fajta', ''), 'leiras': q.get('leiras', ''), 'doboz': d})
    a, elt, z = H.KOTET[kotet][:3]
    adat = {'kotet': kotet, 'konyv': konyv, 'fejezet': fej, 'ia': a, 'eltolas': elt,
            'kepurl': H.URL.replace('scale=1', 'scale=2').replace('{a}', a).replace('{z}', z).replace('{n:04d}', '{n4}'),
            'kepmeret': {str(n): list(v) for n, v in meret.items()},
            'keszult': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M UTC'),
            'sorok': sorok, 'kerdesek': sorted(kerdesek, key=lambda q: q['k'])}
    d = os.path.join(ELL, kotet); os.makedirs(os.path.join(d, 'vazlat'), exist_ok=True)
    json.dump(adat, open(os.path.join(d, f'{konyv}_{fej:02d}.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    shutil.copy(alap + '.tsv', os.path.join(d, 'vazlat', f'{konyv}_{fej:02d}.tsv'))
    shutil.copy(alap + '_dontes.tsv', os.path.join(d, 'vazlat', f'{konyv}_{fej:02d}_dontes.tsv'))
    return len(kerdesek)


def index():
    ki = []
    for f in sorted(glob.glob(os.path.join(ELL, 'v[0-9][0-9]', '*.json'))):
        a = json.load(open(f, encoding='utf-8'))
        kotet, nev = os.path.basename(os.path.dirname(f)), os.path.basename(f)[:-5]
        valaszok = sorted(os.path.basename(v) for v in glob.glob(os.path.join(ELL, kotet, 'valasz', nev + '_valasz*.tsv')))
        ki.append({'kotet': kotet, 'konyv': a['konyv'], 'fejezet': a['fejezet'], 'fajl': f'{kotet}/{nev}.json',
                   'kerdesek': len(a['kerdesek']), 'keszult': a['keszult'], 'valaszok': valaszok,
                   'tiszta': os.path.exists(os.path.join(ELL, kotet, 'tiszta', nev + '_tiszta.tsv'))})
    sorrend = {'Gen': 0, 'Ex': 1, 'Lev': 2, 'Num': 3, 'Deut': 4}
    ki.sort(key=lambda x: (x['kotet'], sorrend.get(x['konyv'], 9), x['fejezet']))
    os.makedirs(ELL, exist_ok=True)
    json.dump(ki, open(os.path.join(ELL, 'index.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)


def elokeszit(konyv, fejek, kotet='v02', P=4):
    os.environ.setdefault('OMP_THREAD_LIMIT', '1')   # a párhuzamos Tesseract-futások ne versengjenek a magokért
    LO.letolt([ELOTAG[konyv]])
    LO.kinyer()
    print('lapide.org kész', file=sys.stderr, flush=True)
    lev = set()
    for f in fejek:
        L, elt = H.lapok(konyv, f, kotet)
        lev |= {p + elt for p in L}
    t0 = time.time()
    def egy(n):
        H.kep(kotet, n)
        t1 = time.time(); H.ocr_level(kotet, n)
        print(f'  levél {n}: OCR {time.time() - t1:.0f} mp (eddig {time.time() - t0:.0f} mp)', file=sys.stderr, flush=True)
    print(f'{len(lev)} levél: {sorted(lev)}', file=sys.stderr, flush=True)
    with ThreadPoolExecutor(P) as ex:
        list(ex.map(egy, sorted(lev)))
    for f in fejek:
        H.vazlat(konyv, f, kotet)
        print(f'{konyv} {f}: {export(konyv, f, kotet)} kérdés az ellenőrző lapra', file=sys.stderr)
    index()


def valasz(fajl, kotet='v02'):
    m = re.match(r'(\w+)_(\d+)_valasz', os.path.basename(fajl))
    konyv, fej = m.group(1), int(m.group(2))
    alap = os.path.join(H.LD, 'munka', f'{kotet}_harom', f'{konyv}_{fej:02d}')
    os.makedirs(os.path.dirname(alap), exist_ok=True)
    shutil.copy(os.path.join(ELL, kotet, 'vazlat', f'{konyv}_{fej:02d}.tsv'), alap + '.tsv')
    shutil.copy(fajl, alap + '_valasz.tsv')
    H.valasz(konyv, fej, kotet)
    d = os.path.join(ELL, kotet, 'tiszta'); os.makedirs(d, exist_ok=True)
    shutil.copy(alap + '_tiszta.tsv', os.path.join(d, f'{konyv}_{fej:02d}_tiszta.tsv'))
    index()


def atvesz(klon, konyv, fej, kotet='v02'):
    """A GitHubon elkészült vázlat, döntések és tiszta szöveg átvétele a helyi munkamappába (utána: lapide_harom.py
    rogzit <Könyv> <fejezet>)."""
    n = f'{konyv}_{fej:02d}'
    alap = os.path.join(H.LD, 'munka', f'{kotet}_harom', n)
    os.makedirs(os.path.dirname(alap), exist_ok=True)
    e = os.path.join(klon, 'ellenorzes', kotet)
    shutil.copy(os.path.join(e, 'vazlat', n + '.tsv'), alap + '.tsv')
    shutil.copy(os.path.join(e, 'vazlat', n + '_dontes.tsv'), alap + '_dontes.tsv')
    t = os.path.join(e, 'tiszta', n + '_tiszta.tsv')
    if os.path.exists(t):
        shutil.copy(t, alap + '_tiszta.tsv')
        print(f'átvéve: {n} (tiszta szöveggel) → {alap}_tiszta.tsv', file=sys.stderr)
    else:
        print(f'átvéve: {n} – még nincs tiszta szöveg (válaszok?)', file=sys.stderr)


if __name__ == '__main__':
    a = sys.argv[1:]
    kotet = a[a.index('--kotet') + 1] if '--kotet' in a else 'v02'
    P = int(a[a.index('-P') + 1]) if '-P' in a else 4
    if len(a) >= 3 and a[0] == 'elokeszit':
        elokeszit(a[1], fejezetek(a[2]), kotet, P)
    elif len(a) >= 2 and a[0] == 'valasz':
        for f in a[1:]:
            if f.endswith('.tsv'):
                valasz(f, kotet)
    elif len(a) >= 4 and a[0] == 'atvesz':
        for f in fejezetek(a[3]):
            atvesz(a[1], a[2], f, kotet)
    elif a and a[0] == 'index':
        index()
    else:
        print(__doc__)
