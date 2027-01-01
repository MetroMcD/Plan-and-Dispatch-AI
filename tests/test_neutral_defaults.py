# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Neutrale Vorgaben für neue Installationen (Issue #19)."""
from tests import _helpers  # noqa: F401  (setzt DATA_DIR — immer zuerst)

import json
import unittest

import config
import db


def _texts():
    """Alle Texte, die eine frische Installation als Vorgabe bekommt."""
    out = [str(v) for v in config.AI_DEFAULTS.values()]
    for preset in config.PROMPT_PRESETS.values():
        out += [str(v) for v in preset.values()]
    out += [str(v) for v in config.BG_PROMPT_SEEDS.values()]
    out += [json.dumps(t, ensure_ascii=False) for t in (
        config.MILESTONE_TEMPLATE_SEED, config.MILESTONE_TEMPLATE_SEED_EN,
        config.PROJECT_TEMPLATE_GENERAL_SEED, config.PROJECT_TEMPLATE_GENERAL_SEED_EN)]
    out += list(config.TASK_TYPES)
    out.append(config.OUTLOOK_DOMAIN_BLOCKLIST_SEED)
    return out


class NeutralDefaults(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _helpers.get_app()

    def tearDown(self):
        db.set_settings({'classify_prompt': config.PROMPT_PRESETS['de']['classify_prompt']})

    def test_no_sage_in_fresh_defaults(self):
        hits = [t[:80] for t in _texts() if 'sage 100' in t.lower() or 'sage-' in t.lower()
                or 'sage.' in t.lower() or 'Sage' in t]
        self.assertEqual(hits, [])

    def test_existing_prompt_survives_restart(self):
        db.set_settings({'classify_prompt': 'Eigener Prompt {role_lines}'})
        db.init_db()
        self.assertEqual(db.get_settings()['classify_prompt'], 'Eigener Prompt {role_lines}')

    def test_role_placeholder_kept(self):
        for preset in config.PROMPT_PRESETS.values():
            self.assertIn('{role_lines}', preset['classify_prompt'])

    def test_template_names_no_dms_products(self):
        for seed in (config.MILESTONE_TEMPLATE_SEED, config.MILESTONE_TEMPLATE_SEED_EN):
            text = json.dumps(seed, ensure_ascii=False)
            for word in ('ELO', 'DocuWare', 'Mandant'):
                self.assertNotIn(word, text)

    def _migrate(self, template):
        db.set_settings({'milestone_template': json.dumps(template, ensure_ascii=False)})
        with db.get_conn() as conn:
            conn.execute("DELETE FROM settings WHERE key='milestone_texts_neutral'")
            conn.commit()
        db.init_db()
        return json.loads(db.get_settings()['milestone_template'])

    def test_saved_template_gets_neutral_texts(self):
        self.addCleanup(db.set_settings, {'milestone_template': db.get_settings()['milestone_template']})
        old = 'Installation Server und SQL Server, Sage 100 Setup, Mandanten anlegen, ' \
              'Grundeinstellungen, Moduleinrichtung, Customizing.'
        got = self._migrate([
            {'name': 'Eigener Name', 'description': old, 'ai_keywords': 'eigene', 'golive_offset_weeks': 9},
            {'name': '6', 'description': 'Eigener Text mit ELO', 'ai_keywords': '', 'golive_offset_weeks': None}])
        self.assertEqual(got[0], {'name': 'Eigener Name', 'ai_keywords': 'eigene', 'golive_offset_weeks': 9,
                                  'description': config.MILESTONE_TEMPLATE_SEED[4]['description']})
        self.assertEqual(got[1]['description'], 'Eigener Text mit ELO')

    def test_project_milestones_get_neutral_texts(self):
        self.addCleanup(db.set_settings, {'milestone_template': db.get_settings()['milestone_template']})
        old, new = next(iter(config.MILESTONE_TEXT_REPLACEMENTS.items()))
        with db.get_conn() as conn:
            for mid, text in (('mt-alt', old), ('mt-eigen', 'Eigener Text mit ELO')):
                conn.execute('INSERT INTO milestones (id, project_id, name, description) VALUES (?,?,?,?)',
                             (mid, 'P', mid, text))
            conn.commit()
        self._migrate([])
        with db.get_conn() as conn:
            got = dict(conn.execute("SELECT id, description FROM milestones WHERE id LIKE 'mt-%'").fetchall())
            conn.execute("DELETE FROM milestones WHERE id LIKE 'mt-%'")
            conn.commit()
        self.assertEqual(got, {'mt-alt': new, 'mt-eigen': 'Eigener Text mit ELO'})

    def test_replacement_runs_only_once(self):
        self.addCleanup(db.set_settings, {'milestone_template': db.get_settings()['milestone_template']})
        old = next(iter(config.MILESTONE_TEXT_REPLACEMENTS))
        self._migrate([])
        db.set_settings({'milestone_template': json.dumps([{'name': 'x', 'description': old}])})
        db.init_db()
        self.assertEqual(json.loads(db.get_settings()['milestone_template'])[0]['description'], old)


if __name__ == '__main__':
    unittest.main()
