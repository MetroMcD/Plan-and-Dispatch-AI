# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
import json
import math
import sqlite3
import re
import threading
import time
from functools import wraps
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import date, datetime, timedelta
from io import BytesIO

from flask import Blueprint, Response, g, jsonify, request, send_file, session

import ai_classifier
import bridges
import briefings
import calendar_feed
import config
import customer_match
import db
import helpkb
import ingest
import auth
import prompt_guard
import series
from auth import birdview_required, master_data_required, planner_required
from config import ROLES, STATUSES, PRIORITIES, USER_SETTING_KEYS

api_bp = Blueprint('api', __name__, url_prefix='/api')

# Auto-Dispatch: Parallelität und Zeitbudget einer Analyse-Anfrage.
# Nicht erhöhen, ohne _analyze_chunk_max() mitzudenken — beide hängen zusammen.
_DISPATCH_WORKERS = 3
_ANALYZE_BUDGET_S = 180   # von gunicorns --timeout 300 (Dockerfile), Rest ist Sicherheitsabstand


# Übrige KI-Endpunkte (Klassifizierung, Intake, Textkorrektur, Briefing …): je Benutzer und
# Bucket höchstens AI_RATE_LIMIT Aufrufe pro Minute — jeder kostet Tokens und einen Thread.
AI_RATE_LIMIT = 30
_ai_calls = {}


def _ai_limited(bucket, limit=AI_RATE_LIMIT):
    """Dekorator für KI-Routen (nach dem Route-Decorator einsetzen). Über dem Limit → 429."""
    def deco(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            uid = session.get('user_id', '')
            now = time.time()
            with _help_lock:
                recent = [t for t in _ai_calls.get((bucket, uid), []) if now - t < 60]
                ok = len(recent) < limit
                if ok:
                    recent.append(now)
                _ai_calls[(bucket, uid)] = recent
            if not ok:
                return jsonify({'error': 'Zu viele KI-Anfragen — bitte kurz warten.',
                                'code': 'rate_limited'}), 429
            return func(*args, **kwargs)
        return wrapper
    return deco


@api_bp.before_request
def _require_login():
    if not session.get('user_id'):
        return jsonify({'error': 'Nicht angemeldet'}), 401
    # Alle Routen hier erwarten ein JSON-Objekt; Listen und Texte liefen sonst in einen 500
    if request.is_json and request.get_json(silent=True) and not isinstance(request.get_json(silent=True), dict):
        return jsonify({'error': 'JSON-Objekt erwartet'}), 400


# ── Sichtbarkeits-Berechtigungen ─────────────────────────────────────────────

def _visible_roles():
    """Sichtbarkeit des angemeldeten Benutzers: None = keine Einschränkung,
    sonst Set der sichtbaren Rollen (Eingang ist immer dabei). Admins und
    Benutzer ohne konfigurierte Teams/Standorte sehen alles.

    Eine fehlende Benutzerzeile (gelöschtes Konto, dessen Cookie dank
    auth.validate_session() ohnehin nur noch für die laufende Anfrage gilt)
    liefert ein LEERES Set — sieht nichts — statt wie früher versehentlich
    „alles" (Audit 2026-10)."""
    if session.get('is_admin'):
        return None
    user = getattr(g, 'current_user', None) or db.get_user(session.get('user_id') or '')
    if not user:
        return set()
    return visible_roles_for(user)


def visible_roles_for(user, is_app=False):
    """Kern von _visible_roles() ohne Session — für Zugänge mit eigener Anmeldung
    (Outlook-Add-in über Token). `is_admin` wird aus dem Benutzer gelesen.

    `is_app` wird nicht ausgewertet (nur Signatur-Kompatibilität mit outlook.py) —
    die Sicht hängt nie am Client (früher Header `X-Client`, Audit 2026-10).
    Zwei Ebenen, die strengere gewinnt: der Teams/Standorte-Filter am Benutzer und die
    Sichtbarkeitsstufe (Berechtigungen v2, _scope_roles)."""
    if user.get('is_admin'):
        return None
    teams = {t for t in (user.get('visible_teams') or '').split(',') if t}
    locs  = {l for l in (user.get('visible_locations') or '').split(',') if l}
    if not teams and not locs:
        vis = None
    else:
        vis = {'inbox'}
        for role, emp in db.get_employees().items():
            if (emp.get('team_id') in teams) or (emp.get('location_id') in locs):
                vis.add(role)

    # Sichtbarkeitsstufe (Berechtigungen v2): Benutzer-Abweichung › Team › alle.
    # Strengere Regel gewinnt — Schnittmenge mit dem Teams/Standorte-Filter oben.
    scope_vis = _scope_roles(user)
    if scope_vis is not None:
        vis = scope_vis if vis is None else (vis & scope_vis)
    return vis


def _scope_roles(user):
    """None = keine Einschränkung durch die Sichtbarkeitsstufe; sonst Set der Rollen.
    self = Eingang + eigene Spalte · team = + eigenes Team + Mitarbeiter ohne Team ·
    teams = + ausgewählte Teams · all = alles. Ohne Mitarbeiter-Verknüpfung greift die
    Stufe nicht (wie zuvor „Fremdeinträge"): es gibt kein „eigen", an dem sie hängt."""
    scope, extra = auth.vis_scope(user)
    own = (user.get('employee_role') or '').strip()
    emps = db.get_employees()
    if scope == 'all' or own not in emps:
        return None
    if scope == 'self':
        return {'inbox', own}
    allowed = set(extra) if scope == 'teams' else set()
    tid = emps[own].get('team_id') or ''
    if tid:
        allowed.add(tid)
    return {'inbox', own} | {r for r, e in emps.items()
                             if not (e.get('team_id') or '') or e.get('team_id') in allowed}


def assign_allowed(rights, own, old_role, new_role, emps):
    """Zuweisungsregel (Berechtigungen v2) — Zwilling von board.js _assignAllowed.
    old_role None = Neuanlage. Immer erlaubt: unverändert, ich → Eingang, Neuanlage im
    Eingang oder für mich. Nehmen (→ ich) und Abgeben (ich →) je nach Recht für das
    eigene Team bzw. andere Teams (Mitarbeiter ohne Team zählen als „andere").
    Alles zwischen Dritten (Eingang ↔ andere, andere ↔ andere) nur für Planer —
    die kommen hier gar nicht an (rights None)."""
    new_role = new_role or 'inbox'
    if old_role is not None:
        old_role = old_role or 'inbox'
        if new_role == old_role:
            return True
    my_team = (emps.get(own) or {}).get('team_id') or ''

    def kind(r):
        if r == 'inbox':
            return 'inbox'
        if r == own:
            return 'self'
        return 'team' if my_team and ((emps.get(r) or {}).get('team_id') or '') == my_team else 'other'

    k_old = 'new' if old_role is None else kind(old_role)
    k_new = kind(new_role)
    if k_new == 'self':
        if k_old in ('new', 'self'):
            return True
        return bool(rights[{'inbox': 'take_inbox', 'team': 'take_team', 'other': 'take_other'}[k_old]])
    if k_new == 'inbox':
        return k_old in ('new', 'self')
    if k_old in ('new', 'self'):
        return bool(rights['give_team' if k_new == 'team' else 'give_other'])
    return False


def _assign_ok(new_role, old_role=None, user=None):
    """Darf der angemeldete Benutzer `role` von old_role (None = Neuanlage) auf new_role
    setzen? Unbeschränkte Benutzer (auth.assign_rights None) immer."""
    user = user or auth.current_user()
    rights = auth.assign_rights(user)
    if rights is None:
        return True
    return assign_allowed(rights, (user.get('employee_role') or '').strip(),
                          old_role, new_role, db.get_employees())


def _assign_targets_new(user):
    """Für Hintergrundpfade (Intake, Import, KI-Import) VOR dem Thread: None =
    unbeschränkt, sonst das Set der Rollen, die der Benutzer einer NEUEN Aufgabe geben
    darf. Unerlaubte Zuordnungen landen dort im Eingang."""
    rights = auth.assign_rights(user)
    if rights is None:
        return None
    own = (user.get('employee_role') or '').strip()
    emps = db.get_employees()
    return {r for r in ['inbox', *emps] if assign_allowed(rights, own, None, r, emps)}


def _reassign_denied():
    return jsonify({'error': 'Diese Zuweisung ist für dich nicht freigegeben. Du kannst '
                             'Aufgaben nur gemäß deinen Zuweisungsrechten nehmen oder abgeben.',
                    'code': 'reassign_locked'}), 403


def _filter_tasks(tasks, vis):
    if vis is None:
        return tasks
    return [t for t in tasks if (t.get('role') or 'inbox') in vis]


def _task_or_404(task_id):
    """Lädt eine Aufgabe UND prüft ihre Sichtbarkeit in einem Schritt — für jede
    Einzelroute, die eine Aufgabe per ID anfasst (lesend oder schreibend).
    `/api/tasks` filtert schon über _filter_tasks(); die Einzelrouten luden den
    Datensatz bisher nur per ID, ohne dieselbe Prüfung — ein Konto ohne Recht auf
    eine fremde Spalte konnte so Titel, Kommentare, Zeiten etc. einer dort
    verborgenen Aufgabe lesen und ändern (Audit 2026-10). 404 statt 403 bei
    fehlendem Zugriff — kein Existenz-Orakel (Muster wie DELETE /api/ai-intakes/<id>).

    Rückgabe (task, error_response); error_response ist None bei Erfolg."""
    task = db.get_task(task_id)
    vis = _visible_roles()
    if not task or (vis is not None and (task.get('role') or 'inbox') not in vis):
        return None, (jsonify({'error': 'Nicht gefunden'}), 404)
    return task, None


# ── Kunden nach Standort ─────────────────────────────────────────────────────
# Jede Route, die Kunden, Adressen, Ansprechpartner, Projekte oder Meilensteine ausgibt oder
# ändert, geht über diese Helfer (Regel: auth.customer_locations/customer_visible).

def _cust_allowed():
    if not hasattr(g, 'cust_allowed'):
        g.cust_allowed = auth.customer_locations(auth.current_user())
    return g.cust_allowed


def _visible_customers():
    allowed = _cust_allowed()
    return [c for c in db.get_customers() if auth.customer_visible(allowed, c)]


def _visible_customer(cid):
    """Kunde oder None — verborgen ist wie nicht vorhanden."""
    cust = db.get_customer(cid)
    return cust if cust and auth.customer_visible(_cust_allowed(), cust) else None


def _hidden_customer(name):
    """Der verborgene Kunde dieses Namens, sonst None (auch bei freiem Text ohne Stammsatz)."""
    key = str(name or '').strip().lower()
    if not key or _cust_allowed() is None:
        return None
    same = [c for c in db.get_customers() if c['name'].lower() == key]
    if any(auth.customer_visible(_cust_allowed(), c) for c in same):
        return None
    return same[0] if same else None


_HIDDEN_CUSTOMER_TEXT = ('Dieser Kunde ist an einem anderen Standort vorhanden und für dich nicht '
                         'freigegeben. Bitte einen Admin fragen.')


def _hidden_customer_error(name):
    if _hidden_customer(name):
        return jsonify({'error': _HIDDEN_CUSTOMER_TEXT, 'code': 'customer_hidden'}), 409
    return None


def _visible_project(pid):
    """Projekt oder None; ein Projekt ist so sichtbar wie sein Kunde."""
    project = db.get_project(pid)
    if project and _cust_allowed() is not None:
        cust = db.get_customer(project.get('customer_id') or '')
        if cust and not auth.customer_visible(_cust_allowed(), cust):
            return None
    return project


def _project_by_names(customer, project):
    return None if _hidden_customer(customer) else db.get_project_by_names(customer, project)


def _milestones_by_names(customer, project):
    return [] if _hidden_customer(customer) else db.get_milestones_by_names(customer, project)


def _project_missing():
    return jsonify({'error': 'Projekt nicht gefunden'}), 404


# ── Tasks ────────────────────────────────────────────────────────────────────

@api_bp.get('/tasks')
def get_tasks():
    return jsonify(_filter_tasks(db.get_all_tasks(), _visible_roles()))


def _role_display(role):
    emps = db.get_employees()
    return emps.get(role, {}).get('name') or ROLES.get(role, {}).get('label') or role


# Feldänderungen, die im Aktivitätsprotokoll landen (Feld → deutsches Label)
_LOGGED_FIELDS = {
    'status':               'Status',
    'role':                 'Zugewiesen an',
    'priority':             'Priorität',
    'due_date':             'Fällig bis',
    'waiting_for_customer': 'Warte auf Kunde',
    'followup_date':        'Wiedervorlage',
    'manual_planning':      'Manuell planen',
    'change_request':       'Nachtrag',
}


def _shortlist_employees(text, emps, limit=10):
    """Deterministischer Vorfilter fürs Dispatching (skaliert auf ~30 Mitarbeiter):
    bewertet jeden Mitarbeiter über Skill-Tag-Treffer (3 Punkte) und Wörter aus dem
    Freitext-Skill (1 Punkt) gegen den Aufgabentext und gibt die Top-N als dict zurück.
    Der LLM-Feinvergleich läuft dann nur noch über diese Shortlist."""
    import re as _re
    text_l = f' {text.lower()} '
    scored = []
    for role, e in emps.items():
        if role == 'inbox':
            continue
        score = 0
        for tag in (e.get('skill_tags') or '').split(','):
            tag = tag.strip().lower()
            if tag and tag in text_l:
                score += 3
        # Mindestlänge 5, sonst matchen Allerweltswörter als Substring (z.B. „über" in „Datenübernahme")
        for word in set(_re.findall(r'[a-zäöüß0-9][a-zäöüß0-9\-\.]{4,}', (e.get('skills') or '').lower())):
            if word in text_l:
                score += 1
        scored.append((score, role))
    scored.sort(key=lambda x: (-x[0], x[1]))
    return {r: emps[r] for _, r in scored[:limit]}


def _net_cap_week(emp):
    """Netto-Wochenkapazität eines Mitarbeiters: Wochenstunden abzüglich Planungspuffer
    (buffer_pct auf 0–90 % geklemmt). 0 = keine Kapazitätspflege."""
    return (float((emp or {}).get('weekly_hours') or 0)
            * (1 - min(90.0, max(0.0, float((emp or {}).get('buffer_pct') or 0))) / 100))


def _absences_window(from_iso, to_iso):
    """{role: [abwesenheit, …]} für ein Fenster — einmal lesen statt je Mitarbeiter."""
    return db.absences_by_role(from_=from_iso, to=to_iso)


def _holidays_for_board():
    """Feiertage für das Board: rund ein Jahr voraus, einen Monat zurück."""
    heute = date.today()
    return [{'date': h['date'], 'name': h['name'], 'location_id': h['location_id']}
            for h in db.get_holidays(from_=(heute - timedelta(days=35)).isoformat(),
                                     to=(heute + timedelta(days=400)).isoformat())]


def _work_day_count(emp):
    """Zahl der Arbeitstage je Woche (mindestens 1, damit nie durch 0 geteilt wird)."""
    return max(1, len(db.work_days(emp)))


def _daily_rate(emp):
    """Netto-Stunden je Arbeitstag. 20 h/Woche auf Mo–Mi sind 6,67 h je Tag."""
    return _net_cap_week(emp) / _work_day_count(emp)


def _window_weeks(from_iso, to_iso):
    """ceil(Tage/7), mindestens 1 — die Formel stand bisher dreimal ausgeschrieben
    (_planning_snapshot, _capacity_state, _capacity_dispatch)."""
    return max(1, -(-(date.fromisoformat(to_iso) - date.fromisoformat(from_iso)).days // 7))


def _absent_day_sum(emp, absences, from_iso, to_iso, holidays=None):
    """Summe der ausgefallenen ARBEITSTAGE im Fenster (halbe Tage zählen 0,5).

    Nur Arbeitstage dieses Mitarbeiters zählen: wer Mo–Mi arbeitet, verliert durch
    eine Abwesenheit am Donnerstag nichts. Überlappende Abwesenheiten (Krankheit im
    Urlaub ist Alltag) werden je Tag auf 1,0 gedeckelt — das erledigt
    db.absence_factor an einer einzigen Stelle. Ein Feiertag (globaler oder der des
    Standorts dieses Mitarbeiters) ist ein ganzer Tag; er verdrängt eine Abwesenheit
    am selben Tag, kostet also nie doppelt. `holidays=None` liest das Fenster selbst.

    ZWILLING von _absentDaySum in static/core.js — beide identisch halten."""
    try:
        tag  = date.fromisoformat((from_iso or '')[:10])
        ende = date.fromisoformat((to_iso or '')[:10])
    except ValueError:
        return 0.0
    if holidays is None:
        holidays = db.get_holidays(from_=tag.isoformat(), to=ende.isoformat())
    frei = db.holiday_dates(emp, holidays)
    if not absences and not frei:
        return 0.0
    tage = db.work_days(emp)
    summe = 0.0
    while tag <= ende:
        if tag.isoweekday() in tage:
            summe += 1.0 if tag.isoformat() in frei else db.absence_factor(tag, absences or [])
        tag += timedelta(days=1)
    return summe


def _calendar_loss_sum(emp, absences, from_iso, to_iso):
    """Stunden, die Kalendertermine im Fenster kosten (emp['calendar_loss'], db.rebuild_calendar_loss).
    Je Tag höchstens, was Feiertag und Abwesenheit übrig lassen — nie doppelt.

    ZWILLING von _calendarLossSum in static/core.js — beide identisch halten."""
    loss = {d: h for d, h in ((emp or {}).get('calendar_loss') or {}).items() if from_iso <= d <= to_iso}
    if not loss:
        return 0.0
    frei = db.holiday_dates(emp, db.get_holidays(from_=from_iso, to=to_iso))
    satz = _daily_rate(emp)
    return sum(min(h, satz * (1 - db.absence_factor(date.fromisoformat(d), absences or [])))
               for d, h in loss.items() if d not in frei)


def _net_cap_window(emp, from_iso, to_iso, absences=None):
    """Netto-Kapazität im Fenster [from_iso, to_iso], in Stunden.

    Die Grundlage bleibt bewusst die bisherige Rechnung — Netto-Wochenstunden mal
    Wochen im Fenster. NEU ist allein der Abzug der abwesenden Arbeitstage.

    Warum nicht tageweise von Grund auf aufsummieren: ein 14-Tage-Fenster enthält je
    nach Starttag 10 ODER 11 Arbeitstage. Eine Rechnung „Tagessatz mal Arbeitstage"
    wäre sauberer, würde aber auf JEDER Installation andere Zahlen liefern als heute,
    auch ohne eine einzige erfasste Abwesenheit — Spaltenkopf, Auslastung, Briefing
    und Bestätigungsmaske sprängen nach dem Update ohne erkennbaren Grund um rund
    10 % nach oben, und eine überbuchte Person sähe plötzlich gesund aus. Der Abzug
    dagegen ist null, solange niemand abwesend ist: Bestandszahlen bleiben exakt.

    Ohne gepflegte Wochenstunden bleibt das Ergebnis 0 — solche Mitarbeiter
    blockieren nie, das war immer so.

    Feiertage (Tabelle holidays, Admin → Teams & Standorte) zählen wie ganze
    Abwesenheitstage. Ist keiner gepflegt, ändert sich keine Zahl.

    ZWILLING von _netCapWindow in static/core.js — beide identisch halten."""
    woche = _net_cap_week(emp)
    if woche <= 0:
        return 0.0
    if absences is None:
        absences = db.get_absences(from_=from_iso, to=to_iso)
    verloren = _daily_rate(emp) * _absent_day_sum(emp, absences, from_iso, to_iso)
    verloren += _calendar_loss_sum(emp, absences, from_iso, to_iso)
    return max(0.0, woche * _window_weeks(from_iso, to_iso) - verloren)


def _dispatch_default_days(default_days=None):
    """Planungszeitraum in Kalendertagen (Admin → Budget & Zeiten → Planungszeitraum; dort in
    Wochen wählbar, weil die Kapazität auf ganze Wochen gerechnet wird), geklemmt auf 1–365. `default_days` überschreibt (Batch reicht ihn vorab gelesen durch)."""
    if default_days is None:
        default_days = db.get_settings().get('dispatch_default_days') or 14
    try:
        return min(365, max(1, int(float(default_days))))
    except (TypeError, ValueError):
        return 14


def _period_label(days):
    """„3 WOCHEN“ / „10 TAGE“ für Überschriften in Textdaten."""
    weeks, rest = divmod(days, 7)
    return f'{days} TAGE' if rest or weeks == 1 else f'{weeks} WOCHEN'


def _assign_employee_enabled():
    """Ob die KI beim Dispatching/Import überhaupt Mitarbeiter zuordnen darf
    (Admin → KI-Einstellungen). Default an. Bei aus werden Aufgaben nur befüllt und
    bleiben im Eingang zur manuellen Zuordnung."""
    return db.get_settings().get('dispatch_assign_employee', '1') == '1'


def _reschedule_high_prio_async(task):
    """Prüft im Hintergrund das Ziel-Startfenster einer Kritisch/Hoch-Aufgabe und plant
    die Spalte nur bei Bedarf neu (db.ensure_prio_window)."""
    if (task and task.get('role') not in ('', 'inbox', None)
            and task.get('priority') in ('Kritisch', 'Hoch')):
        threading.Thread(target=db.ensure_prio_window, args=(task['id'],), daemon=True).start()


def _base_horizon(default_days=None):
    """heute + Standard-Planungszeitraum als ISO-Datum (Fallback-Termin für terminlose Aufgaben)."""
    from datetime import date, timedelta
    return (date.today() + timedelta(days=_dispatch_default_days(default_days))).isoformat()


def _dispatch_horizon(due_date='', default_days=None):
    """Prüf-/Planungshorizont (identisch zu _capacity_dispatch): Fälligkeit der Aufgabe,
    mindestens aber heute + Standard-Planungszeitraum (terminlos → nur letzterer)."""
    base = _base_horizon(default_days)
    return max((due_date or '').strip() or base, base)


def _task_load(t, horizon):
    """Last EINER Aufgabe im Fenster [heute, horizon] (Issue #26, Zwilling core.js _taskLoad).
    Gerechnet wird mit dem RESTAUFWAND (db.task_figures), nicht mit dem vollen Aufwand:
    - Frist im Fenster → der ganze Restaufwand: er muss bis dahin erledigt sein, egal wohin
      die Tagesplanung ihn gelegt hat (so zeigt sich Überbuchung).
    - sonst zählt, was die Tagesplanung ins Fenster legt (`plan_ahead`, Tage ab heute);
    - ohne Planung: terminlose Aufgaben als Grundlast, spätere Fristen gar nicht.
    Plantage zählen bis zum Ende der Kapazitätsspanne (ganze Wochen ab heute, wie
    _net_cap_window), sonst stünden einem 2-Wochen-Kapazitätswert 11 Plantage gegenüber."""
    rest = db.task_figures(t)['remaining']
    due = t.get('due_date') or ''
    # Serie: die Frist ist nur der nächste Termin, es zählen die Termine im Fenster
    if due and due <= horizon and not t.get('recurring'):
        return rest
    plan = t.get('plan_ahead') or []
    if plan:
        heute = date.today()
        cut = (heute + timedelta(days=7 * _window_weeks(heute.isoformat(), horizon))).isoformat()
        return min(rest, sum(float(h or 0) for d, h in plan if d < cut))
    return 0.0 if due else rest


def _role_load(role, open_tasks, horizon, extra_load=None):
    """Last einer Rolle im Fenster [heute, horizon]: Σ _task_load offener, nicht
    zurückgestellter Aufgaben, plus im selben Batch bereits virtuell vergebene Stunden
    (extra_load, fenstergefiltert)."""
    load = 0.0
    for t in open_tasks:
        if t.get('role') != role or t.get('status') in ('Zurückgestellt', 'Erledigt'):
            continue
        load += _task_load(t, horizon)
    for eff_due, hours in (extra_load or {}).get(role, []):
        if not eff_due or eff_due <= horizon:
            load += hours
    return load


def _planning_snapshot(shortlist, open_tasks, horizon, extra_load=None, teams=None,
                       locs=None, absences=None):
    """Auslastungs-/Team-Kontext je Shortlist-Rolle für den KI-Dispatch-Prompt — damit
    die KI Kapazität/Fairness/Team gewichten kann: {role: {cap, load, free, team,
    location}}. cap = Netto-Kapazität über [heute, horizon]; free = max(0, cap − load).
    Rollen ohne gepflegte Wochenstunden (cap ≤ 0) fehlen (keine sinnvolle Auslastung).
    Best-effort für die Gewichtung — der harte Check bleibt _capacity_dispatch."""
    from datetime import date
    heute = date.today().isoformat()
    # teams/locs/absences sind vorgeladen durchreichbar — sonst je Aufgabe mehrere
    # Abfragen (8× pro Lauf).
    if absences is None:
        absences = _absences_window(heute, horizon)
    if teams is None:
        teams = {t['id']: t['name'] for t in db.get_teams()}
    if locs is None:
        locs = {l['id']: l['name'] for l in db.get_locations()}
    out = {}
    for role, emp in shortlist.items():
        if role == 'inbox':
            continue
        if _net_cap_week(emp) <= 0:     # keine Kapazitätspflege → keine Auslastung
            continue
        cap  = _net_cap_window(emp, heute, horizon, absences.get(role))
        abw  = _absent_day_sum(emp, absences.get(role), heute, horizon)
        load = _role_load(role, open_tasks, horizon, extra_load)
        out[role] = {
            'cap':      round(cap, 1),
            'load':     round(load, 1),
            'free':     round(max(0.0, cap - load), 1),
            'absent_days': round(abw, 1),
            'team':     teams.get(emp.get('team_id') or ''),
            'location': locs.get(emp.get('location_id') or ''),
        }
    return out


# ── Auto-Dispatch: Kandidaten, Blockgröße, Hilfsbuch ─────────────────────────

# config.PRIORITIES ist AUFSTEIGEND dringlich ['Niedrig','Mittel','Hoch','Kritisch'] —
# für die Sortierung umdrehen, damit Rang 0 die dringlichste Priorität ist.
_PRIO_RANK = {p: i for i, p in enumerate(reversed(PRIORITIES))}


def _dispatch_candidates(all_tasks, include_parked=False, visible=None):
    """Verteilbare Eingangs-Aufgaben, dringendste zuerst.

    Sortiert nach (Priorität, Frist, id) statt nach der Board-Reihenfolge: der Lauf
    nahm bisher die obersten Kacheln der Eingangsspalte, also fachlich willkürlich.
    Der id-Tiebreak macht die Reihenfolge total und stabil — nötig, weil die Analyse
    blockweise über dieselbe Liste läuft.

    `manual_planning` bleibt ausgeschlossen (diese Aufgaben werden nie automatisch
    geplant); `include_parked` nimmt sie nur auf ausdrücklichen Wunsch mit."""
    out = [
        t for t in all_tasks
        if t.get('role') == 'inbox' and t.get('status') != 'Erledigt'
        and (include_parked or not t.get('manual_planning'))
        and (visible is None or 'inbox' in visible)
    ]
    out.sort(key=lambda t: (_PRIO_RANK.get(t.get('priority') or '', 99),
                            (t.get('due_date') or '') or '9999-12-31',
                            t.get('id') or ''))
    return out


def _analyze_chunk_max():
    """Obergrenze der Aufgaben je Analyse-Anfrage — abgeleitet, nicht eingestellt.

    Ein LLM-Aufruf je Aufgabe, `_DISPATCH_WORKERS` parallel, also ⌈n/workers⌉ Wellen
    à höchstens `ai_timeout` Sekunden. gunicorn läuft mit --timeout 300 und EINEM
    Worker: ein Timeout-Kill reißt nicht nur diese Anfrage ab, sondern alle
    gleichzeitig bedienten. Budget daher 180 s.

    Abgeleitet statt als Einstellung, weil eine feste Zahl bei erhöhtem `ai_timeout`
    unbemerkt zum garantierten Worker-Kill würde — der Zusammenhang beider Werte ist
    nirgends sichtbar."""
    try:
        t = int(float(db.get_settings().get('ai_timeout', '120') or 120))
    except (TypeError, ValueError):
        t = 120
    waves = max(1, _ANALYZE_BUDGET_S // max(1, t))
    return max(1, min(24, waves * _DISPATCH_WORKERS))


def _pending_ledger(items, emps, default_days):
    """Vorgemerkte Zuordnungen früherer Blöcke → Hilfsbuch {role: [(eff_due, hours)]}.

    Der Client schickt NUR id + Rolle. Stunden und Termine holt der Server aus der
    Zeile, die die Analyse selbst geschrieben hat — so kann der Client die
    Kapazitätsrechnung nicht verfälschen; das Einzige, worüber er bestimmt, ist die
    vorgemerkte Zuordnung, also genau die Entscheidung des Menschen.

    Bereits geschriebene Aufgaben werden übersprungen: sie zählen dann schon über
    _role_load, ein Eintrag hier wäre eine Doppelzählung."""
    extra = {}
    for item in (items or [])[:500]:
        task = db.get_task((item or {}).get('id') or '')
        if (not task or task.get('role') != 'inbox' or task.get('archived')
                or task.get('status') == 'Erledigt' or task.get('manual_planning')):
            continue
        role = (item or {}).get('role') or ''
        if role not in emps or role == 'inbox':
            continue
        eff_due = (task.get('due_date') or '').strip() or _base_horizon(default_days)
        extra.setdefault(role, []).append((eff_due, float(task.get('estimated_hours') or 0)))
    return extra


def _capacity_state(role, est, emps, open_tasks, horizon, extra_load=None, absences=None):
    """Kapazitätslage einer Rolle im Fenster [heute, horizon] — OHNE Mutation.
    Rückgabe ('ok'|'over'|'unknown', load, cap).

    'unknown' bedeutet: keine gepflegten Wochenstunden. Solche Mitarbeiter blockieren
    nie (so war es immer), dürfen in einer Anzeige aber auch nicht als „passt"
    erscheinen — sonst behauptet die Oberfläche genau dort etwas, wo die Stammdaten
    fehlen. Anzeige und Entscheidung nutzen damit dieselbe Rechnung."""
    from datetime import date
    heute = date.today().isoformat()
    emp   = emps.get(role)
    # 'unknown' hängt an den gepflegten WOCHENSTUNDEN, nicht an der Fensterkapazität.
    # Sonst läse sich „die ganze Woche abwesend" (cap = 0) als „keine Kapazität
    # gepflegt" — und genau diese Person würde nie blockieren, also weiter verplant.
    if _net_cap_week(emp) <= 0:
        return ('unknown', 0.0, 0.0)
    if absences is None:
        absences = _absences_window(heute, horizon)
    cap  = _net_cap_window(emp, heute, horizon, absences.get(role))
    load = _role_load(role, open_tasks, horizon, extra_load)
    # Epsilon gegen Float-Rundung (z.B. 40h − 90%)
    return ('ok' if load + float(est or 0) <= cap + 1e-6 else 'over', load, cap)


def _capacity_dispatch(result, emps=None, open_tasks=None, extra_load=None,
                       due_date='', default_days=None, absences=None):
    """Kapazitätsbewusstes Auto-Dispatching: Top-Treffer → Zweit-Treffer → „manuell planen".
    Geprüft wird die Netto-Kapazität (Wochenstunden − Puffer %) über ein terminbezogenes
    Fenster [heute, Horizont] gegen die Last des Mitarbeiters in diesem Fenster.

    Horizont = Fälligkeit der neuen Aufgabe (bzw. heute + Standardzeitraum, wenn terminlos),
    mindestens aber heute + Standardzeitraum. Die Kapazität ist Netto-Wochenstunden mal
    angefangene Wochen im Fenster, gekürzt um abwesende Arbeitstage und Feiertage
    (_net_cap_window — dort steht, warum nicht tageweise summiert wird).
    Last = geschätzte Stunden offener, nicht zurückgestellter Aufgaben der Rolle
    mit Frist ≤ Horizont, PLUS terminlose Aufgaben als Grundlast, PLUS der neue Aufwand.
    Ohne gepflegte Wochenstunden blockiert ein Mitarbeiter nie (Fallback: Top-Treffer).
    Mutiert result: role, manual_planning, dispatch_note."""
    from datetime import date
    primary   = result.get('role', '')
    secondary = result.get('role_alt', '')
    est       = float(result.get('estimated_hours') or 0)
    emps      = emps if emps is not None else db.get_employees()
    # Nur echte Mitarbeiterrollen sind gültige Ziele (inbox ist keine Zielrolle).
    # Halluzinierte/unbekannte KI-Rollen würden sonst ungeprüft geschrieben und die
    # Aufgabe in eine nicht existierende Spalte schieben (verschwindet vom Board).
    valid = {r for r in emps if r != 'inbox'}
    if secondary == primary or secondary not in valid:
        secondary = ''
    if primary not in valid:
        if secondary:   # ungültige Erstwahl → gültige Zweitwahl rückt nach
            result['dispatch_note'] = (f'AI-Rolle „{primary or "—"}" unbekannt '
                                       f'→ zweite Wahl {_role_display(secondary)}')
            result['role'] = secondary
            return result
        result['role']            = 'inbox'
        result['manual_planning'] = True
        result['dispatch_note']   = f'AI-Rolle „{primary or "—"}" unbekannt → manuell planen'
        return result

    today   = date.today()
    days    = _dispatch_default_days(default_days)
    # Termin der neuen Aufgabe steuert den Horizont; nie kürzer als der Standardzeitraum.
    horizon = _dispatch_horizon(due_date, default_days)
    within  = f'bis {horizon}' if due_date else f'im Planungszeitraum ({days} Tage)'
    if open_tasks is None:
        open_tasks = [t for t in db.get_all_tasks() if t.get('status') != 'Erledigt']
    # Einmal lesen, nicht je geprüfter Rolle.
    if absences is None:
        absences = _absences_window(today.isoformat(), horizon)

    def _has_room(role):
        # 'unknown' (keine Kapazitätspflege) blockiert nie — unverändertes Verhalten.
        return _capacity_state(role, est, emps, open_tasks, horizon, extra_load,
                               absences)[0] != 'over'

    if _has_room(primary):
        return result
    if secondary and _has_room(secondary):   # secondary ist hier bereits gültig & ≠ primary
        result['dispatch_note'] = (f'Top-Treffer {_role_display(primary)} ist {within} '
                                   f'ausgelastet → zweite Wahl {_role_display(secondary)}')
        result['role'] = secondary
        return result
    result['role']            = 'inbox'
    result['manual_planning'] = True
    result['dispatch_note']   = (f'{_role_display(primary)}'
                                 + (f' und {_role_display(secondary)}' if secondary else '')
                                 + f' {within} ausgelastet → manuell planen')
    return result


def _log_task_changes(old, new, username):
    # Aufwandsänderungen protokolliert db.update_task selbst (samt Budgethistorie und
    # Freigaberegeln) — deshalb steht estimated_hours nicht in _LOGGED_FIELDS.
    for field, label in _LOGGED_FIELDS.items():
        if old.get(field) == new.get(field):
            continue
        if field == 'due_date' and new.get('due_lifted'):
            continue       # hat db.settle_dependencies schon mit Begründung protokolliert
        if field == 'role':
            value = _role_display(new['role'])
            if new['role'] not in ('', 'inbox'):
                db.notify_task_assigned(new, new['role'], username)
        elif field in ('waiting_for_customer', 'manual_planning', 'change_request'):
            value = 'ja' if new[field] else 'nein'
        else:
            value = str(new.get(field) or '—')
        db.log_activity(new['id'], username, f'{label} → {value}')
        if field == 'status' and new.get('status') == 'Erledigt':
            _notify_dependents_free(new, username)
    # Die Tagesplanung selbst läuft im db.update_task/claim_* (zentrale Schreibpunkte).
    # Kritisch/Hoch neu zugewiesen oder hochgestuft → gesamte Rollenspalte neu priorisieren.
    _prio = new.get('priority') or ''
    if _prio in ('Kritisch', 'Hoch') and new.get('role') not in ('', 'inbox'):
        if old.get('priority') != _prio or old.get('role') != new.get('role'):
            _reschedule_high_prio_async(new)


def _log_task_created(task, actor, note):
    """Pflicht-Nebenwirkungen einer NEUEN Aufgabe, für jeden Anlageweg gleich (Issue #4,
    Tabelle in docs/dev/nebenwirkungen.md): Anlage-Eintrag (`note` nennt den Weg),
    „Nachtrag → ja“, Zuweisung samt Benachrichtigung, Prioritätsfenster. Tagesplanung,
    Budgetregeln, Ad-hoc-Kennzeichen und Projekt-Stammsatz erledigt db.create_task selbst."""
    db.log_activity(task['id'], actor, note)
    if task.get('change_request'):
        db.log_activity(task['id'], actor, 'Nachtrag → ja')
    role = task.get('role') or 'inbox'
    if role != 'inbox':
        db.log_activity(task['id'], actor, f'Zugewiesen an → {_role_display(role)}')
        db.notify_task_assigned(task, role, actor)
    _reschedule_high_prio_async(task)


# Domain-Lernen: erst die zweite gleichlautende Korrektur (andere Aufgabe) lernt, und
# eine Domain, die innerhalb dieses Fensters zwischen Kunden springt, gilt als mehrdeutig.
_LEARN_WINDOW_DAYS = 90
_domain_lock = threading.Lock()


def _learn_email_domain(task, old_customer, new_customer, username):
    """Aus der manuellen Kundenzuordnung einer Outlook-Aufgabe die Absenderdomain lernen.

    Bewusst zurückhaltend, weil ein Klick im Board sonst dauerhaft Stammdaten ändert:
      • nie für Freemailer/Lieferanten/Partner, eigene oder mehrdeutige Domains;
      • die ERSTE Zuordnung merkt nur vor („pending"), gelernt wird erst, wenn eine
        zweite Aufgabe mit derselben Domain demselben Kunden zugeordnet wird;
      • hängt die Domain an einem dritten Kunden, bleibt sie dort (manuelle Pflege);
      • zeigen Korrekturen innerhalb des Fensters auf verschiedene Kunden, wird die Domain
        als mehrdeutig gesperrt statt hin- und hergehängt (Systemhaus, Konzern).
    Jeder Schritt landet im Domain-Protokoll (domain_events) und in der Aktivität."""
    try:
        if db.get_settings().get('outlook_learn_domains') != '1':
            return
        new_customer = (new_customer or '').strip()
        if not new_customer:
            return
        src = db.get_email_source_by_task(task['id'])
        if not src:
            return
        domain = db.normalize_domain(src.get('match_addr') or src.get('domain')
                                     or src.get('from_addr') or '')
        if not domain or customer_match.is_excluded(domain):
            return
        target = next((c for c in db.get_customers() if c['name'] == new_customer), None)
        if not target:
            return
        with _domain_lock:
            _learn_locked(task, src, domain, target, (old_customer or '').strip(), username)
    except Exception as e:
        print(f"learn domain {task.get('id')}: {type(e).__name__}: {e}")


def _learn_locked(task, src, domain, target, old_customer, username):
    since = (datetime.now() - timedelta(days=_LEARN_WINDOW_DAYS)).isoformat()
    events = db.get_domain_events(domain=domain, since_iso=since, limit=200)
    holder = db.find_customer_by_domain(domain)
    ev = dict(domain=domain, task_id=task['id'], username=username)

    if holder and holder['id'] == target['id']:
        db.update_email_source_match(src['id'], target['name'], src.get('match_method', ''))
        return                                  # hängt bereits richtig
    if holder and holder['name'] != old_customer:
        return                                  # fremder Kunde — nicht anfassen

    # Springt die Domain? Gelernt/umgehängt für einen anderen Kunden, oder für einen
    # anderen Kunden vorgemerkt — jeweils durch eine ANDERE Aufgabe (eine Korrektur an
    # derselben Aufgabe ist ein Vertipper, kein Widerspruch).
    other = [e for e in events
             if e['action'] in ('learned', 'moved', 'pending')
             and e['customer_id'] and e['customer_id'] != target['id']
             and e['task_id'] != task['id']]
    if other:
        _mark_ambiguous(domain, holder, username, task['id'])
        db.log_activity(task['id'], username,
                        f'Absenderdomain {domain} gehört zu mehreren Kunden — '
                        'als mehrdeutig markiert, wird nicht mehr automatisch zugeordnet')
        return

    confirmed = {e['task_id'] for e in events
                 if e['action'] == 'pending' and e['customer_id'] == target['id']
                 and e['task_id'] != task['id']}
    if not confirmed:
        db.log_domain_event(action='pending', customer=target['name'],
                            customer_id=target['id'], **ev)
        db.update_email_source_match(src['id'], target['name'], 'manual')
        db.log_activity(task['id'], username,
                        f'Absenderdomain {domain} für {target["name"]} vorgemerkt — '
                        'wird bei der nächsten gleichen Zuordnung gelernt')
        return

    if holder:
        db.remove_customer_domain(holder['id'], domain)
    db.add_customer_domain(target['id'], domain)
    db.update_email_source_match(src['id'], target['name'], 'learned')
    if holder:
        db.log_domain_event(action='moved', customer=target['name'], customer_id=target['id'],
                            note=f'vorher {holder["name"]}', **ev)
        db.log_domain_event(action='removed', customer=holder['name'], customer_id=holder['id'],
                            note=f'umgehängt zu {target["name"]}', **ev)
        db.log_activity(task['id'], username,
                        f'Absenderdomain {domain} von {holder["name"]} zu {target["name"]} umgehängt')
    else:
        db.log_domain_event(action='learned', customer=target['name'],
                            customer_id=target['id'], **ev)
        db.log_activity(task['id'], username,
                        f'Absenderdomain {domain} dem Kunden {target["name"]} zugeordnet')


def _mark_ambiguous(domain, holder, username, task_id=''):
    """Domain auf die Mehrdeutig-Liste setzen und bei ihrem bisherigen Kunden entfernen."""
    current = db.parse_domains(db.get_settings().get('outlook_ambiguous_domains') or '')
    if domain not in current:
        db.set_settings({'outlook_ambiguous_domains': ','.join(current + [domain])})
    if holder:
        db.remove_customer_domain(holder['id'], domain)
    db.log_domain_event(domain, 'ambiguous', customer=(holder or {}).get('name', ''),
                        customer_id=(holder or {}).get('id', ''), task_id=task_id,
                        username=username)


def _customer_domain_map():
    return {c['id']: (c['name'], set(db.parse_domains(c.get('email_domains') or '')))
            for c in db.get_customers()}


def _log_domain_diff(before, username):
    """Manuelle Domain-Pflege im Kundenstamm protokollieren — inklusive der Domains,
    die ein anderer Kunde dabei wegen der globalen Eindeutigkeit verloren hat."""
    after = _customer_domain_map()
    for cid in set(before) | set(after):
        name_b, dom_b = before.get(cid, ('', set()))
        name_a, dom_a = after.get(cid, (name_b, set()))
        for d in sorted(dom_a - dom_b):
            db.log_domain_event(d, 'manual_add', customer=name_a, customer_id=cid,
                                username=username)
        for d in sorted(dom_b - dom_a):
            db.log_domain_event(d, 'manual_remove', customer=name_a or name_b,
                                customer_id=cid, username=username)


def _guard_note(task_id, err):
    """KI-Wächter hat einen KI-Aufruf zu dieser Aufgabe blockiert → Aktivitätseintrag.
    True, wenn `err` vom Wächter stammt."""
    if not ai_classifier.is_guard_error(err):
        return False
    if task_id:
        try:
            db.log_activity(task_id, 'KI-Wächter',
                            'Mögliche Prompt-Injection erkannt — AI-Verarbeitung blockiert')
        except Exception as e:
            print(f'guard note {task_id}: {e}')
    return True


def _guard_code(resp, err):
    """Antwort-Dict um code='prompt_injection' ergänzen, wenn der Wächter blockiert hat."""
    if ai_classifier.is_guard_error(err):
        resp['code'] = prompt_guard.CODE
    return resp


def auto_assign_milestone_async(task_id):
    """Meilenstein-Automatik: ordnet eine neue Aufgabe im Hintergrund per KI dem
    passenden Projektmeilenstein zu (blockiert nie das Speichern)."""
    def _run():
        try:
            task = db.get_task(task_id)
            if not task or task.get('milestone_id'):
                return
            customer, project = task.get('customer', ''), task.get('project', '')
            if not customer or not project:
                return
            milestones = db.get_milestones_by_names(customer, project)
            if not milestones:
                return
            mid, err = ai_classifier.suggest_milestone(
                task['title'],
                task.get('description', ''),
                task.get('structured_description', ''),
                milestones,
            )
            _guard_note(task_id, err)
            if mid:
                db.update_task(task_id, {'milestone_id': mid})
                name = next((m['name'] for m in milestones if m['id'] == mid), '')
                db.log_activity(task_id, 'KI', f'Meilenstein → {name}')
        except Exception as e:
            print(f'auto milestone {task_id}: {type(e).__name__}: {e}')
    threading.Thread(target=_run, daemon=True).start()


def auto_correct_title_async(task_id, original_title):
    """Prüft den Aufgabentitel im Hintergrund auf Rechtschreib-/Grammatikfehler
    (reine Korrektur, keine Umformulierung — `ai_classifier.correct_text`). Schreibt
    nur bei tatsächlicher Änderung und nur, wenn der Titel zwischenzeitlich nicht von
    Hand geändert wurde (clobber-sicher). Blockiert nie das Speichern."""
    def _run():
        try:
            src = (original_title or '').strip()
            if not src:
                return
            fixed, err = ai_classifier.correct_text(src)
            fixed = (fixed or '').strip()
            _guard_note(task_id, err)
            if err or not fixed or fixed == src:
                return
            # Zwischenzeitliche Handänderung nicht überschreiben
            task = db.get_task(task_id)
            if not task or (task.get('title') or '').strip() != src:
                return
            db.update_task(task_id, {'title': fixed})
            db.log_activity(task_id, 'KI', f'Titel korrigiert (Rechtschreibung): „{src}" → „{fixed}"')
        except Exception as e:
            print(f'auto title {task_id}: {type(e).__name__}: {e}')
    threading.Thread(target=_run, daemon=True).start()


def _spellcheck_title_parallel(title):
    """Startet die reine Rechtschreib-/Grammatikkorrektur des Titels (dieselbe Funktion
    und derselbe Prompt wie `auto_correct_title_async`) parallel zum Klassifizierungs-Call
    — der KI-Vorschlag im Modal kostet dadurch keinen zweiten Wartetakt. Rückgabe: eine
    Funktion, die den korrigierten Titel liefert; '' heißt „keine Änderung / Schalter aus /
    Fehler". Blockiert den KI-Vorschlag nie (Join mit Timeout, Fehler werden geschluckt)."""
    src = (title or '').strip()
    settings = db.get_settings()
    if (not src or settings.get('title_spellcheck', '1') != '1'
            or settings.get('ai_provider') == 'disabled'):
        return lambda: ''
    out = {}

    def _run():
        try:
            fixed, err = ai_classifier.correct_text(src)
            fixed = (fixed or '').strip()
            if not err and fixed and fixed != src:
                out['title'] = fixed
        except Exception as e:
            print(f'classify title spellcheck: {type(e).__name__}: {e}')

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()

    def _result():
        thread.join(timeout=int(settings.get('ai_timeout', '120') or 120) + 5)
        return out.get('title', '')

    return _result


# Server-erzeugte Read-only-/Steuer-Keys, die ein Client im Body mitschicken darf,
# ohne dass sie als „ignoriert" gemeldet werden (z.B. Voll-Objekt-Echo).
_TASK_KNOWN_EXTRA = {'via', 'subtask_count', 'booked_hours', 'plan_ahead', 'pred_count', 'succ_count', 'open_pred_count', 'ignore_deps', 'subtask_id', 'subtask_title', 'ignored_fields', 'ai_text_pending',
                     'budget_release', 'series'}


def _ignored_task_fields(body):
    """Felder, die der Client geschickt hat, die der Server aber nicht kennt (keine
    echte tasks-Spalte, kein bekannter Steuer-/Read-only-Key). Wird in der Antwort
    zurückgemeldet — kein stilles Verwerfen."""
    known = set(db.task_columns()) | _TASK_KNOWN_EXTRA
    return [k for k in body if k not in known]


_TEXT_LIMITS = {'title': 1000, 'description': 200000, 'structured_description': 200000, 'customer': 500,
                'project': 500, 'ticket_id': 200, 'tags': 2000, 'participants': 5000, 'next_step': 1000,
                'task_type': 200, 'milestone_id': 100, 'contact_id': 100, 'parent_task_id': 100}


def _validate_task_fields(body, creating):
    """Grundvalidierung vor jedem Schreiben (Anlage/Änderung): Pflichtfeld, Enum-
    und Zahlen-/Datumsprüfung. Vorher landeten ungültige Werte (leerer Titel,
    status=INVALID, role=NONEXISTENT, due_date=2026-99-99, estimated_hours="abc")
    unvalidiert in der DB — Letzteres führte beim Protokollieren der Änderung
    sogar erst NACH dem Schreiben zu einem
    500 (Audit 2026-10). Rückgabe: Fehlertext oder None."""
    for field, limit in _TEXT_LIMITS.items():
        value = body.get(field)
        if value is None or isinstance(value, str):
            pass
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            body[field] = value = str(value)
        else:
            return f'{field} muss Text sein.'
        if value and len(value) > limit:
            return f'{field} ist zu lang (höchstens {limit} Zeichen).'
    if creating and not str(body.get('title') or '').strip():
        return 'Titel ist Pflicht.'
    if 'title' in body and not creating and not str(body.get('title') or '').strip():
        return 'Titel darf nicht leer sein.'
    if 'status' in body and body['status'] not in STATUSES:
        return f'Ungültiger Status: {body["status"]!r}'
    if 'priority' in body and body['priority'] not in PRIORITIES:
        return f'Ungültige Priorität: {body["priority"]!r}'
    if 'role' in body:
        role = body.get('role') or 'inbox'
        if role != 'inbox' and role not in db.get_employees():
            return f'Unbekannte Rolle: {role!r}'
    for field in ('due_date', 'followup_date'):
        if body.get(field):
            day = db.iso_day(body[field])
            if day is None:
                return f'Ungültiges Datum bei {field}: {str(body[field])[:40]!r}'
            body[field] = day
    if body.get('estimated_hours') not in (None, ''):
        try:
            hours = float(body['estimated_hours'])
        except (TypeError, ValueError):
            return 'Aufwand muss eine Zahl sein.'
        if not math.isfinite(hours) or hours < 0 or hours > 1000:
            return 'Aufwand muss zwischen 0 und 1000 Stunden liegen.'
    if 'adhoc' in body:
        if body['adhoc'] not in (True, False, 0, 1, None):
            return 'adhoc muss true oder false sein.'
        body['adhoc'] = 1 if body['adhoc'] else 0
    if body.get('remaining_hours') not in (None, ''):
        try:
            rest = float(body['remaining_hours'])
        except (TypeError, ValueError):
            return 'Restaufwand muss eine Zahl sein.'
        if not math.isfinite(rest) or rest < 0 or rest > 1000:
            return 'Restaufwand muss zwischen 0 und 1000 Stunden liegen.'
    return None


def _series_error(e, status=400):
    return jsonify({'error': str(e), 'code': e.code}), status


def _pop_series(body, after):
    """`series` aus dem Body nehmen und prüfen, bevor irgendetwas gespeichert wird. `after` = Stand
    der Aufgabe nach dem Speichern. Rückgabe (Regel oder None, Fehlerantwort oder None); bei einer
    neuen Serie steht der Aufwand schon im Body, damit die Budgetregeln ihn bei der Anlage sehen."""
    raw = body.pop('series', None)
    if not raw:
        return None, None
    try:
        rule = series.validate(raw)
        info = series.check(after, rule)
    except series.SeriesError as e:
        return None, _series_error(e)
    if info and not after.get('id'):
        body['estimated_hours'] = rule['quota_hours'] if rule['budget_mode'] == 'quota' else info['hours']
    return rule, None


@api_bp.post('/series/preview')
def series_preview():
    """Termine und Budget einer Serie vor dem Speichern: {series, role, customer, project}."""
    body = request.get_json(silent=True) or {}
    role = str(body.get('role') or '')
    vis = _visible_roles()
    if vis is not None and (role or 'inbox') not in vis:
        return jsonify({'error': 'Keine Berechtigung für diese Rolle'}), 403
    customer, project = str(body.get('customer') or ''), str(body.get('project') or '')
    try:
        out = series.preview(series.validate(body.get('series')), role, customer, project)
    except series.SeriesError as e:
        return _series_error(e)
    out['project_rest'] = db.project_budget_summary(customer, project)['remaining'] if project else None
    return jsonify(out)


@api_bp.get('/tasks/<task_id>/series')
def get_task_series(task_id):
    _task, err = _task_or_404(task_id)
    return err or jsonify(series.detail(task_id))


@api_bp.patch('/tasks/<task_id>/series/<occ_id>')
def change_task_occurrence(task_id, occ_id):
    """Einen Termin ändern: {date?, hours?, state: planned|cancelled}."""
    _task, err = _task_or_404(task_id)
    if err:
        return err
    try:
        series.change_occurrence(task_id, occ_id, request.get_json(silent=True) or {},
                                 session.get('username', ''))
    except series.SeriesError as e:
        return _series_error(e, 404 if e.code == 'not_found' else 400)
    return jsonify(series.detail(task_id))


@api_bp.post('/tasks')
def create_task():
    body = request.get_json(silent=True) or {}
    err = _validate_task_fields(body, creating=True)
    if err:
        return jsonify({'error': err}), 400
    vis = _visible_roles()
    if vis is not None and (body.get('role') or 'inbox') not in vis:
        return jsonify({'error': 'Keine Berechtigung für diese Rolle'}), 403
    if not _assign_ok(body.get('role')):
        return _reassign_denied()
    ignored = _ignored_task_fields(body)
    # Herkunft bestimmt der Server, nie der Client (kein Spoofing)
    via = body.pop('via', '')
    body.pop('created_by', None)
    body.pop('created_via', None)
    body['created_by']  = session.get('username', '')
    body['created_via'] = 'app' if via == 'app' else 'manuell'
    rule, serr = _pop_series(body, {**body, 'role': body.get('role') or 'inbox'})
    if serr:
        return serr
    # Unteraufgabe? Parent muss existieren und selbst Top-Level sein (nur eine Ebene).
    parent_id = (body.get('parent_task_id') or '').strip()
    parent = None
    if parent_id:
        parent, perr = _task_or_404(parent_id)   # unsichtbarer Parent = wie nicht vorhanden
        if perr or (parent.get('parent_task_id') or ''):
            return jsonify({'error': 'Ungültige Hauptaufgabe'}), 400
    # Unteraufgaben dürfen den Kunden ihrer Hauptaufgabe behalten
    if str(body.get('customer') or '').strip().lower() != ((parent or {}).get('customer') or '').strip().lower():
        herr = _hidden_customer_error(body.get('customer'))
        if herr:
            return herr
    crerr = _check_change_request(body, {}, parent)
    if crerr:
        return crerr
    release, rerr = _pop_budget_release(body, {**body, 'parent_task_id': parent_id})
    if rerr:
        return rerr
    task = db.create_task(body)
    _log_task_created(task, session.get('username', ''),
                      'Unteraufgabe erstellt' if parent_id else 'Aufgabe erstellt')
    if rule:
        series.set_series(task['id'], rule, session.get('username', ''))
        task = db.get_task(task['id'])
    if release:
        task = db.set_budget_release(task['id'], True, session.get('username', ''),
                                     session.get('user_id', ''))
    settings = db.get_settings()
    # Meilenstein-Automatik nur für Top-Level-Aufgaben (Unteraufgaben erben ihn vom Parent).
    if not parent_id and not task.get('milestone_id') and settings.get('milestone_auto_assign') == '1':
        auto_assign_milestone_async(task['id'])
    # Titel-Rechtschreibprüfung im Hintergrund (reine Korrektur, gilt auch für Unteraufgaben).
    if settings.get('title_spellcheck', '1') == '1' and settings.get('ai_provider') != 'disabled':
        auto_correct_title_async(task['id'], task.get('title', ''))
    if ignored:
        task['ignored_fields'] = ignored
    gap = db.get_schedule_gaps(task_ids=[task['id']]).get(task['id'])
    if gap:
        task['schedule_gap'] = gap
    return jsonify(task), 201


@api_bp.get('/tasks/<task_id>/subtasks')
def get_subtasks(task_id):
    _task, err = _task_or_404(task_id)
    if err:
        return err
    # Unteraufgaben sind vollwertige Aufgaben mit eigener Rolle — die Sichtbarkeit der
    # Hauptaufgabe sagt nichts über sie. Verdeckte nennt nur /related-hidden (ohne Details).
    return jsonify(_filter_tasks(db.get_subtasks(task_id), _visible_roles()))


@api_bp.get('/tasks/<task_id>/related-hidden')
def get_related_hidden(task_id):
    """Verbundene Aufgaben (Haupt-/Unteraufgabe, Geschwister), die der Benutzer NICHT
    sehen darf: nur Anzahl je Team/Standort — keine IDs, Titel oder sonstigen Details.
    Antwort: {hidden: [{team, location, count}]} (Namen, '' wenn nicht zugeordnet)."""
    task, err = _task_or_404(task_id)
    if err:
        return err
    vis = _visible_roles()
    if vis is None:
        return jsonify({'hidden': []})
    parent_id = task.get('parent_task_id') or ''
    related = db.get_subtasks(parent_id or task_id)
    if parent_id:
        parent = db.get_task(parent_id)
        if parent:
            related.append(parent)
    emps  = db.get_employees()
    teams = {x['id']: x.get('name') or '' for x in db.get_teams()}
    locs  = {x['id']: x.get('name') or '' for x in db.get_locations()}
    groups = {}
    for rel in related:
        role = rel.get('role') or 'inbox'
        if rel['id'] == task_id or rel.get('archived') or role in vis:
            continue
        emp = emps.get(role) or {}
        key = (teams.get(emp.get('team_id') or '', ''), locs.get(emp.get('location_id') or '', ''))
        groups[key] = groups.get(key, 0) + 1
    return jsonify({'hidden': [{'team': team, 'location': loc, 'count': n}
                               for (team, loc), n in sorted(groups.items())]})


# ── Aufgabenverkettung (N:N, Finish-to-Start) ────────────────────────────────

_DEP_ERR_STATUS = {'missing': 404, 'self': 409, 'duplicate': 409, 'parent_child': 409, 'cycle': 409}


def _dep_view(entries):
    """Nur sichtbare Gegenstellen mit Titel ausgeben; verdeckte zählen nur (kein Existenz-Orakel)."""
    vis = _visible_roles()
    shown = [e for e in entries if vis is None or (e['role'] or 'inbox') in vis]
    return shown, len(entries) - len(shown)


@api_bp.get('/tasks/<task_id>/dependencies')
def get_task_dependencies(task_id):
    _task, err = _task_or_404(task_id)
    if err:
        return err
    deps = db.get_dependencies(task_id)
    preds, hp = _dep_view(deps['predecessors'])
    succs, hs = _dep_view(deps['successors'])
    return jsonify({'predecessors': preds, 'successors': succs,
                    'hidden_predecessors': hp, 'hidden_successors': hs,
                    'conflicts': db.chain_conflicts(task_id)})


def _dep_order_error(low):
    """409 zu einer Frist vor dem Vorgänger. Ein Vorgänger ohne Sichtrecht bleibt namenlos."""
    vis = _visible_roles()
    title = low['title'] if vis is None or low['role'] in vis else ''
    day = f'{date.fromisoformat(low["earliest"]):%d.%m.%Y}'
    return jsonify({'error': f'Die Frist liegt vor dem Ende des Vorgängers{f" „{title}“" if title else ""}. '
                             f'Frühester Termin: {day}.',
                    'code': 'dep_order', 'earliest': low['earliest'], 'predecessor': title}), 409


def _visible_moves(moves):
    vis = _visible_roles()
    shown = [m for m in moves if vis is None or (m['role'] or 'inbox') in vis]
    return shown, len(moves) - len(shown)


@api_bp.post('/tasks/<task_id>/dependencies')
def add_task_dependency(task_id):
    """Body: {predecessor_id} (diese Aufgabe wird Nachfolger) ODER {successor_id}."""
    task, err = _task_or_404(task_id)
    if err:
        return err
    body = request.get_json(silent=True) or {}
    pred_id = str(body.get('predecessor_id') or '').strip()
    succ_id = str(body.get('successor_id') or '').strip()
    if bool(pred_id) == bool(succ_id):
        return jsonify({'error': 'Genau eines von predecessor_id / successor_id angeben.'}), 400
    other_id = pred_id or succ_id
    other, err = _task_or_404(other_id)
    if err:
        return err
    try:
        db.add_dependency(pred_id or task_id, succ_id or task_id, session.get('username', ''))
    except db.DependencyError as e:
        return jsonify({'error': str(e), 'code': e.code}), _DEP_ERR_STATUS.get(e.code, 409)
    me = session.get('username', '')
    if pred_id:
        db.log_activity(task_id, me, f'Vorgänger hinzugefügt: {other["title"]}')
        db.log_activity(other_id, me, f'Nachfolger hinzugefügt: {task["title"]}')
    else:
        db.log_activity(task_id, me, f'Nachfolger hinzugefügt: {other["title"]}')
        db.log_activity(other_id, me, f'Vorgänger hinzugefügt: {task["title"]}')
    # Verketten allein verschiebt nichts; liegen die Termine falsch, bietet der Dialog „Neu planen" an
    found = db.chain_conflicts(pred_id or task_id)
    return jsonify({'ok': True, 'violates': bool(found['dates'] or found['days'])}), 201


@api_bp.delete('/tasks/<task_id>/dependencies/<other_id>')
def remove_task_dependency(task_id, other_id):
    """?as=pred → other ist Vorgänger dieser Aufgabe (Standard); ?as=succ → Nachfolger."""
    task, err = _task_or_404(task_id)
    if err:
        return err
    other, err = _task_or_404(other_id)
    if err:
        return err
    as_succ = request.args.get('as') == 'succ'
    pred_id, succ_id = (task_id, other_id) if as_succ else (other_id, task_id)
    if not db.remove_dependency(pred_id, succ_id):
        return jsonify({'error': 'Nicht gefunden'}), 404
    me = session.get('username', '')
    db.log_activity(task_id, me, f'Verkettung entfernt: {other["title"]}')
    db.log_activity(other_id, me, f'Verkettung entfernt: {task["title"]}')
    return jsonify({'ok': True})


def _dep_plan_for(task_id, body):
    """(due, old_due), Fehler — old_due optional: Frist vor einer schon gespeicherten Änderung."""
    due = str(body.get('due_date') or '').strip()
    old = str(body.get('old_due_date') or '').strip()
    if not due and not old:      # ohne Datum: gespeicherten Stand samt dieser Aufgabe prüfen
        return (None, None), None
    try:
        date.fromisoformat(due)
        if old:
            date.fromisoformat(old)
    except ValueError:
        return (None, None), (jsonify({'error': 'due_date/old_due_date müssen ISO (YYYY-MM-DD) sein'}), 400)
    return (due, old), None


@api_bp.post('/tasks/<task_id>/dependencies/preview')
def preview_dependency_cascade(task_id):
    """Vorschau: Folgetermine, wenn die Frist dieser Aufgabe auf due_date gesetzt wird. Ohne
    due_date („Nachfolger neu planen"): was an der bestehenden Kette zu früh liegt."""
    _task, err = _task_or_404(task_id)
    if err:
        return err
    (due, old), err = _dep_plan_for(task_id, request.get_json(silent=True) or {})
    if err:
        return err
    plan = db.dependency_plan(task_id, due, old)
    moves, hidden = _visible_moves(plan['moves'])
    return jsonify({'moves': moves, 'hidden': hidden, 'skipped': plan['skipped']})


@api_bp.post('/tasks/<task_id>/dependencies/apply')
def apply_dependency_cascade(task_id):
    """Übernimmt die Vorschau (nur die gewählten task_ids, Standard alle). Bedingte Updates:
    steht eine Frist inzwischen anders da als in der Vorschau, landet sie in `conflicts`."""
    _task, err = _task_or_404(task_id)
    if err:
        return err
    body = request.get_json(silent=True) or {}
    (due, old), err = _dep_plan_for(task_id, body)
    if err:
        return err
    plan = db.dependency_plan(task_id, due, old)
    chosen = body.get('task_ids')
    chosen = None if chosen is None else {str(x) for x in chosen}
    vis = _visible_roles()
    me = session.get('username', '')
    done, conflicts, roles = 0, [], set()
    for m in plan['moves']:
        if chosen is not None and m['id'] not in chosen:
            continue
        if vis is not None and (m['role'] or 'inbox') not in vis:
            conflicts.append({'id': m['id'], 'kind': 'task'})
            continue
        if db.claim_task_due(m['id'], m['old_due'], m['new_due']):
            done += 1
            roles.add(m['role'] or '')
            db.log_activity(m['id'], me, f'{_LOGGED_FIELDS["due_date"]} → {m["new_due"]} '
                                         f'(mit Vorgänger verschoben: {m["via"]})')
        else:
            conflicts.append({'id': m['id'], 'kind': 'task', 'title': m['title']})
    rescheduled = []
    if due and body.get('reschedule', True):
        for role in sorted(roles - {'', 'inbox'}):
            db.reschedule_role(role)
            rescheduled.append(role)
    days = db.replan_chain(task_id) if not due else 0
    return jsonify({'tasks_updated': done, 'conflicts': conflicts, 'rescheduled_roles': rescheduled,
                    'days_replanned': days})


def _notify_dependents_free(task, actor):
    """Glockenhinweis „Vorgänger erledigt — Nachfolger startbereit": an die Benutzer der
    Rolle des Nachfolgers (ohne Inbox: an den Projekt-Owner), nie an den Akteur selbst.
    Ein Meldungsfehler darf das Speichern der Aufgabe nie scheitern lassen."""
    try:
        for s in db.newly_free_successors(task['id']):
            full = db.get_task(s['id']) or {}
            role = full.get('role') or 'inbox'
            if role == 'inbox':
                proj = db.get_project_by_names(full.get('customer', ''), full.get('project', ''))
                role = (proj or {}).get('owner_role') or ''
            detail = json.dumps({'title': full.get('title', ''), 'ticket': full.get('ticket_id', ''),
                                 'customer': full.get('customer', ''), 'project': full.get('project', ''),
                                 'pred': task.get('title', '')}, ensure_ascii=False)
            for uid in db.users_by_employee_role(role, exclude_username=actor or ''):
                db.add_notice(uid, 'dep_free', 1, detail, task_id=s['id'])
    except Exception:
        pass


@api_bp.put('/tasks/reorder')
def reorder_tasks():
    body = request.get_json(silent=True) or {}
    role = str(body.get('role') or '')
    vis = _visible_roles()
    if vis is not None and (role or 'inbox') not in vis:
        return jsonify({'error': 'Keine Berechtigung für diese Rolle'}), 403
    order = body.get('order', [])
    if not isinstance(order, list):
        return jsonify({'error': 'order muss eine Liste sein'}), 400
    db.reorder_tasks(role, [str(x) for x in order][:2000])
    return jsonify({'ok': True})


@api_bp.get('/tasks/<task_id>/contact')
def task_contact(task_id):
    """Ansprechpartner einer sichtbaren Aufgabe, auch wenn er oder ihr Kunde nach Standort verborgen
    oder er inzwischen inaktiv ist: genau diese eine Person, keine Adressen."""
    task, err = _task_or_404(task_id)
    if err:
        return err
    c, p, cid = (task.get('customer') or ''), (task.get('project') or ''), (task.get('contact_id') or '')
    key = (c.strip().lower(), p.strip().lower())
    hits = db.resolve_contacts([(c, p, cid)])
    # Der eingetragene zählt auch inaktiv, sofern er zum Kunden der Aufgabe gehört
    own = db.get_contact(cid) if cid else None
    if own and ((db.get_customer(own['customer_id']) or {}).get('name') or '').strip().lower() != key[0]:
        own = None
    contact = own or (hits.get(key) or {}).get('contact')
    return jsonify({'contact': {k: contact.get(k, '') for k in
                                ('id', 'first_name', 'last_name', 'email', 'phone', 'mobile')} if contact else None})


@api_bp.put('/tasks/<task_id>')
def update_task(task_id):
    old, err = _task_or_404(task_id)
    if err:
        return err
    body = request.get_json(silent=True) or {}
    # Lost-Update-Schutz: der Aufgabendialog schickt den gelesenen Versionsstand mit.
    # Clients ohne diese Angabe (App, MCP, Ingest, Inline-Edits) schreiben wie bisher.
    base_updated = body.pop('base_updated_at', None) or None
    if base_updated is not None and not isinstance(base_updated, str):
        return jsonify({'error': 'base_updated_at muss ein Text sein'}), 400
    verr = _validate_task_fields(body, creating=False)
    if verr:
        return jsonify({'error': verr}), 400
    if 'customer' in body and str(body['customer'] or '').strip().lower() != (old.get('customer') or '').strip().lower():
        herr = _hidden_customer_error(body['customer'])
        if herr:
            return herr
    elif _hidden_customer(old.get('customer')):
        # Der Dialog kennt Projekte und Ansprechpartner dieses Kunden nicht: Zuordnung behalten
        for field in ('project', 'milestone_id', 'contact_id'):
            body.pop(field, None)
    # Archiviert wird nur Erledigtes (Archiv-Regel): kein Archivieren offener Aufgaben,
    # auch nicht über das Feld `archived` im Schreibpfad.
    if body.get('archived') and body.get('status', old.get('status')) != 'Erledigt':
        return jsonify({'error': 'Nur erledigte Aufgaben können archiviert werden.'}), 400
    if 'role' in body:
        vis = _visible_roles()
        new_role = body.get('role') or 'inbox'
        if vis is not None and new_role not in vis:
            return jsonify({'error': 'Keine Berechtigung für diese Rolle'}), 403
        if not _assign_ok(new_role, old.get('role')):
            return _reassign_denied()
    # Manuelle Zuweisung erledigt die Planung → „Manuell planen"-Kennzeichen automatisch löschen
    if (old and old.get('manual_planning') and body.get('role')
            and body['role'] != old.get('role') and 'manual_planning' not in body):
        body['manual_planning'] = 0
    # Verkettung: „In Bearbeitung"/„Erledigt" vor dem Vorgänger ist erlaubt, aber nie still —
    # der Dialog fragt nach und schickt dann ignore_deps. Nur diese Web-Route fragt; MCP,
    # Ingest und Massenpfade schreiben wie bisher (kein hartes Sperren, s. docs/dev/board-features.md).
    ignore_deps = bool(body.pop('ignore_deps', False))
    if (not ignore_deps and body.get('status') in ('In Bearbeitung', 'Erledigt')
            and body.get('status') != old.get('status')):
        open_preds = db.open_predecessors(task_id)
        if open_preds:
            vis = _visible_roles()
            shown = [{'id': p['id'], 'title': p['title'], 'status': p['status'],
                      'due_date': p['due_date']}
                     for p in open_preds if vis is None or (p['role'] or 'inbox') in vis]
            return jsonify({'error': 'Vorgänger sind noch nicht erledigt.', 'code': 'blocked',
                            'predecessors': shown, 'hidden': len(open_preds) - len(shown)}), 409
    has_rule = 'series' in body
    rule, serr = _pop_series(body, {**old, **body})
    if serr:
        return serr
    ignored = _ignored_task_fields(body)
    if old.get('recurring') and not has_rule:   # Werte der Serie: nicht still verwerfen
        ignored += [k for k in sorted(db.series_owned_fields(task_id, body))
                    if (body[k] or 0) != (old.get(k) or 0)]
    crerr = _check_change_request(
        body, old, db.get_task(old['parent_task_id']) if old.get('parent_task_id') else None)
    if crerr:
        return crerr
    # Verkettung: eine neu gesetzte Frist vor dem Ende des Vorgängers wird nicht gespeichert.
    # Wird sie nur durch Aufwand/Zuständigen zu früh, rückt db.update_task sie selbst nach.
    if body.get('due_date') and body['due_date'] != (old.get('due_date') or ''):
        low = db.dependency_violation({**old, **body}, body['due_date'])
        if low:
            return _dep_order_error(low)
    release, rerr = _pop_budget_release(body, {**old, **{k: body[k] for k in ('customer', 'project')
                                                         if k in body}})
    if rerr:
        return rerr
    try:
        task = db.update_task(task_id, body, expected_updated_at=base_updated,
                              username=session.get('username', ''))
    except db.StaleTaskError as e:
        if not e.current:
            return jsonify({'error': 'Not found'}), 404
        return jsonify({'error': 'Die Aufgabe wurde in der Zwischenzeit von jemand anderem '
                                 'geändert.', 'code': 'stale',
                        'current_updated_at': e.current.get('updated_at', '')}), 409
    except sqlite3.IntegrityError:
        return jsonify({'error': 'Diese Ticketnummer gehört schon zu einer anderen Aufgabe '
                                 'aus dem Fremdsystem.', 'code': 'ticket_taken'}), 409
    if not task:
        return jsonify({'error': 'Not found'}), 404
    moved = task.pop('moved_successors', [])
    if old:
        _log_task_changes(old, task, session.get('username', ''))
        # Kunde von Hand gesetzt/korrigiert → Absenderdomain der Mail dazulernen
        # (nie von einem Kunden weg, den der Benutzer nach Standort gar nicht sieht)
        if old.get('customer') != task.get('customer') and not _hidden_customer(old.get('customer')):
            _learn_email_domain(task, old.get('customer'), task.get('customer'),
                                session.get('username', ''))
    if rule:
        series.set_series(task_id, rule, session.get('username', ''))
    elif has_rule and old.get('recurring'):
        series.remove_series(task_id, session.get('username', ''))
    if has_rule:
        task = db.get_task(task_id)
    if release is not None:   # nach dem Speichern: gilt für den neuen Aufwand
        task = db.set_budget_release(task_id, release, session.get('username', ''),
                                     session.get('user_id', ''))
    if moved:
        task['moved_successors'], task['moved_hidden'] = _visible_moves(moved)
    if ignored:
        task['ignored_fields'] = ignored
    gap = db.get_schedule_gaps(task_ids=[task_id]).get(task_id)
    if gap:
        task['schedule_gap'] = gap
    return jsonify(task)


@api_bp.delete('/tasks/<task_id>')
def delete_task(task_id):
    if not auth.can_delete_tasks(auth.current_user()):
        return jsonify({'error': 'Keine Berechtigung zum Löschen von Aufgaben'}), 403
    _task, err = _task_or_404(task_id)   # unsichtbare Aufgabe → 404, nicht löschbar
    if err:
        return err
    # Gebuchte Zeiten sind Abrechnungsgrundlage — Löschen darf sie nicht
    # stillschweigend mitreißen (Audit 2026-10). Archivieren bleibt der Weg.
    hours = db.task_time_entry_hours(task_id)
    if hours > 0:
        return jsonify({'error': 'Diese Aufgabe hat gebuchte Zeiten und kann nicht gelöscht werden — bitte archivieren.',
                        'code': 'has_time_entries', 'hours': round(hours, 2)}), 409
    db.delete_task(task_id)
    return jsonify({'ok': True})


@api_bp.get('/tasks/<task_id>/activity')
def get_task_activity(task_id):
    _task, err = _task_or_404(task_id)
    if err:
        return err
    return jsonify(db.get_activity(task_id))


@api_bp.get('/tasks/<task_id>/budget-history')
def get_task_budget_history(task_id):
    _task, err = _task_or_404(task_id)
    if err:
        return err
    return jsonify(db.get_budget_history(task_id))


@api_bp.get('/tasks/<task_id>/history')
def get_task_history(task_id):
    """Aufgabenhistorie: alle Aktivitäten, `budget` kennzeichnet Budgetvorgänge."""
    _task, err = _task_or_404(task_id)
    if err:
        return err
    return jsonify(db.get_task_history(task_id))


# ── Budgetfreigabe (Regelwerk: db.apply_budget_rules) ────────────────────────

def _may_release_budget(task):
    """Budget freigeben/zurücknehmen: Admins, Planer und der Projekt-Owner."""
    user = auth.current_user()
    if auth.is_read_only(user):
        return False
    if auth.can_plan(user):
        return True
    own = user.get('employee_role') or ''
    return bool(own) and _project_owner_role(task) == own


def _check_change_request(body, old, parent):
    """Kennzeichen „Neuanforderung": Pflichtangaben (db.change_request_error) und Recht.
    Setzen darf es jeder Bearbeiter, entfernen nur, wer Budgets freigeben darf — gemessen am
    BISHERIGEN Projekt, sonst verschaffte ein Projektwechsel das Recht. Fehlerantwort oder None."""
    if 'change_request' in body:
        if body['change_request'] not in (True, False, None):   # 0/1 sind in Python gleichwertig
            return jsonify({'error': 'change_request muss true oder false sein.'}), 400
        body['change_request'] = 1 if body['change_request'] else 0
        if old.get('change_request') and not body['change_request'] and not _may_release_budget(parent or old):
            return jsonify({'error': 'Das Kennzeichen „Nachtrag“ entfernen dürfen nur Planer, '
                                     'Admins und der Projektleiter.',
                            'code': 'change_request_denied'}), 403
    if not {'change_request', 'estimated_hours', 'project'} & set(body):
        return None
    bad = db.change_request_error({**old, **body}, parent)
    if not bad and old and 'project' in body and not str(body['project'] or '').strip() and not parent:
        # Hauptaufgabe verliert ihr Projekt: auch ihre gekennzeichneten Unteraufgaben verlören es
        if any(s.get('change_request') for s in db.get_subtasks(old['id'])):
            bad = ('change_request_project', 'Eine Unteraufgabe ist als Nachtrag gekennzeichnet — '
                                             'die Hauptaufgabe braucht ein Projekt.')
    return (jsonify({'error': bad[1], 'code': bad[0]}), 400) if bad else None


def _pop_budget_release(body, target):
    """Steuerfeld `budget_release` (true/false) aus dem Body nehmen und prüfen. `target` =
    Aufgabe, wie sie nach dem Speichern aussieht. Rückgabe (True|False|None, Fehlerantwort)."""
    if 'budget_release' not in body:
        return None, None
    value = body.pop('budget_release')
    if value is None:
        return None, None
    if value not in (True, False):   # 0/1 sind in Python gleichwertig
        return None, (jsonify({'error': 'budget_release muss true oder false sein.'}), 400)
    if target.get('parent_task_id'):
        return None, (jsonify({'error': 'Für Unteraufgaben gilt die Budgetfreigabe der Hauptaufgabe.'}), 400)
    if not _may_release_budget(target):
        return None, (jsonify({'error': 'Budgets freigeben dürfen nur Planer, Admins und der Projektleiter.',
                               'code': 'budget_release_denied'}), 403)
    return bool(value), None


@api_bp.get('/budget-release/preview')
def budget_release_preview():
    """Für den Aufgabendialog: darf der Benutzer bei diesem Kunden/Projekt freigeben, und
    wie viel Projektbudget ist noch unverteilt (None = kein Projektbudget)?"""
    customer = request.args.get('customer', '').strip()
    project  = request.args.get('project', '').strip()
    s = db.project_budget_summary(customer, project)
    row = db.get_project_by_names(customer, project)
    if _hidden_customer(customer) or row and not _project_budget_filter()(row):
        s = {'budget': None, 'remaining': None}
    return jsonify({'may_release': _may_release_budget({'customer': customer, 'project': project}),
                    'budget': s['budget'], 'remaining': s['remaining']})


_UNRELEASED_TEXT = 'Das Budget dieser Aufgabe ist noch nicht freigegeben. '


def _release_gate(task):
    """Zeiterfassung ohne Budgetfreigabe (Admin → Budget & Zeiten, db.unreleased_mode): None = frei
    buchbar, sonst {'mode': 'block'|'warn', 'text'}. Unteraufgaben folgen der Hauptaufgabe."""
    mode = db.unreleased_mode()
    if mode == 'allow':
        return None
    root = (db.get_task(task['parent_task_id']) if task.get('parent_task_id') else None) or task
    # Issue #22: Ad-hoc-Aufgaben und Aufgaben ohne Projekt sind sofort buchbar; ungedeckte
    # Stunden landen in der Budgetklärung
    if root.get('budget_released') or root.get('adhoc') or not (root.get('project') or '').strip():
        return None
    return {'mode': mode, 'text': _UNRELEASED_TEXT + (
        'Zeiten können erst nach der Freigabe durch Planer oder Projektleiter erfasst werden.'
        if mode == 'block' else 'Die Zeit wurde trotzdem gespeichert.')}


def _gate_error(gate):
    return {'error': gate['text'], 'code': 'budget_not_released'}


# ── User-Settings (Board-Layout des angemeldeten Benutzers) ──────────────────

@api_bp.get('/user-settings')
def get_user_settings():
    return jsonify(db.get_user_settings(session['user_id']))


@api_bp.put('/user-settings')
def put_user_settings():
    body = request.get_json(silent=True) or {}
    # Wert-Länge deckeln — verhindert DB-Aufblähung über das Settings-API
    allowed = {k: str(v)[:5000] for k, v in body.items()
               if k in USER_SETTING_KEYS}
    if allowed:
        db.set_user_settings(session['user_id'], allowed)
    return jsonify({'ok': True})


# ── Systemsprache (pro Benutzer) ─────────────────────────────────────────────

# Verfügbare Sprachen — muss mit AVAILABLE_LANGS in static/i18n.js übereinstimmen.
LANGUAGES = ('en', 'de')


@api_bp.post('/set-language')
def set_language():
    body = request.get_json(silent=True) or {}
    lang = (body.get('language') or '').strip().lower()
    if lang not in LANGUAGES:
        return jsonify({'error': 'Unbekannte Sprache'}), 400
    db.update_user(session['user_id'], {'language': lang})
    return jsonify({'ok': True, 'language': lang})


# ── Config / Stats ───────────────────────────────────────────────────────────

@api_bp.get('/config')
def get_config():
    from config import APP_VERSION
    roles = ROLES
    vis = _visible_roles()
    if vis is not None:
        # Das Board baut Spalten auch aus den Standard-Rollen — mitfiltern
        roles = {r: v for r, v in ROLES.items() if r in vis}
    import json
    settings = db.get_settings()
    try:
        ms_template = json.loads(settings.get('milestone_template') or '[]')
    except (ValueError, TypeError):
        ms_template = []
    return jsonify({'roles': roles, 'statuses': STATUSES,
                    'visible_roles': sorted(vis) if vis is not None else None,
                    'priorities': PRIORITIES,
                    'participants': [p['name'] for p in db.get_participants()],
                    'activity_types': db.activity_type_names(),
                    'activity_types_budget': db.activity_types(),
                    'activity_type_warranty': db.warranty_activity_type(),
                    'company_color': settings.get('company_color', ''),
                    'accent_color': settings.get('accent_color', ''),
                    'milestone_template': ms_template,
                    'project_template_default': db.default_project_template(),
                    'ticket_autonumber': settings.get('ticket_autonumber_enabled', '0') == '1',
                    'dispatch_assign_employee': settings.get('dispatch_assign_employee', '1') == '1',
                    # Planungszeitraum: das Board rechnet die Kapazität im Spaltenkopf
                    # über DASSELBE Fenster wie _role_load/_planning_snapshot — sonst
                    # nennen Board und Bestätigungsmaske verschiedene Zahlen.
                    'dispatch_default_days': _dispatch_default_days(),
                    'prio_schedule_days': int(settings.get('prio_schedule_days') or 2),
                    # Tägliche Überfälligkeits-Pill im Board (Admin → Projekte & Aufgaben, Standard aus)
                    'overdue_reminder': settings.get('overdue_remind_enabled', '0') == '1',
                    'absence_kinds': db.absence_kinds(),
                    # Feiertage für die Kapazität im Spaltenkopf (Zwilling der
                    # Python-Rechnung): großzügiges Fenster, die Tabelle ist klein.
                    'holidays': _holidays_for_board(),
                    # Führendes System für Kundenstammdaten — steuert, ob die Stammdaten-UI
                    # customer_number/external_id sperrt (static/stammdaten.js).
                    'customer_master_system': settings.get('customer_master_system', 'none'),
                    'version': APP_VERSION})


# ── Abwesenheiten ────────────────────────────────────────────────────────────

_ABSENCE_PAST_DAYS   = 7     # so weit zurück, damit laufende Abwesenheiten sichtbar bleiben
_ABSENCE_FUTURE_DAYS = 120


def _absence_out(a, details=True):
    """Fassung für den Browser: ohne created_by — das Board rechnet und zeigt damit
    nichts, und es ist eine Personenangabe mehr als nötig. Art und Notiz (z. B. „krank“)
    sehen nur die Person selbst, Planer und Admins; Kollegen bekommen `abwesend`."""
    return {'id':         a['id'],
            'role':       a['role'],
            'start_date': a['start_date'],
            'end_date':   a['end_date'],
            'start_half': a.get('start_half', ''),
            'end_half':   a.get('end_half', ''),
            'kind':       a.get('kind', '') if details else 'abwesend',
            'note':       a.get('note', '') if details else ''}


def _may_edit_absence(role):
    """Admin/Planer darf für jede Rolle, jeder andere nur für die eigene. Keine Freigabe —
    das Werkzeug plant Arbeit, es genehmigt keinen Urlaub."""
    if auth.can_plan(auth.current_user()):
        return True
    user = db.get_user(session.get('user_id', '')) or {}
    return bool(role) and role == (user.get('employee_role') or '')


def _clean_absence(body, pflicht=True):
    """Prüft und normalisiert eine Abwesenheit. Rückgabe (daten, fehler)."""
    role  = str(body.get('role') or '').strip()
    von   = str(body.get('start_date') or '').strip()[:10]
    bis   = str(body.get('end_date') or '').strip()[:10]
    kind  = str(body.get('kind') or 'urlaub').strip()
    if kind.lower() in db.ABSENCE_KINDS:
        kind = kind.lower()
    sh    = str(body.get('start_half') or '').strip().lower()
    eh    = str(body.get('end_half') or '').strip().lower()
    note  = str(body.get('note') or '').strip()[:500]
    if pflicht and (not role or not von or not bis):
        return None, 'Mitarbeiter, Von und Bis sind Pflicht'
    if role and role not in db.get_employees():
        return None, 'Mitarbeiter nicht gefunden'
    if role == 'inbox':
        return None, 'Der Eingang ist kein Mitarbeiter'
    for wert in (von, bis):
        if wert:
            try:
                date.fromisoformat(wert)
            except ValueError:
                return None, f'Kein gültiges Datum: {wert}'
    if von and bis and von > bis:
        return None, 'Von liegt nach Bis'
    if kind not in db.absence_kinds():
        return None, 'Unbekannte Art'
    if sh not in ('', 'pm') or eh not in ('', 'am'):
        return None, 'Ungültige Halbtags-Angabe'
    # Ein einzelner Tag kann nicht gleichzeitig nur vormittags UND nur nachmittags
    # abwesend sein — das wäre ein ganzer Tag und soll auch so erfasst werden.
    if von and von == bis and sh == 'pm' and eh == 'am':
        return None, 'Ein einzelner Tag ist entweder halb oder ganz'
    return {'role': role, 'start_date': von, 'end_date': bis, 'start_half': sh,
            'end_half': eh, 'kind': kind, 'note': note}, ''


@api_bp.get('/task-schedule')
def list_task_schedule():
    """Tagesgenaue Verplanung (`task_day_allocations`) im Anzeigefenster, für die
    Mehrtages-Balken im Kalender. Dieselbe Sichtbarkeitsregel wie /api/absences."""
    von = str(request.args.get('from') or '').strip()[:10] or \
        (date.today() - timedelta(days=_ABSENCE_PAST_DAYS)).isoformat()
    bis = str(request.args.get('to') or '').strip()[:10] or \
        (date.today() + timedelta(days=_ABSENCE_FUTURE_DAYS)).isoformat()
    role = str(request.args.get('role') or '').strip()
    rows = db.get_schedule(role=role, from_=von, to=bis)
    vis = _visible_roles()
    if vis is not None:
        rows = [r for r in rows if r['role'] in vis]
    out = [{'id': r['id'], 'task_id': r['task_id'], 'role': r['role'],
            'date': r['date'], 'hours': r['hours'],
            'ticket_id': r.get('ticket_id') or '', 'title': r.get('title') or '',
            'customer': r.get('customer') or '', 'due_date': r.get('due_date') or '',
            'status': r.get('status') or '', 'priority': r.get('priority') or '',
            'recurring': r.get('recurring') or 0}
           for r in rows]
    gaps = []
    for tid, g in db.get_schedule_gaps(role=role).items():
        if vis is not None and g['role'] not in vis:
            continue
        task = db.get_task(tid) or {}
        gaps.append({**g, 'task_id': tid, 'ticket_id': task.get('ticket_id', ''),
                     'title': task.get('title', '')})
    return jsonify({'items': out, 'gaps': gaps})


@api_bp.post('/my-schedule/rebuild')
def rebuild_my_schedule():
    """Plant die offenen Aufgaben EINER Person neu — sortiert nach Priorität + Frist.
    Body `{role}` = die im Kalender angezeigte Person; ohne Angabe die eigene Rolle.
    Die eigene Spalte darf jeder neu planen, eine fremde nur Admin/Planer (bis 2.157
    plante der Knopf immer die eigene Spalte, auch wenn ein Kollege angezeigt wurde)."""
    body = request.get_json(silent=True) or {}
    user = db.get_user(session.get('user_id', '')) or {}
    own  = (user.get('employee_role') or '').strip()
    role = str(body.get('role') or own).strip()
    if not role or role == 'inbox':
        return jsonify({'error': 'Kein Mitarbeiter-Profil verknüpft'}), 400
    if role != own and not auth.can_plan(user):
        return jsonify({'error': 'Nur Planer dürfen die Planung anderer Mitarbeiter neu berechnen'}), 403
    if role not in db.get_employees():
        return jsonify({'error': 'Unbekannter Mitarbeiter'}), 400
    count = db.reschedule_role(role)
    return jsonify({'ok': True, 'rescheduled': count})


@api_bp.get('/absences')
def list_absences():
    """Abwesenheiten im Anzeigefenster. Ohne Parameter das Standardfenster, das
    Board und Kalender abdecken. Gefiltert über _visible_roles() — dieselbe
    serverseitige Wahrheit wie bei /api/tasks, nicht erst im Browser."""
    von = str(request.args.get('from') or '').strip()[:10] or \
        (date.today() - timedelta(days=_ABSENCE_PAST_DAYS)).isoformat()
    bis = str(request.args.get('to') or '').strip()[:10] or \
        (date.today() + timedelta(days=_ABSENCE_FUTURE_DAYS)).isoformat()
    items = db.get_absences(role=str(request.args.get('role') or '').strip(),
                            from_=von, to=bis, limit=2000)
    vis = _visible_roles()
    if vis is not None:
        items = [a for a in items if a['role'] in vis]
    planner = auth.can_plan(auth.current_user())
    own = (auth.current_user() or {}).get('employee_role') or ''
    return jsonify({'items': [_absence_out(a, planner or (a['role'] and a['role'] == own)) for a in items]})


@api_bp.post('/absences')
def create_absence():
    daten, fehler = _clean_absence(request.get_json(silent=True) or {})
    if fehler:
        return jsonify({'error': fehler}), 400
    if not _may_edit_absence(daten['role']):
        return jsonify({'error': 'Nur für die eigene Abwesenheit berechtigt'}), 403
    return jsonify(db.create_absence(created_by=session.get('username', ''), **daten)), 201


@api_bp.put('/absences/<absence_id>')
def update_absence(absence_id):
    vorhanden = db.get_absence(absence_id)
    if not vorhanden:
        return jsonify({'error': 'Nicht gefunden'}), 404
    body = request.get_json(silent=True) or {}
    daten, fehler = _clean_absence({**vorhanden, **body})
    if fehler:
        return jsonify({'error': fehler}), 400
    # Beide Seiten prüfen: die bisherige Rolle (darf ich das ändern?) und die neue
    # (darf ich es dorthin verschieben?).
    if not _may_edit_absence(vorhanden['role']) or not _may_edit_absence(daten['role']):
        return jsonify({'error': 'Nur für die eigene Abwesenheit berechtigt'}), 403
    return jsonify(db.update_absence(absence_id, daten))


@api_bp.delete('/absences/<absence_id>')
def delete_absence(absence_id):
    vorhanden = db.get_absence(absence_id)
    if not vorhanden:
        return jsonify({'error': 'Nicht gefunden'}), 404
    if not _may_edit_absence(vorhanden['role']):
        return jsonify({'error': 'Nur für die eigene Abwesenheit berechtigt'}), 403
    db.delete_absence(absence_id)
    return jsonify({'ok': True})


# ── Aktionsliste: betroffene Aufgaben einer Abwesenheit klären ───────────────
_CONFLICT_DESC   = 220   # Beschreibungsanfang in der Liste (Zeichen)
_CONFLICT_ACTION = ('shift', 'handover')


def _conflict_snippet(text):
    """Die ersten rund zwei Zeilen der Beschreibung, ohne Leerzeilen-Ballast."""
    flach = ' '.join(str(text or '').split())
    return flach if len(flach) <= _CONFLICT_DESC else flach[:_CONFLICT_DESC - 1].rstrip() + '…'


def _first_free_day(emp, absences, absence):
    """Vorschlag für „verschieben": der erste Arbeitstag dieses Mitarbeiters nach
    der Abwesenheit, an dem er nicht ganz fehlt — nach work_days, nicht stur Mo–Fr,
    und über ALLE seine Abwesenheiten (ein Urlaub, an den sich eine Fortbildung
    anschließt, verschiebt den Vorschlag weiter). Endet die Abwesenheit mittags,
    ist derselbe Tag schon wieder möglich."""
    tage = db.work_days(emp)
    ende = date.fromisoformat(absence['end_date'])
    tag = ende if absence.get('end_half') == 'am' else ende + timedelta(days=1)
    heute = date.today()
    if tag < heute:
        tag = heute
    frei = db.holiday_dates(emp, db.get_holidays(from_=tag.isoformat(),
                                                 to=(tag + timedelta(days=120)).isoformat()))
    for _ in range(120):
        if (tag.isoweekday() in tage and tag.isoformat() not in frei
                and db.absence_factor(tag, absences) < 1):
            return tag.isoformat()
        tag += timedelta(days=1)
    return tag.isoformat()


def _absence_conflict_rows(absence):
    """Offene, nicht zurückgestellte Aufgaben der Person mit Frist an einem Tag, an
    dem diese Abwesenheit greift. Zurückgestellte zählen auch in der Kapazität nicht."""
    rolle = absence['role']
    eigene = db.get_absences(role=rolle, limit=2000)
    emp = db.get_employees().get(rolle) or {}
    vorschlag = _first_free_day(emp, eigene, absence)
    rows = []
    for t in db.get_all_tasks():
        if t.get('role') != rolle or t.get('status') in ('Erledigt', 'Zurückgestellt'):
            continue
        due = (t.get('due_date') or '')[:10]
        if not due or not (absence['start_date'] <= due <= absence['end_date']):
            continue
        if db.absence_factor(date.fromisoformat(due), [absence]) <= 0:
            continue
        rows.append({
            'id':              t['id'],
            'ticket_id':       t.get('ticket_id', ''),
            'title':           t.get('title', ''),
            'customer':        t.get('customer', ''),
            'description':     _conflict_snippet(t.get('description')),
            'next_step':       t.get('next_step', ''),
            'due_date':        due,
            'priority':        t.get('priority', ''),
            'estimated_hours': t.get('estimated_hours') or 0,
            'role':            rolle,
            'parent_task_id':  t.get('parent_task_id', ''),
            'suggested_due':   vorschlag,
        })
    rows.sort(key=lambda r: (r['due_date'], _PRIO_RANK.get(r['priority'], 9)))
    return rows


@api_bp.get('/absences/<absence_id>/conflicts')
def absence_conflicts(absence_id):
    """Zeilen für die Aktionsliste. Liest nur — entschieden wird im Browser,
    geschrieben über /resolve."""
    a = db.get_absence(absence_id)
    if not a:
        return jsonify({'error': 'Nicht gefunden'}), 404
    if not _may_edit_absence(a['role']):
        return jsonify({'error': 'Nur für die eigene Abwesenheit berechtigt'}), 403
    return jsonify({'absence': _absence_out(a), 'rows': _absence_conflict_rows(a),
                    'ai': (db.get_settings().get('ai_provider') != 'disabled'
                           and _assign_employee_enabled()),
                    'max_chunk': _analyze_chunk_max()})


@api_bp.post('/absences/<absence_id>/resolve')
def absence_resolve(absence_id):
    """Entscheidungen der Aktionsliste schreiben. „Ignorieren" schickt der Client gar
    nicht erst — dort wird bewusst nichts geschrieben.

    Jede Zeile ist ein bedingtes UPDATE gegen den Stand, aus dem die Liste gebaut
    wurde (expected_role + expected_due). Hat jemand die Aufgabe inzwischen bewegt,
    erledigt oder archiviert, wird das als Konflikt gemeldet statt still
    überschrieben. Protokolliert wird unter dem Namen des Menschen."""
    a = db.get_absence(absence_id)
    if not a:
        return jsonify({'error': 'Nicht gefunden'}), 404
    if not _may_edit_absence(a['role']):
        return jsonify({'error': 'Nur für die eigene Abwesenheit berechtigt'}), 403
    body = request.get_json(silent=True) or {}
    items = (body.get('decisions') or [])[:500]
    emps = db.get_employees()
    visible = _visible_roles()
    user = session.get('username', '')
    heute = date.today().isoformat()
    shifted, handed, conflicts, errors = [], [], [], []

    for item in items:
        item = item if isinstance(item, dict) else {}
        tid = str(item.get('task_id') or '')
        action = item.get('action')
        exp_role = str(item.get('expected_role') or '')
        exp_due = str(item.get('expected_due') or '')[:10]
        old = db.get_task(tid)
        if not old:
            conflicts.append({'task_id': tid, 'title': '', 'reason': 'gone'})
            continue
        if action not in _CONFLICT_ACTION:
            errors.append(f'Unbekannte Entscheidung für „{old.get("title", "")}"')
            continue
        neu_due = str(item.get('due_date') or '')[:10]
        if neu_due:
            try:
                date.fromisoformat(neu_due)
            except ValueError:
                errors.append(f'Kein gültiges Datum: {neu_due}')
                continue
            if neu_due < heute:
                errors.append(f'Frist liegt in der Vergangenheit: {neu_due}')
                continue

        ziel = str(item.get('role') or '') if action != 'shift' else old.get('role')
        low = db.dependency_violation({**old, 'role': ziel}, neu_due) if neu_due and neu_due != exp_due else None
        if low:
            errors.append(f'„{old.get("title", "")}" liegt vor dem Ende des Vorgängers — frühester Termin: '
                          f'{date.fromisoformat(low["earliest"]):%d.%m.%Y}')
            continue

        if action == 'shift':
            if not neu_due:
                errors.append(f'Neue Frist fehlt für „{old.get("title", "")}"')
                continue
            n = db.claim_task_reschedule(tid, exp_role, exp_due, neu_due, username=user)
        else:
            rolle = str(item.get('role') or '')
            if rolle != 'inbox' and rolle not in emps:
                errors.append(f'Unbekannte Rolle „{rolle}"')
                continue
            if rolle == exp_role:
                errors.append(f'„{old.get("title", "")}" bleibt beim selben Mitarbeiter')
                continue
            if rolle != 'inbox' and visible is not None and rolle not in visible:
                errors.append(f'Keine Berechtigung für „{_role_display(rolle)}"')
                continue
            if not _assign_ok(rolle, exp_role):   # Zuweisungsrechte (Abgeben an Kollegen)
                errors.append(f'Abgeben an „{_role_display(rolle)}" ist für dich nicht freigegeben')
                continue
            n = db.claim_task_handover(tid, exp_role, exp_due, rolle, neu_due or None, username=user)

        if n == 0:
            jetzt = db.get_task(tid)
            reason = ('gone' if not jetzt else 'archived' if jetzt.get('archived')
                      else 'done' if jetzt.get('status') == 'Erledigt' else 'moved')
            conflicts.append({'task_id': tid, 'title': old.get('title', ''), 'reason': reason})
            continue

        updated = db.get_task(tid)
        if updated:
            _log_task_changes(old, updated, user)
            db.log_activity(tid, user, 'Abwesenheit geklärt: '
                            + ('verschoben' if action == 'shift' else 'übergeben'))
        eintrag = {'title': old.get('title', ''), 'ticket_id': old.get('ticket_id', ''),
                   'customer': old.get('customer', ''), 'project': old.get('project', ''),
                   'next_step': old.get('next_step', ''),
                   'contact_id': old.get('contact_id', '')}
        if action == 'shift':
            shifted.append({**eintrag, 'new_due': neu_due})
        else:
            handed.append({**eintrag, 'new_owner': _role_display(item.get('role') or '')})

    mail = None
    if shifted or handed:
        contacts = db.resolve_contacts(
            (t.get('customer'), t.get('project'), t.get('contact_id')) for t in shifted + handed)
        mail = bridges.absence_resolve_mail(emps.get(a['role']) or {}, a, shifted, handed,
                                            contacts)
    return jsonify({'shifted': len(shifted), 'handed': len(handed),
                    'conflicts': conflicts, 'errors': errors[:5], 'mail': mail})


# ── KI-Umverteilung für die Aktionsliste ─────────────────────────────────────
#
# Schlägt für Aufgaben einer abwesenden Person neue Zuständige vor. Schreibt NICHTS —
# weder die Rolle noch Felder der Aufgabe: die Entscheidung trifft der Mensch in der
# Liste, geschrieben wird über /resolve (bedingtes UPDATE). Dieselbe Strecke wie die
# Auto-Verteilung (classify + Shortlist + Auslastungs-Snapshot + harter Kapazitäts-
# check), nur ohne Anreicherung und ohne die abwesende Person als Kandidatin.

def _redistribute_pool_emps(absent_role, emps, visible):
    """Mögliche Empfänger: alle außer der abwesenden Person, dem Eingang und —
    wie beim Bestätigen — nur sichtbare Rollen."""
    return {r: e for r, e in emps.items()
            if r not in ('inbox', absent_role) and (visible is None or r in visible)}


def _redistribute_one(task, ctx, extra_load, lock, propose=True):
    """Eine Aufgabe → Vorschlag. Rückgabe (status, error, row) wie `_dispatch_task_ai`."""
    try:
        pool = ctx['redistribute_emps']
        due = (task.get('due_date') or '')[:10]
        # Wer am Fälligkeitstag ganz abwesend ist, taugt nicht als Empfänger.
        cands = {}
        for role, emp in pool.items():
            if due and db.absence_factor(date.fromisoformat(due),
                                         ctx['absences'].get(role) or []) >= 1:
                continue
            cands[role] = emp
        if not cands:
            return ('proposed', '', {'id': task['id'], 'status': 'ok', 'proposed_role': '',
                                     'unplaceable': True, 'reason': '',
                                     'dispatch_note': 'Niemand verfügbar', 'capacity': 'unknown'})
        shortlist = _shortlist_employees(f"{task['title']} {task.get('description', '')}", cands)
        horizon = _dispatch_horizon(due, ctx['default_days'])
        with lock:
            extra_snap = {r: list(v) for r, v in extra_load.items()}
        planning = _planning_snapshot(shortlist, ctx['open_tasks'], horizon, extra_snap,
                                      teams=ctx['teams'], locs=ctx['locs'],
                                      absences=ctx['absences'])
        result = ai_classifier.classify(task['title'], task.get('description', ''),
                                        task.get('customer', ''), employees=shortlist,
                                        want_estimate=False, planning=planning)
        soft_error = result.get('error') or ''
        if result.get('prompt_injection'):
            _guard_note(task['id'], soft_error)
            return ('error', soft_error, None)
        if soft_error and not result.get('role'):
            return ('error', soft_error, None)
        result['estimated_hours'] = float(task.get('estimated_hours') or 0)
        capacity = 'unknown'
        with lock:
            result = _capacity_dispatch(result, emps=cands, open_tasks=ctx['open_tasks'],
                                        extra_load=extra_load, due_date=due,
                                        default_days=ctx['default_days'],
                                        absences=ctx['absences'])
            chosen = result.get('role') or 'inbox'
            if chosen != 'inbox' and not result.get('manual_planning'):
                capacity = _capacity_state(chosen, result['estimated_hours'], cands,
                                           ctx['open_tasks'], horizon, extra_load,
                                           ctx['absences'])[0]
                # Eine ungültige Erstwahl rückt in _capacity_dispatch OHNE Kapazitätsprüfung
                # auf die Zweitwahl vor — hier gilt „voll" trotzdem als nicht unterzubringen.
                if capacity == 'over':
                    chosen = 'inbox'
                    result['dispatch_note'] = (result.get('dispatch_note') or '') or \
                        f'{_role_display(result["role"])} ist ausgelastet → bleibt beim bisherigen Zuständigen'
                else:
                    eff_due = due or _base_horizon(ctx['default_days'])
                    extra_load.setdefault(chosen, []).append((eff_due, result['estimated_hours']))
        unplaceable = chosen == 'inbox' or bool(result.get('manual_planning'))
        return ('proposed', '', {
            'id':            task['id'],
            'status':        'ok',
            'fallback':      bool(soft_error),
            'proposed_role': '' if unplaceable else chosen,
            'unplaceable':   unplaceable,
            'reason':        result.get('reasoning', ''),
            'capacity':      capacity,
            'dispatch_note': result.get('dispatch_note') or '',
        })
    except Exception as e:
        msg = f'{type(e).__name__}: {e}'
        print(f'redistribute {task.get("id")}: {msg}')
        return ('error', msg, None)


def _redistribute_ledger(items, absent_role, emps, default_days):
    """Hilfsbuch aus den Vorschlägen früherer Blöcke. Wie `_pending_ledger`: der Client
    schickt nur id + Rolle, Stunden und Termine kommen aus der Aufgabe selbst."""
    extra = {}
    for item in (items or [])[:500]:
        task = db.get_task((item or {}).get('id') or '')
        role = (item or {}).get('role') or ''
        if (not task or task.get('role') != absent_role or task.get('archived')
                or task.get('status') in ('Erledigt', 'Zurückgestellt')
                or role not in emps or role in ('inbox', absent_role)):
            continue
        eff_due = (task.get('due_date') or '').strip()[:10] or _base_horizon(default_days)
        extra.setdefault(role, []).append((eff_due, float(task.get('estimated_hours') or 0)))
    return extra


@api_bp.post('/absences/<absence_id>/ai-propose')
@_ai_limited('absence_propose', 60)
def absence_ai_propose(absence_id):
    """Ein Block KI-Vorschläge für die Aktionsliste. Body `{task_ids, pending}`;
    `pending` = Vorschläge früherer Blöcke (`[{id, role}]`) für die Auslastungsrechnung.
    Der Client ruft blockweise auf (Blockgröße aus /conflicts) — wie die Analyse der
    Auto-Verteilung, damit kein Request das gunicorn-Zeitlimit berührt."""
    a = db.get_absence(absence_id)
    if not a:
        return jsonify({'error': 'Nicht gefunden'}), 404
    if not _may_edit_absence(a['role']):
        return jsonify({'error': 'Nur für die eigene Abwesenheit berechtigt'}), 403
    if db.get_settings().get('ai_provider') == 'disabled' or not _assign_employee_enabled():
        return jsonify({'error': 'Die KI-Zuordnung von Mitarbeitern ist ausgeschaltet'}), 409
    body = request.get_json(silent=True) or {}
    wanted = [str(i) for i in (body.get('task_ids') or [])][:_analyze_chunk_max()]
    # Nur Aufgaben, die die Liste tatsächlich zeigt — nie beliebige Task-IDs.
    rows = {r['id']: r for r in _absence_conflict_rows(a)}
    block = []
    for tid in wanted:
        task = db.get_task(tid)
        if tid in rows and task:
            block.append(task)
    if not block:
        return jsonify({'rows': [], 'max_chunk': _analyze_chunk_max()})
    ctx = _dispatch_context(True)
    ctx['redistribute_emps'] = _redistribute_pool_emps(a['role'], ctx['emps'], _visible_roles())
    extra = _redistribute_ledger(body.get('pending'), a['role'], ctx['redistribute_emps'],
                                 ctx['default_days'])
    _, out, _ = _run_dispatch_pool(block, ctx, extra_load=extra, propose=True,
                                   worker=_redistribute_one)
    return jsonify({'rows': out, 'max_chunk': _analyze_chunk_max()})


@api_bp.get('/stats')
def get_stats():
    stats = db.get_stats()
    vis = _visible_roles()
    if vis is not None:
        stats = {r: s for r, s in stats.items() if r in vis}
    return jsonify(stats)


# ── AI ───────────────────────────────────────────────────────────────────────

# ── Intake: Freitext → Kopffelder einer neuen Aufgabe ────────────────────────
# Grenzen wie bei der Ingest-Eingabe (ingest._MAX_TEXT): unvertrauter Fremdtext
# wird gekappt, bevor er ins LLM geht.
_INTAKE_MAX_TEXT        = 20000
_MAX_INTAKE_CANDIDATES  = 60    # wie customer_match._MAX_AI_CANDIDATES: der Prompt
                                # soll nicht mit mehreren hundert Namen aufgeblasen werden

# Ticketnummer im Fließtext: erst das kanonische Format, sonst eine beschriftete
# Nummer. Ohne Beschriftung wird bewusst NICHT geraten — jede Rechnungs-, Kunden-
# oder Telefonnummer im Text wäre sonst ein Treffer.
_TICKET_LITERAL_RE = re.compile(r'#ID(?:\.\d{3}){3,}#')
_TICKET_LABEL_RE   = re.compile(
    r'(?:ticket|ticket-?nr\.?|ticketnummer|vorgang|vorgangsnr\.?|vorgangsnummer)'
    r'[\s:#]{0,4}(\d{3,30})', re.IGNORECASE)


def _own_number_re():
    """Muster des eigenen Nummernkreises (Präfix + Ziffern), nur bei gesetztem Präfix —
    rein numerische Nummern würden jede Zahl im Text treffen (Issue #18)."""
    s = db.get_settings()
    prefix = (s.get('ticket_number_prefix') or '').strip()
    if s.get('ticket_autonumber_enabled', '0') != '1' or not prefix:
        return None
    return prefix, re.compile(r'(?<![\w-])' + re.escape(prefix) + r'\d{1,12}(?!\w)', re.IGNORECASE)


def _find_ticket_id(text):
    """Ticketnummer aus Freitext. '' wenn keine erkennbar ist. Reihenfolge: Format
    `#ID…#`, eigener Nummernkreis (Präfix), beschriftete Nummer."""
    m = _TICKET_LITERAL_RE.search(text or '')
    if m:
        return m.group(0)
    own = _own_number_re()
    m = own[1].search(text or '') if own else None
    if m:
        return own[0] + m.group(0)[len(own[0]):]   # Präfix in gepflegter Schreibweise (wie Outlook)
    m = _TICKET_LABEL_RE.search(text or '')
    return ingest.normalize_ticket_id(m.group(1)) if m else ''


_find_customer_in_text = customer_match.find_customer_in_text


def _intake_extract(text, customers):
    """Freitext (Mail/Notiz) → Kopffelder: Ticketnummer, Titel, Kunde, Projekt,
    Fälligkeit. Persistiert nichts.

    Deterministisch zuerst (Ticketnummer per Regex, Kunde per wörtlichem Treffer),
    das LLM nur für das, was dabei offen bleibt.

    REINE Funktion — liest weder `session` noch `request`, damit sie auch im
    Hintergrund-Thread der Vollautomatik läuft. Rückgabe `(result, err)`; ein
    LLM-Fehler ist dort kein Abbruch, das deterministisch Erkannte steht trotzdem
    im Ergebnis. `customers` = die für den Benutzer sichtbaren Kunden."""
    ticket     = _find_ticket_id(text)
    cust_name  = _find_customer_in_text(text, customers)

    # Kandidatenliste fürs LLM: der deterministisch gefundene Kunde zuerst, damit er
    # bei einer knappen Liste garantiert enthalten ist.
    namen = [c['name'] for c in customers if (c.get('name') or '').strip()]
    if cust_name:
        namen = [cust_name] + [n for n in namen if n != cust_name]
    result, err = ai_classifier.extract_task(
        text, customer_names=namen[:_MAX_INTAKE_CANDIDATES], today=date.today().isoformat())

    # Deterministische Treffer schlagen das LLM
    if ticket:
        result['ticket_id'] = ticket
    elif result.get('ticket_id'):
        result['ticket_id'] = ingest.normalize_ticket_id(result['ticket_id'])
    if cust_name:
        result['customer'] = cust_name

    # Projekt nur, wenn es beim erkannten Kunden wirklich existiert — das Dropdown
    # der Maske kennt ohnehin nur echte Projekte.
    proj = (result.get('project') or '').strip()
    result['project'] = ''
    if proj and result.get('customer'):
        cust = next((c for c in customers if c['name'] == result['customer']), None)
        if cust:
            treffer = next((p['name'] for p in db.get_projects(cust['id'])
                            if p['name'].strip().lower() == proj.lower()), '')
            result['project'] = treffer

    return result, err


@api_bp.post('/intake')
@_ai_limited('intake')
def intake():
    """Kopffelder für die Neuanlage im offenen Dialog — füllt dort nur leere Felder
    und stößt danach die normale Klassifizierung an."""
    body = request.get_json(silent=True) or {}
    text = (body.get('text') or '').strip()[:_INTAKE_MAX_TEXT]
    if not text:
        return jsonify({'error': 'Kein Text übergeben'}), 400
    result, err = _intake_extract(text, _visible_customers())
    # LLM-Fehler ist kein Fehler der Anfrage: was deterministisch erkannt wurde,
    # soll trotzdem ankommen — der Client zeigt den Hinweis an.
    if err:
        result['error'] = err
        _guard_code(result, err)
    return jsonify(result)


def _classify_core(title, description, customer, project, due_date, spellcheck=True):
    """Klassifizierung einer Aufgabe: Shortlist, Planungs-Snapshot, LLM,
    Kapazitätsprüfung. Persistiert nichts.

    REINE Funktion (kein `session`/`request`) — läuft damit auch im Hintergrund-
    Thread der Vollautomatik. `spellcheck=False` schaltet die parallele Titel-
    korrektur ab; im Hintergrund erledigt das später `auto_correct_title_async`
    an der bereits gespeicherten Aufgabe."""
    milestones = db.get_milestones_by_names(customer, project) if customer and project else []
    emps       = db.get_employees()
    shortlist  = _shortlist_employees(f"{title} {description}", emps)
    assign     = _assign_employee_enabled()
    # Titel-Rechtschreibprüfung läuft parallel zum Klassifizieren (kein zweiter Wartetakt)
    corrected_title = _spellcheck_title_parallel(title) if spellcheck else None
    open_tasks = planning = None
    if assign:   # Auslastung/Team nur injizieren, wenn die AI überhaupt zuordnen darf
        open_tasks = [t for t in db.get_all_tasks() if t.get('status') != 'Erledigt']
        planning   = _planning_snapshot(shortlist, open_tasks, _dispatch_horizon(due_date))
    result = ai_classifier.classify(
        title,
        description,
        customer,
        employees=shortlist,
        milestones=milestones or None,
        task_types=[t['name'] for t in db.get_task_types()],
        planning=planning,
    )
    if result.get('prompt_injection'):
        result['code'] = prompt_guard.CODE
        result['role'] = ''   # Dialog: Zuständigkeit und Priorität nicht anfassen
        result.pop('priority', None)
        result['reasoning'] = ''
        if corrected_title:
            corrected_title()   # Thread sauber beenden; Titel bleibt wie getippt
        return result
    if milestones and result.get('milestone_id'):
        valid_ids = {m['id'] for m in milestones}
        if result['milestone_id'] not in valid_ids:
            result.pop('milestone_id', None)
    if not result.get('error') and assign:
        result = _capacity_dispatch(result, emps=emps, open_tasks=open_tasks,
                                    due_date=due_date)
    if corrected_title:
        fixed = corrected_title()
        if fixed:
            result['corrected_title'] = fixed
    return result


@api_bp.post('/classify')
@_ai_limited('classify')
def classify():
    body = request.get_json(silent=True) or {}
    return jsonify(_classify_core(
        body.get('title', ''),
        body.get('description', ''),
        body.get('customer', ''),
        '' if _hidden_customer(body.get('customer')) else body.get('project', ''),
        body.get('due_date', ''),
    ))


# ── Vollautomatische Anlage aus Freitext („Aufgabe erzeugen & schließen") ────
# Derselbe Ablauf wie im offenen Dialog (Intake → Klassifizierung → Speichern),
# nur läuft er hier serverseitig weiter, nachdem der Dialog längst zu ist. Das
# Ergebnis holt sich das Board über die Glocke im Kopfbereich ab.

_INTAKE_PREFILL_FIELDS = ('ticket_id', 'title', 'customer', 'project', 'role', 'due_date')


def _intake_create_async(intake_id, text, prefill, username, customers, locked_roles=None):
    """Legt die Aufgabe im Hintergrund an. Scheitert die KI, entsteht bewusst KEINE
    Aufgabe — der Rohtext bleibt am ai_intakes-Eintrag stehen und ist über die
    Glocke erneut zu öffnen. Blockiert nie eine Antwort."""
    def _run():
        try:
            db.purge_ai_intakes(30)
            settings = db.get_settings()
            if settings.get('ai_provider') == 'disabled':
                db.fail_ai_intake(intake_id, 'KI ist deaktiviert')
                return

            # (1) Kopffelder aus dem Text — von Hand Getipptes gewinnt immer
            felder, err = _intake_extract(text, customers)
            if err:
                db.fail_ai_intake(intake_id, err)
                return
            for k in ('ticket_id', 'title', 'customer', 'project', 'due_date'):
                if prefill.get(k):
                    felder[k] = prefill[k]
            # Interner Nummernkreis: eine im Text gefundene Nummer verwerfen, damit
            # db.create_task selbst vergibt — wie im Vordergrund (_runIntake).
            if settings.get('ticket_autonumber_enabled') == '1' and not prefill.get('ticket_id'):
                felder['ticket_id'] = ''
            titel = (felder.get('title') or '').strip()
            if not titel:
                db.fail_ai_intake(intake_id, 'Kein Titel erkennbar')
                return

            # (2) Klassifizierung — dieselben Bausteine wie POST /api/classify.
            # Rechtschreibprüfung hier aus: sie läuft unten am gespeicherten Titel.
            result = _classify_core(titel, text, felder.get('customer', ''),
                                    felder.get('project', ''), felder.get('due_date', ''),
                                    spellcheck=False)
            if result.get('error'):
                db.fail_ai_intake(intake_id, result['error'])
                return

            # (3) Anlegen — Herkunft bestimmt wie überall der Server
            rolle = prefill.get('role') or result.get('role') or 'inbox'
            # Umverteilungssperre: nur eigene Spalte oder Eingang (im Request ermittelt)
            if locked_roles is not None and rolle not in locked_roles:
                rolle = 'inbox'
            task = db.create_task({
                'title':                  titel,
                'description':            text,
                'structured_description': result.get('structured_description', ''),
                'customer':               felder.get('customer', ''),
                'project':                felder.get('project', ''),
                'ticket_id':              felder.get('ticket_id', ''),
                'due_date':               felder.get('due_date', ''),
                'priority':               result.get('priority', 'Mittel'),
                'status':                 'Neu',
                'role':                   rolle,
                'tags':                   result.get('tags', ''),
                'task_type':              result.get('task_type', ''),
                'next_step':              (result.get('next_step') or '')[:50],
                'estimated_hours':        result.get('estimated_hours') or 0,
                'milestone_id':           result.get('milestone_id', ''),
                'manual_planning':        1 if result.get('manual_planning') else 0,
                'ai_reasoning':           result.get('reasoning', ''),
                'ai_confidence':          float(result.get('confidence') or 0.0),
                'created_by':             username,
                'created_via':            'ki-text',
            })
            _log_task_created(task, username, 'Aufgabe erstellt (AI aus Text)')
            # Nachlauf identisch zu POST /api/tasks
            if not task.get('milestone_id') and settings.get('milestone_auto_assign') == '1':
                auto_assign_milestone_async(task['id'])
            if settings.get('title_spellcheck', '1') == '1':
                auto_correct_title_async(task['id'], task.get('title', ''))
            db.finish_ai_intake(intake_id, task['id'], task.get('title', ''),
                                task.get('customer', ''))
        except Exception as e:
            print(f'intake auto {intake_id}: {type(e).__name__}: {e}')
            try:
                db.fail_ai_intake(intake_id, f'{type(e).__name__}: {e}')
            except Exception:
                pass
    threading.Thread(target=_run, daemon=True).start()


@api_bp.post('/intake/auto')
@_ai_limited('intake_auto')
def intake_auto():
    """Stößt die Anlage an und antwortet sofort — der Dialog schließt danach."""
    body = request.get_json(silent=True) or {}
    text = (body.get('text') or '').strip()[:_INTAKE_MAX_TEXT]
    if not text:
        return jsonify({'error': 'Kein Text übergeben'}), 400
    roh = body.get('prefill') or {}
    prefill = {k: str(roh.get(k) or '').strip()[:300] for k in _INTAKE_PREFILL_FIELDS}
    herr = _hidden_customer_error(prefill['customer'])
    if herr:
        return herr
    # Session VOR dem Thread lesen — dort gibt es keinen Request-Context mehr.
    user_id  = session.get('user_id', '')
    username = session.get('username', '')
    user = auth.current_user()
    locked = _assign_targets_new(user)
    eintrag = db.create_ai_intake(user_id, username, text)
    _intake_create_async(eintrag['id'], text, prefill, username, _visible_customers(), locked)
    return jsonify({'ok': True, 'job_id': eintrag['id']}), 202


@api_bp.get('/ai-intakes')
def ai_intakes():
    """Die letzten Freitext-Anlagen des angemeldeten Benutzers (max 20, 7 Tage)."""
    # Hängengebliebene Läufe abräumen: ohne das dreht sich der Spinner nach einem
    # Neustart für immer. Fenster großzügig, damit ein langsamer KI-Server nicht
    # fälschlich als Fehler erscheint.
    try:
        timeout = int(db.get_settings().get('ai_timeout') or 60)
    except (TypeError, ValueError):
        timeout = 60
    db.stale_ai_intakes(max(900, timeout * 2))
    # Planungsläufe: der Worker frischt updated_at je Block auf; ein Block dauert
    # höchstens einige ai_timeout — großzügig, damit ein langsamer KI-Server nicht
    # fälschlich als abgebrochen erscheint.
    db.stale_dispatch_runs(max(1800, timeout * 20))
    db.stale_order_imports(max(1800, timeout * 20))
    db.stale_briefings(max(900, timeout * 2))
    uid = session.get('user_id', '')
    return jsonify({
        'items': db.get_ai_intakes(uid),
        'briefing_running': db.running_briefing(uid),
        'runs': db.list_dispatch_runs(uid),
        'assignments': db.get_task_assignments(uid),
        'notices': db.get_notices(uid),
        'orders': db.list_order_imports(uid),
    })


@api_bp.delete('/ai-intakes/<intake_id>')
def delete_ai_intake(intake_id):
    """Fehl-Eintrag wegklicken. 404 statt 403 bei fremder Zeile — kein Existenz-Orakel."""
    if not db.delete_ai_intake(intake_id, session.get('user_id', '')):
        return jsonify({'error': 'Nicht gefunden'}), 404
    return jsonify({'ok': True})


@api_bp.post('/bell-notices/mark-seen')
def bell_notices_mark_seen():
    """Glocke geöffnet = die Sammelhinweise der Agents gelten als gelesen."""
    db.mark_notices_seen(session.get('user_id', ''))
    return jsonify({'ok': True})


@api_bp.delete('/bell-notices/<notice_id>')
def bell_notice_delete(notice_id):
    if not db.delete_notice(notice_id, session.get('user_id', '')):
        return jsonify({'error': 'Nicht gefunden'}), 404
    return jsonify({'ok': True})


@api_bp.get('/bell-notices/<notice_id>/budget')
def bell_notice_budget(notice_id):
    """Detailansicht eines Budget-Hinweises: Soll/Ist, Zeiten, Begründungen. Der Zugriff
    hängt am eigenen Hinweis (Projekt-Owner) — bewusst NICHT an der Team-Sichtbarkeit der
    Aufgabe; fällt auf den Snapshot zurück, wenn die Aufgabe gelöscht wurde."""
    n = db.get_notice(notice_id, session.get('user_id', ''))
    if not n or n['kind'] != 'budget':
        return jsonify({'error': 'Nicht gefunden'}), 404
    try:
        snap = json.loads(n.get('detail') or '{}')
    except ValueError:
        snap = {}
    task = db.get_task(n['task_id']) if n.get('task_id') else None
    out = {'snapshot': snap, 'task_exists': bool(task), 'task_id': n.get('task_id', ''),
           'title': snap.get('title', ''), 'ticket': snap.get('ticket', ''),
           'customer': snap.get('customer', ''), 'project': snap.get('project', ''),
           'budget': snap.get('budget', 0), 'total': snap.get('total', 0),
           'over_pct': snap.get('over_pct', 0), 'entries': []}
    if task:
        entries = db.get_time_entries_merged(task['id'])
        budget = float(task.get('estimated_hours') or 0)
        total = round(sum(float(e.get('hours') or 0) for e in entries), 2)
        entries, out['hidden_hours'] = _split_hidden_entries(entries, _visible_roles())
        out.update({
            'title': task.get('title', ''), 'ticket': task.get('ticket_id', ''),
            'customer': task.get('customer', ''), 'project': task.get('project', ''),
            'budget': budget, 'total': total,
            'over_pct': round((total / budget - 1) * 100.0, 1) if budget > 0 else 0,
            'entries': [{
                'date': e.get('entry_date', ''), 'who': _role_display(e.get('employee_role') or '') or e.get('username', ''),
                'hours': float(e.get('hours') or 0), 'activity': e.get('activity_type', ''),
                'text': e.get('text', ''), 'reason': e.get('over_budget_reason', ''),
                'subtask': e.get('subtask_title', ''),
            } for e in entries],
        })
    return jsonify(out)


@api_bp.post('/task-assignments/mark-seen')
def mark_task_assignments_seen():
    """Alle eigenen ungelesenen Zuweisungs-Meldungen als gelesen markieren."""
    db.mark_task_assignments_seen(session.get('user_id', ''))
    return jsonify({'ok': True})


@api_bp.delete('/task-assignments/<assignment_id>')
def delete_task_assignment(assignment_id):
    """Meldung wegklicken. 404 statt 403 bei fremder Zeile — kein Existenz-Orakel."""
    if not db.delete_task_assignment(assignment_id, session.get('user_id', '')):
        return jsonify({'error': 'Nicht gefunden'}), 404
    return jsonify({'ok': True})


def _dispatch_one(old, assign):
    """KI-Dispatch für EINE bestehende Aufgabe (Kern für Einzel- und Bulk-Dispatch):
    klassifiziert und persistiert, füllt aber nur leere/Default-Felder — manuell
    Gesetztes bleibt unangetastet, eine Rolle wird nur aus dem Eingang vergeben.
    Rückgabe (updated, status, error): status ∈ {'dispatched','manual','filled','skipped'};
    bei KI-Ausfall ohne Rolle ist updated None und error gesetzt."""
    task_id = old['id']
    if old.get('archived') or old.get('status') == 'Erledigt':
        return None, 'skipped', None

    customer   = old.get('customer', '')
    project    = old.get('project', '')
    milestones = db.get_milestones_by_names(customer, project) if customer and project else []
    emps       = db.get_employees()
    shortlist  = _shortlist_employees(f"{old['title']} {old.get('description', '')}", emps)
    open_tasks = planning = None
    if assign:
        open_tasks = [t for t in db.get_all_tasks() if t.get('status') != 'Erledigt']
        planning   = _planning_snapshot(shortlist, open_tasks, _dispatch_horizon(old.get('due_date', '')))
    result = ai_classifier.classify(
        old['title'],
        old.get('description', ''),
        customer,
        employees=shortlist,
        milestones=milestones or None,
        task_types=[t['name'] for t in db.get_task_types()],
        planning=planning,
    )
    # Wie beim Import: bei KI-Fehler greift der Keyword-Fallback aus classify();
    # Kapazitätsprüfung nur mit echtem KI-Ergebnis.
    if result.get('prompt_injection'):
        _guard_note(task_id, result['error'])
        return None, 'skipped', result['error']
    if result.get('error') and not result.get('role'):
        return None, 'skipped', result['error']
    if not result.get('error') and assign:
        result = _capacity_dispatch(result, emps=emps, open_tasks=open_tasks,
                                    due_date=old.get('due_date', ''))

    update_data = {
        'ai_reasoning':  result.get('reasoning', ''),
        'ai_confidence': float(result.get('confidence', 0.0)),
    }
    status = 'filled'
    if assign and old.get('role') == 'inbox' and result.get('role'):
        update_data['role']            = result['role']
        update_data['manual_planning'] = 1 if result.get('manual_planning') else 0
        status = 'manual' if result.get('manual_planning') else 'dispatched'
    if old.get('priority') == 'Mittel' and result.get('priority'):
        update_data['priority'] = result['priority']
    if not old.get('tags') and result.get('tags'):
        update_data['tags'] = result['tags']
    if not old.get('structured_description') and result.get('structured_description'):
        update_data['structured_description'] = result['structured_description']
    if not float(old.get('estimated_hours') or 0) and result.get('estimated_hours'):
        update_data['estimated_hours'] = result['estimated_hours']
    if not old.get('milestone_id') and result.get('milestone_id'):
        if result['milestone_id'] in {m['id'] for m in milestones}:
            update_data['milestone_id'] = result['milestone_id']
    if not old.get('task_type') and result.get('task_type'):
        update_data['task_type'] = result['task_type']
    if not old.get('next_step') and result.get('next_step'):
        update_data['next_step'] = result['next_step']

    if result.get('dispatch_note'):
        db.log_activity(task_id, 'KI', result['dispatch_note'])
    updated = db.update_task(task_id, update_data, username='KI')
    _log_task_changes(old, updated, 'KI')
    return updated, status, None


@api_bp.post('/tasks/<task_id>/dispatch')
@planner_required
@_ai_limited('dispatch')
def dispatch_task(task_id):
    """KI-Dispatching für eine einzelne bestehende Aufgabe (z.B. aus der iOS-App):
    klassifiziert und persistiert — füllt aber nur leere/Default-Felder,
    manuell Gesetztes bleibt unangetastet."""
    old, err = _task_or_404(task_id)
    if err:
        return err
    if old.get('archived') or old.get('status') == 'Erledigt':
        return jsonify({'error': 'Aufgabe ist erledigt oder archiviert'}), 400
    updated, _status, error = _dispatch_one(old, _assign_employee_enabled())
    if updated is None:
        return jsonify({'error': error or 'Kein KI-Ergebnis'}), 502
    return jsonify(updated)


@api_bp.post('/tasks/bulk-dispatch')
@planner_required
@_ai_limited('bulk_dispatch', 60)
def bulk_dispatch():
    """Auto-Dispatch für eine Auswahl bestehender Aufgaben (Bulk-Bar im Board).
    Verarbeitet die Aufgaben SEQUENTIELL, damit die Kapazitätsprüfung die im selben
    Lauf bereits vergebenen Stunden (aus get_all_tasks) berücksichtigt."""
    body     = request.get_json(silent=True) or {}
    task_ids = body.get('task_ids', [])
    if not isinstance(task_ids, list) or len(task_ids) > 200:
        return jsonify({'error': 'task_ids muss eine Liste mit höchstens 200 Aufgaben sein'}), 400
    assign   = _assign_employee_enabled() and bool(body.get('with_employees', True))
    counts   = {'dispatched': 0, 'manual': 0, 'filled': 0, 'skipped': 0}
    errors   = []
    vis = _visible_roles()
    for tid in task_ids:
        old = db.get_task(tid)
        if (not old or old.get('archived') or old.get('status') == 'Erledigt'
                or (vis is not None and (old.get('role') or 'inbox') not in vis)):
            counts['skipped'] += 1
            continue
        try:
            _updated, status, error = _dispatch_one(old, assign)
        except Exception as e:
            counts['skipped'] += 1
            errors.append(str(e))
            continue
        counts[status] = counts.get(status, 0) + 1
        if error:
            errors.append(error)
    return jsonify({
        'candidates': len(task_ids),
        'dispatched': counts['dispatched'],
        'manual':     counts['manual'],
        'filled':     counts['filled'],
        'skipped':    counts['skipped'],
        'errors':     list(dict.fromkeys(errors))[:5],
    })


@api_bp.post('/tasks/<task_id>/suggest-next-step')
@_ai_limited('suggest_next_step')
def suggest_next_step(task_id):
    task, err = _task_or_404(task_id)
    if err:
        return err
    comments = db.get_comments(task_id) or []
    completed_steps = [c['text'] for c in comments if c.get('text', '').startswith('ERLEDIGT')]
    suggestion, error = ai_classifier.suggest_next_step(
        task['title'],
        task.get('description', ''),
        task.get('structured_description', ''),
        completed_steps=completed_steps,
    )
    response = {'suggestion': suggestion}
    if error:
        response['error'] = error
        _guard_code(response, error)
    return jsonify(response)


@api_bp.post('/tasks/<task_id>/next-step-activity')
@_ai_limited('next_step_activity')
def next_step_activity(task_id):
    """Leitet aus dem geplanten „nächsten Schritt" einen Zeiterfassungs-Leistungstext ab
    (✓⏱-Button). Bei Fehler/deaktivierter KI ist text='' → Client behält den Rohtext."""
    task, err = _task_or_404(task_id)
    if err:
        return err
    step = (request.get_json(silent=True) or {}).get('next_step', '')
    text, error = ai_classifier.describe_completed_step(step, task.get('title', ''))
    resp = {'text': text}
    if error:
        resp['error'] = error
        _guard_code(resp, error)
    return jsonify(resp)


@api_bp.post('/ai/correct-text')
@_ai_limited('correct_text')
def ai_correct_text():
    """„AI speichern": Rechtschreib-/Grammatikkorrektur eines Freitexts (Titel/Notiz).
    Antwortet immer mit einem Text — bei KI-Problemen mit dem Originaltext + Fehler."""
    body = request.get_json(silent=True) or {}
    text = str(body.get('text') or '')[:5000]
    corrected, error = ai_classifier.correct_text(text)
    if not corrected:
        return jsonify(_guard_code({'text': text, 'error': error or 'Keine KI-Antwort'}, error))
    return jsonify({'text': corrected})


@api_bp.get('/help/context')
def help_context():
    """Key → lesbarer Titel für die Kontextzeile des Hilfe-Bots (aus den Handbuch-Überschriften)."""
    lang = 'en' if str(request.args.get('lang') or '').lower().startswith('en') else 'de'
    return jsonify({'titles': helpkb.titles(lang), 'version': config.APP_VERSION})


def _help_lang():
    return 'en' if str(request.args.get('lang') or '').lower().startswith('en') else 'de'


@api_bp.get('/help/topics')
def help_topics():
    """Themenverzeichnis des Hilfe-Bots (alle Handbücher und Doku-Dateien, ## und ###)."""
    is_admin = bool(session.get('is_admin'))
    return jsonify({'topics': helpkb.topics(_help_lang(), is_admin), 'is_admin': is_admin})


@api_bp.get('/help/section')
def help_section():
    """Einen Abschnitt vollständig (Markdown) zum Aufrufen im Hilfe-Panel. `doc` nur aus der
    festen Liste der Quellen, `anchor` nur als Überschriften-Slug — keine Pfade."""
    doc = str(request.args.get('doc') or '')
    anchor = str(request.args.get('anchor') or '')[:200]
    if doc not in helpkb.DOCS and doc not in helpkb.EXTRA_DOCS:
        return jsonify({'error': 'Nicht gefunden'}), 404
    q = str(request.args.get('q') or '')[:helpkb.MAX_QUESTION]
    sec = helpkb.section(_help_lang(), doc, anchor, q)
    if not sec:
        return jsonify({'error': 'Nicht gefunden'}), 404
    return jsonify(sec)


# Hilfe-Bot: höchstens HELP_RATE_LIMIT KI-Antworten je Benutzer und Minute (jede kostet Tokens).
# Darüber antwortet der Bot ohne KI mit den Handbuch-Treffern. In-Memory, 1 Worker (s. CLAUDE.md).
HELP_RATE_LIMIT = 10
_help_calls = {}
_help_lock = threading.Lock()


def _help_rate_ok(uid):
    now = time.time()
    with _help_lock:
        recent = [t for t in _help_calls.get(uid, []) if now - t < 60]
        ok = len(recent) < HELP_RATE_LIMIT
        if ok:
            recent.append(now)
        _help_calls[uid] = recent
        return ok


@api_bp.post('/help/ask')
def help_ask():
    """Hilfe-Bot: Frage + Bildschirm-Kontext (Anker-Key der Handbücher) → Antwort aus den
    Hilfedateien (mode 'ai') oder, ohne erreichbare KI bzw. über dem Limit, die passenden
    Abschnitte ('search'). Jede Frage wird protokolliert (Doku-Lücken, Bewertung)."""
    body = request.get_json(silent=True) or {}
    question = str(body.get('question') or '').strip()
    if not question:
        return jsonify({'error': 'Frage fehlt'}), 400
    if len(question) > helpkb.MAX_QUESTION:
        return jsonify({'error': 'Frage zu lang'}), 400
    context = re.sub(r'[^\w.\-]', '', str(body.get('context') or ''))[:60]
    lang = 'en' if str(body.get('lang') or '').lower().startswith('en') else 'de'
    history = body.get('history') if isinstance(body.get('history'), list) else []
    uid = session.get('user_id', '')
    # Themenfragen kommen ohne KI aus — sie verbrauchen kein KI-Kontingent
    allowed = True if helpkb.is_topic_question(question) else _help_rate_ok(uid)
    res = helpkb.answer(question, context, lang, is_admin=bool(session.get('is_admin')),
                        history=history[-2:], ai_allowed=allowed)
    res['limited'] = not allowed
    res['report_allowed'] = db.get_settings().get('help_feedback_mail') == '1'
    try:
        shown = res.get('answer') or ' / '.join(h['heading'] for h in res.get('hits') or res.get('topics') or [])
        srcs = '; '.join(f"{x['doc']}#{x['key'] or x['heading']}" for x in res['sources'])
        res['qid'] = db.add_help_question(uid, lang, context, question, res['mode'],
                                          res.get('top_score', 0), res.get('unanswered'),
                                          answer=shown, sources=srcs)
    except Exception as e:                     # Protokoll darf die Antwort nie verhindern
        print(f'help_ask: Protokoll fehlgeschlagen: {e}')
    res['version'] = config.APP_VERSION
    return jsonify(res)


@api_bp.post('/help/report')
def help_report():
    """„Antwort als unklar melden": liefert einen mailto-Entwurf an den Hersteller (geschwärzt).
    Nur für die eigene Frage und nur, wenn der Admin das Melden erlaubt hat. Versand macht der
    Mail-Client des Benutzers — die App sendet nichts."""
    if db.get_settings().get('help_feedback_mail') != '1':
        return jsonify({'error': 'Melden ist in dieser Installation nicht freigegeben'}), 403
    body = request.get_json(silent=True) or {}
    try:
        qid = int(body.get('qid'))
    except (TypeError, ValueError):
        return jsonify({'error': 'Ungültige Angaben'}), 400
    row = db.get_help_question(qid, session.get('user_id', ''))
    if not row:
        return jsonify({'error': 'Nicht gefunden'}), 404
    db.mark_help_question_reported(qid)
    customers, persons = db.redaction_terms()
    return jsonify({'mailto': helpkb.report_mail(row, config.APP_VERSION, customers, persons)})


@api_bp.post('/tasks/bulk-milestone')
@_ai_limited('bulk_milestone')
def bulk_milestone():
    body     = request.get_json(silent=True) or {}
    task_ids = body.get('task_ids', [])
    if not isinstance(task_ids, list):
        return jsonify({'error': 'task_ids muss eine Liste sein'}), 400
    task_ids = [str(t) for t in task_ids][:200]
    vis = _visible_roles()
    me  = session.get('username', '')

    def _assign_milestone(tid):
        task = db.get_task(tid)
        if not task or task.get('milestone_id'):
            return 'skipped', ''
        if vis is not None and (task.get('role') or 'inbox') not in vis:
            return 'skipped', ''
        customer = task.get('customer', '')
        project  = task.get('project', '')
        if not customer or not project:
            return 'skipped', ''
        milestones = db.get_milestones_by_names(customer, project)
        if not milestones:
            return 'skipped', ''
        milestone_id, err = ai_classifier.suggest_milestone(
            task['title'],
            task.get('description', ''),
            task.get('structured_description', ''),
            milestones,
        )
        if err:
            return 'error', err
        if milestone_id:
            new = db.update_task(tid, {'milestone_id': milestone_id})
            if new:
                _log_task_changes(task, new, me)   # Chokepoint für Aktivitätsprotokoll
            return 'assigned', ''
        return 'skipped', ''

    with ThreadPoolExecutor(max_workers=5) as ex:
        results = list(ex.map(_assign_milestone, task_ids))

    assigned = sum(1 for s, _ in results if s == 'assigned')
    skipped  = sum(1 for s, _ in results if s == 'skipped')
    errors   = list(dict.fromkeys(e for _, e in results if e))[:5]
    return jsonify({'assigned': assigned, 'skipped': skipped, 'errors': errors})


# ── KI-Wochenbriefing ────────────────────────────────────────────────────────

_BRIEFING_PROJECTS = 8       # Projekte mit Einzelheiten im Briefing, rote zuerst
_AMPEL_DE = {'red': 'Rot', 'yellow': 'Gelb', 'green': 'Grün', 'none': 'ohne Ampel'}


def _briefing_projects(role, vis, emps):
    """Aktive Projekte, die `role` leitet (projects.owner_role): Ampel, Fortschritt, Termine und
    gefährdete Aufgaben aller Beteiligten — in der Sicht des Benutzers, wie auf der Projektseite."""
    if not any((p.get('owner_role') or '') == role for p in db.get_projects()):
        return []
    mine = [(p, h) for p, h in _all_project_health(vis).values()
            if (p.get('owner_role') or '') == role and not p.get('done')
            and (p.get('status') or 'active') == 'active']
    if not mine:
        return []
    order = {'red': 0, 'yellow': 1}
    mine.sort(key=lambda x: (order.get(x[1]['summary']['status'], 2), x[1]['ref'] or '9999', x[0]['name']))
    today = date.today().isoformat()
    ms_names = {m['id']: m.get('name') or '' for m in db.get_all_milestones()}
    titles = {t['id']: t for t in db.get_all_project_tasks()}
    lines = ['', f'MEINE PROJEKTE ALS PROJEKTLEITER ({len(mine)} aktiv):']
    for p, h in mine[:_BRIEFING_PROJECTS]:
        prog, open_ids = h['progress'], list(h['tasks'])
        overdue = sum(1 for i in open_ids if (titles[i].get('due_date') or '9999') < today)
        bits = [' · '.join(x for x in (p.get('customer'), p['name']) if x),
                f"Ampel {_AMPEL_DE.get(h['summary']['status'], 'ohne Ampel')}",
                f"Fortschritt {prog['ist_pct']} % (Soll {prog['soll_pct']} %)",
                f'{len(open_ids)} offen, davon {overdue} überfällig']
        if h['ref']:
            bits.append(f"Zieltermin {h['ref']}")
            if h['summary']['forecast_end']:
                bits.append(f"Prognose {h['summary']['forecast_end']}")
        if h['summary']['signals']['over_budget']:
            bits.append('Projektbudget überschritten')
        lines.append('- ' + ' | '.join(bits))
        nxt = min(((m['due_date'], ms_names.get(i, '')) for i, m in h['milestones'].items()
                   if (m['due_date'] or '') >= today), default=None)
        if nxt:
            lines.append(f'  - nächster Meilenstein: {nxt[1]} am {nxt[0]}')
        risky = sorted((i for i in open_ids if h['tasks'][i]['risk'] in ('late', 'ms')),
                       key=lambda i: (h['tasks'][i]['risk'] != 'late', titles[i].get('due_date') or '9999'))
        for i in risky[:4]:
            t = titles[i]
            who = 'Eingang' if (t.get('role') or 'inbox') == 'inbox' \
                else (emps.get(t['role'], {}).get('name') or t['role'])
            due = f" | fällig {t['due_date']}" if t.get('due_date') else ''
            lines.append(f"  - gefährdet: {t.get('title', '')} | {who}{due}")
        if len(risky) > 4:
            lines.append(f'  - … und {len(risky) - 4} weitere gefährdete Aufgaben')
    if len(mine) > _BRIEFING_PROJECTS:
        lines.append(f'- … und {len(mine) - _BRIEFING_PROJECTS} weitere aktive Projekte')
    return lines


def _briefing_data(role=None, vis=None):
    """Deterministische Datenbasis fürs Briefing (dient auch als Fallback-Text).
    role=None → ganzes Team (unverändertes Verhalten). role=<gültige,
    nicht-inbox Mitarbeiterrolle> → auf diese Person zugeschnitten: Aufgaben
    gefiltert, Kapazität nur diese eine Zeile, Mitarbeitername aus den
    Aufgabenzeilen entfernt (wäre ohnehin überall dieselbe Person). Leitet die Person
    aktive Projekte, kommt je Projekt der Stand dazu (_briefing_projects)."""
    from datetime import timedelta
    today   = date.today()
    week_end = (today + timedelta(days=6 - today.weekday())).isoformat()
    horizon  = _base_horizon()     # derselbe Zeitraum wie die Kapazität im Spaltenkopf
    emps  = db.get_employees()
    scoped_emp = emps.get(role) if role else None
    # Nur Aufgaben und Mitarbeiter, die der Benutzer nach Team-/Standort-Sichtbarkeit sieht
    tasks = _filter_tasks(db.get_all_tasks(), vis)
    if scoped_emp is not None:
        tasks = [t for t in tasks if t.get('role') == role]
    open_t = [t for t in tasks if t.get('status') != 'Erledigt']
    # Zurückgestellte zählen nicht als aktiv: ihr Fälligkeitstermin ist kein
    # Kriterium (sonst werden sie schnell „überfällig/kritisch") — sie werden
    # nur am Schluss als eigene Liste aufgeführt.
    deferred = [t for t in open_t if t.get('status') == 'Zurückgestellt']
    active   = [t for t in open_t if t.get('status') != 'Zurückgestellt']

    def _line(t, with_due=True):
        bits = [t.get('title', '')]
        if t.get('customer'): bits.append(t['customer'])
        if scoped_emp is None:
            bits.append(emps.get(t.get('role'), {}).get('name') or t.get('role', ''))
        if with_due and t.get('due_date'): bits.append(f"fällig {t['due_date']}")
        return '- ' + ' | '.join(bits)

    overdue  = sorted([t for t in active if t.get('due_date') and t['due_date'] < today.isoformat()],
                      key=lambda t: t['due_date'])
    critical = [t for t in active if t.get('priority') == 'Kritisch' and t not in overdue]
    due_week = [t for t in active if t.get('due_date') and today.isoformat() <= t['due_date'] <= week_end]
    wfc      = [t for t in active if t.get('waiting_for_customer')]
    manual   = [t for t in active if t.get('manual_planning')]
    inbox_n  = sum(1 for t in active if t.get('role') == 'inbox')

    header = f'Stichtag: {today.isoformat()} (KW {today.isocalendar()[1]})'
    if scoped_emp is not None:
        header += f'\nMitarbeiter: {scoped_emp.get("name") or role}'
    summary = (f'Aktive offene Aufgaben: {len(active)} | zurückgestellt: {len(deferred)} | '
               f'warte auf Kunde: {len(wfc)} | Kennzeichen „manuell planen": {len(manual)}')
    if scoped_emp is None:
        # „im Eingang unverteilt" ergibt für eine Einzelperson keinen Sinn —
        # der Eingang hat keinen Mitarbeiter, inbox_n wäre nach dem
        # Rollen-Filter ohnehin immer 0.
        summary += f' | im Eingang unverteilt: {inbox_n}'

    lines = [
        header, summary,
        '',
        f'ÜBERFÄLLIG ({len(overdue)}):'] + [_line(t) for t in overdue[:10]] + [
        '',
        f'KRITISCHE PRIORITÄT ({len(critical)}):'] + [_line(t) for t in critical[:6]] + [
        '',
        f'DIESE WOCHE FÄLLIG ({len(due_week)}):'] + [_line(t) for t in due_week[:10]] + [
        '',
        f'KAPAZITÄT NÄCHSTE {_period_label(_dispatch_default_days())} (Restaufwand / Netto-Kapazität):',
    ]
    cap_emps = {role: scoped_emp} if scoped_emp is not None else \
        {r: e for r, e in emps.items() if vis is None or r in vis}
    brief_absences = _absences_window(today.isoformat(), horizon)
    for r, e in cap_emps.items():
        if r == 'inbox':
            continue
        cap = _net_cap_window(e, today.isoformat(), horizon, brief_absences.get(r))
        if cap <= 0:
            continue
        load = round(_role_load(r, active, horizon), 1)
        lines.append(f"- {e.get('name') or r}: {load:g} h von {cap:g} h ({round(load / cap * 100)} %)")
    if scoped_emp is not None:
        lines += _briefing_projects(role, vis, emps)
    lines += ['', f'ZURÜCKGESTELLT ({len(deferred)}) — nur zur Information, Fälligkeit gilt hier nicht:'] + \
             [_line(t, with_due=False) for t in deferred[:15]]
    if len(deferred) > 15:
        lines.append(f'- … und {len(deferred) - 15} weitere')
    return '\n'.join(lines)


def _briefing_out(b):
    return {k: b[k] for k in ('id', 'role', 'trigger', 'status', 'text', 'ai', 'error', 'code',
                              'created_at', 'opened_at')} if b else None


@api_bp.get('/briefing')
def briefing_state():
    """Letztes fertiges Briefing (ohne Text — den liefert /open), laufender Lauf, Einstellung."""
    uid = session.get('user_id', '')
    running = db.running_briefing(uid)   # vor der Liste lesen: wird es dazwischen fertig, steht es dort schon
    last = next((b for b in db.list_briefings(uid) if b['status'] != 'running'), None)
    return jsonify({'latest': last, 'running': running,
                    'settings': briefings.settings(uid)})


@api_bp.post('/briefing')
@_ai_limited('briefing')
def briefing():
    """Briefing im Hintergrund erzeugen; fertig meldet sich die Glocke."""
    body = request.get_json(silent=True) or {}
    # Sitzung VOR dem Thread lesen
    try:
        bid = briefings.start_manual(session.get('user_id', ''), body.get('role'), _visible_roles())
    except briefings.BriefingError as e:
        return jsonify({'error': str(e), 'code': 'briefing_running'}), 409
    return jsonify({'id': bid, 'status': 'running'}), 202


@api_bp.post('/briefing/<briefing_id>/open')
def briefing_open(briefing_id):
    """Briefing anzeigen (zählt als Nutzung). 404 auch bei fremden — kein Existenz-Orakel."""
    b = briefings.open_briefing(briefing_id, session.get('user_id', ''))
    if not b:
        return jsonify({'error': 'Nicht gefunden'}), 404
    return jsonify(_briefing_out(b))


@api_bp.put('/briefing/settings')
def briefing_settings():
    """Eigene Wochentage wählen oder auf manuell stellen; `auto` schaltet nur ein Admin ein."""
    body = request.get_json(silent=True) or {}
    try:
        return jsonify(briefings.save_settings(session.get('user_id', ''), body.get('mode'), body.get('days')))
    except briefings.BriefingError as e:
        return jsonify({'error': str(e)}), 400


@api_bp.post('/briefing/unused')
def briefing_unused():
    """Ja/Nein an der Glocken-Meldung „Briefing nicht genutzt"."""
    body = request.get_json(silent=True) or {}
    if not isinstance(body.get('manual'), bool):
        return jsonify({'error': 'manual: true oder false'}), 400
    return jsonify(briefings.answer_unused(session.get('user_id', ''), body['manual']))


# ── Archiv ───────────────────────────────────────────────────────────────────

@api_bp.post('/tasks/archive')
def archive_tasks():
    """Archiviert erledigte Aufgaben, deren letzte Änderung länger als `weeks` zurückliegt."""
    from datetime import datetime, timedelta
    body = request.get_json(silent=True) or {}
    try:
        weeks = int(body.get('weeks', 4))
    except (TypeError, ValueError):
        weeks = 4
    weeks  = max(0, min(52, weeks))
    cutoff = (datetime.now() - timedelta(weeks=weeks)).isoformat()
    # Nur sichtbare Spalten archivieren — sonst archiviert jedes Konto global.
    vis = _visible_roles()
    count  = db.archive_done_tasks(cutoff, roles=vis)
    return jsonify({'archived': count})


@api_bp.get('/tasks/archived')
def archived_tasks():
    return jsonify(_filter_tasks(db.get_archived_tasks(request.args.get('q', '').strip()),
                                 _visible_roles()))


@api_bp.post('/tasks/<task_id>/unarchive')
def unarchive_task(task_id):
    task, err = _task_or_404(task_id)
    if err:
        return err
    db.update_task(task_id, {'archived': 0})
    db.log_activity(task_id, session.get('username', ''), 'Aus dem Archiv wiederhergestellt')
    return jsonify({'ok': True})


# ── Auto-Dispatch: eine Rechenstrecke, mehrere Aufrufer ──────────────────────

def _dispatch_context(assign):
    """Einmal je Lauf gelesener Kontext. Zieht insbesondere Teams und Standorte
    hoch — die wurden vorher je Aufgabe erneut abgefragt (8× pro Lauf)."""
    settings   = db.get_settings()
    task_types = [t['name'] for t in db.get_task_types()]
    all_tasks  = db.get_all_tasks()
    return {
        'assign':       assign,
        'spellcheck':   (settings.get('title_spellcheck', '1') == '1'
                         and settings.get('ai_provider') != 'disabled'),
        # Eigene, unabhängige Auto-Dispatch-Feldschalter (Default an): steuern, welche
        # Felder der Lauf befüllt. Gelten NUR hier — globale KI-Schalter steuern die
        # anderen Wege.
        'fill':         {k: settings.get(f'dispatch_fill_{k}', '1') == '1'
                         for k in ('priority', 'tags', 'description', 'estimate',
                                   'milestone', 'task_type', 'next_step')},
        'task_types':   task_types,
        'valid_types':  {n.lower(): n for n in task_types},
        'emps':         db.get_employees(),
        'all_tasks':    all_tasks,
        'open_tasks':   [t for t in all_tasks if t.get('status') != 'Erledigt'],
        'default_days': _dispatch_default_days(),
        'teams':        {t['id']: t['name'] for t in db.get_teams()},
        'locs':         {l['id']: l['name'] for l in db.get_locations()},
        # Abwesenheiten über das längste Fenster, das der Lauf berühren kann: der
        # Horizont richtet sich nach der Fälligkeit der jeweiligen Aufgabe, deshalb
        # großzügig lesen statt je Aufgabe erneut.
        'absences':     _absences_window(date.today().isoformat(),
                                         (date.today() + timedelta(days=400)).isoformat()),
    }


def _dispatch_task_ai(task, ctx, extra_load, lock, propose=False):
    """Eine Aufgabe klassifizieren, leere Felder befüllen und die Zuordnung ermitteln.

    Die gemeinsame Strecke für den Alt-Lauf und die blockweise Analyse. `propose=True`
    schreibt `role`/`manual_planning` NICHT — die Zuordnung schreibt erst die
    Bestätigung durch den Menschen; alles andere (Anreicherung, Rechtschreibprüfung,
    Protokoll) läuft unverändert.

    Rückgabe (status, error, row): status ∈ dispatched|manual|proposed|error."""
    assign = ctx['assign']
    fill   = ctx['fill']
    try:
        customer   = task.get('customer', '')
        project    = task.get('project', '')
        # Meilensteine nur laden/anfragen, wenn der Schalter an ist (spart Prompt-Tokens).
        milestones = (db.get_milestones_by_names(customer, project)
                      if fill['milestone'] and customer and project else [])
        shortlist  = _shortlist_employees(f"{task['title']} {task.get('description', '')}",
                                          ctx['emps'])
        horizon    = _dispatch_horizon(task.get('due_date', ''), ctx['default_days'])
        planning   = None
        if assign:
            # Auslastung inkl. der im Lauf bereits vergebenen Stunden — Snapshot unter
            # Lock ziehen (extra_load wird von parallelen Threads mutiert), dann
            # außerhalb des Locks rechnen (Prompt-Bau/LLM nicht serialisieren).
            with lock:
                extra_snap = {r: list(v) for r, v in extra_load.items()}
            planning = _planning_snapshot(shortlist, ctx['open_tasks'], horizon, extra_snap,
                                          teams=ctx['teams'], locs=ctx['locs'],
                                          absences=ctx['absences'])
        result = ai_classifier.classify(
            task['title'],
            task.get('description', ''),
            customer,
            employees=shortlist,
            milestones=milestones or None,
            task_types=(ctx['task_types'] if fill['task_type'] else None) or None,
            want_estimate=fill['estimate'],
            planning=planning,
            extra_instructions=ctx.get('agent_instructions'),   # nur Agent-Läufe
        )
        # Keyword-Rückfall akzeptieren: `classify` liefert bei nicht erreichbarem oder
        # abgeschaltetem KI-Server zusätzlich zum `error` eine per Stichwortabgleich
        # ermittelte Rolle. `_dispatch_one` (Einzel-/Bulk-Weg) nutzt sie seit jeher,
        # dieser Lauf verwarf sie — entgegen der dokumentierten Zusage. Nur ohne
        # brauchbare Rolle ist es ein echter Fehler.
        soft_error = result.get('error') or ''
        if result.get('prompt_injection'):
            _guard_note(task['id'], soft_error)
            return ('error', soft_error, None)
        if soft_error and not result.get('role'):
            return ('error', soft_error, None)

        # Der PERSISTIERTE Aufwand schlägt den frischen Vorschlag: die Anreicherung
        # unten schreibt `estimated_hours` nur in ein leeres Feld. Ohne diese Zeile
        # rechnete die Kapazitätsprüfung bei jedem Wiederholungslauf und bei jeder
        # Aufgabe mit manuellem Aufwand mit einer Zahl, die nie gespeichert wird.
        task_est = float(task.get('estimated_hours') or 0)
        if task_est:
            result['estimated_hours'] = task_est

        capacity = 'unknown'
        if assign and result.get('needs_manual'):
            # Agent-Lauf: die KI hält Aufgabe/Zielperson für unklar oder eine Ausnahme
            # des Admins greift → ohne Kapazitätsrechnung direkt „manuell planen".
            result['role']            = 'inbox'
            result['manual_planning'] = True
            result['dispatch_note']   = 'AI: Aufgabe oder Zielperson unklar bzw. Ausnahme → manuell planen'
        elif assign:
            with lock:
                result = _capacity_dispatch(result, emps=ctx['emps'],
                                            open_tasks=ctx['open_tasks'],
                                            extra_load=extra_load,
                                            due_date=task.get('due_date', ''),
                                            default_days=ctx['default_days'],
                                            absences=ctx['absences'])
                chosen = result.get('role') or 'inbox'
                if chosen != 'inbox':
                    capacity = _capacity_state(chosen, result.get('estimated_hours'),
                                               ctx['emps'], ctx['open_tasks'], horizon,
                                               extra_load)[0]
                    eff_due = ((task.get('due_date') or '').strip()
                               or _base_horizon(ctx['default_days']))
                    extra_load.setdefault(chosen, []).append(
                        (eff_due, float(result.get('estimated_hours') or 0)))
        else:
            # Ohne Mitarbeiterplanung: Felder befüllen, aber im Eingang lassen.
            result['role'] = 'inbox'
            result['manual_planning'] = False
            result.pop('dispatch_note', None)

        # Nur leere Felder auffüllen — vorhandene Inhalte (z.B. aus Ingest) bleiben
        updates = {
            'ai_reasoning':  result.get('reasoning', ''),
            'ai_confidence': float(result.get('confidence', 0.0)),
        }
        if not propose:
            updates['role']            = result.get('role', 'inbox')
            updates['manual_planning'] = 1 if result.get('manual_planning') else 0
        if fill['description'] and result.get('structured_description') and not (task.get('structured_description') or '').strip():
            updates['structured_description'] = result['structured_description']
        if fill['tags'] and result.get('tags') and not (task.get('tags') or '').strip():
            updates['tags'] = result['tags']
        if fill['priority'] and result.get('priority') and (task.get('priority') or 'Mittel') == 'Mittel':
            updates['priority'] = result['priority']
        if fill['estimate'] and result.get('estimated_hours') and not task_est:
            updates['estimated_hours'] = result['estimated_hours']
        if fill['milestone'] and milestones and result.get('milestone_id') and not (task.get('milestone_id') or ''):
            if result['milestone_id'] in {m['id'] for m in milestones}:
                updates['milestone_id'] = result['milestone_id']
        if fill['task_type'] and result.get('task_type') and not (task.get('task_type') or '').strip():
            match = ctx['valid_types'].get(str(result['task_type']).lower())
            if match:
                updates['task_type'] = match
        if fill['next_step'] and result.get('next_step') and not (task.get('next_step') or '').strip():
            updates['next_step'] = result['next_step']
        updated = db.update_task(task['id'], updates, username='KI')

        # Protokoll: der Lauf verwarf bisher den Rückgabewert und schrieb nichts —
        # ein abgebrochener Vorschau-Lauf hinterließe Aufwände und Prioritäten ohne
        # jede Spur am Ticket.
        if updated:
            _log_task_changes(task, updated, 'KI')

        # Titel-Rechtschreibprüfung im Hintergrund (voller Umfang, wie bei create_task).
        if ctx['spellcheck']:
            auto_correct_title_async(task['id'], task.get('title', ''))

        note = result.get('dispatch_note') or ''
        if propose:
            if note:
                db.log_activity(task['id'], 'KI', f'Vorschlag: {note}')
            db.log_activity(task['id'], 'KI',
                            'Felder per Analyse befüllt (noch nicht zugewiesen)')
            return ('proposed', '', {
                'id':              task['id'],
                'status':          'ok',
                'fallback':        bool(soft_error),
                'proposed_role':   result.get('role', 'inbox'),
                'parked':          bool(result.get('manual_planning')),
                'reason':          result.get('reasoning', ''),
                'confidence':      float(result.get('confidence', 0.0)),
                'estimated_hours': float((updated or task).get('estimated_hours') or 0),
                'capacity':        capacity,
                'dispatch_note':   note,
                'needs_manual':    bool(result.get('needs_manual')),
            })

        if note:
            db.log_activity(task['id'], 'KI', note)
        if updates.get('role', 'inbox') != 'inbox':
            db.log_activity(task['id'], 'KI',
                            f'Zugewiesen an → {_role_display(updates["role"])}')
            return ('dispatched', '', None)
        return ('manual', '', None)
    except Exception as e:
        msg = f'{type(e).__name__}: {e}'
        print(f'auto-dispatch {task["id"]}: {msg}')
        return ('error', msg, None)


def _run_dispatch_pool(candidates, ctx, extra_load=None, propose=False, budget_s=None,
                       worker=None):
    """Kandidaten parallel abarbeiten — mit WEICHEM Zeitbudget.

    Kein `ex.map`: weil gunicorn mit einem Worker läuft, würde ein Timeout-Kill nicht
    nur diese Anfrage abbrechen, sondern alle gleichzeitig bedienten. Die Analyse darf
    die 300 s daher nie erreichen; was nicht fertig wird, kommt als `skipped` zurück
    und lässt sich erneut anfordern.

    `extra_load` kann vorbelegt sein (Hilfsbuch der früheren Blöcke).
    `budget_s` weitet das Zeitbudget für den Hintergrund-Lauf (kein Request, also
    kein gunicorn-Timeout im Nacken).
    `worker` ersetzt `_dispatch_task_ai` (gleiche Signatur und Rückgabe) — die
    Umverteilung bei Abwesenheit nutzt so dieselbe Pool-/Zeitbudget-Strecke."""
    worker = worker or _dispatch_task_ai
    if extra_load is None:
        extra_load = {}   # {role: [(eff_due_iso, hours), …]} — virtuell vergebene Last
    lock = threading.Lock()
    results, rows = [], []
    deadline = time.monotonic() + (budget_s or _ANALYZE_BUDGET_S)
    with ThreadPoolExecutor(max_workers=_DISPATCH_WORKERS) as ex:
        futures = {ex.submit(worker, task, ctx, extra_load, lock, propose): task
                   for task in candidates}
        done, unfinished = wait(futures, timeout=max(5.0, deadline - time.monotonic()))
        for fut in done:
            status, err, row = fut.result()
            results.append((status, err))
            if row:
                rows.append(row)
            elif status == 'error' and propose:
                # Fehlerzeile sichtbar machen — sonst verschwände die Aufgabe still aus
                # der Maske und niemand wüsste, dass sie nicht analysiert wurde.
                rows.append({'id': futures[fut]['id'], 'status': 'error', 'error': err})
        for fut in unfinished:
            results.append(('error', 'Zeitbudget erschöpft'))
            rows.append({'id': futures[fut]['id'], 'status': 'skipped',
                         'skip_reason': 'Zeitbudget erschöpft — bitte erneut anfordern'})
        ex.shutdown(wait=False, cancel_futures=True)
    return results, rows, extra_load


@api_bp.post('/tasks/auto-dispatch')
@planner_required
@_ai_limited('auto_dispatch')
def auto_dispatch():
    """Verteilt Eingangs-Aufgaben per KI + Kapazitätsprüfung (max 8 pro Aufruf).
    Bereits mit „manuell planen" markierte Aufgaben werden übersprungen.

    Vertrag unverändert — die iOS-App hängt daran. Der Board-Weg nutzt die blockweise
    Analyse mit Bestätigungsmaske (`/tasks/auto-dispatch/candidates|analyze|confirm`).

    Body `with_employees` (Default True) steuert die Mitarbeiterzuordnung; sie greift
    nur, wenn der Admin-Schalter `dispatch_assign_employee` an ist. Ohne Zuordnung
    werden alle Felder befüllt (voller Umfang inkl. Titel-Rechtschreibung), die
    Aufgaben bleiben aber im Eingang zur manuellen Zuordnung."""
    body   = request.get_json(silent=True) or {}
    assign = _assign_employee_enabled() and bool(body.get('with_employees', True))
    ctx    = _dispatch_context(assign)
    candidates = _dispatch_candidates(ctx['all_tasks'])[:8]
    if not candidates:
        return jsonify({'dispatched': 0, 'manual': 0, 'filled': 0,
                        'candidates': 0, 'errors': []})

    results, _rows, _extra = _run_dispatch_pool(candidates, ctx)
    return jsonify({
        'dispatched': sum(1 for st, _ in results if st == 'dispatched'),
        'manual':     sum(1 for st, _ in results if st == 'manual'),
        'filled':     sum(1 for st, _ in results if st in ('dispatched', 'manual')),
        'candidates': len(candidates),
        'errors':     list(dict.fromkeys(e for _, e in results if e))[:5],
    })


# ── Blockweise Analyse mit Bestätigungsmaske ─────────────────────────────────
#
# Zwei Phasen: die Analyse klassifiziert blockweise und speichert die Feldanreicherung
# sofort, offen bleibt allein die Mitarbeiterzuordnung. Die schreibt erst die
# Bestätigung — genau die, die in der Maske steht.
#
# Einfachlauf-Sperre: zwei gleichzeitige Analysen sehen einander im Hilfsbuch nicht
# und verdoppeln die LLM-Kosten. KORREKT NUR BEI EINEM GUNICORN-WORKER (wie
# auth._fail_state); bei -w 2 wäre sie still wirkungslos.
_analyze_lock  = threading.Lock()
_analyze_owner = {}          # {'user': str, 'at': float}
_ANALYZE_TTL_S = 20 * 60     # vergessener Tab sperrt die Funktion nicht dauerhaft aus


def _analyze_claim(me=None):
    """Analyse-Sitzung beanspruchen. (True, None) bei Erfolg, sonst (False, Meldung).
    `me` explizit, wenn ohne Request-Context aufgerufen (Hintergrund-Lauf)."""
    if me is None:
        me = session.get('username', '')
    now = time.monotonic()
    with _analyze_lock:
        owner = dict(_analyze_owner)
        if owner.get('user') and owner['user'] != me:
            if now - owner.get('at', 0) < _ANALYZE_TTL_S:
                mins = int((now - owner['at']) // 60)
                return (False, f'Analyse läuft bereits (Benutzer {owner["user"]}, '
                               f'seit {mins} Min.)')
        _analyze_owner.clear()
        _analyze_owner.update({'user': me, 'at': now})
        return (True, None)


def _analyze_release(me=None):
    if me is None:
        me = session.get('username', '')
    with _analyze_lock:
        if _analyze_owner.get('user') == me:
            _analyze_owner.clear()


@api_bp.get('/tasks/auto-dispatch/candidates')
@planner_required
def auto_dispatch_candidates():
    """Verteilbare Eingangs-Aufgaben, dringendste zuerst — Grundlage der Blockschleife.

    Serverseitig sortiert und gefiltert (nicht im Client), weil `GET /api/tasks`
    sichtbarkeitsgefiltert ist: das `tasks`-Global des Browsers ist nicht die Menge,
    auf der der Server handeln würde."""
    ok, msg = _analyze_claim()
    if not ok:
        return jsonify({'error': msg}), 409
    include_parked = request.args.get('include_parked') in ('1', 'true', 'yes')
    visible = _visible_roles()
    cands   = _dispatch_candidates(db.get_all_tasks(), include_parked=include_parked,
                                   visible=visible)
    return jsonify({
        'total':      len(cands),
        'max_chunk':  _analyze_chunk_max(),
        'assign':     _assign_employee_enabled(),
        'candidates': _candidate_meta(cands),
    })


def _candidate_meta(cands):
    """Anzeigedaten je Kandidat für die Bestätigungsmaske (Kopfspalten der Tabelle)."""
    parents = {}
    for task in cands:
        if task.get('parent_task_id'):
            parent = db.get_task(task['parent_task_id'])
            parents[task['id']] = (parent or {}).get('title', '')
    return [{
        'id':              t['id'],
        'ticket_id':       t.get('ticket_id', ''),
        'title':           t.get('title', ''),
        'customer':        t.get('customer', ''),
        'due_date':        t.get('due_date', ''),
        'priority':        t.get('priority', ''),
        'estimated_hours': float(t.get('estimated_hours') or 0),
        'parked':          bool(t.get('manual_planning')),
        # Unteraufgaben haben keine Ticketnummer — die Maske zeigt stattdessen
        # „↳ Unteraufgabe von …", sonst bliebe die Ticketspalte dort leer.
        'parent_title':    parents.get(t['id'], ''),
    } for t in cands]


@api_bp.post('/tasks/auto-dispatch/analyze')
@planner_required
@_ai_limited('auto_dispatch_analyze', 60)
def auto_dispatch_analyze():
    """Einen Block Aufgaben klassifizieren und Vorschläge liefern.

    Schreibt die Feldanreicherung sofort, `role`/`manual_planning` NICHT. `pending`
    trägt die in früheren Blöcken vorgemerkten Zuordnungen als id + Rolle; Stunden und
    Termine holt der Server aus der Datenbank (siehe _pending_ledger)."""
    body   = request.get_json(silent=True) or {}
    assign = _assign_employee_enabled() and bool(body.get('with_employees', True))
    wanted = list(dict.fromkeys(body.get('task_ids') or []))   # Duplikate kosten LLM-Aufrufe
    if not wanted:
        return jsonify({'rows': [], 'capacity_base': {}, 'analyzed': 0, 'errors': []})
    # Client-getriebene Blöcke heißen nicht client-gewählte Blockgröße.
    wanted = wanted[:_analyze_chunk_max()]

    ctx     = _dispatch_context(assign)
    visible = _visible_roles()
    allowed = {t['id']: t for t in _dispatch_candidates(ctx['all_tasks'],
                                                        include_parked=True,
                                                        visible=visible)}
    candidates, rows = [], []
    for tid in wanted:
        task = allowed.get(tid)
        if task is None:
            rows.append({'id': tid, 'status': 'skipped',
                         'skip_reason': 'Nicht mehr im Eingang verteilbar'})
        else:
            candidates.append(task)

    horizon = _base_horizon(ctx['default_days'])
    extra   = _pending_ledger(body.get('pending'), ctx['emps'], ctx['default_days'])
    errors  = []
    if candidates:
        results, new_rows, _ = _run_dispatch_pool(candidates, ctx, extra_load=extra,
                                                  propose=True)
        rows.extend(new_rows)
        errors = list(dict.fromkeys(e for _, e in results if e))[:5]

    # Grundlast OHNE das Hilfsbuch: der Client rechnet seine Vormerkungen selbst
    # darauf — mit angewandtem extra_load würde er doppelt zählen.
    base = _planning_snapshot({r: e for r, e in ctx['emps'].items() if r != 'inbox'},
                              ctx['open_tasks'], horizon,
                              teams=ctx['teams'], locs=ctx['locs'],
                              absences=ctx['absences'])
    if visible is not None:
        base = {r: v for r, v in base.items() if r in visible}
    return jsonify({
        'rows':          rows,
        'capacity_base': {r: {'cap': v['cap'], 'load': v['load'], 'free': v['free']}
                          for r, v in base.items()},
        'horizon':       horizon,
        'analyzed':      len(candidates),
        'errors':        errors,
    })


@api_bp.post('/tasks/auto-dispatch/confirm')
@planner_required
def auto_dispatch_confirm():
    """Bestätigte Zuordnungen schreiben — genau die, die in der Maske steht.

    NICHT-ZIEL: die Kapazitätsprüfung läuft hier absichtlich NICHT erneut.
    `_capacity_dispatch` mutiert die Rolle (Zweitwahl, Rückfall auf Eingang) und würde
    eine bewusste Übersteuerung des Menschen still verwerfen. Überbuchung warnt in der
    Maske, blockt aber nicht."""
    body    = request.get_json(silent=True) or {}
    items   = (body.get('assignments') or [])[:500]
    emps    = db.get_employees()
    visible = _visible_roles()
    user    = session.get('username', '')
    written = parked = skipped = 0
    written_ids = []
    conflicts, errors = [], []

    for item in items:
        tid  = (item or {}).get('task_id') or ''
        role = (item or {}).get('role') or ''
        old  = db.get_task(tid)
        if not old:
            skipped += 1
            conflicts.append({'task_id': tid, 'title': '', 'reason': 'gone', 'role': ''})
            continue
        if role != 'inbox' and role not in emps:
            errors.append(f'Unbekannte Rolle „{role}"')
            skipped += 1
            continue
        # Serverseitige Wahrheit: eine Rolle außerhalb der Sichtbarkeit darf auch dann
        # nicht geschrieben werden, wenn der Client sie anbietet.
        if role != 'inbox' and visible is not None and role not in visible:
            errors.append(f'Keine Berechtigung für „{_role_display(role)}"')
            skipped += 1
            continue

        park = bool((item or {}).get('park')) if role == 'inbox' else False
        if role == 'inbox' and not park:
            skipped += 1   # „Eingang — erneut vorschlagen": bewusst nichts schreiben
            continue

        if db.claim_inbox_task(tid, role, park) == 0:
            now = db.get_task(tid)
            if not now:
                reason = 'gone'
            elif now.get('archived'):
                reason = 'archived'
            elif now.get('status') == 'Erledigt':
                reason = 'done'
            elif now.get('manual_planning'):
                reason = 'manual'
            else:
                reason = 'moved'
            skipped += 1
            conflicts.append({'task_id': tid, 'title': old.get('title', ''),
                              'reason': reason, 'role': (now or {}).get('role', '')})
            continue

        updated = db.get_task(tid)
        # Protokoll unter dem Namen des MENSCHEN: die KI hat vorgeschlagen, die Person
        # entschieden. _LOGGED_FIELDS deckt role und manual_planning bereits ab.
        if updated:
            _log_task_changes(old, updated, user)
        if park:
            parked += 1
        else:
            written += 1
            written_ids.append(tid)

    _analyze_release()
    gaps = db.get_schedule_gaps(task_ids=written_ids) if written_ids else {}
    result = {'written': written, 'parked': parked, 'skipped': skipped,
              'conflicts': conflicts, 'errors': errors[:5],
              'schedule_gaps': [{'task_id': k, **v} for k, v in gaps.items()]}
    run_id = body.get('run_id') or ''
    if run_id and db.get_dispatch_run(run_id, session.get('user_id', '')):
        db.update_dispatch_run(run_id, status='done', seen=1, result=result,
                               only_status=('ready',))
    return jsonify(result)


@api_bp.post('/tasks/auto-dispatch/cancel')
@planner_required
def auto_dispatch_cancel():
    """Analyse-Sitzung freigeben (Abbruch in der Maske)."""
    _analyze_release()
    return jsonify({'ok': True})


# ── Auto-Dispatch im Hintergrund (Abholung über die Glocke) ──────────────────
#
# Der Board-Weg: Klick auf „Mit/Ohne Mitarbeiterplanung" schließt den Dialog, der
# Server plant allein weiter. Die Vorschläge landen in `dispatch_runs`; die Glocke
# meldet, wenn sie bereit sind, und öffnet die Bestätigungsmaske. Die Strecke ist
# dieselbe wie bei der blockweisen Analyse (_run_dispatch_pool mit propose=True) —
# nur treibt der Server die Blöcke an statt der Browser. Damit sitzt die Analyse
# nicht mehr im Request: kein gunicorn-Timeout, kein Verlust beim Neuladen.

def _run_capacity(ctx, visible):
    """Grundlast je Rolle OHNE Hilfsbuch — die Maske rechnet die Vormerkungen selbst
    drauf (wie capacity_base in auto_dispatch_analyze)."""
    horizon = _base_horizon(ctx['default_days'])
    base = _planning_snapshot({r: e for r, e in ctx['emps'].items() if r != 'inbox'},
                              ctx['open_tasks'], horizon,
                              teams=ctx['teams'], locs=ctx['locs'],
                              absences=ctx['absences'])
    if visible is not None:
        base = {r: v for r, v in base.items() if r in visible}
    return {r: {'cap': v['cap'], 'load': v['load'], 'free': v['free']} for r, v in base.items()}


_RUN_BLOCK_BUDGET_S = 900   # je Block im Hintergrund; hängt ein Aufruf, wird er einmal neu eingereiht


def _dispatch_run_async(run_id, cands, assign, visible, username):
    """Worker-Thread eines Laufs. Session-Werte kommen als Parameter — hier gibt es
    keinen Request-Context mehr."""
    def _run():
        try:
            meta   = {m['id']: m for m in _candidate_meta(cands)}
            queue  = [c['id'] for c in cands]
            retried = set()
            rows, errors = [], []
            done = 0
            while queue:
                if db.get_dispatch_run_status(run_id) != 'running':
                    return   # verworfen — nichts mehr schreiben
                _analyze_claim(username)   # Lebenszeichen für die Einfachlauf-Sperre
                ctx   = _dispatch_context(assign)
                allowed = {t['id']: t for t in _dispatch_candidates(
                    ctx['all_tasks'], include_parked=True, visible=visible)}
                block_ids = queue[:_analyze_chunk_max()]
                del queue[:len(block_ids)]
                block = []
                for tid in block_ids:
                    if tid in allowed:
                        block.append(allowed[tid])
                    else:
                        rows.append({**meta.get(tid, {'id': tid}), 'id': tid,
                                     'status': 'skipped',
                                     'skip_reason': 'Nicht mehr im Eingang verteilbar'})
                        done += 1
                if block:
                    # Hilfsbuch aus den eigenen Vorschlägen früherer Blöcke — derselbe
                    # Weg wie die id+Rolle-Liste, die der Browser früher mitschickte.
                    pending = [{'id': r['id'], 'role': r.get('proposed_role')}
                               for r in rows if r.get('status') == 'ok'
                               and not r.get('parked')
                               and r.get('proposed_role') not in (None, '', 'inbox')]
                    extra = _pending_ledger(pending, ctx['emps'], ctx['default_days'])
                    results, new_rows, _ = _run_dispatch_pool(block, ctx, extra_load=extra,
                                                              propose=True,
                                                              budget_s=_RUN_BLOCK_BUDGET_S)
                    for row in new_rows:
                        # Zeitbudget erschöpft → einmal neu einreihen statt Fehlerzeile.
                        if row.get('status') == 'skipped' and row['id'] not in retried:
                            retried.add(row['id'])
                            queue.append(row['id'])
                            continue
                        rows.append({**meta.get(row['id'], {}), **row})
                        done += 1
                    errors.extend(e for _, e in results if e and e != 'Zeitbudget erschöpft')
                # Kapazität je Block frisch — die Maske darf schon während des Laufs
                # geöffnet werden und soll dort keine „keine Kapazitätsdaten" zeigen.
                db.update_dispatch_run(run_id, analyzed=done, rows=rows,
                                       capacity=_run_capacity(ctx, visible),
                                       errors=list(dict.fromkeys(errors))[:5],
                                       only_status=('running',))

            db.update_dispatch_run(run_id, status='ready', analyzed=done, rows=rows,
                                   capacity=_run_capacity(_dispatch_context(assign), visible),
                                   errors=list(dict.fromkeys(errors))[:5],
                                   only_status=('running',))
            if not assign:
                _analyze_release(username)   # ohne Zuordnung gibt es nichts zu bestätigen
        except Exception as e:
            print(f'dispatch run {run_id}: {type(e).__name__}: {e}')
            try:
                db.update_dispatch_run(run_id, status='error', error=f'{type(e).__name__}: {e}'[:500],
                                       only_status=('running',))
            except Exception:
                pass
            _analyze_release(username)
    threading.Thread(target=_run, daemon=True).start()


@api_bp.post('/tasks/auto-dispatch/runs')
@planner_required
def auto_dispatch_run_start():
    """Planung im Hintergrund starten. 202 + run_id; 200 mit total=0, wenn nichts zu
    verteilen ist (dann entsteht kein Lauf); 409, wenn bereits eine Planung läuft."""
    body     = request.get_json(silent=True) or {}
    assign   = _assign_employee_enabled() and bool(body.get('with_employees', True))
    parked   = bool(body.get('include_parked'))
    user_id  = session.get('user_id', '')
    username = session.get('username', '')
    laufend = db.running_dispatch_run(user_id)
    if laufend:
        return jsonify({'error': 'Eine Planung läuft bereits', 'run_id': laufend}), 409
    ok, msg = _analyze_claim(username)
    if not ok:
        return jsonify({'error': msg}), 409
    visible = _visible_roles()
    cands   = _dispatch_candidates(db.get_all_tasks(), include_parked=parked, visible=visible)
    if not cands:
        _analyze_release(username)
        return jsonify({'total': 0})
    db.purge_dispatch_runs(30)
    run_id = db.create_dispatch_run(user_id, username, assign, parked, len(cands))
    _dispatch_run_async(run_id, cands, assign, visible, username)
    return jsonify({'run_id': run_id, 'total': len(cands), 'assign': assign}), 202


@api_bp.get('/tasks/auto-dispatch/runs/<run_id>')
@planner_required
def auto_dispatch_run_get(run_id):
    """Voller Stand eines Laufs. `?seen=1` = die Maske wurde geöffnet (Glockenzähler
    sinkt); ohne Mitarbeiterplanung gilt ein fertiger Lauf damit zugleich als erledigt."""
    user_id = session.get('user_id', '')
    run = db.get_dispatch_run(run_id, user_id)
    if not run:
        return jsonify({'error': 'Nicht gefunden'}), 404
    if (request.args.get('seen') in ('1', 'true') and not run['seen']
            and run['status'] in ('ready', 'error')):
        if run['status'] == 'ready' and not run['assign']:
            db.update_dispatch_run(run_id, seen=1, status='done', only_status=('ready',))
        else:
            db.update_dispatch_run(run_id, seen=1)
        run = db.get_dispatch_run(run_id, user_id)
    run.pop('user_id', None)
    return jsonify(run)


@api_bp.post('/tasks/auto-dispatch/runs/<run_id>/cancel')
@planner_required
def auto_dispatch_run_cancel(run_id):
    """Planung verwerfen (Maske oder ✕ in der Glocke). Bereits befüllte Felder bleiben;
    ein erledigter Lauf wird damit nur aus der Glocke entfernt."""
    run = db.get_dispatch_run(run_id, session.get('user_id', ''))
    if not run:
        return jsonify({'error': 'Nicht gefunden'}), 404
    db.update_dispatch_run(run_id, status='cancelled')
    if run['status'] in ('running', 'ready'):
        _analyze_release()
    return jsonify({'ok': True})


# ── E-Mail ───────────────────────────────────────────────────────────────────

@api_bp.post('/tasks/<task_id>/email')
def task_email(task_id):
    task, err = _task_or_404(task_id)
    if err:
        return err
    role     = task.get('role', '')
    emps     = db.get_employees()
    emp      = emps.get(role, {})
    pm_name  = emps.get('pm', {}).get('name', '')
    comments = db.get_comments(task_id) or []
    return jsonify({
        'to':      emp.get('email') or bridges.email_to(role),
        'subject': bridges.email_subject(task),
        'body':    bridges.email_body(task, emp.get('name', ''), comments, pm_name),
    })


def _calendar_export(task_id):
    """Gemeinsamer Kern der Kalender-Übergabe: (task, events, app_url, error_response)."""
    task, err = _task_or_404(task_id)
    if err:
        return None, None, '', err
    events = calendar_feed.task_events(task, db.get_task_schedule(task_id), date.today().isoformat())
    app_url = db.get_settings().get('outlook_public_url', '')
    return task, events, app_url, None


@api_bp.get('/tasks/<task_id>/calendar-event')
def task_calendar_event(task_id):
    """Termin(e) einer Aufgabe zur Übergabe an das Kalenderprogramm: ab 08:00, Ende =
    Beginn + geplante Dauer. Ein Termin je Planungstag (Tagesplanung), sonst einer am
    Fälligkeitstag. Liefert Direktlinks für Google/Outlook-Web je Termin; die .ics-Datei
    (alle Termine) kommt von /calendar.ics."""
    task, events, app_url, err = _calendar_export(task_id)
    if err:
        return err
    return jsonify({
        'ics_url': f'/api/tasks/{task_id}/calendar.ics',
        'events': [{
            'date':        e['date'],
            'start':       e['start'].strftime('%H:%M'),
            'end':         e['end'].strftime('%H:%M'),
            'summary':     e['summary'],
            'google_url':  calendar_feed.google_url(task, e, app_url),
            'outlook_url': calendar_feed.outlook_url(task, e, app_url),
        } for e in events],
    })


@api_bp.get('/tasks/<task_id>/calendar.ics')
def task_calendar_ics(task_id):
    task, events, app_url, err = _calendar_export(task_id)
    if err:
        return err
    name = re.sub(r'[^A-Za-z0-9._-]+', '_', task.get('ticket_id') or task.get('title') or 'aufgabe').strip('_')[:60] or 'aufgabe'
    return Response(
        calendar_feed.build_task_ics(task, events, app_url),
        content_type='text/calendar; charset=utf-8',
        headers={'Content-Disposition': f'attachment; filename="{name}.ics"'})


@api_bp.post('/overdue-mails')
def overdue_mails():
    """Liefert die Überfälligkeits-Mails als Daten — der Browser öffnet die mailto-Links."""
    grouped = db.get_overdue_tasks_grouped()
    vis     = _visible_roles()
    if vis is not None:
        grouped = {r: ts for r, ts in grouped.items() if (r or 'inbox') in vis}
    emps    = db.get_employees()
    pm_name = emps.get('pm', {}).get('name', '')
    mails   = []
    count   = 0
    for role, task_list in grouped.items():
        emp = emps.get(role, {})
        to  = emp.get('email') or bridges.email_to(role)
        if not to:
            continue
        name = emp.get('name') or role
        mails.append({
            'role':    role,
            'to':      to,
            'subject': bridges.overdue_email_subject(len(task_list)),
            'body':    bridges.overdue_email_body(task_list, name, pm_name),
        })
        count += len(task_list)
    return jsonify({'tasks': count, 'recipients': len(mails), 'mails': mails})


# ── Import ───────────────────────────────────────────────────────────────────

@api_bp.post('/import/parse')
def import_parse_file():
    """Excel-Datei (.xlsx) serverseitig in eine Roh-Zellen-Matrix wandeln —
    die Spalten-Zuordnung + Validierung macht das Frontend."""
    f = request.files.get('file')
    if not f:
        return jsonify({'error': 'Keine Datei übermittelt'}), 400
    try:
        from datetime import datetime as _dt, date as _d
        import zipfile
        from openpyxl import load_workbook
        data = BytesIO(f.read())
        # Zip-Bomb-Schutz: openpyxl entpackt sharedStrings.xml beim Öffnen komplett in
        # den Speicher — eine kleine Datei könnte sonst den einzigen Worker erschöpfen.
        with zipfile.ZipFile(data) as z:
            if sum(i.file_size for i in z.infolist()) > config.MAX_UNZIPPED_BYTES:
                return jsonify({'error': 'Datei ist entpackt zu groß für einen Import'}), 400
        data.seek(0)
        wb = load_workbook(data, read_only=True, data_only=True)
        ws = wb.active   # erste Tabelle
        rows = []
        for row in ws.iter_rows(min_row=1, max_row=2000, max_col=40, values_only=True):
            vals = []
            for v in row:
                if v is None:
                    vals.append('')
                elif isinstance(v, _dt):
                    vals.append(v.date().isoformat())
                elif isinstance(v, _d):
                    vals.append(v.isoformat())
                elif isinstance(v, float):
                    vals.append(f'{v:g}')
                else:
                    vals.append(str(v).strip())
            if any(vals):
                rows.append(vals)
        wb.close()
    except Exception as e:
        return jsonify({'error': f'Datei konnte nicht als Excel gelesen werden ({type(e).__name__})'}), 400
    return jsonify({'rows': rows})


IMPORT_MAX_ROWS = 2000   # wie /import/parse
_IMPORT_TEXT = {'title': 500, 'description': 50000, 'customer': 200, 'project': 200, 'ticket_id': 100,
                'tags': 500, 'participants': 1000, 'next_step': 200, 'task_type': 100}


def _may_edit_master_data():
    return bool(session.get('is_admin') or (auth.current_user() or {}).get('may_edit_master_data'))


def _clean_import_rows(rows):
    """Zeilen des Excel-Imports prüfen wie eine neue Aufgabe. Rückgabe (gültige Zeilen, übersprungene
    [{row, title, error}], Fehlertext). Nur bekannte Felder; unbekannte Rolle → Eingang."""
    if not isinstance(rows, list):
        return [], [], 'tasks muss eine Liste sein'
    if len(rows) > IMPORT_MAX_ROWS:
        return [], [], f'Höchstens {IMPORT_MAX_ROWS} Zeilen je Import'
    emps = db.get_employees()
    hidden = {c['name'].lower() for c in db.get_customers() if not auth.customer_visible(_cust_allowed(), c)}
    clean, skipped = [], []
    for i, raw in enumerate(rows, 1):
        if not isinstance(raw, dict):
            skipped.append({'row': i, 'title': '', 'error': 'Zeile ist kein Objekt'})
            continue
        r, error = {}, None
        for field, limit in _IMPORT_TEXT.items():
            value = raw.get(field)
            if isinstance(value, (dict, list)):
                error = f'{field} muss Text sein'
                break
            r[field] = ('' if value is None else str(value)).strip()[:limit]
        role = str(raw.get('role') or 'inbox')
        r.update({'role': role if role in emps else 'inbox', 'status': raw.get('status') or 'Neu',
                  'priority': raw.get('priority') or 'Mittel', 'due_date': raw.get('due_date') or '',
                  'estimated_hours': raw.get('estimated_hours') or 0})
        error = error or _validate_task_fields(r, creating=True)
        if not error and r['customer'].lower() in hidden:
            error = _HIDDEN_CUSTOMER_TEXT
        if error:
            skipped.append({'row': i, 'title': r.get('title', '')[:80], 'error': error})
        else:
            clean.append(r)
    return clean, skipped, None


@api_bp.post('/import')
@_ai_limited('import', 5)
def import_tasks():
    body = request.get_json(silent=True) or {}
    filename = str(body.get('filename') or '').strip()[:120]
    username = session.get('username', '')
    rows, skipped, err = _clean_import_rows(body.get('tasks'))
    if err:
        return jsonify({'error': err}), 400
    raw_names = list({r['customer'] for r in rows if r['customer']})
    if raw_names:
        # Neue Kunden legt nur an, wer Stammdaten pflegen darf; sonst bleibt der Name Text
        own = _cust_allowed()
        cust_map = db.match_or_create_customers(
            raw_names, create=_may_edit_master_data() and own != set(),
            location_ids='' if own is None else ','.join(sorted(own)))
        for r in rows:
            r['customer'] = cust_map.get(r['customer'], r['customer'])
    # Umverteilungssperre: unerlaubte Zuordnungen landen im Eingang (statt Abbruch)
    user = auth.current_user()
    locked = _assign_targets_new(user)
    for r in rows:   # Herkunft bestimmt der Server
        r['created_by']  = username
        r['created_via'] = 'excel-import'
        if locked is not None and (r.get('role') or 'inbox') not in locked:
            r['role'] = 'inbox'
    created = db.batch_create_tasks(rows)
    creation_note = f'Aufgabe erstellt (Excel-Import{": " + filename if filename else ""})'
    for t in created:
        _log_task_created(t, username, creation_note)
    classify_errors = []
    if created:
        assign = _assign_employee_enabled()
        emps = db.get_employees()
        type_names = [t['name'] for t in db.get_task_types()]
        # Kapazitäts-Snapshot für den ganzen Batch + Mitschrift der im Batch vergebenen Stunden
        dispatch_open  = [t for t in db.get_all_tasks() if t.get('status') != 'Erledigt']
        # Abwesenheiten EINMAL für den ganzen Stapel — sonst eine Abfrage je Zeile.
        batch_absences = _absences_window(date.today().isoformat(),
                                          (date.today() + timedelta(days=400)).isoformat())
        default_days   = _dispatch_default_days()
        dispatch_extra = {}   # {role: [(eff_due_iso, hours), …]}
        dispatch_lock  = threading.Lock()

        def _classify_and_update(task):
            try:
                customer   = task.get('customer', '')
                project    = task.get('project', '')
                milestones = db.get_milestones_by_names(customer, project) if customer and project else []
                shortlist  = _shortlist_employees(f"{task['title']} {task.get('description', '')}", emps)
                planning   = None
                if assign:
                    with dispatch_lock:
                        extra_snap = {r: list(v) for r, v in dispatch_extra.items()}
                    planning = _planning_snapshot(
                        shortlist, dispatch_open,
                        _dispatch_horizon(task.get('due_date', ''), default_days), extra_snap,
                        absences=batch_absences)
                result = ai_classifier.classify(
                    task['title'],
                    task.get('description', ''),
                    customer,
                    employees=shortlist,
                    milestones=milestones or None,
                    task_types=type_names,
                    planning=planning,
                )
                if result.get('prompt_injection'):
                    # unklassifiziert im Eingang lassen — nichts aus der KI übernehmen
                    _guard_note(task['id'], result['error'])
                    return result['error']
                if not result.get('error') and assign:
                    with dispatch_lock:
                        result = _capacity_dispatch(result, emps=emps, open_tasks=dispatch_open,
                                                    extra_load=dispatch_extra,
                                                    due_date=task.get('due_date', ''),
                                                    default_days=default_days,
                                                    absences=batch_absences)
                        if result.get('role') and result['role'] != 'inbox':
                            eff_due = (task.get('due_date') or '').strip() or _base_horizon(default_days)
                            dispatch_extra.setdefault(result['role'], []).append(
                                (eff_due, float(result.get('estimated_hours') or 0)))
                elif not assign:
                    # Ohne Mitarbeiterplanung: Felder befüllen, aber im Eingang lassen.
                    result['role'] = 'inbox'
                    result['manual_planning'] = False
                    result.pop('dispatch_note', None)
                update_data = {
                    'role':                   result.get('role', 'inbox'),
                    'priority':               result.get('priority', 'Mittel'),
                    'tags':                   result.get('tags', ''),
                    'structured_description': result.get('structured_description', ''),
                    'ai_reasoning':           result.get('reasoning', ''),
                    'ai_confidence':          float(result.get('confidence', 0.0)),
                    'manual_planning':        1 if result.get('manual_planning') else 0,
                }
                if locked is not None and update_data['role'] not in locked:
                    update_data['role'] = 'inbox'
                if result.get('dispatch_note'):
                    db.log_activity(task['id'], 'KI', result['dispatch_note'])
                if milestones and result.get('milestone_id'):
                    valid_ids = {m['id'] for m in milestones}
                    if result['milestone_id'] in valid_ids:
                        update_data['milestone_id'] = result['milestone_id']
                # importierte (manuell zugeordnete) Aufwände nie überschreiben
                if result.get('estimated_hours') and not float(task.get('estimated_hours') or 0):
                    update_data['estimated_hours'] = result['estimated_hours']
                if result.get('task_type'):
                    update_data['task_type'] = result['task_type']
                if result.get('next_step'):
                    update_data['next_step'] = result['next_step']
                # nicht-Standard-Priorität aus dem Import behalten (Regel wie beim Auto-Dispatch)
                if task.get('priority') and task['priority'] != 'Mittel':
                    update_data['priority'] = task['priority']
                db.update_task(task['id'], update_data, username='KI')
                if update_data.get('role') not in (None, '', 'inbox'):
                    db.notify_task_assigned(task, update_data['role'], 'KI')
                return result.get('error') or ''
            except Exception as e:
                msg = f'{type(e).__name__}: {e}'
                print(f'import classify {task["id"]}: {msg}')
                return msg

        with ThreadPoolExecutor(max_workers=5) as ex:
            classify_errors = [e for e in ex.map(_classify_and_update, created) if e]

    # Nur unique Fehler zurückgeben (alle 5 Tasks hätten z.B. den gleichen Connection-Error)
    return jsonify({
        'imported':        len(created),
        'skipped':         skipped,
        'classify_errors': list(dict.fromkeys(classify_errors))[:5],
    })


# ── Comments ─────────────────────────────────────────────────────────────────

@api_bp.get('/tasks/<task_id>/comments')
def get_comments(task_id):
    _task, err = _task_or_404(task_id)
    if err:
        return err
    comments = db.get_comments(task_id)
    avatars = db.public_avatars_by_user()
    for c in comments:
        if c.get('user_id') in avatars:
            c['avatar_url'] = avatars[c['user_id']]
    return jsonify(comments)


@api_bp.post('/tasks/<task_id>/comments')
def create_comment(task_id):
    _task, err = _task_or_404(task_id)
    if err:
        return err
    body = request.get_json(silent=True) or {}
    text = body.get('text')
    if not isinstance(text, str) or not text.strip():
        return jsonify({'error': 'Kommentar ist leer'}), 400
    if len(text) > 50000:
        return jsonify({'error': 'Kommentar ist zu lang (höchstens 50000 Zeichen)'}), 400
    c = db.create_comment(task_id, text, session.get('username', ''),
                          session.get('user_id', ''))
    _notify_comment(_task, c)
    return jsonify(c), 201


@api_bp.delete('/comments/<comment_id>')
def delete_comment(comment_id):
    comment = db.get_comment(comment_id)
    if not comment:
        return jsonify({'error': 'Nicht gefunden'}), 404
    _task, err = _task_or_404(comment['task_id'])
    if err:
        return err
    # Eigentum über user_id (nicht username, s. db._migrate) — ein Admin darf immer.
    if not session.get('is_admin') and comment.get('user_id') != session.get('user_id'):
        return jsonify({'error': 'Nur der Autor oder ein Admin darf diesen Kommentar löschen'}), 403
    db.delete_comment(comment_id)
    return jsonify({'ok': True})


# ── Zeiterfassung ────────────────────────────────────────────────────────────

def _round_quarter(h):
    """Kaufmännisch auf 15 Minuten runden. Bewusst nicht round(): Pythons
    Banker's Rounding würde Kanten wie 1,125 h auf 1,0 statt 1,25 runden."""
    return math.floor(h * 4 + 0.5) / 4.0


def _parse_hhmm(value):
    """'HH:MM' → Minuten seit 00:00, sonst None. „24:00" ist als EXAKTES Tagesende
    zugelassen (hh==24 nur mit mm==0) — ein 24h-Eintrag erzeugt genau diesen Wert
    als end_time (s.u.); ohne diese Ausnahme ließ sich ein gespeicherter 24h-
    Eintrag beim erneuten vollständigen Mitsenden nicht mehr speichern, weil
    _parse_hhmm ihn als „ungültige Uhrzeit" ablehnte (Audit 2026-10)."""
    m = re.fullmatch(r'(\d{1,2}):(\d{2})', str(value or '').strip())
    if not m:
        return None
    hh, mm = int(m.group(1)), int(m.group(2))
    if mm > 59 or hh > 24 or (hh == 24 and mm != 0):
        return None
    return hh * 60 + mm


def _normalize_time_entry(body, existing=None):
    """Validiert und leitet einen Zeiteintrag ab. Return (data, None) oder (None, fehler).
    Bei PUT wird über `existing` gemerged, damit Teil-Updates funktionieren."""
    ACTIVITY_TYPES = db.activity_type_names()
    src = dict(existing or {})
    src.update({k: v for k, v in body.items()
                if k in ('entry_date', 'employee_role', 'activity_type',
                         'start_time', 'end_time', 'hours', 'text')})

    entry_date = str(src.get('entry_date') or '').strip()
    try:
        date.fromisoformat(entry_date)
    except ValueError:
        return None, 'Ungültiges Datum (erwartet JJJJ-MM-TT).'

    employee_role = str(src.get('employee_role') or '').strip()
    if employee_role == 'inbox' or employee_role not in db.get_employees():
        return None, 'Bitte einen gültigen Mitarbeiter wählen.'

    activity_type = str(src.get('activity_type') or '').strip()
    # Eine inzwischen entfernte Leistungsart darf ein bestehender Eintrag behalten
    if activity_type not in ACTIVITY_TYPES and not (existing and activity_type == existing.get('activity_type')):
        return None, f"Ungültige Leistungsart (erlaubt: {', '.join(ACTIVITY_TYPES)})."

    # PUT-Merge: gibt der Client nur die Dauer an, gelten die alten Von/Bis-Zeiten
    # nicht mehr (sonst würden sie das Dauer-Update übersteuern); gibt er Von/Bis
    # an, wird die Dauer daraus neu berechnet.
    if 'hours' in body and 'start_time' not in body and 'end_time' not in body:
        src['start_time'] = ''
        src['end_time']   = ''
    start_raw = str(src.get('start_time') or '').strip()
    end_raw   = str(src.get('end_time') or '').strip()

    if start_raw and end_raw:
        start_min = _parse_hhmm(start_raw)
        end_min   = _parse_hhmm(end_raw)
        if start_min is None or end_min is None:
            return None, 'Ungültige Uhrzeit (erwartet HH:MM).'
        if end_min <= start_min:
            return None, 'Bis-Zeit muss nach Von-Zeit liegen.'
        hours = _round_quarter((end_min - start_min) / 60.0)
        if hours <= 0:
            return None, 'Zeitraum ist kürzer als 15 Minuten.'
        start_time, end_time = f'{start_min // 60:02d}:{start_min % 60:02d}', \
                               f'{end_min // 60:02d}:{end_min % 60:02d}'
    elif not start_raw and not end_raw:
        try:
            hours = float(str(src.get('hours') or '0').replace(',', '.'))
        except ValueError:
            return None, 'Ungültige Dauer.'
        # float() akzeptiert "nan"/"inf" anstandslos — ohne diese Prüfung brach
        # _round_quarter() darauf mit ValueError/OverflowError ab (500 statt
        # eines sauberen Feldfehlers, Audit 2026-10).
        if not math.isfinite(hours):
            return None, 'Ungültige Dauer.'
        if hours <= 0:
            return None, 'Bitte Von/Bis oder Dauer angeben.'
        hours = _round_quarter(hours)
        if hours <= 0:
            return None, 'Dauer ist kürzer als 15 Minuten.'
        if hours > 24:
            return None, 'Dauer darf 24 Stunden nicht überschreiten.'
        total_min = int(hours * 60)
        start_time, end_time = '00:00', f'{total_min // 60:02d}:{total_min % 60:02d}'
    else:
        return None, 'Von und Bis müssen gemeinsam angegeben werden — oder nur die Dauer.'

    return {'entry_date': entry_date, 'employee_role': employee_role,
            'activity_type': activity_type, 'start_time': start_time,
            'end_time': end_time, 'hours': hours,
            'text': str(src.get('text') or '').strip()[:2000]}, None


def _improve_time_text_async(entry_id, raw_text):
    """„Speichern mit KI-Text": Der Eintrag ist bereits gespeichert (Erfassung
    schließt sofort) — die KI formuliert den Text im Hintergrund aus.
    Bei KI-Fehlern bleibt der Rohtext stehen."""
    def run():
        improved, err = ai_classifier.improve_time_text(raw_text)
        if err or not improved:
            print(f'AI-Text {entry_id}: übersprungen ({err or "leere Antwort"})')
            return
        if not db.set_time_entry_text_if(entry_id, improved[:2000], raw_text):
            print(f'AI-Text {entry_id}: verworfen (Text wurde inzwischen von Hand geändert)')
    threading.Thread(target=run, daemon=True).start()


def _maybe_ai_text(body, entry):
    """Startet die Hintergrund-Ausformulierung, wenn ai_text gesetzt und Text vorhanden."""
    if body.get('ai_text') and entry.get('text'):
        _improve_time_text_async(entry['id'], entry['text'])
        return True
    return False


def _fmt_hours_de(h):
    return f'{h:g}'.replace('.', ',')


def _budget_check(task, add_hours, exclude_id=None):
    """Budgetprüfung beim Speichern eines Zeiteintrags. Rechnet wie die Budgetzeile im
    Aufgabendialog (Issue #9): eine Hauptaufgabe zählt ihre eigenen Zeiten UND die ihrer
    Unteraufgaben gegen ihr Budget. Eine Buchung auf eine Unteraufgabe wird gegen deren
    eigenes Budget geprüft und zusätzlich gegen das der Hauptaufgabe, in deren Budget
    die Unteraufgabe steckt. Return: dict der ersten Überschreitung oder None."""
    parent_id = task.get('parent_task_id') or ''
    over = _budget_check_one(task, add_hours, exclude_id, with_subtasks=not parent_id)
    if over or not parent_id:
        return over
    parent = db.get_task(parent_id)
    return _budget_check_one(parent, add_hours, exclude_id, with_subtasks=True) if parent else None


def _budget_check_one(task, add_hours, exclude_id, with_subtasks):
    """Summe aller erfassten Zeiten (inkl. des neuen/geänderten Eintrags) gegen den
    geschätzten Aufwand (= Budget). Überschreitet die Summe Budget × (1 + Schwelle aus
    settings['time_budget_pct']), ist eine Begründung Pflicht.
    Ohne Budget (estimated_hours = 0) keine Prüfung.
    Bei offener Budgeterweiterung zählen nur die bereits freigegebenen Stunden."""
    budget = float(task.get('estimated_hours') or 0)
    approved = float(task.get('budget_approved_hours') or 0)
    if task.get('budget_released') and 0 < approved < budget:
        budget = approved
    if budget <= 0:
        return None
    try:
        pct = float(db.get_settings().get('time_budget_pct') or 0)
    except ValueError:
        pct = 0.0
    entries = (db.get_time_entries_merged(task['id']) if with_subtasks
               else db.get_time_entries(task['id']))
    free = db.non_budget_activity_types()   # z. B. Gewährleistung zählt nicht (Issue #18)
    booked = sum(float(e.get('hours') or 0) for e in entries
                 if e['id'] != exclude_id and e.get('activity_type') not in free)
    total = booked + add_hours
    limit = budget * (1 + pct / 100.0)
    if total <= limit + 1e-9:
        return None
    return {'budget_exceeded': True, 'budget': budget,
            'total': round(total, 2), 'limit': round(limit, 2),
            'threshold_pct': pct,
            'over_pct': round((total / budget - 1) * 100.0, 1),
            'budget_task_id': task['id']}


def _budget_error(over):
    over['error'] = (
        f"Zeitbudget überschritten: {_fmt_hours_de(over['total'])} h erfasst bei "
        f"{_fmt_hours_de(over['budget'])} h Budget"
        + (f" (Schwelle {_fmt_hours_de(over['limit'])} h)" if over['threshold_pct'] else '')
        + ' — bitte eine Begründung angeben.')
    return jsonify(over), 409


def _log_budget_reason(task_id, over, reason, actor=None):
    db.log_activity(task_id, (actor or {}).get('username') or session.get('username', ''),
                    f"Budget überschritten ({_fmt_hours_de(over['total'])} h von "
                    f"{_fmt_hours_de(over['budget'])} h) — Begründung: {reason}")


def _notify_budget_over(task, over, reason, who_role, actor=None):
    """Glockenhinweis „Budget überschritten" an den Projekt-Owner (projects.owner_role →
    verknüpfte Benutzer). Kein Owner ⇒ keine Meldung; der Verursacher bekommt keine über
    sich selbst. Ein Meldungsfehler darf das Buchen der Zeit nie scheitern lassen."""
    try:
        proj = db.get_project_by_names(task.get('customer', ''), task.get('project', ''))
        owner = (proj or {}).get('owner_role') or ''
        if not owner:
            return
        me = (actor or {}).get('username') or session.get('username', '')
        who = _role_display(who_role) if who_role else ''
        who = who if who and who != 'inbox' else me
        detail = json.dumps({
            'who': who, 'title': task.get('title', ''), 'ticket': task.get('ticket_id', ''),
            'customer': task.get('customer', ''), 'project': task.get('project', ''),
            'total': over['total'], 'budget': over['budget'], 'over_pct': over['over_pct'],
            'reason': reason or '',
        }, ensure_ascii=False)
        for uid in db.users_by_employee_role(owner, exclude_username=me):
            db.add_notice(uid, 'budget', 1, detail, task_id=task['id'])
    except Exception:
        pass


def _notify_comment(task, comment):
    """Glockenhinweis „Neuer Kommentar" an die Zuständigen der Aufgabe (Mitarbeiter der
    Spalte) und den Ersteller — nie an den Autor selbst. Fehler dürfen das Speichern nie stören."""
    try:
        if not (comment.get('text') or '').strip():
            return
        me_id = comment.get('user_id') or ''
        ids = set(db.users_by_employee_role(task.get('role', ''), exclude_username=comment.get('username', '')))
        creator = db.get_user_by_username(task.get('created_by') or '')
        if creator:
            ids.add(creator['id'])
        ids.discard(me_id)
        detail = json.dumps({'who': comment.get('username', ''), 'title': task.get('title', ''),
                             'text': comment['text'][:300]}, ensure_ascii=False)
        for uid in ids:
            db.add_notice(uid, 'comment', 1, detail, task_id=task['id'])
    except Exception:
        pass


def _notify_review_result(entry, outcome, hours_text):
    """Rückmeldung an den Buchenden, was der Owner mit der Überbuchung entschieden hat."""
    try:
        uid = entry.get('user_id') or ''
        if not uid or uid == session.get('user_id', ''):
            return
        task = db.get_task(entry['task_id']) or {}
        detail = json.dumps({'who': session.get('username', ''), 'title': task.get('title', ''),
                             'outcome': outcome, 'hours': hours_text}, ensure_ascii=False)
        db.add_notice(uid, 'review_result', 1, detail, task_id=entry['task_id'])
    except Exception:
        pass


def _project_owner_role(task):
    proj = db.get_project_by_names((task or {}).get('customer', ''), (task or {}).get('project', ''))
    return (proj or {}).get('owner_role') or ''


def _signal_hit(*texts):
    """Erstes Signalwort (Admin-Setting overbooking_signal_words), das in einem der Texte vorkommt."""
    words = [w.strip().lower() for w in
             str(db.get_settings().get('overbooking_signal_words') or '').replace('\n', ',').split(',')
             if w.strip()]
    hay = ' '.join(str(t or '') for t in texts).lower()
    return next((w for w in words if w in hay), '')


def _review_overbooking_async(entry_id, reason, text, title, hours):
    """Nach dem Speichern: ① Begründung per KI ausformulieren, ② Signalwörter, ③ KI-Urteil.
    Nur „ok“ ohne Signalwort wird automatisch freigegeben; alles andere (auch KI-Ausfall)
    bleibt „open“ für den Projekt-Owner. Der Mitarbeiter wird nie blockiert."""
    def run():
        try:
            final_reason = reason
            improved, err = ai_classifier.improve_time_text(reason)
            if improved and not err and db.set_over_reason_if(entry_id, improved[:500], reason):
                final_reason = improved[:500]
            hit = _signal_hit(reason, final_reason, text)
            verdict, comment, err = ai_classifier.review_overbooking(final_reason, text, title, hours)
            cur = db.get_time_entry(entry_id)
            if not cur or cur.get('review_status') != 'open':
                return   # inzwischen vom Owner entschieden bzw. Eintrag weg
            if hit:
                verdict, comment = 'review', f'Signalwort „{hit}“ ' + (f'— {comment}' if comment else '')
            if verdict == 'ok':
                db.set_review(entry_id, 'approved', 'ok', comment, by='KI')
            else:
                db.set_review(entry_id, 'open', 'review', comment or err)
        except Exception as e:
            print(f'Überbuchungs-Prüfung {entry_id}: {e}')
    threading.Thread(target=run, daemon=True).start()


def _start_overbooking_review(entry, task, reason, actor=None):
    """Prüfstatus für eine überbuchte Zeit setzen und die Hintergrund-Prüfung starten.
    Bucht der Projekt-Owner selbst, entfällt die Freigabe (keine Selbstfreigabe-Schleife)."""
    try:
        owner = _project_owner_role(task)
        if actor is not None:   # ohne Sitzung (MCP): gebuchter Mitarbeiter zählt als Akteur
            me = {'employee_role': actor.get('employee_role', '')}
        else:
            me = db.get_user(session.get('user_id', '')) or {}
        if owner and me.get('employee_role') == owner:
            db.set_review(entry['id'], 'approved', 'ok', 'Eigene Buchung des Projektleiter',
                          by=(actor or {}).get('username') or session.get('username', ''))
            return
        db.set_review(entry['id'], 'open', '', '')
        _review_overbooking_async(entry['id'], reason, entry.get('text', ''),
                                  task.get('title', ''), float(entry.get('hours') or 0))
    except Exception as e:
        print(f'Überbuchungs-Prüfung Start: {e}')


def _time_entry_sums(entries):
    ACTIVITY_TYPES = db.activity_type_names()
    sums = {t: 0.0 for t in ACTIVITY_TYPES}
    for e in entries:
        t = e.get('activity_type')
        if t in sums:
            sums[t] += float(e.get('hours') or 0)
    sums['total'] = sum(sums[t] for t in ACTIVITY_TYPES)
    return {k: round(v, 2) for k, v in sums.items()}


def _split_hidden_entries(entries, vis):
    """Verschmolzene Zeiteinträge → (sichtbare, Stunden der verborgenen). Verborgen ist ein
    Eintrag einer Unteraufgabe, wenn weder deren Spalte noch die buchende Person sichtbar ist."""
    if vis is None:
        return entries, 0
    shown, hidden = [], 0.0
    for e in entries:
        if (not e.get('subtask_id') or (e.get('subtask_role') or 'inbox') in vis
                or (e.get('employee_role') or 'inbox') in vis):
            shown.append(e)
        else:
            hidden += float(e.get('hours') or 0)
    return shown, round(hidden, 2)


@api_bp.get('/tasks/<task_id>/time-entries')
def get_time_entries(task_id):
    _task, err = _task_or_404(task_id)
    if err:
        return err
    vis = _visible_roles()
    # Hauptaufgabe: eigene + Unteraufgaben-Zeiten verschmolzen (inkl. Texten/Herkunft).
    # Unteraufgaben außerhalb der Sicht zählen in den Summen, ihre Einträge bleiben verborgen.
    # ?from=&to= grenzt den Zeitraum ein (Reiter „Zeiten“ der Projektseite)
    d_from, d_to = _si_range()
    entries = [e for e in db.get_time_entries_merged(task_id)
               if (not d_from or (e.get('entry_date') or '') >= d_from)
               and (not d_to or (e.get('entry_date') or '') <= d_to)]
    shown, hidden_hours = _split_hidden_entries(entries, vis)
    gate = _release_gate(_task)
    return jsonify({'entries': shown, 'sums': _time_entry_sums(entries), 'hidden_hours': hidden_hours,
                    'release_gate': gate['mode'] if gate else ''})


@api_bp.get('/time-entries')
def get_all_time_entries():
    """Übergreifende Auswertung aller Zeiteinträge (inkl. Ticket-Kontext).
    Filter: since/until (entry_date, JJJJ-MM-TT), employee (Rollen-Key)."""
    entries = db.get_all_time_entries(
        since=request.args.get('since', '').strip(),
        until=request.args.get('until', '').strip(),
        employee_role=request.args.get('employee', '').strip(),
    )
    vis = _visible_roles()
    if vis is not None:
        entries = [e for e in entries if (e.get('employee_role') or 'inbox') in vis]
    return jsonify({'entries': entries, 'sums': _time_entry_sums(entries)})


def _month_lock_msg(month):
    return (f'Der Monat {month[5:7]}/{month[:4]} ist für die Zeiterfassung gesperrt. '
            'Zeiten darin können nicht mehr angelegt, geändert oder gelöscht werden.')


def _month_lock_error(*dates):
    """409 {code: month_locked}, wenn eines der Daten in einem gesperrten Monat liegt (Issue #23)."""
    months = db.locked_months()
    for d in dates:
        m = db.month_locked(d, months)
        if m:
            return jsonify({'error': _month_lock_msg(m), 'code': 'month_locked', 'month': m}), 409
    return None


class BookingError(Exception):
    """Buchung abgewiesen: Meldung + optionale Zusatzdaten (z. B. Budget-Stand bei 409)."""
    def __init__(self, message, status=400, extra=None):
        super().__init__(message)
        self.status, self.extra = status, extra or {}


def _day_limit_error(data, exclude_id=''):
    """Höchstens 24 Stunden je Person und Tag. Fehlertext oder None."""
    booked = db.booked_on_day(data['employee_role'], data['entry_date'], exclude_id)
    if booked + data['hours'] <= 24 + 1e-9:
        return None
    return (f'Mehr als 24 Stunden an einem Tag: am {date.fromisoformat(data["entry_date"]):%d.%m.%Y} '
            f'sind schon {_fmt_hours_de(booked)} h gebucht.')


def _may_book_for(role):
    """Zeiten nur für sich selbst und für Personen, deren Spalte man sieht."""
    vis = _visible_roles()
    return vis is None or role in vis or role == ((auth.current_user() or {}).get('employee_role') or '')


def _book_time(task, body, username, user_id, actor=None):
    """Gemeinsamer Kern für Web (create_time_entry) und MCP: validieren, Budgetprüfung
    (Begründung Pflicht über der Schwelle), speichern, protokollieren, Owner-Hinweis und
    KI-Prüfung. Wirft BookingError; `actor` ersetzt die Sitzung (nur MCP)."""
    data, err = _normalize_time_entry(body)
    if err:
        raise BookingError(err)
    err = _day_limit_error(data)
    if err:
        raise BookingError(err)
    locked = db.month_locked(data['entry_date'])
    if locked:
        raise BookingError(_month_lock_msg(locked), 409,
                           {'error': _month_lock_msg(locked), 'code': 'month_locked', 'month': locked})
    gate = _release_gate(task)
    if gate and gate['mode'] == 'block':
        raise BookingError(gate['text'], 409, _gate_error(gate))
    reason = str(body.get('over_budget_reason') or '').strip()[:500]
    over = (None if data['activity_type'] in db.non_budget_activity_types()
            else _budget_check(task, data['hours']))
    if over and not reason:
        _budget_error(over)           # füllt over['error']
        raise BookingError(over['error'], 409, over)
    data['over_budget_reason'] = reason if over else ''
    entry = db.create_time_entry(task['id'], data, username, user_id)
    entry['ai_text_pending'] = _maybe_ai_text(body, entry)
    db.log_activity(task['id'], username,
                    f"Zeit erfasst: {_fmt_hours_de(data['hours'])} h {data['activity_type']}")
    if over:
        _log_budget_reason(task['id'], over, reason, actor)
        _notify_budget_over(task, over, reason, data.get('employee_role', ''), actor)
        _start_overbooking_review(entry, task, reason, actor)
        entry = db.get_time_entry(entry['id']) | {'ai_text_pending': entry.get('ai_text_pending')}
    if gate:
        entry['budget_warning'] = gate['text']
    return entry


@api_bp.post('/tasks/<task_id>/time-entries')
def create_time_entry(task_id):
    task, err = _task_or_404(task_id)
    if err:
        return err
    body = request.get_json(silent=True) or {}
    # Mitarbeiter vorbelegen: verknüpfter Mitarbeiter des angemeldeten Benutzers
    if not str(body.get('employee_role') or '').strip():
        user = db.get_user(session['user_id']) or {}
        body['employee_role'] = user.get('employee_role') or ''
    if not _may_book_for(str(body.get('employee_role') or '').strip()):
        return jsonify({'error': 'Keine Berechtigung, für diese Person Zeiten zu erfassen'}), 403
    try:
        entry = _book_time(task, body, session.get('username', ''), session.get('user_id', ''))
    except BookingError as e:
        if e.status == 409:
            return jsonify(e.extra), 409
        return jsonify({'error': str(e)}), e.status
    return jsonify(entry), 201


def _own_or_admin(entry):
    # user_id statt username (seit v2.155): eine Umbenennung darf dem Ersteller
    # nicht die Rechte entziehen, und ein neues Konto mit demselben alten Namen
    # darf sie nicht erben (Audit 2026-10). Alte Einträge ohne eindeutig
    # zuordenbare user_id (s. db._migrate-Backfill) gehören dann nur noch Admins.
    is_owner = bool(entry.get('user_id')) and entry['user_id'] == session.get('user_id')
    return is_owner or session.get('is_admin')


@api_bp.put('/time-entries/<entry_id>')
def update_time_entry(entry_id):
    entry = db.get_time_entry(entry_id)
    if not entry:
        return jsonify({'error': 'Not found'}), 404
    _task, err = _task_or_404(entry['task_id'])
    if err:
        return err
    if not _own_or_admin(entry):
        return jsonify({'error': 'Nur eigene Einträge dürfen bearbeitet werden.'}), 403
    body = request.get_json(silent=True) or {}
    # Budget-Begründung ist nachträglich nur durch Admins änderbar
    existing_reason = str(entry.get('over_budget_reason') or '')
    new_reason = None
    if 'over_budget_reason' in body:
        new_reason = str(body.get('over_budget_reason') or '').strip()[:500]
        if existing_reason and new_reason != existing_reason and not session.get('is_admin'):
            return jsonify({'error': 'Die Budget-Begründung kann nachträglich nur ein Admin ändern.'}), 403
    data, err = _normalize_time_entry(body, existing=entry)
    # Bestand über 24 h bleibt korrigierbar, solange der Tag nicht weiter wächst
    grows = data and (data['hours'] > float(entry.get('hours') or 0) + 1e-9
                      or (data['employee_role'], data['entry_date']) != (entry['employee_role'], entry['entry_date']))
    err = err or (_day_limit_error(data, entry_id) if grows else None)
    if err:
        return jsonify({'error': err}), 400
    if data['employee_role'] != entry['employee_role'] and not _may_book_for(data['employee_role']):
        return jsonify({'error': 'Keine Berechtigung, für diese Person Zeiten zu erfassen'}), 403
    lock = _month_lock_error(entry.get('entry_date'), data['entry_date'])
    if lock:
        return lock
    task = db.get_task(entry['task_id'])
    # Ohne Freigabe nur das AUFSTOCKEN sperren — Korrekturen nach unten und am Text bleiben möglich
    more = data['hours'] > float(entry.get('hours') or 0) + 1e-9
    gate = _release_gate(task) if task and more else None
    if gate and gate['mode'] == 'block':
        return jsonify(_gate_error(gate)), 409
    over = (_budget_check(task, data['hours'], exclude_id=entry_id)
            if task and data['activity_type'] not in db.non_budget_activity_types() else None)
    reason = new_reason if new_reason is not None else existing_reason
    if over and not reason:
        return _budget_error(over)
    # Rutscht der Eintrag durch die Änderung zurück ins Budget, entfällt die Begründung
    data['over_budget_reason'] = reason if over else ''
    updated = db.update_time_entry(entry_id, data)
    updated['ai_text_pending'] = _maybe_ai_text(body, updated)
    if over and reason != existing_reason:
        _log_budget_reason(entry['task_id'], over, reason)
        _notify_budget_over(task, over, reason, data.get('employee_role', ''))
        _start_overbooking_review(updated, task, reason)
        updated = db.get_time_entry(entry_id) | {'ai_text_pending': updated.get('ai_text_pending')}
    elif not over and entry.get('review_status') == 'open':
        db.set_review(entry_id, '', '', '')   # zurück im Budget: keine Freigabe mehr nötig
    if gate:
        updated['budget_warning'] = gate['text']
    return jsonify(updated)


@api_bp.delete('/time-entries/<entry_id>')
def delete_time_entry(entry_id):
    entry = db.get_time_entry(entry_id)
    if not entry:
        return jsonify({'error': 'Not found'}), 404
    _task, err = _task_or_404(entry['task_id'])
    if err:
        return err
    if not _own_or_admin(entry):
        return jsonify({'error': 'Nur eigene Einträge dürfen gelöscht werden.'}), 403
    lock = _month_lock_error(entry.get('entry_date'))
    if lock:
        return lock
    db.delete_time_entry(entry_id)
    db.log_activity(entry['task_id'], session.get('username', ''),
                    f"Zeiterfassung gelöscht: {_fmt_hours_de(entry['hours'])} h {entry['activity_type']}")
    return jsonify({'ok': True})


# ── Überbuchungs-Freigabe durch den Projekt-Owner ────────────────────────────

def _decidable_reviews():
    """Offene Freigaben, die der angemeldete Benutzer entscheiden darf: Admins alle,
    sonst die der Projekte, deren Owner der verknüpfte Mitarbeiter ist. Planer wie Admins."""
    rows = db.list_open_reviews()
    if auth.can_plan(auth.current_user()):
        return rows
    role = (db.get_user(session.get('user_id', '')) or {}).get('employee_role') or ''
    if not role:
        return []
    cache = {}
    out = []
    for r in rows:
        key = (r.get('task_customer', ''), r.get('task_project', ''))
        if key not in cache:
            cache[key] = _project_owner_role({'customer': key[0], 'project': key[1]})
        if cache[key] == role:
            out.append(r)
    return out


# ── Budgetklärung (ADR 0002, Issue #22) ──────────────────────────────────────

def _clarify_sources(task, all_cl, tasks_by_id):
    """Umbuchungsquellen: unverteiltes Projektbudget und Hauptaufgaben desselben Projekts mit
    ungenutztem Budget (Budget − Prognose)."""
    if not (task.get('project') or '').strip():
        return {'project_rest': None, 'tasks': []}
    rest = db.project_budget_summary(task.get('customer') or '', task['project'])['remaining']
    cands = []
    for tid, c in all_cl.items():
        o = tasks_by_id.get(tid) or {}
        if tid == task['id'] or (o.get('customer') or '') != (task.get('customer') or '') \
                or (o.get('project') or '') != task['project']:
            continue
        unused = round(c['budget'] - c['forecast'], 2)
        if unused > 0.005:
            cands.append({'id': tid, 'title': o.get('title') or '', 'unused': unused})
    return {'project_rest': rest, 'tasks': sorted(cands, key=lambda x: -x['unused'])}


def _clarification_rows(tasks):
    """Offene Budgetklärungen aus einer (sichtbarkeitsgefilterten) Aufgabenliste."""
    tops = [t for t in tasks if not t.get('parent_task_id') and not t.get('archived')]
    cl = db.project_clarifications(tops)
    by_id = {t['id']: t for t in tops}
    out = []
    for tid, c in cl.items():
        if c['open'] <= 0.005:
            continue
        t = by_id[tid]
        out.append({'id': tid, 'title': t.get('title') or '', 'ticket_id': t.get('ticket_id') or '',
                    'customer': t.get('customer') or '', 'project': t.get('project') or '',
                    'role': t.get('role') or 'inbox', 'status': t.get('status') or '',
                    'adhoc': bool(t.get('adhoc')), **c,
                    'may_decide': _may_release_budget(t),
                    'sources': _clarify_sources(t, cl, by_id)})
    return sorted(out, key=lambda r: (r['customer'], r['project'], -r['open']))


@api_bp.get('/budget-clarifications')
def list_budget_clarifications():
    """Offene Budgetklärungen; mit customer/project nur dieses Projekts."""
    customer = request.args.get('customer')
    if customer is not None:
        tasks = _filter_tasks(db.get_tasks_by_project(customer, request.args.get('project', '')),
                              _visible_roles())
    else:
        tasks = _filter_tasks(db.get_all_tasks(), _visible_roles())
    rows = _clarification_rows(tasks)
    return jsonify({'items': rows, 'open_hours': round(sum(r['open'] for r in rows), 2),
                    'warranty_type': db.warranty_activity_type()})


@api_bp.post('/tasks/<task_id>/budget-clarification')
def resolve_budget_clarification(task_id):
    task, err = _task_or_404(task_id)
    if err:
        return err
    if not _may_release_budget(task):
        return jsonify({'error': 'Budgetklärungen entscheiden Planer, Admins und der Projektleiter.',
                        'code': 'clarify_denied'}), 403
    body = request.get_json(silent=True) or {}
    try:
        transfers = [(str(x.get('source') or ''), float(x.get('hours') or 0))
                     for x in (body.get('transfers') or []) if isinstance(x, dict)]
        addendum = float(body.get('addendum') or 0)
        warranty = float(body.get('warranty') or 0)
    except (TypeError, ValueError):
        return jsonify({'error': 'Stunden müssen Zahlen sein.', 'code': 'bad_hours'}), 400
    if any(not math.isfinite(h) or h < 0 for h in [addendum, warranty, *(h for _s, h in transfers)]):
        return jsonify({'error': 'Stunden müssen positive Zahlen sein.', 'code': 'bad_hours'}), 400
    for s, _h in transfers:
        if s != 'project':
            _src, serr = _task_or_404(s)
            if serr:
                return jsonify({'error': 'Quelle nicht gefunden.', 'code': 'bad_source'}), 400
    try:
        db.resolve_clarification(task_id, transfers, addendum, warranty,
                                 session.get('username', ''), session.get('user_id', ''))
    except db.ClarifyError as e:
        return jsonify({'error': str(e), 'code': e.code}), 400
    return jsonify({'task': db.get_task(task_id), 'clarification': db.clarification(db.get_task(task_id))})


@api_bp.get('/reviews')
def list_reviews():
    out = []
    for r in _decidable_reviews():
        out.append({k: r.get(k, '') for k in (
            'id', 'task_id', 'task_title', 'task_ticket', 'task_customer', 'task_project',
            'task_budget', 'employee_role', 'entry_date', 'start_time', 'end_time', 'hours',
            'activity_type', 'text', 'over_budget_reason', 'review_ai_verdict',
            'review_ai_comment', 'username')})
        out[-1]['who'] = _role_display(r.get('employee_role', '')) or r.get('username', '')
    return jsonify({'reviews': out, 'count': len(out)})


@api_bp.get('/reviews/count')
def count_reviews():
    return jsonify({'count': len(_decidable_reviews())})


@api_bp.post('/time-entries/<entry_id>/review')
def decide_review(entry_id):
    entry = db.get_time_entry(entry_id)
    if not entry or entry.get('review_status') != 'open':
        return jsonify({'error': 'Not found'}), 404
    if entry_id not in {r['id'] for r in _decidable_reviews()}:
        return jsonify({'error': 'Not found'}), 404
    body = request.get_json(silent=True) or {}
    action = str(body.get('action') or '')
    me = session.get('username', '')
    if action == 'ok':
        db.set_review(entry_id, 'approved', by=me)
        db.log_activity(entry['task_id'], me, f"Überbuchung freigegeben: {_fmt_hours_de(entry['hours'])} h")
        _notify_review_result(entry, 'ok', f"{_fmt_hours_de(entry['hours'])} h")
    elif action in ('warranty', 'split'):
        lock = _month_lock_error(entry.get('entry_date'))
        if lock:
            return lock
        warranty = db.warranty_activity_type()
        if not warranty:
            return jsonify({'error': 'Keine Leistungsart für Gewährleistung eingerichtet (Admin → Budget & Zeiten).'}), 400
        if entry['activity_type'] == warranty:
            return jsonify({'error': 'Der Eintrag ist bereits Gewährleistung.'}), 400
        if action == 'warranty':
            data = {k: entry[k] for k in ('employee_role', 'entry_date', 'start_time', 'end_time',
                                          'hours', 'text', 'over_budget_reason')}
            data['activity_type'] = warranty
            db.update_time_entry(entry_id, data)
            db.set_review(entry_id, 'warranty', by=me)
            db.log_activity(entry['task_id'], me,
                            f"Überbuchung auf Gewährleistung gesetzt: {_fmt_hours_de(entry['hours'])} h")
            _notify_review_result(entry, 'warranty', f"{_fmt_hours_de(entry['hours'])} h")
        else:
            try:
                w = _round_quarter(float(str(body.get('warranty_hours')).replace(',', '.')))
            except (TypeError, ValueError, OverflowError):
                return jsonify({'error': 'Ungültige Stundenzahl für Gewährleistung.'}), 400
            total = float(entry['hours'])
            if not (0 < w < total):
                return jsonify({'error': 'Gewährleistungs-Stunden müssen größer 0 und kleiner als die Buchung sein.'}), 400
            start_min = _parse_hhmm(entry['start_time'])
            end_min = _parse_hhmm(entry['end_time'])
            if start_min is None or end_min is None:
                return jsonify({'error': 'Ungültige Uhrzeit im Eintrag.'}), 400
            h1 = round(total - w, 2)
            mid = start_min + int(round(h1 * 60))
            fmt = lambda m: f'{m // 60:02d}:{m % 60:02d}'
            # Abrechenbarer Teil zuerst (Ursprungseintrag), danach Gewährleistung bis zum alten Ende
            db.set_time_entry_split(entry_id, h1, entry['start_time'], fmt(mid))
            db.set_review(entry_id, 'split', by=me)
            db.create_split_entry(entry, w, fmt(mid), fmt(end_min), warranty)
            db.log_activity(entry['task_id'], me,
                            f"Überbuchung aufgeteilt: {_fmt_hours_de(h1)} h {entry['activity_type']} "
                            f"+ {_fmt_hours_de(w)} h Gewährleistung")
            _notify_review_result(entry, 'split', f"{_fmt_hours_de(h1)} h / {_fmt_hours_de(w)} h")
    else:
        return jsonify({'error': 'Ungültige Aktion.'}), 400
    return jsonify({'ok': True, 'count': len(_decidable_reviews())})


# ── Customers ────────────────────────────────────────────────────────────────

@api_bp.get('/customers')
def get_customers():
    customers = _visible_customers()
    used = db.customers_in_use([c['name'] for c in customers])
    for c in customers:
        c['in_use'] = c['name'].lower() in used
    return jsonify(customers)


def _master_system():
    return db.get_settings().get('customer_master_system', 'none')


def _external_ref_error(field, system):
    """Ein führendes externes System ist definiert — dieses Feld ist dessen Domäne,
    ein Mensch kann es über die Stammdaten-UI nicht mehr fälschen."""
    return jsonify({'error': f'„{field}" wird vom führenden System ({system}) verwaltet und kann hier nicht gesetzt werden.',
                    'code': 'external_ref_locked', 'field': field, 'master_system': system}), 400


def _confirm_internal_error(system):
    """Neuanlage ohne Referenz ist weiterhin erlaubt, aber nur mit bewusster Bestätigung —
    sonst entstünden stillschweigend Schatten-Datensätze neben dem führenden System."""
    return jsonify({'error': 'Neuanlage ohne Bezug zum führenden System muss bestätigt werden.',
                    'code': 'confirm_internal_required', 'master_system': system}), 400


def _location_ids_body(body, current, cust=None):
    """`location_ids` (Liste oder Kommatext) im Body prüfen und als Kommatext ablegen. current = bisheriger
    Wert, None bei Neuanlage; cust = Kunde, wenn es um eine Adresse geht. Fehlerantwort oder None.
    Wer selbst begrenzt ist, vergibt nur eigene Standorte und öffnet nichts für alle."""
    own = _cust_allowed()
    if 'location_ids' not in body:
        if current is None and own is not None and cust is None:
            body['location_ids'] = sorted(own)      # Neuanlage: eigene Standorte
        else:
            return None
    raw = body['location_ids']
    ids = {str(x).strip() for x in (raw if isinstance(raw, list) else str(raw or '').split(','))} - {''}
    if ids - {l['id'] for l in db.get_locations()}:
        return jsonify({'error': 'Unbekannter Standort', 'code': 'bad_location'}), 400
    limit = {x for x in ((cust or {}).get('location_ids') or '').split(',') if x}
    if limit and ids - limit:
        return jsonify({'error': 'Die Adresse kann nur Standorte haben, für die der Kunde freigegeben ist.',
                        'code': 'bad_location'}), 400
    before = {x for x in (current or '').split(',') if x}
    body['location_ids'] = ','.join(sorted(ids))
    if own is None or (current is not None and ids == before) or (cust is not None and not ids and not before):
        return None
    if (ids ^ before) - own or not ids or (current is not None and not before):
        return jsonify({'error': 'Du kannst nur deine eigenen Standorte vergeben. Für alle Standorte '
                                 'freigeben oder einschränken kann ein Admin.', 'code': 'location_denied'}), 403
    return None


def _narrow_addresses(cid, value):
    """Kunde wird auf weniger Standorte begrenzt: (Fehlerantwort, {Adress-ID: neuer Wert}). Adressen
    behalten die übrigen Standorte. Bliebe keiner, entscheidet ein Mensch — leer hieße „wie Kunde“."""
    limit = {x for x in (value or '').split(',') if x}
    todo, blocked = {}, []
    for a in db.get_customer_addresses(cid) if limit else ():
        ids = {x for x in (a.get('location_ids') or '').split(',') if x}
        if ids - limit:
            if ids & limit:
                todo[a['id']] = ','.join(sorted(ids & limit))
            else:
                blocked.append(a.get('label') or a.get('city') or a.get('street') or '—')
    if blocked:
        names = ', '.join(blocked)
        return (jsonify({'error': f'Diese Adressen gelten nur für einen Standort, der wegfallen soll: {names}. '
                                  'Bitte zuerst dort den Standort ändern.',
                         'code': 'address_locations', 'names': names}), 409), {}
    return None, todo


def _hidden_domain_error(body):
    """Eine Mail-Domain wandert beim Speichern zum neuen Kunden — nie von einem verborgenen weg."""
    wanted = set(db.parse_domains(body.get('email_domains') or ''))
    allowed = _cust_allowed()
    if allowed is None or not wanted:
        return None
    if any(wanted & set(db.parse_domains(c.get('email_domains') or '')) for c in db.get_customers()
           if not auth.customer_visible(allowed, c)):
        return jsonify({'error': 'Eine der Mail-Domains gehört zu einem Kunden an einem anderen Standort. '
                                 'Bitte einen Admin fragen.', 'code': 'customer_hidden'}), 409
    return None


def _guard_external_ref_create(body, field):
    system = _master_system()
    if system == 'none':
        return None
    if str(body.get(field) or '').strip():
        return _external_ref_error(field, system)
    if not body.get('confirm_internal'):
        return _confirm_internal_error(system)
    return None


def _guard_external_ref_update(body, field, current_value):
    """Vergleicht gegen den AKTUELLEN DB-Wert, nicht gegen „war bei Anlage leer" —
    ein bestehender interner Datensatz darf nie nachträglich eine externe Referenz
    bekommen; unverändertes Mitsenden oder Leeren bleibt dagegen immer erlaubt."""
    system = _master_system()
    if system == 'none' or field not in body:
        return None
    new_val = str(body.get(field) or '').strip()
    if new_val and new_val != str(current_value or '').strip():
        return _external_ref_error(field, system)
    return None


@api_bp.post('/customers')
@master_data_required
def create_customer():
    body = request.get_json(silent=True) or {}
    guard = _guard_external_ref_create(body, 'customer_number')
    if guard:
        return guard
    name = str(body.get('name', '')).strip()
    if 'kind' in body and body['kind'] not in db.CUSTOMER_KINDS:
        return jsonify({'error': 'Art muss external oder internal sein', 'code': 'bad_kind'}), 400
    err = _hidden_customer_error(name) or _hidden_domain_error(body) or _location_ids_body(body, None)
    if err:
        return err
    before = _customer_domain_map()
    fields = {k: body[k] for k in db.writable_customer_fields() if k in body and k != 'name'}
    cust = db.create_customer(name, **fields)
    _log_domain_diff(before, session.get('username', ''))
    return jsonify(cust), 201


@api_bp.put('/customers/<cid>')
@master_data_required
def update_customer(cid):
    body = request.get_json(silent=True) or {}
    cur = _visible_customer(cid)
    if cur is None:
        return jsonify({'error': 'Kunde nicht gefunden'}), 404
    if 'kind' in body and body['kind'] not in db.CUSTOMER_KINDS:
        return jsonify({'error': 'Art muss external oder internal sein', 'code': 'bad_kind'}), 400
    guard = _guard_external_ref_update(body, 'customer_number', cur.get('customer_number'))
    if guard:
        return guard
    err = (_hidden_customer_error(body.get('name')) or _hidden_domain_error(body)
           or _location_ids_body(body, cur.get('location_ids') or ''))
    if err:
        return err
    err, narrow = _narrow_addresses(cid, body['location_ids']) if 'location_ids' in body else (None, {})
    if err:
        return err
    # email_domains nur anfassen, wenn der Client das Feld kennt — sonst würde ein
    # älterer Client (oder ein Teil-Update) die gepflegten Domains stillschweigend leeren.
    before = _customer_domain_map() if body.get('email_domains') is not None else None
    cust = db.update_customer(cid, body)
    if cust is None:
        return jsonify({'error': 'Kunde nicht gefunden'}), 404
    for aid, value in narrow.items():
        db.update_customer_address(aid, {'location_ids': value})
    if before is not None:
        _log_domain_diff(before, session.get('username', ''))
    return jsonify(cust)


@api_bp.get('/customers/<cid>/directory')
def customer_directory(cid):
    """Weitere Adressen + Ansprechpartner eines Kunden — wird beim Aufklappen geladen,
    nicht mit der Kundenliste (die ist im Board-Start enthalten)."""
    cust = _visible_customer(cid)
    if not cust:
        return jsonify({'error': 'Kunde nicht gefunden'}), 404
    addresses = db.get_customer_addresses(cid)
    hidden = {a['id'] for a in addresses if not auth.customer_visible(_cust_allowed(), cust, a)}
    return jsonify({'addresses': [a for a in addresses if a['id'] not in hidden],
                    'contacts': [c for c in db.get_contacts(cid) if c.get('address_id') not in hidden]})


def _visible_address(aid):
    a = db.get_customer_address(aid)
    cust = _visible_customer(a['customer_id']) if a else None
    return a if cust and auth.customer_visible(_cust_allowed(), cust, a) else None


def _visible_contact(contact_id):
    c = db.get_contact(contact_id)
    if not c or not _visible_customer(c['customer_id']):
        return None
    aid = c.get('address_id') or ''
    return c if not aid or not db.get_customer_address(aid) or _visible_address(aid) else None


def _book_write(create, update, owner_id, item_id, body, label):
    """Gemeinsamer Schreibweg für Adressen/Ansprechpartner: doppelte external_id → 409."""
    try:
        row = update(item_id, body) if item_id else create(owner_id, body)
    except sqlite3.IntegrityError:
        return jsonify({'error': f'{label}: Die externe ID ist bereits vergeben'}), 409
    if row is None:
        return jsonify({'error': f'{label} nicht gefunden'}), 404
    return jsonify(row), (200 if item_id else 201)


@api_bp.post('/customers/<cid>/addresses')
@master_data_required
def create_customer_address(cid):
    cust = _visible_customer(cid)
    if not cust:
        return jsonify({'error': 'Kunde nicht gefunden'}), 404
    body = request.get_json(silent=True) or {}
    guard = _guard_external_ref_create(body, 'external_id') or _location_ids_body(body, None, cust)
    if guard:
        return guard
    return _book_write(db.create_customer_address, None, cid, None, body, 'Adresse')


@api_bp.put('/customer-addresses/<aid>')
@master_data_required
def update_customer_address(aid):
    body = request.get_json(silent=True) or {}
    cur = _visible_address(aid)
    if cur is None:
        return jsonify({'error': 'Adresse nicht gefunden'}), 404
    guard = (_guard_external_ref_update(body, 'external_id', cur.get('external_id'))
             or _location_ids_body(body, cur.get('location_ids') or '', db.get_customer(cur['customer_id'])))
    if guard:
        return guard
    return _book_write(None, db.update_customer_address, None, aid, body, 'Adresse')


@api_bp.delete('/customer-addresses/<aid>')
@master_data_required
def delete_customer_address(aid):
    if not _visible_address(aid):
        return jsonify({'error': 'Adresse nicht gefunden'}), 404
    db.delete_customer_address(aid)
    return jsonify({'ok': True})


@api_bp.post('/customers/<cid>/contacts')
@master_data_required
def create_contact(cid):
    if not _visible_customer(cid):
        return jsonify({'error': 'Kunde nicht gefunden'}), 404
    body = request.get_json(silent=True) or {}
    if body.get('address_id') and not _visible_address(body['address_id']):
        body['address_id'] = ''
    if not (str(body.get('last_name', '')).strip() or str(body.get('first_name', '')).strip()
            or str(body.get('email', '')).strip()):
        return jsonify({'error': 'Name oder E-Mail ist erforderlich'}), 400
    guard = _guard_external_ref_create(body, 'external_id')
    if guard:
        return guard
    return _book_write(db.create_contact, None, cid, None, body, 'Ansprechpartner')


@api_bp.put('/contacts/<contact_id>')
@master_data_required
def update_contact(contact_id):
    body = request.get_json(silent=True) or {}
    cur = _visible_contact(contact_id)
    if cur is None:
        return jsonify({'error': 'Ansprechpartner nicht gefunden'}), 404
    if body.get('address_id') and not _visible_address(body['address_id']):
        body['address_id'] = ''
    guard = _guard_external_ref_update(body, 'external_id', cur.get('external_id'))
    if guard:
        return guard
    return _book_write(None, db.update_contact, None, contact_id, body, 'Ansprechpartner')


@api_bp.delete('/contacts/<contact_id>')
@master_data_required
def delete_contact(contact_id):
    if not _visible_contact(contact_id):
        return jsonify({'error': 'Ansprechpartner nicht gefunden'}), 404
    db.delete_contact(contact_id)
    return jsonify({'ok': True})


@api_bp.get('/customers/<cid>/domain-events')
def customer_domain_events(cid):
    """Verlauf der Domain-Zuordnungen eines Kunden (gelernt, vorgemerkt, umgehängt,
    von Hand gepflegt) — Nachvollziehbarkeit fürs Domain-Lernen."""
    if not _visible_customer(cid):
        return jsonify({'error': 'Kunde nicht gefunden'}), 404
    return jsonify(db.get_domain_events(customer_id=cid, limit=50))


@api_bp.delete('/customers/<cid>')
@master_data_required
def delete_customer(cid):
    cust = _visible_customer(cid)
    if not cust:
        return jsonify({'error': 'Kunde nicht gefunden'}), 404
    if any(not auth.customer_visible(_cust_allowed(), cust, a) for a in db.get_customer_addresses(cid)):
        return jsonify({'error': 'Zum Kunden gehören Adressen anderer Standorte, die du nicht siehst. '
                                 'Bitte einen Admin fragen.', 'code': 'hidden_addresses'}), 409
    usage = db.customer_usage(cid)
    if any(usage.values()):
        return jsonify({'error': 'Kunde wird noch verwendet', 'usage': usage}), 409
    before = _customer_domain_map()
    db.delete_customer(cid)
    _log_domain_diff(before, session.get('username', ''))
    return jsonify({'ok': True})


# ── Task types ───────────────────────────────────────────────────────────────

@api_bp.get('/task-types')
def get_task_types():
    return jsonify(db.get_task_types())


@api_bp.post('/task-types')
@master_data_required
def create_task_type():
    body = request.get_json(silent=True) or {}
    return jsonify(db.create_task_type(body.get('name', '').strip()[:20])), 201


@api_bp.put('/task-types/<tid>')
@master_data_required
def update_task_type(tid):
    body = request.get_json(silent=True) or {}
    return jsonify(db.update_task_type(tid, body.get('name', '')[:20]))


@api_bp.delete('/task-types/<tid>')
@master_data_required
def delete_task_type(tid):
    db.delete_task_type(tid)
    return jsonify({'ok': True})


# ── Beteiligte (Pflege im Stammdaten-Modal) ──────────────────────────────────

@api_bp.get('/participants')
def get_participants():
    return jsonify(db.get_participants())


@api_bp.post('/participants')
@master_data_required
def create_participant():
    body = request.get_json(silent=True) or {}
    name = body.get('name', '').strip()[:40]
    if not name:
        return jsonify({'error': 'Name erforderlich'}), 400
    return jsonify(db.create_participant(name)), 201


@api_bp.put('/participants/<pid>')
@master_data_required
def update_participant(pid):
    body = request.get_json(silent=True) or {}
    name = body.get('name', '').strip()[:40]
    if not name:
        return jsonify({'error': 'Name erforderlich'}), 400
    return jsonify(db.update_participant(pid, name))


@api_bp.delete('/participants/<pid>')
@master_data_required
def delete_participant(pid):
    db.delete_participant(pid)
    return jsonify({'ok': True})


# ── Employees / Teams / Standorte (lesend für alle — Pflege im Admin-Bereich) ─

@api_bp.get('/employees')
def get_employees():
    emps = db.get_employees()
    vis = _visible_roles()
    if vis is not None:
        emps = {r: e for r, e in emps.items() if r in vis}
    # Freigegebene Profilfotos — nur hier ergänzt, db.get_employees() bleibt bildfrei
    for role, url in db.public_avatars_by_role().items():
        if role in emps:
            emps[role]['avatar_url'] = url
    return jsonify(emps)


@api_bp.get('/avatars/<user_id>')
def get_avatar(user_id):
    """Profilfoto: eigenes und für Admins immer, sonst nur freigegebene — 404 statt
    403, damit sich nicht ablesen lässt, wer ein (privates) Foto hat."""
    av = db.get_avatar(user_id)
    if not av or not (av['is_public'] or user_id == session.get('user_id')
                      or session.get('is_admin')):
        return jsonify({'error': 'Nicht gefunden'}), 404
    resp = Response(bytes(av['data']), mimetype=av['mime'])
    resp.headers['Cache-Control'] = 'private, max-age=86400'
    resp.headers['X-Content-Type-Options'] = 'nosniff'
    return resp


@api_bp.get('/teams')
def get_teams():
    return jsonify(db.get_teams())


@api_bp.get('/locations')
def get_locations():
    return jsonify(db.get_locations())


# ── Excel-Export ─────────────────────────────────────────────────────────────

def _location_logos(tasks, emps):
    """Distinct Standort-Logos der Mitarbeiter, deren Aufgaben im Export
    vorkommen — für den Kopfbereich der Excel-Blätter (neben dem Firmenlogo)."""
    loc_ids = {emps.get(t.get('role'), {}).get('location_id') for t in tasks} - {None, ''}
    if not loc_ids:
        return []
    return [l['logo'] for l in db.get_locations()
            if l['id'] in loc_ids and l.get('logo')]


@api_bp.get('/export/board')
def export_board():
    """Aufgabenliste als Excel — respektiert die aktuellen Board-Filter (Query-Params)."""
    import export_xlsx
    status   = request.args.get('status', '').strip()
    customer = request.args.get('customer', '').strip()
    team     = request.args.get('team', '').strip()
    q        = request.args.get('q', '').strip().lower()
    only_cr  = request.args.get('change_request', '') == '1'
    emps     = db.get_employees()

    team_roles = {r for r, e in emps.items() if e.get('team_id') == team} if team else None
    tasks, desc = [], []
    for t in _filter_tasks(db.get_all_tasks(), _visible_roles()):
        if status == 'offen' and t.get('status') not in ('Neu', 'In Bearbeitung'):
            continue
        if status and status != 'offen' and t.get('status') != status:
            continue
        if only_cr and not t.get('change_request'):
            continue
        # Teilstring-Match wie der Kundenfilter im Board (Suchfeld statt Dropdown)
        if customer and customer.lower() not in (t.get('customer') or '').lower():
            continue
        if team_roles is not None and t.get('role') not in team_roles:
            continue
        if q and q not in ' '.join(str(t.get(k) or '') for k in
                                   ('title', 'description', 'ticket_id', 'customer', 'project', 'tags')).lower():
            continue
        tasks.append(t)

    if status:   desc.append('offen' if status == 'offen' else status)
    if customer: desc.append(customer)
    if only_cr:  desc.append('nur Nachträge')
    if team_roles is not None:
        desc.append(next((x['name'] for x in db.get_teams() if x['id'] == team), 'Team'))
    if q:        desc.append(f'Suche „{q}"')

    data = export_xlsx.board_xlsx(tasks, emps, ', '.join(desc),
                                  logo=db.get_settings().get('company_logo', ''),
                                  company_name=db.get_settings().get('company_name', ''),
                                  loc_logos=_location_logos(tasks, emps))
    return send_file(
        BytesIO(data),
        as_attachment=True,
        download_name=f'Aufgaben_{date.today():%Y-%m-%d}.xlsx',
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


# ── Monatsauswertung der Zeiten (Issue #23) ──────────────────────────────────

def _time_report_scope():
    """None = alle Projekte (Admin, Planer); Menge (Kunde, Projekt) = eigene Projekte des
    Projektleiters; False = kein Recht."""
    user = auth.current_user()
    if session.get('is_admin') or auth.can_plan(user):
        return None
    own = user.get('employee_role') or ''
    if not own:
        return False
    names = {c['id']: c['name'] for c in db.get_customers()}
    mine = {(names.get(p.get('customer_id'), ''), p['name']) for p in db.get_projects()
            if (p.get('owner_role') or '') == own}
    return mine or False


def _time_report_args():
    since, until = request.args.get('since', '').strip(), request.args.get('until', '').strip()
    for d in (since, until):
        if d:
            try:
                date.fromisoformat(d)
            except ValueError:
                return None, None, (jsonify({'error': 'Datum im Format JJJJ-MM-TT angeben.'}), 400)
    return since, until, None


@api_bp.get('/time-report')
def get_time_report():
    """Ist-Stunden im Zeitraum je Projekt, Auftraggeber, Mitarbeiter, Leistungsart.
    Admins und Planer: alle; Projektleiter: nur ihre Projekte."""
    scope = _time_report_scope()
    if scope is False:
        return jsonify({'error': 'Die Zeitauswertung sehen Planer, Admins und Projektleiter.'}), 403
    since, until, err = _time_report_args()
    if err:
        return err
    report, _entries = db.time_report(since, until, scope)
    return jsonify({**report, 'since': since, 'until': until, 'scoped': scope is not None,
                    'locked_months': db.locked_months()})


@api_bp.get('/export/time-report')
def export_time_report():
    scope = _time_report_scope()
    if scope is False:
        return jsonify({'error': 'Die Zeitauswertung sehen Planer, Admins und Projektleiter.'}), 403
    since, until, err = _time_report_args()
    if err:
        return err
    import export_xlsx
    report, entries = db.time_report(since, until, scope)
    data = export_xlsx.time_report_xlsx(report, entries, since, until, db.get_employees())
    return send_file(BytesIO(data), as_attachment=True,
                     download_name=f"Zeitauswertung_{since or 'alle'}_{until or 'heute'}.xlsx",
                     mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


@api_bp.get('/export/time-entries')
def export_time_entries():
    """Zeiterfassung als eigenständiges Excel (☰ → Zeiterfassungs-Export, nur Admins —
    enthält übergreifende Stunden/Leistungstexte aller Mitarbeiter).
    Filter: since/until (entry_date) + employee (Rollen-Key), alle optional."""
    if not session.get('is_admin'):
        return jsonify({'error': 'Nur Admins dürfen die Zeiterfassung exportieren'}), 403
    import export_xlsx
    since    = request.args.get('since', '').strip()
    until    = request.args.get('until', '').strip()
    employee = request.args.get('employee', '').strip()
    emps     = db.get_employees()
    entries  = db.get_all_time_entries(since=since, until=until, employee_role=employee)
    vis = _visible_roles()
    if vis is not None:
        entries = [e for e in entries if e.get('employee_role') in vis]
    desc = []
    if since or until:
        desc.append(f'{since or "…"} bis {until or "…"}')
    if employee:
        desc.append(emps.get(employee, {}).get('name') or employee)
    data = export_xlsx.time_entries_xlsx(entries, emps, ', '.join(desc),
                                         logo=db.get_settings().get('company_logo', ''),
                                         company_name=db.get_settings().get('company_name', ''))
    return send_file(
        BytesIO(data),
        as_attachment=True,
        download_name=f'Zeiterfassung_{date.today():%Y-%m-%d}.xlsx',
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


@api_bp.get('/export/project-plan')
def export_project_plan():
    import export_xlsx
    customer = request.args.get('customer', '')
    project  = request.args.get('project', '')
    if not customer:
        return jsonify({'error': 'customer erforderlich'}), 400
    pp_tasks = _filter_tasks(db.get_tasks_by_project(customer, project), _visible_roles())
    pp_emps  = db.get_employees()
    pp_proj  = _project_by_names(customer, project)
    pp_health = _project_health_for(
        pp_tasks, db.get_milestones(pp_proj['id']) if pp_proj else [], pp_proj)
    owner    = pp_emps.get((pp_proj or {}).get('owner_role', ''), {}).get('name', '')
    hit      = db.resolve_contacts([(customer, project)]).get((customer.strip().lower(), project.strip().lower()))
    contact  = ''
    if hit and not _hidden_customer(customer):
        c = hit['contact']
        contact = ' '.join(x for x in (c.get('first_name'), c.get('last_name')) if x)
    data = export_xlsx.project_plan_xlsx(
        customer, project,
        pp_tasks,
        _milestones_by_names(customer, project),
        pp_emps,
        logo=db.get_settings().get('company_logo', ''),
        company_name=db.get_settings().get('company_name', ''),
        loc_logos=_location_logos(pp_tasks, pp_emps),
        owner=owner,
        contact=contact,
        health=pp_health,
    )
    safe = lambda s: ''.join(ch if ch.isalnum() or ch in ' -_' else '_' for ch in s).strip().replace(' ', '_')
    filename = f'Projektplan_{safe(customer)}_{safe(project) or "Allgemein"}_{date.today():%Y-%m-%d}.xlsx'
    return send_file(
        BytesIO(data),
        as_attachment=True,
        download_name=filename,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


# ── Projects (Board-Ansicht) ─────────────────────────────────────────────────

@api_bp.get('/projects')
def get_project_names():
    customer = request.args.get('customer', '')
    if _hidden_customer(customer):   # nur, was über sichtbare Aufgaben ohnehin bekannt ist
        return jsonify(sorted({t['project'] for t in _filter_tasks(db.get_all_project_tasks(), _visible_roles())
                               if t.get('project') and (t.get('customer') or '').lower() == customer.strip().lower()}))
    return jsonify(db.get_project_names(customer))


@api_bp.get('/project-tasks')
def get_project_tasks():
    return jsonify(_filter_tasks(db.get_tasks_by_project(
        request.args.get('customer', ''),
        request.args.get('project', ''),
    ), _visible_roles()))


# ── Projects (Stammdaten) ────────────────────────────────────────────────────

@api_bp.get('/project-master')
def get_projects():
    projects = db.get_projects(request.args.get('customer_id') or None)
    if _cust_allowed() is not None:
        hidden = {c['id'] for c in db.get_customers() if not auth.customer_visible(_cust_allowed(), c)}
        projects = [p for p in projects if p['customer_id'] not in hidden]
    may = _project_budget_filter()
    for p in projects:
        if not may(p):
            p['budget_hours'] = None
    return jsonify(projects)


def _project_budget_filter():
    """Prüffunktion: darf der Benutzer das Budget dieses Projekts sehen? Ja für alle ohne
    eingeschränkte Sicht, Planer, Stammdaten-Pflege, Projektleiter und wer im Projekt eine
    sichtbare Aufgabe hat. Namen und Termine der Projekte bleiben für die Auswahl offen."""
    vis = _visible_roles()
    if vis is None or auth.can_plan(auth.current_user()) or _may_edit_master_data():
        return lambda p: True
    own = (auth.current_user() or {}).get('employee_role') or ''
    names = {c['id']: c['name'] for c in db.get_customers()}
    seen = {((t.get('customer') or '').lower(), (t.get('project') or '').lower())
            for t in db.get_all_project_tasks() if (t.get('role') or 'inbox') in vis}
    return lambda p: ((own and p.get('owner_role') == own)
                      or (names.get(p['customer_id'], '').lower(), p['name'].lower()) in seen)


def _valid_owner_role(role):
    """Owner darf '' sein oder eine existierende Mitarbeiter-Rolle (nie inbox);
    Unbekanntes → '' (z.B. gelöschter Mitarbeiter)."""
    role = (role or '').strip()
    if not role or role == 'inbox':
        return ''
    return role if role in db.get_employees() else ''


@api_bp.post('/project-master')
@master_data_required
def create_project():
    body = request.get_json(silent=True) or {}
    name = str(body.get('name', '')).strip()
    customer_id = str(body.get('customer_id', '')).strip()
    if not name:
        return jsonify({'error': 'Projektname ist erforderlich'}), 400
    if not customer_id or not _visible_customer(customer_id):
        return jsonify({'error': 'Ein Projekt braucht einen gültigen Kunden'}), 400
    wish, live = _golive_body(body)
    if wish is False:
        return jsonify({'error': 'Ungültiges Zieltermin-Datum (JJJJ-MM-TT)', 'code': 'bad_date'}), 400
    budget, berr = _project_budget_body(body, None)
    if berr:
        return berr
    template = body.get('template') or None
    if template is not None and template not in config.PROJECT_TEMPLATES:
        return jsonify({'error': 'Unbekannte Projektvorlage', 'code': 'bad_template'}), 400
    out = db.create_project(
        customer_id,
        name,
        int(body.get('sort_order', 0)),
        _valid_owner_role(body.get('owner_role', '')),
        body.get('contact_id', ''),
        wish or '', live or '',
        template=template,
    )
    if budget is not _UNSET:
        out = db.set_project_budget(out['id'], budget, session.get('username', ''),
                                    session.get('user_id', ''))
    return jsonify(out), 201


_UNSET = object()


def _project_budget_body(body, current):
    """Projektbudget aus dem Body: _UNSET = fehlt/unverändert, None = leer, sonst Stunden.
    Ändern dürfen nur Planer/Admins — aus dem Budget werden Aufgaben automatisch
    freigegeben. Ein unverändert mitgeschickter Wert ist immer erlaubt (der Client
    speichert alle Projekte auf einmal). Rückgabe (Wert, Fehlerantwort)."""
    if 'budget_hours' not in body:
        return _UNSET, None
    raw = body['budget_hours']
    if raw is None or str(raw).strip() == '':
        value = None
    else:
        try:
            value = round(float(str(raw).strip().replace(',', '.')), 2)
        except ValueError:
            value = -1
        if not math.isfinite(value) or not 0 <= value <= 100000:
            return _UNSET, (jsonify({'error': 'Projektbudget muss zwischen 0 und 100000 Stunden liegen.'}), 400)
    if value == current:
        return _UNSET, None
    if not auth.can_plan(auth.current_user()):
        return _UNSET, (jsonify({'error': 'Das Projektbudget dürfen nur Planer und Admins ändern.',
                                 'code': 'budget_release_denied'}), 403)
    return value, None


@api_bp.get('/project-master/<pid>/budget')
def project_budget(pid):
    """Budgetübersicht: Projektbudget, verteilt, Neuanforderungen, noch zu verteilen."""
    project = _visible_project(pid)
    if not project:
        return jsonify({'error': 'Projekt nicht gefunden'}), 404
    if not _project_budget_filter()(project):
        return jsonify({'error': 'Keine Berechtigung für das Budget dieses Projekts'}), 403
    cust = db.get_customer(project['customer_id']) or {}
    return jsonify({**db.project_budget_summary(cust.get('name', ''), project['name']),
                    'may_edit': auth.can_plan(auth.current_user()),
                    'last_change': db.last_project_budget_change(pid)})


def _golive_body(body):
    """(go_live_wish, go_live) aus dem Body: None = Schlüssel fehlt (unverändert),
    '' = leeren, ISO-Datum. (False, False) bei einem ungültigen Datum."""
    out = []
    for key in ('go_live_wish', 'go_live'):
        if key not in body:
            out.append(None)
            continue
        v = db.valid_iso_date(body.get(key))
        if v is None:
            return False, False
        out.append(v)
    return tuple(out)


@api_bp.put('/project-master/<pid>')
@master_data_required
def update_project(pid):
    body = request.get_json(silent=True) or {}
    name = str(body.get('name', '')).strip()
    if not name:
        return jsonify({'error': 'Projektname ist erforderlich'}), 400
    wish, live = _golive_body(body)
    if wish is False:
        return jsonify({'error': 'Ungültiges Zieltermin-Datum (JJJJ-MM-TT)', 'code': 'bad_date'}), 400
    current = _visible_project(pid)
    if not current:
        return _project_missing()
    budget, berr = _project_budget_body(body, current.get('budget_hours'))
    if berr:
        return berr
    # Nur bei einer echten Namensänderung prüfen — ältere Doppelnamen bleiben speicherbar
    if current and current.get('name', '').strip().lower() != name.lower() \
            and db.project_name_taken(current.get('customer_id', ''), name, pid):
        return jsonify({'error': 'Beim Kunden gibt es schon ein Projekt mit diesem Namen',
                        'code': 'duplicate_name'}), 409
    try:
        out = db.update_project(
            pid, name, int(body.get('sort_order', 0)),
            _valid_owner_role(body.get('owner_role', '')),
            body['contact_id'] if 'contact_id' in body else None,
            body['done'] if 'done' in body else None,
            session.get('username', ''),
        )
    except db.OpenTasksError as e:
        return _open_tasks_response(e)
    # Termine ohne Ableitung (die läuft über /golive/apply mit Vorschau)
    if wish is not None or live is not None:
        out = db.set_project_golive(pid, wish, live, session.get('username', '')) or out
    if budget is not _UNSET:
        out = db.set_project_budget(pid, budget, session.get('username', ''),
                                    session.get('user_id', '')) or out
    return jsonify(out)


def _open_tasks_response(e):
    vis = _visible_roles()
    rows = [t for t in e.tasks if vis is None or (t.get('role') or 'inbox') in vis]
    return jsonify({'error': 'Das Projekt hat offene Aufgaben — bitte entscheiden, was mit ihnen geschieht',
                    'code': 'open_tasks', 'open_tasks': rows,
                    'hidden': len(e.tasks) - len(rows)}), 409


@api_bp.post('/project-master/<pid>/status')
@master_data_required
def set_project_status(pid):
    """Projektstatus planned|active|paused|closed (Issue #16). Abschließen mit offenen
    Aufgaben verlangt open_tasks='done'|'defer', sonst 409 code=open_tasks mit der Liste."""
    body = request.get_json(silent=True) or {}
    status = str(body.get('status') or '')
    if status not in db.PROJECT_STATUSES:
        return jsonify({'error': 'Unbekannter Projektstatus', 'code': 'bad_status'}), 400
    if not _visible_project(pid):
        return jsonify({'error': 'Projekt nicht gefunden'}), 404
    try:
        out = db.set_project_status(pid, status, body.get('open_tasks'), session.get('username', ''))
    except db.OpenTasksError as e:
        return _open_tasks_response(e)
    return jsonify(out)


@api_bp.post('/project-master/<pid>/golive/preview')
@master_data_required
def golive_preview(pid):
    """Vorschau: welche Meilenstein-/Aufgabentermine ziehen mit, was liegt danach
    hinter dem Go-Live. Schreibt nichts."""
    project = _visible_project(pid)
    if not project:
        return jsonify({'error': 'Projekt nicht gefunden'}), 404
    body = request.get_json(silent=True) or {}
    wish, live = _golive_body(body)
    if wish is False:
        return jsonify({'error': 'Ungültiges Zieltermin-Datum (JJJJ-MM-TT)', 'code': 'bad_date'}), 400
    new_project = {**project,
                   'go_live_wish': project.get('go_live_wish', '') if wish is None else wish,
                   'go_live':      project.get('go_live', '')      if live is None else live}
    # milestone_ids fehlt = Vorbelegung (nur abgeleitete ziehen mit); sonst die Auswahl
    # des Dialogs — die Aufgabenliste folgt dann den tatsächlich gewählten Meilensteinen.
    sel = body.get('milestone_ids')
    ms_selected = {str(x) for x in sel if x} if isinstance(sel, list) else None
    plan = db.golive_plan(pid, db.golive_ref(new_project), ms_selected=ms_selected,
                          shift_manual=bool(body.get('shift_manual', True)))
    if ms_selected is not None:
        for r in plan['milestones']:
            r['suggest'] = r['id'] in ms_selected
    vis = _visible_roles()
    hidden = 0
    if vis is not None:
        keep = [r for r in plan['tasks'] if (r['role'] or 'inbox') in vis]
        hidden = len(plan['tasks']) - len(keep)
        plan['tasks'] = keep
    # Gesundheit NACH der Übernahme der Vorbelegung — zeigt, was danach hinter dem Go-Live liegt
    cust = db.get_customer(project['customer_id']) or {}
    tasks = _filter_tasks(db.get_tasks_by_project(cust.get('name', ''), project['name']), vis)
    new_due = {r['id']: r['new'] for r in plan['tasks'] if r['suggest']}
    tasks = [{**t, 'due_date': new_due.get(t['id'], t.get('due_date') or '')} for t in tasks]
    ms_new = {r['id']: r['new'] for r in plan['milestones'] if r['suggest']}
    milestones = [{**m, 'due_date': ms_new.get(m['id'], m.get('due_date') or '')}
                  for m in db.get_milestones(pid)]
    health = _project_health_for(tasks, milestones, new_project)
    late = [{'id': t['id'], 'ticket_id': t.get('ticket_id', ''), 'title': t.get('title', ''),
             'forecast': health['tasks'][t['id']]['forecast']}
            for t in tasks if health['tasks'].get(t['id'], {}).get('risk') == 'late']
    return jsonify({**plan, 'hidden_tasks': hidden, 'late': late,
                    'summary': health['summary'], 'baseline': health['baseline'],
                    'ref': db.golive_ref(new_project),
                    'go_live_wish': new_project['go_live_wish'], 'go_live': new_project['go_live'],
                    'has_contact': bool(_golive_contact(cust.get('name', ''), project['name']))})


def _golive_contact(customer, project_name):
    """Ansprechpartner für den Kunden-Mail-Entwurf (Projekt → Hauptansprechpartner)."""
    hit = db.resolve_contacts([(customer, project_name)]).get(
        (customer.strip().lower(), project_name.strip().lower()))
    c = (hit or {}).get('contact') or {}
    return c if c.get('email') else None


def _notify_golive_moved(project, customer, old, new, username):
    """Glocke: Owner + alle Benutzer, deren Rolle offene Aufgaben im Projekt hat —
    außer dem Akteur. Eine Meldung je Benutzer und Projekt (add_notice fasst zusammen)."""
    roles = {project.get('owner_role') or ''}
    for t in db.get_tasks_by_project(customer, project['name']):
        if t.get('status') not in ('Erledigt', 'Zurückgestellt') and not t.get('archived'):
            roles.add(t.get('role') or '')
    detail = json.dumps({'project_id': project['id'], 'customer': customer,
                         'project': project['name'], 'old': old, 'new': new, 'by': username},
                        ensure_ascii=False)
    users = set()
    for r in roles - {'', 'inbox'}:
        users.update(db.users_by_employee_role(r, exclude_username=username))
    for uid in users:
        db.add_notice(uid, 'golive', 1, detail, task_id=project['id'])
    return len(users)


@api_bp.post('/project-master/<pid>/golive/apply')
@master_data_required
def golive_apply(pid):
    """Go-Live speichern und die ausgewählten Termine mitziehen. Jede Frist per
    bedingtem UPDATE: was sich seit der Vorschau geändert hat, kommt als Konflikt
    zurück statt überschrieben zu werden."""
    project = _visible_project(pid)
    if not project:
        return jsonify({'error': 'Projekt nicht gefunden'}), 404
    body = request.get_json(silent=True) or {}
    wish, live = _golive_body(body)
    if wish is False:
        return jsonify({'error': 'Ungültiges Zieltermin-Datum (JJJJ-MM-TT)', 'code': 'bad_date'}), 400
    ms_ids = {str(x) for x in (body.get('milestone_ids') or []) if x}
    task_ids = [str(x) for x in (body.get('task_ids') or []) if x]
    new_project = {**project,
                   'go_live_wish': project.get('go_live_wish', '') if wish is None else wish,
                   'go_live':      project.get('go_live', '')      if live is None else live}
    # Plan VOR dem Speichern der Termine: „abgeleitet" misst sich am alten Bezugstermin.
    plan = db.golive_plan(pid, db.golive_ref(new_project), ms_selected=ms_ids,
                          shift_manual=bool(body.get('shift_manual', True)))
    db.set_project_golive(pid, wish, live, session.get('username', ''))

    username = session.get('username', '')
    conflicts, ms_done, t_done, roles, written = [], 0, 0, set(), []
    for r in plan['milestones']:
        if r['id'] not in ms_ids:
            continue
        if db.claim_milestone_due(r['id'], r['old'], r['new']):
            ms_done += 1
        else:
            conflicts.append({'id': r['id'], 'kind': 'milestone', 'name': r['name']})
    vis = _visible_roles()
    rows = {r['id']: r for r in plan['tasks']}
    for tid in task_ids:
        r = rows.get(tid)
        if not r or (vis is not None and (r['role'] or 'inbox') not in vis):
            conflicts.append({'id': tid, 'kind': 'task'})
            continue
        if db.claim_task_due(tid, r['old'], r['new']):
            t_done += 1
            written.append((tid, r['old']))
            roles.add(r['role'] or '')
            how = 'mit dem Go-Live verschoben' if r.get('kind') == 'shifted' else 'aus Go-Live abgeleitet'
            db.log_activity(tid, username, f'{_LOGGED_FIELDS["due_date"]} → {r["new"]} ({how})')
        else:
            conflicts.append({'id': tid, 'kind': 'task', 'ticket_id': r['ticket_id'],
                              'title': r['title']})

    # Verkettung: erst wenn alle Termine stehen, Nachfolger hinter ihre Vorgänger rücken
    for tid, was in written:
        for m in db.resequence(tid, was, username):
            roles.add(m['role'] or '')

    # Tagesplanung der betroffenen Mitarbeiter neu berechnen (Prio, dann Frist) — sonst
    # rechnet die Prognose mit der alten, nur angehängten Verteilung.
    rescheduled = []
    if body.get('reschedule', True):
        for role in sorted(roles - {'', 'inbox'}):
            db.reschedule_role(role)
            rescheduled.append(role)

    # Basisplan: beim ersten verbindlichen Go-Live automatisch einfrieren
    saved = db.get_project(pid)
    baseline_set = False
    if saved.get('go_live') and not saved.get('baseline_go_live'):
        saved = db.set_project_baseline(pid)
        baseline_set = True

    # Meldung + optionaler Kunden-Mail-Entwurf, wenn sich der geplante Go-Live ändert
    cust_name = (db.get_customer(project['customer_id']) or {}).get('name', '')
    old_live, new_live = project.get('go_live') or '', saved.get('go_live') or ''
    notified, mail = 0, None
    if new_live != old_live and new_live:
        notified = _notify_golive_moved(saved, cust_name, old_live, new_live, username)
        if body.get('mail_customer'):
            contact = _golive_contact(cust_name, project['name'])
            if contact:
                mail = bridges.golive_moved_mail(cust_name, project['name'], old_live, new_live,
                                                 contact)
    return jsonify({'project': saved, 'milestones_updated': ms_done,
                    'tasks_updated': t_done, 'conflicts': conflicts,
                    'rescheduled_roles': rescheduled, 'baseline_set': baseline_set,
                    'notified': notified, 'mail': mail})


@api_bp.post('/project-master/<pid>/baseline')
@master_data_required
def golive_rebaseline(pid):
    """Basisplan neu setzen (z. B. nach einem vereinbarten Change Request)."""
    if not _visible_project(pid):
        return jsonify({'error': 'Projekt nicht gefunden'}), 404
    return jsonify(db.set_project_baseline(pid))


@api_bp.delete('/project-master/<pid>')
@master_data_required
def delete_project(pid):
    if not _visible_project(pid):
        return _project_missing()
    db.delete_project(pid)
    return jsonify({'ok': True})


# ── Milestones ───────────────────────────────────────────────────────────────

@api_bp.get('/milestones')
def get_milestones():
    pid = request.args.get('project_id')
    if pid:
        return jsonify(db.get_milestones(pid) if _visible_project(pid) else [])
    return jsonify(_milestones_by_names(
        request.args.get('customer', ''),
        request.args.get('project', ''),
    ))


def _bad_milestone_date(body):
    """Fälligkeit prüfen und im Body auf JJJJ-MM-TT bringen. Fehlerantwort oder None."""
    if 'due_date' in body:
        day = db.iso_day(body['due_date'])
        if day is None:
            return jsonify({'error': 'Ungültiges Datum (JJJJ-MM-TT)', 'code': 'bad_date'}), 400
        body['due_date'] = day
    return None


@api_bp.post('/milestones')
@master_data_required
def create_milestone():
    body = request.get_json(silent=True) or {}
    err = _bad_milestone_date(body)
    if err:
        return err
    if not _visible_project(str(body.get('project_id') or '')):
        return _project_missing()
    return jsonify(db.create_milestone(
        body.get('project_id', ''),
        body.get('name', ''),
        body.get('due_date', ''),
        int(body.get('sort_order', 0)),
        body.get('description', ''),
        body.get('ai_keywords', ''),
        body.get('golive_offset_weeks'),
    )), 201


def _milestone_missing(mid):
    m = next((x for x in db.get_all_milestones() if x['id'] == mid), None)
    if not m or not _visible_project(m['project_id']):
        return jsonify({'error': 'Meilenstein nicht gefunden'}), 404
    return None


@api_bp.put('/milestones/<mid>')
@master_data_required
def update_milestone(mid):
    body = request.get_json(silent=True) or {}
    err = _milestone_missing(mid)
    if err:
        return err
    return _bad_milestone_date(body) or jsonify(db.update_milestone(mid, body))


@api_bp.delete('/milestones/<mid>')
@master_data_required
def delete_milestone(mid):
    err = _milestone_missing(mid)
    if err:
        return err
    db.delete_milestone(mid)
    return jsonify({'ok': True})


# ── Go-Live: Risiko + Fortschritt je Projekt ─────────────────────────────────
#
# EINE Rechnung für alle Anzeigen (Projektplan, Stammdaten-Liste, Soll/Ist, Excel) —
# sonst nennen sie verschiedene Zahlen. Die Risikoregel _task_risk hat einen Zwilling in
# static/project.js (_pvRisk) für die Live-Bewertung beim Ziehen: paarweise identisch halten.

_RISK_ORDER = ('late', 'ms', 'wish', 'unplanned', 'ok')
_BUFFER_WARN_DAYS = 5     # weniger Arbeitstage Puffer bis zum Go-Live ⇒ gelb


def _task_risk(task, due, planned_end, ms_due, hard, wish, today, gap, dep_end=''):
    """(risk, reason, forecast) einer offenen Aufgabe. hard = verbindlicher Bezugstermin
    (Go-Live, sonst Wunschtermin); wish zählt nur zusätzlich, wenn beide gesetzt sind.
    dep_end = frühestes Ende laut offenen Vorgängern (Verkettung, s. _project_health).
    ZWILLING: static/project.js _pvRisk."""
    forecast = max([d for d in (planned_end, due, dep_end) if d], default='')
    if hard and forecast and forecast > hard:
        return 'late', 'after_golive', forecast
    if due and due < today:
        return 'ms', 'overdue', forecast
    if dep_end and due and dep_end > due:
        return 'ms', 'pred_late', forecast
    if ms_due and forecast and forecast > ms_due:
        return 'ms', 'after_milestone', forecast
    if wish and wish != hard and forecast and forecast > wish:
        return 'wish', 'after_wish', forecast
    if (task.get('role') or 'inbox') == 'inbox':
        return 'unplanned', 'unassigned', forecast
    if not forecast:
        return 'unplanned', 'no_date', forecast
    if not float(task.get('estimated_hours') or 0):
        return 'unplanned', 'no_estimate', forecast
    if gap:
        return 'unplanned', 'unscheduled', forecast
    return 'ok', '', forecast


def _workday_after(iso):
    """Erster Arbeitstag (Mo–Fr) nach dem Datum — Ende einer Folgeaufgabe, die am Tag ihres
    Vorgängers keinen Platz mehr hat.
    ZWILLING: keiner nötig, der Client bekommt dep_end fertig vom Server."""
    d = date.fromisoformat(iso) + timedelta(days=1)
    while d.isoweekday() > 5:
        d += timedelta(days=1)
    return d.isoformat()


def _workdays_between(a_iso, b_iso, holidays=None):
    """Arbeitstage (Mo–Fr ohne globale Feiertage) von a (exklusiv) bis b (inklusiv);
    negativ, wenn b vor a liegt. Dieselbe Feiertagsregel wie db.snap_workday, mit dem
    die Meilensteintermine gerückt werden (Issue #14). `holidays=None` liest sie selbst."""
    if holidays is None:
        holidays = db.global_holiday_dates()
    a, b = date.fromisoformat(a_iso), date.fromisoformat(b_iso)
    sign = 1
    if b < a:
        a, b, sign = b, a, -1
    n, d = 0, a
    while d < b:
        d += timedelta(days=1)
        if d.isoweekday() <= 5 and d.isoformat() not in holidays:
            n += 1
    return sign * n


def _planned_share(task, alloc, today):
    """Anteil der Aufgabe, der laut Plan bis heute fertig sein sollte (0…1)."""
    past, total = alloc.get(task['id'], (0.0, 0.0))
    if task.get('status') != 'Erledigt' and total > 0:
        return min(1.0, past / total)
    due = (task.get('due_date') or '').strip()
    if not due:
        return 0.0
    if due <= today:
        return 1.0
    start = (task.get('created_at') or '')[:10] or today
    try:
        span = (date.fromisoformat(due) - date.fromisoformat(start)).days
        done = (date.fromisoformat(today) - date.fromisoformat(start)).days
    except ValueError:
        return 0.0
    return max(0.0, min(1.0, done / span)) if span > 0 else 0.0


def _project_progress(tasks, alloc, booked, today):
    """Fortschritt (Issue #21): Ist ÷ Prognose über alle Aufgaben, Prognose = Ist + Restaufwand
    (db.task_figures). Soll = Anteil der Prognose, der laut Tagesplanung/Fristen heute fertig
    sein sollte. Erledigte ohne gebuchte Zeit zählen mit ihrem Aufwand als fertig. Ohne jede
    Stunde zählt jede Aufgabe gleich (basis='count'). Zurückgestellte zählen nicht mit."""
    rel = [t for t in tasks if t.get('status') != 'Zurückgestellt']
    figs = {t['id']: db.task_figures(t, booked.get(t['id'], float(t.get('booked_hours') or 0)))
            for t in rel}
    est = {t['id']: float(t.get('estimated_hours') or 0) for t in rel}

    def _weights(t):
        f = figs[t['id']]
        if t.get('status') == 'Erledigt' and f['forecast'] <= 0:
            return est[t['id']], est[t['id']]
        return f['actual'], f['forecast']

    total_fc = sum(_weights(t)[1] for t in rel)
    basis = 'hours' if total_fc > 0 else 'count'
    total = ist = soll = 0.0
    for t in rel:
        if basis == 'hours':
            w_ist, w = _weights(t)
            if w <= 0:
                continue
        else:
            w = 1.0
            w_ist = 1.0 if t.get('status') == 'Erledigt' else 0.0
        total += w
        ist += w_ist
        soll += w * _planned_share(t, alloc, today)
    ist_pct = db.pct_half_up(ist, total)
    soll_pct = db.pct_half_up(soll, total)
    return {'ist_pct': ist_pct, 'soll_pct': soll_pct, 'delta_pp': ist_pct - soll_pct,
            'total_h': round(sum(est.values()), 2), 'done_h': round(ist, 2) if basis == 'hours' else None,
            'effort_h': round(sum(est.values()), 2),
            'actual_h': round(sum(f['actual'] for f in figs.values()), 2),
            'remaining_h': round(sum(f['remaining'] for f in figs.values()), 2),
            'forecast_h': round(sum(f['forecast'] for f in figs.values()), 2),
            'tasks': len(rel), 'done': sum(1 for t in rel if t.get('status') == 'Erledigt'),
            'unestimated': sum(1 for v in est.values() if v <= 0), 'basis': basis}


def _project_health(tasks, milestones, project, today, ends, alloc, gaps, booked, deps=None, caps=None,
                    holidays=None):
    """Reine Rechnung auf vorgeladenen Daten (session-frei). tasks = Top-Level-Aufgaben.
    deps = Verkettungskanten [(predecessor_id, successor_id)] (db.dependency_edges())."""
    p = project or {}
    go_live = (p.get('go_live') or '').strip()
    wish = (p.get('go_live_wish') or '').strip()
    hol = db.global_holiday_dates() if holidays is None else holidays
    hard = go_live or wish
    ms_due = {m['id']: (m.get('due_date') or '').strip() for m in milestones}
    per_task, counts, forecast_end = {}, dict.fromkeys(_RISK_ORDER, 0), ''
    used = {}     # Anteil des Arbeitstags, der am Prognosetag der Aufgabe verbraucht ist
    open_tasks = {t['id']: t for t in tasks if t.get('status') not in ('Erledigt', 'Zurückgestellt')}
    # Verkettung: Vorgänger je Nachfolger (nur offene Aufgaben dieses Projekts).
    preds = {}
    for pid_, sid_ in (deps or ()):
        if pid_ in open_tasks and sid_ in open_tasks:
            preds.setdefault(sid_, []).append(pid_)
    wish_eff = wish if go_live else ''
    followers = {}
    for sid_, plist in preds.items():
        for pid_ in plist:
            followers.setdefault(pid_, []).append(sid_)

    def _eval(tid, stack=()):
        """Risiko je Aufgabe, Vorgänger zuerst (Memo in per_task; stack = Zyklenwächter)."""
        if tid in per_task:
            return per_task[tid]
        t = open_tasks[tid]
        cap = (caps or {}).get(t.get('role') or 'inbox') or 8.0
        need = float(t.get('estimated_hours') or 0) / cap       # Aufwand in Arbeitstagen
        dep_end, dep_used = '', 0.0
        for pid_ in preds.get(tid, ()):
            if pid_ in stack:
                continue
            fc_p = _eval(pid_, stack + (tid,))['forecast']
            if fc_p:
                # Derselbe Tag geht, solange die Kette in den Arbeitstag passt (Näherung zu
                # db._DepCtx: hier zählt die Prognose, nicht die gespeicherte Frist)
                share = used.get(pid_, 0.0)
                nxt = (fc_p, share) if share + need <= 1.0001 else (_workday_after(fc_p), 0.0)
                dep_end, dep_used = max((dep_end, dep_used), nxt)
        due = (t.get('due_date') or '').strip()
        pe = ends.get(tid, '')
        # Eine Serie läuft über ihren Meilenstein hinaus, das ist kein Verzug
        risk, reason, fc = _task_risk(t, due, pe, '' if t.get('recurring') else ms_due.get(t.get('milestone_id') or ''),
                                      hard, wish_eff, today, tid in gaps, dep_end)
        used[tid] = min(1.0, dep_used + need) if fc and fc == dep_end else ((need % 1 or 1.0) if need else 0.0)
        per_task[tid] = {'risk': risk, 'reason': reason, 'planned_end': pe,
                         'forecast': fc, 'gap': tid in gaps, 'dep_end': dep_end,
                         'after': list(preds.get(tid, ())), 'before': followers.get(tid, [])}
        return per_task[tid]

    for t in tasks:
        if t['id'] not in open_tasks:
            continue
        r = _eval(t['id'])
        counts[r['risk']] += 1
        if r['forecast'] and r['forecast'] > forecast_end:
            forecast_end = r['forecast']
    ms_out = {}
    for m in milestones:
        d = ms_due[m['id']]
        risks = [per_task[t['id']]['risk'] for t in tasks
                 if t['id'] in per_task and t.get('milestone_id') == m['id']]
        if (hard and d and d > hard) or 'late' in risks:
            r = 'late'
        elif 'ms' in risks or (d and d < today and risks):
            r = 'ms'
        else:
            r = 'ok'
        b = (m.get('baseline_due') or '').strip()
        ms_out[m['id']] = {'risk': r, 'due_date': d, 'baseline_due': b,
                           'slip_days': _workdays_between(b, d, hol) if b and d else None}
    buffer_days = None
    if hard:
        buffer_days = _workdays_between(forecast_end or today, hard, hol)
    # Signale, die auch ohne Zieltermin tragen (Issue #17)
    ms_overdue = any(m['due_date'] and m['due_date'] < today and m['risk'] != 'ok' for m in ms_out.values())
    budget_h = p.get('budget_hours')
    over_budget = budget_h not in (None, '') and \
        sum(db.task_budget_parts(t)['distributed'] for t in tasks) > float(budget_h) + 1e-6
    over_effort = any(float(booked.get(tid) or 0) > float(t.get('estimated_hours') or 0) > 0
                      for tid, t in open_tasks.items())
    if hard:
        if counts['late'] or (buffer_days is not None and buffer_days < 0):
            status = 'red'
        elif counts['ms'] or counts['wish'] or counts['unplanned'] or buffer_days < _BUFFER_WARN_DAYS:
            status = 'yellow'
        else:
            status = 'green'
    else:
        # Ohne Zieltermin: überfällige Meilensteine und Aufgaben; fehlende Planung allein
        # färbt nicht (sonst wäre fast jedes terminlose Projekt gelb)
        if ms_overdue:
            status = 'red'
        elif counts['ms']:
            status = 'yellow'
        elif open_tasks or milestones:
            status = 'green'
        else:
            status = 'none'
    # Budgetlage verschärft nur: mehr verteilt als Projektbudget ⇒ rot, Ist über Aufwand ⇒ gelb
    if over_budget:
        status = 'red'
    elif over_effort and status in ('green', 'none'):
        status = 'yellow'
    bgl = (p.get('baseline_go_live') or '').strip()
    baseline = {'go_live': bgl, 'set_at': p.get('baseline_set_at') or '',
                'slip_days': _workdays_between(bgl, go_live, hol) if bgl and go_live else None}
    return {
        'go_live': go_live, 'go_live_wish': wish, 'ref': hard, 'today': today,
        'baseline': baseline,
        'tasks': per_task, 'milestones': ms_out,
        'summary': {'status': status, 'counts': counts, 'forecast_end': forecast_end,
                    'signals': {'milestone_overdue': ms_overdue, 'over_budget': over_budget,
                                'over_effort': over_effort},
                    'buffer_days': buffer_days,
                    'days_to_golive': (date.fromisoformat(hard) - date.fromisoformat(today)).days
                                      if hard else None},
        'progress': _project_progress(tasks, alloc, booked, today),
    }


def _project_health_for(tasks, milestones, project):
    """Lädt Planungsdaten für genau diese Aufgaben (Batch) und rechnet."""
    today = date.today().isoformat()
    ids = [t['id'] for t in tasks]
    open_ids = [t['id'] for t in tasks if t.get('status') not in ('Erledigt', 'Zurückgestellt')]
    return _project_health(tasks, milestones, project, today,
                           db.planned_ends(open_ids), db.allocation_progress(ids, today),
                           set(db.get_schedule_gaps(task_ids=open_ids)) if open_ids else set(),
                           db.booked_hours_map(ids), deps=db.dependency_edges(), caps=db.daily_rates())


def _health_by_names(customer, project_name):
    """Gesundheit eines Projekts aus Kunde+Projektname, über _visible_roles() gefiltert."""
    tasks = _filter_tasks(db.get_tasks_by_project(customer, project_name), _visible_roles())
    project = _project_by_names(customer, project_name) if project_name else None
    milestones = db.get_milestones(project['id']) if project else []
    return _project_health_for(tasks, milestones, project)


@api_bp.get('/project-health')
def project_health():
    customer = request.args.get('customer', '')
    if not customer:
        return jsonify({'error': 'customer erforderlich'}), 400
    project = request.args.get('project', '')
    out = _health_by_names(customer, project)
    p = _project_by_names(customer, project) if project else None
    out['project_id'] = (p or {}).get('id', '')
    return jsonify(out)


def _project_quiet(p):
    """Abgeschlossene und pausierte Projekte haben keine Ampel und keine Go-Live-Warnung."""
    return bool(p.get('done')) or (p.get('status') or '') in ('paused', 'closed')


def _all_project_health(vis):
    """Gesundheit ALLER Stammdaten-Projekte — {project_id: (project, health)}. Feste Zahl
    von Abfragen, unabhängig von der Projektanzahl. Session-frei (vis wird übergeben),
    daher auch vom Hintergrund-Wächter nutzbar."""
    today = date.today().isoformat()
    cust_name = {c['id']: c['name'] for c in db.get_customers()}
    projects = db.get_projects(None)
    all_tasks = _filter_tasks(db.get_all_project_tasks(), vis)
    by_key = {}
    for t in all_tasks:
        by_key.setdefault(((t.get('customer') or ''), t.get('project') or ''), []).append(t)
    ids = [t['id'] for t in all_tasks]
    open_ids = [t['id'] for t in all_tasks if t.get('status') not in ('Erledigt', 'Zurückgestellt')]
    ends = db.planned_ends(open_ids)
    alloc = db.allocation_progress(ids, today)
    gaps = set(db.get_schedule_gaps(task_ids=open_ids)) if open_ids else set()
    booked = {t['id']: float(t.get('booked_hours') or 0) for t in all_tasks}
    deps, caps = db.dependency_edges(), db.daily_rates()
    hol = db.global_holiday_dates()   # einmal für alle Projekte (keine Abfrage je Projekt)
    ms_by_proj = {}
    for m in db.get_all_milestones():
        ms_by_proj.setdefault(m['project_id'], []).append(m)
    out = {}
    for p in projects:
        tasks = by_key.get((cust_name.get(p['customer_id'], ''), p['name']), [])
        h = _project_health(tasks, ms_by_proj.get(p['id'], []), p, today, ends, alloc, gaps, booked,
                            deps=deps, caps=caps, holidays=hol)
        out[p['id']] = ({**p, 'customer': cust_name.get(p['customer_id'], '')}, h)
    return out


@api_bp.get('/project-progress')
def project_progress():
    """Fortschritt + Ampel für ALLE Stammdaten-Projekte (linke Liste in Stammdaten →
    Projekte)."""
    hidden = {c['id'] for c in db.get_customers() if not auth.customer_visible(_cust_allowed(), c)}
    return jsonify({pid: {'progress': h['progress'],
                          'status': 'paused' if _p.get('status') == 'paused' else h['summary']['status'],
                          'project_status': _p.get('status') or 'active',
                          'ref': h['ref'], 'days_to_golive': h['summary']['days_to_golive'],
                          'slip_days': h['baseline']['slip_days']}
                    for pid, (_p, h) in _all_project_health(_visible_roles()).items()
                    if _p['customer_id'] not in hidden})


@api_bp.get('/golive-risks')
def golive_risks():
    """Aufgaben, die den Go-Live gefährden (nur Stufe `late`) — für die Pille auf Board-
    Kachel und „Meine Aufgaben". Nur `late`: die einzige Stufe, die auf dem Arbeitsboard
    eine Handlung verlangt (Muster „Farbe nur bei Überbuchung" im Spaltenkopf)."""
    out = {}
    for _pid, (p, h) in _all_project_health(_visible_roles()).items():
        if _project_quiet(p) or not h['ref']:
            continue
        for tid, r in h['tasks'].items():
            if r['risk'] == 'late':
                out[tid] = {'risk': r['risk'], 'reason': r['reason'], 'forecast': r['forecast'],
                            'ref': h['ref'], 'project': p['name'], 'customer': p['customer']}
    return jsonify(out)



# ── Birdview: Management-Gesamtüberblick (unternehmensweit, eigenes Recht) ──
_BIRDVIEW_CLOSED = ('Erledigt', 'Zurückgestellt')


def _birdview_roles(args):
    """Filter Team/Standort/Mitarbeiter → Set der Rollen, deren Aufgaben zählen.
    None = keine Filterung (unternehmensweit). Mehrere Filter wirken als Schnittmenge.
    Bewusst OHNE `inbox` (der Eingang gehört keinem Team/Standort)."""
    team = (args.get('team_id') or '').strip()
    loc = (args.get('location_id') or '').strip()
    role = (args.get('role') or '').strip()
    if not (team or loc or role):
        return None
    emps = db.get_employees()
    roles = set(emps)
    if team:
        roles &= {r for r, e in emps.items() if (e.get('team_id') or '') == team}
    if loc:
        roles &= {r for r, e in emps.items() if (e.get('location_id') or '') == loc}
    if role:
        roles &= {role}
    return roles


def _birdview_data(args):
    """Datenbasis der Birdview (Ansicht UND Excel-Export — ein Rechenweg).
    Unternehmensweit: `_visible_roles` wird bewusst nicht angewendet."""
    vis = _birdview_roles(args)
    health = _all_project_health(vis)
    tasks = _filter_tasks(db.get_all_project_tasks(), vis)
    task_by_id = {t['id']: t for t in tasks}
    cust_name = {c['id']: c['name'] for c in db.get_customers()}
    open_by_key, any_by_key = {}, set()
    for t in tasks:
        k = ((t.get('customer') or ''), t.get('project') or '')
        any_by_key.add(k)
        if t.get('status') not in _BIRDVIEW_CLOSED:
            open_by_key[k] = open_by_key.get(k, 0) + 1
    # Stunden in Budgetklärung je Projekt (Issue #22), eine Rechnung für alle Aufgaben
    cl_by_key = {}
    for tid, c in db.project_clarifications(tasks).items():
        t = task_by_id[tid]
        k = ((t.get('customer') or ''), t.get('project') or '')
        cl_by_key[k] = round(cl_by_key.get(k, 0.0) + c['open'], 2)
    projects, critical = [], []
    kpi = {'open_projects': 0, 'open_tasks': 0, 'critical': 0, 'red_projects': 0,
           'yellow_projects': 0, 'unassigned': 0, 'clarification_hours': 0.0}
    for pid, (p, h) in health.items():
        if _project_quiet(p):
            continue
        k = (p.get('customer') or '', p['name'])
        # Mit Rollenfilter zählt ein Projekt nur, wenn es mindestens eine passende Aufgabe hat
        if vis is not None and k not in any_by_key:
            continue
        n_open = open_by_key.get(k, 0)
        late = [(tid, r) for tid, r in h['tasks'].items() if r['risk'] == 'late']
        status = h['summary']['status']   # Ampel auch ohne Zieltermin (Issue #17)
        kpi['open_projects'] += 1
        kpi['open_tasks'] += n_open
        kpi['clarification_hours'] = round(kpi['clarification_hours'] + cl_by_key.get(k, 0.0), 2)
        kpi['critical'] += len(late)
        kpi['red_projects'] += status == 'red'
        kpi['yellow_projects'] += status == 'yellow'
        projects.append({'id': pid, 'customer': p.get('customer') or '', 'name': p['name'],
                         'status': status, 'progress': h['progress'], 'ref': h['ref'],
                         # Prognose gegen Budget (Issue #21); budget None = kein Projektbudget
                         'budget': p.get('budget_hours'), 'forecast': h['progress'].get('forecast_h'),
                         'clarification': cl_by_key.get(k, 0.0),
                         'days_to_golive': h['summary']['days_to_golive'],
                         'open_tasks': n_open, 'critical': len(late)})
        for tid, r in late:
            tk = task_by_id.get(tid, {})
            critical.append({'id': tid, 'project_id': pid, 'customer': p.get('customer') or '',
                             'project': p['name'], 'title': tk.get('title') or '',
                             'role': tk.get('role') or 'inbox', 'priority': tk.get('priority') or '',
                             'reason': r['reason'], 'forecast': r['forecast'], 'ref': h['ref']})
    unassigned = [t for t in tasks if t.get('status') not in _BIRDVIEW_CLOSED
                  and (t.get('role') or 'inbox') == 'inbox']
    kpi['unassigned'] = len(unassigned)
    order = {'red': 0, 'yellow': 1, 'green': 2, 'none': 3}
    projects.sort(key=lambda x: (order.get(x['status'], 9), x['customer'].lower(), x['name'].lower()))
    critical.sort(key=lambda c: (c['ref'] or '9999', c['customer'].lower(), c['title'].lower()))
    return {'kpis': kpi, 'critical': critical, 'projects': projects,
            'today': date.today().isoformat(), 'filtered': vis is not None,
            'generated_at': datetime.now().strftime('%Y-%m-%dT%H:%M')}


@api_bp.get('/birdview')
@birdview_required
def birdview():
    """Gesamtüberblick für das Managermeeting (Kennzahlen, kritische Aufgaben, Projekte).
    Berechtigung: Recht `may_birdview`. Filter (team_id/location_id/role) = Rollenfilter.
    Einzelaufgaben bleiben über `_task_or_404` gesperrt."""
    return jsonify(_birdview_data(request.args))


@api_bp.get('/export/birdview')
@birdview_required
def export_birdview():
    """Excel-Export der Birdview — dieselben Daten und Filter wie GET /api/birdview."""
    import export_xlsx
    data = _birdview_data(request.args)
    settings = db.get_settings()
    labels = {'team_id': 'Team', 'location_id': 'Standort', 'role': 'Mitarbeiter'}
    active = []
    for key, label in labels.items():
        val = (request.args.get(key) or '').strip()
        if val:
            name = {'team_id': lambda v: next((x['name'] for x in db.get_teams() if x['id'] == v), v),
                    'location_id': lambda v: next((x['name'] for x in db.get_locations() if x['id'] == v), v),
                    'role': lambda v: (db.get_employees().get(v) or {}).get('name') or v}[key](val)
            active.append(f'{label}: {name}')
    blob = export_xlsx.birdview_xlsx(data, filter_desc=' · '.join(active),
                                     logo=settings.get('company_logo', ''),
                                     company_name=settings.get('company_name', ''))
    return send_file(
        BytesIO(blob), as_attachment=True,
        download_name=f"Birdview_{date.today():%Y-%m-%d}.xlsx",
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


@api_bp.get('/birdview/project/<project_id>')
@birdview_required
def birdview_project(project_id):
    """Drill-down: alle Top-Level-Aufgaben eines Projekts mit Risikostufe. Die Aufgaben
    selbst öffnen im Aufgabendialog nur, wenn sie für den Benutzer sichtbar sind (Client
    prüft gegen die geladenen Aufgaben); sonst bleibt es bei dieser Kurzansicht."""
    vis = _birdview_roles(request.args)
    health = _all_project_health(vis)
    if project_id not in health:
        return jsonify({'error': 'Projekt nicht gefunden', 'code': 'not_found'}), 404
    p, h = health[project_id]
    rows = []
    for t in _filter_tasks(db.get_all_project_tasks(), vis):
        if (t.get('customer') or '') != (p.get('customer') or '') or t.get('project') != p['name']:
            continue
        r = h['tasks'].get(t['id'], {})
        rows.append({'id': t['id'], 'title': t.get('title') or '', 'status': t.get('status') or '',
                     'priority': t.get('priority') or '', 'role': t.get('role') or 'inbox',
                     'due_date': t.get('due_date') or '', 'risk': r.get('risk', ''),
                     'reason': r.get('reason', ''), 'forecast': r.get('forecast', '')})
    order = {'late': 0, 'ms': 1, 'wish': 2, 'unplanned': 3, 'ok': 4, '': 5}
    rows.sort(key=lambda x: (order.get(x['risk'], 9), x['due_date'] or '9999'))
    return jsonify({'project': {'id': project_id, 'customer': p.get('customer') or '',
                                'name': p['name'], 'ref': h['ref'],
                                'status': h['summary']['status'] if h['ref'] else 'none'},
                    'tasks': rows})

# ── Go-Live-Wächter: meldet den Sprung auf Rot an den Projekt-Owner ─────────
_GOLIVE_WATCH_S = 900
_golive_watch_started = False


def golive_watch_once():
    """Ein Prüflauf über alle offenen Projekte mit Go-Live: springt die Ampel auf Rot,
    bekommt der Owner eine Meldung (einmal je Übergang; projects.golive_alert merkt sich
    den zuletzt gemeldeten Stand, ein Rücksprung wird still gespeichert). Session-frei."""
    sent = 0
    for pid, (p, h) in _all_project_health(None).items():
        status = h['summary']['status'] if (h['ref'] and not _project_quiet(p)) else ''
        prev = p.get('golive_alert') or ''
        if status == prev:
            continue
        if status == 'red' and p.get('owner_role'):
            c = h['summary']['counts']
            detail = json.dumps({'project_id': pid, 'customer': p['customer'], 'project': p['name'],
                                 'ref': h['ref'], 'late': c.get('late', 0),
                                 'forecast': h['summary'].get('forecast_end', '')},
                                ensure_ascii=False)
            for uid in db.users_by_employee_role(p['owner_role']):
                db.add_notice(uid, 'golive_risk', c.get('late', 0), detail, task_id=pid)
                sent += 1
        db.set_project_golive_alert(pid, status)
    return sent


def start_golive_watch():
    """Hintergrund-Thread (wie hubspot.start_poller; 1 gunicorn-Worker ⇒ genau einer)."""
    global _golive_watch_started
    if _golive_watch_started:
        return
    _golive_watch_started = True

    def _loop():
        time.sleep(60)          # App erst hochfahren lassen
        while True:
            try:
                golive_watch_once()
            except Exception as e:   # pragma: no cover
                print(f'golive watch: {type(e).__name__}: {e}')
            time.sleep(_GOLIVE_WATCH_S)
    threading.Thread(target=_loop, daemon=True, name='golive-watch').start()


# ── Automatische Archivierung erledigter Projektaufgaben ─────────────────────

_PROJECT_ARCHIVE_WEEKS = 8
_PROJECT_ARCHIVE_S = 6 * 3600
_project_archive_started = False


def project_archive_once(now=None):
    """Archiviert erledigte Aufgaben, deren Projekt seit mindestens 8 Wochen erledigt ist."""
    cutoff = (now or datetime.now()) - timedelta(weeks=_PROJECT_ARCHIVE_WEEKS)
    return db.archive_done_project_tasks(cutoff.isoformat())


def start_project_archive_watch():
    """Hintergrund-Thread (1 gunicorn-Worker ⇒ genau einer), alle 6 Stunden."""
    global _project_archive_started
    if _project_archive_started:
        return
    _project_archive_started = True

    def _loop():
        time.sleep(120)         # App erst hochfahren lassen
        while True:
            try:
                n = project_archive_once()
                if n:
                    print(f'project archive: {n} Aufgaben archiviert')
            except Exception as e:   # pragma: no cover
                print(f'project archive: {type(e).__name__}: {e}')
            time.sleep(_PROJECT_ARCHIVE_S)
    threading.Thread(target=_loop, daemon=True, name='project-archive').start()


# ── Soll/Ist-Vergleich (Budget vs. erfasste Zeit, projektbezogen) ────────────

def _si_agg(rows):
    soll = round(sum(r['soll'] for r in rows), 2)
    ist  = round(sum(r['ist']  for r in rows), 2)
    out = {'soll': soll, 'ist': ist, 'diff': round(ist - soll, 2),
           'pct': round(ist / soll * 100, 1) if soll > 0 else None}
    if rows and 'forecast' in rows[0]:   # Aufgabenzeilen (Issue #21); Unteraufgaben haben keine
        ist_t = round(sum(r.get('ist_total', 0) for r in rows), 2)
        fc = round(sum(r.get('forecast', 0) for r in rows), 2)
        out.update({'ist_total': ist_t, 'remaining': round(sum(r.get('remaining', 0) for r in rows), 2),
                    'forecast': fc, 'progress': db.pct_half_up(ist_t, fc) if fc > 0 else None})
    return out


def _si_range():
    """Von/Bis aus den Query-Parametern (ISO, sonst leer = unbegrenzt)."""
    def _iso(v):
        v = (v or '').strip()
        try:
            date.fromisoformat(v)
            return v
        except ValueError:
            return ''
    return _iso(request.args.get('from')), _iso(request.args.get('to'))


_SESSION_VIS = object()


def _build_soll_ist(customer, project, d_from='', d_to='', vis=_SESSION_VIS):
    """Aggregiert Soll (estimated_hours) vs. Ist (Σ Zeiteinträge) auf drei Ebenen:
    Gesamtprojekt, je Meilenstein, je Aufgabe. Respektiert die Sichtbarkeit."""
    if vis is _SESSION_VIS:
        vis = _visible_roles()
    tasks      = _filter_tasks(db.get_tasks_by_project(customer, project), vis)
    milestones = _milestones_by_names(customer, project)

    # Ist je Hauptaufgabe = eigene + Unteraufgaben-Zeiten (verschmolzen). Unteraufgaben-Budgets
    # zählen NICHT zum Soll (sie partitionieren das Hauptbudget) — sie erscheinen nur als
    # Aufklappung zur Transparenz Budget vs. Ist.
    ist_by_task = {}
    subtasks_by_task = {}
    first_date = ''
    for t in tasks:
        merged = db.get_time_entries_merged(t['id'])
        dates = [e.get('entry_date') or '' for e in merged if e.get('entry_date')]
        if dates and (not first_date or min(dates) < first_date):
            first_date = min(dates)
        # Zeitraumfilter (Von/Bis inklusive) wirkt auf Ist und Unteraufgaben-Ist
        merged = [e for e in merged
                  if (not d_from or (e.get('entry_date') or '') >= d_from)
                  and (not d_to or (e.get('entry_date') or '') <= d_to)]
        ist_by_task[t['id']] = round(sum(float(e.get('hours') or 0) for e in merged), 2)
        sub_ist = {}
        for e in merged:
            if e.get('subtask_id'):
                sub_ist[e['subtask_id']] = sub_ist.get(e['subtask_id'], 0.0) + float(e.get('hours') or 0)
        # Aufklappung nur mit sichtbaren Unteraufgaben (das Ist oben bleibt die volle Summe)
        subs = _filter_tasks(db.get_subtasks(t['id']), vis)
        if subs:
            subtasks_by_task[t['id']] = [{
                'id': s['id'], 'title': s.get('title', ''), 'role': s.get('role', ''),
                'status': s.get('status', ''),
                'change_request': bool(s.get('change_request')),
                **_si_agg([{'soll': float(s.get('estimated_hours') or 0), 'ist': sub_ist.get(s['id'], 0.0)}]),
            } for s in subs]

    # Restaufwand/Prognose rechnen mit dem GESAMTEN Ist, unabhängig vom Zeitraum (Issue #21)
    booked_all = db.booked_hours_map([t['id'] for t in tasks])

    def _row(t):
        soll = round(float(t.get('estimated_hours') or 0), 2)
        ist  = ist_by_task.get(t['id'], 0.0)
        fig = db.task_figures(t, booked_all.get(t['id'], 0.0))
        row = {'id': t['id'], 'ticket_id': t.get('ticket_id', ''), 'title': t.get('title', ''),
               'status': t.get('status', ''), 'role': t.get('role', ''),
               'change_request': bool(t.get('change_request')),
               'soll': soll, 'ist': ist, 'diff': round(ist - soll, 2),
               'pct': round(ist / soll * 100, 1) if soll > 0 else None,
               'ist_total': fig['actual'], 'remaining': fig['remaining'],
               'remaining_source': fig['remaining_source'], 'forecast': fig['forecast'],
               'progress': fig['progress']}
        if t['id'] in subtasks_by_task:
            row['subtasks'] = subtasks_by_task[t['id']]
        return row

    groups = {m['id']: [] for m in milestones}
    unassigned = []
    for t in tasks:
        mid = t.get('milestone_id')
        (groups[mid] if mid in groups else unassigned).append(t)

    ms_out = []
    for m in milestones:
        rows = [_row(t) for t in groups[m['id']]]
        ms_out.append({'id': m['id'], 'name': m['name'], 'sort_order': m.get('sort_order', 0),
                       'tasks': rows, **_si_agg(rows)})
    un_rows  = [_row(t) for t in unassigned]
    all_rows = [_row(t) for t in tasks]
    # Neuanforderungen: gekennzeichnete Aufgaben; gekennzeichnete Unteraufgaben nur, wenn die
    # Hauptaufgabe es nicht selbst ist (deren Stunden enthalten sie schon)
    cr_rows = [r for r in all_rows if r['change_request']]
    cr_rows += [s for r in all_rows if not r['change_request']
                for s in r.get('subtasks', ()) if s['change_request']]
    proj = _project_by_names(customer, project) if project else None
    health = _project_health_for(tasks, milestones, proj)
    return {'customer': customer, 'project': project,
            'first_date': first_date, 'date_from': d_from, 'date_to': d_to,
            'totals': _si_agg(all_rows),
            'change_requests': {**_si_agg(cr_rows), 'count': len(cr_rows)},
            'milestones': ms_out,
            'unassigned': {'tasks': un_rows, **_si_agg(un_rows)},
            # additiv (v2.166): Fortschritt Ist/Soll + Go-Live-Ampel, dieselbe Rechnung
            # wie Projektplan und Stammdaten-Liste
            'progress': health['progress'],
            # Stunden in Budgetklärung (Issue #22)
            'clarification_hours': round(sum(c['open'] for c in db.project_clarifications(tasks).values()), 2),
            'golive': {'go_live': health['go_live'], 'go_live_wish': health['go_live_wish'],
                       **health['summary']}}


@api_bp.get('/soll-ist')
def soll_ist():
    d_from, d_to = _si_range()
    return jsonify(_build_soll_ist(
        request.args.get('customer', ''),
        request.args.get('project', ''),
        d_from, d_to,
    ))


@api_bp.get('/export/soll-ist')
def export_soll_ist():
    import export_xlsx
    customer = request.args.get('customer', '')
    project  = request.args.get('project', '')
    if not customer:
        return jsonify({'error': 'customer erforderlich'}), 400
    d_from, d_to = _si_range()
    agg = _build_soll_ist(customer, project, d_from, d_to)
    # Alle Zeiteinträge des Projekts (mit Ticket-Kontext) für das zweite Blatt —
    # enthält Leistungstext und ggf. Über-Budget-Begründung.
    entries = []
    vis = _visible_roles()
    tasks = _filter_tasks(db.get_tasks_by_project(customer, project), vis)
    for t in tasks:
        # Verschmolzen: eigene + Unteraufgaben-Zeiten unter dem Eltern-Ticket. Verborgene
        # Unteraufgaben als eine Summenzeile, damit Blatt 2 zum Ist auf Blatt 1 passt.
        merged = [e for e in db.get_time_entries_merged(t['id'])
                  if (not d_from or (e.get('entry_date') or '') >= d_from)
                  and (not d_to or (e.get('entry_date') or '') <= d_to)]
        shown, hidden_hours = _split_hidden_entries(merged, vis)
        if hidden_hours:
            shown = shown + [{'hours': hidden_hours, 'text': 'Unteraufgaben außerhalb der eigenen Sicht (Summe)'}]
        for e in shown:
            e = dict(e)
            e['ticket_id']  = t.get('ticket_id', '')
            e['task_title'] = t.get('title', '')
            entries.append(e)
    entries.sort(key=lambda e: (e.get('entry_date', ''), e.get('created_at', '')))
    si_emps = db.get_employees()
    data = export_xlsx.soll_ist_xlsx(customer, project, agg, entries, si_emps,
                                     date_from=d_from, date_to=d_to,
                                     logo=db.get_settings().get('company_logo', ''),
                                     company_name=db.get_settings().get('company_name', ''),
                                     loc_logos=_location_logos(tasks, si_emps))
    safe = lambda s: ''.join(ch if ch.isalnum() or ch in ' -_' else '_' for ch in s).strip().replace(' ', '_')
    filename = f'Soll-Ist_{safe(customer)}_{safe(project) or "Allgemein"}_{date.today():%Y-%m-%d}.xlsx'
    return send_file(
        BytesIO(data),
        as_attachment=True,
        download_name=filename,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
