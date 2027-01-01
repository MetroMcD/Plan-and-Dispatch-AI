# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Kundenname im Mailtext: wörtlich, ohne Rechtsform, und wann bewusst nicht."""
import unittest

from tests import _helpers  # noqa: F401  (setzt DATA_DIR vor dem App-Import)
import customer_match


def find(text, *names):
    return customer_match.find_customer_in_text(text, [{'name': n} for n in names])


class CustomerInText(unittest.TestCase):
    HM = 'Mustermann Motorenwerke GmbH'

    def test_legal_form_missing_in_mail(self):
        self.assertEqual(find('Sabine Krüger\nLeitung IT\nMustermann Motorenwerke', self.HM, 'Acme AG'), self.HM)
        co = 'Mustermann Motorenwerke GmbH & Co. KG'
        self.assertEqual(find('Gruß, Mustermann Motorenwerke GmbH', co), co)

    def test_spelling_and_line_break(self):
        self.assertEqual(find('von Mustermann\r\nMotorenwerke, Kassel', self.HM), self.HM)
        self.assertEqual(find('Mueller Bau Kassel', 'Müller-Bau Kassel AG'), 'Müller-Bau Kassel AG')

    def test_other_legal_form_is_another_company(self):
        self.assertEqual(find('Mustermann Motorenwerke AG', self.HM), '')

    def test_ambiguous_gives_nothing(self):
        self.assertEqual(find('Mustermann Motorenwerke', self.HM, 'Mustermann Motorenwerke AG'), '')

    def test_exact_name_still_wins(self):
        self.assertEqual(find('Mustermann Motorenwerke AG', self.HM, 'Mustermann Motorenwerke AG'),
                         'Mustermann Motorenwerke AG')

    def test_longest_name_wins(self):
        self.assertEqual(find('Nord Bau Service meldet', 'Nord Bau GmbH', 'Nord Bau Service GmbH'),
                         'Nord Bau Service GmbH')

    def test_single_word_needs_the_legal_form(self):
        self.assertEqual(find('unsere Technik streikt, Müller', 'Technik GmbH', 'Müller AG'), '')
        self.assertEqual(find('Müller AG', 'Müller AG'), 'Müller AG')

    def test_word_boundary(self):
        self.assertEqual(find('Mustermann Motorenwerkegruppe', self.HM), '')


if __name__ == '__main__':
    unittest.main()
