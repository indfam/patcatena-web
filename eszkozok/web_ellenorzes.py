#!/usr/bin/env python3
"""A Lapide-ellenőrző lap építése: python3 eszkozok/web_ellenorzes.py <ki> (pl. _site/ellenorzes).
A felület a web/ellenorzes/ mappából, az adatok az ellenorzes/ mappából (eszkozok/lapide_ellenorzes.py elokeszit)."""
import os, shutil, sys, time

GY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ki = sys.argv[1] if len(sys.argv) > 1 else os.path.join(GY, '_site', 'ellenorzes')
if os.path.exists(ki):
    shutil.rmtree(ki)
os.makedirs(ki)
verzio = str(int(time.time()))
for f in os.listdir(os.path.join(GY, 'web', 'ellenorzes')):
    src = os.path.join(GY, 'web', 'ellenorzes', f)
    if f.endswith('.html'):
        open(os.path.join(ki, f), 'w', encoding='utf-8').write(open(src, encoding='utf-8').read().replace('__VERZIO__', verzio))
    else:
        shutil.copy(src, ki)
shutil.copy(os.path.join(GY, 'web', 'style.css'), ki)
adat = os.path.join(GY, 'ellenorzes')
os.makedirs(os.path.join(ki, 'data'))
if os.path.isdir(adat):
    for gy, _, fajlok in os.walk(adat):
        for f in fajlok:
            if f.endswith('.json'):
                rel = os.path.relpath(os.path.join(gy, f), adat)
                os.makedirs(os.path.dirname(os.path.join(ki, 'data', rel)), exist_ok=True)
                shutil.copy(os.path.join(gy, f), os.path.join(ki, 'data', rel))
print(f'Ellenőrző lap → {ki}', file=sys.stderr)
