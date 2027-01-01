#!/usr/bin/env python3
# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests Hilfe-Bot: Abschnitts-Zerlegung, Kontext-Boost, Route (KI an/aus), Zugriff, Eingabegrenzen."""
import unittest
from unittest import mock

from tests import _helpers
from tests._helpers import admin_client, client_for, make_user
import ai_classifier
import helpkb
import routes

MD = """# Titel
Vorspann
<!-- help: a.one -->
## 1. Eins
Text über Datensicherung und Wiederherstellung.
### Unter eins
Kind ohne eigenen Anker.
<!-- help: b.two -->
## 2. Zwei
Text über **Auslastung** und [Kapazität](x.md).
"""


class Parse(unittest.TestCase):
    def test_chunks_and_key_inheritance(self):
        ch = {c['heading']: c for c in helpkb.parse(MD, 'doc', 'de')}
        self.assertEqual(ch['1. Eins']['key'], 'a.one')
        self.assertEqual(ch['Unter eins']['key'], 'a.one')       # ### erbt vom ##
        self.assertEqual(ch['2. Zwei']['key'], 'b.two')
        self.assertNotIn('**', ch['2. Zwei']['text'])
        self.assertIn('Kapazität', ch['2. Zwei']['text'])
        self.assertEqual(ch['2. Zwei']['anchor'], '2-zwei')

    def test_slug_matches_viewer(self):
        self.assertEqual(helpkb.slug('Hilfe-Assistent (runder ?-Knopf unten links)'),
                         'hilfe-assistent-runder--knopf-unten-links')
        self.assertEqual(helpkb.slug('Teams & Standorte'), 'teams--standorte')


class Search(unittest.TestCase):
    def test_real_manual_has_both_languages_and_keys(self):
        for lang in ('de', 'en'):
            self.assertGreater(len(helpkb.load()[lang]), 30)
        self.assertIn('admin.backup', helpkb.keys('de'))
        self.assertEqual(helpkb.keys('de'), helpkb.keys('en'))

    def test_context_boost_prefers_matching_section(self):
        hits = helpkb.search('Was ist das hier?', 'view.workload', 'de')
        self.assertEqual(hits[0]['key'], 'view.workload')
        hits = helpkb.search('sicherung extern kopie', 'admin.backup', 'de')
        self.assertTrue(hits[0]['key'].startswith('admin.backup'))

    def test_titles_are_readable(self):
        t = helpkb.titles('de')
        self.assertEqual(t['view.workload'], 'Auslastung')
        self.assertFalse(t['modal.task'][0].isdigit())            # führende Nummer entfernt
        self.assertEqual(set(t), helpkb.keys('de'))

    def test_synonym_and_plural_stem(self):
        top = helpkb.search('Wie funktioniert Wiederherstellung?', 'admin.backup', 'de')[0]
        self.assertTrue(top['key'].startswith('admin.backup'))
        self.assertEqual(helpkb.search('Was bedeuten die Farben?', 'view.workload', 'de')[0]['key'], 'view.workload')

    def test_no_match_returns_empty(self):
        self.assertEqual(helpkb.search('xqzvw', '', 'de'), [])


