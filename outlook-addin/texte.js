/* Alle sichtbaren Texte des Aufgabenbereichs an einer Stelle — Deutsch und Englisch.
 *
 * Sprachwahl: die Anzeigesprache von Outlook entscheidet. Ist sie Deutsch, läuft das
 * Add-in auf Deutsch, sonst auf Englisch (Englisch ist damit auch die Rückfallebene für
 * jede Sprache, die hier nicht steht). Eine dritte Sprache ist ein weiteres Objekt unter
 * TEXTE plus eine Zeile in `sprache()` — keine Änderung am übrigen Code.
 *
 * Ton: Deutsch ohne Sie-Form (neutrale Ansprache wie im Board); Englisch in der
 * Wortwahl des Boards („Sign in", „Log out", „Inbox", „Customer" — static/i18n.js im
 * Dispatcher-Repo).
 *
 * Fehlermeldungen des Servers werden hier NICHT gedoppelt: sie kommen fertig formuliert
 * aus der API und gehen im deutschen Betrieb unverändert durch. Nur für die englische
 * Oberfläche liegt unten eine Übersetzungstabelle — siehe SERVER_EN.
 */
(function (global) {
  'use strict';

  var TEXTE = {
    de: {
      // Kopfzeile
      'app.name': 'Plan and Dispatch AI',

      // Anmeldemaske
      'login.titel': 'Anmelden',
      'login.hinweis': 'Zugangsdaten wie im Dispatcher-Board. Die Anmeldung gilt, bis das ' +
                       'Add-in 90 Tage nicht benutzt oder das Passwort geändert wurde.',
      'login.benutzer': 'Benutzername',
      'login.passwort': 'Passwort',
      'login.senden': 'Anmelden',
      'login.laeuft': 'Anmeldung läuft …',
      'login.fehlt': 'Bitte Benutzername und Passwort eingeben.',

      // Bereit-Ansicht
      'bereit.angemeldetAls': 'Angemeldet als',
      'bereit.abmelden': 'Abmelden',
      'bereit.fuerMich': 'Aufgabe für mich anlegen',
      'bereit.eingang': 'Aufgabe im Eingang anlegen',
      'bereit.keinMitarbeiter': 'Dem Benutzer ist kein Mitarbeiter zugeordnet — nachzutragen im ' +
                               'Admin-Bereich des Dispatchers. Bis dahin funktioniert nur der Eingang.',
      'bereit.deaktiviert': 'Die Outlook-Schnittstelle ist im Dispatcher abgeschaltet (Admin-Bereich ' +
                            '→ Schnittstellen). Aufgaben lassen sich erst nach dem Einschalten anlegen.',
      'bereit.laeuft': 'Aufgabe wird angelegt …',
      'bereit.haengtAn': 'E-Mail wird angehängt …',

      // Vorabprüfung (was der Dispatcher über die Mail schon weiß)
      'status.schonAufgabe': 'Diese E-Mail ist schon eine Aufgabe',
      'status.schonAngehaengt': 'Diese E-Mail hängt schon an einer Aufgabe',
      'status.bezugTicket': 'Gehört vermutlich zu dieser Aufgabe (Ticketnummer)',
      'status.bezugVerlauf': 'Gehört vermutlich zu dieser Aufgabe (gleicher Mail-Verlauf)',
      'status.fremd': 'Liegt bei einem Team, das du nicht siehst.',
      'status.anhaengen': 'Als Kommentar anhängen',
      'status.trotzdemNeu': 'Oder unten trotzdem eine neue Aufgabe anlegen.',
      'status.kunde': 'Kunde:',
      'status.keinKunde': 'Kein Kunde erkannt — nach dem Anlegen im Board zuordnen.',
      'weg.domain': 'gepflegte Domain',
      'weg.number': 'Kundennummer im Text',
      'weg.text': 'Kundenname im Text',
      'weg.heuristic': 'Name ähnelt der Domain',
      'weg.ticket': 'aus der Aufgabe',
      'quelle.weitergeleitet': ', Originalabsender der Weiterleitung',
      'quelle.empfaenger': ', Empfänger',
      'link.board': 'Im Board öffnen ↗',

      // Bestätigung
      'ok.titel': 'Aufgabe angelegt',
      'ok.dublette': 'Diese E-Mail wurde bereits übertragen',
      'ok.angehaengt': 'E-Mail angehängt',
      'ok.wiederGeoeffnet': 'Die Aufgabe war erledigt und ist wieder geöffnet.',
      'ok.ausArchiv': 'Die Aufgabe war archiviert und ist zurück im Board.',
      'ok.kundeLaeuft': 'Der Kunde wird noch per KI ermittelt — in ein paar Sekunden im Board.',
      'ok.status': 'Status',
      'ok.spalte': 'Spalte',
      'ok.kunde': 'Kunde',
      'ok.ticket': 'Ticket',
      'ok.eingang': 'Eingang',
      'ok.keinKunde': 'Kein Kunde erkannt — im Board zuordnen. Der Dispatcher merkt sich die ' +
                      'Absender-Domain dann für das nächste Mal.',
      'ok.kategorieFehlt': 'Die Kategorie „Dispatcher" konnte nicht gesetzt werden — die Aufgabe ' +
                           'ist trotzdem angelegt.',

      // Fehler und Randfälle
      'fehler.netz': 'Der Server ist nicht erreichbar. Netzverbindung und Server-URL prüfen — der ' +
                     'Server braucht außerdem ein gültiges Zertifikat, selbstsignierte lehnt ' +
                     'Outlook ab.',
      'fehler.unbekannt': 'Unerwartete Antwort vom Server',
      'fehler.keineMail': 'Dieser Aufgabenbereich funktioniert nur bei geöffneten E-Mails — nicht ' +
                          'bei Terminen oder beim Verfassen.',
      'fehler.keineId': 'Die E-Mail hat keine Message-ID — sie lässt sich nicht übertragen. Das ' +
                        'kommt bei Entwürfen und bei Elementen vor, die nicht per Mail kamen.',
      'fehler.keinText': 'Der Text der E-Mail konnte nicht gelesen werden.',
      'fehler.nurOutlook': 'Dieser Aufgabenbereich läuft nur als Add-in in Outlook.'
    },

    en: {
      // Header
      'app.name': 'Plan and Dispatch AI',

      // Sign-in form
      'login.titel': 'Sign in',
      'login.hinweis': 'Same credentials as the Dispatcher board. The sign-in stays valid ' +
                       'until the add-in is unused for 90 days or the password is changed.',
      'login.benutzer': 'Username',
      'login.passwort': 'Password',
      'login.senden': 'Sign in',
      'login.laeuft': 'Signing in …',
      'login.fehlt': 'Please enter username and password.',

      // Ready view
      'bereit.angemeldetAls': 'Signed in as',
      'bereit.abmelden': 'Log out',
      'bereit.fuerMich': 'Create task for me',
      'bereit.eingang': 'Create task in inbox',
      'bereit.keinMitarbeiter': 'No employee is assigned to this user — add one in the Dispatcher ' +
                               'admin area. Until then only the inbox works.',
      'bereit.deaktiviert': 'The Outlook interface is switched off in the Dispatcher (admin area ' +
                            '→ Interfaces). Tasks can only be created once it is on.',
      'bereit.laeuft': 'Creating task …',
      'bereit.haengtAn': 'Attaching email …',

      // Pre-check (what the Dispatcher already knows about the mail)
      'status.schonAufgabe': 'This email is already a task',
      'status.schonAngehaengt': 'This email is already attached to a task',
      'status.bezugTicket': 'Probably belongs to this task (ticket number)',
      'status.bezugVerlauf': 'Probably belongs to this task (same mail thread)',
      'status.fremd': 'Belongs to a team you cannot see.',
      'status.anhaengen': 'Attach as comment',
      'status.trotzdemNeu': 'Or create a new task below anyway.',
      'status.kunde': 'Customer:',
      'status.keinKunde': 'No customer recognized — assign one on the board after creating.',
      'weg.domain': 'maintained domain',
      'weg.number': 'customer number in text',
      'weg.text': 'customer name in text',
      'weg.heuristic': 'name resembles domain',
      'weg.ticket': 'from the task',
      'quelle.weitergeleitet': ', original sender of the forward',
      'quelle.empfaenger': ', recipient',
      'link.board': 'Open in board ↗',

      // Confirmation
      'ok.titel': 'Task created',
      'ok.dublette': 'This email has already been transferred',
      'ok.angehaengt': 'Email attached',
      'ok.wiederGeoeffnet': 'The task was done and has been reopened.',
      'ok.ausArchiv': 'The task was archived and is back on the board.',
      'ok.kundeLaeuft': 'The customer is still being determined by AI — on the board in a few seconds.',
      'ok.status': 'Status',
      'ok.spalte': 'Column',
      'ok.kunde': 'Customer',
      'ok.ticket': 'Ticket',
      'ok.eingang': 'Inbox',
      'ok.keinKunde': 'No customer recognized — assign one on the board. The Dispatcher then ' +
                      'remembers the sender domain for next time.',
      'ok.kategorieFehlt': 'The category “Dispatcher” could not be set — the task was created ' +
                           'anyway.',

      // Errors and edge cases
      'fehler.netz': 'The server cannot be reached. Check the network connection and the server ' +
                     'URL — the server also needs a valid certificate, Outlook rejects ' +
                     'self-signed ones.',
      'fehler.unbekannt': 'Unexpected response from the server',
      'fehler.keineMail': 'This task pane only works on opened emails — not on appointments and ' +
                          'not while composing.',
      'fehler.keineId': 'This email has no message ID — it cannot be transferred. That happens ' +
                        'with drafts and with items that did not arrive by email.',
      'fehler.keinText': 'The text of the email could not be read.',
      'fehler.nurOutlook': 'This task pane only runs as an add-in inside Outlook.'
    }
  };

  /* Die Meldungen des Dispatchers sind serverseitig fest auf Deutsch (outlook.py,
   * auth.py) — die Serverseite wird für dieses Add-in nicht mehr geändert. Für die
   * englische Oberfläche werden sie deshalb hier übersetzt. Der Abgleich läuft über
   * einen kennzeichnenden Anfang; passt kein Muster (geänderte Serverfassung, neue
   * Meldung), bleibt der deutsche Originaltext stehen — lieber verständlich in der
   * falschen Sprache als falsch übersetzt.
   *
   * $1 im Ersatztext übernimmt die erste Fundstelle (Wartezeit, Mitarbeitername).
   */
  var SERVER_EN = [
    [/^Die Outlook-Schnittstelle ist deaktiviert/,
     'The Outlook interface is switched off (admin area → Interfaces).'],
    [/^Zu viele Fehlversuche\D+(\d+) Sekunden/,
     'Too many failed attempts — please wait $1 seconds.'],
    [/^Benutzername oder Passwort falsch/,
     'Incorrect username or password.'],
    [/^Bitte zuerst im Browser anmelden/,
     'Please sign in through the browser first and change the password.'],
    [/^Nicht angemeldet/,
     'Not signed in — please sign in again in the add-in.'],
    [/^Ungültiges oder fehlendes JSON/,
     'Invalid or missing JSON.'],
    [/^message_id fehlt/,
     'message_id is missing.'],
    [/^assign muss/,
     'assign must be ‘me’ or ‘inbox’.'],
    [/^Anmeldung abgelaufen/,
     'Sign-in expired — please sign in again in the add-in.'],
    [/^Die E-Mail ist zu groß/,
     'The email is too large (max. 2 MB).'],
    [/^Die E-Mail wird gerade schon übernommen/,
     'The email is already being transferred.'],
    [/^Aufgabe nicht gefunden/,
     'Task not found.'],
    [/^(\w+) muss ein Text sein/,
     '$1 must be text.'],
    [/^(\w+) muss eine Liste von Adressen sein/,
     '$1 must be a list of addresses.'],
    // „Ihrem" bis Dispatcher 2.134, „Deinem" ab 2.135
    [/^(?:Ihrem|Deinem) Benutzer ist kein Mitarbeiter zugeordnet/,
     'No employee is assigned to your user — add one in the admin area, or put the task in ' +
     'the inbox.'],
    // Anführungszeichen als . gefasst: der Server setzt typografische, die sich ändern können.
    [/^Der zugeordnete Mitarbeiter .(.+?). existiert nicht mehr/,
     'The assigned employee “$1” no longer exists — please check the admin area.']
  ];

  var erkannt = null;

  /** Anzeigesprache von Outlook, z.B. "de-DE". Vor Office.onReady noch leer. */
  function outlookSprache() {
    try {
      return (typeof Office !== 'undefined' && Office.context &&
              Office.context.displayLanguage) || '';
    } catch (e) {
      return '';
    }
  }

  /** Nur für Entwicklung und Vorschau: ?lang=de|en übersteuert die Erkennung. */
  function vorgabe() {
    var treffer = global.location && global.location.search.match(/[?&]lang=([A-Za-z-]+)/);
    return treffer ? treffer[1] : '';
  }

  /** Deutsch nur bei deutschem Outlook (de, de-DE, de-AT, de-CH …), sonst Englisch. */
  function sprache() {
    if (erkannt) { return erkannt; }
    var roh = vorgabe() || outlookSprache();
    // Außerhalb von Outlook (Vorschau im Browser) entscheidet die Browsersprache.
    // Nicht merken, solange nur sie vorlag — Office.onReady kann noch nachliefern.
    if (!roh) { return /^de\b|^de-/i.test(global.navigator.language || '') ? 'de' : 'en'; }
    erkannt = /^de\b|^de-/i.test(roh) ? 'de' : 'en';
    return erkannt;
  }

  /** Ein sichtbarer Text in der aktiven Sprache. Unbekannter Schlüssel bleibt stehen. */
  global.t = function (schluessel) {
    var tabelle = TEXTE[sprache()] || TEXTE.en;
    if (tabelle[schluessel] !== undefined) { return tabelle[schluessel]; }
    return TEXTE.en[schluessel] !== undefined ? TEXTE.en[schluessel] : schluessel;
  };

  /** Meldung des Servers, im deutschen Betrieb unverändert. */
  global.tServer = function (nachricht) {
    if (!nachricht || sprache() === 'de') { return nachricht || ''; }
    for (var i = 0; i < SERVER_EN.length; i++) {
      var treffer = nachricht.match(SERVER_EN[i][0]);
      if (treffer) {
        return SERVER_EN[i][1].replace(/\$(\d)/g, function (_, n) { return treffer[+n] || ''; });
      }
    }
    return nachricht;
  };

  global.tSprache = sprache;
})(window);
