/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* Theme vor dem ersten Rendern — aus admin.html ausgelagert (Issue #3: CSP ohne Inline-Skripte). */
  /* Theme sofort anwenden (vor dem Rendern — verhindert hellen Blitz).
     Gleiche Quelle wie das Board: localStorage 'theme' + System-Präferenz. */
  (function () {
    var m = localStorage.getItem('theme') || 'system';
    if (m === 'dark' || (m === 'system' && matchMedia('(prefers-color-scheme: dark)').matches))
      document.body.classList.add('dark');
  })();
