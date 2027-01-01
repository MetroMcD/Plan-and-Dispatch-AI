# Plan & Dispatch — Installations-Handout

*[English version](INSTALL.en.md)*

**Die Änderungen je Version stehen in `CHANGELOG.md`.**

Aufgaben-Dispatching-Board für Projekt- und Serviceteams: Kanban-Board pro
Mitarbeiter, AI-gestützte Klassifizierung und Aufwandsschätzung,
kapazitätsbewusstes Auto-Dispatching, Auslastungssicht, Projektplan,
Soll/Ist-Vergleich mit Zeiterfassung, Unteraufgaben, interner
Ticket-Nummernkreis, ERP-/Ticketsystem-Anbindung (Push-API + HubSpot-Konnektor).

Dieses Dokument beschreibt die Installation als Docker-Container im
Firmennetz — von null bis zum ersten Login in ca. 10 Minuten.

---

## 1. Voraussetzungen

| Was | Details |
|---|---|
| Server | Linux, Windows (WSL2) oder macOS; 1 CPU-Kern, 1 GB RAM, 2 GB Disk genügen |
| Docker | Docker Engine **24+** mit Compose-Plugin (`docker compose version` muss funktionieren) |
| Netzwerk | Zwei freie Ports, Standard: **5050** (HTTP) und **5443** (HTTPS) |
| Optional | Ein AI-Endpunkt: LM Studio / Ollama / OpenAI / Azure / Anthropic — die App läuft auch komplett ohne AI (Keyword-Fallback) |

Alle Daten (SQLite-Datenbank, Session-Schlüssel, Backups) liegen im
Docker-Volume `dispatcher-data` — kein externer Datenbankserver nötig.

> **Wichtig:** Das Daten-Volume nicht auf NFS-/SMB-Freigaben legen
> (SQLite-WAL-Locking funktioniert dort nicht zuverlässig).

---

## 2. Installation

### Variante A — fertiges Image (empfohlen, Server hat Internet)

Die Anwendung wird als fertiges Docker-Image ausgeliefert; sie wird **nicht**
selbst aus dem Quellcode gebaut. Benötigt werden nur vier Dateien aus dem
Release-Paket: `docker-compose.yml`, `docker-compose.prod.yml`, `Caddyfile` und
`.env.example`.

```bash
mkdir plan-and-dispatch-ai && cd plan-and-dispatch-ai
# die vier Dateien aus dem Release-Paket hierher kopieren

# Konfiguration anlegen und anpassen — ADMIN_PASSWORD ist PFLICHT,
# ohne den Eintrag verweigert docker compose den Start
cp .env.example .env
nano .env

# Image ziehen und starten
docker compose up -d
```

Das Image bringt beide gängigen Architekturen mit (x86-64 und ARM64), läuft
also auch auf Apple Silicon, Raspberry Pi oder ARM-Servern.

### Variante B — Offline mit Image-Datei (Server ohne Internet)

Auf einem Rechner **mit** Internet das Image herunterladen und als Datei sichern:

```bash
docker pull plananddispatchai/plan-and-dispatch-ai:latest
docker save plananddispatchai/plan-and-dispatch-ai:latest | gzip > plananddispatch.tar.gz
```

Diese Datei zusammen mit den vier Konfigurationsdateien auf den Zielserver
kopieren, dann dort:

```bash
docker load -i plananddispatch.tar.gz
cp .env.example .env
nano .env
docker compose up -d --no-build
```

> Das Caddy-Image (`caddy:2.11.7-alpine`) muss offline ebenfalls per
> `docker save`/`docker load` mitgebracht werden — oder man lässt den
> Caddy-Service weg (siehe Abschnitt 5) und nutzt nur HTTP.

### Danach laufen drei Container

| Service | Aufgabe |
|---|---|
| `dispatcher` | Die App (gunicorn, Port 5050) |
| `backup` | Nächtlicher SQLite-Dump um 02:00 nach `/data/backups/`, 14 Tage Aufbewahrung |
| `caddy` | HTTPS-Reverse-Proxy auf Port 5443 (selbstsigniertes Zertifikat) |

Kurz prüfen:

```bash
docker compose ps                          # alle drei "running", dispatcher "healthy"
curl http://localhost:5050/healthz         # → {"status":"ok"}
docker compose exec dispatcher python -c "import urllib.request;print(urllib.request.urlopen('http://localhost:5050/healthz').read().decode())"
                                           # → {"status":"ok","version":"…"}
```

