# So funktioniert Plan and Dispatch AI
<!-- erzeugt von tools/build_guide.py, nicht von Hand ändern -->

<!-- help: guide.rundblick -->
## Rundblick

Fünf Stationen, etwa drei Minuten. Du kannst jederzeit aufhören oder springen.

- Eingang: Hier landen Aufgaben, die noch niemand übernommen hat.
- Spalte: Jede Person hat auf dem Board eine eigene Spalte mit ihren Aufgaben.
- Aufwand: So viele Stunden sind für eine Aufgabe geschätzt.
- Budget: So viele Stunden sind für sie genehmigt.

<!-- help: guide.board -->
### Das Board zeigt alle offenen Aufgaben

1. Links steht der **Eingang**. Neue Aufgaben warten hier, bis jemand sie übernimmt.
2. Daneben hat jede Person ihre **eigene Spalte**. Jede Kachel ist eine Aufgabe.
3. Die Zahl oben vergleicht **geplante und verfügbare Stunden**. Rot heißt: Es ist zu viel.

<!-- help: guide.aufgabe -->
### Ein Klick auf eine Kachel öffnet die Aufgabe

1. Links steht das Wichtigste zur Planung: **wer, bis wann und wie viele Stunden**.
2. Rechts steht, worum es geht, und vor allem der **nächste Schritt**.
3. Über **Zeiterfassung** trägst du ein, wie lange du gearbeitet hast.

<!-- help: guide.meine -->
### Unter „Meine Aufgaben“ siehst du nur deine eigene Arbeit

1. Deine Aufgaben, geordnet nach Woche, **Kunde** oder Kalender. Ein rotes Datum ist überfällig.
2. Im **Kalender** ziehst du eine Aufgabe auf den Tag, an dem du sie fertig haben willst.
3. Die **Glocke** meldet dir neue Aufgaben und wichtige Änderungen.

<!-- help: guide.projekt -->
### Jedes Projekt hat eine eigene Seite

1. Der **Überblick** zeigt auf einen Blick, ob ein Projekt im Plan liegt und was offen ist.
2. Der Reiter **Plan** legt alle Aufgaben auf eine Zeitachse.

<!-- help: guide.auswertung -->
### Auswertungen beantworten: Schaffen wir das?

1. **Soll/Ist** vergleicht die geschätzten Stunden mit den gebuchten.
2. Die **Auslastung** zeigt je Woche, wer Luft hat und wer zu viel.
3. Das **Portfolio** fasst alle Projekte zusammen. Du siehst es, wenn dein Admin es freigeschaltet hat.

<!-- help: guide.prozess -->
## So läuft ein Projekt

Vom Kunden bis zum Abschluss. Klick auf einen Schritt, um ihn zu sehen.

- **Vorbereiten:** Kunde anlegen, Projekt anlegen, Aufgaben anlegen
- **Planen:** Verteilen und planen, Projektplan
- **Arbeiten:** Aufgaben finden, Kalender, Zeit erfassen, Umplanen, Erledigen
- **Auswerten:** Status, Soll/Ist, Überblick, Abschließen

<!-- help: guide.kunde -->
### Kunde anlegen

Der Kunde ist mit Adresse und Ansprechpartner erfasst.

1. Öffne oben rechts das Menü **☰** und wähle **Stammdaten**.
2. Klick im Reiter Kunden auf **Neuer Kunde**. Such vorher kurz, ob es ihn schon gibt.
3. Trag **Firmenname** und, falls vorhanden, die Kundennummer ein.
4. Ergänze **Anschrift und Kontaktdaten** und klick darunter auf **Speichern**.
5. Leg über **Ansprechpartner** die Person an, mit der ihr zu tun habt.

Ergebnis: Der Kunde steht zur Auswahl, wenn du Projekte und Aufgaben anlegst.

- Der Menüpunkt oder die Felder sind gesperrt: Dir fehlt das Recht, Stammdaten zu pflegen. Dein Admin kann es vergeben.
- Du findest einen Kunden nicht: Er kann für einen anderen Standort freigegeben sein. Frag deinen Admin, bevor du ihn doppelt anlegst.

