# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Sicherung & Wiederherstellung der SQLite-DB.

Zwei Nutzer dieses Moduls:

1. Der `backup`-Compose-Service (`python backup.py`) — nächtlicher Dump.
2. Der Admin-Bereich der App (`admin.py`) — Sicherung auf Knopfdruck, Liste,
   Download und **Rücksicherung**.

Beide Wege nutzen die SQLite-Backup-API statt eines Dateikopierens: sie ist auch
bei laufendem WAL-Betrieb konsistent und lässt keine verwaisten `-wal`/`-shm`-
Dateien zurück.

`DATA_DIR` kommt aus `config` (dort aus der Env), damit App und Backup-Service
garantiert dieselbe Datenbank meinen. `db` wird bewusst **nicht** importiert —
der Nacht-Service soll schlank bleiben; das Schema-Nachziehen nach einer
Rücksicherung stößt der Aufrufer per `db.init_db()` an.

Env: DATA_DIR (Default /data im Image), BACKUP_HOUR (2), BACKUP_KEEP_DAYS (14),
     BACKUP_KEEP_MANUAL (10)
"""

import os
import re
import sqlite3
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote

from config import DATA_DIR, DB_PATH

BACKUP_DIR  = DATA_DIR / 'backups'
HOUR        = int(os.environ.get('BACKUP_HOUR', '2'))
KEEP_DAYS   = int(os.environ.get('BACKUP_KEEP_DAYS', '14'))
KEEP_MANUAL = int(os.environ.get('BACKUP_KEEP_MANUAL', '10'))

# Nachtlauf: dispatcher-JJJJ-MM-TT.db · benannt: dispatcher-<label>-JJJJ-MM-TT-HHMMSS.db
# Sekundengenau, damit zwei Rücksicherungen kurz hintereinander nicht dieselbe
# Sicherheitskopie überschreiben.
_AUTO_RE  = re.compile(r'^dispatcher-(\d{4}-\d{2}-\d{2})$')
_LABEL_RE = re.compile(r'^dispatcher-([a-z\-]+)-(\d{4}-\d{2}-\d{2}-\d{6})(?:-\d+)?$')

# Zwei gleichzeitige Rücksicherungen ausschließen
_restore_lock = threading.Lock()


class MaintenanceError(RuntimeError):
    """Die Datenbank ist gerade im Wartungsfenster (Rücksicherung) — Schreiben/Lesen
    aus fremden Threads ist gesperrt."""


class MaintenanceBusy(RuntimeError):
    """Wartungsfenster konnte nicht geöffnet werden (läuft schon, oder Anfragen hängen)."""


class _Maintenance:
    """Wartungsmodus für die Rücksicherung (Audit 2026-10, P2).

    Ablauf: `window()` weist neue Anfragen ab (503, `active`), wartet, bis laufende
    Anfragen durch sind, und sperrt dann `db.get_conn()` für alle **fremden** Threads
    (Hintergrundjobs: KI, HubSpot-Poller …) — nur der Restore-Thread selbst darf noch an
    die Datenbank. Ein älterer Hintergrundjob kann so nicht in den zurückgesicherten Stand
    schreiben. Ein Prozess-Zustand genügt, weil gunicorn genau einen Worker fährt."""

    def __init__(self):
        self._cond = threading.Condition()
        self.active = False
        self.db_locked = False
        self._owner = None
        self._inflight = 0

    # — Anfragen zählen (app.before_request / teardown_request) —
    def enter_request(self):
        with self._cond:
            if self.active and self._owner != threading.get_ident():
                return False
            self._inflight += 1
            return True

    def leave_request(self):
        with self._cond:
            self._inflight = max(0, self._inflight - 1)
            self._cond.notify_all()

    def blocks_db(self):
        return self.db_locked and self._owner != threading.get_ident()

    class _Window:
        def __init__(self, m, drain_timeout):
            self.m, self.drain_timeout = m, drain_timeout

        def __enter__(self):
            m = self.m
            with m._cond:
                if m.active:
                    raise MaintenanceBusy('Es läuft bereits eine Wartung.')
                m.active = True
                m._owner = threading.get_ident()
                # die Restore-Anfrage selbst zählt als 1
                ok = m._cond.wait_for(lambda: m._inflight <= 1, timeout=self.drain_timeout)
                if not ok:
                    m.active, m._owner = False, None
                    raise MaintenanceBusy('Es laufen noch andere Anfragen — bitte in '
                                          'einem Moment erneut versuchen.')
                m.db_locked = True
            return m

        def __exit__(self, *exc):
            with self.m._cond:
                self.m.db_locked = False
                self.m.active = False
                self.m._owner = None
            return False

    def window(self, drain_timeout=20):
        return self._Window(self, drain_timeout)


maintenance = _Maintenance()

# Tabellen, ohne die eine Datei keine Dispatcher-Datenbank ist
_PFLICHT_TABELLEN = ('tasks', 'users', 'settings', 'employees')


def _oeffne_lesend(pfad):
    """Kandidatendatei nur-lesend öffnen.

    `immutable=1` ist nötig, weil eine Datei im WAL-Modus (z.B. eine von Hand
    kopierte `dispatcher.db`) ohne ihre `-shm`-Datei sonst gar nicht aufgeht.
    Unsere eigenen Sicherungen sind vollständig geschrieben, ein Nebenläufigkeits-
    Risiko besteht hier nicht.
    """
    return sqlite3.connect(f'file:{quote(str(pfad))}?mode=ro&immutable=1', uri=True)


def make_backup(label=''):
    """Sicherung anlegen und den erzeugten Pfad zurückgeben.

    `label=''` → Tagesstand des Nachtlaufs (ein Stand je Tag, wird überschrieben).
    Sonst ein eigener Stand je Sekunde, z.B. label='manuell' / 'vor-restore'.
    """
    if not DB_PATH.exists():
        print('backup: keine Datenbank gefunden — übersprungen', flush=True)
        return None
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    if label:
        stamp  = f'{datetime.now():%Y-%m-%d-%H%M%S}'
        target = BACKUP_DIR / f'dispatcher-{label}-{stamp}.db'
        # Zwei Sicherungen in derselben Sekunde dürfen sich nicht überschreiben —
        # gerade die Vor-Restore-Kopie ist die wertvollste Datei im Verzeichnis.
        n = 2
        while target.exists():
            target = BACKUP_DIR / f'dispatcher-{label}-{stamp}-{n}.db'
            n += 1
    else:
        target = BACKUP_DIR / f'dispatcher-{datetime.now():%Y-%m-%d}.db'
    src = sqlite3.connect(str(DB_PATH))
    dst = sqlite3.connect(str(target))
    try:
        with dst:
            src.backup(dst)
        # Die Kopie erbt journal_mode=WAL aus dem Header der Quelle. Eine WAL-Datei
        # lässt sich ohne ihre -shm-Datei nicht nur-lesend öffnen — für eine
        # Sicherung, die kopiert, geprüft und weitergereicht wird, ist das hinderlich.
        # Also auf eine gewöhnliche Journal-Datei zurückstellen; wir sind hier der
        # einzige Schreiber.
        dst.execute('PRAGMA journal_mode=DELETE')
    finally:
        src.close()
        dst.close()
    # Beidateien der kurzzeitigen WAL-Phase entfernen — im Sicherungsordner soll
    # ausschließlich die .db-Datei liegen
    for endung in ('-wal', '-shm'):
        rest = Path(str(target) + endung)
        if rest.exists():
            rest.unlink()
    print(f'backup: {target.name} erstellt ({target.stat().st_size // 1024} KB)', flush=True)
    _prune()
    return target


def _kind(stem):
    """'auto' / '<label>' / None (= fremde Datei, nie anfassen)."""
    if _AUTO_RE.match(stem):
        return 'auto'
    m = _LABEL_RE.match(stem)
    return m.group(1) if m else None


def list_backups():
    """Alle Sicherungen, neueste zuerst."""
    if not BACKUP_DIR.exists():
        return []
    out = []
    for f in BACKUP_DIR.glob('dispatcher-*.db'):
        kind = _kind(f.stem)
        if not kind:
            continue
        st = f.stat()
        out.append({
            'name':    f.name,
            'size':    st.st_size,
            'created': datetime.fromtimestamp(st.st_mtime).isoformat(timespec='seconds'),
            'kind':    kind,
        })
    out.sort(key=lambda b: b['created'], reverse=True)
    return out


def _prune():
    """Tagesstände nach Alter, benannte Sicherungen nach Anzahl je Label.

    Bewusst zwei Regeln: eine Vor-Restore-Kopie ist die wertvollste Datei im
    Verzeichnis und darf nicht nach KEEP_DAYS verschwinden, nur weil niemand das
    System angefasst hat. Dateien, die zu keinem Muster passen, bleiben unberührt.
    """
    cutoff = datetime.now() - timedelta(days=KEEP_DAYS)
    nach_label = {}
    for f in sorted(BACKUP_DIR.glob('dispatcher-*.db')):
        kind = _kind(f.stem)
        if kind is None:
            continue
        if kind == 'auto':
            stamp = datetime.strptime(f.stem, 'dispatcher-%Y-%m-%d')
            if stamp < cutoff:
                f.unlink()
                print(f'backup: {f.name} gelöscht (älter als {KEEP_DAYS} Tage)', flush=True)
        else:
            nach_label.setdefault(kind, []).append(f)

    for kind, dateien in nach_label.items():
        dateien.sort(key=lambda f: f.name, reverse=True)   # Name = Zeitstempel
        for f in dateien[max(0, KEEP_MANUAL):]:
            f.unlink()
            print(f'backup: {f.name} gelöscht (mehr als {KEEP_MANUAL} × „{kind}")', flush=True)


def pruefe_sicherung(pfad):
    """Kandidat prüfen, bevor die laufende DB angefasst wird.

    Wirft ValueError mit einem Text, der dem Admin direkt angezeigt wird.
    """
    pfad = Path(pfad)
    if not pfad.exists() or pfad.stat().st_size == 0:
        raise ValueError('Die Datei ist leer oder nicht lesbar.')
    try:
        conn = _oeffne_lesend(pfad)
    except sqlite3.Error:
        raise ValueError('Die Datei ist keine SQLite-Datenbank.')
    try:
        try:
            ergebnis = conn.execute('PRAGMA integrity_check').fetchone()
        except sqlite3.DatabaseError:
            raise ValueError('Die Datei ist keine SQLite-Datenbank.')
        if not ergebnis or ergebnis[0] != 'ok':
            raise ValueError('Die Sicherung ist beschädigt (integrity_check fehlgeschlagen).')

        vorhanden = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        fehlt = [t for t in _PFLICHT_TABELLEN if t not in vorhanden]
        if fehlt:
            raise ValueError('Die Datei ist keine Plan-and-Dispatch-Datenbank '
                             f'(es fehlen: {", ".join(fehlt)}).')

        admins = conn.execute('SELECT COUNT(*) FROM users WHERE is_admin=1').fetchone()[0]
        if not admins:
            raise ValueError('Die Sicherung enthält keinen Administrator — nach dem '
                             'Zurücksichern käme niemand mehr in die App.')
    finally:
        conn.close()
    return True


def restore_from(pfad, versuche=3):
    """Sicherung in die laufende Datenbank zurückspielen.

    Kopiert über die SQLite-Backup-API **in** die bestehende Datei hinein statt
    sie zu ersetzen: das Ziel wird dabei vollständig überschrieben, ohne dass
    offene Verbindungen oder `-wal`/`-shm`-Reste stören. Der Aufrufer muss danach
    `db.init_db()` aufrufen (WAL-Pragma, Schema-Migration, Seeds).
    """
    pfad = Path(pfad)
    with _restore_lock:
        for versuch in range(1, versuche + 1):
            src = _oeffne_lesend(pfad)
            dst = sqlite3.connect(str(DB_PATH), timeout=30)
            try:
                with dst:
                    src.backup(dst)
                print(f'backup: Rücksicherung aus {pfad.name} abgeschlossen', flush=True)
                return True
            except sqlite3.OperationalError:
                if versuch == versuche:
                    raise
            finally:
                src.close()
                dst.close()
            time.sleep(2)   # erst nach dem Schließen warten, dann neu versuchen


def _offsite_nachholen(pfad):
    """Nach jeder Nacht-Sicherung an den externen Speicher übertragen (wenn eingerichtet).
    Ein Fehler dort darf den Nacht-Job nie beenden — er steht im Admin-Bereich."""
    if not pfad:
        return
    try:
        import offsite
        offsite.push_if_enabled(pfad)
    except Exception as e:   # noqa: BLE001
        print(f'backup: externe Kopie fehlgeschlagen ({type(e).__name__}: {e})', flush=True)


def _seconds_until_next_run():
    now = datetime.now()
    target = now.replace(hour=HOUR, minute=0, second=0, microsecond=0)
    if now >= target:
        target += timedelta(days=1)
    return (target - now).total_seconds()


if __name__ == '__main__':
    # Beim Start nachholen, falls das heutige Backup fehlt (Server lief um BACKUP_HOUR nicht)
    today_file = BACKUP_DIR / f'dispatcher-{datetime.now():%Y-%m-%d}.db'
    if not today_file.exists():
        _offsite_nachholen(make_backup())
    while True:
        time.sleep(_seconds_until_next_run())
        _pfad = make_backup()
        _offsite_nachholen(_pfad)
