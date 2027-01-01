# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
import json
import math
import re
import sqlite3
import threading
import uuid
import backup as _backup
import config
from datetime import date, datetime, timedelta
from config import (DATA_DIR, DB_PATH, ROLES, ROLE_EMAILS, TASK_TYPES, AI_DEFAULTS,
                    ADMIN_USER, ADMIN_PASSWORD, ESTIMATE_GUIDE_SEED, PARTICIPANTS,
                    OUTLOOK_DOMAIN_BLOCKLIST_SEED, MILESTONE_TEMPLATE_SEED,
                    MILESTONE_TEMPLATE_SEED_EN)


def get_conn():
    # Wartungsfenster (Rücksicherung): Hintergrundthreads dürfen nicht in den
    # zurückgesicherten Stand schreiben — nur der Restore-Thread selbst kommt durch.
    if _backup.maintenance.blocks_db():
        raise _backup.MaintenanceError('Wartungsmodus — Datenbank vorübergehend gesperrt')
    DB_PATH.parent.mkdir(exist_ok=True)
    # timeout/busy_timeout: WAL serialisiert Schreiber weiterhin. Mit den parallelen
    # Analyse-Threads des Auto-Dispatch, den Hintergrund-Threads (Rechtschreibung,
    # Meilenstein) und weiteren Benutzern ist der sqlite3-Default von 5 s erreichbar —
    # der Fehler taucht dann als rätselhafter Einzelfehler in einer Zeile auf.
    conn = sqlite3.connect(str(DB_PATH), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA busy_timeout=30000')
    return conn


# Anschrift und Kontaktkanäle direkt am Kunden (der Normalfall: eine Adresse).
# address2 = Adresszusatz (c/o, Suite, Postfach …), state = Bundesland/Region/County/
# US-State — bewusst generische Zusatzfelder statt länderabhängigem Layout, decken DE/AT/CH
# (leer), GB (County) und US (State) gleichermaßen ab. Dieselben zwei Spalten liegen auch
# auf customer_addresses (s.u. in _migrate).
_CUSTOMER_ADDRESS_FIELDS = ('street', 'address2', 'zip', 'city', 'state', 'country',
                            'phone', 'email', 'website')

# Berechtigungen v2 (v2.170) — s. docs/dev/auth.md. Zuweisungsrechte eines Mitglieds:
# aus dem Eingang nehmen, von Teamkollegen nehmen, an Teamkollegen abgeben, von
# Mitarbeitern anderer Teams nehmen, an Mitarbeiter anderer Teams abgeben.
ASSIGN_RIGHTS = ('take_inbox', 'take_team', 'give_team', 'take_other', 'give_other')
# Sichtbarkeitsstufen: nur eigene · eigenes Team · eigenes Team + ausgewählte · alle.
VIS_SCOPES = ('self', 'team', 'teams', 'all')


def _migrate(conn):
    """Add columns introduced after initial schema without breaking existing data."""
    existing = {row[1] for row in conn.execute("PRAGMA table_info(tasks)").fetchall()}
    additions = [
        # Vorheriger Status, solange das Projekt pausiert ist ('' = nicht durch Pause
        # zurückgestellt; set_project_status, Issue #16)
        ('paused_status',          "TEXT DEFAULT ''"),
        # Restaufwand (Issue #21): vom Bearbeiter korrigierter Wert in Stunden; NULL = abgeleitet
        # (Aufwand − Ist, nie negativ). Rechnung in task_figures().
        ('remaining_hours',        "REAL"),
        # Wiederkehrende Aufgabe (series.py): Termine in task_occurrences; due_date, remaining_hours
        # und bei mitlaufendem Budget estimated_hours führt dann die Serie. Schreibt nur series.py.
        ('recurring',              "INTEGER DEFAULT 0"),
        # Budgetklärung (ADR 0002, Issue #22): Ad-hoc-Aufgabe = sofort buchbar ohne Budget;
        # umgebuchte Stunden (+ herein, − hinaus) und davon aus dem Projektbudget genommene
        # (zählen dort als verteilt). Schreibt nur resolve_clarification.
        ('adhoc',                  "INTEGER DEFAULT 0"),
        ('budget_moved_hours',     "REAL DEFAULT 0"),
        ('budget_moved_project_hours', "REAL DEFAULT 0"),
        # Verknüpfung über IDs (ADR 0001, Issue #15): Quelle der Zuordnung. Die Namensfelder
        # customer/project bleiben als Anzeige und für Schnittstellen; link_task_ids setzt
        # die IDs beim Eingang (nur bei eindeutigem Namen), Umbenennen zieht Namen per ID nach.
        ('customer_id',            "TEXT DEFAULT ''"),
        ('project_id',             "TEXT DEFAULT ''"),
        ('ticket_id',              "TEXT DEFAULT ''"),
        ('structured_description', "TEXT DEFAULT ''"),
        ('participants',           "TEXT DEFAULT ''"),
        ('due_extensions',         "INTEGER DEFAULT 0"),
        ('sort_order',             "INTEGER DEFAULT 0"),
        ('next_step',              "TEXT DEFAULT ''"),
        ('task_type',              "TEXT DEFAULT ''"),
        ('milestone_id',           "TEXT DEFAULT ''"),
        ('waiting_for_customer',   "INTEGER DEFAULT 0"),
        ('source_closed',          "INTEGER DEFAULT 0"),
        ('followup_date',          "TEXT DEFAULT ''"),
        ('estimated_hours',        "REAL DEFAULT 0"),
        ('manual_planning',        "INTEGER DEFAULT 0"),
        ('archived',               "INTEGER DEFAULT 0"),
        ('created_by',             "TEXT DEFAULT ''"),   # wer hat angelegt (User/Quelle)
        ('created_via',            "TEXT DEFAULT ''"),   # config.CREATED_VIA: manuell|app|excel-import|erp|hubspot|outlook|mcp|ki-text ('' = Altdaten)
        ('parent_task_id',         "TEXT DEFAULT ''"),   # '' = Top-Level, sonst ID der Hauptaufgabe (Unteraufgabe)
        ('contact_id',             "TEXT DEFAULT ''"),   # Ansprechpartner der Aufgabe (contacts.id desselben Kunden); '' = Projekt-/Hauptansprechpartner
        # Budgetfreigabe (Regelwerk: apply_budget_rules / set_budget_release) — nur Hauptaufgaben
        ('budget_released',        "INTEGER DEFAULT 0"),
        ('budget_approved_hours',  "REAL DEFAULT 0"),    # freigegebene Stunden; < estimated_hours = offene Erweiterung
        ('budget_project_hours',   "REAL DEFAULT 0"),    # davon aus dem Projektbudget gedeckt
        ('budget_release_source',  "TEXT DEFAULT ''"),   # project (automatisch) | user | legacy (Bestand vor der Einführung)
        ('budget_released_by',     "TEXT DEFAULT ''"),
        ('budget_released_by_id',  "TEXT DEFAULT ''"),
        ('budget_released_at',     "TEXT DEFAULT ''"),
        ('change_request',         "INTEGER DEFAULT 0"), # 1 = Neuanforderung: nicht im ursprünglichen Projekt-Scope
    ]
    for col, definition in additions:
        if col not in existing:
            conn.execute(f'ALTER TABLE tasks ADD COLUMN {col} {definition}')
    if 'budget_released' not in existing:
        # Einmalig: Bestandsaufgaben gelten als freigegeben; die eines Projekts zählen als
        # aus dem Projektbudget verteilt.
        conn.execute("UPDATE tasks SET budget_released=1, budget_release_source='legacy', "
                     "budget_approved_hours=COALESCE(estimated_hours,0), "
                     "budget_project_hours=CASE WHEN COALESCE(customer,'')<>'' AND COALESCE(project,'')<>'' "
                     "THEN COALESCE(estimated_hours,0) ELSE 0 END "
                     "WHERE COALESCE(parent_task_id,'')=''")
    # budget_history: neben Stundenänderungen (kind='') auch Freigabe-Vorgänge und
    # Änderungen am Projektbudget (project_id statt task_id)
    bh_cols = {row[1] for row in conn.execute("PRAGMA table_info(budget_history)").fetchall()}
    for col in ('kind', 'user_id', 'project_id', 'note'):
        if bh_cols and col not in bh_cols:
            conn.execute(f"ALTER TABLE budget_history ADD COLUMN {col} TEXT DEFAULT ''")
    # activity.kind: 'budget' = Budgetvorgang (Filter in der Aufgabenhistorie)
    act_cols = {row[1] for row in conn.execute("PRAGMA table_info(activity)").fetchall()}
    if act_cols and 'kind' not in act_cols:
        conn.execute("ALTER TABLE activity ADD COLUMN kind TEXT DEFAULT ''")
    # projects.budget_hours: freigegebenes Gesamtbudget in Stunden; NULL = nicht gefüllt
    proj_cols = {row[1] for row in conn.execute("PRAGMA table_info(projects)").fetchall()}
    if proj_cols and 'budget_hours' not in proj_cols:
        conn.execute("ALTER TABLE projects ADD COLUMN budget_hours REAL")
    # Rename status value
    conn.execute("UPDATE tasks SET status = 'Zurückgestellt' WHERE status = 'Blockiert'")

    # customers.color / customer_number (Mapping zum ERP/CRM)
    cust_cols = {row[1] for row in conn.execute("PRAGMA table_info(customers)").fetchall()}
    # customers.kind (ADR 0001): Auftraggeber extern (Kunde) | intern (Abteilung)
    if 'kind' not in cust_cols:
        conn.execute("ALTER TABLE customers ADD COLUMN kind TEXT DEFAULT 'external'")
    if 'color' not in cust_cols:
        conn.execute("ALTER TABLE customers ADD COLUMN color TEXT DEFAULT ''")
    if 'customer_number' not in cust_cols:
        conn.execute("ALTER TABLE customers ADD COLUMN customer_number TEXT DEFAULT ''")
    # customers.external_id/external_source: generischer Fremdschlüssel analog zu
    # customer_addresses/contacts — nötig, weil customer_number ERP-spezifisch ist
    # (keine Eindeutigkeit, kein Format) und eine zweite Quelle (HubSpot) einen
    # eigenen, kollisionsfreien Schlüssel braucht. HubSpot-Firmen bekommen
    # external_id='hubspot:<id>', external_source='hubspot'; customer_number bleibt
    # für sie leer. Bewusst KEIN Constraint auf customer_number selbst — nachträglich
    # auf eine von Hand befüllte Spalte ein UNIQUE zu legen kann an Bestandsdubletten
    # scheitern; die Governance (customer_master_system) wirkt ohnehin nur vorwärts.
    if 'external_id' not in cust_cols:
        conn.execute("ALTER TABLE customers ADD COLUMN external_id TEXT DEFAULT ''")
    if 'external_source' not in cust_cols:
        conn.execute("ALTER TABLE customers ADD COLUMN external_source TEXT DEFAULT ''")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_customers_ext ON customers(external_id) WHERE external_id != ''")
    # customers.email_domains — kommagetrennte Mail-Domains des Kunden (Outlook-Add-in:
    # Absenderadresse → Kunde). Kleingeschrieben, ohne „www.", global eindeutig
    # (durchgesetzt in set_customer_domains, nicht per DB-Constraint).
    if 'email_domains' not in cust_cols:
        conn.execute("ALTER TABLE customers ADD COLUMN email_domains TEXT DEFAULT ''")
    # Haupt-/Rechnungsanschrift und Kontaktkanäle des Kunden. Weitere Adressen (Lieferung,
    # Standorte …) liegen in customer_addresses, Ansprechpartner in contacts.
    for col in _CUSTOMER_ADDRESS_FIELDS:
        if col not in cust_cols:
            conn.execute(f"ALTER TABLE customers ADD COLUMN {col} TEXT DEFAULT ''")
    # customer_addresses.address2 / state (gleiche Erweiterung wie oben bei customers;
    # die Tabelle existiert bei Bestandsinstallationen bereits ohne diese Spalten)
    addr_cols = {row[1] for row in conn.execute("PRAGMA table_info(customer_addresses)").fetchall()}
    for col in ('address2', 'state'):
        if addr_cols and col not in addr_cols:
            conn.execute(f"ALTER TABLE customer_addresses ADD COLUMN {col} TEXT DEFAULT ''")

    # milestones.description
    ms_cols = {row[1] for row in conn.execute("PRAGMA table_info(milestones)").fetchall()}
    if 'description' not in ms_cols:
        conn.execute("ALTER TABLE milestones ADD COLUMN description TEXT DEFAULT ''")
    # milestones.ai_keywords (Stichwörter/Prompt fürs KI-Meilenstein-Matching,
    # getrennt von der menschenlesbaren description)
    if 'ai_keywords' not in ms_cols:
        conn.execute("ALTER TABLE milestones ADD COLUMN ai_keywords TEXT DEFAULT ''")
    # milestones.golive_offset_weeks — Wochen VOR dem Go-Live (negativ = danach);
    # NULL = Termin wird nicht aus dem Go-Live abgeleitet (golive_plan).
    if 'golive_offset_weeks' not in ms_cols:
        conn.execute("ALTER TABLE milestones ADD COLUMN golive_offset_weeks INTEGER")
    # milestones.baseline_due — eingefrorener Termin des Basisplans (set_project_baseline)
    if 'baseline_due' not in ms_cols:
        conn.execute("ALTER TABLE milestones ADD COLUMN baseline_due TEXT DEFAULT ''")

    # projects.owner_role (verantwortlicher Mitarbeiter je Projekt, referenziert
    # employees.role; '' = kein Owner)
    proj_cols = {row[1] for row in conn.execute("PRAGMA table_info(projects)").fetchall()}
    if 'owner_role' not in proj_cols:
        conn.execute("ALTER TABLE projects ADD COLUMN owner_role TEXT DEFAULT ''")
    # projects.contact_id (Ansprechpartner des Projekts, referenziert contacts.id desselben
    # Kunden; '' = keiner → im Zweifel gilt der Hauptansprechpartner des Kunden)
    if 'contact_id' not in proj_cols:
        conn.execute("ALTER TABLE projects ADD COLUMN contact_id TEXT DEFAULT ''")
    # projects.done (0/1) — Status offen/erledigt. Setzen auf 1 zwingt alle noch
    # offenen Aufgaben des Projekts auf Erledigt (complete_project_tasks);
    # wieder öffnen (1→0) rührt Aufgaben nicht an.
    if 'done' not in proj_cols:
        conn.execute("ALTER TABLE projects ADD COLUMN done INTEGER DEFAULT 0")
    # projects.done_at (Zeitpunkt des Abschlusses, ISO; '' = offen). Grundlage für die
    # automatische Archivierung erledigter Projektaufgaben nach 8 Wochen
    # (archive_done_project_tasks). Bereits erledigte Bestandsprojekte starten ihre Frist
    # beim Upgrade.
    if 'done_at' not in proj_cols:
        conn.execute("ALTER TABLE projects ADD COLUMN done_at TEXT DEFAULT ''")
        conn.execute("UPDATE projects SET done_at=? WHERE done=1", (datetime.now().isoformat(),))
    # projects.status (Issue #16): planned | active | paused | closed. `done` bleibt als
    # Spiegel (done=1 ⇔ closed) für Alt-Clients, Exporte und die 8-Wochen-Archivierung.
    if 'status' not in proj_cols:
        conn.execute("ALTER TABLE projects ADD COLUMN status TEXT DEFAULT 'active'")
        conn.execute("UPDATE projects SET status = CASE WHEN done=1 THEN 'closed' ELSE 'active' END")
    # projects.go_live_wish (Wunschtermin des Kunden) / go_live (geplant, verbindlich),
    # ISO-Datum oder ''. Bezugstermin für Fristen/Risiko = go_live, sonst go_live_wish.
    # baseline_go_live/baseline_set_at = eingefrorener Basisplan (Abweichung „+n AT");
    # golive_alert = zuletzt gemeldeter Ampelstand (Watcher meldet nur den Sprung auf Rot).
    for col in ('go_live_wish', 'go_live', 'baseline_go_live', 'baseline_set_at', 'golive_alert'):
        if col not in proj_cols:
            conn.execute(f"ALTER TABLE projects ADD COLUMN {col} TEXT DEFAULT ''")

    # employees.team_id / location_id / erp_username
    emp_cols = {row[1] for row in conn.execute("PRAGMA table_info(employees)").fetchall()}
    for col in ('team_id', 'location_id', 'erp_username'):
        if col not in emp_cols:
            conn.execute(f"ALTER TABLE employees ADD COLUMN {col} TEXT DEFAULT ''")
    # employees.weekly_hours + buffer_pct (Kapazität und Planungspuffer für die Auslastungssicht)
    if 'weekly_hours' not in emp_cols:
        conn.execute("ALTER TABLE employees ADD COLUMN weekly_hours REAL DEFAULT 0")
    if 'buffer_pct' not in emp_cols:
        conn.execute("ALTER TABLE employees ADD COLUMN buffer_pct REAL DEFAULT 0")
    # employees.skill_tags (strukturierte Schlagworte für den Dispatch-Vorfilter)
    if 'skill_tags' not in emp_cols:
        conn.execute("ALTER TABLE employees ADD COLUMN skill_tags TEXT DEFAULT ''")
    # employees.work_days — an welchen Wochentagen die Wochenstunden anfallen.
    # Kommagetrennte ISO-Wochentage (1=Montag … 7=Sonntag). LEER BEDEUTET Mo–Fr:
    # damit rechnet jede Bestandsinstallation nach dem Upgrade exakt wie vorher.
    # weekly_hours sagt WIE VIEL pro Woche, work_days sagt AN WELCHEN TAGEN.
    if 'work_days' not in emp_cols:
        conn.execute("ALTER TABLE employees ADD COLUMN work_days TEXT DEFAULT ''")
    # employees.work_start / work_end — Arbeitszeit 'HH:MM'. Leer = Standardfenster des
    # Agenten (Setting agent_dispatch_window_*). Nur das Betriebszeitfenster des
    # Hintergrund-Agenten nutzt sie; die Kapazitätsrechnung bleibt tagesgenau.
    for col in ('work_start', 'work_end'):
        if col not in emp_cols:
            conn.execute(f"ALTER TABLE employees ADD COLUMN {col} TEXT DEFAULT ''")
    # agent_runs.errors — übersprungene fehlerhafte Datensätze je Lauf
    try:
        ar_cols = {row[1] for row in conn.execute("PRAGMA table_info(agent_runs)").fetchall()}
        if ar_cols and 'errors' not in ar_cols:
            conn.execute("ALTER TABLE agent_runs ADD COLUMN errors INTEGER DEFAULT 0")
    except Exception:
        pass

    # comments.username (Autor der Notiz)
    com_cols = {row[1] for row in conn.execute("PRAGMA table_info(comments)").fetchall()}
    if 'username' not in com_cols:
        conn.execute("ALTER TABLE comments ADD COLUMN username TEXT DEFAULT ''")
    # comments.user_id (seit v2.155): Eigentum lief bisher über den veränderlichen
    # Anzeigenamen — nach einer Umbenennung durch den Admin verlor der Ersteller
    # die Löschrechte, ein neues Konto mit dem alten Namen bekam sie stattdessen
    # (Audit 2026-10). Einmaliges Backfill nur über einen EXAKTEN, EINDEUTIGEN
    # Namenstreffer; bei Mehrdeutigkeit/keinem Treffer bleibt die Zeile leer —
    # sie gehört dann niemandem mehr persönlich, nur noch Admins können sie löschen.
    if com_cols and 'user_id' not in com_cols:
        conn.execute("ALTER TABLE comments ADD COLUMN user_id TEXT DEFAULT ''")
        conn.execute('''
            UPDATE comments SET user_id = (
                SELECT u.id FROM users u WHERE u.username = comments.username COLLATE NOCASE
            ) WHERE comments.username != '' AND (
                SELECT COUNT(*) FROM users u2 WHERE u2.username = comments.username COLLATE NOCASE
            ) = 1
        ''')

    # time_entries.text (Leistungstext, optional per KI ausformuliert)
    te_cols = {row[1] for row in conn.execute("PRAGMA table_info(time_entries)").fetchall()}
    if te_cols and 'text' not in te_cols:
        conn.execute("ALTER TABLE time_entries ADD COLUMN text TEXT DEFAULT ''")
    # time_entries.over_budget_reason (Pflicht-Begründung bei Budgetüberschreitung;
    # nachträglich nur durch Admins änderbar — Durchsetzung in routes.py)
    if te_cols and 'over_budget_reason' not in te_cols:
        conn.execute("ALTER TABLE time_entries ADD COLUMN over_budget_reason TEXT DEFAULT ''")
    # time_entries.user_id (seit v2.155) — dieselbe Begründung wie comments.user_id
    # oben: Eigentum über username brach bei Umbenennung (Audit 2026-10).
    if te_cols and 'user_id' not in te_cols:
        conn.execute("ALTER TABLE time_entries ADD COLUMN user_id TEXT DEFAULT ''")
        conn.execute('''
            UPDATE time_entries SET user_id = (
                SELECT u.id FROM users u WHERE u.username = time_entries.username COLLATE NOCASE
            ) WHERE time_entries.username != '' AND (
                SELECT COUNT(*) FROM users u2 WHERE u2.username = time_entries.username COLLATE NOCASE
            ) = 1
        ''')

    # time_entries.review_* / split_of (seit v2.163): Freigabe der Überbuchungs-Begründung
    # durch den Projekt-Owner. review_status: '' = keine Prüfung nötig | 'open' | 'approved'
    # | 'warranty' | 'split'. Nie über den Nutzer-Schreibpfad (_normalize_time_entry) änderbar.
    for col in ('review_status', 'review_ai_verdict', 'review_ai_comment',
                'review_by', 'review_at', 'split_of'):
        if te_cols and col not in te_cols:
            conn.execute(f"ALTER TABLE time_entries ADD COLUMN {col} TEXT DEFAULT ''")

    # teams.logo (kleines Logo als data-URL; Anzeige im Aufgabendialog statt Teamname)
    team_cols = {row[1] for row in conn.execute("PRAGMA table_info(teams)").fetchall()}
    if team_cols and 'logo' not in team_cols:
        conn.execute("ALTER TABLE teams ADD COLUMN logo TEXT DEFAULT ''")

    # Farben: Mitarbeiter/Team/Standort (Spaltenfarbe: Mitarbeiter → Team → Grau)
    emp_cols = {row[1] for row in conn.execute("PRAGMA table_info(employees)").fetchall()}
    if emp_cols and 'color' not in emp_cols:
        conn.execute("ALTER TABLE employees ADD COLUMN color TEXT DEFAULT ''")
    if team_cols and 'color' not in team_cols:
        conn.execute("ALTER TABLE teams ADD COLUMN color TEXT DEFAULT ''")
    loc_cols = {row[1] for row in conn.execute("PRAGMA table_info(locations)").fetchall()}
    if loc_cols and 'color' not in loc_cols:
        conn.execute("ALTER TABLE locations ADD COLUMN color TEXT DEFAULT ''")
    if loc_cols and 'logo' not in loc_cols:
        conn.execute("ALTER TABLE locations ADD COLUMN logo TEXT DEFAULT ''")

    # users.must_change_password (bei Admin-vergebenen Passwörtern)
    user_cols = {row[1] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
    if user_cols and 'must_change_password' not in user_cols:
        conn.execute("ALTER TABLE users ADD COLUMN must_change_password INTEGER DEFAULT 0")
    # users.employee_role (Verknüpfung Benutzer ↔ Mitarbeiter-Spalte, für „Meine Aufgaben")
    if user_cols and 'employee_role' not in user_cols:
        conn.execute("ALTER TABLE users ADD COLUMN employee_role TEXT DEFAULT ''")
    # Sichtbarkeits-Berechtigungen: kommagetrennte Team-/Standort-IDs
    # (beide leer = Benutzer sieht alles; Admins sehen immer alles)
    if user_cols and 'visible_teams' not in user_cols:
        conn.execute("ALTER TABLE users ADD COLUMN visible_teams TEXT DEFAULT ''")
    if user_cols and 'visible_locations' not in user_cols:
        conn.execute("ALTER TABLE users ADD COLUMN visible_locations TEXT DEFAULT ''")
    # Fremdeinträge-Berechtigung, getrennt für App und Web-Client
    # (1 = darf andere Mitarbeiter sehen/filtern wie bisher; 0 = nur eigene
    # Aufgaben + Eingang; ergänzt visible_teams/locations, das Strengere gewinnt).
    # Default 1 = bisheriges Verhalten für Bestandsbenutzer.
    if user_cols and 'app_see_foreign' not in user_cols:
        conn.execute("ALTER TABLE users ADD COLUMN app_see_foreign INTEGER DEFAULT 1")
    if user_cols and 'web_see_foreign' not in user_cols:
        conn.execute("ALTER TABLE users ADD COLUMN web_see_foreign INTEGER DEFAULT 1")
    # users.language (Systemsprache pro Benutzer; Default 'en' für neue Benutzer /
    # neuen Container). Beim Upgrade eines Bestands-Containers behalten vorhandene
    # Benutzer einmalig 'de', damit das eingespielte deutsche Team nicht plötzlich
    # Englisch sieht — greift nur, wenn die Spalte neu hinzukommt und schon Benutzer
    # existieren (bei Erstinstallation gibt es hier noch keine Zeilen).
    if user_cols and 'language' not in user_cols:
        conn.execute("ALTER TABLE users ADD COLUMN language TEXT DEFAULT 'en'")
        conn.execute("UPDATE users SET language='de'")
    # Stammdaten-Pflege-Berechtigung: Nicht-Admins dürfen Stammdaten (Kunden,
    # Aufgabentypen, Beteiligte, Projekte + Meilensteine) nur bearbeiten, wenn
    # gesetzt. Admins dürfen immer. Default 0 = muss vom Admin erteilt werden.
    if user_cols and 'may_edit_master_data' not in user_cols:
        conn.execute("ALTER TABLE users ADD COLUMN may_edit_master_data INTEGER DEFAULT 0")
    # Leichtgewichtige Zusatzrechte (v2.163), je ein Häkchen; Admins haben sie implizit.
    # may_plan = Planer (KI-/Auto-Dispatch, Planer-Hinweise, für andere planen),
    # read_only = nur lesen (außer eigene Zeiten/Kommentare), may_delete_tasks = Aufgaben löschen.
    # Default 0 = bisheriges Verhalten (KI-Dispatch ausgenommen, s. CHANGELOG v2.163).
    # may_birdview = Birdview-Übersicht (Management-Gesamtüberblick, unternehmensweit).
    for col in ('may_plan', 'read_only', 'may_delete_tasks', 'may_birdview'):
        if user_cols and col not in user_cols:
            conn.execute(f"ALTER TABLE users ADD COLUMN {col} INTEGER DEFAULT 0")
    # Team-Sichtbarkeit + Umverteilungssperre (v2.163):
    # teams.visible_teams = Komma-IDs der Teams, die Mitglieder dieses Teams zusätzlich
    # zum eigenen sehen (leer = alle); teams/employees.no_reassign = Mitglieder bzw. der
    # Mitarbeiter dürfen Aufgaben nur sich selbst oder dem Eingang zuweisen.
    team_cols = {row[1] for row in conn.execute("PRAGMA table_info(teams)").fetchall()}
    if team_cols and 'visible_teams' not in team_cols:
        conn.execute("ALTER TABLE teams ADD COLUMN visible_teams TEXT DEFAULT ''")
    if team_cols and 'no_reassign' not in team_cols:
        conn.execute("ALTER TABLE teams ADD COLUMN no_reassign INTEGER DEFAULT 0")
    emp_cols = {row[1] for row in conn.execute("PRAGMA table_info(employees)").fetchall()}
    if emp_cols and 'no_reassign' not in emp_cols:
        conn.execute("ALTER TABLE employees ADD COLUMN no_reassign INTEGER DEFAULT 0")
    # Berechtigungen v2 (v2.170): Sichtbarkeitsstufe + fünf Zuweisungsrechte, am Team als
    # Standard, am Benutzer optional abweichend. vis_scope: '' (Team: alle / Benutzer: wie
    # Team) | self | team | teams | all. Zuweisungsrechte Standard 1 = bisheriges Verhalten.
    # Die alten Spalten (no_reassign, *_see_foreign) bleiben stehen, werden aber nach der
    # Einmal-Migration (_migrate_perm_v2) nicht mehr ausgewertet.
    team_cols = {row[1] for row in conn.execute("PRAGMA table_info(teams)").fetchall()}
    if team_cols and 'vis_scope' not in team_cols:
        conn.execute("ALTER TABLE teams ADD COLUMN vis_scope TEXT DEFAULT ''")
    for col in ASSIGN_RIGHTS:
        if team_cols and col not in team_cols:
            conn.execute(f"ALTER TABLE teams ADD COLUMN {col} INTEGER DEFAULT 1")
    user_cols = {row[1] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
    for col, ddl in (('vis_scope', "TEXT DEFAULT ''"), ('scope_teams', "TEXT DEFAULT ''"),
                     ('assign_override', 'INTEGER DEFAULT 0')):
        if user_cols and col not in user_cols:
            conn.execute(f"ALTER TABLE users ADD COLUMN {col} {ddl}")
    for col in ASSIGN_RIGHTS:
        if user_cols and col not in user_cols:
            conn.execute(f"ALTER TABLE users ADD COLUMN {col} INTEGER DEFAULT 1")
    # users.last_activity: ISO-Zeitstempel der letzten Aktivität (throttled in
    # auth.touch_activity). Grundlage für „Aktuell angemeldet" im Admin-Bereich —
    # da es keinen serverseitigen Session-Store gibt (nur signierte Cookies),
    # ist „online" ein Aktivitätsfenster (letzte ~10 Min).
    # Kunden nach Standort: '' = alle, 'own' = Standort des Mitarbeiters, 'selected' = customer_locations
    for col in ('customer_scope', 'customer_locations'):
        if user_cols and col not in user_cols:
            conn.execute(f"ALTER TABLE users ADD COLUMN {col} TEXT DEFAULT ''")
    # Kommagetrennte Standort-IDs; '' = alle Standorte (Kunde) bzw. wie Kunde (Adresse)
    for table in ('customers', 'customer_addresses'):
        cols = {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if cols and 'location_ids' not in cols:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN location_ids TEXT DEFAULT ''")
    if user_cols and 'last_activity' not in user_cols:
        conn.execute("ALTER TABLE users ADD COLUMN last_activity TEXT DEFAULT ''")
    # Kalender-Abo (iCalendar-Feed, einseitig): genau ein Geheimnis je Benutzer,
    # wie password_hash — anders als client_tokens (mehrere Geräte-Tokens) oder
    # api_keys (maschinenweit, kein Benutzerbezug). Nur der Hash wird
    # gespeichert; das Klartext-Token erscheint einmalig in der
    # Erzeugen-Antwort (siehe auth.generate_calendar_feed).
    if user_cols and 'calendar_feed_token_hash' not in user_cols:
        conn.execute("ALTER TABLE users ADD COLUMN calendar_feed_token_hash TEXT DEFAULT ''")

    # Sitzungswiderruf (seit v2.155): session['sv'] (beim Login gesetzt) muss zu
    # users.session_version passen, sonst ist das Cookie tot — Erhöhung bei
    # Passwortwechsel/-reset und Admin-Entzug macht bestehende Sitzungen sofort
    # ungültig, statt bis zu 30 Tage weiterzulaufen (auth.validate_session()).
    if user_cols and 'session_version' not in user_cols:
        conn.execute("ALTER TABLE users ADD COLUMN session_version INTEGER DEFAULT 0")

    # Konto-Mail und Zwei-Faktor-Anmeldung (v2.208). totp_secret ist verschlüsselt
    # (twofa.encrypt), totp_pending = begonnene, noch nicht bestätigte Einrichtung.
    for col, ddl in (('email', "TEXT DEFAULT ''"), ('totp_secret', "TEXT DEFAULT ''"),
                     ('totp_pending', "TEXT DEFAULT ''"), ('totp_enabled', 'INTEGER DEFAULT 0'),
                     ('totp_last_step', 'INTEGER DEFAULT 0')):
        if user_cols and col not in user_cols:
            conn.execute(f"ALTER TABLE users ADD COLUMN {col} {ddl}")

    # email_sources: Verlaufs-ID (Folgemails desselben Vorgangs finden), Art der Übernahme
    # (task = neue Aufgabe, comment = an bestehende Aufgabe angehängt) und die Adresse,
    # die für die Kundenerkennung tatsächlich zählte (bei Weiterleitung/gesendeter Mail
    # nicht der Absender). Keine tasks-Spalten → Ingest-Vertrag unberührt.
    es_cols = {row[1] for row in conn.execute("PRAGMA table_info(email_sources)").fetchall()}
    if es_cols and 'conversation_id' not in es_cols:
        conn.execute("ALTER TABLE email_sources ADD COLUMN conversation_id TEXT DEFAULT ''")
    if es_cols and 'kind' not in es_cols:
        conn.execute("ALTER TABLE email_sources ADD COLUMN kind TEXT DEFAULT 'task'")
    if es_cols and 'match_addr' not in es_cols:
        conn.execute("ALTER TABLE email_sources ADD COLUMN match_addr TEXT DEFAULT ''")
    if es_cols:
        conn.execute('CREATE INDEX IF NOT EXISTS idx_email_sources_conv'
                     ' ON email_sources(conversation_id)')

    conn.commit()


def _seed_task_types(conn):
    """Pre-populate task_types table from config defaults if still empty."""
    if conn.execute("SELECT COUNT(*) FROM task_types").fetchone()[0]:
        return
    for name in TASK_TYPES:
        conn.execute(
            "INSERT INTO task_types (id, name) VALUES (?,?)",
            (str(uuid.uuid4()), name),
        )
    conn.commit()


# Bis v2.70 fest einprogrammierte Beteiligten-Namen — werden einmalig entfernt,
# wenn die Tabelle noch exakt diesem alten Seed entspricht (dann hat sie niemand
# bewusst gepflegt). Sobald Namen geändert/ergänzt wurden, bleibt alles stehen.
_LEGACY_PARTICIPANTS = {'Sven', 'Micha', 'Joey', 'Andreas', 'Ronny', 'Pascal',
                        'Torsten', 'DESK', 'Thomas (Rewe)'}


def _seed_participants(conn):
    """Seed (aktuell leer) + einmalige Bereinigung des alten Fix-Seeds."""
    names = {r[0] for r in conn.execute("SELECT name FROM participants").fetchall()}
    if names == _LEGACY_PARTICIPANTS:
        conn.execute("DELETE FROM participants")
        conn.commit()
        return
    if names:
        return
    for name in PARTICIPANTS:
        conn.execute(
            "INSERT INTO participants (id, name) VALUES (?,?)",
            (str(uuid.uuid4()), name),
        )
    conn.commit()


def _seed_employees(conn):
    """Mitarbeiter/Rollen aus config.ROLES vorbelegen — der „Eingang" ist eine
    virtuelle Spalte und wird NICHT als Mitarbeiter angelegt. Standardmäßig enthält
    ROLES nur inbox, der Vorlage-Container startet also ohne Mitarbeiter; der Kunde
    legt alle Rollen selbst über Admin → Mitarbeiter an."""
    if conn.execute("SELECT COUNT(*) FROM employees").fetchone()[0]:
        return
    for role, info in ROLES.items():
        if role == 'inbox':
            continue
        conn.execute(
            "INSERT OR IGNORE INTO employees (role, name, email, skills) VALUES (?,?,?,?)",
            (role, info['label'], ROLE_EMAILS.get(role, ''), info['description']),
        )
    conn.commit()


def _seed_settings(conn):
    """Write AI defaults into settings for keys that don't exist yet."""
    # Projektvorlagen (Issue #17): Bestandsinstallationen materialisierten bisher immer die
    # IT-Vorlage — dabei bleibt es; nur neue Installationen starten mit „Allgemein“.
    if conn.execute("SELECT 1 FROM settings WHERE key='milestone_template'").fetchone() and \
            not conn.execute("SELECT 1 FROM settings WHERE key='project_template_default'").fetchone():
        conn.execute("INSERT INTO settings (key, value) VALUES ('project_template_default', 'it')")
    for key, value in AI_DEFAULTS.items():
        conn.execute(
            "INSERT OR IGNORE INTO settings (key, value) VALUES (?,?)",
            (key, value),
        )
    # Einmalige Migration: estimate_guide hieß früher leer = eingebauter Standard.
    # Seit der Umstellung gilt leer = KEINE Schätzung — Bestandsinstallationen
    # bekommen den bisherigen Standardtext daher einmalig als editierbaren Inhalt.
    # Der Marker verhindert, dass ein später bewusst geleertes Feld beim Neustart
    # wieder befüllt wird.
    if not conn.execute("SELECT 1 FROM settings WHERE key='estimate_guide_seeded'").fetchone():
        row = conn.execute("SELECT value FROM settings WHERE key='estimate_guide'").fetchone()
        if row and not (row[0] or '').strip():
            conn.execute("UPDATE settings SET value=? WHERE key='estimate_guide'",
                         (ESTIMATE_GUIDE_SEED,))
        conn.execute("INSERT INTO settings (key, value) VALUES ('estimate_guide_seeded','1')")
    # Einmalige Migration: Bestandsinstallationen (es gibt schon Benutzer) waren
    # bisher deutsch → prompt_language auf 'de' vorbelegen, damit weder der
    # Setup-Sprachdialog erscheint noch die (evtl. angepassten) Prompts überschrieben
    # werden. Frische Installationen (noch kein Benutzer, Bootstrap folgt erst danach)
    # behalten '' und bekommen beim ersten Admin-Login die Sprachwahl.
    if not conn.execute("SELECT 1 FROM settings WHERE key='prompt_language_migrated'").fetchone():
        row = conn.execute("SELECT value FROM settings WHERE key='prompt_language'").fetchone()
        has_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if has_users and row is not None and not (row[0] or '').strip():
            conn.execute("UPDATE settings SET value='de' WHERE key='prompt_language'")
        conn.execute("INSERT INTO settings (key, value) VALUES ('prompt_language_migrated','1')")
    # Einmalige Migration analog prompt_language: Bestandsinstallationen (es gibt schon
    # Benutzer) haben die Lizenzbedingungen implizit bereits im Betrieb → terms_accepted auf
    # '1' setzen, damit der Terms-Onboarding-Dialog dort NICHT nachträglich aufpoppt. Frische
    # Installationen (noch kein Benutzer, Bootstrap folgt erst danach) behalten '' und
    # bekommen den Dialog beim ersten Admin-Login.
    if not conn.execute("SELECT 1 FROM settings WHERE key='terms_accepted_migrated'").fetchone():
        row = conn.execute("SELECT value FROM settings WHERE key='terms_accepted'").fetchone()
        has_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if has_users and row is not None and not (row[0] or '').strip():
            conn.execute("UPDATE settings SET value='1' WHERE key='terms_accepted'")
        conn.execute("INSERT INTO settings (key, value) VALUES ('terms_accepted_migrated','1')")
    # Einmalige Migration: Bestandsinstallationen bekommen die seit v2.135 ergänzten
    # Sperrlisten-Einträge (weitere Freemailer, Hersteller/Partner) dazu — vereinigt,
    # nicht ersetzt, damit eigene Einträge bleiben. Danach nie wieder: ein später
    # entfernter Eintrag soll nicht zurückkehren.
    if not conn.execute("SELECT 1 FROM settings WHERE key='outlook_blocklist_v2'").fetchone():
        row = conn.execute("SELECT value FROM settings WHERE key='outlook_domain_blocklist'").fetchone()
        if row is not None:
            merged = parse_domains((row[0] or '') + ',' + OUTLOOK_DOMAIN_BLOCKLIST_SEED)
            conn.execute("UPDATE settings SET value=? WHERE key='outlook_domain_blocklist'",
                         (','.join(merged),))
        conn.execute("INSERT INTO settings (key, value) VALUES ('outlook_blocklist_v2','1')")
    # Einmalige Migration (v2.166): Zeilen der gespeicherten Meilenstein-Vorlage, die noch
    # wörtlich einer Seed-Phase entsprechen, bekommen deren Go-Live-Abstand. Eigene oder
    # umbenannte Zeilen bleiben ohne Abstand (= Termin wird nicht abgeleitet).
    if not conn.execute("SELECT 1 FROM settings WHERE key='milestone_golive_seeded'").fetchone():
        row = conn.execute("SELECT value FROM settings WHERE key='milestone_template'").fetchone()
        if row and (row[0] or '').strip():
            try:
                tpl = json.loads(row[0])
            except (ValueError, TypeError):
                tpl = None
            if isinstance(tpl, list):
                offs = {m['name']: m['golive_offset_weeks']
                        for m in (*MILESTONE_TEMPLATE_SEED, *MILESTONE_TEMPLATE_SEED_EN)}
                for m in tpl:
                    if isinstance(m, dict) and 'golive_offset_weeks' not in m \
                            and (m.get('name') or '').strip() in offs:
                        m['golive_offset_weeks'] = offs[m['name'].strip()]
                conn.execute("UPDATE settings SET value=? WHERE key='milestone_template'",
                             (json.dumps(tpl, ensure_ascii=False),))
        # Dasselbe für bereits materialisierte Projekt-Meilensteine — sonst hätte kein
        # Bestandsprojekt etwas, das sich aus dem Go-Live ableiten ließe.
        for m in (*MILESTONE_TEMPLATE_SEED, *MILESTONE_TEMPLATE_SEED_EN):
            conn.execute("UPDATE milestones SET golive_offset_weeks=? "
                         "WHERE name=? AND golive_offset_weeks IS NULL",
                         (m['golive_offset_weeks'], m['name']))
        conn.execute("INSERT INTO settings (key, value) VALUES ('milestone_golive_seeded','1')")
    # Einmalige Migration (v2.235): unveränderte alte Texte der Phasen 5/6 in der gespeicherten
    # Vorlage und in den Meilensteinen der Projekte neutral fassen. Selbst geänderte Texte bleiben.
    if not conn.execute("SELECT 1 FROM settings WHERE key='milestone_texts_neutral'").fetchone():
        row = conn.execute("SELECT value FROM settings WHERE key='milestone_template'").fetchone()
        try:
            tpl = json.loads(row[0]) if row and row[0] else None
        except (ValueError, TypeError):
            tpl = None
        if isinstance(tpl, list):
            for m in tpl:
                for f in ('description', 'ai_keywords') if isinstance(m, dict) else ():
                    old = m.get(f)
                    if isinstance(old, str):
                        m[f] = config.MILESTONE_TEXT_REPLACEMENTS.get(old.strip(), old)
            conn.execute("UPDATE settings SET value=? WHERE key='milestone_template'",
                         (json.dumps(tpl, ensure_ascii=False),))
        for f in ('description', 'ai_keywords'):
            conn.executemany(f'UPDATE milestones SET {f}=? WHERE TRIM({f})=?',
                             [(new, old) for old, new in config.MILESTONE_TEXT_REPLACEMENTS.items()])
        conn.execute("INSERT INTO settings (key, value) VALUES ('milestone_texts_neutral','1')")
    conn.commit()


# Startpasswort, wenn ADMIN_PASSWORD fehlt — wie bei Jenkins: im Log UND als Datei,
# damit es auch nach einem Log-Rotate noch auffindbar ist. Wird beim ersten
# Passwortwechsel gelöscht (clear_initial_admin_password).
INITIAL_ADMIN_PASSWORD_FILE = DATA_DIR / 'initial-admin-password.txt'


def _bootstrap_admin(conn):
    """Create the initial admin account when no user exists yet.

    Ohne ADMIN_PASSWORD (leer oder „admin") gibt es KEIN bekanntes Standardpasswort:
    ein öffentliches Image mit admin/admin wäre für jeden, der die Instanz im Netz
    zuerst findet, die Übernahme (der erzwungene Passwortwechsel hilft dann dem
    Angreifer). Stattdessen ein zufälliges Startpasswort mit Wechselpflicht."""
    if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]:
        return
    import os, secrets
    from werkzeug.security import generate_password_hash
    password  = ADMIN_PASSWORD
    generated = not password or password == 'admin'
    if generated:
        password = secrets.token_urlsafe(12)
    conn.execute(
        "INSERT INTO users (id, username, password_hash, is_admin, created_at, must_change_password) "
        "VALUES (?,?,?,1,?,?)",
        (uid := str(uuid.uuid4()), ADMIN_USER, generate_password_hash(password),
         datetime.now().isoformat(), 1 if generated else 0),
    )
    conn.execute("INSERT INTO user_settings (user_id, key, value) VALUES (?, 'greetGuide', '1')", (uid,))
    conn.commit()
    if generated:
        try:
            fd = os.open(INITIAL_ADMIN_PASSWORD_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                f.write(password + '\n')
        except OSError as e:
            print(f'⚠️  Startpasswort konnte nicht nach {INITIAL_ADMIN_PASSWORD_FILE} geschrieben werden: {e}')
        print('=' * 72)
        print(f'Erstes Admin-Konto angelegt — Benutzer: {ADMIN_USER}  Startpasswort: {password}')
        print(f'Steht auch in {INITIAL_ADMIN_PASSWORD_FILE}; muss beim ersten Login geändert werden.')
        print('Eigenes Startpasswort: ADMIN_PASSWORD in der .env setzen (vor dem ersten Start).')
        print('=' * 72, flush=True)


def clear_initial_admin_password():
    """Startpasswort-Datei entfernen, sobald ein Passwort gesetzt wurde."""
    try:
        INITIAL_ADMIN_PASSWORD_FILE.unlink()
    except FileNotFoundError:
        pass
    except OSError as e:
        print(f'⚠️  {INITIAL_ADMIN_PASSWORD_FILE} ließ sich nicht löschen: {e}')


def init_db():
    with get_conn() as conn:
        conn.execute('PRAGMA journal_mode=WAL')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS tasks (
                id                     TEXT PRIMARY KEY,
                title                  TEXT NOT NULL,
                description            TEXT DEFAULT '',
                structured_description TEXT DEFAULT '',
                customer               TEXT DEFAULT '',
                project                TEXT DEFAULT '',
                ticket_id              TEXT DEFAULT '',
                priority               TEXT DEFAULT 'Mittel',
                status                 TEXT DEFAULT 'Neu',
                role                   TEXT DEFAULT 'inbox',
                due_date               TEXT DEFAULT '',
                tags                   TEXT DEFAULT '',
                ai_reasoning           TEXT DEFAULT '',
                ai_confidence          REAL DEFAULT 0.0,
                created_at             TEXT NOT NULL,
                updated_at             TEXT NOT NULL
            )
        ''')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS employees (
                role   TEXT PRIMARY KEY,
                name   TEXT DEFAULT '',
                email  TEXT DEFAULT '',
                skills TEXT DEFAULT ''
            )
        ''')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS customers (
                id   TEXT PRIMARY KEY,
                name TEXT NOT NULL
            )
        ''')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS task_types (
                id   TEXT PRIMARY KEY,
                name TEXT NOT NULL
            )
        ''')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS participants (
                id   TEXT PRIMARY KEY,
                name TEXT NOT NULL
            )
        ''')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS comments (
                id         TEXT PRIMARY KEY,
                task_id    TEXT NOT NULL,
                text       TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        ''')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS time_entries (
                id            TEXT PRIMARY KEY,
                task_id       TEXT NOT NULL,
                username      TEXT NOT NULL DEFAULT '',
                employee_role TEXT NOT NULL DEFAULT '',
                entry_date    TEXT NOT NULL,
                start_time    TEXT DEFAULT '',
                end_time      TEXT DEFAULT '',
                hours         REAL NOT NULL DEFAULT 0,
                activity_type TEXT NOT NULL DEFAULT '',
                text          TEXT DEFAULT '',
                created_at    TEXT NOT NULL
            )
        ''')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS projects (
                id          TEXT PRIMARY KEY,
                customer_id TEXT NOT NULL,
                name        TEXT NOT NULL,
                sort_order  INTEGER DEFAULT 0,
                created_at  TEXT NOT NULL
            )
        ''')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS milestones (
                id         TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                name       TEXT NOT NULL,
                due_date   TEXT DEFAULT '',
                sort_order INTEGER DEFAULT 0
            )
        ''')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id            TEXT PRIMARY KEY,
                username      TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_hash TEXT NOT NULL,
                is_admin      INTEGER DEFAULT 0,
                created_at    TEXT NOT NULL
            )
        ''')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS settings (
                key   TEXT PRIMARY KEY,
                value TEXT NOT NULL DEFAULT ''
            )
        ''')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS activity (
                id         TEXT PRIMARY KEY,
                task_id    TEXT NOT NULL,
                username   TEXT DEFAULT '',
                action     TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        ''')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS user_settings (
                user_id TEXT NOT NULL,
                key     TEXT NOT NULL,
                value   TEXT DEFAULT '',
                PRIMARY KEY (user_id, key)
            )
        ''')
        # Profilfotos: eigene Tabelle, damit das BLOB nicht bei jedem get_user()
        # (validate_session, jede Anfrage) mitgeladen wird.
        conn.execute('''
            CREATE TABLE IF NOT EXISTS user_avatars (
                user_id    TEXT PRIMARY KEY,
                mime       TEXT NOT NULL,
                data       BLOB NOT NULL,
                version    TEXT NOT NULL,
                is_public  INTEGER DEFAULT 0,
                updated_at TEXT NOT NULL
            )
        ''')
        # Persönliche Kalender (calendars.py). `secret` verschlüsselt (twofa.encrypt);
        # user_id '' = zentral vom Admin. calendar_loss ist abgeleitet (rebuild_calendar_loss).
        conn.execute('''
            CREATE TABLE IF NOT EXISTS calendar_connections (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id    TEXT DEFAULT '',
                role       TEXT NOT NULL,
                kind       TEXT NOT NULL,
                account    TEXT DEFAULT '',
                secret     TEXT DEFAULT '',
                last_ok_at TEXT DEFAULT '',
                last_error TEXT DEFAULT '',
                reauth     INTEGER DEFAULT 0
            )
        ''')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS calendar_events (
                connection_id INTEGER NOT NULL,
                role    TEXT NOT NULL,
                uid     TEXT NOT NULL,
                series  TEXT DEFAULT '',
                start   TEXT NOT NULL,
                end     TEXT NOT NULL,
                all_day INTEGER DEFAULT 0,
                status  TEXT DEFAULT 'busy',
                subject TEXT DEFAULT '',
                private INTEGER DEFAULT 0,
                own     INTEGER DEFAULT 0
            )
        ''')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_calendar_events ON calendar_events(role, start)')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS calendar_links (
                role    TEXT NOT NULL,
                key     TEXT NOT NULL,
                task_id TEXT NOT NULL,
                PRIMARY KEY (role, key)
            )
        ''')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS calendar_access (
                role      TEXT PRIMARY KEY,
                central   INTEGER DEFAULT 0,
                self_ok   INTEGER DEFAULT 1,
                google_ok INTEGER DEFAULT 1,
                planning  INTEGER DEFAULT 1,
                mode      TEXT DEFAULT ''
            )
        ''')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS calendar_loss (
                role  TEXT NOT NULL,
                date  TEXT NOT NULL,
                hours REAL NOT NULL,
                PRIMARY KEY (role, date)
            )
        ''')
        # Geheimnisse rund ums Konto, nur als Hash: kind = invite | reset | trusted | apppw |
        # recovery. `sv` = session_version bei Ausgabe (nur für trusted relevant).
        conn.execute('''
            CREATE TABLE IF NOT EXISTS auth_tokens (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id      TEXT NOT NULL,
                kind         TEXT NOT NULL,
                token_hash   TEXT NOT NULL,
                name         TEXT DEFAULT '',
                sv           INTEGER DEFAULT 0,
                created_at   TEXT NOT NULL,
                expires_at   TEXT DEFAULT '',
                last_used_at TEXT DEFAULT ''
            )
        ''')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_auth_tokens ON auth_tokens(kind, token_hash)')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_activity_task ON activity(task_id)')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS budget_history (
                id         TEXT PRIMARY KEY,
                task_id    TEXT NOT NULL,
                username   TEXT DEFAULT '',
                old_hours  REAL DEFAULT 0,
                new_hours  REAL DEFAULT 0,
                created_at TEXT NOT NULL
            )
        ''')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_budget_hist_task ON budget_history(task_id)')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS teams (
                id   TEXT PRIMARY KEY,
                name TEXT NOT NULL
            )
        ''')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS locations (
                id   TEXT PRIMARY KEY,
                name TEXT NOT NULL
            )
        ''')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS api_keys (
                id           TEXT PRIMARY KEY,
                name         TEXT NOT NULL,
                key_hash     TEXT NOT NULL UNIQUE,
                prefix       TEXT NOT NULL,
                created_at   TEXT NOT NULL,
                last_used_at TEXT DEFAULT '',
                active       INTEGER DEFAULT 1
            )
        ''')
        if 'scope' not in {r[1] for r in conn.execute("PRAGMA table_info(api_keys)").fetchall()}:
            conn.execute("ALTER TABLE api_keys ADD COLUMN scope TEXT DEFAULT 'ingest'")
        # Persönliche Client-Tokens (Outlook-Add-in): der Benutzer meldet sich einmal mit
        # Benutzername/Passwort an, das Add-in hält danach nur noch das Token. Bewusst
        # getrennt von api_keys — api_keys sind maschinenweite Systemschlüssel ohne
        # Benutzerbezug, hier hängt jedes Token an genau einem Benutzer.
        conn.execute('''
            CREATE TABLE IF NOT EXISTS client_tokens (
                id           TEXT PRIMARY KEY,
                user_id      TEXT NOT NULL,
                name         TEXT DEFAULT '',
                token_hash   TEXT NOT NULL UNIQUE,
                prefix       TEXT DEFAULT '',
                client       TEXT DEFAULT '',
                created_at   TEXT NOT NULL,
                last_used_at TEXT DEFAULT ''
            )
        ''')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_client_tokens_user ON client_tokens(user_id)')
        # Herkunft einer aus einer E-Mail entstandenen Aufgabe. Trägt dreierlei:
        # Dubletten-Erkennung (message_id), Lern-Auslöser beim manuellen Korrigieren des
        # Kunden und Nachvollziehbarkeit, welche Domain wie zugeordnet wurde.
        conn.execute('''
            CREATE TABLE IF NOT EXISTS email_sources (
                id               TEXT PRIMARY KEY,
                task_id          TEXT NOT NULL,
                message_id       TEXT NOT NULL UNIQUE,
                from_addr        TEXT DEFAULT '',
                from_name        TEXT DEFAULT '',
                domain           TEXT DEFAULT '',
                matched_customer TEXT DEFAULT '',
                match_method     TEXT DEFAULT '',
                created_at       TEXT NOT NULL
            )
        ''')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_email_sources_task ON email_sources(task_id)')
        # Protokoll jeder Änderung an einer Kunden-Domain (gelernt, vorgemerkt, umgehängt,
        # als mehrdeutig gesperrt, von Hand gepflegt). Grundlage für die Zwei-Treffer-Regel
        # beim Lernen und für die Nachvollziehbarkeit im Kundenstamm.
        conn.execute('''
            CREATE TABLE IF NOT EXISTS domain_events (
                id          TEXT PRIMARY KEY,
                domain      TEXT NOT NULL,
                customer    TEXT DEFAULT '',
                customer_id TEXT DEFAULT '',
                action      TEXT NOT NULL,
                task_id     TEXT DEFAULT '',
                username    TEXT DEFAULT '',
                note        TEXT DEFAULT '',
                created_at  TEXT NOT NULL
            )
        ''')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_domain_events_domain ON domain_events(domain, created_at)')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_domain_events_cust ON domain_events(customer_id, created_at)')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS login_history (
                id         TEXT PRIMARY KEY,
                user_id    TEXT DEFAULT '',
                username   TEXT NOT NULL,
                success    INTEGER DEFAULT 1,
                ip         TEXT DEFAULT '',
                user_agent TEXT DEFAULT '',
                created_at TEXT NOT NULL
            )
        ''')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_login_history_user ON login_history(user_id, created_at)')
        # Freitext-Anlagen im Hintergrund („Aufgabe erzeugen & schließen"): eigene
        # Tabelle statt tasks-Spalten, weil ein gescheiterter Lauf gar keine Aufgabe
        # hat — nur den Rohtext, aus dem der Benutzer es erneut versuchen kann.
        # title/customer liegen als Kopie hier, damit die Glocken-Zeile auch dann noch
        # etwas Sinnvolles zeigt, wenn die Aufgabe gelöscht wurde; delete_task
        # kaskadiert bewusst NICHT hierher.
        conn.execute('''
            CREATE TABLE IF NOT EXISTS ai_intakes (
                id         TEXT PRIMARY KEY,
                user_id    TEXT DEFAULT '',
                username   TEXT DEFAULT '',
                status     TEXT DEFAULT 'running',   -- running | ok | error
                task_id    TEXT DEFAULT '',
                title      TEXT DEFAULT '',
                customer   TEXT DEFAULT '',
                raw_text   TEXT DEFAULT '',
                error      TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        ''')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_ai_intakes_user ON ai_intakes(user_id, created_at)')
        # KI-Wächter (prompt_guard.py): erkannte mögliche Prompt-Injections.
        # Nur die neuesten _GUARD_LOG_KEEP Einträge bleiben (add_guard_log räumt auf).
        conn.execute('''
            CREATE TABLE IF NOT EXISTS ai_guard_log (
                id         TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                username   TEXT DEFAULT '',
                source     TEXT DEFAULT '',
                action     TEXT DEFAULT '',   -- blocked | logged | redacted
                score      REAL DEFAULT 0,
                hits       TEXT DEFAULT '',
                excerpt    TEXT DEFAULT ''
            )
        ''')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_ai_guard_log_created ON ai_guard_log(created_at)')
        # Auto-Dispatch im Hintergrund: ein Lauf je Klick auf „Mit/Ohne
        # Mitarbeiterplanung". Die Vorschläge (rows_json) liegen hier, bis der
        # Benutzer sie über die Glocke öffnet und bestätigt oder verwirft — damit
        # überstehen sie Neuladen, Tabwechsel und Gerätewechsel. `seen` steuert den
        # Glockenzähler: erst das ÖFFNEN der Maske zählt als gelesen.
        conn.execute('''
            CREATE TABLE IF NOT EXISTS dispatch_runs (
                id             TEXT PRIMARY KEY,
                user_id        TEXT DEFAULT '',
                username       TEXT DEFAULT '',
                status         TEXT DEFAULT 'running',  -- running|ready|error|done|cancelled
                assign         INTEGER DEFAULT 1,
                include_parked INTEGER DEFAULT 0,
                total          INTEGER DEFAULT 0,
                analyzed       INTEGER DEFAULT 0,
                rows_json      TEXT DEFAULT '[]',
                capacity_json  TEXT DEFAULT '{}',
                errors_json    TEXT DEFAULT '[]',
                result_json    TEXT DEFAULT '{}',
                error          TEXT DEFAULT '',
                seen           INTEGER DEFAULT 0,
                created_at     TEXT NOT NULL,
                updated_at     TEXT NOT NULL
            )
        ''')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_dispatch_runs_user ON dispatch_runs(user_id, created_at)')
        # „Auftrag einlesen" (orders.py, docs/dev/orders.md): Lauf, Dateien, Aufgabenquellen.
        # Dateien liegen als BLOB in der DB, damit Sicherung/Rücksicherung sie mitnehmen.
        conn.execute('''
            CREATE TABLE IF NOT EXISTS order_imports (
                id           TEXT PRIMARY KEY,
                user_id      TEXT DEFAULT '',
                username     TEXT DEFAULT '',
                status       TEXT DEFAULT 'draft',  -- draft|running|ready|writing|error|done|cancelled
                via          TEXT DEFAULT 'web',    -- web|outlook
                customer     TEXT DEFAULT '',
                project      TEXT DEFAULT '',
                project_id   TEXT DEFAULT '',
                total        INTEGER DEFAULT 0,     -- Textblöcke
                analyzed     INTEGER DEFAULT 0,
                rows_json    TEXT DEFAULT '[]',
                offer_json   TEXT DEFAULT '{}',
                errors_json  TEXT DEFAULT '[]',
                result_json  TEXT DEFAULT '{}',
                error        TEXT DEFAULT '',
                seen         INTEGER DEFAULT 0,
                created_at   TEXT NOT NULL,
                updated_at   TEXT NOT NULL
            )
        ''')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_order_imports_user ON order_imports(user_id, created_at)')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS project_files (
                id          TEXT PRIMARY KEY,
                import_id   TEXT DEFAULT '',
                project_id  TEXT DEFAULT '',        -- leer bis zur Übernahme
                parent_id   TEXT DEFAULT '',        -- E-Mail, in der die Datei hing
                name        TEXT NOT NULL,
                kind        TEXT DEFAULT '',        -- pdf|eml|msg|docx|xlsx|html|text|''
                mime        TEXT DEFAULT '',
                size        INTEGER DEFAULT 0,
                sha256      TEXT DEFAULT '',
                use         TEXT DEFAULT 'thread',  -- offer|thread|ignore
                meta_json   TEXT DEFAULT '{}',
                parts_json  TEXT DEFAULT '[]',      -- gelesener Text je Seite/Tabelle
                error       TEXT DEFAULT '',
                content     BLOB,
                created_by  TEXT DEFAULT '',
                created_at  TEXT NOT NULL
            )
        ''')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_project_files_import ON project_files(import_id)')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_project_files_project ON project_files(project_id)')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS task_sources (
                id         TEXT PRIMARY KEY,
                task_id    TEXT NOT NULL,
                file_id    TEXT DEFAULT '',
                file_name  TEXT DEFAULT '',
                place_json TEXT DEFAULT '{}',       -- {page|sheet|date}
                quote      TEXT DEFAULT '',         -- kann Preise enthalten → nur mit Dateirecht ausgeben
                created_at TEXT NOT NULL
            )
        ''')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_task_sources_task ON task_sources(task_id)')
        # Sammelhinweise der Hintergrund-Agents für die Glocke (je Benutzer, kind =
        # manual|assigned|error). Ungelesene Hinweise derselben Art werden fortgeschrieben
        # statt vervielfacht (db.add_notice); Öffnen der Glocke = gelesen.
        conn.execute('''
            CREATE TABLE IF NOT EXISTS bell_notices (
                id         TEXT PRIMARY KEY,
                user_id    TEXT NOT NULL,
                kind       TEXT NOT NULL,
                count      INTEGER DEFAULT 1,
                detail     TEXT DEFAULT '',
                seen       INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        ''')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_bell_notices_user ON bell_notices(user_id, created_at)')
        # Änderungsanträge zu Fähigkeiten (Benutzer → Admin, Glocke); zugleich Protokoll
        conn.execute('''
            CREATE TABLE IF NOT EXISTS skill_requests (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                role         TEXT NOT NULL,
                user_id      TEXT NOT NULL,
                username     TEXT DEFAULT '',
                mode         TEXT DEFAULT 'struct',
                ops_json     TEXT DEFAULT '[]',
                request_text TEXT DEFAULT '',
                status       TEXT DEFAULT 'manual',
                ai_comment   TEXT DEFAULT '',
                decided_by   TEXT DEFAULT '',
                decided_at   TEXT DEFAULT '',
                decision_note TEXT DEFAULT '',
                created_at   TEXT NOT NULL
            )
        ''')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_skill_requests_user ON skill_requests(user_id, status)')
        # Hilfe-Bot: Fragen-Protokoll (Doku-Lücken + „unklar“-Meldungen; bleibt in DIESER Installation)
        conn.execute('''
            CREATE TABLE IF NOT EXISTS help_questions (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at  TEXT NOT NULL,
                user_id     TEXT DEFAULT '',
                lang        TEXT DEFAULT '',
                context     TEXT DEFAULT '',
                question    TEXT NOT NULL,
                mode        TEXT DEFAULT '',
                top_score   REAL DEFAULT 0,
                unanswered  INTEGER DEFAULT 0,
                reported    INTEGER DEFAULT 0,
                answer      TEXT DEFAULT '',
                sources     TEXT DEFAULT ''
            )
        ''')
        # bell_notices.task_id (Art 'budget': je Aufgabe ein Hinweis; additiv für Altbestände)
        _bn_cols = {r[1] for r in conn.execute("PRAGMA table_info(bell_notices)").fetchall()}
        if 'task_id' not in _bn_cols:
            conn.execute("ALTER TABLE bell_notices ADD COLUMN task_id TEXT DEFAULT ''")
        # Laufprotokoll der Hintergrund-Agents (agents.py): ein Eintrag je Lauf.
        conn.execute('''
            CREATE TABLE IF NOT EXISTS agent_runs (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                agent       TEXT NOT NULL,
                trigger     TEXT DEFAULT 'auto',   -- auto|manual
                started_at  TEXT NOT NULL,
                finished_at TEXT DEFAULT '',
                checked     INTEGER DEFAULT 0,
                placed      INTEGER DEFAULT 0,
                parked      INTEGER DEFAULT 0,
                skipped     INTEGER DEFAULT 0,
                errors      INTEGER DEFAULT 0,
                error       TEXT DEFAULT ''
            )
        ''')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_agent_runs ON agent_runs(agent, id)')
        # Abgemeldete Sitzungen (nur Hash der Sitzungs-ID), bis das Cookie ohnehin abläuft
        conn.execute('CREATE TABLE IF NOT EXISTS revoked_sessions ('
                     'sid_hash TEXT PRIMARY KEY, expires_at TEXT NOT NULL)')
        # Wochenbriefings (briefings.py): je Benutzer die letzten 10, höchstens 90 Tage.
        conn.execute('''
            CREATE TABLE IF NOT EXISTS briefings (
                id         TEXT PRIMARY KEY,
                user_id    TEXT NOT NULL,
                role       TEXT DEFAULT '',        -- Mitarbeiter-Auswahl, leer = alle sichtbaren
                trigger    TEXT DEFAULT 'manual',  -- manual|auto
                status     TEXT DEFAULT 'running', -- running|ready|error
                text       TEXT DEFAULT '',
                ai         INTEGER DEFAULT 0,      -- 0 = Rohdaten (KI nicht verfügbar)
                error      TEXT DEFAULT '',
                code       TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                opened_at  TEXT DEFAULT ''
            )
        ''')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_briefings_user ON briefings(user_id, created_at)')
        # Zuweisungs-Meldungen für die Glocke: wird tasks.role auf die eigene
        # employee_role gesetzt und war man selbst nicht der Akteur, bekommt man
        # hier eine Zeile. ticket_id/title/customer liegen als Kopie vor (gleicher
        # Grund wie bei ai_intakes — eine gelöschte Aufgabe soll trotzdem noch
        # lesbar bleiben); die Anzeige liest zusätzlich live aus tasks nach
        # (siehe get_task_assignments), damit eine spätere Titelkorrektur ankommt.
        conn.execute('''
            CREATE TABLE IF NOT EXISTS task_assignments (
                id         TEXT PRIMARY KEY,
                user_id    TEXT NOT NULL,      -- Empfänger
                task_id    TEXT NOT NULL,
                ticket_id  TEXT DEFAULT '',
                title      TEXT DEFAULT '',
                customer   TEXT DEFAULT '',
                role       TEXT DEFAULT '',
                actor      TEXT DEFAULT '',    -- Benutzername, 'KI', 'MCP (...)', 'ERP-Schnittstelle', 'HubSpot'
                seen       INTEGER DEFAULT 0,
                created_at TEXT NOT NULL
            )
        ''')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_task_assignments_user ON task_assignments(user_id, created_at)')
        # Aufgabenverkettung (Finish-to-Start, N:N): die Nachfolgeaufgabe kann erst starten,
        # wenn der Vorgänger erledigt ist. Eigene Tabelle statt Spalte an tasks, weil eine
        # Aufgabe beliebig viele Vorgänger UND Nachfolger hat. Keine FKs (wie überall) —
        # delete_task räumt die Zeilen auf.
        conn.execute('''
            CREATE TABLE IF NOT EXISTS task_dependencies (
                id             TEXT PRIMARY KEY,
                predecessor_id TEXT NOT NULL,
                successor_id   TEXT NOT NULL,
                created_at     TEXT NOT NULL,
                created_by     TEXT DEFAULT '',
                UNIQUE(predecessor_id, successor_id)
            )
        ''')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_task_dep_pred ON task_dependencies(predecessor_id)')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_task_dep_succ ON task_dependencies(successor_id)')
        # Abwesenheiten (Urlaub, Krank, Fortbildung). Eigene Tabelle statt Spalten an
        # employees: eine Person hat beliebig viele Zeiträume, und sie sollen auch nach
        # Ablauf nachvollziehbar bleiben.
        #
        # Halbe Tage hängen an der ZEILE, nicht an einem Tag: ein halber Tag kommt nur
        # an den Rändern eines Zeitraums vor (mittags gehen, mittags wiederkommen).
        # start_half='pm' ⇒ der erste Tag ist nur nachmittags abwesend,
        # end_half='am'   ⇒ der letzte Tag ist nur vormittags abwesend.
        # Ein einzelner halber Tag ist start_date == end_date mit genau einer der beiden
        # Flaggen. Eine Zeile je Tag wäre ein Vielfaches an Daten für genau zwei Fälle.
        conn.execute('''
            CREATE TABLE IF NOT EXISTS absences (
                id         TEXT PRIMARY KEY,
                role       TEXT NOT NULL,            -- employees.role
                start_date TEXT NOT NULL,            -- ISO, einschließlich
                end_date   TEXT NOT NULL,            -- ISO, einschließlich
                start_half TEXT DEFAULT '',          -- '' | 'pm'
                end_half   TEXT DEFAULT '',          -- '' | 'am'
                kind       TEXT DEFAULT 'urlaub',    -- urlaub|krank|fortbildung|sonstiges
                note       TEXT DEFAULT '',
                created_by TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        ''')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_absences_role ON absences(role, start_date)')
        # Feiertage. location_id '' = gilt für alle; sonst nur für Mitarbeiter dieses
        # Standorts (Feiertage sind bundeslandabhängig, Standorte die einzige Ortsangabe).
        conn.execute('''
            CREATE TABLE IF NOT EXISTS holidays (
                id          TEXT PRIMARY KEY,
                date        TEXT NOT NULL,           -- ISO
                name        TEXT NOT NULL,
                location_id TEXT DEFAULT '',
                created_at  TEXT NOT NULL
            )
        ''')
        conn.execute('CREATE UNIQUE INDEX IF NOT EXISTS idx_holidays_day ON holidays(date, location_id)')
        # Tagesgenaue Auto-Verteilung (seit v2.154): eine Zeile je (Aufgabe, Arbeitstag),
        # geschrieben von schedule_task_days() an denselben drei Stellen, an denen auch
        # notify_task_assigned() hängt (eine Rolle wird verbindlich). EIN Satz Zeilen je
        # Tag statt start/end_date — macht die Kalender-Darstellung über Wochengrenzen
        # trivial (jede Woche fragt nur „welche Zeilen liegen in meinem Fenster") und
        # erlaubt, dass ein Tag nur teilweise von einer Aufgabe belegt ist. Append-only:
        # bestehende Zeilen werden nie rückwirkend verschoben, nur ergänzt/gekürzt, wenn
        # sich der Aufwand oder die Rolle derselben Aufgabe ändert.
        conn.execute('''
            CREATE TABLE IF NOT EXISTS task_day_allocations (
                id         TEXT PRIMARY KEY,
                task_id    TEXT NOT NULL,
                role       TEXT NOT NULL,
                date       TEXT NOT NULL,
                hours      REAL NOT NULL,
                created_at TEXT NOT NULL
            )
        ''')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_tda_task ON task_day_allocations(task_id)')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_tda_role_date ON task_day_allocations(role, date)')
        # Wiederkehrende Aufgaben: Regel und Termine, Spalten erklärt in series.py. end_used = zuletzt
        # angewendetes Enddatum, base_hours = vor der Serie Gebuchtes, quota_warned = Kontingent,
        # für das schon gewarnt wurde.
        conn.execute('''
            CREATE TABLE IF NOT EXISTS task_series (
                task_id      TEXT PRIMARY KEY,
                freq         TEXT NOT NULL,
                weekday      INTEGER NOT NULL,
                hours        REAL NOT NULL,
                start_date   TEXT NOT NULL,
                end_mode     TEXT NOT NULL,
                end_date     TEXT NOT NULL DEFAULT '',
                count        INTEGER NOT NULL DEFAULT 0,
                on_absence   TEXT NOT NULL DEFAULT 'skip',
                budget_mode  TEXT NOT NULL DEFAULT 'running',
                end_used     TEXT NOT NULL DEFAULT '',
                base_hours   REAL NOT NULL DEFAULT 0,
                quota_warned REAL,
                created_at   TEXT NOT NULL,
                updated_at   TEXT NOT NULL
            )
        ''')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS task_occurrences (
                id         TEXT PRIMARY KEY,
                task_id    TEXT NOT NULL,
                slot_date  TEXT NOT NULL,
                date       TEXT NOT NULL,
                hours      REAL NOT NULL,
                state      TEXT NOT NULL,
                reason     TEXT NOT NULL DEFAULT '',
                plan_hours REAL NOT NULL DEFAULT 0,
                edited     INTEGER NOT NULL DEFAULT 0,
                extra      INTEGER NOT NULL DEFAULT 0
            )
        ''')
        conn.execute('CREATE UNIQUE INDEX IF NOT EXISTS idx_occ_slot ON task_occurrences(task_id, slot_date)')
        # Weitere Adressen eines Kunden (Lieferung, Standorte …). external_id ist die ID
        # im ERP/CRM — Abgleichsschlüssel für den Stammdaten-Push, je Kunde eindeutig.
        conn.execute('''
            CREATE TABLE IF NOT EXISTS customer_addresses (
                id          TEXT PRIMARY KEY,
                customer_id TEXT NOT NULL,
                external_id TEXT DEFAULT '',
                label       TEXT DEFAULT '',
                street      TEXT DEFAULT '',
                address2    TEXT DEFAULT '',
                zip         TEXT DEFAULT '',
                city        TEXT DEFAULT '',
                state       TEXT DEFAULT '',
                country     TEXT DEFAULT '',
                is_primary  INTEGER DEFAULT 0,
                created_at  TEXT NOT NULL,
                updated_at  TEXT NOT NULL
            )
        ''')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_cust_addr_customer ON customer_addresses(customer_id)')
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_cust_addr_ext ON customer_addresses(customer_id, external_id) WHERE external_id != ''")
        # Ansprechpartner als eigener Datensatz. external_id (ERP/CRM) ist global
        # eindeutig und wird — anders als customer_number — von der Datenbank erzwungen.
        conn.execute('''
            CREATE TABLE IF NOT EXISTS contacts (
                id          TEXT PRIMARY KEY,
                external_id TEXT DEFAULT '',
                customer_id TEXT NOT NULL,
                address_id  TEXT DEFAULT '',
                salutation  TEXT DEFAULT '',
                title       TEXT DEFAULT '',
                first_name  TEXT DEFAULT '',
                last_name   TEXT DEFAULT '',
                role_text   TEXT DEFAULT '',
                email       TEXT DEFAULT '',
                phone       TEXT DEFAULT '',
                mobile      TEXT DEFAULT '',
                is_primary  INTEGER DEFAULT 0,
                active      INTEGER DEFAULT 1,
                notes       TEXT DEFAULT '',
                created_at  TEXT NOT NULL,
                updated_at  TEXT NOT NULL
            )
        ''')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_contacts_customer ON contacts(customer_id, last_name)')
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_contacts_ext ON contacts(external_id) WHERE external_id != ''")
        conn.execute('CREATE INDEX IF NOT EXISTS idx_comments_task ON comments(task_id)')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_time_entries_task ON time_entries(task_id)')
        conn.commit()
        _migrate(conn)  # adds sort_order and other columns first
        conn.execute('CREATE INDEX IF NOT EXISTS idx_tasks_role_status ON tasks(role, status)')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_tasks_due_date ON tasks(due_date) WHERE due_date != \'\'')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_tasks_sort ON tasks(sort_order, created_at)')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_tasks_ticket ON tasks(ticket_id)')
        _ensure_ticket_unique(conn)   # Issue #7
        conn.execute('CREATE INDEX IF NOT EXISTS idx_tasks_parent ON tasks(parent_task_id)')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_tasks_project_id ON tasks(project_id)')
        # Bestand verknüpfen (ADR 0001): bei jedem Start nur noch Unverknüpftes, daher billig
        link_task_ids(conn=conn)
        conn.commit()
        _seed_employees(conn)
        _seed_task_types(conn)
        _seed_participants(conn)
        _seed_settings(conn)
        _bootstrap_admin(conn)
        _migrate_perm_v2(conn)
    # Einmalig den Bestand tagesgenau nachplanen (eigene Verbindungen, deshalb nach dem
    # with-Block). Ein Fehler darf den Start nie verhindern — die Planung ist Beiwerk.
    try:
        backfill_task_schedule()
    except Exception as e:
        print(f'backfill_task_schedule: {type(e).__name__}: {e}')
    try:
        roll_schedule()   # Tagesplanung auf Restaufwand ab heute (Issue #26), 1× am Tag
    except Exception as e:
        print(f'roll_schedule: {type(e).__name__}: {e}')
    rep = task_link_report()
    if rep['ambiguous_customers'] or rep['ambiguous_projects']:
        print(f"Verknüpfung Aufgaben → Kunde/Projekt: {rep['unlinked_tasks']} Aufgaben nicht eindeutig "
              f"zuordenbar (doppelte Kunden: {len(rep['ambiguous_customers'])}, doppelte Projekte: "
              f"{len(rep['ambiguous_projects'])}) — Admin → GET /api/admin/task-links")


def _migrate_perm_v2(conn):
    """Einmal-Migration auf Berechtigungen v2 — verhaltensgleich (Ausnahme: Umhängen
    zwischen Dritten ist ab v2.170 Planern vorbehalten, s. CHANGELOG):
    - Team mit Sichtliste → Stufe `teams`, sonst bleibt '' (= alle).
    - Team mit Umverteilungssperre → nur „aus dem Eingang nehmen".
    - Mitarbeiter mit Umverteilungssperre → verknüpfte Benutzer bekommen eigene Rechte
      „nur aus dem Eingang nehmen" (die Sperre hing bisher am Mitarbeiter, nicht am Team).
    - Benutzer ohne Fremdeinträge-Recht (App ODER Web, es galt die strengere) → Stufe `self`.
    Geschützt über das Setting `perm_v2_migrated`; eine zurückgesicherte ältere Datenbank
    hat das Setting nicht und wird beim nächsten Start ebenso migriert."""
    if conn.execute("SELECT 1 FROM settings WHERE key='perm_v2_migrated'").fetchone():
        return
    only_inbox = ', '.join(f'{c}={1 if c == "take_inbox" else 0}' for c in ASSIGN_RIGHTS)
    conn.execute("UPDATE teams SET vis_scope='teams' WHERE COALESCE(visible_teams,'') != ''")
    conn.execute(f"UPDATE teams SET {only_inbox} WHERE no_reassign=1")
    conn.execute(
        f"UPDATE users SET assign_override=1, {only_inbox} WHERE employee_role IN "
        "(SELECT role FROM employees WHERE no_reassign=1) AND COALESCE(employee_role,'') != ''")
    conn.execute("UPDATE users SET vis_scope='self' WHERE "
                 "COALESCE(app_see_foreign,1)=0 OR COALESCE(web_see_foreign,1)=0")
    conn.execute("INSERT INTO settings (key, value) VALUES ('perm_v2_migrated','1')")
    conn.commit()


def _row(row):
    return dict(row) if row else None


def get_all_tasks(include_archived=False):
    with get_conn() as conn:
        # Unteraufgaben (parent_task_id gesetzt) bleiben aus dem Board/allen Board-Sichten raus.
        # Unteraufgaben erscheinen als eigene Board-Kacheln (in der Spalte ihres Zuständigen);
        # sie tragen parent_task_id und werden im Client als Unteraufgabe markiert.
        where = '' if include_archived else 'WHERE archived = 0'
        rows = conn.execute(
            'SELECT *, '
            '(SELECT COUNT(*) FROM tasks c WHERE c.parent_task_id = tasks.id) AS subtask_count, '
            '(SELECT COUNT(*) FROM task_dependencies d WHERE d.successor_id = tasks.id) AS pred_count, '
            '(SELECT COUNT(*) FROM task_dependencies d WHERE d.predecessor_id = tasks.id) AS succ_count, '
            '(SELECT COUNT(*) FROM task_dependencies d JOIN tasks p ON p.id = d.predecessor_id '
            '   WHERE d.successor_id = tasks.id AND p.status != \'Erledigt\' AND p.archived = 0) AS open_pred_count, '
            '(SELECT COALESCE(SUM(hours),0) FROM time_entries te '
            '   WHERE te.task_id = tasks.id '
            '      OR te.task_id IN (SELECT id FROM tasks c WHERE c.parent_task_id = tasks.id)'
            ') AS booked_hours '
            f'FROM tasks {where} ORDER BY sort_order ASC, created_at DESC'
        ).fetchall()
        plan = plan_ahead_map(conn)
        out = [_row(r) for r in rows]
    for t in out:
        t['plan_ahead'] = plan.get(t['id'], [])
    if any(t['recurring'] for t in out):
        import series   # importiert db — erst zur Laufzeit
        info = series.summaries()
        for t in out:
            if t['recurring']:
                t['series'] = info.get(t['id'])
    return out


def plan_ahead_map(conn=None):
    """{task_id: [[datum, stunden], …]} der Tagesplanung ab heute (Issue #26) — die
    Grundlage der Kapazitätsrechnung (routes._task_load ↔ core.js _taskLoad)."""
    def _read(c):
        out = {}
        for r in c.execute("SELECT task_id, date, SUM(hours) AS h FROM task_day_allocations "
                           "WHERE date >= ? GROUP BY task_id, date ORDER BY date",
                           (date.today().isoformat(),)):
            out.setdefault(r['task_id'], []).append([r['date'], round(r['h'], 2)])
        return out
    if conn is not None:
        return _read(conn)
    with get_conn() as c:
        return _read(c)


def get_calendar_feed_tasks(role):
    """Offene, terminierte Aufgaben einer Rolle für das iCalendar-Abo — gleiche
    Kriterien wie „Meine Aufgaben" (mytasks.js _mtTasks/_mtOpen): nicht
    archiviert, nicht erledigt/zurückgestellt, mit Frist (ohne Frist gibt es
    kein Kalenderdatum für den Eintrag)."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM tasks WHERE role=? AND archived=0 AND due_date<>'' "
            "AND status NOT IN ('Erledigt','Zurückgestellt') ORDER BY due_date ASC",
            (role,)).fetchall()
        return [_row(r) for r in rows]


def archive_done_tasks(before_iso, roles=None):
    """Archiviert erledigte Aufgaben, deren letzte Änderung vor dem Stichtag liegt.
    `roles` = None → alle Spalten, sonst nur Aufgaben dieser Rollen (Sichtbarkeit).
    Liefert die Anzahl der archivierten Aufgaben."""
    sql = ("UPDATE tasks SET archived = 1 "
           "WHERE status = 'Erledigt' AND archived = 0 AND updated_at < ?")
    params = [before_iso]
    if roles is not None:
        roles = sorted(roles)
        if not roles:
            return 0
        sql += f" AND COALESCE(NULLIF(role,''),'inbox') IN ({','.join('?' * len(roles))})"
        params += roles
    with get_conn() as conn:
        cur = conn.execute(sql, params)
        # Archiviertes belegt keine Tage (nie eingeplant, wie Erledigt — d5c222d)
        conn.execute("DELETE FROM task_day_allocations WHERE task_id IN "
                     "(SELECT id FROM tasks WHERE archived = 1)")
        conn.commit()
        return cur.rowcount


def archive_done_project_tasks(before_iso):
    """Archiviert erledigte Aufgaben abgeschlossener Projekte, deren Projekt vor dem
    Stichtag erledigt wurde (projects.done_at < before_iso). Nur Status Erledigt — offene
    Aufgaben bleiben im Board. Zuordnung über Kunde+Projekt-Name (wie complete_project_tasks).
    Liefert die Anzahl der archivierten Aufgaben. Systemlauf ohne Sichtbarkeitsfilter."""
    sql = ("UPDATE tasks SET archived = 1 WHERE status = 'Erledigt' AND archived = 0 AND EXISTS ("
           "SELECT 1 FROM projects p JOIN customers c ON c.id = p.customer_id "
           "WHERE p.done = 1 AND p.done_at <> '' AND p.done_at < ? "
           "AND p.name = tasks.project AND c.name = tasks.customer)")
    with get_conn() as conn:
        cur = conn.execute(sql, [before_iso])
        conn.execute("DELETE FROM task_day_allocations WHERE task_id IN "
                     "(SELECT id FROM tasks WHERE archived = 1)")
        conn.commit()
        return cur.rowcount


def get_archived_tasks(q='', limit=500):
    with get_conn() as conn:
        if q:
            like = f'%{q}%'
            rows = conn.execute(
                "SELECT * FROM tasks WHERE archived = 1 AND (parent_task_id IS NULL OR parent_task_id = '') AND "
                "(title LIKE ? OR customer LIKE ? OR ticket_id LIKE ? OR project LIKE ?) "
                "ORDER BY updated_at DESC LIMIT ?",
                (like, like, like, like, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM tasks WHERE archived = 1 AND (parent_task_id IS NULL OR parent_task_id = '') "
                "ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [_row(r) for r in rows]


def get_task(task_id):
    with get_conn() as conn:
        row = conn.execute(
            'SELECT * FROM tasks WHERE id = ?', (task_id,)
        ).fetchone()
        return _row(row)


def create_task(data):
    task_id = str(uuid.uuid4())
    now = datetime.now().isoformat()
    parent_id = (data.get('parent_task_id') or '').strip()
    # Unteraufgaben erben Kunde/Projekt/Meilenstein der Hauptaufgabe und bekommen KEINE
    # eigene Ticketnummer (die Zeit wird für die Abrechnung dem Eltern-Ticket zugerechnet).
    if parent_id:
        parent = get_task(parent_id)
        if parent:
            data['customer']     = parent.get('customer', '')
            data['project']      = parent.get('project', '')
            data['milestone_id'] = parent.get('milestone_id', '')
    # Ohne externe Ticketnummer → interne Nummer aus dem Nummernkreis vergeben (falls aktiv) —
    # nicht für Unteraufgaben.
    elif not (data.get('ticket_id') or '').strip():
        tid = next_ticket_number()
        if tid:
            data['ticket_id'] = tid
    data['contact_id'] = valid_task_contact(data.get('customer', ''), data.get('contact_id', ''))
    with get_conn() as conn:
        conn.execute(
            '''INSERT INTO tasks
               (id, title, description, structured_description, customer, project,
                ticket_id, priority, status, role, due_date, tags,
                ai_reasoning, ai_confidence, participants, due_extensions,
                next_step, task_type, milestone_id, waiting_for_customer, followup_date,
                estimated_hours, manual_planning, change_request, created_by, created_via, parent_task_id, contact_id, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
            (
                task_id,
                data.get('title', ''),
                data.get('description', ''),
                data.get('structured_description', ''),
                data.get('customer', ''),
                data.get('project', ''),
                data.get('ticket_id', ''),
                data.get('priority', 'Mittel'),
                data.get('status', 'Neu'),
                data.get('role') or 'inbox',   # Issue #13: nie den nicht existierenden „pm“
                data.get('due_date', ''),
                data.get('tags', ''),
                data.get('ai_reasoning', ''),
                float(data.get('ai_confidence', 0.0)),
                data.get('participants', ''),
                int(data.get('due_extensions', 0)),
                data.get('next_step', ''),
                data.get('task_type', ''),
                data.get('milestone_id', ''),
                int(data.get('waiting_for_customer', 0)),
                data.get('followup_date', ''),
                float(data.get('estimated_hours') or 0),
                int(data.get('manual_planning', 0)),
                int(data.get('change_request') or 0),
                data.get('created_by', ''),
                data.get('created_via', ''),
                parent_id,
                data['contact_id'],
                now, now,
            )
        )
        conn.commit()
    # Unteraufgaben: kein Projekt-Stammsatz materialisieren (erben Projekt vom Parent).
    if not parent_id:
        # Neues Projekt? → Stammsatz + Grundlagen-Meilensteine materialisieren (idempotent),
        # damit die KI-Zuordnung Meilensteine vorfindet. Deckt manuelle Aufgabe, App,
        # Dispatch, Ingest je Ticket und HubSpot ab (alle laufen durch create_task).
        ensure_project(data.get('customer', ''), data.get('project', ''))
    link_task_ids([task_id])
    mark_adhoc(task_id, {**data, 'parent_task_id': parent_id})   # Issue #22
    if not parent_id:
        apply_budget_rules(task_id, username=data.get('created_by', ''))
    if data.get('milestone_id') and not (data.get('due_date') or '').strip():
        inherit_milestone_due(task_id)   # Frist aus dem Meilenstein (Setting milestone_due_inherit)
    task = get_task(task_id)
    schedule_task_days(task)   # tagesgenaue Verplanung, falls schon einem Mitarbeiter zugewiesen
    return task


# Vom Client NICHT direkt schreibbare Task-Felder (Server-Hoheit / Identität).
# Die Freigabespalten schreibt nur das Regelwerk (apply_budget_rules/set_budget_release).
_TASK_PROTECTED = {'id', 'created_at', 'updated_at', 'created_by', 'created_via', 'parent_task_id',
                   'budget_released', 'budget_approved_hours', 'budget_project_hours',
                   'budget_release_source', 'budget_released_by', 'budget_released_by_id',
                   'budget_released_at', 'paused_status', 'customer_id', 'project_id',
                   'budget_moved_hours', 'budget_moved_project_hours', 'recurring'}
_task_cols_cache = None


def task_columns():
    """Alle echten Spalten der tasks-Tabelle (aus dem Schema, gecacht)."""
    global _task_cols_cache
    if _task_cols_cache is None:
        with get_conn() as conn:
            _task_cols_cache = [r[1] for r in conn.execute("PRAGMA table_info(tasks)").fetchall()]
    return list(_task_cols_cache)


def writable_task_fields():
    """Schreibbare Task-Felder = Schema-Spalten minus geschützte. Neue Spalten sind
    damit automatisch per PUT schreibbar — kein Nachpflegen einer Whitelist mehr."""
    return [c for c in task_columns() if c not in _TASK_PROTECTED]


class StaleTaskError(Exception):
    """Die Aufgabe wurde seit dem Lesen durch den Client geändert (Lost-Update-Schutz)."""
    def __init__(self, current):
        super().__init__('stale')
        self.current = current


def series_owned_fields(task_id, data):
    """Felder aus `data`, die bei einer wiederkehrenden Aufgabe die Serie führt."""
    if not _SERIES_FIELDS & set(data):
        return set()
    with get_conn() as conn:
        row = conn.execute('SELECT budget_mode FROM task_series WHERE task_id=?', (task_id,)).fetchone()
    if not row:
        return set()
    return _SERIES_FIELDS & set(data) - (set() if row['budget_mode'] == 'running' else {'estimated_hours'})


def update_task(task_id, data, expected_updated_at=None, username='', from_series=False):
    """expected_updated_at: Versionsstand, den der Client gelesen hat. Ist er gesetzt, schreibt
    das UPDATE nur bei unverändertem `updated_at` (eine Anweisung, kein Zeitfenster) —
    sonst StaleTaskError. Ohne Angabe: Verhalten wie bisher (App, MCP, Ingest).
    from_series: Aufruf aus series.py, das die Serienfelder als Einziges schreibt."""
    if not from_series:
        owned = series_owned_fields(task_id, data)
        data = {k: v for k, v in data.items() if k not in owned}
    allowed = writable_task_fields()
    fields, values = [], []
    for key in allowed:
        if key in data:
            fields.append(f'{key} = ?')
            v = data[key]
            if key == 'remaining_hours':   # '' = wieder ableiten (NULL), sonst Zahl
                v = None if v in (None, '') else round(float(v), 2)
            values.append(v)
    if not fields:
        return get_task(task_id)
    # Ansprechpartner der Aufgabe nur, wenn er zum (ggf. neuen) Kunden gehört — ein
    # Kundenwechsel entwertet den bisherigen stillschweigend.
    if 'contact_id' in data or 'customer' in data:
        cur = get_task(task_id) or {}
        cust = data['customer'] if 'customer' in data else cur.get('customer', '')
        cid = data['contact_id'] if 'contact_id' in data else cur.get('contact_id', '')
        ok = valid_task_contact(cust, cid)
        if 'contact_id' in data:
            values[fields.index('contact_id = ?')] = ok
        elif ok != (cur.get('contact_id') or ''):
            fields.append('contact_id = ?')
            values.append(ok)
    before = get_task(task_id) if (_BUDGET_TRIGGER | _DEP_TRIGGER) & set(data) else None
    fields.append('updated_at = ?')
    values += [datetime.now().isoformat(), task_id]
    where, params = 'id = ?', values
    if expected_updated_at is not None:
        where += ' AND updated_at = ?'
        params = values + [expected_updated_at]
    with get_conn() as conn:
        cur = conn.execute(
            f'UPDATE tasks SET {", ".join(fields)} WHERE {where}', params
        )
        conn.commit()
        if expected_updated_at is not None and cur.rowcount == 0:
            raise StaleTaskError(get_task(task_id))
    if 'customer' in data or 'project' in data:
        link_task_ids([task_id])   # neuer Name → neue IDs (ADR 0001)
    if before and _BUDGET_TRIGGER & set(data):
        after = get_task(task_id)
        if after and _num(before.get('estimated_hours')) != _num(after.get('estimated_hours')):
            # Protokoll hier statt beim Aufrufer: so erscheint JEDE Änderung des Aufwands, und
            # die Anforderung/Freigabe der Erweiterung steht in der Historie danach.
            h = _num(after.get('estimated_hours'))
            log_activity(task_id, username, f'Aufwand → {_h(h)}' if h else 'Aufwand → —', kind='budget')
            log_budget_change(task_id, username, before.get('estimated_hours'), h)
        apply_budget_rules(task_id, before, username)
    # Meilenstein (neu) zugeordnet — auch durch die KI — und keine Frist → Meilensteintermin
    if data.get('milestone_id') and not (data.get('due_date') or '').strip():
        inherit_milestone_due(task_id)
    task = get_task(task_id)
    if task and _SCHEDULE_FIELDS & set(data):
        schedule_task_days(task)
    if before and task and _replanned(before, task):
        moved = resequence(task_id, before.get('due_date'), username)
        if moved:
            task = {**get_task(task_id), 'moved_successors': [m for m in moved if not m.get('self')]}
            if any(m.get('self') for m in moved):
                task['due_lifted'] = True
    if task and task.get('recurring') and not from_series and _SERIES_SYNC & set(data):
        import series
        series.sync(task_id, username)   # anderes Projekt, andere Person, wieder geöffnet
        task = get_task(task_id)
    return task


def _replanned(old, new):
    """Wurde die Aufgabe neu geplant (Frist, Zuständiger oder Aufwand wirklich anders)?"""
    return ((old.get('due_date') or '') != (new.get('due_date') or '')
            or (old.get('role') or '') != (new.get('role') or '')
            or _num(old.get('estimated_hours')) != _num(new.get('estimated_hours')))


# Felder, deren Änderung die Tagesplanung betrifft (Rolle, Aufwand, offen/geschlossen)
_BUDGET_TRIGGER = {'estimated_hours', 'customer', 'project'}   # → apply_budget_rules
_DEP_TRIGGER = {'due_date', 'role', 'estimated_hours', 'milestone_id'}   # → resequence (Verkettung)
_SCHEDULE_FIELDS = {'role', 'estimated_hours', 'remaining_hours', 'status', 'archived'}
_SERIES_FIELDS = {'due_date', 'remaining_hours', 'estimated_hours'}   # führt bei Serien series.py
_SERIES_SYNC = {'customer', 'project', 'role', 'status', 'archived'}   # → series.sync


def claim_inbox_task(task_id, role, manual_planning):
    """Schreibt role/manual_planning NUR, wenn die Aufgabe noch unverplant im Eingang
    liegt — eine einzige Anweisung, also kein Zeitfenster zwischen Prüfen und Schreiben.

    Rückgabe 0 heißt: jemand war schneller, oder die Aufgabe ist inzwischen erledigt,
    archiviert oder von Hand als „manuell planen" markiert worden. Der Aufrufer löst
    den Grund über ein anschließendes get_task() auf."""
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE tasks SET role = ?, manual_planning = ?, updated_at = ? "
            "WHERE id = ? AND role = 'inbox' AND manual_planning = 0 "
            "AND status <> 'Erledigt' AND archived = 0",
            (role, 1 if manual_planning else 0, datetime.now().isoformat(), task_id))
        conn.commit()
    if cur.rowcount:
        schedule_tasks([task_id])
        resequence(task_id)
    return cur.rowcount


def _claim_assigned(sets, params, task_id, expected_role, expected_due, username=''):
    """Gemeinsamer Kern der beiden Abwesenheits-Claims: schreibt NUR, wenn die
    Aufgabe noch so dasteht, wie die Aktionsliste sie gesehen hat (gleiche Rolle,
    gleiche Frist, offen, nicht archiviert) — eine Anweisung, kein Zeitfenster
    zwischen Prüfen und Schreiben. claim_inbox_task greift hier nicht: diese
    Aufgaben sind bereits zugewiesen."""
    with get_conn() as conn:
        cur = conn.execute(
            f"UPDATE tasks SET {sets}, updated_at = ? "
            "WHERE id = ? AND role = ? AND COALESCE(due_date, '') = ? "
            "AND status <> 'Erledigt' AND archived = 0",
            (*params, datetime.now().isoformat(), task_id, expected_role, expected_due or ''))
        conn.commit()
    if cur.rowcount:
        schedule_tasks([task_id])   # Übergabe = Rollenwechsel → Tage bei der neuen Person
        resequence(task_id, expected_due, username, log_own=False)   # der Aufrufer protokolliert selbst
    return cur.rowcount


def claim_task_reschedule(task_id, expected_role, expected_due, new_due, username=''):
    """Frist verschieben (Aktionsliste „verschieben"). Rückgabe 0 = Konflikt."""
    return _claim_assigned('due_date = ?', (new_due,), task_id, expected_role, expected_due, username)


def claim_task_handover(task_id, expected_role, expected_due, new_role, new_due=None, username=''):
    """An eine andere Rolle übergeben (Aktionsliste „umverteilen"), optional mit
    neuer Frist. manual_planning fällt weg — wie beim Umziehen von Hand."""
    if new_due is None:
        return _claim_assigned('role = ?, manual_planning = 0', (new_role,),
                               task_id, expected_role, expected_due, username)
    return _claim_assigned('role = ?, manual_planning = 0, due_date = ?', (new_role, new_due),
                           task_id, expected_role, expected_due, username)


def task_time_entry_hours(task_id):
    """Summe gebuchter Stunden einer Aufgabe + ihrer Unteraufgaben — Grundlage
    für den Löschschutz (routes.delete_task): Zeiten sind Abrechnungsgrundlage,
    ein Löschen darf sie nicht stillschweigend mitreißen (Audit 2026-10)."""
    with get_conn() as conn:
        sub_ids = [r['id'] for r in conn.execute(
            "SELECT id FROM tasks WHERE parent_task_id = ?", (task_id,)).fetchall()]
        ids = [task_id, *sub_ids]
        placeholders = ','.join('?' * len(ids))
        row = conn.execute(
            f"SELECT COALESCE(SUM(hours), 0) AS h FROM time_entries WHERE task_id IN ({placeholders})",
            ids).fetchone()
        return float(row['h'] or 0)


def delete_task(task_id):
    with get_conn() as conn:
        # Unteraufgaben (eine Ebene) mitlöschen — samt deren Kommentaren/Activity/Zeiten.
        sub_ids = [r['id'] for r in conn.execute(
            "SELECT id FROM tasks WHERE parent_task_id = ?", (task_id,)
        ).fetchall()]
        waiting = [r['successor_id'] for tid in [task_id, *sub_ids] for r in conn.execute(
            'SELECT successor_id FROM task_dependencies WHERE predecessor_id = ?', (tid,)).fetchall()]
        for tid in [task_id, *sub_ids]:
            conn.execute('DELETE FROM comments WHERE task_id = ?', (tid,))
            conn.execute('DELETE FROM activity WHERE task_id = ?', (tid,))
            conn.execute('DELETE FROM time_entries WHERE task_id = ?', (tid,))
            conn.execute('DELETE FROM email_sources WHERE task_id = ?', (tid,))
            conn.execute('DELETE FROM task_sources WHERE task_id = ?', (tid,))
            conn.execute('DELETE FROM task_assignments WHERE task_id = ?', (tid,))
            conn.execute('DELETE FROM task_day_allocations WHERE task_id = ?', (tid,))
            conn.execute('DELETE FROM budget_history WHERE task_id = ?', (tid,))
            conn.execute('DELETE FROM task_series WHERE task_id = ?', (tid,))
            conn.execute('DELETE FROM task_occurrences WHERE task_id = ?', (tid,))
            conn.execute('DELETE FROM calendar_links WHERE task_id = ?', (tid,))
            conn.execute('DELETE FROM task_dependencies WHERE predecessor_id = ? OR successor_id = ?', (tid, tid))
            conn.execute('DELETE FROM tasks WHERE id = ?', (tid,))
        conn.commit()
    schedule_tasks(waiting)                # ohne den Vorgänger planbar


def reorder_tasks(role, ordered_ids):
    """Set sort_order for tasks in a column based on the given ID list."""
    with get_conn() as conn:
        for idx, tid in enumerate(ordered_ids):
            conn.execute(
                'UPDATE tasks SET sort_order = ? WHERE id = ? AND role = ?',
                (idx + 1, tid, role),
            )
        conn.commit()


def get_employees():
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM employees ORDER BY role").fetchall()
        emps = {r['role']: dict(r) for r in rows}
        # Kalendertermine: Stunden, die je Tag von der Netto-Kapazität abgehen. Am Mitarbeiter,
        # damit jede Kapazitätsrechnung (hier, routes.py, core.js) dieselben Werte hat.
        for r in conn.execute("SELECT role, date, hours FROM calendar_loss"):
            if r['role'] in emps:
                emps[r['role']].setdefault('calendar_loss', {})[r['date']] = r['hours']
        return emps


def delete_employee(role):
    with get_conn() as conn:
        conn.execute('DELETE FROM employees WHERE role = ?', (role,))
        for table in ('calendar_connections', 'calendar_events', 'calendar_loss', 'calendar_links',
                      'calendar_access'):
            conn.execute(f'DELETE FROM {table} WHERE role = ?', (role,))
        conn.commit()


def update_employee(role, data):
    existing = get_employees().get(role, {})
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO employees (role, name, email, skills, team_id, location_id, erp_username, weekly_hours, buffer_pct, skill_tags, color, work_days, work_start, work_end, no_reassign) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(role) DO UPDATE SET "
            "name=excluded.name, email=excluded.email, skills=excluded.skills, "
            "team_id=excluded.team_id, location_id=excluded.location_id, erp_username=excluded.erp_username, "
            "weekly_hours=excluded.weekly_hours, buffer_pct=excluded.buffer_pct, skill_tags=excluded.skill_tags, "
            "color=excluded.color, work_days=excluded.work_days, "
            "work_start=excluded.work_start, work_end=excluded.work_end, no_reassign=excluded.no_reassign",
            (role,
             data.get('name',         existing.get('name', '')),
             data.get('email',        existing.get('email', '')),
             data.get('skills',       existing.get('skills', '')),
             data.get('team_id',      existing.get('team_id', '')),
             data.get('location_id',  existing.get('location_id', '')),
             data.get('erp_username', existing.get('erp_username', '')),
             float(data.get('weekly_hours', existing.get('weekly_hours', 0) or 0) or 0),
             min(90.0, max(0.0, float(data.get('buffer_pct', existing.get('buffer_pct', 0) or 0) or 0))),
             data.get('skill_tags',   existing.get('skill_tags', '')),
             data.get('color',        existing.get('color', '')),
             normalize_work_days(data['work_days']) if 'work_days' in data
             else existing.get('work_days', ''),
             str(data.get('work_start', existing.get('work_start', '')) or '').strip(),
             str(data.get('work_end',   existing.get('work_end', '')) or '').strip(),
             1 if data.get('no_reassign', existing.get('no_reassign', 0)) else 0),
        )
        conn.commit()
    rebuild_calendar_loss()   # Wochenstunden, Puffer, Arbeitszeit ändern den Abzug
    return get_employees().get(role, {})


def get_employee_by_erp_username(erp_username):
    """Case-insensitive Zuordnung einer CRM/ERP-Kennung zu einem Mitarbeiter.
    Matcht zuerst employees.erp_username, dann als Fallback employees.email
    (z.B. HubSpot-Owner werden über ihre E-Mail identifiziert)."""
    name = (erp_username or '').strip()
    if not name:
        return None
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM employees WHERE erp_username != '' AND LOWER(erp_username) = LOWER(?) LIMIT 1",
            (name,),
        ).fetchone()
        if not row:
            row = conn.execute(
                "SELECT * FROM employees WHERE email != '' AND LOWER(email) = LOWER(?) LIMIT 1",
                (name,),
            ).fetchone()
        return _row(row)


def batch_create_tasks(rows):
    """Insert multiple tasks in one transaction. Returns list of created task dicts."""
    now = datetime.now().isoformat()
    ids = []
    # Ticketnummern VOR dem Öffnen der Schreibtransaktion vergeben — next_ticket_number()
    # nutzt eine eigene Verbindung; würde es innerhalb der offenen Transaktion laufen,
    # blockiert SQLite (database is locked).
    for data in rows:
        if not (data.get('ticket_id') or '').strip():
            tid = next_ticket_number()
            if tid:
                data['ticket_id'] = tid
    with get_conn() as conn:
        for data in rows:
            task_id = str(uuid.uuid4())
            ids.append(task_id)
            try:
                est_hours = float(data.get('estimated_hours') or 0)
            except (TypeError, ValueError):
                est_hours = 0.0
            conn.execute(
                '''INSERT INTO tasks
                   (id, title, description, structured_description, customer, project,
                    ticket_id, priority, status, role, due_date, tags,
                    ai_reasoning, ai_confidence, participants, due_extensions,
                    next_step, task_type, estimated_hours, created_by, created_via,
                    created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                (
                    task_id,
                    data.get('title', ''),
                    data.get('description', ''),
                    '',
                    data.get('customer', ''),
                    data.get('project', ''),
                    data.get('ticket_id', ''),
                    data.get('priority', 'Mittel'),
                    data.get('status', 'Neu'),
                    data.get('role', 'inbox'),
                    data.get('due_date', ''),
                    data.get('tags', ''),
                    '', 0.0,
                    data.get('participants', ''),
                    int(data.get('due_extensions', 0)),
                    data.get('next_step', ''),
                    data.get('task_type', ''),
                    est_hours,
                    data.get('created_by', ''),
                    data.get('created_via', ''),
                    now, now,
                )
            )
        conn.commit()
    # Neue Projekte des Batches einmal je (Kunde, Projekt) materialisieren — synchron,
    # bevor der Import die Klassifizierungs-Threads startet, damit alle Aufgaben die
    # Grundlagen-Meilensteine vorfinden.
    for cust, proj in {(r.get('customer', ''), r.get('project', '')) for r in rows}:
        ensure_project(cust, proj)
    link_task_ids(ids)
    # In Zeilenreihenfolge: die ersten Aufgaben verbrauchen das Restbudget des Projekts
    for tid, r in zip(ids, rows):
        apply_budget_rules(tid, username=r.get('created_by', ''))
    with get_conn() as conn:
        ph = ','.join('?' * len(ids))
        created = [dict(r) for r in conn.execute(
            f'SELECT * FROM tasks WHERE id IN ({ph})', ids
        ).fetchall()]
    for t in created:   # Import landet meist im Eingang (no-op); mit Rolle → einplanen
        schedule_task_days(t)
    return created


def get_stats():
    """Returns per-role counts for the status bar."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT role, status, COUNT(*) as cnt FROM tasks "
            "WHERE archived = 0 GROUP BY role, status"
        ).fetchall()
    stats = {}
    for r in rows:
        role = r['role']
        if role not in stats:
            stats[role] = {'open': 0, 'blocked': 0, 'done': 0}
        if r['status'] in ('Neu', 'In Bearbeitung'):
            stats[role]['open'] += r['cnt']
        elif r['status'] == 'Zurückgestellt':
            stats[role]['blocked'] += r['cnt']
        elif r['status'] == 'Erledigt':
            stats[role]['done'] += r['cnt']
    return stats


# ── Overdue ────────────────────────────────────────────────────────────────

def get_overdue_tasks_grouped():
    """Return overdue tasks grouped by role: {role: [task_dict, ...]}."""
    today = date.today().isoformat()
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM tasks WHERE due_date != '' AND due_date < ? "
            "AND status IN ('Neu', 'In Bearbeitung') ORDER BY due_date ASC",
            (today,),
        ).fetchall()
    grouped = {}
    for r in rows:
        grouped.setdefault(r['role'], []).append(dict(r))
    return grouped


# ── Customers ──────────────────────────────────────────────────────────────

def get_customers():
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM customers ORDER BY name COLLATE NOCASE"
        ).fetchall()
        return [dict(r) for r in rows]


def normalize_domain(raw):
    """Eine Mail-Domain auf ihre Vergleichsform bringen: klein, ohne „www.",
    ohne Punkt am Ende. Nimmt auch eine ganze Adresse entgegen."""
    s = str(raw or '').strip().lower()
    if '@' in s:
        s = s.rsplit('@', 1)[-1]
    s = s.strip(' <>').rstrip('.')
    while s.startswith('www.'):
        s = s[4:]
    return s


def parse_domains(raw):
    """Kommagetrennte Domainliste → normalisierte, doppelfreie Liste."""
    out = []
    for part in str(raw or '').replace(';', ',').replace('\n', ',').split(','):
        d = normalize_domain(part)
        if d and d not in out:
            out.append(d)
    return out


_CUSTOMER_PROTECTED = {'id'}


def customer_columns():
    with get_conn() as conn:
        return [r[1] for r in conn.execute("PRAGMA table_info(customers)").fetchall()]


def writable_customer_fields():
    """Schreibbare Kundenfelder, aus dem Schema abgeleitet wie bei den Aufgaben: ein neues
    Kundenfeld braucht nur noch eine Migration — keine Spaltenliste zum Nachpflegen."""
    return [c for c in customer_columns() if c not in _CUSTOMER_PROTECTED]


def get_customer(cid):
    with get_conn() as conn:
        return _row(conn.execute("SELECT * FROM customers WHERE id=?", (cid,)).fetchone())


def _customer_values(data):
    """Nur schreibbare, vorhandene Felder; Texte getrimmt. email_domains läuft separat
    über set_customer_domains (globale Eindeutigkeit), name wird nie geleert."""
    out = {}
    for key in writable_customer_fields():
        if key not in data or key == 'email_domains':
            continue
        val = str(data[key] if data[key] is not None else '').strip()
        if key == 'name' and not val:
            continue
        out[key] = val
    return out


def create_customer(name, **fields):
    """Legt einen Kunden an. Weitere Felder (color, customer_number, email_domains,
    Anschrift …) als Schlüsselwörter — unbekannte werden verworfen."""
    cid = str(uuid.uuid4())
    values = _customer_values({**fields, 'name': name})
    values['name'] = str(name or '').strip()
    cols = ['id'] + list(values)
    with get_conn() as conn:
        conn.execute(
            f"INSERT INTO customers ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
            [cid, *values.values()])
        conn.commit()
    if fields.get('email_domains'):
        set_customer_domains(cid, fields['email_domains'])
    link_task_ids()   # Aufgaben, die den Namen schon tragen, hängen jetzt an der ID
    return get_customer(cid)


def update_customer(cid, data):
    """Teil-Update: nur Schlüssel, die im Dict stehen, werden geschrieben. Das gilt
    ausdrücklich auch für email_domains — ein Aufrufer, der das Feld nicht kennt, darf die
    gepflegten Domains nicht versehentlich leeren. Umbenennen zieht tasks.customer und
    email_sources.matched_customer mit (der Kunde hängt dort als Name, nicht als ID)."""
    values = _customer_values(data)
    with get_conn() as conn:
        row = conn.execute("SELECT name FROM customers WHERE id=?", (cid,)).fetchone()
        if not row:
            return None
        old_name = row['name']
        if values:
            conn.execute(
                f"UPDATE customers SET {', '.join(f'{k}=?' for k in values)} WHERE id=?",
                [*values.values(), cid])
        new_name = values.get('name', old_name)
        if old_name and old_name != new_name:
            conn.execute("UPDATE tasks SET customer=? WHERE customer_id=? "
                         "OR (customer_id='' AND customer=?)", (new_name, cid, old_name))
            conn.execute("UPDATE email_sources SET matched_customer=? WHERE matched_customer=?",
                         (new_name, old_name))
        conn.commit()
    if 'email_domains' in data and data['email_domains'] is not None:
        set_customer_domains(cid, data['email_domains'])
    return get_customer(cid)


def get_customer_domains(cid):
    with get_conn() as conn:
        row = conn.execute("SELECT email_domains FROM customers WHERE id=?", (cid,)).fetchone()
    return row['email_domains'] if row else ''


def set_customer_domains(cid, email_domains):
    """Domains eines Kunden setzen und **globale Eindeutigkeit** erzwingen: jede Domain,
    die bisher an einem anderen Kunden hing, wird dort entfernt. Ohne das wäre die
    Absender-Zuordnung mehrdeutig. Gibt die gespeicherte Liste als String zurück."""
    domains = parse_domains(email_domains)
    with get_conn() as conn:
        if domains:
            wanted = set(domains)
            rows = conn.execute(
                "SELECT id, email_domains FROM customers WHERE id != ? AND email_domains != ''",
                (cid,)).fetchall()
            for r in rows:
                keep = [d for d in parse_domains(r['email_domains']) if d not in wanted]
                if len(keep) != len(parse_domains(r['email_domains'])):
                    conn.execute("UPDATE customers SET email_domains=? WHERE id=?",
                                 (','.join(keep), r['id']))
        value = ','.join(domains)
        conn.execute("UPDATE customers SET email_domains=? WHERE id=?", (value, cid))
        conn.commit()
    return value


def find_customer_by_domain(domain):
    """Kunde zu einer Absender-Domain. Sucht exakt und danach schrittweise über die
    übergeordneten Domains (mail.firma.de → firma.de), damit Subdomains mitgreifen."""
    d = normalize_domain(domain)
    if not d:
        return None
    candidates = []
    parts = d.split('.')
    while len(parts) >= 2:
        candidates.append('.'.join(parts))
        parts = parts[1:]
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM customers WHERE email_domains != ''").fetchall()
    for cand in candidates:
        for r in rows:
            if cand in parse_domains(r['email_domains']):
                return dict(r)
    return None


def add_customer_domain(cid, domain):
    """Eine einzelne Domain ergänzen (Lernen aus manueller Zuordnung)."""
    d = normalize_domain(domain)
    if not d:
        return ''
    existing = parse_domains(get_customer_domains(cid))
    if d in existing:
        return ','.join(existing)
    return set_customer_domains(cid, ','.join(existing + [d]))


def remove_customer_domain(cid, domain):
    d = normalize_domain(domain)
    if not d:
        return ''
    keep = [x for x in parse_domains(get_customer_domains(cid)) if x != d]
    return set_customer_domains(cid, ','.join(keep))


def get_customer_by_number(customer_number):
    """Case-insensitives Mapping einer ERP/CRM-Kundennummer auf den Kundenstamm."""
    num = str(customer_number or '').strip()
    if not num:
        return None
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM customers WHERE customer_number != '' AND LOWER(customer_number) = LOWER(?) LIMIT 1",
            (num,),
        ).fetchone()
        return _row(row)


def get_customer_by_external_id(external_id):
    """Generisches Gegenstück zu get_customer_by_number — für Quellen ohne ERP-
    Kundennummer (aktuell: HubSpot-Firmen, external_id='hubspot:<company_id>')."""
    ext = str(external_id or '').strip()
    if not ext:
        return None
    with get_conn() as conn:
        return _row(conn.execute("SELECT * FROM customers WHERE external_id=?", (ext,)).fetchone())


def attach_customer_external_id(name, ext, source):
    """Wie attach_customer_number: nur ergänzen, nie eine vorhandene externe ID
    überschreiben (ein Kunde kann nicht nachträglich das Quellsystem wechseln)."""
    with get_conn() as conn:
        conn.execute(
            "UPDATE customers SET external_id=?, external_source=? "
            "WHERE name=? AND (external_id IS NULL OR external_id='')",
            (str(ext or '').strip(), str(source or '').strip(), name))
        conn.commit()


def customer_usage(cid):
    """Zählt Verwendungen eines Kunden — Grundlage für den Löschschutz (routes.py).
    tasks.customer/email_sources.matched_customer hängen als NAME (nicht ID) am Kunden,
    deshalb über den aktuellen Namen gezählt (Umbenennen zieht beide Spalten bereits mit,
    s. update_customer). Archivierte Aufgaben zählen bewusst mit — der Nutzer entscheidet
    sich sonst für „in_use=false" bei einem Kunden, dessen Historie nur archiviert ist."""
    cust = get_customer(cid)
    if not cust:
        return {'tasks': 0, 'projects': 0, 'emails': 0}
    name = cust['name']
    with get_conn() as conn:
        tasks_n = conn.execute(
            "SELECT COUNT(*) FROM tasks WHERE customer = ? COLLATE NOCASE", (name,)
        ).fetchone()[0]
        projects_n = conn.execute(
            "SELECT COUNT(*) FROM projects WHERE customer_id = ?", (cid,)
        ).fetchone()[0]
        emails_n = conn.execute(
            "SELECT COUNT(*) FROM email_sources WHERE matched_customer = ? COLLATE NOCASE", (name,)
        ).fetchone()[0]
    return {'tasks': tasks_n, 'projects': projects_n, 'emails': emails_n}


def customers_in_use(names):
    """Batch-Variante von customer_usage (nur das Bool „verwendet"), für GET /api/customers —
    eine gruppierte Abfrage statt N+1. names: Liste der Kundennamen in Reihenfolge der
    customers-Zeilen; Rückgabe ist ein Set der verwendeten Namen (NOCASE-normalisiert)."""
    if not names:
        return set()
    lowered = {n.lower() for n in names}
    with get_conn() as conn:
        used = set()
        for row in conn.execute("SELECT DISTINCT customer FROM tasks WHERE customer != ''"):
            if row[0].lower() in lowered:
                used.add(row[0].lower())
        for row in conn.execute("SELECT DISTINCT c.name FROM customers c "
                                 "JOIN projects p ON p.customer_id = c.id"):
            if row[0].lower() in lowered:
                used.add(row[0].lower())
        for row in conn.execute("SELECT DISTINCT matched_customer FROM email_sources "
                                 "WHERE matched_customer != ''"):
            if row[0].lower() in lowered:
                used.add(row[0].lower())
    return used


def delete_customer(cid):
    """Adressen, Ansprechpartner und Projekte (samt deren Meilensteinen) hängen am
    Kunden und gehen mit (wie Unteraufgaben bei delete_task/delete_project). Aufgaben
    bleiben unberührt — sie tragen Kunde/Projekt nur als Namenstext, keine Fremdschlüssel.
    Über die Route ist ein Kunde mit Projekten ohnehin nicht löschbar (Löschschutz seit
    v2.149, routes._customer_usage prüft projects.customer_id) — dieser Cascade ist die
    Absicherung auf DB-Ebene gegen jeden künftigen direkten Aufruf (sonst genau die
    verwaisten Projekte, die vor v2.149 entstehen konnten: customer_id zeigt ins Leere)."""
    with get_conn() as conn:
        proj_ids = [r['id'] for r in conn.execute(
            "SELECT id FROM projects WHERE customer_id=?", (cid,)).fetchall()]
        if proj_ids:
            ph = ','.join('?' * len(proj_ids))
            conn.execute(f"DELETE FROM milestones WHERE project_id IN ({ph})", proj_ids)
            conn.execute(f"DELETE FROM project_files WHERE project_id IN ({ph})", proj_ids)
            conn.execute(f"DELETE FROM projects WHERE id IN ({ph})", proj_ids)
        conn.execute("UPDATE tasks SET contact_id='' WHERE contact_id IN "
                     "(SELECT id FROM contacts WHERE customer_id=?)", (cid,))
        conn.execute("DELETE FROM contacts WHERE customer_id=?", (cid,))
        conn.execute("DELETE FROM customer_addresses WHERE customer_id=?", (cid,))
        conn.execute("DELETE FROM customers WHERE id=?", (cid,))
        conn.execute("UPDATE tasks SET customer_id='' WHERE customer_id=?", (cid,))
        conn.commit()


# ── Adressen & Ansprechpartner ─────────────────────────────────────────────

_ADDR_PROTECTED = {'id', 'customer_id', 'created_at', 'updated_at'}
_CONTACT_PROTECTED = {'id', 'customer_id', 'created_at', 'updated_at'}
_FLAG_FIELDS = {'is_primary', 'active'}
_NOTE_FIELDS = {'notes'}


def _table_fields(table, protected):
    with get_conn() as conn:
        cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
    return [c for c in cols if c not in protected]


def _clean_book_values(data, fields):
    out = {}
    for key in fields:
        if key not in data:
            continue
        v = data[key]
        if key in _FLAG_FIELDS:
            out[key] = 1 if v in (1, True, '1', 'true') else 0
        else:
            cap = 2000 if key in _NOTE_FIELDS else 20000 if key == 'location_ids' else 200
            out[key] = str(v if v is not None else '').strip()[:cap]
    return out


def get_customer_addresses(cid):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM customer_addresses WHERE customer_id=? "
            "ORDER BY is_primary DESC, label COLLATE NOCASE, created_at", (cid,)).fetchall()
        return [dict(r) for r in rows]


def get_customer_address(aid):
    with get_conn() as conn:
        return _row(conn.execute("SELECT * FROM customer_addresses WHERE id=?", (aid,)).fetchone())


def get_contacts(cid):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM contacts WHERE customer_id=? "
            "ORDER BY active DESC, is_primary DESC, last_name COLLATE NOCASE, "
            "first_name COLLATE NOCASE", (cid,)).fetchall()
        return [dict(r) for r in rows]


def pick_primary_contact(contacts):
    """Hauptansprechpartner aus einer Kontaktliste: der aktive mit is_primary,
    sonst der erste aktive. None, wenn es keinen aktiven gibt."""
    active = [p for p in contacts if p.get('active', 1)]
    return next((p for p in active if p.get('is_primary')), active[0] if active else None)


def resolve_contacts(pairs):
    """Ansprechpartner je (Kunde, Projekt[, Aufgaben-Kontakt]):
    {(kunde_klein, projekt_klein): {'contact', 'source'}}.
    Hat das Projekt einen aktiven Ansprechpartner (`projects.contact_id`), gilt er
    (source 'project'); sonst der Hauptansprechpartner des Kunden (source 'customer').
    Ein 3. Element im Paar ist `tasks.contact_id`: ist er beim Kunden aktiv, steht er
    zusätzlich unter dem Schlüssel (kunde_klein, projekt_klein, contact_id) mit source
    'task' und schlägt Projekt und Kunde. Paare ohne Stammsatz oder ohne aktiven Kontakt
    fehlen im Ergebnis."""
    wanted = set()
    for p in pairs:
        c, pr = str(p[0] or '').strip().lower(), str(p[1] or '').strip().lower()
        if c:
            wanted.add((c, pr, str(p[2] or '').strip() if len(p) > 2 else ''))
    if not wanted:
        return {}
    names = {c for c, _, _ in wanted}
    out = {}
    with get_conn() as conn:
        for cust in conn.execute("SELECT id, name FROM customers").fetchall():
            ckey = (cust['name'] or '').strip().lower()
            if ckey not in names:
                continue
            rows = conn.execute(
                "SELECT * FROM contacts WHERE customer_id=? "
                "ORDER BY active DESC, is_primary DESC, last_name COLLATE NOCASE, "
                "first_name COLLATE NOCASE", (cust['id'],)).fetchall()
            contacts = [dict(r) for r in rows]
            main = pick_primary_contact(contacts)
            by_id = {c['id']: c for c in contacts if c.get('active', 1)}
            projs = {(r['name'] or '').strip().lower(): r['contact_id'] or ''
                     for r in conn.execute(
                         "SELECT name, contact_id FROM projects WHERE customer_id=?",
                         (cust['id'],)).fetchall()}
            for c, pr, tcid in wanted:
                if c != ckey:
                    continue
                own = by_id.get(projs.get(pr, ''))
                if own:
                    out[(c, pr)] = {'contact': own, 'source': 'project'}
                elif main:
                    out[(c, pr)] = {'contact': main, 'source': 'customer'}
                if tcid and tcid in by_id:
                    out[(c, pr, tcid)] = {'contact': by_id[tcid], 'source': 'task'}
    return out


def get_contact(contact_id):
    with get_conn() as conn:
        return _row(conn.execute("SELECT * FROM contacts WHERE id=?", (contact_id,)).fetchone())


def get_contact_by_external_id(external_id):
    ext = str(external_id or '').strip()
    if not ext:
        return None
    with get_conn() as conn:
        return _row(conn.execute("SELECT * FROM contacts WHERE external_id=?", (ext,)).fetchone())


def get_address_by_external_id(cid, external_id):
    ext = str(external_id or '').strip()
    if not ext:
        return None
    with get_conn() as conn:
        return _row(conn.execute(
            "SELECT * FROM customer_addresses WHERE customer_id=? AND external_id=?",
            (cid, ext)).fetchone())


def create_customer_address(cid, data):
    """Wirft sqlite3.IntegrityError bei doppelter external_id desselben Kunden."""
    values = _clean_book_values(data, _table_fields('customer_addresses', _ADDR_PROTECTED))
    now = datetime.now().isoformat()
    aid = str(uuid.uuid4())
    cols = ['id', 'customer_id', 'created_at', 'updated_at', *values]
    with get_conn() as conn:
        conn.execute(
            f"INSERT INTO customer_addresses ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
            [aid, cid, now, now, *values.values()])
        if values.get('is_primary'):
            conn.execute("UPDATE customer_addresses SET is_primary=0 WHERE customer_id=? AND id!=?",
                         (cid, aid))
        conn.commit()
    return get_customer_address(aid)


def update_customer_address(aid, data):
    values = _clean_book_values(data, _table_fields('customer_addresses', _ADDR_PROTECTED))
    cur = get_customer_address(aid)
    if not cur:
        return None
    if values:
        values['updated_at'] = datetime.now().isoformat()
        with get_conn() as conn:
            conn.execute(
                f"UPDATE customer_addresses SET {', '.join(f'{k}=?' for k in values)} WHERE id=?",
                [*values.values(), aid])
            if values.get('is_primary'):
                conn.execute(
                    "UPDATE customer_addresses SET is_primary=0 WHERE customer_id=? AND id!=?",
                    (cur['customer_id'], aid))
            conn.commit()
    return get_customer_address(aid)


def delete_customer_address(aid):
    """Ansprechpartner, die an dieser Adresse hingen, bleiben erhalten — nur ohne Zuordnung."""
    with get_conn() as conn:
        conn.execute("UPDATE contacts SET address_id='' WHERE address_id=?", (aid,))
        conn.execute("DELETE FROM customer_addresses WHERE id=?", (aid,))
        conn.commit()


def _valid_address_id(cid, address_id):
    """Eine Zuordnung zählt nur, wenn die Adresse demselben Kunden gehört."""
    if not address_id:
        return ''
    a = get_customer_address(address_id)
    return address_id if a and a['customer_id'] == cid else ''


def create_contact(cid, data):
    """Wirft sqlite3.IntegrityError bei doppelter external_id."""
    values = _clean_book_values(data, _table_fields('contacts', _CONTACT_PROTECTED))
    values['address_id'] = _valid_address_id(cid, values.get('address_id', ''))
    if 'active' not in values:
        values['active'] = 1
    now = datetime.now().isoformat()
    pid = str(uuid.uuid4())
    cols = ['id', 'customer_id', 'created_at', 'updated_at', *values]
    with get_conn() as conn:
        conn.execute(
            f"INSERT INTO contacts ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
            [pid, cid, now, now, *values.values()])
        if values.get('is_primary'):
            conn.execute("UPDATE contacts SET is_primary=0 WHERE customer_id=? AND id!=?", (cid, pid))
        conn.commit()
    return get_contact(pid)


def update_contact(contact_id, data):
    cur = get_contact(contact_id)
    if not cur:
        return None
    values = _clean_book_values(data, _table_fields('contacts', _CONTACT_PROTECTED))
    if 'address_id' in values:
        values['address_id'] = _valid_address_id(cur['customer_id'], values['address_id'])
    if values:
        values['updated_at'] = datetime.now().isoformat()
        with get_conn() as conn:
            conn.execute(
                f"UPDATE contacts SET {', '.join(f'{k}=?' for k in values)} WHERE id=?",
                [*values.values(), contact_id])
            if values.get('is_primary'):
                conn.execute("UPDATE contacts SET is_primary=0 WHERE customer_id=? AND id!=?",
                             (cur['customer_id'], contact_id))
            conn.commit()
    return get_contact(contact_id)


def move_contact(contact_id, cid):
    """Ansprechpartner einem anderen Kunden zuordnen (Wechsel im Quellsystem). Adresse und
    Hauptkontakt-Kennzeichen gehören zum alten Kunden und werden zurückgesetzt."""
    with get_conn() as conn:
        conn.execute(
            "UPDATE contacts SET customer_id=?, address_id='', is_primary=0, updated_at=? WHERE id=?",
            (cid, datetime.now().isoformat(), contact_id))
        conn.execute("UPDATE projects SET contact_id='' WHERE contact_id=? AND customer_id<>?",
                     (contact_id, cid))
        conn.execute("UPDATE tasks SET contact_id='' WHERE contact_id=? AND LOWER(customer) <> "
                     "(SELECT LOWER(name) FROM customers WHERE id=?)", (contact_id, cid))
        conn.commit()


def delete_contact(contact_id):
    with get_conn() as conn:
        conn.execute("UPDATE projects SET contact_id='' WHERE contact_id=?", (contact_id,))
        conn.execute("UPDATE tasks SET contact_id='' WHERE contact_id=?", (contact_id,))
        conn.execute("DELETE FROM contacts WHERE id=?", (contact_id,))
        conn.commit()


# ── Comments ──────────────────────────────────────────────────────────────

def get_comments(task_id):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM comments WHERE task_id = ? ORDER BY created_at DESC",
            (task_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def create_comment(task_id, text, username='', user_id=''):
    cid = str(uuid.uuid4())
    now = datetime.now().isoformat()
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO comments (id, task_id, text, created_at, username, user_id) VALUES (?,?,?,?,?,?)",
            (cid, task_id, text.strip(), now, username, user_id),
        )
        conn.commit()
    return {'id': cid, 'task_id': task_id, 'text': text.strip(), 'created_at': now,
            'username': username, 'user_id': user_id}


def get_comment(comment_id):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM comments WHERE id = ?", (comment_id,)).fetchone()
        return dict(row) if row else None


# ── Zeiterfassung ─────────────────────────────────────────────────────────────

def get_time_entries(task_id):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM time_entries WHERE task_id = ? "
            "ORDER BY entry_date DESC, created_at DESC",
            (task_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def get_subtasks(parent_id):
    """Unteraufgaben einer Hauptaufgabe (inkl. Σ erfasster Stunden je Unteraufgabe)."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM tasks WHERE parent_task_id = ? ORDER BY sort_order ASC, created_at ASC",
            (parent_id,),
        ).fetchall()
        subs = [_row(r) for r in rows]
        for s in subs:
            booked = conn.execute(
                "SELECT COALESCE(SUM(hours), 0) FROM time_entries WHERE task_id = ?", (s['id'],)
            ).fetchone()[0]
            s['booked_hours'] = round(float(booked or 0), 2)
        return subs


def get_subtask_ids(parent_id):
    with get_conn() as conn:
        return [r['id'] for r in conn.execute(
            "SELECT id FROM tasks WHERE parent_task_id = ?", (parent_id,)
        ).fetchall()]


def get_time_entries_merged(task_id):
    """Zeiteinträge der Aufgabe UND ihrer Unteraufgaben (verschmolzen), je Eintrag mit
    Herkunft (subtask_id/subtask_title). Für die Zeitmaske der Hauptaufgabe."""
    sub_ids = get_subtask_ids(task_id)
    ids = [task_id, *sub_ids]
    ph = ','.join('?' * len(ids))
    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT te.*, t.title AS subtask_title, t.role AS subtask_role, t.parent_task_id AS te_parent "
            f"FROM time_entries te LEFT JOIN tasks t ON t.id = te.task_id "
            f"WHERE te.task_id IN ({ph}) ORDER BY te.entry_date DESC, te.created_at DESC",
            ids,
        ).fetchall()
    out = []
    for r in rows:
        e = dict(r)
        # subtask_id/-title nur für tatsächliche Unteraufgaben-Einträge setzen
        if e.get('te_parent'):
            e['subtask_id'] = e['task_id']
        else:
            e['subtask_id'] = ''
            e['subtask_title'] = e['subtask_role'] = ''
        e.pop('te_parent', None)
        out.append(e)
    return out


def booked_on_day(employee_role, day, exclude_id=''):
    """Bereits gebuchte Stunden einer Person an einem Tag."""
    with get_conn() as conn:
        return float(conn.execute(
            'SELECT COALESCE(SUM(hours),0) FROM time_entries WHERE employee_role=? AND entry_date=? AND id<>?',
            (employee_role, day, exclude_id)).fetchone()[0])


def get_time_entry(entry_id):
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM time_entries WHERE id = ?", (entry_id,)
        ).fetchone()
        return dict(row) if row else None


def create_time_entry(task_id, data, username='', user_id=''):
    """data ist bereits normalisiert (routes._normalize_time_entry)."""
    eid = str(uuid.uuid4())
    now = datetime.now().isoformat()
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO time_entries (id, task_id, username, user_id, employee_role, entry_date, "
            "start_time, end_time, hours, activity_type, text, over_budget_reason, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (eid, task_id, username, user_id, data['employee_role'], data['entry_date'],
             data['start_time'], data['end_time'], data['hours'], data['activity_type'],
             data.get('text', ''), data.get('over_budget_reason', ''), now),
        )
        conn.commit()
    replan_after_booking(task_id)
    return get_time_entry(eid)


def update_time_entry(entry_id, data):
    with get_conn() as conn:
        conn.execute(
            "UPDATE time_entries SET employee_role=?, entry_date=?, start_time=?, "
            "end_time=?, hours=?, activity_type=?, text=?, over_budget_reason=? WHERE id=?",
            (data['employee_role'], data['entry_date'], data['start_time'],
             data['end_time'], data['hours'], data['activity_type'],
             data.get('text', ''), data.get('over_budget_reason', ''), entry_id),
        )
        conn.commit()
    entry = get_time_entry(entry_id)
    if entry:
        replan_after_booking(entry.get('task_id'))
    return entry


def replan_after_booking(task_id):
    """Gebuchte Zeit senkt den Restaufwand — die Tagesplanung der Aufgabe und ihrer
    Hauptaufgabe (deren Ist enthält die Unteraufgaben) zieht nach (Issue #26)."""
    task = get_task(task_id) if task_id else None
    if not task:
        return
    schedule_task_by_id(task_id)
    if task.get('parent_task_id'):
        schedule_task_by_id(task['parent_task_id'])


# ── Überbuchungs-Freigabe (Projekt-Owner) ────────────────────────────────────

def set_review(entry_id, status, ai_verdict=None, ai_comment=None, by=None):
    """Prüfstatus eines Zeiteintrags setzen (nur Review-Spalten)."""
    sets, params = ['review_status=?'], [status]
    if ai_verdict is not None:
        sets.append('review_ai_verdict=?'); params.append(ai_verdict)
    if ai_comment is not None:
        sets.append('review_ai_comment=?'); params.append(str(ai_comment)[:500])
    if by is not None:
        sets.append('review_by=?'); params.append(by)
        sets.append('review_at=?'); params.append(datetime.now().isoformat())
    params.append(entry_id)
    with get_conn() as conn:
        conn.execute(f"UPDATE time_entries SET {', '.join(sets)} WHERE id=?", params)
        conn.commit()


def query_time_entries(task_id='', customer='', project='', role='', d_from='', d_to='', limit=200):
    """Zeiteinträge mit Aufgabenkontext, gefiltert (Kunde/Projekt als Teilstring; Unteraufgaben
    erben Kunde/Projekt der Hauptaufgabe). Neueste zuerst."""
    sql = ("SELECT te.*, t.title AS task_title, t.ticket_id AS task_ticket, "
           "COALESCE(NULLIF(t.customer,''), p.customer, '') AS task_customer, "
           "COALESCE(NULLIF(t.project,''), p.project, '') AS task_project "
           "FROM time_entries te JOIN tasks t ON t.id = te.task_id "
           "LEFT JOIN tasks p ON p.id = t.parent_task_id WHERE 1=1")
    args = []
    if task_id:
        sql += " AND (te.task_id = ? OR t.parent_task_id = ?)"
        args += [task_id, task_id]
    if customer:
        sql += " AND LOWER(COALESCE(NULLIF(t.customer,''), p.customer, '')) LIKE ?"
        args.append(f"%{customer.lower()}%")
    if project:
        sql += " AND LOWER(COALESCE(NULLIF(t.project,''), p.project, '')) LIKE ?"
        args.append(f"%{project.lower()}%")
    if role:
        sql += " AND te.employee_role = ?"
        args.append(role)
    if d_from:
        sql += " AND te.entry_date >= ?"
        args.append(d_from)
    if d_to:
        sql += " AND te.entry_date <= ?"
        args.append(d_to)
    sql += " ORDER BY te.entry_date DESC, te.created_at DESC LIMIT ?"
    args.append(int(limit))
    with get_conn() as conn:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]


def list_open_reviews():
    """Alle Zeiteinträge mit offener Überbuchungs-Freigabe inkl. Aufgabenkontext."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT te.*, t.title AS task_title, t.ticket_id AS task_ticket, "
            "t.customer AS task_customer, t.project AS task_project, "
            "t.estimated_hours AS task_budget "
            "FROM time_entries te JOIN tasks t ON t.id = te.task_id "
            "WHERE te.review_status='open' ORDER BY te.created_at").fetchall()
    return [dict(r) for r in rows]


def create_split_entry(src, hours, start_time, end_time, activity_type):
    """Neuer Zeiteintrag als Teil eines aufgeteilten Eintrags (erbt Text/Begründung/Besitzer)."""
    eid = str(uuid.uuid4())
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO time_entries (id, task_id, username, user_id, employee_role, entry_date, "
            "start_time, end_time, hours, activity_type, text, over_budget_reason, created_at, "
            "review_status, split_of) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (eid, src['task_id'], src.get('username', ''), src.get('user_id', ''),
             src['employee_role'], src['entry_date'], start_time, end_time, hours,
             activity_type, src.get('text', ''), src.get('over_budget_reason', ''),
             datetime.now().isoformat(), 'split', src['id']))
        conn.commit()
    return get_time_entry(eid)


def set_time_entry_split(entry_id, hours, start_time, end_time):
    """Ursprungseintrag nach dem Aufteilen kürzen (nur Zeitfelder + Status)."""
    with get_conn() as conn:
        conn.execute("UPDATE time_entries SET hours=?, start_time=?, end_time=? WHERE id=?",
                     (hours, start_time, end_time, entry_id))
        conn.commit()


def set_over_reason_if(entry_id, text, expected_old):
    """Begründung per KI-Ausformulierung ersetzen — nur wenn seit Start unverändert (CAS)."""
    with get_conn() as conn:
        cur = conn.execute("UPDATE time_entries SET over_budget_reason=? WHERE id=? AND over_budget_reason=?",
                           (text, entry_id, expected_old))
        conn.commit()
        return cur.rowcount > 0


def delete_time_entry(entry_id):
    entry = get_time_entry(entry_id)
    with get_conn() as conn:
        conn.execute("DELETE FROM time_entries WHERE id = ?", (entry_id,))
        conn.commit()
    if entry:
        replan_after_booking(entry.get('task_id'))


def set_time_entry_text(entry_id, text):
    """Nur den Leistungstext ersetzen — für die KI-Ausformulierung im Hintergrund."""
    with get_conn() as conn:
        conn.execute("UPDATE time_entries SET text = ? WHERE id = ?", (text, entry_id))
        conn.commit()


def set_time_entry_text_if(entry_id, text, expected_old):
    """Wie set_time_entry_text, aber nur, wenn der Text seit dem Start der
    KI-Ausformulierung unverändert ist (Compare-and-Set). Ohne das überschrieb
    eine verspätet zurückkommende KI-Antwort eine inzwischen vom Menschen
    gemachte manuelle Korrektur (Audit 2026-10) — anders als die bereits
    geschützte Titel-Rechtschreibprüfung (routes.auto_correct_title_async).
    Rückgabe: True, wenn geschrieben wurde."""
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE time_entries SET text = ? WHERE id = ? AND text = ?",
            (text, entry_id, expected_old))
        conn.commit()
        return cur.rowcount > 0


def _time_entries_filter(since, until, employee_role):
    where, params = "", []
    if since:
        where += " AND te.entry_date >= ?"
        params.append(since)
    if until:
        where += " AND te.entry_date <= ?"
        params.append(until)
    if employee_role:
        where += " AND te.employee_role = ?"
        params.append(employee_role)
    return where, params


def time_report(since='', until='', projects=None):
    """Monatsauswertung (Issue #23): Ist-Stunden im Zeitraum je Projekt, Auftraggeber,
    Mitarbeiter und Leistungsart. `projects` = Menge (Kunde, Projekt) als Einschränkung
    (Projektleiter), None = alle. Rückgabe (report, entries)."""
    entries = get_all_time_entries(since=since, until=until, limit=500000)
    if projects is not None:
        entries = [e for e in entries if ((e.get('customer') or ''), (e.get('project') or '')) in projects]
    free = non_budget_activity_types()
    emps = get_employees()
    groups = {'project': {}, 'customer': {}, 'employee': {}, 'activity': {}}

    def add(kind, key, e, **label):
        g = groups[kind].setdefault(key, {**label, 'hours': 0.0, 'counting': 0.0})
        h = float(e.get('hours') or 0)
        g['hours'] += h
        if (e.get('activity_type') or '') not in free:
            g['counting'] += h

    for e in entries:
        c, p = e.get('customer') or '', e.get('project') or ''
        add('project', (c, p), e, customer=c, project=p)
        add('customer', c, e, customer=c)
        r = e.get('employee_role') or ''
        add('employee', r, e, role=r, name=(emps.get(r) or {}).get('name') or r)
        a = e.get('activity_type') or ''
        add('activity', a, e, activity_type=a, counts=a not in free)
    out = {}
    for kind, g in groups.items():
        rows = sorted(g.values(), key=lambda x: -x['hours'])
        for r in rows:
            r['hours'], r['counting'] = round(r['hours'], 2), round(r['counting'], 2)
        out[kind] = rows
    out['total'] = round(sum(float(e.get('hours') or 0) for e in entries), 2)
    out['entries'] = len(entries)
    return out, entries


def get_all_time_entries(since='', until='', employee_role='', limit=5000, cursor=None):
    """Alle Zeiteinträge (übergreifend) inkl. Ticket-Kontext — für Auswertungen
    über die API und die Ingest-Schnittstelle (z. B. Abrechnung im ERP).
    Unteraufgaben-Zeit wird dem Eltern-Ticket zugerechnet (verschmolzen); der Titel
    der Unteraufgabe bleibt als `subtask_title` erhalten (Kontext für den Leistungstext).
    Stabile Reihenfolge `(entry_date, created_at, id)` absteigend; `cursor` =
    `(entry_date, created_at, id)` des letzten bereits gelieferten Eintrags
    (Keyset-Paginierung — kein Verlust, keine Doppellieferung)."""
    query = ("SELECT te.*, "
             "COALESCE(NULLIF(p.ticket_id,''), t.ticket_id) AS ticket_id, "
             "COALESCE(p.title, t.title) AS task_title, "
             "COALESCE(p.customer, t.customer) AS customer, "
             "COALESCE(p.project, t.project) AS project, "
             "CASE WHEN t.parent_task_id IS NOT NULL AND t.parent_task_id != '' THEN t.title ELSE '' END AS subtask_title "
             "FROM time_entries te "
             "LEFT JOIN tasks t ON t.id = te.task_id "
             "LEFT JOIN tasks p ON p.id = t.parent_task_id "
             "WHERE 1=1")
    where, params = _time_entries_filter(since, until, employee_role)
    query += where
    if cursor:
        d, c, i = cursor
        query += (" AND (te.entry_date < ? OR (te.entry_date = ? AND "
                  "(COALESCE(te.created_at,'') < ? OR (COALESCE(te.created_at,'') = ? AND te.id < ?))))")
        params += [d, d, c, c, i]
    query += " ORDER BY te.entry_date DESC, COALESCE(te.created_at,'') DESC, te.id DESC LIMIT ?"
    params.append(limit)
    with get_conn() as conn:
        return [dict(r) for r in conn.execute(query, params).fetchall()]


def count_time_entries(since='', until='', employee_role=''):
    """Gesamtzahl der Zeiteinträge zu denselben Filtern (für `total` der Ingest-Antwort)."""
    where, params = _time_entries_filter(since, until, employee_role)
    with get_conn() as conn:
        return conn.execute("SELECT COUNT(*) FROM time_entries te WHERE 1=1" + where,
                            params).fetchone()[0]


# ── Aufgabenverkettung ────────────────────────────────────────────────────────

class DependencyError(ValueError):
    """Ungültige Verkettung; `code` ∈ missing | self | duplicate | parent_child | cycle."""
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _dep_is_open(status, archived):
    """Ein Vorgänger blockiert, solange er weder erledigt noch archiviert ist
    („Zurückgestellt" zählt als offen)."""
    return status != 'Erledigt' and not archived


def get_dependencies(task_id):
    """{'predecessors': [...], 'successors': [...]} — je Eintrag id/title/status/due_date/
    role/ticket_id/customer/archived/open. Sichtbarkeit filtert die Route."""
    cols = 't.id, t.title, t.status, t.due_date, t.role, t.ticket_id, t.customer, t.archived'
    with get_conn() as conn:
        preds = conn.execute(
            f'SELECT {cols} FROM task_dependencies d JOIN tasks t ON t.id = d.predecessor_id '
            'WHERE d.successor_id = ? ORDER BY t.due_date, t.title', (task_id,)).fetchall()
        succs = conn.execute(
            f'SELECT {cols} FROM task_dependencies d JOIN tasks t ON t.id = d.successor_id '
            'WHERE d.predecessor_id = ? ORDER BY t.due_date, t.title', (task_id,)).fetchall()

    def _fmt(r):
        d = dict(r)
        d['open'] = _dep_is_open(d['status'], d['archived'])
        return d
    return {'predecessors': [_fmt(r) for r in preds], 'successors': [_fmt(r) for r in succs]}


def dependency_edges():
    """Alle Kanten [(predecessor_id, successor_id)] — Grundlage der Kaskaden-/Risikorechnung."""
    with get_conn() as conn:
        return [(r['predecessor_id'], r['successor_id']) for r in conn.execute(
            'SELECT predecessor_id, successor_id FROM task_dependencies').fetchall()]


def _dep_reachable(conn, start, target):
    """Ist `target` von `start` aus über Nachfolger-Kanten erreichbar? (Zyklenprüfung)"""
    seen, stack = set(), [start]
    while stack:
        cur = stack.pop()
        if cur == target:
            return True
        if cur in seen:
            continue
        seen.add(cur)
        stack.extend(r['successor_id'] for r in conn.execute(
            'SELECT successor_id FROM task_dependencies WHERE predecessor_id = ?', (cur,)).fetchall())
    return False


def add_dependency(predecessor_id, successor_id, username=''):
    """Kante anlegen. Wirft DependencyError bei Selbstbezug, unbekannter Aufgabe,
    Eltern↔Unteraufgabe-Paar, Duplikat oder Zyklus."""
    if predecessor_id == successor_id:
        raise DependencyError('self', 'Eine Aufgabe kann nicht von sich selbst abhängen.')
    with get_conn() as conn:
        rows = {r['id']: r['parent_task_id'] or '' for r in conn.execute(
            'SELECT id, parent_task_id FROM tasks WHERE id IN (?, ?)',
            (predecessor_id, successor_id)).fetchall()}
        if predecessor_id not in rows or successor_id not in rows:
            raise DependencyError('missing', 'Aufgabe nicht gefunden.')
        if rows[predecessor_id] == successor_id or rows[successor_id] == predecessor_id:
            raise DependencyError('parent_child',
                                  'Hauptaufgabe und Unteraufgabe lassen sich nicht verketten.')
        if conn.execute('SELECT 1 FROM task_dependencies WHERE predecessor_id=? AND successor_id=?',
                        (predecessor_id, successor_id)).fetchone():
            raise DependencyError('duplicate', 'Diese Verkettung besteht bereits.')
        if conn.execute('SELECT 1 FROM task_series WHERE task_id IN (?, ?)',
                        (predecessor_id, successor_id)).fetchone():
            raise DependencyError('series', 'Eine wiederkehrende Aufgabe lässt sich nicht verketten, '
                                            'ihre Termine stehen fest.')
        # Neue Kante pred→succ schließt einen Kreis, wenn pred schon von succ aus erreichbar ist.
        if _dep_reachable(conn, successor_id, predecessor_id):
            raise DependencyError('cycle', 'Die Verkettung würde einen Kreis bilden.')
        dep_id = str(uuid.uuid4())
        conn.execute(
            'INSERT INTO task_dependencies (id, predecessor_id, successor_id, created_at, created_by) '
            'VALUES (?,?,?,?,?)',
            (dep_id, predecessor_id, successor_id, datetime.now().isoformat(), username or ''))
        conn.commit()
    return dep_id


def remove_dependency(predecessor_id, successor_id):
    with get_conn() as conn:
        cur = conn.execute('DELETE FROM task_dependencies WHERE predecessor_id=? AND successor_id=?',
                           (predecessor_id, successor_id))
        conn.commit()
    if cur.rowcount:
        schedule_tasks([successor_id])     # wartete evtl. auf die Planung dieses Vorgängers
    return cur.rowcount > 0


def open_predecessors(task_id):
    """Noch offene Vorgänger einer Aufgabe (id/title/status/due_date)."""
    return [p for p in get_dependencies(task_id)['predecessors'] if p['open']]


def newly_free_successors(task_id):
    """Nachfolger, die offen sind und nach dem Erledigen von `task_id` keinen offenen
    Vorgänger mehr haben — Grundlage der Freigabe-Meldung."""
    free = []
    for s in get_dependencies(task_id)['successors']:
        if s['status'] == 'Erledigt' or s['archived']:
            continue
        if not open_predecessors(s['id']):
            free.append(s)
    return free


# Verbindliche Reihenfolge: ein Nachfolger wird nie vor seinem Vorgänger geplant — weder bei der
# Frist noch in der Tagesplanung. Gerechnet wird mit Positionen (Tag, Anteil): welcher Teil des
# Arbeitstags bis dahin verbraucht ist. Beide dürfen am selben Tag liegen, solange die Stunden
# hineinpassen; der Rest läuft auf die Folgetage. Der Anteil gilt auch zwischen zwei Personen
# mit verschieden langen Arbeitstagen (4 von 8 h = halber Tag).
# Bestehende Planung fasst nichts davon an: geprüft wird nur, wenn sich Frist, Aufwand oder
# Zuständiger ändern bzw. Tage neu verteilt werden.

_DEP_DEFAULT_CAP = 8.0     # ohne Mitarbeiter (Eingang) oder ohne gepflegte Kapazität


def _iso_date(value):
    try:
        return date.fromisoformat(str(value or '')[:10])
    except ValueError:
        return None


class _DepCtx:
    """Momentaufnahme aller verketteten Aufgaben samt Ende ihrer Tagesplanung."""

    def __init__(self, conn):
        self.pred_of, self.succ_of = {}, {}
        for r in conn.execute('SELECT predecessor_id AS p, successor_id AS s FROM task_dependencies'):
            self.pred_of.setdefault(r['s'], []).append(r['p'])
            self.succ_of.setdefault(r['p'], []).append(r['s'])
        linked = '(SELECT predecessor_id FROM task_dependencies UNION SELECT successor_id FROM task_dependencies)'
        self.rows = {r['id']: dict(r) for r in conn.execute(
            'SELECT id, title, role, customer, status, archived, due_date, estimated_hours, priority '
            f'FROM tasks WHERE id IN {linked}')}
        self.last = {r['task_id']: (r['d'], r['h'], r['role']) for r in conn.execute(
            'SELECT a.task_id, a.date AS d, SUM(a.hours) AS h, MAX(a.role) AS role FROM task_day_allocations a '
            'JOIN (SELECT task_id, MAX(date) AS d FROM task_day_allocations '
            f'WHERE task_id IN {linked} GROUP BY task_id) m ON m.task_id = a.task_id AND m.d = a.date '
            'GROUP BY a.task_id')}
        self.due = {tid: _iso_date(r['due_date']) for tid, r in self.rows.items()}
        self._emps = get_employees()
        self._holidays = get_holidays()
        self._free, self._absences = {}, {}

    def open_preds(self, tid):
        return [p for p in self.pred_of.get(tid, ()) if p in self.rows
                and _dep_is_open(self.rows[p]['status'], self.rows[p]['archived'])]

    def _emp(self, role):
        emp = self._emps.get(role) if role not in ('', 'inbox') else None
        return emp if emp and _daily_rate(emp) > 0 else None

    def cap(self, role):
        emp = self._emp(role)
        return _daily_rate(emp) if emp else _DEP_DEFAULT_CAP

    def _day_cap(self, role, d):
        emp = self._emp(role)
        if role not in self._free:
            self._free[role] = holiday_dates(emp, self._holidays)
            self._absences[role] = get_absences(role=role) if emp else []
        if d.isoweekday() not in work_days(emp) or d.isoformat() in self._free[role]:
            return 0.0
        cap = self.cap(role) * (1 - absence_factor(d, self._absences[role]))
        return max(0.0, cap - calendar_loss_on(emp, d.isoformat()))

    def walk(self, role, pos, hours):
        """Position nach `hours` Arbeit ab `pos`, ohne die übrige Auslastung der Person."""
        if hours <= _EPS:
            return pos
        (d, frac), cap, rest = pos, self.cap(role), hours
        for _ in range(_SCHEDULE_MAX_DAYS):
            used = cap * frac
            take = min(rest, max(0.0, self._day_cap(role, d) - used))
            rest -= take
            if rest <= _EPS:
                return d, min(1.0, (used + take) / cap)
            d, frac = d + timedelta(days=1), 0.0
        return pos

    def plan_end(self, tid, stack=()):
        """Ende laut Tagesplanung; None ohne verplante Tage oder wenn die Aufgabe ruht."""
        last = self.last.get(tid)
        if not last or tid in stack or self.rows[tid]['status'] in _SCHEDULE_CLOSED:
            return None
        d = _iso_date(last[0])
        start, _hold = self.plan_start(tid, stack)
        frac = start[1] if start and start[0] == d else 0.0
        return d, min(1.0, frac + last[1] / self.cap(last[2]))

    def plan_start(self, tid, stack=()):
        """(früheste Startposition der Tagesplanung, wartet): wartet = ein Vorgänger hat weder
        verplante Tage noch eine Frist — dann ist der Start noch nicht bestimmbar."""
        best, stack = None, (*stack, tid)
        for p in self.open_preds(tid):
            if p in stack:
                continue
            pos = self.plan_end(p, stack) or self.due_pos(p, stack)
            if pos is None:
                return None, True
            best = max(best, pos) if best else pos
        return best, False

    def due_pos(self, tid, stack=()):
        """Position, an der die Aufgabe laut Frist fertig ist (Tagesplanung, falls früher)."""
        if tid in stack:
            return None
        plan, d, r = self.plan_end(tid, stack), self.due.get(tid), self.rows[tid]
        if not d:
            return plan
        cap, hours = self.cap(r['role']), _num(r['estimated_hours'])
        frac = ((hours % cap) / cap or 1.0) if hours > _EPS else 0.0
        starts = [x for x in (self.due_pos(p, (*stack, tid)) for p in self.open_preds(tid)) if x]
        if starts:
            end = self.walk(r['role'], max(starts), hours)
            if end[0] >= d:
                frac = end[1] if end[0] == d else 1.0
        return min(plan, (d, frac)) if plan else (d, frac)

    def min_due(self, tid, role=None, hours=None):
        """(früheste zulässige Frist, id des bremsenden Vorgängers) oder (None, '')."""
        r = self.rows.get(tid)
        pos = {p: self.due_pos(p, (tid,)) for p in self.open_preds(tid)} if r else {}
        pos = {p: x for p, x in pos.items() if x}
        if not pos:
            return None, ''
        end = self.walk(r['role'] if role is None else role, max(pos.values()),
                        _num(r['estimated_hours'] if hours is None else hours))[0]
        latest = {p: max(x[0], self.due.get(p) or x[0]) for p, x in pos.items()}
        return max(end, *latest.values()), max(pos, key=lambda p: (latest[p], pos[p]))

    def chain(self, tid):
        """Alle erreichbaren Nachfolger, Vorgänger zuerst."""
        order, seen = [], set()

        def visit(n):
            for m in self.succ_of.get(n, ()):
                if m not in seen:
                    seen.add(m)
                    visit(m)
            order.append(n)
        visit(tid)
        return order[-2::-1]


def has_dependencies(task_id):
    with get_conn() as conn:
        return bool(conn.execute('SELECT 1 FROM task_dependencies WHERE predecessor_id=? OR successor_id=? LIMIT 1',
                                 (task_id, task_id)).fetchone())


def dependency_min_due(task_id, role=None, hours=None):
    """Früheste zulässige Frist laut offenen Vorgängern: {'earliest', 'id', 'title', 'role'} oder
    None. role/hours = Stand nach einer noch nicht gespeicherten Änderung."""
    if not has_dependencies(task_id):
        return None
    with get_conn() as conn:
        ctx = _DepCtx(conn)
    d, pred = ctx.min_due(task_id, role, hours)
    if not d:
        return None
    return {'earliest': d.isoformat(), 'id': pred, 'title': ctx.rows[pred]['title'],
            'role': ctx.rows[pred]['role'] or 'inbox'}


def dependency_violation(task, due):
    """dependency_min_due, falls `due` für diese (offene) Aufgabe zu früh wäre, sonst None.
    task = Stand nach der Änderung (role, estimated_hours, status)."""
    d = _iso_date(due)
    if not d or not _schedule_open(task):
        return None
    low = dependency_min_due(task['id'], task.get('role') or 'inbox', _num(task.get('estimated_hours')))
    return low if low and d.isoformat() < low['earliest'] else None


def dependency_plan(task_id, new_due=None, old_due=None):
    """Vorschau der Folgetermine, wenn die Frist von `task_id` auf `new_due` gesetzt wird.
    Schreibt nichts. Ein Nachfolger, dessen Frist zu früh läge (_DepCtx.min_due), rückt um die
    Verschiebung seines Vorgängers nach, mindestens auf die früheste zulässige Frist —
    transitiv über die ganze Kette. Erledigte, zurückgestellte und archivierte Aufgaben sowie
    Nachfolger ohne Frist bleiben unberührt.
    Ohne new_due wird der gespeicherte Stand geprüft, einschließlich `task_id` selbst.
    old_due = Frist VOR der Änderung, falls sie schon gespeichert ist.
    Rückgabe: {'moves': [{id,title,role,customer,old_due,new_due,delta_days,via}], 'skipped': n}"""
    if not has_dependencies(task_id):
        return {'moves': [], 'skipped': 0}
    with get_conn() as conn:
        ctx = _DepCtx(conn)
    holidays = global_holiday_dates()
    before = dict(ctx.due)
    if old_due:
        before[task_id] = _iso_date(old_due)
    if new_due:
        ctx.due[task_id] = _iso_date(new_due)
    moves, skipped = [], 0
    for n in ([] if new_due else [task_id]) + ctx.chain(task_id):
        r, cur = ctx.rows.get(n), ctx.due.get(n)
        if not r or r['status'] in _GOLIVE_SKIP_STATUS or r['archived'] or not cur:
            skipped += 1
            continue
        low, via = ctx.min_due(n)
        if not low or cur >= low:
            continue
        new, was, now = low, before.get(via), ctx.due.get(via)
        if was and now and now > was:      # Abstand zum Vorgänger beibehalten
            new = max(low, _iso_date(shift_iso(cur.isoformat(), (now - was).days, holidays)) or low)
        moves.append({'id': n, 'title': r['title'], 'role': r['role'], 'customer': r['customer'],
                      'old_due': r['due_date'], 'new_due': new.isoformat(),
                      'delta_days': (new - cur).days, 'via': ctx.rows[via]['title']})
        ctx.due[n] = new
    return {'moves': moves, 'skipped': skipped}


def _notice_dep_moved(move, actor):
    """Glockenhinweis an die Zuständigen einer automatisch nachgerückten Aufgabe."""
    detail = json.dumps({'title': move['title'], 'pred': move['via'], 'due': move['new_due']}, ensure_ascii=False)
    for uid in users_by_employee_role(move['role'], exclude_username=actor or ''):
        add_notice(uid, 'dep_moved', 1, detail, task_id=move['id'])


def settle_dependencies(task_id, old_due=None, username='', log_own=True):
    """Nach einer neuen Planung (Frist, Aufwand, Zuständiger geändert) die Reihenfolge herstellen:
    eine eigene zu frühe Frist anheben, dann die Folgekette nachrücken. Die Oberfläche lehnt zu
    frühe Fristen vorher ab (routes, mcp) — angehoben wird also nur, was Automatik schreibt oder
    was durch mehr Aufwand zu früh wurde. Rückgabe: verschobene Nachfolger (wie dependency_plan);
    Eintrag der Aufgabe selbst trägt 'self': True."""
    if not has_dependencies(task_id):
        return []
    actor, done = username or 'Planung', []
    task = get_task(task_id) or {}
    low = dependency_violation(task, task.get('due_date')) if task else None
    if low and claim_task_due(task_id, task['due_date'], low['earliest']):
        if log_own:
            log_activity(task_id, actor, f'Fällig bis → {low["earliest"]} (nicht vor dem Vorgänger: {low["title"]})')
        done.append({'id': task_id, 'title': task['title'], 'role': task['role'], 'via': low['title'],
                     'old_due': task['due_date'], 'new_due': low['earliest'], 'self': True})
        task['due_date'] = low['earliest']
    plan = dependency_plan(task_id, task.get('due_date') or None, old_due)
    for m in plan['moves']:
        if m['id'] != task_id and claim_task_due(m['id'], m['old_due'], m['new_due']):
            log_activity(m['id'], actor, f'Fällig bis → {m["new_due"]} (mit Vorgänger verschoben: {m["via"]})')
            _notice_dep_moved(m, username)
            done.append(m)
    return done


# ── Aktivitätsprotokoll ───────────────────────────────────────────────────────

def log_activity(task_id, username, action, kind=''):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO activity (id, task_id, username, action, created_at, kind) VALUES (?,?,?,?,?,?)",
            (str(uuid.uuid4()), task_id, username, action, datetime.now().isoformat(), kind),
        )
        conn.commit()


def get_activity(task_id, limit=30):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM activity WHERE task_id = ? ORDER BY created_at DESC LIMIT ?",
            (task_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]


# ── Budgethistorie (Änderungen an tasks.estimated_hours) ──────────────────────

def log_budget_change(task_id, username, old_hours, new_hours, kind='', user_id='',
                      project_id='', note=''):
    """kind: '' = Aufwand geändert · auto_release | release | extension_open |
    extension_release | extension_auto | revoke = Freigabe-Vorgänge (old/new = freigegebene
    Stunden) · project_budget = Projektbudget geändert (project_id statt task_id)."""
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO budget_history (id, task_id, username, old_hours, new_hours, created_at, "
            "kind, user_id, project_id, note) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (str(uuid.uuid4()), task_id, username,
             float(old_hours or 0), float(new_hours or 0), datetime.now().isoformat(),
             kind, user_id, project_id, note),
        )
        conn.commit()


def get_budget_history(task_id, limit=50):
    """Nur Aufwandsänderungen (Abschnitt „Budgetverlauf"); Freigaben zeigt get_task_history."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM budget_history WHERE task_id = ? AND COALESCE(kind,'') = '' ORDER BY created_at DESC LIMIT ?",
            (task_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]


# Vor Einführung von activity.kind geschriebene Budgetvorgänge am Text erkennen
_BUDGET_ACTIONS = ('Aufwand →', 'Budget überschritten', 'Überbuchung ')
_CREATED_ACTIONS = ('Aufgabe erstellt', 'Unteraufgabe erstellt')


def get_task_history(task_id, limit=1000):
    """Vollständige Aufgabenhistorie (neueste zuerst); `budget` markiert Budgetvorgänge.
    Die Anlage steht immer ganz unten: eine automatische Freigabe entsteht noch während
    des Anlegens und trüge sonst den früheren Zeitstempel."""
    rows = [{'id': a['id'], 'username': a.get('username') or '', 'action': a['action'],
             'created_at': a['created_at'],
             'budget': a.get('kind') == 'budget' or a['action'].startswith(_BUDGET_ACTIONS)}
            for a in get_activity(task_id, limit)]
    rows.sort(key=lambda r: r['action'].startswith(_CREATED_ACTIONS))
    return rows


# ── Budgetfreigabe ────────────────────────────────────────────────────────────
# Einzige Stelle, die die budget_*-Spalten schreibt. Alle Werte in Stunden, nur
# Hauptaufgaben (Unteraufgaben sind Teil des Hauptbudgets, es gilt deren Freigabe).
#   aus Projektbudget gedeckt = min(budget_project_hours, estimated_hours)
#   außerhalb Projektbudget   = Rest bis estimated_hours
#   offen                     = estimated_hours − budget_approved_hours

_budget_lock = threading.RLock()   # Rest lesen + verbrauchen ist eine Einheit
_BUDGET_EPS = 1e-6


def _num(v):
    try:
        return max(0.0, float(v or 0))
    except (TypeError, ValueError):
        return 0.0


def _signed(v):
    """Wie _num, aber mit Vorzeichen (umgebuchte Stunden können negativ sein)."""
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _h(v):
    v = _num(v)
    return f"{v:g} h".replace('.', ',')


def task_budget_parts(task):
    """Aufteilung einer Hauptaufgabe: Summen und offene Anteile, gedeckt/außerhalb."""
    est = _num(task.get('estimated_hours'))
    approved = min(est, _num(task.get('budget_approved_hours'))) if task.get('budget_released') else 0.0
    covered = min(est, _num(task.get('budget_project_hours')))
    # Budgetklärung: aus dem Projektbudget umgebuchte bzw. nachgetragene Stunden sind verteilt
    covered_all = covered + _num(task.get('budget_moved_project_hours'))
    return {'estimated': est, 'approved': approved, 'open': est - approved,
            'distributed': covered_all, 'distributed_open': max(0.0, covered - approved),
            'outside': est - covered,
            'outside_open': max(0.0, est - covered - max(0.0, approved - covered))}


def project_budget_summary(customer, project):
    """Projektbudget, daraus verteilt (`distributed.requests` = davon Neuanforderungen),
    außerhalb des Projektbudgets: Neuanforderungen (`requests`, tasks.change_request) und alles
    Übrige (`over`), je Summe + davon offen, sowie der Rest.
    `budget`/`remaining` None = kein Projektbudget hinterlegt. Zählt alle Hauptaufgaben,
    auch erledigte und archivierte — ihr Budget ist verbraucht."""
    row = get_project_by_names(customer, project)
    budget = row.get('budget_hours') if row else None
    parts = [(bool(t.get('change_request')), task_budget_parts(t))
             for t in get_tasks_by_project(customer, project)] if project else []

    def total(key, flags=(True, False)):
        return {'total': round(sum(p[key] for cr, p in parts if cr in flags), 2),
                'open': round(sum(p[key + '_open'] for cr, p in parts if cr in flags), 2)}
    distributed = total('distributed')
    dist = distributed['total']
    return {'budget': budget,
            'distributed': {**distributed, 'requests': total('distributed', (True,))},
            'requests': total('outside', (True,)),
            'over': total('outside', (False,)),
            'remaining': None if budget is None else round(float(budget) - dist, 2)}


UNRELEASED_MODES = ('block', 'warn', 'allow')


def unreleased_mode():
    """Zeiterfassung ohne Budgetfreigabe: block (Standard) | warn | allow."""
    mode = get_settings().get('time_unreleased_mode') or ''
    return mode if mode in UNRELEASED_MODES else 'block'


def _write_budget(task_id, **cols):
    with get_conn() as conn:
        conn.execute(f"UPDATE tasks SET {', '.join(c + '=?' for c in cols)} WHERE id=?",
                     [*cols.values(), task_id])
        conn.commit()


def _budget_event(task_id, kind, username, old, new, text, user_id='', note=''):
    log_budget_change(task_id, username, old, new, kind=kind, user_id=user_id, note=note)
    log_activity(task_id, username, text, kind='budget')


def apply_budget_rules(task_id, old=None, username=''):
    """Nach jeder Anlage (old=None) und jeder Änderung von Aufwand/Kunde/Projekt:
    Was VOLLSTÄNDIG ins Restbudget des Projekts passt, ist automatisch freigegeben; alles
    andere liegt außerhalb des Projektbudgets bzw. ist eine offene Erweiterung und wartet auf set_budget_release.
    Bereits freigegebene Stunden bleiben bei einer Erhöhung freigegeben."""
    with _budget_lock:
        t = get_task(task_id)
        if not t or t.get('parent_task_id'):
            return
        est = _num(t.get('estimated_hours'))
        released = bool(t.get('budget_released'))
        approved = _num(t.get('budget_approved_hours')) if released else 0.0
        covered = _num(t.get('budget_project_hours'))
        source = t.get('budget_release_source') or ''
        now = datetime.now().isoformat()
        auto = {'budget_released': 1, 'budget_release_source': 'project', 'budget_released_by': '',
                'budget_released_by_id': '', 'budget_released_at': now}

        def rest():
            return project_budget_summary(t.get('customer', ''), t.get('project', ''))['remaining']

        moved = old is not None and any((old.get(k) or '') != (t.get(k) or '')
                                        for k in ('customer', 'project'))
        if old is None or moved:
            if moved and covered:
                _write_budget(task_id, budget_project_hours=0)
                covered = 0.0
            r = rest()
            if r is not None and r > _BUDGET_EPS and est <= r + _BUDGET_EPS:
                cols = {'budget_project_hours': est, 'budget_approved_hours': est}
                if not released or source == 'project':
                    cols.update(auto)
                _write_budget(task_id, **cols)
                if not released or est > approved + _BUDGET_EPS:
                    _budget_event(task_id, 'auto_release', username, approved, est,
                                  f'Budget automatisch freigegeben: {_h(est)} aus dem Projektbudget')
                return
            if moved and released and source == 'project':
                _write_budget(task_id, budget_released=0, budget_approved_hours=0,
                              budget_release_source='', budget_released_at='')
                _budget_event(task_id, 'revoke', username, approved, 0,
                              'Budgetfreigabe entfallen: Projekt gewechselt', note='Projekt gewechselt')
                return
            if not moved:
                return
        # Aufwand gesenkt: freigegebene und gedeckte Stunden mitnehmen (Projektbudget wird frei)
        if est < approved - _BUDGET_EPS or est < covered - _BUDGET_EPS:
            _write_budget(task_id, budget_approved_hours=min(approved, est) if released else 0,
                          budget_project_hours=min(covered, est))
            return
        if not released or est <= approved + _BUDGET_EPS or \
                (old is not None and _num(old.get('estimated_hours')) == est):
            return
        # Aufwand erhöht, Aufgabe war freigegeben
        more = est - approved
        r = rest()
        if r is not None and r > _BUDGET_EPS and more <= r + _BUDGET_EPS:
            _write_budget(task_id, budget_approved_hours=est, budget_project_hours=min(est, covered + more))
            _budget_event(task_id, 'extension_auto', username, approved, est,
                          f'Budgeterweiterung automatisch freigegeben: +{_h(more)} aus dem Projektbudget')
        elif approved <= _BUDGET_EPS and source == 'project':
            # ohne Aufwand automatisch freigegeben, der erste Aufwand passt nicht mehr
            _write_budget(task_id, budget_released=0, budget_release_source='', budget_released_at='')
            _budget_event(task_id, 'revoke', username, 0, 0,
                          f'Budgetfreigabe entfallen: {_h(est)} übersteigen das restliche Projektbudget',
                          note='Restbudget reicht nicht')
        else:
            _budget_event(task_id, 'extension_open', username, approved, est,
                          f'Budgeterweiterung angefordert: +{_h(more)} (freigegeben sind {_h(approved)})')


def change_request_error(task, parent=None):
    """Neuanforderung gültig? `task` = Stand nach dem Speichern. Sie braucht ein Projekt und als
    eigenständige Aufgabe ein eigenes Budget; als Unteraufgabe nutzt sie das der Hauptaufgabe
    (Stunden werden von Hand verteilt). Rückgabe (code, Text) oder None."""
    if not task.get('change_request'):
        return None
    if not str((parent or task).get('project') or '').strip():
        return 'change_request_project', 'Ein Nachtrag braucht ein Projekt.'
    if not parent and _num(task.get('estimated_hours')) <= 0:
        return ('change_request_budget', 'Ein eigenständiger Nachtrag braucht ein Budget — '
                'bitte den Aufwand in Stunden angeben.')
    return None


def _cover_from_project(task_id):
    """Freigegebene, aber noch nicht vom Projektbudget gedeckte Stunden decken, wenn sie
    VOLLSTÄNDIG in den Rest passen (gleiche Regel wie die automatische Freigabe). Sonst
    bleiben sie außerhalb des Projektbudgets. Aufruf nur unter _budget_lock (Issue #11)."""
    t = get_task(task_id)
    if not t or t.get('parent_task_id') or not t.get('budget_released'):
        return
    p = task_budget_parts(t)
    uncovered = p['approved'] - p['distributed']
    if uncovered <= _BUDGET_EPS:
        return
    r = project_budget_summary(t.get('customer', ''), t.get('project', ''))['remaining']
    if r is not None and uncovered <= r + _BUDGET_EPS:
        _write_budget(task_id, budget_project_hours=p['distributed'] + uncovered)


def set_budget_release(task_id, released, username='', user_id=''):
    """Manuelle Freigabe (immer über den vollen aktuellen Aufwand, schließt eine offene
    Erweiterung ein) oder Rücknahme. Ohne Wirkung, wenn der Zustand schon stimmt."""
    with _budget_lock:
        t = get_task(task_id)
        if not t or t.get('parent_task_id'):
            return t
        p = task_budget_parts(t)
        was = bool(t.get('budget_released'))
        now = datetime.now().isoformat()
        if released:
            if was and p['open'] <= _BUDGET_EPS:
                return t
            extension = was
            _write_budget(task_id, budget_released=1, budget_approved_hours=p['estimated'],
                          budget_release_source='user', budget_released_by=username,
                          budget_released_by_id=user_id, budget_released_at=now, updated_at=now)
            _budget_event(task_id, 'extension_release' if extension else 'release', username,
                          p['approved'], p['estimated'],
                          f"Budgeterweiterung freigegeben: +{_h(p['open'])} (gesamt {_h(p['estimated'])})"
                          if extension else 'Budget freigegeben'
                          + (f": {_h(p['estimated'])}" if p['estimated'] else ' (ohne Stundenangabe)'),
                          user_id)
            _cover_from_project(task_id)
        elif was:
            _write_budget(task_id, budget_released=0, budget_approved_hours=0,
                          budget_release_source='', budget_released_by='',
                          budget_released_by_id='', budget_released_at='', updated_at=now)
            _budget_event(task_id, 'revoke', username, p['approved'], 0,
                          'Budgetfreigabe zurückgenommen', user_id)
        return get_task(task_id)


# ── Monatssperre der Zeiterfassung (Issue #23) ───────────────────────────────

_MONTH_RE = re.compile(r'^\d{4}-(0[1-9]|1[0-2])$')


def locked_months():
    """Gesperrte Monate ('JJJJ-MM'), aufsteigend. Setting time_locked_months (JSON-Liste)."""
    try:
        raw = json.loads(get_settings().get('time_locked_months') or '[]')
    except (ValueError, TypeError):
        raw = []
    return sorted({m for m in raw if isinstance(m, str) and _MONTH_RE.match(m)}) if isinstance(raw, list) else []


def time_periods(today=None):
    """Monate der Zeiterfassung für die Übersicht im Admin-Bereich, neuester zuerst:
    [{month, hours, entries, locked}]. Lückenlos vom ersten gebuchten Monat bis heute (höchstens
    zehn Jahre zurück, damit ein Tippfehler im Datum nicht hunderte Zeilen erzeugt), dazu jeder
    weitere Monat mit Buchungen oder Sperre."""
    with get_conn() as conn:
        booked = {r['m']: (r['h'] or 0, r['n']) for r in conn.execute(
            "SELECT substr(entry_date, 1, 7) AS m, SUM(hours) AS h, COUNT(*) AS n "
            "FROM time_entries GROUP BY m").fetchall() if _MONTH_RE.match(r['m'] or '')}
    locked = set(locked_months())
    today = today or date.today()
    months = set(booked) | locked | {today.strftime('%Y-%m')}
    first, (y, m) = min(months), (today.year, today.month)
    for _ in range(120):
        key = f'{y:04d}-{m:02d}'
        if key < first:
            break
        months.add(key)
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    return [{'month': k, 'hours': round(booked.get(k, (0, 0))[0], 2), 'entries': booked.get(k, (0, 0))[1],
             'locked': k in locked} for k in sorted(months, reverse=True)]


def month_locked(entry_date, months=None):
    """Liegt das Datum (JJJJ-MM-TT) in einem gesperrten Monat? Rückgabe der Monat oder ''."""
    m = str(entry_date or '')[:7]
    return m if m and m in (locked_months() if months is None else months) else ''


# ── Budgetklärung (ADR 0002, Issue #22) ──────────────────────────────────────

ADHOC_SOURCES = ('erp', 'hubspot', 'outlook')   # Aufgaben aus Tickets sind vorbelegt ad hoc


def mark_adhoc(task_id, data):
    """Nach der Anlage: Ad-hoc-Kennzeichen aus der Eingabe oder aus der Quelle (Tickets)."""
    flag = data.get('adhoc')
    if flag is None:
        flag = (data.get('created_via') or '') in ADHOC_SOURCES
    if flag and not data.get('parent_task_id'):
        with get_conn() as conn:
            conn.execute("UPDATE tasks SET adhoc=1 WHERE id=?", (task_id,))
            conn.commit()


def task_budget(task):
    """Budget einer Hauptaufgabe (GLOSSARY): freigegebene Stunden + umgebuchte. Ohne Freigabe 0."""
    return round(task_budget_parts(task)['approved'] + _signed(task.get('budget_moved_hours')), 2)


def counting_booked_map(task_ids):
    """Gebuchte Stunden je Hauptaufgabe (eigene + Unteraufgaben), nur Leistungsarten, die gegen
    das Budget zählen — {id: h}."""
    free = sorted(non_budget_activity_types())
    ids = [t for t in task_ids if t]
    out = {}
    if not ids:
        return out
    ex = (" AND te.activity_type NOT IN (" + ','.join('?' * len(free)) + ")") if free else ''
    with get_conn() as conn:
        for i in range(0, len(ids), 400):
            chunk = ids[i:i + 400]
            q = (f"SELECT t.id, (SELECT COALESCE(SUM(te.hours), 0) FROM time_entries te "
                 f" WHERE (te.task_id = t.id OR te.task_id IN (SELECT s.id FROM tasks s WHERE s.parent_task_id = t.id))"
                 f"{ex}) AS h FROM tasks t WHERE t.id IN ({','.join('?' * len(chunk))})")
            for r in conn.execute(q, [*free, *chunk]):
                out[r['id']] = float(r['h'] or 0)
    return out


def clarification(task, counting=None, booked=None):
    """Budgetklärung einer Hauptaufgabe: offen = Prognose (zählende Stunden + Restaufwand) − Budget.
    Nur für Aufgaben mit Freigabe oder Ad-hoc-Aufgaben (andere warten auf die Freigabe).
    Rückgabe {budget, forecast, actual, open, relevant}."""
    if counting is None:
        counting = counting_booked_map([task['id']]).get(task['id'], 0.0)
    if booked is None:
        booked = float(task.get('booked_hours') or 0) if 'booked_hours' in task else \
            booked_hours_map([task['id']]).get(task['id'], 0.0)
    rest = task_figures(task, booked)['remaining']
    budget = task_budget(task)
    forecast = round(counting + rest, 2)
    relevant = bool(task.get('budget_released') or task.get('adhoc')) and not task.get('parent_task_id')
    open_h = round(max(0.0, forecast - budget), 2) if relevant else 0.0
    return {'budget': budget, 'forecast': forecast, 'actual': round(counting, 2), 'open': open_h,
            'relevant': relevant}


def project_clarifications(tasks):
    """{task_id: clarification} für eine Aufgabenliste (eine Abfrage je Kennzahl)."""
    top = [t for t in tasks if not t.get('parent_task_id')]
    ids = [t['id'] for t in top]
    counting, booked = counting_booked_map(ids), booked_hours_map(ids)
    return {t['id']: clarification(t, counting.get(t['id'], 0.0), booked.get(t['id'], 0.0)) for t in top}


class ClarifyError(ValueError):
    def __init__(self, code, text):
        super().__init__(text)
        self.code = code


def _move_budget(task_id, delta, delta_project=0.0):
    t = get_task(task_id)
    _write_budget(task_id, budget_moved_hours=round(_signed(t.get('budget_moved_hours')) + delta, 2),
                  budget_moved_project_hours=round(_signed(t.get('budget_moved_project_hours')) + delta_project, 2),
                  updated_at=datetime.now().isoformat())


def _convert_to_warranty(task_id, hours, warranty):
    """Gebuchte, budgetzählende Zeit der Aufgabe (und ihrer Unteraufgaben) auf die
    Gewährleistungs-Leistungsart umstellen, neueste zuerst; ein Eintrag wird bei Bedarf geteilt."""
    free = non_budget_activity_types()
    ids = [task_id] + get_subtask_ids(task_id)
    with get_conn() as conn:
        rows = [dict(r) for r in conn.execute(
            f"SELECT * FROM time_entries WHERE task_id IN ({','.join('?' * len(ids))}) "
            "ORDER BY entry_date DESC, created_at DESC", ids)]
    left = hours
    locked = locked_months()
    for e in rows:
        if left <= _BUDGET_EPS:
            break
        if (e.get('activity_type') or '') in free or month_locked(e.get('entry_date'), locked):
            continue
        h = float(e.get('hours') or 0)
        if h <= left + _BUDGET_EPS:
            with get_conn() as conn:
                conn.execute("UPDATE time_entries SET activity_type=? WHERE id=?", (warranty, e['id']))
                conn.commit()
            left -= h
            continue
        keep = round(h - left, 2)
        st, en = e.get('start_time') or '', e.get('end_time') or ''
        mid = ''
        if st and en:
            sh, sm = map(int, st.split(':'))
            m = sh * 60 + sm + int(round(keep * 60))
            mid = f'{m // 60:02d}:{m % 60:02d}'
        set_time_entry_split(e['id'], keep, st, mid if mid else en)
        create_split_entry(e, round(left, 2), mid, en if mid else '', warranty)
        left = 0
    return round(hours - max(left, 0), 2)


def resolve_clarification(task_id, transfers=(), addendum=0.0, warranty=0.0, username='', user_id=''):
    """Klärt (anteilig) die offenen Stunden einer Aufgabe:
    transfers = [(quelle, h)] mit quelle 'project' (unverteiltes Projektbudget) oder einer
    Aufgaben-ID desselben Projekts (nur deren ungenutztes Budget = Budget − Prognose);
    addendum = Nachtrag (Auftraggeber gibt frei, das Projektbudget steigt);
    warranty = gebuchte Stunden, die auf die Gewährleistungs-Leistungsart wechseln.
    Alles oder nichts: prüft zuerst, schreibt dann. ClarifyError bei Verstoß."""
    with _budget_lock:
        t = get_task(task_id)
        if not t or t.get('parent_task_id'):
            raise ClarifyError('not_found', 'Aufgabe nicht gefunden.')
        c = clarification(t)
        if not c['relevant']:
            raise ClarifyError('not_relevant', 'Für diese Aufgabe gibt es keine Budgetklärung '
                                               '(Budget noch nicht freigegeben).')
        transfers = [(str(s), round(_num(h), 2)) for s, h in transfers if _num(h) > 0]
        addendum, warranty = round(_num(addendum), 2), round(_num(warranty), 2)
        total = sum(h for _s, h in transfers) + addendum + warranty
        if total <= _BUDGET_EPS:
            raise ClarifyError('empty', 'Bitte Stunden für mindestens einen Ausgang angeben.')
        if total > c['open'] + 0.005:
            raise ClarifyError('too_much', f"Offen sind nur {_h(c['open'])}.")
        customer, project = t.get('customer') or '', t.get('project') or ''
        proj = get_project_by_names(customer, project) if project else None
        from_project = sum(h for s, h in transfers if s == 'project')
        if transfers and not project:
            raise ClarifyError('no_project', 'Umbuchen geht nur innerhalb eines Projekts.')
        if from_project:
            rest = project_budget_summary(customer, project)['remaining']
            if rest is None or from_project > rest + 0.005:
                raise ClarifyError('project_budget', 'Das unverteilte Projektbudget reicht nicht '
                                   f"(frei: {_h(rest or 0)}).")
        sources = {}
        for s, h in transfers:
            if s == 'project':
                continue
            src = get_task(s)
            if not src or src['id'] == task_id or src.get('parent_task_id') or \
                    (src.get('customer') or '') != customer or (src.get('project') or '') != project:
                raise ClarifyError('bad_source', 'Umbuchen nur aus einer Hauptaufgabe desselben Projekts.')
            sources[s] = sources.get(s, 0.0) + h
        for s, h in sources.items():
            sc = clarification(get_task(s))
            unused = round(sc['budget'] - sc['forecast'], 2)
            if h > unused + 0.005:
                raise ClarifyError('source_budget', f"„{get_task(s).get('title', '')}“ hat nur "
                                   f"{_h(max(unused, 0))} ungenutztes Budget.")
        if warranty:
            locked = locked_months()
            if locked:   # Einträge in gesperrten Monaten bleiben unverändert (Issue #23)
                free_types = non_budget_activity_types()
                ids = [task_id] + get_subtask_ids(task_id)
                with get_conn() as conn:
                    rows = conn.execute(f"SELECT entry_date, hours, activity_type FROM time_entries "
                                        f"WHERE task_id IN ({','.join('?' * len(ids))})", ids).fetchall()
                open_h = sum(float(r['hours'] or 0) for r in rows
                             if (r['activity_type'] or '') not in free_types and not month_locked(r['entry_date'], locked))
                if warranty > open_h + 0.005:
                    raise ClarifyError('warranty_locked', 'Gewährleistung geht nur für Zeiten außerhalb '
                                       f'gesperrter Monate (möglich: {_h(open_h)}).')
            if not warranty_activity_type():
                raise ClarifyError('no_warranty_type', 'Keine Leistungsart für Gewährleistung eingerichtet.')
            if warranty > c['actual'] + 0.005:
                raise ClarifyError('warranty_booked', 'Gewährleistung geht nur für gebuchte Stunden '
                                   f"(gebucht: {_h(c['actual'])}).")
        if addendum and project and proj is None:
            raise ClarifyError('no_project_master', 'Für einen Nachtrag im Projekt muss das Projekt '
                               'in den Stammdaten angelegt sein.')
        # ── schreiben ──
        title = t.get('title') or ''
        if from_project:
            _move_budget(task_id, from_project, from_project)
            _budget_event(task_id, 'transfer_in', username, c['budget'], c['budget'] + from_project,
                          f'Budgetklärung: {_h(from_project)} aus dem Projektbudget umgebucht', user_id)
        for s, h in sources.items():
            src = get_task(s)
            _move_budget(s, -h)
            _move_budget(task_id, h)
            _budget_event(s, 'transfer_out', username, None, None,
                          f'Budgetklärung: {_h(h)} umgebucht an „{title}“', user_id)
            _budget_event(task_id, 'transfer_in', username, None, None,
                          f"Budgetklärung: {_h(h)} umgebucht von „{src.get('title', '')}“", user_id)
        if addendum:
            if proj is not None:
                if proj.get('budget_hours') is not None:
                    new_budget = round(_num(proj.get('budget_hours')) + addendum, 2)
                    with get_conn() as conn:
                        conn.execute("UPDATE projects SET budget_hours=? WHERE id=?", (new_budget, proj['id']))
                        conn.commit()
                    log_budget_change('', username, proj.get('budget_hours'), new_budget, kind='project_budget',
                                      user_id=user_id, project_id=proj['id'], note=f'Nachtrag „{title}“')
                    _move_budget(task_id, addendum, addendum)
                else:
                    _move_budget(task_id, addendum)
            else:
                _move_budget(task_id, addendum)
            _budget_event(task_id, 'addendum', username, None, None,
                          f'Budgetklärung: Nachtrag über {_h(addendum)} freigegeben', user_id)
        if warranty:
            done = _convert_to_warranty(task_id, warranty, warranty_activity_type())
            _budget_event(task_id, 'warranty', username, None, None,
                          f'Budgetklärung: {_h(done)} als Gewährleistung gebucht', user_id)
        return get_task(task_id)


def set_project_budget(project_id, hours, username='', user_id=''):
    """Gesamtbudget des Projekts (None = leer). Gibt offene Anforderungen bewusst NICHT
    rückwirkend frei."""
    with _budget_lock:
        before = get_project(project_id)
        if not before or before.get('budget_hours') == hours:
            return before
        with get_conn() as conn:
            conn.execute("UPDATE projects SET budget_hours=? WHERE id=?", (hours, project_id))
            conn.commit()
        log_budget_change('', username, before.get('budget_hours'), hours, kind='project_budget',
                          user_id=user_id, project_id=project_id, note='' if hours is not None else 'geleert')
        # Schon freigegebene Aufgaben verbrauchen das (neue/größere) Budget, älteste zuerst.
        # Offene Anforderungen werden weiterhin NICHT freigegeben (Issue #11).
        if hours is not None:
            cust = get_customer(before.get('customer_id', '')) or {}
            tasks = sorted(get_tasks_by_project(cust.get('name', ''), before.get('name', '')),
                           key=lambda x: x.get('created_at') or '')
            for t in tasks:
                _cover_from_project(t['id'])
        return get_project(project_id)


def last_project_budget_change(project_id):
    with get_conn() as conn:
        r = conn.execute("SELECT username, created_at FROM budget_history WHERE project_id=? "
                         "AND kind='project_budget' ORDER BY created_at DESC LIMIT 1",
                         (project_id,)).fetchone()
        return dict(r) if r else None


# ── User-Settings (Board-Layout etc. pro Benutzerkonto) ──────────────────────

def get_user_settings(user_id):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT key, value FROM user_settings WHERE user_id = ?", (user_id,)
        ).fetchall()
        return {r['key']: r['value'] for r in rows}


def set_user_settings(user_id, updates):
    with get_conn() as conn:
        for key, value in updates.items():
            conn.execute(
                "INSERT INTO user_settings (user_id, key, value) VALUES (?,?,?) "
                "ON CONFLICT(user_id, key) DO UPDATE SET value=excluded.value",
                (user_id, key, str(value)),
            )
        conn.commit()


def user_settings_by_key(key):
    """{user_id: Wert} über alle Benutzer (Agent, Benutzerliste im Admin)."""
    with get_conn() as conn:
        return {r['user_id']: r['value'] for r in conn.execute(
            "SELECT user_id, value FROM user_settings WHERE key=?", (key,)).fetchall()}


# ── Wochenbriefings (briefings.py) ───────────────────────────────────────────

def create_briefing(user_id, role, trigger):
    bid = str(uuid.uuid4())
    with get_conn() as conn:
        conn.execute("INSERT INTO briefings (id, user_id, role, trigger, created_at) VALUES (?,?,?,?,?)",
                     (bid, user_id, role or '', trigger, datetime.now().isoformat()))
        conn.execute("DELETE FROM briefings WHERE user_id=? AND (created_at < ? OR id NOT IN "
                     "(SELECT id FROM briefings WHERE user_id=? ORDER BY created_at DESC LIMIT 10))",
                     (user_id, (datetime.now() - timedelta(days=90)).isoformat(), user_id))
        conn.commit()
    return bid


def finish_briefing(briefing_id, status, text, ai, error='', code=''):
    with get_conn() as conn:
        conn.execute("UPDATE briefings SET status=?, text=?, ai=?, error=?, code=? WHERE id=?",
                     (status, text or '', 1 if ai else 0, str(error or '')[:500], code or '', briefing_id))
        conn.commit()


def get_briefing(briefing_id, user_id):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM briefings WHERE id=? AND user_id=?",
                           (briefing_id, user_id)).fetchone()
        return dict(row) if row else None


def list_briefings(user_id):
    """Eigene Briefings, neuestes zuerst — ohne Text."""
    with get_conn() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT id, role, trigger, status, ai, created_at, opened_at FROM briefings "
            "WHERE user_id=? ORDER BY created_at DESC", (user_id,)).fetchall()]


def running_briefing(user_id):
    with get_conn() as conn:
        row = conn.execute("SELECT id FROM briefings WHERE user_id=? AND status='running' LIMIT 1",
                           (user_id,)).fetchone()
        return row['id'] if row else ''


def mark_briefing_opened(briefing_id):
    with get_conn() as conn:
        conn.execute("UPDATE briefings SET opened_at=? WHERE id=? AND opened_at=''",
                     (datetime.now().isoformat(), briefing_id))
        conn.commit()


def auto_briefing_users(day_iso):
    """Benutzer, die an diesem Tag schon ein automatisches Briefing haben (auch ein gescheitertes)."""
    with get_conn() as conn:
        return {r['user_id'] for r in conn.execute(
            "SELECT DISTINCT user_id FROM briefings WHERE trigger='auto' AND substr(created_at,1,10)=?",
            (day_iso,)).fetchall()}


def stale_briefings(max_age_seconds=0):
    """Läufe ohne Ende (Neustart mitten im Lauf): manuelle → Fehler, automatische löschen,
    damit der Agent sie am selben Tag nachholt. 0 = alle (beim Start)."""
    grenze = (datetime.now() - timedelta(seconds=max_age_seconds)).isoformat()
    with get_conn() as conn:
        conn.execute("DELETE FROM briefings WHERE status='running' AND trigger='auto' AND created_at <= ?",
                     (grenze,))
        conn.execute("UPDATE briefings SET status='error', error='abgebrochen (Neustart)' "
                     "WHERE status='running' AND created_at <= ?", (grenze,))
        conn.commit()


def delete_comment(comment_id):
    with get_conn() as conn:
        conn.execute("DELETE FROM comments WHERE id = ?", (comment_id,))
        conn.commit()


# ── Task Types ────────────────────────────────────────────────────────────────

def get_task_types():
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM task_types ORDER BY name COLLATE NOCASE"
        ).fetchall()
        return [dict(r) for r in rows]


def create_task_type(name):
    tid = str(uuid.uuid4())
    with get_conn() as conn:
        conn.execute("INSERT INTO task_types (id, name) VALUES (?,?)", (tid, name.strip()))
        conn.commit()
    return {'id': tid, 'name': name.strip()}


def update_task_type(tid, name):
    new_name = name.strip()
    with get_conn() as conn:
        row = conn.execute("SELECT name FROM task_types WHERE id=?", (tid,)).fetchone()
        old_name = row['name'] if row else ''
        conn.execute("UPDATE task_types SET name=? WHERE id=?", (new_name, tid))
        if old_name and old_name != new_name:
            conn.execute("UPDATE tasks SET task_type=? WHERE task_type=?", (new_name, old_name))
        conn.commit()
    return {'id': tid, 'name': new_name}


def delete_task_type(tid):
    with get_conn() as conn:
        conn.execute("DELETE FROM task_types WHERE id=?", (tid,))
        conn.commit()


# ── Beteiligte (Auswahl-Chips im Aufgabendialog) ─────────────────────────────

def get_participants():
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM participants ORDER BY name COLLATE NOCASE"
        ).fetchall()
        return [dict(r) for r in rows]


def create_participant(name):
    pid = str(uuid.uuid4())
    with get_conn() as conn:
        conn.execute("INSERT INTO participants (id, name) VALUES (?,?)", (pid, name.strip()))
        conn.commit()
    return {'id': pid, 'name': name.strip()}


def update_participant(pid, name):
    """Umbenennen zieht den Namen in den kommagetrennten tasks.participants-Listen
    bestehender Aufgaben mit (exakter Segment-Vergleich, kein Substring-Ersatz)."""
    new_name = name.strip()
    with get_conn() as conn:
        row = conn.execute("SELECT name FROM participants WHERE id=?", (pid,)).fetchone()
        old_name = row['name'] if row else ''
        conn.execute("UPDATE participants SET name=? WHERE id=?", (new_name, pid))
        if old_name and old_name != new_name:
            tasks = conn.execute(
                "SELECT id, participants FROM tasks WHERE participants LIKE ?",
                (f'%{old_name}%',),
            ).fetchall()
            for t in tasks:
                parts = [new_name if p == old_name else p
                         for p in (t['participants'] or '').split(',')]
                conn.execute("UPDATE tasks SET participants=? WHERE id=?",
                             (','.join(parts), t['id']))
        conn.commit()
    return {'id': pid, 'name': new_name}


def delete_participant(pid):
    with get_conn() as conn:
        conn.execute("DELETE FROM participants WHERE id=?", (pid,))
        conn.commit()


# ── Project View ──────────────────────────────────────────────────────────────

def get_project_names(customer):
    """Return sorted list of distinct project values for a given customer."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT DISTINCT project FROM tasks WHERE customer = ? ORDER BY project COLLATE NOCASE",
            (customer,)
        ).fetchall()
    return [r['project'] or '' for r in rows]


def get_tasks_by_project(customer, project):
    """Return all tasks for a customer+project combination."""
    with get_conn() as conn:
        if project == '':
            rows = conn.execute(
                "SELECT * FROM tasks WHERE customer = ? AND (project = '' OR project IS NULL)"
                " AND (parent_task_id IS NULL OR parent_task_id = '')"
                " ORDER BY sort_order ASC, created_at DESC",
                (customer,)
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM tasks WHERE customer = ? AND project = ?"
                " AND (parent_task_id IS NULL OR parent_task_id = '')"
                " ORDER BY sort_order ASC, created_at DESC",
                (customer, project)
            ).fetchall()
    return [dict(r) for r in rows]


# ── Projects ──────────────────────────────────────────────────────────────────

def get_projects(customer_id=None):
    with get_conn() as conn:
        if customer_id:
            rows = conn.execute(
                "SELECT * FROM projects WHERE customer_id=? ORDER BY sort_order ASC, name COLLATE NOCASE",
                (customer_id,)
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM projects ORDER BY sort_order ASC, name COLLATE NOCASE"
            ).fetchall()
        return [dict(r) for r in rows]


def default_project_template():
    v = get_settings().get('project_template_default') or 'it'
    return v if v in config.PROJECT_TEMPLATES else 'it'


def _milestone_template(template=None):
    """Meilensteine einer Projektvorlage (Issue #17) aus den Settings (JSON-Liste
    [{name, description, ai_keywords, golive_offset_weeks}]). template None = Standard;
    'empty' oder leer/ungültig → keine Meilensteine."""
    template = template or default_project_template()
    key = {'it': 'milestone_template', 'general': 'project_template_general'}.get(template)
    if not key:
        return []
    with get_conn() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    if not row or not (row[0] or '').strip():
        return []
    try:
        data = json.loads(row[0])
        return [m for m in data if isinstance(m, dict) and (m.get('name') or '').strip()]
    except (ValueError, TypeError):
        return []


def create_project(customer_id, name, sort_order=0, owner_role='', contact_id='',
                   go_live_wish='', go_live='', template=None):
    pid = str(uuid.uuid4())
    now = datetime.now().isoformat()
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO projects (id, customer_id, name, sort_order, created_at, owner_role, contact_id, "
            "go_live_wish, go_live) VALUES (?,?,?,?,?,?,?,?,?)",
            (pid, customer_id, name.strip(), sort_order, now, owner_role or '',
             valid_project_contact(customer_id, contact_id, conn),
             go_live_wish or '', go_live or ''),
        )
        # Meilenstein-Vorlage automatisch materialisieren (kommt so „immer mit").
        for i, m in enumerate(_milestone_template(template)):
            conn.execute(
                "INSERT INTO milestones (id, project_id, name, due_date, sort_order, description, "
                "ai_keywords, golive_offset_weeks) VALUES (?,?,?,?,?,?,?,?)",
                (str(uuid.uuid4()), pid, (m.get('name') or '').strip(), '', i,
                 (m.get('description') or '').strip(), (m.get('ai_keywords') or '').strip(),
                 clean_offset_weeks(m.get('golive_offset_weeks'))),
            )
        conn.commit()
    link_task_ids()   # Aufgaben, die den Namen schon tragen (ADR 0001)
    return {'id': pid, 'customer_id': customer_id, 'name': name.strip(),
            'sort_order': sort_order, 'created_at': now, 'owner_role': owner_role or '',
            'contact_id': valid_project_contact(customer_id, contact_id), 'done': 0, 'status': 'active',
            'go_live_wish': go_live_wish or '', 'go_live': go_live or ''}


def get_project(project_id):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
        return dict(row) if row else None


CUSTOMER_KINDS = ('external', 'internal')

# customer_id/project_id aus den Namen — nur bei genau einem Treffer, sonst ''.
_LINK_SET = """
    customer_id = CASE WHEN (SELECT COUNT(*) FROM customers c WHERE c.name = tasks.customer) = 1
                       THEN (SELECT c.id FROM customers c WHERE c.name = tasks.customer) ELSE '' END,
    project_id  = CASE WHEN (SELECT COUNT(*) FROM projects p JOIN customers c ON c.id = p.customer_id
                             WHERE c.name = tasks.customer AND p.name = tasks.project) = 1
                       THEN (SELECT p.id FROM projects p JOIN customers c ON c.id = p.customer_id
                             WHERE c.name = tasks.customer AND p.name = tasks.project) ELSE '' END"""


def link_task_ids(task_ids=None, conn=None):
    """Name → ID beim Eingang (ADR 0001, Issue #15). task_ids=None: alle noch nicht
    verknüpften Aufgaben (z. B. nach Anlage eines Kunden/Projekts, Migration). Uneindeutige
    Namen bleiben unverknüpft — task_link_report meldet sie, geraten wird nicht."""
    own = conn is None
    conn = conn or get_conn()
    try:
        if task_ids is None:
            conn.execute(f"UPDATE tasks SET {_LINK_SET} WHERE (customer <> '' AND customer_id = '') "
                         "OR (project <> '' AND project_id = '')")
        else:
            ids = [i for i in task_ids if i]
            for i in range(0, len(ids), 500):
                chunk = ids[i:i + 500]
                conn.execute(f"UPDATE tasks SET {_LINK_SET} WHERE id IN ({','.join('?' * len(chunk))})",
                             chunk)
        if own:
            conn.commit()
    finally:
        if own:
            conn.close()


def task_link_report():
    """Was sich nicht eindeutig zuordnen lässt (Admin, Issue #15)."""
    with get_conn() as conn:
        amb_c = [r[0] for r in conn.execute(
            "SELECT name FROM customers GROUP BY name HAVING COUNT(*) > 1 ORDER BY name")]
        amb_p = [{'customer': r[0], 'project': r[1], 'count': r[2]} for r in conn.execute(
            "SELECT c.name, p.name, COUNT(*) FROM projects p JOIN customers c ON c.id = p.customer_id "
            "GROUP BY c.name, p.name HAVING COUNT(*) > 1 ORDER BY c.name, p.name")]
        unlinked = conn.execute(
            "SELECT COUNT(*) FROM tasks WHERE (customer <> '' AND customer_id = '') "
            "OR (project <> '' AND project_id = '')").fetchone()[0]
    return {'ambiguous_customers': amb_c, 'ambiguous_projects': amb_p, 'unlinked_tasks': unlinked}


# Verhindert Doppel-Stammsätze, wenn mehrere Requests/Import-Threads gleichzeitig
# dasselbe neue Projekt anlegen wollen (gunicorn: 1 Worker, 16 Threads).
_projects_lock = threading.Lock()


def ensure_project(customer_name, project_name):
    """Stellt sicher, dass für (Kundenname, Projektname) ein Projekt-Stammsatz
    existiert — legt ihn sonst an und materialisiert dabei die Meilenstein-Vorlage
    (über create_project). Gibt das Projekt-Dict zurück oder None, wenn kein Projekt
    angelegt werden kann (leerer Name oder unbekannter Kunde ohne Stammsatz)."""
    cust = (customer_name or '').strip()
    proj = (project_name or '').strip()
    if not cust or not proj:
        return None
    with _projects_lock:
        with get_conn() as conn:
            crow = conn.execute("SELECT id FROM customers WHERE name=?", (cust,)).fetchone()
            if not crow:
                return None
            customer_id = crow['id']
            prow = conn.execute(
                "SELECT * FROM projects WHERE customer_id=? AND name=?",
                (customer_id, proj),
            ).fetchone()
            if prow:
                return dict(prow)
        # Nicht vorhanden → anlegen (materialisiert die Grundlagen-Vorlage).
        return create_project(customer_id, proj)


# Serialisiert die Vergabe der internen Ticketnummer (1 Worker, 16 Threads).
_ticket_lock = threading.Lock()


def next_ticket_number():
    """Vergibt die nächste interne Ticketnummer aus dem konfigurierten Nummernkreis
    (Admin → Projekte & Aufgaben) und zählt den Zähler hoch. Gibt '' zurück, wenn der
    Nummernkreis deaktiviert ist. Format: {prefix}{zahl mit Nullauffüllung}."""
    with _ticket_lock:
        s = get_settings()
        if s.get('ticket_autonumber_enabled', '0') != '1':
            return ''
        try:
            n = int(s.get('ticket_number_next') or 1)
        except (ValueError, TypeError):
            n = 1
        try:
            pad = int(s.get('ticket_number_padding') or 0)
        except (ValueError, TypeError):
            pad = 0
        prefix = s.get('ticket_number_prefix') or ''
        number = f'{prefix}{str(n).zfill(pad)}'
        set_settings({'ticket_number_next': str(n + 1)})
        return number


def valid_project_contact(customer_id, contact_id, conn=None):
    """contact_id nur, wenn der Ansprechpartner wirklich zu diesem Kunden gehört —
    sonst '' (kein Projekt-Ansprechpartner)."""
    contact_id = str(contact_id or '').strip()
    if not contact_id or not customer_id:
        return ''
    def _q(c):
        return c.execute("SELECT 1 FROM contacts WHERE id=? AND customer_id=?",
                         (contact_id, customer_id)).fetchone()
    if conn is not None:
        return contact_id if _q(conn) else ''
    with get_conn() as c:
        return contact_id if _q(c) else ''


def valid_task_contact(customer_name, contact_id):
    """contact_id der Aufgabe nur, wenn der Ansprechpartner zum Kunden gehört, der an der
    Aufgabe steht (Abgleich über den Namen, wie überall bei Aufgaben) — sonst ''."""
    contact_id = str(contact_id or '').strip()
    name = str(customer_name or '').strip()
    if not contact_id or not name:
        return ''
    with get_conn() as c:
        hit = c.execute(
            "SELECT 1 FROM contacts ct JOIN customers cu ON cu.id = ct.customer_id "
            "WHERE ct.id=? AND LOWER(cu.name)=LOWER(?)", (contact_id, name)).fetchone()
    return contact_id if hit else ''


def set_project_golive(project_id, go_live_wish=None, go_live=None, username=''):
    """Go-Live-Termine schreiben (None = unverändert). Die Ableitung der Fristen
    läuft getrennt über golive_plan/apply — hier wird nur gespeichert."""
    sets, vals = [], []
    for col, val in (('go_live_wish', go_live_wish), ('go_live', go_live)):
        if val is not None:
            sets.append(f'{col} = ?')
            vals.append(val or '')
    if not sets:
        return get_project(project_id)
    with get_conn() as conn:
        conn.execute(f"UPDATE projects SET {', '.join(sets)} WHERE id=?", (*vals, project_id))
        conn.commit()
    import series
    series.sync_project(project_id, username)   # Serien laufen bis zum neuen Enddatum
    return get_project(project_id)


ESTIMATE_MAX_HOURS = 1000


_ISO_DAY = re.compile(r'(\d{4}-\d{2}-\d{2})(?:[T ][0-9:.]{1,15}(?:Z|[+-]\d{2}:?\d{2})?)?')


def iso_day(value):
    """Datum aus Client oder Fremdsystem → genau 'JJJJ-MM-TT'. Eine angehängte Uhrzeit fällt weg.
    '' = leer, None = ungültig. Prüft den GANZEN Wert: Datumsfelder landen in der Oberfläche."""
    text = '' if value is None else str(value).strip()
    if not text:
        return ''
    m = _ISO_DAY.fullmatch(text)
    if not m:
        return None
    try:
        date.fromisoformat(m.group(1))
    except ValueError:
        return None
    return m.group(1)


def clean_estimate(value):
    """Aufwand, den ein Mensch oder ein Fremdsystem liefert: Zahl zwischen 0 und
    ESTIMATE_MAX_HOURS, auf Hundertstel gerundet. Return (stunden, fehler) — fehler ist
    None oder ein Text. Bewusst KEINE Rundung auf die KI-Schätzstufen
    (ai_classifier.normalize_estimate): aus 150 h würden sonst 80 h (Issue #10)."""
    if value in (None, ''):
        return 0, None
    try:
        v = float(str(value).replace(',', '.'))
    except (TypeError, ValueError):
        return 0, 'estimated_hours muss eine Zahl sein'
    if not math.isfinite(v) or v < 0 or v > ESTIMATE_MAX_HOURS:
        return 0, f'estimated_hours muss zwischen 0 und {ESTIMATE_MAX_HOURS} liegen'
    return round(v, 2), None


def project_name_taken(customer_id, name, exclude_id=''):
    """Gibt es beim Kunden schon ein anderes Projekt dieses Namens? Aufgaben hängen per
    Namen am Projekt — zwei gleichnamige Projekte würden ihre Aufgaben vermischen."""
    with get_conn() as conn:
        return conn.execute(
            "SELECT 1 FROM projects WHERE customer_id=? AND lower(name)=lower(?) AND id<>?",
            (customer_id, (name or '').strip(), exclude_id)).fetchone() is not None


def update_project(project_id, name, sort_order=0, owner_role='', contact_id=None, done=None, username=''):
    """contact_id=None lässt den Projekt-Ansprechpartner unverändert (Alt-Clients).
    done=None lässt den Status unverändert; sonst wie set_project_status (closed/active) —
    mit offenen Aufgaben wirft das OpenTasksError (Issue #16)."""
    with get_conn() as conn:
        before = conn.execute("SELECT customer_id, name, done FROM projects WHERE id=?",
                              (project_id,)).fetchone()
        conn.execute(
            "UPDATE projects SET name=?, sort_order=?, owner_role=? WHERE id=?",
            (name.strip(), sort_order, owner_role or '', project_id),
        )
        # Aufgaben hängen per Namen am Projekt (tasks.project) — beim Umbenennen mitziehen,
        # sonst fallen sie aus Budget, Soll/Ist, Ampel und Abschluss (Issue #8; die
        # Verknüpfung über IDs folgt mit ADR 0001). Gleiches Muster wie update_customer.
        if before and before['name'] != name.strip():
            cust = conn.execute("SELECT name FROM customers WHERE id=?",
                                (before['customer_id'],)).fetchone()
            if cust:
                # über die ID; Unverknüpftes (uneindeutiger Altbestand) wie bisher über den Namen
                conn.execute("UPDATE tasks SET project=? WHERE project_id=? "
                             "OR (project_id='' AND customer=? AND project=?)",
                             (name.strip(), project_id, cust['name'], before['name']))
            conn.execute("UPDATE order_imports SET project=? WHERE project_id=?",
                         (name.strip(), project_id))
        if contact_id is not None:
            conn.execute("UPDATE projects SET contact_id=? WHERE id=?",
                         (valid_project_contact(before['customer_id'] if before else '', contact_id, conn),
                          project_id))
        conn.commit()
    if done is not None and before is not None and (1 if done else 0) != (before['done'] or 0):
        # Alt-Feld `done`: wie ein Statuswechsel; mit offenen Aufgaben OpenTasksError
        set_project_status(project_id, 'closed' if done else 'active', username=username)
    return get_project(project_id) or {}


PROJECT_STATUSES = ('planned', 'active', 'paused', 'closed')
PROJECT_STATUS_DE = {'planned': 'Geplant', 'active': 'Aktiv', 'paused': 'Pausiert', 'closed': 'Abgeschlossen'}


def project_open_tasks(customer_name, project_name):
    """Nicht erledigte, nicht archivierte Aufgaben des Projekts (inkl. Unteraufgaben)."""
    with get_conn() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT id, title, status, role, parent_task_id FROM tasks WHERE customer=? AND project=? "
            "AND archived=0 AND status<>'Erledigt' ORDER BY due_date, title",
            (customer_name, project_name)).fetchall()]


class OpenTasksError(Exception):
    """Abschluss ohne Entscheidung über offene Aufgaben (Issue #16)."""
    def __init__(self, tasks):
        super().__init__('open_tasks')
        self.tasks = tasks


def set_project_status(project_id, status, open_tasks=None, username=''):
    """Projektstatus wechseln (Issue #16).
    - paused: offene Aufgaben → Zurückgestellt, der vorige Status steht in
      tasks.paused_status. Damit gelten alle Regeln für Zurückgestellte (Kapazität,
      Tagesplanung, Ampel) ohne eigene Sonderfälle.
    - Verlassen von paused: Aufgaben, die noch zurückgestellt sind und den Merker tragen,
      bekommen ihren vorigen Status zurück (beim Abschluss entscheidet open_tasks).
    - closed: hat das Projekt offene Aufgaben, muss open_tasks 'done' (Erledigt) oder
      'defer' (Zurückgestellt) sein, sonst OpenTasksError — dann ändert sich nichts.
    - Wiedereröffnen rührt Aufgaben nicht an."""
    if status not in PROJECT_STATUSES:
        raise ValueError(status)
    p = get_project(project_id)
    if not p:
        return None
    old = p.get('status') or ('closed' if p.get('done') else 'active')
    if status == old:
        return p
    cust = (get_customer(p['customer_id']) or {}).get('name', '')
    open_rows = project_open_tasks(cust, p['name'])
    if status == 'closed' and open_rows and open_tasks not in ('done', 'defer'):
        raise OpenTasksError(open_rows)
    label = PROJECT_STATUS_DE[status]
    if old == 'paused':
        for t in open_rows:
            full = get_task(t['id']) or {}
            prev = full.get('paused_status') or ''
            if prev and t['status'] == 'Zurückgestellt' and status != 'closed':
                update_task(t['id'], {'status': prev})
                log_activity(t['id'], username, f'Status → {prev} (Projekt {label.lower()})')
        with get_conn() as conn:
            conn.execute("UPDATE tasks SET paused_status='' WHERE customer=? AND project=?",
                         (cust, p['name']))
            conn.commit()
    if status == 'paused':
        for t in open_rows:
            if t['status'] == 'Zurückgestellt':
                continue
            with get_conn() as conn:
                conn.execute("UPDATE tasks SET paused_status=? WHERE id=?", (t['status'], t['id']))
                conn.commit()
            update_task(t['id'], {'status': 'Zurückgestellt'})
            log_activity(t['id'], username, 'Status → Zurückgestellt (Projekt pausiert)')
    if status == 'closed' and open_rows:
        if open_tasks == 'done':
            complete_project_tasks(cust, p['name'], username)
        else:
            for t in open_rows:
                if t['status'] != 'Zurückgestellt':
                    update_task(t['id'], {'status': 'Zurückgestellt'})
                    log_activity(t['id'], username, 'Status → Zurückgestellt (Projekt abgeschlossen)')
    now = datetime.now().isoformat()
    with get_conn() as conn:
        if status == 'closed':
            conn.execute("UPDATE projects SET status='closed', done=1, done_at=? WHERE id=?",
                         (now, project_id))
        else:
            conn.execute("UPDATE projects SET status=?, done=0, done_at='' WHERE id=?",
                         (status, project_id))
        conn.commit()
    return get_project(project_id)


def complete_project_tasks(customer_name, project_name, username):
    """Projekt auf erledigt gesetzt → alle noch offenen Aufgaben dieses Kunde+Projekt
    (inkl. Unteraufgaben, die customer/project vom Elternteil erben) zwangsweise auf
    Erledigt — ausdrücklich auch unfertige (so vom Nutzer gefordert). Archivierte
    Aufgaben bleiben unberührt (schon aus der aktiven Sicht raus)."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id FROM tasks WHERE customer=? AND project=? AND archived=0 AND status<>'Erledigt'",
            (customer_name, project_name),
        ).fetchall()
        ids = [r['id'] for r in rows]
        if not ids:
            return 0
        now = datetime.now().isoformat()
        ph = ','.join('?' * len(ids))
        conn.execute(f"UPDATE tasks SET status='Erledigt', updated_at=? WHERE id IN ({ph})",
                     [now, *ids])
        _drop_all_days(conn, ids)   # erledigt ⇒ nie eingeplant (d5c222d)
        conn.commit()
    for tid in ids:
        log_activity(tid, username, 'Status → Erledigt (Projekt abgeschlossen)')
        replan_successors(tid)     # wartete evtl. auf die Planung dieser Aufgabe
    return len(ids)


def users_by_employee_role(role, exclude_username=''):
    """Benutzer-IDs, die mit dem Mitarbeiter `role` verknüpft sind (ohne den Akteur)."""
    if not role or role == 'inbox':
        return []
    with get_conn() as conn:
        return [r['id'] for r in conn.execute(
            "SELECT id FROM users WHERE employee_role=? AND username<>?",
            (role, exclude_username or '')).fetchall()]


def get_project_by_names(customer_name, project_name):
    """Lookup a single project via customer name + project name (inkl. owner_role).
    Gibt das Projekt-Dict oder None zurück."""
    if not customer_name or not project_name:
        return None
    with get_conn() as conn:
        cust = conn.execute("SELECT id FROM customers WHERE name=?", (customer_name,)).fetchone()
        if not cust:
            return None
        row = conn.execute(
            "SELECT * FROM projects WHERE customer_id=? AND name=?",
            (cust['id'], project_name),
        ).fetchone()
        return dict(row) if row else None


def delete_project(project_id):
    with get_conn() as conn:
        ms_ids = [r['id'] for r in conn.execute(
            "SELECT id FROM milestones WHERE project_id=?", (project_id,)
        ).fetchall()]
        if ms_ids:
            ph = ','.join('?' * len(ms_ids))
            conn.execute(f"UPDATE tasks SET milestone_id='' WHERE milestone_id IN ({ph})", ms_ids)
        conn.execute("DELETE FROM milestones WHERE project_id=?", (project_id,))
        conn.execute("DELETE FROM budget_history WHERE project_id=?", (project_id,))
        conn.execute("DELETE FROM project_files WHERE project_id=?", (project_id,))
        conn.execute("DELETE FROM projects WHERE id=?", (project_id,))
        conn.execute("UPDATE tasks SET project_id='' WHERE project_id=?", (project_id,))
        conn.commit()


# ── Milestones ────────────────────────────────────────────────────────────────

def get_milestones(project_id):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM milestones WHERE project_id=? ORDER BY sort_order ASC, rowid ASC",
            (project_id,)
        ).fetchall()
        return [dict(r) for r in rows]


def get_all_milestones():
    """Alle Meilensteine aller Projekte (eine Abfrage — Fortschrittsliste)."""
    with get_conn() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM milestones ORDER BY sort_order ASC, rowid ASC").fetchall()]


def get_milestones_by_names(customer_name, project_name):
    """Lookup milestones via customer name + project name (used by the task modal)."""
    if not customer_name or not project_name:
        return []
    with get_conn() as conn:
        cust = conn.execute("SELECT id FROM customers WHERE name=?", (customer_name,)).fetchone()
        if not cust:
            return []
        proj = conn.execute(
            "SELECT id FROM projects WHERE customer_id=? AND name=?",
            (cust['id'], project_name),
        ).fetchone()
        if not proj:
            return []
        rows = conn.execute(
            "SELECT * FROM milestones WHERE project_id=? ORDER BY sort_order ASC, rowid ASC",
            (proj['id'],)
        ).fetchall()
        return [dict(r) for r in rows]


def create_milestone(project_id, name, due_date='', sort_order=0, description='', ai_keywords='',
                     golive_offset_weeks=None):
    mid = str(uuid.uuid4())
    off = clean_offset_weeks(golive_offset_weeks)
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO milestones (id, project_id, name, due_date, sort_order, description, "
            "ai_keywords, golive_offset_weeks) VALUES (?,?,?,?,?,?,?,?)",
            (mid, project_id, name.strip(), (due_date or '').strip(), sort_order,
             (description or '').strip(), (ai_keywords or '').strip(), off),
        )
        conn.commit()
    return {'id': mid, 'project_id': project_id, 'name': name.strip(),
            'due_date': (due_date or '').strip(), 'sort_order': sort_order,
            'description': (description or '').strip(), 'ai_keywords': (ai_keywords or '').strip(),
            'golive_offset_weeks': off}


def clean_offset_weeks(value):
    """Go-Live-Abstand in Wochen: ganze Zahl −52 … 104, sonst None (= nicht ableiten).
    '' und None heißen ausdrücklich „kein Abstand"."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    try:
        n = int(float(value))
    except (TypeError, ValueError):
        return None
    return n if -52 <= n <= 104 else None


def update_milestone(milestone_id, data):
    allowed = ['name', 'due_date', 'sort_order', 'description', 'ai_keywords', 'golive_offset_weeks']
    fields, values = [], []
    for key in allowed:
        if key in data:
            fields.append(f'{key} = ?')
            values.append(clean_offset_weeks(data[key]) if key == 'golive_offset_weeks' else data[key])
    if not fields:
        with get_conn() as conn:
            row = conn.execute("SELECT * FROM milestones WHERE id=?", (milestone_id,)).fetchone()
            return dict(row) if row else {}
    values.append(milestone_id)
    with get_conn() as conn:
        conn.execute(f"UPDATE milestones SET {', '.join(fields)} WHERE id=?", values)
        conn.commit()
        row = conn.execute("SELECT * FROM milestones WHERE id=?", (milestone_id,)).fetchone()
        task_ids = [r['id'] for r in conn.execute(
            "SELECT id FROM tasks WHERE milestone_id = ? AND COALESCE(due_date, '') = ''",
            (milestone_id,)).fetchall()] if (data.get('due_date') or '').strip() else []
    # Meilenstein neu datiert → Aufgaben OHNE Frist übernehmen ihn (gesetzte bleiben)
    for tid in task_ids:
        inherit_milestone_due(tid)
    return dict(row) if row else {}


def delete_milestone(milestone_id):
    with get_conn() as conn:
        conn.execute("UPDATE tasks SET milestone_id='' WHERE milestone_id=?", (milestone_id,))
        conn.execute("DELETE FROM milestones WHERE id=?", (milestone_id,))
        conn.commit()


# ── Go-Live: Fristen aus dem Projekttermin ableiten ──────────────────────────
#
# Abgeleitet oder von Hand? Es gibt bewusst KEIN eigenes Kennzeichen: ein Meilenstein
# gilt als abgeleitet, wenn sein Termin dem alten Bezugstermin minus Abstand entspricht
# (oder leer ist); eine Aufgabe, wenn ihre Frist dem alten Meilensteintermin entspricht
# (oder leer ist). Alles andere wurde von Hand gesetzt und bleibt stehen. Grenze: eine
# zufällig von Hand auf genau diesen Tag gelegte Frist zieht mit — die Vorschau zeigt es.

def golive_ref(project):
    """Bezugstermin für Fristen und Risiko: geplanter Go-Live, sonst Wunschtermin."""
    p = project or {}
    return (p.get('go_live') or '').strip() or (p.get('go_live_wish') or '').strip()


def valid_iso_date(value):
    """'' bleibt '' (Termin entfernen); sonst nur ein echtes ISO-Datum, sonst None."""
    s = str(value or '').strip()
    if not s:
        return ''
    try:
        return date.fromisoformat(s).isoformat()
    except ValueError:
        return None


def global_holiday_dates():
    """Feiertage, die für ALLE gelten (location_id='') — Grundlage der Arbeitstag-Rundung
    projektweiter Termine (ein Projekttermin hat keinen Standort)."""
    with get_conn() as conn:
        return {r['date'] for r in conn.execute(
            "SELECT date FROM holidays WHERE COALESCE(location_id, '') = ''").fetchall()}


def snap_workday(d, holidays=()):
    """Auf den letzten Arbeitstag ≤ d rücken: Wochenende und globale Feiertage zählen
    nicht. ZWILLING: projects_master.js _pmSnapWorkday."""
    for _ in range(30):          # Sicherheitsgrenze gegen eine ganz mit Feiertagen gefüllte Liste
        if d.isoweekday() <= 5 and d.isoformat() not in holidays:
            break
        d -= timedelta(days=1)
    return d


def milestone_due_from_golive(ref_iso, offset_weeks, holidays=()):
    """Bezugstermin − Abstand × 7 Tage, gerückt auf den letzten Arbeitstag davor
    (Wochenende, globale Feiertage). '' ohne Termin oder ohne Abstand.
    ZWILLING: projects_master.js _pmDueFromGoLive."""
    if not ref_iso or offset_weeks is None:
        return ''
    try:
        d = date.fromisoformat(ref_iso) - timedelta(days=7 * int(offset_weeks))
    except (TypeError, ValueError):
        return ''
    return snap_workday(d, holidays).isoformat()


def shift_iso(iso, delta_days, holidays=()):
    """Termin um delta_days Kalendertage verschieben und auf einen Arbeitstag rücken."""
    try:
        return snap_workday(date.fromisoformat(iso) + timedelta(days=delta_days), holidays).isoformat()
    except (TypeError, ValueError):
        return ''


# Status, deren Frist beim Ableiten nicht angefasst wird (erledigt bzw. bewusst zurückgestellt)
_GOLIVE_SKIP_STATUS = ('Erledigt', 'Zurückgestellt')


def golive_plan(project_id, new_ref, ms_selected=None, shift_manual=True, today=None):
    """Welche Meilenstein- und Aufgabentermine sich bei Bezugstermin `new_ref` ändern.

    Zwei Arten von Zeilen (`kind`):
      • 'derived' — Termin folgt dem Go-Live: Meilenstein = Bezug − Abstand, Aufgabe =
        Termin ihres Meilensteins (nur wenn leer oder bisher genau daraus abgeleitet);
      • 'shifted' — von Hand gesetzter Termin, um denselben Abstand verschoben wie der
        Bezugstermin (nur mit shift_manual und wenn sich ein vorhandener Bezug ändert;
        gilt für alle offenen Projektaufgaben mit Frist, auch ohne Meilenstein).
    Termine vor heute sind `past` und nie vorbelegt (`suggest`). ms_selected=None
    übernimmt die Vorbelegung; eine Menge von ids legt fest, welche Meilensteine
    tatsächlich verschoben werden — die abgeleiteten Aufgaben folgen dann dem
    resultierenden Meilensteintermin. Rückgabe {'milestones', 'tasks', 'delta_days'};
    schreibt nichts."""
    project = get_project(project_id)
    if not project or not new_ref:
        return {'milestones': [], 'tasks': [], 'delta_days': 0}
    today = today or date.today().isoformat()
    hol = global_holiday_dates()
    old_ref = golive_ref(project)
    delta = 0
    if old_ref and old_ref != new_ref:
        delta = (date.fromisoformat(new_ref) - date.fromisoformat(old_ref)).days
    shifting = bool(shift_manual and delta)

    ms_rows, ms_after, ms_before = [], {}, {}
    for m in get_milestones(project_id):
        cur = (m.get('due_date') or '').strip()
        ms_before[m['id']] = cur
        ms_after[m['id']] = cur
        off = m.get('golive_offset_weeks')
        derived_new = milestone_due_from_golive(new_ref, off, hol) if off is not None else ''
        derived = bool(derived_new) and ((not cur) or cur == milestone_due_from_golive(old_ref, off, hol))
        if derived:
            new_due, kind = derived_new, 'derived'
        elif shifting and cur:
            new_due, kind = shift_iso(cur, delta, hol), 'shifted'
        elif derived_new:
            new_due, kind = derived_new, 'manual'      # Angebot, nicht vorbelegt
        else:
            continue
        if not new_due or new_due == cur:
            continue
        past = new_due < today
        suggest = kind in ('derived', 'shifted') and not past
        take = suggest if ms_selected is None else (m['id'] in ms_selected)
        ms_rows.append({'id': m['id'], 'name': m['name'], 'old': cur, 'new': new_due,
                        'offset_weeks': off, 'kind': kind, 'derived': kind == 'derived',
                        'past': past, 'suggest': suggest,
                        'baseline_due': (m.get('baseline_due') or '').strip()})
        if take:
            ms_after[m['id']] = new_due

    cust = get_customer(project['customer_id']) or {}
    ids = list(ms_before)
    skip_ph = ','.join('?' * len(_GOLIVE_SKIP_STATUS))
    where, args = "(customer = ? AND project = ?)", [cust.get('name', ''), project['name']]
    if ids:
        where += f" OR milestone_id IN ({','.join('?' * len(ids))})"
        args += ids
    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT id, ticket_id, title, role, status, due_date, milestone_id, parent_task_id "
            f"FROM tasks WHERE ({where}) AND archived = 0 AND COALESCE(recurring,0) = 0 "
            f"AND status NOT IN ({skip_ph})",
            (*args, *_GOLIVE_SKIP_STATUS)).fetchall()
    task_rows = []
    for r in rows:
        cur = (r['due_date'] or '').strip()
        mid = r['milestone_id'] or ''
        new, kind = '', ''
        if mid in ms_before and (not cur or cur == ms_before[mid]) and ms_after[mid]:
            new, kind = ms_after[mid], 'derived'
        elif shifting and cur:
            new, kind = shift_iso(cur, delta, hol), 'shifted'
        if not new or new == cur:
            continue
        past = new < today
        task_rows.append({'id': r['id'], 'ticket_id': r['ticket_id'] or '',
                          'title': r['title'] or '', 'role': r['role'] or '',
                          'milestone_id': mid, 'subtask': bool(r['parent_task_id']),
                          'old': cur, 'new': new, 'kind': kind, 'past': past,
                          'suggest': not past})
    return {'milestones': ms_rows, 'tasks': task_rows, 'delta_days': delta}


def set_project_baseline(project_id):
    """Basisplan einfrieren: aktueller geplanter Go-Live + alle Meilensteintermine.
    Grundlage der Abweichung („+n AT ggü. Basisplan") — wie Baselines in MS Project."""
    now = datetime.now().isoformat(timespec='seconds')
    with get_conn() as conn:
        conn.execute("UPDATE projects SET baseline_go_live = COALESCE(go_live, ''), "
                     "baseline_set_at = ? WHERE id = ?", (now, project_id))
        conn.execute("UPDATE milestones SET baseline_due = COALESCE(due_date, '') "
                     "WHERE project_id = ?", (project_id,))
        conn.commit()
    return get_project(project_id)


def inherit_milestone_due(task_id, actor='System'):
    """Aufgabe ohne Frist übernimmt den Termin ihres Meilensteins (Setting
    `milestone_due_inherit`). Session-frei; eingehängt an den zentralen Schreibpunkten
    (create_task, update_task mit milestone_id, batch_create_tasks, update_milestone).
    Rückgabe: gesetzter Termin oder ''."""
    try:
        if get_settings().get('milestone_due_inherit', '1') != '1':
            return ''
        with get_conn() as conn:
            row = conn.execute(
                "SELECT t.id, t.due_date, m.due_date AS ms_due FROM tasks t "
                "JOIN milestones m ON m.id = t.milestone_id "
                "WHERE t.id = ? AND t.archived = 0 AND COALESCE(t.recurring, 0) = 0 AND COALESCE(t.due_date, '') = '' "
                f"AND t.status NOT IN ({','.join('?' * len(_GOLIVE_SKIP_STATUS))})",
                (task_id, *_GOLIVE_SKIP_STATUS)).fetchone()
            if not row or not (row['ms_due'] or '').strip():
                return ''
            due = row['ms_due'].strip()
            cur = conn.execute("UPDATE tasks SET due_date = ?, updated_at = ? "
                               "WHERE id = ? AND COALESCE(due_date, '') = ''",
                               (due, datetime.now().isoformat(), task_id))
            conn.commit()
        if cur.rowcount:
            log_activity(task_id, actor, f'Fällig bis → {due} (vom Meilenstein übernommen)')
            resequence(task_id, '', actor)
            return due
    except Exception as e:   # pragma: no cover — Zusatz, darf das Speichern nie kippen
        print(f'inherit_milestone_due {task_id}: {type(e).__name__}: {e}')
    return ''


def claim_milestone_due(milestone_id, expected_due, new_due):
    """Meilensteintermin nur setzen, wenn er noch dem Vorschaustand entspricht."""
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE milestones SET due_date = ? WHERE id = ? AND COALESCE(due_date, '') = ?",
            (new_due, milestone_id, expected_due or ''))
        conn.commit()
    return cur.rowcount


def claim_task_due(task_id, expected_due, new_due):
    """Frist setzen, nur wenn sie noch so dasteht wie in der Vorschau und die Aufgabe
    offen ist — eine Anweisung, kein Zeitfenster. Rückgabe 0 = Konflikt."""
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE tasks SET due_date = ?, updated_at = ? "
            "WHERE id = ? AND COALESCE(due_date, '') = ? AND archived = 0 "
            f"AND status NOT IN ({','.join('?' * len(_GOLIVE_SKIP_STATUS))})",
            (new_due, datetime.now().isoformat(), task_id, expected_due or '',
             *_GOLIVE_SKIP_STATUS))
        conn.commit()
    return cur.rowcount


def planned_ends(task_ids):
    """Letzter verplanter Tag je Aufgabe aus task_day_allocations — {task_id: iso}.
    Eine Abfrage für die ganze Liste (kein N+1)."""
    ids = [t for t in task_ids if t]
    if not ids:
        return {}
    out = {}
    with get_conn() as conn:
        for i in range(0, len(ids), 500):
            chunk = ids[i:i + 500]
            for r in conn.execute(
                    f"SELECT task_id, MAX(date) AS d FROM task_day_allocations "
                    f"WHERE task_id IN ({','.join('?' * len(chunk))}) GROUP BY task_id", chunk):
                out[r['task_id']] = r['d']
    return out


def allocation_progress(task_ids, today_iso):
    """Je Aufgabe (Σ verplante Stunden bis einschließlich heute, Σ verplante Stunden) —
    Grundlage des Soll-Fortschritts. Eine Abfrage für die ganze Liste."""
    ids = [t for t in task_ids if t]
    if not ids:
        return {}
    out = {}
    with get_conn() as conn:
        for i in range(0, len(ids), 500):
            chunk = ids[i:i + 500]
            for r in conn.execute(
                    f"SELECT task_id, SUM(CASE WHEN date <= ? THEN hours ELSE 0 END) AS past, "
                    f"SUM(hours) AS total FROM task_day_allocations "
                    f"WHERE task_id IN ({','.join('?' * len(chunk))}) GROUP BY task_id",
                    (today_iso, *chunk)):
                out[r['task_id']] = (float(r['past'] or 0), float(r['total'] or 0))
    return out


_BOOKED_SQL = ("(SELECT COALESCE(SUM(te.hours), 0) FROM time_entries te "
               " WHERE te.task_id = t.id OR te.task_id IN "
               "   (SELECT s.id FROM tasks s WHERE s.parent_task_id = t.id)) AS booked_hours")


def get_all_project_tasks():
    """Alle Top-Level-Aufgaben mit Projekt — wie get_tasks_by_project inkl. archivierter
    (Projektsichten sehen alles) — samt gemergter gebuchter Stunden. Grundlage der
    Fortschrittsliste je Projekt; eine Abfrage statt einer je Projekt."""
    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT t.*, {_BOOKED_SQL} FROM tasks t WHERE COALESCE(t.project, '') <> '' "
            "AND (t.parent_task_id IS NULL OR t.parent_task_id = '')").fetchall()
    return [dict(r) for r in rows]


def pct_half_up(part, whole):
    """Prozent, kaufmännisch gerundet wie JS Math.round (Python round() rundet 62,5 auf 62)."""
    return int(part / whole * 100 + 0.5) if whole > 0 else 0


def task_figures(task, actual=None):
    """Kennzahlen einer Aufgabe (Issue #21, GLOSSARY): Aufwand, Ist, Restaufwand, Prognose,
    Fortschritt. actual = gebuchte Stunden (Standard: task['booked_hours'], gemergt mit
    Unteraufgaben). Restaufwand: erledigt 0, sonst der korrigierte Wert, sonst Aufwand − Ist
    (nie negativ). Prognose = Ist + Restaufwand, Fortschritt = Ist ÷ Prognose.
    Zwilling: core.js taskFigures()."""
    effort = float(task.get('estimated_hours') or 0)
    ist = float(task.get('booked_hours') or 0) if actual is None else float(actual or 0)
    done = task.get('status') == 'Erledigt'
    raw = task.get('remaining_hours')
    if done:
        rest, source = 0.0, 'done'
    elif raw not in (None, ''):
        rest, source = max(float(raw), 0.0), 'manual'
    else:
        rest, source = max(effort - ist, 0.0), 'derived'
    forecast = ist + rest
    if done:
        progress = 100
    else:
        progress = pct_half_up(ist, forecast)
    return {'effort': round(effort, 2), 'actual': round(ist, 2), 'remaining': round(rest, 2),
            'remaining_source': source, 'forecast': round(forecast, 2), 'progress': progress}


def booked_hours_map(task_ids):
    """Gemergte gebuchte Stunden (eigene + Unteraufgaben) je Aufgabe — {id: h}."""
    ids = [t for t in task_ids if t]
    out = {}
    with get_conn() as conn:
        for i in range(0, len(ids), 500):
            chunk = ids[i:i + 500]
            for r in conn.execute(
                    f"SELECT t.id, {_BOOKED_SQL} FROM tasks t "
                    f"WHERE t.id IN ({','.join('?' * len(chunk))})", chunk):
                out[r['id']] = float(r['booked_hours'] or 0)
    return out


# ── Users ─────────────────────────────────────────────────────────────────────

def get_users():
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, username, is_admin, created_at, employee_role, visible_teams, visible_locations, "
            "app_see_foreign, web_see_foreign, may_edit_master_data, may_plan, read_only, may_delete_tasks, may_birdview, "
            "vis_scope, scope_teams, customer_scope, customer_locations, assign_override, email, totp_enabled, " + ', '.join(ASSIGN_RIGHTS) + " "
            "FROM users ORDER BY username COLLATE NOCASE"
        ).fetchall()
        return [dict(r) for r in rows]


def get_task_creations(since_iso, limit=100):
    """Auswertung „wer hat Aufgaben angelegt" (Admin-Bereich).
    Bewusst inkl. archivierter Aufgaben — Archivieren darf die Statistik nicht verfälschen."""
    with get_conn() as conn:
        summary = [dict(r) for r in conn.execute(
            """SELECT created_by, created_via, COUNT(*) AS count FROM tasks
               WHERE created_at >= ? GROUP BY created_by, created_via ORDER BY count DESC""",
            (since_iso,)
        ).fetchall()]
        recent = [dict(r) for r in conn.execute(
            """SELECT id, title, customer, created_by, created_via, created_at FROM tasks
               WHERE created_at >= ? ORDER BY created_at DESC LIMIT ?""",
            (since_iso, limit)
        ).fetchall()]
    return {'summary': summary, 'recent': recent}


# ── Login-Historie / Aktivität ───────────────────────────────────────────────
def log_login(user_id, username, success, ip='', user_agent=''):
    """Ein Login-Ereignis protokollieren (Erfolg wie Fehlversuch).
    user_id='' wenn der Benutzername keinem Konto zuzuordnen war."""
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO login_history (id, user_id, username, success, ip, user_agent, created_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (str(uuid.uuid4()), user_id or '', username, int(bool(success)),
             ip or '', (user_agent or '')[:400], datetime.now().isoformat()),
        )
        conn.commit()


def touch_user_activity(user_id):
    """Zeitstempel der letzten Aktivität setzen (Grundlage für „Aktuell angemeldet")."""
    with get_conn() as conn:
        conn.execute("UPDATE users SET last_activity=? WHERE id=?",
                     (datetime.now().isoformat(), user_id))
        conn.commit()


def get_online_users(minutes=10):
    """Benutzer mit Aktivität in den letzten `minutes` Minuten (zuletzt aktiv zuerst)."""
    cutoff = (datetime.now() - timedelta(minutes=minutes)).isoformat()
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, username, is_admin, last_activity FROM users "
            "WHERE last_activity >= ? ORDER BY last_activity DESC",
            (cutoff,)
        ).fetchall()
        return [dict(r) for r in rows]


def get_login_history(user_id, limit=200):
    """Login-Ereignisse eines Benutzers (neueste zuerst)."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, user_id, username, success, ip, user_agent, created_at "
            "FROM login_history WHERE user_id=? ORDER BY created_at DESC LIMIT ?",
            (user_id, limit)
        ).fetchall()
        return [dict(r) for r in rows]


# ── Freitext-Anlagen im Hintergrund (Glocke im Header) ──────────────────────
# Ein Eintrag je Klick auf „Aufgabe erzeugen & schließen". Er überlebt den Lauf
# und ist die einzige Spur eines GESCHEITERTEN Laufs — deshalb bleibt raw_text
# dort stehen, während er bei Erfolg geleert wird (die Aufgabe trägt ihn dann als
# description, ein zweites Mal wäre reine Verdopplung).

def create_ai_intake(user_id, username, raw_text):
    now = datetime.now().isoformat()
    row = {'id': str(uuid.uuid4()), 'user_id': user_id, 'username': username,
           'status': 'running', 'task_id': '', 'title': '', 'customer': '',
           'raw_text': raw_text, 'error': '', 'created_at': now, 'updated_at': now}
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO ai_intakes (id, user_id, username, status, task_id, title, "
            "customer, raw_text, error, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (row['id'], user_id, username, 'running', '', '', '', raw_text, '', now, now))
        conn.commit()
    return row


def finish_ai_intake(intake_id, task_id, title, customer):
    """Erfolgreicher Lauf. raw_text wird geleert — er steht jetzt an der Aufgabe."""
    with get_conn() as conn:
        conn.execute(
            "UPDATE ai_intakes SET status='ok', task_id=?, title=?, customer=?, "
            "raw_text='', error='', updated_at=? WHERE id=?",
            (task_id, title, customer, datetime.now().isoformat(), intake_id))
        conn.commit()


def fail_ai_intake(intake_id, error):
    """Gescheiterter Lauf — raw_text bleibt stehen, damit der Text nicht verloren ist."""
    with get_conn() as conn:
        conn.execute(
            "UPDATE ai_intakes SET status='error', error=?, updated_at=? WHERE id=?",
            ((error or '')[:500], datetime.now().isoformat(), intake_id))
        conn.commit()


_GUARD_LOG_KEEP = 1000


def add_guard_log(username, source, action, score, hits, excerpt):
    """Treffer des KI-Wächters protokollieren (Admin → KI → KI-Wächter)."""
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO ai_guard_log (id, created_at, username, source, action, score, hits, excerpt) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (str(uuid.uuid4()), datetime.now().isoformat(), (username or '')[:120],
             (source or '')[:60], (action or '')[:20], float(score or 0),
             (hits or '')[:300], (excerpt or '')[:300]))
        conn.execute(
            "DELETE FROM ai_guard_log WHERE id NOT IN "
            "(SELECT id FROM ai_guard_log ORDER BY created_at DESC LIMIT ?)", (_GUARD_LOG_KEEP,))
        conn.commit()


def get_guard_log(limit=100):
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM ai_guard_log ORDER BY created_at DESC LIMIT ?",
                            (int(limit),)).fetchall()
        total = conn.execute("SELECT COUNT(*) FROM ai_guard_log").fetchone()[0]
        return {'rows': [dict(r) for r in rows], 'total': total}


def clear_guard_log():
    with get_conn() as conn:
        conn.execute("DELETE FROM ai_guard_log")
        conn.commit()


def stale_ai_intakes(max_age_seconds):
    """Hängengebliebene Läufe (Container-Neustart mitten im Thread) auf 'error'
    setzen — sonst dreht sich der Spinner in der Glocke für immer.
    Gibt die Zahl der abgeräumten Zeilen zurück."""
    grenze = (datetime.now() - timedelta(seconds=max_age_seconds)).isoformat()
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE ai_intakes SET status='error', error='timeout', updated_at=? "
            "WHERE status='running' AND updated_at < ?",
            (datetime.now().isoformat(), grenze))
        conn.commit()
        return cur.rowcount


def get_ai_intakes(user_id, days=7, limit=20):
    """Die letzten Freitext-Anlagen EINES Benutzers, neueste zuerst.
    Der Titel kommt per LEFT JOIN live aus tasks, damit eine zwischenzeitliche
    Korrektur (auch die der KI-Rechtschreibprüfung) in der Liste ankommt; für
    gelöschte Aufgaben und Fehlläufe bleibt die Kopie die Quelle. `role` (wem die
    Aufgabe zugeordnet wurde) kommt nur live — die Zuständigkeit ändert sich im
    Board laufend, ein Schnappschuss wäre dort schnell falsch; fehlt die Aufgabe,
    bleibt das Feld leer."""
    seit = (datetime.now() - timedelta(days=days)).isoformat()
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT ai.id, ai.status, ai.task_id, ai.error, ai.raw_text, ai.created_at, "
            "       COALESCE(NULLIF(t.title, ''),    ai.title)    AS title, "
            "       COALESCE(NULLIF(t.customer, ''), ai.customer) AS customer, "
            "       COALESCE(t.role, '') AS role, "
            "       (t.id IS NOT NULL) AS task_exists "
            "FROM ai_intakes ai LEFT JOIN tasks t ON t.id = ai.task_id "
            "WHERE ai.user_id=? AND ai.created_at >= ? "
            "ORDER BY ai.created_at DESC LIMIT ?",
            (user_id, seit, limit)).fetchall()
        return [dict(r) for r in rows]


def get_ai_intake(intake_id):
    with get_conn() as conn:
        return _row(conn.execute("SELECT * FROM ai_intakes WHERE id=?", (intake_id,)).fetchone())


def delete_ai_intake(intake_id, user_id):
    """Nur die eigene Zeile. Gibt True zurück, wenn wirklich etwas entfernt wurde."""
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM ai_intakes WHERE id=? AND user_id=?", (intake_id, user_id))
        conn.commit()
        return cur.rowcount > 0


def purge_ai_intakes(days=30):
    """Beiläufiges Aufräumen — die Glocke zeigt ohnehin nur 7 Tage. Kein Cron nötig."""
    grenze = (datetime.now() - timedelta(days=days)).isoformat()
    with get_conn() as conn:
        conn.execute("DELETE FROM ai_intakes WHERE created_at < ?", (grenze,))
        conn.commit()


# ── Auto-Dispatch-Läufe im Hintergrund (Glocke im Header) ──────────────────
# JSON-Spalten werden hier ein- und ausgepackt; die Aufrufer sehen Listen/Dicts.

_RUN_JSON = ('rows', 'capacity', 'errors', 'result')


def _run_out(row, with_rows=True):
    if not row:
        return None
    d = dict(row)
    for k in _RUN_JSON:
        raw = d.pop(f'{k}_json', None)
        if k == 'rows' and not with_rows:
            continue
        try:
            d[k] = json.loads(raw) if raw else ([] if k in ('rows', 'errors') else {})
        except (TypeError, ValueError):
            d[k] = [] if k in ('rows', 'errors') else {}
    d['assign'] = bool(d.get('assign'))
    d['include_parked'] = bool(d.get('include_parked'))
    d['seen'] = bool(d.get('seen'))
    return d


def create_dispatch_run(user_id, username, assign, include_parked, total):
    now = datetime.now().isoformat()
    rid = str(uuid.uuid4())
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO dispatch_runs (id, user_id, username, status, assign, include_parked, "
            "total, analyzed, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (rid, user_id, username, 'running', 1 if assign else 0,
             1 if include_parked else 0, int(total), 0, now, now))
        conn.commit()
    return rid


_RUN_WRITABLE = {'status', 'total', 'analyzed', 'error', 'seen'}


def update_dispatch_run(run_id, **fields):
    """Felder setzen; rows/capacity/errors/result werden als JSON abgelegt.
    `only_status` (optional): nur schreiben, wenn der Lauf gerade in einem dieser
    Zustände ist — verhindert, dass der Worker einen verworfenen Lauf wiederbelebt.
    Gibt die Zahl der geänderten Zeilen zurück."""
    only = fields.pop('only_status', None)
    sets, vals = [], []
    for k, v in fields.items():
        if k in _RUN_JSON:
            sets.append(f'{k}_json=?')
            vals.append(json.dumps(v, ensure_ascii=False))
        elif k in _RUN_WRITABLE:
            sets.append(f'{k}=?')
            vals.append(v)
    if not sets:
        return 0
    sets.append('updated_at=?')
    vals.append(datetime.now().isoformat())
    sql = f"UPDATE dispatch_runs SET {', '.join(sets)} WHERE id=?"
    vals.append(run_id)
    if only:
        sql += f" AND status IN ({','.join('?' * len(only))})"
        vals.extend(only)
    with get_conn() as conn:
        cur = conn.execute(sql, vals)
        conn.commit()
        return cur.rowcount


def get_dispatch_run(run_id, user_id=None):
    """Ein Lauf inkl. Zeilen. Mit user_id nur der eigene (fremd → None)."""
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM dispatch_runs WHERE id=?", (run_id,)).fetchone()
    d = _run_out(row)
    if d and user_id is not None and d.get('user_id') != user_id:
        return None
    return d


def get_dispatch_run_status(run_id):
    with get_conn() as conn:
        row = conn.execute("SELECT status FROM dispatch_runs WHERE id=?", (run_id,)).fetchone()
    return row['status'] if row else ''


def list_dispatch_runs(user_id, days=7, limit=10):
    """Läufe EINES Benutzers für die Glocke — ohne Zeilen (bleibt leicht) und
    ohne verworfene."""
    seit = (datetime.now() - timedelta(days=days)).isoformat()
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM dispatch_runs WHERE user_id=? AND created_at >= ? "
            "AND status <> 'cancelled' ORDER BY created_at DESC LIMIT ?",
            (user_id, seit, limit)).fetchall()
    return [_run_out(r, with_rows=False) for r in rows]


def running_dispatch_run(user_id):
    """Laufende Planung dieses Benutzers (id) oder ''."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id FROM dispatch_runs WHERE user_id=? AND status='running' "
            "ORDER BY created_at DESC LIMIT 1", (user_id,)).fetchone()
    return row['id'] if row else ''


def open_dispatch_run(user_id):
    """Noch nicht abgeschlossene Planung (läuft oder wartet auf Bestätigung) oder ''."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id FROM dispatch_runs WHERE user_id=? AND status IN ('running','ready') "
            "ORDER BY created_at DESC LIMIT 1", (user_id,)).fetchone()
    return row['id'] if row else ''


def stale_dispatch_runs(max_age_seconds):
    """Läufe ohne Lebenszeichen (Container-Neustart mitten im Thread) → 'error'.
    Der Worker frischt updated_at nach jedem Block auf."""
    grenze = (datetime.now() - timedelta(seconds=max_age_seconds)).isoformat()
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE dispatch_runs SET status='error', error='stale', updated_at=? "
            "WHERE status='running' AND updated_at < ?",
            (datetime.now().isoformat(), grenze))
        conn.commit()
        return cur.rowcount


def purge_dispatch_runs(days=30):
    grenze = (datetime.now() - timedelta(days=days)).isoformat()
    with get_conn() as conn:
        conn.execute("DELETE FROM dispatch_runs WHERE created_at < ?", (grenze,))
        conn.commit()


# ── Auftrag einlesen: Läufe, Dateien, Aufgabenquellen (orders.py) ─────────────

_ORDER_JSON = {'rows': '[]', 'offer': '{}', 'errors': '[]', 'result': '{}'}
_ORDER_COLS = {'status', 'customer', 'project', 'project_id', 'total', 'analyzed', 'error', 'seen'}
_FILE_LIST_COLS = ('id, import_id, project_id, parent_id, name, kind, mime, size, sha256, use, meta_json, '
                   'error, created_by, created_at')


def _loads(raw, default):
    try:
        return json.loads(raw) if raw else json.loads(default)
    except (TypeError, ValueError):
        return json.loads(default)


def create_order_import(user_id, username, via='web'):
    now, oid = datetime.now().isoformat(), str(uuid.uuid4())
    with get_conn() as conn:
        conn.execute('INSERT INTO order_imports (id, user_id, username, via, created_at, updated_at) '
                     'VALUES (?,?,?,?,?,?)', (oid, user_id, username, via, now, now))
        conn.commit()
    return oid


def get_order_import(import_id, user_id=None):
    """Ein Lauf samt Zeilen. Mit user_id nur der eigene (fremd → None)."""
    with get_conn() as conn:
        row = conn.execute('SELECT * FROM order_imports WHERE id=?', (import_id,)).fetchone()
    if not row or (user_id is not None and row['user_id'] != user_id):
        return None
    d = dict(row)
    for k, default in _ORDER_JSON.items():
        d[k] = _loads(d.pop(f'{k}_json'), default)
    return d


def update_order_import(import_id, only_status=None, **fields):
    """Felder setzen (rows/offer/errors/result als JSON). only_status: nur aus diesen Zuständen
    heraus — macht Übernahme und Verwerfen eindeutig. Rückgabe: Zahl geänderter Zeilen."""
    sets, vals = ['updated_at=?'], [datetime.now().isoformat()]
    for k, v in fields.items():
        if k in _ORDER_JSON:
            sets.append(f'{k}_json=?'); vals.append(json.dumps(v, ensure_ascii=False))
        elif k in _ORDER_COLS:
            sets.append(f'{k}=?'); vals.append(v)
        else:
            raise KeyError(k)
    sql = f"UPDATE order_imports SET {', '.join(sets)} WHERE id=?"
    vals.append(import_id)
    if only_status:
        sql += f" AND status IN ({','.join('?' * len(only_status))})"
        vals += list(only_status)
    with get_conn() as conn:
        cur = conn.execute(sql, vals)
        conn.commit()
        return cur.rowcount


def list_order_imports(user_id, days=7, limit=10):
    """Läufe eines Benutzers für die Glocke (ohne Entwürfe und verworfene, ohne Zeilen). Offene
    bleiben stehen, bis sie übernommen oder gelöscht sind — sonst wären sie unerreichbar."""
    seit = (datetime.now() - timedelta(days=days)).isoformat()
    with get_conn() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT id, status, customer, project, total, analyzed, error, seen, created_at, updated_at "
            "FROM order_imports WHERE user_id=? AND (created_at >= ? OR status<>'done') AND status NOT IN ('draft','cancelled') "
            "ORDER BY updated_at DESC LIMIT ?", (user_id, seit, limit)).fetchall()]


def open_order_draft(user_id, hours=24):
    """Jüngster Entwurf (Dateien gesammelt, noch nicht ausgewertet) oder None."""
    seit = (datetime.now() - timedelta(hours=hours)).isoformat()
    with get_conn() as conn:
        row = conn.execute(
            "SELECT i.id, COUNT(f.id) AS files FROM order_imports i JOIN project_files f ON f.import_id = i.id "
            "WHERE i.user_id=? AND i.status='draft' AND i.updated_at >= ? GROUP BY i.id "
            "ORDER BY i.updated_at DESC LIMIT 1", (user_id, seit)).fetchone()
    return dict(row) if row else None


def stale_order_imports(max_age_seconds):
    """Läufe ohne Lebenszeichen (Neustart mitten im Thread) → Fehler bzw. zurück zur Vorschau."""
    grenze = (datetime.now() - timedelta(seconds=max_age_seconds)).isoformat()
    now = datetime.now().isoformat()
    with get_conn() as conn:
        conn.execute("UPDATE order_imports SET status='error', error='stale', updated_at=? "
                     "WHERE status='running' AND updated_at < ?", (now, grenze))
        conn.execute("UPDATE order_imports SET status='ready', updated_at=? "
                     "WHERE status='writing' AND updated_at < ?", (now, grenze))
        conn.commit()


def purge_order_imports(days=30):
    """Nicht übernommene Importe samt Dateien nach `days` Tagen löschen, verworfene sofort."""
    grenze = (datetime.now() - timedelta(days=days)).isoformat()
    with get_conn() as conn:
        conn.execute("DELETE FROM project_files WHERE project_id='' AND import_id IN (SELECT id FROM order_imports "
                     "WHERE status='cancelled' OR updated_at < ?)", (grenze,))
        conn.execute("DELETE FROM order_imports WHERE (status='cancelled' OR updated_at < ?)", (grenze,))
        conn.commit()


def _file_out(row):
    d = dict(row)
    d['meta'] = _loads(d.pop('meta_json', ''), '{}')
    if 'parts_json' in d:
        d['parts'] = _loads(d.pop('parts_json'), '[]')
    return d


def add_order_file(import_id, item, parent_id='', use='thread', username=''):
    """Gelesene Datei (docread.read-Eintrag) ablegen. Dieselbe Datei im selben Import → vorhandene id."""
    with get_conn() as conn:
        dup = conn.execute('SELECT id FROM project_files WHERE import_id=? AND sha256=?',
                           (import_id, item['sha256'])).fetchone()
        if dup:
            return dup['id'], False
        fid = str(uuid.uuid4())
        conn.execute(
            'INSERT INTO project_files (id, import_id, parent_id, name, kind, mime, size, sha256, use, meta_json, '
            'parts_json, error, content, created_by, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (fid, import_id, parent_id, item['name'], item['kind'], item['mime'], len(item['data']), item['sha256'],
             use, json.dumps(item['meta'], ensure_ascii=False), json.dumps(item['parts'], ensure_ascii=False),
             item['error'], sqlite3.Binary(item['data']), username, datetime.now().isoformat()))
        conn.execute('UPDATE order_imports SET updated_at=? WHERE id=?', (datetime.now().isoformat(), import_id))
        conn.commit()
    return fid, True


def find_order_file(import_id, sha256):
    with get_conn() as conn:
        row = conn.execute('SELECT id FROM project_files WHERE import_id=? AND sha256=?', (import_id, sha256)).fetchone()
    return row['id'] if row else ''


def list_order_files(import_id, with_text=False):
    cols = _FILE_LIST_COLS + (', parts_json' if with_text else '')
    with get_conn() as conn:
        return [_file_out(r) for r in conn.execute(
            f'SELECT {cols} FROM project_files WHERE import_id=? ORDER BY rowid', (import_id,)).fetchall()]


def list_project_files(project_id):
    with get_conn() as conn:
        return [_file_out(r) for r in conn.execute(
            f"SELECT {_FILE_LIST_COLS} FROM project_files WHERE project_id=? AND project_id<>'' ORDER BY rowid",
            (project_id,)).fetchall()]


def get_project_file(file_id, with_content=False):
    cols = _FILE_LIST_COLS + (', content' if with_content else '')
    with get_conn() as conn:
        row = conn.execute(f'SELECT {cols} FROM project_files WHERE id=?', (file_id,)).fetchone()
    return _file_out(row) if row else None


def set_file_use(import_id, uses):
    """uses = {datei-id: offer|thread|ignore}."""
    with get_conn() as conn:
        for fid, use in uses.items():
            conn.execute('UPDATE project_files SET use=? WHERE id=? AND import_id=?', (use, fid, import_id))
        conn.commit()


def assign_files_to_project(import_id, project_id):
    """Dateien eines Imports am Projekt ablegen; was dort schon liegt, wird nicht doppelt gespeichert.
    Rückgabe {alte id: gültige id} für die Quellenangaben."""
    ids = {}
    with get_conn() as conn:
        have = {r['sha256']: r['id'] for r in conn.execute(
            'SELECT id, sha256 FROM project_files WHERE project_id=?', (project_id,))}
        for r in conn.execute('SELECT id, sha256 FROM project_files WHERE import_id=? ORDER BY rowid',
                              (import_id,)).fetchall():
            old = have.get(r['sha256'])
            if old and old != r['id']:
                conn.execute('UPDATE project_files SET parent_id=? WHERE parent_id=?', (old, r['id']))
                conn.execute('DELETE FROM project_files WHERE id=?', (r['id'],))
            else:
                conn.execute('UPDATE project_files SET project_id=? WHERE id=?', (project_id, r['id']))
            ids[r['id']] = old or r['id']
        conn.commit()
    return ids


def delete_project_file(file_id):
    """Datei löschen. Die Quellenangabe an Aufgaben bleibt als Name stehen; Anlagen einer
    gelöschten E-Mail bleiben eigenständig erhalten."""
    with get_conn() as conn:
        conn.execute("UPDATE task_sources SET file_id='' WHERE file_id=?", (file_id,))
        conn.execute("UPDATE project_files SET parent_id='' WHERE parent_id=?", (file_id,))
        n = conn.execute('DELETE FROM project_files WHERE id=?', (file_id,)).rowcount
        conn.commit()
        return n


def add_task_source(task_id, file_id, file_name, place, quote):
    with get_conn() as conn:
        conn.execute('INSERT INTO task_sources (id, task_id, file_id, file_name, place_json, quote, created_at) '
                     'VALUES (?,?,?,?,?,?,?)', (str(uuid.uuid4()), task_id, file_id or '', file_name or '',
                                                json.dumps(place or {}, ensure_ascii=False), quote or '',
                                                datetime.now().isoformat()))
        conn.commit()


def get_task_sources(task_id):
    with get_conn() as conn:
        rows = conn.execute('SELECT s.*, COALESCE(f.project_id, \'\') AS project_id FROM task_sources s '
                            'LEFT JOIN project_files f ON f.id = s.file_id WHERE s.task_id=? ORDER BY s.rowid',
                            (task_id,)).fetchall()
    return [{**{k: r[k] for k in ('file_id', 'file_name', 'quote', 'project_id')},
             'place': _loads(r['place_json'], '{}')} for r in rows]


def project_files_size():
    with get_conn() as conn:
        r = conn.execute('SELECT COUNT(*) AS n, COALESCE(SUM(size),0) AS b FROM project_files').fetchone()
        return {'count': r['n'], 'bytes': r['b']}


# ── Agent-Läufe (Protokoll) ────────────────────────────────────────────────

def start_agent_run(agent, trigger='auto'):
    with get_conn() as conn:
        cur = conn.execute("INSERT INTO agent_runs (agent, trigger, started_at) VALUES (?,?,?)",
                           (agent, trigger, datetime.now().isoformat()))
        conn.commit()
        return cur.lastrowid


def finish_agent_run(run_id, checked=0, placed=0, parked=0, skipped=0, error='', errors=0):
    with get_conn() as conn:
        row = conn.execute("SELECT agent FROM agent_runs WHERE id=?", (run_id,)).fetchone()
        conn.execute(
            "UPDATE agent_runs SET finished_at=?, checked=?, placed=?, parked=?, skipped=?, "
            "errors=?, error=? WHERE id=?",
            (datetime.now().isoformat(), checked, placed, parked, skipped, int(errors or 0),
             str(error or '')[:500], run_id))
        if row:   # Protokoll auf die letzten 200 Läufe je Agent begrenzen
            conn.execute("DELETE FROM agent_runs WHERE agent=? AND id NOT IN "
                         "(SELECT id FROM agent_runs WHERE agent=? ORDER BY id DESC LIMIT 200)",
                         (row['agent'], row['agent']))
        conn.commit()


def list_agent_runs(agent, limit=10):
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM agent_runs WHERE agent=? ORDER BY id DESC LIMIT ?",
                            (agent, limit)).fetchall()
    return [dict(r) for r in rows]


def close_stale_agent_runs():
    """Läufe ohne Ende (Neustart mitten im Lauf) abschließen."""
    with get_conn() as conn:
        conn.execute("UPDATE agent_runs SET finished_at=?, error='abgebrochen (Neustart)' "
                     "WHERE finished_at=''", (datetime.now().isoformat(),))
        conn.commit()


# ── Zuweisungs-Meldungen (Glocke im Header) ────────────────────────────────
# Session-frei wie log_activity: notify_task_assigned wird auch aus dem
# MCP-Pfad (nur X-API-Key, keine session) und aus ingest/HubSpot (kein
# Request-Kontext) aufgerufen.

AGENT_ACTOR = 'KI-Agent'   # Akteursname des Hintergrund-Agenten (agents.ACTOR)


def notify_task_assigned(task, role, actor):
    """Legt für jeden Benutzer mit employee_role==role (außer dem Akteur selbst)
    eine Zuweisungs-Benachrichtigung an. Der Selbstausschluss läuft über einen
    einfachen Namensvergleich: ein echter Benutzername schließt sich damit aus
    (keine Meldung über die eigene Aktion), während 'KI'/'MCP (...)'/
    'ERP-Schnittstelle'/'HubSpot' nie mit einem echten Benutzernamen
    übereinstimmen und deshalb immer eine Meldung auslösen — zu Recht, dort hat
    sich niemand selbst zugewiesen."""
    if role in ('', 'inbox'):
        return
    if actor == AGENT_ACTOR:
        return   # der Agent meldet je Lauf gesammelt (add_notice 'assigned'), nicht je Aufgabe
    now = datetime.now().isoformat()
    with get_conn() as conn:
        empfaenger = conn.execute(
            "SELECT id FROM users WHERE employee_role=? AND username<>?",
            (role, actor or '')).fetchall()
        for r in empfaenger:
            conn.execute(
                "INSERT INTO task_assignments (id, user_id, task_id, ticket_id, title, "
                "customer, role, actor, seen, created_at) VALUES (?,?,?,?,?,?,?,?,0,?)",
                (str(uuid.uuid4()), r['id'], task.get('id', ''), task.get('ticket_id', ''),
                 task.get('title', ''), task.get('customer', ''), role, actor or '', now))
        conn.commit()


def get_task_assignments(user_id, days=7, limit=20):
    """Die letzten Zuweisungs-Meldungen EINES Benutzers, neueste zuerst. Titel/
    Kunde kommen per LEFT JOIN live aus tasks (wie get_ai_intakes), damit eine
    spätere Korrektur ankommt; für gelöschte Aufgaben bleibt die Kopie stehen."""
    seit = (datetime.now() - timedelta(days=days)).isoformat()
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT ta.id, ta.task_id, ta.role, ta.actor, ta.seen, ta.created_at, "
            "       COALESCE(NULLIF(t.ticket_id, ''), ta.ticket_id) AS ticket_id, "
            "       COALESCE(NULLIF(t.title, ''),     ta.title)     AS title, "
            "       COALESCE(NULLIF(t.customer, ''),  ta.customer)  AS customer, "
            "       (t.id IS NOT NULL) AS task_exists "
            "FROM task_assignments ta LEFT JOIN tasks t ON t.id = ta.task_id "
            "WHERE ta.user_id=? AND ta.created_at >= ? "
            "ORDER BY ta.created_at DESC LIMIT ?",
            (user_id, seit, limit)).fetchall()
        return [dict(r) for r in rows]


def mark_task_assignments_seen(user_id):
    with get_conn() as conn:
        conn.execute("UPDATE task_assignments SET seen=1 WHERE user_id=? AND seen=0", (user_id,))
        conn.commit()


def delete_task_assignment(assignment_id, user_id):
    """Nur die eigene Zeile. Gibt True zurück, wenn wirklich etwas entfernt wurde."""
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM task_assignments WHERE id=? AND user_id=?",
                           (assignment_id, user_id))
        conn.commit()
        return cur.rowcount > 0


def purge_task_assignments(days=30):
    grenze = (datetime.now() - timedelta(days=days)).isoformat()
    with get_conn() as conn:
        conn.execute("DELETE FROM task_assignments WHERE created_at < ?", (grenze,))
        conn.commit()


# ── Sammelhinweise der Agents (Glocke) ───────────────────────────────────────

# Hinweis-Arten, die je Objekt zusammengefasst werden (task_id = Aufgabe bzw. bei
# golive/golive_risk die Projekt-ID) statt je Benutzer
_NOTICE_KEYED = ('budget', 'golive', 'golive_risk', 'dep_free', 'dep_moved', 'skill_req', 'skill_req_done',
                 'comment', 'review_result', 'series')


def set_project_golive_alert(project_id, status):
    """Zuletzt gemeldeten Ampelstand merken (Go-Live-Wächter)."""
    with get_conn() as conn:
        conn.execute("UPDATE projects SET golive_alert=? WHERE id=?", (status or '', project_id))
        conn.commit()


def add_notice(user_id, kind, count=1, detail='', task_id=''):
    """Hinweis anlegen — oder, wenn für (Benutzer, Art[, Aufgabe]) schon ein UNGELESENER
    existiert, diesen fortschreiben: `manual`/`error`/`budget` ersetzen Zahl und Text
    (aktueller Stand), `assigned`/`comment`/`review_result` addieren. `budget`, `comment`
    und `review_result` zählen je Aufgabe (task_id), die übrigen je Benutzer. So entsteht kein Hinweis alle zehn Minuten bzw. je Zeitbuchung."""
    now = datetime.now().isoformat()
    keyed = kind in _NOTICE_KEYED
    limit = 1500 if keyed else 500
    with get_conn() as conn:
        sql = ("SELECT id, count FROM bell_notices WHERE user_id=? AND kind=? AND seen=0 ")
        args = [user_id, kind]
        if keyed:
            sql += "AND task_id=? "
            args.append(task_id or '')
        row = conn.execute(sql + "ORDER BY created_at DESC LIMIT 1", args).fetchone()
        if row:
            new_count = row['count'] + int(count) if kind in ('assigned', 'comment', 'review_result') else int(count)
            conn.execute("UPDATE bell_notices SET count=?, detail=?, updated_at=? WHERE id=?",
                         (new_count, str(detail or '')[:limit], now, row['id']))
        else:
            conn.execute(
                "INSERT INTO bell_notices (id, user_id, kind, count, detail, task_id, seen, "
                "created_at, updated_at) VALUES (?,?,?,?,?,?,0,?,?)",
                (str(uuid.uuid4()), user_id, kind, int(count), str(detail or '')[:limit],
                 task_id or '', now, now))
        conn.commit()


def get_notice(notice_id, user_id):
    """Ein eigener Hinweis (None, wenn fremd/nicht vorhanden)."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id, kind, count, detail, task_id, seen, created_at, updated_at "
            "FROM bell_notices WHERE id=? AND user_id=?", (notice_id, user_id)).fetchone()
        return dict(row) if row else None


def get_notices(user_id, days=7, limit=20):
    seit = (datetime.now() - timedelta(days=days)).isoformat()
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, kind, count, detail, task_id, seen, created_at, updated_at FROM bell_notices "
            "WHERE user_id=? AND (created_at >= ? OR kind='briefing_unused') "   # Ja/Nein-Frage bleibt bis zur Antwort
            "ORDER BY (kind='briefing_unused') DESC, updated_at DESC LIMIT ?",
            (user_id, seit, limit)).fetchall()
        return [dict(r) for r in rows]


def mark_notices_seen(user_id):
    with get_conn() as conn:
        conn.execute("UPDATE bell_notices SET seen=1 WHERE user_id=? AND seen=0", (user_id,))
        conn.commit()


def delete_notice(notice_id, user_id):
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM bell_notices WHERE id=? AND user_id=?",
                           (notice_id, user_id))
        conn.commit()
        return cur.rowcount > 0


# ── Änderungsanträge zu Fähigkeiten ───────────────────────────────────────────
# status: clear (eindeutig, Admin bestätigt) | manual (Admin bearbeitet von Hand)
#         | applied | done (von Hand erledigt) | rejected | withdrawn

def create_skill_request(role, user_id, username, mode, ops, request_text, status, ai_comment=''):
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO skill_requests (role, user_id, username, mode, ops_json, request_text, "
            "status, ai_comment, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (role, user_id, username or '', mode, json.dumps(ops or [], ensure_ascii=False),
             str(request_text or '')[:1000], status, str(ai_comment or '')[:500],
             datetime.now().isoformat()))
        conn.commit()
        return cur.lastrowid


def _skill_req_row(row):
    d = dict(row)
    try:
        d['ops'] = json.loads(d.pop('ops_json') or '[]')
    except ValueError:
        d['ops'] = []
    return d


def get_skill_request(req_id):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM skill_requests WHERE id=?", (req_id,)).fetchone()
        return _skill_req_row(row) if row else None


def list_skill_requests(user_id=None, open_only=False, limit=30):
    sql, args = "SELECT * FROM skill_requests", []
    cond = []
    if user_id:
        cond.append("user_id=?"); args.append(user_id)
    if open_only:
        cond.append("status IN ('clear','manual')")
    if cond:
        sql += " WHERE " + " AND ".join(cond)
    sql += " ORDER BY id DESC LIMIT ?"
    args.append(limit)
    with get_conn() as conn:
        return [_skill_req_row(r) for r in conn.execute(sql, args).fetchall()]


def set_skill_request_status(req_id, status, decided_by='', note='', ops=None):
    """Nur offene Anträge (clear/manual) sind entscheidbar; Rückgabe False, wenn schon entschieden."""
    with get_conn() as conn:
        sets, args = "status=?, decided_by=?, decided_at=?, decision_note=?", [
            status, decided_by, datetime.now().isoformat(), str(note or '')[:500]]
        if ops is not None:
            sets += ", ops_json=?"; args.append(json.dumps(ops, ensure_ascii=False))
        cur = conn.execute(f"UPDATE skill_requests SET {sets} WHERE id=? AND status IN ('clear','manual')",
                           args + [req_id])
        conn.commit()
        return cur.rowcount > 0


def downgrade_skill_request(req_id, comment):
    """Antrag war „eindeutig“, ist es beim Bestätigen aber nicht mehr (Stand hat sich geändert)."""
    with get_conn() as conn:
        conn.execute("UPDATE skill_requests SET status='manual', ai_comment=? "
                     "WHERE id=? AND status IN ('clear','manual')", (str(comment or '')[:500], req_id))
        conn.commit()


def has_notice(user_id, kind):
    with get_conn() as conn:
        return conn.execute("SELECT 1 FROM bell_notices WHERE user_id=? AND kind=? LIMIT 1",
                            (user_id, kind)).fetchone() is not None


def delete_user_notices(user_id, kind):
    with get_conn() as conn:
        conn.execute("DELETE FROM bell_notices WHERE user_id=? AND kind=?", (user_id, kind))
        conn.commit()


def delete_notices_by_key(kind, key, except_user=None):
    with get_conn() as conn:
        if except_user:
            conn.execute("DELETE FROM bell_notices WHERE kind=? AND task_id=? AND user_id!=?",
                         (kind, str(key), except_user))
        else:
            conn.execute("DELETE FROM bell_notices WHERE kind=? AND task_id=?", (kind, str(key)))
        conn.commit()


def purge_notices(days=30):
    grenze = (datetime.now() - timedelta(days=days)).isoformat()
    with get_conn() as conn:
        conn.execute("DELETE FROM bell_notices WHERE created_at < ? AND kind<>'briefing_unused'", (grenze,))
        conn.commit()


# ── Abwesenheiten ─────────────────────────────────────────────────────────────
#
# Arbeitstage und Abwesenheitsfaktoren liegen hier und nicht in routes.py, weil sie
# Stammdatenwissen sind: dieselbe Rechnung brauchen die Kapazitätsprüfung, das
# Wochenbriefing und die Konfliktliste. Der Zwilling im Browser steht in
# static/core.js (_workDays / _absenceFactor) — beide Fassungen identisch halten.

ABSENCE_KINDS = ('urlaub', 'krank', 'fortbildung', 'sonstiges')


def absence_kinds():
    """Eingebaute plus eigene Abwesenheitsarten (Issue #18)."""
    try:
        extra = json.loads(get_settings().get('absence_kinds_custom') or '[]')
    except (ValueError, TypeError):
        extra = []
    out = list(ABSENCE_KINDS)
    for k in extra if isinstance(extra, list) else []:
        k = str(k or '').strip()[:40]
        if k and k not in out:
            out.append(k)
    return out


def activity_types():
    """Leistungsarten [{name, budget}] (Issue #18). budget=False: zählt nicht gegen das
    Budget der Aufgabe (z. B. Gewährleistung). Ungültige Einstellung → Vorgabe."""
    try:
        raw = json.loads(get_settings().get('activity_types') or '')
    except (ValueError, TypeError):
        raw = None
    out, seen = [], set()
    for t in raw if isinstance(raw, list) else config.ACTIVITY_TYPES_SEED:
        name = str((t or {}).get('name') or '').strip()[:60] if isinstance(t, dict) else ''
        if name and name not in seen:
            seen.add(name)
            out.append({'name': name, 'budget': bool(t.get('budget', True))})
    return out or [dict(t) for t in config.ACTIVITY_TYPES_SEED]


def activity_type_names():
    return [t['name'] for t in activity_types()]


def non_budget_activity_types():
    return {t['name'] for t in activity_types() if not t['budget']}


def warranty_activity_type():
    """Leistungsart für „auf Gewährleistung setzen“: Einstellung, sonst die erste, die nicht
    gegen das Budget zählt, sonst ''."""
    name = (get_settings().get('activity_type_warranty') or '').strip()
    names = activity_type_names()
    if name in names:
        return name
    return next(iter(sorted(non_budget_activity_types(), key=names.index)), '')


def activity_types_in_use():
    with get_conn() as conn:
        return [r[0] for r in conn.execute(
            "SELECT DISTINCT activity_type FROM time_entries WHERE COALESCE(activity_type,'') <> ''")]


def absence_kinds_in_use():
    with get_conn() as conn:
        return [r[0] for r in conn.execute("SELECT DISTINCT kind FROM absences WHERE COALESCE(kind,'') <> ''")]


def rename_activity_type(old, new):
    with get_conn() as conn:
        conn.execute("UPDATE time_entries SET activity_type=? WHERE activity_type=?", (new, old))
        conn.commit()


def hours_per_day():
    try:
        v = float(get_settings().get('hours_per_day') or 8)
    except (TypeError, ValueError):
        v = 8.0
    return v if 1 <= v <= 24 else 8.0
_DEFAULT_WORK_DAYS = (1, 2, 3, 4, 5)   # Mo–Fr, wenn nichts gepflegt ist


def normalize_work_days(raw):
    """'1,2,3' → '1,2,3'; sortiert, entdoppelt, nur 1–7. Leer bleibt leer (= Mo–Fr)."""
    tage = set()
    for teil in str(raw or '').replace(';', ',').split(','):
        teil = teil.strip()
        if teil.isdigit() and 1 <= int(teil) <= 7:
            tage.add(int(teil))
    return ','.join(str(t) for t in sorted(tage))


def work_days(emp):
    """Arbeitstage eines Mitarbeiters als Tupel von ISO-Wochentagen (1=Montag).
    Leeres Feld ⇒ Mo–Fr, damit Bestandsdaten unverändert rechnen."""
    roh = normalize_work_days((emp or {}).get('work_days', ''))
    if not roh:
        return _DEFAULT_WORK_DAYS
    return tuple(int(t) for t in roh.split(','))


def absence_factor(tag, abwesenheiten):
    """Welcher Anteil des Tages `tag` (date) fällt durch Abwesenheit aus: 0, 0.5 oder 1.

    0.5 nur an den Rändern: am ersten Tag mit start_half='pm' bzw. am letzten Tag mit
    end_half='am'. Überlappende Abwesenheiten werden addiert und bei 1.0 gedeckelt —
    zwei halbe Tage am selben Datum sind ein ganzer, nicht anderthalb."""
    iso = tag.isoformat()
    anteil = 0.0
    for a in abwesenheiten or []:
        if not (a.get('start_date', '') <= iso <= a.get('end_date', '')):
            continue
        if iso == a.get('start_date') and a.get('start_half') == 'pm':
            anteil += 0.5
        elif iso == a.get('end_date') and a.get('end_half') == 'am':
            anteil += 0.5
        else:
            anteil += 1.0
    return min(1.0, anteil)


# ── Feiertage ─────────────────────────────────────────────────────────────────
#
# Ein Feiertag auf einem Arbeitstag ist ein ganz ausgefallener Tag — wie eine ganztägige
# Abwesenheit, mit Deckelung bei 1,0 (Feiertag im Urlaub kostet nicht doppelt). Gelesen
# wird er an derselben Stelle wie die Abwesenheiten (routes._absent_day_sum ↔ core.js
# _absentDaySum). Eine leere Tabelle ändert keine Zahl.

def get_holidays(from_='', to='', location_id=None):
    """Feiertage im Fenster, nach Datum. location_id=None: alle Standorte;
    sonst die globalen plus die dieses Standorts."""
    sql, args = "SELECT * FROM holidays WHERE 1=1", []
    if from_:
        sql += " AND date >= ?"
        args.append(from_)
    if to:
        sql += " AND date <= ?"
        args.append(to)
    if location_id is not None:
        sql += " AND (location_id = '' OR location_id = ?)"
        args.append(location_id)
    sql += " ORDER BY date, location_id"
    with get_conn() as conn:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]


def holiday_dates(emp, holidays):
    """Menge der ISO-Daten, an denen für diesen Mitarbeiter ein Feiertag gilt:
    globale Einträge plus die seines Standorts."""
    ort = (emp or {}).get('location_id') or ''
    return {h['date'] for h in holidays or []
            if not h.get('location_id') or h.get('location_id') == ort}


def create_holiday(date_iso, name, location_id=''):
    """Legt einen Feiertag an; None, wenn es für Datum + Standort schon einen gibt."""
    hid = str(uuid.uuid4())
    try:
        with get_conn() as conn:
            conn.execute(
                "INSERT INTO holidays (id, date, name, location_id, created_at) VALUES (?,?,?,?,?)",
                (hid, date_iso, name, location_id or '', datetime.now().isoformat()))
            conn.commit()
    except sqlite3.IntegrityError:
        return None
    return {'id': hid, 'date': date_iso, 'name': name, 'location_id': location_id or ''}


def delete_holiday(holiday_id):
    with get_conn() as conn:
        n = conn.execute("DELETE FROM holidays WHERE id=?", (holiday_id,)).rowcount
        conn.commit()
        return n > 0


def _absence_row(row):
    d = _row(row)
    return d


def get_absences(role='', from_='', to='', limit=500):
    """Abwesenheiten, optional auf eine Rolle und ein Zeitfenster eingegrenzt.
    Das Fenster trifft jede Abwesenheit, die es ÜBERLAPPT — nicht nur die, die
    vollständig darin liegen."""
    sql  = "SELECT * FROM absences WHERE 1=1"
    args = []
    if role:
        sql += " AND role = ?"
        args.append(role)
    if from_:
        sql += " AND end_date >= ?"
        args.append(from_)
    if to:
        sql += " AND start_date <= ?"
        args.append(to)
    sql += " ORDER BY start_date DESC, role LIMIT ?"
    args.append(int(limit))
    with get_conn() as conn:
        return [_absence_row(r) for r in conn.execute(sql, args).fetchall()]


def absences_by_role(from_='', to=''):
    """{role: [abwesenheit, …]} für ein Fenster — die Form, die die Kapazitätsrechnung
    braucht (ein Lesevorgang statt einer Abfrage je Mitarbeiter)."""
    nach_rolle = {}
    for a in get_absences(from_=from_, to=to, limit=5000):
        nach_rolle.setdefault(a['role'], []).append(a)
    return nach_rolle


def get_absence(absence_id):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM absences WHERE id=?", (absence_id,)).fetchone()
        return _absence_row(row) if row else None


def create_absence(role, start_date, end_date, start_half='', end_half='',
                   kind='urlaub', note='', created_by=''):
    aid = str(uuid.uuid4())
    now = datetime.now().isoformat()
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO absences (id, role, start_date, end_date, start_half, end_half,"
            " kind, note, created_by, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (aid, role, start_date, end_date, start_half, end_half, kind, note,
             created_by, now, now))
        conn.commit()
    _series_refresh(role)
    return get_absence(aid)


_ABSENCE_WRITABLE = ('role', 'start_date', 'end_date', 'start_half', 'end_half',
                     'kind', 'note')


def update_absence(absence_id, data):
    felder, werte = [], []
    for key in _ABSENCE_WRITABLE:
        if key in data:
            felder.append(f'{key} = ?')
            werte.append(data[key])
    if not felder:
        return get_absence(absence_id)
    vorher = get_absence(absence_id) or {}
    felder.append('updated_at = ?')
    werte += [datetime.now().isoformat(), absence_id]
    with get_conn() as conn:
        conn.execute(f"UPDATE absences SET {', '.join(felder)} WHERE id = ?", werte)
        conn.commit()
    nachher = get_absence(absence_id)
    _series_refresh(vorher.get('role'), (nachher or {}).get('role'))
    return nachher


def delete_absence(absence_id):
    vorher = get_absence(absence_id) or {}
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM absences WHERE id=?", (absence_id,))
        conn.commit()
    _series_refresh(vorher.get('role'))
    return cur.rowcount > 0


def _series_refresh(*roles):
    import series
    for role in {r for r in roles if r}:
        series.refresh_role(role)


# ── Tagesgenaue Auto-Verteilung (seit v2.154) ───────────────────────────────────
#
# `schedule_task_days` hängt an denselben drei Stellen wie `notify_task_assigned`
# (eine Rolle wird verbindlich): routes._log_task_changes, routes.create_task,
# ingest.import_tickets. Deshalb muss diese Funktion — wie notify_task_assigned —
# hier in db.py liegen: routes.py importiert db UND ingest, ingest.py importiert
# nur db; eine Funktion in routes.py könnte ingest.py also nie aufrufen.
#
# _net_cap_week/_work_day_count/_daily_rate sind eine DRITTE Kopie derselben
# winzigen Formel (Zwillinge: routes.py für die Fenster-Kapazität, static/core.js
# fürs Board) — aus demselben Layering-Grund hier noch einmal, NICHT aus db.py
# nach routes.py importierbar. Bei einer Änderung der Formel alle drei Stellen
# mitziehen.

def _net_cap_week(emp):
    return (float((emp or {}).get('weekly_hours') or 0)
            * (1 - min(90.0, max(0.0, float((emp or {}).get('buffer_pct') or 0))) / 100))


def _work_day_count(emp):
    return max(1, len(work_days(emp)))


def _daily_rate(emp):
    """Netto-Stunden je Arbeitstag — zugleich die Tageskapazität der Auto-Verteilung.
    Nutzt bewusst denselben `buffer_pct` wie die Fenster-Kapazität, keinen zweiten,
    separat gepflegten Puffer."""
    return _net_cap_week(emp) / _work_day_count(emp)


# ── Persönliche Kalender: Speicher und Abzug von der Tageskapazität ──────────

CALENDAR_MODES = ('buffer', 'extra')   # zuerst aus dem Puffer | zusätzlich zum Puffer
CALENDAR_ACCESS_DEFAULT = {'central': 0, 'self_ok': 1, 'google_ok': 1, 'planning': 1, 'mode': ''}
_CAL_DAY_START, _CAL_DAY_END = '07:00', '19:00'   # ohne gepflegte Arbeitszeit


def calendar_loss_on(emp, iso):
    return float(((emp or {}).get('calendar_loss') or {}).get(iso) or 0)


def calendar_access():
    with get_conn() as conn:
        return {r['role']: {k: r[k] for k in CALENDAR_ACCESS_DEFAULT}
                for r in conn.execute("SELECT * FROM calendar_access")}


def set_calendar_access(role, data):
    cur = {**CALENDAR_ACCESS_DEFAULT, **calendar_access().get(role, {})}
    new = {k: (str(data[k]) if k == 'mode' else int(bool(data[k]))) if k in data else v
           for k, v in cur.items()}
    with get_conn() as conn:
        conn.execute("INSERT OR REPLACE INTO calendar_access (role, central, self_ok, google_ok, planning, mode) "
                     "VALUES (?,?,?,?,?,?)", (role, *new.values()))
        conn.commit()


def calendar_connections(with_secret=False):
    with get_conn() as conn:
        rows = [dict(r) for r in conn.execute("SELECT * FROM calendar_connections ORDER BY id")]
    if not with_secret:
        for r in rows:
            r.pop('secret')
    return rows


def add_calendar_connection(user_id, role, kind, account, secret):
    with get_conn() as conn:
        cid = conn.execute("INSERT INTO calendar_connections (user_id, role, kind, account, secret) "
                           "VALUES (?,?,?,?,?)", (user_id, role, kind, account, secret)).lastrowid
        conn.commit()
        return cid


def set_calendar_secret(conn_id, secret):
    with get_conn() as conn:
        conn.execute("UPDATE calendar_connections SET secret=? WHERE id=?", (secret, conn_id))
        conn.commit()


def move_calendar_connection(conn_id, role):
    """Benutzer ist jetzt mit einem anderen Mitarbeiter verknüpft: Termine ziehen mit."""
    with get_conn() as conn:
        conn.execute("UPDATE calendar_connections SET role=? WHERE id=?", (role, conn_id))
        conn.execute("UPDATE calendar_events SET role=? WHERE connection_id=?", (role, conn_id))
        conn.commit()


def delete_calendar_connection(conn_id):
    with get_conn() as conn:
        conn.execute("DELETE FROM calendar_events WHERE connection_id=?", (conn_id,))
        conn.execute("DELETE FROM calendar_connections WHERE id=?", (conn_id,))
        conn.commit()


def calendar_sync_failed(conn_id, message, reauth):
    with get_conn() as conn:
        conn.execute("UPDATE calendar_connections SET last_error=?, reauth=? WHERE id=?",
                     (message[:400], int(reauth), conn_id))
        conn.commit()


def store_calendar_events(conn_id, role, events):
    """Stand einer Verbindung ersetzen — nur, wenn es sie (für diese Rolle) noch gibt: Sie kann
    während des Abrufs getrennt worden sein."""
    with get_conn() as conn:
        conn.execute('BEGIN IMMEDIATE')
        ok = conn.execute("UPDATE calendar_connections SET last_ok_at=?, last_error='', reauth=0 "
                          "WHERE id=? AND role=?",
                          (datetime.now().isoformat(timespec='seconds'), conn_id, role)).rowcount
        if ok:
            conn.execute("DELETE FROM calendar_events WHERE connection_id=?", (conn_id,))
            conn.executemany(
                "INSERT INTO calendar_events (connection_id, role, uid, series, start, end, all_day, "
                "status, subject, private, own) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                [(conn_id, role, e['uid'], e['series'], e['start'], e['end'], e['all_day'],
                  e['status'], e['subject'], e['private'], e['own']) for e in events])
        conn.commit()


def set_calendar_link(role, uid, series, task_id, whole_series):
    with get_conn() as conn:
        conn.execute("DELETE FROM calendar_links WHERE role=? AND key=?", (role, uid))
        if series and (whole_series or not task_id):
            conn.execute("DELETE FROM calendar_links WHERE role=? AND key=?", (role, 'series:' + series))
        if task_id:
            conn.execute("INSERT INTO calendar_links (role, key, task_id) VALUES (?,?,?)",
                         (role, 'series:' + series if whole_series else uid, task_id))
        conn.commit()


def calendar_series_linked(role, task_id):
    """Ist eine ganze Kalenderserie (nicht nur ein einzelner Termin) mit der Aufgabe verknüpft?"""
    with get_conn() as conn:
        return bool(conn.execute("SELECT 1 FROM calendar_links WHERE role=? AND task_id=? AND key LIKE 'series:%'",
                                 (role, task_id)).fetchone())


_EXPORT_PART = re.compile(r' \(\d+/\d+\)$')


def calendar_events(role):
    """Termine einer Person, nach Beginn. Derselbe Termin aus zwei Quellen erscheint einmal.
    task_id/task_title: verknüpfte OFFENE Aufgabe (erledigte zählen nicht mehr als Verplanung).
    own: vom Dispatcher exportierte Aufgabe, erkannt an Kategorie/UID oder am Betreff
    „<Ticketnummer> <Titel>“ einer Aufgabe dieser Person."""
    with get_conn() as conn:
        rows = [dict(r) for r in conn.execute(
            "SELECT * FROM calendar_events WHERE role=? ORDER BY start, end, uid", (role,))]
        if not rows:
            return []
        links = {r['key']: (r['task_id'], r['title']) for r in conn.execute(
            "SELECT l.key, l.task_id, t.title FROM calendar_links l JOIN tasks t ON t.id=l.task_id "
            "WHERE l.role=? AND t.role=? AND t.archived=0 AND t.status NOT IN ('Erledigt','Zurückgestellt')",
            (role, role))}
        exported = {f"{r['ticket_id']} {r['title']}" for r in conn.execute(
            "SELECT ticket_id, title FROM tasks WHERE role=? AND archived=0 AND COALESCE(ticket_id,'')<>''",
            (role,))}
    out, seen = [], set()
    for e in rows:
        key = (e['uid'], e['start'])
        if key in seen:
            continue
        seen.add(key)
        link = links.get(e['uid']) or (links.get('series:' + e['series']) if e['series'] else None)
        e['task_id'], e['task_title'] = link or ('', '')
        e['own'] = int(bool(e['own']) or _EXPORT_PART.sub('', e['subject']) in exported)
        out.append(e)
    return out


def calendar_busy(emp, events):
    """{Tag: Terminstunden} an Arbeitstagen: „Gebucht“/„Abwesend“, innerhalb der Arbeitszeit,
    Überschneidungen einmal, höchstens ein Arbeitstag. Verknüpftes und Exportiertes zählt nicht."""
    tage = work_days(emp)
    gross = float((emp or {}).get('weekly_hours') or 0) / _work_day_count(emp)
    ws, we = (emp or {}).get('work_start') or '', (emp or {}).get('work_end') or ''
    if not (ws and we and ws < we):
        ws, we = _CAL_DAY_START, _CAL_DAY_END
    spans = {}
    for e in events:
        if e['status'] not in ('busy', 'oof') or e.get('task_id') or e.get('own'):
            continue
        start, end = datetime.fromisoformat(e['start']), datetime.fromisoformat(e['end'])
        d = start.date()
        while datetime.combine(d, datetime.min.time()) < end:
            if d.isoweekday() in tage:
                a = max(start, datetime.fromisoformat(f'{d.isoformat()}T{ws}'))
                b = min(end, datetime.fromisoformat(f'{d.isoformat()}T{we}'))
                if a < b:
                    spans.setdefault(d.isoformat(), []).append((a, b))
            d += timedelta(days=1)
    busy = {}
    for iso, liste in spans.items():
        total, bis = 0.0, None
        for a, b in sorted(liste):
            if bis is None or a > bis:
                total += (b - a).total_seconds()
            elif b > bis:
                total += (b - bis).total_seconds()
            bis = b if bis is None else max(bis, b)
        busy[iso] = min(gross, total / 3600)
    return busy


def calendar_day_loss(emp, busy, mode):
    """Was Termine von der Netto-Tageskapazität nehmen. buffer: erst den Puffer aufbrauchen."""
    net = _daily_rate(emp)
    if mode == 'buffer':
        gross = float((emp or {}).get('weekly_hours') or 0) / _work_day_count(emp)
        busy -= gross - net
    return round(min(net, max(0.0, busy)), 4)


def rebuild_calendar_loss():
    """calendar_loss neu ableiten: nach Abruf, Verknüpfung, Regel- oder Mitarbeiteränderung."""
    s = get_settings()
    rows = []
    if s.get('calendar_planning') == '1':
        access, emps = calendar_access(), get_employees()
        for role in {c['role'] for c in calendar_connections()} & set(emps):
            a = access.get(role, CALENDAR_ACCESS_DEFAULT)
            if not a['planning'] or _daily_rate(emps[role]) <= 0:
                continue
            mode = a['mode'] or s.get('calendar_mode') or 'buffer'
            for iso, busy in calendar_busy(emps[role], calendar_events(role)).items():
                loss = calendar_day_loss(emps[role], busy, mode)
                if loss > 0:
                    rows.append((role, iso, loss))
    with get_conn() as conn:
        old = {tuple(r) for r in conn.execute("SELECT role, date, hours FROM calendar_loss")}
        if old != set(rows):
            conn.execute("DELETE FROM calendar_loss")
            conn.executemany("INSERT INTO calendar_loss (role, date, hours) VALUES (?,?,?)", rows)
            conn.commit()
    import series
    series.refresh_role()   # verknüpfte Kalenderserien bestimmen die Termine ihrer Aufgabe


def calendar_preview(first, last):
    """Je verbundenem Mitarbeiter: planbare Stunden ohne Termine und unter beiden Puffer-Regeln."""
    emps = get_employees()
    absences = absences_by_role(from_=first.isoformat(), to=last.isoformat())
    holidays = get_holidays(from_=first.isoformat(), to=last.isoformat())
    out = []
    for role in sorted({c['role'] for c in calendar_connections()} & set(emps)):
        emp = emps[role]
        rate = _daily_rate(emp)
        if rate <= 0:
            continue
        busy, frei = calendar_busy(emp, calendar_events(role)), holiday_dates(emp, holidays)
        sums = {'base': 0.0, 'busy': 0.0, 'buffer': 0.0, 'extra': 0.0}
        d = first
        while d <= last:
            iso = d.isoformat()
            if d.isoweekday() in work_days(emp) and iso not in frei:
                cap = rate * (1 - absence_factor(d, absences.get(role)))
                h = busy.get(iso, 0.0)
                sums['base'] += cap
                sums['busy'] += h
                for mode in CALENDAR_MODES:
                    sums[mode] += max(0.0, cap - calendar_day_loss(emp, h, mode))
            d += timedelta(days=1)
        out.append({'role': role, 'name': emp.get('name') or role,
                    **{k: round(v, 1) for k, v in sums.items()}})
    return out


def daily_rates():
    """{role: Netto-Stunden je Arbeitstag} aller Mitarbeiter mit gepflegter Kapazität."""
    return {role: r for role, r in ((k, _daily_rate(e)) for k, e in get_employees().items()) if r > 0}


def get_task_schedule(task_id):
    """Tage-Zeilen EINER Aufgabe, nach Datum aufsteigend."""
    with get_conn() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM task_day_allocations WHERE task_id=? ORDER BY date",
            (task_id,)).fetchall()]


def delete_task_schedule(task_id):
    with get_conn() as conn:
        conn.execute("DELETE FROM task_day_allocations WHERE task_id=?", (task_id,))
        conn.commit()


def get_schedule(role='', from_='', to=''):
    """Tage-Zeilen im Fenster, optional auf eine Rolle eingegrenzt — für die
    Kalender-Anzeige, gleich mit den Aufgabenfeldern, die der Kalender braucht (ein
    Join statt einer Abfrage je Zeile). `role=''` liefert alle Rollen (der Aufrufer
    filtert anschließend über _visible_roles(), wie bei get_absences)."""
    sql = ("SELECT a.*, t.ticket_id, t.title, t.customer, t.due_date, t.status, t.priority, t.recurring "
           "FROM task_day_allocations a LEFT JOIN tasks t ON t.id = a.task_id WHERE 1=1")
    args = []
    if role:
        sql += " AND a.role = ?"; args.append(role)
    if from_:
        sql += " AND a.date >= ?"; args.append(from_)
    if to:
        sql += " AND a.date <= ?"; args.append(to)
    sql += " ORDER BY a.date, t.priority, a.created_at"
    with get_conn() as conn:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]


# Offene Aufgaben belegen Tage, abgeschlossene/pausierte/archivierte nicht (mehr).
_SCHEDULE_CLOSED = ('Erledigt', 'Zurückgestellt')
_SCHEDULE_MAX_DAYS = 500   # Iterationsdeckel gegen Endlosschleifen bei kaputten Stammdaten
_EPS = 1e-6

# Eine Sperre für die ganze Tagesplanung: Lesen der Tagesbelegung und Schreiben der neuen
# Zeilen müssen unteilbar sein. Sonst lesen zwei gleichzeitige Zuweisungen an dieselbe
# Person (KI-Verteilung mit 3 Threads, zwei Benutzer) dieselbe freie Kapazität und
# belegen denselben Tag doppelt. Ein Prozess-Lock reicht (1 gunicorn-Worker).
_schedule_lock = threading.RLock()


def _schedule_open(task):
    return (task.get('status') not in _SCHEDULE_CLOSED and not task.get('archived'))


def _release_future_days(conn, task_ids):
    """Ab heute verplante Tage freigeben — vergangene bleiben stehen (Zurückgestellt:
    die Aufgabe ruht nur, ihre bisherige Planung ist Teil ihres Verlaufs)."""
    ids = [t for t in task_ids if t]
    if not ids:
        return
    ph = ','.join('?' * len(ids))
    conn.execute(f"DELETE FROM task_day_allocations WHERE date >= ? AND task_id IN ({ph})",
                 [date.today().isoformat(), *ids])


def _drop_all_days(conn, task_ids):
    """Alle Tage löschen — für Erledigt und Archiviert. Festlegung aus d5c222d:
    erledigte und archivierte Aufgaben werden nie eingeplant, auch nicht rückwirkend."""
    ids = [t for t in task_ids if t]
    if not ids:
        return
    ph = ','.join('?' * len(ids))
    conn.execute(f"DELETE FROM task_day_allocations WHERE task_id IN ({ph})", ids)


def _append_schedule_days(conn, task_id, role, emp, add_hours, start, after=None):
    """Verteilt `add_hours` ab `start` auf die Arbeitstage dieser Rolle und FÜLLT dabei
    jeden Tag bis zur Netto-Tageskapazität auf: was andere Aufgaben an einem Tag schon
    belegen, wird abgezogen, der Rest steht dieser Aufgabe zur Verfügung. Mehrere
    Aufgaben teilen sich also einen Tag (bis 2.154 begann jede Aufgabe am Tag nach der
    letzten — der Rest jedes angebrochenen Tages verfiel, zehn 1-h-Aufgaben belegten
    zehn Tage). Nicht-Arbeitstage und Feiertage fallen aus, Abwesenheiten kürzen den Tag.
    Volle Tage werden übersprungen; Überbuchung entsteht hier nie.
    after = Position (Tag, Anteil) des Vorgängers: an diesem Tag zählt nur der Rest danach."""
    daily_cap = _daily_rate(emp)
    if daily_cap <= 0 or add_hours <= _EPS:
        return
    tage_wochentag = work_days(emp)
    ende_fenster = start + timedelta(days=_SCHEDULE_MAX_DAYS)
    holidays = get_holidays(from_=start.isoformat(), to=ende_fenster.isoformat())
    frei = holiday_dates(emp, holidays)
    absenzen = get_absences(role=role, from_=start.isoformat(), to=ende_fenster.isoformat())
    belegt = {r['date']: r['h'] for r in conn.execute(
        "SELECT date, SUM(hours) AS h FROM task_day_allocations "
        "WHERE role=? AND date>=? AND date<=? GROUP BY date",
        (role, start.isoformat(), ende_fenster.isoformat())).fetchall()}
    eigene = {r['date']: (r['id'], r['hours']) for r in conn.execute(
        "SELECT id, date, hours FROM task_day_allocations WHERE task_id=? AND date>=?",
        (task_id, start.isoformat())).fetchall()}
    now = datetime.now().isoformat()
    tag, remaining, iterationen = start, add_hours, 0
    while remaining > _EPS and iterationen < _SCHEDULE_MAX_DAYS:
        iterationen += 1
        iso = tag.isoformat()
        if tag.isoweekday() in tage_wochentag:
            ausfall = 1.0 if iso in frei else absence_factor(tag, absenzen)
            frei_heute = (max(0.0, daily_cap * (1 - ausfall) - calendar_loss_on(emp, iso))
                          - belegt.get(iso, 0.0))
            if after and after[0] == tag:
                frei_heute = min(frei_heute, daily_cap * (1 - after[1]) - eigene.get(iso, (0, 0.0))[1])
            if frei_heute > _EPS:
                take = min(frei_heute, remaining)
                if iso in eigene:   # die Aufgabe hat an dem Tag schon eine Zeile → aufstocken
                    rid, h = eigene[iso]
                    conn.execute("UPDATE task_day_allocations SET hours=? WHERE id=?",
                                 (h + take, rid))
                else:
                    conn.execute(
                        "INSERT INTO task_day_allocations (id, task_id, role, date, hours, created_at) "
                        "VALUES (?,?,?,?,?,?)", (str(uuid.uuid4()), task_id, role, iso, take, now))
                remaining -= take
        tag += timedelta(days=1)


def _trim_schedule_days(conn, task_id, remove_hours):
    """Restaufwand gesunken: kürzt vom SPÄTESTEN Tag her, bis `remove_hours` abgebaut
    sind. Vergangene Tage bleiben als Verlauf stehen (Issue #26)."""
    rows = conn.execute(
        "SELECT id, hours FROM task_day_allocations WHERE task_id=? AND date>=? ORDER BY date DESC",
        (task_id, date.today().isoformat())).fetchall()
    remaining = remove_hours
    for r in rows:
        if remaining <= _EPS:
            break
        if r['hours'] <= remaining + _EPS:
            conn.execute("DELETE FROM task_day_allocations WHERE id=?", (r['id'],))
            remaining -= r['hours']
        else:
            conn.execute("UPDATE task_day_allocations SET hours=? WHERE id=?",
                         (r['hours'] - remaining, r['id']))
            remaining = 0.0


def _schedule_one(task):
    """Plant eine Aufgabe tagesgenau ein — session-frei, idempotent, APPEND-ONLY:
    bereits verplante Tage dieser Aufgabe werden nie verschoben, nur ergänzt (Aufwand
    gestiegen), gekürzt (Aufwand gesunken) oder neu aufgesetzt (Rolle gewechselt).
    Andere Aufgaben bleiben in jedem Fall unangetastet — kein Live-Re-Leveling.

    Aufgerufen an den zentralen Schreibpunkten dieser Datei (create_task, update_task,
    batch_create_tasks, claim_inbox_task, claim_task_handover, complete_project_tasks,
    archive_done_tasks) — damit greift sie auf JEDEM Weg (Board, App, Ingest, HubSpot,
    Outlook, MCP, Freitext-Vollautomatik, Auto-Dispatch, Aktionsliste), nicht nur dort,
    wo eine Route daran gedacht hat (bis 2.154 fehlten Outlook, MCP und Vollautomatik).

    Erledigt oder archiviert ⇒ alle Tage gelöscht (nie eingeplant, d5c222d);
    Zurückgestellt ⇒ die Tage ab heute werden frei. Wird die Aufgabe wieder geöffnet,
    plant der nächste Aufruf den offenen Rest neu ein.

    Verkettung: begonnen wird frühestens, wenn die Vorgänger fertig sind (_DepCtx.plan_start);
    ist deren Ende noch nicht bestimmbar, kommen keine neuen Tage dazu."""
    tid = task.get('id') or ''
    if not tid:
        return
    role = task.get('role') or ''
    fixed = bool(task.get('recurring'))
    if fixed and _schedule_open(task):
        import series
        with _schedule_lock:
            series.refresh(task)  # Termine, Fälligkeit und Restaufwand der Serie nachführen
    try:
        # Verplant wird der RESTAUFWAND (Issue #26), nicht der volle Aufwand: Gebuchtes ist
        # erledigt, ein korrigierter Restaufwand gilt wie in den Kennzahlen.
        hours = task_figures(task, booked_hours_map([tid]).get(tid, 0.0))['remaining']
    except (TypeError, ValueError):
        hours = 0.0
    with _schedule_lock, get_conn() as conn:
        existing = [dict(r) for r in conn.execute(
            "SELECT * FROM task_day_allocations WHERE task_id=? ORDER BY date", (tid,)).fetchall()]
        emp = get_employees().get(role) if role not in ('', 'inbox') else None
        if not emp or _net_cap_week(emp) <= 0:
            if existing:
                conn.execute("DELETE FROM task_day_allocations WHERE task_id=?", (tid,))
                conn.commit()
            return
        if existing and existing[0]['role'] != role:
            # Mitarbeiterwechsel: alle Tage frei, neu bei der neuen Person
            conn.execute("DELETE FROM task_day_allocations WHERE task_id=?", (tid,))
            existing = []
        if task.get('status') == 'Erledigt' or task.get('archived'):
            _drop_all_days(conn, [tid])   # nie eingeplant (d5c222d)
            conn.commit()
            return
        if not _schedule_open(task):      # Zurückgestellt: ruht, Tage ab heute frei
            _release_future_days(conn, [tid])
            conn.commit()
            return
        # Nur Tage ab heute zählen: vergangene sind Verlauf. Was dort geplant, aber nicht
        # gebucht wurde, steckt noch im Restaufwand und wird hier neu eingeplant.
        if fixed:
            added = _place_fixed_days(conn, tid, role, series.planned_days(conn, tid))
            conn.commit()
            moved = _make_room(conn, role, emp, added)
            conn.commit()
        else:
            moved = None
        heute = date.today()
        ahead = [r for r in existing if r['date'] >= heute.isoformat()]
        delta = 0 if fixed else hours - sum(r['hours'] for r in ahead)
        if delta > _EPS:
            # Eigene Tage bleiben zusammenhängend: aufgestockt wird ab dem letzten eigenen
            # Tag ab heute, sonst ab heute.
            start = heute
            if ahead:
                start = max(heute, date.fromisoformat(ahead[-1]['date']))
            after, hold = _dep_start(conn, tid)
            if hold:
                conn.commit()
                return
            if after:
                start = max(start, after[0])
            _append_schedule_days(conn, tid, role, emp, delta, start, after)
        elif delta < -_EPS:
            _trim_schedule_days(conn, tid, -delta)
        conn.commit()
    if moved:
        schedule_tasks(moved)


def _place_fixed_days(conn, task_id, role, days):
    """Termine einer Serie liegen fest auf ihrem Tag, auch wenn er schon voll ist.
    Rückgabe: Tage, an denen Stunden dazugekommen sind."""
    heute = date.today().isoformat()
    have = {r['date']: r['h'] for r in conn.execute(
        "SELECT date, SUM(hours) AS h FROM task_day_allocations WHERE task_id=? AND date>=? GROUP BY date",
        (task_id, heute)).fetchall()}
    if have == days:
        return []
    conn.execute("DELETE FROM task_day_allocations WHERE task_id=? AND date>=?", (task_id, heute))
    now = datetime.now().isoformat()
    conn.executemany("INSERT INTO task_day_allocations (id, task_id, role, date, hours, created_at) "
                     "VALUES (?,?,?,?,?,?)",
                     [(str(uuid.uuid4()), task_id, role, d, h, now) for d, h in days.items()])
    return [d for d, h in days.items() if h > have.get(d, 0) + _EPS]


def _make_room(conn, role, emp, days):
    """Ein neuer fester Termin macht den Tag zu voll: andere Aufgaben weichen, die am wenigsten
    dringende zuerst. Rückgabe: Aufgaben, deren frei gewordene Stunden neu zu verplanen sind."""
    moved = []
    if not days:
        return moved
    frei = holiday_dates(emp, get_holidays(from_=min(days), to=max(days)))
    absenzen = get_absences(role=role, from_=min(days), to=max(days))
    for iso in days:
        ausfall = 1.0 if iso in frei else absence_factor(date.fromisoformat(iso), absenzen)
        cap = max(0.0, _daily_rate(emp) * (1 - ausfall) - calendar_loss_on(emp, iso))
        rows = [dict(r) for r in conn.execute(
            "SELECT a.id, a.task_id, a.hours, t.priority, t.due_date, COALESCE(t.recurring,0) AS fixed "
            "FROM task_day_allocations a JOIN tasks t ON t.id=a.task_id WHERE a.role=? AND a.date=?",
            (role, iso)).fetchall()]
        over = sum(r['hours'] for r in rows) - cap
        weich = [r for r in rows if not r['fixed']]
        weich.sort(key=lambda r: (_PRIO_ORDER.get(r['priority'], 2), r['due_date'] or '9999-12-31'), reverse=True)
        for r in weich:
            if over <= _EPS:
                break
            take = min(over, r['hours'])
            if take >= r['hours'] - _EPS:
                conn.execute("DELETE FROM task_day_allocations WHERE id=?", (r['id'],))
            else:
                conn.execute("UPDATE task_day_allocations SET hours=? WHERE id=?", (r['hours'] - take, r['id']))
            over -= take
            if r['task_id'] not in moved:
                moved.append(r['task_id'])
    return moved


def _dep_start(conn, task_id):
    if not conn.execute('SELECT 1 FROM task_dependencies WHERE successor_id=? LIMIT 1', (task_id,)).fetchone():
        return None, False
    return _DepCtx(conn).plan_start(task_id)


def _day_rows(task_id):
    return [(r['date'], r['role'], round(r['hours'], 4)) for r in get_task_schedule(task_id)]


def schedule_task_days(task, cascade=True):
    """Plant eine Aufgabe tagesgenau ein (_schedule_one) und zieht ihre Nachfolger nach, wenn
    sich dabei etwas geändert hat. cascade=False: nur diese Aufgabe (reschedule_role sammelt).
    Rückgabe: hat sich die Planung geändert?"""
    tid = task.get('id') or ''
    with _schedule_lock:
        linked = bool(tid) and has_dependencies(tid)
        before = _day_rows(tid) if linked else None
        _schedule_one(task)
        if not linked:
            return False
        # Erledigt/archiviert: ein bisher wartender Nachfolger wird jetzt planbar
        changed = before != _day_rows(tid) or task.get('status') == 'Erledigt' or bool(task.get('archived'))
        if changed and cascade:
            replan_successors(tid)
        return changed


def _plan_too_early(task_id):
    """Liegen ab heute verplante Tage vor dem Ende der Vorgänger?"""
    with get_conn() as conn:
        after, _hold = _dep_start(conn, task_id)
        if not after:
            return False
        first = conn.execute('SELECT date, role, SUM(hours) AS h FROM task_day_allocations '
                             'WHERE task_id=? AND date>=? GROUP BY date ORDER BY date LIMIT 1',
                             (task_id, date.today().isoformat())).fetchone()
    if not first:
        return False
    d = _iso_date(first['date'])
    if d != after[0]:
        return d < after[0]
    emp = get_employees().get(first['role'])
    return first['h'] > _daily_rate(emp) * (1 - after[1]) + 0.01


def _replan_one(task_id):
    """Zu früh verplante Tage ab heute freigeben und neu verteilen; wartete die Aufgabe auf
    ihren Vorgänger, wird sie erstmals eingeplant."""
    with _schedule_lock:
        task = get_task(task_id)
        if not task or not _schedule_open(task):
            return False
        if _plan_too_early(task_id):
            with get_conn() as conn:
                _release_future_days(conn, [task_id])
                conn.commit()
            _schedule_one(task)
            replan_successors(task_id)
            return True
        if not get_task_schedule(task_id):
            return schedule_task_days(task)
        return False


def replan_successors(task_id):
    """Direkte Nachfolger prüfen und nachziehen; jede Änderung setzt sich über _replan_one fort."""
    with get_conn() as conn:
        ids = [r['successor_id'] for r in conn.execute(
            'SELECT successor_id FROM task_dependencies WHERE predecessor_id=?', (task_id,)).fetchall()]
    return sum(1 for sid in ids if _replan_one(sid))


def resequence(task_id, old_due=None, username='', log_own=True):
    """Eine Aufgabe wurde neu geplant: Tage und Fristen der Kette in die richtige Reihenfolge
    bringen. Fehler dürfen das Speichern nie kippen. Rückgabe wie settle_dependencies."""
    try:
        if not has_dependencies(task_id):
            return []
        _replan_one(task_id)
        moved = settle_dependencies(task_id, old_due, username, log_own)
        # Ohne eigene Tage (Eingang, kein Aufwand) bestimmt die Frist den Start der Nachfolger
        for tid in [task_id, *(m['id'] for m in moved if not m.get('self'))]:
            replan_successors(tid)
        return moved
    except Exception as e:   # pragma: no cover — Zusatz, darf das Speichern nie kippen
        print(f'resequence {task_id}: {type(e).__name__}: {e}')
        return []


def chain_conflicts(task_id):
    """Wie viele Aufgaben der Kette (diese und ihre Nachfolger) liegen zu früh?
    {'dates': Fristen, 'days': Tagesplanungen} — Bestand von vor der Verkettung."""
    if not has_dependencies(task_id):
        return {'dates': 0, 'days': 0}
    with get_conn() as conn:
        ids = [task_id, *_DepCtx(conn).chain(task_id)]
    open_ids = [i for i in ids if _schedule_open(get_task(i) or {})]
    return {'dates': len(dependency_plan(task_id)['moves']),
            'days': sum(1 for i in open_ids if _plan_too_early(i))}


def replan_chain(task_id):
    """Tage der ganzen Kette in die richtige Reihenfolge bringen (nach „Neu planen“)."""
    with get_conn() as conn:
        ids = [task_id, *_DepCtx(conn).chain(task_id)]
    return sum(1 for i in ids if _replan_one(i))


def schedule_tasks(task_ids):
    """schedule_task_days für mehrere Aufgaben (frisch gelesen) — für Massen-Schreibwege."""
    for tid in task_ids:
        t = get_task(tid)
        if t:
            schedule_task_days(t)


_PRIO_ORDER = {'Kritisch': 0, 'Hoch': 1, 'Mittel': 2, 'Niedrig': 3}


def backfill_task_schedule():
    """Einmalig (Marker `task_schedule_backfilled`): alle offenen, zugewiesenen Aufgaben
    ohne Tagesplanung einplanen — dringendste zuerst (Priorität, dann Frist, dann Alter).
    Ohne das plante 2.154 neue Aufgaben ab heute ein, als wäre der Mitarbeiter frei,
    obwohl sein gesamter Bestand ungeplant daneben lag. Zugleich werden die ab heute
    belegten Tage bereits erledigter/archivierter Aufgaben freigegeben (2.154 gab nichts frei)."""
    with get_conn() as conn:
        if conn.execute("SELECT 1 FROM settings WHERE key='task_schedule_backfilled'").fetchone():
            return 0
        erledigt = [r['id'] for r in conn.execute(
            "SELECT DISTINCT a.task_id AS id FROM task_day_allocations a "
            "JOIN tasks t ON t.id = a.task_id "
            "WHERE t.archived = 1 OR t.status = 'Erledigt'").fetchall()]
        _drop_all_days(conn, erledigt)
        ruhend = [r['id'] for r in conn.execute(
            "SELECT DISTINCT a.task_id AS id FROM task_day_allocations a "
            "JOIN tasks t ON t.id = a.task_id WHERE t.status = 'Zurückgestellt'").fetchall()]
        _release_future_days(conn, ruhend)
        rows = [dict(r) for r in conn.execute(
            "SELECT * FROM tasks WHERE archived = 0 AND status NOT IN ('Erledigt','Zurückgestellt') "
            "AND role NOT IN ('', 'inbox') AND estimated_hours > 0 "
            "AND id NOT IN (SELECT task_id FROM task_day_allocations)").fetchall()]
        conn.commit()
    rows.sort(key=lambda t: (_PRIO_ORDER.get(t.get('priority'), 2),
                             t.get('due_date') or '9999-12-31', t.get('created_at') or ''))
    for t in rows:
        schedule_task_days(t)
    with get_conn() as conn:
        conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('task_schedule_backfilled','1')")
        conn.commit()
    return len(rows)


def roll_schedule(force=False):
    """Einmal am Tag (Marker `schedule_rolled_day`): offene, zugewiesene Aufgaben nachplanen
    (Issue #26). Was an vergangenen Tagen geplant, aber nicht gebucht wurde, steckt noch im
    Restaufwand und landet so auf freien Tagen ab heute — dringendste zuerst. Append-only wie
    jede Planung: bereits geplante Tage ab heute bleiben stehen.
    Rückgabe: Anzahl geprüfter Aufgaben (0 = heute schon gelaufen)."""
    heute = date.today().isoformat()
    with get_conn() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key='schedule_rolled_day'").fetchone()
        if row and row['value'] == heute and not force:
            return 0
        rows = [dict(r) for r in conn.execute(
            "SELECT * FROM tasks WHERE archived = 0 AND status NOT IN ('Erledigt','Zurückgestellt') "
            "AND role NOT IN ('', 'inbox')").fetchall()]
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('schedule_rolled_day', ?)",
                      (heute,))
        conn.commit()
    import series
    series.daily()   # Serien zuerst: ihre Termine stehen fest, alles andere plant darum herum
    rows = [t for t in rows if not t.get('recurring')]
    rows.sort(key=lambda t: (_PRIO_ORDER.get(t.get('priority'), 2),
                             t.get('due_date') or '9999-12-31', t.get('created_at') or ''))
    for t in rows:
        try:
            schedule_task_days(t)
        except Exception as e:   # pragma: no cover — eine kaputte Aufgabe stoppt nicht alle
            print(f'roll_schedule {t.get("id")}: {type(e).__name__}: {e}')
    return len(rows)


def prio_window_end(emp, days):
    """Letzter Tag des Ziel-Startfensters: der `days`-te Arbeitstag ab heute (heute
    zählt mit, wenn Arbeitstag). Nicht-Arbeitstage und Feiertage zählen nicht."""
    tage_wochentag = work_days(emp)
    heute = date.today()
    frei = holiday_dates(emp, get_holidays(from_=heute.isoformat(),
                                           to=(heute + timedelta(days=90)).isoformat()))
    tag, gezaehlt = heute, 0
    for _ in range(366):
        if tag.isoweekday() in tage_wochentag and tag.isoformat() not in frei:
            gezaehlt += 1
            if gezaehlt >= days:
                return tag
        tag += timedelta(days=1)
    return tag


def _first_planned_day(task_id):
    with get_conn() as conn:
        row = conn.execute("SELECT MIN(date) AS d FROM task_day_allocations "
                           "WHERE task_id=? AND date>=?",
                           (task_id, date.today().isoformat())).fetchone()
    return row['d'] if row and row['d'] else ''


def ensure_prio_window(task_id):
    """Ziel-Startfenster für Kritisch/Hoch (Setting `prio_schedule_days`, 1–30 Werktage):
    beginnt die Aufgabe laut Tagesplanung später als am letzten Tag des Fensters, wird
    die Spalte ihres Mitarbeiters nach Priorität neu geplant (reschedule_role). Liegt
    sie schon im Fenster, bleibt die Planung der Kolleginnen-Aufgaben unangetastet —
    bis 2.157 lief bei JEDER Kritisch/Hoch-Zuweisung eine komplette Neuplanung, und
    das Setting wurde nirgends gelesen. Reicht auch die Neuplanung nicht (zu viele
    dringende Aufgaben für das Fenster), steht ein Hinweis in der Aktivität.
    Rückgabe: 'ok' | 'rescheduled' | 'late' | '' (nicht anwendbar)."""
    task = get_task(task_id)
    if (not task or task.get('priority') not in ('Kritisch', 'Hoch')
            or task.get('role') in ('', 'inbox') or not _schedule_open(task)
            or (task.get('parent_task_id') or '')):
        return ''
    emp = get_employees().get(task['role'])
    if not emp or _net_cap_week(emp) <= 0:
        return ''
    try:
        days = min(30, max(1, int(get_settings().get('prio_schedule_days') or 2)))
    except (TypeError, ValueError):
        days = 2
    ende = prio_window_end(emp, days).isoformat()
    erster = _first_planned_day(task_id)
    if not erster:
        return ''            # ohne Aufwand keine Tage — nichts zu prüfen
    if erster <= ende:
        return 'ok'
    reschedule_role(task['role'])
    erster = _first_planned_day(task_id)
    if erster and erster <= ende:
        return 'rescheduled'
    log_activity(task_id, 'Planung',
                 (f'Beginnt erst am {erster}, weil vorher Vorgänger fertig werden müssen'
                  if _waits_for_predecessor(task_id, ende) else
                  f'Beginnt laut Planung erst am {erster or "—"} — das Zielfenster von '
                 f'{days} Werktag(en) für {task["priority"]}-Aufgaben reicht nicht '
                 f'(zu viele dringende Aufgaben bei {emp.get("name") or task["role"]})'))
    return 'late'


def _waits_for_predecessor(task_id, until):
    with get_conn() as conn:
        after, hold = _dep_start(conn, task_id)
    return hold or bool(after and after[0].isoformat() > until)


def _chain_order(tasks_list, key):
    """Nach Dringlichkeit, aber jeder Vorgänger vor seinen Nachfolgern. Ein Vorgänger erbt die
    Dringlichkeit seines dringendsten offenen Nachfolgers — auch über andere Spalten hinweg."""
    with get_conn() as conn:
        ctx = _DepCtx(conn)
    if not ctx.pred_of:
        return sorted(tasks_list, key=key)
    mine = {t['id']: t for t in tasks_list}
    rank = {t['id']: min([key(t), *(key(ctx.rows[s]) for s in ctx.chain(t['id'])
                                    if s in ctx.rows and _schedule_open(ctx.rows[s]))])
            for t in tasks_list}
    out, seen = [], set()

    def place(tid):
        if tid in seen:
            return
        seen.add(tid)
        for p in sorted(ctx.pred_of.get(tid, ()), key=lambda p: rank.get(p, ())):
            place(p)
        if tid in mine:
            out.append(mine[tid])
    for tid in sorted(mine, key=lambda i: rank[i]):
        place(tid)
    return out


def reschedule_role(role):
    """Löscht alle task_day_allocations für offene Aufgaben dieser Rolle und plant
    sie neu — sortiert nach Priorität (Kritisch zuerst), dann Frist aufsteigend
    (ohne Frist zuletzt), dann id. Unteraufgaben und erledigte/zurückgestellte/
    archivierte Aufgaben bleiben unberührt. Gibt die Anzahl neu verplanter Aufgaben
    zurück.

    Läuft komplett unter `_schedule_lock` (RLock — schedule_task_days darf ihn erneut
    nehmen): wird sie im Hintergrund-Thread angestoßen (Kritisch/Hoch zugewiesen),
    während eine andere Zuweisung plant, würden sonst Löschen und Neuplanen mit deren
    Zeilen verzahnt und Tage doppelt belegt."""
    if not role or role == 'inbox':
        return 0
    with _schedule_lock:
        with get_conn() as conn:
            rows = conn.execute(
                "SELECT * FROM tasks WHERE role=? AND status NOT IN ('Erledigt', 'Zurückgestellt')"
                " AND archived=0 AND (parent_task_id IS NULL OR parent_task_id='')",
                (role,)
            ).fetchall()
            tasks_list = [dict(r) for r in rows]
            if not tasks_list:
                return 0
            conn.execute(
                "DELETE FROM task_day_allocations WHERE task_id IN "
                "(SELECT id FROM tasks WHERE role=? AND status NOT IN ('Erledigt', 'Zurückgestellt')"
                " AND COALESCE(recurring,0)=0"   # Termine einer Serie bleiben liegen
                " AND archived=0 AND (parent_task_id IS NULL OR parent_task_id=''))",
                (role,)
            )
            conn.commit()
        tasks_list = _chain_order(tasks_list, lambda t: (
            _PRIO_ORDER.get(t.get('priority') or 'Mittel', 2),
            t.get('due_date') or '9999-99-99',
            t.get('id') or ''
        ))
        # Erst die ganze Spalte, dann die Ketten: sonst drängte sich ein Nachfolger vor
        # dringendere Aufgaben, die noch nicht wieder eingeplant sind.
        for t in sorted(tasks_list, key=lambda t: not t.get('recurring')):   # feste Termine zuerst
            schedule_task_days(t, cascade=False)
        for t in tasks_list:
            replan_successors(t['id'])
        return len(tasks_list)


def schedule_task_by_id(task_id):
    """Lädt den aktuellen Stand und plant ein. Fehler der Planung dürfen nie das
    eigentliche Speichern kippen."""
    try:
        task = get_task(task_id)
        if task:
            schedule_task_days(task)
    except Exception as e:   # pragma: no cover — Planung ist Zusatz, nicht Pflicht
        print(f'schedule_task_by_id {task_id}: {type(e).__name__}: {e}')


def get_schedule_gaps(role='', task_ids=None):
    """Aufgaben, deren Restaufwand NICHT vollständig verplant ist — abgeleitet aus
    Restaufwand minus Σ task_day_allocations ab heute (kein eigenes Feld, Issue #26). Nur offene, nicht
    archivierte Aufgaben einer Rolle MIT gepflegter Kapazität.
    Rückgabe `{task_id: {'role', 'estimated_hours', 'scheduled', 'unscheduled', 'reason'}}`."""
    sql = ("SELECT t.id, t.role, t.estimated_hours, t.remaining_hours, t.status, "
           f"{_BOOKED_SQL}, "
           "COALESCE((SELECT SUM(a.hours) FROM task_day_allocations a WHERE a.task_id=t.id "
           "          AND a.date >= ?),0) AS sch "
           "FROM tasks t WHERE t.archived=0 AND t.status NOT IN ('Erledigt','Zurückgestellt') "
           "AND t.role NOT IN ('', 'inbox') AND COALESCE(t.estimated_hours,0) > 0")
    args = [date.today().isoformat()]
    if role:
        sql += " AND t.role=?"; args.append(role)
    if task_ids:
        ids = list(task_ids)
        sql += f" AND t.id IN ({','.join('?' * len(ids))})"; args += ids
    emps = get_employees()
    out, ctx = {}, None
    with get_conn() as conn:
        for r in conn.execute(sql, args).fetchall():
            emp = emps.get(r['role'])
            if not emp or _net_cap_week(emp) <= 0:
                continue
            rest = task_figures(dict(r))['remaining'] - float(r['sch'])   # Restaufwand ab heute (#26)
            if rest > 0.01:
                if ctx is None:
                    ctx = _DepCtx(conn)
                out[r['id']] = {'role': r['role'], 'estimated_hours': float(r['estimated_hours']),
                                'scheduled': float(r['sch']), 'unscheduled': round(rest, 2),
                                # predecessor = wartet auf die Planung des Vorgängers
                                'reason': 'predecessor' if ctx.plan_start(r['id'])[1] else 'horizon'}
    return out


def get_user(user_id):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        return _row(row)


def get_user_by_username(username):
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE username=? COLLATE NOCASE", (username.strip(),)
        ).fetchone()
        return _row(row)


def set_calendar_feed_token_hash(user_id, token_hash):
    """`''` deaktiviert das Abo (DELETE-Route), ein neuer Hash ersetzt einen
    etwaigen alten — es gibt immer nur ein aktives Token je Benutzer."""
    with get_conn() as conn:
        conn.execute("UPDATE users SET calendar_feed_token_hash=? WHERE id=?", (token_hash, user_id))
        conn.commit()


def find_user_by_calendar_token_hash(token_hash):
    """Für die unauthentifizierte ICS-Feed-Route — kein Login, nur dieser Hash
    entscheidet. Leerer Hash matcht nie (Spalten-Default ist '')."""
    if not token_hash:
        return None
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE calendar_feed_token_hash=?", (token_hash,)
        ).fetchone()
        return _row(row)


def create_user(username, password_hash, is_admin=False):
    uid = str(uuid.uuid4())
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO users (id, username, password_hash, is_admin, created_at) VALUES (?,?,?,?,?)",
            (uid, username.strip(), password_hash, int(is_admin), datetime.now().isoformat()),
        )
        conn.commit()
    return {'id': uid, 'username': username.strip(), 'is_admin': int(is_admin)}


def update_user(user_id, data):
    allowed = ['username', 'password_hash', 'is_admin', 'must_change_password', 'employee_role',
               'visible_teams', 'visible_locations', 'app_see_foreign', 'web_see_foreign', 'language',
               'may_edit_master_data', 'may_plan', 'read_only', 'may_delete_tasks', 'may_birdview',
               'vis_scope', 'scope_teams', 'customer_scope', 'customer_locations', 'assign_override', 'email',
               *ASSIGN_RIGHTS]
    fields, values = [], []
    for key in allowed:
        if key in data:
            fields.append(f'{key} = ?')
            values.append(data[key])
    if 'password_hash' in data:   # neues Passwort = alle Zugänge neu, auch die Kalender-Abo-Adresse
        fields.append("calendar_feed_token_hash = ''")
    if fields:
        values.append(user_id)
        with get_conn() as conn:
            conn.execute(f"UPDATE users SET {', '.join(fields)} WHERE id=?", values)
            conn.commit()
    return get_user(user_id)


def bump_session_version(user_id):
    """Macht alle bestehenden Sitzungen dieses Benutzers sofort ungültig (die
    nächste Anfrage mit altem session['sv'] wird von auth.validate_session()
    abgewiesen) — aufgerufen bei Passwortwechsel/-reset und Admin-Entzug. Bewusst
    nicht über update_user() exponiert: kein API-Feld, das ein Client setzen darf."""
    with get_conn() as conn:
        conn.execute("UPDATE users SET session_version = session_version + 1 WHERE id=?", (user_id,))
        conn.commit()
    return get_user(user_id)


def revoke_session(sid_hash, days=31):
    """Abgemeldete Sitzung sperren: das Cookie ist signiert und gälte sonst bis zum Ablauf weiter."""
    now = datetime.now()
    with get_conn() as conn:
        conn.execute('DELETE FROM revoked_sessions WHERE expires_at<=?', (now.isoformat(),))
        conn.execute('INSERT OR IGNORE INTO revoked_sessions (sid_hash, expires_at) VALUES (?,?)',
                     (sid_hash, (now + timedelta(days=days)).isoformat()))
        conn.commit()


def session_revoked(sid_hash):
    with get_conn() as conn:
        return conn.execute('SELECT 1 FROM revoked_sessions WHERE sid_hash=?', (sid_hash,)).fetchone() is not None


def bump_all_session_versions():
    """Alle Sitzungen aller Benutzer ungültig machen (nach einer Rücksicherung: die
    zurückgespielte DB kann `session_version`-Werte tragen, die zufällig zu alten Cookies
    passen)."""
    with get_conn() as conn:
        conn.execute("UPDATE users SET session_version = session_version + 1")
        conn.commit()


def delete_user(user_id):
    with get_conn() as conn:
        conn.execute("DELETE FROM users WHERE id=?", (user_id,))
        conn.execute("DELETE FROM user_avatars WHERE user_id=?", (user_id,))
        for table in ('user_settings', 'bell_notices', 'ai_intakes', 'dispatch_runs', 'login_history'):
            conn.execute(f'DELETE FROM {table} WHERE user_id=?', (user_id,))
        conn.execute("UPDATE help_questions SET user_id='' WHERE user_id=?", (user_id,))
        conn.execute("DELETE FROM briefings WHERE user_id=?", (user_id,))
        conn.execute("DELETE FROM auth_tokens WHERE user_id=?", (user_id,))
        conn.execute("DELETE FROM calendar_events WHERE connection_id IN "
                     "(SELECT id FROM calendar_connections WHERE user_id=?)", (user_id,))
        conn.execute("DELETE FROM calendar_connections WHERE user_id=?", (user_id,))
        conn.commit()
    rebuild_calendar_loss()


# ── Konto-Tokens und Zwei-Faktor ─────────────────────────────────────────────

def add_auth_token(user_id, kind, token_hash, name='', sv=0, expires_at=''):
    with get_conn() as conn:
        conn.execute("DELETE FROM auth_tokens WHERE expires_at<>'' AND expires_at<=?",
                     (datetime.now().isoformat(),))   # Abgelaufenes nebenbei aufräumen
        conn.execute(
            "INSERT INTO auth_tokens (user_id, kind, token_hash, name, sv, created_at, expires_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (user_id, kind, token_hash, name, sv, datetime.now().isoformat(), expires_at))
        token_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.commit()
        return token_id


def auth_token_valid(token_id, user_id):
    with get_conn() as conn:
        return conn.execute(
            "SELECT 1 FROM auth_tokens WHERE id=? AND user_id=? AND (expires_at='' OR expires_at>?)",
            (token_id, user_id, datetime.now().isoformat())).fetchone() is not None


def get_users_by_email(email):
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM users WHERE email<>'' AND email=? COLLATE NOCASE",
                            (email,)).fetchall()
        return [dict(r) for r in rows]


def find_auth_token(kind, token_hash):
    """Gültiger (nicht abgelaufener) Datensatz oder None."""
    with get_conn() as conn:
        return _row(conn.execute(
            "SELECT * FROM auth_tokens WHERE kind=? AND token_hash=? "
            "AND (expires_at='' OR expires_at > ?)",
            (kind, token_hash, datetime.now().isoformat())).fetchone())


def get_auth_tokens(user_id, kind):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, name, sv, created_at, last_used_at FROM auth_tokens "
            "WHERE user_id=? AND kind=? AND (expires_at='' OR expires_at>?) ORDER BY id",
            (user_id, kind, datetime.now().isoformat())).fetchall()
        return [dict(r) for r in rows]


def touch_auth_token(token_id):
    with get_conn() as conn:
        conn.execute("UPDATE auth_tokens SET last_used_at=? WHERE id=?",
                     (datetime.now().isoformat(), token_id))
        conn.commit()


def delete_auth_token(token_id, user_id, kind):
    """True, wenn genau dieser Datensatz gelöscht wurde (Einmal-Verbrauch)."""
    with get_conn() as conn:
        n = conn.execute("DELETE FROM auth_tokens WHERE id=? AND user_id=? AND kind=?",
                         (token_id, user_id, kind)).rowcount
        conn.commit()
        return n == 1


def delete_auth_tokens(user_id, *kinds):
    with get_conn() as conn:
        for kind in kinds:
            conn.execute("DELETE FROM auth_tokens WHERE user_id=? AND kind=?", (user_id, kind))
        conn.commit()


def set_totp_pending(user_id, secret_enc):
    with get_conn() as conn:
        conn.execute("UPDATE users SET totp_pending=? WHERE id=?", (secret_enc, user_id))
        conn.commit()


def enable_totp(user_id, secret_enc, step):
    with get_conn() as conn:
        conn.execute("UPDATE users SET totp_secret=?, totp_pending='', totp_enabled=1, "
                     "totp_last_step=? WHERE id=?", (secret_enc, step, user_id))
        conn.commit()


def use_totp_step(user_id, step):
    """Jeder Code gilt nur einmal: True nur, wenn der Zeitschritt neu ist (atomar)."""
    with get_conn() as conn:
        n = conn.execute("UPDATE users SET totp_last_step=? WHERE id=? AND totp_last_step<?",
                         (step, user_id, step)).rowcount
        conn.commit()
        return n == 1


def reset_totp(user_id):
    with get_conn() as conn:
        conn.execute("UPDATE users SET totp_secret='', totp_pending='', totp_enabled=0, "
                     "totp_last_step=0 WHERE id=?", (user_id,))
        conn.commit()
    delete_auth_tokens(user_id, 'trusted', 'apppw', 'recovery')


# ── Profilfotos ──────────────────────────────────────────────────────────────
# Das eigene Foto sieht der Benutzer immer; für Kollegen erst mit is_public=1
# (Schalter in den Benutzereinstellungen). Auslieferung über /api/avatars/<uid>.

def avatar_url(user_id, version):
    return f'/api/avatars/{user_id}?v={version}'


def get_avatar(user_id):
    """Ganze Zeile inkl. Bilddaten (nur für die Auslieferung) oder None."""
    with get_conn() as conn:
        r = conn.execute("SELECT * FROM user_avatars WHERE user_id=?", (user_id,)).fetchone()
        return dict(r) if r else None


def avatar_meta(user_id):
    """{version, is_public} ohne Bilddaten, oder None."""
    with get_conn() as conn:
        r = conn.execute("SELECT version, is_public FROM user_avatars WHERE user_id=?",
                         (user_id,)).fetchone()
        return dict(r) if r else None


def set_avatar(user_id, mime, data):
    """Foto setzen/ersetzen; die Freigabe (is_public) bleibt erhalten."""
    version = uuid.uuid4().hex[:12]
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO user_avatars (user_id, mime, data, version, is_public, updated_at) "
            "VALUES (?,?,?,?,0,?) ON CONFLICT(user_id) DO UPDATE SET "
            "mime=excluded.mime, data=excluded.data, version=excluded.version, "
            "updated_at=excluded.updated_at",
            (user_id, mime, sqlite3.Binary(data), version, datetime.now().isoformat()))
        conn.commit()
    return version


def set_avatar_public(user_id, flag):
    with get_conn() as conn:
        cur = conn.execute("UPDATE user_avatars SET is_public=? WHERE user_id=?",
                           (1 if flag else 0, user_id))
        conn.commit()
        return cur.rowcount > 0


def delete_avatar(user_id):
    with get_conn() as conn:
        conn.execute("DELETE FROM user_avatars WHERE user_id=?", (user_id,))
        conn.commit()


def avatar_user_ids():
    with get_conn() as conn:
        return {r['user_id'] for r in conn.execute("SELECT user_id FROM user_avatars").fetchall()}


def public_avatars_by_role():
    """{Mitarbeiter-Rolle: Bild-URL} der freigegebenen Fotos. Hängen mehrere
    Benutzer an einer Spalte, gewinnt der erste nach Benutzername."""
    out = {}
    with get_conn() as conn:
        for r in conn.execute(
                "SELECT u.id, u.employee_role, a.version FROM user_avatars a "
                "JOIN users u ON u.id = a.user_id "
                "WHERE a.is_public=1 AND COALESCE(u.employee_role,'') != '' "
                "ORDER BY u.username COLLATE NOCASE").fetchall():
            out.setdefault(r['employee_role'], avatar_url(r['id'], r['version']))
    return out


def public_avatars_by_user():
    """{user_id: Bild-URL} aller freigegebenen Fotos."""
    with get_conn() as conn:
        return {r['user_id']: avatar_url(r['user_id'], r['version']) for r in conn.execute(
            "SELECT user_id, version FROM user_avatars WHERE is_public=1").fetchall()}


def count_admins():
    with get_conn() as conn:
        return conn.execute("SELECT COUNT(*) FROM users WHERE is_admin=1").fetchone()[0]


# ── Read-only DB-Viewer (Admin) ──────────────────────────────────────────────
# Nur-Lese-Einblick in die Rohdaten für Admins (Tab „Datenbank"). Bewusst kein
# freies SQL. Tabellennamen lassen sich in SQLite nicht parametrisieren → jeder
# Zugriff läuft strikt gegen diese Whitelist (kein Zugriff auf sqlite_master o.ä.).
_DB_BROWSE_TABLES = [
    'tasks', 'employees', 'customers', 'task_types', 'participants', 'comments',
    'time_entries', 'projects', 'milestones', 'users', 'settings', 'activity',
    'user_settings', 'teams', 'locations', 'api_keys', 'login_history',
    'client_tokens', 'email_sources', 'domain_events', 'ai_intakes', 'dispatch_runs',
    'absences', 'customer_addresses', 'contacts', 'holidays', 'task_day_allocations',
    'task_series', 'task_occurrences', 'order_imports', 'project_files', 'task_sources',
]

# Spaltenwerte, die nie an den Client gehen (Geheimnisse) → maskiert.
_DB_REDACT = {
    'users':         {'password_hash', 'totp_secret', 'totp_pending'},
    'api_keys':      {'key_hash'},
    'client_tokens': {'token_hash'},
    # Dateiinhalte und Auszüge (Angebote mit Preisen) gehören nicht in die Tabellenansicht
    'project_files': {'content', 'parts_json'},
    'task_sources':  {'quote'},
    'order_imports': {'rows_json', 'offer_json'},
}
# settings ist key/value → einzelne Zeilen mit sensiblem key werden maskiert.
_DB_SECRET_SETTINGS = {'ai_api_key', 'hubspot_token', 'offsite_secret', 'offsite_privkey', 'offsite_passphrase',
                       'mail_client_secret', 'mail_gmail_password', 'mail_smtp_password'}
_DB_MASK = '••••••'


def db_browse_tables():
    """Erlaubte Tabellen (Whitelist)."""
    return list(_DB_BROWSE_TABLES)


def list_table_counts():
    """[{name, count}] je Whitelist-Tabelle."""
    out = []
    with get_conn() as conn:
        for name in _DB_BROWSE_TABLES:
            n = conn.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
            out.append({'name': name, 'count': n})
    return out


def _browse_masked_columns(table):
    """Spalten, deren Werte maskiert ausgeliefert werden — nach ihnen darf weder gefiltert noch
    sortiert werden (Treffer/Reihenfolge wären ein Orakel für den geheimen Inhalt)."""
    return set(_DB_REDACT.get(table, set()))


def get_table_rows(table, limit=50, offset=0, q='', filters=None, sort='', desc=False):
    """{columns, masked, rows, total} einer Whitelist-Tabelle, paginiert, read-only.

    `filters` = {Spalte: Text}: je Spalte „enthält“ (ohne Groß-/Kleinschreibung, auch Umlaute),
    mehrere Filter gelten gleichzeitig (UND). `q` = Gesamtsuche über alle nicht maskierten
    Spalten. `sort` = Spaltenname (Whitelist = echte Spalten). Alle Werte laufen als Parameter,
    Spaltennamen nur nach Abgleich mit PRAGMA table_info. Geheimnisse werden vor der Rückgabe
    maskiert (Passwort-Hashes, API-/Token-Werte) und sind nicht filter-/sortierbar."""
    if table not in _DB_BROWSE_TABLES:
        raise ValueError('unknown table')
    limit = max(1, min(int(limit), 200))
    offset = max(0, int(offset))
    q = (q or '').strip()
    with get_conn() as conn:
        conn.create_function('pnd_has', 2, lambda v, needle: 1 if needle in (
            '' if v is None else str(v)).casefold() else 0, deterministic=True)
        cols = [r['name'] for r in conn.execute(f'PRAGMA table_info("{table}")').fetchall()]
        masked = _browse_masked_columns(table)
        # Einstellungen mit geheimem Schlüssel: der Wert bleibt auch für die Suche tabu
        secret_guard, guard_params = '', []
        if table == 'settings' and 'key' in cols:
            keys = sorted(_DB_SECRET_SETTINGS)
            secret_guard = f'"key" NOT IN ({",".join("?" * len(keys))})'
            guard_params = keys
        conds, params = [], []
        for col, text in (filters or {}).items():
            text = str(text or '').strip()
            if not text or col not in cols or col in masked:
                continue
            conds.append(f'pnd_has(CAST("{col}" AS TEXT), ?)')
            params.append(text.casefold())
            if table == 'settings' and col == 'value' and secret_guard:
                conds.append(secret_guard)
                params += guard_params
        if q:
            parts, p = [], []
            for c in (c for c in cols if c not in masked):
                part = f'pnd_has(CAST("{c}" AS TEXT), ?)'
                if table == 'settings' and c == 'value' and secret_guard:
                    part = f'({part} AND {secret_guard})'   # Wert geheimer Einstellungen bleibt tabu
                    p += [q.casefold()] + guard_params
                else:
                    p.append(q.casefold())
                parts.append(part)
            if parts:
                conds.append('(' + ' OR '.join(parts) + ')')
                params += p
        where = (' WHERE ' + ' AND '.join(conds)) if conds else ''
        total = conn.execute(f'SELECT COUNT(*) FROM "{table}"{where}', params).fetchone()[0]
        tie = 'rowid' if 'rowid' not in cols else cols[0]
        order = tie
        if sort and sort in cols and sort not in masked:
            order = f'"{sort}" {"DESC" if desc else "ASC"}, {tie}'
        # Geheimes gar nicht erst laden (Dateiinhalte können viele MB groß sein)
        select = ', '.join(f'CASE WHEN length("{c}") > 0 THEN 1 END AS "{c}"' if c in masked else f'"{c}"'
                           for c in cols)
        rows = conn.execute(
            f'SELECT {select} FROM "{table}"{where} ORDER BY {order} LIMIT ? OFFSET ?',
            params + [limit, offset],
        ).fetchall()
    redact = _DB_REDACT.get(table, set())
    out = []
    for r in rows:
        row = dict(r)
        for c in redact:
            if c in row and row[c] not in (None, ''):
                row[c] = _DB_MASK
        if table == 'settings' and row.get('key') in _DB_SECRET_SETTINGS \
                and row.get('value'):
            row['value'] = _DB_MASK
        out.append(row)
    return {'columns': cols, 'masked': sorted(masked), 'rows': out, 'total': total}


# ── Settings ──────────────────────────────────────────────────────────────────

def get_settings():
    with get_conn() as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
        return {r['key']: r['value'] for r in rows}


# Zugangsschlüssel, die verschlüsselt in `settings` liegen (Präfix 'enc1:'). offsite_* bleibt im
# Klartext: der backup-Container liest sie ohne SECRET_KEY (docs/dev/admin-ops.md).
ENCRYPTED_SETTINGS = {'ai_api_key', 'hubspot_token'}
_ENC_PREFIX = 'enc1:'
_app_secret = None


def set_app_secret(secret):
    global _app_secret
    _app_secret = secret


def secret_value(value):
    """Gespeicherter Schlüssel im Klartext. '' = leer oder mit anderem SECRET_KEY verschlüsselt."""
    value = value or ''
    if not value.startswith(_ENC_PREFIX):
        return value
    import twofa
    return twofa.decrypt(_app_secret, value[len(_ENC_PREFIX):]) if _app_secret else ''


def _seal(key, value):
    value = str(value)
    if key not in ENCRYPTED_SETTINGS or not value or not _app_secret or value.startswith(_ENC_PREFIX):
        return value
    import twofa
    return _ENC_PREFIX + twofa.encrypt(_app_secret, value)


def encrypt_stored_secrets():
    """Bestand aus der Zeit vor v2.222 einmalig verschlüsseln."""
    plain = {k: v for k, v in get_settings().items()
             if k in ENCRYPTED_SETTINGS and v and not v.startswith(_ENC_PREFIX)}
    if plain:
        set_settings(plain)


def set_settings(updates):
    with get_conn() as conn:
        for key, value in updates.items():
            value = _seal(key, value)
            conn.execute(
                "INSERT INTO settings (key, value) VALUES (?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, str(value)),
            )
        conn.commit()


# ── Teams ─────────────────────────────────────────────────────────────────────

def get_teams():
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM teams ORDER BY name COLLATE NOCASE").fetchall()
        return [dict(r) for r in rows]


def create_team(name):
    tid = str(uuid.uuid4())
    with get_conn() as conn:
        conn.execute("INSERT INTO teams (id, name) VALUES (?,?)", (tid, name.strip()))
        conn.commit()
    return {'id': tid, 'name': name.strip()}


def update_team(tid, name=None, logo=None, color=None, visible_teams=None, vis_scope=None,
                rights=None):
    """None = Feld unverändert; logo/color '' = entfernen; visible_teams = Teams der Stufe
    `teams`; vis_scope '' = alle; rights = {Zuweisungsrecht: bool} (nur bekannte Schlüssel)."""
    with get_conn() as conn:
        if visible_teams is not None:
            conn.execute("UPDATE teams SET visible_teams=? WHERE id=?", (visible_teams, tid))
        if vis_scope is not None:
            conn.execute("UPDATE teams SET vis_scope=? WHERE id=?", (vis_scope, tid))
        for col, val in (rights or {}).items():
            if col in ASSIGN_RIGHTS:
                conn.execute(f"UPDATE teams SET {col}=? WHERE id=?", (1 if val else 0, tid))
        if name is not None and name.strip():
            conn.execute("UPDATE teams SET name=? WHERE id=?", (name.strip(), tid))
        if logo is not None:
            conn.execute("UPDATE teams SET logo=? WHERE id=?", (logo, tid))
        if color is not None:
            conn.execute("UPDATE teams SET color=? WHERE id=?", (color, tid))
        conn.commit()
        row = conn.execute("SELECT * FROM teams WHERE id=?", (tid,)).fetchone()
        return dict(row) if row else {'id': tid}


def _drop_csv_id(conn, table, col, the_id):
    """Entfernt eine ID aus einer kommagetrennten ID-Spalte aller Zeilen."""
    for row in conn.execute(f"SELECT rowid, {col} FROM {table} WHERE {col} LIKE ?",
                            (f'%{the_id}%',)).fetchall():
        ids = [x for x in (row[1] or '').split(',') if x and x != the_id]
        conn.execute(f"UPDATE {table} SET {col}=? WHERE rowid=?", (','.join(ids), row[0]))


def delete_team(tid):
    with get_conn() as conn:
        conn.execute("UPDATE employees SET team_id='' WHERE team_id=?", (tid,))
        # Verweis aus den Team-Sichtlisten anderer Teams entfernen. Unbedenklich: eine
        # eingeschränkte Liste enthält immer das eigene Team, wird also nie leer
        # (= alle). users.visible_teams bleibt bewusst unangetastet (wie bisher) —
        # dort würde Leerwerden die Sicht erweitern.
        _drop_csv_id(conn, 'teams', 'visible_teams', tid)
        # users.scope_teams ebenso: leer heißt bei Stufe `teams` „nur das eigene Team" —
        # die Sicht wird enger, nie weiter.
        _drop_csv_id(conn, 'users', 'scope_teams', tid)
        conn.execute("DELETE FROM teams WHERE id=?", (tid,))
        conn.commit()


# ── Standorte ─────────────────────────────────────────────────────────────────

def get_locations():
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM locations ORDER BY name COLLATE NOCASE").fetchall()
        return [dict(r) for r in rows]


def create_location(name):
    lid = str(uuid.uuid4())
    with get_conn() as conn:
        conn.execute("INSERT INTO locations (id, name) VALUES (?,?)", (lid, name.strip()))
        conn.commit()
    return {'id': lid, 'name': name.strip()}


def update_location(lid, name=None, color=None, logo=None):
    """None = Feld unverändert; logo/color '' = entfernen."""
    with get_conn() as conn:
        if name is not None and name.strip():
            conn.execute("UPDATE locations SET name=? WHERE id=?", (name.strip(), lid))
        if color is not None:
            conn.execute("UPDATE locations SET color=? WHERE id=?", (color, lid))
        if logo is not None:
            conn.execute("UPDATE locations SET logo=? WHERE id=?", (logo, lid))
        conn.commit()
        row = conn.execute("SELECT * FROM locations WHERE id=?", (lid,)).fetchone()
        return dict(row) if row else {'id': lid}


def location_usage(lid):
    """Woran ein Standort als Freigabe hängt. Solche Standorte bleiben: ohne ihn würde aus
    „nur dieser Standort“ sonst „alle Standorte“."""
    # Benutzer zählen nur, wenn ihre Auswahl gerade gilt (sonst sind es alte, unsichtbare Häkchen)
    has = "(',' || {} || ',') LIKE ?"
    active = {'users': " AND customer_scope='selected' AND is_admin=0"}
    pat = f'%,{lid},%'
    with get_conn() as conn:
        return {table: conn.execute(f"SELECT COUNT(*) FROM {table} WHERE {has.format(col)}{active.get(table, '')}", (pat,)).fetchone()[0]
                for table, col in (('customers', 'location_ids'), ('customer_addresses', 'location_ids'),
                                   ('users', 'customer_locations'))}


def delete_location(lid):
    with get_conn() as conn:
        conn.execute("UPDATE employees SET location_id='' WHERE location_id=?", (lid,))
        # Ein Standort-Feiertag ohne Standort würde zum globalen — also mitlöschen.
        conn.execute("DELETE FROM holidays WHERE location_id=?", (lid,))
        for r in conn.execute("SELECT id, customer_locations FROM users WHERE customer_locations LIKE ?",
                              (f'%{lid}%',)).fetchall():
            rest = ','.join(x for x in r['customer_locations'].split(',') if x != lid)
            conn.execute("UPDATE users SET customer_locations=? WHERE id=?", (rest, r['id']))
        conn.execute("DELETE FROM locations WHERE id=?", (lid,))
        conn.commit()


# ── API keys (Ingest) ─────────────────────────────────────────────────────────

# Geltungsbereich eines Schlüssels: 'ingest' (ERP/HubSpot-Push, MCP — Altbestand ohne Eintrag
# gilt als 'ingest') oder 'backup' (nur Abruf der Sicherung). Ein Schlüssel öffnet nie beides:
# ein ERP-Schlüssel darf nicht die komplette Datenbank herunterladen können.
API_KEY_SCOPES = ('ingest', 'backup', 'mcp-read', 'mcp-write')
# ingest = ERP-Push (Altbestand: gilt zugleich als MCP-Vollzugriff, s. mcp.py)
MCP_KEY_SCOPES = ('ingest', 'mcp-read', 'mcp-write')


def get_api_keys(scope='ingest'):
    """Schlüssel eines Geltungsbereichs. scope=None → alle außer Sicherungs-Abruf
    (Admin-Liste „API-Schlüssel“: ERP, MCP lesen, MCP lesen & schreiben)."""
    with get_conn() as conn:
        if scope is None:
            where, args = "COALESCE(NULLIF(scope,''),'ingest') != 'backup'", ()
        else:
            where, args = "COALESCE(NULLIF(scope,''),'ingest')=?", (scope,)
        rows = conn.execute(
            "SELECT id, name, prefix, created_at, last_used_at, active, "
            "COALESCE(NULLIF(scope,''),'ingest') AS scope FROM api_keys "
            f"WHERE {where} ORDER BY created_at DESC", args
        ).fetchall()
        return [dict(r) for r in rows]


def create_api_key(name, key_hash, prefix, scope='ingest'):
    if scope not in API_KEY_SCOPES:
        raise ValueError('scope')
    kid = str(uuid.uuid4())
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO api_keys (id, name, key_hash, prefix, created_at, scope) VALUES (?,?,?,?,?,?)",
            (kid, name.strip(), key_hash, prefix, datetime.now().isoformat(), scope),
        )
        conn.commit()
    return {'id': kid, 'name': name.strip(), 'prefix': prefix}


def delete_api_key(kid, scope=None):
    with get_conn() as conn:
        if scope:
            conn.execute("DELETE FROM api_keys WHERE id=? AND COALESCE(NULLIF(scope,''),'ingest')=?", (kid, scope))
        else:
            conn.execute("DELETE FROM api_keys WHERE id=?", (kid,))
        conn.commit()


def find_api_key_by_hash(key_hash, scope='ingest'):
    """Return the active key row for a hash (nur in den verlangten Geltungsbereichen,
    str oder Tupel) and touch last_used_at."""
    scopes = (scope,) if isinstance(scope, str) else tuple(scope)
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM api_keys WHERE key_hash=? AND active=1 "
            f"AND COALESCE(NULLIF(scope,''),'ingest') IN ({','.join('?' * len(scopes))})",
            (key_hash, *scopes)
        ).fetchone()
        if row:
            conn.execute(
                "UPDATE api_keys SET last_used_at=? WHERE id=?",
                (datetime.now().isoformat(), row['id']),
            )
            conn.commit()
        return _row(row)


# ── Client-Tokens (Outlook-Add-in) ────────────────────────────────────────────
# Pro Benutzer und Gerät ein Token. Aufbau bewusst wie api_keys (sha256, Klartext
# nur einmal in der Antwort), aber mit Benutzerbezug — daran hängt „Aufgabe für mich".

def create_client_token(user_id, name, token_hash, prefix, client='outlook'):
    tid = str(uuid.uuid4())
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO client_tokens (id, user_id, name, token_hash, prefix, client, created_at)"
            " VALUES (?,?,?,?,?,?,?)",
            (tid, user_id, (name or '').strip()[:100], token_hash, prefix, client,
             datetime.now().isoformat()),
        )
        conn.commit()
    return {'id': tid, 'user_id': user_id, 'name': (name or '').strip()[:100],
            'prefix': prefix, 'client': client}


def find_client_token_by_hash(token_hash):
    with get_conn() as conn:
        return _row(conn.execute(
            "SELECT * FROM client_tokens WHERE token_hash=?", (token_hash,)).fetchone())


def touch_client_token(tid, last_used_at=''):
    """last_used_at nachziehen — höchstens einmal pro Stunde, damit nicht jeder
    Add-in-Aufruf einen SQLite-Schreibvorgang kostet. Die Stunde Unschärfe ist für
    einen 90-Tage-Ablauf ohne Belang."""
    now = datetime.now()
    try:
        if last_used_at and (now - datetime.fromisoformat(last_used_at)).total_seconds() < 3600:
            return
    except ValueError:
        pass
    with get_conn() as conn:
        conn.execute("UPDATE client_tokens SET last_used_at=? WHERE id=?", (now.isoformat(), tid))
        conn.commit()


def get_client_tokens(user_id=None):
    """Verbundene Geräte — ohne Token-Hash, mit Benutzernamen für die Admin-Liste."""
    sql = ("SELECT ct.id, ct.user_id, ct.name, ct.prefix, ct.client, ct.created_at,"
           " ct.last_used_at, u.username FROM client_tokens ct"
           " LEFT JOIN users u ON u.id = ct.user_id")
    params = ()
    if user_id:
        sql += " WHERE ct.user_id=?"
        params = (user_id,)
    sql += " ORDER BY ct.created_at DESC"
    with get_conn() as conn:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]


def delete_client_token(tid):
    with get_conn() as conn:
        conn.execute("DELETE FROM client_tokens WHERE id=?", (tid,))
        conn.commit()


def delete_client_tokens_for_user(user_id):
    """Alle Tokens eines Benutzers widerrufen (z.B. nach Passwort-Reset)."""
    with get_conn() as conn:
        conn.execute("DELETE FROM client_tokens WHERE user_id=?", (user_id,))
        conn.commit()


# ── E-Mail-Herkunft (Outlook-Add-in) ──────────────────────────────────────────

def create_email_source(task_id, message_id, from_addr='', from_name='', domain='',
                        matched_customer='', match_method='', conversation_id='',
                        kind='task', match_addr=''):
    """Herkunftszeile anlegen. Wirft sqlite3.IntegrityError, wenn die message_id schon
    existiert (UNIQUE) — der Aufrufer wertet das als Dublette."""
    eid = str(uuid.uuid4())
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO email_sources (id, task_id, message_id, from_addr, from_name,"
            " domain, matched_customer, match_method, conversation_id, kind, match_addr,"
            " created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (eid, task_id, message_id, from_addr, from_name, domain,
             matched_customer, match_method, conversation_id or '', kind, match_addr or '',
             datetime.now().isoformat()),
        )
        conn.commit()
    return eid


def get_task_by_conversation(conversation_id):
    """Jüngste noch existierende Aufgabe, zu der eine Mail dieses Verlaufs gehört."""
    cid = str(conversation_id or '').strip()
    if not cid:
        return None
    with get_conn() as conn:
        row = conn.execute(
            "SELECT t.* FROM email_sources es JOIN tasks t ON t.id = es.task_id"
            " WHERE es.conversation_id=? ORDER BY es.created_at DESC LIMIT 1",
            (cid,)).fetchone()
    return _row(row)


def email_source_stats(since_iso):
    """Kennzahlen für den Admin-Bereich: Übernahmen je Art und je Zuordnungsmethode."""
    with get_conn() as conn:
        kinds = {r['kind'] or 'task': r['n'] for r in conn.execute(
            "SELECT kind, COUNT(*) n FROM email_sources WHERE created_at >= ? GROUP BY kind",
            (since_iso,)).fetchall()}
        methods = {r['match_method'] or 'none': r['n'] for r in conn.execute(
            "SELECT match_method, COUNT(*) n FROM email_sources"
            " WHERE created_at >= ? AND kind='task' GROUP BY match_method",
            (since_iso,)).fetchall()}
    return {'kinds': kinds, 'methods': methods}


# ── Domain-Protokoll ──────────────────────────────────────────────────────────

def log_domain_event(domain, action, customer='', customer_id='', task_id='',
                     username='', note=''):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO domain_events (id, domain, customer, customer_id, action, task_id,"
            " username, note, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (str(uuid.uuid4()), normalize_domain(domain), customer or '', customer_id or '',
             action, task_id or '', username or '', (note or '')[:300],
             datetime.now().isoformat()))
        conn.commit()


def get_domain_events(domain=None, customer_id=None, since_iso='', limit=100):
    sql, params = "SELECT * FROM domain_events WHERE 1=1", []
    if domain:
        sql += " AND domain=?"
        params.append(normalize_domain(domain))
    if customer_id:
        sql += " AND customer_id=?"
        params.append(customer_id)
    if since_iso:
        sql += " AND created_at >= ?"
        params.append(since_iso)
    sql += " ORDER BY created_at DESC LIMIT ?"
    params.append(int(limit))
    with get_conn() as conn:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]


def get_email_source_by_message_id(message_id):
    mid = str(message_id or '').strip()
    if not mid:
        return None
    with get_conn() as conn:
        return _row(conn.execute(
            "SELECT * FROM email_sources WHERE message_id=?", (mid,)).fetchone())


def get_email_source_by_task(task_id):
    """Die Mail, aus der die Aufgabe entstanden ist — angehängte Folgemails
    (kind='comment') zählen nicht: an ihnen hängt weder Kundenerkennung noch Lernen."""
    with get_conn() as conn:
        return _row(conn.execute(
            "SELECT * FROM email_sources WHERE task_id=? AND COALESCE(kind,'task')='task'"
            " ORDER BY created_at LIMIT 1", (task_id,)).fetchone())


def delete_email_source(eid):
    with get_conn() as conn:
        conn.execute("DELETE FROM email_sources WHERE id=?", (eid,))
        conn.commit()


def update_email_source_match(eid, matched_customer, match_method):
    with get_conn() as conn:
        conn.execute("UPDATE email_sources SET matched_customer=?, match_method=? WHERE id=?",
                     (matched_customer, match_method, eid))
        conn.commit()


def get_tasks_updated_since(since_iso, limit=500, after_id=None):
    """Tickets (mit Ticketnummer), die sich seit `since_iso` geändert haben — für die Statusrückgabe.
    Stabile Reihenfolge `(updated_at, id)`. Ohne `after_id` gilt `updated_at > since_iso`
    (Altvertrag); mit `after_id` setzt die Abfrage hinter dem Cursor `(since_iso, after_id)`
    fort — so gehen auch mehr als `limit` Aufgaben mit identischem Zeitstempel nicht verloren."""
    base = ("SELECT * FROM tasks WHERE ticket_id != '' "
            "AND (parent_task_id IS NULL OR parent_task_id = '') ")
    if after_id is None:
        cond, params = "AND updated_at > ? ", [since_iso]
    else:
        cond = "AND (updated_at > ? OR (updated_at = ? AND id > ?)) "
        params = [since_iso, since_iso, after_id]
    with get_conn() as conn:
        rows = conn.execute(base + cond + "ORDER BY updated_at ASC, id ASC LIMIT ?",
                            params + [limit]).fetchall()
        return [dict(r) for r in rows]


# Issue #7: Aufgaben aus Fremdsystemen (Push-API, HubSpot) haben je Ticketnummer genau
# einen Eintrag — erzwungen von der Datenbank, nicht nur vom Prozess-Lock in ingest.py
# (der wirkt nur innerhalb eines Prozesses). Unteraufgaben tragen keine eigene Nummer.
EXTERNAL_TICKET_SOURCES = ('erp', 'hubspot')
# Archivierte zählen nicht: so lässt sich eine Bestandsdublette durch Archivieren auflösen.
# Der Import findet archivierte Aufgaben trotzdem (find_task_for_ticket) und legt nicht neu an.
_EXT_TICKET_WHERE = ("ticket_id != '' AND parent_task_id = '' AND archived = 0 "
                     "AND created_via IN ('erp', 'hubspot')")


def ticket_duplicates(conn=None):
    """Ticketnummern, die bei Aufgaben aus Fremdsystemen mehrfach vorkommen:
    [{'ticket_id', 'count'}]. Leer im Normalfall."""
    sql = (f"SELECT ticket_id, COUNT(*) AS n FROM tasks WHERE {_EXT_TICKET_WHERE} "
           "GROUP BY ticket_id HAVING COUNT(*) > 1 ORDER BY ticket_id")
    if conn is not None:
        rows = conn.execute(sql).fetchall()
    else:
        with get_conn() as c:
            rows = c.execute(sql).fetchall()
    return [{'ticket_id': r[0], 'count': r[1]} for r in rows]


def ticket_unique_enforced(conn=None):
    sql = "SELECT 1 FROM sqlite_master WHERE type='index' AND name='uq_tasks_ext_ticket'"
    if conn is not None:
        return conn.execute(sql).fetchone() is not None
    with get_conn() as c:
        return c.execute(sql).fetchone() is not None


def _ensure_ticket_unique(conn):
    """Legt den eindeutigen Index an. Gibt es im Bestand schon Dubletten, wird nichts
    zusammengeführt: der Index bleibt aus, das Log nennt die Nummern, und der Admin-Bereich
    (Schnittstellen) zeigt einen Hinweis. Nach dem Bereinigen greift er beim nächsten Start."""
    if ticket_unique_enforced(conn):
        return True
    dups = ticket_duplicates(conn)
    if dups:
        shown = ', '.join(f"{d['ticket_id']} ({d['count']}×)" for d in dups[:10])
        print(f'⚠️  Ticketnummern aus Fremdsystemen mehrfach vergeben: {shown}'
              f'{" …" if len(dups) > 10 else ""} — Eindeutigkeit wird erst nach dem '
              'Bereinigen erzwungen (Admin-Bereich → Schnittstellen).', flush=True)
        return False
    conn.execute(f'CREATE UNIQUE INDEX IF NOT EXISTS uq_tasks_ext_ticket ON tasks(ticket_id) '
                 f'WHERE {_EXT_TICKET_WHERE}')
    conn.commit()
    return True


def get_task_by_ticket_id(ticket_id):
    if not ticket_id:
        return None
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM tasks WHERE ticket_id=? LIMIT 1", (ticket_id,)
        ).fetchone()
        return _row(row)


# ── Customer utilities ────────────────────────────────────────────────────────

def attach_customer_number(name, number):
    """Kundennummer am Kunden `name` ergänzen — nur wenn dort noch keine steht
    (bestehende, abweichende Nummern werden nie überschrieben)."""
    with get_conn() as conn:
        conn.execute(
            "UPDATE customers SET customer_number = ? "
            "WHERE name = ? AND (customer_number IS NULL OR customer_number = '')",
            (str(number or '').strip(), name),
        )
        conn.commit()


def match_or_create_customers(names, create=True, **fields):
    """Map each raw customer name to its canonical DB name; creates missing entries
    (create=False: unknown names stay as plain text)."""
    existing = {c['name'].lower(): c['name'] for c in get_customers()}
    mapping = {}
    for name in names:
        name = (name or '').strip()
        if not name:
            mapping[name] = name
            continue
        key = name.lower()
        if key in existing:
            mapping[name] = existing[key]
        elif not create:
            mapping[name] = name
        else:
            created = create_customer(name, **fields)
            existing[key] = created['name']
            mapping[name] = created['name']
    return mapping


# ── Hilfe-Bot: Fragen-Protokoll ───────────────────────────────────────────────
HELP_QUESTIONS_KEEP = 1000   # ältere Zeilen werden beim Schreiben verworfen


def add_help_question(user_id, lang, context, question, mode, top_score, unanswered,
                      answer='', sources=''):
    """Protokolliert eine Frage an den Hilfe-Bot (mit Antwort und Abschnitts-Keys). Return id."""
    with get_conn() as conn:
        cur = conn.execute(
            'INSERT INTO help_questions (created_at, user_id, lang, context, question, mode, top_score, '
            'unanswered, answer, sources) VALUES (?,?,?,?,?,?,?,?,?,?)',
            (datetime.now().isoformat(timespec='seconds'), user_id or '', lang, context, question,
             mode, float(top_score or 0), 1 if unanswered else 0, answer or '', sources or ''))
        conn.execute('DELETE FROM help_questions WHERE id <= ?', (cur.lastrowid - HELP_QUESTIONS_KEEP,))
        return cur.lastrowid


def get_help_question(qid, user_id):
    """Eigene protokollierte Frage (für „Antwort als unklar melden“) oder None."""
    with get_conn() as conn:
        r = conn.execute('SELECT * FROM help_questions WHERE id=? AND user_id=?',
                         (int(qid), user_id or '')).fetchone()
    return dict(r) if r else None


def mark_help_question_reported(qid):
    with get_conn() as conn:
        conn.execute('UPDATE help_questions SET reported=1 WHERE id=?', (int(qid),))


def help_question_gaps(limit=200):
    """Unbeantwortete oder als unklar gemeldete Fragen (neueste zuerst) + Kennzahlen."""
    with get_conn() as conn:
        rows = conn.execute(
            'SELECT id, created_at, lang, context, question, mode, top_score, unanswered, reported '
            'FROM help_questions WHERE unanswered=1 OR reported=1 ORDER BY id DESC LIMIT ?', (limit,)).fetchall()
        stats = conn.execute(
            'SELECT COUNT(*), SUM(unanswered), SUM(reported) FROM help_questions').fetchone()
    return {'rows': [dict(r) for r in rows],
            'stats': {'total': stats[0] or 0, 'unanswered': stats[1] or 0, 'reported': stats[2] or 0}}


def redaction_terms():
    """Namen, die vor einer „unklar“-Meldung an den Hersteller geschwärzt werden:
    Kunden, Mitarbeiter, Benutzer, Ansprechpartner. Return (kunden, personen) — längste zuerst."""
    with get_conn() as conn:
        kunden = [r[0] for r in conn.execute('SELECT name FROM customers')]
        personen = [r[0] for r in conn.execute('SELECT name FROM employees')]
        personen += [r[0] for r in conn.execute('SELECT username FROM users')]
        for first, last in conn.execute('SELECT first_name, last_name FROM contacts'):
            personen += [f'{first or ""} {last or ""}'.strip(), last or '']
    clean = lambda xs: sorted({x.strip() for x in xs if x and len(x.strip()) >= 3}, key=len, reverse=True)
    return clean(kunden), clean(personen)


def clear_help_questions():
    with get_conn() as conn:
        conn.execute('DELETE FROM help_questions')