<!-- help: guide.projekt-anlegen -->
### Projekt anlegen

Das Projekt hat Projektleitung, Meilensteine und, wenn vereinbart, ein Budget.

1. Öffne **☰ → Stammdaten → Projekte** und klick auf **Projekt hinzufügen**.
2. Wähle den **Kunden** und gib dem Projekt einen Namen.
3. Wähle **Vorlage** und **Projektleiter**. Die Vorlage bringt fertige Meilensteine mit.
4. Trag die Termine ein: was der Kunde sich **wünscht** und was ihr fest **zusagt**.
5. Gibt es ein vereinbartes Stundenbudget, trag es bei **Projektbudget** ein.
6. Klick auf **Speichern**.

Ergebnis: Das Projekt ist angelegt und du kannst ihm Aufgaben zuordnen.

- Der Kunde fehlt in der Auswahl: Leg ihn zuerst an, siehe Schritt 1.
- Das Projektbudget lässt sich nicht ändern: Das dürfen nur Planer und Administratoren.

<!-- help: guide.aufgaben-anlegen -->
### Aufgaben anlegen

Alle Arbeiten stehen als Aufgaben im Programm: von Hand, aus einer E-Mail, aus einem Angebot oder aus Excel.

1. Klick oben auf das **Plus**.
2. Gib einen **Titel** ein und wähle Kunde und Projekt. Mehr ist zum Start nicht nötig.
3. Oder füg links eine E-Mail oder Notiz ein und klick auf **Aufgabe erzeugen**. Die KI füllt die Felder aus.
4. Ein ganzes Angebot? Über **☰ → Auftrag einlesen** macht die KI daraus eine Aufgabenliste, die du prüfst.
5. Eine Excel-Liste holst du über **☰ → Aufgaben importieren** herein.

Ergebnis: Aufgaben ohne zuständige Person warten im Eingang.

- Die KI lässt den Kunden leer: Er steht noch nicht in den Stammdaten. Leg ihn an oder trag ihn von Hand ein.
- „Auftrag einlesen“ fehlt im Menü: Den Punkt sehen nur Projektleitung, Planer und Administratoren.

<!-- help: guide.verteilen -->
### Verteilen und planen

Jede Aufgabe hat eine zuständige Person, eine Frist, einen Aufwand und ein freigegebenes Budget.

1. Öffne eine Aufgabe im **Eingang** oder zieh ihre Kachel direkt in die Spalte einer Person.
2. Wähle unter **Zugewiesen an**, wer sie übernimmt.
3. Trag **Fällig bis** und **Aufwand** ein. Daraus plant das Programm die Tage.
4. Setz im Block Budget den Haken **Budget freigegeben**. Erst dann können in der Regel Zeiten gebucht werden.
5. Klick auf **Speichern**. Die Person bekommt eine Meldung an der Glocke.

Ergebnis: Die Aufgabe steht in der Spalte der Person und zählt dort zur Auslastung.

- Die Stunden oben in der Spalte sind rot: Die Person ist überbucht. Wähle eine spätere Frist oder jemand anderen.
- Der Haken „Budget freigegeben“ lässt sich nicht setzen: Freigeben dürfen Planer, Administratoren und die Projektleitung.

<!-- help: guide.projektplan -->
### Projektplan

Meilensteine und Zieltermin stehen, und jede Aufgabe hat ihren Platz auf der Zeitachse.

1. Gib jedem Meilenstein an, wie viele **Wochen vor dem Zieltermin** er fertig sein soll.
2. Setz den **Zieltermin**. Das geht in den Stammdaten oder direkt im Projektplan.
3. Das Programm rechnet die **Termine der Meilensteine** aus. Du siehst sie vor dem Übernehmen.
4. Auf der Projektseite zeigt der Reiter **Plan** alle Meilensteine und Aufgaben Woche für Woche.
5. Passt etwas nicht, **zieh die Aufgabe in eine andere Woche** und klick auf Speichern.

Ergebnis: Jeder sieht, was wann fertig sein muss, und das Programm warnt, wenn der Zieltermin in Gefahr ist.