`/healthz` nennt die Version nur bei einer Abfrage aus dem Container selbst oder für angemeldete Benutzer — nach außen verrät die Instanz ihre Version nicht.

---

## 3. Erster Login & Grundeinrichtung

1. Browser: `http://<server>:5050` (oder `https://<server>:5443`).
2. Anmelden mit den Werten aus der `.env` (`ADMIN_USER` / `ADMIN_PASSWORD`,
   Default `admin` / `admin`). Beim Default erzwingt die App sofort einen
   Passwortwechsel — auch serverseitig, das lässt sich nicht überspringen.
3. **Admin-Bereich** (☰-Menü → Admin-Bereich) durchgehen, sinnvolle Reihenfolge:
   1. **Mitarbeiter** — Spalten des Boards: Name, E-Mail, Farbe, Skills (Freitext
      für die AI), Skill-Tags (kommagetrennt, fürs Auto-Dispatching),
      Wochenstunden + Puffer % (für Kapazitätsprüfung und Auslastungssicht),
      CRM/ERP-Benutzername (für die automatische Zuordnung beim Ticket-Import).
   2. **Benutzer** — Logins für das Team anlegen (Admin-Haken nur wo nötig).
      Neue Benutzer müssen ihr Startpasswort beim ersten Login ändern.
      Optional je Benutzer: verknüpfter Mitarbeiter („Meine Aufgaben" in der
      iOS-App) und Sichtbarkeit (Teams/Standorte).
   3. **Teams & Standorte** — optional: Team-Filter im Board, Teamfarben/-logos,
      Erscheinungsbild (Firmenfarbe + Logo für Header und Excel-Exporte),
      Budgetprüfungs-Schwelle der Zeiterfassung.
   4. **AI-Einstellungen** — siehe Abschnitt 4.
   5. **Meilenstein-Vorlage** — das Phasenmodell, das jedes neue Projekt
      automatisch bekommt (Namen, Beschreibungen, AI-Stichwörter) — Defaults
      passen für den Start.
   6. **Einstellungen** — interner Ticket-Nummernkreis für den Betrieb **ohne**
      externes Ticketsystem: eigene fortlaufende Ticketnummern mit Startnummer,
      optionalem Präfix (z.B. `SV-`) und Nullauffüllung.
   7. **Schnittstellen** — nur bei Anbindung nötig; drei Bereiche in einem Tab:
      **1·API** (Schnittstellen-Schalter + API-Schlüssel für den Ticket-Push aus
      ERP — Doku: `API_INGEST.md`, VM-Skripte: Ordner `erp-sync/`),
      **2·HubSpot** (Pull-Konnektor mit Private-App-Token),
      **3·CSV-Vorlage** für den manuellen Aufgabenimport (mit 5 Demo-Zeilen).

---

## 4. AI anbinden (optional, aber der eigentliche Mehrwert)

Admin-Bereich → **AI-Einstellungen**. Die Konfiguration liegt in der
Datenbank und gilt global — keine Container-Neustarts nötig.

| Einstellung | Beispiele |
|---|---|
| Provider `openai` (OpenAI-kompatibel) | LM Studio, Ollama, vLLM, OpenAI, Azure OpenAI |
| Provider `anthropic` | Claude-API (Modellname ist dann Pflicht) |
| Provider `disabled` | Keine AI — App nutzt Keyword-Fallback |

Typische Setups:

- **LM Studio auf dem Docker-Host** (lokal, keine Cloud):
  Base-URL `http://host.docker.internal:1234/v1`, Modell leer lassen
  (Auto-Detect). In LM Studio muss „Serve on Local Network" aktiviert sein.
- **OpenAI:** Base-URL `https://api.openai.com/v1` + API-Key + Modell.
- **Anthropic:** Base-URL leer lassen + API-Key + Modell (z. B. `claude-sonnet-5`).

Mit **„Verbindung testen"** prüfen. Die AI übernimmt dann: Klassifizierung
neuer Aufgaben (Mitarbeiter-Zuordnung mit Kapazitätsprüfung),
Aufwandsschätzung, Meilenstein-Zuordnung, Vorschläge für nächste Schritte
und das Wochenbriefing.

---

## 5. HTTP / HTTPS

