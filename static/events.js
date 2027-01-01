/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* events.js — Ereignis-Attribute ohne Inline-JavaScript (Issue #3, CSP ohne 'unsafe-inline').
 *
 * Statt  onclick="openTask('abc')"  steht im HTML  data-on-click="openTask('abc')".
 * Ein zentraler Listener liest das Attribut und führt es mit einem kleinen Parser aus —
 * ohne eval/new Function, daher erlaubt die Content Security Policy keine Inline-Skripte.
 *
 * Erlaubte Sprache (bewusst klein, alles andere wird abgelehnt und in der Konsole gemeldet):
 *   Anweisungen  a(); b()  ·  return false (= preventDefault)
 *   Aufrufe      eigeneFunktion(…)  — nur App-Funktionen (keine eingebauten wie fetch/eval)
 *                this.methode(…), event.methode(…) und Ketten davon (this.closest('.x').remove())
 *   Argumente    'Text' "Text" 12 -1.5 true false null undefined, this, event, !ausdruck,
 *                this.value / this.checked / event.key / this.dataset.x …
 * Zuweisungen, Vergleiche, if, Pfeilfunktionen gibt es nicht — dafür eine benannte Funktion.
 *
 * Sicherheit: Eine vergessene Maskierung kann so nur noch App-Funktionen mit Literal-Werten
 * aufrufen, kein beliebiges Skript. Globale Namen sind nur als Funktionsaufruf erlaubt
 * (kein document.cookie), und Eigenschaften, die aus dem Element herausführen
 * (ownerDocument, defaultView, view, location …), sind gesperrt.
 *
 * Reihenfolge wie bei Inline-Handlern: Ziel → Vorfahren. Der Listener sitzt in der
 * Capture-Phase am window, läuft also vor allen addEventListener-Handlern der Elemente;
 * ruft ein Handler event.stopPropagation(), erreichen Vorfahren und andere Listener das
 * Ereignis nicht mehr — wie vorher.
 */
(function () {
  'use strict';

  const BUBBLING = ['click', 'change', 'input', 'keydown', 'keyup', 'mousedown', 'submit', 'dblclick'];
  const TARGET_ONLY = ['focus', 'blur', 'toggle', 'load', 'error'];   // blubbern nicht
  const BLOCKED_PROPS = new Set([
    'ownerDocument', 'defaultView', 'view', 'location', 'getRootNode', 'constructor', '__proto__',
    'prototype', 'contentWindow', 'contentDocument', 'top', 'parent', 'opener', 'frames', 'self',
    'globalThis', 'window', 'document', 'cookie', 'localStorage', 'sessionStorage', 'fetch',
    'eval', 'Function', 'setAttribute', 'setAttributeNS', 'insertAdjacentHTML', 'innerHTML',
    'outerHTML', 'srcdoc', 'call', 'apply', 'bind', 'importNode', 'execCommand', 'write', 'writeln',
  ]);

  // ── Tokenizer ──────────────────────────────────────────────────────────────
  function tokenize(src) {
    const out = [];
    let i = 0;
    while (i < src.length) {
      const c = src[i];
      if (/\s/.test(c)) { i++; continue; }
      if (/[A-Za-z_$]/.test(c)) {
        let j = i + 1;
        while (j < src.length && /[\w$]/.test(src[j])) j++;
        out.push({ t: 'id', v: src.slice(i, j) }); i = j; continue;
      }
      if (/[0-9]/.test(c) || (c === '.' && /[0-9]/.test(src[i + 1] || ''))) {
        let j = i;
        while (j < src.length && /[0-9.eE]/.test(src[j])) j++;
        out.push({ t: 'num', v: Number(src.slice(i, j)) }); i = j; continue;
      }
      if (c === "'" || c === '"') {
        let j = i + 1, s = '';
        while (j < src.length && src[j] !== c) {
          if (src[j] === '\\') {
            const n = src[j + 1];
            if (n === 'x') { s += String.fromCharCode(parseInt(src.substr(j + 2, 2), 16)); j += 4; continue; }
            if (n === 'u') { s += String.fromCharCode(parseInt(src.substr(j + 2, 4), 16)); j += 6; continue; }
            s += ({ n: '\n', r: '\r', t: '\t', b: '\b', f: '\f', v: '\v', 0: '\0' })[n] ?? n;
            j += 2; continue;
          }
          s += src[j++];
        }
        if (j >= src.length) throw new Error('offener Text');
        out.push({ t: 'str', v: s }); i = j + 1; continue;
      }
      if ('(),;.!-'.includes(c)) { out.push({ t: 'p', v: c }); i++; continue; }
      throw new Error('Zeichen nicht erlaubt: ' + c);
    }
    return out;
  }

  // ── Parser → kleiner Syntaxbaum ────────────────────────────────────────────
  function parse(src) {
    const tk = tokenize(src);
    let k = 0;
    const peek = (v) => tk[k] && (v === undefined || tk[k].v === v) ? tk[k] : null;
    const eat = (v) => { const x = tk[k]; if (!x || (v !== undefined && x.v !== v)) throw new Error('erwartet ' + v); k++; return x; };

    function primary() {
      const x = tk[k];
      if (!x) throw new Error('Ausdruck fehlt');
      if (x.t === 'str' || x.t === 'num') { k++; return { lit: x.v }; }
      if (x.t === 'p' && x.v === '-' && tk[k + 1] && tk[k + 1].t === 'num') { k += 2; return { lit: -tk[k - 1].v }; }
      if (x.t === 'p' && x.v === '!') { k++; return { not: unary() }; }
      if (x.t === 'id') {
        k++;
        const lits = { true: true, false: false, null: null, undefined: undefined };
        if (x.v in lits) return { lit: lits[x.v] };
        if (x.v === 'this' || x.v === 'event') return { ctx: x.v };
        if (!peek('(')) throw new Error('globaler Name nur als Aufruf: ' + x.v);
        return { global: x.v };
      }
      throw new Error('unerwartet: ' + x.v);
    }
    function unary() {
      let node = primary();
      for (;;) {
        if (peek('.')) {
          k++;
          const name = eat().v;
          if (BLOCKED_PROPS.has(name)) throw new Error('gesperrt: ' + name);
          node = { get: node, name };
        } else if (peek('(')) {
          k++;
          const args = [];
          if (!peek(')')) { args.push(unary()); while (peek(',')) { k++; args.push(unary()); } }
          eat(')');
          node = { call: node, args };
        } else break;
      }
      return node;
    }
    const stmts = [];
    while (k < tk.length) {
      if (peek(';')) { k++; continue; }
      if (peek('return')) {
        k++;
        const val = (k < tk.length && !peek(';')) ? unary() : { lit: undefined };
        stmts.push({ ret: val });
        continue;
      }
      const e = unary();
      if (!e.call) throw new Error('nur Aufrufe als Anweisung');
      stmts.push(e);
      if (k < tk.length && !peek(';')) throw new Error('„;“ erwartet');
    }
    return stmts;
  }

  const cache = new Map();
  function compiled(src) {
    if (!cache.has(src)) {
      try { cache.set(src, { ok: parse(src) }); }
      catch (e) { cache.set(src, { err: e.message }); }
    }
    return cache.get(src);
  }

  function isAppFunction(fn) {
    return typeof fn === 'function' && !/\[native code\]/.test(Function.prototype.toString.call(fn));
  }

  // ── Auswertung ─────────────────────────────────────────────────────────────
  function evaluate(node, el, ev) {
    if ('lit' in node) return node.lit;
    if (node.not) return !evaluate(node.not, el, ev);
    if (node.ctx) return node.ctx === 'this' ? el : ev;
    if (node.get) {
      const base = evaluate(node.get, el, ev);
      return base == null ? undefined : base[node.name];
    }
    if (node.call) {
      const args = node.args.map(a => evaluate(a, el, ev));
      const callee = node.call;
      if (callee.global) {
        const fn = window[callee.global] ?? lookupLexical(callee.global);
        if (!isAppFunction(fn)) throw new Error('keine App-Funktion: ' + callee.global);
        return fn.apply(el, args);
      }
      if (callee.get) {
        const obj = evaluate(callee.get, el, ev);
        const fn = obj == null ? undefined : obj[callee.name];
        if (typeof fn !== 'function') throw new Error('keine Methode: ' + callee.name);
        if (fn === window.eval || fn === Function) throw new Error('gesperrt');
        return fn.apply(obj, args);
      }
      throw new Error('Aufruf nicht erlaubt');
    }
    throw new Error('unbekannter Knoten');
  }

  // Funktionen, die als `const name = …` deklariert sind, hängen nicht an window —
  // sie melden sich hier an (window.registerHandlers({ name })).
  const lexical = Object.create(null);
  function lookupLexical(name) { return lexical[name]; }
  window.registerHandlers = function (obj) { Object.assign(lexical, obj); };

  function run(el, type, ev) {
    const src = el.getAttribute('data-on-' + type);
    if (src == null) return;
    const c = compiled(src);
    if (c.err) { console.error(`data-on-${type}: ${c.err} — ${src}`); return; }
    for (const st of c.ok) {
      if (st.ret) {
        if (evaluate(st.ret, el, ev) === false) ev.preventDefault();
        return;
      }
      evaluate(st, el, ev);
    }
  }

  function dispatchBubbling(ev) {
    const path = ev.composedPath ? ev.composedPath() : [];
    const attr = 'data-on-' + ev.type;
    for (const el of path) {
      if (!(el instanceof Element)) continue;
      if (!el.hasAttribute(attr)) continue;
      if (el.disabled && ev.type === 'click') continue;   // wie Inline: deaktivierte Buttons feuern nicht
      try { run(el, ev.type, ev); }
      catch (e) { console.error(e); }
      if (ev.cancelBubble) {
        // Inline-Handler mit stopPropagation(): weder Vorfahren noch andere Listener
        ev.stopImmediatePropagation();
        return;
      }
    }
  }

  function dispatchTarget(ev) {
    const el = ev.target;
    if (!(el instanceof Element) || !el.hasAttribute('data-on-' + ev.type)) return;
    try { run(el, ev.type, ev); }
    catch (e) { console.error(e); }
  }

  for (const t of BUBBLING) window.addEventListener(t, dispatchBubbling, true);
  for (const t of TARGET_ONLY) window.addEventListener(t, dispatchTarget, true);

  // ── Kleine Helfer für häufige Muster (statt Inline-Logik) ─────────────────
  function appFn(name) {
    const fn = window[name] ?? lexical[name];
    if (!isAppFunction(fn)) throw new Error('keine App-Funktion: ' + name);
    return fn;
  }
  // Enter-Taste: Standardaktion verhindern und Funktion aufrufen
  window.pressEnter = function (ev, name, ...args) {
    if (ev.key !== 'Enter') return;
    ev.preventDefault();
    return appFn(name)(...args);
  };
  // Klick direkt auf das Element selbst (z. B. Hintergrund eines Dialogs)
  window.ifSelf = function (ev, el, name, ...args) {
    if (ev.target === el) return appFn(name)(...args);
  };
  // Verzögert aufrufen (z. B. blur → Liste erst nach dem Klick schließen)
  window.later = function (ms, name, ...args) {
    setTimeout(() => appFn(name)(...args), ms);
  };
  // Anderes Element anklicken (verstecktes Datei-Feld)
  window.clickEl = function (id) { document.getElementById(id)?.click(); };
  // aria-pressed umschalten
  window.togglePressed = function (el) {
    el.setAttribute('aria-pressed', String(el.getAttribute('aria-pressed') !== 'true'));
  };
  // Farbwähler mit „nicht gesetzt“-Zustand (Admin + Stammdaten)
  window.colorPicked = function (el) {
    el.dataset.set = '1';
    el.closest('.color-pick')?.classList.remove('unset');
  };
  window.colorReset = function (el, fallback) {
    const i = el.previousElementSibling;
    i.dataset.set = '0';
    i.value = fallback || '#9e9e9e';
    el.closest('.color-pick')?.classList.add('unset');
  };

  // Für Tests und das Prüfskript
  window.__eventsParse = (src) => { const c = compiled(src); if (c.err) throw new Error(c.err); return c.ok; };
})();