class Route(unittest.TestCase):
    def setUp(self):
        _helpers.get_app()
        routes._help_calls.clear()          # Limit je Test frisch
        self.c = admin_client()

    def test_requires_login(self):
        anon = _helpers.get_app().test_client()
        self.assertEqual(anon.post('/api/help/ask', json={'question': 'x'}).status_code, 401)

    def test_context_route_returns_titles(self):
        d = self.c.get('/api/help/context?lang=en').get_json()
        self.assertEqual(d['titles']['view.workload'], 'Workload')
        self.assertTrue(d['version'])
        anon = _helpers.get_app().test_client()
        self.assertEqual(anon.get('/api/help/context').status_code, 401)

    def test_answer_carries_context_title(self):
        with mock.patch.object(ai_classifier, '_lm_post', side_effect=ai_classifier.AIDisabledError()):
            d = self.c.post('/api/help/ask', json={'question': 'Farben', 'context': 'view.workload', 'lang': 'de'}).get_json()
        self.assertEqual(d['context_title'], 'Auslastung')

    def test_answer_language_follows_ui_language(self):
        seen = {}
        def fake(system, user, n, **_kw):
            seen['s'] = system
            return 'ok'
        with mock.patch.object(ai_classifier, '_lm_post', fake):
            self.c.post('/api/help/ask', json={'question': 'HubSpot', 'context': 'admin.hubspot', 'lang': 'de'})
            self.assertIn('Reply in German.', seen['s'])
            self.c.post('/api/help/ask', json={'question': 'HubSpot', 'context': 'admin.hubspot', 'lang': 'en'})
            self.assertIn('Reply in English.', seen['s'])

    def test_english_and_german_find_the_same_section(self):
        for lang, q in (('de', 'Wie verbinde ich HubSpot?'), ('en', 'How do I connect HubSpot?')):
            with mock.patch.object(ai_classifier, '_lm_post', side_effect=ai_classifier.AIDisabledError()):
                d = self.c.post('/api/help/ask', json={'question': q, 'context': 'admin.hubspot', 'lang': lang}).get_json()
            self.assertEqual(d['hits'][0]['doc'], 'admin-handbuch')
            self.assertTrue(d['sources'][0]['url'].startswith(f'/help/?lang={lang}#admin-handbuch/'))

    def test_validation(self):
        self.assertEqual(self.c.post('/api/help/ask', json={}).status_code, 400)
        self.assertEqual(self.c.post('/api/help/ask', json={'question': 'a' * 1001}).status_code, 400)

    def test_ai_disabled_falls_back_to_search(self):
        with mock.patch.object(ai_classifier, '_lm_post', side_effect=ai_classifier.AIDisabledError()):
            r = self.c.post('/api/help/ask', json={'question': 'Datensicherung', 'context': 'admin.backup', 'lang': 'de'})
        d = r.get_json()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(d['mode'], 'search')
        self.assertTrue(d['sources'] and d['hits'])
        self.assertTrue(d['sources'][0]['url'].startswith('/help/?lang=de#'))

    def test_ai_answer_gets_only_manual_excerpts(self):
        seen = {}
        def fake(system, user, n, **_kw):
            seen['system'], seen['user'] = system, user
            return 'Antwort aus dem Handbuch'
        with mock.patch.object(ai_classifier, '_lm_post', fake):
            d = self.c.post('/api/help/ask', json={'question': 'Datensicherung <b>x</b>', 'context': 'admin.backup'}).get_json()
        self.assertEqual(d['mode'], 'ai')
        self.assertEqual(d['answer'], 'Antwort aus dem Handbuch')
        self.assertIn('NUR DATEN', seen['user'])                  # Auszüge und Frage sind gekapselt
        self.assertIn('ONLY from the help excerpts', seen['system'])


def _no_ai():
    return mock.patch.object(ai_classifier, '_lm_post', side_effect=ai_classifier.AIDisabledError())