- Eine Aufgabe fehlt auf der Zeitachse: Sie hat keine Frist, oder sie ist dem Projekt nicht zugeordnet.
- Eine Karte lässt sich nicht ziehen: Das geht nur in der Wochenansicht. Stell oben auf **Woche** um.

<!-- help: guide.finden -->
### Aufgaben finden

Du weißt, was heute für dich ansteht.

1. Klick oben auf **Meine Aufgaben**. Hier steht nur, was dir zugewiesen ist.
2. Fang oben an: **Überfällig** heißt, die Frist ist vorbei.
3. Darunter folgt **diese Woche**, dann die nächsten Wochen.
4. Die **Glocke** meldet neue Aufgaben. Ein Klick auf die Meldung öffnet sie.
5. Öffne eine Aufgabe und lies den **nächsten Schritt**. Damit fängst du an.

Ergebnis: Du weißt, womit du anfängst.

- „Meine Aufgaben“ ist leer: Dir ist noch nichts zugewiesen, oder dein Konto ist mit keinem Mitarbeiter verknüpft. Das richtet dein Admin ein.
- Eine Aufgabe ist verschwunden: Sie ist erledigt oder zurückgestellt. Setz oben den passenden Haken, um sie einzublenden.

<!-- help: guide.kalender -->
### Kalender

Du siehst deine Woche, planst Aufgaben auf Tage und trägst Abwesenheiten ein.

1. Wähle in „Meine Aufgaben“ oben **Kalender**.
2. Du siehst je Tag, **woran du wie viele Stunden** arbeiten sollst.
3. Zieh eine Aufgabe auf einen Tag. Dieser Tag ist dann ihre **neue Frist**.
4. Urlaub, krank oder Schulung? Klick auf **Abwesenheit**.
5. Wähle **Art und Zeitraum**, auch halbe Tage gehen. Rechts steht, welche Aufgaben betroffen sind.
6. Klick auf **Abwesenheit speichern**. Sie gilt sofort, eine Freigabe gibt es nicht.

Ergebnis: Deine Woche ist geplant, und niemand verplant dich, wenn du nicht da bist.

- Eine Aufgabe lässt sich nicht auf den Tag legen: Vergangene Tage gehen nicht. Oder sie wartet auf eine andere Aufgabe, die später fertig wird.
- Die Stunden je Tag passen nicht mehr: Klick auf **Planung neu berechnen**.

<!-- help: guide.zeit -->
### Zeit erfassen

Deine Arbeitszeit steht an der richtigen Aufgabe.

1. Öffne die Aufgabe und klick oben auf **Zeiterfassung**.
2. Trag unter **Dauer** die Stunden ein, zum Beispiel 1,5. Von und Bis kannst du dann leer lassen.
3. Schreib in **Leistungstext** kurz auf, was du gemacht hast.
4. Prüfe die **Leistungsart**. Meist passt die Vorgabe.
5. Klick auf **Speichern**.

Ergebnis: Die Stunden stehen in der Liste darunter und zählen sofort im Soll/Ist-Vergleich des Projekts.

- „Speichern“ ist gesperrt: Das Budget der Aufgabe ist noch nicht freigegeben. Sprich die Projektleitung an.
- Das Programm verlangt eine Begründung: Mit dieser Buchung wird das Budget überschritten. Schreib kurz auf, warum.
- Der Monat ist gesperrt: Dein Admin hat ihn für neue Buchungen geschlossen. Frag dort nach.

<!-- help: guide.umplanen -->
### Umplanen

Die Planung stimmt wieder, wenn etwas dazwischenkommt oder du auf jemanden wartest.

1. Du brauchst mehr Zeit? **+1W** auf der Kachel schiebt die Frist um eine Woche.
2. Für ein anderes Datum öffne die Aufgabe und ändere **Fällig bis**.
3. Du wartest auf eine Antwort? Setz den Haken **Wartet auf Rückmeldung**.
4. Es geht länger nicht weiter? Stell den Status auf **Zurückgestellt**. Die Aufgabe zählt dann nicht mehr zur Auslastung.
5. Jemand anderes soll übernehmen? Wähle die Person unter **Zugewiesen an**.