- Standard: App parallel über **HTTP :5050** und **HTTPS :5443** erreichbar.
- Das HTTPS-Zertifikat ist selbstsigniert (Caddy-interne CA) — Browser
  warnen einmalig. Für vertrauenswürdige Zertifikate: Hostnamen im
  `Caddyfile` eintragen und die Caddy-Root-CA im Firmennetz verteilen
  (liegt im Volume `caddy-data` unter `pki/authorities/local/root.crt`).
- Wer nur HTTP im LAN möchte, kann den `caddy`-Service aus der
  `docker-compose.yml` entfernen — die App selbst braucht ihn nicht.

---

## 6. Backup & Wiederherstellung

**Automatisch:** Der `backup`-Service schreibt jede Nacht (Standard 02:00)
einen konsistenten SQLite-Dump nach `/data/backups/dispatcher-JJJJ-MM-TT.db`
im Volume und behält 14 Tages-Stände (einstellbar in der `.env`).

### Der Normalweg: Admin-Bereich → Tab „Datensicherung"

Sichern, herunterladen und **zurücksichern** läuft ohne Server-Zugang direkt in
der App (Abschnitt 1 „Sicherungen"):

- **Sicherung jetzt erstellen** — legt sofort einen Stand an (`dispatcher-manuell-…`).
- **⬇ Herunterladen** — holt eine Sicherung aus dem Volume auf den eigenen Rechner.
- **Zurücksichern** — aus der Liste oder aus einer hochgeladenen `.db`-Datei.
  Vorher wird der aktuelle Stand automatisch als `dispatcher-vor-restore-…`
  gesichert, der Schritt ist also umkehrbar. Danach wird der Admin abgemeldet.

Zurückgespielt wird über die **SQLite-Backup-API** direkt in die laufende
Datenbank — deshalb braucht es weder einen Container-Neustart noch das
Hantieren mit `-wal`/`-shm`-Dateien (siehe die Warnung weiter unten).

**Aufbewahrung:** `BACKUP_KEEP_DAYS` (Standard 14) gilt für die nächtlichen
Tagesstände. Für die benannten Sicherungen (*manuell*, *vor Rücksicherung*)
gilt stattdessen `BACKUP_KEEP_MANUAL` (Standard 10) — je Art die neuesten N,
bewusst anzahl- statt altersbasiert, damit eine Sicherheitskopie nicht nach
14 Tagen verschwindet.

⚠️ Heruntergeladene Sicherungen enthalten den **kompletten** Datenbestand
inklusive AI-/HubSpot-Tokens im Klartext — entsprechend behandeln (§9).

### Sicherung außer Haus: externer Speicher & Abruf

Eine Sicherung, die nur im selben Volume liegt wie die Datenbank, überlebt keinen
Serverausfall. Im Tab „Datensicherung" gibt es deshalb zwei Wege (Details und
Beispiele: Admin-Handbuch, Kapitel 13):

1. **Kopie an einen externen Speicher** — WebDAV (Nextcloud, NAS, Hetzner Storage
   Box …), S3 (AWS, Backblaze, Wasabi, MinIO …) oder SFTP. Jede neue Sicherung wird
   automatisch dorthin übertragen; der Verbindungstest und das Ergebnis der letzten
   Übertragung stehen im Tab. Wahlweise **AES-256-verschlüsselt** (Passphrase,
   mindestens 8 Zeichen).
2. **Abruf per Schlüssel** — ein eigener Abruf-Schlüssel erlaubt Ihrem Backup-Programm
   oder Cronjob, die neueste Sicherung selbst zu holen:
   `curl -f -H "X-API-Key: …" -OJ https://IHR-SERVER/backup-api/latest`.
   Ein Abruf-Schlüssel öffnet nichts anderes, und Schnittstellen-Schlüssel öffnen
   keine Sicherung.

> **OneDrive, Google Drive und Dropbox** werden nicht direkt angebunden (sie
> verlangen je Installation eine eigene Entwickler-App). Weg dorthin: ein Rechner
> mit dem jeweiligen Sync-Client holt per Abruf-Schnittstelle, oder das
> Backup-Volume wird als Ordner eingebunden (`./backups:/data/backups`) und per
> Sync-Client/`rclone` gespiegelt.

**Verschlüsselte Sicherung zurückspielen:** im Tab „Datensicherung" die `.db.enc`-Datei
hochladen und die Passphrase eingeben — oder auf dem Server entschlüsseln:
`docker compose exec dispatcher python offsite.py decrypt /data/backups/x.db.enc /data/backups/x.db`.
**Ohne die Passphrase ist eine verschlüsselte Sicherung nicht wiederherstellbar** —
getrennt vom Server aufbewahren. Alte Kopien im externen Speicher werden nicht
automatisch gelöscht (Aufbewahrungsregel dort einrichten).

