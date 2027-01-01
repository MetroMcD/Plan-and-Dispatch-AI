# So funktioniert Plan and Dispatch AI
Aufgaben verteilen, Projekte führen, Zeiten im Blick behalten: Mach einen kurzen Rundblick. Danach weißt du, was das Programm kann und wo deine Arbeit steht.

## begriffe | Vier Wörter vorab
- Eingang | Hier landen Aufgaben, die noch niemand übernommen hat.
- Spalte | Jede Person hat auf dem Board eine eigene Spalte mit ihren Aufgaben.
- Aufwand | So viele Stunden sind für eine Aufgabe geschätzt.
- Budget | So viele Stunden sind für sie genehmigt.

## rundblick | Rundblick
Fünf Stationen, etwa drei Minuten. Du kannst jederzeit aufhören oder springen.

### board | Board | Das Board zeigt alle offenen Aufgaben
@board-uebersicht 10,52,375,310 | Links steht der **Eingang**. Neue Aufgaben warten hier, bis jemand sie übernimmt.
@board-uebersicht 805,52,358,310 | Daneben hat jede Person ihre **eigene Spalte**. Jede Kachel ist eine Aufgabe.
@board-uebersicht 1072,79,87,29 | Die Zahl oben vergleicht **geplante und verfügbare Stunden**. Rot heißt: Es ist zu viel.

### aufgabe | Aufgabe | Ein Klick auf eine Kachel öffnet die Aufgabe
@modal-aufgabe 12,20,280,400 | Links steht das Wichtigste zur Planung: **wer, bis wann und wie viele Stunden**.
@modal-aufgabe 315,268,612,60 | Rechts steht, worum es geht, und vor allem der **nächste Schritt**.
@modal-aufgabe 689,19,123,30 | Über **Zeiterfassung** trägst du ein, wie lange du gearbeitet hast.

### meine | Meine Aufgaben | Unter „Meine Aufgaben“ siehst du nur deine eigene Arbeit
@meine-aufgaben 14,109,860,130 | Deine Aufgaben, geordnet nach Woche, **Kunde** oder Kalender. Ein rotes Datum ist überfällig.
@kalender-woche 90,346,1210,160 | Im **Kalender** ziehst du eine Aufgabe auf den Tag, an dem du sie fertig haben willst.
@meine-aufgaben 1230,6,34,30 | Die **Glocke** meldet dir neue Aufgaben und wichtige Änderungen.

### projekt | Projekt | Jedes Projekt hat eine eigene Seite
@projektseite 14,146,560,150 | Der **Überblick** zeigt auf einen Blick, ob ein Projekt im Plan liegt und was offen ist.
@projektplan 0,172,650,228 | Der Reiter **Plan** legt alle Aufgaben auf eine Zeitachse.

### auswertung | Auswertungen | Auswertungen beantworten: Schaffen wir das?
@sollist 378,142,610,204 | **Soll/Ist** vergleicht die geschätzten Stunden mit den gebuchten.
@auslastung 14,98,775,300 | Die **Auslastung** zeigt je Woche, wer Luft hat und wer zu viel.
@portfolio 14,150,760,110 | Das **Portfolio** fasst alle Projekte zusammen. Du siehst es, wenn dein Admin es freigeschaltet hat.

## ende | Mehr musst du heute nicht wissen
Alles Weitere lernst du nebenbei. Wenn du beim Arbeiten eine Frage hast, öffne den Hilfe-Assistenten mit dem runden Knopf unten links im Programm. Wie die einzelnen Schritte zusammenhängen, zeigt der Prozess hier darunter.

## prozess | So läuft ein Projekt
Vom Kunden bis zum Abschluss. Klick auf einen Schritt, um ihn zu sehen.

