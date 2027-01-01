# Plan & Dispatch — Outlook-Add-in-Schnittstelle

**Stand: Dispatcher v2.135 · Add-in v1.3.0** · Serververtrag für das Outlook-Add-in. Die
Anforderungen an das Add-in selbst stehen in `docs/OUTLOOK_ADDIN_REQUIREMENTS.md`.

## Ziel

Aus Outlook heraus entsteht **eine Aufgabe je Vorgang, nicht je Mail**:

1. Eine geöffnete E-Mail wird per Klick zur Aufgabe — direkt in der Spalte des
   angemeldeten Mitarbeiters oder im Eingang.
2. Gehört die Mail zu einer bestehenden Aufgabe (Ticketnummer im Betreff, gleicher
   Mail-Verlauf), wird sie dort **als Kommentar angehängt** statt eine neue Aufgabe zu
   erzeugen. Eine erledigte Aufgabe wird dabei wieder geöffnet.
3. Der **Kunde** wird auch bei Weiterleitungen, gesendeten Mails und Freemailern erkannt —
   über Originalabsender, Empfänger, Kundennummer und Kundennamen im Text.
4. Stammdaten ändern sich **nicht still**: Domain-Lernen trifft nie die eigene Firma,
   Lieferanten oder mehrdeutige Domains; jede Änderung ist im Kundenstamm protokolliert.
5. Das Add-in zeigt beim Öffnen, was der Dispatcher über die Mail schon weiß, und
   verlinkt die Aufgabe im Board.
6. Sicherheit auf dem Niveau der Web-Anmeldung: Tokens laufen ab, Passwortwechsel meldet
   die Add-in-Geräte ab, Sichtbarkeitsrechte gelten auch hier.

| Endpunkt | Zweck |
|---|---|
| `POST /api/outlook/login` | Benutzername + Passwort gegen ein persönliches Token tauschen |
| `GET /api/outlook/me` | Identität + Serverzustand (Verbindungstest) |
| `POST /api/outlook/lookup` | **Was weiß der Dispatcher über diese Mail?** (liest nur) |
| `POST /api/outlook/email` | **E-Mail als Aufgabe anlegen oder an eine Aufgabe anhängen** |
| `POST /api/outlook/logout` | Token widerrufen |

Alles JSON, UTF-8. Der Basis-URL ist die Dispatcher-Adresse, z.B.
`https://dispatcher.example.com`. Anfragen über **2 MB** werden mit **413** abgewiesen.

---

## Voraussetzungen

1. **Admin-Bereich → Schnittstellen → 4 · Outlook-Add-in → „Schnittstelle aktiv"** —
   solange der Schalter aus ist, antworten `login`, `lookup` und `email` mit **403**.
2. **Gültiges TLS-Zertifikat.** Outlook lädt Add-ins nur über HTTPS und akzeptiert keine
   selbstsignierten Zertifikate. Das `tls internal` aus dem `Caddyfile` reicht dafür
   **nicht** — es braucht die öffentliche Domain bzw. ein echtes Zertifikat.
3. **Benutzerkonten** im Dispatcher. Für „Aufgabe für mich" muss dem Benutzer unter
   Admin → Benutzer ein **Mitarbeiter** zugeordnet sein (`employee_role`); sonst
   antwortet `email` mit 400 und die Aufgabe muss in den Eingang.
4. **Eigene Domains** bekannt machen — über die E-Mail-Adressen der Mitarbeiter oder das
   Feld „Eigene Domains" im Admin-Bereich. Ohne sie lassen sich weitergeleitete Mails
   nicht von Kundenmails unterscheiden.

---

## Authentifizierung

Bewusst **kein Session-Cookie**: der Aufgabenbereich läuft als eingebetteter Rahmen in
Outlook, dort werden Cookies mit `SameSite=Lax` nicht mitgeschickt. Stattdessen tauscht
das Add-in die Zugangsdaten **einmalig** gegen ein Token und schickt es danach bei jedem
Aufruf mit:

```
Authorization: Bearer <token>
```

Eigenschaften des Tokens:

- hängt an **genau einem Benutzer** — daraus ergibt sich die Zielspalte bei `assign=me`
  und die Sichtbarkeit (Teams/Standorte, Fremdeinträge wie im Web)
- **läuft nach 90 Tagen ohne Nutzung ab** (401 mit `"expired": true`); jede Nutzung
  verlängert es
- wird **entwertet** bei Passwortwechsel (auch dem eigenen), Passwort-Reset durch den
  Admin, Löschen des Benutzers und Widerruf im Admin-Bereich