Ergebnis: Der Plan zeigt wieder, was wirklich geht. Bei einer Übergabe bekommt die neue Person eine Meldung.

- Die neue Frist wird nicht gespeichert: Die Aufgabe hängt an einem Vorgänger, der später fertig wird. Die Meldung nennt den frühesten Termin.
- Die gewünschte Person steht nicht zur Wahl: Dir fehlt das Recht, ihr Aufgaben zuzuweisen. Frag die Projektleitung.

<!-- help: guide.erledigen -->
### Erledigen

Fertige Aufgaben verschwinden vom Board, und wer darauf wartet, erfährt es.

1. Prüfe zuerst, ob deine **Zeiten** vollständig gebucht sind.
2. Klick auf den **grünen Haken** auf der Kachel.
3. In „Meine Aufgaben“ klickst du auf den Status und wählst **Erledigt**.
4. Wartet eine andere Aufgabe auf deine, bekommt die zuständige Person die Meldung **Startbereit**.

Ergebnis: Die Aufgabe ist vom Board und zählt nicht mehr zur Auslastung.

- Das Programm fragt nach offenen Vorgängern: Eine Aufgabe, auf die deine wartet, ist noch offen. Du kannst trotzdem fortfahren.
- Versehentlich erledigt: Blende in „Meine Aufgaben“ die **Erledigten** ein und setz den Status zurück.

<!-- help: guide.status -->
### Status

Du kannst jederzeit sagen, wie ein Projekt steht.

1. Öffne die Projektseite. Oben steht, ob das Projekt **im Plan** liegt, und wenn nicht, warum.
2. Die Felder darunter zeigen **Budget, gebuchte Zeit und offene Aufgaben**.
3. Im Reiter **Plan** siehst du, wie weit das Projekt ist und wie weit es sein sollte.
4. Für den Bericht öffne **☰ → KI-Wochenbriefing** und klick auf **Neu erzeugen**.

Ergebnis: Du hast den Stand in Zahlen und einen Text, den du kopieren und weitergeben kannst.

- Das Projekt steht auf „Beobachten“: Der Grund steht direkt darunter, meist sind es überfällige Aufgaben. Klär sie oder plane sie um.
- Der Fortschritt wirkt zu niedrig: Oft sind Aufgaben fertig, aber noch nicht auf Erledigt gesetzt.

<!-- help: guide.sollist -->
### Soll/Ist

Du siehst, wo mehr oder weniger Zeit gebraucht wurde als geplant.

1. Öffne auf der Projektseite den Reiter **Zeiten**. Soll sind die geschätzten Stunden, Ist die gebuchten.
2. Darunter siehst du dasselbe je **Meilenstein und Aufgabe**. Rot heißt: mehr gebucht als geschätzt. Klick auf eine Aufgabe, um ihre einzelnen Buchungen zu sehen.
3. Mit **Von** und **Bis** grenzt du den Zeitraum ein.
4. Über **Excel-Export** bekommst du alles als Tabelle, samt jeder Buchung.
5. Alle Projekte eines Monats? Die findest du unter **☰ → Zeitauswertung**.

Ergebnis: Du weißt, wo Stunden fehlen und wo noch welche übrig sind.

- Die Ist-Stunden sind zu niedrig: Jemand hat noch nicht gebucht, oder der Zeitraum ist zu eng gewählt.
- Eine Aufgabe läuft über das Budget: Sprich mit der Person und kläre, ob das Budget erhöht werden muss.

<!-- help: guide.ueberblick -->
### Überblick

Du erkennst früh, welches Projekt Aufmerksamkeit braucht.

1. Klick oben auf **Portfolio**.
2. Schau zuerst auf **kritische Aufgaben und Projekte in Rot und Gelb**. Ein Klick filtert die Liste.
3. Die Liste zeigt alle offenen Projekte, die **gefährdeten zuerst**.
4. Klick auf ein Projekt. Rechts stehen seine Aufgaben und **was daran hakt**.

