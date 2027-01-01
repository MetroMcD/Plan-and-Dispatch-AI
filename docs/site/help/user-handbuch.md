# Benutzer-Handbuch

Diese Anleitung erklärt das **Board** und alle Funktionen, die jedem angemeldeten Benutzer zur Verfügung stehen. Für die Einrichtung siehe das [Admin-Handbuch](admin-handbuch.md); zur Funktionsweise der KI siehe [KI-Funktionen](ki-funktionen.md).

> Die Anzeigesprache lässt sich pro Benutzer umschalten (Konto-Menü → *Benutzereinstellungen*). Diese Hilfe zeigt die deutsche Oberfläche. Fachbegriffe sind im [Glossar](glossar.md) erklärt.

**Inhalt**
1. [Anmeldung & Erststart](#1-anmeldung--erststart)
2. [Kopfzeile / Toolbar](#2-kopfzeile--toolbar)
3. [☰ Werkzeuge und Konto](#3--werkzeuge-und-konto)
4. [Der Aufgaben-Dialog (jedes Feld)](#4-der-aufgaben-dialog-jedes-feld)
5. [Aufgabenkarten: Badges & Symbole](#5-aufgabenkarten-badges--symbole)
6. [Zeiterfassung](#6-zeiterfassung)
7. [Weitere Sichten](#7-weitere-sichten)
8. [Stammdaten pflegen](#8-stammdaten-pflegen-sofern-berechtigt)
9. [Outlook-Add-in](#9-outlook-add-in)

---

<!-- help: board.login -->
## 1. Anmeldung & Erststart

![Screenshot: Login-Seite](screenshots/login.png)

Bei der Ersteinrichtung wählst du die Sprache. Sie gilt für die Oberfläche und auch für die KI-Vorlagen (Prompts). Zusätzlich entscheidest du, ob Benutzer unklare Antworten des Hilfe-Assistenten per E-Mail melden dürfen (Standard: nein).

- **Anmelden:** Benutzername + Passwort.
- **Sperre nach Fehlversuchen:** Nach **5** Fehlversuchen wird die Kombination aus Benutzername und Gerät (genauer: dessen IP-Adresse) für **5 Minuten** gesperrt. Zusätzlich sperrt die App das **Konto selbst** nach **10** Fehlversuchen für 5 Minuten — egal von welchem Gerät — und eine IP-Adresse nach 20 Fehlversuchen über alle Benutzernamen hinweg. Während der Sperre meldet die Anmeldung *„Zu viele Fehlversuche — bitte … Sekunden warten“*. Die Zähler verfallen nach 5 ruhigen Minuten; eine erfolgreiche Anmeldung setzt sie für dieses Konto zurück.
- **Passwort vergessen:** Benutzername oder E-Mail-Adresse eintragen und auf **Passwort vergessen?** klicken. Ist bei deinem Konto eine E-Mail-Adresse hinterlegt, kommt ein Link zum Festlegen eines neuen Passworts (einmal und eine Stunde gültig, höchstens 3 je Stunde). Zwei Faktoren bleiben aktiv. Fehlt der Knopf oder kommt keine Mail, bitte einen Administrator um einen neuen Einladungslink per E-Mail (**Einladungslink senden**) oder um ein neues Startpasswort unter Admin → Benutzer. Ein bekanntes Passwort änderst du selbst unter Konto-Menü → *Benutzereinstellungen* → *Passwort ändern*.
- **Einladungslink:** Kommt dein Zugang per E-Mail, öffnet der Link die Seite zum **Passwort festlegen**. Er gilt einmal und 72 Stunden; danach meldest du dich normal an.
- **Zwei Faktoren:** Ist die Zwei-Faktor-Anmeldung aktiv, fragt die Anmeldung nach dem **Code aus der Authenticator-App** (ohne Telefon: ein Wiederherstellungscode). Mit **Dieses Gerät 30 Tage merken** entfällt die Abfrage auf diesem Browser; nach 30 Tagen meldest du dich dort neu an.
- **Passwort ändern (erzwungen):** Wenn ein Administrator dir ein Passwort vergeben hat, erscheint beim ersten Login ein Dialog, der ein eigenes Passwort verlangt. Erst danach kannst du das Board nutzen.
- **Erst-Dialoge:** Beim allerersten Start kann ein Sprachwahl-Dialog (**🌐 Sprache / Language** → *Deutsch* / *English*) und ein Hinweis zur Lizenz erscheinen, den der Administrator einmal zur Kenntnis nimmt. Die Erlaubnis, unklare Antworten zu melden (siehe oben), lässt sich später unter Admin → KI-Einstellungen ändern.
- **Angemeldet bleiben:** Die Anmeldung bleibt 30 Tage gültig (Cookie), sofern du dich nicht abmeldest.

---

<!-- help: board.header -->
## 2. Kopfzeile / Toolbar

Die Kopfzeile enthält Suche, Filter und die Schnellzugriffe. Oben links steht das Logo **„Plan and Dispatch AI"** — es ist der Home-Knopf: Ein Klick auf das Logo bringt dich immer zurück zum Board.

![Screenshot: Kopfzeile / Toolbar](screenshots/board-toolbar.png)

| Element | Beschriftung | Zweck |
|---|---|---|
| Logo (oben links) | Tooltip *Startseite: zurück zum Board* | Home-Knopf: ein Klick führt von überall zurück aufs Board — aus jeder Ansicht und auch aus dem Admin-Bereich. |
| Suchfeld | *Suchen…* | Volltextsuche über Aufgaben­titel. Aktiv ab 3 Zeichen; filtert die Kacheln je Spalte. |
| Filter (Trichter) | Tooltip *Filter* | Öffnet den [Filter-Dialog](#filter-dialog): Status, Team, Sortierung, Projekt. Weicht ein Filter vom Standard ab, ist das Symbol markiert; der Tooltip nennt die gesetzten Filter. |
| Filter löschen | Tooltip *Filter löschen* | Setzt Suche, Kundensuche und alle Filter des Dialogs auf den Standard zurück. |
| Kundensuche | *Kunde suchen…* | Filtert das Board auf einen Kunden. Eigenes Vorschlags-Dropdown (Teilstring, mit Pfeiltasten + Enter bedienbar). |
| ＋ (rund, links neben „Board“) | Tooltip *Neue Aufgabe* | Legt eine neue Aufgabe an (leerer Aufgaben-Dialog). |
| Ansichten-Umschalter | aktive Ansicht beschriftet, übrige mit Tooltip | Wechselt zwischen **Board**, [Meine Aufgaben](#meine-aufgaben), [Auslastung](#auslastung), [Projektplan](#projektplan), [Soll/Ist-Vergleich](#sollist-vergleich) und **Portfolio** (nur mit dem Recht *Portfolio-Übersicht*). Die aktive Ansicht ist hell hinterlegt und beschriftet. Sie steht auch in der Adresse (z. B. `/#auslastung`): Zurück-Taste und Neuladen behalten die Ansicht, und solche Links lassen sich weitergeben. |
| Auto-Verteilung | Tooltip *Auto-Verteilung: Eingang verteilen* | Bereitet Aufgaben aus dem **Eingang** per KI auf und verteilt sie ggf. auf Mitarbeiter. Siehe [KI-Funktionen](ki-funktionen.md#2-wie-eine-aufgabe-verteilt-wird-dispatch). |
| 🔔 Glocke | Tooltip *Meldungen* | Sammelt Meldungen zu Planungen der Auto-Verteilung, im Hintergrund angelegten Aufgaben, Zuweisungen, Budget und Zieltermin. Details: [Glocke (Meldungen)](#glocke-meldungen). |
| ☰ | Tooltip *Werkzeuge* | Öffnet das [Werkzeugmenü](#3--werkzeuge-und-konto). |
| Initialen bzw. Profilbild (rund) | Tooltip *Konto* | Öffnet das [Konto-Menü](#konto-menü): Benutzereinstellungen, Hilfe (Hilfe-Assistent), Tastenkürzel & Legende, Über diese App, Admin-Bereich (nur Admins), Abmelden. |

<!-- help: board.bell -->
### Glocke (Meldungen)

![Screenshot: Glocke mit Meldungen](screenshots/glocke.png)

Die 🔔 Glocke in der Kopfzeile (Tooltip *Meldungen*) sammelt alles, was im Hintergrund für dich passiert ist:

- **Planungen der Auto-Verteilung** stehen oben: mit Fortschritt, solange die KI arbeitet, danach als „Planung bereit — prüfen & bestätigen". Der Zähler geht an, ein Klick öffnet die Bestätigungsmaske, und erst das Öffnen setzt ihn zurück; das ✕ verwirft die Planung (siehe [KI-Funktionen](ki-funktionen.md#2-wie-eine-aufgabe-verteilt-wird-dispatch)). Bricht ein Lauf ab, steht dort rot **Auto-Verteilung abgebrochen**; ein Klick öffnet die Maske mit dem Hinweis *„Der Lauf wurde abgebrochen (…). Bereits befüllte Felder bleiben erhalten.“*, das ✕ nimmt den Eintrag aus der Liste.
- **Im Hintergrund angelegte Aufgaben:** die letzten 20 Aufgaben, die du über **Aufgabe erzeugen & schließen** hast anlegen lassen (höchstens 7 Tage alt, nur deine eigenen). Je Zeile stehen **Aufgabentitel, Kundenname und Zuständigkeit**; ein Klick öffnet die Aufgabe direkt zum Nachbessern. Rote Zeilen sind fehlgeschlagene Läufe: Klick holt den ursprünglichen Text in einen neuen Aufgaben-Dialog zurück, das ✕ verwirft den Eintrag.
- **Zuweisungen** (violettes Symbol): jemand oder ein automatischer Lauf hat eine Aufgabe deiner eigenen Zuständigkeit zugewiesen — über deine eigenen Aktionen meldet sich die Glocke nie.
- **KI-Agent** (falls dein Admin ihn eingerichtet hat): Sammelhinweis „N neue Aufgaben (Verteil-Agent)“; Planer sehen zusätzlich „N Aufgaben warten auf manuelle Planung“ (Klick springt zum Eingang), und bei Fehlern erscheint eine rote Zeile.
- **Wochenbriefing bereit:** dein [Wochenbriefing](#ki-wochenbriefing) ist fertig, ein Klick öffnet es. Bleiben automatische Briefings vier Wochen ungeöffnet, fragt die Glocke mit **Ja** / **Nein** direkt an der Meldung, ob es auf manuell gestellt werden soll; diese Frage hat kein ✕ und bleibt, bis du antwortest oder ein Briefing öffnest.
- **Budget klären / Überbuchung prüfen** (orange, für Projektleiter, Planer und Admins): offene Entscheidungen zum Budget, je Fall eine Zeile mit Stunden, Kunde und Projekt. Ab dem sechsten Fall fasst eine Zeile den Rest zusammen. Ein Klick öffnet den Dialog *Budget prüfen und klären* bei diesem Fall. Diese Zeilen zählen im Abzeichen mit, **bis entschieden ist**, und haben deshalb kein ✕.
- **Budget überschritten** (orange, für Projektleiter): „X hat bei Aufgabe Y das Budget überschritten“; ein Klick zeigt Soll, Ist, alle Zeiten und die angegebene Begründung (mit „Aufgabe öffnen“).
- **Neuer Kommentar:** jemand hat eine Aufgabe kommentiert, die in deiner Zuständigkeit liegt oder die du angelegt hast (je Aufgabe zusammengefasst, nie eigene Kommentare).
- **Überbuchung geprüft:** der Projektleiter hat deine überbuchte Zeit freigegeben, auf Gewährleistung gesetzt oder aufgeteilt. Ein Klick öffnet die Aufgabe.
- **Zieltermin und Verkettung:** Verschiebungen des geplanten Zieltermins, eine Projektampel auf Rot (siehe [Basisplan und Zieltermin-Meldungen](#basisplan-und-zieltermin-meldungen)) **Startbereit**, wenn der letzte Vorgänger einer Aufgabe erledigt ist, und **Neue Frist**, wenn deine Aufgabe mit ihrem Vorgänger nach hinten gerückt ist.

Diese Hinweise gelten mit dem Öffnen der Glocke als gelesen. Das Abzeichen zählt nur **abgeschlossene** Läufe — solange die KI noch arbeitet, bleibt es aus — und verschwindet beim Öffnen; der Stand hängt an deinem Konto und gilt deshalb auf jedem Gerät.

**Budget prüfen und klären (Dialog):** Links stehen alle offenen Fälle, getrennt nach [Budgetklärung](#budgetklärung) und [Überbuchungen](#überbuchungen-prüfen-projektleiter), rechts der gewählte Fall. Entschieden wird in der Fußzeile; danach zeigt der Dialog den nächsten Fall und schließt sich, wenn nichts mehr offen ist.

<!-- help: board.filter -->
### Filter-Dialog

![Screenshot: Filter-Dialog](screenshots/filter-dialog.png)

Der Trichter in der Kopfzeile öffnet den Dialog **Filter**:

| Feld | Werte | Wirkung |
|---|---|---|
| *Status* | *Alle Status / Offen / Erledigt / Zurückgestellt* | Blendet Kacheln nach Status ein/aus. **Offen** (Standard) = **Neu** + **In Bearbeitung**. |
| *Team* | *Alle Teams* (+ je Team) | Blendet Mitarbeiterspalten aus, die nicht zum Team gehören. Wirkt auch in **Auslastung** und **Sammel-E-Mail** und bleibt für dich gespeichert. |
| *Sortierung* | *Manuell / Priorität / Fälligkeit / Kunde / Neueste zuerst* | Reihenfolge der Kacheln. Nur bei **Manuell** lässt sich per Ziehen (Drag & Drop) innerhalb einer Spalte umsortieren. |
| *Projekt* | *Projekt suchen…* | Zeigt nur Aufgaben dieses Projekts. |
| *Nur Nachträge* | an / aus | Zeigt nur Aufgaben mit dem Kennzeichen [Nachtrag](#nachtrag-kennzeichnen). Gilt auch für den Excel-Export des Boards. |

**Anwenden** übernimmt die Auswahl, **Zurücksetzen** stellt den Standard wieder her (Offen, alle Teams, Manuell, kein Projekt, alle Aufgaben). Suche und Kundensuche stehen weiter direkt in der Kopfzeile.

<!-- help: board.notices -->
### Hinweisleisten unter der Kopfzeile
- **Neu hier? Rundblick in 3 Minuten:** erscheint nur bei neu angelegten Konten und öffnet die Anleitung *So funktioniert’s*. Nach dem Öffnen oder mit ✕ bleibt die Zeile weg; die Anleitung findest du weiter im Konto-Menü.
- **🔄 Änderungen von Kollegen — Board aktualisieren:** erscheint, wenn ein anderer etwas geändert hat (das Board prüft im Hintergrund im Minutentakt). Klick lädt neu.
- **📧 {n} überfällige Aufgabe(n):** einmal täglich, sofern der Admin die Erinnerung eingeschaltet hat (Admin → Projekte & Aufgaben, Standard aus); Klick erstellt Status-Mails im lokalen Mail-Client. Das ✕ blendet die Erinnerung für heute aus. Ohne Erinnerung: ☰ → **Status-Mail an Mitarbeiter** → **Überfälligkeitsmails erstellen**.
- **🔔 Wiedervorlage fällig ({n}):** klickbare Chips für Aufgaben mit fälliger Wiedervorlage; Klick öffnet die Aufgabe.

<!-- help: help.bot -->
### Hilfe-Assistent (runder Knopf unten links)
Den Hilfe-Assistenten öffnest du über das Konto-Menü (Initialen oben rechts) → **Hilfe**, über den runden Knopf mit der Sprechblase unten links (Board, Admin-Bereich, Online-Hilfe) oder in [Tastenkürzel & Legende](#tastenkürzel--legende) über **Hilfe-Assistent**. Er kennt die Ansicht, in der du gerade bist (offener Dialog, Sicht oder Admin-Reiter; die Zeile „Ansicht: …“ zeigt sie), und beantwortet Fragen **ausschließlich aus diesem Handbuch** — einschließlich Installation/Update, MCP-Anbindung und der Schnittstellen-Referenzen. Steht etwas nicht im Handbuch, sagt er das, statt zu raten.

![Screenshot: Hilfe-Assistent](screenshots/hilfe-assistent.png)

- **Themen aufrufen:** Unter der Antwort stehen die Quellen. Ein Klick öffnet den ganzen Abschnitt direkt im Assistenten; **← Zurück** führt zur Antwort, **Im Handbuch öffnen ↗** springt an dieselbe Stelle der Online-Hilfe. Links im Abschnitt auf andere Kapitel lassen sich ebenso öffnen.
- **Handbuch (Online-Hilfe):** zeigt jedes Kapitel auf einer eigenen Seite; links steht das Inhaltsverzeichnis, das gerade gelesene Kapitel ist markiert. Das Suchfeld oben (*Alle Handbücher durchsuchen*, Taste `/`) durchsucht den Text aller Handbücher; mit `↑` / `↓` wählst du einen Treffer, `Enter` öffnet ihn. Die Übersicht listet alle Funktionen auf. Beim Umschalten zwischen DE und EN bleibst du im selben Abschnitt, und ein Klick auf einen Screenshot vergrößert ihn. Die Seite übernimmt Hell/Dunkel sowie Firmen- und Akzentfarbe aus der App.
- **Alle Hilfethemen:** Der Knopf **Themen** oben im Assistenten listet alle Themen, nach Handbuch gruppiert, mit einem Filterfeld. Fragen wie „Welche Hilfethemen gibt es?“ oder „Themen zu Abwesenheit“ liefern ebenfalls die passenden Themen zum Anklicken.
- **Thema der Ansicht:** Ein Klick auf die Zeile „Ansicht: …“ öffnet direkt das Hilfethema der Ansicht, in der du gerade bist. Auch kurze Fragen wie „Was macht das hier?“ beziehen sich auf diese Ansicht.
- **Suche:** Der Assistent findet auch Wortteile und zusammengesetzte Wörter („Gruppe“ → *Spaltengruppen*) und verzeiht kleine Tippfehler.
- **Hilfe zum Dialog:** Jeder Dialog hat im Kopf neben dem ✕ ein Fragezeichen-Symbol. Es öffnet den Abschnitt zu genau diesem Dialog. **`F1`** tut dasselbe für die Stelle, an der du gerade arbeitest — auch aus einem Eingabefeld heraus. **`?`** (außerhalb von Eingabefeldern) öffnet bzw. schließt den Assistenten.
- **Neben dem Dialog:** Ist ein Dialog offen, steht der Assistent rechts in voller Höhe und der Dialog rückt zur Seite — nichts wird verdeckt. Mit dem Pfeil-Symbol im Kopf des Assistenten (*Größer lesen*) wird er breiter, z. B. für Tabellen. Die Zeile „Ansicht: …“ folgt dir, wenn du einen Dialog öffnest oder die Ansicht wechselst.
- **Befehlspalette:** `Strg/Cmd + K` findet auch Hilfethemen (Gruppe *Hilfe*); `Enter` öffnet den Abschnitt im Assistenten.
- **Weiterlesen:** Der Assistent merkt sich, was du zuletzt gelesen hast (Abschnitt, *Zurück*, Größe) — auch nach dem Neuladen oder beim Wechsel zwischen Board und Admin-Bereich, bis du den Browser-Tab schließt.
- **Themen für Administratoren** stehen für Benutzer ohne Admin-Rechte am Ende der Themenliste unter *Für Administratoren*.

- **Rückfragen:** Die letzte Frage und Antwort gehen mit, „und wie geht das im Admin?“ funktioniert also. Der Verlauf lebt nur, solange die Seite offen ist.
- **Rechte:** Antworten, die den Admin-Bereich betreffen, sind mit *nur Admins* gekennzeichnet; Benutzer ohne Admin-Rechte bekommen bevorzugt Antworten für ihre eigene Arbeit.
- **Unklar melden:** Ist eine Antwort unklar oder falsch, meldet **Antwort als unklar melden** sie dem Hersteller — der Button erscheint nur, wenn dein Admin das erlaubt hat. Dein E-Mail-Programm öffnet einen Entwurf mit Frage, Antwort und den genutzten Handbuch-Abschnitten; Kunden- und Personennamen, E-Mail-Adressen, Telefon- und Nummern sind geschwärzt. Gesendet wird erst, wenn du selbst sendest; oben kannst du ergänzen, was unklar war. Unbeantwortete und gemeldete Fragen sieht zusätzlich der Admin unter Admin → KI-Einstellungen; sie bleiben in deiner Installation.
- **Limit:** höchstens **10 KI-Antworten pro Minute** und Benutzer — jede Frage kostet KI-Tokens. Darüber zeigt der Assistent ohne KI die passenden Handbuch-Abschnitte und den Link zur Online-Hilfe.
- **Ohne KI** (deaktiviert oder nicht erreichbar) zeigt er ebenfalls die passenden Abschnitte.

`Esc` schließt das Fenster. Die Antworten gelten für die laufende Version — die Hilfe wird bei jedem Update mitgezogen.

---

<!-- help: board.menu -->
## 3. ☰ Werkzeuge und Konto

![Screenshot: Hauptmenü](screenshots/board-menu.png)

Das **☰-Menü** (Tooltip *Werkzeuge*) enthält die Funktionen rund um das Board, in vier Gruppen. Mit den Pfeiltasten wanderst du durch die Einträge, `Esc` schließt das Menü.

| Gruppe | Menüpunkt | Zweck |
|---|---|---|
| Daten | **Aufgaben importieren (Excel/CSV)** | Aufgaben aus Excel/CSV importieren (3-Schritt-Assistent, siehe [Schnittstellen → Import](schnittstellen.md#3-manueller-import-excel--csv)). |
| Daten | **Board-Export (Excel)** | Aktuelle Aufgabenliste als Excel exportieren — respektiert die gesetzten Filter. Alle Excel-Exporte drucken A4 quer, eine Seite breit, mit Firmenlogo bzw. Firmenname im Kopf und Seitenzahl in der Fußzeile. |
| Daten | **Zeiterfassungs-Export (Excel)** | Alle Zeiteinträge als Excel. *(Nur für Administratoren sichtbar.)* |
| Kommunikation | **Status-Mail an Mitarbeiter** | Sammel-E-Mail-Übersicht offener Aufgaben je Mitarbeiter (siehe [Sammel-E-Mail](#sammel-e-mail)). |
| Kommunikation | **KI-Wochenbriefing** | Erstellt ein KI-Briefing zur Wochenlage (siehe [Wochenbriefing](#ki-wochenbriefing)). |
| Verwalten | **Archiv** | Erledigte Aufgaben archivieren / durchsuchen / wiederherstellen (siehe [Archiv](#archiv)). |
| Verwalten | **Stammdaten** | Kunden, Aufgabentypen, Beteiligte, Projekte + Meilensteine (siehe [Kapitel 8](#8-stammdaten-pflegen-sofern-berechtigt)). |
| Verwalten | **Abwesenheit melden** | Urlaub, Krankheit, Fortbildung eintragen — für sich selbst, als Admin für jeden (siehe [Abwesenheit melden](#abwesenheit-melden)). |
| Darstellung | **Kompakte Ansicht / Normale Ansicht** | Schaltet dichtere Kacheln (nur Nummer, Titel, Kunde, Frist) — praktisch bei vielen Spalten. Der Menü-Text wechselt entsprechend. |
| Darstellung | **Spalten gruppieren** | Ordnet die Spalten **nach Team** oder **nach Standort** oder gar nicht; die aktuelle Wahl ist markiert (siehe [Spaltengruppen](#spaltengruppen)). Team und Standort stehen nur da, wenn es davon mehrere gibt. |
| Darstellung | **Spalten-Layout zurücksetzen** | Setzt Spaltenbreiten und -reihenfolge (mit und ohne Gruppierung) auf den Standard zurück und klappt alle Gruppen auf. |
| Darstellung | **Board aktualisieren** | Lädt das Board neu. |
| | **Befehl suchen** | Öffnet die [Befehlspalette](#befehlspalette) (`Strg/Cmd + K`). |

### Konto-Menü

![Screenshot: Konto-Menü](screenshots/konto-menu.png)

Der runde Knopf mit deinen **Initialen** oben rechts (Tooltip *Konto*) zeigt, wer angemeldet ist, und enthält alles Persönliche:

| Menüpunkt | Zweck |
|---|---|
| **Benutzereinstellungen** | Profil (Profilbild), Fähigkeiten, Sprache & Darstellung, Kalender-Abo, Passwort (siehe [Benutzereinstellungen-Dialog](#benutzereinstellungen-dialog)). |
| **Hilfe** | Öffnet den [Hilfe-Assistenten](#hilfe-assistent-runder-knopf-unten-links) — Fragen zur aktuellen Ansicht, beantwortet aus diesem Handbuch; dort auch alle Hilfethemen und der Weg ins Handbuch. |
| **So funktioniert’s** | Öffnet die Anleitung in Bildern in einem neuen Tab: [Rundblick](guide.html#rundblick) in drei Minuten, [Ablauf eines Projekts](guide.html#prozess) in 14 Schritten und ein Bereich für Admins. |
| **Tastenkürzel & Legende** | Öffnet [Tastenkürzel & Legende](#tastenkürzel--legende): Tastenkürzel, Kachel-Kennzeichen und Farblogik auf einen Blick. |
| **Über diese App** | Version, Webseite, Ersteller, Impressum, Lizenz (AGPL-3.0), Lizenzhinweise (deutsch und englisch), Link zum Quellcode und die Liste der fremden Bestandteile mit ihren Lizenzen. |
| **Admin-Bereich** | Link zu `/admin`. *(Nur für Administratoren.)* |
| **Abmelden** | Meldet ab. |

<!-- help: board.cmdk -->
### Befehlspalette
`Strg + K` (Mac: `⌘ + K`) oder ☰ → **Befehl suchen** öffnet ein Suchfeld über dem Board. Darin findest du per Tastatur jede **Ansicht**, die Aktionen **Neue Aufgabe** und **Auto-Verteilung**, jeden Eintrag aus Werkzeug- und Konto-Menü und **Aufgaben**: Gib einen Teil des Titels, des Kunden oder der **Nummer** ein (Ziffern genügen, z. B. `418207`). `↑`/`↓` wählt, `Enter` führt aus, `Esc` schließt. Die Palette zeigt nur, was du auch über die Knöpfe erreichst — fehlt dir ein Recht, fehlt auch der Eintrag. Bei offenem Dialog öffnet sie sich nicht.

![Screenshot: Befehlspalette](screenshots/befehlspalette.png)

<!-- help: board.legend -->
### Tastenkürzel & Legende
Konto-Menü → **Tastenkürzel & Legende** öffnet den Dialog (früher „Kurz-Hilfe“). Oben unter *Mehr Hilfe* führen **Hilfe-Assistent**, **Handbuch ↗** (dieses Handbuch in einem neuen Tab) und **So funktioniert’s ↗** weiter.

![Screenshot: Tastenkürzel & Legende](screenshots/tastenkuerzel.png)

**Tastenkürzel**

| Taste | Wirkung |
|---|---|
| `Esc` | Dialog schließen |
| `Strg/Cmd + Enter` | Aufgabe im Dialog speichern |
| `Strg/Cmd + K` | [Befehlspalette](#befehlspalette) öffnen |
| `Enter` im Nächster-Schritt-Feld der Kachel | Speichern · `Esc` = verwerfen |
| Doppelklick auf die Spalten-Ziehkante | Spaltenbreite zurücksetzen |
| `Umschalt` + Klick auf eine Gruppenleiste | Alle Gruppen auf- bzw. zuklappen |
| `F1` | Hilfe zur aktuellen Ansicht bzw. zum offenen Dialog öffnen |
| `?` (außerhalb von Eingabefeldern) | Hilfe-Assistent öffnen bzw. schließen |
| `Alt` + `←` / `→` auf einer Gruppenleiste | Gruppe nach links bzw. rechts verschieben |

**Kachel-Kennzeichen** (mit denselben Symbolen wie auf den Karten): roter Verlauf mit Sanduhr = *Wartet auf Rückmeldung* · blauer Verlauf mit Pin = *Manuell planen* (Auto-Verteilung fand keine freie Kapazität) · Glocke = Wiedervorlage (orange = fällig) · ≈ = geschätzter Aufwand in Stunden (8 h = 1 Personentag) · Doppelhaken = *Quellsystem geschlossen* (Ticket wurde im ERP/CRM geschlossen) · **NEU** = in den letzten 24 h erstellt. Alle Symbole im Detail: [Kapitel 5](#5-aufgabenkarten-badges--symbole).

**Farblogik der Auslastungssicht:** *Zahl + Füllung* = die Zelle füllt sich von unten bis zur Auslastung der Woche (geplante Stunden zur Netto-Kapazität, volle Zelle = 100 %) · *gelb* bis ~50 % = wenig Last · *grün* ~50–80 % = gut ausgelastet · *orange* ab ~80 % = knapp · *rot* = über 100 % — überbucht · *rot ohne Füllung* = Woche verplant, aber niemand da (Abwesenheit).

<!-- help: board.settings -->
### Benutzereinstellungen-Dialog
Konto-Menü → **Benutzereinstellungen**. Der Dialog hat links eine graue Fläche mit dem Menü — **Profil**, **Fähigkeiten**, **Sprache & Darstellung**, **Kalender-Abo**, **Kalender verbinden**, **Wochenbriefing**, **Passwort**, **Zwei Faktoren** —, rechts steht nur der gewählte Bereich. Auf schmalen Fenstern wird das Menü zur waagerechten Leiste. Beim erzwungenen Passwortwechsel (nach einem vom Administrator vergebenen Passwort) zeigt der Dialog nur den Bereich Passwort. Die Bereiche:
- **Profil** — ganz oben steht, **Angemeldet als** welchem Benutzer du arbeitest und, falls dein Benutzer einem Mitarbeiter zugeordnet ist, **Verbunden mit Mitarbeiter** (Name und Spaltenschlüssel; sonst *Keinem Mitarbeiter zugeordnet*). Darunter: *Bild auswählen* lädt ein Foto hoch (JPEG/PNG; es wird automatisch quadratisch zugeschnitten und verkleinert), *Entfernen* löscht es wieder. Dein Bild ersetzt sofort deine Initialen oben rechts im Konto-Knopf und im Konto-Menü — zunächst siehst es nur du. Erst mit dem Häkchen **Profilbild auch für Kollegen anzeigen** erscheint es für andere: im Spaltenkopf deiner Spalte (Board und Auslastung), im Aufgabendialog bei *Zugewiesen an* und an deinen Kommentaren sowie als kleines Bild auf den Aufgabenkarten (Board, Meine Aufgaben, Portfolio, Projektplan). Die Freigabe kannst du jederzeit zurücknehmen; ein Administrator kann ein Bild entfernen.
- **Fähigkeiten** *(nur mit eigener Zuständigkeit)* — zeigt dein Fähigkeiten-Profil als Liste; die KI berücksichtigt es bei der Verteilung von Aufgaben. **Neue Fähigkeit hinzufügen:** kommagetrennt eintragen (z. B. *Power BI, Crystal Reports*) und mit *Hinzufügen* bestätigen; sie werden sofort an das Profil angehängt, vorhandene Einträge werden übersprungen. **Bestehende Einträge** löschst oder änderst du nicht selbst, du **beantragst** es: Klick auf eine Fähigkeit, dann *Änderung beantragen* (neuer Wortlaut) oder *Entfernen beantragen*. Alternativ beschreibst du den Wunsch in eigenen Worten unter **Änderung beschreiben** und sendest ihn mit *Antrag senden*; die KI gleicht ihn mit deinen vorhandenen Fähigkeiten ab. Jeder Antrag geht als Hinweis in die Glocke der Administratoren; ein Administrator bestätigt die Änderung oder bearbeitet sie von Hand. Unter **Meine Anträge** siehst du den Stand (*Wartet auf Bestätigung*, *Wartet auf Prüfung*, *Übernommen*, *Erledigt*, *Abgelehnt*) und kannst offene Anträge *Zurückziehen* (höchstens 5 offene Anträge). Du bekommst auch einen Hinweis in der Glocke, wenn entschieden wurde. Eingetragen werden nur Fachgebiete oder Produkte: Texte, die wie Anweisungen an die KI aussehen, sowie eckige/spitze/geschweifte Klammern und Wörter wie *KI*, *Prompt* oder *Anweisung* weist das Programm mit der Meldung *„Diese Angabe ist als Fähigkeit nicht zulässig“* ab.
- **Sprache & Darstellung** — *Sprache*: Anzeigesprache umschalten (lädt das Board neu). *Erscheinungsbild*: *☀️ Hell*, *🌙 Dunkel*, *🖥️ System*.
- **Passwort** (*Passwort ändern*) — *Aktuelles Passwort*, *Neues Passwort (min. 10 Zeichen)*, *Neues Passwort wiederholen*. Das neue Passwort braucht mindestens 10 Zeichen und darf nicht zu einfach sein: naheliegende Passwörter (z. B. „passwort1234“) und solche aus weniger als 4 verschiedenen Zeichen werden abgelehnt.
- **Kalender-Abo** *(nur mit eigener Zuständigkeit)* — erzeugt eine Abo-Adresse für Outlook/Google/Apple Kalender, die deine eigenen Aufgaben mit Frist als Termine einträgt (wie [Meine Aufgaben](#meine-aufgaben), nur ohne Login nötig). Der Kalender ruft die Adresse selbst periodisch ab — keine Rückrichtung, Änderungen im Kalender wirken nicht auf die Aufgabe. **Kalender-Abo erzeugen** zeigt die Adresse einmalig zum **Kopieren**/Einrichten. Ist das Abo aktiv, stehen dort **Neu erzeugen** (setzt eine neue Adresse — die alte funktioniert danach nicht mehr) und **Deaktivieren** (schaltet die Adresse ab). Ein neues Passwort schaltet die Adresse ebenfalls ab; danach hier neu erzeugen und im Kalender eintragen.
- **Kalender verbinden** *(nur mit eigener Zuständigkeit)* — die Gegenrichtung: zeigt deine Termine aus Microsoft 365 oder Google in der App. Welche Wege es gibt, gibt der Administrator vor. **Microsoft 365 verbinden** führt zur Anmeldung bei Microsoft; für Google trägst du die *Privatadresse im iCal-Format* ein (Google Kalender → Einstellungen → dein Kalender → *Kalender integrieren*) und wählst **Google verbinden**. **Trennen** löscht den Zugang und die Termine. Mehr unter [Termine im Kalender](#termine-im-kalender).
- **Wochenbriefing** — zeigt, ob dein Briefing manuell oder automatisch entsteht, und lässt dich die Wochentage wählen (siehe [Wochenbriefing automatisch erstellen lassen](#wochenbriefing-automatisch-erstellen-lassen)).
- **In Kalender** *(Button im Aufgabendialog)* — übergibt die geöffnete Aufgabe als Termin an dein Kalenderprogramm: Beginn 08:00, Ende = Beginn + geplante Dauer. Bei tagesgenauer Planung ein Termin je Planungstag. Per .ics-Datei (Outlook, Apple Kalender) oder Direktlink für Google Kalender und Outlook im Web. Ist im Dialog ein Titel gesetzt, speichert **In Kalender** die Aufgabe vorher (Titel, Frist, Zuständigkeit), damit der Termin stimmt.

![Screenshot: Benutzereinstellungen](screenshots/benutzereinstellungen.png)

### Zwei Faktoren einrichten (Authenticator-App)
Freiwillig, unter Konto-Menü → **Benutzereinstellungen** → **Zwei Faktoren**:
1. Aktuelles Passwort eingeben und **Einrichten** wählen.
2. Den QR-Code mit Google Authenticator oder einer ähnlichen App scannen (oder den Schlüssel von Hand eingeben), den 6-stelligen Code eintippen und **Aktivieren**.
3. Die 10 **Wiederherstellungscodes** sicher ablegen. Jeder gilt einmal; sie werden nur jetzt angezeigt.

Beim Aktivieren werden andere Sitzungen und das Outlook-Add-in abgemeldet. **App-Passwörter:** iOS-App und Outlook-Add-in fragen keinen Code ab. Dort gibst du statt deines Passworts ein App-Passwort ein: *Name des Geräts* eintragen, **App-Passwort erzeugen**. Mit **Widerrufen** sperrst du ein Gerät wieder. Ein neues Passwort für dein Konto löscht alle App-Passwörter.

**Gemerkte Geräte** zeigt die Browser mit *Dieses Gerät 30 Tage merken*. **Abmelden** beendet die Sitzung auf genau diesem Gerät; es braucht danach wieder einen Code. **Neue Wiederherstellungscodes** (mit deinem Passwort) ersetzt alle bisherigen Codes.

**Zwei Faktoren abschalten** verlangt dein Passwort. Ist das Telefon weg und kein Wiederherstellungscode mehr da, setzt ein Administrator die zwei Faktoren zurück.

---

<!-- help: modal.task -->
## 4. Der Aufgaben-Dialog (jedes Feld)

Der Dialog öffnet sich über den runden **＋**-Button (neue Aufgabe), einen Klick auf eine Kachel (bestehende Aufgabe) oder **+ Aufgabe hinzufügen** in einem Spaltenkopf. Titel: **„Neue Aufgabe"** bzw. **„Aufgabe bearbeiten"**.

Links trägt eine **abgesetzte graue Fläche** die Zuständigkeit, die Planung und den Eingang: Zugewiesen an, Status, Priorität, Fällig und Aufwand, darunter die aufklappbaren Blöcke **Budget**, **Weitere Angaben** und **Beschreibung und KI**. Bei einer neuen Aufgabe steht die Beschreibung ganz oben — dort beginnt der Weg. Sie bleibt stehen, während rechts gescrollt wird. Rechts steht die Aufgabe selbst — Titel, Kunde/Projekt, Meilenstein, Aufgabentyp, nächster Schritt, Notizen, strukturierte Aufgabe, Tags — und darunter Unteraufgaben, Verkettung, Budgetverlauf und Aktivität, soweit es sie gibt. Die **Zeiterfassung** öffnest du oben im Kopf des Dialogs. Bei schmalem Fenster wird die Farbfläche zu einem kurzen Band über dem Dialog.

Die Felder im Einzelnen stehen in den beiden folgenden Abschnitten: [Neue Aufgabe und KI-Knöpfe](#neue-aufgabe-und-ki-knöpfe) und [Felder im Überblick](#felder-im-überblick).

<!-- help: modal.more -->
### Aufklappen und Hinzufügen: selten gebrauchte Angaben
Beim Bearbeiten zeigt der Dialog zuerst, was du ständig brauchst. Der Rest ist einen Klick entfernt:

- **Budget** (links): Die Zeile fasst zusammen, zum Beispiel *„4,00 h erfasst · 16,00 h übrig · freigegeben“*. Aufgeklappt stehen dort die [Budgetzeile](#budgetzeile), der [Restaufwand](#restaufwand-und-prognose), die [Budgetfreigabe](#budget-freigeben) und der Haken [Ad-hoc-Aufgabe](#ad-hoc-aufgabe).
- **Weitere Angaben** (links): *Wiedervorlage am*, *Wiederkehrend*, *Manuell planen* und *Nachtrag*. Ist eine dieser Angaben gesetzt, ist der Block beim Öffnen schon aufgeklappt.
- **Beschreibung und KI** (links): der ursprüngliche Text, **KI-Vorschlag & strukturieren** und die Begründung der KI. Gibt es noch keine *Strukturierte Aufgabe*, steht der Block offen.
- **Hinzufügen** (rechts unten): **Unteraufgabe**, **Nachtrag**, **Verkettung** und **Beteiligte**. Diese Abschnitte erscheinen erst, wenn es etwas darin gibt oder du sie hier öffnest.
- **⋯** (oben rechts): [Aufgabenhistorie](#aufgabenhistorie), **In Kalender** und **Aufgabe löschen**.

Bei einer **neuen** Aufgabe sind nach *Alle Felder anzeigen* oder dem KI-Lauf alle Blöcke offen.

### Neue Aufgabe und KI-Knöpfe
Bei einer **neuen** Aufgabe zeigt der Dialog zunächst nur das Textfeld, Nummer, Titel, Kunde, Projekt und die Zuweisung — die übrigen Felder erscheinen nach dem KI-Lauf von selbst oder über **⌄ Alle Felder anzeigen**.

| Feld | Beschriftung | Bedeutung |
|---|---|---|
| Aufgabentext | *Beschreibung* (in der grauen Fläche) | **Bei einer neuen Aufgabe steht dieses Feld ganz oben**: Mail, Nachricht oder Notiz hineinkopieren — die KI liest die Aufgabe daraus. Beim Bearbeiten einer bestehenden Aufgabe sitzt dasselbe Feld unten in der grauen Fläche im Block *Beschreibung und KI*; der Rohtext bleibt dort sichtbar und änderbar. |
| Aufgabe erzeugen | **Aufgabe erzeugen** (nur bei neuen Aufgaben) | Liest aus dem eingefügten Text Nummer, Titel, Kunde, Projekt und Frist heraus und klassifiziert direkt im Anschluss weiter (wie der Knopf darunter). **Nur leere Felder werden gefüllt** — was du selbst eingetragen hast, bleibt stehen. Die KI-Box zeigt unter „Aus dem Text erkannt", was übernommen wurde. Ein Kunde wird nur übernommen, wenn er in den Stammdaten steht — sonst bleibt das Feld leer. Bei aktivem internem Nummernkreis wird eine Nummer aus dem Text **nicht** übernommen (die Nummer vergibt der Server); der Hinweis dazu steht in der KI-Box. |
| Aufgabe erzeugen & schließen | **Aufgabe erzeugen & schließen** (nur bei neuen Aufgaben) | Dasselbe, aber ohne Warten: Der Dialog geht sofort zu, und die KI legt die Aufgabe im Hintergrund fertig an — einschließlich Mitarbeiterzuordnung. Das Ergebnis erscheint an der **Glocke** im Kopfbereich (siehe unten). Was du vorher von Hand eingetragen hast, bleibt auch hier stehen. Ist die KI nicht erreichbar, wird **keine** halbe Aufgabe angelegt — der Lauf erscheint stattdessen als roter Eintrag an der Glocke, aus dem du den Text mit einem Klick zurückholst. |
| KI-Vorschlag | **KI-Vorschlag & strukturieren** | Startet die KI: bestimmt Mitarbeiter & Priorität, fasst die Beschreibung zusammen und schlägt je nach Einstellung Meilenstein, Aufgabentyp, nächsten Schritt und Aufwand vor. |
| KI-Box | *KI-Vorschlag* | Zeigt die Begründung und Badges (z. B. *Konfidenz*, *≈ Aufwand*). Ein Hinweis *„Fallback aktiv"* bedeutet: KI-Server nicht erreichbar, es wurde die Stichwort-Logik genutzt. |
| Strukturierte Aufgabe | *Strukturierte Aufgabe* | Der aufbereitete Aufgabentext. Fließt in den E-Mail-Entwurf. Kann auch manuell gefüllt/geändert werden. |

Wie die KI-Knöpfe sich unterscheiden: [KI-Funktionen → Die vier KI-Auslöser](ki-funktionen.md#7-die-vier-ki-auslöser-im-vergleich).

### Felder im Überblick

![Screenshot: Aufgaben-Dialog](screenshots/modal-aufgabe.png)

| Feld | Beschriftung | Bedeutung |
|---|---|---|
| Nummer | *Nummer* | Nummer der Aufgabe (Format `#ID.000.000.000#`). Bei aktivem internem Nummernkreis ist das Feld gesperrt (*„wird automatisch vergeben"*). |
| Titel | *Titel \** | **Pflichtfeld.** Kurze Beschreibung der Aufgabe. |
| Kunde | *Kunde* | Firmenname (Vorschläge aus den Stammkunden). Bestimmt, welche Projekte/Meilensteine wählbar sind. |
| Projekt | *Projekt* | Projektzuordnung (nach Kunde gefiltert). Standard *„— kein Projekt —"*. |
| Meilenstein | *Meilenstein* | Nur sichtbar, wenn das Projekt Meilensteine hat. Option zeigt ggf. das Fälligkeitsdatum. Standard *„— kein Meilenstein —"*. |
| Aufgabentyp | *Aufgabentyp* | Kategorie aus den Stammdaten (Standard *„– kein –"*). |
| Ansprechpartner | *Ansprechpartner* | Person des Kunden für genau diese Aufgabe. Das Feld erscheint, sobald der Kunde aktive Ansprechpartner in den Stammdaten hat; leer = Projekt- bzw. Hauptansprechpartner. Steht im Mail-Entwurf der Aktionsliste bei Abwesenheiten (Aufgabe vor Projekt vor Hauptansprechpartner). Beim Kundenwechsel wird die Auswahl geleert. |
| Nächster Schritt | *Nächster Schritt* | Was als Nächstes zu tun ist (max. 50 Zeichen). Ändern: einfach ins Feld klicken, überschreiben und speichern. Der Button **✓ Erledigt** markiert den Schritt als erledigt, schreibt ihn als Notiz in die *Strukturierte Aufgabe* und holt per KI einen neuen Vorschlag. |
| Priorität | *Priorität* | 🟢 Niedrig · 🟡 Mittel (Standard) · 🔴 Hoch · 🚨 Kritisch. |
| Status | *Status* | Neu · In Bearbeitung · Erledigt · Zurückgestellt. |
| Zugewiesen an | *Zugewiesen an* | Mitarbeiter/Rolle (inkl. *„Eingang (nicht zugewiesen)"*). Team-/Standort-Logo folgt der Auswahl. |
| Fällig bis | *Fällig bis* | Fälligkeitsdatum. Ein roter Zusatz *„(n× verschoben)"* zeigt frühere Terminverschiebungen. |
| Wiedervorlage | *Wiedervorlage am* | Erinnerungsdatum zum Nachhaken. Ab diesem Tag erscheint die Aufgabe in der Wiedervorlage-Leiste. Steht unter *Weitere Angaben*. |
| Aufwand | *Aufwand (Stunden)* | Geschätzter Aufwand (8 h = 1 Personentag). Wird von der KI vorgeschlagen; ein manuell gesetzter Wert wird von der KI **nie** überschrieben. Direkt darunter steht der Block *Budget* mit den gebuchten und übrigen Stunden (siehe *Budgetzeile* unten). |
| Tags | *Tags* | Freie Schlagwörter (z. B. `sql, migration, dms`). |
| Wartet auf Rückmeldung | Checkbox *Wartet auf Rückmeldung* | Markiert die Aufgabe als wartend auf eine Rückmeldung (rote Kachelfärbung). Zählt nicht als aktiv. |
| Manuell planen | Checkbox *Manuell planen* | Kennzeichen aus der Auto-Verteilung (Top- und Zweit-Treffer waren ausgelastet). Wird beim manuellen Zuweisen automatisch entfernt (blaue Kachelfärbung). Steht unter *Weitere Angaben*. |
| Beteiligte | *Beteiligte* | Chip-Buttons je Beteiligtem aus den Stammdaten; anklickbar zum Aktivieren. Sind noch keine gewählt, öffnest du sie über *Hinzufügen* → **Beteiligte**. |
| Unteraufgaben | *Unteraufgaben* | Teilaufgaben mit eigener Zuständigkeit/Status/Budget (siehe unten). |
| Zeiterfassung | **Zeiterfassung** (ggf. mit Stundensumme), oben im Kopf | Öffnet die [Zeiterfassung](#6-zeiterfassung) zu dieser Aufgabe. |
| Notizen | *Notizen / Verlauf* | Kommentare mit Autor + Zeitstempel. |
| Aktivität | *Aktivität* | Schreibgeschütztes Protokoll (Statuswechsel, KI-Zuordnungen, Terminänderungen …). Sichtbar ist der neueste Eintrag, ältere klappst du auf. |

**Fußzeile:** **E-Mail senden** (nur bei zugewiesenen Aufgaben) · *Abbrechen* · *Speichern*. **In Kalender** und **Aufgabe löschen** (nur mit Lösch-Recht — Admins oder vom Admin erteilt) stehen im Menü **⋯** oben rechts.

### Budgetverlauf, Notizen und Nächster Schritt
- **Budgetverlauf** — erscheint im Dialog nur, wenn es Einträge gibt. Jede Änderung des Aufwands (Feld *Aufwand (Stunden)*) wird mit altem und neuem Wert, Benutzer und Datum festgehalten (z. B. „2 h → 4 h“). Die Liste dient der Nachvollziehbarkeit von Budget-Anpassungen und ist nicht editierbar.
- **Notizen** — im Feld *Notiz hinzufügen…* eintippen und mit Enter speichern. Jede Notiz zeigt Autor und Zeitstempel. Löschen (✕) darf nur der Autor der Notiz oder ein Administrator.
- **Nächster Schritt — Erledigt + Zeit erfassen** — neben dem Knopf ✓ *Erledigt* gibt es den Knopf mit Uhr-Symbol. Er markiert den Schritt als erledigt (wie ✓ *Erledigt*, inklusive Eintrag in der Notizliste) und öffnet direkt die [Zeiterfassung](#6-zeiterfassung) zu dieser Aufgabe. Der Schritt-Text wird als Leistungstext vorgeschlagen; ist die KI erreichbar, formuliert sie daraus die tatsächlich geleistete Tätigkeit um. Bei einer noch nicht gespeicherten Aufgabe verhält sich der Knopf wie ✓ *Erledigt*.

### Auswirkungen beim Speichern
Was eine Änderung im Dialog zusätzlich auslöst:

| Änderung | Auswirkung |
|---|---|
| **Zugewiesen an** wird auf einen Mitarbeiter oder eine Rolle gesetzt | Die betroffenen Benutzer erhalten eine Benachrichtigung über die Glocke (nicht, wenn man sich selbst zuweist). Ist *Manuell planen* gesetzt, wird es entfernt. |
| **Priorität** auf *Kritisch* oder *Hoch* gesetzt (oder die Aufgabe erhält eine Rolle) | Die App prüft im Hintergrund, ob die Aufgabe innerhalb des **Ziel-Startfensters** beginnt. Liegt sie dahinter, wird die Spalte ihres Mitarbeiters nach Priorität neu geplant; liegt sie im Fenster, bleiben die übrigen Aufgaben unverändert. Reicht auch das nicht, steht ein Hinweis in der Aktivität. Das Fenster stellt der Admin ein (Admin → Budget & Zeiten → Planungszeitraum). |
| **Kunde** von Hand geändert (bei Aufgaben aus dem Outlook-Add-in) | Ist *Absender-Domain lernen* aktiv, merkt sich der Dispatcher die Absenderdomain. Gelernt wird erst bei der zweiten gleichlautenden Korrektur, Details im Admin-Handbuch unter Outlook. |
| **Status** auf *Erledigt* gesetzt | Die Aufgabe zählt nicht mehr zur Kapazität und zur Planung. Nach vier Wochen kann sie archiviert werden (☰ → Archiv). |
| **Aufwand (Stunden)** geändert | Eintrag im Budgetverlauf und in der Aktivität. Eine Erhöhung braucht ggf. eine [Budgetfreigabe](#budget-freigeben). Die KI überschreibt einen manuell gesetzten Aufwand nie. |
| Jede Änderung | Sie erscheint im Aktivitätsprotokoll mit Benutzer und Zeitpunkt. |

**Gleichzeitige Bearbeitung.** Hat jemand die Aufgabe seit dem Öffnen geändert, speichert der Dialog nicht still. Er zeigt die Meldung *„Jemand anderes hat diese Aufgabe geändert …“* mit zwei Knöpfen: **Aufgabe neu laden** (zeigt den aktuellen Stand; eigene, noch nicht gespeicherte Eingaben gehen verloren) oder **Meine Fassung trotzdem speichern** (überschreibt die fremde Änderung).

<!-- help: modal.budget -->
### Budgetzeile
Unter dem Aufwand-Feld nennt der Block **Budget** gebuchte und übrige Stunden und die Freigabe. Aufgeklappt fasst eine Zeile das Budget der Aufgabe zusammen — bei Aufgaben **mit** Unteraufgaben mit allen fünf Kennzahlen:

- **Budget** — der geschätzte Aufwand der Hauptaufgabe.
- **Erfasst** — gebuchte Zeit, gemergt aus Haupt- **und** allen Unteraufgaben.
- **Rest** — Budget − Erfasst (rot bei Überschreitung).
- **Unteraufgaben** — Summe der an Unteraufgaben verteilten Budgets (Teil des Hauptbudgets, **nicht** zusätzlich).
- **Frei zur Verteilung** — `Budget − direkt auf der Hauptaufgabe gebuchte Zeit − an Unteraufgaben verteiltes Budget` (rot, wenn negativ). Zeigt, wie viel Budget noch weder direkt verbraucht noch an Unteraufgaben reserviert ist.

Ohne Unteraufgaben zeigt die Zeile nur *Budget · Erfasst · Rest*. Dazu kommt immer die **Prognose** (Ist + Restaufwand, rot, wenn sie über dem Budget liegt). Ein Tooltip (Maus über der Zeile) erklärt die Formeln.

<!-- help: modal.remaining -->
### Restaufwand und Prognose
Im Block **Budget** unter dem Aufwand steht bei bestehenden Aufgaben das Feld **Restaufwand (Stunden)**: so viele Stunden braucht die Aufgabe voraussichtlich noch.
- **Leer** lassen: Der Restaufwand ist *Aufwand − Ist*, nie unter 0. Der Wert steht grau im Feld.
- **Eintragen**, wenn absehbar ist, dass es länger oder kürzer dauert. Der Wert bleibt, bis du das Feld wieder leerst.
- Bei **Erledigt** ist der Restaufwand immer 0.

Daraus rechnet das Programm die **Prognose** (Ist + Restaufwand) und den **Fortschritt** (Ist ÷ Prognose). Dieselben Zahlen zeigen die Projektseite (Überblick und Zeiten, Spalten *Rest* und *Prognose*), das Portfolio (*Prognose / Budget*) und die Excel-Exporte. Die Projektseite und das Portfolio vergleichen die Prognose mit dem Projektbudget und färben sie rot, wenn sie darüber liegt.

<!-- help: modal.budget_release -->
### Budget freigeben
Im Block **Budget** unter dem Aufwand steht der Haken **Budget freigegeben**; ob freigegeben ist, siehst du auch zugeklappt. Er sagt, ob die geschätzten Stunden genehmigt sind. Ohne Freigabe kannst du je nach Einstellung des Admins keine Zeit erfassen; ausgenommen sind [Ad-hoc-Aufgaben](#ad-hoc-aufgabe) und Aufgaben ohne Projekt.

- **Wer darf freigeben:** Planer, Administratoren und der Projektleiter. Alle anderen sehen den Haken nur. Unter dem Haken steht, **wer wann** freigegeben hat.
- **Neue Aufgaben** sind nicht freigegeben; der Haken wird bewusst gesetzt. Ausnahme: Das Projekt hat ein **Projektbudget** (siehe [Stammdaten](#8-stammdaten-pflegen-sofern-berechtigt)) und der Aufwand passt **vollständig** in den noch nicht verteilten Rest. Dann gibt das Programm die Aufgabe automatisch frei. Passt er nicht ganz hinein, liegt die Aufgabe **über dem Projektbudget** und wartet auf die Freigabe.
- **Aufwand erhöht:** Die bisher freigegebenen Stunden bleiben freigegeben. Die Mehrstunden sind eine offene Erweiterung, außer sie passen in das restliche Projektbudget. Freigeben kannst du sie mit dem Haken **Erweiterung freigeben (+… h)**. Bis dahin verlangt die Zeiterfassung eine Begründung, sobald die freigegebenen Stunden überschritten sind.
- **Aufwand gesenkt:** Die freigegebenen Stunden sinken mit, und das Projektbudget wird wieder frei.
- **Freigabe zurücknehmen:** Haken entfernen und speichern.
- **Unteraufgaben** haben keinen eigenen Haken, es gilt die Hauptaufgabe.
- Auf dem Board zeigt die Kachel mit einem Schloss **Budget nicht freigegeben** oder **+… nicht freigegeben**.

Aufgaben, die es schon vor Einführung der Budgetfreigabe gab, gelten als freigegeben.

<!-- help: modal.change_request -->
### Nachtrag kennzeichnen
Ein **Nachtrag** ist eine Aufgabe, die im ursprünglichen Projektumfang nicht enthalten und nicht eingepreist war. Du kennzeichnest sie im Aufgabendialog mit dem Haken **Nachtrag** unter *Weitere Angaben* (bei einer neuen Aufgabe nach *Alle Felder anzeigen*). Voraussetzung ist ein Projekt. Woher das Budget kommt, hängt davon ab, wie du die Aufgabe anlegst:

- **Als Unteraufgabe:** Öffne die Hauptaufgabe und klicke unten bei *Hinzufügen* auf **+ Nachtrag**. Sie nutzt das Budget der Hauptaufgabe. Die Stunden verteilst du von Hand, wie bei jeder Unteraufgabe. Es gilt die Budgetfreigabe der Hauptaufgabe. Eine vorhandene Unteraufgabe kennzeichnest du über das Blatt-Symbol in ihrer Zeile.
- **Als eigenständige Aufgabe:** Sie braucht ein eigenes Budget. Ohne **Aufwand** lässt sie sich nicht speichern. Passt der Aufwand vollständig in das restliche Projektbudget, wird sie automatisch freigegeben. Sonst wartet sie auf die Freigabe.

Setzen darf das Kennzeichen jeder, der die Aufgabe bearbeiten darf. Entfernen dürfen es nur Planer, Administratoren und der Projektleiter. Beides steht mit Benutzer und Zeitpunkt in der Aufgabenhistorie.

Du erkennst Nachträge an der Marke **Nachtrag** auf dem Board, in *Meine Aufgaben*, im Projektplan und im Soll/Ist-Vergleich. Der Filter-Dialog zeigt mit **Nur Nachträge** ausschließlich diese Aufgaben. Der Soll/Ist-Vergleich nennt zusätzlich ihre Summe.

<!-- help: modal.history -->
### Aufgabenhistorie
Im Kopf des Aufgabendialogs öffnet der Knopf **⋯** (*Weitere Funktionen*) ein Menü mit dem Eintrag **Aufgabenhistorie**. Sie zeigt alle Änderungen an der Aufgabe mit Datum, Uhrzeit, Benutzer und Vorgang. Mit *Anzeigen: Budget* siehst du nur die Budgetvorgänge: Änderungen am Aufwand, angeforderte Erweiterungen, Freigaben und Rücknahmen.

<!-- help: modal.subtasks -->
### Unteraufgaben
Unten im Dialog legst du über *Hinzufügen* → **+ Unteraufgabe** Teilaufgaben mit eigenem Titel, Zuständigen, Status und Budget an. Sie erscheinen zusätzlich als **eigene Kacheln** in der Spalte des Zuständigen (mit Verweis „↳ Hauptaufgabe"). Je Zeile: Titel, Rolle, Status, Budget (h), erfasste Stunden sowie je ein Symbol für Zeit erfassen und löschen (löschen, inkl. erfasster Zeiten). Die verteilten Budgets fließen in die gemeinsame **Budgetzeile** (oben) ein. Erfasste Zeiten der Unteraufgaben fließen für die Auswertung auf die Hauptaufgabe zusammen. (Keine Unter-Unteraufgaben.)

**Zwischen Haupt- und Unteraufgabe springen:** Links in der grauen Fläche, über dem Aufwand, stehen unter **Verbundene Aufgaben** kleine Kacheln mit Titel, Status und Zuständigem — in der Hauptaufgabe ihre Unteraufgaben, in einer Unteraufgabe die Hauptaufgabe und die übrigen Unteraufgaben. Ein Klick wechselt den Dialog auf diese Aufgabe; hast du noch nicht gespeichert, fragt der Dialog vorher nach. Gibt es verbundene Aufgaben, die du nicht sehen darfst, steht dort stattdessen ein gestrichelter Hinweis „Verbundene Aufgabe vorhanden" mit **Team und Standort** — ohne Titel oder weitere Details und ohne Sprung; solche Unteraufgaben fehlen auch in der Liste *Unteraufgaben* und in der Budgetzeile. Archivierte Aufgaben erscheinen nicht.

<!-- help: modal.series -->
### Wiederkehrende Aufgaben (Jour fixe, Serie)
Für regelmäßige Arbeit wie einen Jour fixe im Projekt legst du **eine** Aufgabe mit Terminen an, nicht jede Woche eine neue Karte. Setze im Aufgabendialog unter *Weitere Angaben* den Haken **Wiederkehrend** (bei einer neuen Aufgabe nach *Alle Felder anzeigen*).

- **Rhythmus:** wöchentlich, alle 2 Wochen oder monatlich, dazu *Wochentag* und *Stunden je Termin*. Monatlich richtet sich nach dem ersten Termin: Liegt er auf dem zweiten Dienstag, gilt das für jeden Monat.
- **Ende:** *Enddatum des Projekts* (der Zieltermin, Vorgabe), *festes Datum* oder *Anzahl Termine*. Hat das Projekt kein Enddatum, wähle eine der beiden anderen Möglichkeiten.
- **Zuständig** ist genau eine Person. Ist noch niemand gewählt, schlägt der Dialog die Projektleitung vor.
- **Feiertag oder Abwesenheit:** Der Termin entfällt oder rückt auf den nächsten Arbeitstag. Entfallene Termine werden nicht hinten angehängt.

Unter den Feldern steht sofort, wie viele Termine und Stunden sich ergeben und ob sie in das freie Projektbudget passen.

**Planung:** Termine liegen fest auf ihrem Tag. Andere Aufgaben weichen aus und werden darum herum geplant, auch bei **Planung neu berechnen**. *Fällig bis* zeigt immer den nächsten Termin. Fälligkeit, Restaufwand und ein mitlaufender Aufwand lassen sich deshalb nicht von Hand ändern, und eine wiederkehrende Aufgabe lässt sich nicht verketten.

**Termine** (aufklappbare Liste im Dialog): **Ändern** verschiebt einen einzelnen Termin oder ändert seine Dauer, **Entfällt** streicht ihn, **Findet statt** nimmt ihn wieder auf. Das wirkt sofort und lässt die übrigen Termine unberührt. Mit **Zeit erfassen** buchst du einen Termin, Tag und Dauer sind vorausgefüllt. Ein vergangener Termin ohne Buchung bleibt als *nicht gebucht* stehen.

Auf der Karte steht das Symbol mit zwei Pfeilen und zum Beispiel „7 von 24 Terminen“. Im Kalender erscheint jeder Termin; ein Klick auf einen Termin von heute oder früher öffnet die Zeiterfassung.

Nimmst du den Haken weg und speicherst, wird daraus wieder eine einfache Aufgabe. Aufwand und Buchungen bleiben.

<!-- help: modal.series.budget -->
### Budget einer wiederkehrenden Aufgabe
Woher die Stunden einer Serie kommen und was geschieht, wenn das Projekt länger oder kürzer läuft, bestimmt das Feld *Budget*:

- *läuft mit den Terminen mit* (Vorgabe): Der Aufwand ist Anzahl der Termine mal Stunden. Verschiebt sich das Enddatum des Projekts, kommen Termine und Stunden dazu oder werden frei. Passt das Mehr in das Projektbudget, ist es automatisch freigegeben, sonst wartet es als Erweiterung. Die Änderung steht in der Aufgabenhistorie, die Projektleitung bekommt eine Meldung an der Glocke.
- *festes Kontingent (Feld Aufwand)*: Du gibst die Stunden selbst vor. Die App zeigt, bis zu welchem Termin sie reichen. Endet das Kontingent in den nächsten vier Wochen und reicht nicht für alle Termine, bekommen Projektleitung und Zuständige einmal eine Meldung.

<!-- help: modal.deps -->
### Aufgaben verketten (Vorgänger und Nachfolger)
Nicht jede Aufgabe im Projekt hängt von einer anderen ab — manche bauen aber aufeinander auf. Im Abschnitt **Verkettung** des Aufgabendialogs legst du das fest (noch nicht zu sehen? *Hinzufügen* → **+ Verkettung**): links die **Vorgänger** (müssen zuerst erledigt sein), rechts die **Nachfolger** (warten auf diese Aufgabe). Tippe in das Suchfeld (Titel, Nummer, Kunde oder Projekt) und wähle die Aufgabe; mit ✕ löst du die Verkettung wieder. Eine Aufgabe kann **beliebig viele Vorgänger und Nachfolger** haben. Das Verketten wirkt sofort und hängt nicht am Speichern des Dialogs.

![Screenshot: Unteraufgaben und Verkettung im Aufgaben-Dialog](screenshots/aufgabe-verkettung.png)

Nicht möglich sind Kreise (A→B→A), die Verkettung einer Aufgabe mit sich selbst, doppelte Verkettungen und die Verkettung einer Hauptaufgabe mit ihrer eigenen Unteraufgabe. **Erledigte oder archivierte** Vorgänger blockieren nicht mehr; **zurückgestellte** zählen als offen.

- **Feste Reihenfolge:** Ein Nachfolger wird nie vor seinem Vorgänger geplant. Das gilt für jede Verkettung, für Fristen und für die Arbeitstage im Kalender, auch wenn beide Aufgaben bei verschiedenen Personen liegen. Später darf der Nachfolger beliebig liegen.
- **Derselbe Tag** ist möglich, solange beide Aufgaben in den Arbeitstag passen. Beispiel mit 8 Stunden je Tag: Braucht der Vorgänger am Montag 6 Stunden und der Nachfolger 4, beginnt der Nachfolger am Montag mit 2 Stunden und wird am Dienstag fertig. Seine früheste Frist ist dann Dienstag.
- **Frist zu früh:** Setzt du eine Frist vor das Ende des Vorgängers, wird sie nicht gespeichert. Die Meldung nennt den frühesten Termin; im Aufgabendialog übernimmst du ihn mit einem Klick. Wird eine Frist nur durch mehr Aufwand oder einen anderen Zuständigen zu früh, rückt sie von selbst nach. Auch Termine aus der ERP-Schnittstelle, vom Zieltermin oder vom Meilenstein werden auf den frühesten Termin gesetzt.
- **Vorgänger verschiebt sich:** Rückt er nach hinten, rücken Nachfolger, die sonst zu früh lägen, samt ihrer Folgekette mit. Eine Meldung nennt die neuen Termine, die Aufgabenhistorie hält sie fest, und betroffene Kollegen sehen einen Hinweis an der Glocke. Rückt der Vorgänger nach vorn, bleiben die Nachfolger stehen. Erledigte und zurückgestellte Aufgaben werden nie verschoben.
- **Nachfolger neu planen:** Das Verketten allein verschiebt nichts, und bestehende Planung bleibt stehen, bis du Frist, Aufwand oder Zuständigen änderst oder die Spalte neu planst. Dabei kommt ein Vorgänger so früh an die Reihe, wie es sein dringendster Nachfolger braucht. Liegen Aufgaben der Kette zu früh, steht im Abschnitt *Verkettung* ein Hinweis mit dem Knopf **Nachfolger neu planen**. Er zeigt die neuen Termine zur Auswahl. Sind nur Arbeitstage betroffen, verteilt er sie sofort neu.
- **Vorgänger noch nicht geplant:** Hat ein Vorgänger weder Frist noch Arbeitstage, bekommt der Nachfolger noch keine Arbeitstage. Im Kalender steht dann *wartet auf die Planung des Vorgängers*. Eine Frist kannst du trotzdem setzen.
- **Status:** Eine Aufgabe mit offenen Vorgängern trägt auf der Board-Kachel und in „Meine Aufgaben“ die Pille **wartet auf n**; ein Zähler *Vorgänger → Nachfolger* (Kettensymbol) zeigt die Verkettung. Setzt du sie auf *In Bearbeitung* oder *Erledigt*, fragt das Programm nach und nennt die offenen Vorgänger. Du kannst trotzdem fortfahren. Bei der Sammel-Statusänderung kommt eine gemeinsame Rückfrage.
- **Projektplan und Zieltermin-Risiko:** Verspätet sich ein Vorgänger, läuft das durch die Kette in Prognose, Ampel und Zieltermin-Risiko ein, mit dem Grund *wird wegen des Vorgängers erst später fertig — Frist zu früh*. Verkettete Karten tragen das Kettensymbol (Tooltip: *Wartet auf* / *Danach folgt*). Ziehst du eine Karte vor ihren Vorgänger, weist die Leiste darauf hin; beim Speichern bleibt diese Karte als ungespeichert stehen. Nur Aufgaben desselben Projekts gehen in die Risikorechnung ein.
- **Glocke:** Wird ein Vorgänger erledigt und hat die Folgeaufgabe danach keinen offenen Vorgänger mehr, erhält der Zuständige (bei Aufgaben im Eingang der Projektleiter) den Hinweis **Startbereit**; Klick öffnet die Aufgabe.
- **Sichtbarkeit:** Aufgaben, die du nicht sehen darfst, erscheinen nicht mit Titel; die Liste nennt nur ihre Anzahl.

<!-- help: modal.email -->
### E-Mail-Entwurf
**✉️ E-Mail senden** öffnet ein Overlay mit *An:*, *Betreff:* und dem vorformulierten Text. **✉️ E-Mail** öffnet den Entwurf im lokalen Mail-Programm (`mailto:`). Der Betreff enthält immer die Nummer. Fehlt die Empfänger-Adresse, muss sie beim Mitarbeiter hinterlegt werden (Admin → Mitarbeiter).

<!-- help: modal.calendar -->
### Aufgabe in den Kalender übergeben
Im Aufgabendialog übergibt **In Kalender** (Menü **⋯** oben rechts) die Aufgabe als Termin an dein Kalenderprogramm. Der Termin beginnt um **08:00**, das Ende ist der Beginn plus die geplante Dauer. Ist die Aufgabe **tagesgenau verplant**, entsteht ein Termin je Planungstag (mit den dort verplanten Stunden, Titel mit „(1/3)“), sonst ein Termin am **Fälligkeitstag** (Dauer = Aufwand, höchstens 8 Stunden, ohne Aufwand 1 Stunde). Übergabe als **.ics-Datei** (Outlook, Apple Kalender, Thunderbird; ein erneuter Export aktualisiert die Termine statt sie zu verdoppeln) oder per **Direktlink** für Google Kalender und Outlook im Web. Eine Anmeldung beim Kalenderanbieter ist nicht nötig. Für alle eigenen Aufgaben dauerhaft gibt es das **Kalender-Abo** (Konto-Menü → Benutzereinstellungen).

<!-- help: modal.delete -->
### Aufgabe löschen oder archivieren
**Aufgabe löschen** (Menü **⋯** oben rechts im Aufgabendialog bzw. 🗑 in der Mehrfachauswahl) dürfen **Administratoren** und Benutzer, denen der Admin das Recht *Darf Aufgaben löschen* gegeben hat. Hat eine Aufgabe **gebuchte Zeiten**, lässt sie sich nicht löschen — die Zeiten sind Abrechnungsgrundlage; die Meldung nennt die gebuchten Stunden. Solche Aufgaben werden **archiviert**: Status *Erledigt* setzen, dann ☰ → **Archiv** → *Erledigte älter als 4 Wochen archivieren*. Archivierte Aufgaben verschwinden vom Board, bleiben aber auswertbar und lassen sich mit **↩ Wiederherstellen** zurückholen ([Archiv](#archiv)).

---

<!-- help: board.cards -->
## 5. Aufgabenkarten: Badges & Symbole

![Screenshot: Aufgabenkarte mit Badges](screenshots/card-badges.png)

| Symbol / Badge | Bedeutung |
|---|---|
| **NEU** | In den letzten 24 Stunden erstellt. |
| Farbpunkt vorn | Priorität (grün/gelb/rot). |
| Durchgestrichener Titel | Status *Erledigt*. |
| **↳ Hauptaufgabe** | Diese Kachel ist eine Unteraufgabe; verweist auf die übergeordnete Aufgabe. |
| **⏳ Wartet auf Rückmeldung** | Aufgabe wartet auf eine Rückmeldung (rote Kachelfärbung). |
| **📌 Manuell planen** | Auto-Verteilung fand keine freie Kapazität — bitte manuell zuweisen (blaue Kachelfärbung). |
| **⚑ Zieltermin** (rot) | Die Aufgabe gefährdet den Zieltermin ihres Projekts: ihre Prognose (Frist bzw. letzter verplanter Tag) liegt danach. Der Tooltip nennt Projekt, Zieltermin und Prognose. Bleibt auch in der kompakten Ansicht und in „Meine Aufgaben" sichtbar. Details: [Zieltermin, Risiko und Fortschritt](#zieltermin-risiko-und-fortschritt). |
| **✔ Quellsystem geschlossen** | Das Ticket wurde im ERP/CRM geschlossen. |
| **📁 Projekt** | Zugeordnetes Projekt. |
| **⑂ n** | Anzahl Unteraufgaben. |
| **≈ h** | Geschätzter Aufwand (8 h = 1 Tag). |
| **🔔 Datum** | Wiedervorlage (orange, wenn fällig). |
| **Frist** + **+1W** | Fälligkeitsdatum (rot, wenn überfällig). **+1W** verschiebt die Frist um eine Woche. Danach fragt ein Dialog, ob eine Erinnerungs-E-Mail an den Mitarbeiter vorbereitet werden soll — **Ohne E-Mail** oder Escape beendet ohne Mail, die Frist bleibt in beiden Fällen verschoben. Ist beim Mitarbeiter keine E-Mail-Adresse hinterlegt, entfällt die Frage. |
| Status-Badge | *In Bearbeitung / Erledigt / Zurückgestellt* (bei *Neu* kein Badge). |
| **✓** | Schnell als erledigt markieren. |

**Spaltenköpfe** sind zweizeilig. Oben stehen der Mitarbeitername bzw. **Eingang**, der Farbpunkt und das Team-/Standort-Logo. Darunter links die Anzahlen *„4 offen · 1 zurückgest."* und rechts die **Kapazität** als *„14 / 64 h"* — eingeplante Stunden von der verfügbaren Netto-Kapazität (Wochenstunden abzüglich Puffer, Pflege unter Admin → Mitarbeiter).

Die Kapazität gilt für den **Planungszeitraum**: ab heute, normalerweise zwei Wochen. Den Zeitraum stellt der Admin für alle ein (Admin → Budget & Zeiten → Planungszeitraum); der Tooltip nennt ihn mit Enddatum. Der Spaltenkopf nennt damit dieselbe Zahl wie die Bestätigungsmaske beim Verteilen. Gezählt wird der **Restaufwand** offener, nicht zurückgestellter Aufgaben, nicht der volle Aufwand: gebuchte Zeit ist schon erledigt. Liegt die Frist im Fenster, zählt der ganze Restaufwand. Bei späterer oder ohne Frist zählt nur, was die Tagesplanung in das Fenster legt. Aufgaben ohne Frist und ohne Planung zählen als Grundlast mit. **Rot** heißt überbucht. Ein **—** heißt, dass für diese Person keine Wochenstunden gepflegt sind. Solange **überhaupt niemand** Wochenstunden hat, bleibt die Kapazität ganz weg — der Kopf zeigt dann nur die Anzahlen. Der Tooltip nennt die Auslastung in Prozent sowie Wochenstunden und Puffer.

Ein Unterschied, der wichtig ist: **die Anzahlen folgen dem Kunden- und Suchfilter, die Kapazität nicht.** Sie rechnet immer über alle Aufgaben der Person — sonst ließe ein gesetzter Filter eine überbuchte Person frei aussehen.

Über **+ Aufgabe hinzufügen** legst du direkt in dieser Spalte an. Spalten lassen sich am Kopf verschieben (bei Gruppierung nur innerhalb ihrer Gruppe) und an der Kante in der Breite ziehen (Doppelklick = zurücksetzen).

### Spaltengruppen

Siehst du Mitarbeiter aus mehr als einem Team oder Standort, stehen die Spalten gruppenweise unter einer Leiste. Ein Klick auf die Leiste klappt die Gruppe zu einem schmalen Register zusammen und wieder auf — wie eine Gruppierung in Excel. Zugeklappt zeigt das Register oben die Anzahl offener Aufgaben und die Auslastung in Prozent (die Stunden stehen im Tooltip), darunter senkrecht den Namen. **Umschalt+Klick** auf eine Leiste klappt alle Gruppen gleichzeitig auf bzw. zu; dasselbe leisten die Schaltflächen **Alle einklappen** und **Alle ausklappen** über dem Eingang. Die Leiste nennt die **offenen Aufgaben** der Gruppe und die **Kapazität** als Summe aller Spalten darin (*„120 / 256 h"*, Auslastung in Prozent im Tooltip). Ein **roter Punkt** heißt: mindestens eine Person der Gruppe ist überbucht — auch wenn die Gruppe in Summe noch Luft hat. Wie im Spaltenkopf folgt die Anzahl den Filtern, die Kapazität nicht. Ist wenig Platz (schmale Gruppe oder langer Name), zeigt die Leiste die Auslastung in Prozent statt der Stunden.

**Gruppen verschieben:** Ziehe eine Leiste (auch ein zugeklapptes Register) nach links oder rechts, um die ganze Gruppe umzusetzen; mit der Tastatur geht es über `Alt` + `←` / `→` auf der fokussierten Leiste. Team- und Standort-Gruppierung teilen sich dabei eine Reihenfolge. Dein eigenes Spalten-Layout ohne Gruppierung bleibt davon unberührt.

**Treffer in zugeklappten Gruppen:** Suchst du oder filterst du nach Kunde oder Projekt, nennt jede Leiste die Zahl der **Treffer** statt der offenen Aufgaben. Ein zugeklapptes Register mit Treffern bekommt eine farbige Kante, damit nichts unbemerkt bleibt.

**Gruppierung wählen:** Unter **☰ → Darstellung → Spalten gruppieren** wählst du *Nicht gruppieren*, *Nach Team* oder *Nach Standort*. Ohne eigene Wahl gruppiert das Board automatisch (Team vor Standort). Ergibt die gewählte Dimension nur eine Gruppe — auch weil der Team-Filter nur eine übrig lässt —, entfällt die Leiste. Mitarbeiter ohne Zuordnung stehen unter *Ohne Team* bzw. *Ohne Standort*. Die Spaltenreihenfolge innerhalb der Gruppen merkt sich das Board getrennt von deinem eigenen Spalten-Layout: Schaltest du die Gruppierung aus, stehen die Spalten wieder genau so, wie du sie eingerichtet hast. Beim Verschieben einer Aufgabe per Tastatur (**Strg+←/→**) werden zugeklappte Gruppen übersprungen. Hältst du beim Ziehen eine Aufgabe kurz über ein zugeklapptes Register, klappt die Gruppe auf. Zugeklappte Gruppen und die Auswahl merkt sich dein Benutzerkonto.

---

<!-- help: time.dialog -->
## 6. Zeiterfassung

Erreichbar über **⏱ Zeiterfassung** oben im Kopf des Aufgaben-Dialogs. Buchung erfolgt in 15-Minuten-Schritten pro Ticket. Zeiten in einem vom Administrator **gesperrten Monat** lassen sich nicht mehr anlegen, ändern oder löschen (siehe [Zeitauswertung](#zeitauswertung-monatsauswertung)).

![Screenshot: Zeiterfassung](screenshots/zeiterfassung.png)

| Feld | Bedeutung |
|---|---|
| *Datum* | Buchungstag (Standard: heute). |
| *Mitarbeiter* | Vorbelegt mit dem eigenen verknüpften Mitarbeiter, änderbar. Buchen kannst du für dich und für Personen, deren Spalte du siehst. |
| *Leistungsart* | z. B. Abrechenbar / Gewährleistung / Hotline (pflegt der Admin). Arten, die nicht gegen das Budget zählen, lösen keine Budgetprüfung aus. |
| *Von* / *Bis* | Uhrzeiten (15-Min-Raster) — **oder** … |
| *Dauer (h)* | … nur die Dauer eintragen (z. B. `1,5`); die Zeiten werden dann ab 00:00 abgeleitet. Je Person und Tag sind höchstens 24 Stunden möglich. |
| Leistungstext | Was wurde gemacht? |
| ⚠️ Budgetüberschreitung — Begründung | Erscheint, sobald die Summe aller Zeiten der Aufgabe das Budget (Aufwand) über die Toleranz hinaus übersteigt. Bei einer Hauptaufgabe zählen die Zeiten ihrer Unteraufgaben mit; eine Buchung auf eine Unteraufgabe prüft zusätzlich das Budget der Hauptaufgabe: Grenze = Budget × (1 + Toleranz). Die Toleranz in Prozent legt der Admin unter Admin → Budget & Zeiten → Budgetregeln fest. Ohne Aufwand findet keine Prüfung statt. **Pflichtfeld**; nachträglich nur durch Admins änderbar. |

**Buttons:** *Speichern* · **🤖 Speichern mit KI-Text** (formuliert den Leistungstext im Hintergrund per KI aus und speichert sofort) · *Abbrechen*.

Die Liste unten zeigt alle Einträge (Datum, Mitarbeiter, Leistungsart, Von–Bis, Stunden, Erfasst von) mit Summen je Leistungsart und einer Gesamtsumme. **Bearbeiten/Löschen** darf nur der Ersteller oder ein Admin.

**Budget nicht freigegeben.** Ist das [Budget der Aufgabe](#budget-freigeben) nicht freigegeben, steht oben im Dialog ein Hinweis. Je nach Einstellung des Admins ist **Speichern** gesperrt (Standard), das Programm weist beim Speichern darauf hin oder es gibt keine Einschränkung. Bei gesperrter Zeiterfassung kannst du vorhandene Einträge noch korrigieren, kürzen und löschen. Für Unteraufgaben zählt die Freigabe der Hauptaufgabe.

<!-- help: budget.clarification -->
### Budgetklärung
Liegt die **Prognose** einer Aufgabe (gebuchte Stunden, die gegen das Budget zählen, plus [Restaufwand](#restaufwand-und-prognose)) über ihrem **Budget**, ist die Differenz *in Klärung*. Das gilt für Aufgaben mit freigegebenem Budget und für **Ad-hoc-Aufgaben**. Die Stunden in Klärung stehen als Kennzahl im Überblick der [Projektseite](#projektseite), im Portfolio und in Soll/Ist.

Geklärt wird im Dialog *Budget prüfen und klären*. Er öffnet sich über die [Glocke](#glocke-meldungen) oder über **Klären** im Überblick der Projektseite (Aufgaben ohne Projekt: nur über die Glocke). Entscheiden dürfen Planer, Administratoren und der Projektleiter. Je Aufgabe gibt es drei Ausgänge, auch kombiniert und anteilig; unter den Feldern steht, was danach noch offen ist:
- **Umbuchen aus** dem unverteilten **Projektbudget** oder dem **ungenutzten Budget** einer anderen Aufgabe desselben Projekts (deren Budget minus Prognose). Mehr als ungenutzt ist, lässt das Programm nicht zu. Die Umbuchung steht im Verlauf beider Aufgaben.
- **Nachtrag** — der Auftraggeber gibt die Stunden frei. Hat das Projekt ein Projektbudget, steigt es um diese Stunden.
- **Gewährleistung** — so viele bereits gebuchte Stunden wechseln auf die [Leistungsart für Gewährleistung](admin-handbuch.md); die neuesten Einträge zuerst, ein Eintrag wird bei Bedarf geteilt. Sie zählen danach nicht mehr gegen das Budget.

Beispiel: Eine Ad-hoc-Aufgabe hat 4 h Aufwand, gebucht sind 6 h, ein Budget gibt es nicht: 6 h sind in Klärung. 2 h Umbuchung aus einer anderen Aufgabe und 4 h Gewährleistung schließen die Klärung.

<!-- help: modal.adhoc -->
### Ad-hoc-Aufgabe
Support-Fälle müssen sofort bearbeitet werden, bevor jemand ein Budget freigibt. Dafür gibt es im Aufgabendialog im Block *Budget* den Haken **Ad-hoc-Aufgabe (sofort buchbar)**. Aufgaben aus Tickets (ERP, HubSpot, Outlook) haben ihn von Anfang an. Auf eine Ad-hoc-Aufgabe kannst du immer Zeit buchen, auch im Projekt und auch bei der Einstellung *Nicht möglich*. Was über das Budget hinausgeht, landet in der [Budgetklärung](#budgetklärung). **Aufgaben ohne Projekt** sind ebenfalls immer buchbar; normale Projektaufgaben ohne Freigabe bleiben je nach Einstellung gesperrt.

<!-- help: review.overbooking -->
### Überbuchungen prüfen (Projektleiter)
Wird bei einer Zeitbuchung das Budget überschritten, verlangt die Maske eine **Begründung**. Nach dem Speichern prüft die KI diese Begründung im Hintergrund (die Buchung gilt sofort): Eine **plausible** Begründung ohne Signalwort gilt als freigegeben. Alles andere — unklare Begründung, ein Signalwort (Admin → KI-Skills), KI nicht erreichbar — bleibt **offen** und landet beim **Projektleiter** (ist am Projekt keine Person als Projektleiter eingetragen, bei den Admins). Bucht der Projektleiter selbst, ist die Überbuchung sofort freigegeben.

Offene Fälle stehen in der [Glocke](#glocke-meldungen) als **Überbuchung prüfen: …**. Ein Klick öffnet den Dialog *Budget prüfen und klären*. Er zeigt je Fall Mitarbeiter, Zeit, Buchungstext, Text der Überbuchung und die **KI-Einschätzung** und bietet drei Entscheidungen:
- **OK** — Überbuchung akzeptiert.
- **Auf Gewährleistung setzen** — die ganze Buchung wird Gewährleistung (nicht abrechenbar).
- **Zeit aufteilen** — Std. Gewährleistung eintragen; die Buchung wird gekürzt, der Gewährleistungsteil entsteht als eigener Eintrag (Viertelstunden, Abrechenbar zuerst).

**Budget-Hinweis.** Zusätzlich meldet die Glocke dem Projektleiter, dass das Budget einer Aufgabe überschritten wurde („Budget überschritten“: Soll, Ist, Überschreitung, genannte Begründung). *Aufgabe öffnen* springt zur Aufgabe. Ohne Projektleiter am Projekt gibt es keinen Hinweis.

<!-- help: time.report -->
### Zeitauswertung (Monatsauswertung)
☰ → **Zeitauswertung** *(für Administratoren, Planer und Projektleiter)*. Der Dialog zeigt die **Ist-Stunden** eines Zeitraums, getrennt **je Projekt**, **je Auftraggeber**, **je Mitarbeiter** und **je Leistungsart**. Jede Zeile nennt die Stunden gesamt und davon **gegen Budget** (ohne Leistungsarten wie Gewährleistung, die nicht gegen das Budget zählen). Standard ist der **Vormonat**; mit *Vormonat* und *Dieser Monat* oder über **Von** und **Bis** wählst du den Zeitraum frei. **Excel exportieren** liefert dieselben vier Tabellen und alle Einträge als eigene Blätter.

![Screenshot: Zeitauswertung](screenshots/zeitauswertung.png)

Administratoren und Planer sehen alle Projekte, ein **Projektleiter** sieht nur seine Projekte. Gesperrte Monate im Zeitraum nennt die Kopfzeile (🔒).

**Gesperrter Monat:** Hat der Administrator einen Monat gesperrt (z. B. nach der Abrechnung), lassen sich Zeiten darin nicht mehr anlegen, ändern oder löschen, auch nicht über die App oder MCP. Die Meldung nennt den Monat; wende dich für Korrekturen an den Administrator.

<!-- help: time.export -->
### Zeiterfassungs-Export (Excel)
☰ → **Zeiterfassungs-Export (Excel)** *(nur für Administratoren)*. Der Dialog fragt **Von**, **Bis** und einen **Mitarbeiter** ab; alle drei Angaben sind optional, ohne Angabe kommt der gesamte Bestand; **⬇ Excel exportieren** lädt eine Excel-Datei mit allen Zeiteinträgen des Zeitraums inkl. Ticket, Aufgabe, Leistungstext und Über-Budget-Begründung. Für die Übergabe an Drittsysteme siehe [Schnittstellen → Zeiterfassungs-Export](schnittstellen.md#5-zeiterfassungs-export-für-drittsysteme).

---

<!-- help: view.overview -->
## 7. Weitere Sichten

<!-- help: view.mytasks -->
### Meine Aufgaben

Nur die Aufgaben **eines** Mitarbeiters, vorbelegt mit deinem eigenen (Verknüpfung Benutzer → Mitarbeiter, Pflege durch den Admin). Über die Auswahl neben dem Titel öffnest du dieselbe Sicht für eine andere Person — nur für die, die du auch im Board sehen darfst.

![Screenshot: Meine Aufgaben, nach Kunde](screenshots/meine-aufgaben.png)

- **Woche:** Jede Zeile ist eine Kalenderwoche, daneben ihre Aufgaben; bei breitem Fenster stehen mehr Kacheln nebeneinander. Ganz oben steht **Zu planen** mit allen Aufgaben ohne Termin, darunter **Überfällig**, dann die aktuelle Woche (blau, „diese Woche") und immer die nächsten sieben Wochen — freie Wochen stehen als schmale Zeile da. Links je Woche Anzahl und **geplante Stunden gegen deine Netto-Wochenkapazität** (rot nur bei Überbuchung).
- **Kunde:** Jede Zeile ist ein Kunde (sortiert nach der dringendsten Frist), daneben alle seine Aufgaben, auch die ohne Termin.
- **Kalender:** Tageszellen für Monat oder Woche, siehe [Kalender in „Meine Aufgaben“](#kalender-in-meine-aufgaben).
- **Frist verschieben:** Kachel in eine andere Woche ziehen — die Frist rückt auf denselben Wochentag der Zielwoche (Samstag/Sonntag → Freitag, nie vor heute). Eine Aufgabe aus **Zu planen** bekommt den Freitag der Zielwoche; zurück nach **Zu planen** gezogen, verliert sie ihren Termin. Per Tastatur: Kachel fokussieren, **Strg+↑/↓** verschiebt um eine Woche (bei einer Aufgabe ohne Termin plant **Strg+↓** sie in die aktuelle Woche ein). Nur in der Wochenansicht.
- **Status setzen:** Klick auf die Status-Pille der Kachel öffnet die Auswahl — ohne den Aufgaben-Dialog.
- **Erledigte** (der letzten 14 Tage) und **Zurückgestellte** lassen sich je per Häkchen gedämpft einblenden; beides ist anfangs aus.
- Die **Kundensuche** und die **Freitextsuche** im Kopf gelten auch hier; Status-, Team- und Sortierfilter des Boards bewusst nicht.
- Anordnung, Monat/Woche und Häkchen merkt sich dein Konto. Die gewählte Person und der angezeigte Monat gelten nur bis zum Neuladen — beim nächsten Öffnen stehen wieder deine eigenen Aufgaben da.
- Der Knopf **Abwesenheit** öffnet den Dialog [Abwesenheit melden](#abwesenheit-melden) für die gerade angezeigte Person.

<!-- help: view.mytasks.calendar -->
### Kalender in „Meine Aufgaben“
Die Anordnung **Kalender** zeigt echte Tageszellen, umschaltbar zwischen **Monat** und **Woche**; mit ‹ › blättern, **Heute** springt zurück. Im Monat steht je Tag eine kompakte Zeile pro Aufgabe (bei mehr als drei „+n weitere" — öffnet die Woche), in der Woche die vollen Kacheln. Links je Woche die Kalenderwoche und dieselbe Kapazitätsangabe wie in der Wochenansicht; ein Klick auf die KW öffnet die Woche. Abwesenheiten der Person liegen als farbiger Balken in den Tagen (halbe Tage halb breit), darüber zeigt das **Team-Band**, wer aus dem Kollegium an welchem Tag fehlt. **Seit v2.154** zeigt ein zweiter, blauer Balken zusätzlich die tatsächlich verplanten Arbeitstage einer mehrtägigen Aufgabe — läuft eine Aufgabe über mehrere Tage, zieht sich der Balken durchgehend über diese Tage, auch über eine Wochengrenze hinweg; ein Klick öffnet die Aufgabe. Ein Tag wird bis zur Netto-Tageskapazität (Wochenstunden abzüglich Puffer, verteilt auf die Arbeitstage) aufgefüllt, mehrere Aufgaben teilen sich also einen Tag — in der Woche steht im Balken, wie viele Stunden die Aufgabe an diesem Tag belegt, im Monat erscheinen höchstens zwei Balken plus „+n weitere geplant". Erledigte und zurückgestellte Aufgaben geben ihre Tage frei. **Planung neu berechnen** plant die offenen Aufgaben der angezeigten Person nach Priorität und Frist neu — die eigene Planung kann jeder neu berechnen, die eines Kollegen nur ein Admin. Über dem Raster stehen **Zu planen** und — falls vorhanden — **Überfällig (vor diesem Zeitraum)**.

![Screenshot: Kalender in „Meine Aufgaben“](screenshots/meine-aufgaben-kalender.png)

- **Frist setzen:** Aufgabe auf einen Tag ziehen — die Frist wird **genau dieser Tag** (anders als in der Wochenansicht). Vergangene Tage sind kein Ziel; Wochenende oder ein Tag, an dem die Person fehlt, sind erlaubt, die Meldung weist darauf hin. Nach **Zu planen** gezogen, verliert die Aufgabe ihren Termin. Per Tastatur: Aufgabe fokussieren, **Strg+←/→** um einen Tag, **Strg+↑/↓** um eine Woche.
- **Abwesenheit:** Klick auf die Tageszahl (Tooltip *Abwesenheit an diesem Tag melden*) öffnet [Abwesenheit melden](#abwesenheit-melden) mit diesem Datum, Klick auf einen Balken öffnet die Abwesenheit zum Bearbeiten — beides nur, wo du die Abwesenheit auch ändern darfst; sonst ist die Tageszahl nicht anklickbar.

<!-- help: view.mytasks.events -->
### Termine im Kalender
Ist ein Kalender verbunden (Benutzereinstellungen → **Kalender verbinden** oder zentral durch den Administrator), erscheinen die Termine gestrichelt umrandet in den Tagen, 7 Tage zurück bis 60 Tage voraus. Sie lassen sich nicht ziehen. Den Betreff sehen du, Planer und Admins, Kollegen nur „Belegt“; bei privaten Terminen siehst nur du ihn. Neue Termine kommen alle 15 Minuten dazu. Fällt der Abruf aus, bleibt der letzte Stand mit Zeitangabe stehen.

- **Wirkung auf die Planung** (wenn vom Administrator eingeschaltet): Termine gehen je nach Einstellung zuerst vom Planungspuffer oder direkt von der planbaren Zeit ab. Der Tooltip der Kapazität nennt die Stunden.
- **Überbuchte Tage** zeigen „… h zu viel“. Aufgaben verschieben sich nie von selbst, erst **Planung neu berechnen** verteilt sie neu.
- **Jour fixe und andere Termine mit Aufgabe:** Termin anklicken und mit einer Aufgabe **Verknüpfen** oder **Als Aufgabe übernehmen**, bei Serien auf Wunsch **Für die ganze Serie**. Die Zeit zählt dann nur noch über die Aufgabe. **Verknüpfung lösen** macht das rückgängig.
- **Ganze Serie:** *Für die ganze Serie* mit **Als Aufgabe übernehmen** legt eine [wiederkehrende Aufgabe](#wiederkehrende-aufgaben-jour-fixe-serie) an. Sie läuft zunächst bis zum letzten abgerufenen Termin; das Ende stellst du in der Aufgabe um. Verknüpfst du die Serie mit einer wiederkehrenden Aufgabe, gelten in den nächsten 60 Tagen Tage und Dauer aus dem Kalender, danach die eingestellte Regel. Das Budget folgt weiter der Regel.
- Über **In Kalender** exportierte Aufgaben erkennt die App am Kennzeichen oder am Betreff (Nummer und Titel) und zählt sie nicht doppelt. Ohne Nummer oder nach dem Umbenennen gelingt das bei Direktlinks nicht; dann den Termin verknüpfen.

<!-- help: absence.report -->
### Abwesenheit melden

☰ → **Abwesenheit melden** oder der Knopf **Abwesenheit** in „Meine Aufgaben". Du meldest dich selbst ab; Administratoren können es für jeden Mitarbeiter. Eine Freigabe gibt es nicht — die Abwesenheit gilt sofort.

![Screenshot: Abwesenheit melden](screenshots/abwesenheit-melden.png)

Beim Anlegen kannst du optional eine **Notiz** (max. 500 Zeichen) eintragen; sie wird mit der Abwesenheit gespeichert.

**Wer sieht was?** Kollegen sehen nur **Abwesend** und den Zeitraum. Die Art (z. B. Krank) und die Notiz sehen du selbst, Planer und Administratoren.

- **Links:** Mitarbeiter, Art (Urlaub, Krank, Fortbildung, Sonstiges), Von und Bis. Unter jedem Datum wählst du, ob der Tag ganz zählt oder nur halb — **ab mittags** am ersten Tag, **bis mittags** am letzten.
- **Rechts** siehst du vor dem Speichern, was die Abwesenheit bewirkt: wie viele **Arbeitstage** wegfallen (nur die Arbeitstage dieses Mitarbeiters zählen), wie viele **Stunden Kapazität** das kostet, und welche **offenen Aufgaben** in diesem Zeitraum fällig sind — ein Klick öffnet die Aufgabe. Überschneidet sich der Zeitraum mit einer bereits erfassten Abwesenheit, steht dort ein Hinweis.
- Nach dem Speichern sinkt die Kapazität sofort überall: im Spaltenkopf, in der Auslastung, in „Meine Aufgaben" und bei der automatischen Verteilung.
- **Sind Aufgaben betroffen, öffnet sich direkt danach die Aktionsliste** „Betroffene Aufgaben klären". Je Aufgabe (mit Titel, Kunde, Beschreibungsanfang, nächstem Schritt und Frist) entscheidest du: **Ignorieren** (bleibt, wie es ist), **Verschieben** (neue Frist, vorbelegt mit dem ersten freien Arbeitstag nach der Abwesenheit) oder **Umverteilen** (an eine andere Person, mit deren freier Kapazität daneben). Über „Alle Zeilen" setzt du eine Entscheidung für alle. **Entscheidungen übernehmen** schreibt alles und öffnet einen Mail-Entwurf an den Mitarbeiter mit allen verschobenen und übergebenen Aufgaben — am Ende steht je betroffenem Kunden dessen Hauptansprechpartner (Name, Mail, Telefon) aus dem Kundenstamm — die Kunden schreibst du selbst an. Hat jemand eine Aufgabe zwischenzeitlich geändert, wird sie nicht überschrieben, sondern mit Grund genannt. **KI-Vorschlag** schlägt für alle Zeilen auf einmal eine Umverteilung vor — nie an die abwesende Person, nach Eignung und freier Kapazität; die Zeilen erscheinen als „Umverteilen“ mit einer kurzen Begründung. Aufgaben, die niemand mehr aufnehmen kann, werden rot markiert und bleiben bei der bisherigen Person. Geschrieben wird erst mit „Entscheidungen übernehmen“, und jede Zeile lässt sich vorher von Hand ändern. **Später** schließt die Liste ohne Änderung; über den Knopf „n Aufgaben klären" in der Liste der Abwesenheiten kommst du jederzeit zurück.
- Darunter stehen die **laufenden und kommenden Abwesenheiten** der Person; über den Stift bearbeitest du einen Eintrag oder löschst ihn.
- **Feiertage** pflegt der Administrator. Sie sind ganze freie Tage: sie senken die Kapazität wie ein Abwesenheitstag, zählen innerhalb deiner Abwesenheit aber nicht doppelt und erscheinen im Kalender getönt mit ihrem Namen.
- Ist dein Konto mit keinem Mitarbeiter verknüpft, kann der Dialog nichts speichern — das holt ein Administrator unter Admin → Benutzer nach.

<!-- help: view.workload -->
### Auslastung
Erreichbar über das Balken-Icon in der Kopfzeile.

![Screenshot: Auslastungssicht](screenshots/auslastung.png)

Matrix **Mitarbeiter × Woche** (aktuelle + Folgewochen), plus Spalten *Überfällig*, *ohne Frist* und *Σ offen*. Eine Woche zeigt den **Restaufwand**, den die Tagesplanung in diese Woche legt: eine 80-h-Aufgabe mit 20 h gebuchter Zeit verteilt also 60 h auf ihre restlichen Planungstage. Was bis zur Frist nicht eingeplant werden konnte, steht in der Woche der Frist, damit Überbuchung sichtbar bleibt. Tage, an denen geplant, aber nicht gebucht wurde, plant die App am nächsten Tag automatisch auf freie Tage neu ein. *ohne Frist* zeigt nur Aufgaben ohne Planung im Zeitraum. Jede Zelle zeigt Anzahl und Stundensumme; die Farbe zeigt die Auslastung gegen die Netto-Kapazität (Wochenstunden minus Puffer):

- **Füllung** der Zelle von unten = Auslastung (Stunden ÷ Netto-Kapazität, volle Zelle = 100 %); die Zahl steht in der Zelle. Die Farbe folgt der Skala gelb (bis ~50 %, wenig Last) → grün (~50–80 %, gut) → orange (ab ~80 %, knapp)
- **Rot** nur bei **Überbuchung (> 100 %)** und bei Wochen, die verplant sind, obwohl niemand da ist; Unterauslastung ist gelb, ein Planungsbefund ohne Alarm

**Drilldown:** Ein Klick auf eine Zelle (auch *Überfällig* und *ohne Frist*) öffnet rechts ein Seitenpanel mit den Aufgaben dieses Mitarbeiters in dieser Woche, samt Stunden, Kapazität und Abwesenheit. Ein Klick auf eine Aufgabe öffnet den Aufgabendialog, `Esc` schließt das Panel. In der Kopfzeile stehen *Auslastung* und *Portfolio* als zusammengehöriges Paar nebeneinander.

Eine **Ø-Zeile** zeigt die Team-Auslastung je Woche. Der Team-Filter des Boards wirkt hier mit. Ohne gepflegte Wochenstunden/Schätzungen fällt die Anzeige auf reine Aufgaben-Anzahl zurück. Abwesenheiten/Feiertage sind in der Kapazität bereits eingerechnet; Wochen ohne Aufgabe, aber mit Abwesenheit zeigen „abw." statt leer zu bleiben. Ein Knopf an jeder Zeile (sichtbar beim Darüberfahren, nur für die eigene bzw. bei Adminrechten jede Rolle) öffnet die [Abwesenheitsmeldung](#abwesenheit-melden) direkt aus der Ansicht heraus.

<!-- help: view.project.page -->
### Projektseite

![Screenshot: Projektseite, Reiter Überblick](screenshots/projektseite.png)

Alles zu einem Projekt auf einer Seite. Erreichbar über **Projekt** in der Kopfleiste, mit einem Klick auf den Projektnamen einer Kachel, über **Projektseite ›** im Aufgabendialog (neben dem Feld *Projekt*), im Portfolio (Portfolio) und in Stammdaten → Projekte. Oben wählst du **Kunde** und **Projekt**; die Wahl gilt für alle Reiter:

| Reiter | Inhalt |
|---|---|
| **Überblick** | Status, Ampel, Zieltermin, Projektleiter, Warnsignale und die Kennzahlen *Projektbudget*, *Aufwand* (Summe der Schätzungen), *Ist*, *Noch zu verteilen*, *Offene Aufgaben* und *Nachträge*, darunter der Fortschrittsbalken. |
| **Plan** | Der Zeitstrahl mit Meilensteinen (bisher „Projektplan“, siehe unten). |
| **Aufgaben** | Alle Aufgaben des Projekts mit Meilenstein, Mitarbeiter, Status, Frist und Aufwand. Ein Klick auf den Titel öffnet die Aufgabe. |
| **Zeiten** | Der Soll/Ist-Vergleich mit den einzelnen Buchungen je Aufgabe, Zeitraum und Excel-Export (siehe unten). |
| **Einstellungen** | Die Stammdaten des Projekts auf einen Blick. **Projekt bearbeiten** öffnet sie in Stammdaten → Projekte; dort änderst du auch den Status (pausieren, abschließen). |

Alte Lesezeichen auf `#soll-ist` öffnen die Projektseite im Reiter *Zeiten*.

<!-- help: view.project -->
### Projektplan
Der Reiter **Plan** der Projektseite.

![Screenshot: Projektplan / Zeitstrahl](screenshots/projektplan.png)

Zeitstrahl je Projekt: **Kunde** wählen → **Projekt** wählen. Zoom **Woche / Monat / Quartal**, **Heute** springt zur aktuellen Woche, **Historie** zeigt die ganze Vergangenheit. Oben stehen der Zieltermin-Chip, der Fortschrittsbalken, der Zähler überfälliger Aufgaben und der nächste Meilenstein. Aufgaben liegen als Kacheln unter Meilenstein-Fähnchen 🏁; in der Wochen-Ansicht per Ziehen in eine andere Woche verschiebbar (→ **Speichern**). **⬇ Excel-Export** exportiert den Plan — mit Zieltermin, Fortschritt, Risikospalte und rot markierter Woche des Zieltermins im Zeitstrahl.

<!-- help: golive -->
### Zieltermin, Risiko und Fortschritt
Jedes Projekt kann zwei Termine tragen: den **Wunschtermin** (was der Auftraggeber möchte) und den **geplanten Zieltermin** (verbindlich). Gesetzt werden sie in den [Stammdaten → Projekte](#8-stammdaten-pflegen-sofern-berechtigt) über **Zieltermin ändern…** oder direkt im Projektplan über den **Zieltermin-Chip** in der Kopfleiste. Ist nur der Wunschtermin gesetzt, gilt er als Bezugstermin.

**Fristen ableiten.** Jeder Meilenstein hat ein Feld **Wochen vor Zieltermin** (0 = Woche des Zieltermins, negativ = danach, leer = nicht ableiten). Beim Setzen oder Verschieben des Zieltermin öffnet sich eine Vorschau:
- Meilensteine bekommen *Zieltermin − Wochen*; fällt das auf ein Wochenende oder einen (globalen) Feiertag, gilt der Arbeitstag davor.
- Aufgaben **ohne eigene Frist** übernehmen den Termin ihres Meilensteins.
- **Verschiebst** du einen bestehenden Zieltermin, ziehen auch von Hand gesetzte Termine um denselben Abstand mit (Option *„Von Hand gesetzte Termine um denselben Abstand verschieben"*, Standard an). Das gilt für Meilensteine und für alle offenen Aufgaben des Projekts mit Frist — auch ohne Meilenstein. Solche Zeilen tragen das Kennzeichen *mitverschoben*. Ohne die Option bleiben sie stehen.
- Vorbelegt sind abgeleitete und mitverschobene Termine. Termine, die **in der Vergangenheit** lägen, sind markiert und nie vorbelegt.
- Erledigte und zurückgestellte Aufgaben werden nie angefasst, ebenso Aufgaben außerhalb deiner Sichtbarkeit.
- Option *„Tagesplanung der betroffenen Mitarbeiter neu berechnen"* (Standard an): verplant danach alle offenen Aufgaben dieser Mitarbeiter neu nach Priorität und Frist, damit Prognose und Risiko gleich stimmen.
- Option *„Mail-Entwurf an den Ansprechpartner beim Kunden"* (erscheint, wenn sich der geplante Zieltermin ändert und ein Ansprechpartner mit E-Mail gepflegt ist): öffnet nach dem Übernehmen einen Entwurf in deinem Mail-Client.
- Geschrieben wird erst mit **Übernehmen**. Hat jemand einen Termin seit der Vorschau geändert, bleibt er stehen und du bekommst einen Hinweis.

Im Projektplan erscheint zusätzlich *„n Fristen aus Zieltermin ableiten"*, sobald Aufgaben mit Meilenstein noch keine Frist haben. Bekommt eine Aufgabe ohne Frist später einen Meilenstein — auch durch die KI —, übernimmt sie dessen Termin automatisch (abschaltbar unter Admin → Projekte & Aufgaben).

Wie Verschiebungen festgehalten und gemeldet werden, steht unter [Basisplan und Zieltermin-Meldungen](#basisplan-und-zieltermin-meldungen); wie das Risiko je Aufgabe bewertet wird, unter [Risikostufen und Projektfortschritt](#risikostufen-und-projektfortschritt).

<!-- help: golive.baseline -->
### Basisplan und Zieltermin-Meldungen
**Basisplan.** Der erste **geplante** Zieltermin wird samt allen Meilensteinterminen als **Basisplan** eingefroren. Spätere Verschiebungen erscheinen als Abweichung in Arbeitstagen: am Zieltermin-Chip (*„+15 AT ggü. Basisplan"*), an den Meilenstein-Fähnchen (*„+2 W"*), im Zieltermin-Dialog (Spalte *Basisplan*), in den Stammdaten und im Excel-Export. Nach einer vereinbarten Planänderung setzt **Basisplan neu setzen** im Zieltermin-Dialog den aktuellen Stand als neue Grundlage.

**Meldungen.** Wird der geplante Zieltermin verschoben, bekommen der Projektleiter und alle Mitarbeiter mit offenen Aufgaben im Projekt eine Meldung an der Glocke (nicht der, der verschoben hat). Springt die Ampel eines Projekts auf **Rot**, meldet sich die Glocke beim Projektleiter — einmal je Übergang. Ein Klick öffnet den Projektplan des Projekts.

<!-- help: golive.risk -->
### Risikostufen und Projektfortschritt
**Risiko.** Jede offene Aufgabe bekommt eine **Prognose**: das Spätere aus Frist und letztem verplanten Tag der [Tagesplanung](#meine-aufgaben). Daraus folgt eine von vier Stufen:

| Stufe | Bedeutung |
|---|---|
| **Zieltermin gefährdet** | Prognose liegt nach dem Zieltermin — die Karte trägt die rote Pille **⚑ Zieltermin** |
| **Meilenstein gefährdet** | überfällig oder nach dem eigenen Meilensteintermin |
| **Wunschtermin gefährdet** | vor dem geplanten, aber nach dem Wunschtermin |
| **Nicht bewertbar** | im Eingang, ohne Frist, ohne Schätzung oder nicht vollständig verplant |

Auf der Karte erscheint bewusst nur die erste Stufe; alle Stufen nennt der Tooltip der Karte, ihre Anzahl der Tooltip des Zieltermin-Chips. Ziehst du eine Karte in eine andere Woche, wird sie **sofort** neu bewertet — die Pille erscheint bzw. verschwindet, und die Änderungszeile meldet, wie viele Verschiebungen den Zieltermin gefährden, noch bevor du speicherst. Die Woche des Zieltermins ist im Raster mit einer dunklen Linie und dem Fähnchen *Zieltermin* markiert — **rot** wird die Linie nur, wenn Aufgaben den Zieltermin gefährden; Wochen danach sind leicht getönt. Am Zieltermin-Chip steht der Status nur, wenn es etwas zu tun gibt: **⚠ Zieltermin gefährdet** (sobald eine Aufgabe den Zieltermin gefährdet) oder **Beobachten** (Meilenstein-/Wunschterminrisiken, nicht bewertbare Aufgaben oder weniger als 5 Arbeitstage Puffer). Liegt alles im Plan, steht dort nichts. Der Tooltip nennt Prognose, Puffer und die Anzahl je Stufe.

**Ampel ohne Zieltermin.** Auch ein Projekt ohne Termin bekommt eine Ampel: **Rot**, wenn ein Meilenstein überfällig ist und noch offene Aufgaben hat; **Gelb**, wenn Aufgaben überfällig sind. **Im Plan**, solange nichts davon zutrifft. Fehlende Schätzung oder Zuständigkeit färbt hier nicht. Für alle Projekte gilt außerdem: Ist mehr verteilt, als das Projektbudget hergibt, wird die Ampel **rot**; liegt die gebuchte Zeit einer offenen Aufgabe über ihrem Aufwand, mindestens **gelb**.

**Fortschritt.** Der Balken zeigt den **Ist-Fortschritt**: das Ist aller Aufgaben geteilt durch ihre **Prognose** (Ist + Restaufwand, siehe [Restaufwand](#restaufwand-und-prognose)). Erledigte Aufgaben haben keinen Restaufwand und zählen voll; erledigte ohne gebuchte Zeit zählen mit ihrem Aufwand. Eine überbuchte offene Aufgabe zeigt so viel Fortschritt, wie ihr Restaufwand zulässt: Ist er nicht korrigiert, ist er 0 und die Aufgabe erscheint fertig, bis der Bearbeiter ihn einträgt. Der senkrechte Strich ist der **Plan**: so viel sollte laut Tagesplanung bzw. Fristen heute fertig sein. Daneben steht der Vorsprung oder Verzug in Prozentpunkten; liegt das Projekt mehr als 10 Punkte hinter dem Plan, werden Balken und Wert rot. Zurückgestellte Aufgaben zählen nicht mit, Aufgaben ohne Schätzung werden genannt. Hat keine einzige Aufgabe eine Schätzung, wird je Aufgabe gezählt. Denselben Balken siehst du in der Projektliste der Stammdaten und in der Soll/Ist-Ansicht.

<!-- help: view.sollist -->
### Soll/Ist-Vergleich
Der Reiter **Zeiten** der Projektseite. **Von**, **Bis** und **⬇ Excel-Export** stehen dort in der Kopfzeile.

**Wozu die Ansicht dient:** Sie zeigt auf einen Blick, wie viel vom geschätzten Aufwand (**Soll**) bereits durch erfasste Zeit (**Ist**) verbraucht ist — also ob ein Projekt im Rahmen bleibt oder aus dem Budget läuft. Sie dient der Projektsteuerung.

![Screenshot: Soll/Ist-Vergleich](screenshots/sollist.png)

Vergleich von geschätztem Aufwand (**Soll**) und erfasster Zeit (**Ist**) je Projekt — auf drei Ebenen: Gesamtprojekt, je Meilenstein (aufklappbar) und je Aufgabe. Über Budget = rot, nahe am Budget (≥ 90 %) = gelb, sonst grün. Ein Klick auf eine **Aufgabe** klappt darunter ihre einzelnen Buchungen auf: Datum, Mitarbeiter, Leistungsart, Leistungstext und Stunden, samt den Buchungen ihrer Unteraufgaben. Ein zweiter Klick schließt sie wieder. **⬇ Excel-Export** liefert alle Buchungen des Projekts als Tabelle. Mit **Von**/**Bis** (Kalenderauswahl) grenzt du den Zeitraum ein; vorbelegt sind der Tag der ersten Zeiterfassung und heute. Ist-Werte, Buchungen und Export enthalten dann nur Zeiten dieses Zeitraums (das Soll bleibt gleich).

<!-- help: view.birdview -->
### Portfolio
Erreichbar über den Umschalter in der Kopfleiste (Symbol mit Fadenkreuz, Adresse `/#birdview`) — nur mit dem Recht *Portfolio-Übersicht* (Admins haben es immer).

![Screenshot: Portfolio](screenshots/portfolio.png)

Gesamtüberblick für das Managermeeting: **unternehmensweit**, unabhängig davon, welche Teams, Standorte oder Mitarbeiter der Benutzer sonst im Board sieht. Gezeigt werden nur **offene Projekte** (nicht abgeschlossen und nicht pausiert) und deren offene Aufgaben.

- **Kennzahlen:** *Offene Projekte*, *Offene Aufgaben*, *Kritische Aufgaben*, *Projekte in Rot*, *Projekte in Gelb* und *Nicht zugewiesen (Eingang)*. **Kritisch, Rot und Gelb** sind **Schnellfilter**: ein Klick beschränkt die Listen darunter, ein zweiter Klick hebt den Filter auf.
- **Kritische Themen:** Aufgaben der Stufe **Zieltermin gefährdet** (Prognose nach dem Zieltermin, siehe [Zieltermin, Risiko und Fortschritt](#zieltermin-risiko-und-fortschritt)) mit Kunde, Projekt, Mitarbeiter, Priorität und Grund.
- **Projekte:** Ampel (*Gefährdet*, *Beobachten*, *Im Plan*; auch ohne Zieltermin, siehe [Zieltermin, Risiko und Fortschritt](#zieltermin-risiko-und-fortschritt)), Fortschritt, offene und kritische Aufgaben und Zieltermin; sortiert nach Ampel, dann Kunde und Projekt.
- **Filter:** *Team*, *Standort* und *Mitarbeiter* engen die ganze Ansicht ein; die Zeile *Gefilterte Sicht* bzw. *Unternehmensweit* nennt den Stand. **Filter zurücksetzen** stellt alles zurück.
- **Drill-down:** Ein Klick auf ein Projekt öffnet rechts ein Panel mit seinen Aufgaben, nach Risikostufe sortiert. Ein Klick auf eine Aufgabe öffnet den Aufgabendialog — **nur wenn die Aufgabe für dich sichtbar ist**; sonst steht dort *nicht in deiner Board-Sicht (oder archiviert)*, und die Kurzinfo bleibt die einzige Auskunft. `Esc` schließt erst den Dialog, dann das Panel.
- **Aktualisieren** lädt die Zahlen neu (Stand-Zeit oben), **Excel** exportiert Kennzahlen, Projekte und kritische Themen mit denselben Filtern.

<!-- help: bulk.email -->
### Sammel-E-Mail
☰ → **Status-Mail an Mitarbeiter**. Übersicht offener Aufgaben je Mitarbeiter mit einem **✉️ E-Mail**-Button pro Person; zusätzlich **📧 Überfälligkeitsmails erstellen**. Filter nach Status, Kunde und Team.

**Statusfilter:** *Neu + In Bearbeitung* (Standard), *Nur Neu* oder *Nur In Bearbeitung*. Kunde und Team engen die Liste weiter ein.

<!-- help: bulk.actions -->
### Bulk-Aktionen (Mehrfachauswahl)
Hakst du mehrere Kacheln über ihre Checkbox an, erscheint unten eine Leiste: *Status setzen*, *Projekt setzen*, **↯ Auto-Verteilung** (nur Planer und Admins) und **🗑 Löschen** (nur mit Lösch-Recht).

| Aktion | Wirkung |
|---|---|
| *Status setzen* | Setzt für alle markierten Aufgaben den gewählten Status (Neu, In Bearbeitung, Erledigt, Zurückgestellt). |
| *Projekt setzen* | Nur aktiv, wenn alle markierten Aufgaben **demselben Kunden** gehören und dieser Kunde Projekte hat. Ordnet alle markierten Aufgaben dem gewählten Projekt zu. |
| **↯ Auto-Verteilung** | Verteilt **nur die markierten** Aufgaben. Ist die Mitarbeiterplanung aktiv, fragt vorher das Fenster *Mit/Ohne Mitarbeiterplanung*. Anders als die Auto-Verteilung im Kopf gibt es hier **keine Bestätigungsmaske**; das Ergebnis erscheint danach als Meldung, die Aufgaben stehen direkt im Board. |
| **🗑 Löschen** | Fragt nach und löscht die markierten Aufgaben. Aufgaben mit gebuchter Zeit lassen sich nicht löschen; für sie ist *Archivieren* der richtige Weg. |

**Fehler bei einzelnen Aufgaben:** Schlägt eine Aktion bei einzelnen Aufgaben fehl, zeigt eine Meldung die Anzahl und den ersten Grund. Die Auswahl wird trotzdem geleert; die übrigen Aufgaben sind verarbeitet.

<!-- help: archive -->
### Archiv
☰ → **Archiv**. Suche, **Erledigte älter als 4 Wochen archivieren** und **↩ Wiederherstellen** je Eintrag. Archiviert wird **nur Erledigtes**: offene Aufgaben lassen sich nicht archivieren. Zusätzlich wandern die erledigten Aufgaben eines **abgeschlossenen Projekts** acht Wochen nach dessen Abschluss automatisch ins Archiv (siehe [Projekte und Phasen](#projekte-und-phasen)). Archivierte Aufgaben verschwinden vom Board, bleiben aber auswertbar.

![Screenshot: Archiv](screenshots/archiv.png)

<!-- help: briefing -->
### KI-Wochenbriefing
☰ → **KI-Wochenbriefing** zeigt dein letztes Briefing: einen zusammenfassenden Text zur Wochenlage (Überfällige, Kritische, diese Woche fällig, Kapazität je Mitarbeiter, Empfehlungen). Darüber steht immer, wann und wie es entstanden ist: **Erstellt am** Datum, Uhrzeit und *manuell* oder *automatisch*. Diese Zeile steht auch im Text, den **📋 Kopieren** in die Zwischenablage legt.

**🔄 Neu erzeugen** erstellt ein neues Briefing **im Hintergrund**. Das Fenster darfst du schließen; ist es fertig, meldet die [Glocke](#glocke-meldungen) **Wochenbriefing bereit**, und ein Klick darauf öffnet es. Ist die KI nicht erreichbar, erscheinen die Rohdaten. Aufbewahrt werden deine letzten 10 Briefings, höchstens 90 Tage; angezeigt wird das neueste.

**Für Projektleiter:** Leitet die gewählte Person **aktive** Projekte, kommt im Wochenbriefing ein eigener Abschnitt zum Stand der Projekte dazu: je Projekt Ampel, Fortschritt, Zieltermin, nächster Meilenstein und gefährdete Aufgaben mit dem zuständigen Kollegen, rote Projekte zuerst (die ersten 8 im Einzelnen). Geplante, pausierte und abgeschlossene Projekte zählen nicht mit.

**Mitarbeiter-Auswahl** (oben im Dialog): *Alle* erzeugt das Briefing für das gesamte Board. Wählst du eine Person, werden Aufgaben und Kapazität auf diese Person beschränkt; ihr Name steht dann nicht in jeder Zeile. Das Briefing berücksichtigt nur Aufgaben und Mitarbeiter, die du nach Team- und Standort-Sichtbarkeit siehst; Personen außerhalb deiner Sicht stehen nicht zur Auswahl. Das Textfeld ist schreibgeschützt.

<!-- help: board.settings.briefing -->
### Wochenbriefing automatisch erstellen lassen
Ein Administrator kann die Automatik für dich einschalten. Dann entsteht dein Briefing an den gewählten Wochentagen von selbst zum Tagesbeginn (dein Arbeitsbeginn, sonst die Zeit, die der Administrator vorgibt), und die Glocke meldet es. An Feiertagen und bei ganztägiger Abwesenheit entsteht keines. Es umfasst deine eigenen Aufgaben und, wenn du [Projekte leitest](#ki-wochenbriefing), deren Stand; ohne zugeordneten Mitarbeiter für alles, was du siehst.

Unter Konto-Menü → **Benutzereinstellungen** → **Wochenbriefing** wählst du die **Wochentage** (Montag bis Freitag) oder gehst mit **Auf manuell stellen** zurück. Wieder einschalten kann die Automatik nur ein Administrator.

**Empfehlung:** höchstens 2 automatische Briefings pro Woche. Wer das Briefing nur bei Bedarf abruft, stellt besser auf manuell.

**Briefing nicht genutzt:** Öffnest du vier Wochen lang keines der automatischen Briefings, fragt die Glocke: *Das Briefing wurde in den letzten Wochen nicht genutzt. … Soll dieses nun auf manuell gesetzt werden?* **Ja** stellt auf manuell. **Nein** lässt die Automatik an; die Frage kommt erst wieder, wenn du erneut vier Wochen lang kein Briefing öffnest oder erzeugst.

<!-- help: import -->
### Aufgaben importieren (Excel/CSV)
☰ → **Aufgaben importieren (Excel/CSV)** importiert eine Excel-Datei (`.xlsx`) oder CSV-Datei, je Zeile eine Aufgabe. Siehe [Schnittstellen → Manueller Import](schnittstellen.md#3-manueller-import-excel--csv).

![Screenshot: Aufgaben importieren (Excel/CSV)](screenshots/import-assistent.png)

**Eingabeformate** (die Vorschau prüft sie und markiert Fehler rot):
- **Datum:** `TT.MM.JJ`, `TT.MM.JJJJ` oder `JJJJ-MM-TT`. Ungültige Kalenderdaten wie 31.02. werden abgelehnt.
- **Priorität:** Niedrig, Mittel, Hoch, Kritisch (englisch low, medium, high, urgent, critical ist ebenfalls erlaubt). Leer ergibt *Mittel*.
- **Aufwand:** Stunden als Zahl, mit Komma oder Punkt, optional mit „h“ (z. B. `8`, `8,5`, `8.5 h`). Erlaubt sind 0 bis 2000. Angaben wie „3 Tage“ werden abgelehnt.
- **Titel** ist Pflicht. Ohne Titel wird die Zeile übersprungen.

Fehlerhafte Zeilen bleiben in der Vorschau sichtbar, werden mit Grund gelistet und beim Import übersprungen.

<!-- help: orders -->
### Auftrag einlesen: E-Mails und Angebot in Aufgaben übernehmen
☰ → **Auftrag einlesen** macht aus dem E-Mail-Verlauf und dem Angebot eines gewonnenen Auftrags eine geprüfte Aufgabenliste. Den Menüpunkt sehen Administratoren, Planer und Projektleiter; Projektleiter übernehmen nur in ihre eigenen Projekte.

![Screenshot: Auftrag einlesen](screenshots/auftrag-einlesen.png)

1. **Dateien:** E-Mails und Angebot in das Feld ziehen oder auswählen, oder den Verlauf unter **Oder Text einfügen** einsetzen. Gelesen werden `.eml`, `.msg`, PDF, Word (`.docx`), Excel (`.xlsx`) und Text. Anlagen einer E-Mail werden mit ausgepackt. Erlaubt sind 20 MB je Datei und 60 MB zusammen.
2. **Verwendung** je Datei wählen: **Beauftragtes Angebot**, **Absprachen** oder **Nur ablegen**. Die App schlägt das neueste Angebot vor. Gibt es mehrere Stände, markiere den, der beauftragt wurde.
3. **Kunde** und **Projekt** angeben. Ein neuer Projektname legt das Projekt beim Übernehmen an; den Kunden muss es schon geben.
4. **Auswerten.** Das Fenster darf zu, die Glocke meldet die fertige Vorschau. Über dem Knopf steht, an welchen KI-Dienst der Inhalt geht.

Gescannte oder verschlüsselte PDFs haben keinen lesbaren Text und werden so gekennzeichnet; eine Texterkennung gibt es nicht. Ist KI ausgeschaltet, legt **Nur Dateien ablegen** die Dateien trotzdem am Projekt ab.

<!-- help: orders.review -->
### Auftrag einlesen: Vorschau und Abgleich prüfen
Es entsteht nichts, bevor du auf **… Aufgaben anlegen** klickst. Titel, Beschreibung, Stunden und Frist sind in der Vorschau änderbar.

- **Aus dem Angebot:** eine Zeile je Position, mit den Stunden aus dem Angebot. Tage zählen mit 8 h. Die KI schätzt keine Stunden.
- **Absprachen zu Angebotspositionen** ergänzen Beschreibung und Frist der Position.
- **Vereinbart, aber nicht im Angebot:** hier entscheidest du je Zeile: **Aufgabe**, **Nachtrag** (braucht Stunden) oder **Weglassen**.
- Aufklappen zeigt die **Fundstelle** mit dem Originalauszug.

**Nicht vorausgewählt** sind Positionen ohne Stunden (Pauschale, Lizenz, Material), optionale und doppelt gefundene Positionen sowie alles mit **bitte prüfen**. Dieser Hinweis heißt: Der Auszug, die Stunden oder der Termin stehen so nicht im Originaltext.

Der **Abgleich** darüber vergleicht die Stunden laut Angebot mit der Summe der gelesenen Positionen und deiner Auswahl. „nicht zugeordnet“ heißt: Im Angebot stehen mehr Stunden, als gelesen wurden. Ließ sich ein Abschnitt nicht auswerten, steht das über der Liste; **Erneut versuchen** wiederholt nur diesen Teil.

**Projektbudget setzen auf** trägt die Stunden als Projektbudget ein (nur Planer und Administratoren). Ein vorhandenes Budget wird nur mit dem zusätzlichen Haken ersetzt. Aufgaben, die in das Projektbudget passen, sind danach automatisch freigegeben.

Alle Aufgaben landen im **Eingang**. Preise werden nicht in Aufgaben übernommen. Nicht übernommene Importe werden nach 30 Tagen gelöscht.

<!-- help: orders.files -->
### Dateien am Projekt und Quelle einer Aufgabe
Die eingelesenen Dateien liegen am Projekt: ☰ → **Stammdaten** → **Projekte**, Abschnitt **Dateien**. Dort lassen sie sich herunterladen und löschen. Sehen können sie nur Administratoren, Planer und der Projektleiter, weil Angebote Preise enthalten.

Eine so entstandene Aufgabe zeigt im Aufgabendialog unter **Quelle**, aus welcher Datei und von welcher Seite oder E-Mail sie stammt. Den Originalauszug und den Link zur Datei sehen nur Berechtigte.

---

<!-- help: stammdaten -->
## 8. Stammdaten pflegen (sofern berechtigt)

☰ → **Stammdaten** öffnet einen Dialog mit **fester Größe** für alle vier Bereiche — ein Reiterwechsel oben (Kunden/Aufgabentypen/Beteiligte/Projekte) ändert nie die Breite oder Höhe der Maske. Links steht eine graue Übersichtsfläche (bei Kunden und Projekten durchsuchbar, bei Aufgabentypen/Beteiligten bewusst leer — ein einzelnes Feld je Datensatz ergibt dort keine sinnvolle Liste), rechts die Eigenschaften des gewählten Bereichs. Hier pflegst du die Grundlagen, aus denen Board und KI schöpfen. Ändern dürfen Administratoren und Benutzer mit dem Recht *Darf Stammdaten pflegen*.

![Screenshot: Stammdaten — Projekte](screenshots/stammdaten-projekte.png)

### Kunden und Ansprechpartner

![Screenshot: Stammdaten, Reiter Kunden](screenshots/stammdaten-kunden.png)

**🏢 Kunden.** Links die Liste (Kurzbezeichnung + Kundennummer, sofern gepflegt) mit Suchfeld oben und **+ Neuer Kunde**; anklicken zeigt rechts genau diesen einen Datensatz, dreigeteilt:

| Abschnitt | Inhalt |
|---|---|
| **Adressdaten** | Firmenname (hier auch änderbar), **Art** — *Extern (Kunde)* oder *Intern (Abteilung)*: Für ein internes Projekt legst du die Abteilung als internen Eintrag an (in der Liste mit „intern“ markiert) und ordnest das Projekt ihr zu; Budget, Ampel und Auswertungen funktionieren wie bei Kunden —, Kundennummer (**Kd.-Nr. (ERP)** — Mapping für die Ticket-Schnittstelle), **Domains** (Mail-Domains, kommagetrennt — daran erkennt das Outlook-Add-in den Kunden aus der Absenderadresse; **Domain-Verlauf** zeigt die Historie), eine Farbe, **Anschrift** (Straße, **Adresszusatz**, PLZ, Ort, **Bundesland/Region**, Land — die beiden neuen Zusatzfelder decken auch internationale Anschriften ab, z.B. US-State oder GB-County) und **Kontaktdaten** (Telefon, E-Mail, Webseite). Eigener **Speichern**-Knopf; **Kunde löschen** erscheint nur, wenn der Kunde nirgends verwendet wird (keine Aufgabe, kein Projekt, kein E-Mail-Bezug) — sonst steht dort ein Hinweis. |
| **Weitere Adressen** | Je Adresse eine eigene Karte: Bezeichnung (z.B. „Lieferadresse") als Titel im Kartenkopf, darunter Straße, Adresszusatz, PLZ, Ort, Bundesland/Region, Land. **+ Adresse**, je Karte ein eigener **Speichern**-Knopf und ein Lösch-✕ im Kopf — frei löschbar. |
| **Ansprechpartner** | Je Person eine eigene Karte: Vor- und Nachname im Kartenkopf, darunter **Anrede** (Dropdown Herr/Frau/Divers — ein aus dem ERP übernommener Freitext bleibt als zusätzlicher Eintrag wählbar), Titel, Funktion, E-Mail, Telefon, Mobil, Adresszuordnung und Notizen. **+ Ansprechpartner**, je Karte eigener **Speichern**-Knopf. |

Je Kunde ist genau eine Adresse und ein Ansprechpartner als **Haupt…** markiert (Schalter *Haupt*). Der Hauptansprechpartner ist die Vorbelegung, wenn eine Aufgabe keinen eigenen Ansprechpartner hat. **Aktiv** (Ansprechpartner): inaktive Ansprechpartner (ausgeschieden) bleiben erhalten, erscheinen aber gedämpft und werden nicht als Hauptansprechpartner gewählt. Ein **ERP**-Kennzeichen zeigt, dass der Eintrag aus dem Quellsystem stammt und beim nächsten Abgleich überschrieben werden kann.

<!-- help: stammdaten.locations -->
### Kunden nach Standort freigeben
Das Feld **Standort** gibt es, sobald unter Admin → Teams & Standorte Standorte angelegt sind.

- **Am Kunden:** *Alle Standorte* (Standard) oder *Nur bestimmte Standorte* mit Auswahl. Eingeschränkte Kunden tragen den Standort in der Liste links.
- **An einer weiteren Adresse:** *Wie Kunde* (Standard) oder enger. Ansprechpartner, die einer Adresse zugeordnet sind, folgen ihr.
- **Standort beim Kunden entfernen:** Adressen behalten die übrigen Standorte. Gilt eine Adresse nur für den entfernten Standort, ändere zuerst dort den Standort.

Welche Standorte du siehst, legt der Admin fest (**Kunden sehen**). Kunden eines anderen Standorts fehlen dir in Listen, Suche, Projekten, Import und Vorschlägen. Siehst du nur bestimmte Standorte, vergibst du auch nur diese.

**Löschen:** Gehören zum Kunden Adressen, die du nicht siehst, kann ihn nur ein Admin löschen.

**Warum sehe ich einen Kunden nicht?** Er ist nur für andere Standorte freigegeben. Kommt beim Anlegen oder Zuordnen der Hinweis, dass er an einem anderen Standort vorhanden ist, wende dich an einen Admin. Eine Aufgabe, die schon zu einem solchen Kunden gehört, kannst du weiter bearbeiten: Du siehst Kundenname, Projekt und den Ansprechpartner dieser Aufgabe, sie bleiben beim Speichern erhalten.

### Aufgabentypen und Beteiligte
- **🏷 Aufgabentypen** — frei definierbare Aufgaben-Kategorien (max. 20 Zeichen), wählbar im Aufgaben-Dialog unter *Aufgabentyp*.
- **👥 Beteiligte** — Namen (max. 40 Zeichen), die im Aufgaben-Dialog als Chips wählbar sind. Umbenennen zieht bestehende Aufgaben mit.

Beide sind reine Auswahlwerte; Löschen nimmt sie aus der Auswahl.

### Projekte und Phasen
**📁 Projekte.** Links eine durchsuchbare Liste **aller** Projekte aller Kunden, sortiert nach Kunde dann Projekt (Kunde als Haupttext, Projektname als Tag, darunter Fortschrittsbalken, Ampel und Zieltermin) statt der früheren Auswahl „erst Kunde wählen" — **+ Projekt hinzufügen** lässt dich den Kunden und die **Vorlage** (*IT-Einführung*, *Allgemein* oder *Leer*, siehe [Admin-Handbuch](admin-handbuch.md#karte-projektvorlagen)) direkt in den Eigenschaften wählen (der Kunde ist danach nicht mehr änderbar; der Entwurf erscheint erst nach dem Speichern links). Rechts: Projektname (eine Umbenennung zieht alle Aufgaben des Projekts mit; zweimal derselbe Name beim selben Kunden ist nicht möglich), Kunde (nur bei neuen Projekten änderbar), der **Projektstatus** (wird sofort gespeichert): **Geplant**, **Aktiv**, **Pausiert** oder **Abgeschlossen**. *Pausiert* stellt nach Rückfrage alle offenen Aufgaben zurück; sie zählen dann nicht mehr in Kapazität und Auslastung, und das Projekt hat keine Ampel und erscheint nicht in das Portfolio. Wechselst du zurück auf Aktiv oder Geplant, bekommen die Aufgaben ihren vorigen Status zurück (außer du hast sie zwischendurch selbst geändert). *Abgeschlossen* fragt, wenn noch offene Aufgaben da sind, und zeigt sie: **Offene auf Erledigt setzen**, **Offene zurückstellen** oder **Abbrechen** (dann ändert sich nichts). Abgeschlossene Projekte bleiben in der Liste, aber gedämpft. Ab dem Abschluss zählen **acht Wochen**: danach werden die **erledigten** Aufgaben des Projekts automatisch archiviert (offene Aufgaben bleiben im Board). Wird das Projekt wieder geöffnet, entfällt die Frist; ein erneuter Abschluss startet sie neu, **Projektleiter** (erhält die Budget-Meldungen an der Glocke), ein **Ansprechpartner** des Kunden (leer = Hauptansprechpartner), **Wunschtermin** und **Zieltermin geplant** (Knopf **Zieltermin ändern…**, siehe [Zieltermin, Risiko und Fortschritt](#zieltermin-risiko-und-fortschritt); bei einem neuen Projekt direkt eintragbar) und der Fortschrittsbalken, darunter die **Phasen** (bisher „Meilensteine"): Name, *Fällig bis*, *Wochen vor Zieltermin* (mit Hinweis, ob der Termin dem Zieltermin folgt oder von Hand gesetzt ist), *Beschreibung* und *KI-Stichwörter* (beides nutzt die KI zur Zuordnung) — jede Phase trägt eine Nummer, die beim Umsortieren (▲/▼) automatisch mitzieht. Der Button **📋 Meilenstein-Vorlage** füllt die Standard-Phasen. Der Projekt-Ansprechpartner steht im Projektplan-Excel und im Mail-Entwurf bei Abwesenheiten.

<!-- help: stammdaten.project_budget -->
### Projektbudget festlegen
☰ → **Stammdaten** → **Projekte**: Im Abschnitt **Projektbudget und Freigaben** trägst du beim Feld **Projektbudget** die insgesamt freigegebenen Stunden ein. Solange davon etwas übrig ist, gibt das Programm neue Aufgaben des Projekts automatisch frei, wenn ihr Aufwand vollständig in den Rest passt. Bleibt das Feld leer, muss jede Aufgabe einzeln freigegeben werden. Ändern können das Projektbudget nur Planer und Administratoren.

Die Tabelle darunter zeigt je Zeile die **Summe** und **davon nicht freigegeben**:
- **Projektbudget** — der eingetragene Wert.
- **Verteiltes Projektbudget** — Stunden der Aufgaben, die aus dem Projektbudget gedeckt sind. Sind Nachträge dabei, stehen sie darunter als **davon Nachträge**.
- **Budget aus Nachträgen** — Stunden gekennzeichneter [Nachträge](#nachtrag-kennzeichnen), die nicht aus dem Projektbudget gedeckt sind.
- **Über Projektbudget** — Stunden aller übrigen Aufgaben, die nicht ins Projektbudget passten. Ist kein Projektbudget eingetragen, heißt die Zeile **Ohne Projektbudget**. Auch nach der Freigabe bleiben Stunden in ihrer Zeile.
- **Noch zu verteilen** — Projektbudget minus verteiltes Projektbudget. Ein roter, negativer Wert heißt: Es ist mehr verteilt, als das Budget hergibt.

**Wer sieht das Budget?** Ist deine Sicht auf eigene Aufgaben oder dein Team beschränkt, siehst du das Budget nur bei Projekten, die du leitest oder in denen du eine Aufgabe siehst. Planer und Personen mit dem Recht für Stammdaten sehen alle Budgets.

Gezählt werden alle Hauptaufgaben, auch erledigte und archivierte. Aufgaben, die vor Einführung der Budgetfreigabe bestanden, zählen als verteilt. Gibst du eine Aufgabe von Hand frei und passt ihr Aufwand vollständig in den Rest, zählt sie als verteilt. Trägst du ein Projektbudget erst später ein oder erhöhst es, zählen bereits freigegebene Aufgaben (älteste zuerst) als verteilt, soweit sie vollständig hineinpassen. Wartende Aufgaben werden dabei nicht nachträglich freigegeben.

### Rechte und Sichtbarkeit
> **Berechtigungen:** **Mitarbeiter** werden **nicht** hier, sondern im Admin-Bereich angelegt (nur Administratoren). Der **Zeiterfassungs-Export** ist Admins vorbehalten. Weitere Rechte vergibt der Admin einzeln: **Planer** (Auto-Verteilung, Planung und Abwesenheiten für andere), **Darf Aufgaben löschen**, **Darf Stammdaten pflegen** und **Nur lesen** (dann sind nur eigene Zeiten, Kommentare und Abwesenheiten möglich). Welche Aufgaben du **nehmen** (aus dem Eingang, von Kollegen) und **abgeben** darfst, legen die **Zuweisungsrechte** fest, die der Admin je Team (und abweichend je Benutzer) vergibt — nicht erlaubte Spalten sind im Dialog ausgegraut, ein Ziehen dorthin wird abgewiesen. Eigene Aufgaben in den Eingang zurücklegen geht immer; Aufgaben zwischen zwei anderen Personen umhängen dürfen nur Planer. Was du auf dem Board siehst, hängt von der Sichtbarkeitsstufe ab (nur eigene Aufgaben, eigenes Team, ausgewählte Teams oder alle), die ein Admin je Team und je Benutzer vergibt. Details im [Admin-Handbuch](admin-handbuch.md).

---

<!-- help: outlook -->
## 9. Outlook-Add-in

Mit dem Outlook-Add-in wird eine E-Mail direkt aus Outlook zur Aufgabe — oder an eine bestehende Aufgabe angehängt. Es läuft in **Outlook für Mac**, **Outlook im Web** und **Outlook für Windows** (neues Outlook, Microsoft-365-Abo oder Kaufversion ab 2021), mit einem Microsoft-365- oder Outlook.com-Postfach. In Firmen richtet es dein Admin ein, der Knopf erscheint dann von selbst. Sonst bekommst du von ihm eine Installationsdatei, die du [selbst hinzufügst](admin-handbuch.md#outlook-add-in-einrichten-und-verteilen).

**Öffnen und anmelden.** Mail öffnen → in der Menüleiste **Aufgabe anlegen** (Plan and Dispatch). Beim ersten Mal meldest du dich mit deinen **Dispatcher-Zugangsdaten** an. Die Anmeldung gilt für dein Postfach auf allen Geräten, bis du das Add-in **90 Tage nicht benutzt** oder dein **Passwort änderst** — dann einfach neu anmelden.

**Was du beim Öffnen siehst.** Das Add-in prüft zuerst, was der Dispatcher über die Mail schon weiß:

| Anzeige | Bedeutung | Was du tun kannst |
|---|---|---|
| **Diese E-Mail ist schon eine Aufgabe** | Jemand hat genau diese Mail schon übernommen. | **Im Board öffnen** — eine zweite Aufgabe entsteht nicht. |
| **Gehört vermutlich zu dieser Aufgabe** | Im Betreff steht die Nummer einer Aufgabe, oder die Mail gehört zum selben Mail-Verlauf. | **Als Kommentar anhängen** (empfohlen) — oder trotzdem eine neue Aufgabe anlegen. |
| **Liegt bei einem Team, das du nicht siehst** | Die Aufgabe gibt es, sie liegt aber außerhalb deiner Sichtbarkeit. | Nur die Nummer wird gezeigt — bei Bedarf beim zuständigen Team nachfragen. |
| **Kunde: …** | Der Kunde, der bei einer neuen Aufgabe gesetzt würde, und woran er erkannt wurde. | — |

**Neue Aufgabe anlegen.**
- **Aufgabe für mich anlegen** — landet in deiner eigenen Spalte. Ausgegraut, wenn deinem Benutzer kein Mitarbeiter zugeordnet ist.
- **Aufgabe im Eingang anlegen** — landet im Eingang und wird dort verteilt.

Der Betreff wird zum Titel (ohne „AW:", „WG:", „[EXTERN]" …), der Mailtext zur Beschreibung, der Absender zum Ansprechpartner. Die Mail bekommt in Outlook die Kategorie **„Dispatcher"**. Nach dem Anlegen führt **Im Board öffnen** direkt in den Aufgabendialog.

**Als Kommentar anhängen.** Die Mail erscheint als Kommentar an der Aufgabe. War die Aufgabe **erledigt**, steht sie danach wieder auf *In Bearbeitung*; war sie **archiviert**, ist sie zurück im Board — eine neue Mail heißt, dass sich der Kunde erneut gemeldet hat.

**Wie der Kunde erkannt wird.** Der Dispatcher schaut in dieser Reihenfolge:
1. Gehört die Mail zu einer bestehenden Aufgabe → deren Kunde.
2. Die Mail-Domain der Absenderadresse — bei einer **intern weitergeleiteten** Mail die des **Originalabsenders**, bei einer **selbst gesendeten** Mail die des **Empfängers**.
3. Eine beschriftete **Kundennummer** („Kd.-Nr. 10042") oder der **Kundenname** im Betreff oder Text. Bei Namen aus mindestens zwei Wörtern darf die Rechtsform fehlen: „Muster Bau“ findet „Muster Bau GmbH“.
4. Namensähnlichkeit der Domain und, falls eingeschaltet, die KI — die liefert den Kunden ein paar Sekunden später nach.

Wurde kein Kunde erkannt, setzt du ihn im Board. Der Dispatcher merkt sich die Domain dann vor; ab der **zweiten gleichen Zuordnung** erkennt er sie automatisch. Freemailer (gmail.com, web.de …), die eigene Firmendomain und alle **gesperrten Domains** (Admin → Schnittstellen → Outlook, z. B. Lieferanten und Partner) werden nie gelernt.

---

_Weiter: [KI-Funktionen](ki-funktionen.md) · [Glossar](glossar.md) · zurück zur [Übersicht](index.md)_