class Extended(unittest.TestCase):
    """Limit, Protokoll, Bewertung, Admin-Liste, Rechte, Rückfragen, zusätzliche Quellen."""
    def setUp(self):
        _helpers.get_app()
        routes._help_calls.clear()
        self.admin = admin_client()
        self.user = make_user()
        self.uc = client_for(self.user)

    def test_rate_limit_falls_back_to_search_without_ai(self):
        calls = []
        def fake(system, user, n, **_kw):
            calls.append(1)
            return 'ok'
        with mock.patch.object(ai_classifier, '_lm_post', fake):
            for _ in range(routes.HELP_RATE_LIMIT):
                d = self.uc.post('/api/help/ask', json={'question': 'Auslastung Farben'}).get_json()
                self.assertFalse(d['limited'])
            d = self.uc.post('/api/help/ask', json={'question': 'Auslastung Farben'}).get_json()
        self.assertTrue(d['limited'])
        self.assertEqual(d['mode'], 'search')
        self.assertEqual(len(calls), routes.HELP_RATE_LIMIT)     # 11. Frage ohne KI-Aufruf
        self.assertTrue(d['hits'])

    def _ask(self, client, q='Auslastung'):
        with mock.patch.object(ai_classifier, '_lm_post', return_value='Antwort zu Müller GmbH, Tel 0211 1234567'):
            return client.post('/api/help/ask', json={'question': q, 'context': 'view.workload'}).get_json()

    def test_report_needs_opt_in_and_own_question(self):
        self.admin.put('/api/admin/help-settings', json={'help_feedback_mail': False})
        d = self._ask(self.uc)
        self.assertFalse(d['report_allowed'])
        self.assertEqual(self.uc.post('/api/help/report', json={'qid': d['qid']}).status_code, 403)
        self.admin.put('/api/admin/help-settings', json={'help_feedback_mail': True})
        d = self._ask(self.uc)
        self.assertTrue(d['report_allowed'])
        self.assertEqual(self.admin.post('/api/help/report', json={'qid': d['qid']}).status_code, 404)
        self.assertEqual(self.uc.post('/api/help/report', json={'qid': 'x'}).status_code, 400)
        r = self.uc.post('/api/help/report', json={'qid': d['qid']})
        self.assertEqual(r.status_code, 200)
        gaps = self.admin.get('/api/admin/help-questions').get_json()
        self.assertIn(d['qid'], [x['id'] for x in gaps['rows'] if x['reported']])
        self.assertGreaterEqual(gaps['stats']['reported'], 1)

    def test_report_mail_content_redacted_and_capped(self):
        from urllib.parse import unquote, urlparse, parse_qs
        import config
        self.admin.put('/api/admin/help-settings', json={'help_feedback_mail': True})
        self.admin.post('/api/customers', json={'name': 'Müller GmbH'})
        d = self._ask(self.uc, 'Auslastung bei Müller GmbH, max@kunde.de, #ID.000.111.222# ' + 'x' * 900)
        url = self.uc.post('/api/help/report', json={'qid': d['qid']}).get_json()['mailto']
        u = urlparse(url)
        self.assertEqual(u.path, config.HELP_FEEDBACK_EMAIL)
        q = parse_qs(u.query)
        self.assertIn('Hilfe unklar', q['subject'][0])
        body = q['body'][0]
        self.assertIn('--- PND-HELP-FEEDBACK v1 ---', body)
        self.assertIn('context: view.workload', body)
        for leak in ('Müller GmbH', 'max@kunde.de', '#ID.000.111.222#', '0211 1234567'):
            self.assertNotIn(leak, body)
        self.assertIn('[Kunde]', body)
        qline = [l for l in body.splitlines() if l.startswith('question: ')][0]
        self.assertLessEqual(len(qline), len('question: ') + helpkb.REPORT_Q_MAX + 2)
        self.assertLess(len(url), 6000)

    def test_redact_keeps_dates_and_versions(self):
        out = helpkb.redact('am 2026-10-23 bzw. 23.10.2026 in Version 2.162, Herr Schmidt',
                            persons=['Schmidt'])
        self.assertIn('2026-10-23', out)
        self.assertIn('23.10.2026', out)
        self.assertIn('2.162', out)
        self.assertIn('[Person]', out)

    def test_help_settings_admin_only(self):
        self.assertEqual(self.uc.get('/api/admin/help-settings').status_code, 403)
        self.assertEqual(self.uc.put('/api/admin/help-settings', json={'help_feedback_mail': True}).status_code, 403)

    def test_not_in_manual_marker_marks_gap_and_is_stripped(self):
        with mock.patch.object(ai_classifier, '_lm_post', return_value=helpkb.NOT_IN_MANUAL + ' Steht nicht drin.'):
            d = self.uc.post('/api/help/ask', json={'question': 'Auslastung Wetter'}).get_json()
        self.assertEqual(d['answer'], 'Steht nicht drin.')
        self.assertTrue(d['unanswered'])
        rows = self.admin.get('/api/admin/help-questions').get_json()['rows']
        self.assertIn(d['qid'], [r['id'] for r in rows])

    def test_admin_list_is_admin_only_and_clearable(self):
        self.assertEqual(self.uc.get('/api/admin/help-questions').status_code, 403)
        with _no_ai():
            self.uc.post('/api/help/ask', json={'question': 'xqzvw'})
        self.assertTrue(self.admin.get('/api/admin/help-questions').get_json()['rows'])
        self.assertEqual(self.admin.delete('/api/admin/help-questions').status_code, 200)
        self.assertEqual(self.admin.get('/api/admin/help-questions').get_json()['stats']['total'], 0)

    def test_non_admin_downranks_and_flags_admin_content(self):
        q = 'HubSpot Token einrichten'
        admin_hits = helpkb.search(q, '', 'de', is_admin=True)
        user_hits = helpkb.search(q, '', 'de', is_admin=False)
        self.assertGreater(admin_hits[0]['score'], user_hits[0]['score'])
        seen = {}
        def fake(system, user, n, **_kw):
            seen['s'] = system
            return 'ok'
        with mock.patch.object(ai_classifier, '_lm_post', fake):
            d = self.uc.post('/api/help/ask', json={'question': q}).get_json()
        self.assertIn('NOT an administrator', seen['s'])
        self.assertTrue(any(s['admin'] for s in d['sources']))

    def test_follow_up_sends_previous_exchange(self):
        seen = {}
        def fake(system, user, n, **_kw):
            seen['u'] = user
            return 'ok'
        hist = [{'q': 'Wie verbinde ich HubSpot?', 'a': 'Unter Admin → Schnittstellen.'}]
        with mock.patch.object(ai_classifier, '_lm_post', fake):
            d = self.admin.post('/api/help/ask', json={'question': 'Und der Token?', 'history': hist}).get_json()
        self.assertIn('Vorheriger Austausch', seen['u'])
        self.assertIn('Wie verbinde ich HubSpot?', seen['u'])
        self.assertTrue(any('HubSpot' in s['heading'] for s in d['sources']))   # Vorfrage steuert die Suche

    def test_extra_sources_install_and_mcp(self):
        top = helpkb.search('Wie richte ich den MCP-Server ein?', '', 'de')[0]
        self.assertEqual(top['doc'], 'mcp')
        self.assertEqual(helpkb.search('How do I update to a new version?', '', 'en')[0]['doc'], 'install')
        self.assertEqual(helpkb._source(top)['url'], '')            # keine Online-Hilfe-Seite


