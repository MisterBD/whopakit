/* Whopakit pitch deck engine: scale to window, keys, click, swipe, #n or #id, fullscreen, print, hidden slides (data-hidden, ?preview). No dependency. */
(function(){
  var stage = document.getElementById('stage');
  // slides marked data-hidden stay out of the deck (and of the counter); ?preview shows them too
  var preview = /[?&]preview\b/.test(location.search);
  if (preview) Array.prototype.forEach.call(stage.querySelectorAll('.slide[data-hidden]'), function(s){ s.removeAttribute('data-hidden'); s.setAttribute('data-preview', ''); });
  var slides = Array.prototype.slice.call(stage.querySelectorAll('.slide:not([data-hidden])'));
  var N = slides.length, cur = -1;
  var reduced = window.matchMedia('(prefers-reduced-motion: reduce)');
  var count = document.getElementById('count'), bar = document.getElementById('progress');
  var phone = window.matchMedia('screen and (max-width: 820px)');

  // slide 4: 10x10 grid of products, one named in the notice
  var pg = document.getElementById('pgrid');
  if (pg) { var h = ''; for (var k = 0; k < 100; k++) h += '<span class="' + (k === 23 ? 'hot' : '') + '"><span class="ico i-product"></span></span>'; pg.innerHTML = h; }

  function fit(){
    if (phone.matches) {
      stage.style.transform = '';
      var w = Math.min(document.documentElement.clientWidth || window.innerWidth, (window.screen && window.screen.width) || 9999, window.innerWidth);
      document.documentElement.style.setProperty('--z', String(Math.min(1, w / 820)));
      return;
    }
    var s = Math.min(window.innerWidth / 1600, window.innerHeight / 900);
    stage.style.transform = 'translate(-50%,-50%) scale(' + s + ')';
  }

  // #3 = third slide; #europe = the slide with that id
  function hashIndex(){
    var h = (location.hash || '').replace('#', '');
    if (/^\d+$/.test(h)) return Math.max(0, Math.min(N - 1, parseInt(h, 10) - 1));
    if (h) { for (var i = 0; i < N; i++) if (slides[i].id === h) return i; }
    return 0;
  }

  function ui(n){
    count.textContent = (n + 1) + ' / ' + N;
    bar.style.width = ((n + 1) / N * 100) + '%';
    document.title = 'Whopakit · ' + (slides[n].getAttribute('data-title') || 'Pitch deck');
  }

  function go(n, opts){
    n = Math.max(0, Math.min(N - 1, n));
    opts = opts || {};
    if (phone.matches) {
      if (opts.scroll !== false) slides[n].scrollIntoView({behavior: (opts.instant || reduced.matches) ? 'auto' : 'smooth', block: 'start'});
      cur = n; ui(n);
      setHash(n);
      return;
    }
    if (n === cur) return;
    slides.forEach(function(s, i){
      var on = i === n;
      s.classList.toggle('active', on);
      s.setAttribute('aria-hidden', on ? 'false' : 'true');
    });
    cur = n; ui(n);
    setHash(n);
  }
  function setHash(n){ var h = '#' + (n + 1); if (slides[n].id && location.hash === '#' + slides[n].id) return; if (location.hash !== h) history.replaceState(null, '', location.pathname + location.search + h); }
  function next(){ go(cur + 1); }
  function prev(){ go(cur - 1); }

  document.addEventListener('keydown', function(e){
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    var k = e.key;
    // Enter and Space keep their meaning on a focused link or button (keyboard users can open the demo links)
    var t = e.target && e.target.closest ? e.target.closest('a,button,input,textarea,select,[contenteditable]') : null;
    if (t && (k === 'Enter' || k === ' ')) return;
    if (t && /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName)) return;
    if (k === 'ArrowRight' || k === 'ArrowDown' || k === 'PageDown' || (k === ' ' && !e.shiftKey) || k === 'Enter') { e.preventDefault(); next(); }
    else if (k === 'ArrowLeft' || k === 'ArrowUp' || k === 'PageUp' || (k === ' ' && e.shiftKey) || k === 'Backspace') { e.preventDefault(); prev(); }
    else if (k === 'Home') { e.preventDefault(); go(0); }
    else if (k === 'End') { e.preventDefault(); go(N - 1); }
    else if (k === 'f' || k === 'F') { e.preventDefault(); fullscreen(); }
  });

  function fullscreen(){
    try {
      if (!document.fullscreenElement) { var r = document.documentElement.requestFullscreen; if (r) r.call(document.documentElement).catch(function(){}); }
      else if (document.exitFullscreen) document.exitFullscreen().catch(function(){});
    } catch (err) {}
  }

  // click: left third goes back, the rest goes forward (links and buttons keep working)
  document.getElementById('deck').addEventListener('click', function(e){
    if (phone.matches) return;
    if (e.target.closest('a,button,input,textarea')) return;
    if (window.getSelection && String(window.getSelection()).length) return;
    if (e.clientX < window.innerWidth * 0.3) prev(); else next();
  });

  // swipe
  var tx = null, ty = null;
  document.addEventListener('touchstart', function(e){ if (phone.matches) return; var t = e.changedTouches[0]; tx = t.clientX; ty = t.clientY; }, {passive: true});
  document.addEventListener('touchend', function(e){
    if (phone.matches || tx === null) return;
    var t = e.changedTouches[0], dx = t.clientX - tx, dy = t.clientY - ty; tx = null;
    if (Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy)) { if (dx < 0) next(); else prev(); }
  }, {passive: true});

  document.getElementById('next').addEventListener('click', next);
  document.getElementById('prev').addEventListener('click', prev);
  document.getElementById('fs').addEventListener('click', fullscreen);

  window.addEventListener('hashchange', function(){ go(hashIndex()); });
  window.addEventListener('resize', fit);
  if (phone.addEventListener) phone.addEventListener('change', function(){ fit(); var n = cur; cur = -1; go(n, {instant: true}); });

  // phone: counter follows the scroll
  if ('IntersectionObserver' in window) {
    var io = new IntersectionObserver(function(entries){
      if (!phone.matches) return;
      entries.forEach(function(en){ if (en.isIntersecting) { var i = slides.indexOf(en.target); cur = i; ui(i); } });
    }, {rootMargin: '-45% 0px -45% 0px'});
    slides.forEach(function(s){ io.observe(s); });
  }

  // hide controls when the mouse rests
  var idleT = null;
  function wake(){ document.body.classList.remove('idle'); clearTimeout(idleT); idleT = setTimeout(function(){ if (!phone.matches) document.body.classList.add('idle'); }, 2600); }
  document.addEventListener('mousemove', wake); wake();

  // print: every slide shown (handled in CSS); keep the stage unscaled
  window.addEventListener('beforeprint', function(){ stage.style.transform = 'none'; });
  window.addEventListener('afterprint', fit);

  fit();
  go(hashIndex(), {instant: true});
})();
