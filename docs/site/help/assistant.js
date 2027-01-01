/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* Handbuch-Ansicht — aus index.html ausgelagert (Issue #3: CSP ohne Inline-Skripte). */
// Hilfe-Assistent nur in der App (angemeldet, /api erreichbar) — die öffentliche Hilfe-Subdomain
// hat keine API und bleibt ohne Bot. Eigene Variablen dieser Seite heißen HLANG/setHelpLang,
// damit /static/i18n.js (LANG, setLang) hier mitgeladen werden kann.
if (window.PND_CFG && window.PND_CFG.inApp) {
  window.HB_CONTEXT = () => '';
  // Theme wie im Konto (Hell/Dunkel/System, pro Gerät im localStorage der App)
  try {
    const m = localStorage.getItem('theme');
    if (m === 'light' || m === 'dark') document.documentElement.dataset.theme = m;
  } catch (e) {}
  // Firmenfarbe (Kopf, Flächen) und Akzentfarbe (Links, Knöpfe) wie in der App
  fetch('/api/config').then(r => r.ok ? r.json() : null).then(c => {
    if (!c) return;
    const ok = h => /^#[0-9a-fA-F]{6}$/.test(h || '');
    const root = document.documentElement.style;
    if (ok(c.company_color)) {
      root.setProperty('--brand-solid', c.company_color);
      // gleicher Verlauf wie _applyCompanyColor() in main.js/admin.js
      root.setProperty('--head-bg', `linear-gradient(90deg, ${c.company_color} 0%, color-mix(in srgb, ${c.company_color} 15%, #1b1a19) 100%)`);
    }
    if (ok(c.accent_color)) {
      root.setProperty('--brand-link', `color-mix(in srgb, ${c.accent_color} 85%, #000)`);
      root.setProperty('--brand-link-dark', `color-mix(in srgb, ${c.accent_color} 50%, #fff)`);
    }
  }).catch(() => {});
  const st = document.createElement('style');
  st.textContent = ':root{--surface:var(--card);--text:var(--ink);--border:var(--line);'
                 + '--btn-accent:var(--brand-solid);--btn-accent-fg:#fff;--hb-link-page:var(--brand);--focus-ring:var(--brand)}';
  document.head.appendChild(st);
  const css = document.createElement('link'); css.rel = 'stylesheet'; css.href = '/static/helpbot.css';
  document.head.appendChild(css);
  const load = src => new Promise((ok, err) => {
    const s = document.createElement('script'); s.src = src; s.onload = ok; s.onerror = err; document.body.appendChild(s);
  });
  load('/static/i18n.js').then(() => { LANG = HLANG; return load('/static/md.js'); })
    .then(() => load('/static/helpbot.js')).catch(() => {});
}