class FindAndOpen(unittest.TestCase):
    """Absatzsuche, Komposita/Tippfehler, Kontextfragen, Themen und Abschnitte aufrufen."""
    def setUp(self):
        _helpers.get_app()
        routes._help_calls.clear()
        self.admin = admin_client()
        self.uc = client_for(make_user())

    def test_gap_next_step_excerpt_reaches_the_ai(self):
        # Betriebslücke: die Antwort steht weit hinten im langen Aufgabendialog-Abschnitt
        seen = {}
        def fake(system, user, n, **_kw):
            seen['u'] = user
            return 'ok'
        with mock.patch.object(ai_classifier, '_lm_post', fake):
            helpkb.answer('wie ändere ich den nächsten Schritt', 'modal.task', 'de')
        self.assertIn('Ändern: einfach ins Feld klicken', seen['u'])

    def test_gap_vague_context_question_opens_the_view(self):
        # Betriebslücke: „Was macht das hier?" in der Soll/Ist-Ansicht
        with _no_ai():
            r = helpkb.answer('was macht das den hier?', 'view.sollist', 'de')
        self.assertEqual(r['sources'][0]['key'], 'view.sollist')
        self.assertFalse(r['unanswered'])
        self.assertEqual(helpkb.search('what does this view do', 'view.workload', 'en')[0]['key'], 'view.workload')

    def test_long_section_excerpt_picks_matching_paragraph(self):
        # Ein Absatz hinter der Längengrenze eines langen Abschnitts erreicht trotzdem die KI
        long = [c for c in helpkb.load()['de'] if len(c['text']) > helpkb._CHUNK_CHARS + 500]
        self.assertTrue(long)
        for sec in long:
            late = max(sec['passages'], key=lambda p: sec['text'].find(p['text'][:40]))
            if sec['text'].find(late['text'][:40]) < helpkb._CHUNK_CHARS or len(late['words']) < 4:
                continue
            ex = helpkb.excerpt(sec, ' '.join(late['words'][-6:]))
            self.assertIn(late['text'][:40], ex, sec['heading'])
            self.assertLessEqual(len(ex), helpkb._CHUNK_CHARS + 20)

    def test_compound_and_typo(self):
        self.assertEqual(helpkb.search('Was bedeutet der rote Punkt an der Gruppe?', '', 'de')[0]['heading'],
                         'Spaltengruppen')
        # Tippfehler im Wortstamm („Kalnder") → nächste Schreibweise aus dem Handbuch
        self.assertIn(('s', 'kalen', helpkb.FUZZY_WEIGHT), helpkb._query_terms('Kalnder abonnieren', 'de'))
        top = helpkb.search('Kalnder abonnieren', '', 'de', is_admin=False)[0]
        self.assertIn('Benutzereinstellungen', top['heading'])
        # sehr häufige Wörter werden nicht in Komposita aufgelöst („Aufgabe" ≠ „Unteraufgaben")
        terms = helpkb._query_terms('Aufgabe verschieben', 'de')
        self.assertNotIn(('w', 'unteraufgaben', helpkb.COMPOUND_WEIGHT), terms)

    def test_topics_question_lists_topics_without_ai(self):
        with mock.patch.object(ai_classifier, '_lm_post', side_effect=AssertionError('keine KI')):
            r = helpkb.answer('Welche Hilfethemen gibt es?', '', 'de')
            self.assertEqual(r['mode'], 'topics')
            self.assertGreater(len(r['topics']), 20)
            r = helpkb.answer('Themen zu Abwesenheit', '', 'de')
        self.assertEqual(r['mode'], 'topics')
        self.assertTrue(any('Abwesenheit' in t['heading'] for t in r['topics'][:3]))
        self.assertTrue(all(t['anchor'] and t['doc_label'] for t in r['topics']))

    def test_topics_route(self):
        anon = _helpers.get_app().test_client()
        self.assertEqual(anon.get('/api/help/topics').status_code, 401)
        tp = self.uc.get('/api/help/topics?lang=en').get_json()['topics']
        docs = {t['doc'] for t in tp}
        self.assertTrue({'user-handbuch', 'admin-handbuch', 'install', 'api-ingest'} <= docs)
        self.assertTrue(all(t['admin'] for t in tp if t['doc'] == 'admin-handbuch'))
        self.assertFalse(any(t['admin'] for t in tp if t['doc'] == 'user-handbuch'))

    def test_section_route(self):
        d = self.uc.get('/api/help/section?lang=de&doc=user-handbuch&anchor=spaltengruppen').get_json()
        self.assertEqual(d['heading'], 'Spaltengruppen')
        self.assertIn('Umschalt+Klick', d['md'])
        self.assertTrue(d['url'].endswith('#user-handbuch/spaltengruppen'))
        self.assertNotIn('![', d['md'])                                       # Bilder entfallen
        for bad in ('doc=../config&anchor=x', 'doc=user-handbuch&anchor=gibtsnicht', 'doc=&anchor='):
            self.assertEqual(self.uc.get('/api/help/section?' + bad).status_code, 404)
        anon = _helpers.get_app().test_client()
        self.assertEqual(anon.get('/api/help/section?doc=user-handbuch&anchor=spaltengruppen').status_code, 401)

    def test_section_includes_subsections_and_rewrites_links(self):
        s = helpkb.section('de', 'user-handbuch', '4-der-aufgaben-dialog-jedes-feld')
        self.assertIn('### Budgetverlauf, Notizen und Nächster Schritt', s['md'])
        self.assertIn('](help:user-handbuch/6-zeiterfassung)', s['md'])          # interner Link → aufrufbar
        self.assertNotIn('.md#', s['md'])

    def test_extra_reference_docs_are_searchable(self):
        self.assertEqual(helpkb.search('Outlook Add-in Bearer Token API', '', 'de')[0]['doc'] in
                         ('outlook-api', 'admin-handbuch'), True)
        self.assertIn('api-ingest', [h['doc'] for h in helpkb.search('X-API-Key Ingest Feldliste', '', 'de')])