### Vorbereiten | Projektleitung
#### kunde | Kunde anlegen
goal: Der Kunde ist mit Adresse und Ansprechpartner erfasst.
who: Alle mit dem Recht, Stammdaten zu pflegen
@board-menu 395,95,130,28 | Öffne oben rechts das Menü **☰** und wähle **Stammdaten**.
@stammdaten-kunden 22,84,260,30 | Klick im Reiter Kunden auf **Neuer Kunde**. Such vorher kurz, ob es ihn schon gibt.
@stammdaten-kunden 318,138,702,146 | Trag **Firmenname** und, falls vorhanden, die Kundennummer ein.
@stammdaten-kunden 318,386,702,190 | Ergänze **Anschrift und Kontaktdaten** und klick darunter auf **Speichern**.
@stammdaten-kunden 884,674,136,34 | Leg über **Ansprechpartner** die Person an, mit der ihr zu tun habt.
result: Der Kunde steht zur Auswahl, wenn du Projekte und Aufgaben anlegst.
tip: Ein internes Projekt? Leg die Abteilung als Kunden an und wähle bei **Art** den Eintrag **Intern (Abteilung)**.
stuck: Der Menüpunkt oder die Felder sind gesperrt | Dir fehlt das Recht, Stammdaten zu pflegen. Dein Admin kann es vergeben.
stuck: Du findest einen Kunden nicht | Er kann für einen anderen Standort freigegeben sein. Frag deinen Admin, bevor du ihn doppelt anlegst.
more: Kunden und Ansprechpartner | user-handbuch/kunden-und-ansprechpartner
#### projekt-anlegen | Projekt anlegen
goal: Das Projekt hat Projektleitung, Meilensteine und, wenn vereinbart, ein Budget.
who: Alle mit dem Recht, Stammdaten zu pflegen
@projekt-neu 22,79,248,28 | Öffne **☰ → Stammdaten → Projekte** und klick auf **Projekt hinzufügen**.
@projekt-neu 310,132,688,38 | Wähle den **Kunden** und gib dem Projekt einen Namen.
@projekt-neu 310,176,456,58 | Wähle **Vorlage** und **Projektleiter**. Die Vorlage bringt fertige Meilensteine mit.
@projekt-neu 310,314,688,58 | Trag die Termine ein: was der Kunde sich **wünscht** und was ihr fest **zusagt**.
@projekt-neu 310,410,420,86 | Gibt es ein vereinbartes Stundenbudget, trag es bei **Projektbudget** ein.
@projekt-neu 898,696,100,36 | Klick auf **Speichern**.
result: Das Projekt ist angelegt und du kannst ihm Aufgaben zuordnen.
tip: Mit einem Projektbudget gibt das Programm neue Aufgaben von selbst frei, solange ihr Aufwand noch hineinpasst.
stuck: Der Kunde fehlt in der Auswahl | Leg ihn zuerst an, siehe Schritt 1.
stuck: Das Projektbudget lässt sich nicht ändern | Das dürfen nur Planer und Administratoren.
more: Projekte und Phasen | user-handbuch/projekte-und-phasen
more: Projektbudget festlegen | user-handbuch/projektbudget-festlegen
#### aufgaben-anlegen | Aufgaben anlegen
goal: Alle Arbeiten stehen als Aufgaben im Programm: von Hand, aus einer E-Mail, aus einem Angebot oder aus Excel.
who: Projektleitung, Planer und alle, die Aufgaben aufnehmen
@board-uebersicht 928,6,30,30 | Klick oben auf das **Plus**.
@aufgabe-neu 310,66,590,122 | Gib einen **Titel** ein und wähle Kunde und Projekt. Mehr ist zum Start nicht nötig.
@aufgabe-neu 18,72,254,115 | Oder füg links eine E-Mail oder Notiz ein und klick auf **Aufgabe erzeugen**. Die KI füllt die Felder aus.
@auftrag-einlesen 20,164,1064,84 | Ein ganzes Angebot? Über **☰ → Auftrag einlesen** macht die KI daraus eine Aufgabenliste, die du prüfst.
@import-assistent 20,98,866,160 | Eine Excel-Liste holst du über **☰ → Aufgaben importieren** herein.
result: Aufgaben ohne zuständige Person warten im Eingang.
tip: **Aufgabe erzeugen & schließen** arbeitet im Hintergrund weiter. Die Glocke meldet, wenn die Aufgabe fertig ist.
stuck: Die KI lässt den Kunden leer | Er steht noch nicht in den Stammdaten. Leg ihn an oder trag ihn von Hand ein.
stuck: „Auftrag einlesen“ fehlt im Menü | Den Punkt sehen nur Projektleitung, Planer und Administratoren.
more: Neue Aufgabe und KI-Knöpfe | user-handbuch/neue-aufgabe-und-ki-knöpfe
more: Aufgaben importieren | user-handbuch/aufgaben-importieren-excelcsv
more: Auftrag einlesen | user-handbuch/auftrag-einlesen-e-mails-und-angebot-in-aufgaben-übernehmen
### Planen | Projektleitung
#### verteilen | Verteilen und planen
goal: Jede Aufgabe hat eine zuständige Person, eine Frist, einen Aufwand und ein freigegebenes Budget.
who: Projektleitung und Planer
@board-uebersicht 10,52,375,310 | Öffne eine Aufgabe im **Eingang** oder zieh ihre Kachel direkt in die Spalte einer Person.
@aufgabe-budget 14,22,278,68 | Wähle unter **Zugewiesen an**, wer sie übernimmt.
@aufgabe-budget 14,266,278,146 | Trag **Fällig bis** und **Aufwand** ein. Daraus plant das Programm die Tage.
@aufgabe-budget 14,612,278,84 | Setz im Block Budget den Haken **Budget freigegeben**. Erst dann können in der Regel Zeiten gebucht werden.
@aufgabe-budget 822,786,104,38 | Klick auf **Speichern**. Die Person bekommt eine Meldung an der Glocke.
result: Die Aufgabe steht in der Spalte der Person und zählt dort zur Auslastung.
tip: Viele Aufgaben auf einmal? Das Symbol **Auto-Verteilung** oben im Kopf lässt die KI einen Vorschlag für den ganzen Eingang machen. Du prüfst ihn, bevor er gilt.
stuck: Die Stunden oben in der Spalte sind rot | Die Person ist überbucht. Wähle eine spätere Frist oder jemand anderen.
stuck: Der Haken „Budget freigegeben“ lässt sich nicht setzen | Freigeben dürfen Planer, Administratoren und die Projektleitung.
more: Budget freigeben | user-handbuch/budget-freigeben
more: Wie die KI verteilt | ki-funktionen/2-wie-eine-aufgabe-verteilt-wird-dispatch
#### projektplan | Projektplan
goal: Meilensteine und Zieltermin stehen, und jede Aufgabe hat ihren Platz auf der Zeitachse.
who: Projektleitung und Planer
@projekt-meilensteine 310,130,680,122 | Gib jedem Meilenstein an, wie viele **Wochen vor dem Zieltermin** er fertig sein soll.
@zieltermin 18,94,256,64 | Setz den **Zieltermin**. Das geht in den Stammdaten oder direkt im Projektplan.
@zieltermin 310,136,590,182 | Das Programm rechnet die **Termine der Meilensteine** aus. Du siehst sie vor dem Übernehmen.
@plan-wochen 126,38,508,112 | Auf der Projektseite zeigt der Reiter **Plan** alle Meilensteine und Aufgaben Woche für Woche.
@plan-wochen 380,60,126,56 | Passt etwas nicht, **zieh die Aufgabe in eine andere Woche** und klick auf Speichern.
result: Jeder sieht, was wann fertig sein muss, und das Programm warnt, wenn der Zieltermin in Gefahr ist.
tip: Muss eine Aufgabe auf eine andere warten, verbinde beide im Aufgabendialog über **Verkettung**. Die zweite wird dann nie vor der ersten geplant.
stuck: Eine Aufgabe fehlt auf der Zeitachse | Sie hat keine Frist, oder sie ist dem Projekt nicht zugeordnet.
stuck: Eine Karte lässt sich nicht ziehen | Das geht nur in der Wochenansicht. Stell oben auf **Woche** um.
more: Projektplan | user-handbuch/projektplan
more: Zieltermin, Risiko und Fortschritt | user-handbuch/zieltermin-risiko-und-fortschritt
more: Aufgaben verketten | user-handbuch/aufgaben-verketten-vorgänger-und-nachfolger
### Arbeiten | Alle
#### finden | Aufgaben finden
goal: Du weißt, was heute für dich ansteht.
who: Alle
@aufgaben-woche 858,8,146,32 | Klick oben auf **Meine Aufgaben**. Hier steht nur, was dir zugewiesen ist.
@aufgaben-woche 15,181,1280,407 | Fang oben an: **Überfällig** heißt, die Frist ist vorbei.
@aufgaben-woche 15,597,1280,74 | Darunter folgt **diese Woche**, dann die nächsten Wochen.
@glocke 318,38,302,172 | Die **Glocke** meldet neue Aufgaben. Ein Klick auf die Meldung öffnet sie.
@modal-aufgabe 315,268,612,60 | Öffne eine Aufgabe und lies den **nächsten Schritt**. Damit fängst du an.
result: Du weißt, womit du anfängst.
tip: Du suchst etwas Bestimmtes? Tippe Titel, Kunde oder Nummer in das **Suchfeld** oben links.
stuck: „Meine Aufgaben“ ist leer | Dir ist noch nichts zugewiesen, oder dein Konto ist mit keinem Mitarbeiter verknüpft. Das richtet dein Admin ein.
stuck: Eine Aufgabe ist verschwunden | Sie ist erledigt oder zurückgestellt. Setz oben den passenden Haken, um sie einzublenden.
more: Meine Aufgaben | user-handbuch/meine-aufgaben
more: Glocke | user-handbuch/glocke-meldungen
#### kalender | Kalender
goal: Du siehst deine Woche, planst Aufgaben auf Tage und trägst Abwesenheiten ein.
who: Alle
@kalender-woche 794,60,86,30 | Wähle in „Meine Aufgaben“ oben **Kalender**.
@kalender-woche 90,372,864,130 | Du siehst je Tag, **woran du wie viele Stunden** arbeiten sollst.
@kalender-woche 203,210,1028,119 | Zieh eine Aufgabe auf einen Tag. Dieser Tag ist dann ihre **neue Frist**.
@kalender-woche 1090,61,123,27 | Urlaub, krank oder Schulung? Klick auf **Abwesenheit**.
@abwesenheit-melden 22,22,262,398 | Wähle **Art und Zeitraum**, auch halbe Tage gehen. Rechts steht, welche Aufgaben betroffen sind.
@abwesenheit-melden 740,390,186,34 | Klick auf **Abwesenheit speichern**. Sie gilt sofort, eine Freigabe gibt es nicht.
result: Deine Woche ist geplant, und niemand verplant dich, wenn du nicht da bist.
tip: Deine Termine aus dem Büro-Kalender kannst du einblenden: in den Benutzereinstellungen unter **Kalender verbinden**.
stuck: Eine Aufgabe lässt sich nicht auf den Tag legen | Vergangene Tage gehen nicht. Oder sie wartet auf eine andere Aufgabe, die später fertig wird.
stuck: Die Stunden je Tag passen nicht mehr | Klick auf **Planung neu berechnen**.
more: Kalender in „Meine Aufgaben“ | user-handbuch/kalender-in-meine-aufgaben
more: Abwesenheit melden | user-handbuch/abwesenheit-melden
#### zeit | Zeit erfassen
goal: Deine Arbeitszeit steht an der richtigen Aufgabe.
who: Alle, die an Aufgaben arbeiten
@modal-aufgabe 689,19,123,30 | Öffne die Aufgabe und klick oben auf **Zeiterfassung**.
@zeit-buchen 14,428,278,68 | Trag unter **Dauer** die Stunden ein, zum Beispiel 1,5. Von und Bis kannst du dann leer lassen.
@zeit-buchen 315,74,612,72 | Schreib in **Leistungstext** kurz auf, was du gemacht hast.
@zeit-buchen 14,182,278,68 | Prüfe die **Leistungsart**. Meist passt die Vorgabe.
@zeit-buchen 822,462,104,38 | Klick auf **Speichern**.
result: Die Stunden stehen in der Liste darunter und zählen sofort im Soll/Ist-Vergleich des Projekts.
tip: **Speichern mit KI-Text** formuliert deine Stichworte aus.
stuck: „Speichern“ ist gesperrt | Das Budget der Aufgabe ist noch nicht freigegeben. Sprich die Projektleitung an.
stuck: Das Programm verlangt eine Begründung | Mit dieser Buchung wird das Budget überschritten. Schreib kurz auf, warum.
stuck: Der Monat ist gesperrt | Dein Admin hat ihn für neue Buchungen geschlossen. Frag dort nach.
more: Zeiterfassung im Handbuch | user-handbuch/6-zeiterfassung
#### umplanen | Umplanen
goal: Die Planung stimmt wieder, wenn etwas dazwischenkommt oder du auf jemanden wartest.
who: Alle, für ihre eigenen Aufgaben
@board-uebersicht 1008,325,105,22 | Du brauchst mehr Zeit? **+1W** auf der Kachel schiebt die Frist um eine Woche.
@aufgabe-budget 14,266,278,146 | Für ein anderes Datum öffne die Aufgabe und ändere **Fällig bis**.
@modal-aufgabe 318,606,190,32 | Du wartest auf eine Antwort? Setz den Haken **Wartet auf Rückmeldung**.
@aufgaben-status 344,312,106,28 | Es geht länger nicht weiter? Stell den Status auf **Zurückgestellt**. Die Aufgabe zählt dann nicht mehr zur Auslastung.
@aufgabe-budget 14,22,278,68 | Jemand anderes soll übernehmen? Wähle die Person unter **Zugewiesen an**.
result: Der Plan zeigt wieder, was wirklich geht. Bei einer Übergabe bekommt die neue Person eine Meldung.
tip: Schreib in die **Notizen**, warum sich etwas verschiebt. Das spart Rückfragen.
stuck: Die neue Frist wird nicht gespeichert | Die Aufgabe hängt an einem Vorgänger, der später fertig wird. Die Meldung nennt den frühesten Termin.
stuck: Die gewünschte Person steht nicht zur Wahl | Dir fehlt das Recht, ihr Aufgaben zuzuweisen. Frag die Projektleitung.
more: Auswirkungen beim Speichern | user-handbuch/auswirkungen-beim-speichern
more: Aufgaben verketten | user-handbuch/aufgaben-verketten-vorgänger-und-nachfolger
#### erledigen | Erledigen
goal: Fertige Aufgaben verschwinden vom Board, und wer darauf wartet, erfährt es.
who: Alle, die an Aufgaben arbeiten
@modal-aufgabe 689,19,123,30 | Prüfe zuerst, ob deine **Zeiten** vollständig gebucht sind.
@board-uebersicht 1112,324,28,24 | Klick auf den **grünen Haken** auf der Kachel.
@aufgaben-status 344,285,70,26 | In „Meine Aufgaben“ klickst du auf den Status und wählst **Erledigt**.
@aufgabe-verkettung 306,84,298,86 | Wartet eine andere Aufgabe auf deine, bekommt die zuständige Person die Meldung **Startbereit**.
result: Die Aufgabe ist vom Board und zählt nicht mehr zur Auslastung.
tip: Nur ein Teil ist fertig? Klick beim nächsten Schritt auf **Erledigt** und trag ein, was als Nächstes kommt.
stuck: Das Programm fragt nach offenen Vorgängern | Eine Aufgabe, auf die deine wartet, ist noch offen. Du kannst trotzdem fortfahren.
stuck: Versehentlich erledigt | Blende in „Meine Aufgaben“ die **Erledigten** ein und setz den Status zurück.
more: Meine Aufgaben | user-handbuch/meine-aufgaben
more: Aufgaben verketten | user-handbuch/aufgaben-verketten-vorgänger-und-nachfolger
### Auswerten | Projektleitung
#### status | Status
goal: Du kannst jederzeit sagen, wie ein Projekt steht.
who: Projektleitung
@projektseite 14,143,240,56 | Öffne die Projektseite. Oben steht, ob das Projekt **im Plan** liegt, und wenn nicht, warum.
@projektseite 14,203,1320,190 | Die Felder darunter zeigen **Budget, gebuchte Zeit und offene Aufgaben**.
@projektplan 8,134,1000,34 | Im Reiter **Plan** siehst du, wie weit das Projekt ist und wie weit es sein sollte.
@board-menu 163,264,150,28 | Für den Bericht öffne **☰ → KI-Wochenbriefing** und klick auf **Neu erzeugen**.
result: Du hast den Stand in Zahlen und einen Text, den du kopieren und weitergeben kannst.
tip: Leitest du aktive Projekte, enthält dein Wochenbriefing einen eigenen Abschnitt dazu. Du kannst es auch jede Woche automatisch erstellen lassen.
stuck: Das Projekt steht auf „Beobachten“ | Der Grund steht direkt darunter, meist sind es überfällige Aufgaben. Klär sie oder plane sie um.
stuck: Der Fortschritt wirkt zu niedrig | Oft sind Aufgaben fertig, aber noch nicht auf Erledigt gesetzt.
more: Projektseite | user-handbuch/projektseite
more: KI-Wochenbriefing | user-handbuch/ki-wochenbriefing
more: Risikostufen und Projektfortschritt | user-handbuch/risikostufen-und-projektfortschritt
#### sollist | Soll/Ist
goal: Du siehst, wo mehr oder weniger Zeit gebraucht wurde als geplant.
who: Projektleitung
@sollist 378,142,610,98 | Öffne auf der Projektseite den Reiter **Zeiten**. Soll sind die geschätzten Stunden, Ist die gebuchten.
@sollist 226,364,915,320 | Darunter siehst du dasselbe je **Meilenstein und Aufgabe**. Rot heißt: mehr gebucht als geschätzt. Klick auf eine Aufgabe, um ihre einzelnen Buchungen zu sehen.
@sollist 792,50,336,38 | Mit **Von** und **Bis** grenzt du den Zeitraum ein.
@sollist 1134,50,122,38 | Über **Excel-Export** bekommst du alles als Tabelle, samt jeder Buchung.
@zeitauswertung 20,72,546,58 | Alle Projekte eines Monats? Die findest du unter **☰ → Zeitauswertung**.
result: Du weißt, wo Stunden fehlen und wo noch welche übrig sind.
tip: Schau nicht nur auf das Ist. Die **Prognose** rechnet den Rest mit ein und zeigt früher, ob es knapp wird.
stuck: Die Ist-Stunden sind zu niedrig | Jemand hat noch nicht gebucht, oder der Zeitraum ist zu eng gewählt.
stuck: Eine Aufgabe läuft über das Budget | Sprich mit der Person und kläre, ob das Budget erhöht werden muss.
more: Soll/Ist-Vergleich | user-handbuch/sollist-vergleich
more: Zeitauswertung | user-handbuch/zeitauswertung-monatsauswertung
#### ueberblick | Überblick
goal: Du erkennst früh, welches Projekt Aufmerksamkeit braucht.
who: Alle mit dem Recht für das Portfolio
@portfolio-projekt 1009,8,98,32 | Klick oben auf **Portfolio**.
@portfolio-projekt 385,172,540,76 | Schau zuerst auf **kritische Aufgaben und Projekte in Rot und Gelb**. Ein Klick filtert die Liste.
@portfolio-projekt 19,382,824,275 | Die Liste zeigt alle offenen Projekte, die **gefährdeten zuerst**.
@portfolio-projekt 861,266,430,574 | Klick auf ein Projekt. Rechts stehen seine Aufgaben und **was daran hakt**.
result: Du weißt, um welches Projekt du dich zuerst kümmern musst.
tip: Für die Besprechung liefert **Excel** oben rechts denselben Stand als Datei.
stuck: Das Symbol fehlt oben im Kopf | Das Portfolio muss dein Admin für dich freischalten.
stuck: Ein Projekt fehlt | Pausierte und abgeschlossene Projekte erscheinen hier nicht.
more: Portfolio | user-handbuch/portfolio
more: Risikostufen und Projektfortschritt | user-handbuch/risikostufen-und-projektfortschritt
#### abschliessen | Abschließen
goal: Das Projekt ist abgeschlossen und bleibt im Archiv auffindbar.
who: Projektleitung mit dem Recht, Stammdaten zu pflegen
@sollist 378,142,610,204 | Prüfe im Reiter **Zeiten**, ob alle Stunden gebucht sind.
@stammdaten-projekte 318,184,230,60 | Öffne **☰ → Stammdaten → Projekte** und stell den **Projektstatus** auf **Abgeschlossen**.
@projekt-abschliessen 14,95,578,136 | Sind noch Aufgaben offen, zeigt das Programm sie dir.
@projekt-abschliessen 226,252,362,36 | Entscheide, ob sie als **erledigt** gelten oder **zurückgestellt** werden.
@archiv 18,72,496,40 | Erledigte Aufgaben findest du später unter **☰ → Archiv** wieder.
result: Das Projekt ist abgeschlossen. Seine erledigten Aufgaben wandern nach acht Wochen von selbst ins Archiv.
tip: Pausiert ein Projekt nur, wähle **Pausiert** statt Abgeschlossen. Beim Fortsetzen kommen die Aufgaben mit ihrem alten Status zurück.
stuck: Zu früh abgeschlossen | Stell den Projektstatus wieder auf **Aktiv**.
stuck: Du findest eine alte Aufgabe nicht | Such im Archiv. Von dort holst du sie mit **Wiederherstellen** zurück aufs Board.
more: Projekte und Phasen | user-handbuch/projekte-und-phasen
more: Archiv | user-handbuch/archiv

