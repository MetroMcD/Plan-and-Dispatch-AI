# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Absender-E-Mail → Kunde.

Welche Adresse zählt (pick_match_address):
  • der Absender, wenn er extern ist;
  • bei interner Absenderadresse (Weiterleitung) der Originalabsender aus dem ersten
    „Von:/From:"-Kopf im Text;
  • sonst die erste externe Adresse in An/Cc (die Mail wurde selbst gesendet).

Danach die Stufen, von billig nach teuer (resolve_customer):

  1. Sperrlisten   — Freemailer/Lieferanten/Partner, die eigenen Domains und als
                     mehrdeutig markierte Domains scheiden für die Domain-Stufen aus.
  2. Domain        — gepflegte `customers.email_domains` (exakt, inkl. Subdomains).
  3. Text          — Kundennummer mit Beschriftung oder ein Kundenname in
                     Betreff/Absendername/Text, auch ohne Rechtsform (nur bei genau
                     einem Treffer).
  4. Heuristik     — Domain-Label mit den Kundennamen abgleichen, rein deterministisch
                     (`firmenname-ort.de` → „Firmenname"), ohne LLM.
  5. KI-Rückfall   — ein Modellaufruf, der aus einer nummerierten Kundenliste wählt.

Stufe 2 ist die einzige, die aus gepflegten Daten kommt. Die übrigen sind Vorschläge:
sie setzen den Kunden an der Aufgabe, schreiben aber NIE in `email_domains` — dauerhaft
wird eine Domain nur durch manuelle Pflege oder durchs Lernen (routes._learn_email_domain).
"""

import re
import unicodedata

import config
import db

# Rechtsformen/Füllwörter, die weder im Kundennamen noch in der Domain etwas zur
# Unterscheidung beitragen.
_NOISE = {
    'gmbh', 'mbh', 'ag', 'kg', 'ohg', 'gbr', 'ug', 'ek', 'kgaa', 'se', 'co', 'cie',
    'gmbhcokg', 'holding', 'group', 'gruppe', 'company', 'inc', 'ltd', 'llc', 'bv', 'nv',
    'und', 'and', 'der', 'die', 'das', 'von', 'the',
    'edv', 'it', 'it-service', 'software', 'systems', 'system', 'consulting', 'solutions',
    'services', 'service', 'technik', 'technologies', 'digital', 'online', 'web',
    'mail', 'email', 'info', 'kontakt', 'post', 'net', 'gmail',
}

# Mindest-Score der Heuristik, damit ein Treffer als eindeutig gilt.
_MIN_SCORE = 3
# Der beste Treffer muss den zweitbesten um so viel schlagen — sonst ist es mehrdeutig.
_MIN_MARGIN = 2
# So viele Kandidaten gehen maximal in den KI-Prompt.
_MAX_AI_CANDIDATES = 60


def _fold(s):
    """Kleinschreiben, Umlaute/Akzente auflösen, alles Nicht-Alphanumerische zu Leerzeichen."""
    s = str(s or '').lower()
    s = (s.replace('ä', 'ae').replace('ö', 'oe').replace('ü', 'ue')
          .replace('ß', 'ss').replace('æ', 'ae').replace('ø', 'oe'))
    s = unicodedata.normalize('NFKD', s)
    s = ''.join(c for c in s if not unicodedata.combining(c))
    return re.sub(r'[^a-z0-9]+', ' ', s).strip()


def _tokens(s):
    """Bedeutungstragende Wortteile (Rauschwörter und zu kurze Stücke raus)."""
    return [t for t in _fold(s).split() if len(t) >= 3 and t not in _NOISE]


def blocklist():
    """Freemailer, Lieferanten, Partner. Nur ein nie gesetzter Wert fällt auf die
    Vorgabe zurück — eine bewusst geleerte Liste bleibt leer."""
    raw = db.get_settings().get('outlook_domain_blocklist')
    if raw is None:
        raw = config.OUTLOOK_DOMAIN_BLOCKLIST_SEED
    return set(db.parse_domains(raw))


def own_domains():
    """Eigene Domains: gepflegte Liste plus die Domains der Mitarbeiter-Adressen.
    Interne Mail bedeutet nie „Kunde"."""
    out = set(db.parse_domains(db.get_settings().get('outlook_internal_domains') or ''))
    for emp in db.get_employees().values():
        d = db.normalize_domain(emp.get('email') or '')
        if d:
            out.add(d)
    return out


def ambiguous_domains():
    """Domains, hinter denen mehrere Kunden stehen (Systemhaus, Konzern). Sie werden
    weder per Domain zugeordnet noch gelernt."""
    return set(db.parse_domains(db.get_settings().get('outlook_ambiguous_domains') or ''))


def _in_set(domain, domains):
    """Domain oder eine ihrer übergeordneten Domains ist in `domains`."""
    parts = db.normalize_domain(domain).split('.')
    while len(parts) >= 2:
        if '.'.join(parts) in domains:
            return True
        parts = parts[1:]
    return False


def is_internal(domain, own=None):
    return _in_set(domain, own_domains() if own is None else own)


def is_excluded(domain, block=None, own=None, ambiguous=None):
    """Scheidet eine Domain für die Domain-Stufen (Zuordnung UND Lernen) aus?"""
    d = db.normalize_domain(domain)
    if not d:
        return True
    block = blocklist() if block is None else block
    own = own_domains() if own is None else own
    ambiguous = ambiguous_domains() if ambiguous is None else ambiguous
    return _in_set(d, block | own | ambiguous)


# ── Welche Adresse zählt? ─────────────────────────────────────────────────────

_ADDR_RE = re.compile(r'[\w.+\'-]+@[\w-]+(?:\.[\w-]+)+')
# Kopfzeile einer weitergeleiteten/zitierten Mail: „Von: Name <a@b.de>",
# „From: Name [mailto:a@b.de]", auch mit Markdown-Sternchen aus der Textumwandlung.
_FWD_FROM_RE = re.compile(r'^[\s>*]*(?:von|from)\s*:\s*\**(.+)$',
                          re.IGNORECASE | re.MULTILINE)


def _addr_of(value):
    if isinstance(value, dict):
        return str(value.get('address') or value.get('email') or '').strip()
    return str(value or '').strip()


def forwarded_sender(text, own=None):
    """Originalabsender aus dem ersten Weiterleitungs-/Zitatkopf, der eine externe
    Adresse trägt. '' wenn keiner gefunden wird."""
    own = own_domains() if own is None else own
    for m in _FWD_FROM_RE.finditer(text or ''):
        a = _ADDR_RE.search(m.group(1))
        if a and not _in_set(a.group(0), own):
            return a.group(0)
    return ''


def pick_match_address(mail, own=None):
    """(adresse, quelle) — quelle ∈ 'from' | 'forwarded' | 'recipient'."""
    own = own_domains() if own is None else own
    sender = _addr_of(mail.get('from_addr'))
    if sender and not _in_set(sender, own):
        return sender, 'from'
    fwd = forwarded_sender(mail.get('body_text') or '', own)
    if fwd:
        return fwd, 'forwarded'
    for rcpt in list(mail.get('to') or []) + list(mail.get('cc') or []):
        a = _addr_of(rcpt)
        if a and '@' in a and not _in_set(a, own):
            return a, 'recipient'
    return sender, 'from'


# ── Signale im Text ───────────────────────────────────────────────────────────

_CUSTNO_RE = re.compile(
    r'(?:kunden-?\s?nr\.?|kundennummer|kd\.?-?\s?nr\.?|customer\s?(?:no\.?|number|id))'
    r'[\s:#]{0,4}([A-Za-z0-9][A-Za-z0-9./-]{1,19})', re.IGNORECASE)


# Rechtsform(en) am Namensende, auf dem gefalteten Text („GmbH & Co. KG" → „gmbh co kg").
_LEGAL = r'(?:gmbh|mbh|ag|kg|ohg|gbr|ug|haftungsbeschraenkt|kgaa|se|co|cie|ek|ev|e k|e v|inc|ltd|llc|bv|nv)'
_LEGAL_END_RE = re.compile(rf'(?: {_LEGAL})+$')


def _find_customer_loose(text, customers):
    """Zweiter Durchgang: Schreibweise (Umlaute, Bindestrich, Zeilenumbruch) und eine
    fehlende Rechtsform sind egal. Nur Namen aus mindestens zwei Wörtern — „Technik GmbH"
    oder „Müller GmbH" träfe sonst jede zweite Mail. Nennt der Text eine ANDERE
    Rechtsform, ist es eine andere Firma."""
    flat = _fold(text)
    hits = []
    for c in customers:
        name = (c.get('name') or '').strip()
        full = _fold(name)
        core = _LEGAL_END_RE.sub('', full)
        if len(core.split()) < 2 or len(core) < 8:
            continue
        form = full[len(core):].split()
        for m in re.finditer(rf'(?<![a-z0-9]){re.escape(core)}((?: {_LEGAL}(?![a-z0-9]))*)(?![a-z0-9])', flat):
            seen = m.group(1).split()
            n = min(len(seen), len(form))
            if seen[:n] == form[:n]:
                hits.append((core, name))
                break
    echte = [n for k, n in hits if not any(k != o and k in o for o, _ in hits)]
    return echte[0] if len(echte) == 1 else ''


def find_customer_in_text(text, customers):
    """Kundenname, der im Text steht (Wortgrenze, case-insensitiv): erst wörtlich, ohne
    jeden Treffer dann ohne Rechtsform (_find_customer_loose).
    Nur bei genau einem Treffer — mehrdeutig heißt: die KI soll entscheiden.
    Bei mehreren Treffern gewinnt keiner, bei verschachtelten Namen der längste."""
    low  = (text or '').lower()
    hits = []
    for c in customers:
        name = (c.get('name') or '').strip()
        if len(name) < 3:
            continue
        if re.search(rf'(?<!\w){re.escape(name.lower())}(?!\w)', low):
            hits.append(name)
    if not hits:
        return _find_customer_loose(text, customers)
    hits.sort(key=len, reverse=True)
    # Kürzere Treffer, die in einem längeren stecken ("Muster" in "Muster Bau"), zählen nicht
    echte = [h for h in hits if not any(h != o and h.lower() in o.lower() for o in hits)]
    return echte[0] if len(echte) == 1 else ''


def find_customer_by_number_in_text(text):
    """Beschriftete Kundennummer („Kd.-Nr. 10042") → Kunde aus dem Stamm, sonst None.
    Ohne Beschriftung wird bewusst nicht geraten."""
    for m in _CUSTNO_RE.finditer(text or ''):
        hit = db.get_customer_by_number(m.group(1).rstrip('.'))
        if hit:
            return hit
    return None


def domain_label(domain):
    """Der aussagekräftige Teil der Domain, ohne öffentliche Endung.

    Vereinfachte Regel statt Public-Suffix-Liste: bei zusammengesetzten Endungen wie
    `co.uk`/`com.au` fallen zwei Stücke weg, sonst eines. Reicht für die Heuristik —
    ein Fehlgriff kostet nur einen unschärferen Vergleich, keine falsche Zuordnung
    (die verhindert der Eindeutigkeits-Abstand)."""
    d = db.normalize_domain(domain)
    parts = d.split('.')
    if len(parts) < 2:
        return d
    second_level = {'co', 'com', 'net', 'org', 'gov', 'ac', 'edu'}
    if len(parts) >= 3 and parts[-2] in second_level and len(parts[-1]) == 2:
        return parts[-3]
    return parts[-2]


def _score(domain_tokens, label_flat, customer_name):
    """Wie gut passt ein Kundenname zum Domain-Label? 0 = gar nicht."""
    cust_tokens = _tokens(customer_name)
    if not cust_tokens:
        return 0
    cust_flat = ''.join(cust_tokens)
    score = 0
    # Volle Übereinstimmung ohne Trennzeichen: „firmenname" ↔ „Firmenname GmbH"
    if cust_flat and cust_flat == label_flat:
        score += 8
    elif cust_flat and len(cust_flat) >= 5 and cust_flat in label_flat:
        score += 5
    elif label_flat and len(label_flat) >= 5 and label_flat in cust_flat:
        score += 4
    # Token-für-Token: „firmenname-ort" ↔ „Firmenname"
    for ct in cust_tokens:
        if ct in domain_tokens:
            score += 3
        elif len(ct) >= 5 and any(ct in dt or dt in ct for dt in domain_tokens):
            score += 2
    return score


def heuristic_match(domain, customers):
    """Deterministischer Namensabgleich. Return (kundenname, score, eindeutig)."""
    label = domain_label(domain)
    if not label:
        return '', 0, False
    label_flat = ''.join(_fold(label).split())
    d_tokens = _tokens(label.replace('-', ' ').replace('_', ' '))
    if not d_tokens and label_flat:
        d_tokens = [label_flat]

    scored = []
    for c in customers:
        s = _score(d_tokens, label_flat, c.get('name', ''))
        if s > 0:
            scored.append((s, c.get('name', '')))
    if not scored:
        return '', 0, False
    scored.sort(key=lambda x: (-x[0], x[1]))
    best_score, best_name = scored[0]
    runner_up = scored[1][0] if len(scored) > 1 else 0
    unique = best_score >= _MIN_SCORE and (best_score - runner_up) >= _MIN_MARGIN
    return best_name, best_score, unique


def _ai_candidates(domain, customers):
    """Kandidaten für den KI-Prompt: nach Heuristik-Nähe sortiert. Kennt die Heuristik
    keinen einzigen und ist die Liste länger als das Limit, gibt es keine sinnvolle
    Auswahl — dann lieber keine KI-Frage als eine alphabetische Zufallsliste."""
    label = domain_label(domain)
    d_tokens, flat = _tokens(label), ''.join(_fold(label).split())
    scored = [(_score(d_tokens, flat, c.get('name', '')), c.get('name', '')) for c in customers]
    scored = [x for x in scored if x[1]]
    if len(scored) > _MAX_AI_CANDIDATES and not any(sc > 0 for sc, _ in scored):
        return []
    scored.sort(key=lambda x: -x[0])
    return [n for _, n in scored[:_MAX_AI_CANDIDATES]]


def resolve_customer(mail, *, use_ai=True, visible=None):
    """Mail (dict wie im Outlook-Endpunkt) → Ergebnis-Dict:
    {customer, method, addr, domain, source, error}.

    method ∈ 'domain' | 'number' | 'text' | 'heuristic' | 'ai' | 'none'.
    source ∈ 'from' | 'forwarded' | 'recipient' — welche Adresse gezählt hat.
    `visible(kunde)` begrenzt auf die für den Benutzer freigegebenen Kunden (Standort). Gehört die
    Mail eindeutig zu einem verborgenen, bleibt der Kunde leer (`hidden`) statt falsch geraten."""
    own = own_domains()
    addr, source = pick_match_address(mail, own)
    domain = db.normalize_domain(addr)
    out = {'customer': '', 'method': 'none', 'addr': addr, 'domain': domain,
           'source': source, 'error': '', 'hidden': False}
    visible = visible or (lambda c: True)
    domain_ok = bool(domain) and not is_excluded(domain, own=own)

    if domain_ok:
        hit = db.find_customer_by_domain(domain)
        if hit and not visible(hit):
            out['hidden'] = True
            return out
        if hit:
            out.update(customer=hit['name'], method='domain')
            return out

    subject   = str(mail.get('subject') or '')
    from_name = str(mail.get('from_name') or '')
    text = '\n'.join([subject, from_name, str(mail.get('body_text') or '')[:8000]])
    hit = find_customer_by_number_in_text(text)
    if hit and not visible(hit):
        out['hidden'] = True
        return out
    if hit:
        out.update(customer=hit['name'], method='number')
        return out

    customers = [c for c in db.get_customers() if visible(c)]
    if not customers:
        return out
    name = find_customer_in_text(text, customers)
    if name:
        out.update(customer=name, method='text')
        return out

    if not domain_ok:
        return out
    name, _score_, unique = heuristic_match(domain, customers)
    if name and unique:
        out.update(customer=name, method='heuristic')
        return out

    settings = db.get_settings()
    if (not use_ai or settings.get('outlook_domain_ai_fallback') != '1'
            or settings.get('ai_provider') == 'disabled'):
        return out
    names = _ai_candidates(domain, customers)
    if not names:
        return out
    import ai_classifier
    picked, err = ai_classifier.suggest_customer(domain, names, subject=subject,
                                                 from_name=from_name)
    out['error'] = err or ''
    if picked and picked in names:
        out.update(customer=picked, method='ai')
    return out
