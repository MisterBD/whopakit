/* Whopakit i18n: no framework, works on the FastAPI app and on the static copy.
   Dictionaries: static/i18n/<lang>.json, flat keys, English (en.json) is the reference and the fallback.
   Plurals: key.one / key.few / key.many / key.other, chosen with Intl.PluralRules from vars.n.
   SPI18n.t(key, vars)  plain text (for textContent, attributes set through the DOM)
   SPI18n.h(key, vars)  HTML: the template is escaped unless the key ends in _html (trusted markup from our JSON),
                        variables are always escaped, except values wrapped with SPI18n.raw(html).
   Static HTML: data-i18n="key" (textContent, or innerHTML for a key ending in _html),
                data-i18n-attr="placeholder:key;aria-label:key2".
   Language: ?lang=xx, then localStorage, then navigator.languages, then en. Change: SPI18n.set(l), event "sp:langchange". */
(function () {
  'use strict';
  const LANGS = [['en', 'English'], ['fr', 'Français'], ['de', 'Deutsch'], ['es', 'Español'], ['it', 'Italiano'], ['pl', 'Polski'], ['nl', 'Nederlands'], ['pt', 'Português']];
  const CODES = LANGS.map((l) => l[0]);
  // Intl locale per language: British English for European dates (29 Jan 2025) and the European Portuguese norm
  const INTL = { en: 'en-GB', fr: 'fr-FR', de: 'de-DE', es: 'es-ES', it: 'it-IT', pl: 'pl-PL', nl: 'nl-NL', pt: 'pt-PT' };
  const STORE_KEY = 'sp-lang';
  const script = document.currentScript;
  let BASE = '/static/i18n/', VER = '';
  try { const u = new URL(script.src, location.href); BASE = u.href.replace(/[^/]*$/, '').replace(/\?.*$/, ''); VER = u.search || ''; } catch (e) { /* keep defaults */ }

  const storeGet = () => { try { return localStorage.getItem(STORE_KEY); } catch (e) { return null; } };
  const storeSet = (v) => { try { localStorage.setItem(STORE_KEY, v); return true; } catch (e) { return false; } };
  const normLang = (l) => { l = String(l || '').toLowerCase().slice(0, 2); return CODES.indexOf(l) >= 0 ? l : null; };
  function pick() {
    let q = null;
    try { q = new URLSearchParams(location.search).get('lang'); } catch (e) { /* old browser */ }
    const fromUrl = normLang(q);
    if (fromUrl) { storeSet(fromUrl); return fromUrl; }
    const saved = normLang(storeGet());
    if (saved) return saved;
    const nav = (navigator.languages && navigator.languages.length) ? navigator.languages : [navigator.language];
    for (const l of nav) { const n = normLang(l); if (n) return n; }
    return 'en';
  }

  let lang = pick();
  const dicts = {};
  let cur = {}, en = {};
  function load(l) {
    if (dicts[l]) return Promise.resolve(dicts[l]);
    return fetch(BASE + l + '.json' + VER)
      .then((r) => { if (!r.ok) throw new Error(r.status + ' ' + l + '.json'); return r.json(); })
      .then((j) => (dicts[l] = j))
      .catch((e) => { console.warn('i18n:', e.message || e); return (dicts[l] = {}); });
  }

  // ---------------------------------------------------------------- formatting
  const cache = {};
  const memo = (k, make) => cache[k] || (cache[k] = make());
  const loc = () => INTL[lang] || 'en-GB';
  const plural = (n) => { try { return memo('pr|' + lang, () => new Intl.PluralRules(loc())).select(n); } catch (e) { return n === 1 ? 'one' : 'other'; } };
  function num(n, opts) {
    n = Number(n == null ? 0 : n);
    if (!isFinite(n)) return String(n);
    try { return memo('nf|' + lang + '|' + JSON.stringify(opts || {}), () => new Intl.NumberFormat(loc(), opts)).format(n); } catch (e) { return String(n); }
  }
  // dates: "2025-01-29" read as a calendar day (UTC), formatted in the active language
  function date(s, opts) {
    const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(s || ''));
    if (!m) return String(s == null ? '' : s);
    const d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
    const o = Object.assign({ day: 'numeric', month: 'short', year: 'numeric' }, opts || {}, { timeZone: 'UTC' });
    try { return memo('df|' + lang + '|' + JSON.stringify(o), () => new Intl.DateTimeFormat(loc(), o)).format(d); } catch (e) { return m[0]; }
  }
  function dateTime(d, opts) {
    try { return memo('dt|' + lang + '|' + JSON.stringify(opts || {}), () => new Intl.DateTimeFormat(loc(), opts)).format(d); } catch (e) { return String(d); }
  }
  // countries: an ISO code (FR) or an English name from Open Food Facts (France) -> name in the active language
  let enNames = null;
  const ALIAS = { uk: 'GB', 'great britain': 'GB', england: 'GB', scotland: 'GB', wales: 'GB', 'czech republic': 'CZ', uae: 'AE', usa: 'US', 'united states of america': 'US',
    'the netherlands': 'NL', holland: 'NL', turkey: 'TR', macedonia: 'MK', 'republic of macedonia': 'MK', russia: 'RU', 'south korea': 'KR', 'ivory coast': 'CI', 'french guiana': 'GF', swaziland: 'SZ', el: 'GR' };
  const RETIRED = new Set(['AN', 'BU', 'CS', 'DD', 'DY', 'FX', 'HV', 'NH', 'RH', 'SU', 'TP', 'UK', 'VD', 'YD', 'YU', 'ZR']);
  function nameToCode(name) {
    const k = String(name || '').trim().toLowerCase();
    if (!k) return null;
    if (ALIAS[k]) return ALIAS[k];
    if (!enNames) {
      enNames = {};
      try {
        const dn = new Intl.DisplayNames(['en'], { type: 'region' });
        for (let a = 65; a <= 90; a++) for (let b = 65; b <= 90; b++) {
          const c = String.fromCharCode(a, b);
          let nm = null;
          try { nm = dn.of(c); } catch (e) { nm = null; }
          // retired codes share a name with the current one ("France": FR and FX, "Serbia": RS and YU): keep the current code
          if (nm && nm !== c && !RETIRED.has(c)) enNames[nm.toLowerCase()] = c;
        }
      } catch (e) { /* no DisplayNames: names stay as given */ }
    }
    return enNames[k] || null;
  }
  // ISO code of a country given as a code or an English name ("France", "UK" -> GB), '' when unknown (flags, nav lot 11/12)
  function countryCode(x) {
    const s = String(x == null ? '' : x).trim();
    if (!s) return '';
    let code = /^[A-Za-z]{2}$/.test(s) ? s.toUpperCase() : nameToCode(s);
    if (code === 'UK') code = 'GB';
    if (code === 'EL') code = 'GR';
    return code || '';
  }
  function country(x) {
    const s = String(x == null ? '' : x).trim();
    if (!s) return '';
    let code = /^[A-Za-z]{2}$/.test(s) ? s.toUpperCase() : nameToCode(s);
    if (code === 'UK') code = 'GB';
    if (code === 'EL') code = 'GR';
    if (!code) return s;
    try {
      const nm = memo('dn|' + lang, () => new Intl.DisplayNames([loc()], { type: 'region' })).of(code);
      return nm && nm !== code ? nm : s;
    } catch (e) { return s; }
  }

  // ---------------------------------------------------------------- lookup
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  function lookup(key, vars) {
    if (vars && typeof vars.n === 'number') {
      const c = cur[key + '.' + plural(vars.n)];
      if (c != null) return c;
      if (cur[key + '.other'] != null) return cur[key + '.other'];
      const e = en[key + '.' + (vars.n === 1 ? 'one' : 'other')];
      if (e != null) return e;
      if (en[key + '.other'] != null) return en[key + '.other'];
    }
    if (cur[key] != null) return cur[key];
    if (en[key] != null) return en[key];
    return key;
  }
  function fill(tpl, vars, html) {
    if (!vars) return tpl;
    return String(tpl).replace(/\{(\w+)\}/g, (m, k) => {
      if (!(k in vars)) return m;
      const v = vars[k];
      if (v && typeof v === 'object' && '__html' in v) return html ? v.__html : String(v.__html).replace(/<[^>]*>/g, '');
      const s = typeof v === 'number' ? num(v) : String(v == null ? '' : v);
      return html ? esc(s) : s;
    });
  }
  // Italian: the article elides before a day that starts with a vowel sound (dall'8, l'11, dell'1); dates arrive as variables
  const IT_ELIDE = { il: "l'", al: "all'", dal: "dall'", del: "dell'", nel: "nell'", sul: "sull'" };
  const polish = (s) => lang !== 'it' ? s : s.replace(/(^|[\s>(])(il|al|dal|del|nel|sul) (1|8|11)(?=[\s<])/g, (m, pre, art, d) => pre + IT_ELIDE[art] + d);
  const t = (key, vars) => polish(fill(lookup(key, vars), vars, false));
  const h = (key, vars) => { const tpl = lookup(key, vars); return polish(fill(/_html$/.test(key) ? tpl : esc(tpl), vars, true)); };
  const raw = (html) => ({ __html: String(html) });
  const has = (key) => cur[key] != null || en[key] != null;

  // ---------------------------------------------------------------- DOM
  function apply(root) {
    root = root || document;
    root.querySelectorAll('[data-i18n]').forEach((el) => {
      const k = el.getAttribute('data-i18n');
      if (/_html$/.test(k)) el.innerHTML = h(k); else el.textContent = t(k);
    });
    root.querySelectorAll('[data-i18n-attr]').forEach((el) => {
      el.getAttribute('data-i18n-attr').split(';').forEach((pair) => {
        const i = pair.indexOf(':');
        if (i < 1) return;
        const attr = pair.slice(0, i).trim(), k = pair.slice(i + 1).trim();
        if (attr && k) el.setAttribute(attr, t(k));
      });
    });
  }

  // ---------------------------------------------------------------- language switcher (code + menu, names in their own language)
  const GLOBE = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.6 2.6 3.8 5.6 3.8 9s-1.2 6.4-3.8 9c-2.6-2.6-3.8-5.6-3.8-9S9.4 5.6 12 3z"/></svg>';
  const CARET = '<svg class="caret" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg>';
  const switchers = [];
  function mount(host) {
    if (!host || host.querySelector('.sp-lang')) return;
    const box = document.createElement('div');
    box.className = 'sp-lang';
    const btn = document.createElement('button');
    btn.type = 'button'; btn.className = 'sp-lang-btn';
    btn.setAttribute('aria-haspopup', 'menu'); btn.setAttribute('aria-expanded', 'false');
    const menu = document.createElement('ul');
    menu.className = 'sp-lang-menu'; menu.setAttribute('role', 'menu'); menu.hidden = true;
    LANGS.forEach(([code, name]) => {
      const li = document.createElement('li'); li.setAttribute('role', 'none');
      const b = document.createElement('button');
      b.type = 'button'; b.setAttribute('role', 'menuitemradio'); b.setAttribute('lang', code); b.dataset.lang = code;
      b.innerHTML = `<span class="n">${esc(name)}</span><span class="c">${code.toUpperCase()}</span>`;
      b.addEventListener('click', () => { close(true); set(code); });
      li.appendChild(b); menu.appendChild(li);
    });
    const items = () => [...menu.querySelectorAll('button')];
    function open() {
      menu.hidden = false; btn.setAttribute('aria-expanded', 'true');
      const on = items().find((b) => b.dataset.lang === lang) || items()[0];
      on.focus();
    }
    function close(focusBtn) { if (menu.hidden) return; menu.hidden = true; btn.setAttribute('aria-expanded', 'false'); if (focusBtn) btn.focus(); }
    btn.addEventListener('click', (e) => { e.stopPropagation(); if (menu.hidden) open(); else close(false); });
    btn.addEventListener('keydown', (e) => { if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); open(); } });
    menu.addEventListener('keydown', (e) => {
      const list = items(), i = list.indexOf(document.activeElement);
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(true); }
      else if (e.key === 'ArrowDown') { e.preventDefault(); list[(i + 1) % list.length].focus(); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); list[(i - 1 + list.length) % list.length].focus(); }
      else if (e.key === 'Home') { e.preventDefault(); list[0].focus(); }
      else if (e.key === 'End') { e.preventDefault(); list[list.length - 1].focus(); }
      else if (e.key === 'Tab') close(false);
    });
    document.addEventListener('click', (e) => { if (!box.contains(e.target)) close(false); });
    box.append(btn, menu);
    host.appendChild(box);
    const sync = () => {
      btn.innerHTML = GLOBE + `<span class="code">${lang.toUpperCase()}</span>` + CARET;
      const label = t('lang.menu');
      btn.setAttribute('aria-label', label + ': ' + (LANGS.find((l) => l[0] === lang) || LANGS[0])[1]);
      btn.title = label;
      menu.setAttribute('aria-label', label);
      items().forEach((b) => b.setAttribute('aria-checked', String(b.dataset.lang === lang)));
    };
    switchers.push(sync);
    sync();
  }

  // ---------------------------------------------------------------- change
  const listeners = [];
  function set(l) {
    l = normLang(l) || 'en';
    const saved = storeSet(l);
    return load(l).then(() => {
      if (l === lang) return;
      lang = l; cur = dicts[l] || {};
      document.documentElement.lang = l;
      try {
        const u = new URL(location.href);
        if (u.searchParams.has('lang') || !saved) { u.searchParams.set('lang', l); history.replaceState(history.state, '', u.pathname + u.search + u.hash); }
      } catch (e) { /* keep the URL */ }
      apply(document);
      keepLangInLinks();
      switchers.forEach((f) => f());
      listeners.forEach((f) => { try { f(l); } catch (e) { console.error(e); } });
      window.dispatchEvent(new CustomEvent('sp:langchange', { detail: { lang: l } }));
    });
  }
  // when the browser refuses localStorage, carry ?lang= on links to the other Whopakit pages
  function keepLangInLinks() {
    if (storeSet(lang)) return;
    document.querySelectorAll('a[href]').forEach((a) => {
      const href = a.getAttribute('href');
      if (!/^\/(#|static\/agent\/|static\/galaxy\/|$)/.test(href)) return;
      try { const u = new URL(href, location.href); u.searchParams.set('lang', lang); a.setAttribute('href', u.pathname + u.search + u.hash); } catch (e) { /* leave it */ }
    });
  }

  const ready = Promise.all([load('en'), lang === 'en' ? null : load(lang)]).then(() => {
    en = dicts.en || {}; cur = dicts[lang] || {};
    document.documentElement.lang = lang;
    apply(document);
    document.querySelectorAll('[data-sp-lang]').forEach(mount);
    keepLangInLinks();
  });

  window.SPI18n = {
    ready, t, h, raw, has, num, date, dateTime, country, countryCode, esc, apply, mount, set,
    lang: () => lang, locale: loc, langs: LANGS,
    on: (f) => { listeners.push(f); },
  };
})();