## nach | Nach und nach mehr
Du musst nicht alles auf einmal lernen. Geh zum Beispiel so vor. Nichts davon ist Pflicht.
### Tag 1
- Rundblick ansehen | #board
- Deine Aufgaben finden | #finden
- Zeit erfassen | #zeit
- Eine Aufgabe erledigen | #erledigen
### Woche 1
- Im Kalender planen | #kalender
- Urlaub oder Krankheit melden | user-handbuch/abwesenheit-melden
- Meldungen in der Glocke lesen | user-handbuch/glocke-meldungen
### Später
- Mit Strg + K schnell suchen | user-handbuch/befehlspalette
- Tastenkürzel nutzen | user-handbuch/tastenkürzel--legende
- Wochenbriefing der KI lesen | user-handbuch/ki-wochenbriefing

## ueben | In Ruhe ausprobieren
Leg eine eigene Aufgabe an, zum Beispiel „Übung“ mit deinem Namen, und weise sie dir selbst zu. Ändere daran, was du willst. Danach löschst du sie wieder. Fehlt dir der Knopf dafür, erledigt das dein Admin.

## admin | Für Admins: einrichten
In dieser Reihenfolge richtest du das Programm ein, jeder Schritt baut auf dem vorigen auf. Alle Bereiche findest du im Konto-Menü unter Admin-Bereich.
- Anmelden | Melde dich mit dem Startpasswort an und setz ein eigenes. Wähle danach die Sprache. | /admin#users | user-handbuch/1-anmeldung--erststart
- KI verbinden (optional) | Trag Anbieter und Schlüssel ein und teste die Verbindung. Ohne KI verteilt ihr die Aufgaben von Hand. | /admin#ai | ki-funktionen/1-ki-ein--oder-ausschalten-provider
- Mitarbeiter und Teams | Leg für jede Person einen Mitarbeiter mit Wochenstunden und Fähigkeiten an. Daraus entstehen die Spalten auf dem Board. | /admin#employees | admin-handbuch/2-mitarbeiter
- Vorlagen | Pass die Meilensteine der Projektvorlage an eure Projekte an. | /admin#projects | admin-handbuch/karte-projektvorlagen
- Benutzer und Rechte | Leg die Konten an, verknüpfe jedes mit einem Mitarbeiter und leg fest, wer was sehen und ändern darf. | /admin#users | admin-handbuch/sichtbarkeit-und-rechte
- Datensicherung | Prüf, ob die nächtliche Sicherung läuft, und richte eine Kopie an einem zweiten Ort ein. | /admin#backup | admin-handbuch/13-datensicherung--datenbank
- Schnittstellen | Verbinde bei Bedarf ERP, HubSpot oder Outlook. Das hat Zeit, bis der Alltag läuft. | /admin#hubspot | admin-handbuch/9-schnittstellen

