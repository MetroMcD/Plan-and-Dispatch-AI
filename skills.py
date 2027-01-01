# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Fähigkeiten-Profil (employees.skills): Prüfung und Änderung als Textersetzung.

Flask-frei und ohne DB-Zugriff, damit auch die Prüfregeln der Änderungsanträge
isoliert testbar sind. `employees.skills` ist Freitext, meist kommagetrennt; die
Änderungen werden deshalb an genau der Fundstelle in den Text geschrieben, damit
Formatierung und Zusätze der Admins erhalten bleiben.

Operationen (mehr gibt es nicht):
  {'op': 'add',     'new': 'X'}
  {'op': 'replace', 'old': 'X', 'new': 'Y'}
  {'op': 'remove',  'old': 'X'}
Ein `old` muss GENAU EINMAL als Element vorkommen (Trenner , ; Zeilenumbruch;
ohne Groß-/Kleinschreibung und Randleerraum), sonst ist der Antrag nicht eindeutig.
"""
import re

import prompt_guard

SKILL_MAX_LEN = 60
SKILL_MAX_NEW = 10
SKILLS_MAX_TOTAL = 4000
MAX_OPS = 10
_SEP = re.compile(r'[,;\n]')
_FORBIDDEN = re.compile(r'[\[\]<>{}]|\b(ki|ai|prompt|anweisung\w*|instruction\w*)\b', re.I)


class SkillError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def clean_item(part):
    """Ein Element bereinigen: Steuerzeichen raus, Leerraum zusammenfassen."""
    return re.sub(r'\s+', ' ', re.sub(r'[\x00-\x1f\x7f]', ' ', str(part or ''))).strip()


def validate_item(item):
    """Ein NEUER Text darf als Fähigkeit gespeichert werden? Sonst SkillError.
    Fähigkeiten landen im AI-Prompt: Anweisungs-Muster und Klammer-/Marken-Zeichen
    werden schon beim Speichern abgewiesen (Prompt-Injection über das Profil)."""
    if len(item) > SKILL_MAX_LEN:
        raise SkillError('skill_too_long', f'Eine Fähigkeit darf höchstens {SKILL_MAX_LEN} Zeichen haben.')
    if (prompt_guard.scan(item)['score'] >= prompt_guard.GRAY_SCORE or _FORBIDDEN.search(item)):
        raise SkillError('skill_rejected',
                         'Diese Angabe ist als Fähigkeit nicht zulässig — bitte nur Fachgebiete oder Produkte nennen.')


def spans(text):
    """Elemente des Textes als (start, ende, element) — start/ende ohne Randleerraum."""
    text = text or ''
    pieces, pos = [], 0
    for m in _SEP.finditer(text):
        pieces.append((pos, m.start()))
        pos = m.end()
    pieces.append((pos, len(text)))
    out = []
    for a, b in pieces:
        raw = text[a:b]
        item = raw.strip()
        if item:
            lead = len(raw) - len(raw.lstrip())
            out.append((a + lead, a + lead + len(item), item))
    return out


def split_items(text):
    return [i for _, _, i in spans(text)]


def _find_one(text, old):
    key = clean_item(old).casefold()
    if not key:
        raise SkillError('op_invalid', 'Es fehlt der bestehende Eintrag.')
    hits = [s for s in spans(text) if clean_item(s[2]).casefold() == key]
    if not hits:
        raise SkillError('not_found', f'„{clean_item(old)}“ steht nicht (mehr) in den Fähigkeiten.')
    if len(hits) > 1:
        raise SkillError('ambiguous', f'„{clean_item(old)}“ kommt mehrfach vor.')
    return hits[0]


def _exists(text, item):
    key = item.casefold()
    return any(clean_item(i).casefold() == key for i in split_items(text))


def _append(text, item):
    cur = (text or '').strip()
    sep = '' if not cur else (' ' if cur.endswith(',') else ', ')
    return cur + sep + item


def _remove_span(text, a, b):
    n = len(text)
    j = b
    while j < n and text[j] in ' \t':
        j += 1
    if j < n and _SEP.match(text[j]):          # Trenner dahinter: mit ihm entfernen
        j += 1
        while j < n and text[j] in ' \t':
            j += 1
        return text[:a] + text[j:]
    i = a
    while i > 0 and text[i - 1] in ' \t':
        i -= 1
    if i > 0 and _SEP.match(text[i - 1]):      # sonst den Trenner davor
        return text[:i - 1] + text[b:]
    return text[:a] + text[b:]


def apply_ops(text, ops):
    """Wendet die Operationen nacheinander an und gibt den neuen Text zurück.
    Wirft SkillError, sobald eine Operation nicht eindeutig oder nicht zulässig ist."""
    if not isinstance(ops, list) or not ops:
        raise SkillError('no_ops', 'Keine Änderung angegeben.')
    if len(ops) > MAX_OPS:
        raise SkillError('too_many_ops', f'Höchstens {MAX_OPS} Änderungen je Antrag.')
    cur = text or ''
    for op in ops:
        kind = (op or {}).get('op') if isinstance(op, dict) else None
        if kind == 'add':
            new = clean_item(op.get('new'))
            if not new:
                raise SkillError('op_invalid', 'Es fehlt der neue Eintrag.')
            validate_item(new)
            if _exists(cur, new):
                raise SkillError('exists', f'„{new}“ steht schon in den Fähigkeiten.')
            cur = _append(cur, new)
        elif kind == 'replace':
            a, b, _ = _find_one(cur, op.get('old'))
            new = clean_item(op.get('new'))
            if not new:
                raise SkillError('op_invalid', 'Es fehlt der neue Eintrag.')
            validate_item(new)
            if new.casefold() != clean_item(op.get('old')).casefold() and _exists(cur, new):
                raise SkillError('exists', f'„{new}“ steht schon in den Fähigkeiten.')
            cur = cur[:a] + new + cur[b:]
        elif kind == 'remove':
            a, b, _ = _find_one(cur, op.get('old'))
            cur = _remove_span(cur, a, b)
        else:
            raise SkillError('op_invalid', 'Unbekannte Änderungsart.')
    cur = cur.strip()
    if len(cur) > SKILLS_MAX_TOTAL:
        raise SkillError('skills_full', 'Das Fähigkeiten-Profil wäre zu lang.')
    return cur


def check_ops(text, ops):
    """(ok, grund) — ohne Seiteneffekt; ok heißt: eindeutig und zulässig."""
    try:
        apply_ops(text, ops)
        return True, ''
    except SkillError as e:
        return False, e.message


def normalize_ops(raw):
    """Client-/AI-Eingabe auf das erlaubte Schema reduzieren (unbekannte Schlüssel fallen weg)."""
    out = []
    for op in (raw if isinstance(raw, list) else []):
        if not isinstance(op, dict):
            continue
        kind = str(op.get('op') or '')
        if kind not in ('add', 'replace', 'remove'):
            continue
        item = {'op': kind}
        if kind in ('replace', 'remove'):
            item['old'] = clean_item(op.get('old'))[:200]
        if kind in ('add', 'replace'):
            item['new'] = clean_item(op.get('new'))[:200]
        out.append(item)
    return out[:MAX_OPS]


def describe_ops(ops):
    """Kurztext für Glocke/Listen, z. B. „SQL → SQL Server · − DMS · + Belegdesign“."""
    parts = []
    for op in ops or []:
        k = op.get('op')
        if k == 'replace':
            parts.append(f"{op.get('old', '')} → {op.get('new', '')}")
        elif k == 'remove':
            parts.append(f"− {op.get('old', '')}")
        elif k == 'add':
            parts.append(f"+ {op.get('new', '')}")
    return ' · '.join(parts)
