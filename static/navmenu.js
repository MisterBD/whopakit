/* Whopakit header menu (app, agent page, play page).
   1. Dropdown: <div class="tmenu" data-tmenu><button class="tmenu-btn" aria-expanded="false" aria-controls="..."> + <div class="tmenu-list" hidden>links</div></div>.
      The button opens and closes it; ArrowDown opens it on the first link, arrows, Home and End move, Escape closes it and
      gives the focus back to the button, a click outside or leaving it with Tab closes it. The button shows the active state
      when the current page is one of its links (class "on" or aria-current="page", set by sp.js or written in the page).
   2. Adaptive row (nav lot, 11/12): <nav data-navfit> holds the main links in display order, then the "More" menu.
      Every link stays in the row while it fits; what does not fit moves into "More", lowest data-fold first (so "Ask the
      agent" can sit at the end of the row and still be one of the last to fold). Links marked data-nav-extra always live
      in "More". On phones (max-width 640px, same breakpoint as navmenu.css) the button is a sandwich holding every link.
      The fit is measured, not guessed: on resize, on font load and on a language switch (labels change length). */
(function () {
  'use strict';
  const PHONE = '(max-width: 640px)';
  // the menu styles: pages that do not link navmenu.css get it from here (same version string as this script)
  const SELF = document.currentScript && document.currentScript.src;
  let cssReady = null;
  function ensureCss() {
    if (cssReady) return cssReady;
    if (document.querySelector('link[rel="stylesheet"][href*="/navmenu.css"]')) return (cssReady = Promise.resolve());
    const l = document.createElement('link');
    l.rel = 'stylesheet';
    l.href = SELF ? SELF.replace(/navmenu\.js(\?.*)?$/, 'navmenu.css$1') : '/static/navmenu.css';
    cssReady = new Promise((res) => { l.onload = l.onerror = () => res(); });
    document.head.appendChild(l);
    return cssReady;
  }
  function init(root) {
    const btn = root.querySelector('.tmenu-btn'), list = root.querySelector('.tmenu-list');
    if (!btn || !list || root.dataset.tmenuReady) return;
    root.dataset.tmenuReady = '1';
    const links = () => Array.prototype.slice.call(list.querySelectorAll('a'));
    const isOpen = () => !list.hidden;
    function open(focusFirst) {
      list.hidden = false; btn.setAttribute('aria-expanded', 'true'); root.classList.add('open');
      if (focusFirst) { const a = links()[0]; if (a) a.focus(); }
    }
    function close(refocus) {
      if (!isOpen()) return;
      list.hidden = true; btn.setAttribute('aria-expanded', 'false'); root.classList.remove('open');
      if (refocus) btn.focus();
    }
    root.spClose = close;
    btn.addEventListener('click', () => (isOpen() ? close(false) : open(false)));
    btn.addEventListener('keydown', (e) => { if (e.key === 'ArrowDown') { e.preventDefault(); open(true); } });
    list.addEventListener('keydown', (e) => {
      const ls = links(), i = ls.indexOf(document.activeElement);
      if (!ls.length) return;
      if (e.key === 'ArrowDown') { e.preventDefault(); (ls[i + 1] || ls[0]).focus(); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); (ls[i - 1] || ls[ls.length - 1]).focus(); }
      else if (e.key === 'Home') { e.preventDefault(); ls[0].focus(); }
      else if (e.key === 'End') { e.preventDefault(); ls[ls.length - 1].focus(); }
    });
    list.addEventListener('click', (e) => { if (e.target.closest && e.target.closest('a')) close(false); });
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && isOpen()) close(root.contains(document.activeElement)); });
    document.addEventListener('click', (e) => { if (!root.contains(e.target)) close(false); });
    root.addEventListener('focusout', (e) => { if (e.relatedTarget && !root.contains(e.relatedTarget)) close(false); });
    const sync = () => {
      const on = links().some((a) => a.classList.contains('on') || a.getAttribute('aria-current') === 'page');
      btn.classList.toggle('on', on);
    };
    new MutationObserver(sync).observe(list, { subtree: true, childList: true, attributes: true, attributeFilter: ['class', 'aria-current'] });
    sync();
  }

  function fitter(nav) {
    const more = nav.querySelector('.nav-more[data-tmenu]');
    const list = more && more.querySelector('.tmenu-list');
    if (!list || nav.dataset.navfitReady) return;
    nav.dataset.navfitReady = '1';
    const items = Array.prototype.filter.call(nav.children, (el) => el.tagName === 'A');
    const extras = () => list.querySelector('[data-nav-extra]');
    // the current page stays in the row as long as possible
    const isOn = (a) => a.classList.contains('on') || a.getAttribute('aria-current') === 'page';
    const fold = (a) => (isOn(a) ? 8.5 : Number(a.getAttribute('data-fold')) || 0);
    const phone = window.matchMedia ? window.matchMedia(PHONE) : { matches: false };
    let lastW = -1, raf = 0;
    function fit(force) {
      const w = nav.clientWidth;
      if (!force && w === lastW) return;
      lastW = w;
      if (typeof more.spClose === 'function') more.spClose(false);
      // every link back in the row, in its order, before the menu
      items.forEach((a) => nav.insertBefore(a, more));
      nav.classList.remove('nav-folded');
      let folded;
      if (phone.matches) folded = items.slice();
      else {
        const gap = parseFloat(getComputedStyle(nav).columnGap) || 0;
        const widths = new Map(items.map((a) => [a, a.getBoundingClientRect().width]));
        const moreW = more.getBoundingClientRect().width;
        let total = moreW + items.reduce((s, a) => s + widths.get(a) + gap, 0);
        const avail = w - 2;   // a hair of slack: sub-pixel widths and the focus ring
        folded = [];
        items.slice().sort((a, b) => fold(a) - fold(b)).forEach((a) => {
          if (total <= avail) return;
          folded.push(a); total -= widths.get(a) + gap;
        });
        // a short link folded early can come back when a longer one made the room (Map back once Allergens is folded)
        folded.slice().reverse().forEach((a) => {
          if (total + widths.get(a) + gap > avail) return;
          folded.splice(folded.indexOf(a), 1); total += widths.get(a) + gap;
        });
      }
      if (folded.length) {
        nav.classList.add('nav-folded');
        const first = extras();
        items.filter((a) => folded.indexOf(a) >= 0).forEach((a) => list.insertBefore(a, first));
      }
      more.hidden = !list.children.length;
    }
    const schedule = (force) => { cancelAnimationFrame(raf); raf = requestAnimationFrame(() => fit(force)); };
    fit(true);
    if (window.ResizeObserver) new ResizeObserver(() => schedule(false)).observe(nav);
    else window.addEventListener('resize', () => schedule(false));
    if (phone.addEventListener) phone.addEventListener('change', () => schedule(true));
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(() => schedule(true));
    if (window.SPI18n && typeof window.SPI18n.on === 'function') window.SPI18n.on(() => schedule(true));
    ensureCss().then(() => schedule(true));
    // the app marks the current tab after each route: refit when the current link changes
    let onKey = items.filter(isOn).map((a) => a.getAttribute('data-tab')).join();
    new MutationObserver(() => {
      const k = items.filter(isOn).map((a) => a.getAttribute('data-tab')).join();
      if (k !== onKey) { onKey = k; schedule(true); }
    }).observe(nav, { subtree: true, attributes: true, attributeFilter: ['class', 'aria-current'] });
    window.addEventListener('load', () => schedule(true));
  }

  const go = () => {
    Array.prototype.forEach.call(document.querySelectorAll('[data-tmenu]'), init);
    if (document.querySelector('[data-navfit]')) ensureCss();
    Array.prototype.forEach.call(document.querySelectorAll('[data-navfit]'), fitter);
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', go); else go();
})();
