#!/usr/bin/env python3
# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Konsistenz-Check: Version, Änderungsprotokoll und Git-Tag passen zusammen.

Hintergrund: `config.APP_VERSION` ist die einzige Wahrheit für die Versionsnummer
(bewusst keine zusätzliche VERSION-Datei — sie würde nur auseinanderlaufen).
CHANGELOG.md und der Git-Tag müssen ihr folgen.

Standardlauf (Teil des normalen Validierungslaufs, ohne Git-Zugriff):

  1. APP_VERSION hat die Form Major.Minor.
  2. CHANGELOG.md existiert und der oberste Versionsabschnitt ist APP_VERSION.
  3. Die Versionsabschnitte im Changelog stehen absteigend und ohne Dubletten.
  4. Der Abschnitt zur aktuellen Version ist nicht leer.
  5. Die öffentlichen Dokumente gibt es in beiden Sprachen, mit gleicher
     Abschnittszahl (release/CHANGELOG, INSTALL, release/README, release/CONTRIBUTING).
  5b. Der öffentliche Kurz-Changelog (release/CHANGELOG*.md) ist knapp: oberster
     Abschnitt = APP_VERSION, höchstens _KURZ_MAX_PUNKTE Stichpunkte je Version,
     keine Backticks und keine Mechanik-Zeichen (→, Pfade, Admin-Navigation).

Zusätzlich mit --release (vor dem Bauen/Taggen eines Releases):

  6. Keine versionierte Datei ist geändert oder vorgemerkt (unversionierte
     Dateien werden nur aufgelistet — im Projekt liegen bewusst lokale
     Arbeitsdateien, die nie committet werden).
  7. Der Tag v<APP_VERSION> existiert entweder noch nicht (bereit zum Taggen)
     oder zeigt bereits auf HEAD — aber nie auf einen anderen Commit.

Aufruf (aus dem Projektverzeichnis):  python3 tools/check_release.py [--release]
Exit-Code 0 = konsistent, 1 = Verstoß (Meldung nennt das Problem).
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import config  # noqa: E402

CHANGELOG = ROOT / 'CHANGELOG.md'
# Im öffentlichen Repo gibt es release/ nicht: CHANGELOG.md ist dort schon die Kurzfassung.
HAT_RELEASE = (ROOT / 'release').is_dir()

# Öffentliche Dokumente, die es in BEIDEN Sprachen geben muss. Gleiche Regel wie
# bei den Prompts (tools/check_prompts.py): wer eine Fassung ändert und die
# andere vergisst, liefert einem Teil der Leser einen veralteten Stand aus.
_ZWEISPRACHIG = (
    *((ROOT / 'release' / 'CHANGELOG.md', ROOT / 'release' / 'README.md',
       ROOT / 'release' / 'CONTRIBUTING.md') if HAT_RELEASE else (CHANGELOG,)),
    ROOT / 'INSTALL.md',
    # Schnittstellen-Referenzen (Hilfe-Wissensbasis): DE und EN gleich gegliedert
    ROOT / 'API_INGEST.md',
    ROOT / 'OUTLOOK_API.md',
    ROOT / 'MCP.md',
)

_VERSION_RE = re.compile(r'^(\d+)\.(\d+)$')
# Öffentlicher Kurz-Changelog (release/CHANGELOG*.md): Stichwörter statt Mechanik.
# Grenzen bewusst eng; bei Bedarf hier anheben, nicht im Text ausweichen.
_KURZ_MAX_PUNKTE = 6
_KURZ_VERBOTEN = re.compile(r'`|→|Admin →|/api/|\.py\b')
# Überschriften der Form "## 2.111" oder "## 2.99 – 2.102" (Sammelabschnitt);
# maßgeblich ist die erste genannte Version.
_HEADING_RE = re.compile(r'^##\s+(\d+\.\d+)')


def _git(*args):
    """git-Aufruf; (rc, stdout). Kein Git vorhanden/kein Repo → rc != 0."""
    try:
        p = subprocess.run(('git',) + args, cwd=ROOT,
                           capture_output=True, text=True)
        return p.returncode, p.stdout.strip()
    except OSError:
        return 127, ''


def _changelog_sections(text):
    """[(version, tupel, zeilennr, inhalt)] in Reihenfolge des Dokuments."""
    zeilen = text.splitlines()
    treffer = [(i, m.group(1)) for i, z in enumerate(zeilen)
               if (m := _HEADING_RE.match(z))]
    out = []
    for pos, (i, ver) in enumerate(treffer):
        ende = treffer[pos + 1][0] if pos + 1 < len(treffer) else len(zeilen)
        inhalt = '\n'.join(zeilen[i + 1:ende]).strip()
        out.append((ver, tuple(int(x) for x in ver.split('.')), i + 1, inhalt))
    return out


