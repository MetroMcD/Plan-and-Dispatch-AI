/* Copyright (C) 2026 René Münz
   SPDX-License-Identifier: AGPL-3.0-or-later */
/* Anleitung „So funktioniert's“: zeigt je eine Station bzw. einen Schritt und fährt im Bild zu der
   Stelle, um die es im gewählten Punkt geht. Inhalt steht im HTML (tools/build_guide.py).
   Adressen: #<id> öffnet Station oder Schritt, in beiden Sprachen gleich. */
(function () {
  const root = document.documentElement, body = document.body;
  const calm = matchMedia('(prefers-reduced-motion: reduce)');
  const narrow = matchMedia('(max-width: 860px)');
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  root.classList.add('js');

  // In der App: Theme wie dort, dazu die Links in die Ansichten
  const app = window.PND_CFG && window.PND_CFG.inApp ? window.PND_CFG : null;
  if (app) {
    try { const t = localStorage.getItem('theme'); if (t === 'light' || t === 'dark') root.dataset.theme = t; } catch (e) { /* gesperrt */ }
    $$('.in-app').forEach(el => { el.hidden = false; });
  }

  let timer = 0, playing = null;

  // ── Kamera: Ausschnitt so groß wie möglich, höchstens etwas über Originalgröße ─────────────
  function aim(scene, n, jump) {
    const stage = scene.querySelector('.stage');
    if (!stage || !stage.clientWidth) return;
    const mark = n ? stage.querySelector(`.mark[data-n="${n}"]`) : null;
    const shot = mark ? mark.closest('.shot') : stage.querySelector('.shot');
    const W = stage.clientWidth, H = stage.clientHeight, w = +shot.dataset.w, h = +shot.dataset.h;
    const base = W / w, ih = h * base, fit = Math.min(1, H / ih);
    let z = fit, cx = W / 2, cy = ih / 2;
    if (mark) {
      const p = k => parseFloat(mark.style[k]) / 100;
      const bw = p('width') * W, bh = p('height') * ih;
      cx = p('left') * W + bw / 2; cy = p('top') * ih + bh / 2;
      z = Math.max(fit, Math.min(1.15 / base, W * .86 / bw, H * .8 / bh));
    }
    const place = (c, size, view) => size * z <= view ? (view - size * z) / 2 : Math.min(0, Math.max(view - size * z, view / 2 - c * z));
    const x = place(cx, W, W), y = place(cy, ih, H);
    const fresh = !shot.classList.contains('on');
    const set = () => { shot.style.setProperty('--x', x + 'px'); shot.style.setProperty('--y', y + 'px'); shot.style.setProperty('--z', z); };
    if (fresh || jump) {                                   // neues Bild: erst ganz zeigen, dann hinfahren
      shot.classList.add('still');
      if (!jump) { const o = [x, y, z]; shot.style.setProperty('--z', fit); shot.style.setProperty('--x', (W - W * fit) / 2 + 'px');
        shot.style.setProperty('--y', Math.max(0, (H - ih * fit) / 2) + 'px'); void o; } else set();
      void shot.offsetWidth; shot.classList.remove('still');
    }
    $$('.shot', stage).forEach(s => s.classList.toggle('on', s === shot));
    $$('.mark', stage).forEach(m => m.classList.toggle('on', m === mark));
    set();
    const cur = stage.querySelector('.cursor');
    cur.classList.toggle('on', !!mark);
    cur.classList.remove('press');
    if (mark) {
      const bw = parseFloat(mark.style.width) / 100 * W * z, bh = parseFloat(mark.style.height) / 100 * ih * z;
      cur.style.setProperty('--cx', Math.min(W - 34, x + cx * z + Math.min(bw * .3, 90)) + 'px');
      cur.style.setProperty('--cy', Math.min(H - 34, y + cy * z + Math.min(bh * .15, 40)) + 'px');
      void cur.offsetWidth; cur.classList.add('press');
    }
  }

  // ── Punkte und Abspielen ────────────────────────────────────────────────────────────────────
  const points = scene => $$('.pt', scene);
  function label(scene, state) {
    const b = scene.querySelector('.play'); if (!b) return;
    b.querySelector('span').textContent = body.dataset[state];
    b.querySelector('path').setAttribute('d', state === 'pause' ? 'M8 5v14M16 5v14' : 'm7 4 13 8-13 8z');
  }
  function stop() {
    clearTimeout(timer);
    if (playing) { const s = playing; playing = null; label(s, points(s).at(-1).hasAttribute('aria-current') ? 'again' : 'play'); }
  }
  function show(scene, n, jump) {
    points(scene).forEach(p => +p.dataset.n === n ? p.setAttribute('aria-current', 'step') : p.removeAttribute('aria-current'));
    aim(scene, n, jump || calm.matches);
  }
  function play(scene, from) {
    stop();
    const all = points(scene); if (!all.length) return;
    playing = scene; label(scene, 'pause');
    (function next(n) {
      show(scene, n);
      timer = setTimeout(() => n < all.length ? next(n + 1) : stop(), 2000 + all[n - 1].textContent.length * 55);
    })(from);
  }

  // ── Stationen und Schritte ──────────────────────────────────────────────────────────────────
  const parts = $$('.part[data-part]').map(el => ({ el, box: el.querySelector('.scenes'), links: $$('.flow a', el), scenes: $$('.scene', el), i: -1 }));
  function place(part) {                                    // schmal: Schritt unter seinen Punkt
    if (part.el.dataset.part !== 'process') return;
    part.scenes.forEach((s, i) => { const to = narrow.matches ? part.links[i].parentElement : part.box; if (s.parentElement !== to) to.append(s); });
  }
  function open(part, i, { go = true, focus = false, push = true, scroll = false } = {}) {
    stop();
    part.i = i;
    part.scenes.forEach((s, k) => s.classList.toggle('on', k === i));
    part.links.forEach((a, k) => k === i ? a.setAttribute('aria-current', 'step') : a.removeAttribute('aria-current'));
    const scene = part.scenes[i];
    if (push) history.replaceState(null, '', '#' + scene.id);
    if (points(scene).length) {
      label(scene, 'play');
      show(scene, go ? 1 : 0, !go);
      if (go && !calm.matches) play(scene, 1);
    }
    if (focus) scene.querySelector('h3').focus({ preventScroll: true });
    const head = part.links[i].getBoundingClientRect(), text = scene.getBoundingClientRect();
    if (scroll || (focus && (head.top < 60 || text.top > innerHeight * .7))) {
      (narrow.matches ? part.links[i] : part.el.querySelector('.flow')).scrollIntoView({ behavior: calm.matches ? 'auto' : 'smooth', block: 'start' });
    }
  }
  const find = id => { for (const p of parts) { const i = p.scenes.findIndex(s => s.id === id); if (i >= 0) return [p, i]; } return null; };

  parts.forEach(part => {
    part.links.forEach((a, i) => a.addEventListener('click', e => { e.preventDefault(); open(part, i, { scroll: narrow.matches }); }));
    part.el.querySelector('.flow').addEventListener('keydown', e => {
      const d = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
      const to = part.links.indexOf(document.activeElement) + (d || 0);
      if (!d || !part.links[to]) return;
      e.preventDefault(); part.links[to].focus(); open(part, to);
    });
    part.scenes.forEach((scene, i) => {
      points(scene).forEach(p => p.addEventListener('click', () => { stop(); show(scene, +p.dataset.n); label(scene, 'play'); }));
      scene.querySelector('.go-prev').addEventListener('click', () => open(part, i - 1, { focus: true }));
      scene.querySelector('.go-next').addEventListener('click', () => {
        if (i + 1 < part.scenes.length) return open(part, i + 1, { focus: true });
        stop();
        const done = document.getElementById('ende'), end = done || document.getElementById('prozess');   // ohne Abschluss auf der Webseite
        end.scrollIntoView({ behavior: calm.matches ? 'auto' : 'smooth', block: done ? 'center' : 'start' }); end.focus({ preventScroll: true });
      });
      const b = scene.querySelector('.play'); if (!b) return;
      b.addEventListener('click', () => {
        if (playing === scene) return stop();
        const all = points(scene), at = all.findIndex(p => p.hasAttribute('aria-current'));
        play(scene, at < 0 || at === all.length - 1 ? 1 : at + 1);
      });
      scene.querySelector('.full').addEventListener('click', () => {
        stop();
        const img = scene.querySelector('.shot.on img'), z = document.getElementById('zoom');
        z.querySelector('img')?.remove(); z.append(Object.assign(new Image(), { src: img.currentSrc || img.src, alt: '' })); z.showModal();
      });
    });
    // Phasen als Zwischenzeilen für die schmale Ansicht
    $$('.flow li[data-phase]', part.el).forEach(li => {
      const h = document.createElement('div'); h.className = 'ph'; h.textContent = li.dataset.phase;
      const s = document.createElement('span'); s.textContent = li.dataset.who; h.append(s); li.prepend(h);
    });
    place(part);
  });

  const zoom = document.getElementById('zoom');
  zoom.addEventListener('click', () => zoom.close());
  document.getElementById('start').addEventListener('click', e => { e.preventDefault(); open(parts[0], 0, { scroll: true }); });
  $$('.langs a').forEach(a => a.addEventListener('click', () => { a.href = a.getAttribute('href').split('#')[0] + location.hash; }));

  // Begrüßungsmail kopieren (nur in der App); ohne https gibt es navigator.clipboard nicht, dann über die Markierung
  const copy = document.getElementById('mail-copy'), mail = document.getElementById('mail-text');
  copy?.addEventListener('click', async () => {
    try { await navigator.clipboard.writeText(mail.textContent); }
    catch (e) { getSelection().selectAllChildren(mail); if (!document.execCommand('copy')) return; }
    const was = copy.textContent; copy.textContent = body.dataset.copied;
    setTimeout(() => { copy.textContent = was; }, 2000);
  });

  const wanted = () => find(decodeURIComponent(location.hash.slice(1)));
  const first = wanted();
  // Vorgewählt ist der erste ausgearbeitete Schritt
  parts.forEach(p => { if (!first || first[0] !== p) open(p, Math.max(0, p.scenes.findIndex(s => points(s).length)), { go: false, push: false }); });
  if (first) open(first[0], first[1], { push: false, scroll: true });
  addEventListener('hashchange', () => { const f = wanted(); if (f && f[0].i !== f[1]) open(f[0], f[1], { push: false, scroll: true }); });
  addEventListener('visibilitychange', () => { if (document.hidden) stop(); });
  const redo = () => parts.forEach(p => {
    place(p);
    const s = p.scenes[p.i], c = s.querySelector('.pt[aria-current]');
    if (points(s).length) aim(s, c ? +c.dataset.n : 0, true);
  });
  new ResizeObserver(redo).observe(document.querySelector('main'));
})();
