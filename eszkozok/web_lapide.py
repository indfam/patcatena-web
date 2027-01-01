#!/usr/bin/env python3
"""Lapide-kereső: Cornelius a Lapide, Commentaria in Scripturam Sacram – javított latin szöveg és magyar (gépi) fordítás.

Bemenet: szovegek/lapide/v<NN>/latin.tsv (hely, bek, tipus, lap, latin) és v<NN>/forditas/*.tsv (hely, bek, magyar);
csak a lefordított egységek kerülnek át. A latin közkincs (Vivès 1866–), ezért nyilvános.
Kimenet: <ki>/index.html, la.js, style.css, data/szerkezet.json, data/<Könyv>_<fejezet>.json és <ki>_pagefind/0/
(egységenként egy lap a Pagefind-indexhez).
Használat: python3 eszkozok/web_lapide.py _site/lapide ; bash eszkozok/web_pagefind.sh _site/lapide
A letölthető PDF/EPUB csak a teljes fordítás elkészülte után kerül a felületre (a felhasználó kérése, 2026. dec. 19).
"""
import csv, glob, html, json, os, re, shutil, sys, time

GY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
L = os.path.join(GY, 'szovegek', 'lapide')
# kötet → archive.org-azonosító és a nyomtatott lapszám → lapsorszám eltolás (a lapkép-linkhez)
KOTETEK = {'v01': ('commentariainscr01lapi', None), 'v02': ('commentariainscr02lapi_0', 32),
           'v03': ('commentariainscr03lapi_0', 10),
           'v04': ('commentariainscr04lapi', 8), 'v15': ('commentariainscr15lapi', 16),
           'v16': ('commentariainscr16lapi', None), 'v21': ('commentariainscr21lapi', 50)}
KONYVEK = [  # kód, magyar név, latin név, kötet
    ('Elo1', 'Az I. kötet bevezető anyaga', 'Prolegomena', 'v01'),
    ('Gen', 'Teremtés könyve', 'Genesis', 'v01'), ('Ex', 'Kivonulás könyve', 'Exodus', 'v01'),
    ('Lev', 'Leviták könyve', 'Leviticus', 'v02'), ('Num', 'Számok könyve', 'Numeri', 'v02'),
    ('Deut', 'Második törvénykönyv', 'Deuteronomium', 'v02'),
    ('Jos', 'Józsue könyve', 'Josue', 'v03'), ('Jdc', 'Bírák könyve', 'Judicum', 'v03'), ('Ruth', 'Rut könyve', 'Ruth', 'v03'),
    ('1Reg', 'Sámuel első könyve (1 Királyok)', 'I Regum', 'v03'), ('2Reg', 'Sámuel második könyve (2 Királyok)', 'II Regum', 'v03'),
    ('3Reg', 'Királyok első könyve (3 Királyok)', 'III Regum', 'v03'),
    ('Elo4', 'A IV. kötet bevezető anyaga', 'Prooemium in secundum Historialium tomum', 'v04'),
    ('4Reg', 'Királyok második könyve (4 Királyok)', 'IV Regum', 'v04'),
    ('1Par', 'Krónikák első könyve (1 Paralipomenon)', 'I Paralipomenon', 'v04'),
    ('2Par', 'Krónikák második könyve (2 Paralipomenon)', 'II Paralipomenon', 'v04'),
    ('Esdr', 'Ezdrás könyve', 'Esdras', 'v04'), ('Neh', 'Nehemiás könyve', 'Nehemias', 'v04'),
    ('Tob', 'Tóbiás könyve', 'Tobias', 'v04'), ('Jdt', 'Judit könyve', 'Judith', 'v04'),
    ('Esth', 'Eszter könyve', 'Esther', 'v04'),
    ('1Mac', 'Makkabeusok első könyve', 'I Machabaeorum', 'v04'), ('2Mac', 'Makkabeusok második könyve', 'II Machabaeorum', 'v04'),
    ('Elo15', 'Az evangéliumok bevezető anyaga', 'Prooemium in Evangelia', 'v15'),
    ('Mt', 'Máté evangéliuma', 'Matthaeus', 'v15'), ('Mc', 'Márk evangéliuma', 'Marcus', 'v15'),
    ('Lc', 'Lukács evangéliuma', 'Lucas', 'v16'), ('Jn', 'János evangéliuma', 'Joannes', 'v16'),
    ('Elo21', 'A Jelenések könyvének bevezető anyaga', 'Prologus et Quaestiones prooemiales in Apocalypsin', 'v21'),
    ('Apoc', 'Jelenések könyve', 'Apocalypsis', 'v21')]
