# Third-Party Notices

Plan and Dispatch AI is distributed as a Docker image that contains the open-source components listed below. Each component is governed by its own license, not by the license of Plan and Dispatch AI (AGPL-3.0-or-later).

## Python packages

The full license text of every package is included in the image, in the package's `*.dist-info` folder below `/usr/local/lib/python3.12/site-packages/`. The exact versions are shown by `pip list` inside the container.

| Package | License | Source |
|---|---|---|
| bcrypt | Apache-2.0 | [github.com/pyca/bcrypt](https://github.com/pyca/bcrypt) |
| blinker | MIT | [github.com/pallets-eco/blinker](https://github.com/pallets-eco/blinker) |
| certifi | MPL-2.0 | [github.com/certifi/python-certifi](https://github.com/certifi/python-certifi) |
| cffi | MIT-0 | [github.com/python-cffi/cffi](https://github.com/python-cffi/cffi) |
| charset-normalizer | MIT | [github.com/jawah/charset_normalizer](https://github.com/jawah/charset_normalizer) |
| click | BSD-3-Clause | [github.com/pallets/click](https://github.com/pallets/click) |
| cryptography | Apache-2.0 or BSD-3-Clause | [github.com/pyca/cryptography](https://github.com/pyca/cryptography) |
| defusedxml | PSF-2.0 | [github.com/tiran/defusedxml](https://github.com/tiran/defusedxml) |
| et_xmlfile | MIT | [foss.heptapod.net/openpyxl/et_xmlfile](https://foss.heptapod.net/openpyxl/et_xmlfile) |
| Flask | BSD-3-Clause | [github.com/pallets/flask](https://github.com/pallets/flask) |
| gunicorn | MIT | [github.com/benoitc/gunicorn](https://github.com/benoitc/gunicorn) |
| icalendar | BSD-2-Clause | [github.com/collective/icalendar](https://github.com/collective/icalendar) |
| idna | BSD-3-Clause | [github.com/kjd/idna](https://github.com/kjd/idna) |
| invoke | BSD-2-Clause | [github.com/pyinvoke/invoke](https://github.com/pyinvoke/invoke) |
| itsdangerous | BSD-3-Clause | [github.com/pallets/itsdangerous](https://github.com/pallets/itsdangerous) |
| Jinja2 | BSD-3-Clause | [github.com/pallets/jinja](https://github.com/pallets/jinja) |
| MarkupSafe | BSD-3-Clause | [github.com/pallets/markupsafe](https://github.com/pallets/markupsafe) |
| olefile | BSD-2-Clause | [github.com/decalage2/olefile](https://github.com/decalage2/olefile) |
| openpyxl | MIT | [foss.heptapod.net/openpyxl/openpyxl](https://foss.heptapod.net/openpyxl/openpyxl) |
| paramiko | **LGPL-2.1** | [github.com/paramiko/paramiko](https://github.com/paramiko/paramiko) |
| Pillow | MIT-CMU | [github.com/python-pillow/Pillow](https://github.com/python-pillow/Pillow) |
| pip | MIT | [github.com/pypa/pip](https://github.com/pypa/pip) |
| pycparser | BSD-3-Clause | [github.com/eliben/pycparser](https://github.com/eliben/pycparser) |
| PyNaCl | Apache-2.0 | [github.com/pyca/pynacl](https://github.com/pyca/pynacl) |
| pypdf | BSD-3-Clause | [github.com/py-pdf/pypdf](https://github.com/py-pdf/pypdf) |
| python-dateutil | BSD-3-Clause | [github.com/dateutil/dateutil](https://github.com/dateutil/dateutil) |
| recurring-ical-events | **LGPL-3.0-or-later** | [github.com/PyCalendar/recurring-ical-events](https://github.com/PyCalendar/recurring-ical-events) |
| requests | Apache-2.0 | [github.com/psf/requests](https://github.com/psf/requests) |
| segno | BSD-3-Clause | [github.com/heuer/segno](https://github.com/heuer/segno) |
| tzdata | Apache-2.0 | [github.com/python/tzdata](https://github.com/python/tzdata) |
| urllib3 | MIT | [github.com/urllib3/urllib3](https://github.com/urllib3/urllib3) |
| Werkzeug | BSD-3-Clause | [github.com/pallets/werkzeug](https://github.com/pallets/werkzeug) |
| x_wr_timezone | **LGPL-3.0-or-later** | [github.com/pycalendar/x-wr-timezone](https://github.com/pycalendar/x-wr-timezone) |

The packages under the LGPL are used unmodified as separate libraries. You may replace them with your own version inside your copy of the image.

## Python and Linux distribution

- **Python** (runtime): Python Software Foundation License, [docs.python.org/3/license.html](https://docs.python.org/3/license.html)
- **Debian** (base system of the image `python:3.12-slim`): various licenses, including the GNU GPL and LGPL. The license texts are in the image under `/usr/share/doc/*/copyright`, the source code is available at [sources.debian.org](https://sources.debian.org/).

## Icons

Many icons in the user interface come from the Lucide project.

```
ISC License

Copyright (c) 2026 Lucide Icons and Contributors

Permission to use, copy, modify, and/or distribute this software for any
purpose with or without fee is hereby granted, provided that the above
copyright notice and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.

---

The following Lucide icons are derived from the Feather project:

airplay, alert-circle, alert-octagon, alert-triangle, aperture,
arrow-down-circle, arrow-down-left, arrow-down-right, arrow-down,
arrow-left-circle, arrow-left, arrow-right-circle, arrow-right,
arrow-up-circle, arrow-up-left, arrow-up-right, arrow-up, at-sign,
calendar, cast, check, chevron-down, chevron-left, chevron-right,
chevron-up, chevrons-down, chevrons-left, chevrons-right, chevrons-up,
circle, clipboard, clock, code, columns, command, compass,
corner-down-left, corner-down-right, corner-left-down, corner-left-up,
corner-right-down, corner-right-up, corner-up-left, corner-up-right,
crosshair, database, divide-circle, divide-square, dollar-sign,
download, external-link, feather, frown, hash, headphones, help-circle,
info, italic, key, layout, life-buoy, link-2, link, loader, lock,
log-in, log-out, maximize, meh, minimize, minimize-2, minus-circle,
minus-square, minus, monitor, moon, more-horizontal, more-vertical,
move, music, navigation-2, navigation, octagon, pause-circle, percent,
plus-circle, plus-square, plus, power, radio, rss, search, server,
share, shopping-bag, sidebar, smartphone, smile, square, table-2,
tablet, target, terminal, trash-2, trash, triangle, tv, type, upload,
x-circle, x-octagon, x-square, x, zoom-in, zoom-out

The MIT License (MIT) (for the icons listed above)

Copyright (c) 2013-present Cole Bemis

Permission is hereby granted, free of charge, to any person obtaining a
copy
of this software and associated documentation files (the "Software"), to
deal
in the Software without restriction, including without limitation the
rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or
sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included
in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS
OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL
THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING
FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS
IN THE
SOFTWARE.
```

## Not part of the image

- **Office.js** (Microsoft): loaded from Microsoft only when the Outlook add-in is used, under Microsoft's own terms.
- **Caddy** and **cloudflared**: used by some of the supplied Compose files as separate images from their own publishers, under their own licenses.
