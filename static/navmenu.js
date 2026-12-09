/* Whopakit header: the "Explore" menu that groups the secondary pages (app and agent page).
   Markup: <div class="tmenu" data-tmenu><button class="tmenu-btn" aria-expanded="false" aria-controls="..."> + <div class="tmenu-list" hidden>links</div></div>.
   The button opens and closes it; ArrowDown opens it on the first link, arrows, Home and End move, Escape closes it and
   gives the focus back to the button, a click outside or leaving it with Tab closes it. The button shows the active state
   when the current page is one of its links (class "on" or aria-current="page", set by sp.js or written in the page).
   Below 1181 px the CSS (i18n.css) hides the button and shows the links inline in the scrollable tab row. */
(function () {
  'use strict';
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
    new MutationObserver(sync).observe(list, { subtree: true, attributes: true, attributeFilter: ['class', 'aria-current'] });
    sync();
  }
  const go = () => Array.prototype.forEach.call(document.querySelectorAll('[data-tmenu]'), init);
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', go); else go();
})();
