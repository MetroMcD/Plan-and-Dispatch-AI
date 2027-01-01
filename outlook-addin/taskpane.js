/* Aufgabenbereich des Outlook-Add-ins für Plan and Dispatch AI.
 *
 * Ablauf: beim Start prüfen, ob ein gespeichertes Token noch gilt (GET /api/outlook/me);
 * danach entweder Anmeldemaske oder die Bereit-Ansicht. Dort fragt das Add-in zuerst,
 * was der Dispatcher über die Mail schon weiß (POST /api/outlook/lookup): ist sie schon
 * eine Aufgabe, gehört sie zu einer (Ticketnummer/Verlauf), welcher Kunde würde erkannt.
 * Ein Klick überträgt die Mail als neue Aufgabe oder hängt sie als Kommentar an die
 * gefundene Aufgabe (POST /api/outlook/email), setzt die Outlook-Kategorie „Dispatcher"
 * und zeigt die Bestätigung mit einem Link ins Board.
 *
 * Serververtrag: OUTLOOK_API.md · Anforderungen: OUTLOOK_ADDIN_REQUIREMENTS.md
 *
 * Bewusste Festlegungen:
 * - Bearer-Token statt Cookie — im eingebetteten Outlook-Rahmen werden Cookies mit
 *   SameSite=Lax nicht mitgeschickt.
 * - Der Aufgabenbereich wird vom Dispatcher selbst ausgeliefert (Selbst-Hosting): der
 *   Server ist IMMER die eigene Herkunft, same origin ⇒ kein CORS. Seit v1.3.0 gibt es
 *   kein Server-Feld mehr — der Dispatcher hat kein CORS, ein anderer Server konnte nie
 *   funktionieren, und das Feld hätte das Passwort an eine beliebige Adresse geschickt.
 *   Eine in älteren Fassungen gespeicherte URL wird ignoriert (Adresswechsel!).
 * - Der Mailtext geht roh durch: keine Signatur-/Zitatentfernung, kein Kürzen. Der
 *   Server kappt bei 300 (Betreff) bzw. 20000 Zeichen (Text).
 * - Kein alert()/confirm() — Dialoge blockieren den eingebetteten Rahmen.
 * - Zweisprachig: die Anzeigesprache von Outlook entscheidet, Deutsch bei deutschem
 *   Outlook, sonst Englisch. Kein sichtbarer Text steht hier, alles in texte.js.
 */