### Was gehört zu einer vollständigen Sicherung?

Die Datenbank allein reicht für fast alles, aber nicht für alles. Für einen Neuaufbau
auf einem anderen Server brauchen Sie:

| Teil | Wo | Enthalten in der Sicherung? |
|---|---|---|
| **Datenbank** (`dispatcher.db`): Aufgaben, Zeiten, Projekte, Benutzer, Einstellungen, Projektdateien, KI-/HubSpot-Tokens, Zugangsdaten des externen Speichers | Volume `dispatcher-data` | **Ja**: jede Sicherung, Download, externe Kopie |
| **`.env`**: `ADMIN_PASSWORD`, ggf. `SECRET_KEY`, `TUNNEL_TOKEN`, Ports, `BACKUP_*`, `TZ` | Installationsordner auf dem Server | **Nein**: selbst sichern (enthält Geheimnisse, getrennt aufbewahren) |
| **`secret_key`** (nur wenn `SECRET_KEY` in der `.env` leer ist) | Volume `dispatcher-data` | **Nein** |
| **Passphrase** der verschlüsselten Außer-Haus-Kopie | nur bei Ihnen | **Nein**: ohne sie ist eine `.db.enc` nicht lesbar |
| **`docker-compose.yml`**, ggf. `Caddyfile` | Installationsordner | Nein; liegen auch dem Release bei |

> Solange keine Kopie außer Haus eingerichtet ist, zeigt Admin → Datensicherung den
> Hinweis **„Nur auf diesem Server“**. Er verschwindet, sobald der externe Speicher
> aktiv ist oder ein Abruf-Schlüssel existiert.

**Wiederherstellen ohne `secret_key`:** Aufgaben, Zeiten und Passwörter bleiben
erhalten. Fehlt der Schlüssel, erzeugt der Server beim Start einen neuen. Folgen: **alle
Benutzer werden abgemeldet**, und die damit verschlüsselten Zugangsdaten sind neu
einzutragen (KI-Schlüssel, HubSpot-Token, Mailkonto, persönliche Kalender). Wer zwei
Faktoren nutzt, meldet sich mit einem Wiederherstellungscode an oder wird zurückgesetzt.
Ein `SECRET_KEY` in der `.env` erspart das, weil er mit der `.env` umzieht.

**Neuaufbau in Kurzform:** Installation wie in §2 mit der gesicherten `.env`, dann im
Admin-Bereich → Datensicherung die Sicherung hochladen und zurücksichern (oder per
Kommandozeile, siehe unten). Das `ADMIN_PASSWORD` der `.env` gilt nur beim allerersten
Start; nach dem Zurücksichern gelten die Konten aus der Sicherung.

### Rückfall: Kommandozeile

**Backup aus dem Volume herausholen** (z. B. zur Sicherung auf ein anderes System):

```bash
docker compose cp dispatcher:/data/backups ./backups-kopie
```

**Wiederherstellen:**

```bash
docker compose stop dispatcher
docker compose cp ./backups-kopie/dispatcher-2026-07-06.db dispatcher:/data/dispatcher.db
docker compose start dispatcher
```

**Sofort-Backup von Hand:**

```bash
docker compose exec backup python -c "import backup; backup.make_backup('manuell')"
```

### Datenbank einsehen & Datensätze bereinigen (nur Admin)

**Einsehen — direkt in der App:** Admin-Bereich → Tab **„Datenbank"**, Abschnitt 3
**„Rohdaten (nur Lesen)"** zeigt alle Tabellen mit Zeilenzahl und lässt jede
Tabelle paginiert durchsuchen. Geheimnisse (Passwort-Hashes, API-/HubSpot-Tokens)
sind maskiert. Es gibt bewusst **kein** freies SQL und keine Schreibfunktion in
der Oberfläche — Sicherung und Rücksicherung stehen in Abschnitt 1 desselben Tabs.

**Konfiguration übertragen:** Abschnitt 2 **„Konfiguration"** exportiert Benutzer
(Rechte, Sichtbarkeiten, Sprache, Board-Layout) und die globalen App-Einstellungen
als lesbares JSON — **ohne** Passwörter, Tokens, API-Schlüssel, Firmenlogo und
Ticketnummern-Zähler. Gedacht für eine zweite Installation: Teams und Standorte
werden dabei über ihre **Namen** zugeordnet, nicht über interne IDs. Beim Import
wird kein Benutzer gelöscht; fehlende werden mit Zufallspasswort und erzwungenem
Wechsel angelegt.

