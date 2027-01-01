# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Wiederkehrende Aufgaben (Serien): EINE Aufgabe mit festen Terminen statt einer Karte je Woche.

task_series       die Regel (Rhythmus, Wochentag, Stunden, Ende, Budgetart)
task_occurrences  die Termine. `slot_date` = Tag laut Regel (Identität), `date` = tatsächlicher Tag.
                  state planned | dropped (Feiertag, Abwesenheit, Kalender) | cancelled (von Hand)
                  plan_hours = Anteil am mitlaufenden Budget (0, wenn der Termin nie stattfand)

Session-frei. Eigentümer der Serienfelder einer Aufgabe: `due_date` (nächster Termin),
`remaining_hours` (künftige Termine) und bei mitlaufendem Budget `estimated_hours`.
Details: docs/dev/series.md."""
import calendar
import json
import uuid
from datetime import date, datetime, timedelta

import db

FREQS = ('weekly', 'biweekly', 'monthly')
END_MODES = ('project', 'date', 'count')
ON_ABSENCE = ('skip', 'move')
BUDGET_MODES = ('running', 'quota')
MAX_COUNT = 500
MAX_YEARS = 5
QUOTA_WARN_DAYS = 28
_EPS = 1e-6
_MATCH_DAYS = {'weekly': 3, 'biweekly': 6, 'monthly': 14}   # Kalendertermin ↔ Regeltermin
_DAYS_DE = ('', 'montags', 'dienstags', 'mittwochs', 'donnerstags', 'freitags', 'samstags', 'sonntags')
_FREQ_DE = {'weekly': 'wöchentlich', 'biweekly': 'alle 2 Wochen', 'monthly': 'monatlich'}


class SeriesError(ValueError):
    def __init__(self, code, text):
        super().__init__(text)
        self.code = code


def _d(iso):
    return date.fromisoformat(iso)


def _h(v):
    return f'{round(v, 2):g} h'.replace('.', ',')


# ── Regel ────────────────────────────────────────────────────────────────────

def validate(raw):
    """Regel aus der Anfrage prüfen und normalisieren; SeriesError bei ungültigen Angaben."""
    if not isinstance(raw, dict):
        raise SeriesError('series', 'Ungültige Angaben zur Wiederholung.')

    def pick(key, allowed):
        v = raw.get(key) or allowed[0]
        if v not in allowed:
            raise SeriesError('series', f'Ungültiger Wert für {key}.')
        return v

    def num(key, low, high, text):
        try:
            v = float(raw.get(key))
        except (TypeError, ValueError):
            raise SeriesError(key, text) from None
        if not low <= v <= high:   # NaN fällt hier ebenfalls durch
            raise SeriesError(key, text)
        return v

    def day(key, text):
        try:
            return date.fromisoformat(str(raw.get(key) or '')).isoformat()
        except ValueError:
            raise SeriesError(key, text) from None

    rule = {'freq': pick('freq', FREQS), 'end_mode': pick('end_mode', END_MODES),
            'on_absence': pick('on_absence', ON_ABSENCE), 'budget_mode': pick('budget_mode', BUDGET_MODES),
            'weekday': int(num('weekday', 1, 7, 'Bitte einen Wochentag wählen.')),
            'hours': round(num('hours', 0.25, 24, 'Die Dauer je Termin muss zwischen 0,25 und 24 Stunden liegen.'), 2),
            'start_date': day('start_date', 'Bitte einen gültigen Beginn angeben.'),
            'end_date': '', 'count': 0, 'quota_hours': 0.0}
    if rule['end_mode'] == 'date':
        rule['end_date'] = day('end_date', 'Bitte ein gültiges Enddatum angeben.')
        if rule['end_date'] < rule['start_date']:
            raise SeriesError('end_date', 'Das Enddatum liegt vor dem Beginn.')
    elif rule['end_mode'] == 'count':
        rule['count'] = int(num('count', 1, MAX_COUNT, f'Die Anzahl der Termine muss zwischen 1 und {MAX_COUNT} liegen.'))
    if rule['budget_mode'] == 'quota':
        rule['quota_hours'] = num('quota_hours', 0.25, db.ESTIMATE_MAX_HOURS,
                                  'Bitte das Kontingent in Stunden angeben.')
    return rule


def _nth(year, month, weekday, nth):
    """n-ter Wochentag des Monats; 5 = der letzte."""
    first = date(year, month, 1)
    d = first + timedelta(days=(weekday - first.isoweekday()) % 7 + 7 * (nth - 1))
    return d if d.month == month else d - timedelta(days=7)


def rule_dates(rule, end_iso):
    """Regeltermine ab Beginn bis Ende (einschließlich), unabhängig von Feiertagen."""
    start = _d(rule['start_date'])
    d = start + timedelta(days=(rule['weekday'] - start.isoweekday()) % 7)
    last = min(_d(end_iso), start + timedelta(days=365 * MAX_YEARS)) if end_iso \
        else start + timedelta(days=365 * MAX_YEARS)
    step = 14 if rule['freq'] == 'biweekly' else 7
    nth = min(5, (d.day - 1) // 7 + 1)
    while d <= last:
        yield d.isoformat()
        if rule['freq'] == 'monthly':
            y, m = (d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1)
            d = _nth(y, m, rule['weekday'], nth)
        else:
            d += timedelta(days=step)


def project_end(customer, project):
    return db.golive_ref(db.get_project_by_names(customer, project) or {})


def rule_text(rule):
    ende = {'project': 'bis Projektende', 'date': f"bis {rule['end_date']}",
            'count': f"{rule['count']} Termine"}[rule['end_mode']]
    return (f"{_FREQ_DE[rule['freq']]} {_DAYS_DE[rule['weekday']]}, {_h(rule['hours'])} je Termin, {ende}, "
            + ('Budget läuft mit' if rule['budget_mode'] == 'running' else 'festes Kontingent'))


# ── Termine berechnen ────────────────────────────────────────────────────────

class _Days:
    """Fällt ein Termin an diesem Tag aus? Feiertag oder ganztägige Abwesenheit der Person."""

    def __init__(self, role, first, last):
        self.emp = db.get_employees().get(role) if role not in ('', 'inbox') else None
        bis = (_d(last) + timedelta(days=14)).isoformat()
        self.holidays = db.holiday_dates(self.emp, db.get_holidays(from_=first, to=bis))
        self.absences = db.get_absences(role=role, from_=first, to=bis, limit=5000) if self.emp else []

    def blocked(self, iso):
        if iso in self.holidays:
            return 'holiday'
        return 'absence' if db.absence_factor(_d(iso), self.absences) >= 1 else ''

    def next_free(self, iso, before):
        """Nächster freier Arbeitstag nach `iso`, aber vor dem nächsten Regeltermin."""
        tage = db.work_days(self.emp)
        d = _d(iso) + timedelta(days=1)
        while d.isoformat() < before:
            if d.isoweekday() in tage and not self.blocked(d.isoformat()):
                return d.isoformat()
            d += timedelta(days=1)
        return ''


def _linked_events(task_id, role, today):
    """Verknüpfte Kalendertermine ab heute: ([(Tag, Stunden)], Ende des abgerufenen Zeitraums).
    Ende '' = nur einzelne Termine verknüpft, die Regel gilt überall weiter."""
    import calendars
    stand = max((c['last_ok_at'][:10] for c in db.calendar_connections()
                 if c['role'] == role and c.get('last_ok_at')), default='')
    if not stand:
        return [], ''
    events = []
    for e in db.calendar_events(role):
        if e['task_id'] != task_id:
            continue
        day = e['start'][:10]
        hours = round(calendars.hours_of(e), 2)
        if day >= today and not e['all_day'] and 0 < hours <= 24:
            events.append((day, hours))
    horizon = (_d(stand) + timedelta(days=calendars.FUTURE_DAYS - 1)).isoformat()
    return sorted(events), horizon if db.calendar_series_linked(role, task_id) else ''


def plan(rule, role, end_iso, existing=(), task_id=''):
    """Künftige Termine zur Regel. `existing` = gespeicherte Termine; vergangene und von Hand
    geänderte bleiben, wie sie sind. Rückgabe: alle Termine (dicts), nach Tag sortiert."""
    today = date.today().isoformat()
    old = {r['slot_date']: dict(r) for r in existing}
    past = [r for r in old.values() if r['slot_date'] < today]
    slots = [s for s in rule_dates(rule, end_iso if rule['end_mode'] != 'count' else '') if s >= today]
    if rule['end_mode'] == 'count':
        slots = slots[:max(0, rule['count'] - sum(1 for r in past if not r['extra']))]
    elif not end_iso:
        slots = []
    events, horizon = _linked_events(task_id, role, today) if task_id else ([], '')
    days = _Days(role, today, slots[-1] if slots else today)
    used, out = set(), list(past)
    for i, s in enumerate(slots):
        was = old.get(s)
        after = slots[i + 1] if i + 1 < len(slots) else '9999'
        row = {'id': was['id'] if was else '', 'slot_date': s, 'date': s, 'hours': rule['hours'],
               'state': 'planned', 'reason': '', 'edited': 0, 'extra': 0}
        near = [(abs((_d(d) - _d(s)).days), n) for n, (d, _h_) in enumerate(events) if n not in used]
        hit = min((x for x in near if x[0] <= _MATCH_DAYS[rule['freq']]), default=None)
        if hit:
            used.add(hit[1])
            row['date'], row['hours'] = events[hit[1]]
            row['reason'] = 'calendar'
        why = days.blocked(row['date'])
        if why:
            new = days.next_free(s, min(after, (_d(s) + timedelta(days=8)).isoformat())) \
                if rule['on_absence'] == 'move' and not hit else ''
            row.update({'date': new, 'reason': why} if new else {'state': 'dropped', 'reason': why})
        elif horizon and s <= horizon and not hit:
            row.update({'state': 'dropped', 'reason': 'calendar'})   # im Kalender gestrichen
        # Budgetanteil: wer je geplant war, behält ihn (ein später ausgefallener Termin senkt nur
        # die Prognose). Im Kalender Gestrichenes zählt im Budget weiter mit.
        kept = bool(was and was['plan_hours'] > 0)
        share = row['state'] == 'planned' or row['reason'] == 'calendar' or kept
        row['plan_hours'] = rule['hours'] if share else 0.0
        if was and was['edited']:
            row = {**was, 'plan_hours': row['plan_hours']}
        out.append(row)
    if events:
        for n, (d, hours) in enumerate(events):
            if n in used:
                continue
            # zusätzlicher Termin im Kalender: eigener Termin ohne Budgetanteil
            key = f'{d}+{n}' if d in {r['slot_date'] for r in out} else d
            was = old.get(key)
            out.append(was if was and was['edited'] else
                       {'id': was['id'] if was else '', 'slot_date': key, 'date': d, 'hours': hours,
                        'state': 'planned', 'reason': 'calendar', 'edited': 0, 'extra': 1, 'plan_hours': 0.0})
    return sorted(out, key=lambda r: (r['date'], r['slot_date']))


def preview(rule, role, customer='', project=''):
    """Vorschau für den Dialog, vor dem Anlegen."""
    rule = {**rule, 'start_date': max(rule['start_date'], date.today().isoformat())}
    end = _rule_end(rule, customer, project)
    if rule['end_mode'] == 'project':
        _need_end(end)
    rows = plan(rule, role, end)
    planned = [r for r in rows if r['state'] == 'planned']
    if not planned:
        raise SeriesError('no_dates', 'In diesem Zeitraum liegt kein Termin.')
    hours = round(sum(r['plan_hours'] for r in rows), 2)
    if hours > db.ESTIMATE_MAX_HOURS:
        raise SeriesError('too_many', f'Die Termine ergeben {_h(hours)}, möglich sind höchstens '
                                      f'{db.ESTIMATE_MAX_HOURS} h.')
    out = {'count': len(planned), 'dropped': len(rows) - len(planned), 'hours': hours,
           'first': planned[0]['date'], 'last': planned[-1]['date'], 'end': end}
    if rule['budget_mode'] == 'quota':
        out['reach'], out['short'] = _reach(planned, rule['quota_hours'])
    return out


def _rule_end(rule, customer, project, last_known=''):
    """Enddatum der Regel. Verliert das Projekt seinen Termin, gilt der zuletzt bekannte."""
    if rule['end_mode'] == 'date':
        return rule['end_date']
    if rule['end_mode'] == 'count':
        return ''
    return project_end(customer, project) or last_known


def _reach(future, hours):
    """(letzter Termin, den das Kontingent deckt, reicht es NICHT für alle?)"""
    reach = ''
    for r in future:
        hours -= r['hours']
        if hours < -_EPS:
            return reach, True
        reach = r['date']
    return reach, False


# ── Speichern ────────────────────────────────────────────────────────────────

def get_rule(task_id, conn=None):
    sql = 'SELECT * FROM task_series WHERE task_id=?'
    if conn is not None:
        row = conn.execute(sql, (task_id,)).fetchone()
    else:
        with db.get_conn() as c:
            row = c.execute(sql, (task_id,)).fetchone()
    return dict(row) if row else None


def occurrences(task_id):
    with db.get_conn() as conn:
        return [dict(r) for r in conn.execute(
            'SELECT * FROM task_occurrences WHERE task_id=? ORDER BY date, slot_date', (task_id,))]


def _booked(conn, task_id):
    return {r['entry_date']: r['h'] for r in conn.execute(
        'SELECT entry_date, SUM(hours) AS h FROM time_entries WHERE task_id=? GROUP BY entry_date', (task_id,))}


def _future(rows, booked, today):
    """Geplante Termine, die noch bevorstehen: ab heute, der heutige nur, solange nicht gebucht."""
    return [r for r in rows if r['state'] == 'planned'
            and (r['date'] > today or (r['date'] == today and today not in booked))]


def refresh(task):
    """Termine an Regel, Feiertage, Abwesenheit und Kalender anpassen, Fälligkeit und Restaufwand
    nachführen. Aufruf aus db._schedule_one, also bei jeder Planung der Aufgabe. Schreibt nur
    Änderungen und lässt `updated_at` stehen (sonst meldet ein offener Dialog einen Konflikt)."""
    tid, today = task['id'], date.today().isoformat()
    rule = get_rule(tid)
    if not rule:
        return
    old = occurrences(tid)
    rows = plan(rule, task.get('role') or '', rule['end_used'], old, tid)
    before = {r['id']: r for r in old}
    with db.get_conn() as conn:
        keep = {r['id'] for r in rows if r['id']}
        for r in old:
            if r['id'] not in keep:
                conn.execute('DELETE FROM task_occurrences WHERE id=?', (r['id'],))
        for r in rows:
            cols = (r['date'], r['hours'], r['state'], r['reason'], r['plan_hours'])
            if not r['id']:
                conn.execute('INSERT INTO task_occurrences (id, task_id, slot_date, date, hours, state, '
                             'reason, plan_hours, edited, extra) VALUES (?,?,?,?,?,?,?,?,?,?)',
                             (str(uuid.uuid4()), tid, r['slot_date'], *cols, r['edited'], r['extra']))
            elif cols != tuple(before[r['id']][k] for k in ('date', 'hours', 'state', 'reason', 'plan_hours')):
                conn.execute('UPDATE task_occurrences SET date=?, hours=?, state=?, reason=?, plan_hours=? '
                             'WHERE id=?', (*cols, r['id']))
        booked = _booked(conn, tid)
        ahead = _future(rows, booked, today)
        held = [r['date'] for r in rows if r['state'] == 'planned']
        due = ahead[0]['date'] if ahead else (held[-1] if held else '')
        rest = round(sum(r['hours'] for r in ahead), 2)
        if due != (task.get('due_date') or '') or rest != task.get('remaining_hours'):
            conn.execute('UPDATE tasks SET due_date=?, remaining_hours=? WHERE id=?', (due, rest, tid))
            task['due_date'], task['remaining_hours'] = due, rest
        conn.commit()


def planned_days(conn, task_id):
    """{Tag: Stunden} der Termine ab heute — die festen Tage für db._schedule_one."""
    return {r['date']: r['h'] for r in conn.execute(
        "SELECT date, SUM(hours) AS h FROM task_occurrences WHERE task_id=? AND state='planned' AND date>=? "
        'GROUP BY date', (task_id, date.today().isoformat()))}


def check(task, rule):
    """Passt die Regel zur Aufgabe (Stand nach dem Speichern)? Vor jedem Schreiben aufrufen.
    Rückgabe: Vorschau einer neuen Serie, None bei einer bestehenden."""
    tid = task.get('id') or ''
    if task.get('parent_task_id'):
        raise SeriesError('series_subtask', 'Eine Unteraufgabe kann nicht wiederkehrend sein.')
    if (task.get('role') or 'inbox') == 'inbox':
        raise SeriesError('series_role', 'Eine wiederkehrende Aufgabe braucht eine zuständige Person.')
    if tid and db.has_dependencies(tid):
        raise SeriesError('series_deps', 'Eine verkettete Aufgabe kann nicht wiederkehrend sein.')
    old = get_rule(tid) if tid else None
    if not old:
        return preview(rule, task['role'], task.get('customer', ''), task.get('project', ''))
    if rule['end_mode'] == 'project':
        _need_end(_rule_end(rule, task.get('customer', ''), task.get('project', ''), old['end_used']))
    return None


def _need_end(end):
    if not end:
        raise SeriesError('no_project_end', 'Das Projekt hat kein Enddatum (Go-Live). Bitte ein '
                                            'Enddatum oder eine Anzahl Termine angeben.')


def set_series(task_id, rule, username=''):
    """Regel anlegen oder ändern (rule aus validate, vorher check). Budget, Termine und Planung
    ziehen nach."""
    task, old = db.get_task(task_id), get_rule(task_id)
    if not old:
        rule = {**rule, 'start_date': max(rule['start_date'], date.today().isoformat())}
    end = _rule_end(rule, task.get('customer', ''), task.get('project', ''), old['end_used'] if old else '')
    keys = ('freq', 'weekday', 'hours', 'start_date', 'end_mode', 'end_date', 'count', 'on_absence', 'budget_mode')
    changed = not old or any(old[k] != rule[k] for k in keys)
    now = datetime.now().isoformat()
    with db.get_conn() as conn:
        if old:
            conn.execute(f"UPDATE task_series SET {', '.join(k + '=?' for k in keys)}, end_used=?, updated_at=? "
                         'WHERE task_id=?', (*(rule[k] for k in keys), end, now, task_id))
        else:
            # Schon gebuchte Zeit einer bestehenden Aufgabe gehört zum Budget dazu
            base = sum(h for d, h in _booked(conn, task_id).items() if d < rule['start_date'])
            conn.execute(f"INSERT INTO task_series (task_id, {', '.join(keys)}, end_used, base_hours, "
                         f"created_at, updated_at) VALUES ({','.join('?' * (len(keys) + 5))})",
                         (task_id, *(rule[k] for k in keys), end, base, now, now))
            conn.execute('UPDATE tasks SET recurring=1 WHERE id=?', (task_id,))
        conn.commit()
    if changed:
        db.log_activity(task_id, username, f'Wiederkehrend → {rule_text(rule)}')
    if rule['budget_mode'] == 'quota':
        db.update_task(task_id, {'estimated_hours': rule['quota_hours']}, username=username)
    sync(task_id, username)


def remove_series(task_id, username=''):
    """Aus der Serie wird wieder eine einfache Aufgabe; Aufwand und Buchungen bleiben."""
    with db.get_conn() as conn:
        n = conn.execute('DELETE FROM task_series WHERE task_id=?', (task_id,)).rowcount
        conn.execute('DELETE FROM task_occurrences WHERE task_id=?', (task_id,))
        conn.execute('DELETE FROM task_day_allocations WHERE task_id=? AND date>=?',
                     (task_id, date.today().isoformat()))
        conn.execute('UPDATE tasks SET recurring=0, remaining_hours=NULL WHERE id=?', (task_id,))
        conn.commit()
    if n:
        db.log_activity(task_id, username, 'Wiederkehrend → nein')
        db.schedule_task_by_id(task_id)


def change_occurrence(task_id, occ_id, data, username=''):
    """Einzelnen Termin verschieben, in der Dauer ändern, absagen oder wieder aufnehmen."""
    row = next((r for r in occurrences(task_id) if r['id'] == occ_id), None)
    if not row:
        raise SeriesError('not_found', 'Termin nicht gefunden.')
    new = dict(row)
    if 'date' in data:
        try:
            new['date'] = date.fromisoformat(str(data['date'])).isoformat()
        except ValueError:
            raise SeriesError('date', 'Ungültiges Datum.') from None
    if 'hours' in data:
        try:
            new['hours'] = round(float(data['hours']), 2)
        except (TypeError, ValueError):
            new['hours'] = 0
        if not 0.25 <= new['hours'] <= 24:
            raise SeriesError('hours', 'Die Dauer je Termin muss zwischen 0,25 und 24 Stunden liegen.')
    if 'state' in data:
        if data['state'] not in ('planned', 'cancelled'):
            raise SeriesError('state', 'Ungültiger Zustand.')
        new['state'] = data['state']
    if all(new[k] == row[k] for k in ('date', 'hours', 'state')):
        return
    with db.get_conn() as conn:
        conn.execute("UPDATE task_occurrences SET date=?, hours=?, state=?, reason='', edited=1 WHERE id=?",
                     (new['date'], new['hours'], new['state'], occ_id))
        conn.commit()
    text = [f"Termin {row['date']}"]
    if new['date'] != row['date']:
        text.append(f"→ {new['date']}")
    if new['hours'] != row['hours']:
        text.append(f"{_h(row['hours'])} → {_h(new['hours'])}")
    if new['state'] != row['state']:
        text.append('entfällt' if new['state'] == 'cancelled' else 'findet statt')
    db.log_activity(task_id, username, ' · '.join(text))
    db.schedule_task_by_id(task_id)


# ── Mitlaufendes Budget ──────────────────────────────────────────────────────

def sync(task_id, username=''):
    """Serie an das Enddatum des Projekts anpassen, Termine nachziehen und das mitlaufende Budget
    setzen. db.update_task protokolliert den Aufwand und wendet die Budgetregeln an."""
    task, rule = db.get_task(task_id), get_rule(task_id)
    if not task or not rule or task.get('status') == 'Erledigt' or task.get('archived'):
        return
    end = _rule_end(rule, task.get('customer', ''), task.get('project', ''), rule['end_used'])
    moved = rule['end_mode'] == 'project' and end != rule['end_used']
    if moved:
        with db.get_conn() as conn:
            conn.execute('UPDATE task_series SET end_used=? WHERE task_id=?', (end, task_id))
            conn.commit()
        db.log_activity(task_id, username, f"Serie läuft bis {end} (bisher {rule['end_used']}), "
                                           'angepasst an das Projektende')
    db.schedule_task_days(task)
    if rule['budget_mode'] != 'running':
        return
    target = round(rule['base_hours'] + sum(r['plan_hours'] for r in occurrences(task_id)), 2)
    before = float(task.get('estimated_hours') or 0)
    if abs(target - before) < 0.005:
        return
    db.update_task(task_id, {'estimated_hours': target}, username=username, from_series=True)
    if moved:
        _notify_owner(task_id, username, {'type': 'end', 'old': rule['end_used'], 'new': end,
                                          'old_hours': before, 'new_hours': target})


def _notify_owner(task_id, username, info, also_role=False):
    task = db.get_task(task_id)
    project = db.get_project_by_names(task.get('customer', ''), task.get('project', '')) or {}
    users = set(db.users_by_employee_role(project.get('owner_role') or '', exclude_username=username))
    if also_role:
        users |= set(db.users_by_employee_role(task.get('role') or '', exclude_username=username))
    open_hours = db.task_budget_parts(task)['open'] if task.get('budget_released') else 0
    detail = json.dumps({'title': task.get('title', ''), 'open': round(open_hours, 2), **info}, ensure_ascii=False)
    for uid in users:
        db.add_notice(uid, 'series', 1, detail, task_id=task_id)


def _open_series(where='', args=()):
    with db.get_conn() as conn:
        return [r['id'] for r in conn.execute(
            "SELECT id FROM tasks WHERE recurring=1 AND archived=0 AND status<>'Erledigt'" + where, args)]


def _each(ids, fn):
    """Eine Serie mit Fehler darf weder die übrigen noch das auslösende Speichern kippen."""
    for tid in ids:
        try:
            fn(tid)
        except Exception as e:   # pragma: no cover
            print(f'series {tid}: {type(e).__name__}: {e}')


def sync_project(project_id, username=''):
    """Enddatum des Projekts hat sich geändert."""
    _each(_open_series(' AND project_id=?', (project_id,)), lambda tid: sync(tid, username))


def refresh_role(role=''):
    """Abwesenheit, Feiertage oder Kalender geändert: Termine neu prüfen ('' = alle Personen)."""
    _each(_open_series(' AND role=?', (role,)) if role else _open_series(), sync)


def daily():
    """Einmal am Tag (db.roll_schedule): Fälligkeit weiterrücken, Enddaten nachziehen, warnen."""
    ids = _open_series()
    _each(ids, sync)
    _each(ids, _warn_quota)


def _warn_quota(task_id):
    """Festes Kontingent reicht nicht bis zum Ende: einmal je Kontingentstand, rechtzeitig vorher."""
    rule = get_rule(task_id)
    if rule['budget_mode'] != 'quota':
        return
    s = summaries([task_id]).get(task_id) or {}
    effort = float(db.get_task(task_id).get('estimated_hours') or 0)
    soon = (date.today() + timedelta(days=QUOTA_WARN_DAYS)).isoformat()
    if not s.get('short') or (s['reach'] or '') > soon or rule['quota_warned'] == effort:
        return
    with db.get_conn() as conn:
        conn.execute('UPDATE task_series SET quota_warned=? WHERE task_id=?', (effort, task_id))
        conn.commit()
    _notify_owner(task_id, '', {'type': 'quota', 'reach': s['reach'], 'last': s['last']}, also_role=True)


# ── Anzeige ──────────────────────────────────────────────────────────────────

def summaries(task_ids=None):
    """{task_id: Kennzahlen} für Karte, Dialog und Auslastung — zwei Abfragen für alle Serien."""
    today = date.today().isoformat()
    cond, args = '', []
    if task_ids is not None:
        cond, args = f" AND t.id IN ({','.join('?' * len(task_ids))})", list(task_ids)
    with db.get_conn() as conn:
        rules = {r['task_id']: dict(r) for r in conn.execute(
            'SELECT s.*, t.estimated_hours FROM task_series s JOIN tasks t ON t.id=s.task_id WHERE 1=1' + cond, args)}
        if not rules:
            return {}
        rows, booked = {}, {}
        for r in conn.execute('SELECT o.* FROM task_occurrences o JOIN tasks t ON t.id=o.task_id '
                              'WHERE 1=1' + cond + ' ORDER BY o.date, o.slot_date', args):
            rows.setdefault(r['task_id'], []).append(dict(r))
        for r in conn.execute('SELECT e.task_id, e.entry_date, SUM(e.hours) AS h FROM time_entries e '
                              'JOIN tasks t ON t.id=e.task_id WHERE t.recurring=1' + cond +
                              ' GROUP BY e.task_id, e.entry_date', args):
            booked.setdefault(r['task_id'], {})[r['entry_date']] = r['h']
    out = {}
    for tid, rule in rules.items():
        mine, b = rows.get(tid, []), booked.get(tid, {})
        held = [r for r in mine if r['state'] == 'planned']
        ahead = _future(mine, b, today)
        s = {k: rule[k] for k in ('freq', 'weekday', 'hours', 'start_date', 'end_mode', 'end_date', 'count',
                                  'on_absence', 'budget_mode')}
        s.update({'total': len(held), 'done': len(held) - len(ahead),
                  'next': ahead[0]['date'] if ahead else '', 'next_hours': ahead[0]['hours'] if ahead else 0,
                  'last': held[-1]['date'] if held else '', 'end': rule['end_used'],
                  'unbooked': sum(1 for r in held if r['date'] < today and r['date'] not in b)})
        if rule['budget_mode'] == 'quota':
            s['reach'], s['short'] = _reach(ahead, float(rule['estimated_hours'] or 0) - sum(b.values()))
        out[tid] = s
    return out


def detail(task_id):
    """Regel, Kennzahlen und Terminliste für den Aufgabendialog."""
    today = date.today().isoformat()
    with db.get_conn() as conn:
        booked = _booked(conn, task_id)
    items = [{'id': r['id'], 'date': r['date'], 'slot_date': r['slot_date'][:10], 'hours': r['hours'],
              'state': r['state'], 'reason': r['reason'], 'booked': round(booked.get(r['date'], 0), 2),
              'past': r['date'] < today} for r in occurrences(task_id)]
    return {'series': summaries([task_id]).get(task_id), 'items': items}