SZIT = {'Elo1': 'I. kötet', 'Gen': 'Ter', 'Ex': 'Kiv', 'Lev': 'Lev', 'Num': 'Szám', 'Deut': 'MTörv', 'Jos': 'Józs', 'Jdc': 'Bír', 'Ruth': 'Rut',
        '1Reg': '1Sám', '2Reg': '2Sám', '3Reg': '1Kir', 'Elo4': 'IV. kötet', '4Reg': '2Kir', '1Par': '1Krón', '2Par': '2Krón', 'Esdr': 'Ezd', 'Neh': 'Neh',
        'Tob': 'Tób', 'Jdt': 'Jud', 'Esth': 'Eszt', '1Mac': '1Mak', '2Mac': '2Mak', 'Elo15': 'Evangéliumok', 'Mt': 'Mt', 'Mc': 'Mk', 'Lc': 'Lk', 'Jn': 'Jn', 'Elo21': 'Jelenések', 'Apoc': 'Jel'}
LAP = ('<!doctype html><html lang="hu"><head><meta charset="utf-8"><title>{cim}</title></head><body>'
       '<div data-pagefind-body data-pagefind-meta="cim:{cim}"><p>{hu}</p><p>{la}</p></div>'
       '<span data-pagefind-meta="h:{h}"></span><span data-pagefind-filter="konyv:{k}"></span></body></html>')


def fejkulcs(f):
    return -1 if f == '0' else (10 ** 6 if f == 'dox' else int(f))


def cimke(egys):
    """Az egység rövid címe a Tartalomhoz: az első lemma magyar szövegéből (a vulgátaidézet), vagy a fejezet eleje."""
    k, f, v = egys['h'].split('.')
    if k.startswith('Elo'):
        s = egys['s'][0]['hu']
        return s[:110] + ('…' if len(s) > 110 else '')
    if f == '0':
        return 'Bevezetés (Argumentum)'
    if f == 'dox':
        return 'Doxologia'
    if v == '0':
        return 'A fejezet áttekintése és bevezetése'
    for s in egys['s']:
        if s['t'] == 'lemma':
            t = s['hu']
            m = re.match(r'^([\d–\-, és]+\.)\s*(„[^”]{0,140}”?)', t)
            if m:
                ido = m.group(2)
                return f"{m.group(1)} {ido if len(ido) < 140 else ido[:137] + '…”'}"
            return t[:120] + ('…' if len(t) > 120 else '')
    return f'{v}. vers'


def beolvas():
    egysegek = {}
    for kotet in sorted(os.listdir(L)):
        if not re.fullmatch(r'v\d\d', kotet) or not os.path.exists(os.path.join(L, kotet, 'latin.tsv')):
            continue
        hu = {}
        for fj in glob.glob(os.path.join(L, kotet, 'forditas', '*.tsv')):
            for r in csv.DictReader(open(fj, encoding='utf-8'), delimiter='\t'):
                hu[(r['hely'], r['bek'])] = r['magyar']
        for r in csv.DictReader(open(os.path.join(L, kotet, 'latin.tsv'), encoding='utf-8'), delimiter='\t'):
            m = hu.get((r['hely'], r['bek']))
            if m is None:
                continue
            if r['hely'].startswith('Elo.'):   # a kötet bevezető anyaga (Elo.N) → Elo<kötet>.0.N
                r['hely'] = f"Elo{int(kotet[1:])}.0.{r['hely'][4:]}"
            e = egysegek.setdefault(r['hely'], {'h': r['hely'], 'kotet': kotet, 's': []})
            e['s'].append({'t': r['tipus'], 'lap': r['lap'], 'la': r['latin'], 'hu': m})
    return egysegek