**Bereinigen/Korrigieren — in dieser Reihenfolge:**

1. **Normalfall:** über die Fach-Tabs (Benutzer, Mitarbeiter, Teams & Standorte,
   im Board: Kunden/Aufgabentypen/Beteiligte/Projekte, Aufgaben löschen als Admin).
2. **Rohzugriff** nur, wenn ein Fall über die Masken nicht lösbar ist —
   **vorher ein Backup sichern** (siehe oben). Zugriff über das App-Image
   (gleiche `db.get_conn()`, WAL-sicher), analog zum Passwort-Reset unten:

   ```bash
   docker compose exec dispatcher python3 -c "
   import db
   with db.get_conn() as c:
       # Beispiel: verwaiste Kommentare eines gelöschten Tickets entfernen
       c.execute(\"DELETE FROM comments WHERE task_id=?\", ('<task-id>',))
       c.commit()
   print('bereinigt')"
   ```

   ⚠️ Keine Roh-Edits an der laufenden DB von **außerhalb** des Containers
   (kein `docker cp` der `.db` zurück, solange die App läuft) — WAL-Locking.
   Schreibzugriffe immer über eine Verbindung **im** Container wie oben.

---

## 7. Update auf eine neue Version

```bash
cd plan-and-dispatch-ai
docker compose pull             # neue Fassung des Images holen
docker compose up -d            # Container mit dem neuen Image neu starten
```

Variante B (offline): das neue Image auf dem Rechner mit Internet als Datei
sichern, kopieren, dann `docker load -i …` und `docker compose up -d --no-build`.

Wer eine bestimmte Version festhalten will, setzt sie in der `.env`:
`IMAGE=plananddispatchai/plan-and-dispatch-ai:3.0`. Ohne Angabe gilt `latest`.

Die Datenbank wird beim Start automatisch migriert (nur additive
Schema-Änderungen); Daten, Session-Schlüssel und Backups bleiben im Volume
erhalten. Ein Rollback ist über das nächtliche Backup möglich.

**Empfehlung: vor dem Update eine Sicherung anlegen** — Admin → Datensicherung →
„Sicherung jetzt erstellen". Das dauert einen Klick und macht den Schritt
umkehrbar. Ein Rückschritt auf ein **älteres** Image, nachdem die Datenbank
bereits migriert wurde, ist nicht vorgesehen; in diesem Fall die vor dem Update
erstellte Sicherung zurückspielen.

**Einmalig beim Update auf 2.113 oder neuer:** Die Anwendung läuft im Container
seit dieser Version nicht mehr als root, sondern als eingeschränkter Benutzer
(UID 10001). Beim ersten Start übergibt der Container die Besitzrechte am
Datenverzeichnis selbst — im Log erscheint dann einmal
`entrypoint: Besitzrechte an /data werden einmalig auf app übergeben ...`.
**Es ist nichts zu tun.** Nur wer statt des Docker-Volumes einen Ordner vom Host
einbindet, muss ihm einmal den passenden Besitzer geben:
`chown -R 10001:10001 <ordner>`.

---

## 8. Fehlerbehebung

