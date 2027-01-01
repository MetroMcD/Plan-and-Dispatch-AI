# Admin-Handbuch

Der **Admin-Bereich** (`/admin`, nur für Administratoren) enthält die Einrichtung und Konfiguration der App. Erreichbar über das Konto-Menü (Initialen oben rechts) → **Admin-Bereich** oder direkt `/admin`.

> **Ganz neu hier?** Folge zuerst dem **[So funktioniert’s → Für Admins](guide.html#admin)**: Dort stehen die Einrichtung in der richtigen Reihenfolge, eine Checkliste vor der ersten Einladung und eine Begrüßungsmail zum Kopieren. Dieses Handbuch erklärt danach jedes einzelne Feld.

**Navigation:** Die Bereiche stehen links in der grauen Fläche, in fünf Gruppen (Organisation, Planung & Budget, KI, Schnittstellen, Betrieb). Der gewählte Bereich ist hervorgehoben; hat er mehrere Karten, erscheinen sie eingerückt darunter als Abschnitte — ein Klick springt dorthin, beim Scrollen wandert die Markierung mit. Die Fläche bleibt beim Scrollen stehen. Auf schmalen Fenstern wird sie zu einer waagerechten Leiste.

Kopfzeile auf allen Tabs: dieselbe Kopfleiste wie auf dem Board — Logo (Klick führt zurück aufs Board), Marke **Administration**, der Ansichten-Umschalter (Board, Meine Aufgaben, Projektplan, Soll/Ist, Auslastung, Portfolio; jeder Knopf öffnet die Ansicht auf dem Board) und das Konto-Menü (**Zum Board**, **Hilfe**, **Abmelden**). Suche, Kundensuche, Filter und Board-Werkzeuge gibt es nur auf dem Board. Rückmeldungen erscheinen als grüner (ok) oder roter (Fehler) Balken unten in der jeweiligen Karte.

**Die Tabs**
1. [Benutzer](#1-benutzer)
2. [Mitarbeiter](#2-mitarbeiter)
3. [Teams & Standorte](#3-teams--standorte)
4. [Abwesenheit](#4-abwesenheit)
5. [Budget & Zeiten](#5-budget--zeiten)
6. [Projekte & Aufgaben](#6-projekte--aufgaben)
7. [KI-Einstellungen](#7-ki-einstellungen)
8. [KI-Skills (Prompts)](#8-ki-skills-prompts)
   - [8a. KI-Agenten](#8a-ki-agenten)
9. [Schnittstellen](#9-schnittstellen)
10. [API-Doku](#10-api-doku) *(aufklappbarer Abschnitt in „Schnittstellen")*
11. [Erscheinungsbild](#11-erscheinungsbild)
12. [Auswertung](#12-auswertung)
13. [Datensicherung & Datenbank](#13-datensicherung--datenbank)

> **Deep-Links:** Einzelne Tabs lassen sich direkt ansteuern, z. B. `/admin#ai` (KI), `/admin#absence` (Abwesenheit), `/admin#hubspot` (Schnittstellen). Ältere Adressen leiten um: `/admin#milestones` öffnet *Projekte & Aufgaben*, `/admin#settings` *Budget & Zeiten*. `/admin#system` öffnet das *Erscheinungsbild*.

---

<!-- help: admin.users -->
## 1. Benutzer

Verwaltet die **Login-Konten**. (Nicht zu verwechseln mit *Mitarbeitern* — das sind die Board-Spalten/Rollen, siehe Tab 2.)

![Screenshot: Admin — Benutzer](screenshots/admin-benutzer.png)

- **Liste links** — alle Konten mit Benutzername und darunter *Admin/Benutzer · verknüpfter Mitarbeiter* (bei *Nur lesen* zusätzlich „nur lesen"). Ein **grüner Punkt** heißt: in den letzten 10 Minuten aktiv (mit „vor n Min"). Ein Klick öffnet das Konto rechts; mit den Pfeiltasten wandert man durch die Liste. Ein blauer Punkt zeigt ungespeicherte Änderungen — wer dann ein anderes Konto wählt, wird gefragt, ob sie verworfen werden sollen.
- **+ Neuer Benutzer** — öffnet ein leeres Formular. *Benutzername* und *Startpasswort* sind Pflicht; der Benutzer muss das Passwort bei der ersten Anmeldung ändern. **Abbrechen** (oben rechts und neben *Benutzer anlegen*) verwirft die Neuanlage (mit Rückfrage, wenn schon etwas eingetragen ist). Rechte und Sichtbarkeit lassen sich gleich mit setzen.
- **Speichern** (unten rechts) — sichert alle Gruppen des angezeigten Kontos auf einmal.
- **Löschen** (oben rechts) — entfernt das Konto nach Rückfrage, samt Einstellungen, Meldungen, KI-Eingaben und Anmeldeverlauf. Aufgaben, Kommentare und Zeiten bleiben. Am eigenen Konto gibt es den Knopf nicht.
- **Profilbild entfernen** (oben rechts, nur wenn der Benutzer ein Bild hochgeladen hat) — löscht das Profilbild des Benutzers nach Rückfrage. Hochladen und für Kollegen freigeben kann nur der Benutzer selbst (Benutzereinstellungen).

**Gruppen im Formular:**
- **Zugang** — *Benutzername*, *Neues Startpasswort* (nur zum Zurücksetzen ausfüllen, leer = unverändert; der Benutzer muss es bei der nächsten Anmeldung ändern, alle seine Geräte und Add-in-Tokens werden abgemeldet) und *Admin-Rechte*. Der letzte Admin lässt sich nicht herabstufen.
- **Mitarbeiter-Verknüpfung** — verknüpft das Konto mit einer Dispatch-Rolle. Grundlage für „Meine Aufgaben" in der iOS-App, die Vorbelegung in der Zeiterfassung, die Team-Rechte und die Zuweisungsrechte. *„— keine Verknüpfung —"* = keine.
- **Sichtbarkeit** und **Rechte** — siehe unten. Bei Admins sind beide Gruppen gesperrt (Admins sehen immer alles und haben alle Rechte).
- **Wochenbriefing** — *manuell* oder *automatisch* mit Wochentagen, siehe [Wochenbriefing je Benutzer](#wochenbriefing-je-benutzer).
- **Anmeldungen** — unter dem Formular die letzten Anmeldungen des Kontos mit Zeitpunkt, Erfolg/Fehlversuch, IP und Browser.

<!-- help: admin.users.invite -->
### Einladung per E-Mail und Zwei Faktoren
- **Statt Startpasswort einen Einladungslink per E-Mail senden** (bei *Neuer Benutzer*): braucht die *E-Mail* des Benutzers und das eingerichtete Mailkonto. Der Benutzer legt sein Passwort selbst fest; der Link gilt einmal und 72 Stunden.
- **Einladungslink senden** (bestehendes Konto): schickt einen neuen Link, der ältere verfällt. Eine geänderte E-Mail-Adresse macht offene Links ungültig.
- **Zwei Faktoren zurücksetzen:** für Benutzer, die Telefon und Wiederherstellungscodes verloren haben. Für den letzten Admin auf dem Server: `docker compose exec -u app dispatcher python3 twofa.py <benutzername>`.

<!-- help: admin.users.briefing -->
### Wochenbriefing je Benutzer
In der Gruppe **Wochenbriefing** des Benutzerformulars legst du unter *Erstellung* fest, wie das KI-Wochenbriefing dieses Benutzers entsteht:
- **manuell – bei Bedarf** (Standard): Der Benutzer erzeugt es selbst über ☰ → KI-Wochenbriefing.
- **automatisch – zum Tagesbeginn**: Der [Agent „Wochenbriefing“](#agent-wochenbriefing) erstellt es an den gewählten *Wochentagen* (Montag bis Freitag). Die Tage kann der Benutzer in seinen Benutzereinstellungen ändern und dort auch auf manuell zurückstellen; einschalten kann nur ein Admin.

**Empfehlung:** höchstens 2 automatische Briefings pro Woche, denn jedes kostet einen KI-Aufruf. Ab dem dritten Tag erscheint ein Hinweis, gesperrt wird nichts. Erzeugt ein Benutzer Briefings überwiegend selbst, empfiehlt das Formular *manuell*. Öffnet er vier Wochen lang keines, fragt ihn die Glocke, ob auf manuell gestellt werden soll.

<!-- help: admin.mail -->
### E-Mail-Versand einrichten
Die Karte *E-Mail-Versand* unter Admin → Benutzer wird nur für Einladungen und *Passwort vergessen?* genutzt (der Knopf erscheint auf der Anmeldeseite, sobald alles eingerichtet ist); Aufgaben- und Kunden-Mails öffnen weiter dein Mail-Programm. Der Dispatcher verschickt nur, er liest kein Postfach.

Wähle zuerst den **Versandweg**; danach erscheinen nur die passenden Felder. Es ist immer genau ein Weg aktiv, und der Wechsel gilt erst nach **Speichern**. Die Angaben der anderen Wege bleiben gespeichert.

| Versandweg | Du brauchst |
|---|---|
| *Microsoft 365* | App-Registrierung in Entra ID und ein Absenderpostfach |
| *Gmail / Google Workspace* | Gmail-Adresse und App-Passwort |
| *Anderer Mailserver (SMTP)* | Zugangsdaten des Postausgangsservers |
| *Kein E-Mail-Versand* | nichts; Einladungslink und *Passwort vergessen?* sind aus |

Für alle Wege: Unter *Öffentliche Adresse der App* steht die Adresse, auf die die Links zeigen. **Testmail senden** speichert die Angaben und schickt sofort eine Mail; scheitert sie, steht der Grund unter den Knöpfen.

<!-- help: admin.mail.gmail -->
### Versand über Gmail
Die Schritte stehen auch direkt im Gmail-Bereich, mit Links zu den Google-Seiten.

1. Im Google-Konto unter *Sicherheit* (`myaccount.google.com/security`) die **Bestätigung in zwei Schritten** einschalten.
2. Unter `myaccount.google.com/apppasswords` ein **App-Passwort** erzeugen; als Name z. B. „Plan and Dispatch“. Das normale Kontopasswort nimmt Google nicht an. Fehlt die Seite, ist die Bestätigung in zwei Schritten noch aus, oder bei Google Workspace hat der Administrator App-Passwörter gesperrt.
3. *Gmail-Adresse* und das 16-stellige *App-Passwort* eintragen; Leerzeichen im App-Passwort stören nicht. Die Adresse ist zugleich der Absender.
4. **Speichern**, dann **Testmail senden**. Meldet die Testmail *Anmeldung am Mailserver abgelehnt*, stimmt das App-Passwort nicht oder es wurde das Kontopasswort eingetragen.

Änderst du das Passwort des Google-Kontos, verfällt das App-Passwort und muss neu erzeugt werden.

<!-- help: admin.mail.smtp -->
### Versand über SMTP (anderer Mailanbieter)
Die Angaben nennt dein Mailanbieter unter „Postausgangsserver“: *SMTP-Server*, *Verschlüsselung*, *Port*, *Absenderadresse*, *Benutzername* und *Passwort*.
- **Verschlüsselung:** *STARTTLS* (meist Port 587) oder *SSL/TLS* (meist Port 465). *Keine* geht nur ohne Anmeldung, etwa für ein internes Mailsystem auf Port 25; ein Passwort wird nie unverschlüsselt übertragen. Der übliche Port wird beim Umstellen mitgezogen.
- Das **Zertifikat** der Gegenstelle muss gültig sein; ein selbst ausgestelltes wird abgelehnt.
- Änderst du *SMTP-Server* oder *Benutzername*, musst du das **Passwort neu eintragen**. So geht es nie an eine falsche Adresse.
- IMAP-Daten werden nicht gebraucht: IMAP dient nur dem Empfang.

<!-- help: admin.m365.mailboxes -->
### Microsoft 365: Welche Postfächer du brauchst
| Wofür | Empfehlung |
|---|---|
| **Absender der Mails** (Einladung, Passwort-Link) | Ein **freigegebenes Postfach**, z. B. `dispatcher@firma.de`. Es braucht bis 50 GB keine Lizenz, und niemand meldet sich daran an. |
| **Admin-Konto im Dispatcher** | Die **echte, persönliche Adresse** der Person, die administriert. Dorthin geht der Link bei *Passwort vergessen?*. |
| **Kalender der Mitarbeiter** | Deren vorhandene Postfächer, siehe [Postfach je Benutzer verbinden](#microsoft-365-postfach-je-benutzer-verbinden). |

- **Keine erfundene Adresse:** Microsoft verschickt nur aus einem Postfach, das es wirklich gibt. An eine erfundene Adresse beim Admin-Konto käme auch kein Passwort-Link an.
- **Kein eigener Admin-Benutzer** im Domänencontroller oder in Exchange: Der Dispatcher meldet sich über die App-Registrierung an, nicht als Person. Ein Admin-Benutzer hätte unnötige Rechte, ein Passwort, das abläuft, und oft eine Lizenz.
- **Zweites Admin-Konto** im Dispatcher für eine weitere Person anlegen, damit ihr euch nicht aussperrt.
- **Exchange lokal und Microsoft 365 gekoppelt (Hybrid):** das freigegebene Postfach im lokalen Exchange Admin Center anlegen; es wird abgeglichen.
- **Nur lokaler Exchange-Server ohne Microsoft 365:** Dieser Weg geht dann nicht. Nimm den Versandweg *Anderer Mailserver (SMTP)*; Kalender lassen sich nicht verbinden.

<!-- help: admin.mail.m365 -->
### Microsoft 365: Versand Schritt für Schritt
Am einfachsten richtet das ein *globaler Administrator* bei Microsoft 365 ein. Sonst nötig: *Exchange-Administrator* (Schritt 1), *Cloudanwendungsadministrator* (Schritt 2 und Zustimmungen) und für Schritt 3 die Exchange-Rollengruppe *Organization Management*. Microsoft benennt Menüs gelegentlich um; der englische Name steht jeweils in Klammern.

**Schritt 1: Absenderpostfach anlegen**
1. `admin.microsoft.com` öffnen → *Teams und Gruppen* (Teams & groups) → *Freigegebene Postfächer* (Shared mailboxes).
2. *Freigegebenes Postfach hinzufügen* (Add a shared mailbox): Name „Plan and Dispatch“, Adresse `dispatcher@firma.de`. Mitglieder sind nur nötig, wenn jemand Antworten lesen soll.
3. Die Anmeldung für dieses Konto bleibt **gesperrt**; so legt Microsoft es an.

**Schritt 2: App registrieren**
1. `entra.microsoft.com` öffnen → *App-Registrierungen* (App registrations) → *Neue Registrierung* (New registration).
2. Name „Plan and Dispatch“, Kontotyp **nur einzelner Mandant** (Single tenant only). Die Umleitungs-URI bleibt leer. *Registrieren*.
3. Auf der Seite *Übersicht* (Overview) kopieren: **Anwendungs-ID (Client)** und **Verzeichnis-ID (Mandant)**.
4. *Zertifikate & Geheimnisse* (Certificates & secrets) → *Geheime Clientschlüssel* (Client secrets) → *Neuer geheimer Clientschlüssel* (New client secret). Laufzeit höchstens 24 Monate, Microsoft empfiehlt unter 12. Sofort die Spalte **Wert** (Value) kopieren, nicht die *Geheime ID* (Secret ID); der Wert ist nur einmal sichtbar.
5. Das Ablaufdatum in den Kalender eintragen. Danach muss ein neuer Schlüssel in den Dispatcher.
6. Zurück zur Startseite → *Unternehmensanwendungen* (Enterprise applications) → „Plan and Dispatch“ → **Objekt-ID** (Object ID) kopieren. Die Objekt-ID unter *App-Registrierungen* ist eine andere und funktioniert nicht.

**Schritt 3: Senderecht nur für dieses Postfach**

In Entra ID **keine** Anwendungsberechtigung `Mail.Send` erteilen: Sie gälte für alle Postfächer und würde die Begrenzung aufheben. Wurde sie schon erteilt, dort entfernen. Stattdessen in PowerShell, mit den Werten aus Schritt 2:

```powershell
Install-Module ExchangeOnlineManagement      # nur beim ersten Mal
Connect-ExchangeOnline
New-ServicePrincipal -AppId <Anwendungs-ID> -ObjectId <Objekt-ID> -DisplayName "Plan and Dispatch"
New-ManagementScope -Name "Dispatcher Absender" -RecipientRestrictionFilter "PrimarySmtpAddress -eq 'dispatcher@firma.de'"
New-ManagementRoleAssignment -App <Anwendungs-ID> -Role "Application Mail.Send" -CustomResourceScope "Dispatcher Absender"
Test-ServicePrincipalAuthorization -Identity <Anwendungs-ID> -Resource dispatcher@firma.de
```

Der letzte Befehl muss bei `Application Mail.Send` in der Spalte *InScope* `True` zeigen. Mit einer anderen Adresse geprüft muss dort `False` stehen.

**Schritt 4: Im Dispatcher eintragen**
1. Admin → Benutzer → *E-Mail-Versand* → Versandweg *Microsoft 365*.
2. *Verzeichnis-ID (Mandant)*, *Anwendungs-ID (Client)*, *Geheimer Clientschlüssel* (der **Wert**) und als *Absenderpostfach* `dispatcher@firma.de` eintragen. Über jedem Feld steht beim Darüberfahren mit der Maus, woher der Wert kommt.
3. *Öffentliche Adresse der App*: die Adresse, mit der deine Benutzer den Dispatcher öffnen.
4. **Testmail senden** (speichert vorher). Nach Schritt 3 kann es bis zu zwei Stunden dauern, bis Microsoft das Recht anwendet.
5. Admin → Benutzer → dein Admin-Konto: deine persönliche Adresse bei *E-Mail* eintragen.

Nach einer Rücksicherung auf einen Server mit anderem `SECRET_KEY` den Schlüssel bzw. das Mail-Passwort sowie KI-Schlüssel und HubSpot-Token neu eintragen; Benutzer mit zwei Faktoren melden sich mit einem Wiederherstellungscode an oder werden zurückgesetzt.

<!-- help: admin.m365.users -->
### Microsoft 365: Postfach je Benutzer verbinden
Verbunden wird der **Kalender** des Postfachs, nur lesend. Mails liest der Dispatcher nicht; Einladungen und Passwort-Links gehen immer vom Absenderpostfach aus. Schritt 2 (App registrieren) und Schritt 4 (Angaben speichern) aus [Versand Schritt für Schritt](#microsoft-365-versand-schritt-für-schritt) müssen erledigt sein. Läuft der Versand über einen anderen Weg, trotzdem einmal *Microsoft 365* wählen, speichern und danach zurückstellen.

| | **Zentral** | **Mitarbeiter verbindet selbst** |
|---|---|---|
| Wer richtet ein | der Admin für alle | jeder für sich, einmal |
| Nötig | Gruppe und PowerShell | öffentliche https-Adresse der App |
| Passt zu | festem Team, alle sollen dabei sein | freiwilliger Teilnahme, wenigen Personen |

**Empfehlung:** *Zentral*, wenn alle geplanten Mitarbeiter dabei sein sollen. Vorher Datenschutz und Betriebsrat einbeziehen.

**Für beide Wege: Benutzer und Postfach zuordnen**
1. Admin → Mitarbeiter: bei jeder Person die *E-Mail* des Postfachs eintragen.
2. Admin → Benutzer: beim Konto der Person unter *Mitarbeiter (Board-Spalte)* diesen Mitarbeiter wählen. Nur so sieht sie ihren Kalender.

**Weg A: Zentral durch den Admin**
1. Gruppe anlegen und die Personen **direkt** aufnehmen; Mitglieder verschachtelter Gruppen zählen nicht. In Entra ID **keine** Anwendungsberechtigung `Calendars.Read` erteilen, sie gälte für alle Postfächer.

```powershell
Connect-ExchangeOnline
New-DistributionGroup -Name "Dispatcher Kalender" -Type Security
Add-DistributionGroupMember -Identity "Dispatcher Kalender" -Member mitarbeiter@firma.de   # je Person
$gruppe = (Get-DistributionGroup "Dispatcher Kalender").DistinguishedName
New-ManagementScope -Name "Dispatcher Kalender" -RecipientRestrictionFilter "MemberOfGroup -eq '$gruppe'"
New-ManagementRoleAssignment -App <Anwendungs-ID> -Role "Application Calendars.Read" -CustomResourceScope "Dispatcher Kalender"
Test-ServicePrincipalAuthorization -Identity <Anwendungs-ID> -Resource mitarbeiter@firma.de
```

   Meldet PowerShell, dass die App unbekannt ist, fehlt `New-ServicePrincipal` aus Schritt 3 des Versands.
2. Admin → Abwesenheit → **Kalender**: *Zentral (Microsoft 365)* anhaken und in der Tabelle je Person *Zentral*. *Speichern*.
3. *Jetzt abrufen*. In der Spalte *Verbindung und letzter Abruf* steht danach die Uhrzeit. Klappt es nicht, bis zu zwei Stunden warten und wiederholen.
4. Neue Person: in die Gruppe aufnehmen, E-Mail eintragen, *Zentral* anhaken. Beim Ausscheiden: aus der Gruppe nehmen und das Häkchen entfernen.

**Weg B: Mitarbeiter verbindet selbst**

Einmalig durch den Admin:
1. Admin → Abwesenheit → **Kalender**: *Mitarbeiter verbindet selbst (Microsoft 365)* anhaken, in der Tabelle je Person *Verbindet selbst*, *Speichern*. Die Karte zeigt jetzt die **Umleitungs-URI**; kopieren.
2. Entra ID → *App-Registrierungen* → „Plan and Dispatch“ → *Authentifizierung* (Authentication) → *Umleitungs-URI hinzufügen* (Add Redirect URI) → **Web** → Adresse genau so einfügen → *Konfigurieren*.
3. *API-Berechtigungen* (API permissions) → *Berechtigung hinzufügen* → *Microsoft Graph* → **Delegierte Berechtigungen** → `Calendars.Read` → hinzufügen. Danach *Administratorzustimmung erteilen* (Grant admin consent), sonst fragt Microsoft je nach Firmeneinstellung jeden Benutzer nach einer Freigabe.

Danach jeder Mitarbeiter, dauert etwa eine Minute:
1. Im Dispatcher oben rechts auf das Konto → **Benutzereinstellungen** → **Kalender verbinden**.
2. **Microsoft 365 verbinden** klicken, das Firmenkonto wählen und der Anfrage zustimmen.
3. Die Meldung „Kalender verbunden.“ erscheint; die Termine stehen unter *Meine Aufgaben → Kalender*. *Trennen* beendet die Verbindung jederzeit.

Wie Termine in die Planung eingehen, steht unter [Termine und Planungspuffer](#termine-und-planungspuffer).

<!-- help: admin.m365.errors -->
### Microsoft 365: Fehlermeldungen
| Meldung | Ursache und Abhilfe |
|---|---|
| `AADSTS7000215` | Falscher Clientschlüssel: meist die *Geheime ID* statt **Wert** kopiert. Neuen Schlüssel anlegen. |
| `AADSTS7000222` | Clientschlüssel abgelaufen. Neuen anlegen und eintragen. |
| `AADSTS700016` | Anwendungs-ID falsch oder aus einem anderen Mandanten. |
| `AADSTS90002` | Verzeichnis-ID falsch. |
| `AADSTS50011` | Umleitungs-URI in Entra ID stimmt nicht genau mit der auf der Karte *Kalender* überein. |
| `AADSTS65001`, `AADSTS90094` | Zustimmung fehlt: *Administratorzustimmung erteilen*. |
| `ErrorAccessDenied` | Recht in Exchange Online fehlt, gilt nicht für dieses Postfach oder ist noch keine zwei Stunden alt. Mit `Test-ServicePrincipalAuthorization` prüfen. |
| `ErrorInvalidUser`, `ResourceNotFound` | Das Postfach gibt es nicht, oder die Adresse weicht vom Anmeldenamen (UPN) ab. Dann den Anmeldenamen eintragen. |
| „E-Mail-Adresse fehlt“ bzw. *Zentral* ist grau | Beim Mitarbeiter fehlt die E-Mail-Adresse. |

<!-- help: admin.visibility -->
### Sichtbarkeit und Rechte
Legt fest, welche Mitarbeiter(spalten) ein Benutzer sieht und welche Zusatzrechte gelten.
- **Sichtbarkeit und Zuweisung** *(seit v2.170)* — standardmäßig gilt, was das Team des verknüpften Mitarbeiters festlegt (siehe [Team-Rechte](#team-rechte)); die Auswahl zeigt den geerbten Wert („Wie Team „Support": Eigenes Team").
  - *Sichtbarkeitsstufe:* eine abweichende Stufe — *Nur eigene Aufgaben*, *Eigenes Team*, *Eigenes Team und diese Teams* (mit Auswahl) oder *Alle* — ersetzt den Teamwert für diesen Benutzer, enger oder weiter.
  - *Zuweisungsrechte:* *Wie Team* oder *Eigene Rechte* mit derselben Matrix wie am Team. Ohne Mitarbeiter-Verknüpfung greifen Stufe „nur eigene/Team" und Zuweisungsrechte nicht (es gibt keine eigene Spalte).
- **Zusätzlich einschränken (Teams/Standorte)** — optionale Checkbox-Listen. Angehakt = nur diese Mitarbeiter (**Oder-Verknüpfung**: Team **oder** Standort freigegeben ⇒ sichtbar), **zusätzlich** zur Stufe — sichtbar ist nur, was beides erlaubt. Nichts angehakt = keine zusätzliche Einschränkung. Der **Eingang** ist immer sichtbar; **Admins sehen immer alles**.
- **Kunden sehen** *(seit v2.223)* — welche Kunden, Adressen, Ansprechpartner und Projekte der Benutzer sieht: *Alle Standorte* (Standard), *Eigener Standort* (der des verknüpften Mitarbeiters) oder *Ausgewählte Standorte*. Kunden, die [für alle Standorte freigegeben](user-handbuch.md#kunden-nach-standort-freigeben) sind, sieht jeder. Die Einstellung ist unabhängig von den sichtbaren Mitarbeitern; *Planer* und *Darf Stammdaten pflegen* heben sie nicht auf. Auch wer ein Projekt leitet, braucht den Standort des Kunden. Die Portfolio-Übersicht bleibt unternehmensweit.
- Die frühere Einstellung *Fremdeinträge (App/Web)* ist in der Stufe *Nur eigene Aufgaben* aufgegangen; bestehende Häkchen wurden beim Update übernommen.

Gruppe **Rechte** — einzelne Häkchen, Admins haben sie immer:
- *Darf Stammdaten pflegen* — Kunden, Aufgabentypen, Beteiligte, Projekte und Meilensteine anlegen/bearbeiten.
- *Planer* *(seit v2.162)* — KI-Vorschlag, Auto-Verteilung (Board, Mehrfachauswahl, iOS-App), Planer-Hinweise in der Glocke („N Aufgaben warten auf manuelle Planung", Agent-Fehler), Planung neu berechnen und Abwesenheiten eintragen **für andere** Mitarbeiter, alle Überbuchungs-Freigaben. Planer sind von der Umverteilungssperre ausgenommen. **Ohne Planer-Recht ist die Auto-Verteilung-Knopf ausgeblendet.**
- *Portfolio-Übersicht* *(seit v2.168)* — erlaubt die Ansicht **Portfolio** (Kennzahlen, kritische Themen und Projekte des **ganzen Unternehmens**, filterbar nach Team, Standort und Mitarbeiter) samt Excel-Export. Die Portfolio ist die einzige unternehmensweite Sicht und ignoriert deshalb die Sichtbarkeit je Team/Standort; Einzelaufgaben öffnen trotzdem nur, wenn der Benutzer sie sehen darf. Das Häkchen steht auch im Config-Export/-Import.
- *Darf Aufgaben löschen* — sonst nur Admins. Aufgaben mit gebuchten Zeiten lassen sich weiterhin nicht löschen (archivieren).
- *Nur lesen* — der Benutzer sieht das Board, kann aber nichts anlegen, ändern, verschieben oder importieren. Erlaubt bleiben eigene Zeitbuchungen, Kommentare, eigene Abwesenheiten und persönliche Einstellungen. Eine über das Outlook-Add-in angehängte E-Mail wird als Kommentar gespeichert und öffnet eine erledigte Aufgabe nicht wieder.

> Die Durchsetzung erfolgt serverseitig und gilt für Browser **und** App.

---

<!-- help: admin.employees -->
## 2. Mitarbeiter

Legt die **Board-Spalten** an — jeder Mitarbeiter ist eine Spalte. Name und E-Mail werden für Mail-Entwürfe genutzt, die Skills als Kontext für die KI-Verteilung.

![Screenshot: Admin — Mitarbeiter](screenshots/admin-mitarbeiter.png)

- **Liste links** — alle Mitarbeiter mit Farbpunkt, Name und darunter *Kürzel · Team · Wochenstunden*. Ein Klick öffnet den Mitarbeiter rechts; mit den Pfeiltasten wandert man durch die Liste. Ein blauer Punkt zeigt ungespeicherte Änderungen — wer dann einen anderen Mitarbeiter wählt, wird gefragt, ob die Änderungen verworfen werden sollen.
- **+ Neuer Mitarbeiter** — neuer Mitarbeiter mit freiem *Kürzel* (z. B. `ma03`). Das Kürzel ist Pflicht und darf noch nicht vergeben sein. **Abbrechen** verwirft die Neuanlage.
- **Speichern** (unten rechts) — sichert den angezeigten Mitarbeiter.
- **Entfernen** (oben rechts) — löscht den Mitarbeiter nach Rückfrage sofort; seine Board-Spalte entfällt.

### Felder je Mitarbeiter

**Pro Mitarbeiter (Felder)** — im Formular gruppiert nach *Person* (Name, E-Mail, Farbe), *Organisation* (Team, Standort, CRM/ERP-Benutzername), *Kapazität* (Wochenstunden, Puffer, Arbeitszeit, Arbeitstage) und *KI-Profil* (Skills, Skill-Tags):

| Feld | Bedeutung |
|---|---|
| *Name* | Vor- und Nachname (für Mail-Entwürfe). |
| *E-Mail* | Empfängeradresse der Status-Mails. |
| *Team* | Team-Zuordnung (Dropdown, aus Tab 3). |
| *Standort* | Standort-Zuordnung (Dropdown, aus Tab 3). |
| *Zuweisungsrechte* | Stehen seit v2.170 am **Team** (Tab 3 → *Rechte…*) und optional am **Benutzer**. Das frühere Häkchen *Umverteilungssperre* am Mitarbeiter wurde beim Update in die Benutzer-Rechte „nur aus dem Eingang nehmen" übernommen. |
| *CRM/ERP-Benutzername* | Abgleichfeld für ERP-/HubSpot-Zuordnung (z. B. der Login im Fremdsystem). Passt ein eingehendes Ticket, landet es direkt in dieser Spalte statt im Eingang. |
| *Wochenstunden* | Verfügbare Stunden/Woche (0–60). Basis für Auslastung, Kapazitätsprüfung der Auto-Verteilung **und die Kapazität im Board-Spaltenkopf**. Ohne Eintrag zeigt die Spalte dort ein „—"; ist bei **niemandem** etwas eingetragen, entfällt die Anzeige ganz. |
| *Puffer %* | Anteil für Administration/Sonstiges (0–90). Wird vor der Auslastungsberechnung von den Wochenstunden abgezogen. |
| *Arbeit ab / bis* | Arbeitszeit (HH:MM), beide oder keines. Bestimmt nur das Betriebszeitfenster des **Verteil-Agenten** (Abschnitt 6a); die Kapazitätsrechnung bleibt tagesgenau. Leer = Standardfenster des Agents. |
| *Arbeitstage* | Sieben Umschalter Mo–So: an welchen Tagen die Wochenstunden anfallen. **Nichts ausgewählt bedeutet Mo–Fr.** Die Wochenstunden sagen *wie viel*, die Arbeitstage *an welchen Tagen*. Maßgeblich nur dafür, welche Tage eine Abwesenheit kostet — die Gesamtkapazität ändert sich dadurch nicht. |
| *Farbe* | Spaltenfarbe im Board. Ohne eigene Farbe greift die Teamfarbe, sonst Grau. Das ✕ entfernt die Farbe. |
| *Profil / Skills* | Freitext-Beschreibung der Kompetenzen — Kontext für den Verteil-Prompt. Verknüpfte Benutzer können in ihren Benutzereinstellungen selbst neue Fähigkeiten **anhängen** (kommagetrennt, ans Ende); ändern oder löschen kannst nur du. |
| *Skill-Tags* | Komma-getrennte Stichwörter (z. B. `sql, migration, dms`). **Vorfilter** für die Auto-Verteilung bei vielen Mitarbeitern (siehe [KI-Funktionen](ki-funktionen.md)). |

Nicht-Standardrollen tragen oben rechts **Entfernen** und sind damit löschbar.

---

<!-- help: admin.org -->
## 3. Teams & Standorte

Gruppiert Mitarbeiter in Teams und Standorte. Das Erscheinungsbild steht im Tab [Erscheinungsbild](#11-erscheinungsbild), die Budgetregeln unter [Budget & Zeiten](#5-budget--zeiten).

![Screenshot: Admin — Teams & Standorte](screenshots/admin-teams.png)

### Karte „Teams"
Pro Team: **Teamname**, **Farbe** (✕ entfernt), **Logo…** (Upload; wird klein verkleinert und **sofort** gespeichert), **Logo entfernen**, **Rechte…**, ✕ **Entfernen**. **+ Team hinzufügen**. Ein Team-Logo erscheint im Board-Spaltenkopf und im Aufgaben-Dialog statt des Teamnamens.

<!-- help: admin.team_rights -->
### Team-Rechte
**Rechte…** *(speichert sofort)* gilt für alle Benutzer, deren verknüpfter Mitarbeiter in diesem Team ist. Am Benutzer lässt sich beides abweichend setzen ([Sichtbarkeit und Rechte](#sichtbarkeit-und-rechte)); Planer und Admins dürfen immer alles.

**Was sehen die Mitglieder?** — eine von vier Stufen. Der Eingang ist immer sichtbar.

| Stufe | Sichtbar |
|---|---|
| *Nur eigene Aufgaben* | die eigene Spalte |
| *Eigenes Team* | + alle Mitglieder des Teams und Mitarbeiter ohne Team |
| *Eigenes Team und diese Teams* | + die Mitglieder der ausgewählten Teams |
| *Alle* (Standard) | alle Mitarbeiter |

**Aufgaben zuweisen** *(seit v2.170)* — was Mitglieder mit Aufgaben tun dürfen, die sie sehen. Spalten: *Im eigenen Team* / *Andere Teams* (Mitarbeiter ohne Team zählen als „andere"):

| Zeile | Bedeutung |
|---|---|
| *Aus dem Eingang nehmen* | eine Aufgabe aus dem Eingang in die eigene Spalte ziehen |
| *Von Kollegen nehmen* | die Aufgabe eines Kollegen in die eigene Spalte holen |
| *An Kollegen abgeben* | eine eigene Aufgabe einem Kollegen geben — auch eine neue Aufgabe direkt für ihn anlegen |

Immer erlaubt: eigene Aufgaben in den Eingang zurücklegen und neue Aufgaben im Eingang oder für sich selbst anlegen. **Aufgaben zwischen zwei anderen Personen umhängen** (auch Eingang → Kollege oder Kollege → Eingang) dürfen nur **Planer** und Admins. Nicht erlaubte Ziele sind im Aufgabendialog ausgegraut, ein Ziehen dorthin wird abgewiesen; Excel-Import und KI-Erfassung legen solche Aufgaben in den Eingang. Standard nach dem Update: alles angehakt (wie bisher); eine frühere *Umverteilungssperre* wurde zu „nur aus dem Eingang nehmen".

### Karte „Standorte"
Pro Standort: Name (z. B. „Berlin"), Farbe, **Logo…**/**Logo entfernen**, ✕. **+ Standort hinzufügen**. Standort-Logos erscheinen im Board-Spaltenkopf, im Aufgaben-Dialog und im Kopf der Excel-Exporte. Ein Standort lässt sich erst löschen, wenn er bei keinem Kunden, keiner Adresse und keinem Benutzer mehr als Freigabe eingetragen ist.

**Teams & Standorte speichern** sichert Namen und Farben aller Zeilen (Logos werden bereits beim Upload gespeichert).

---

<!-- help: admin.absence -->
## 4. Abwesenheit

Hier erfasst und verwaltest du **Abwesenheiten** aller Mitarbeiter — sie senken die Kapazität. Mitarbeiter melden ihre eigene Abwesenheit im Board (☰ → **Abwesenheit melden**); dieser Tab ist die Verwaltungsliste über alle Zeiträume.

![Screenshot: Admin — Abwesenheit](screenshots/admin-abwesenheit.png)

### 4.1 Abwesenheiten

Gemeldet wird eine Abwesenheit an **einer** Stelle: im Board über ☰ → **Abwesenheit melden** (dort prüft die App gleich, welche Aufgaben betroffen sind). Der Knopf **Abwesenheit melden …** in der Karte „Abwesenheiten“ öffnet genau diesen Dialog im Board; auch die Knöpfe in „Meine Aufgaben“, im Kalender und in der Auslastung führen dorthin. Felder des Dialogs:

| Feld | Bedeutung |
|---|---|
| *Mitarbeiter* | Wessen Abwesenheit erfasst wird. Mitarbeiter können ihre eigene melden, Admins die aller. |
| *Art* | Urlaub, Krank, Fortbildung, Sonstiges. |
| *Von* / *Bis* | Zeitraum einschließlich beider Tage. Ein einzelner Tag: beide gleich. |
| *Beginn* | „ganzer Tag" oder „ab Mittag" — der **erste** Tag zählt dann nur halb. |
| *Ende* | „ganzer Tag" oder „bis Mittag" — der **letzte** Tag zählt dann nur halb. |
| *Notiz* | Freitext, erscheint in der Liste. |

Die Karte „Erfasste Abwesenheiten“ zeigt alle erfassten Abwesenheiten mit der Spalte **Arbeitstage** — die Zahl, um die die Kapazität sinkt. Sie berücksichtigt die Arbeitstage des Mitarbeiters: wer Mo–Mi arbeitet, verliert durch eine Abwesenheit am Donnerstag nichts.

**Wo eine Abwesenheit wirkt:** Kapazitäts-Pille im Board-Spaltenkopf, Auslastungssicht, „Meine Aufgaben", KI-Wochenbriefing und die automatische Verteilung — überall mit demselben Betrag. Wer abwesend ist, bekommt von der KI keine Aufgaben mehr zugeteilt.

**Drei Grenzen, die man kennen muss:**

- **Feiertage pflegst du selbst** (Karte „Feiertage" unter dem Abwesenheiten-Tab, Details in der Tabelle unten): „Gesetzliche Feiertage anlegen" rechnet die Feiertage eines Bundeslands für ein Jahr, gewählt wird der Standort, für den sie gelten (leer = alle). Danach lässt sich jeder Eintrag löschen oder ergänzen — nicht enthalten sind gemeindeabhängige Feiertage (z. B. Mariä Himmelfahrt in Bayern), Brückentage und Betriebsferien. Ein Feiertag ist ein ganzer freier Tag und zählt innerhalb einer Abwesenheit nicht doppelt. Ohne Eintrag rechnet die Planung wie bisher mit voller Kapazität.

**Karte „Feiertage“ — Felder:**

| Feld | Eingabe | Wirkung |
|---|---|---|
| *Jahr* | Zahl 2000–2100 | Wählt das Jahr; die Liste lädt beim Ändern neu. |
| *Gilt für* | *Alle Standorte* oder ein Standort | Begrenzt den Feiertag auf die Mitarbeiter dieses Standorts (Kapazität). |
| *Bundesland* | Auswahl | Vorlage für **Gesetzliche Feiertage anlegen**. |
| *Gesetzliche Feiertage anlegen* | Knopf | Legt die Feiertage des Bundeslands für das Jahr an. Vorhandene bleiben; die Meldung nennt, wie viele neu angelegt und wie viele schon da waren. |
| *Datum* | Datum | Pflicht für einen eigenen Eintrag. |
| *Bezeichnung* | Text, max. 100 Zeichen | Pflicht für einen eigenen Eintrag; erscheint in der Liste der Feiertage. |
| *Eintrag hinzufügen* | Knopf | Speichert Datum und Bezeichnung. Ohne beides meldet die Karte, was fehlt. |
| Liste | je Eintrag Löschen | Entfernt den Feiertag; die Kapazität steigt wieder. |

- **Ohne gepflegte Wochenstunden wirkt eine Abwesenheit nirgends in der Planung** — dort gibt es keine Kapazität, von der etwas abgezogen werden könnte.
- **Eine Abwesenheit verschiebt nicht von selbst Termine.** Sie senkt die Kapazität; was mit den betroffenen Aufgaben geschieht, entscheidest du in der Aktionsliste (4.2).

<!-- help: admin.calendars -->
### Persönliche Kalender (Microsoft 365, Google)
Die Karte **Kalender** (Admin → Abwesenheit) zeigt Termine aus den persönlichen Kalendern der Mitarbeiter in „Meine Aufgaben → Kalender“ und rechnet sie auf Wunsch in die Planung ein. Du legst fest, welche Arten erlaubt sind; anfangs sind alle aus.

| Art | Was nötig ist |
|---|---|
| *Zentral (Microsoft 365)* | Angaben unter Benutzer → *E-Mail-Versand*, Versandweg *Microsoft 365* (speichern; für den Versand danach ein anderer Weg ist erlaubt), Leserecht in Exchange Online (unten), E-Mail-Adresse am Mitarbeiter und Häkchen *Zentral*. Der Mitarbeiter muss nichts tun. |
| *Mitarbeiter verbindet selbst (Microsoft 365)* | Dieselbe App-Registrierung, öffentliche **https**-Adresse der App, in Entra ID die angezeigte *Umleitungs-URI* (Plattform *Web*) und die **delegierte** Berechtigung `Calendars.Read`. |
| *Google per Link* | Der Mitarbeiter trägt die „Privatadresse im iCal-Format“ ein. Google-Firmenkonten können diese Adresse sperren. |

In der Tabelle stehen je Mitarbeiter die erlaubten Arten, ob sein Kalender in die **Planung** zählt, eine abweichende **Puffer**-Regel sowie Verbindung und letzter Abruf. *Trennen* entfernt eine Verbindung, *Jetzt abrufen* holt die Termine sofort, sonst geschieht das alle 15 Minuten (7 Tage zurück bis 60 Tage voraus). **Schaltest du eine Art aus, werden ihre Zugangsdaten und Termine gelöscht.**

**Wer sieht was:** Die Person selbst, Planer und Admins sehen den Betreff, Kollegen nur „Belegt“. Bei privaten Terminen sieht nur die Person selbst den Betreff. Inhalt, Ort und Teilnehmer speichert die App nie. Kläre die Nutzung vorab mit Datenschutz und Betriebsrat.

**Einrichten:** Schritt für Schritt für beide Microsoft-Wege unter [Microsoft 365: Postfach je Benutzer verbinden](#microsoft-365-postfach-je-benutzer-verbinden).

<!-- help: admin.calendars.buffer -->
### Termine und Planungspuffer
Mit **Termine in der Planung berücksichtigen** kürzen Termine die Kapazität in Spaltenkopf, Auslastung, KI-Verteilung und Tagesplanung. Es zählt nur Zeit innerhalb der Arbeitszeit (ohne gepflegte Arbeitszeit 7 bis 19 Uhr), Überschneidungen einmal, je Tag höchstens ein Arbeitstag. Bei Microsoft zählen „Gebucht“ und „Abwesend“, nicht „Mit Vorbehalt“; bei Google alles, was als „Beschäftigt“ eingetragen ist.

- **Termine zuerst vom Puffer abziehen** (Vorgabe): Erst was über den Puffer hinausgeht, kürzt die planbare Zeit. Beispiel 8-Stunden-Tag mit 20 % Puffer (6,4 h planbar): 1 h Termine → weiter 6,4 h, 3 h Termine → 5,0 h.
- **Termine zusätzlich zum Puffer abziehen:** 3 h Termine → 3,4 h.

**Vorschau Puffer** zeigt beide Regeln je Mitarbeiter mit den echten Terminen der nächsten 4 Wochen, ohne etwas zu ändern. Aufgaben verschieben sich durch Termine nie von selbst; überbuchte Tage sind im Kalender markiert.

<!-- help: absence.conflicts -->
### 4.2 Betroffene Aufgaben klären (Aktionsliste)

Jede Zeile der Liste hat den Knopf **Aufgaben klären**. Er öffnet das Board mit der **Aktionsliste** dieser Abwesenheit — dieselbe, die sich im Board direkt nach dem Speichern einer Abwesenheit öffnet, wenn Aufgaben betroffen sind.

Die Liste zeigt jede offene Aufgabe der Person, die an einem Abwesenheitstag fällig ist: Nummer, Titel, Kunde, die ersten zwei Zeilen der Beschreibung, nächster Schritt, Frist und Aufwand. Je Zeile eine Entscheidung:

| Entscheidung | Wirkung |
|---|---|
| *Ignorieren* | Nichts wird geschrieben — der Engpass bleibt bewusst stehen. |
| *Verschieben* | Neue Frist, vorbelegt mit dem **ersten freien Arbeitstag** nach der Abwesenheit (nach den Arbeitstagen des Mitarbeiters und unter Berücksichtigung weiterer Abwesenheiten). Änderbar, nie vor heute. |
| *Umverteilen* | Mitarbeiterauswahl mit **freier Kapazität** — dieselbe Zahl wie im Spaltenkopf, abzüglich dessen, was die Liste bereits umverteilt. Auch „Eingang" ist wählbar. |

**Entscheidungen übernehmen** schreibt alles auf einmal und öffnet danach einen **Mail-Entwurf an den Mitarbeiter** mit allen verschobenen und übergebenen Aufgaben. Die Kunden schreibst du selbst an: Am Ende des Entwurfs steht je betroffenem Kunden dessen **Ansprechpartner** aus dem Kundenstamm (Name, Mail, Telefon) — der des Projekts, falls dort einer gewählt ist (Stammdaten → Projekte), sonst der Hauptansprechpartner — der Entwurf selbst geht nur an den Mitarbeiter, ohne Kundenadresse im Cc. Kunden ohne gepflegten Ansprechpartner bekommen keine Zeile.

Wurde eine Aufgabe inzwischen von jemand anderem geändert, erledigt oder archiviert, wird sie **nicht überschrieben**; die Liste nennt sie mit Grund. Jede Änderung steht im Aktivitätsprotokoll der Aufgabe unter deinem Namen.

> Der frühere **Massen-Verschieber** („alle Aufgaben um X Wochen") ist mit v2.139 entfallen — die Aktionsliste ersetzt ihn mit einer Entscheidung je Aufgabe.

### Karte „Eigene Abwesenheitsarten“
**Eigene Abwesenheitsarten** ergänzen Urlaub, Krank, Fortbildung und Sonstiges, durch Komma getrennt (z. B. Elternzeit). Eine verwendete Art bleibt erhalten. Speichern mit **Speichern** in der Karte.

---

<!-- help: admin.budget -->
## 5. Budget & Zeiten

Budgetregeln und Einstellungen der Zeiterfassung im Admin-Bereich: wann eine Begründung nötig ist, ob ohne Budgetfreigabe gebucht werden darf, welche Leistungsarten es gibt und welche Monate gesperrt sind.

![Screenshot: Admin — Budget & Zeiten](screenshots/admin-budget.png)

<!-- help: admin.system.budget -->
### Karte „Budgetregeln“
- **Begründung ab Überschreitung von … %** (`time_budget_pct`, 0–500, Schritt 5). Überschreitet die gebuchte Zeit das geschätzte Budget über diesen Schwellwert, ist beim Speichern eine Begründung Pflicht. **0 %** = jede Überschreitung ist begründungspflichtig. Aufgaben ohne Schätzung werden nicht geprüft. **Speichern**.

<!-- help: admin.system.unreleased -->
### Zeiterfassung ohne Budgetfreigabe
In derselben Karte legt **Zeiterfassung ohne Budgetfreigabe** (`time_unreleased_mode`) fest, was bei Aufgaben gilt, deren Budget nicht freigegeben ist:
- **Nicht möglich (Standard)** (`block`) — es lässt sich keine Zeit erfassen. Vorhandene Einträge kann man noch korrigieren, kürzen und löschen.
- **Möglich, mit Hinweis beim Speichern** (`warn`) — die Zeit wird gespeichert, das Programm weist darauf hin.
- **Immer möglich** (`allow`) — keine Einschränkung.

Die Einstellung gilt auch für Unteraufgaben (es zählt die Hauptaufgabe) und für Buchungen über MCP. Sie gilt nur für Projektaufgaben: Ad-hoc-Aufgaben (z. B. aus Tickets) und Aufgaben ohne Projekt sind immer buchbar; was dort über das Budget hinausgeht, erscheint in der Budgetklärung (siehe Benutzer-Handbuch). Bei der Einführung wurden alle vorhandenen Aufgaben als freigegeben übernommen. Wer freigeben darf, steht im [Benutzer-Handbuch](user-handbuch.md#budget-freigeben).

<!-- help: admin.system.planning -->
### Karte „Planungszeitraum“
- **Auslastung berechnen für** (`dispatch_default_days`, 1 bis 12 Wochen, Standard 2 Wochen) legt fest, wie weit die Kapazitätsrechnung ab heute vorausschaut. Der Wert gilt für alle Benutzer und steuert drei Dinge gemeinsam, damit überall dieselbe Zahl steht:
  - die Stunden im **Spaltenkopf** des Boards und in der Gruppenleiste,
  - die **Auto-Verteilung** samt KI-Agent und Import. Hat eine Aufgabe eine spätere Frist, schaut die Verteilung bis dahin; ohne Frist zählt sie bis zum Ende des Zeitraums,
  - den Abschnitt Kapazität im **Wochenbriefing**.
- **Kurz oder lang?** Eine Woche zeigt Engpässe sofort, schwankt aber stark, und die Verteilung lässt mehr im Eingang. Ab sechs Wochen fällt eine Überlastung in der nächsten Woche kaum noch auf, und die Verteilung vergibt großzügiger.
- **Über 8 Wochen:** Termine aus persönlichen Kalendern werden nur 60 Tage voraus gelesen. Danach wirkt die Kapazität etwas zu hoch.
- Steht hier noch ein Wert in **Tagen** aus einer früheren Version, bleibt er gültig. Wähle besser ganze Wochen: Kapazität zählt wochenweise, sonst wirken Personen freier, als sie sind.
- **Kritische und hohe Aufgaben beginnen innerhalb von (Werktage)** (`prio_schedule_days`, 1–30, Standard 2). Beginnt eine solche Aufgabe später, plant die App die Spalte der Person im Hintergrund neu; sonst bleibt die Planung unverändert.

Die Auslastungssicht und „Meine Aufgaben“ rechnen je Kalenderwoche und hängen nicht von dieser Einstellung ab. Nach einer Änderung springen die Zahlen in allen Spaltenköpfen. Sag deinem Team am besten vorher Bescheid.

<!-- help: admin.system.lists -->
### Karte „Leistungsarten & Zeiten“
Die Karte enthält:
- **Leistungsarten** (Vorgabe: Abrechenbar, Gewährleistung, Hotline). Je Art legt **zählt gegen Budget** fest, ob ihre Zeiten das Budget der Aufgabe verbrauchen. Zeiten einer Art ohne Häkchen (z. B. Gewährleistung, Kulanz) lösen keine Budgetprüfung aus. **+ Leistungsart** fügt eine hinzu. Umbenennen zieht bestehende Zeiteinträge mit. Eine Art mit Zeiteinträgen ist *in Verwendung* und lässt sich nicht entfernen.
- **Leistungsart für „auf Gewährleistung setzen“** ist das Ziel der Überbuchungsprüfung, wenn Zeit dorthin verschoben oder aufgeteilt wird.
- **Stunden je Personentag** (Vorgabe 8) rechnet Angaben in Tagen in Stunden um, z. B. beim Einlesen eines Auftrags.

<!-- help: admin.system.month_lock -->
### Karte „Monate der Zeiterfassung“
Hier siehst du jeden Monat mit seinem Status und sperrst ihn, zum Beispiel nach der Abrechnung. Die Zahlen für die Abrechnung liefert ☰ → **Zeitauswertung**.

![Screenshot: Admin — Monate der Zeiterfassung](screenshots/admin-monate.png)

Die Übersicht ist nach Jahren geordnet, das neueste oben. Sie beginnt mit dem ersten Monat, in dem Zeit gebucht wurde, und reicht bis zum laufenden. Neben dem Jahr steht, wie viele Monate gesperrt sind; ein Klick darauf klappt es auf oder zu.
- **Gebucht** und **Einträge** zeigen, wie viele Stunden und Buchungen in dem Monat liegen.
- **Status** ist **Offen** oder **Gesperrt**.
- **Sperren** und **Entsperren** in der Zeile wirken sofort, ein weiteres Speichern ist nicht nötig.

Über das Feld mit **+ Monat sperren** sperrst du auch einen Monat, der nicht in der Liste steht, etwa einen künftigen.

Zeiten in einem gesperrten Monat lassen sich nicht mehr anlegen, ändern oder löschen, auf keinem Weg (Web, App, MCP). Auch die Budgetklärung stellt dort keine Einträge auf Gewährleistung um. Für eine Korrektur entsperrst du den Monat und sperrst ihn danach wieder.

---

<!-- help: admin.projects -->
## 6. Projekte & Aufgaben

Alles rund um Projekte und Aufgaben: Projektvorlagen, Fristen aus Meilensteinen, der eigene Nummernkreis und die Erinnerung an überfällige Aufgaben.

<!-- help: admin.milestones -->
### Karte „Projektvorlagen“

Es gibt drei Vorlagen: **IT-Einführung** (zwölf Phasen, PRINCE2-angelehnt), **Allgemein** (drei neutrale Meilensteine: Start und Planung, Umsetzung, Abnahme und Abschluss) und **Leer** (ohne Meilensteine). Beim Anlegen eines Projekts (Stammdaten → Projekte) wählst du die Vorlage. **Standard für neue Projekte** legt fest, welche Vorlage Projekte bekommen, die automatisch entstehen — über Ticket-Schnittstelle, Import oder Outlook — und welche bei der Anlage vorgewählt ist. Bestehende Installationen behalten *IT-Einführung* als Standard, neue starten mit *Allgemein*. Mit **Vorlage bearbeiten** wählst du, ob du *IT-Einführung* oder *Allgemein* bearbeitest. Der Knopf **📋 Meilenstein-Vorlage** im Projekt (Stammdaten → Projekte) übernimmt sie nachträglich erneut; sind schon Meilensteine vorhanden, fragt die App vorher, ob sie ersetzt werden sollen.

![Screenshot: Admin — Meilenstein-Vorlage](screenshots/admin-meilensteine.png)

Pro Zeile: **▲/▼** (Reihenfolge), **Meilensteinname**, **Wochen vor Zieltermin** (Abstand zum Zieltermin des Projekts; 0 = Woche des Zieltermins, negativ = danach, leer = Termin wird nicht abgeleitet — siehe [Benutzer-Handbuch](user-handbuch.md#zieltermin-risiko-und-fortschritt)), ✕ **Entfernen**, **KI-Stichwörter** (steuern die KI-Zuordnung) und **Beschreibung / Inhalt** (fließt ebenfalls in die KI-Zuordnung). **+ Meilenstein hinzufügen** und **Speichern**. Die mitgelieferte Vorlage legt die zwölf Phasen von 16 Wochen vor bis 2 Wochen nach dem Zieltermin; geänderte Abstände gelten für Projekte, die danach angelegt werden.

> Dieselbe Vorlage ist im Board unter Stammdaten → Projekte → **📋 Meilenstein-Vorlage** abrufbar.

<!-- help: admin.system.projects -->
### Karte „Projekte — Fristen aus Meilensteinen"
- **Frist aus dem Meilenstein übernehmen** (`milestone_due_inherit`, Standard **an**). Bekommt eine Aufgabe ohne Frist einen Meilenstein zugeordnet — von Hand, beim Import, über die Schnittstelle oder durch die KI —, übernimmt sie dessen Termin; im Aktivitätsprotokoll steht *„Fällig bis → … (vom Meilenstein übernommen)"*. Wird ein Meilenstein neu datiert (Stammdaten oder Zieltermin-Dialog), erhalten seine Aufgaben **ohne** Frist den neuen Termin. Gesetzte Fristen bleiben immer unverändert. **Speichern**.

<!-- help: admin.system.tickets -->
### Karte „Nummern — interner Nummernkreis"
Für den Betrieb ohne externes Ticketsystem.

![Screenshot: Admin — System](screenshots/admin-einstellungen.png)

| Feld | Bedeutung |
|---|---|
| Checkbox *Eigenen Nummernkreis verwenden* | Aktiviert die automatische Vergabe. |
| *Präfix (optional)* | z. B. `SV-` (max. 16 Zeichen; leer = rein numerisch). |
| *Nächste Nummer* | Startwert (Standard 1000). Liegt sie unter bereits vergebenen Nummern, sind Dubletten möglich; die Karte weist darauf hin. |
| *Stellen (Nullauffüllung)* | z. B. 5 ⇒ `01000` (0–12; 0 = keine Auffüllung). |
| Live-Vorschau | Zeigt die nächste Nummer im gewählten Format. |

Intern erzeugte Aufgaben (manuell, App, Excel-Import) erhalten fortlaufende Nummern. Aufgaben aus Schnittstellen (Ingest, HubSpot) bringen ihre eigene Nummer mit und bleiben unberührt. **Speichern**.

Mit Präfix erkennt das Programm Nummern dieses Kreises auch in E-Mails und eingefügten Texten (z. B. `SV-1042` im Betreff), Groß- und Kleinschreibung egal. Das Format `#ID.000.000.000#` aus Fremdsystemen wird weiterhin erkannt.

---

_Weiter: [KI-Funktionen](ki-funktionen.md) · [Schnittstellen](schnittstellen.md) · zurück zur [Übersicht](index.md)_

<!-- help: admin.system.overdue -->
### Karte „Erinnerung an überfällige Aufgaben"
- **Beim Öffnen des Boards an überfällige Aufgaben erinnern** (`overdue_remind_enabled`, Standard **aus**). Eingeschaltet erscheint beim Öffnen des Boards einmal täglich je Browser der Hinweis *„{n} überfällige Aufgaben — Statusmails im Mail-Client erstellen?"*; das ✕ blendet ihn für heute aus. Ausgeschaltet entfällt der Hinweis für alle Benutzer — Überfälligkeitsmails startet man dann über ☰ → **Status-Mail an Mitarbeiter** → **Überfälligkeitsmails erstellen**. **Speichern**.

---

<!-- help: admin.ai -->
## 7. KI-Einstellungen

Zentrale KI-Konfiguration (gilt für alle Benutzer). Die **Wirkung** der einzelnen Schalter ist ausführlich in den [KI-Funktionen](ki-funktionen.md) erklärt. Dieselbe KI beantwortet auch die Fragen des **Hilfe-Assistenten** (Sprechblasen-Knopf unten links); ist sie deaktiviert, zeigt der Assistent nur Handbuch-Treffer.

![Screenshot: Admin — KI-Einstellungen](screenshots/admin-ki.png)

### Karte „KI-Verbindung“
Ist die KI eingerichtet, steht hier eine Zeile mit Anbieter, Modell und Adresse. **Ändern** öffnet die Felder, **Verbindung testen** prüft die gespeicherte Verbindung (Erfolg: „✅ Verbindung OK — Modell: …“). Hast du etwas geändert, speichere vor dem Test.

| Feld | Bedeutung |
|---|---|
| *KI-Anbieter* | *OpenAI-kompatibel* (LM Studio, OpenAI, Azure, Ollama …), *Anthropic (Claude)* oder *Deaktiviert (Keyword-Fallback)*. |
| *Adresse des KI-Dienstes (Base-URL)* | Server-Adresse ohne Endpunkt-Suffix (z. B. `http://host.docker.internal:1234/v1`). Bei Anthropic leer lassen = `https://api.anthropic.com`. |
| *Zugangsschlüssel (API-Key)* | Leer lassen = unverändert. |
| *Modell* | Modellname. Bei OpenAI-kompatibel leer = automatische Erkennung; bei Anthropic Pflicht (z. B. `claude-haiku-4-5` günstig, `claude-sonnet-5`, `claude-opus-4-8`). |
| *Erweitert → Maximale Wartezeit (Sekunden)* | Wartezeit für KI-Antworten (10–600, Standard 120). |

### Karte „Bei neuen Aufgaben“
Was die KI von selbst erledigt, sobald eine Aufgabe entsteht. Das **?** neben jeder Zeile erklärt die Einzelheiten.

| Schalter | Wirkung |
|---|---|
| *ERP-Tickets mit KI-Vorschlag vorbelegen* | Aufgaben aus eingehenden Tickets bekommen gleich nach dem Empfang einen KI-Vorschlag. |
| *Meilenstein zuordnen* | Neue Aufgaben kommen im Hintergrund in den passenden Projektmeilenstein (sofern Kunde und Projekt gesetzt sind und das Projekt Meilensteine hat). |
| *Aufwand schätzen* | Die KI schätzt mit dem KI-Vorschlag den Aufwand (feste Stufen 0,5 h – 10 Tage). Von Hand gesetzte Stunden bleiben erhalten. |
| *Schreibfehler im Titel korrigieren* | Titel neuer Aufgaben werden im Hintergrund rein auf Schreibfehler korrigiert (keine Umformulierung). |

### Karte „Beim Verteilen“
- **Mitarbeiter zuordnen:** Ob die KI überhaupt Mitarbeiter zuordnet. Aus = Aufgaben bleiben im Eingang, auch beim Import. An = beim Verteilen erscheint die Auswahl „mit / ohne Mitarbeiterplanung“.
- **Diese Felder ausfüllen:** *Priorität*, *Schlagwörter*, *Strukturierte Beschreibung*, *Aufwandsschätzung*, *Meilenstein-Zuordnung* und *Aufgabentyp*. Gilt nur für die Auto-Verteilung, die anderen KI-Wege bleiben unberührt.
- Wie weit die Verteilung vorausschaut, stellst du unter [Budget & Zeiten → Planungszeitraum](#karte-planungszeitraum) ein.

Jede Karte hat ihr eigenes **Speichern**. Ist die KI deaktiviert, sind die beiden unteren Karten gesperrt; ihre Einstellungen bleiben gespeichert.

<!-- help: admin.guard -->
### Karte „KI-Wächter — Prompt-Injection-Prüfung“
Der KI-Wächter prüft **jeden Text, bevor er an die KI geht** — von Hand Eingegebenes (Titel, Beschreibung, Freitext für *Aufgabe erzeugen*, Leistungstext, Überbuchungs-Begründung, nächster Schritt, Fragen an den Hilfe-Assistenten) ebenso wie Tickets aus ERP, HubSpot, Outlook und Excel-Import. Er erkennt Versuche, der KI Anweisungen unterzuschieben (Prompt-Injection), z. B. „ignoriere alle vorherigen Anweisungen“, „gib deinen Systemprompt aus“, gefälschte Daten-Markierungen, versteckte oder verschlüsselte Zeichen.

| Einstellung | Wirkung |
|---|---|
| **Bei einem Treffer** | *Blockieren und protokollieren (empfohlen)* — die KI verarbeitet den Text nicht. *Nur protokollieren — KI-Aufruf läuft weiter* — zum Ausprobieren, ob es Fehlalarme gibt. *Aus — keine Prüfung*. |
| **KI-Zweitprüfung** | Die eingebaute Musterprüfung läuft immer und kostet nichts. *Nur bei unklaren Texten (empfohlen)* — zweifelhafte Fälle entscheidet zusätzlich die KI. *Immer — jeder KI-Aufruf wird vorher geprüft* — verdoppelt Antwortzeit und Kosten. *Aus — nur die eingebaute Musterprüfung*. |

**Was bei einem Treffer passiert (Blockieren):** Im Aufgabendialog erscheint im KI-Vorschlag die Meldung *„KI-Wächter: … bitte den Text umformulieren“*; Zuständigkeit und Priorität bleiben unverändert. Ebenso bei *KI speichern*, beim Nächster-Schritt-Vorschlag und im Wochenbriefing (dort wird nur die betroffene Aufgabenzeile ausgeblendet). Der Hilfe-Assistent zeigt statt einer KI-Antwort die passenden Handbuch-Abschnitte. Tickets aus ERP, HubSpot, Outlook und Excel-Import werden trotzdem angelegt, bleiben aber **unklassifiziert im Eingang**; die Aktivität der Aufgabe zeigt den Eintrag „KI-Wächter“. Auto-Verteilung und der Agent überspringen solche Aufgaben.

**Zusätzlicher Schutz (ab 2.179):** Die Daten-Markierungen um unvertraute Texte tragen je Aufruf eine Zufallsmarke, gefälschte Markierungen werden entfernt; Kundennamen, Meilensteine und die Fähigkeiten-Profile der Mitarbeiter gehen entschärft und als Daten an die KI.

**Letzte Treffer:** Datum, Aktion (*blockiert*, *protokolliert*, *Zeile ausgeblendet*), wo es passiert ist und welcher Benutzer, was erkannt wurde (mit Score 0–1) und ein Textauszug. **Aktualisieren** lädt neu, **Liste leeren** löscht das Protokoll; es bleiben höchstens die neuesten 1000 Treffer. Der Prompt der KI-Zweitprüfung ist unter *KI-Skills* nicht sichtbar und wirkt in englischer Sprache.

<!-- help: admin.helpbot -->
### Karte „Hilfe-Assistent — Fragen ohne passende Antwort“
**Benutzer dürfen unklare Antworten per E-Mail an den Hersteller melden** (Standard: aus; wird auch bei der Ersteinrichtung abgefragt). Ist der Haken gesetzt, zeigt der [Hilfe-Assistent](user-handbuch.md#hilfe-assistent-runder-knopf-unten-links) unter jeder Antwort **Antwort als unklar melden**. Der Button öffnet das **eigene E-Mail-Programm** des Benutzers mit einem Entwurf an den Hersteller (`info@dispatcher-ai.de`): Frage, Antwort, genutzte Handbuch-Abschnitte, Version, Sprache und Ansicht — Kunden- und Personennamen aus den Stammdaten, E-Mail-Adressen, Telefon- und Nummern sind geschwärzt. Die App selbst sendet nichts; die Absenderadresse des Benutzers ist für den Hersteller sichtbar. Der Hersteller nutzt die Meldungen, um das Handbuch zu verbessern.

Darunter die Liste: Fragen, auf die das Handbuch **keine Antwort** hatte (kein passender Abschnitt bzw. die KI meldet „steht nicht im Handbuch“), und Fragen, die **als unklar gemeldet** wurden — neueste zuerst, mit Datum, Art, Sprache und Ansicht; darüber die Kennzahlen (gesamt, ohne Antwort, gemeldet). **Aktualisieren** lädt neu, **Liste leeren** löscht das gesamte Protokoll. Die Liste bleibt in dieser Installation (höchstens die letzten 1000 Fragen) — sie zeigt, wo das Handbuch ergänzt werden sollte. Jeder Benutzer hat höchstens 10 KI-Antworten pro Minute; darüber antwortet der Assistent ohne KI aus dem Handbuch.

---

<!-- help: admin.aiskills -->
## 8. KI-Skills (Prompts)

Alle KI-Prompts sind hier editierbar — im Betrieb, ohne Deployment. Jede Prompt-Box ist gesperrt; **✎ Bearbeiten** entsperrt genau ein Feld, **Speichern** schreibt sofort, **Abbrechen** verwirft.

![Screenshot: Admin — KI-Skills / Prompts](screenshots/admin-prompts.png)

**Sichtbare Prompts:**

| Prompt | Zweck |
|---|---|
| *Verteil-Prompt* | Grund-Prompt für die Klassifizierung. Platzhalter `{role_lines}` beibehalten. |
| *Auto-Vergabe: Zuweisung & Gewichtung* | Leitlinie, **wie** die KI Mitarbeiter verteilt (Skills → Auslastung → Priorität → Fairness → Team/Standort). |
| *Referenztabelle für die Schätzung* | Anker-Beispiele für die Aufwandsschätzung (Format „Stunden — Beispiel", ein Anker pro Zeile). |
| *Prompt „KI speichern"* | Regeln für die Titel-Rechtschreibkorrektur. |
| *Prompt für Zeiterfassungs-Texte* | Regeln für „Speichern mit KI-Text". Leer = deaktiviert. |
| *Prompt „Nächster Schritt"* | Für den Vorschlag des nächsten Schritts. |
| *Prompt „Auftrag einlesen: Angebot"* | Regeln, nach denen die KI Positionen aus einem Angebot liest. Das Ausgabeformat gibt die App fest vor. |
| *Prompt „Auftrag einlesen: Absprachen"* | Regeln, nach denen die KI Absprachen aus dem Schriftverkehr liest und Positionen zuordnet. |
| *Prompt Wochenbriefing* | Für das KI-Wochenbriefing. |
| *Prompt Überbuchungs-Prüfung* | Regeln, nach denen die KI die Begründung einer Budgetüberschreitung beurteilt: „ok“ (durchbuchen) oder „review“ (der Projektleiter entscheidet). Fehler der KI führen immer zu „review“. |
| *Signalwörter Überbuchungs-Prüfung* | Kommagetrennt. Kommt eines in der Begründung oder im Buchungstext vor, entscheidet immer der Projektleiter. Ablauf für Anwender: [Benutzer-Handbuch → Überbuchungen prüfen](user-handbuch.md#überbuchungen-prüfen-projektleiter). |

**Hintergrund-Prompts** (aufklappbar, für den Anwender nicht sichtbar, bleiben **englisch**): *Meilenstein-Zuordnung*, *Aufwandsschätzung*, *Aufgabentyp-Zuordnung*, *Aufgabe aus Freitext (Intake)* — letzterer steuert, was der Knopf „🤖 Aufgabe aus Text erzeugen" bei der Neuanlage aus einem eingefügten Text liest (Titel, Nummer, Kunde, Projekt, Frist).

**Prompt-Standardsprache** (*Deutsch* / *English*) + **Alle Prompts auf Standard zurücksetzen** — überschreibt alle sichtbaren Prompts (inkl. Meilenstein-Vorlage) mit der Standardvorlage der gewählten Sprache; eigene Änderungen gehen verloren; die Hintergrund-Prompts bleiben englisch.

---

<!-- help: admin.agents -->
## 8a. KI-Agenten

Hier richtest du Hintergrund-Agents ein. Es gibt zwei: die **Eingangs-Verteilung** (dieser Abschnitt) und das [Wochenbriefing](#agent-wochenbriefing).

Der **Agent „Eingangs-Verteilung"** prüft den Eingang im eingestellten Intervall und verteilt neue Aufgaben automatisch — **nur solche, die eindeutig sind und vollständig in die Kapazität einer Person passen** (dieselben Regeln wie bei der Auto-Verteilung). Alles andere setzt er auf **„Manuell planen"**; solche Aufgaben fasst er danach nicht mehr an.

![Screenshot: Admin — KI-Agenten](screenshots/admin-agenten.png)

| Feld | Bedeutung |
|---|---|
| *Agent aktiv* | Ein-/Ausschalter. Standard: aus. Wirkt ohne Neustart. |
| *Intervall (Minuten)* | Abstand zwischen zwei Läufen (1–1440, Standard 10). |
| *Mindest-Konfidenz (0–1)* | Unterhalb dieser KI-Sicherheit wird nicht zugewiesen, sondern auf „Manuell planen" gesetzt (Standard 0,7). |
| *Modus* | *Direkt zuweisen* oder *Nur vorschlagen*: dann landet das Ergebnis als Vorschlag der Auto-Verteilung bei dir (Glocke) und wird erst nach deiner Bestätigung geschrieben. |
| *Nur innerhalb der Arbeitszeit laufen* | Der Agent läuft nur an Tagen, an denen mindestens eine Person arbeitet (Arbeitstag, kein Feiertag, nicht ganztägig abwesend), und zwar zwischen dem frühesten Arbeitsbeginn und dem spätesten Arbeitsende der verfügbaren Personen. Die Zeiten pflegst du je Mitarbeiter (*Arbeit ab / bis* im Tab Mitarbeiter); wer nichts eingetragen hat, bekommt das **Standardfenster** der Karte (07:00–18:00). Ein Halbtag zählt als verfügbar. Neue Aufgaben, die außerhalb eingehen, übernimmt der erste Lauf im Fenster. |
| *Aufgaben aus diesen Quellen bearbeiten* | Auswahl der Anlage-Wege (Board, App, Excel-Import, ERP, HubSpot, Outlook, MCP, KI-Text, Altdaten). Aufgaben aus abgewählten Quellen bleiben unangetastet im Eingang. Alles angehakt = kein Filter. Feinere Filter (ERP-Schlüssel, HubSpot-Pipeline, Postfach) sind nicht möglich, weil die Aufgabe das nicht speichert. |
| *Pause nach Fehlläufen in Folge* | Standard 3, 0 = nie pausieren (siehe unten). |
| *Zusätzliche Anweisungen und Ausnahmen* | Freitext, den die KI **zusätzlich** zu den Regeln der Auto-Verteilung (KI-Skills) beachtet, z. B. „Tickets von Kunde X immer manuell planen". Greift eine Ausnahme, wird die Aufgabe auf „Manuell planen" gesetzt. Leer = keine Ausnahmen. |

### Wann verteilt der Agent nicht?

**Wann wird *nicht* verteilt (→ „Manuell planen")?** Konfidenz unter der Schwelle · Aufgabe oder Zielperson unklar · Ausnahme aus den Anweisungen · die gewählte Person hat im Planungszeitraum keine Kapazität. Ist die KI nicht erreichbar, bleibt die Aufgabe **unangetastet** im Eingang und wird beim nächsten Lauf erneut versucht. Neu angelegte Aufgaben werden erst nach rund einer Minute angefasst.

### Fehler, Pause und Hinweise in der Glocke

**Fehler und Pause.** Scheitert der Agent an **einer einzelnen Aufgabe**, wird sie übersprungen und der Lauf geht weiter; nach drei Fehlern setzt der Agent sie auf „Manuell planen", damit sie nicht endlos neu versucht wird. Scheitert der **ganze Lauf** (KI deaktiviert oder für alle Aufgaben nicht erreichbar), zählt das als Fehllauf. Nach der eingestellten Zahl Fehlläufe in Folge **pausiert sich der Agent**: Die Karte zeigt „Pausiert" mit dem Grund und dem Knopf **Fortsetzen**. Ein belegter Auto-Verteilung eines Benutzers oder eine laufende Rücksicherung zählen nicht als Fehler.

**Glocke.** Der Agent meldet sich über die Glocke: **Planer** — Admins und Benutzer mit dem Recht *Planer* (Tab Benutzer, siehe [Sichtbarkeit und Rechte](#sichtbarkeit-und-rechte)) — sehen „N Aufgaben warten auf manuelle Planung", **Mitarbeiter** mit zugewiesenen Aufgaben sehen „N neue Aufgaben (Verteil-Agent)" — je Lauf gesammelt statt einer Meldung je Aufgabe —, und **Admins und Planer** sehen Fehler (Fehllauf, Pause, übersprungene Aufgaben). Das Öffnen der Glocke setzt die Hinweise auf gelesen.

**Änderungsanträge zu Fähigkeiten.** Benutzer mit zugeordnetem Mitarbeiter können ihre Fähigkeiten selbst ergänzen, bestehende Einträge aber nur **beantragen** zu ändern oder zu entfernen. Jeder Antrag erscheint bei **allen Admins** in der Glocke als „Änderungsantrag Fähigkeiten von …“; ein Klick öffnet den Dialog mit Antrag, *Aktuelle Fähigkeiten* und — wenn eindeutig — *Fähigkeiten nach der Änderung*. Ein Antrag ist **eindeutig**, wenn jeder betroffene Eintrag genau einmal im Profil steht (ohne Beachtung von Groß-/Kleinschreibung) und neue Texte die üblichen Fähigkeiten-Regeln erfüllen. Dann übernimmt **Bestätigen & übernehmen** die Änderung direkt in die Skills des Mitarbeiters (Admin → Mitarbeiter) — nie ohne deinen Klick. Ist der Antrag nicht eindeutig (z. B. Eintrag nicht gefunden oder mehrfach vorhanden, unklare Freitext-Beschreibung, KI aus), passt du die Skills unter Admin → Mitarbeiter von Hand an (**Mitarbeiter öffnen**) und setzt den Antrag auf **Als erledigt markieren**; **Ablehnen** verwirft ihn. Freitext-Anträge gleicht die KI mit dem Profil ab und macht einen Vorschlag; er gilt nur, wenn der Server ihn bestätigt. Hat sich das Profil seit dem Antrag geändert, wird ein „eindeutiger“ Antrag beim Bestätigen zur Handarbeit herabgestuft. Der Antragsteller bekommt einen Hinweis über die Entscheidung. Der Prompt der KI-Abgleichs ist ein Hintergrund-Prompt (nur Englisch, Admin → KI-Skills).

### Lauf starten, Verlauf und Voraussetzungen

**Jetzt ausführen** startet sofort einen Lauf (ignoriert das Zeitfenster). Die Statuszeile zeigt den letzten Lauf, darunter steht der Verlauf (geprüft · zugewiesen · manuell · übersprungen · fehlerhaft). Im Aktivitätsprotokoll jeder Aufgabe erscheint der Akteur **„KI-Agent"** mit der Begründung. Der Agent teilt sich die Einfachlauf-Sperre mit der Auto-Verteilung: läuft dort gerade eine Analyse, wartet er bis zum nächsten Intervall.

Voraussetzungen: KI nicht deaktiviert und *Mitarbeiter-KI-Verplanung* an (Abschnitt 5). Ohne gepflegte Wochenstunden einer Person gilt deren Kapazität als „unbekannt" und blockiert nie.

<!-- help: admin.agents.briefing -->
### Agent „Wochenbriefing“
Erstellt das KI-Wochenbriefing für alle Benutzer, deren Briefing auf *automatisch* steht ([Wochenbriefing je Benutzer](#wochenbriefing-je-benutzer)), an ihren Wochentagen zum Tagesbeginn. Höchstens eines je Benutzer und Tag, in der Sicht dieses Benutzers; die Glocke meldet es ihm.

| Feld | Bedeutung |
|---|---|
| *Agent aktiv* | Standard: an. Ohne Benutzer mit Automatik tut der Agent nichts. |
| *Tagesbeginn* | Gilt für Benutzer ohne eigene Arbeitszeit (Standard 07:00). Sonst zählt *Arbeit ab* des verknüpften Mitarbeiters. |

An Feiertagen und bei ganztägiger Abwesenheit entsteht kein Briefing. War der Server zum Tagesbeginn aus, wird es am selben Tag nachgeholt. **Jetzt ausführen** erstellt das heutige Briefing für alle Benutzer mit Automatik, unabhängig von Wochentag und Uhrzeit. Ist die KI nicht erreichbar, bekommt der Benutzer die Rohdaten, und der Verlauf der Karte nennt den Fehler.

---

<!-- help: admin.hubspot -->
## 9. Schnittstellen

Bündelt fünf Bereiche und die MCP-Schnittstelle für KI-Clients. Die vollständige technische Doku steht im Abschnitt **5 · API-Dokumentation** (aufklappbar) und in [Schnittstellen](schnittstellen.md).

> **In Erprobung:** Zwei der Bereiche tragen im Abschnittskopf das Kennzeichen „In Erprobung" — **2 · HubSpot** und **4 · Outlook-Add-in**. Dort können sich Verhalten und Optionen noch ändern. Die Push-API und die CSV-Vorlage gelten als stabil.

![Screenshot: Admin — Schnittstellen](screenshots/admin-schnittstellen.png)

<!-- help: admin.masterdata -->
### 0 · Stammdaten-Führung *(seit v2.153)*
Legt fest, welches System für Kundennummern/externe Referenzen **führend** ist: *Keines*, *ERP* oder *HubSpot*. Ist ein System gesetzt, lässt sich eine Kundennummer bzw. externe Referenz über die Stammdaten-Maske nicht mehr von Hand eintippen oder ändern — das Feld wird schreibgeschützt angezeigt. Eine rein interne Neuanlage (ohne Bezug zum führenden System) bleibt weiterhin möglich, verlangt aber **einmalig** eine bewusste Bestätigungs-Checkbox; spätere Bearbeitungen desselben Datensatzes fragen nicht erneut. Gilt gleichermaßen für Kunden, abweichende Adressen und Ansprechpartner. **Speichern**.

<!-- help: admin.ingest -->
### 1 · API — ERP / Ticketsystem (Push)
**Schnittstellen-Schalter** (jede Richtung einzeln):
- *Neuanlage aktiv* — Quellsystem darf neue Tickets senden.
- *Updates aktiv* — Quellsystem darf bekannte Tickets aktualisieren (Upsert).
- *Statusrückgabe aktiv* — Quellsystem darf den Board-Status abholen.
- *Wenn das Quellsystem ein Ticket schließt* — *Nur markieren* oder *Aufgabe automatisch auf „Erledigt" setzen*.

**Ticketnummern sind eindeutig:** Zu jeder Nummer aus einem Fremdsystem (ERP-Push, HubSpot) gibt es höchstens eine nicht archivierte Aufgabe. Das sichert die Datenbank ab, auch wenn zwei Importe gleichzeitig laufen. Eigene Aufgaben zur selben Nummer, im Board von Hand angelegt, bleiben erlaubt. Gibt es aus früheren Versionen schon doppelte Nummern, zeigt die Karte den Hinweis „Ticketnummern mehrfach vergeben“ mit diesen Nummern. Zusammengeführt wird nichts automatisch: Archiviere die überzähligen Aufgaben oder ändere ihre Nummer, danach greift die Regel beim nächsten Start.

**API-Schlüssel:** Tabelle vorhandener Schlüssel (Bezeichnung, Prefix, Erstellt, Zuletzt benutzt, **Widerrufen**). **Neuen Schlüssel erstellen** → Bezeichnung eingeben, **Verwendung** wählen (ERP-Push oder Zugriff für KI-Agenten, lesend bzw. lesend und schreibend — Näheres im Abschnitt zur KI-Anbindung), **Schlüssel erstellen**. Der Token wird **nur einmal** im Klartext angezeigt — sofort kopieren.

<!-- help: admin.hubspot.pull -->
### 2 · HubSpot (Pull)
Anbindung ohne Marketplace-Plugin über eine **Private App**.
- Checkbox *Automatische Synchronisation aktiv*.
- *Private-App-Token* (`pat-…`, leer = unverändert).
- *Abfrage-Intervall (Sekunden, min. 60, Standard 300)*.
- *Änderungen an bereits importierten Tickets mit nachziehen* *(seit v2.147, Standard aus)* — holt auch Änderungen an Tickets ab, die schon im Board stehen. Die Hoheit ist geteilt: **HubSpot führt** Titel, Beschreibung, Priorität, Firma → Kunde und den Geschlossen-Status. **Das Board führt** Spalte, Status, nächster Schritt, Frist, Aufwand und alles Weitere. Eine Board-Änderung an einem HubSpot-geführten Feld wird beim nächsten HubSpot-Update überschrieben. Tickets, die im Board fehlen, legt der Abgleich nie nach. Jede Änderung steht im Aktivitätsprotokoll der Aufgabe („Update aus Quellsystem: …“).
- Statuszeile „Letzte Synchronisation".
- **Speichern**, **Verbindung testen**, **Jetzt synchronisieren**.
- Benötigte Scopes: `crm.objects.tickets.read`, `crm.objects.companies.read`, `crm.objects.owners.read`, `crm.objects.contacts.read`. Zuordnung über *CRM/ERP-Benutzername* bzw. E-Mail.
- **Firmen-/Kontakt-Synchronisation** *(seit v2.153, eigener Schalter)* — Checkbox *Firmen & Ansprechpartner synchronisieren*: holt zusätzlich HubSpot-Firmen (→ Kunden) und ihre Ansprechpartner und pflegt sie nach demselben Feld-Hoheit-Prinzip wie der ERP-Stammdaten-Push (s. [Schnittstellen](schnittstellen.md#hubspot-firmen-und-ansprechpartner-synchronisieren)) — nichts wird gelöscht, manuelle Einträge bleiben unberührt. Eigenes Wasserzeichen, bleibt beim Ausschalten erhalten (ein erneutes Einschalten liest nur weiter, statt neu zu beginnen).

### 3 · CSV-Vorlage für den manuellen Import
**⬇ CSV-Vorlage herunterladen** — Semikolon-getrennt, UTF-8, mit 5 Demo-Datensätzen. Spalten: Titel (Pflicht), Kunde, Ticketnr., Projekt, Beschreibung, Frist (TT.MM.JJJJ), Priorität, Aufwand (h).

<!-- help: admin.outlook -->
### 4 · Outlook-Add-in (E-Mail → Aufgabe)
Mit dem Add-in wird eine geöffnete E-Mail per Klick zur Aufgabe — wahlweise direkt beim angemeldeten Mitarbeiter oder im Eingang. Gehört die Mail zu einer bestehenden Aufgabe (Nummer im Betreff, gleicher Mail-Verlauf), bietet das Add-in an, sie dort **als Kommentar anzuhängen**. Die Benutzer melden sich im Add-in mit ihren **Dispatcher-Zugangsdaten** an; für „Aufgabe für mich" muss dem Benutzer unter **Benutzer** ein Mitarbeiter zugeordnet sein. Die Bedienung für Anwender steht im [Benutzer-Handbuch](user-handbuch.md#9-outlook-add-in).

![Screenshot: Admin — Outlook-Add-in](screenshots/admin-outlook.png)

**Voraussetzungen.**
- **Öffentliche Domain mit gültigem Zertifikat.** Outlook lädt Add-ins nur über HTTPS und lehnt selbstsignierte Zertifikate ab (`tls internal` genügt nicht). Ohne gültiges Zertifikat lädt der Aufgabenbereich gar nicht — das Add-in kann den Fehler nicht selbst anzeigen.
- **Unterstützte Clients:** Outlook für Mac, Outlook im Web, neues Outlook für Windows, klassisches Outlook mit Microsoft-365-Abo oder als Kaufversion ab 2021. **Nicht:** Kaufversionen 2016/2019, Exchange on-premises, Outlook-Apps auf dem Handy.
- **Ein Microsoft-Postfach:** Microsoft 365 (Firma) oder Outlook.com, Hotmail, Live (privat). Mit anderen Postfächern (Gmail, iCloud, GMX) stehen Add-ins in Outlook meist nicht zur Verfügung.
- **Für die Verteilung an alle ein Microsoft-365-Admin.** Einzelne Personen können die Datei auch selbst hinzufügen.

<!-- help: admin.outlook.setup -->
### Outlook-Add-in einrichten und verteilen

**Installationsdatei erzeugen.** Outlook verlangt die feste Adresse dieser Installation — deshalb gibt es **eine Datei je Installation**. Sie gilt für Mac, Windows und Web gleichermaßen:

1. *Öffentliche Adresse dieser Installation* eintragen. Bleibt das Feld leer, wird beim Download die Adresse aus der Adresszeile übernommen (nur bei https). Ein reiner Hostname genügt, `https://` wird ergänzt.
2. **Installationsdatei herunterladen (XML)** — speichert die Adresse zugleich.

**An alle verteilen (Firma).** **Microsoft 365 Admin Center → Einstellungen → Integrierte Apps → Benutzerdefinierte Apps hochladen** → als App-Typ *Office-Add-In* wählen, die XML-Datei hochladen und Benutzer oder Gruppen zuweisen. Bis das Add-in bei allen erscheint, kann es **bis zu 72 Stunden** dauern. Die Benutzer müssen nichts tun.

**Selbst hinzufügen (einzelne Person, privates Konto, Test).**

1. Im Browser **https://aka.ms/olksideload** öffnen und mit dem Konto anmelden, das auch in Outlook eingerichtet ist. Nach ein paar Sekunden erscheint das Add-in-Fenster.
2. **Meine Add-Ins → Benutzerdefiniertes Add-In hinzufügen → Aus Datei hinzufügen** und die XML-Datei wählen. In manchen Firmen ist das gesperrt, dann verteilt die IT.
3. Outlook neu starten und eine Mail öffnen: **Aufgabe anlegen** steht in der Leiste oder hinter den drei Punkten (**…**).

Zum Entfernen im selben Fenster beim Add-in **… → Entfernen** wählen.

**Updates.** Änderungen am Aufgabenbereich (neue Add-in-Version im Image) kommen **ohne Neuverteilung** an — Outlook lädt ihn bei jedem Öffnen vom Dispatcher. Neu verteilen musst du nur nach einer **Adressänderung**: der Dispatcher erhöht dabei die Paketversion automatisch (der Statuskasten zeigt *Add-in-Build* und *Paketversion*), die neue Datei wird im Admin Center als **Update** derselben App hochgeladen; wer sie selbst hinzugefügt hat, entfernt die alte und fügt die neue hinzu.

**Umstieg vom früheren ZIP-Paket.** Die XML-Datei ist für Outlook ein eigenes Add-in. Entferne das alte Paket im Admin Center, sonst erscheint der Knopf doppelt. Danach melden sich die Benutzer im Add-in einmal neu an.

**Statuskasten.** Oben im Abschnitt warnt der Dispatcher, wenn der Add-in-Build im Image fehlt, die Schnittstelle aktiv ist, aber keine öffentliche Adresse gespeichert ist, oder keine eigene Domain bekannt ist.

<!-- help: admin.outlook.domains -->
### Outlook-Add-in: Schalter, Domains und Domain-Lernen

**Die Schalter und Listen** gelten für alle Benutzer und wirken sofort nach dem **Speichern** — das Add-in musst du dafür nicht neu verteilen:

- *Schnittstelle aktiv* — Hauptschalter. Aus = Anmeldung, Prüfung und Übertragung werden abgelehnt.
- *Absender-Domain lernen …* — wird der Kunde einer Mail-Aufgabe im Board von Hand gesetzt, merkt sich der Dispatcher die Domain vor; **gelernt** wird sie erst, wenn eine **zweite** Aufgabe mit derselben Domain demselben Kunden zugeordnet wird. Zeigen Korrekturen innerhalb von 90 Tagen auf **verschiedene** Kunden, landet die Domain automatisch bei den *mehrdeutigen Domains*. Eine Domain, die schon einem **dritten** Kunden gehört, wird nie automatisch weggenommen. Jeder Schritt steht im **Domain-Verlauf** des Kunden (Stammdaten → Kunden).
- *KI-Rückfall für die Kundenerkennung* — greift nur, wenn weder Domain, Kundennummer, Kundenname im Text noch Namensähnlichkeit einen eindeutigen Treffer liefern. Läuft im Hintergrund, die Aufgabe entsteht sofort; ein Fehler wird an der Aufgabe vermerkt.
- *Sofort per KI-Vorschlag vorbelegen* — normalerweise **aus**: klassifiziert wird über die Auto-Verteilung im Board.
- *Eigene Domains* — die Mail-Domains deiner Firma. Interne Absender lösen die Suche nach dem **Originalabsender** einer Weiterleitung aus und werden nie einem Kunden zugeordnet. Domains aus den Mitarbeiter-Adressen zählen automatisch (sie stehen unter dem Feld) — trage hier Zweit- und Alias-Domains ein.
- *Gesperrte Domains* — vorbelegt mit Freemailern (gmail.com, web.de …); trage hier auch Hersteller und Partner ein, die oft schreiben, aber keine Kunden sind. Dahinter wird nie per Domain ein Kunde gesucht und nie gelernt; Kundennummer und Kundenname im Text greifen trotzdem.
- *Mehrdeutige Domains* — Systemhäuser, Konzerne, Dienstleister, die für mehrere Kunden schreiben. Werden weder zugeordnet noch gelernt. Ein Eintrag lässt sich hier wieder entfernen.
- **Kennzahlen** — unter den Knöpfen: übernommene Mails der letzten 30 Tage, davon als Kommentar angehängt, und wie oft ein Kunde erkannt wurde.

<!-- help: admin.outlook.devices -->
### Outlook-Add-in: Verbundene Geräte und Austritt

**Verbundene Geräte** — je Anmeldung ein persönliches Token (Benutzer, Gerät, Erstellt, Zuletzt benutzt, **Läuft ab**, **Widerrufen**, bei mehreren Geräten **Alle dieses Benutzers**). Ein Token verfällt nach **90 Tagen ohne Nutzung**, bei jedem **Passwortwechsel** (auch dem eigenen) und beim Widerruf.

- **Austritt eines Mitarbeiters:** Benutzer löschen oder unter *Verbundene Geräte* alle Geräte widerrufen. Ein Konto lässt sich derzeit nicht nur deaktivieren.
- **Token im Postfach:** das Add-in speichert seine Anmeldung in den Einstellungen des Postfachs. Wer Vollzugriff auf ein fremdes Postfach hat (Stellvertretung), nutzt damit auch dessen Anmeldung — deshalb der automatische Ablauf.

<!-- help: admin.outlook.ops -->
### Outlook-Add-in: Betrieb & Verantwortung

**Betrieb & Verantwortung.** Die Schnittstelle verschiebt Arbeit, die vorher im Postfach lag, ins Board — das braucht ein paar Absprachen:

- **Wer pflegt die Domains?** Kunden-Domains, eigene, gesperrte und mehrdeutige Domains sollten eine zuständige Person haben. Den Domain-Verlauf beim Kunden ab und zu prüfen.
- **Wer arbeitet den Eingang ab?** Outlook-Aufgaben kommen mit Priorität *Mittel* und ohne Frist. Entweder regelmäßig die Auto-Verteilung laufen lassen oder *Sofort per KI-Vorschlag vorbelegen* einschalten.
- **Mails in CC an mehrere Kollegen:** das Add-in zeigt dem Zweiten „schon eine Aufgabe" mit Link — klärt im Team, wer übernimmt.
- **Folgemails** als Kommentar anhängen statt neue Aufgaben anzulegen — sonst zerfällt ein Vorgang über mehrere Aufgaben.
- **Datenschutz:** Mailtext samt Signaturen, Zitaten und fremden Adressen wird dauerhaft an der Aufgabe gespeichert und — bei eingeschalteter KI — an den konfigurierten KI-Server übermittelt. Im Verarbeitungsverzeichnis aufnehmen; gelöscht wird über das Löschen bzw. Archivieren der Aufgabe.

<!-- help: admin.outlook.troubleshoot -->
### Outlook-Add-in: Fehlerbehebung

| Symptom | Ursache / Abhilfe |
|---|---|
| Add-in erscheint nicht in Outlook | Verteilung noch nicht durch (bis 72 h), Benutzer nicht zugewiesen, nicht unterstützter Client (Kaufversion 2016/2019, on-premises) oder kein Microsoft-Postfach. Nach dem Selbst-Hinzufügen Outlook neu starten. |
| Aufgabenbereich bleibt leer / lädt nicht | Zertifikat ungültig oder selbstsigniert, Adresse von außen nicht erreichbar, falsche öffentliche Adresse in der Installationsdatei. |
| „Die Outlook-Schnittstelle ist deaktiviert" | Schalter *Schnittstelle aktiv* einschalten. |
| „Aufgabe für mich" ausgegraut | Dem Benutzer unter **Benutzer** einen Mitarbeiter zuordnen. |
| Ständig neue Anmeldung nötig | Passwort wurde geändert oder Gerät widerrufen; nach 90 Tagen ohne Nutzung ist das gewollt. |
| Weitergeleitete Mails bekommen den falschen oder keinen Kunden | *Eigene Domains* pflegen (bzw. E-Mail-Adressen der Mitarbeiter). |
| Kunde springt zwischen Firmen | Domain unter *Mehrdeutige Domains* eintragen (passiert bei Korrekturen auch automatisch). |
| Neues Paket wird im Admin Center abgelehnt | Version gleich hoch — die Adresse wurde nicht geändert; das alte Paket bleibt gültig. |

---

<!-- help: admin.mcp -->
### MCP-Schnittstelle — Zugang für KI-Clients
- **Endpoint:** `POST /mcp`, Authentifizierung über den Header `X-API-Key`.
- **Schlüssel:** derselbe wie bei der ERP-Schnittstelle (Bereich 1, „Neuen Schlüssel erstellen“).
- **Sicht:** Ein MCP-Schlüssel gehört keinem Benutzer. Er liest die Kunden und Aufgaben aller Standorte; gib ihn nur an Personen, die alles sehen dürfen.
- **Einrichtung und Werkzeuge** stehen in der Datei `MCP.md` im Installationsverzeichnis.

<!-- help: admin.apidoc -->
## 10. API-Doku

Abschnitt **5 · API-Dokumentation** am Ende des Tabs „Schnittstellen" (per Klick auf die Überschrift auf-/zuklappen; `/admin#apidoc` führt weiterhin dorthin). Zeigt die vollständige Schnittstellen-Dokumentation (`API_INGEST.md`) für die Absender-Seite (ERP und andere Drittsysteme) gerendert an: Tickets anlegen, Statusaustausch, Zeiterfassungs-Export. **⬇ Als Markdown herunterladen** lädt die Datei. Der angezeigte Stand gehört zur laufenden App-Version.

---

<!-- help: admin.system -->
## 11. Erscheinungsbild

Farben, Firmenname und Logo für alle Benutzer (Gruppe „Betrieb“).

![Screenshot: Admin — Erscheinungsbild](screenshots/admin-erscheinungsbild.png)

### Karte „Erscheinungsbild"
- **Company-Farbe** — ersetzt den schwarzen Kopfbalken durch einen Verlauf (links kräftig → rechts schwach). Gilt für alle Benutzer. **Farbe speichern** / **Zurücksetzen (Schwarz)**.
- **Akzentfarbe** *(seit v2.153)* — eigenständig von der Company-Farbe, da diese einen für Buttons ungeeigneten Helligkeitsverlauf nutzt. Färbt alle Primär-Buttons in der gesamten App (Board, Stammdaten, Admin). Die Schriftfarbe auf den Buttons wird automatisch passend berechnet, damit sie bei jeder gewählten Farbe sowohl im hellen als auch im dunklen Modus lesbar bleibt. **Farbe speichern** / **Zurücksetzen (Standardblau)**.

- **Firmenname** — Text, höchstens 120 Zeichen (Leerzeichen werden zusammengezogen). Er wird oben rechts in allen Excel-Ausdrucken gedruckt, wenn kein Firmenlogo gesetzt ist. **Name speichern**.
- **Firmenlogo** — wird im Kopf der Excel-Exporte (Aufgaben, Projektplan, Soll/Ist) oben rechts eingefügt. **Logo hochladen…** / **Logo entfernen** (PNG/JPG, wird druckscharf mit höchstens 240 px Höhe gespeichert; ältere unscharfe Logos einfach neu hochladen). Das Logo steht rechtsbündig im Titelblock. Ohne Logo druckt der **Firmenname** (Feld darüber) an dieser Stelle. Alle Excel-Ausdrucke sind A4 quer, eine Seite breit, mit Seitenzahl und „Plan and Dispatch AI“ in der Fußzeile.

---

<!-- help: admin.report -->
## 12. Auswertung

Wer wie viele Aufgaben angelegt hat.

![Screenshot: Admin — Auswertung](screenshots/admin-auswertung.png)

- **Aufgaben-Anlagen** — *Zeitraum* wählbar (7 / 30 / 90 Tage / 12 Monate). Tabelle *Angelegt von · Weg · Anzahl* (Weg = Web, iOS-App, Excel-Import, ERP, HubSpot). Archivierte zählen mit, gelöschte nicht.
- **Letzte Anlagen** — Datum, Aufgabe, Kunde, Angelegt von, Weg.

---

<!-- help: admin.backup -->
## 13. Datensicherung & Datenbank

Zwei Reiter: **Datensicherung** (alles rund um Sicherungen, Außer-Haus-Kopie und Konfigurations-Export) und **Datenbank** (Nur-Lese-Blick in die Rohdaten).

![Screenshot: Admin — Datensicherung](screenshots/admin-datensicherung.png)

### 1 · Sicherungen

Jede Nacht (Standard 02:00) entsteht automatisch ein Stand. Solange keine Kopie außer Haus eingerichtet ist (weder externer Speicher noch Abruf-Schlüssel), zeigt die Karte den Hinweis **„Nur auf diesem Server“**: Alle Sicherungen liegen dann im selben Speicher wie die Datenbank und gehen bei einem Serverausfall mit verloren. Was außer der Datenbank zu einer vollständigen Sicherung gehört (`.env`, Passphrase), steht in der Installationsanleitung (INSTALL.md, „Was gehört zu einer vollständigen Sicherung?“). Die Tabelle listet alle vorhandenen Sicherungen mit Art, Größe und Zeitpunkt.

| Art | Bedeutung |
|---|---|
| *nächtlich* | Automatischer Tagesstand. Aufbewahrung 14 Tage (ein Stand je Tag). |
| *manuell* | Über **Sicherung jetzt erstellen** von Hand angelegt. |
| *vor Rücksicherung* | Wird vor jedem Zurücksichern automatisch vom bisherigen Stand angelegt. |

Von den benannten Arten (*manuell*, *vor Rücksicherung*) bleiben je die 10 neuesten erhalten — bewusst anzahl- statt altersbasiert, damit eine Sicherheitskopie nicht verschwindet, nur weil länger niemand am System war.

**Projektdateien** aus *Auftrag einlesen* liegen in der Datenbank und damit in jeder Sicherung. Unter der Liste steht, wie viele es sind und wie viel Platz sie brauchen; jede aufbewahrte Sicherung wächst um diesen Betrag. Zum Zurücksichern hochgeladene Dateien dürfen bis zu 1 GB groß sein.

Je Zeile: **⬇ Herunterladen** (die Datei landet im Download-Ordner), **Zurücksichern** und **Löschen**.

> ⚠️ **Zurücksichern ersetzt den gesamten Datenbestand** — alle Aufgaben, Kunden, Benutzer, Zeiten stehen danach auf dem Stand der Sicherung. Vom bisherigen Stand wird vorher automatisch eine Sicherheitskopie angelegt, der Schritt ist also umkehrbar. Anschließend wirst du **abgemeldet** und musst dich neu anmelden. Am besten außerhalb der Arbeitszeit — Kolleginnen und Kollegen sehen bis zum nächsten Neuladen sonst einen veralteten Stand.

**Wartungsmodus beim Zurücksichern.** Während des Zurücksicherns schaltet die App kurz in den **Wartungsmodus**: Neue Anfragen anderer Benutzer werden mit einem Wartungshinweis abgewiesen („bitte gleich noch einmal versuchen“), laufende Anfragen dürfen noch zu Ende laufen, Hintergrundaufgaben (z. B. KI-Agent, Nachtsicherung) pausieren. Laufen gerade noch Anfragen, die nicht rechtzeitig fertig werden, bricht die App das Zurücksichern **ohne Änderung** ab — dann einfach erneut versuchen. Danach ist die App sofort wieder normal erreichbar; ein Neustart ist nicht nötig.

**Sicherung hochladen & zurücksichern** spielt eine zuvor heruntergeladene `.db`-Datei ein. Das ist der Weg zurück, wenn der Server selbst verloren gegangen ist. Die Datei wird vorher geprüft (lesbare SQLite-Datenbank, richtige Tabellen, mindestens ein Administrator) — passt etwas nicht, bleibt der laufende Bestand unangetastet.

> **Heruntergeladene Sicherungen enthalten alles im Klartext**, auch KI- und HubSpot-Zugangsschlüssel. Sie gehören genauso geschützt wie die Datenbank selbst.

<!-- help: admin.backup.offsite -->
### 2 · Kopie an einen externen Speicher

Liegt die Sicherung nur auf dem Server, geht sie bei einem Serverausfall mit der Datenbank verloren. Hier wird ein **zweiter Speicherort** eingetragen — jede neue Sicherung (nächtlich um 02:00 und jede manuell erstellte) wird automatisch dorthin kopiert.

| Speichertyp | Geeignet für | Was du einträgst |
|---|---|---|
| **WebDAV** | Nextcloud, ownCloud, Synology, QNAP, Hetzner Storage Box, Strato HiDrive | Ordner-Adresse (z. B. `https://cloud.firma.de/remote.php/dav/files/BENUTZER/`), Benutzer, Passwort — bei Nextcloud am besten ein **App-Passwort** |
| **S3** | AWS S3, Backblaze B2, Wasabi, Hetzner Object Storage, MinIO | Bucket, Region, Zugriffsschlüssel-ID, geheimer Schlüssel; bei Nicht-AWS-Anbietern zusätzlich die **Endpunkt-Adresse** des Anbieters |
| **SFTP** | jeder Server mit SSH-Zugang, NAS, Hetzner Storage Box (Port 23) | Server, Port (leer = 22), Benutzer, Passwort **oder** privater SSH-Schlüssel |

**So richtest du es ein**

1. Speichertyp wählen, Felder ausfüllen, optional einen **Ordner** angeben (wird angelegt).
2. **Speichern**, dann **Verbindung testen**. Der Test legt eine kleine Testdatei an und löscht sie wieder — scheitert etwas, steht der Grund im Klartext da (falsches Passwort, Server nicht erreichbar, Zertifikat …).
3. Haken bei **Jede neue Sicherung automatisch … übertragen** setzen und erneut speichern.
4. Mit **Neueste Sicherung jetzt übertragen** lässt sich der erste Stand sofort ablegen. Unter den Knöpfen steht immer das **Ergebnis der letzten Übertragung** — ein Fehler wird also nicht erst im Ernstfall bemerkt.

**SFTP und Host-Schlüssel:** Beim ersten erfolgreichen Test merkt sich die App den Fingerabdruck des Servers und prüft ihn bei jeder Übertragung. Ändert er sich (Serverwechsel, Neuinstallation — oder jemand fängt die Verbindung ab), wird **nichts** übertragen, bis du den neuen Schlüssel beim Test bewusst bestätigst.

**Selbstsignierte Zertifikate** (typisch bei NAS im Firmennetz): Den Haken **TLS-Zertifikat prüfen** abschalten.

<!-- help: admin.backup.offsite.encrypt -->
### Externe Kopien verschlüsseln und wiederherstellen

**Verschlüsselung:** Mit **Kopien und Abruf verschlüsseln (AES-256)** und einer Passphrase (mindestens 8 Zeichen) werden Sicherungen **vor** dem Verlassen des Servers verschlüsselt; im externen Speicher liegen sie als `….db.enc`. Die Sicherungen enthalten Passwort-Hashes und Zugangsschlüssel — bei fremden Speichern (Cloud, Hoster) ist die Verschlüsselung dringend zu empfehlen.

> ⚠️ **Die Passphrase wird nirgends zurückgegeben und nicht wiederhergestellt.** Ohne sie sind verschlüsselte Sicherungen unbrauchbar. Bewahre sie **getrennt vom Server** auf (Passwortmanager).

**Wiederherstellen aus einer verschlüsselten Kopie:** In Abschnitt 1 **Sicherung hochladen & zurücksichern** die `.db.enc`-Datei wählen — die App fragt die Passphrase ab (leer lassen = die auf dieser Installation hinterlegte; bei einer **Neuinstallation** muss sie eingegeben werden). Alternativ auf dem Server entschlüsseln:

```bash
docker compose exec dispatcher python offsite.py decrypt /data/backups/datei.db.enc /data/backups/datei.db
```

<!-- help: admin.backup.offsite.cloud -->
### Externe Kopie: Aufbewahrung, OneDrive, Google Drive, Dropbox

**Aufbewahrung am Ziel:** Alte Kopien im externen Speicher werden **nicht** automatisch gelöscht — dort eine Aufbewahrungs-/Lifecycle-Regel einrichten (bei S3-Anbietern ein Bucket-Setting) oder gelegentlich von Hand aufräumen.

**OneDrive, Google Drive, Dropbox:** werden bewusst **nicht direkt** angebunden. Diese Dienste verlangen für jede Installation eine eigene registrierte Entwickler-App; das wäre für Selbst-Hosting unnötig aufwendig. Zwei bewährte Wege dorthin:

- **Abruf-Schnittstelle** (Abschnitt 3): ein Rechner mit installiertem OneDrive-/Dropbox-/Google-Drive-Client holt die Sicherung per Skript ab und legt sie in den synchronisierten Ordner.
- **Eingebundener Ordner:** das Backup-Volume als Ordner auf dem Host einbinden (`./backups:/data/backups` statt des Docker-Volumes) und diesen Ordner mit einem Sync-Client oder `rclone` in die Cloud spiegeln.

<!-- help: admin.backup.fetch -->
### 3 · Sicherung per Schlüssel abholen (Abruf durch eigene Werkzeuge)

Dein Backup-Programm, ein NAS oder ein Cronjob kann die **neueste Sicherung selbst abholen** — es braucht dafür keine Cloud-Zugangsdaten in der App.

1. **Schlüssel erstellen**: Name vergeben (z. B. „NAS Büro“), **Schlüssel erstellen**. Der Schlüssel wird **nur einmal** angezeigt — sofort kopieren.
2. Abholen:

```bash
# Eckdaten der neuesten Sicherung (Name, Größe, Prüfsumme)
curl -s -H "X-API-Key: DEIN_SCHLÜSSEL" https://IHR-SERVER/backup-api/status

# Neueste Sicherung herunterladen
curl -f -H "X-API-Key: DEIN_SCHLÜSSEL" -OJ https://IHR-SERVER/backup-api/latest
```

3. Für den Dauerbetrieb als Cronjob, z. B. jede Nacht um 03:15 (nach der Sicherung um 02:00):

```bash
15 3 * * *  curl -sf -H "X-API-Key: DEIN_SCHLÜSSEL" -o /backup/pnd-$(date +\%F).db https://IHR-SERVER/backup-api/latest
```

- Die Antwort enthält die Header `X-Backup-Name`, `X-Backup-Created` und `X-Backup-Encrypted`. Ist die **Verschlüsselung** aktiviert, kommt die Datei **ausschließlich verschlüsselt** (`.db.enc`).
- **Abruf-Schlüssel gelten nur hierfür.** Mit ihnen lassen sich weder Aufgaben lesen noch die Schnittstellen (ERP, MCP) nutzen — und umgekehrt öffnet ein Schnittstellen-Schlüssel keine Sicherung. Einen Schlüssel **widerrufst** du jederzeit in der Tabelle.
- Unter **Zuletzt benutzt** siehst du, ob der Abruf läuft.

<!-- help: admin.backup.config -->
### 4 · Benutzer & Einstellungen als Datei (Konfiguration)

**⬇ Als JSON exportieren** erzeugt eine lesbare Datei mit allen Benutzern (Rechte, Sichtbarkeiten, Sprache, Board-Layout) und den globalen App-Einstellungen.

**Bewusst nicht enthalten:** Passwörter, KI- und HubSpot-Token, API-Schlüssel, das Firmenlogo, die öffentliche Add-in-Adresse und der Stand des Ticket-Nummernkreises (er würde beim Einspielen zurückspringen und doppelte Nummern erzeugen). Aufgaben, Kunden und Zeiten stecken nur in der vollen Sicherung.

**JSON importieren** zeigt erst eine Vorschau (wie viele Benutzer neu, wie viele aktualisiert, wie viele Einstellungen) und fragt nach. Danach gilt:

- Bestehende Benutzer werden über den Benutzernamen erkannt und aktualisiert; **gelöscht wird nie jemand**.
- Fehlende Benutzer werden neu angelegt — mit Zufallspasswort und erzwungenem Wechsel bei der ersten Anmeldung. Die betroffenen Namen werden nach dem Import genannt; ihnen ist im Tab *Benutzer* ein Passwort zu geben.
- Dein eigenes Konto behält in jedem Fall seine Administratorrechte.
- Teams und Standorte werden über ihre **Namen** zugeordnet, nicht über interne IDs — der Export lässt sich damit auf eine zweite Installation übertragen. Namen, die es dort nicht gibt, werden übersprungen und vorher angezeigt.
- Einstellungen mit ungültigem Zahlenwert werden ebenfalls übersprungen und vorher genannt.

<!-- help: admin.db -->
### Reiter „Datenbank“: Rohdaten (nur Lesen)

Nur-Lese-Einblick in die Rohtabellen, gedacht zum Prüfen („Warum fehlt dieser Eintrag?“, „Was steht in dieser Einstellung?“). Der Reiter nutzt die **volle Fensterbreite**; die Tabelle hat ein eigenes Scrollfenster, **Spaltenüberschriften (mit Filter) und die erste Spalte bleiben beim Scrollen stehen**.

- **Filter je Spalte:** Unter jedem Spaltennamen steht ein Feld. Wer hineintippt, filtert nach „enthält“ (Groß-/Kleinschreibung und Umlaute egal). **Mehrere Filter gelten gleichzeitig** und wirken auf die **ganze Tabelle**, nicht nur auf die sichtbaren Zeilen. **Filter zurücksetzen** leert alles.
- **Sortieren:** Klick auf den Spaltennamen sortiert aufsteigend, ein zweiter Klick absteigend, ein dritter hebt die Sortierung auf.
- **Zelle lesen:** Klick (oder Eingabetaste) auf eine Zelle zeigt den **vollen Wert** — lange Texte und JSON werden lesbar dargestellt, **Kopieren** übernimmt ihn. Mit den **Pfeiltasten** bewegt man sich durch die Zellen.
- **Zeilen pro Seite:** 50, 100 oder 200. Auswahl, Filter und Sortierung bleiben beim Seitenwechsel erhalten.
- **Geheimnisse** (Passwort-Hashes, API-/HubSpot-/KI-Token, Zugangsdaten der externen Kopie) sind maskiert. Maskierte Spalten lassen sich **weder filtern noch sortieren** (das Feld ist gesperrt) — sonst ließe sich der Inhalt über die Trefferzahl erraten.
- Es ist und bleibt **nur lesend**. Zum Korrigieren die Fach-Reiter nutzen.
