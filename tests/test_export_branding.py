# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Excel-Export: Logo/Firmenname im Kopf, Druck-Layout, Fußzeile."""
from tests import _helpers  # noqa: F401  (setzt DATA_DIR vor den Imports)

import base64
import unittest
from io import BytesIO

from openpyxl import load_workbook
from PIL import Image

import export_xlsx


def _logo(w=600, h=200):
    buf = BytesIO()
    Image.new('RGBA', (w, h), (10, 120, 212, 255)).save(buf, 'PNG')
    return 'data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode()


def _board(**kw):
    data = export_xlsx.board_xlsx([], [], '', **kw)
    return load_workbook(BytesIO(data))['Aufgaben']


class ExportBranding(unittest.TestCase):
    def test_print_layout_and_footer(self):
        ws = _board()
        self.assertTrue(ws.sheet_properties.pageSetUpPr.fitToPage)
        self.assertEqual(ws.oddFooter.right.text, 'Plan and Dispatch AI')

    def test_logo_keeps_full_resolution(self):
        ws = _board(logo=_logo())
        self.assertEqual(len(ws._images), 1)
        self.assertEqual(ws._images[0].width, 600)      # volle Pixel im Bild
        self.assertIsNone(ws['K1'].value)

    def test_name_only_without_logo(self):
        ws = _board(company_name='Muster GmbH')
        self.assertEqual(ws['K1'].value, 'Muster GmbH')
        ws = _board(logo=_logo(), company_name='Muster GmbH')
        self.assertIsNone(ws['K1'].value)


if __name__ == '__main__':
    unittest.main()
