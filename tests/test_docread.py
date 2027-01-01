# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""docread: jedes Format, Anlagen, defekte und feindliche Dateien."""
import importlib.util
import unittest
from unittest import mock

from tests import _helpers as h  # noqa: F401
from tests import _samples as s

import config
import docread

_need = lambda m: unittest.skipUnless(importlib.util.find_spec(m), f'{m} nicht installiert')


def one(name, data):
    return docread.read(name, data)[0]


class Formats(unittest.TestCase):
    @_need('pypdf')
    def test_pdf_pages(self):
        r = one('a.pdf', s.pdf([['Position 1', 'Installation 16 Std'], ['Schulung 8 Std']]))
        self.assertEqual([p['page'] for p in r['parts']], [1, 2])
        self.assertIn('Installation 16 Std', r['parts'][0]['text'])
        self.assertIn('Schulung', r['parts'][1]['text'])

    @_need('pypdf')
    def test_encrypted_and_scanned_pdf(self):
        self.assertEqual(one('a.pdf', s.encrypted_pdf([['x']]))['error'], 'encrypted')
        self.assertEqual(one('a.pdf', s.pdf([[]]))['error'], 'no_text')

    @_need('defusedxml')
    def test_docx_with_table(self):
        r = one('a.docx', s.docx(['Angebot'], [['1', 'Installation', '16 Std']]))
        self.assertIn('1 | Installation | 16 Std', r['parts'][0]['text'])

    def test_xlsx(self):
        r = one('a.xlsx', s.xlsx([['Pos', 'Leistung', 'Std'], [1, 'Installation', 16.5]]))
        self.assertIn('1 | Installation | 16,5', r['parts'][0]['text'])

    def test_text_cp1252(self):
        self.assertIn('Prüfung', one('a.txt', 'Prüfung'.encode('cp1252'))['parts'][0]['text'])

    def test_html_mail_drops_scripts_and_links(self):
        r = one('a.eml', s.eml(html='<html><head><style>p{}</style></head><body><p>Bitte <b>bis</b> Freitag</p>'
                                    '<script>boese()</script><img src="http://x.example/t.gif"></body></html>'))
        text = r['parts'][0]['text']
        self.assertIn('Bitte bis Freitag', text)
        self.assertNotIn('boese', text)
        self.assertNotIn('x.example', text)

    def test_eml_with_attachment_and_nested_mail(self):
        inner = __import__('email').message_from_bytes(
            s.eml('Innen', 'Innentext', attachments=[('tief.txt', b'Tiefer Inhalt')]),
            policy=__import__('email').policy.default)
        out = docread.read('a.eml', s.eml('Aussen', 'Text', attachments=[('../../x/a.docx', s.docx(['Angebot']))],
                                          inner=inner))
        self.assertEqual([o['kind'] for o in out], ['eml', 'docx', 'eml', 'text'])
        self.assertEqual([o['parent'] for o in out], [None, 0, 0, 2])
        self.assertEqual(out[1]['name'], 'a.docx')          # ohne Pfad
        self.assertEqual(out[0]['meta']['from_addr'], 'anna@kunde.example')
        self.assertTrue(out[0]['meta']['date'].startswith('2026-03-02'))

    @_need('olefile')
    def test_msg_with_attachment_and_embedded_mail(self):
        out = docread.read('a.msg', s.msg('Auftrag', 'Wir beauftragen Sie.', attachments=[('a.txt', b'Anlagentext'.ljust(5000))],
                                          inner={'subject': 'Vorher', 'body': 'Frühere Absprache',
                                                 'attachments': [('b.txt', b'Zweite Anlage'.ljust(5000))]}))
        self.assertEqual([o['kind'] for o in out], ['msg', 'text', 'eml', 'text'])
        self.assertEqual(out[0]['meta']['subject'], 'Auftrag')
        self.assertEqual(out[0]['meta']['from_addr'], 'anna@kunde.example')
        self.assertTrue(out[0]['meta']['date'].startswith('2025-'))
        self.assertIn('Wir beauftragen', out[0]['parts'][0]['text'])
        self.assertIn('Frühere Absprache', out[2]['parts'][0]['text'])
        self.assertIn('Zweite Anlage', out[3]['parts'][0]['text'])


class Hostile(unittest.TestCase):
    def test_type_by_content_not_extension(self):
        self.assertEqual(one('angebot.pdf', b'Nur Text')['kind'], 'text')
        self.assertEqual(one('a.txt', s.docx(['Hallo']))['kind'], 'docx')
        self.assertEqual(one('a.txt', b'MZ\x00\x01\x02')['error'], 'unsupported')
        self.assertEqual(one('a.zip', s.zipped({'x.txt': b'1'}))['error'], 'unsupported')

    def test_damaged_files_never_raise(self):
        for name, data in (('a.pdf', b'%PDF-1.4 kaputt'), ('a.docx', b'PK\x03\x04kaputt'),
                           ('a.msg', b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1' + b'x' * 600), ('a', b'')):
            self.assertTrue(one(name, data)['error'], name)

    @_need('defusedxml')
    def test_zip_bomb(self):
        bomb = s.zipped({'word/document.xml': b'0' * (3 * 1024 * 1024)})
        with mock.patch.object(config, 'MAX_UNZIPPED_BYTES', 1024 * 1024):
            self.assertEqual(one('a.docx', bomb)['error'], 'too_large')

    @_need('defusedxml')
    def test_xml_entities_are_refused(self):
        xml = (b'<!DOCTYPE d [<!ENTITY a "aaaa">]><w:document xmlns:w="http://schemas.openxmlformats.org/'
               b'wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>&a;</w:t></w:r></w:p></w:body></w:document>')
        self.assertEqual(one('a.docx', s.zipped({'word/document.xml': xml}))['error'], 'damaged')

    def test_limits_depth_count_text(self):
        data = b'Kern'
        for _ in range(7):
            data = s.eml('x', 'y', attachments=[('m.eml', data)])
        self.assertLessEqual(len(docread.read('a.eml', data)), docread.MAX_DEPTH + 1)
        with mock.patch.object(docread, 'MAX_FILES', 3):
            out = docread.read('a.eml', s.eml('x', 'y', attachments=[(f'{i}.txt', b'abc') for i in range(9)]))
        self.assertEqual(len(out), 3)
        self.assertEqual(out[0]['error'], 'limit')
        with mock.patch.object(docread, 'MAX_TEXT', 100):
            r = one('a.txt', b'a' * 500)
        self.assertEqual(len(r['parts'][0]['text']), 100)
        self.assertTrue(r['meta']['truncated'])


class Thread(unittest.TestCase):
    def test_quoted_history_appears_once(self):
        first = 'Bitte liefern Sie die Schnittstelle zum Webshop bis Ende März.\nGruss'
        second = 'Ja, passt.\n\n> Bitte liefern Sie die Schnittstelle zum Webshop bis Ende März.'
        a, b = docread.dedupe_thread([first, second])
        self.assertIn('Webshop', a)
        self.assertNotIn('Webshop', b)
        self.assertIn('Ja, passt.', b)


if __name__ == '__main__':
    unittest.main()
