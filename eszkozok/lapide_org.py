#!/usr/bin/env python3
"""Lapide: összevetés a lapide.org latin átírásával.

A lapide.org (https://lapide.org/, *_lt.html) gondosan javított, de nem betű szerinti átírás: a kiadói lábjegyzetek
hiányoznak, a lábjegyzetjelek és lapszámok nincsenek benne, saját szakaszcímeket (<b>Versus …</b>) tesz be, és néhol
hallgatólagosan javít (pl. Aeneid. I → II). Ezért csak összevető szöveg: a javítás alapja továbbra is a lapkép.

  python3 eszkozok/lapide_org.py letolt [03 04 05]      # a lapide.org latin lapjai (könyvszám-előtag) → forras/lapideorg/
                                                         (a forras/ .gitignore-ban van: új környezetben újra le kell tölteni)
  python3 eszkozok/lapide_org.py kinyer                 # forras/lapideorg/*.html → forras/lapideorg/szoveg.tsv
  python3 eszkozok/lapide_org.py osszevet Lev 18 [--kotet v02] [--mind]
      a nyers egységek (munka/v02_latin_nyers.tsv) szavait a lapide.org fejezetéhez illeszti, és bekezdésenként
      kiírja az eltéréseket (nyers → lapide.org); --mind a nagy (sorrendi/hiányzó) eltéréseket is teljes hosszban.
  python3 eszkozok/lapide_org.py javit Lev 18 [--kotet v02] > vazlat.tsv
      javítási vázlat a nyers egységekhez: a tisztán OCR-jellegű eltéréseknél a lapide.org szavát veszi át (a nyers
      szó kis/nagybetűjével, æ/œ ligatúrával), a többit jelöli: {nyers|lapide.org} = kétes (szám, római szám, nagy
      eltérés), ⟦…⟧ = csak a nyersben (jegyzet, élőfej, Vulgata-töredék, lapszám), ⟪…⟫ = csak a lapide.org-ban.
      A jelölt helyeket a lapképen kell eldönteni.
  python3 eszkozok/lapide_org.py szoveg Lev 18          # a lapide.org fejezet bekezdései (id, típus, szöveg)
"""
import os, re, sys, html, difflib, unicodedata, signal
signal.signal(signal.SIGPIPE, signal.SIG_DFL)

GY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FORRAS = os.path.join(GY, 'szovegek', 'lapide', 'forras', 'lapideorg')
FAJL = {'Lev': '03_leviticus_{:02d}_lt.html', 'Num': '04_numeri_{:02d}_lt.html',
        'Deut': '05_deuteronomium_{:02d}_lt.html'}


def bekezdesek(f):
    s = open(f, encoding='utf-8').read()
    s = s[s.find('<body'):]
    ki = []
    for m in re.finditer(r'<p( id="([^"]*)")?>(.*?)</p>', s, re.S):
        pid, t = m.group(2) or '', m.group(3)
        cim = bool(re.fullmatch(r'\s*<b>.*</b>\s*', t, re.S))
        t = html.unescape(re.sub(r'<[^>]+>', '', t))
        t = re.sub(r'\s+', ' ', t).strip()
        if t:
            ki.append((pid, 'cim' if cim else 'p', t))
    return ki


def kinyer():
    with open(os.path.join(FORRAS, 'szoveg.tsv'), 'w', encoding='utf-8') as o:
        o.write('fajl\tsor\tid\ttipus\tszoveg\n')
        for f in sorted(os.listdir(FORRAS)):
            if f.endswith('_lt.html') and not f.startswith('index'):
                for i, (pid, t, s) in enumerate(bekezdesek(os.path.join(FORRAS, f)), 1):
                    o.write(f'{f}\t{i}\t{pid}\t{t}\t{s}\n')


def norm(w):
    w = w.lower().replace('æ', 'ae').replace('œ', 'oe').replace('j', 'i').replace('v', 'u')
    w = ''.join(c for c in unicodedata.normalize('NFD', w) if unicodedata.category(c)[0] in 'LN')
    return w