def main(ki):
    egysegek = beolvas()
    sorrend = {k[0]: i for i, k in enumerate(KONYVEK)}

    def kulcs(h):
        k, f, v = h.split('.')
        return (sorrend.get(k, 99), fejkulcs(f), int(v) if v.isdigit() else 0)

    hk = sorted(egysegek, key=kulcs)
    konyvek = []
    for kod, nev, lat, kotet in KONYVEK:
        hs = [h for h in hk if h.split('.')[0] == kod]
        if not hs:
            continue
        fejek = {}
        for h in hs:
            f = h.split('.')[1]
            fejek.setdefault(f, []).append({'h': h, 'v': int(h.split('.')[2]) if h.split('.')[2].isdigit() else 0,
                                            'c': cimke(egysegek[h])})
        konyvek.append({'k': kod, 'nev': nev, 'lat': lat, 'szit': SZIT[kod], 'kotet': kotet,
                        'f': [{'f': f, 'e': e} for f, e in sorted(fejek.items(), key=lambda x: fejkulcs(x[0]))]})
    if os.path.exists(ki):
        shutil.rmtree(ki)
    os.makedirs(os.path.join(ki, 'data'))
    verzio = time.strftime('%Y%m%d%H%M')
    for f in os.listdir(os.path.join(GY, 'web', 'lapide')):
        src = os.path.join(GY, 'web', 'lapide', f)
        if not os.path.isfile(src):
            continue
        if f.endswith('.html'):
            open(os.path.join(ki, f), 'w', encoding='utf-8').write(open(src, encoding='utf-8').read().replace('__VERZIO__', verzio))
        else:
            shutil.copy(src, ki)
    shutil.copy(os.path.join(GY, 'web', 'style.css'), ki)
    for K in konyvek:
        for F in K['f']:
            adat = [{'h': e['h'], 's': egysegek[e['h']]['s']} for e in F['e']]
            json.dump(adat, open(os.path.join(ki, 'data', f"{K['k']}_{F['f']}.json"), 'w', encoding='utf-8'), ensure_ascii=False)
    terkep = {}
    for k in KOTETEK:
        tf = os.path.join(L, k, 'lapterkep.tsv')
        if os.path.exists(tf):
            terkep[k] = {r['lap']: int(r['n']) for r in csv.DictReader(open(tf, encoding='utf-8'), delimiter='\t')}
    json.dump({'konyvek': konyvek, 'db': len(hk), 'kotetek': {k: {'ia': v[0], 'eltolas': v[1], 'terkep': terkep.get(k)}
                                                              for k, v in KOTETEK.items()}},
              open(os.path.join(ki, 'data', 'szerkezet.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    pf = ki.rstrip('/') + '_pagefind'
    if os.path.exists(pf):
        shutil.rmtree(pf)
    os.makedirs(os.path.join(pf, '0'))
    nevek = {K['k']: K for K in konyvek}
    for h in hk:
        e = egysegek[h]
        k, f, v = h.split('.')
        K = nevek[k]
        hely = f"{K['szit']} – bevezető anyag, {v}." if k.startswith('Elo') else f"{K['szit']} – bevezetés" if f == '0' else (f"{K['szit']} – doxologia" if f == 'dox' else
                                                           (f"{K['szit']} {f}. fejezet" if v == '0' else f"{K['szit']} {f},{v}"))
        cim = f"{hely} · {cimke(e)}"
        with open(os.path.join(pf, '0', f"{h}.html"), 'w', encoding='utf-8') as o:
            o.write(LAP.format(h=h, k=html.escape(K['nev']), cim=html.escape(cim),
                               hu=html.escape(' '.join(s['hu'] for s in e['s'])),
                               la=html.escape(' '.join(s['la'] for s in e['s']))))
    print(f"{len(hk)} egység, {sum(len(K['f']) for K in konyvek)} fejezet -> {ki}", file=sys.stderr)


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else '_site/lapide')
