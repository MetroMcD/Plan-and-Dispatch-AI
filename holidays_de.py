# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Gesetzliche Feiertage Deutschlands je Bundesland — Vorbelegung für den Admin-Bereich.

Reine Rechnung, keine Datenquelle und kein Netzwerk: Ostern (Gauß/Meeus) bestimmt die
beweglichen Feiertage, der Rest sind feste Daten. Die Tabelle `holidays` bleibt die
Wahrheit — der Admin kann nach dem Erzeugen jeden Eintrag löschen oder von Hand
ergänzen (z. B. Mariä Himmelfahrt in katholischen Gemeinden Bayerns, Brückentage,
Betriebsferien). Bewusst nicht enthalten: reine Sonntage (Ostersonntag,
Pfingstsonntag) und gemeindeabhängige Feiertage (Fronleichnam in Teilen von
Sachsen/Thüringen, Mariä Himmelfahrt in Bayern, Augsburger Friedensfest).
"""
from datetime import date, timedelta

STATES = ('BW', 'BY', 'BE', 'BB', 'HB', 'HH', 'HE', 'MV',
          'NI', 'NW', 'RP', 'SL', 'SN', 'ST', 'SH', 'TH')

# Schlüssel → (Namen de/en, gilt in)
_NAMES = {
    'neujahr':     ('Neujahr', "New Year's Day"),
    'karfreitag':  ('Karfreitag', 'Good Friday'),
    'ostermontag': ('Ostermontag', 'Easter Monday'),
    'arbeit':      ('Tag der Arbeit', 'Labour Day'),
    'himmelfahrt': ('Christi Himmelfahrt', 'Ascension Day'),
    'pfingstmontag': ('Pfingstmontag', 'Whit Monday'),
    'einheit':     ('Tag der Deutschen Einheit', 'German Unity Day'),
    'weihnacht1':  ('1. Weihnachtstag', 'Christmas Day'),
    'weihnacht2':  ('2. Weihnachtstag', 'Boxing Day'),
    'dreikoenig':  ('Heilige Drei Könige', 'Epiphany'),
    'frauentag':   ('Internationaler Frauentag', "International Women's Day"),
    'fronleichnam': ('Fronleichnam', 'Corpus Christi'),
    'mariae':      ('Mariä Himmelfahrt', 'Assumption Day'),
    'weltkind':    ('Weltkindertag', "World Children's Day"),
    'reformation': ('Reformationstag', 'Reformation Day'),
    'allerheiligen': ('Allerheiligen', "All Saints' Day"),
    'bussbet':     ('Buß- und Bettag', 'Day of Repentance and Prayer'),
}

_REGIONAL = {
    'dreikoenig':    {'BW', 'BY', 'ST'},
    'frauentag':     {'BE', 'MV'},
    'fronleichnam':  {'BW', 'BY', 'HE', 'NW', 'RP', 'SL'},
    'mariae':        {'SL'},
    'weltkind':      {'TH'},
    'reformation':   {'BB', 'HB', 'HH', 'MV', 'NI', 'SN', 'SH', 'ST', 'TH'},
    'allerheiligen': {'BW', 'BY', 'NW', 'RP', 'SL'},
    'bussbet':       {'SN'},
}


def easter(year):
    """Ostersonntag (Anonymer gregorianischer Algorithmus)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    monat, tag = divmod(h + l - 7 * m + 114, 31)
    return date(year, monat, tag + 1)


def _buss_und_bettag(year):
    """Mittwoch vor dem 23. November."""
    tag = date(year, 11, 22)
    while tag.isoweekday() != 3:
        tag -= timedelta(days=1)
    return tag


def holidays_for(year, state, language='de'):
    """[(iso, name)] der gesetzlichen Feiertage `state` (Kürzel aus STATES) im Jahr,
    nach Datum sortiert. Unbekanntes Land ⇒ nur die bundesweiten."""
    idx = 1 if language == 'en' else 0
    ostern = easter(year)
    fest = {
        'neujahr': date(year, 1, 1), 'karfreitag': ostern - timedelta(days=2),
        'ostermontag': ostern + timedelta(days=1), 'arbeit': date(year, 5, 1),
        'himmelfahrt': ostern + timedelta(days=39),
        'pfingstmontag': ostern + timedelta(days=50),
        'einheit': date(year, 10, 3), 'weihnacht1': date(year, 12, 25),
        'weihnacht2': date(year, 12, 26),
        'dreikoenig': date(year, 1, 6), 'frauentag': date(year, 3, 8),
        'fronleichnam': ostern + timedelta(days=60), 'mariae': date(year, 8, 15),
        'weltkind': date(year, 9, 20), 'reformation': date(year, 10, 31),
        'allerheiligen': date(year, 11, 1), 'bussbet': _buss_und_bettag(year),
    }
    out = []
    for key, tag in fest.items():
        if key in _REGIONAL and state not in _REGIONAL[key]:
            continue
        if key == 'frauentag' and year < (2019 if state == 'BE' else 2023):
            continue
        out.append((tag.isoformat(), _NAMES[key][idx]))
    return sorted(out)