- **ein Gerät = ein Token**: meldet sich dasselbe `device` erneut an, ersetzt das neue
  Token das alte. Schickt das Add-in beim Login ein noch gespeichertes Token als
  `Authorization`-Kopf mit, wird auch dieses widerrufen
- der Klartext wird **nur in der Login-Antwort** ausgeliefert; gespeichert ist nur ein
  SHA-256-Hash

### `POST /api/outlook/login`

```jsonc
{ "username": "rmuenz", "password": "…", "device": "Outlook – Windows" }
```

`device` ist frei wählbar (max 100 Zeichen) und erscheint in der Geräteliste im
Admin-Bereich; fehlt es, wird `Outlook` verwendet.

**201** →

```jsonc
{
  "token":           "A6fNu34ocFzQnnUWoGaqQe3pwoX-3TlIXWoII-CCoUU",
  "username":        "rmuenz",
  "employee_role":   "ma01",          // interner Schlüssel der Board-Spalte
  "employee_name":   "René Münz",     // Anzeigename für den Button „Aufgabe für mich"
  "has_employee":    true,            // false ⇒ „Aufgabe für mich" ausgrauen
  "version":         "2.135",
  "token_idle_days": 90
}
```

Der Login nutzt dieselbe Absicherung wie die Web-Anmeldung: **5 Fehlversuche** je
(Benutzer, Client-IP) sperren dieses Paar für **5 Minuten**, **20 Fehlversuche** von einer
IP über beliebige Benutzernamen sperren die IP (429). Die Client-IP kommt aus
`X-Forwarded-For`, aber nur, wenn die Anfrage von einem internen Proxy (Caddy,
cloudflared) kommt — sonst ließe sich die Sperre durch einen gefälschten Kopf umgehen
bzw. auf fremde Konten lenken. Jeder Versuch landet in der Login-Historie (Admin →
Benutzer), erkennbar am User-Agent `Outlook-Add-in (<device>)`.

### `GET /api/outlook/me`

**200** → dieselben Identitätsfelder wie oben (ohne `token`), zusätzlich:

```jsonc
{ "enabled": true, "token_expires_at": "2026-12-29T10:12:00",
  "features": ["lookup", "attach", "task_url", "order_import"] }
```

`features` nennt, was der Server kann — ein Add-in kann damit gegen ältere Server
abfallen, statt auf 404 zu laufen. `order_import` steht nur da, wenn der angemeldete Benutzer
„Auftrag einlesen“ darf (Admin, Planer oder Projekt-Owner).

### `POST /api/outlook/logout`

Widerruft das mitgeschickte Token. **200** → `{"ok": true}`.

---

## Mail-Felder (gemeinsam für `lookup` und `email`)

| Feld | Pflicht | Typ | Beschreibung |
|---|---|---|---|
| `message_id` | **ja** (`email`) | String | Internet-Message-ID der Mail (`item.internetMessageId`). Dubletten-Schlüssel. Max. 512 Zeichen. |
| `conversation_id` | nein | String | Verlaufs-ID (`item.conversationId`). Findet Folgemails desselben Vorgangs. |
| `subject` | nein | String | Betreff → Aufgabentitel. Leer ⇒ `(ohne Betreff)`. |
| `body_text` | nein | String | **Klartext** der Mail → Beschreibung bzw. Kommentar. |
| `from_addr` | nein | String | Absenderadresse. |
| `from_name` | nein | String | Anzeigename des Absenders. |
| `to` | nein | Liste | Empfänger — Strings oder Objekte `{"name": "…", "address": "…"}` (Alias `email` statt `address` wird akzeptiert). Max. 20 im Kopfblock, weitere als „(+N weitere)". |
| `cc` | nein | Liste | wie `to`. |
| `received_at` | nein | String | Empfangszeitpunkt als ISO-Zeitstempel, am besten mit Zeitversatz. Wird als `TT.MM.JJJJ HH:MM` in Ortszeit in den Kopfblock geschrieben; nicht lesbare Werte bleiben roh stehen. |
| `client_version` | nein | String | Version des Add-ins (nur informativ). |

Typprüfung: die Textfelder müssen Strings sein, `to`/`cc` Listen aus Strings oder
Objekten — sonst **400**. Unbekannte zusätzliche Felder werden ignoriert.

### Feld-Längen (serverseitige Kappung)

| Feld | Max. Länge |
|---|---|
| `subject` | 300 |
| `body_text` (inkl. Kopfblock) | 20000 — gekappt mit dem Hinweis „[… gekürzt — vollständiger Text in Outlook]" |
| `from_addr`, `from_name`, `received_at` | je 200 |
| Empfängerzeile (An/Cc) | je 400 |
| `message_id`, `conversation_id` | je 512 |

---

## `POST /api/outlook/lookup` — was weiß der Dispatcher schon?