## einladen | Bevor du jemanden einlädst
Vier Dinge, damit der erste Tag gelingt:
- Konto mit Mitarbeiter verknüpft | Sonst bleibt „Meine Aufgaben“ leer.
- Rechte gesetzt | Die Person sieht, was sie braucht, und nicht mehr.
- Erste Aufgabe zugewiesen | So gibt es nach dem Anmelden gleich etwas zu sehen.
- Ansprechpartner genannt | Jemand im Haus, den man fragen kann.

## mail | Begrüßungsmail zum Kopieren
Ersetz die Angaben in eckigen Klammern. Das Startpasswort gibst du besser getrennt weiter.
> Betreff: Dein Zugang zu Plan and Dispatch AI
>
> Hallo [Vorname],
>
> wir planen unsere Aufgaben und Projekte ab sofort mit Plan and Dispatch AI. Dort siehst du, was ansteht, und erfasst deine Zeit.
>
> Adresse: [Adresse des Programms]
> Benutzername: [Benutzername]
> Dein Startpasswort bekommst du getrennt von mir.
>
> Nimm dir nach dem Anmelden drei Minuten für den Rundblick: oben rechts auf deine Initialen klicken, dann auf „So funktioniert’s“. Deine erste Aufgabe liegt schon bereit.
>
> Bei Fragen hilft dir [Ansprechpartner].
>
> Viele Grüße
> [Dein Name]