Ergebnis: Du weißt, um welches Projekt du dich zuerst kümmern musst.

- Das Symbol fehlt oben im Kopf: Das Portfolio muss dein Admin für dich freischalten.
- Ein Projekt fehlt: Pausierte und abgeschlossene Projekte erscheinen hier nicht.

<!-- help: guide.abschliessen -->
### Abschließen

Das Projekt ist abgeschlossen und bleibt im Archiv auffindbar.

1. Prüfe im Reiter **Zeiten**, ob alle Stunden gebucht sind.
2. Öffne **☰ → Stammdaten → Projekte** und stell den **Projektstatus** auf **Abgeschlossen**.
3. Sind noch Aufgaben offen, zeigt das Programm sie dir.
4. Entscheide, ob sie als **erledigt** gelten oder **zurückgestellt** werden.
5. Erledigte Aufgaben findest du später unter **☰ → Archiv** wieder.

Ergebnis: Das Projekt ist abgeschlossen. Seine erledigten Aufgaben wandern nach acht Wochen von selbst ins Archiv.

- Zu früh abgeschlossen: Stell den Projektstatus wieder auf **Aktiv**.
- Du findest eine alte Aufgabe nicht: Such im Archiv. Von dort holst du sie mit **Wiederherstellen** zurück aufs Board.

<!-- help: guide.nach -->
## Nach und nach mehr

Du musst nicht alles auf einmal lernen. Geh zum Beispiel so vor. Nichts davon ist Pflicht.

- **Tag 1:** Rundblick ansehen, Deine Aufgaben finden, Zeit erfassen, Eine Aufgabe erledigen
- **Woche 1:** Im Kalender planen, Urlaub oder Krankheit melden, Meldungen in der Glocke lesen
- **Später:** Mit Strg + K schnell suchen, Tastenkürzel nutzen, Wochenbriefing der KI lesen

<!-- help: guide.ueben -->
## In Ruhe ausprobieren

Leg eine eigene Aufgabe an, zum Beispiel „Übung“ mit deinem Namen, und weise sie dir selbst zu. Ändere daran, was du willst. Danach löschst du sie wieder. Fehlt dir der Knopf dafür, erledigt das dein Admin.

<!-- help: guide.admin -->
## Für Admins: einrichten

In dieser Reihenfolge richtest du das Programm ein, jeder Schritt baut auf dem vorigen auf. Alle Bereiche findest du im Konto-Menü unter Admin-Bereich.

1. **Anmelden:** Melde dich mit dem Startpasswort an und setz ein eigenes. Wähle danach die Sprache.
2. **KI verbinden (optional):** Trag Anbieter und Schlüssel ein und teste die Verbindung. Ohne KI verteilt ihr die Aufgaben von Hand.
3. **Mitarbeiter und Teams:** Leg für jede Person einen Mitarbeiter mit Wochenstunden und Fähigkeiten an. Daraus entstehen die Spalten auf dem Board.
4. **Vorlagen:** Pass die Meilensteine der Projektvorlage an eure Projekte an.
5. **Benutzer und Rechte:** Leg die Konten an, verknüpfe jedes mit einem Mitarbeiter und leg fest, wer was sehen und ändern darf.
6. **Datensicherung:** Prüf, ob die nächtliche Sicherung läuft, und richte eine Kopie an einem zweiten Ort ein.
7. **Schnittstellen:** Verbinde bei Bedarf ERP, HubSpot oder Outlook. Das hat Zeit, bis der Alltag läuft.

<!-- help: guide.einladen -->
## Bevor du jemanden einlädst

Vier Dinge, damit der erste Tag gelingt:

- **Konto mit Mitarbeiter verknüpft:** Sonst bleibt „Meine Aufgaben“ leer.
- **Rechte gesetzt:** Die Person sieht, was sie braucht, und nicht mehr.
- **Erste Aufgabe zugewiesen:** So gibt es nach dem Anmelden gleich etwas zu sehen.
- **Ansprechpartner genannt:** Jemand im Haus, den man fragen kann.