Liest nur, schreibt nichts. Das Add-in ruft den Endpunkt beim Öffnen einer Mail auf.

**200** →

```jsonc
{
  "existing": {                       // genau diese Mail wurde schon übernommen — sonst null
    "task_id":   "997fd57e-…",
    "ticket_id": "SV-1042",
    "visible":   true,
    "title":     "Rechnungslauf bricht ab",
    "customer":  "Acme AG",
    "status":    "In Bearbeitung",
    "role":      "ma01",
    "role_name": "René Münz",
    "archived":  false,
    "task_url":  "https://dispatcher.example.com/?task=997fd57e-…",
    "kind":      "task"               // task = als Aufgabe, comment = als Kommentar angehängt
  },
  "related": {                        // Aufgabe, zu der die Mail vermutlich gehört — sonst null
    "…": "dieselben Felder wie existing",
    "reason": "ticket"                // ticket = Ticketnummer im Betreff/Text, conversation = Verlauf
  },
  "customer": {                       // Kunde, der bei einer Neuanlage erkannt würde (ohne AI)
    "name": "Acme AG", "method": "domain", "source": "from", "domain": "acme-intern.de"
  }
}
```

**Sichtbarkeit:** liegt eine gefundene Aufgabe außerhalb der Sichtbarkeit des
angemeldeten Benutzers, kommen nur `ticket_id` und `"visible": false` zurück (`task_id`
leer) — der Benutzer erfährt, *dass* es die Aufgabe gibt, aber nicht, was drinsteht.

