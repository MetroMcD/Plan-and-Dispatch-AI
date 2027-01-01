# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""HTML-Shells ausliefern mit Cache-Busting.

An jede lokale /static/*.js|*.css-URL wird `?v=<APP_VERSION>` gehängt. Ändert sich
die Version (bei jedem Release hochzählen, siehe config.APP_VERSION), ist die URL
neu → der Browser lädt garantiert frisches JS/CSS und nicht die alte Cache-Kopie.
Zusammen mit dem no-store-Header (app.py) sind Stale-Cache-Probleme damit erledigt.
"""
import re
from pathlib import Path

from flask import Response

from config import APP_VERSION

PAGES_DIR = Path(__file__).parent / 'pages'
_ASSET_RE = re.compile(r'(/static/[\w./-]+\.(?:js|css))"')


def render_page(filename):
    html = (PAGES_DIR / filename).read_text(encoding='utf-8')
    html = _ASSET_RE.sub(lambda m: f'{m.group(1)}?v={APP_VERSION}"', html)
    return Response(html, mimetype='text/html')
