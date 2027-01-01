#!/usr/bin/env python3
# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Konsistenz-Check: Prompt-Presets sind zweisprachig und vollständig geseedet.

Erzwingt, dass jede künftige Prompt-Änderung in BEIDEN Sprachen nachgezogen wird
und alle Prompt-Keys über AI_DEFAULTS geseedet werden:

  1. config.PROMPT_PRESETS['de'] und ['en'] haben denselben Key-Satz (== PROMPT_KEYS).
  2. Jeder sichtbare Prompt ist in beiden Sprachen nicht leer.
  3. Platzhalter-Parität: '{role_lines}' kommt in classify_prompt beider Sprachen vor.
  4. milestone_template ist in beiden Sprachen valides JSON mit gleicher Zeilenzahl.
  5. Alle PROMPT_KEYS und BG_PROMPT_KEYS sind in AI_DEFAULTS vorhanden.
  6. BG_PROMPT_KEYS und PROMPT_KEYS überschneiden sich nicht.

Aufruf (aus dem Projektverzeichnis):  python3 tools/check_prompts.py
Exit-Code 0 = konsistent, 1 = Verstoß (Meldung nennt das Problem).
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import config  # noqa: E402


def main():
    errors = []
    presets = config.PROMPT_PRESETS
    keys = set(config.PROMPT_KEYS)

    # 1) Gleiche Keys in beiden Sprachen
    for lang in ('de', 'en'):
        if lang not in presets:
            errors.append(f'PROMPT_PRESETS: Sprache "{lang}" fehlt')
            continue
        missing = keys - set(presets[lang])
        extra = set(presets[lang]) - keys
        for k in sorted(missing):
            errors.append(f'PROMPT_PRESETS["{lang}"]: Key "{k}" fehlt (in PROMPT_KEYS, aber nicht in dieser Sprache)')
        for k in sorted(extra):
            errors.append(f'PROMPT_PRESETS["{lang}"]: Key "{k}" ist nicht in PROMPT_KEYS deklariert')

    # 2) Kein sichtbarer Prompt darf in einer Sprache leer sein
    for lang in ('de', 'en'):
        for k in keys:
            if not (presets.get(lang, {}).get(k) or '').strip():
                errors.append(f'PROMPT_PRESETS["{lang}"]["{k}"] ist leer')

    # 3) Platzhalter-Parität classify_prompt
    for lang in ('de', 'en'):
        val = presets.get(lang, {}).get('classify_prompt', '')
        if '{role_lines}' not in val:
            errors.append(f'classify_prompt ({lang}): Platzhalter "{{role_lines}}" fehlt')

    # 4) milestone_template: valides JSON, gleiche Zeilenzahl in beiden Sprachen
    counts = {}
    for lang in ('de', 'en'):
        raw = presets.get(lang, {}).get('milestone_template', '')
        try:
            rows = json.loads(raw)
            counts[lang] = len(rows)
        except (ValueError, TypeError):
            errors.append(f'milestone_template ({lang}): kein valides JSON')
    if len(counts) == 2 and counts.get('de') != counts.get('en'):
        errors.append(f'milestone_template: unterschiedliche Zeilenzahl (de={counts.get("de")}, en={counts.get("en")})')

    # 5) Alle Keys in AI_DEFAULTS geseedet
    for k in config.PROMPT_KEYS:
        if k not in config.AI_DEFAULTS:
            errors.append(f'AI_DEFAULTS: sichtbarer Prompt-Key "{k}" fehlt (wird nicht geseedet)')
    for k in config.BG_PROMPT_KEYS:
        if k not in config.AI_DEFAULTS:
            errors.append(f'AI_DEFAULTS: Hintergrund-Prompt-Key "{k}" fehlt (wird nicht geseedet)')
    if 'prompt_language' not in config.AI_DEFAULTS:
        errors.append('AI_DEFAULTS: "prompt_language" fehlt')

    # 6) BG_PROMPT_KEYS und PROMPT_KEYS disjunkt
    overlap = set(config.BG_PROMPT_KEYS) & keys
    for k in sorted(overlap):
        errors.append(f'Key "{k}" ist sowohl Hintergrund- als auch sichtbarer Prompt')

    if errors:
        print('Prompt-Konsistenz-Check FEHLGESCHLAGEN:')
        for e in errors:
            print(f'  ✗ {e}')
        return 1
    print(f'Prompt-Konsistenz-Check OK — {len(keys)} sichtbare Prompts (de+en), '
          f'{len(config.BG_PROMPT_KEYS)} Hintergrund-Prompts (en).')
    return 0


if __name__ == '__main__':
    sys.exit(main())