class Hardening(unittest.TestCase):
    """Doppelte Überschriften, .en.md-Links, Themenerkennung, Limit, Auszüge, DE-only, Treffer-Probe."""
    def setUp(self):
        _helpers.get_app()
        routes._help_calls.clear()
        self.uc = client_for(make_user())

    def test_duplicate_headings_are_numbered_like_github(self):
        md = '## Tickets\n### Response\nerste\n## Kunden\n### Response\nzweite\n'
        anchors = [c['anchor'] for c in helpkb.parse(md, 'x', 'de')]
        self.assertEqual(anchors, ['tickets', 'response', 'kunden', 'response-1'])
        self.assertEqual(helpkb.slug('A & b', {}), 'a--b')
        # echter Fall: API_INGEST.md hat zweimal „Response"
        first = helpkb.section('de', 'api-ingest', 'response')
        second = helpkb.section('de', 'api-ingest', 'response-1')
        self.assertTrue(first and second)
        self.assertNotEqual(first['md'], second['md'])

    def test_en_md_links_become_openable(self):
        mds = [helpkb.section('en', c['doc'], c['anchor'])['md'] for c in helpkb.load()['en'] if c['doc'] in helpkb.DOCS]
        joined = '\n'.join(mds)
        self.assertNotIn('.en.md#', joined)
        self.assertIn('](help:user-handbuch/target-date-risk-and-progress)', joined)

    def test_topic_detection(self):
        for q in ('Welche Hilfethemen gibt es?', 'Themen zu Abwesenheit', 'What topics are there?',
                  'topics about backup', 'Inhaltsverzeichnis'):
            self.assertTrue(helpkb.is_topic_question(q), q)
        for q in ('Wie exportiere ich kritische Themen?', 'Was bedeutet das Thema Budget in der Auswertung genau?'):
            self.assertFalse(helpkb.is_topic_question(q), q)
        self.assertEqual(helpkb._topic_query('What topics are there?'), (True, ''))

    def test_topic_question_is_free_and_no_gap(self):
        with mock.patch.object(ai_classifier, '_lm_post', return_value='ok'):
            for _ in range(routes.HELP_RATE_LIMIT):
                self.uc.post('/api/help/ask', json={'question': 'Auslastung'})
            d = self.uc.post('/api/help/ask', json={'question': 'Welche Hilfethemen gibt es?'}).get_json()
        self.assertEqual(d['mode'], 'topics')
        self.assertFalse(d['limited'])
        self.assertFalse(d['unanswered'])
        self.assertEqual(helpkb.answer('Themen zu xqzvw', '', 'de')['unanswered'], False)

    def test_excerpt_never_empty(self):
        for c in helpkb.load()['de']:
            if not c['passages']:
                continue
            ex = helpkb.excerpt(c, 'Spalten', 400, intro=0)
            self.assertTrue(ex.strip(' …'), c['heading'])
            self.assertLessEqual(len(ex), 402, c['heading'])

    def test_all_reference_docs_exist_in_english(self):
        # Alle Schnittstellen-Referenzen gibt es auf Englisch: kein „(DE)“-Etikett, kein Abwerten
        for doc in ('mcp', 'api-ingest', 'outlook-api', 'install'):
            en = [t for t in helpkb.topics('en') if t['doc'] == doc]
            self.assertTrue(en, doc)
            self.assertFalse(any(t['de_only'] or t['doc_label'].endswith('(DE)') for t in en), doc)
            self.assertEqual(len(en), len([t for t in helpkb.topics('de') if t['doc'] == doc]), doc)
        self.assertFalse(any(t['de_only'] for t in helpkb.topics('de')))

    def test_german_only_mechanism_marks_and_downranks(self):
        # Gibt es zu einer Quelle nur die deutsche Datei (Paar x, x), erscheint sie in EN mit „(DE)“
        from unittest import mock as _m
        pair = {'install': ('INSTALL.md', 'INSTALL.en.md'), 'mcp': ('MCP.md', 'MCP.md')}
        with _m.patch.dict(helpkb.EXTRA_DOCS, pair, clear=False):
            helpkb._cache['sig'] = None                      # Neuladen erzwingen
            helpkb._cache['checked'] = float('-inf')
            en = [t for t in helpkb.topics('en') if t['doc'] == 'mcp']
            self.assertTrue(en and all(t['de_only'] and t['doc_label'].endswith('(DE)') for t in en))
        helpkb._cache['sig'] = None
        helpkb._cache['checked'] = float('-inf')
        self.assertFalse(any(t['de_only'] for t in helpkb.topics('en')))

    def test_topics_admin_last_for_non_admins(self):
        d = self.uc.get('/api/help/topics?lang=de').get_json()
        self.assertFalse(d['is_admin'])
        flags = [t['admin'] for t in d['topics']]
        self.assertIn(True, flags)
        self.assertEqual(flags, sorted(flags))                       # erst Benutzer-, dann Admin-Themen
        a = admin_client().get('/api/help/topics?lang=de').get_json()
        self.assertTrue(a['is_admin'])
        self.assertNotEqual([t['admin'] for t in a['topics']], sorted(t['admin'] for t in a['topics']))

    def test_api_doc_language(self):
        c = admin_client()
        en = c.get('/api/admin/api-doc?lang=en').get_json()
        de = c.get('/api/admin/api-doc?lang=de').get_json()
        self.assertEqual((en['lang'], de['lang']), ('en', 'de'))
        self.assertIn('Ingest API', en['markdown'][:80])
        self.assertIn('Ingest-API', de['markdown'][:80])
        self.assertEqual(c.get('/api/admin/api-doc').get_json()['lang'], 'de')          # ohne Angabe: deutsch
        self.assertIn('API_INGEST.en.md', c.get('/api/admin/api-doc?download=1&lang=en').headers['Content-Disposition'])
        self.assertEqual(self.uc.get('/api/admin/api-doc?lang=en').status_code, 403)    # nur Admins

    def test_section_marks_matching_paragraph(self):
        s = helpkb.section('de', 'user-handbuch', '4-der-aufgaben-dialog-jedes-feld', 'nächsten Schritt ändern')
        self.assertTrue(s['match'].startswith('Nächster Schritt'), s['match'])
        self.assertEqual(helpkb.section('de', 'user-handbuch', '4-der-aufgaben-dialog-jedes-feld')['match'], '')
        d = self.uc.get('/api/help/section?lang=de&doc=user-handbuch&anchor=spaltengruppen&q=roter Punkt').get_json()
        self.assertIn('roter Punkt', d['match'] + ' ' + d['md'])
        self.assertTrue(d['match'])

    def test_unrelated_short_question_does_not_drag_previous_one(self):
        seen = []
        real = helpkb.search
        def spy(q, *a, **k):
            seen.append(q)
            return real(q, *a, **k)
        hist = [{'q': 'Wie verbinde ich HubSpot?', 'a': 'Admin → Schnittstellen.'}]
        with _no_ai(), mock.patch.object(helpkb, 'search', spy):
            helpkb.answer('Was ist Sollist?', '', 'de', history=hist)
            helpkb.answer('Und der Token?', '', 'de', history=hist)
        self.assertNotIn('HubSpot', seen[0])
        self.assertIn('HubSpot', seen[1])


if __name__ == '__main__':
    unittest.main()
