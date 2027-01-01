/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* md.js — dependency-freier Mini-Markdown-Renderer, geteilt zwischen Board und Admin.
   Deckt genau ab, was die App-Dokumente nutzen — Überschriften, ```-Codeblöcke,
   |-Tabellen, Listen, Inline-Code, fett, kursiv, Links. Unbekanntes bleibt escapeter
   Fließtext (bricht nie; alles wird zuvor HTML-escaped → kein Stored-XSS). */

function mdEsc(s) {
  // " und ' mitmaskieren: Link-URLs landen in einem href-Attribut — ohne das könnte
  // eine URL das Attribut verlassen (Attribut-Injection).
  return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

function mdInline(s) {
  return mdEsc(s)
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/(^|[^*\w])\*([^*\s][^*]*?)\*(?![*\w])/g, '$1<em>$2</em>')
    .replace(/\[([^\]]+)\]\(((?:https?|mailto):[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
}

function mdRender(md) {
  const out = [];
  const lines = String(md).replace(/\r\n/g, '\n').split('\n');
  let i = 0;
  const isTableLine = l => /^\s*\|/.test(l);
  while (i < lines.length) {
    const line = lines[i];
    if (/^```/.test(line)) {                                   // Code-Fence
      const buf = [];
      i++;
      while (i < lines.length && !/^```/.test(lines[i])) buf.push(lines[i++]);
      i++;                                                     // schließende Fence
      out.push(`<pre><code>${mdEsc(buf.join('\n'))}</code></pre>`);
      continue;
    }
    if (isTableLine(line)) {                                   // |-Tabelle
      const rows = [];
      while (i < lines.length && isTableLine(lines[i])) rows.push(lines[i++]);
      const cells = r => r.replace(/^\s*\|/, '').replace(/\|\s*$/, '').split('|').map(c => c.trim());
      const body  = rows.filter(r => !/^\s*\|[\s\-:|]+\|?\s*$/.test(r));   // Trennzeile raus
      const head  = body.shift();
      out.push('<table><thead><tr>'
        + cells(head).map(c => `<th>${mdInline(c)}</th>`).join('')
        + '</tr></thead><tbody>'
        + body.map(r => '<tr>' + cells(r).map(c => `<td>${mdInline(c)}</td>`).join('') + '</tr>').join('')
        + '</tbody></table>');
      continue;
    }
    if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) {             // horizontale Linie (---, ***, ___)
      out.push('<hr>'); i++; continue;
    }
    const h = line.match(/^(#{1,4})\s+(.*)$/);                 // Überschrift
    if (h) { out.push(`<h${h[1].length}>${mdInline(h[2])}</h${h[1].length}>`); i++; continue; }
    if (/^\s*([-*]|\d+\.)\s+/.test(line)) {                    // Liste (ul/ol, flach)
      const ordered = /^\s*\d+\./.test(line);
      const items = [];
      while (i < lines.length && /^\s*([-*]|\d+\.)\s+/.test(lines[i])) {
        let item = lines[i++].replace(/^\s*([-*]|\d+\.)\s+/, '');
        // eingerückte Fortsetzungszeilen zum selben Punkt ziehen
        while (i < lines.length && /^\s{2,}\S/.test(lines[i]) && !/^\s*([-*]|\d+\.)\s+/.test(lines[i])) {
          item += ' ' + lines[i++].trim();
        }
        items.push(`<li>${mdInline(item)}</li>`);
      }
      out.push(ordered ? `<ol>${items.join('')}</ol>` : `<ul>${items.join('')}</ul>`);
      continue;
    }
    if (/^\s*$/.test(line)) { i++; continue; }                 // Leerzeile
    const buf = [line];                                        // Absatz (Folgezeilen zusammenziehen)
    i++;
    while (i < lines.length && lines[i].trim() && !/^(#{1,4}\s|```|\s*\||\s*([-*]|\d+\.)\s)/.test(lines[i])) {
      buf.push(lines[i++]);
    }
    out.push(`<p>${mdInline(buf.join(' '))}</p>`);
  }
  return out.join('\n');
}