def main():
    errors = []
    hinweise = []
    version = config.APP_VERSION

    # 1) Format
    if not _VERSION_RE.match(version):
        errors.append(f'config.APP_VERSION = "{version}" — erwartet wird Major.Minor (z.B. 2.112)')

    # 2-4) Änderungsprotokoll
    abschnitte = []
    if not CHANGELOG.exists():
        errors.append('CHANGELOG.md fehlt')
    else:
        abschnitte = _changelog_sections(CHANGELOG.read_text(encoding='utf-8'))
        if not abschnitte:
            errors.append('CHANGELOG.md enthält keinen Versionsabschnitt ("## <Major>.<Minor>")')
        else:
            oberste = abschnitte[0][0]
            if oberste != version:
                errors.append(f'CHANGELOG.md: oberster Abschnitt ist "{oberste}", '
                              f'APP_VERSION ist "{version}" — Eintrag für {version} fehlt oder steht nicht oben')
            if not abschnitte[0][3]:
                errors.append(f'CHANGELOG.md: Abschnitt "{oberste}" (Zeile {abschnitte[0][2]}) ist leer')

            gesehen = {}
            for ver, tup, zeile, _ in abschnitte:
                if ver in gesehen:
                    errors.append(f'CHANGELOG.md: Version "{ver}" kommt doppelt vor '
                                  f'(Zeile {gesehen[ver]} und {zeile})')
                gesehen[ver] = zeile
            for (a, atup, _, _), (b, btup, bz, _) in zip(abschnitte, abschnitte[1:]):
                if atup < btup:
                    errors.append(f'CHANGELOG.md: "{b}" (Zeile {bz}) steht unter "{a}" — '
                                  f'Abschnitte müssen absteigend sortiert sein')

    # 4b) Öffentliche Dokumente paarig und mit gleicher Gliederung
    for de in _ZWEISPRACHIG:
        en = de.with_name(de.name.replace('.md', '.en.md'))
        rel_de, rel_en = de.relative_to(ROOT), en.relative_to(ROOT)
        if not de.exists():
            errors.append(f'{rel_de} fehlt')
            continue
        if not en.exists():
            errors.append(f'{rel_en} fehlt — öffentliche Dokumente sind zweisprachig')
            continue
        n_de = sum(1 for z in de.read_text(encoding='utf-8').splitlines() if z.startswith('## '))
        n_en = sum(1 for z in en.read_text(encoding='utf-8').splitlines() if z.startswith('## '))
        if n_de != n_en:
            errors.append(f'{rel_de} hat {n_de} Abschnitte, {rel_en} hat {n_en} — '
                          f'eine Fassung wurde nicht nachgezogen')

    # 4c) Öffentlicher Kurz-Changelog: oberste Version, Umfang, keine Mechanik
    kurz_de, kurz_en = ROOT / 'release' / 'CHANGELOG.md', ROOT / 'release' / 'CHANGELOG.en.md'
    for kurz in (kurz_de, kurz_en) if HAT_RELEASE else ():
        if not kurz.exists():
            errors.append(f'{kurz.relative_to(ROOT)} fehlt')
            continue
        text = kurz.read_text(encoding='utf-8')
        ab = _changelog_sections(text)
        if not ab or ab[0][0] != version:
            errors.append(f'{kurz.relative_to(ROOT)}: oberster Abschnitt muss "{version}" sein')
        for ver, _, zeile, inhalt in ab:
            punkte = sum(1 for z in inhalt.splitlines() if z.lstrip().startswith('- '))
            if punkte > _KURZ_MAX_PUNKTE:
                errors.append(f'{kurz.relative_to(ROOT)}: Version "{ver}" (Zeile {zeile}) hat {punkte} '
                              f'Stichpunkte, erlaubt sind {_KURZ_MAX_PUNKTE}')
        for nr, z in enumerate(text.splitlines(), 1):
            if _KURZ_VERBOTEN.search(z):
                errors.append(f'{kurz.relative_to(ROOT)} Zeile {nr}: Mechanik-Zeichen im öffentlichen Text '
                              f'(Backtick, Pfeil, Pfad oder Admin-Navigation)')

    # 5-6) nur im Release-Modus
    release = '--release' in sys.argv[1:]
    if release and not errors:
        rc, _ = _git('rev-parse', '--git-dir')
        if rc != 0:
            errors.append('--release: kein Git-Repository (oder git nicht verfügbar)')
        else:
            rc, dreckig = _git('status', '--porcelain')
            if rc == 0 and dreckig:
                zeilen = dreckig.splitlines()
                # Unversionierte Dateien sind kein Abbruchgrund: im Projekt liegen
                # bewusst lokale Arbeitsdateien (Specs, Notizen), die nie committet
                # werden. Sie werden nur gemeldet — der Blick darauf lohnt trotzdem,
                # weil ein vergessenes neues Modul genauso aussieht.
                geaendert = [z for z in zeilen if not z.startswith('??')]
                neu = [z[3:] for z in zeilen if z.startswith('??')]
                if geaendert:
                    errors.append(f'--release: {len(geaendert)} versionierte Datei(en) geändert '
                                  f'oder vorgemerkt — erst committen')
                if neu:
                    hinweise.append('unversioniert (nicht im Release enthalten): '
                                    + ', '.join(neu))

            tag = f'v{version}'
            rc_tag, tag_commit = _git('rev-list', '-n', '1', tag)
            if rc_tag == 0 and tag_commit:
                _, head = _git('rev-parse', 'HEAD')
                if tag_commit != head:
                    errors.append(f'--release: Tag {tag} existiert bereits und zeigt auf {tag_commit[:8]}, '
                                  f'HEAD ist {head[:8]} — APP_VERSION hochsetzen oder Tag korrigieren')

    if errors:
        print('Release-Konsistenz-Check FEHLGESCHLAGEN:')
        for e in errors:
            print(f'  ✗ {e}')
        return 1
    zusatz = ', Arbeitsverzeichnis sauber, Tag stimmig' if release else ''
    print(f'Release-Konsistenz-Check OK — Version {version}, '
          f'{len(abschnitte)} Changelog-Abschnitte{zusatz}.')
    for h in hinweise:
        print(f'  · {h}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
