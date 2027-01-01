# KI-Funktionen — wie verteilt wird und wo die Grundlagen sitzen

Dieses Kapitel erklärt, **wie** die KI Aufgaben einordnet, schätzt und auf Mitarbeiter verteilt — und vor allem **wo** die Grundlagen dafür gepflegt werden. Fast alles ist im laufenden Betrieb einstellbar (kein Deployment nötig).

**Inhalt**
1. [KI ein- oder ausschalten (Provider)](#1-ki-ein--oder-ausschalten-provider)
2. [Wie eine Aufgabe verteilt wird (Dispatch)](#2-wie-eine-aufgabe-verteilt-wird-dispatch)
3. [Wo die Grundlagen sitzen — Übersicht](#3-wo-die-grundlagen-sitzen--übersicht)
4. [Aufwandsschätzung](#4-aufwandsschätzung)
5. [Meilenstein-Automatik](#5-meilenstein-automatik)
6. [Weitere KI-Helfer](#6-weitere-ki-helfer)
7. [Die vier KI-Auslöser im Vergleich](#7-die-vier-ki-auslöser-im-vergleich)
8. [Datenschutz & Sicherheit](#8-datenschutz--sicherheit)

---

<!-- help: ai.provider -->
## 1. KI ein- oder ausschalten (Provider)

Gepflegt unter **Admin → KI-Einstellungen**. Drei Betriebsarten:

- **OpenAI-kompatibel** — lokale oder Cloud-Server, die die OpenAI-API sprechen (LM Studio, Ollama, vLLM, Azure, OpenAI …).
- **Anthropic (Claude)** — direkt gegen die Anthropic-API.
- **Deaktiviert** — es läuft ein **Keyword-Fallback**: eine einfache Stichwort-Logik ordnet ein, ohne externen Server. Die App bleibt voll nutzbar, nur ohne „echte" KI.

Ist der KI-Server einmal nicht erreichbar, greift automatisch der Keyword-Fallback (die KI-Box im Dialog zeigt dann „Fallback aktiv").

---

<!-- help: ai.dispatch -->
## 2. Wie eine Aufgabe verteilt wird (Dispatch)

Wenn die KI eine Aufgabe einem Mitarbeiter zuordnet, laufen mehrere Stufen ab:

1. **Vorfilter nach Skill-Tags.** Aus allen Mitarbeitern werden die passendsten vorausgewählt. Der Abgleich nutzt die **Skill-Tags** (Treffer zählen stark) und Wörter aus dem **Profil/Skills**-Freitext (zählen leicht) gegen den Aufgabentext. Nur die **Top 10** gehen weiter — das hält den Prozess auch bei ~30 Mitarbeitern schnell und günstig.
2. **KI priorisiert.** Die KI bekommt diese Shortlist samt Auslastung, Team und Standort je Kandidat und wählt gemäß der **Zuweisungs-Leitlinie** (`dispatch_guide`) einen Top- und einen Zweit-Treffer. Reihenfolge der Leitlinie: 1. fachliche Eignung, 2. bei Gleichstand geringste Auslastung, 3. Ticket-Priorität, 4. Fairness/Lastausgleich, 5. Team/Standort.
3. **Harte Kapazitätsprüfung.** Anschließend prüft die App **terminbewusst** die freie Kapazität (der Rechenschritt, nicht die KI): Netto-Kapazität = **Wochenstunden − Puffer %**, hochgerechnet auf die Wochen bis zur Fälligkeit (bzw. bis zum Ende des Planungszeitraums). Die Last einer Rolle = Summe der geschätzten Stunden ihrer offenen Aufgaben im Fenster + der neue Aufwand.
   - Ist der **Top-Treffer voll** → der **Zweit-Treffer** bekommt sie.
   - Sind **beide voll** → die Aufgabe bleibt im **Eingang** und wird als **📌 Manuell planen** markiert (blaue Kachel).
   - Mitarbeiter **ohne** gepflegte Wochenstunden blockieren nie (gelten als „immer frei").

> **Kurz:** Skill-Tags filtern vor, die KI priorisiert, die Rechenlogik verhindert Überbuchung.

---

<!-- help: ai.foundations -->
## 3. Wo die Grundlagen sitzen — Übersicht

Diese Tabelle beantwortet „Wo stelle ich das ein?".

| Grundlage | Steuert … | Gepflegt unter |
|---|---|---|
| **Profil / Skills** (Freitext) | fachliche Eignung im Dispatch | Admin → Mitarbeiter |
| **Skill-Tags** (Stichwörter) | Vorfilter der Shortlist | Admin → Mitarbeiter |
| **Wochenstunden** / **Puffer %** | Netto-Kapazität für Auslastung & Kapazitätsprüfung | Admin → Mitarbeiter |
| **Team / Standort** | Gewichtung & Sichtbarkeit | Admin → Mitarbeiter (angelegt in Teams & Standorte) |
| **Planungszeitraum** (`dispatch_default_days`) | wie weit Kapazitätsprüfung und Spaltenkopf vorausschauen; Mindestfenster bei Aufgaben mit Frist | Admin → Budget & Zeiten |
| **Zuweisungs-Leitlinie** (`dispatch_guide`) | wie die KI Mitarbeiter gewichtet | Admin → KI-Skills |
| **Klassifizierungs-Prompt** (`classify_prompt`) | Grundregeln der Einordnung | Admin → KI-Skills |
| **Referenztabelle Schätzung** (`estimate_guide`) | Anker für die Aufwandsschätzung | Admin → KI-Skills |
| **Meilenstein-Vorlage** + **KI-Stichwörter** | Meilenstein-Zuordnung | Admin → Projekte & Aufgaben (bzw. je Projekt in Stammdaten) |
| **Aufgabentypen** | mögliche Typen bei der Zuordnung | Board → Stammdaten → Aufgabentypen |
| **Intake-Prompt** (`intake_prompt`) | was aus einem eingefügten Text gelesen wird | Admin → KI-Skills (Hintergrund-Prompts) |
| **Schalter** (`estimate_auto`, `milestone_auto_assign`, `title_spellcheck`, `dispatch_assign_employee`, `ingest_auto_classify`, `dispatch_fill_*`) | was die KI automatisch tut | Admin → KI-Einstellungen |

---

<!-- help: ai.estimate -->
## 4. Aufwandsschätzung

Ist *Aufwandsschätzung* (`estimate_auto`) aktiv, schätzt die KI beim Klassifizieren den Aufwand — gerundet auf feste Stufen: **0,5 / 1 / 2 / 4 / 8 / 16 / 24 / 40 / 56 / 80 Stunden** (8 h = 1 Personentag).

- Die Kalibrierung steuert die **Referenztabelle für die Schätzung** (`estimate_guide`, Admin → KI-Skills). Dort trägst du laufend eigene Anker-Beispiele nach (Format „Stunden — Beispiel", ein Anker pro Zeile).
- **Ein manuell gesetzter Aufwand wird nie überschrieben.**
- Ein leeres Feld bedeutet „keine Schätzung" — es gibt keinen automatischen Fallback-Wert.

---

<!-- help: ai.milestone -->
## 5. Meilenstein-Automatik

Ist *Meilenstein-Automatik* (`milestone_auto_assign`) aktiv, ordnet die KI neue Aufgaben im Hintergrund dem passenden Projektmeilenstein zu — sofern der Kunde + das Projekt Meilensteine haben.

**Damit das immer greift**, wird bei jedem neu auftauchenden Projekt automatisch ein Projekt-Stammsatz samt **Meilenstein-Vorlage** angelegt („materialisiert") — egal ob die Aufgabe manuell, per Import, per ERP oder per HubSpot entsteht. Die Vorlage kommt also immer mit. Die Zuordnung nutzt Name, Beschreibung und **KI-Stichwörter** je Meilenstein und wird im Aktivitätsprotokoll als „KI — Meilenstein → …" vermerkt.

> Der Schalter steuert nur die **KI-Zuordnung**. Das **Anlegen** der Meilensteine aus der Vorlage passiert unabhängig davon.

---

<!-- help: ai.helpers -->
## 6. Weitere KI-Helfer

| Funktion | Schalter / Prompt | Was passiert |
|---|---|---|
| **Aufgabe aus Freitext** | *Prompt „Aufgabe aus Freitext (Intake)"* | Bei einer **neuen** Aufgabe liest **Aufgabe erzeugen** (bzw. im Hintergrund **Aufgabe erzeugen & schließen**) Nummer, Titel, Kunde, Projekt und Frist aus dem eingefügten Text und klassifiziert direkt weiter. Nummer und Kunde werden zuerst ohne KI gesucht (Format-Erkennung bzw. wörtlicher Treffer in den Stammdaten); der Kunde kommt immer aus den Stammdaten und kann nicht erfunden werden. Nur leere Felder werden gefüllt. |
| **Titel-Rechtschreibprüfung** | `title_spellcheck` / *Prompt „KI speichern"* | Titel neuer Aufgaben werden im Hintergrund rein auf Schreibfehler korrigiert — keine Umformulierung, keine Ergänzungen. Nur bei tatsächlicher Änderung; wird protokolliert. |
| **Zeiterfassungs-Text** | *Prompt für Zeiterfassungs-Texte* | „🤖 Speichern mit KI-Text" formuliert den Leistungstext im Hintergrund aus. Leerer Prompt = deaktiviert. |
| **Nächster-Schritt-Vorschlag** | *Prompt „Nächster Schritt"* | Schlägt den nächsten Schritt vor (auch nach „✓ Erledigt"). |
| **Auftrag einlesen** | *Prompt „Auftrag einlesen: Angebot"* und *Prompt „Auftrag einlesen: Absprachen"* | Liest aus dem Angebot die Positionen und aus den E-Mails die Absprachen. Die App prüft jeden Auszug, jede Stundenzahl und jeden Termin gegen den Originaltext; Unbelegtes ist gekennzeichnet und nicht vorausgewählt. Siehe [Benutzer-Handbuch → Auftrag einlesen](user-handbuch.md#auftrag-einlesen-e-mails-und-angebot-in-aufgaben-übernehmen). |
| **KI-Wochenbriefing** | *Prompt Wochenbriefing* | Formt aus den deterministischen Wochendaten (Überfällige, Kritische, Kapazität …) ein Briefing. Fällt bei KI-Ausfall auf die Rohdaten zurück. Zurückgestellte Aufgaben zählen dabei **nicht** als aktiv. |
| **Hilfe-Assistent** | KI-Provider (kein eigener Prompt) | Der Hilfe-Assistent (Sprechblasen-Knopf unten links) beantwortet Fragen zur aktuellen Ansicht **nur aus den Handbüchern** (die passendsten Abschnitte gehen als Kontext an die KI; Quellen werden verlinkt). Ohne erreichbare KI zeigt er die passenden Abschnitte als Suchtreffer. Der Systemprompt ist fest eingebaut und nicht editierbar. |
| **Agent „Eingangs-Verteilung“** | Admin → *KI-Agenten* | Verteilt neue Aufgaben im Eingang im Intervall automatisch — nur eindeutige, vollständig platzierbare; alles andere steht danach auf „Manuell planen“. Einzelheiten: [Admin-Handbuch → KI-Agenten](admin-handbuch.md#8a-ki-agenten). |

---

<!-- help: ai.dispatch.preview -->
## 7. Die vier KI-Auslöser im Vergleich

Es gibt vier Wege, die KI arbeiten zu lassen — sie unterscheiden sich in Umfang und Mitarbeiter-Zuordnung:

| Auslöser | Wo | Was er befüllt | Ordnet Mitarbeiter zu? |
|---|---|---|---|
| **Aufgabe erzeugen** | im Aufgaben-Dialog, **nur bei der Neuanlage** | zuerst Nummer, Titel, Kunde, Projekt, Frist aus dem eingefügten Text — danach alles, was der KI-Vorschlag auch füllt | ja (wie der KI-Vorschlag) — füllt nur leere Felder |
| **Aufgabe erzeugen & schließen** | im Aufgaben-Dialog, **nur bei der Neuanlage** | dasselbe wie *Aufgabe erzeugen*, aber im Hintergrund: der Dialog schließt sofort, das Ergebnis erscheint an der Glocke | ja (wie der KI-Vorschlag) — füllt nur leere Felder |
| **KI-Vorschlag & strukturieren** | im Aufgaben-Dialog | Rolle, Priorität, Tags, strukturierte Beschreibung, ggf. Meilenstein/Typ/Schritt/Aufwand | ja (folgt dem globalen Schalter) — füllt nur leere Felder |
| **↯ Auto-Verteilung** | Kopfzeile | analysiert **alle** Aufgaben im **Eingang** (Priorität + Frist, blockweise) und lässt die Zuordnung vor dem Schreiben bestätigen; Feldsatz steuerbar über *„Bei der Auto-Verteilung befüllen"* | ja, wenn Mitarbeiter-KI-Verplanung an |

Daneben nutzen zwei Wege dieselbe Verteilung ohne Bestätigungsmaske: **↯ Auto-Verteilung** in der Mehrfachauswahl (nur die markierten Aufgaben, siehe [Bulk-Aktionen](user-handbuch.md#bulk-aktionen-mehrfachauswahl)) und der **Agent „Eingangs-Verteilung“** (siehe [Weitere KI-Helfer](#6-weitere-ki-helfer)).

**„Mit / ohne Mitarbeiterplanung":** Ist *Mitarbeiter-KI-Verplanung* (`dispatch_assign_employee`) aktiv, fragt der Knopf „Auto-Verteilung“ vor dem Lauf: **Mit Mitarbeiterplanung** (verteilt zusätzlich auf Mitarbeiter) oder **Ohne — nur befüllen** (Aufgaben bleiben im Eingang zur manuellen Zuordnung). Ist der Schalter aus, ordnet die KI nirgends Mitarbeiter zu.

**Planung im Hintergrund (seit 2.128):** Nach der Wahl schließt der Dialog sofort, die KI plant auf dem Server weiter — du kannst währenddessen normal arbeiten, die Seite neu laden oder den Tab schließen. Die **Glocke** oben rechts zeigt den Fortschritt („3 von 7 analysiert"); ist die Planung fertig, erscheint dort **„Planung für 7 Aufgaben bereit — prüfen & bestätigen"** und der Zähler geht an. Ein Klick öffnet die Bestätigungsmaske, der Zähler sinkt. **Schließen** hebt das Ergebnis unter der Glocke auf, **Planung verwerfen** lässt die Aufgaben unzugewiesen im Eingang (die bereits befüllten Felder bleiben). Ohne Mitarbeiterplanung meldet die Glocke nur „Felder für 7 Aufgaben befüllt". Das Häkchen *„Auch als ‚manuell planen' markierte Aufgaben einbeziehen"* steht jetzt im Auswahldialog. Während eine Planung läuft, trägt die Auto-Verteilung-Knopf einen blauen Punkt und führt direkt zu ihr.

**Bestätigungsmaske — Spalten und Auswahl:** Ticket · Aufgabe · Kunde · Frist · Priorität · Aufwand · **Mitarbeiter** (je Zeile ein Auswahlfeld) · **Kapazität** (freie Stunden des Mitarbeiters im Planungszeitraum; rot, wenn der Vorschlag darüber hinausginge; „keine Kapazitätsdaten“, wenn keine Wochenstunden gepflegt sind). Vorbelegt ist der Vorschlag der KI. Hat die KI für eine Zeile kein Ergebnis geliefert, zeigt die Zeile den Knopf **Erneut** zum Wiederholen dieser einen Aufgabe. Ist der Plan älter als 24 Stunden, weist die Maske darauf hin, weil sich die Kapazität inzwischen geändert haben kann.

**Die beiden Eingangs-Optionen im Auswahlfeld:**
- **Eingang — erneut vorschlagen** — die Aufgabe bleibt unverändert im Eingang und wird beim nächsten Auto-Verteilung wieder vorgeschlagen. Vorbelegt, wenn die KI keinen eindeutigen Mitarbeiter vorgeschlagen hat.
- **Eingang — manuell planen** — die Aufgabe bleibt im Eingang und bekommt das Kennzeichen **📌 Manuell planen** (blaue Kachel); die Spalte *Kapazität* zeigt dann *📌 manuell planen*. Vorbelegt, wenn die Kapazitätsprüfung weder Top- noch Zweit-Treffer unterbringen konnte oder die Aufgabe schon so markiert war.

**Nach dem Bestätigen:** **Zuordnung bestätigen** schreibt nur Zeilen, deren Aufgabe noch unverplant im Eingang liegt. Die App meldet *„{n} zugewiesen, {n} auf „manuell planen" gesetzt“*. Hat sich eine Aufgabe seit der Planung geändert, wird sie nicht überschrieben; die Meldung *„{n} Zeilen übersprungen — sie haben sich zwischenzeitlich geändert.“* nennt bis zu fünf davon mit Grund:

| Grund | Bedeutung |
|---|---|
| *bereits zugewiesen an …* | jemand hat die Aufgabe inzwischen einem Mitarbeiter gegeben |
| *inzwischen erledigt* | Status steht auf *Erledigt* |
| *archiviert* | die Aufgabe wurde archiviert |
| *auf „manuell planen" gesetzt* | jemand hat sie inzwischen als *Manuell planen* markiert |
| *nicht mehr vorhanden* | die Aufgabe wurde gelöscht |

Passte der Aufwand einer zugewiesenen Aufgabe nicht vollständig in den Planungszeitraum, weist eine weitere Meldung darauf hin.

---

<!-- help: ai.privacy -->
## 8. Datenschutz & Sicherheit

- An die KI gehen die **Ticketdaten** (Titel, Beschreibung, Kunde) und die Mitarbeiter-Shortlist mit Auslastung. Passwörter, Zeiteinträge o. Ä. gehen nicht in die Prompts.
- **Auftrag einlesen** schickt den Text der als *Beauftragtes Angebot* oder *Absprachen* gewählten Dateien an den KI-Dienst, also auch Preise und Namen. *Nur ablegen* verlässt die App nicht.
- Fremdsystem-Texte (aus ERP/HubSpot/Import) werden vor der Verarbeitung **gekapselt und begrenzt**, um zu verhindern, dass darin versteckte „Anweisungen" die KI umsteuern (Prompt-Injection-Containment). Ebenso werden die KI-Antworten vor dem Speichern geprüft und begrenzt.
- Bei Provider *Deaktiviert* verlässt **kein** Ticketinhalt die App — es läuft nur die lokale Stichwort-Logik.
- **Aufruf-Limit:** Jeder KI-Aufruf kostet Tokens. Je Benutzer sind deshalb höchstens **30 Aufrufe pro Minute** und Funktion erlaubt — gezählt getrennt für *KI-Vorschlag & strukturieren*, *Aufgabe erzeugen*, *Aufgabe erzeugen & schließen*, den Nächster-Schritt-Vorschlag, die KI-Textkorrektur, die Meilenstein-Zuordnung über mehrere Aufgaben und das KI-Wochenbriefing. Darüber lehnt die App weitere Aufrufe kurz ab (*„Zu viele KI-Anfragen — bitte kurz warten.“*). Der Hilfe-Assistent hat ein eigenes Limit (10 Antworten pro Minute).
- **Hilfe-Assistent:** An die KI gehen nur die **Frage**, ggf. die vorige Frage/Antwort (Rückfrage), die Kennung der aktuellen Ansicht und die passenden **Handbuch-Auszüge** — **keine** Aufgaben-, Kunden- oder Zeitdaten. Die Fragen werden in **dieser** Installation protokolliert (Datenbank, Tabelle der Hilfe-Fragen; höchstens die letzten 1000), damit der Admin Doku-Lücken und als unklar gemeldete Antworten sieht (Admin → KI-Einstellungen, dort auch löschbar). Automatisch wird nichts an den Hersteller übertragen. Nur wenn der Admin es erlaubt **und** ein Benutzer *Antwort als unklar melden* wählt, öffnet sich dessen eigenes E-Mail-Programm mit einem geschwärzten Entwurf (Frage, Antwort, Handbuch-Abschnitte; Namen, E-Mail-Adressen, Telefon- und Nummern geschwärzt) — gesendet wird erst, wenn der Benutzer selbst sendet, mit seiner Absenderadresse.

### KI-Wächter: Schutz vor untergeschobenen Anweisungen
Zusätzlich zur Kapselung prüft der **KI-Wächter** jeden Text — von Hand eingegeben oder aus ERP, HubSpot, Outlook und Excel-Import — **bevor** er an die KI geht. Sieht ein Text nach einem Versuch aus, der KI Anweisungen zu geben (Prompt-Injection, z. B. „ignoriere alle vorherigen Anweisungen“), verarbeitet die KI ihn nicht: Sie sehen die Meldung *„KI-Wächter: … bitte den Text umformulieren“*, Ihre Felder bleiben unverändert. Ganz normale Formulierungen wie „bitte ignorieren Sie meine vorherige Mail“ lösen keinen Alarm aus. Einstellungen und Trefferliste: [Admin-Handbuch → KI-Wächter](admin-handbuch.md#karte-ki-wächter--prompt-injection-prüfung).

---

_Weiter: [Schnittstellen](schnittstellen.md) · [Admin-Handbuch](admin-handbuch.md) · zurück zur [Übersicht](index.md)_
