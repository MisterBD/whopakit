/* Whopakit: barcode scanner and app install (PWA). No framework.
   window.SPScan.open(mode)  mode = camera (default) | type | photo. Any element with data-scan="camera|type|photo" opens it.
   Camera: native BarcodeDetector when it reads EAN-13 (Chrome on Android), otherwise @zxing/library, lazy-loaded from jsDelivr
   (exact version + SRI). A photo of the barcode goes through the same decoders. On success: short vibration, the camera is
   released, then #/product/<barcode>. The camera is also released on close, on route change and when the page is hidden.
   Android back closes the scanner (one history entry while it is open).
   PWA: registers /static/sw.js with scope "/" when the server allows it (header Service-Worker-Allowed: /), shows
   [data-install] buttons when the browser offers installation (html.can-install), the iPhone hint (html.ios-install). */
(function () {
  'use strict';
  const I = window.SPI18n;
  const t = (k, v) => (I ? I.t(k, v) : k);
  const html = document.documentElement;
  const ZX_URL = 'https://cdn.jsdelivr.net/npm/@zxing/library@0.21.3/umd/index.min.js';
  const ZX_SRI = 'sha384-BzBxP10ZE72aitqj5UMmUsbKFliP/DZqA8Wq+BNNhlIJDGoEd1tpkMYXOg9+n6sB';
  const NATIVE_FORMATS = ['ean_13', 'ean_8', 'upc_a', 'upc_e'];

  // ------------------------------------------------------------ barcodes
  const digits = (s) => String(s == null ? '' : s).replace(/\D/g, '');
  /* GS1 check digit, for GTIN-8, 12, 13 and 14 */
  function gtinOk(c) {
    if (!/^\d+$/.test(c) || [8, 12, 13, 14].indexOf(c.length) < 0 || /^0+$/.test(c)) return false;
    let sum = 0;
    for (let i = c.length - 2, w = 3; i >= 0; i--, w = 4 - w) sum += (+c[i]) * w;
    return (10 - (sum % 10)) % 10 === +c[c.length - 1];
  }
  const checkDigit = (body) => { let sum = 0; for (let i = body.length - 1, w = 3; i >= 0; i--, w = 4 - w) sum += (+body[i]) * w; return String((10 - (sum % 10)) % 10); };
  /* UPC-E (6, 7 or 8 digits) to UPC-A (12): the products are filed under the long form */
  function upcE2A(raw) {
    let ns = '0', d, chk = null;
    if (raw.length === 6) d = raw;
    else if (raw.length === 7) { ns = raw[0]; d = raw.slice(1); }
    else if (raw.length === 8) { ns = raw[0]; d = raw.slice(1, 7); chk = raw[7]; }
    else return null;
    if (ns !== '0' && ns !== '1') return null;
    const [a, b, c, e, f, g] = d.split('');
    let body;
    if (g <= '2') body = ns + a + b + g + '0000' + c + e + f;
    else if (g === '3') body = ns + a + b + c + '00000' + e + f;
    else if (g === '4') body = ns + a + b + c + e + '00000' + f;
    else body = ns + a + b + c + e + f + '0000' + g;
    const cd = checkDigit(body);
    return chk !== null && chk !== cd ? null : body + cd;
  }
  function clean(raw, format) {
    let c = digits(raw);
    if (format === 'upc_e' && c.length <= 8) c = upcE2A(c) || '';
    return gtinOk(c) ? c : '';
  }

  // ------------------------------------------------------------ decoders
  let nativeP = null;
  function nativeDetector() {
    return nativeP || (nativeP = (async () => {
      if (!('BarcodeDetector' in window)) return null;
      try {
        const sup = await window.BarcodeDetector.getSupportedFormats();
        const f = NATIVE_FORMATS.filter((x) => sup.indexOf(x) >= 0);
        return f.indexOf('ean_13') >= 0 ? new window.BarcodeDetector({ formats: f }) : null;
      } catch (e) { return null; }
    })());
  }
  function fromNative(list) {
    const hits = (list || []).map((r) => ({ code: clean(r.rawValue, r.format), format: r.format })).filter((r) => r.code);
    return hits.find((r) => r.format === 'ean_13') || hits[0] || null;
  }
  let zxP = null;
  function loadZX() {
    if (window.ZXing && window.ZXing.MultiFormatReader) return Promise.resolve(window.ZXing);
    return zxP || (zxP = new Promise((resolve, reject) => {
      const s = document.createElement('script');
      s.src = ZX_URL; s.integrity = ZX_SRI; s.crossOrigin = 'anonymous'; s.async = true;
      s.onload = () => (window.ZXing && window.ZXing.MultiFormatReader ? resolve(window.ZXing) : reject(new Error('zxing')));
      s.onerror = () => { zxP = null; s.remove(); reject(new Error('zxing load')); };
      document.head.appendChild(s);
    }));
  }
  function zxReader(ZX, hard) {
    const hints = new Map();
    const F = ZX.BarcodeFormat;
    hints.set(ZX.DecodeHintType.POSSIBLE_FORMATS, [F.EAN_13, F.EAN_8, F.UPC_A, F.UPC_E]);
    if (hard) hints.set(ZX.DecodeHintType.TRY_HARDER, true);
    const r = new ZX.MultiFormatReader();
    r.setHints(hints);
    return r;
  }
  function zxDecode(ZX, reader, canvas) {
    try {
      const bmp = new ZX.BinaryBitmap(new ZX.HybridBinarizer(new ZX.HTMLCanvasElementLuminanceSource(canvas)));
      const res = reader.decodeWithState(bmp);
      const F = ZX.BarcodeFormat, f = res.getBarcodeFormat();
      const format = f === F.EAN_13 ? 'ean_13' : f === F.EAN_8 ? 'ean_8' : f === F.UPC_A ? 'upc_a' : f === F.UPC_E ? 'upc_e' : '';
      const code = clean(res.getText(), format);
      return code ? { code, format } : null;
    } catch (e) {
      return null;   // NotFoundException on every frame without a barcode
    } finally {
      try { reader.reset(); } catch (e) { /* nothing to reset */ }
    }
  }
  const scratch = document.createElement('canvas');
  function drawTo(src, sw, sh, maxSide, crop) {
    const c = crop || { x: 0, y: 0, w: sw, h: sh };
    const k = Math.min(1, maxSide / Math.max(c.w, c.h));
    scratch.width = Math.max(1, Math.round(c.w * k)); scratch.height = Math.max(1, Math.round(c.h * k));
    const ctx = scratch.getContext('2d', { willReadFrequently: true });
    ctx.drawImage(src, c.x, c.y, c.w, c.h, 0, 0, scratch.width, scratch.height);
    return scratch;
  }
  /* a photo of a barcode: native first, then zxing at three sizes (small photos, big photos, far barcodes) */
  async function decodeImage(img) {
    const w = img.naturalWidth || img.width, h = img.naturalHeight || img.height;
    const nd = await nativeDetector();
    if (nd) { try { const r = fromNative(await nd.detect(img)); if (r) return r; } catch (e) { /* fall back to zxing */ } }
    const ZX = await loadZX();
    const reader = zxReader(ZX, true);
    for (const side of [1400, 900, 2200]) {
      const r = zxDecode(ZX, reader, drawTo(img, w, h, side));
      if (r) return r;
      if (Math.max(w, h) <= side) break;
    }
    return null;
  }
  function fileImage(file) {
    return new Promise((resolve, reject) => {
      const url = URL.createObjectURL(file), img = new Image();
      img.onload = () => { URL.revokeObjectURL(url); resolve(img); };
      img.onerror = () => { URL.revokeObjectURL(url); reject(new Error('image')); };
      img.src = url;
    });
  }

  // ------------------------------------------------------------ dialog
  const ICON_X = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg>';
  const ICON_LIGHT = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 2h8l-1 6H9z"/><path d="M9 8v4l-1 3v7h8v-7l-1-3V8"/><path d="M12 14v3"/></svg>';
  const ICON_PHOTO = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 8h3l2-3h6l2 3h3a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1z"/><circle cx="12" cy="13.5" r="3.5"/></svg>';
  const ICON_CAM = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 8V5.5A2.5 2.5 0 0 1 5.5 3H8M16 3h2.5A2.5 2.5 0 0 1 21 5.5V8M21 16v2.5a2.5 2.5 0 0 1-2.5 2.5H16M8 21H5.5A2.5 2.5 0 0 1 3 18.5V16"/><path d="M7 8v8M10 8v8M13.5 8v8M17 8v8"/></svg>';
  let ov = null, box, video, camEl, statusEl, msgEl, msgTxt, retryBtn, camBtn, torchBtn, typeForm, typeIn, typeErr, fileIn;
  let isOpen = false, mode = 'camera', stream = null, timer = 0, running = false, last = null, pushed = false, opener = null, runId = 0;

  function el(tag, attrs, inner) {
    const e = document.createElement(tag);
    Object.keys(attrs || {}).forEach((k) => e.setAttribute(k, attrs[k]));
    if (inner != null) e.innerHTML = inner;
    return e;
  }
  const label = (e, key) => { e.setAttribute('data-i18n', key); e.textContent = t(key); };
  function setStatus(key) { if (!statusEl) return; if (key) label(statusEl, key); else { statusEl.removeAttribute('data-i18n'); statusEl.textContent = ''; } }
  function showMsg(key, retry) {
    label(msgTxt, key); msgEl.hidden = false; retryBtn.hidden = !retry;
  }
  const hideMsg = () => { if (msgEl) msgEl.hidden = true; };

  function build() {
    if (ov) return;
    ov = el('div', { class: 'scan-ov', hidden: '' });
    box = el('div', { class: 'scan-box', role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': 'scan-t' });
    const head = el('div', { class: 'scan-head' });
    const h = el('h2', { id: 'scan-t' }); label(h, 'scan.title');
    const x = el('button', { type: 'button', class: 'scan-x', 'data-i18n-attr': 'aria-label:scan.close;title:scan.close', 'aria-label': t('scan.close'), title: t('scan.close') }, ICON_X);
    x.addEventListener('click', () => close());
    head.append(h, x);

    camEl = el('div', { class: 'scan-cam' });
    video = el('video', { playsinline: '', muted: '', autoplay: '', 'aria-hidden': 'true' });
    video.muted = true;
    const frame = el('div', { class: 'scan-frame', 'aria-hidden': 'true' }, '<i class="c1"></i><i class="c2"></i><i class="c3"></i><i class="c4"></i><i class="laser"></i>');
    statusEl = el('p', { class: 'scan-status', role: 'status', 'aria-live': 'polite' });
    torchBtn = el('button', { type: 'button', class: 'scan-torch', hidden: '', 'aria-pressed': 'false', 'data-i18n-attr': 'aria-label:scan.torch;title:scan.torch', 'aria-label': t('scan.torch'), title: t('scan.torch') }, ICON_LIGHT);
    torchBtn.addEventListener('click', toggleTorch);
    camEl.append(video, frame, statusEl, torchBtn);

    msgEl = el('div', { class: 'scan-msg', hidden: '' });
    msgTxt = el('p', {});
    const acts = el('div', { class: 'scan-macts' });
    retryBtn = el('button', { type: 'button', class: 'btn sm' }); label(retryBtn, 'scan.retry');
    retryBtn.addEventListener('click', () => startCamera());
    acts.append(retryBtn);
    msgEl.append(msgTxt, acts);

    const alt = el('div', { class: 'scan-alt' });
    typeForm = el('form', { class: 'scan-type', novalidate: '', autocomplete: 'off' });
    const lab = el('label', { for: 'scan-code' }); label(lab, 'scan.type_label');
    const row = el('div', { class: 'scan-row' });
    typeIn = el('input', { id: 'scan-code', type: 'text', inputmode: 'numeric', pattern: '[0-9 ]*', maxlength: '18', enterkeyhint: 'go', autocomplete: 'off', spellcheck: 'false', 'aria-describedby': 'scan-err' });
    const go = el('button', { type: 'submit', class: 'btn primary sm' }); label(go, 'scan.type_go');
    row.append(typeIn, go);
    typeErr = el('p', { class: 'scan-err', id: 'scan-err', role: 'alert' });
    typeForm.append(lab, row, typeErr);
    typeForm.addEventListener('submit', onType);
    typeIn.addEventListener('input', () => { typeErr.textContent = ''; typeErr.removeAttribute('data-i18n'); });

    const btns = el('div', { class: 'scan-btns' });
    camBtn = el('button', { type: 'button', class: 'btn sm scan-again', hidden: '' }, ICON_CAM + '<span></span>');
    label(camBtn.querySelector('span'), 'scan.camera');
    camBtn.addEventListener('click', () => { mode = 'camera'; startCamera(); });
    const ph = el('button', { type: 'button', class: 'btn sm' }, ICON_PHOTO + '<span></span>');
    label(ph.querySelector('span'), 'scan.photo');
    ph.addEventListener('click', () => pickPhoto());
    btns.append(camBtn, ph);
    alt.append(typeForm, btns);

    box.append(head, camEl, msgEl, alt);
    ov.append(box);
    ov.addEventListener('click', (e) => { if (e.target === ov) close(); });
    ov.addEventListener('keydown', onKey);
    document.body.appendChild(ov);
  }
  function fileInput() {
    if (fileIn) return fileIn;
    fileIn = el('input', { type: 'file', accept: 'image/*', capture: 'environment', class: 'scan-file', tabindex: '-1', 'aria-hidden': 'true' });
    fileIn.addEventListener('change', () => { const f = fileIn.files && fileIn.files[0]; fileIn.value = ''; if (f) readPhoto(f); });
    document.body.appendChild(fileIn);
    return fileIn;
  }
  function onKey(e) {
    if (e.key === 'Escape') { e.preventDefault(); close(); return; }
    if (e.key !== 'Tab') return;
    const f = [...box.querySelectorAll('button:not([hidden]),input,a[href]')].filter((x) => x.offsetParent !== null && !x.disabled);
    if (!f.length) return;
    const first = f[0], lastEl = f[f.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); lastEl.focus(); }
    else if (!e.shiftKey && document.activeElement === lastEl) { e.preventDefault(); first.focus(); }
  }

  // ------------------------------------------------------------ camera
  function stopCamera() {
    running = false; runId++;
    clearTimeout(timer); timer = 0;
    if (stream) { stream.getTracks().forEach((tr) => { try { tr.stop(); } catch (e) { /* already stopped */ } }); stream = null; }
    if (video) { try { video.pause(); } catch (e) { /* not playing */ } video.srcObject = null; }
    if (camEl) camEl.classList.remove('live');
    if (torchBtn) { torchBtn.hidden = true; torchBtn.setAttribute('aria-pressed', 'false'); }
  }
  function camError(e) {
    const n = e && e.name;
    const key = n === 'NotAllowedError' || n === 'SecurityError' || n === 'PermissionDeniedError' ? 'scan.err_denied'
      : n === 'NotFoundError' || n === 'OverconstrainedError' || n === 'DevicesNotFoundError' ? 'scan.err_nocam'
      : n === 'NotReadableError' || n === 'TrackStartError' || n === 'AbortError' ? 'scan.err_busy' : 'scan.err_generic';
    camEl.classList.add('off'); camBtn.hidden = true;
    showMsg(key, key !== 'scan.err_nocam');
    setStatus('');
  }
  async function startCamera() {
    stopCamera(); hideMsg();
    const my = runId;
    camEl.classList.remove('off'); camBtn.hidden = true;
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      camEl.classList.add('off'); showMsg(window.isSecureContext === false ? 'scan.err_insecure' : 'scan.err_nocam', false);
      return;
    }
    setStatus('scan.starting');
    const nativeQ = nativeDetector();
    let s;
    try {
      s = await navigator.mediaDevices.getUserMedia({ audio: false, video: { facingMode: { ideal: 'environment' }, width: { ideal: 1280 }, height: { ideal: 720 } } });
    } catch (e) {
      if (my === runId && isOpen) camError(e);
      return;
    }
    if (my !== runId || !isOpen || document.hidden) { s.getTracks().forEach((tr) => tr.stop()); return; }
    stream = s;
    video.srcObject = s;
    try { await video.play(); } catch (e) { /* autoplay with muted + playsinline: the frames still arrive */ }
    if (my !== runId) return;
    camEl.classList.add('live');
    const track = s.getVideoTracks()[0];
    try {
      const caps = track && track.getCapabilities ? track.getCapabilities() : {};
      if (caps.focusMode && caps.focusMode.indexOf('continuous') >= 0) track.applyConstraints({ advanced: [{ focusMode: 'continuous' }] }).catch(() => {});
      torchBtn.hidden = !caps.torch;
    } catch (e) { /* no capabilities API */ }
    const native = await nativeQ;
    let ZX = null, reader = null;
    if (!native) {
      setStatus('scan.loading_lib');
      try { ZX = await loadZX(); } catch (e) {
        if (my === runId) { stopCamera(); camEl.classList.add('off'); showMsg('scan.err_lib', true); }
        return;
      }
      if (my !== runId) return;
      reader = zxReader(ZX, false);
    }
    setStatus('scan.hint');
    running = true; last = null;
    const tick = async () => {
      if (!running || my !== runId) return;
      let hit = null;
      if (video.readyState >= 2 && video.videoWidth) {
        const vw = video.videoWidth, vh = video.videoHeight;
        if (native) {
          try { hit = fromNative(await native.detect(video)); } catch (e) { hit = null; }
        } else {
          // the middle band of the picture, where the frame is drawn
          const crop = { x: 0, y: Math.round(vh * 0.2), w: vw, h: Math.round(vh * 0.6) };
          hit = zxDecode(ZX, reader, drawTo(video, vw, vh, 960, crop));
        }
      }
      if (!running || my !== runId) return;
      if (hit) {
        // the JS decoder can misread one frame: the same code twice in a row before we leave
        if (native || (last && last.code === hit.code && Date.now() - last.t < 2500)) { found(hit.code); return; }
        last = { code: hit.code, t: Date.now() };
      }
      timer = setTimeout(tick, native ? 100 : 140);
    };
    tick();
  }
  async function toggleTorch() {
    const track = stream && stream.getVideoTracks()[0];
    if (!track) return;
    const on = torchBtn.getAttribute('aria-pressed') !== 'true';
    try { await track.applyConstraints({ advanced: [{ torch: on }] }); torchBtn.setAttribute('aria-pressed', String(on)); } catch (e) { torchBtn.hidden = true; }
  }

  // ------------------------------------------------------------ typed code, photo
  function onType(e) {
    e.preventDefault();
    const c = digits(typeIn.value);
    if (c.length < 8 || c.length > 14) { label(typeErr, 'scan.type_bad'); typeIn.focus(); return; }
    const code = c.length <= 8 && /^[01]/.test(c) && !gtinOk(c) ? (upcE2A(c) || c) : c;
    if (!gtinOk(code)) { label(typeErr, 'scan.type_check'); typeIn.focus(); return; }
    found(code, true);
  }
  function pickPhoto() {
    // the click must stay inside the user gesture: no await before it
    fileInput().click();
  }
  async function readPhoto(file) {
    open('photo');
    stopCamera(); hideMsg();
    camEl.classList.remove('off'); camEl.classList.add('busy');
    setStatus('scan.photo_reading');
    let r = null, failed = false;
    try { r = await decodeImage(await fileImage(file)); } catch (e) { failed = true; }
    if (!isOpen) return;
    camEl.classList.remove('busy');
    if (r) { found(r.code); return; }
    camEl.classList.add('off'); setStatus('');
    showMsg(failed && !window.ZXing && !('BarcodeDetector' in window) ? 'scan.err_lib' : 'scan.photo_none', false);
    camBtn.hidden = false;
  }

  // ------------------------------------------------------------ open, close, success
  function open(m) {
    build();
    mode = m || 'camera';
    if (!isOpen) {
      isOpen = true;
      opener = document.activeElement;
      ov.hidden = false;
      html.classList.add('scan-open');
      if (!(history.state && history.state.spScan)) {
        try { history.pushState({ spScan: 1 }, '', location.href); pushed = true; } catch (e) { pushed = false; }
      }
      typeErr.textContent = ''; typeIn.value = '';
    }
    hideMsg();
    if (mode === 'camera') { camBtn.hidden = true; startCamera(); box.querySelector('.scan-x').focus(); }
    else if (mode === 'type') {
      stopCamera(); camEl.classList.add('off'); setStatus(''); camBtn.hidden = false;
      setTimeout(() => typeIn.focus(), 30);
    }
  }
  function close(opts) {
    opts = opts || {};
    if (!isOpen) return;
    isOpen = false;
    stopCamera();
    ov.hidden = true;
    html.classList.remove('scan-open');
    if (pushed && !opts.fromPop && !opts.navigating) { pushed = false; history.back(); }   // the popstate that follows leaves #/scan
    else { pushed = false; if (!opts.navigating) leaveScanRoute(); }
    if (!opts.navigating && opener && opener.focus && document.contains(opener)) { try { opener.focus({ preventScroll: true }); } catch (e) { /* gone */ } }
    opener = null;
  }
  /* #/scan (the app shortcut) opens the scanner over the home page: once closed, the address says #/recalls */
  function leaveScanRoute() {
    if (/^#\/?scan\b/.test(location.hash)) { try { history.replaceState(history.state, '', location.pathname + location.search + '#/recalls'); } catch (e) { /* keep it */ } }
  }
  function found(code, typed) {
    if (!typed) { try { if (navigator.vibrate) navigator.vibrate(60); } catch (e) { /* no vibration */ } }
    const wasPushed = pushed;
    close({ navigating: true });
    const target = '#/product/' + code;
    if (wasPushed && history.state && history.state.spScan) location.replace(location.pathname + location.search + target);
    else if (location.hash !== target) location.hash = target;
  }

  window.addEventListener('popstate', () => {
    if (isOpen && !(history.state && history.state.spScan)) close({ fromPop: true });
    else if (!isOpen) leaveScanRoute();
  });
  window.addEventListener('hashchange', () => { if (isOpen) close({ navigating: true }); });
  document.addEventListener('visibilitychange', () => {
    if (!isOpen) return;
    if (document.hidden) stopCamera();
    else if (mode === 'camera' && msgEl.hidden) startCamera();   // back from another app: the camera comes back, unless an error is shown
  });
  window.addEventListener('pagehide', () => stopCamera());
  document.addEventListener('click', (e) => {
    const b = e.target.closest && e.target.closest('[data-scan]');
    if (b) {
      e.preventDefault();
      const m = b.getAttribute('data-scan');
      if (m === 'photo') { pickPhoto(); return; }
      open(m === 'type' ? 'type' : 'camera');
      return;
    }
    const ins = e.target.closest && e.target.closest('[data-install]');
    if (ins) { e.preventDefault(); install(); }
  });

  // ------------------------------------------------------------ install (PWA)
  let deferred = null;
  const standalone = () => { try { return matchMedia('(display-mode: standalone)').matches || navigator.standalone === true; } catch (e) { return false; } };
  if (standalone()) html.classList.add('is-app');
  const ios = /iP(hone|ad|od)/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  if (ios && !standalone()) html.classList.add('ios-install');
  window.addEventListener('beforeinstallprompt', (e) => { e.preventDefault(); deferred = e; html.classList.add('can-install'); });
  window.addEventListener('appinstalled', () => { deferred = null; html.classList.remove('can-install'); html.classList.add('is-app'); });
  function install() {
    if (!deferred) return;
    const d = deferred; deferred = null; html.classList.remove('can-install');
    try { d.prompt(); d.userChoice.catch(() => {}); } catch (e) { /* already used */ }
  }
  // the service worker needs the scope "/" (header Service-Worker-Allowed: / on /static/sw.js): check before registering
  if ('serviceWorker' in navigator && window.isSecureContext) {
    window.addEventListener('load', () => {
      fetch('/static/sw.js', { method: 'HEAD', cache: 'no-store' }).then((r) => {
        if (r.ok && (r.headers.get('Service-Worker-Allowed') || '').trim() === '/') return navigator.serviceWorker.register('/static/sw.js', { scope: '/' });
        return null;
      }).catch(() => { /* the app works the same without it */ });
    });
  }

  window.SPScan = { open, close, gtinOk, upcE2A, decodeImage, isOpen: () => isOpen };
})();