| Problem | Lösung |
|---|---|
| Port 5050/5443 belegt | In der `.env` `HTTP_PORT`/`HTTPS_PORT` ändern, `docker compose up -d` |
| `docker compose ps` zeigt `unhealthy` | `docker compose logs dispatcher --tail 50` — häufigste Ursache: beschädigtes Volume oder voller Datenträger |
| AI-Test schlägt fehl (LM Studio) | LM Studio: „Serve on Local Network" aktivieren; vom Host testen: `curl http://localhost:1234/v1/models` |
| Login gesperrt („Zu viele Fehlversuche") | 5 Minuten warten — oder `docker compose restart dispatcher` (setzt die Sperren zurück) |
| Admin-Passwort vergessen | Siehe Kasten unten |
| Browser warnt vor Zertifikat | Erwartet bei `tls internal` — Ausnahme bestätigen oder Caddy-Root-CA verteilen (Abschnitt 5) |
| Alle Sessions nach Neustart weg | Nur wenn das Volume gelöscht wurde — `SECRET_KEY` in der `.env` setzen macht den Schlüssel unabhängig vom Volume |

**Admin-Passwort zurücksetzen** (direkt in der Datenbank, Benutzername ggf. anpassen):

```bash
docker compose exec dispatcher python3 -c "
from werkzeug.security import generate_password_hash
import db
with db.get_conn() as c:
    c.execute(\"UPDATE users SET password_hash=?, must_change_password=1 WHERE username='admin'\",
              (generate_password_hash('Neustart123'),))
    c.commit()
print('Passwort: Neustart123 (Wechsel wird beim Login erzwungen)')"
```

---

## 9. Sicherheit — Kurzüberblick

- Session-Cookie-Login (HttpOnly, SameSite=Lax), Passwörter gehasht
  (werkzeug/scrypt mit Salt)
- Schreibende Anfragen aus dem Browser nur von der eigenen Adresse (Herkunftsprüfung
  gegen gefälschte Anfragen, auch von Nachbar-Subdomains); Content Security Policy
  ohne Inline-Skripte
- Login-Lockout: 5 Fehlversuche → 5 Minuten Sperre
- Erzwungener Passwortwechsel bei Start- und zurückgesetzten Passwörtern (serverseitig)
- Ingest-API nur mit API-Key (SHA-256-gehasht gespeichert, Klartext nur einmal sichtbar)
- Board-/Admin-Oberflächen werden nur an angemeldete Benutzer ausgeliefert
- Excel-Exporte mit Formula-Injection-Schutz (Zellwerte mit führendem `=`
  werden nie als Formel gespeichert)
- Abhängigkeiten in `requirements.txt` versionsgepinnt (reproduzierbare Builds)
- Die Anwendung läuft im Container als unprivilegierter Benutzer (UID 10001),
  nicht als root; der Programmcode im Container ist für sie nur lesbar
- Empfehlung fürs Firmennetz: HTTPS (Port 5443) verwenden; HTTP nur, wenn
  das LAN als vertrauenswürdig gilt. Die nächtlichen Backups im Volume
  enthalten die komplette Datenbank (inkl. AI-/HubSpot-Token) — Kopien
  entsprechend schützen.
- **`SESSION_COOKIE_SECURE=1`** in der `.env` setzen, sobald die App
  ausschließlich über https erreichbar ist (Reverse-Proxy, Cloudflare Tunnel).
  Das Session-Cookie wird dann nie über eine unverschlüsselte Verbindung
  gesendet. Standard ist `0`, weil ein Secure-Cookie beim Zugriff über
  `http://<host>:5050` gar nicht erst ankäme — **niemand könnte sich anmelden**.
  Wer parallel http und https anbietet, lässt den Schalter auf `0`.
  Mit dem Schalter sendet die App zusätzlich HSTS (Browser gehen für ein Jahr nur
  noch per https auf diese Adresse). **`docker-compose.prod.yml`** (Cloudflare
  Tunnel, nur https) setzt ihn seit v2.207 standardmäßig auf `1`.
- **Öffentlicher Betrieb:** zusätzlich `TRUSTED_HOSTS` auf die öffentliche Adresse
  setzen (z. B. `dispatch.deinedomain.de`) — Anfragen mit anderem Hostnamen werden
  dann abgewiesen.
- **Optionale Härtung (alle standardmäßig aus bzw. wie bisher):**
  `TRUSTED_PROXIES` (kommagetrennte IPs/CIDRs der vorgeschalteten Proxys; nur
  deren `X-Forwarded-For` wird für Anmelde-Sperren und Login-Historie
  geglaubt), `TRUSTED_HOSTS` (erlaubte Hostnamen; leer = keine Prüfung),
  `MAX_REQUEST_MB` (globale Obergrenze je Anfrage, Standard 16; Rücksicherung
  und Excel-Import haben eigene, höhere Grenzen).
- **Lizenz:** Plan and Dispatch AI steht unter der AGPL-3.0 (oder später), siehe
  `LICENSE` und `LICENSE-AND-NOTICES.de.md`. Wenn Sie die Software ändern und
  andere sie über das Netzwerk nutzen, tragen Sie in der `.env` unter
  `SOURCE_CODE_URL` die Adresse Ihres Quellcodes ein. Sie erscheint unter
  „Über diese App“. Für die unveränderte Fassung bleibt der Eintrag leer.

---

*Fragen und Fehlerberichte: siehe `CONTRIBUTING.md` im Release-Paket.
Sicherheitslücken bitte nicht öffentlich melden, sondern an info@dispatcher-ai.de.*
