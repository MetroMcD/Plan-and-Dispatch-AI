/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* Anmeldeseite — aus login.html ausgelagert (Issue #3: CSP ohne Inline-Skripte). */
    // Vor der Anmeldung ist keine Benutzersprache bekannt → Browsersprache verwenden
    setLang((navigator.language || 'en').toLowerCase().startsWith('de') ? 'de' : 'en');
    applyI18n();
  