**Ticketnummer:** gesucht wird erst im Betreff, dann in den ersten 4000 Zeichen des Texts
(im zitierten Verlauf stehen oft fremde Nummern). Erkannt werden das kanonische Format
`#ID.000.000.000#`, beschriftete Nummern („Ticket 4711") und — bei aktivem internem
Nummernkreis mit Präfix — Nummern dieses Kreises (`SV-1042`). Unteraufgaben zählen nicht.

---

## `POST /api/outlook/email` — anlegen oder anhängen

Zusätzlich zu den Mail-Feldern:

| Feld | Typ | Beschreibung |
|---|---|---|
| `assign` | String | `me` = Spalte des angemeldeten Mitarbeiters, `inbox` = Eingang. Default `inbox`. |
| `attach_to` | String | Aufgaben-ID. **Gesetzt ⇒ die Mail wird als Kommentar an diese Aufgabe gehängt**, `assign` wird ignoriert. |

Ohne `attach_to` verhält sich der Endpunkt wie in v2.109 (ältere Add-ins bleiben
kompatibel).

### Neue Aufgabe — was im Board entsteht

- **Titel** = Betreff, **bereinigt** um Antwort-/Weiterleitungs-Präfixe (`AW:`, `WG:`,
  `RE:`, `FW:`, `Fwd:`, `TR:`, `SV:`, `VS:` …, auch mehrfach) und Kennzeichnungen wie
  `[EXTERN]`/`[EXTERNAL]`.
- **Beschreibung** = Kopfblock + Klartext + Ansprechpartner-Zeile:

  ```
  [E-Mail aus Outlook]
  Von: Martin Müller <m.mueller@acme-intern.de>
  An: Support <support@meinefirma.de>
  Datum: 11.08.2026 09:14

  Guten Tag,
  seit heute bricht der Rechnungslauf ab.

  Ansprechpartner: Martin Müller <m.mueller@acme-intern.de>
  ```

- **Status** `Neu`, **Priorität** `Mittel`, **Herkunft** `created_via = outlook`,
  `created_by` = Benutzername.
- **Ticketnummer** nur, wenn der interne Nummernkreis aktiv ist (Admin → System).
- **Aktivitätsprotokoll**: „Aufgabe erstellt (Outlook: <Absender>)", bei `assign=me`
  „Zugewiesen an → <Mitarbeiter>", bei erkanntem Kunden „Kunde aus <Weg> → <Kunde>".
- **Keine** Titel-Rechtschreibkorrektur — Betreffzeilen sind Fremdtext (gleiche Linie wie
  ERP- und HubSpot-Anbindung).
- Ist „Sofort per AI klassifizieren" an, läuft die Klassifizierung **nach** dem
  AI-Rückfall der Kundenerkennung — so sieht sie den Kunden schon.

### Anhängen an eine bestehende Aufgabe (`attach_to`)

- Kommentar mit Kopfblock `[E-Mail aus Outlook angehängt]`, Betreff, Von/An/Cc/Datum und
  Klartext; Autor = angemeldeter Benutzer. Aktivität „E-Mail angehängt (Outlook: …)".
- Eine **erledigte** Aufgabe geht zurück auf `In Bearbeitung`, eine **archivierte** zurück
  ins Board — beides wird protokolliert. Eine neue Mail heißt: der Kunde hat sich erneut
  gemeldet. **Ausnahme:** Bei einem Konto mit „Nur lesen“ bleiben Status und Archiv
  unverändert (`reopened`/`unarchived` = `false`).
- Die Mail wird mit `kind = comment` als Herkunft gespeichert; ein zweites Anhängen
  derselben Mail liefert eine Dublette.
- Aufgabe nicht vorhanden oder nicht sichtbar → **404**.

### Kundenerkennung

**Welche Adresse zählt:**

1. der **Absender**, wenn er extern ist;
2. bei internem Absender (Weiterleitung) der **Originalabsender** aus dem ersten
   „Von:/From:"-Kopf im Text mit externer Adresse;
3. sonst die erste externe Adresse in **An/Cc** (die Mail wurde selbst gesendet).

Intern sind die Domains der Mitarbeiter-Adressen und die Liste „Eigene Domains".

**Stufen** (die erste mit Treffer gewinnt):

| `match_method` | Weg |
|---|---|
| `ticket` | Die Mail gehört zu einer bestehenden Aufgabe → deren Kunde |
| `domain` | Gepflegte Domain am Kunden (Stammdaten → Kunden), Subdomains greifen mit |
| `number` | Beschriftete Kundennummer im Betreff/Text („Kd.-Nr. 10042", „Kundennummer: …") |
| `text` | Kundenname steht in Betreff, Absendername oder Text — nur bei genau einem Treffer. Bei Namen aus mindestens zwei Wörtern darf die Rechtsform (GmbH, AG …) fehlen; eine andere Rechtsform zählt nicht |
| `heuristic` | Namensähnlichkeit zwischen Domain und Kundenname, nur bei eindeutigem Treffer |
| `ai` | AI-Rückfall im Hintergrund (Antwort kommt vorher; `customer_pending: true`) |
| `none` | kein Treffer — Zuordnung im Board |

Die Domain-Stufen (`domain`, `heuristic`, `ai`) entfallen für **gesperrte**
(Freemailer, Lieferanten, Partner), **eigene** und **mehrdeutige** Domains.
`number` und `text` greifen trotzdem — so bekommen auch Gmail-Kunden einen Kunden, wenn
ihre Kundennummer oder ihr Firmenname in der Mail steht. Die AI-Stufe fragt nicht, wenn
bei mehr als 60 Kunden kein einziger Kandidat zur Domain passt (eine alphabetische
Zufallsliste wäre schlechter als keine Antwort). Ein AI-Fehler wird als Aktivität
„AI-Kundenzuordnung fehlgeschlagen" an der Aufgabe vermerkt.

### Domain-Lernen

Setzt jemand im Board den Kunden einer Outlook-Aufgabe von Hand, lernt der Dispatcher die
Domain der **zählenden** Adresse (s.o.) — abgesichert:

- **Nie** für gesperrte, eigene oder mehrdeutige Domains.
- Die **erste** Zuordnung merkt nur vor (Aktivität „… vorgemerkt"). **Gelernt** wird erst,
  wenn eine **zweite Aufgabe** mit derselben Domain demselben Kunden zugeordnet wird.
- Hängt die Domain an einem **dritten** Kunden, bleibt sie dort.
- Zeigen Korrekturen innerhalb von **90 Tagen** auf **verschiedene** Kunden (aus
  verschiedenen Aufgaben), wird die Domain als **mehrdeutig** gesperrt und beim bisherigen
  Kunden entfernt — statt zwischen Kunden hin- und herzuspringen (Systemhaus, Konzern).
- Jeder Schritt — vorgemerkt, gelernt, umgehängt, entfernt, mehrdeutig, von Hand
  gepflegt — steht im **Domain-Verlauf** des Kunden (Stammdaten → Kunden → „Domain-Verlauf",
  `GET /api/customers/<id>/domain-events`).

### Dubletten

`message_id` ist der Schlüssel; Prüfen und Anlegen sind unteilbar (auch zwei
gleichzeitige Klicks oder zwei Kollegen mit derselben Mail in CC ergeben genau eine
Aufgabe). Wurde dieselbe Mail schon übernommen, antwortet der Server mit **200** und
`"duplicate": true` samt der vorhandenen Aufgabe — gefiltert nach Sichtbarkeit wie bei
`lookup`.

### Antwort

**201** (neu angelegt):

```jsonc
{
  "duplicate":        false,
  "attached":         false,
  "task_id":          "997fd57e-618a-47a4-951c-aeb323650328",
  "ticket_id":        "",
  "title":            "Rechnungslauf bricht ab",
  "customer":         "Acme AG",           // leer = (noch) nicht erkannt
  "customer_matched": true,
  "customer_pending": false,               // true = AI-Rückfall läuft noch
  "match_method":     "domain",
  "match_source":     "from",              // from | forwarded | recipient
  "role":             "ma01",
  "role_name":        "René Münz",
  "task_url":         "https://dispatcher.example.com/?task=997fd57e-…",
  "related":          null                 // wie bei lookup, falls die Mail zu einer Aufgabe passt
}
```

**201** (angehängt, `attach_to`): `{"duplicate": false, "attached": true, "reopened":
true|false, "unarchived": true|false, …}` + die Aufgabenfelder wie bei `lookup`.

**200** (Dublette): `{"duplicate": true, "attached": <war Kommentar>, …}` + die
Aufgabenfelder wie bei `lookup`, dazu `customer_matched`/`match_method`.

`task_url` ist leer, solange keine öffentliche Adresse hinterlegt ist. Der Link öffnet
im Board den Aufgabendialog; ohne Anmeldung führt er über die Anmeldeseite dorthin.

### Fehler-Responses

| Status | Body | Ursache |
|---|---|---|
| 400 | `{"error":"Ungültiges oder fehlendes JSON"}` | Body kein JSON-Objekt |
| 400 | `{"error":"<feld> muss ein Text sein"}` | Typfehler in einem Textfeld |
| 400 | `{"error":"<feld> muss eine Liste von Adressen sein"}` | `to`/`cc` keine Liste |
| 400 | `{"error":"attach_to muss eine Aufgaben-ID sein"}` | Typfehler |
| 400 | `{"error":"message_id fehlt"}` | Pflichtfeld leer (`email`) |
| 400 | `{"error":"assign muss 'me' oder 'inbox' sein"}` | ungültiger Wert |
| 400 | `{"error":"Deinem Benutzer ist kein Mitarbeiter zugeordnet — …"}` | `assign=me` ohne `employee_role` |
| 400 | `{"error":"Der zugeordnete Mitarbeiter „…" existiert nicht mehr — …"}` | `employee_role` zeigt ins Leere |
| 401 | `{"error":"Nicht angemeldet — bitte im Add-in neu anmelden"}` | Token fehlt, ungültig oder widerrufen |
| 401 | `{"error":"Anmeldung abgelaufen — bitte im Add-in neu anmelden","expired":true}` | 90 Tage ungenutzt |
| 401 | `{"error":"Benutzername oder Passwort falsch"}` | nur bei `login` |
| 403 | `{"error":"Die Outlook-Schnittstelle ist deaktiviert …"}` | Schalter im Admin-Bereich aus |
| 403 | `{"error":"Bitte zuerst im Browser anmelden und das Passwort ändern."}` | offener Passwortzwang (nur bei `login`) |
| 403 | `{"error":"Ihr Konto hat nur Leserechte","code":"read_only"}` | Benutzer mit „Nur lesen“ legt neue Aufgabe an (`email` ohne `attach_to`; Anhängen bleibt erlaubt, seit v2.162) |
| 404 | `{"error":"Aufgabe nicht gefunden"}` | `attach_to` unbekannt oder nicht sichtbar |
| 409 | `{"error":"Die E-Mail wird gerade schon übernommen"}` | seltener Wettlauf, erneut versuchen |
| 413 | `{"error":"Die E-Mail ist zu groß (max. 2 MB)"}` | Anfrage über 2 MB |
| 429 | `{"error":"Zu viele Fehlversuche — bitte N Sekunden warten"}` | Login-Sperre |

---

## `POST /api/outlook/order-import` — Auftrag einlesen

Legt eine E-Mail **mit ihren Anlagen** in den offenen Entwurf „Auftrag einlesen“ des Benutzers. Weitere
Aufrufe sammeln sich im selben Entwurf, bis er im Browser ausgewertet oder verworfen wird (längstens
24 Stunden, danach beginnt ein neuer). Es entsteht keine Aufgabe; geprüft und bestätigt wird im Browser.

Body: die [Mail-Felder](#mail-felder-gemeinsam-für-lookup-und-email) (keines davon Pflicht), dazu:

| Feld | Typ | Beschreibung |
|---|---|---|
| `attachments` | Liste | `{"name": "Angebot.pdf", "content_base64": "…"}`, höchstens 50. Der Typ wird am Inhalt erkannt. |

Grenzen: 20 MB je Datei, 60 MB je Entwurf. Dieselbe Datei ein zweites Mal geschickt wird nicht doppelt abgelegt.

```jsonc
{ "import_id": "…",
  "files": [ { "name": "Auftrag.eml", "size": 4096, "error": "" },
             { "name": "Scan.pdf", "size": 81234, "error": "no_text" } ],
  "problems": [ "Film.mp4: zu groß (höchstens 20 MB je Datei)." ],
  "url": "https://board.example.com/?order=…" }
```

`error` je Datei: `encrypted`, `no_text`, `unsupported`, `old_office`, `damaged`, `too_large`, `limit` oder leer.
`url` öffnet den Entwurf im Browser (leer, solange keine öffentliche Adresse hinterlegt ist).
**403** ohne das Recht, **400** bei ungültigem Base64, **413** über der Grenze.

---

## Auslieferung des Add-ins

Der Dispatcher liefert den Aufgabenbereich selbst aus:

```
https://<host>/outlook-addin/taskpane.html
```

Damit laufen Add-in und API auf **derselben Origin** — kein CORS. Seit Add-in v1.3.0 gibt
es deshalb auch kein Server-Feld mehr in der Anmeldemaske: der Server ist immer die
eigene Herkunft. Für diesen Pfad ersetzt der Server die sonst globale Sperre
`X-Frame-Options: DENY` durch `Content-Security-Policy: frame-ancestors` mit den
Microsoft-Hosts; ohne das könnte Outlook den Aufgabenbereich nicht einbetten.

Die Dateien liegen im Verzeichnis `outlook-addin/` des Dispatcher-Repos und stammen aus
dem eigenständigen Add-in-Repo (`tools/addin-holen.sh`).

### Unterstützte Outlook-Varianten

Die Installationsdatei ist ein **XML-Manifest** („add-in only manifest“). Eine Datei gilt für
**Outlook für Mac**, **Outlook im Web**, das **neue Outlook für Windows** und das **klassische
Outlook für Windows** (Microsoft-365-Abo oder Kaufversion ab 2021; nötig ist Mailbox 1.8).
Postfach: Microsoft 365 oder Outlook.com. **Nicht** unterstützt: Kaufversionen 2016/2019,
Exchange on-premises und die mobilen Apps (kein Mobil-Formfaktor im Manifest).

Das Unified Manifest (JSON/ZIP) wird bewusst nicht mehr genutzt: Es läuft weder in Outlook
für Mac noch mit privaten Microsoft-Konten.

### Installationsdatei — eine XML-Datei je Installation

Microsoft verlangt im Manifest eine **absolute HTTPS-Adresse** für den Aufgabenbereich. Jede
Installation hat eine andere Adresse, also gibt es eine Datei je Installation — erzeugt im
Admin-Bereich:

1. Admin-Bereich → Schnittstellen → **4 · Outlook-Add-in**
2. **Öffentliche Adresse** eintragen (leer ⇒ Vorschlag aus der Adresszeile, sofern https)
3. **Installationsdatei herunterladen (XML)** — speichert zugleich die Adresse
4. Für alle: im **Microsoft 365 Admin Center → Einstellungen → Integrierte Apps** hochladen
   und Benutzern/Gruppen zuweisen (bis zu 72 h). Für Einzelne: über
   `https://aka.ms/olksideload` selbst hinzufügen („Aus Datei hinzufügen“)

Oberfläche, Texte und Symbole lädt Outlook zur Laufzeit vom Dispatcher — **Updates am
Aufgabenbereich kommen deshalb ohne Neuverteilung an**.

> Stand Dezember 2026: Das Manifest besteht Microsofts Prüfdienst. Die Verteilung über das
> Admin Center ist mit der XML-Datei noch nicht in einer echten Firmenumgebung erprobt.

**Paketversion:** Build-Version des Add-ins + Revision dieser Installation, dreiteilig wie
vom Manifest-Schema verlangt: Build `1.3.0` mit Revision 2 → `1.3.2`, Build `1.3.1` mit
Revision 2 → `1.3.102`. Die Revision (`outlook_manifest_rev`) **steigt automatisch bei
jeder Adressänderung** — die neue Datei wird im Admin Center damit als Update angenommen.
Bleibt der Platzhalter `dispatcher.example.com` an einer unbekannten Stelle der Vorlage
stehen, bricht der Download mit einer Meldung ab statt eine kaputte Datei auszuliefern.

`GET /outlook-addin/manifest.xml` liefert dieselbe angepasste Fassung; ohne hinterlegte
Adresse **404**.

Admin-Endpunkte (Session-Auth, **admin-only**):

| Endpunkt | Zweck |
|---|---|
| `GET\|PUT /api/admin/outlook-settings` | Schalter, Adresse, Domainlisten; GET zusätzlich `addin_available`, `addin_version`, `manifest_version`, `employee_domains` |
| `GET /api/admin/outlook-addin-package` | XML-Manifest (400 ohne Adresse, 404 ohne Build) |
| `GET /api/admin/outlook-stats` | Übernahmen der letzten 30 Tage je Art (`kinds`) und Zuordnungsweg (`methods`) |
| `GET /api/admin/client-tokens` | Geräteliste inkl. `expires_at` |
| `DELETE /api/admin/client-tokens/<id>` | ein Gerät widerrufen |
| `DELETE /api/admin/client-tokens/user/<user_id>` | alle Geräte eines Benutzers widerrufen |

---

## curl-Beispiele

```bash
BASE=https://dispatcher.example.com

# 1 · Anmelden
TOKEN=$(curl -s -X POST $BASE/api/outlook/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"rmuenz","password":"…","device":"Testgerät"}' | jq -r .token)

# 2 · Was weiß der Dispatcher über die Mail?
curl -s -X POST $BASE/api/outlook/lookup \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"message_id":"<def@acme-intern.de>","conversation_id":"AAQk…",
       "subject":"AW: Rechnungslauf bricht ab #ID.000.004.711#","from_addr":"m.mueller@acme-intern.de"}'

# 3a · Neue Aufgabe (für mich)
curl -s -X POST $BASE/api/outlook/email \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"message_id":"<abc@acme-intern.de>","conversation_id":"AAQk…",
       "subject":"Rechnungslauf bricht ab","body_text":"Guten Tag, …",
       "from_addr":"m.mueller@acme-intern.de","from_name":"Martin Müller","assign":"me"}'

# 3b · An die gefundene Aufgabe anhängen
curl -s -X POST $BASE/api/outlook/email \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"message_id":"<def@acme-intern.de>","subject":"AW: Rechnungslauf bricht ab",
       "body_text":"Danke, läuft wieder.","from_addr":"m.mueller@acme-intern.de",
       "attach_to":"997fd57e-618a-47a4-951c-aeb323650328"}'

# 4 · Abmelden
curl -s -X POST $BASE/api/outlook/logout -H "Authorization: Bearer $TOKEN"
```

---

## Bewusst nicht umgesetzt

- **Anhänge an einzelnen Aufgaben** (`email`) — Anlagen gibt es nur über `order-import` am Projekt.
- **Antworten aus dem Board** bzw. Rücksprung zur Originalmail.
- **Kundenauswahl im Aufgabenbereich** — Korrekturen passieren im Board.
- **Rückblickendes Anlernen** von Domains aus alten Mails.
- **Anmeldung über Microsoft (SSO/Entra)** — die Anmeldung läuft mit den
  Dispatcher-Zugangsdaten.
- **Konto deaktivieren** ohne Löschen — beim Austritt Benutzer löschen bzw. alle Geräte
  widerrufen.

---

## Änderungsprotokoll

### v2.239 (Januar 2027) — XML statt ZIP

| Änderung | Auswirkung |
|---|---|
| **`GET /api/admin/outlook-addin-package`** liefert ein **XML-Manifest** statt des ZIP. | Läuft auch in Outlook für Mac, mit Outlook.com-Konten und Kaufversionen ab 2021. |
| **Neue Add-in-ID.** | Für Outlook ein eigenes Add-in: das alte ZIP-Paket entfernen, Benutzer melden sich einmal neu an. |
| **`GET /outlook-addin/manifest.xml`** ersetzt `manifest.json` (dort jetzt 404). | Gleiche Regeln: ohne hinterlegte Adresse 404. |
| **Methode `text`** erkennt den Kundennamen auch ohne Rechtsform. | Mehr Treffer, vor allem bei Mails von Freemailern und aus der eigenen Firma. |

### v2.221 (Dezember 2026) — Nur lesen

| Änderung | Auswirkung |
|---|---|
| **Anhängen mit „Nur lesen“** öffnet erledigte und archivierte Aufgaben nicht mehr. | `reopened` und `unarchived` sind dann `false`; der Kommentar wird weiterhin angelegt. |

### v2.186 (Dezember 2026) — Auftrag einlesen

| Änderung | Auswirkung |
|---|---|
| **Neuer Endpunkt `POST /api/outlook/order-import`** — E-Mail samt Anlagen für „Auftrag einlesen“. | Additiv. Das Größenlimit von 2 MB gilt unverändert für `lookup` und `email`. |
| **`features` in `/me`** enthält `order_import`, wenn der Benutzer das Recht hat. | Additiv. |

### v2.135 (Oktober 2026) — Vorgang statt Einzelmail, sichere Kundenerkennung

| Änderung | Auswirkung |
|---|---|
| **Neu `POST /api/outlook/lookup`** — bestehende Aufgabe, vermutlich zugehörige Aufgabe (Ticketnummer/Verlauf), erkannter Kunde. | Additiv. Das Add-in v1.3.0 zeigt damit den Status beim Öffnen. |
| **Neu `attach_to`** in `POST /email` — Mail als Kommentar anhängen, erledigte/archivierte Aufgabe wieder öffnen. | Additiv; ohne das Feld unverändert. |
| **Neu `conversation_id`, `client_version`** als Mail-Felder; **`task_url`**, `attached`, `customer_pending`, `match_source`, `related`, `visible` in den Antworten. | Additiv. |
| **Dubletten-Antwort nach Sichtbarkeit gefiltert** — außerhalb der eigenen Sicht nur Ticketnummer. | Verhaltensänderung für Benutzer mit eingeschränkter Sicht. |
| **Prüfen + Anlegen unteilbar** — keine Doppelaufgabe/kein 500 mehr bei gleichzeitigen Klicks. | Fehlerbehebung. |
| **Typprüfung (400) und Größenlimit 2 MB (413).** | Strenger: ein `to` als String war bisher kein Fehler. |
| **Titel bereinigt** (`AW:/WG:/[EXTERN]` …), Datum in Ortszeit, Kürzungshinweis, „Zugewiesen an"-Aktivität. | Sichtbar im Board. |
| **Kundenerkennung**: Originalabsender bei Weiterleitung, Empfänger bei gesendeter Mail, Kundennummer + Kundenname im Text, Ticketbezug; neue Methoden `ticket`, `number`, `text`. | Mehr Treffer. |
| **Neue Einstellungen** `outlook_internal_domains`, `outlook_ambiguous_domains`; Sperrliste um Freemailer und Hersteller/Partner ergänzt — bei Bestandsinstallationen einmalig hinzugefügt. Eine geleerte Sperrliste bleibt jetzt leer. | Bitte „Eigene Domains" prüfen. |
| **Domain-Lernen abgesichert**: Zwei-Treffer-Regel, Sperre mehrdeutiger Domains, Protokoll (`domain_events`, Domain-Verlauf im Kundenstamm). | Eine einzelne Korrektur ändert keine Stammdaten mehr. |
| **Token**: Ablauf nach 90 Tagen ohne Nutzung, Widerruf beim eigenen Passwortwechsel und beim Neu-Anmelden mit altem Token; `token_expires_at`, `features` in `/me`. | Benutzer melden sich nach langer Pause neu an. |
| **Login-Sperre an der echten Client-IP** + IP-weites Limit (20); Laufzeit bei unbekanntem Benutzer angeglichen. | Fremde können kein Konto mehr aussperren. Gilt auch für die Web-Anmeldung. |
| **Paketversion mit Revision** — steigt bei Adressänderung automatisch. | Admin Center nimmt das neue Paket als Update an. |
| Fehlertext „Ihrem Benutzer …" → „Deinem Benutzer …". | Add-in-Übersetzung kennt beide Fassungen. |

### v2.109 (August 2026) — Installationspaket aus dem Admin-Bereich

| Änderung | Auswirkung |
|---|---|
| **Neue Einstellung `outlook_public_url`** (Admin → Schnittstellen) — die öffentliche Adresse dieser Installation. | Pflicht für Paket und Manifest. Nicht ableitbar: hinter Caddy ohne `ProxyFix` zeigt `request.host_url` auf die interne Adresse. |
| **Neuer Endpunkt `GET /api/admin/outlook-addin-package`** — ZIP mit dem für diese Installation angepassten Manifest. | Der Weg, an das Installationspaket zu kommen. |
| **`GET /outlook-addin/manifest.json`** liefert jetzt die angepasste Fassung statt der Vorlage — ohne hinterlegte Adresse 404. | Verhindert, dass das Manifest mit `dispatcher.example.com` ausgeliefert wird. |
| Add-in-Build (v1.2.0) liegt in `outlook-addin/`, bezogen über `tools/addin-holen.sh`. | Der Aufgabenbereich ist ab jetzt wirklich da — vorher lag dort ein Platzhalter. |

### v2.107 (August 2026) — erste Fassung

| Änderung | Auswirkung |
|---|---|
| Neue Endpunkte `POST /api/outlook/login\|email\|logout`, `GET /api/outlook/me` | Neu — betrifft die ERP-Anbindung (`API_INGEST.md`) nicht. |
| Neue Kundenspalte `email_domains` (Stammdaten → Kunden) | Additiv; `POST\|PUT /api/customers` nimmt das Feld optional entgegen. Fehlt es im Body, bleiben die gepflegten Domains unverändert. |
| Neuer Herkunftswert `created_via = "outlook"` | Erscheint in Admin → Auswertung. `created_via` war schon bisher nicht Teil der Push-API. |
