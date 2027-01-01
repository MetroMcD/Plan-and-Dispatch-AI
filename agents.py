# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Hintergrund-Agents (Admin → AI Agent).

Ein Agent ist eine Funktion, die im Intervall läuft, wenn er in den Einstellungen
aktiviert ist: „dispatch" (Eingangs-Verteilung) und „briefing" (Wochenbriefing, briefings.py).
Ein weiterer Agent = ein Eintrag in `AGENTS` und eine Karte in `static/admin.js` (`AGENT_UI`).

Läuft im selben Prozess wie die App (gunicorn mit EINEM Worker, wie hubspot.start_poller).
Hintergrund-Thread: liest nie `session`/`request`.

Fehlerbehandlung (zwei Ebenen):
- **Datensatzfehler** (Ausnahme bei einer einzelnen Aufgabe): Aufgabe wird übersprungen,
  der Lauf geht weiter. Nach `_RECORD_FAILS` Fehlern wird sie geparkt („Manuell planen").
- **Lauffehler** (KI aus/nicht erreichbar, Konfiguration, unerwartete Ausnahme): zählt in
  `agent_dispatch_fail_streak`; bei `agent_dispatch_pause_after` Läufen in Folge pausiert
  der Agent (`agent_dispatch_enabled=0`, `agent_dispatch_paused=<Grund>`).
Beide Ebenen melden sich über die Glocke bei Admins und Planern (`bell_notices`).
"""
import re
import threading
import time
from datetime import date, datetime, timedelta

import auth
import briefings
import config
import db

ACTOR = db.AGENT_ACTOR          # Name im Aktivitätsprotokoll und für die Analyse-Sperre
MIN_AGE_S = 60                  # frisch angelegte Aufgaben erst nach dieser Zeit anfassen
MAX_PROMPT_LEN = 4000
MAX_BLOCKS = 10                 # Blöcke je Lauf (Blockgröße: routes._analyze_chunk_max)
_TICK_S = 30
_BACKOFF_MAX = 8                # bei Fehlläufen höchstens 8× das Intervall warten
_RECORD_FAILS = 3               # Datensatzfehler je Aufgabe bis zum Parken

_HHMM = re.compile(r'([01]\d|2[0-3]):[0-5]\d')

_started = False
_run_locks = {}                 # {agent_id: Lock} — ein Lauf je Agent zur selben Zeit
_fails = {}                     # {agent_id: aufeinanderfolgende Fehlläufe} (Backoff, im Speicher)
_task_fails = {}                # {task_id: Datensatzfehler} (im Speicher)


# ── Konfiguration (Dispatch) ─────────────────────────────────────────────────

def _int(v, default, lo, hi):
    try:
        return max(lo, min(hi, int(float(v))))
    except (TypeError, ValueError):
        return default


def dispatch_config(settings=None):
    s = settings if settings is not None else db.get_settings()
    try:
        conf = max(0.0, min(1.0, float(s.get('agent_dispatch_min_confidence') or 0.7)))
    except (TypeError, ValueError):
        conf = 0.7
    mode = s.get('agent_dispatch_mode') or 'direct'
    allowed = set(config.CREATED_VIA)
    sources = [x for x in (s.get('agent_dispatch_sources') or '').split(',') if x in allowed] \
        if (s.get('agent_dispatch_sources') or '').strip() else []
    ws, we = s.get('agent_dispatch_window_start') or '07:00', s.get('agent_dispatch_window_end') or '18:00'
    if not (_HHMM.fullmatch(ws) and _HHMM.fullmatch(we) and ws < we):
        ws, we = '07:00', '18:00'
    return {
        'enabled':        s.get('agent_dispatch_enabled', '0') == '1',
        'interval_min':   _int(s.get('agent_dispatch_interval_min') or 10, 10, 1, 1440),
        'min_confidence': conf,
        'mode':           mode if mode in ('direct', 'propose') else 'direct',
        'prompt':         (s.get('agent_dispatch_prompt') or '')[:MAX_PROMPT_LEN],
        'owner':          s.get('agent_dispatch_owner') or '',
        'window':         s.get('agent_dispatch_window', '1') == '1',
        'window_start':   ws,
        'window_end':     we,
        'sources':        sources,            # leer = alle Wege
        'pause_after':    _int(s.get('agent_dispatch_pause_after') or 3, 3, 0, 20),
        'paused':         s.get('agent_dispatch_paused') or '',
        'fail_streak':    _int(s.get('agent_dispatch_fail_streak') or 0, 0, 0, 10 ** 6),
    }


def validate_dispatch(body):
    """(updates, fehler) für PUT /api/admin/agents/dispatch. Nur bekannte Felder."""
    updates = {}
    if 'enabled' in body:
        updates['agent_dispatch_enabled'] = '1' if body['enabled'] else '0'
        if body['enabled']:   # bewusstes Einschalten hebt eine Pause auf
            updates['agent_dispatch_paused'] = ''
            updates['agent_dispatch_fail_streak'] = '0'
    if 'interval_min' in body:
        try:
            v = int(float(body['interval_min']))
        except (TypeError, ValueError):
            return None, 'Intervall muss eine Zahl (Minuten) sein'
        if not 1 <= v <= 1440:
            return None, 'Intervall: 1 bis 1440 Minuten'
        updates['agent_dispatch_interval_min'] = str(v)
    if 'min_confidence' in body:
        try:
            v = float(body['min_confidence'])
        except (TypeError, ValueError):
            return None, 'Mindest-Konfidenz muss eine Zahl sein'
        if not 0 <= v <= 1:
            return None, 'Mindest-Konfidenz: 0 bis 1'
        updates['agent_dispatch_min_confidence'] = str(round(v, 2))
    if 'mode' in body:
        if body['mode'] not in ('direct', 'propose'):
            return None, 'Modus: direct oder propose'
        updates['agent_dispatch_mode'] = body['mode']
    if 'prompt' in body:
        p = str(body['prompt'] or '').strip()
        if len(p) > MAX_PROMPT_LEN:
            return None, f'Anweisungen: höchstens {MAX_PROMPT_LEN} Zeichen'
        updates['agent_dispatch_prompt'] = p
    if 'window' in body:
        updates['agent_dispatch_window'] = '1' if body['window'] else '0'
    if 'window_start' in body or 'window_end' in body:
        cur = db.get_settings()
        ws = str(body.get('window_start', cur.get('agent_dispatch_window_start') or '07:00')).strip()
        we = str(body.get('window_end', cur.get('agent_dispatch_window_end') or '18:00')).strip()
        if not (_HHMM.fullmatch(ws) and _HHMM.fullmatch(we)):
            return None, 'Zeitfenster: Uhrzeiten im Format HH:MM'
        if ws >= we:
            return None, 'Zeitfenster: Beginn muss vor dem Ende liegen'
        updates['agent_dispatch_window_start'] = ws
        updates['agent_dispatch_window_end'] = we
    if 'sources' in body:
        src = body['sources']
        if not isinstance(src, list) or any(x not in config.CREATED_VIA for x in src):
            return None, 'Quellen: unbekannter Anlage-Weg'
        # Alle Wege angehakt = kein Filter (künftige neue Wege laufen dann automatisch mit).
        full = set(src) >= set(config.CREATED_VIA)
        updates['agent_dispatch_sources'] = '' if full else ','.join(dict.fromkeys(src))
    if 'pause_after' in body:
        try:
            v = int(float(body['pause_after']))
        except (TypeError, ValueError):
            return None, 'Pause nach: Zahl der Fehlläufe'
        if not 0 <= v <= 20:
            return None, 'Pause nach: 0 (aus) bis 20 Fehlläufe'
        updates['agent_dispatch_pause_after'] = str(v)
    return updates, ''


# ── Planer und Glocke ────────────────────────────────────────────────────────

def planner_ids():
    """Benutzer, die Planer-Hinweise bekommen — ausschließlich über auth.can_plan."""
    return [u['id'] for u in db.get_users() if auth.can_plan(u)]


def notice_recipients():
    """Fehlerhinweise: Admins und Planer."""
    ids = set(planner_ids())
    ids.update(u['id'] for u in db.get_users() if u.get('is_admin'))
    return ids


def _notify_errors(count, detail):
    for uid in notice_recipients():
        db.add_notice(uid, 'error', count, detail)


def _notify_manual():
    """Hinweis an die Planer: so viele Aufgaben warten gerade auf manuelle Planung."""
    n = sum(1 for t in db.get_all_tasks()
            if t.get('role') == 'inbox' and t.get('manual_planning')
            and t.get('status') != 'Erledigt' and not t.get('archived'))
    if n:
        for uid in planner_ids():
            db.add_notice(uid, 'manual', n, '')


def _notify_assigned(per_role):
    """Je Zielperson EIN Sammelhinweis je Lauf („N neue Tickets") statt einer Meldung
    je Aufgabe (db.notify_task_assigned schweigt für den Agenten)."""
    if not per_role:
        return
    for u in db.get_users():
        n = per_role.get(u.get('employee_role') or '')
        if n:
            db.add_notice(u['id'], 'assigned', n, '')


# ── Betriebszeitfenster ──────────────────────────────────────────────────────

def window_state(cfg=None, now=None):
    """{open, reason, start, end}: Läuft der Agent jetzt? Verfügbar ist, wer heute
    Arbeitstag hat (db.work_days), keinen Feiertag (db.holiday_dates) und nicht
    ganztägig abwesend ist (db.absence_factor < 1 — ein Halbtag zählt bewusst als
    verfügbar). Fenster = früheste Arbeitszeit-Beginn bis späteste Ende dieser
    Personen; wer keine Zeiten gepflegt hat, nimmt das Standardfenster der Karte."""
    cfg = cfg or dispatch_config()
    now = now or datetime.now()
    if not cfg['window']:
        return {'open': True, 'reason': '', 'start': '', 'end': ''}
    today = now.date()
    iso = today.isoformat()
    emps = {r: e for r, e in db.get_employees().items() if r != 'inbox'}
    holidays = db.get_holidays(iso, iso)
    absences = db.absences_by_role(from_=iso, to=iso)
    starts, ends = [], []
    for role, emp in emps.items():
        if today.isoweekday() not in db.work_days(emp):
            continue
        if iso in db.holiday_dates(emp, holidays):
            continue
        if db.absence_factor(today, absences.get(role)) >= 1:
            continue
        ws, we = emp.get('work_start') or '', emp.get('work_end') or ''
        if not (_HHMM.fullmatch(ws) and _HHMM.fullmatch(we) and ws < we):
            ws, we = cfg['window_start'], cfg['window_end']
        starts.append(ws)
        ends.append(we)
    if not starts:
        return {'open': False, 'reason': 'no_one', 'start': '', 'end': ''}
    start, end = min(starts), max(ends)
    hhmm = now.strftime('%H:%M')
    if start <= hhmm < end:
        return {'open': True, 'reason': '', 'start': start, 'end': end}
    return {'open': False, 'reason': 'outside', 'start': start, 'end': end}


# ── Dispatch-Lauf ────────────────────────────────────────────────────────────

def _old_enough(task):
    try:
        created = datetime.fromisoformat(task.get('created_at') or '')
    except ValueError:
        return True
    return datetime.now() - created >= timedelta(seconds=MIN_AGE_S)


def _source_ok(task, sources):
    """Quellenfilter: leer = alle Wege (inkl. Altdaten ohne created_via)."""
    return not sources or (task.get('created_via') or '') in sources


def _decide(row, cfg):
    """('place'|'park'|'skip'|'error', Begründung) für eine Analyse-Zeile (propose=True)."""
    if row.get('status') == 'error':
        return 'error', row.get('error') or 'Verarbeitung fehlgeschlagen'
    if row.get('status') != 'ok':
        return 'skip', row.get('skip_reason') or 'nicht analysiert'
    if row.get('fallback'):
        return 'skip', 'AI nicht erreichbar (Stichwortabgleich)'
    role = row.get('proposed_role') or 'inbox'
    if row.get('needs_manual'):
        return 'park', 'Aufgabe oder Zielperson unklar bzw. Ausnahme'
    if row.get('parked') or role == 'inbox':
        return 'park', row.get('dispatch_note') or 'keine passende Person oder Kapazität'
    if row.get('capacity') == 'over':
        return 'park', 'Kapazität reicht nicht'
    conf = float(row.get('confidence') or 0)
    if conf < cfg['min_confidence']:
        return 'park', f'Konfidenz {conf:.0%} unter Schwelle {cfg["min_confidence"]:.0%}'
    return 'place', f'Konfidenz {conf:.0%}'


def _apply(row, decision, reason, emps):
    """Zuordnung schreiben — über die gemeinsame Claim-Strecke (kein Zeitfenster
    zwischen Prüfen und Schreiben). True, wenn geschrieben."""
    import routes
    tid  = row['id']
    role = row.get('proposed_role') if decision == 'place' else 'inbox'
    if decision == 'place' and role not in emps:
        return False
    old = db.get_task(tid)
    if not old or db.claim_inbox_task(tid, role, decision == 'park') == 0:
        return False
    new = db.get_task(tid)
    if new:
        routes._log_task_changes(old, new, ACTOR)
    label = 'Automatisch zugewiesen' if decision == 'place' else 'Manuell zu planen'
    db.log_activity(tid, ACTOR, f'{label}: {reason}')
    return True


def _park_failed(tid, reason):
    """Aufgabe, an der der Agent wiederholt scheitert, aus dem Kreislauf nehmen."""
    import routes
    old = db.get_task(tid)
    if not old or db.claim_inbox_task(tid, 'inbox', True) == 0:
        return False
    new = db.get_task(tid)
    if new:
        routes._log_task_changes(old, new, ACTOR)
    db.log_activity(tid, ACTOR, f'Manuell zu planen: Verarbeitung {_RECORD_FAILS}× fehlgeschlagen ({reason})')
    _task_fails.pop(tid, None)
    return True


def run_dispatch(trigger='auto'):
    """Ein Lauf. Rückgabe {checked, placed, parked, skipped, errors, error, failed, busy,
    assigned}: `failed` = Lauffehler (zählt für die Pause), `errors` = übersprungene
    fehlerhafte Datensätze (zählt nicht), `assigned` = {Rolle: Anzahl} für die Glocke."""
    import routes
    out = {'checked': 0, 'placed': 0, 'parked': 0, 'skipped': 0, 'errors': 0,
           'error': '', 'failed': False, 'busy': False, 'assigned': {}}
    s   = db.get_settings()
    cfg = dispatch_config(s)

    def fail(msg):
        out['error'], out['failed'] = msg, True
        return out

    if s.get('ai_provider') == 'disabled':
        return fail('KI ist deaktiviert (Admin → KI-Einstellungen)')
    if not routes._assign_employee_enabled():
        return fail('Mitarbeiterzuordnung ist in den AI-Einstellungen ausgeschaltet')
    owner = db.get_user(cfg['owner']) if cfg['mode'] == 'propose' and cfg['owner'] else None
    if cfg['mode'] == 'propose':
        if not owner:
            return fail('Vorschlagsmodus ohne Besitzer — Einstellungen erneut speichern')
        if db.open_dispatch_run(owner['id']):
            return out   # der letzte Vorschlag ist noch nicht bestätigt/verworfen
    ok, msg = routes._analyze_claim(ACTOR)
    if not ok:
        out['error'], out['busy'] = msg, True   # ein Nutzerlauf hat Vorrang — kein Fehler
        return out
    try:
        seen = set()   # je Lauf nur einmal anfassen (AI-Rückfall-Kandidaten bleiben im Eingang)
        fallback = 0
        err_msgs = []
        for _ in range(1 if cfg['mode'] == 'propose' else MAX_BLOCKS):
            routes._analyze_claim(ACTOR)   # Lebenszeichen für die Einfachlauf-Sperre
            ctx = routes._dispatch_context(True)
            ctx['agent_instructions'] = cfg['prompt']
            cands = [t for t in routes._dispatch_candidates(ctx['all_tasks'])
                     if t['id'] not in seen and _old_enough(t) and _source_ok(t, cfg['sources'])]
            cands = cands[:routes._analyze_chunk_max()]
            if not cands:
                break
            seen.update(t['id'] for t in cands)
            out['checked'] += len(cands)
            _results, rows, _extra = routes._run_dispatch_pool(
                cands, ctx, propose=True, budget_s=routes._RUN_BLOCK_BUDGET_S)
            fallback += sum(1 for r in rows if r.get('fallback'))

            if cfg['mode'] == 'propose':
                _propose(out, cands, rows, ctx, cfg, owner, err_msgs)
                break
            _write_block(out, rows, ctx['emps'], cfg, err_msgs)
        # Lauffehler: die KI war für ALLES, was zu tun war, nicht erreichbar.
        if out['checked'] and not (out['placed'] or out['parked']) \
                and fallback + out['errors'] >= out['checked'] and fallback:
            fail('AI nicht erreichbar — Aufgaben bleiben im Eingang')
        if err_msgs and not out['error']:
            out['error'] = f'{out["errors"]} Aufgabe(n) übersprungen: ' + '; '.join(err_msgs[:3])
        return out
    finally:
        routes._analyze_release(ACTOR)


def _count_row(out, decision, reason, row, err_msgs):
    if decision == 'error':
        out['errors'] += 1
        tid = row.get('id')
        title = row.get('title') or (db.get_task(tid) or {}).get('title') or tid or '?'
        err_msgs.append(f'{title[:40]}: {reason[:80]}')
        _task_fails[tid] = _task_fails.get(tid, 0) + 1
        if _task_fails[tid] >= _RECORD_FAILS and _park_failed(tid, reason[:80]):
            out['parked'] += 1
    else:
        _task_fails.pop(row.get('id'), None)


def _write_block(out, rows, emps, cfg, err_msgs):
    for row in rows:
        decision, reason = _decide(row, cfg)
        _count_row(out, decision, reason, row, err_msgs)
        if decision in ('skip', 'error'):
            out['skipped'] += 1
        elif _apply(row, decision, reason, emps):
            if decision == 'place':
                out['placed'] += 1
                out['assigned'][row['proposed_role']] = out['assigned'].get(row['proposed_role'], 0) + 1
            else:
                out['parked'] += 1
        else:
            out['skipped'] += 1   # jemand war schneller (Claim lief ins Leere)


def _propose(out, cands, rows, ctx, cfg, owner, err_msgs):
    """Modus „Nur vorschlagen": Ergebnis als Auto-Dispatch-Lauf des Besitzers ablegen."""
    import routes
    meta = {m['id']: m for m in routes._candidate_meta(cands)}
    rows = [{**meta.get(r['id'], {}), **r} for r in rows]
    decisions = []
    for r in rows:
        d, reason = _decide(r, cfg)
        _count_row(out, d, reason, r, err_msgs)
        decisions.append(d)
    out['placed']  = decisions.count('place')
    out['parked']  = decisions.count('park')
    out['skipped'] = decisions.count('skip') + decisions.count('error')
    if any(r.get('status') == 'ok' for r in rows):
        run_id = db.create_dispatch_run(owner['id'], owner['username'], True, False, len(cands))
        db.update_dispatch_run(run_id, status='ready', analyzed=len(rows), rows=rows,
                               capacity=routes._run_capacity(ctx, None))


# ── Wochenbriefing (briefings.py) ────────────────────────────────────────────

def briefing_config(settings=None):
    s = settings if settings is not None else db.get_settings()
    start = s.get('agent_briefing_start') or '07:00'
    return {
        'enabled':      s.get('agent_briefing_enabled', '1') == '1',
        'start':        start if _HHMM.fullmatch(start) else '07:00',
        'interval_min': 5,      # so oft wird geprüft, ob ein Briefing ansteht
    }


def validate_briefing(body):
    updates = {}
    if 'enabled' in body:
        updates['agent_briefing_enabled'] = '1' if body['enabled'] else '0'
    if 'start' in body:
        start = str(body['start'] or '').strip()
        if not _HHMM.fullmatch(start):
            return None, 'Tagesbeginn: Uhrzeit im Format HH:MM'
        updates['agent_briefing_start'] = start
    return updates, ''


def run_briefing(trigger='auto'):
    return briefings.run_agent(briefing_config()['start'], force=trigger == 'manual')


# `due`: steht jetzt etwas an? Nein = kein Lauf und kein Protokolleintrag, jeden Takt neu geprüft.
# `background`: im eigenen Thread — viele KI-Aufrufe dürfen die übrigen Agents nicht aufhalten.
AGENTS = {
    'dispatch': {
        'enabled_key':  'agent_dispatch_enabled',
        'config':       dispatch_config,
        'validate':     validate_dispatch,
        'run':          run_dispatch,
        # außerhalb des Betriebszeitfensters nicht; „Jetzt ausführen" umgeht es
        'due':          lambda cfg: window_state(cfg)['open'],
    },
    'briefing': {
        'enabled_key':  'agent_briefing_enabled',
        'config':       briefing_config,
        'validate':     validate_briefing,
        'run':          run_briefing,
        'due':          lambda cfg: bool(briefings.due_users(cfg['start'])),
        'background':   True,
    },
}


# ── Ausführung, Pause & Scheduler ────────────────────────────────────────────

def _after_run(agent_id, res, trigger):
    """Glockenhinweise und Fehlerserie/Pause nach einem Lauf. Die Pause gibt es nur bei
    „dispatch"; das Briefing versucht es je Benutzer ohnehin höchstens einmal am Tag."""
    if agent_id != 'dispatch':
        if res.get('failed'):
            _notify_errors(1, res.get('error') or 'Lauf fehlgeschlagen')
        return
    s   = db.get_settings()
    cfg = dispatch_config(s)
    if res.get('busy'):
        return
    if res.get('failed'):
        streak = cfg['fail_streak'] + 1
        updates = {'agent_dispatch_fail_streak': str(streak)}
        reason = res.get('error') or 'Lauf fehlgeschlagen'
        pause = cfg['enabled'] and cfg['pause_after'] and streak >= cfg['pause_after']
        if pause:
            updates['agent_dispatch_enabled'] = '0'
            updates['agent_dispatch_paused'] = reason[:300]
        db.set_settings(updates)
        if pause:
            _notify_errors(streak, f'pausiert nach {streak} Fehlläufen: {reason}'[:500])
        elif streak == 1:
            _notify_errors(1, reason)
        return
    if cfg['fail_streak']:
        db.set_settings({'agent_dispatch_fail_streak': '0'})
    if cfg['mode'] == 'direct':
        _notify_assigned(res.get('assigned') or {})
        if res.get('parked'):
            _notify_manual()
    if res.get('errors'):
        _notify_errors(res['errors'], res.get('error') or '')


def execute(agent_id, trigger='auto'):
    """Einen Lauf protokolliert ausführen. None, wenn für diesen Agent schon einer läuft."""
    lock = _run_locks.setdefault(agent_id, threading.Lock())
    if not lock.acquire(blocking=False):
        return None
    run_id = None
    try:
        run_id = db.start_agent_run(agent_id, trigger)
        res = AGENTS[agent_id]['run'](trigger)
    except Exception as e:
        res = {'error': f'{type(e).__name__}: {e}', 'failed': True}
        print(f'agent {agent_id}: {res["error"]}')
        if 'Wartungsmodus' in str(e):   # Rücksicherung läuft — kein Fehllauf
            res = {'error': 'Wartungsmodus', 'busy': True}
    finally:
        lock.release()
    if run_id:
        try:
            db.finish_agent_run(run_id, **{k: res.get(k, 0) for k in
                                           ('checked', 'placed', 'parked', 'skipped', 'errors')},
                                error=res.get('error', ''))
        except Exception as e:
            print(f'agent {agent_id}: Protokoll: {type(e).__name__}: {e}')
    try:
        _after_run(agent_id, res, trigger)
    except Exception as e:
        print(f'agent {agent_id}: Hinweise: {type(e).__name__}: {e}')
    return res


def resume(agent_id):
    """Pause aufheben („Fortsetzen"): Agent wieder aktiv, Fehlerserie zurückgesetzt."""
    if agent_id != 'dispatch':
        return
    db.set_settings({'agent_dispatch_enabled': '1', 'agent_dispatch_paused': '',
                     'agent_dispatch_fail_streak': '0'})
    _fails.pop(agent_id, None)


def run_async(agent_id, trigger='manual'):
    """„Jetzt ausführen": im Hintergrund starten. False, wenn schon ein Lauf aktiv ist."""
    lock = _run_locks.setdefault(agent_id, threading.Lock())
    if lock.locked():
        return False
    threading.Thread(target=execute, args=(agent_id, trigger), daemon=True,
                     name=f'agent-{agent_id}').start()
    return True


def is_running(agent_id):
    lock = _run_locks.get(agent_id)
    return bool(lock and lock.locked())


def start_scheduler():
    """Startet den Scheduler-Thread einmalig (gunicorn läuft mit 1 Worker)."""
    global _started
    if _started:
        return
    _started = True
    try:
        db.close_stale_agent_runs()
        db.stale_briefings()
    except Exception as e:
        print(f'agents: {type(e).__name__}: {e}')

    def _loop():
        last = {}   # {agent_id: monotonic des letzten Starts}
        purged = 0.0
        while True:
            time.sleep(_TICK_S)
            for agent_id, spec in AGENTS.items():
                try:
                    cfg = spec['config']()
                    if not cfg['enabled']:
                        _fails.pop(agent_id, None)
                        continue
                    wait = cfg['interval_min'] * 60 * min(2 ** _fails.get(agent_id, 0), _BACKOFF_MAX)
                    if agent_id in last and time.monotonic() - last[agent_id] < wait:
                        continue
                    # Jeden Takt neu geprüft, damit der Lauf direkt bei Fenster- bzw.
                    # Tagesbeginn startet.
                    if not spec['due'](cfg):
                        continue
                    last[agent_id] = time.monotonic()
                    if spec.get('background'):
                        run_async(agent_id, 'auto')
                        continue
                    res = execute(agent_id, 'auto')
                    if res is None or res.get('busy'):
                        continue
                    if res.get('failed'):
                        _fails[agent_id] = _fails.get(agent_id, 0) + 1
                    else:
                        _fails.pop(agent_id, None)
                except Exception as e:   # u. a. MaintenanceError — nächste Runde
                    print(f'agents {agent_id}: {type(e).__name__}: {e}')
            try:
                db.roll_schedule()   # neuer Tag: Liegengebliebenes neu einplanen (Issue #26)
            except Exception as e:
                print(f'agents roll_schedule: {type(e).__name__}: {e}')
            if time.monotonic() - purged > 6 * 3600:
                purged = time.monotonic()
                try:
                    db.purge_notices(30)
                except Exception:
                    pass

    threading.Thread(target=_loop, daemon=True, name='agents').start()
