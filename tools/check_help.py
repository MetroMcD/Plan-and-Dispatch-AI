#!/usr/bin/env python3
# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Konsistenz-Check: Hilfe-Handbücher ↔ Hilfe-Bot (helpkb.py, static/helpbot.js).

Standardlauf (Teil des Validierungslaufs):

  1. Jedes Handbuch (docs/site/help) gibt es in DE und EN mit denselben `<!-- help: key -->`-Ankern
     und derselben Zahl an ##/###-Abschnitten.
  2. Jeder Anker steht direkt vor einer Überschrift; Keys und Überschriften sind je Dokument
     eindeutig (gleiche Überschrift = gleiche Sprungmarke; Viewer und Bot nummerieren zwar wie
     GitHub, ein Link auf die zweite wäre aber ein Rätsel).
  3. Jeder Kontext-Key, den static/helpbot.js oder ein `data-help="…"` in pages/*.html nutzt,
     existiert als Anker (sonst findet der Bot im Kontext nichts).
  4. Interne Links (`(datei.md#anker)`, `(#anker)`) zeigen auf existierende Überschriften.
  5. Zweisprachigkeit der Oberfläche: jeder i18n-Schlüssel steht in static/i18n.js genau in DE
     und EN; jeder `data-i18n*="…"`-Schlüssel in pages/*.html existiert (sonst sieht eine Sprache
     den Schlüssel statt des Textes). Abschnittspaare, deren EN-Text unter 60 % des DE-Textes
     liegt, werden als Hinweis gemeldet (Übersetzung vermutlich lückenhaft).
  6. docs/site/help/HELP_STATE.json ist lesbar; weicht seine Version von APP_VERSION ab, ist das
     nur eine Warnung (die Hilfe wird beim Deploy nachgezogen).

Zusätzlich mit --deploy (vor dem Commit eines Deploys):

  7. HELP_STATE.version == APP_VERSION.
  8. Keine offenen `<!-- help:todo … -->`-Marker in den Handbüchern.

Aufruf:  python3 tools/check_help.py [--deploy]
Exit-Code 0 = konsistent, 1 = Verstoß.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import config  # noqa: E402

HELP = ROOT / 'docs' / 'site' / 'help'
DOCS = ('user-handbuch', 'admin-handbuch', 'ki-funktionen', 'schnittstellen', 'glossar')
ANCHOR = re.compile(r'^\s*<!--\s*help:\s*([\w.\-]+)\s*-->\s*$')
TODO = re.compile(r'<!--\s*help:todo\b')
HEADING = re.compile(r'^#{2,3}\s+\S')


def scan(path):
    """(Anker-Keys in Reihenfolge, Zahl Überschriften, Fehler)."""
    keys, heads, errs, pending, slugs = [], 0, [], None, {}
    for n, line in enumerate(path.read_text(encoding='utf-8').split('\n'), 1):
        m = ANCHOR.match(line)
        if m:
            if pending:
                errs.append(f'{path.name}:{n}: Anker "{pending}" ohne Überschrift')
            pending = m.group(1)
            keys.append(pending)
            continue
        if HEADING.match(line):
            heads += 1
            pending = None
            s = re.sub(r'\s', '-', re.sub(r'[^\w\s-]|_', '', line.lstrip('#').strip().lower()).strip())
            if s in slugs:
                errs.append(f'{path.name}:{n}: Überschrift doppelt (wie Zeile {slugs[s]}) — Sprungmarke nicht eindeutig')
            slugs.setdefault(s, n)
        elif line.strip() and pending:
            errs.append(f'{path.name}:{n}: Anker "{pending}" steht nicht direkt vor einer Überschrift')
            pending = None
    if len(keys) != len(set(keys)):
        dup = sorted({k for k in keys if keys.count(k) > 1})
        errs.append(f'{path.name}: doppelte Anker {dup}')
    return keys, heads, errs


def main():
    deploy = '--deploy' in sys.argv
    errors, warnings, all_keys = [], [], set()
    for doc in DOCS:
        res = {}
        for lang, suf in (('de', ''), ('en', '.en')):
            p = HELP / f'{doc}{suf}.md'
            if not p.exists():
                errors.append(f'{p.name} fehlt')
                continue
            res[lang] = scan(p)
            errors += res[lang][2]
            if TODO.search(p.read_text(encoding='utf-8')):
                (errors if deploy else warnings).append(f'{p.name}: offener help:todo-Marker')
        if len(res) == 2:
            (kd, hd, _), (ke, he, _) = res['de'], res['en']
            if kd != ke:
                errors.append(f'{doc}: Anker in DE/EN verschieden: nur DE {sorted(set(kd) - set(ke))}, '
                              f'nur EN {sorted(set(ke) - set(kd))}')
            if hd != he:
                errors.append(f'{doc}: DE hat {hd}, EN {he} Abschnitte (##/###)')
            all_keys |= set(kd)

    # Interne Links auf existierende Überschriften (Slug wie im Hilfe-Viewer, helpkb.slug)
    import helpkb
    def heads(p):
        seen = {}
        return {helpkb.slug(h, seen) for h in re.findall(r'^#{1,6}\s+(.*\S)\s*$', p.read_text(encoding='utf-8'), re.M)}
    for p in sorted(HELP.glob('*.md')):
        en = p.name.endswith('.en.md')
        for target, anc in re.findall(r'\]\(([\w.-]*\.md)?#([^)\s]+)\)', p.read_text(encoding='utf-8')):
            f = p
            if target:
                f = HELP / (target[:-3] + '.en.md' if en and not target.endswith('.en.md') else target)
                if not f.exists():
                    f = HELP / target
            if not f.exists() or anc not in heads(f):
                errors.append(f'{p.name}: Link auf {target or "(gleiche Datei)"}#{anc} — Überschrift nicht gefunden')

    # Kontext-Keys aus der Oberfläche
    used = set()
    js = (ROOT / 'static' / 'helpbot.js').read_text(encoding='utf-8')
    used |= set(re.findall(r"\['[\w-]+',\s*'([\w.]+)'\]", js))         # Dialoge/Sichten
    used |= set(re.findall(r":\s*'(admin\.[\w.]+)'", js))              # Admin-Reiter
    used |= set(re.findall(r"return\s+'([\w.]+)';", js))               # Rückfall-Keys
    used |= set(re.findall(r"\|\|\s*'([\w.]+)'\)", js))
    # Beispielfragen: Key muss ein Anker sein, Texte in beiden Sprachen vorhanden
    m = re.search(r'HELP_EXAMPLES\s*=\s*\[(.*?)\]', js, re.S)
    i18n = (ROOT / 'static' / 'i18n.js').read_text(encoding='utf-8')
    for k in re.findall(r"'([\w.]+)'", m.group(1) if m else ''):
        used.add(k)
        for n in (1, 2):
            if i18n.count(f"'helpbot.ex.{k.replace('.', '_')}.{n}'") != 2:
                errors.append(f'Beispielfrage helpbot.ex.{k.replace(".", "_")}.{n} fehlt in DE oder EN (i18n.js)')
    for page in (ROOT / 'pages').glob('*.html'):
        used |= set(re.findall(r'data-help="([\w.\-]+)"', page.read_text(encoding='utf-8')))
    for k in sorted(used - all_keys):
        errors.append(f'Kontext-Key "{k}" (helpbot.js/pages) hat keinen Anker in den Handbüchern')

    # Zweisprachigkeit: i18n-Schlüssel genau zweimal (DE + EN), Seiten-Schlüssel vorhanden
    defs = {}
    for k in re.findall(r"""^\s*['"]([\w.\-]+)['"]\s*:""", i18n, re.M):
        defs[k] = defs.get(k, 0) + 1
    for k in sorted(k for k, v in defs.items() if v != 2):
        errors.append(f'i18n-Schlüssel "{k}" steht {defs[k]}× in static/i18n.js (erwartet: DE + EN)')
    for page in sorted((ROOT / 'pages').glob('*.html')):
        for k in sorted(set(re.findall(r'data-i18n(?:-[a-z]+)?="([\w.\-]+)"', page.read_text(encoding='utf-8')))):
            if k not in defs:
                errors.append(f'{page.name}: data-i18n "{k}" fehlt in static/i18n.js')
    # Deutsche Typografie in englischen Handbüchern und Referenzen (Fehler: das öffnende „ unten gibt es im Englischen nicht)
    for en in sorted(list(HELP.glob('*.en.md')) + [ROOT / n for n in ('API_INGEST.en.md', 'OUTLOOK_API.en.md', 'MCP.en.md')]):
        if not en.exists():
            continue
        for n, line in enumerate(en.read_text(encoding='utf-8').split('\n'), 1):
            if '„' in line:                     # öffnendes deutsches Anführungszeichen (unten)
                errors.append(f'{en.name}:{n}: deutsches Anführungszeichen („) in englischer Datei')
    # EN-Abschnitte, die deutlich kürzer als DE sind (Hinweis, kein Fehler)
    for doc in DOCS:
        de_ch = helpkb.parse((HELP / f'{doc}.md').read_text(encoding='utf-8'), doc, 'de')
        en_ch = helpkb.parse((HELP / f'{doc}.en.md').read_text(encoding='utf-8'), doc, 'en')
        for a, b in zip(de_ch, en_ch):
            if len(a['text']) >= 300 and len(b['text']) < 0.6 * len(a['text']):
                warnings.append(f'{doc}: EN-Abschnitt „{b["heading"]}“ hat {len(b["text"])} Zeichen, DE {len(a["text"])} — Übersetzung prüfen')

    state = HELP / 'HELP_STATE.json'
    try:
        st = json.loads(state.read_text(encoding='utf-8'))
        if st.get('version') != config.APP_VERSION:
            msg = f'HELP_STATE.version {st.get("version")} ≠ APP_VERSION {config.APP_VERSION} — Hilfe beim Deploy abgleichen (Skill deploy)'
            (errors if deploy else warnings).append(msg)
    except Exception as e:
        errors.append(f'HELP_STATE.json nicht lesbar: {e}')

    for w in warnings:
        print('Hinweis:', w)
    if errors:
        print('Hilfe-Check FEHLGESCHLAGEN:')
        for e in errors:
            print(' -', e)
        return 1
    print(f'Hilfe-Check OK — {len(all_keys)} Anker, {len(used)} Kontext-Keys genutzt, DE/EN paarig.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
