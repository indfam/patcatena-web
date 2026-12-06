#!/usr/bin/env python3
"""Durandus-kereső (Rationale divinorum officiorum) – csak a MAGYAR fordítás; a latin szöveg nem kerül a nyilvános oldalra.

Bemenet: szovegek/durandus/forditas/NNN.tsv (hely, magyar), cimek_hu.tsv. Kimenet: <ki>/index.html, du.js, style.css,
data/*.json és <ki>_pagefind/0/ (bekezdésenként egy lap a Pagefind-indexhez).
Használat: python3 eszkozok/web_durandus.py _site/durandus ; bash eszkozok/web_pagefind.sh _site/durandus
"""
import csv, glob, html, json, os, re, shutil, sys, time

GY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(GY, 'szovegek', 'durandus')
KONYVEK = {0: 'Előszó', 1: 'Első könyv: az egyházról, az egyházi helyekről és díszekről, a felszentelésekről és a szentségekről',
           2: 'Második könyv: az Egyház szolgáiról és szolgálataikról', 3: 'Harmadik könyv: a papi és egyéb öltözetekről',
           4: 'Negyedik könyv: a miséről és mindarról, ami benne végbemegy',
           5: 'Ötödik könyv: a többi isteni szolgálatról általában',
           6: 'Hatodik könyv: a vasárnapokról, a hétköznapokról és az Úr ünnepeiről',
           7: 'Hetedik könyv: a szentek ünnepeiről, a templomszentelésről és a halottak zsolozsmájáról',
           8: 'Nyolcadik könyv: az időszámításról és a naptárról'}
LAP = ('<!doctype html><html lang="hu"><head><meta charset="utf-8"><title>{cim}</title></head><body>'
       '<div data-pagefind-body data-pagefind-meta="cim:{cim}"><p>{t}</p></div>'
       '<span data-pagefind-meta="h:{h}"></span><span data-pagefind-filter="konyv:{k}"></span></body></html>')


def kulcs(h): return tuple(int(x) for x in h.split('.'))


def main(ki):
    sorok = []
    for f in sorted(glob.glob(os.path.join(D, 'forditas', '[0-9][0-9][0-9].tsv'))):
        sorok += list(csv.DictReader(open(f, encoding='utf-8'), delimiter='\t'))
    sorok = sorted({r['hely']: r for r in sorok if r['magyar'].strip()}.values(), key=lambda r: kulcs(r['hely']))
    cimek = {r['kulcs']: r['cim_hu'] for r in csv.DictReader(open(os.path.join(D, 'forditas', 'cimek_hu.tsv'), encoding='utf-8'),
                                                            delimiter='\t')}
    szoveg = [{'h': r['hely'], 'hu': r['magyar']} for r in sorok]
    konyvek = {}
    for r in sorok:
        k, c, n = kulcs(r['hely'])
        kv = konyvek.setdefault(k, {'k': k, 'cim': KONYVEK[k], 'f': {}})
        f = kv['f'].setdefault(c, {'c': c, 'cim': cimek.get(f'{k}.{c}', ''), 'db': 0, 'tol': n})
        f['db'] += 1
    szerk = [{'k': kv['k'], 'cim': kv['cim'], 'f': sorted(kv['f'].values(), key=lambda f: f['c'])}
             for kv in sorted(konyvek.values(), key=lambda kv: kv['k'])]
    if os.path.exists(ki): shutil.rmtree(ki)
    os.makedirs(os.path.join(ki, 'data'))
    verzio = time.strftime('%Y%m%d%H%M')
    for f in os.listdir(os.path.join(GY, 'web', 'durandus')):
        src = os.path.join(GY, 'web', 'durandus', f)
        if not os.path.isfile(src): continue
        if f.endswith('.html'):
            open(os.path.join(ki, f), 'w', encoding='utf-8').write(open(src, encoding='utf-8').read().replace('__VERZIO__', verzio))
        else:
            shutil.copy(src, ki)
    shutil.copy(os.path.join(GY, 'web', 'style.css'), ki)
    json.dump(szoveg, open(os.path.join(ki, 'data', 'szoveg.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    json.dump({'konyvek': szerk, 'db': len(szoveg)}, open(os.path.join(ki, 'data', 'szerkezet.json'), 'w', encoding='utf-8'),
              ensure_ascii=False)
    pf = ki.rstrip('/') + '_pagefind'
    if os.path.exists(pf): shutil.rmtree(pf)
    os.makedirs(os.path.join(pf, '0'))
    for r in sorok:
        k, c, n = kulcs(r['hely'])
        hely = 'Előszó' if k == 0 else f'{k}. könyv, {c}. fejezet'
        cim = f"{hely}, {n}. · {cimek.get(f'{k}.{c}', '')}"
        konyv = 'Előszó' if k == 0 else f'{k}. könyv'
        with open(os.path.join(pf, '0', f"h{r['hely']}.html"), 'w', encoding='utf-8') as o:
            o.write(LAP.format(h=r['hely'], k=html.escape(konyv), cim=html.escape(cim), t=html.escape(r['magyar'].replace('¶', ' '))))
    print(f'{len(szoveg)} bekezdés, {sum(len(k["f"]) for k in szerk)} fejezet -> {ki}', file=sys.stderr)


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else '_site/durandus')
