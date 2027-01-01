/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
// Prüft Ereignis-Attribute (Issue #3): keine Inline-Handler (on*="…") mehr, und jedes
// data-on-*="…" ist für static/events.js lesbar und ruft nur Funktionen auf, die global
// erreichbar sind (function-Deklaration oder registerHandlers({…})).
//   node tools/check_handlers.mjs            → Fehlerliste, Exit 1 bei Funden
//   node tools/check_handlers.mjs --inline   → auch noch vorhandene on*= auflisten (Umstellung)
import { readFileSync, readdirSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const files = [
  ...readdirSync(join(ROOT, 'pages')).filter(f => f.endsWith('.html')).map(f => join('pages', f)),
  ...readdirSync(join(ROOT, 'static')).filter(f => f.endsWith('.js')).map(f => join('static', f)).filter(f => !f.endsWith('events.js')),
  'docs/site/help/index.html', 'docs/site/guide/index.html', 'docs/site/guide/en/index.html',
];

// Parser aus events.js in einer Sandbox laden
const sandbox = { window: {}, console, Element: class {}, Function, Map, Set, Object, Error, String, Number };
sandbox.window.addEventListener = () => {};
vm.createContext(sandbox);
vm.runInContext(readFileSync(join(ROOT, 'static/events.js'), 'utf8'), sandbox);
const parse = sandbox.window.__eventsParse;

// Global erreichbare Funktionen: function-Deklarationen auf oberster Ebene + registerHandlers
const globals = new Set();
for (const m of readFileSync(join(ROOT, 'static/events.js'), 'utf8').matchAll(/window\.([A-Za-z_$][\w$]*)\s*=/g)) globals.add(m[1]);
for (const f of files.filter(f => f.endsWith('.js'))) {
  const src = readFileSync(join(ROOT, f), 'utf8');
  for (const m of src.matchAll(/^(?:async\s+)?function\s*\*?\s*([A-Za-z_$][\w$]*)/gm)) globals.add(m[1]);
  for (const m of src.matchAll(/^window\.([A-Za-z_$][\w$]*)\s*=/gm)) globals.add(m[1]);
  for (const m of src.matchAll(/registerHandlers\(\{([^}]*)\}\)/g))
    for (const n of m[1].split(',')) if (n.trim()) globals.add(n.trim().split(':')[0].trim());
}

const showInline = process.argv.includes('--inline');
const problems = [];
let checked = 0;
for (const f of files) {
  let src;
  try { src = readFileSync(join(ROOT, f), 'utf8'); } catch { continue; }
  const lines = src.split('\n');
  lines.forEach((line, i) => {
    for (const m of line.matchAll(/(?<![\w-])on([a-z]+)=(["'])((?:(?!\2).)*)\2/g)) {
      if (/^on(?:line|ly)$/.test('on' + m[1])) continue;
      if (showInline || true) problems.push(`${f}:${i + 1}: Inline-Handler on${m[1]}= — ${m[3].slice(0, 80)}`);
    }
    for (const m of line.matchAll(/data-on-([a-z]+)=(["'])((?:(?!\2).)*)\2/g)) {
      checked++;
      // Platzhalter aus JS-Templates (${…}) durch einen Literalwert ersetzen
      const code = m[3].replace(/\$\{[^}]*\}/g, '0').replace(/&quot;/g, '"').replace(/&amp;/g, '&')
        .replace(/&#39;/g, "'");
      let ast;
      try { ast = parse(code); }
      catch (e) { problems.push(`${f}:${i + 1}: nicht lesbar (${e.message}) — ${m[3].slice(0, 80)}`); continue; }
      const walk = (n) => {
        if (!n || typeof n !== 'object') return;
        if (n.call && n.call.global && !globals.has(n.call.global))
          problems.push(`${f}:${i + 1}: Funktion nicht global erreichbar: ${n.call.global}`);
        Object.values(n).forEach(v => Array.isArray(v) ? v.forEach(walk) : walk(v));
      };
      ast.forEach(walk);
    }
  });
}
if (problems.length) {
  console.log(problems.join('\n'));
  console.log(`\n${problems.length} Funde, ${checked} data-on-Attribute geprüft.`);
  process.exit(1);
}
console.log(`Handler-Check OK — ${checked} data-on-Attribute, keine Inline-Handler.`);