def szavak(s):
    return [w for w in s.split() if norm(w)]


def osszevet(konyv, fej, kotet='v02', mind=False):
    org = [s for pid, t, s in bekezdesek(os.path.join(FORRAS, FAJL[konyv].format(fej)))
           if t == 'p' and pid not in ('synopsis', 'vulgate-text')]
    ow = [w for s in org for w in szavak(s)]
    nyers = []
    for l in open(os.path.join(GY, 'szovegek', 'lapide', 'munka', f'{kotet}_latin_nyers.tsv'), encoding='utf-8'):
        r = l.rstrip('\n').split('\t')
        if re.match(rf'{konyv}\.{fej}\.', r[0]) or re.match(rf'{konyv}\.{fej + 1}\.0$', r[0]):
            nyers.append((r[0], r[1], r[3], r[4]))
    nw, hol = [], []
    for h, b, lap, s in nyers:
        for w in szavak(s):
            nw.append(w); hol.append(f'{h}/{b} {lap}')
    sm = difflib.SequenceMatcher(None, [norm(w) for w in nw], [norm(w) for w in ow], autojunk=False)
    egyezo = sum(b.size for b in sm.get_matching_blocks())
    print(f'{konyv} {fej}: nyers {len(nw)} szó, lapide.org {len(ow)} szó, egyező {egyezo}')
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == 'equal':
            continue
        a, b = ' '.join(nw[i1:i2]), ' '.join(ow[j1:j2])
        h = hol[i1] if i1 < len(hol) else hol[-1]
        if not mind and (i2 - i1 > 12 or j2 - j1 > 12):
            print(f'{h}\t{op}\t[{i2 - i1} szó] {a[:80]}…  →  [{j2 - j1} szó] {b[:80]}…')
        else:
            print(f'{h}\t{op}\t{a}  →  {b}')


ROMAI = re.compile(r'^[ivxlcdm]+[.,;:)]*$', re.I)


def _lig(nyers, org):
    """A lapide.org ae/oe-jét æ/œ-re cseréli, ha a nyers OCR ugyanott nem két külön betűt (ae/oe) olvasott."""
    if 'ae' not in org.lower() and 'oe' not in org.lower():
        return org
    ki, i = [], 0
    nl = nyers.lower()
    while i < len(org):
        dd = org[i:i + 2]
        if dd.lower() in ('ae', 'oe'):
            # a nyers szó ugyanazon környezetében (előző betűtől) szerepel-e a kétbetűs alak
            elozo = org[max(0, i - 2):i].lower()
            kett = (elozo + dd.lower()) in nl or (i == 0 and nl.startswith(dd.lower()))
            if not kett:
                lig = {'ae': 'æ', 'oe': 'œ'}[dd.lower()]
                ki.append(lig.upper() if dd[0].isupper() else lig)
                i += 2
                continue
        ki.append(org[i]); i += 1
    return ''.join(ki)


def _igazit(nyers, org):
    betuk = [c for c in nyers if c.isalpha()]
    nagy = len(betuk) >= 2 and sum(c.isupper() for c in betuk) >= .6 * len(betuk)
    t = _lig(nyers, org)
    return t.upper() if nagy else t


def _ketes(n, o):
    if re.search(r'\d', n + o) or (ROMAI.match(o) and norm(n) != norm(o)):
        return True
    return difflib.SequenceMatcher(None, norm(n), norm(o)).ratio() < .5


