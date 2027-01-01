#!/usr/bin/env python3
# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Anleitung und Handbuch für die Webseite dispatcher-ai.de bereitstellen.

    python3 tools/export_guide.py --out ORDNER   Ordner für /anleitung/ schreiben (tools/website-sync.sh)
    python3 tools/export_guide.py                ZIP zum Hochladen von Hand, mit Einbauanleitung

Ergebnis ist statisch: Text fest im HTML, keine Cookies, keine fremden Dienste. Quelle bleibt
docs/site/; hier wird nichts von Hand nachgezogen.
"""
import argparse
import re
import shutil
import sys
import tempfile
from pathlib import Path

import build_guide as bg

HELP = bg.ROOT / 'docs' / 'site' / 'help'
ZIP = bg.ROOT.parent / 'So-funktionierts-Webseite.zip'
README = '''# Anleitung „So funktioniert's“ in die Webseite einbauen (Version {version})

1. Den Ordner `anleitung` in das Hauptverzeichnis der Webseite legen. In deinem Webseiten-Projekt ist das `public/`.
2. Fertig: Die Seite steht unter {site}/anleitung/ (Englisch: /anleitung/en/), das Handbuch unter /anleitung/handbuch/.
3. In Menü oder Fußzeile der Webseite auf `/anleitung/` verlinken.

Ohne Kopf und Fuß, falls du die Seite in ein eigenes Gerüst setzt: `einbetten.html` und `en/einbetten.html`.
Der Ordner muss über http(s) laufen und die `.md`-Dateien im Handbuch ausliefern. Mehr braucht er nicht.
'''


# Checkliste und Begrüßungsmail stehen nur in der App (build_guide.render) — das Handbuch der Webseite nennt sie nicht
WEB_TEXT = {
    'index.md': ('die Reihenfolge, eine Checkliste und eine Begrüßungsmail zum Kopieren.', 'die Einrichtung in der richtigen Reihenfolge.'),
    'index.en.md': ('the order, a checklist and a welcome email to copy.', 'the setup in the right order.'),
    'admin-handbuch.md': ('Dort stehen die Einrichtung in der richtigen Reihenfolge, eine Checkliste vor der ersten Einladung und '
                          'eine Begrüßungsmail zum Kopieren.', 'Dort steht die Einrichtung in der richtigen Reihenfolge.'),
    'admin-handbuch.en.md': ('it holds the setup in the right order, a checklist before the first invitation and a welcome email to copy.',
                             'it holds the setup in the right order.'),
}


def export(out, bare=False):
    version = re.search(r"APP_VERSION\s*=\s*'([^']+)'", (bg.ROOT / 'config.py').read_text(encoding='utf-8'))[1]
    guides = {lang: bg.parse(lang) for lang in ('de', 'en')}
    bg.compare(guides['de'], guides['en'])
    (out / 'en').mkdir(parents=True)
    for lang, g in guides.items():
        to = out if lang == 'de' else out / 'en'
        (to / 'index.html').write_text(bg.render(g, version, public=True, handbook='handbuch'), encoding='utf-8')
        if bare:
            (to / 'einbetten.html').write_text(
                bg.render(g, version, public=True, bare=True, handbook='handbuch'), encoding='utf-8')
    for f in ('guide.css', 'guide.js', 'logo.png', 'favicon.png'):
        shutil.copy(bg.GUIDE / f, out)
    shutil.copytree(bg.GUIDE / 'img', out / 'img', ignore=shutil.ignore_patterns('.*'))
    shutil.copytree(HELP, out / 'handbuch', ignore=shutil.ignore_patterns('.*'))
    for to in (out, out / 'handbuch'):                          # Farben der Hauptseite
        shutil.copy(bg.ROOT / 'docs' / 'site' / 'website.css', to)
    page = out / 'handbuch' / 'index.html'
    html = page.read_text(encoding='utf-8')
    for old, new in (('<html lang="de">', '<html lang="de" data-theme="light">'),
                     ('<link rel="stylesheet" href="viewer.css">',
                      '<link rel="stylesheet" href="viewer.css">\n<link rel="stylesheet" href="website.css">')):
        if html.count(old) != 1:
            raise SystemExit(f'handbuch/index.html: nicht gefunden: {old}')
        html = html.replace(old, new)
    page.write_text(html, encoding='utf-8')
    for name, (old, new) in WEB_TEXT.items():
        f = out / 'handbuch' / name
        md = f.read_text(encoding='utf-8')
        if md.count(old) != 1:
            raise SystemExit(f'{name}: Satz für die Webseite nicht gefunden: {old}')
        f.write_text(md.replace(old, new), encoding='utf-8')
    viewer = out / 'handbuch' / 'viewer.js'
    js = viewer.read_text(encoding='utf-8')
    if js.count('"../guide"') != 1:
        raise SystemExit('viewer.js: Adresse der Anleitung nicht gefunden')
    viewer.write_text(js.replace('"../guide"', '".."'), encoding='utf-8')
    return version


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', type=Path)
    a = ap.parse_args()
    if a.out:
        if a.out.exists():
            sys.exit(f'{a.out} gibt es schon')
        print('Version', export(a.out))
        return
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / 'zip'
        version = export(root / 'anleitung', bare=True)
        (root / 'EINBAU.md').write_text(README.format(version=version, site=bg.SITE_URL), encoding='utf-8')
        shutil.make_archive(str(ZIP.with_suffix('')), 'zip', root)
    print(f'{ZIP} — Version {version}, {ZIP.stat().st_size / 1e6:.1f} MB')


if __name__ == '__main__':
    main()