(function () {
  'use strict';

  var SPEICHER_SCHLUESSEL = 'pnd';
  var KATEGORIE = 'Dispatcher';
  // Ohne Outlook-Host bleibt Office.onReady stumm — nach dieser Frist erscheint der
  // Hinweis, dass der Aufgabenbereich nur als Add-in läuft.
  var START_FRIST_MS = 4000;
  var VORSCHAU = /[?&]preview=1(?:&|$)/.test(window.location.search);
  var VERSION = '1.3.0';

  var zustand = {
    token:        '',
    username:     '',
    employeeName: '',
    hasEmployee:  false
  };
  var beschaeftigt = false;
  var mailCache = null;        // Maildaten der geöffneten Mail (einmal lesen, zweimal nutzen)
  var bezug = null;            // Aufgabe, an die „Als Kommentar anhängen" hängt
  var gestartet = false;
  var speicherErsatz = null;   // nur Vorschau/Notfall: Office-Speicher nicht verfügbar

  function el(id) { return document.getElementById(id); }

  // ── Office-Hilfen ───────────────────────────────────────────────────────────

  function officeDa() {
    return typeof Office !== 'undefined' && Office.context && Office.context.mailbox;
  }

  /** Wandelt eine Office.js-Callback-API in ein Promise. */
  function warte(fn, kontext, argumente) {
    return new Promise(function (erfuellen, ablehnen) {
      var args = (argumente || []).concat([function (ergebnis) {
        if (ergebnis.status === Office.AsyncResultStatus.Succeeded) {
          erfuellen(ergebnis.value);
        } else {
          ablehnen(ergebnis.error || new Error('Office-Aufruf fehlgeschlagen'));
        }
      }]);
      fn.apply(kontext, args);
    });
  }

  // ── Speicher (roamingSettings: gilt für das Postfach, also auf allen Geräten) ─

  function speicherLesen() {
    if (officeDa() && Office.context.roamingSettings) {
      return Office.context.roamingSettings.get(SPEICHER_SCHLUESSEL) || {};
    }
    return speicherErsatz || {};
  }

  function speicherSchreiben(werte) {
    if (officeDa() && Office.context.roamingSettings) {
      Office.context.roamingSettings.set(SPEICHER_SCHLUESSEL, werte);
      return warte(Office.context.roamingSettings.saveAsync,
                   Office.context.roamingSettings).catch(function () { /* nicht kritisch */ });
    }
    speicherErsatz = werte;
    return Promise.resolve();
  }

  function zustandSichern() {
    return speicherSchreiben({
      token:        zustand.token,
      username:     zustand.username,
      employeeName: zustand.employeeName,
      hasEmployee:  zustand.hasEmployee
    });
  }

  function abmeldenLokal() {
    zustand.token = '';
    zustand.username = '';
    zustand.employeeName = '';
    zustand.hasEmployee = false;
    return zustandSichern();
  }

  // ── Server ──────────────────────────────────────────────────────────────────

  function basis() {
    return window.location.origin.replace(/\/+$/, '');
  }

  /** Ein Aufruf an /api/outlook/*. Wirft {status, nachricht, netz}. Die Meldungen des
   *  Servers sind endbenutzertauglich formuliert und gehen im deutschen Betrieb
   *  unverändert durch; für die englische Oberfläche übersetzt tServer() sie (texte.js). */
  function api(pfad, optionen) {
    optionen = optionen || {};
    var kopf = { 'Accept': 'application/json' };
    if (optionen.body) { kopf['Content-Type'] = 'application/json'; }
    if (optionen.mitToken !== false && zustand.token) {
      kopf['Authorization'] = 'Bearer ' + zustand.token;
    }
    return fetch(basis() + pfad, {
      method:      optionen.method || 'GET',
      headers:     kopf,
      body:        optionen.body ? JSON.stringify(optionen.body) : undefined,
      credentials: 'omit',
      cache:       'no-store'
    }).catch(function () {
      // fetch scheitert ohne Statuscode: kein Netz, falsche URL, abgelehntes Zertifikat
      throw { netz: true, nachricht: t('fehler.netz') };
    }).then(function (antwort) {
      return antwort.text().then(function (roh) {
        var daten = {};
        try { daten = roh ? JSON.parse(roh) : {}; } catch (e) { daten = {}; }
        if (!antwort.ok) {
          throw {
            status:    antwort.status,
            nachricht: tServer(daten.error) ||
                       (t('fehler.unbekannt') + ' (HTTP ' + antwort.status + ')')
          };
        }
        return daten;
      });
    });
  }

  /** Gerätebezeichnung für die Geräteliste im Admin-Bereich, max. 100 Zeichen. */
  function geraetename() {
    var teile = ['Outlook'];
    try {
      var plattform = (Office.context.diagnostics && Office.context.diagnostics.platform) || '';
      var namen = { OfficeOnline: 'Web', PC: 'Windows', Mac: 'Mac', iOS: 'iOS', Android: 'Android' };
      if (namen[plattform]) { teile.push(namen[plattform]); }
      if (plattform === 'OfficeOnline') {
        var ua = navigator.userAgent;
        var browser = /Edg\//.test(ua) ? 'Edge'
                    : /Firefox\//.test(ua) ? 'Firefox'
                    : /Chrome\//.test(ua) ? 'Chrome'
                    : /Safari\//.test(ua) ? 'Safari' : '';
        if (browser) { teile.push(browser); }
      }
    } catch (e) { /* Fallback bleibt "Outlook" */ }
    return teile.join(' – ').slice(0, 100);
  }

  // ── Ansichten ───────────────────────────────────────────────────────────────

  var ANSICHTEN = ['view-start', 'view-login', 'view-bereit', 'view-hinweis'];

  function zeige(welche) {
    ANSICHTEN.forEach(function (id) { el(id).hidden = (id !== welche); });
  }

  function meldung(knoten, text) {
    knoten.textContent = text || '';
    knoten.hidden = !text;
  }

  function hinweisAnsicht(text) {
    meldung(el('hinweis-text'), text);
    zeige('view-hinweis');
  }

  function texteSetzen() {
    // Erst hier steht die Sprache fest: davor hat Office.onReady noch nicht geantwortet.
    document.documentElement.lang    = tSprache();
    el('login-titel').textContent    = t('login.titel');
    el('login-hinweis').textContent  = t('login.hinweis');
    el('label-benutzer').textContent = t('login.benutzer');
    el('label-passwort').textContent = t('login.passwort');
    el('btn-login').textContent      = t('login.senden');
    el('btn-logout').textContent     = t('bereit.abmelden');
    el('btn-mir').textContent        = t('bereit.fuerMich');
    el('btn-eingang').textContent    = t('bereit.eingang');
    el('btn-anhaengen').textContent  = t('status.anhaengen');
    document.querySelector('.kopf span').textContent = t('app.name');
  }

  function bereitZeigen(identitaet) {
    var name = identitaet.employee_name || identitaet.username || zustand.username;
    el('konto-name').textContent = t('bereit.angemeldetAls') + ' ' + name;

    var hinweis = '';
    if (identitaet.enabled === false) { hinweis = t('bereit.deaktiviert'); }
    else if (!identitaet.has_employee) { hinweis = t('bereit.keinMitarbeiter'); }
    meldung(el('bereit-hinweis'), hinweis);

    zustand.enabled = identitaet.enabled !== false;
    knoepfeFreigeben();
    el('ergebnis').hidden = true;
    meldung(el('bereit-fehler'), '');
    statusLeeren();
    zeige('view-bereit');
    if (zustand.enabled && officeDa() && !VORSCHAU) { pruefen(); }
  }

  /** Schaltflächen nach Zustand freigeben — einheitlich für Start, Fehler und Lookup. */
  function knoepfeFreigeben() {
    var an = zustand.enabled !== false;
    el('btn-mir').disabled = !zustand.hasEmployee || !an;
    el('btn-eingang').disabled = !an;
    el('btn-anhaengen').disabled = !an;
  }

  function loginZeigen(fehlertext) {
    el('feld-passwort').value = '';
    if (zustand.username) { el('feld-benutzer').value = zustand.username; }
    meldung(el('login-fehler'), fehlertext || '');
    zeige('view-login');
    (el('feld-benutzer').value ? el('feld-passwort') : el('feld-benutzer')).focus();
  }

  /** Einheitliche Fehlerbehandlung: 401 wirft immer zurück auf die Anmeldemaske. */
  function fehlerZeigen(fehler, knoten) {
    var text = (fehler && fehler.nachricht) || t('fehler.unbekannt');
    if (fehler && fehler.status === 401) {
      abmeldenLokal().then(function () { loginZeigen(text); });
      return;
    }
    meldung(knoten, text);
  }

  // ── Anmelden / Abmelden ─────────────────────────────────────────────────────

  function anmelden(ereignis) {
    ereignis.preventDefault();
    if (beschaeftigt) { return; }

    var benutzer  = el('feld-benutzer').value.trim();
    var passwort  = el('feld-passwort').value;

    if (!benutzer || !passwort) { meldung(el('login-fehler'), t('login.fehlt')); return; }

    beschaeftigt = true;
    el('btn-login').disabled = true;
    el('btn-login').textContent = t('login.laeuft');
    meldung(el('login-fehler'), '');

    // Ein noch gespeichertes Token geht mit: der Server widerruft es, statt es als
    // unsichtbare Leiche weiterleben zu lassen (roamingSettings gelten postfachweit).
    api('/api/outlook/login', {
      method: 'POST',
      mitToken: !!zustand.token,
      body: { username: benutzer, password: passwort, device: geraetename() }
    }).then(function (daten) {
      zustand.token        = daten.token || '';
      zustand.username     = daten.username || benutzer;
      zustand.employeeName = daten.employee_name || '';
      zustand.hasEmployee  = !!daten.has_employee;
      el('feld-passwort').value = '';
      return zustandSichern().then(function () {
        bereitZeigen({
          username:      zustand.username,
          employee_name: zustand.employeeName,
          has_employee:  zustand.hasEmployee,
          enabled:       true      // ein erfolgreicher Login setzt die Schnittstelle voraus
        });
      });
    }).catch(function (fehler) {
      // 401 heißt hier „Passwort falsch" — die Maske bleibt stehen.
      meldung(el('login-fehler'), (fehler && fehler.nachricht) || t('fehler.unbekannt'));
    }).then(function () {
      beschaeftigt = false;
      el('btn-login').disabled = false;
      el('btn-login').textContent = t('login.senden');
    });
  }

  function abmelden() {
    if (beschaeftigt) { return; }
    beschaeftigt = true;
    api('/api/outlook/logout', { method: 'POST' })
      .catch(function () { /* Token lokal verwerfen genügt */ })
      .then(abmeldenLokal)
      .then(function () {
        beschaeftigt = false;
        loginZeigen('');
      });
  }

  // ── Mail auslesen ───────────────────────────────────────────────────────────

  function adressliste(werte) {
    return (werte || []).map(function (e) {
      return { name: e.displayName || '', address: e.emailAddress || '' };
    });
  }

  /** ISO-Zeitstempel mit eigenem Zeitversatz („2026-09-30T10:12:00+02:00") — so zeigt
   *  der Server die Uhrzeit des Benutzers, nicht UTC. */
  function lokalesIso(d) {
    function zwei(n) { return (n < 10 ? '0' : '') + n; }
    var versatz = -d.getTimezoneOffset();
    var vz = versatz >= 0 ? '+' : '-';
    versatz = Math.abs(versatz);
    return d.getFullYear() + '-' + zwei(d.getMonth() + 1) + '-' + zwei(d.getDate()) + 'T' +
           zwei(d.getHours()) + ':' + zwei(d.getMinutes()) + ':' + zwei(d.getSeconds()) +
           vz + zwei(Math.floor(versatz / 60)) + ':' + zwei(versatz % 60);
  }

  /** Maildaten einmal lesen und für Lookup + Übertragen wiederverwenden. */
  function mailDatenGecacht() {
    if (!mailCache) {
      mailCache = Promise.resolve().then(mailDaten);
      mailCache.catch(function () { mailCache = null; });
    }
    return mailCache;
  }

  function mailDaten() {
    var item = Office.context.mailbox.item;
    var messageId = (item.internetMessageId || '').trim();
    if (!messageId) { return Promise.reject({ nachricht: t('fehler.keineId') }); }

    return warte(item.body.getAsync, item.body, [Office.CoercionType.Text])
      .catch(function () { throw { nachricht: t('fehler.keinText') }; })
      .then(function (text) {
        var empfangen = '';
        try {
          empfangen = item.dateTimeCreated ? lokalesIso(new Date(item.dateTimeCreated)) : '';
        } catch (e) { empfangen = ''; }

        return {
          message_id:      messageId,
          conversation_id: item.conversationId || '',
          client_version:  VERSION,
          subject:     item.subject || '',
          body_text:   text || '',                     // roh, ungekürzt — Server kappt
          from_name:   (item.from && item.from.displayName) || '',
          from_addr:   (item.from && item.from.emailAddress) || '',
          to:          adressliste(item.to),
          cc:          adressliste(item.cc),
          received_at: empfangen
        };
      });
  }

  /** Kategorie „Dispatcher" an die Mail hängen. Schlägt das fehl (fehlende Berechtigung,
   *  ältere Umgebung), ist das kein Fehler für den Benutzer — die Aufgabe steht ja. */
  function kategorieSetzen() {
    var mailbox = Office.context.mailbox;
    var item = mailbox.item;
    if (!item || !item.categories || !mailbox.masterCategories) { return Promise.resolve(false); }

    return warte(mailbox.masterCategories.getAsync, mailbox.masterCategories)
      .then(function (vorhandene) {
        var bekannt = (vorhandene || []).some(function (k) { return k.displayName === KATEGORIE; });
        if (bekannt) { return null; }
        return warte(mailbox.masterCategories.addAsync, mailbox.masterCategories,
                     [[{ displayName: KATEGORIE, color: Office.MailboxEnums.CategoryColor.Preset0 }]]);
      })
      .then(function () {
        return warte(item.categories.addAsync, item.categories, [[KATEGORIE]]);
      })
      .then(function () { return true; })
      .catch(function () { return false; });
  }

  // ── Übertragen ──────────────────────────────────────────────────────────────

  function feldZeile(liste, bezeichnung, wert) {
    if (!wert) { return; }
    var dt = document.createElement('dt');
    dt.textContent = bezeichnung;
    var dd = document.createElement('dd');
    dd.textContent = wert;
    liste.appendChild(dt);
    liste.appendChild(dd);
  }

  /** Link ins Board. Office öffnet ihn im Standardbrowser — window.open aus dem
   *  eingebetteten Rahmen wird in manchen Outlook-Varianten geblockt. */
  function boardLink(knoten, url) {
    knoten.hidden = !url;
    knoten.textContent = t('link.board');
    knoten.href = url || '#';
    knoten.onclick = function (ereignis) {
      ereignis.preventDefault();
      try {
        if (Office.context.ui && Office.context.ui.openBrowserWindow) {
          Office.context.ui.openBrowserWindow(url);
          return;
        }
      } catch (e) { /* Rückfall unten */ }
      window.open(url, '_blank', 'noopener');
    };
  }

  function spalteVon(aufgabe) {
    // Für den Eingang liefert der Server den deutschen Festwert „Eingang" — der ist
    // keine Bezeichnung aus den Stammdaten, sondern der Name der Spalte, und der heißt
    // im englischen Board „Inbox". Mitarbeiternamen bleiben dagegen unangetastet.
    return (!aufgabe.role || aufgabe.role === 'inbox') ? t('ok.eingang') : (aufgabe.role_name || '');
  }

  function ergebnisZeigen(antwort, kategorieOk) {
    var karte = el('ergebnis');
    karte.classList.toggle('dublette', !!antwort.duplicate);
    el('ergebnis-titel').textContent = antwort.duplicate ? t('ok.dublette')
                                     : antwort.attached ? t('ok.angehaengt') : t('ok.titel');
    el('ergebnis-aufgabe').textContent = antwort.visible === false
      ? t('status.fremd') : (antwort.title || '');

    var felder = el('ergebnis-felder');
    felder.textContent = '';
    feldZeile(felder, t('ok.ticket'), antwort.ticket_id || '');
    if (antwort.visible !== false) {
      feldZeile(felder, t('ok.kunde'), antwort.customer || '');
      feldZeile(felder, t('ok.spalte'), spalteVon(antwort));
    }

    var hinweis = '';
    if (antwort.attached && antwort.reopened) { hinweis = t('ok.wiederGeoeffnet'); }
    else if (antwort.attached && antwort.unarchived) { hinweis = t('ok.ausArchiv'); }
    else if (!antwort.attached && antwort.visible !== false && !antwort.customer_matched) {
      hinweis = antwort.customer_pending ? t('ok.kundeLaeuft') : t('ok.keinKunde');
    }
    meldung(el('ergebnis-hinweis'), hinweis);
    meldung(el('ergebnis-kategorie'), kategorieOk ? '' : t('ok.kategorieFehlt'));
    boardLink(el('ergebnis-link'), antwort.task_url || '');
    karte.hidden = false;
  }

  // ── Was weiß der Dispatcher schon? ──────────────────────────────────────────

  function statusLeeren() {
    el('status').hidden = true;
    el('btn-anhaengen').hidden = true;
    meldung(el('status-kunde'), '');
    meldung(el('status-neu'), '');
    bezug = null;
  }

  function kundenText(kunde) {
    if (!kunde || !kunde.name) { return t('status.keinKunde'); }
    var weg = t('weg.' + (kunde.method || '')) || '';
    var quelle = kunde.source === 'forwarded' ? t('quelle.weitergeleitet')
               : kunde.source === 'recipient' ? t('quelle.empfaenger') : '';
    return t('status.kunde') + ' ' + kunde.name +
           (weg && weg !== 'weg.' + kunde.method ? ' (' + weg + quelle + ')' : '');
  }

  /** Lookup rendern. Drei Fälle: schon übernommen (nur Link), gehört vermutlich zu einer
   *  Aufgabe (Anhängen als Hauptweg, Neuanlage bleibt möglich), nichts bekannt. */
  function statusZeigen(lk) {
    statusLeeren();
    var karte = el('status');
    var felder = el('status-felder');
    felder.textContent = '';

    if (lk.existing) {
      var e = lk.existing;
      el('status-titel').textContent = e.kind === 'comment' ? t('status.schonAngehaengt')
                                                            : t('status.schonAufgabe');
      el('status-aufgabe').textContent = e.visible === false ? t('status.fremd') : (e.title || '');
      feldZeile(felder, t('ok.ticket'), e.ticket_id || '');
      if (e.visible !== false) {
        feldZeile(felder, t('ok.spalte'), spalteVon(e));
        feldZeile(felder, t('ok.status'), e.status || '');
      }
      boardLink(el('status-link'), e.task_url || '');
      karte.hidden = false;
      // Für diese Mail ist nichts mehr zu tun — eine zweite Aufgabe legt der Server ohnehin
      // nicht an. Knöpfe aus, damit niemand eine Wirkung erwartet.
      el('btn-mir').disabled = true;
      el('btn-eingang').disabled = true;
      return;
    }

    if (lk.related) {
      var r = lk.related;
      el('status-titel').textContent = r.reason === 'ticket' ? t('status.bezugTicket')
                                                            : t('status.bezugVerlauf');
      el('status-aufgabe').textContent = r.visible === false ? t('status.fremd') : (r.title || '');
      feldZeile(felder, t('ok.ticket'), r.ticket_id || '');
      if (r.visible !== false) {
        feldZeile(felder, t('ok.spalte'), spalteVon(r));
        feldZeile(felder, t('ok.status'), r.status || '');
        if (r.task_id) {
          bezug = r;
          el('btn-anhaengen').hidden = false;
          meldung(el('status-neu'), t('status.trotzdemNeu'));
        }
      }
      boardLink(el('status-link'), r.task_url || '');
      karte.hidden = false;
    }
    meldung(el('status-kunde'), kundenText(lk.customer));
  }

  function pruefen() {
    var fuer = Office.context.mailbox.item;
    mailDatenGecacht().then(function (daten) {
      return api('/api/outlook/lookup', { method: 'POST', body: daten });
    }).then(function (lk) {
      // Inzwischen eine andere Mail geöffnet → Antwort gehört nicht mehr hierher
      if (Office.context.mailbox.item !== fuer || beschaeftigt) { return; }
      statusZeigen(lk || {});
    }).catch(function (fehler) {
      // Älterer Server ohne /lookup (404) oder Lesefehler: still weiter wie bisher —
      // die beiden Knöpfe funktionieren auch ohne Vorabprüfung.
      if (fehler && fehler.status === 401) { fehlerZeigen(fehler, el('bereit-fehler')); }
    });
  }

  function uebertragen(assign, anhaengenAn) {
    if (beschaeftigt) { return; }
    beschaeftigt = true;
    el('btn-mir').disabled = true;
    el('btn-eingang').disabled = true;
    el('btn-anhaengen').disabled = true;
    el('ergebnis').hidden = true;
    meldung(el('bereit-fehler'), '');
    el('bereit-laden').hidden = false;
    el('bereit-laden').lastElementChild.textContent =
      anhaengenAn ? t('bereit.haengtAn') : t('bereit.laeuft');

    var erfolgreich = false;

    // mailDatenGecacht() kapselt den synchronen Office-Zugriff in einem Promise — ein
    // Fehler dort läuft durch die Kette und lässt die Sperre nicht stehen.
    mailDatenGecacht().then(function (gelesen) {
      var daten = Object.assign({}, gelesen);
      if (anhaengenAn) { daten.attach_to = anhaengenAn; } else { daten.assign = assign; }
      return api('/api/outlook/email', { method: 'POST', body: daten });
    }).then(function (antwort) {
      erfolgreich = true;
      statusLeeren();
      return kategorieSetzen().then(function (kategorieOk) {
        ergebnisZeigen(antwort, kategorieOk);
      });
    }).catch(function (fehler) {
      fehlerZeigen(fehler, el('bereit-fehler'));
    }).then(function () {
      beschaeftigt = false;
      el('bereit-laden').hidden = true;
      // Nach Erfolg gesperrt lassen: für diese Mail ist nichts mehr zu tun. Beim Wechsel
      // auf eine andere Mail setzt itemChanged (bzw. das Neuladen) den Zustand zurück.
      if (!erfolgreich) { knoepfeFreigeben(); }
    });
  }

  // ── Start ───────────────────────────────────────────────────────────────────

  function mailKontextOk() {
    var item = Office.context.mailbox.item;
    if (!item) { return false; }
    // Termine/Besprechungen: das Add-in ist nur für gelesene Nachrichten registriert.
    return item.itemType === Office.MailboxEnums.ItemType.Message;
  }

  function zustandLaden() {
    var gespeichert = speicherLesen();
    zustand.token        = gespeichert.token || '';
    zustand.username     = gespeichert.username || '';
    zustand.employeeName = gespeichert.employeeName || '';
    zustand.hasEmployee  = !!gespeichert.hasEmployee;
  }

  function starten() {
    if (gestartet) { return; }
    gestartet = true;
    texteSetzen();

    if (!officeDa()) { hinweisAnsicht(t('fehler.nurOutlook')); return; }
    if (!mailKontextOk()) { hinweisAnsicht(t('fehler.keineMail')); return; }

    zustandLaden();
    if (!zustand.token) { loginZeigen(''); return; }

    // Ein Aufruf beim Start: gilt das gespeicherte Token noch?
    api('/api/outlook/me').then(function (identitaet) {
      zustand.username     = identitaet.username || zustand.username;
      zustand.employeeName = identitaet.employee_name || '';
      zustand.hasEmployee  = !!identitaet.has_employee;
      return zustandSichern().then(function () { bereitZeigen(identitaet); });
    }).catch(function (fehler) {
      if (fehler && fehler.status === 401) {
        abmeldenLokal().then(function () { loginZeigen(fehler.nachricht); });
      } else {
        // Server nicht erreichbar: angemeldet bleiben, Fehler in der Bereit-Ansicht zeigen
        bereitZeigen({
          username:      zustand.username,
          employee_name: zustand.employeeName,
          has_employee:  zustand.hasEmployee,
          enabled:       true
        });
        meldung(el('bereit-fehler'), (fehler && fehler.nachricht) || t('fehler.unbekannt'));
      }
    });
  }

  /** Wechselt der Benutzer bei angehefteter Ansicht die Mail, wird der Zustand frisch
   *  aufgebaut — sonst bliebe die Bestätigung der vorigen Mail stehen. */
  function itemWechselBeobachten() {
    try {
      Office.context.mailbox.addHandlerAsync(Office.EventType.ItemChanged, function () {
        gestartet = false;
        mailCache = null;
        starten();
      });
    } catch (e) { /* ältere Umgebung: Aufgabenbereich lädt beim Wechsel ohnehin neu */ }
  }

  /** Office.onReady kann vor dem DOM feuern — jede Ansicht wartet deshalb darauf. */
  function wennDomBereit(fn) {
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', fn);
    } else {
      fn();
    }
  }

  wennDomBereit(function () {
    el('login-form').addEventListener('submit', anmelden);
    el('btn-logout').addEventListener('click', abmelden);
    el('btn-mir').addEventListener('click', function () { uebertragen('me'); });
    el('btn-eingang').addEventListener('click', function () { uebertragen('inbox'); });
    el('btn-anhaengen').addEventListener('click', function () {
      if (bezug && bezug.task_id) { uebertragen(null, bezug.task_id); }
    });
  });

  if (typeof Office !== 'undefined' && Office.onReady) {
    Office.onReady(function (info) {
      if (VORSCHAU) { return; }   // Vorschau im Browser nicht überschreiben
      wennDomBereit(function () {
        if (info && info.host !== Office.HostType.Outlook) {
          texteSetzen();
          gestartet = true;
          hinweisAnsicht(t('fehler.nurOutlook'));
          return;
        }
        starten();
        itemWechselBeobachten();
      });
    });
  }

  // Außerhalb von Outlook meldet sich Office.onReady nicht — dann bleibt es beim Hinweis.
  window.setTimeout(function () {
    if (gestartet || VORSCHAU) { return; }
    wennDomBereit(function () {
      if (gestartet) { return; }
      gestartet = true;
      texteSetzen();
      hinweisAnsicht(t('fehler.nurOutlook'));
    });
  }, START_FRIST_MS);

  // Nur mit ?preview=1: Ansichten ohne Outlook durchschalten, um Layout, Hell/Dunkel und
  // die Meldungsfälle im Browser prüfen zu können. Im Betrieb existiert der Zugang nicht.
  if (VORSCHAU) {
    gestartet = true;
    window.PND_VORSCHAU = {
      login: function (fehler) { loginZeigen(fehler || ''); },
      bereit: function (identitaet) {
        zustand.username = 'rmuenz';
        zustand.hasEmployee = !identitaet || identitaet.has_employee !== false;
        bereitZeigen(Object.assign({ username: 'rmuenz', employee_name: 'René Münz',
                                     has_employee: true, enabled: true }, identitaet || {}));
      },
      status: function (lk) { window.PND_VORSCHAU.bereit(); statusZeigen(lk); },
      ergebnis: function (antwort, kategorieOk) {
        window.PND_VORSCHAU.bereit();
        ergebnisZeigen(Object.assign({
          duplicate: false, task_id: '997fd57e', ticket_id: 'T-1042',
          title: 'Rechnungslauf bricht ab', customer: 'Acme AG',
          customer_matched: true, match_method: 'domain', role: 'ma01', role_name: 'René Münz',
          task_url: 'https://dispatcher.example.com/?task=997fd57e'
        }, antwort || {}), kategorieOk !== false);
      },
      fehler: function (text) { window.PND_VORSCHAU.bereit(); meldung(el('bereit-fehler'), text || t('fehler.netz')); },
      hinweis: function (text) { hinweisAnsicht(text || t('fehler.keineMail')); },
      laden: function () { window.PND_VORSCHAU.bereit(); el('bereit-laden').hidden = false;
                           el('bereit-laden').lastElementChild.textContent = t('bereit.laeuft'); }
    };
    // ?preview=1&ansicht=<name> rendert direkt einen Zustand — so lassen sich alle
    // Fälle auch ohne Klicks (z.B. per Screenshot) prüfen.
    wennDomBereit(function () {
      texteSetzen();
      var gewuenscht = (window.location.search.match(/[?&]ansicht=([^&]+)/) || [])[1];
      var faelle = {
        login:      function () { window.PND_VORSCHAU.login(); },
        // Servermeldung im Original — so ist in der Vorschau auch tServer() zu sehen.
        loginfehler: function () { window.PND_VORSCHAU.login(tServer('Benutzername oder Passwort falsch')); },
        bereit:     function () { window.PND_VORSCHAU.bereit(); },
        ohnemitarbeiter: function () { window.PND_VORSCHAU.bereit({ has_employee: false }); },
        laden:      function () { window.PND_VORSCHAU.laden(); },
        ergebnis:   function () { window.PND_VORSCHAU.ergebnis(); },
        dublette:   function () { window.PND_VORSCHAU.ergebnis({ duplicate: true }); },
        keinkunde:  function () { window.PND_VORSCHAU.ergebnis({ customer: '', customer_matched: false,
                                                                 ticket_id: '', role: 'inbox',
                                                                 role_name: 'Eingang' }, false); },
        fehler:     function () { window.PND_VORSCHAU.fehler(); },
        bezug:      function () { window.PND_VORSCHAU.status({
          related: { task_id: 'a1', ticket_id: 'SV-1042', title: 'Rechnungslauf bricht ab',
                     status: 'Erledigt', role: 'ma01', role_name: 'René Münz', visible: true,
                     reason: 'ticket', task_url: 'https://dispatcher.example.com/?task=a1' },
          customer: { name: 'Acme AG', method: 'domain', source: 'from' } }); },
        schon:      function () { window.PND_VORSCHAU.status({
          existing: { task_id: 'a1', ticket_id: 'SV-1042', title: 'Rechnungslauf bricht ab',
                      status: 'In Bearbeitung', role: 'inbox', visible: true, kind: 'task',
                      task_url: 'https://dispatcher.example.com/?task=a1' } }); },
        fremd:      function () { window.PND_VORSCHAU.status({
          existing: { task_id: '', ticket_id: 'SV-1042', visible: false, kind: 'task' } }); },
        angehaengt: function () { window.PND_VORSCHAU.ergebnis({ attached: true, reopened: true }); },
        weiter:     function () { window.PND_VORSCHAU.status({
          customer: { name: 'Acme AG', method: 'heuristic', source: 'forwarded' } }); },
        hinweis:    function () { window.PND_VORSCHAU.hinweis(); }
      };
      (faelle[(gewuenscht || 'login').toLowerCase()] || faelle.login)();
    });
  }
})();