def javit(konyv, fej, kotet='v02'):
    org = [s for pid, t, s in bekezdesek(os.path.join(FORRAS, FAJL[konyv].format(fej)))
           if t == 'p' and pid not in ('synopsis', 'vulgate-text')]
    ow, outan = [], []
    for x in org:
        for w in x.split():
            if norm(w):
                ow.append(w); outan.append('')
            elif outan:
                outan[-1] += ' ' + w
    sorok, nw, hova, utan = [], [], [], []
    for l in open(os.path.join(GY, 'szovegek', 'lapide', 'munka', f'{kotet}_latin_nyers.tsv'), encoding='utf-8'):
        r = l.rstrip('\n').split('\t')
        if re.match(rf'{konyv}\.{fej}\.', r[0]) or re.match(rf'{konyv}\.{fej + 1}\.0$', r[0]):
            sorok.append([r[0], r[1], r[3], []])
            for w in r[4].split():
                if norm(w):
                    nw.append(w); hova.append(len(sorok) - 1); utan.append('')
                elif utan:
                    utan[-1] += ' ' + w   # önálló írásjel (— : ;) a megelőző szóhoz
                else:
                    pass
    sm = difflib.SequenceMatcher(None, [norm(w) for w in nw], [norm(w) for w in ow], autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        cel = sorok[hova[min(i1, len(hova) - 1)] if op != 'insert' else hova[max(i1 - 1, 0)]][3]
        if op == 'equal':
            for i, j in zip(range(i1, i2), range(j1, j2)):
                sorok[hova[i]][3].append(_igazit(nw[i], ow[j]) + outan[j])
        elif op == 'replace' and i2 - i1 == j2 - j1:
            for i, j in zip(range(i1, i2), range(j1, j2)):
                n, o = nw[i], ow[j]
                sorok[hova[i]][3].append(('{%s|%s}' % (n, o) if _ketes(n, o) else _igazit(n, o)) + outan[j])
        elif op == 'replace' and i2 - i1 <= 3 and j2 - j1 <= 3:
            n, o = ' '.join(nw[i1:i2]), ' '.join(ow[j1:j2])
            if _ketes(n, o) or len(set(hova[i1:i2])) > 1:
                cel.append('{%s|%s}' % (n, o) + outan[j2 - 1])
            else:
                cel.append(' '.join(_igazit(n, ow[j]) + outan[j] for j in range(j1, j2)))
        else:
            if i2 > i1:
                for r in sorted(set(hova[i1:i2])):
                    sorok[r][3].append('⟦' + ' '.join(nw[i] + utan[i] for i in range(i1, i2) if hova[i] == r) + '⟧')
            if j2 > j1:
                cel.append('⟪' + ' '.join(ow[j] + outan[j] for j in range(j1, j2)) + '⟫')
    for h, b, lap, t in sorok:
        print(f'{h}\t{b}\t{lap}\t{" ".join(t)}')


def letolt(elotagok):
    import time, urllib.request
    os.makedirs(FORRAS, exist_ok=True)
    def get(f):
        with urllib.request.urlopen('https://lapide.org/' + f, timeout=30) as r:
            open(os.path.join(FORRAS, f), 'wb').write(r.read())
    get('index_lt.html')
    idx = open(os.path.join(FORRAS, 'index_lt.html'), encoding='utf-8').read()
    for f in sorted(set(re.findall(r'href="((?:%s)_[^"/]*_lt\.html)"' % '|'.join(elotagok), idx))):
        if not os.path.exists(os.path.join(FORRAS, f)):
            get(f); time.sleep(0.5)


if __name__ == '__main__':
    a = sys.argv[1:]
    if a and a[0] == 'letolt':
        letolt(a[1:] or ['03', '04', '05'])
    elif a and a[0] == 'kinyer':
        kinyer()
    elif len(a) >= 3 and a[0] == 'szoveg':
        for pid, t, x in bekezdesek(os.path.join(FORRAS, FAJL[a[1]].format(int(a[2])))):
            print(f'{pid}\t{t}\t{x}')
    elif len(a) >= 3 and a[0] == 'javit':
        javit(a[1], int(a[2]), a[a.index('--kotet') + 1] if '--kotet' in a else 'v02')
    elif len(a) >= 3 and a[0] == 'osszevet':
        kotet = a[a.index('--kotet') + 1] if '--kotet' in a else 'v02'
        osszevet(a[1], int(a[2]), kotet, '--mind' in a)
    else:
        print(__doc__)
