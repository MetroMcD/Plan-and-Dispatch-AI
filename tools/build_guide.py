#!/usr/bin/env python3
# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Baut die Anleitung „So funktioniert's“ (docs/site/guide/) aus content.md / content.en.md.

    python3 tools/build_guide.py          Seiten und Bilder schreiben
    python3 tools/build_guide.py --check  nur prüfen: Quelle vollständig, Seiten aktuell

Der Text steht fest im HTML (Suchmaschinen, Druck, ohne Skript lesbar); guide.js macht daraus
die bewegte Fassung. Bilder kommen aus help/screenshots/ oder guide/shots/, je Sprache
<name>.png bzw. <name>.en.png.

Zeilen der Quelle:
  ### id | Kurzname | Titel          Station des Rundblicks
  ### Phase | wer                    Phase des Prozesses
  #### id | Name                     Schritt des Prozesses
  @bild x,y,b,h | Text               Punkt; Ausschnitt in Bildpunkten des Bildes
  goal/who/result/tip/stuck/more:    Angaben zum Schritt (stuck, more mehrfach: links | rechts)
Danach: nach (### Gruppe, - Text | Ziel), ueben, admin (- Titel | Text | App-Adresse | Handbuch),
einladen (- Titel | Text), mail (> Zeile).

Nebenprodukt: text(.en).md, dieselben Texte als Markdown für den Hilfe-Assistenten (helpkb.py).
Für die Webseite baut tools/export_guide.py dieselben Seiten mit render(public=True).
"""
import html
import re
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GUIDE = ROOT / 'docs' / 'site' / 'guide'
SHOTS = (GUIDE / 'shots', ROOT / 'docs' / 'site' / 'help' / 'screenshots')
SITE_URL = 'https://dispatcher-ai.de'
PUBLIC_PATH = '/anleitung/'                     # Adresse auf der Webseite
# „In der App öffnen“: Station oder Schritt → Ansicht (static/main.js _VIEWS)
VIEWS = {'board': '/', 'meine': '/#meine-aufgaben', 'projekt': '/#projektplan', 'auswertung': '/#auslastung',
         'verteilen': '/', 'projektplan': '/#projektplan', 'finden': '/#meine-aufgaben', 'kalender': '/#meine-aufgaben',
         'status': '/#projektplan', 'sollist': '/#soll-ist', 'ueberblick': '/#birdview'}

UI = {
    'de': {'nav': 'So funktioniert’s', 'skip': 'Zum Inhalt springen', 'start': 'Rundblick starten',
           'toflow': 'Direkt zum Prozess', 'next': 'Weiter', 'prev': 'Zurück', 'end': 'Rundblick beenden',
           'result': 'Ergebnis', 'who': 'Wer', 'tip': 'Tipp', 'stuck': 'Wenn es hakt', 'more': 'Genauer nachlesen',
           'soon': 'Dieser Schritt ist noch nicht ausgearbeitet.', 'manual': 'Handbuch', 'play': 'Abspielen',
           'pause': 'Anhalten', 'again': 'Nochmal zeigen', 'zoom': 'Ganzes Bild zeigen', 'close': 'Schließen',
           'back': 'Umplanen führt zurück in die Planung', 'stations': 'Stationen', 'steps': 'Schritte',
           'version': 'Stand: Version', 'desc': 'In wenigen Minuten verstehen, was Plan and Dispatch AI kann.',
           'app': 'In der App öffnen', 'copy': 'Text kopieren', 'copied': 'Kopiert',
           'new': 'Du hast das Programm noch nicht?', 'install': 'So installierst du es',
           'legal': (('Impressum', '/impressum/'), ('Datenschutz', '/datenschutz/'))},
    'en': {'nav': 'How it works', 'skip': 'Skip to content', 'start': 'Start the tour',
           'toflow': 'Go to the process', 'next': 'Next', 'prev': 'Back', 'end': 'Finish the tour',
           'result': 'Result', 'who': 'Who', 'tip': 'Tip', 'stuck': 'If you get stuck', 'more': 'Read more',
           'soon': 'This step has not been written up yet.', 'manual': 'Manual', 'play': 'Play',
           'pause': 'Pause', 'again': 'Show again', 'zoom': 'Show the full image', 'close': 'Close',
           'back': 'Rescheduling leads back to planning', 'stations': 'Stops', 'steps': 'Steps',
           'version': 'As of version', 'desc': 'Understand in a few minutes what Plan and Dispatch AI can do.',
           'app': 'Open in the app', 'copy': 'Copy text', 'copied': 'Copied',
           'new': 'Do not have the program yet?', 'install': 'How to install it',
           'legal': (('Legal notice', '/en/imprint/'), ('Privacy', '/en/privacy/'))},
}


class GuideError(Exception):
    pass


def rich(t):
    return re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', html.escape(t, quote=False))


def cut(s, n):
    p = [x.strip() for x in s.split('|')]
    if len(p) != n:
        raise GuideError(f'{n} Teile erwartet: {s}')
    return p


def shot_file(name, lang):
    for d in SHOTS:
        f = d / f"{name}{'.en' if lang == 'en' else ''}.png"
        if f.exists():
            return f
    raise GuideError(f'Bild fehlt: {name} ({lang})')


def png_size(path):
    with open(path, 'rb') as f:
        return struct.unpack('>II', f.read(24)[16:24])


def parse(lang):
    g = {'lang': lang, 'terms': [], 'tour': [], 'phases': [], 'intro': {}, 'heads': {},
         'nach': [], 'admin': [], 'einladen': [], 'mail': []}
    sec = item = None
    text = (GUIDE / f"content{'.en' if lang == 'en' else ''}.md").read_text(encoding='utf-8')
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith('#### '):
            i, name = cut(line[5:], 2)
            item = {'id': i, 'name': name, 'points': [], 'stuck': [], 'more': []}
            g['phases'][-1]['steps'].append(item)
        elif line.startswith('### '):
            if sec == 'nach':
                g['nach'].append((line[4:], []))
            elif sec == 'rundblick':
                i, name, title = cut(line[4:], 3)
                item = {'id': i, 'name': name, 'title': title, 'points': []}
                g['tour'].append(item)
            else:
                name, who = cut(line[4:], 2)
                g['phases'].append({'name': name, 'who': who, 'steps': []})
        elif line.startswith('## '):
            sec, g['heads'][line[3:].split('|')[0].strip()] = cut(line[3:], 2)
            item = None
        elif line.startswith('# '):
            sec, g['title'] = 'top', line[2:]
        elif line.startswith('- '):
            if sec == 'nach':
                g['nach'][-1][1].append(cut(line[2:], 2))
            elif sec == 'admin':
                g['admin'].append(cut(line[2:], 4))
            else:
                g['einladen' if sec == 'einladen' else 'terms'].append(cut(line[2:], 2))
        elif line.startswith('>'):
            g['mail'].append(line[1:].strip())
        elif line.startswith('@'):
            m = re.match(r'@(\S+) (\d+),(\d+),(\d+),(\d+) \| (.+)$', line)
            if not m:
                raise GuideError('Punkt unlesbar: ' + line)
            w, h = png_size(shot_file(m[1], lang))
            box = [int(v) for v in m.groups()[1:5]]
            if box[0] + box[2] > w or box[1] + box[3] > h:
                raise GuideError(f'Ausschnitt ragt aus dem Bild ({w}x{h}): {line}')
            item['points'].append({'shot': m[1], 'box': box, 'text': m[6], 'size': (w, h)})
        elif re.match(r'(goal|who|result|tip): ', line):
            k, v = line.split(': ', 1)
            item[k] = v
        elif re.match(r'(stuck|more): ', line):
            k, v = line.split(': ', 1)
            item[k].append(cut(v, 2))
        elif item is None:
            g['intro'][sec] = line
        else:
            raise GuideError('Zeile unbekannt: ' + line)
    return g


def steps_of(g):
    return [s for p in g['phases'] for s in p['steps']]


def compare(a, b):
    """DE und EN müssen gleich gegliedert sein: gleiche Schritte, gleiche Punkte auf gleichen Bildern."""
    def shape(g):
        return [(s['id'], [p['shot'] for p in s['points']], len(s.get('stuck', [])), len(s.get('more', [])))
                for s in g['tour'] + steps_of(g)]
    for x, y in zip(shape(a), shape(b)):
        if x != y:
            raise GuideError(f'DE und EN verschieden gegliedert: {x} / {y}')
    def rest(g):
        return [len(g['terms']), [[t[0] == '#' for _, t in x] for _, x in g['nach']],
                [x[2] for x in g['admin']], len(g['einladen']), len(g['mail']), sorted(g['heads'])]
    if len(shape(a)) != len(shape(b)) or rest(a) != rest(b):
        raise GuideError('DE und EN haben verschieden viele Schritte')


def icon(n):
    paths = {'play': '<path d="m7 4 13 8-13 8z"/>', 'pause': '<path d="M8 5v14M16 5v14"/>',
             'expand': '<path d="M15 3h6v6M9 21H3v-6M21 3l-7 7M3 21l7-7"/>',
             'x': '<path d="M18 6 6 18M6 6l12 12"/>', 'next': '<path d="m9 6 6 6-6 6"/>', 'prev': '<path d="m15 6-6 6 6 6"/>',
             'chev': '<path d="m6 9 6 6 6-6"/>', 'arrow': '<path d="M12 20V5M6 11l6-6 6 6"/>'}
    return f'<svg class="ic" viewBox="0 0 24 24" aria-hidden="true">{paths[n]}</svg>'


def stage(item, g, base):
    u, out, seen = UI[g['lang']], [], []
    for p in item['points']:
        if p['shot'] not in seen:
            seen.append(p['shot'])
    for s in seen:
        w, h = next(p['size'] for p in item['points'] if p['shot'] == s)
        marks = ''
        for n, p in enumerate(item['points'], 1):
            if p['shot'] == s:
                x, y, bw, bh = p['box']
                marks += (f'<span class="mark" data-n="{n}" style="left:{x / w:.3%};top:{y / h:.3%};'
                          f'width:{bw / w:.3%};height:{bh / h:.3%}"><b>{n}</b></span>')
        src = f"{base}img/{s}{'.en' if g['lang'] == 'en' else ''}.webp"
        out.append(f'<figure class="shot" data-shot="{s}" data-w="{w}" data-h="{h}">'
                   f'<img src="{src}" width="{w}" height="{h}" alt="" loading="lazy" decoding="async">{marks}</figure>')
    return (f'<div class="stage-wrap"><div class="stage">{"".join(out)}<span class="cursor" aria-hidden="true">'
            '<svg viewBox="0 0 24 24"><path d="M5 2.5v16l4.3-3.9 2.8 6.4 2.9-1.3-2.8-6.2 5.8-.5z"/></svg></span></div>'
            f'<div class="stage-bar"><button type="button" class="play">{icon("play")}<span>{u["play"]}</span></button>'
            f'<button type="button" class="full">{icon("expand")}<span>{u["zoom"]}</span></button></div></div>')


def points(item):
    lis = ''.join(f'<li><button type="button" class="pt" data-n="{n}">{rich(p["text"])}</button></li>'
                  for n, p in enumerate(item['points'], 1))
    return f'<ol class="points">{lis}</ol>'


def flow(items, cls, label, extra=''):
    lis = ''.join(f'<li{a}><a href="#{s["id"]}"><i>{n}</i><span>{html.escape(s["name"])}</span></a></li>'
                  for n, (s, a) in enumerate(items, 1))
    return f'<nav class="flow {cls}" aria-label="{label}">{extra}<ol style="--n:{len(items)}">{lis}</ol></nav>'


def app_link(ident, u):
    # In der App von guide.js eingeblendet; auf der Webseite gibt es keine App dahinter
    return (f'<p class="in-app" hidden><a href="{VIEWS[ident]}" target="_blank" rel="noopener">{u["app"]}</a></p>'
            if ident in VIEWS else '')


def text_md(g):
    """Die Texte der Anleitung als Markdown: Wissensquelle des Hilfe-Assistenten."""
    u, h, t = UI[g['lang']], g['heads'], g['intro']
    out = [f'# {g["title"]}', '<!-- erzeugt von tools/build_guide.py, nicht von Hand ändern -->']

    def add(key, level, title, *blocks):
        out.append('')
        out.append(f'<!-- help: guide.{key} -->\n{level} {title}\n\n' + '\n\n'.join(b for b in blocks if b))

    def nums(item):
        return '\n'.join(f'{n}. {p["text"]}' for n, p in enumerate(item['points'], 1))
    add('rundblick', '##', h['rundblick'], t['rundblick'], '\n'.join(f'- {a}: {b}' for a, b in g['terms']))
    for s in g['tour']:
        add(s['id'], '###', s['title'], nums(s))
    add('prozess', '##', h['prozess'], t['prozess'],
        '\n'.join(f'- **{p["name"]}:** ' + ', '.join(s['name'] for s in p['steps']) for p in g['phases']))
    for s in steps_of(g):
        add(s['id'], '###', s['name'], s['goal'], nums(s), f'{u["result"]}: {s["result"]}',
            '\n'.join(f'- {q}: {a}' for q, a in s['stuck']))
    add('nach', '##', h['nach'], t['nach'], '\n'.join(f'- **{n}:** ' + ', '.join(a for a, _ in x) for n, x in g['nach']))
    add('ueben', '##', h['ueben'], t['ueben'])
    add('admin', '##', h['admin'], t['admin'], '\n'.join(f'{n}. **{x[0]}:** {x[1]}' for n, x in enumerate(g['admin'], 1)))
    add('einladen', '##', h['einladen'], t['einladen'], '\n'.join(f'- **{a}:** {b}' for a, b in g['einladen']))
    return '\n'.join(out) + '\n'


def render(g, version, public=False, bare=False, handbook='../help'):
    """public = Fassung für die Webseite, bare = ohne Kopf und Fuß, handbook = Ordner des Handbuchs ab der
    deutschen Seite. In der App (/guide/) passt ../help ohne Umschreiben."""
    lang, u = g['lang'], UI[g['lang']]
    handbook = handbook if lang == 'de' else '../' + handbook
    page = 'einbetten.html' if bare else 'index.html'

    def doc(ref):
        return f'{handbook}/?lang={lang}#{ref}'
    base = '' if lang == 'de' else '../'
    other = f'en/{page}' if lang == 'de' else f'../{page}'
    esc = html.escape

    def head(k):
        return f'<h2>{esc(g["heads"][k])}</h2><p class="sub">{esc(g["intro"][k])}</p>'
    terms = ''.join(f'<div><dt>{esc(a)}</dt><dd>{esc(b)}</dd></div>' for a, b in g['terms'])

    last_label = esc(g['heads']['prozess']) if public else u['end']     # Webseite: weiter zum Prozess
    tour = ''
    for n, s in enumerate(g['tour']):
        last = n == len(g['tour']) - 1
        tour += (f'<section class="scene" id="{s["id"]}" aria-labelledby="h-{s["id"]}"><div class="scene-text">'
                 f'<h3 id="h-{s["id"]}" tabindex="-1">{esc(s["title"])}</h3>{points(s)}{app_link(s["id"], u)}'
                 f'<div class="step-nav"><button type="button" class="btn quiet go-prev"{" disabled" if not n else ""}>{icon("prev")}{u["prev"]}</button>'
                 f'<button type="button" class="btn go-next">{last_label if last else u["next"]}{icon("next")}</button></div>'
                 f'</div>{stage(s, g, base)}</section>')

    heads, items, n = '', [], 0
    for p in g['phases']:
        a = n + 1
        n += len(p['steps'])
        heads += f'<div style="grid-column:{a}/{n + 1}"><b>{esc(p["name"])}</b><span>{esc(p["who"])}</span></div>'
        for k, s in enumerate(p['steps']):
            attr = f' data-phase="{esc(p["name"])}" data-who="{esc(p["who"])}"' if not k else ''
            items.append((s, attr + ('' if s['points'] else ' class="todo"')))
    ids = [s['id'] for s, _ in items]
    a, b = ids.index('verteilen') + 1, ids.index('umplanen') + 1
    phases = f'<div class="phases" style="--n:{n}" aria-hidden="true">{heads}</div>'
    back = (f'<div class="back" style="--n:{n}"><div style="grid-column:{a}/{b + 1};--span:{b - a + 1}">'
            f'{icon("arrow")}<span>{u["back"]}</span></div></div>')

    steps = ''
    for n, (s, _) in enumerate(items):
        nav = (f'<div class="step-nav"><button type="button" class="btn quiet go-prev"{" disabled" if not n else ""}>{icon("prev")}{u["prev"]}</button>'
               f'<button type="button" class="btn go-next"{" disabled" if n == len(items) - 1 else ""}>{u["next"]}{icon("next")}</button></div>')
        body = f'<h3 id="h-{s["id"]}" tabindex="-1">{esc(s["name"])}</h3><p class="goal">{rich(s["goal"])}</p>'
        if s['points']:
            body += f'{points(s)}<p class="result"><strong>{u["result"]}:</strong> {rich(s["result"])}</p>{app_link(s["id"], u)}'
            rows = f'<p><strong>{u["who"]}:</strong> {rich(s["who"])}</p>'
            if s.get('tip'):
                rows = f'<p><strong>{u["tip"]}:</strong> {rich(s["tip"])}</p>' + rows
            stuck = ''.join(f'<dt>{rich(q)}</dt><dd>{rich(t)}</dd>' for q, t in s['stuck'])
            more = ''.join(f'<li><a href="{doc(h)}">{esc(t)}</a></li>' for t, h in s['more'])
            body += (f'<details><summary>{u["stuck"]}{icon("chev")}</summary><dl>{stuck}</dl></details>'
                     f'<details><summary>{u["more"]}{icon("chev")}</summary>{rows}<ul>{more}</ul></details>')
            inner = f'<div class="scene-text">{body}{nav}</div>{stage(s, g, base)}'
            cls = 'scene'
        else:
            inner = f'<div class="scene-text">{body}<p class="soon">{u["soon"]}</p>{nav}</div>'
            cls = 'scene plain'
        steps += f'<section class="{cls}" id="{s["id"]}" aria-labelledby="h-{s["id"]}">{inner}</section>'

    langs = ''.join(
        f'<a href="{page if x == lang else other}" lang="{x}" hreflang="{x}" title="{t}"{" aria-current=true" if x == lang else ""}>{x.upper()}</a>'
        for x, t in (('de', 'Deutsch'), ('en', 'English')))
    later = ''.join(
        f'<div><h3>{esc(n)}</h3><ul>' + ''.join(f'<li><a href="{x if x[0] == "#" else doc(x)}">{esc(a)}</a></li>' for a, x in items_)
        + '</ul></div>' for n, items_ in g['nach'])
    setup = ''.join(
        f'<li><strong>{esc(a)}</strong><p>{esc(b)}</p><p class="links"><a href="{doc(d)}">{u["manual"]}</a>'
        f'<a class="in-app" hidden href="{link}" target="_blank" rel="noopener">{u["app"]}</a></p></li>' for a, b, link, d in g['admin'])
    checks = ''.join(f'<li><label><input type="checkbox"><strong>{esc(a)}</strong><span>{esc(b)}</span></label></li>' for a, b in g['einladen'])
    top = '' if bare else f'''<header class="top">
  <a class="home" href="{SITE_URL + ('/' if lang == 'de' else '/en/') if public else 'index.html'}"><img src="{base}logo.png" alt="Plan and Dispatch AI" height="36"><span>{u["nav"]}</span></a>
  <nav class="jump"><a href="#rundblick">{esc(g["heads"]["rundblick"])}</a><a href="#prozess">{esc(g["heads"]["prozess"])}</a><a href="#admin">{esc(g["heads"]["admin"].split(":")[0])}</a><a href="{doc("index")}">{u["manual"]}</a></nav>
  <div class="langs">{langs}</div>
</header>
'''
    legal = ''.join(f'<a href="{SITE_URL}{h}">{t}</a>' for t, h in u['legal']) if public else ''
    foot = '' if bare else f'''<footer><a href="{SITE_URL}">dispatcher-ai.de</a>{legal}<span>{u["version"]} {version}</span></footer>
'''
    site = SITE_URL + ('/' if lang == 'de' else '/en/')
    invite = f'<p class="new">{u["new"]} <a href="{site}#start">{u["install"]}</a></p>' if public else ''
    look = f'<link rel="stylesheet" href="{base}website.css">\n' if public else ''     # Farben der Hauptseite
    # Nur in der App: diese Bereiche richten sich an Leute, die das Programm schon nutzen
    after_tour = '' if public else f'''<div class="done" id="ende" tabindex="-1"><h2>{esc(g["heads"]["ende"])}</h2><p>{esc(g["intro"]["ende"])}</p></div>
'''
    more_later = '' if public else f'''<div class="part" id="nach">
  {head("nach")}
  <div class="later">{later}</div>
  <div class="practice" id="ueben"><h3>{esc(g["heads"]["ueben"])}</h3><p>{esc(g["intro"]["ueben"])}</p></div>
</div>
'''
    invite_team = '' if public else f'''  <div class="invite">
    <section id="einladen"><h3>{esc(g["heads"]["einladen"])}</h3><p class="sub">{esc(g["intro"]["einladen"])}</p><ul class="checks">{checks}</ul></section>
    <section id="mail"><h3>{esc(g["heads"]["mail"])}</h3><p class="sub">{esc(g["intro"]["mail"])}</p>
    <pre id="mail-text" tabindex="0">{esc(chr(10).join(g["mail"]))}</pre><button type="button" class="btn quiet" id="mail-copy">{u["copy"]}</button></section>
  </div>
'''
    seo = ''
    if public:
        pub = SITE_URL + PUBLIC_PATH
        seo = (f'<link rel="canonical" href="{pub}{"" if lang == "de" else "en/"}">\n'
               f'<link rel="alternate" hreflang="de" href="{pub}">\n<link rel="alternate" hreflang="en" href="{pub}en/">\n')
    return f'''<!DOCTYPE html>
<html lang="{lang}"{' data-theme="light"' if public else ''}>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(g["title"])}</title>
<meta name="description" content="{u["desc"]}">
{seo}<link rel="icon" href="{base}favicon.png">
<link rel="stylesheet" href="{base}guide.css">
{look}</head>
<body data-play="{u["play"]}" data-pause="{u["pause"]}" data-again="{u["again"]}" data-copied="{u["copied"]}">
<a class="skip" href="#content">{u["skip"]}</a>
{top}<main id="content" tabindex="-1">
<div class="intro">
  <div><h1>{esc(g["title"])}</h1><p class="lead">{esc(g["intro"]["top"])}</p>
  <p class="acts"><a class="btn big" id="start" href="#rundblick">{icon("play")}{u["start"]}</a><a class="btn big quiet" href="#prozess">{u["toflow"]}</a></p>{invite}</div>
  <div class="terms"><h2>{esc(g["heads"]["begriffe"])}</h2><dl>{terms}</dl></div>
</div>
<div class="part" id="rundblick" data-part="tour">
  <h2>{esc(g["heads"]["rundblick"])}</h2><p class="sub">{esc(g["intro"]["rundblick"])}</p>
  {flow([(s, "") for s in g["tour"]], "tour", u["stations"])}
  <div class="scenes">{tour}</div>
</div>
{after_tour}<div class="part" id="prozess" data-part="process"{" tabindex=-1" if public else ""}>
  <h2>{esc(g["heads"]["prozess"])}</h2><p class="sub">{esc(g["intro"]["prozess"])}</p>
  {flow(items, "process", u["steps"], phases)}
  {back}
  <div class="scenes">{steps}</div>
</div>
{more_later}<div class="part" id="admin">
  {head("admin")}
  <ol class="setup">{setup}</ol>
{invite_team}</div>
</main>
{foot}<dialog class="zoom" id="zoom" aria-label="{u["zoom"]}"><button type="button" aria-label="{u["close"]}">{icon("x")}</button></dialog>
<script src="{base}guide.js"></script>
</body>
</html>
'''


def main():
    check = '--check' in sys.argv
    version = re.search(r"APP_VERSION\s*=\s*'([^']+)'", (ROOT / 'config.py').read_text(encoding='utf-8'))[1]
    guides = {lang: parse(lang) for lang in ('de', 'en')}
    compare(guides['de'], guides['en'])
    errors = []
    for lang, g in guides.items():
        out = GUIDE / ('index.html' if lang == 'de' else 'en/index.html')
        page = render(g, version)
        if check:
            if not out.exists() or out.read_text(encoding='utf-8') != page:
                errors.append(f'{out.relative_to(ROOT)} ist veraltet: python3 tools/build_guide.py')
        else:
            out.parent.mkdir(exist_ok=True)
            out.write_text(page, encoding='utf-8')
        txt = GUIDE / f"text{'.en' if lang == 'en' else ''}.md"
        if check:
            if not txt.exists() or txt.read_text(encoding='utf-8') != text_md(g):
                errors.append(f'{txt.relative_to(ROOT)} ist veraltet: python3 tools/build_guide.py')
        else:
            txt.write_text(text_md(g), encoding='utf-8')
        for name in {p['shot'] for s in g['tour'] + steps_of(g) for p in s['points']}:
            src = shot_file(name, lang)
            dst = GUIDE / 'img' / (src.stem + '.webp')
            if check:
                if not dst.exists():
                    errors.append(f'Bild fehlt: {dst.relative_to(ROOT)}')
            elif not dst.exists() or dst.stat().st_mtime < src.stat().st_mtime:
                from PIL import Image
                dst.parent.mkdir(exist_ok=True)
                Image.open(src).convert('RGB').save(dst, 'WEBP', quality=88, method=6)
    if errors:
        raise GuideError('\n'.join(errors))
    done = sum(bool(s['points']) for s in steps_of(guides['de']))
    print(f'Anleitung OK — {len(guides["de"]["tour"])} Stationen, {done}/{len(steps_of(guides["de"]))} Schritte ausgearbeitet, DE und EN.')


if __name__ == '__main__':
    try:
        main()
    except GuideError as e:
        sys.exit(f'Anleitung: {e}')
