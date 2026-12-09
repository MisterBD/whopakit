/* Whopakit: barcode scanner and app install (PWA). No framework.
   window.SPScan.open(mode)  mode = camera (default) | type | photo. Any element with data-scan="camera|type|photo" opens it.
   Every code read gets an answer:
   - a food barcode (EAN-13, EAN-8, UPC-A, UPC-E with a right check digit, or the GTIN inside a GS1 code: Digital Link URL,
     element string 01 + 14 digits): "Read: <code>", a beep and a short vibration, then #/product/<code>;
   - anything else (QR code, Code 128, Code 39, ITF, Data Matrix..., or a wrong check digit): the scanner stays open and says
     "This is not a food product barcode" with the format and the value read, and a button to scan again.
   - nothing after 15 s: tips (light, distance, or type the number) under the camera, while it keeps scanning.
   Camera: native BarcodeDetector when it reads EAN-13 (Chrome on Android and macOS), otherwise @zxing/library, lazy-loaded
   from jsDelivr (exact version + SRI), on the part of the picture under the frame. Desktop webcams are soft and unevenly lit:
   the JS decoder takes turns between a sharpened picture read with local thresholds, the same with TRY_HARDER, and the whole
   visible picture, and acts on the same answer read twice in a row. A photo of the barcode goes through the same decoders.
   The camera is released on close, on route change and when the page is hidden. Android back closes the scanner.
   PWA: registers /static/sw.js with scope "/" when the server allows it (header Service-Worker-Allowed: /), shows
   [data-install] buttons when the browser offers installation (html.can-install), the iPhone hint (html.ios-install). */
(function () {
  'use strict';
  const I = window.SPI18n;
  const t = (k, v) => (I ? I.t(k, v) : k);
  const html = document.documentElement;
  const ZX_URL = 'https://cdn.jsdelivr.net/npm/@zxing/library@0.21.3/umd/index.min.js';
  const ZX_SRI = 'sha384-BzBxP10ZE72aitqj5UMmUsbKFliP/DZqA8Wq+BNNhlIJDGoEd1tpkMYXOg9+n6sB';
  const PRODUCT = ['ean_13', 'ean_8', 'upc_a', 'upc_e'];
  /* the native detector is asked for food barcodes AND the others, so that it can say what they are */
  const NATIVE_FORMATS = PRODUCT.concat(['qr_code', 'code_128', 'code_39', 'code_93', 'codabar', 'itf', 'data_matrix', 'pdf417', 'aztec']);
  /* the JS decoder: no Codabar, it finds stripes everywhere */
  const ZX_FORMATS = ['EAN_13', 'EAN_8', 'UPC_A', 'UPC_E', 'QR_CODE', 'CODE_128', 'CODE_39', 'ITF', 'DATA_MATRIX'];
  const FMT = { ean_13: 'EAN-13', ean_8: 'EAN-8', upc_a: 'UPC-A', upc_e: 'UPC-E', code_128: 'Code 128', code_39: 'Code 39', code_93: 'Code 93',
    codabar: 'Codabar', itf: 'ITF', data_matrix: 'Data Matrix', pdf417: 'PDF417', aztec: 'Aztec' };
  const fmtName = (f) => (f === 'qr_code' ? t('scan.fmt_qr') : FMT[f] || String(f || '').replace(/_/g, ' ').toUpperCase());
  const TIP_MS = 15000;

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
  /* the GTIN inside a GS1 code: a Digital Link URL (https://id.gs1.org/01/03760074963249) or an element string (01 + 14 digits) */
  function gs1Gtin(s) {
    const m = /^https?:\/\/[^?#]*?\/01\/(\d{8,14})(?=[/?#]|$)/i.exec(s) || /^(?:\]C1|\]d2|\]Q3|\x1d)?01(\d{14})/.exec(s);
    if (!m) return '';
    let g = m[1];
    while (g.length > 13 && g[0] === '0') g = g.slice(1);   // indicator 0: the same GTIN-13, same check digit
    return gtinOk(g) ? g : '';
  }
  /* every symbol read gets an answer: { food: true, code } or { food: false, why: format | check }, with the format and raw value */
  function classify(raw, format) {
    const value = String(raw == null ? '' : raw);
    if (PRODUCT.indexOf(format) >= 0) {
      const code = clean(value, format);
      return code ? { food: true, code, format, value } : { food: false, why: 'check', format, value };
    }
    const g = gs1Gtin(value);
    return g ? { food: true, code: g, format, value } : { food: false, why: 'format', format, value };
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
    const all = (list || []).filter((r) => r && r.rawValue != null && r.rawValue !== '').map((r) => classify(r.rawValue, r.format));
    return all.find((r) => r.food && r.format === 'ean_13') || all.find((r) => r.food) || all[0] || null;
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
    hints.set(ZX.DecodeHintType.POSSIBLE_FORMATS, ZX_FORMATS.map((n) => ZX.BarcodeFormat[n]));
    if (hard) hints.set(ZX.DecodeHintType.TRY_HARDER, true);
    const r = new ZX.MultiFormatReader();
    r.setHints(hints);
    return r;
  }
  /* zxing reads a 1D row with ONE threshold for the whole row: a webcam's uneven light breaks it. This binarizer gives the
     rows the local thresholds (8x8 blocks) of its 2D matrix. */
  let LocalBin = null;
  function localBin(ZX) {
    if (!LocalBin) {
      LocalBin = class extends ZX.HybridBinarizer {
        getBlackRow(y, row) { return this.getBlackMatrix().getRow(y, row); }
        createBinarizer(src) { return new LocalBin(src); }
      };
    }
    return LocalBin;
  }
  /* grey levels of the canvas, optionally sharpened across the bars (unsharp mask, 2 px): webcams are soft */
  function lumOf(cv, sharp) {
    const w = cv.width, h = cv.height, n = w * h;
    const px = cv.getContext('2d', { willReadFrequently: true }).getImageData(0, 0, w, h).data;
    const g = new Uint8ClampedArray(n);
    for (let i = 0, j = 0; i < n; i++, j += 4) g[i] = (px[j] * 77 + px[j + 1] * 150 + px[j + 2] * 29) >> 8;
    if (!sharp) return g;
    const o = new Uint8ClampedArray(n);
    for (let y = 0; y < h; y++) {
      const b = y * w;
      for (let x = 0; x < w; x++) o[b + x] = (7 * g[b + x] - 2 * g[b + (x > 1 ? x - 2 : 0)] - 2 * g[b + (x < w - 2 ? x + 2 : w - 1)]) / 3;
    }
    return o;
  }
  /* one attempt on a canvas. opt: sharp (unsharp luminance), local (local thresholds per row), rot (a source zxing can turn 90°) */
  function zxDecode(ZX, reader, cv, opt) {
    try {
      const src = opt.rot ? new ZX.HTMLCanvasElementLuminanceSource(cv) : new ZX.RGBLuminanceSource(lumOf(cv, opt.sharp), cv.width, cv.height);
      const B = opt.local ? localBin(ZX) : ZX.HybridBinarizer;
      const res = reader.decodeWithState(new ZX.BinaryBitmap(new B(src)));
      const f = String(ZX.BarcodeFormat[res.getBarcodeFormat()] || '').toLowerCase();
      return classify(res.getText(), f === 'pdf_417' ? 'pdf417' : f);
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
  /* a photo of a barcode: native first, then zxing at a few sizes (blurry dense codes read at one size and not the next),
     four ways each; the last one lets zxing turn the picture for an upright barcode */
  async function decodeImage(img) {
    const w = img.naturalWidth || img.width, h = img.naturalHeight || img.height, big = Math.max(w, h);
    const nd = await nativeDetector();
    if (nd) { try { const r = fromNative(await nd.detect(img)); if (r) return r; } catch (e) { /* fall back to zxing */ } }
    const ZX = await loadZX();
    const soft = zxReader(ZX, false), hard = zxReader(ZX, true);
    const sides = [...new Set([1400, 1100, 900, 2200].map((x) => Math.min(x, big)))];   // never upscaled
    for (const side of sides) {
      const cv = drawTo(img, w, h, side);
      const r = zxDecode(ZX, soft, cv, { sharp: true, local: true }) || zxDecode(ZX, hard, cv, { sharp: true }) ||
        zxDecode(ZX, hard, cv, { sharp: true, local: true }) || zxDecode(ZX, hard, cv, { local: true, rot: true });
      if (r) return r;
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

  // ------------------------------------------------------------ feedback: a beep (when the page may play sound) and a vibration
  let actx = null;
  function audioPrime() {
    // only inside a user gesture: elsewhere the browser keeps the AudioContext suspended and warns in the console
    try {
      if (navigator.userActivation && !navigator.userActivation.isActive) return;
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return;
      if (!actx) actx = new AC();
      if (actx.state === 'suspended') actx.resume().catch(() => {});
    } catch (e) { actx = null; }
  }
  function beep(ok) {
    try { if (navigator.vibrate) navigator.vibrate(ok ? 60 : [40, 60, 40]); } catch (e) { /* no vibration */ }
    if (!actx || actx.state !== 'running') return;
    try {
      const o = actx.createOscillator(), g = actx.createGain(), t0 = actx.currentTime, d = ok ? 0.12 : 0.24;
      o.type = 'sine'; o.frequency.setValueAtTime(ok ? 1320 : 330, t0);
      g.gain.setValueAtTime(0.0001, t0); g.gain.exponentialRampToValueAtTime(0.16, t0 + 0.012); g.gain.exponentialRampToValueAtTime(0.0001, t0 + d);
      o.connect(g); g.connect(actx.destination); o.start(t0); o.stop(t0 + d + 0.02);
    } catch (e) { /* no sound */ }
  }

  // ------------------------------------------------------------ dialog
  const ICON_X = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg>';
  const ICON_LIGHT = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 2h8l-1 6H9z"/><path d="M9 8v4l-1 3v7h8v-7l-1-3V8"/><path d="M12 14v3"/></svg>';
  const ICON_PHOTO = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 8h3l2-3h6l2 3h3a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1z"/><circle cx="12" cy="13.5" r="3.5"/></svg>';
  const ICON_CAM = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 8V5.5A2.5 2.5 0 0 1 5.5 3H8M16 3h2.5A2.5 2.5 0 0 1 21 5.5V8M21 16v2.5a2.5 2.5 0 0 1-2.5 2.5H16M8 21H5.5A2.5 2.5 0 0 1 3 18.5V16"/><path d="M7 8v8M10 8v8M13.5 8v8M17 8v8"/></svg>';
  let ov = null, box, video, camEl, frameEl, statusEl, tipEl, msgEl, msgTxt, readEl, fmtEl, valEl, hintEl, retryBtn, camBtn, torchBtn, typeForm, typeIn, typeErr, fileIn;
  let isOpen = false, mode = 'camera', stream = null, timer = 0, tipTimer = 0, running = false, last = null, pushed = false, opener = null, runId = 0;
  let dec = null, ignore = null, shown = null;   // the live decoder, a code answered just before "Scan again", the code on screen

  function el(tag, attrs, inner) {
    const e = document.createElement(tag);
    Object.keys(attrs || {}).forEach((k) => e.setAttribute(k, attrs[k]));
    if (inner != null) e.innerHTML = inner;
    return e;
  }
  const label = (e, key) => { e.setAttribute('data-i18n', key); e.textContent = t(key); };
  function setStatus(key) { if (!statusEl) return; if (key) label(statusEl, key); else { statusEl.removeAttribute('data-i18n'); statusEl.textContent = ''; } }
  function showMsg(key, retry) {
    msgEl.classList.remove('other'); readEl.hidden = true; hintEl.hidden = true; shown = null;
    label(msgTxt, key); label(retryBtn, 'scan.retry');
    msgEl.hidden = false; retryBtn.hidden = !retry;
  }
  const hideMsg = () => { if (msgEl) { msgEl.hidden = true; shown = null; } };
  const hideTip = () => { if (tipEl) tipEl.hidden = true; };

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
    frameEl = el('div', { class: 'scan-frame', 'aria-hidden': 'true' }, '<i class="c1"></i><i class="c2"></i><i class="c3"></i><i class="c4"></i><i class="laser"></i>');
    statusEl = el('p', { class: 'scan-status', role: 'status', 'aria-live': 'polite' });
    torchBtn = el('button', { type: 'button', class: 'scan-torch', hidden: '', 'aria-pressed': 'false', 'data-i18n-attr': 'aria-label:scan.torch;title:scan.torch', 'aria-label': t('scan.torch'), title: t('scan.torch') }, ICON_LIGHT);
    torchBtn.addEventListener('click', toggleTorch);
    camEl.append(video, frameEl, statusEl, torchBtn);

    tipEl = el('p', { class: 'scan-tip', hidden: '', role: 'status' }); label(tipEl, 'scan.tips');

    msgEl = el('div', { class: 'scan-msg', hidden: '', role: 'alert' });
    msgTxt = el('p', { class: 'scan-mh' });
    readEl = el('div', { class: 'scan-read', hidden: '' });
    fmtEl = el('span', { class: 'scan-fmt' });
    valEl = el('code', { class: 'scan-val' });
    readEl.append(fmtEl, valEl);
    hintEl = el('p', { class: 'scan-mhint', hidden: '' });
    const acts = el('div', { class: 'scan-macts' });
    retryBtn = el('button', { type: 'button', class: 'btn sm' }); label(retryBtn, 'scan.retry');
    retryBtn.addEventListener('click', onRetry);
    acts.append(retryBtn);
    msgEl.append(msgTxt, readEl, hintEl, acts);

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
    camBtn.addEventListener('click', () => { mode = 'camera'; audioPrime(); startCamera(); });
    const ph = el('button', { type: 'button', class: 'btn sm' }, ICON_PHOTO + '<span></span>');
    label(ph.querySelector('span'), 'scan.photo');
    ph.addEventListener('click', () => pickPhoto());
    btns.append(camBtn, ph);
    alt.append(typeForm, btns);

    box.append(head, camEl, tipEl, msgEl, alt);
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
    running = false; runId++; dec = null;
    clearTimeout(timer); timer = 0; clearTimeout(tipTimer); tipTimer = 0; hideTip();
    if (stream) { stream.getTracks().forEach((tr) => { try { tr.stop(); } catch (e) { /* already stopped */ } }); stream = null; }
    if (video) { try { video.pause(); } catch (e) { /* not playing */ } video.srcObject = null; }
    if (camEl) camEl.classList.remove('live', 'hit', 'paused', 'mirror');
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
    const md = navigator.mediaDevices;
    let s = null;
    try {
      s = await md.getUserMedia({ audio: false, video: { facingMode: { ideal: 'environment' }, width: { ideal: 1280 }, height: { ideal: 720 } } });
    } catch (e) {
      let err = e;
      // a webcam that refuses these settings: any camera, at its own size
      if (!/NotAllowed|Security|PermissionDenied|NotFound|DevicesNotFound/.test((e && e.name) || '')) {
        try { s = await md.getUserMedia({ audio: false, video: true }); } catch (e2) { err = e2; }
      }
      if (!s) { if (my === runId && isOpen) camError(err); return; }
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
      // a webcam that faces the user: a mirrored preview, so that the code moves the way the hand does (decoding reads the real picture)
      const fm = track && track.getSettings ? track.getSettings().facingMode : '';
      const coarse = window.matchMedia && matchMedia('(pointer: coarse)').matches;
      camEl.classList.toggle('mirror', fm === 'user' || (!fm && !coarse));
    } catch (e) { /* no capabilities API */ }
    const native = await nativeQ;
    let ZX = null;
    if (!native) {
      setStatus('scan.loading_lib');
      try { ZX = await loadZX(); } catch (e) {
        if (my === runId) { stopCamera(); camEl.classList.add('off'); showMsg('scan.err_lib', true); }
        return;
      }
      if (my !== runId) return;
    }
    dec = { native, ZX, soft: ZX && zxReader(ZX, false), hard: ZX && zxReader(ZX, true), n: 0 };
    scan();
  }
  /* the part of the video under the frame (with a margin), or all the box shows (the video is object-fit: cover) */
  function regionOf(kind, vw, vh) {
    const cw = camEl.clientWidth, ch = camEl.clientHeight;
    if (!cw || !ch) return { x: 0, y: Math.round(vh * 0.2), w: vw, h: Math.round(vh * 0.6) };
    const s = Math.max(cw / vw, ch / vh), ox = (vw * s - cw) / 2, oy = (vh * s - ch) / 2;
    let x = ox / s, y = oy / s, w = cw / s, h = ch / s;
    if (kind === 'frame') {
      const cr = camEl.getBoundingClientRect(), fr = frameEl.getBoundingClientRect();
      const fx = (fr.left - cr.left + ox) / s, fy = (fr.top - cr.top + oy) / s, fw = fr.width / s, fh = fr.height / s;
      const x2 = Math.max(x, fx - fw * 0.1), y2 = Math.max(y, fy - fh * 0.3);
      w = Math.min(x + w, fx + fw * 1.1) - x2; h = Math.min(y + h, fy + fh * 1.3) - y2; x = x2; y = y2;
    }
    return { x: Math.round(x), y: Math.round(y), w: Math.max(1, Math.round(w)), h: Math.max(1, Math.round(h)) };
  }
  /* JS decoder passes, in turn: [region, max side, sharpen, local thresholds, TRY_HARDER] */
  const PASSES = [['frame', 960, true, true, false], ['frame', 960, true, false, true], ['view', 960, false, true, false]];
  function scan() {
    const my = runId;
    running = true; last = null;
    camEl.classList.remove('hit', 'paused');
    setStatus('scan.hint');
    armTip();
    const tick = async () => {
      if (!running || my !== runId || !dec) return;
      const t0 = performance.now();
      let hit = null;
      if (video.readyState >= 2 && video.videoWidth) {
        const vw = video.videoWidth, vh = video.videoHeight;
        if (dec.native) {
          try { hit = fromNative(await dec.native.detect(video)); } catch (e) { hit = null; }
        } else {
          const p = PASSES[dec.n++ % PASSES.length];
          hit = zxDecode(dec.ZX, p[4] ? dec.hard : dec.soft, drawTo(video, vw, vh, p[1], regionOf(p[0], vw, vh)), { sharp: p[2], local: p[3] });
        }
      }
      if (!running || my !== runId || !dec) return;
      if (hit && ignore && hit.value === ignore.value && Date.now() < ignore.until) hit = null;
      if (hit) {
        // the JS decoder can misread one frame: the same answer twice in a row before we act
        if (dec.native || (last && last.value === hit.value && last.format === hit.format && Date.now() - last.t < 2500)) { answer(hit); return; }
        last = { value: hit.value, format: hit.format, t: Date.now() };
      }
      timer = setTimeout(tick, dec.native ? 100 : Math.max(40, Math.min(300, performance.now() - t0)));
    };
    tick();
  }
  function armTip() {
    clearTimeout(tipTimer); hideTip();
    const my = runId;
    tipTimer = setTimeout(() => { if (running && my === runId && isOpen) tipEl.hidden = false; }, TIP_MS);
  }
  function answer(hit) {
    running = false; clearTimeout(timer); clearTimeout(tipTimer); hideTip();
    if (hit.food) success(hit.code);
    else showOther(hit);
  }
  /* a food barcode: shown for a moment (with a beep), then its product page */
  function success(code) {
    beep(true);
    camEl.classList.add('hit');
    statusEl.removeAttribute('data-i18n'); statusEl.textContent = t('scan.read', { code });
    const my = runId;
    setTimeout(() => { if (isOpen && my === runId) found(code); }, 650);
  }
  /* not a food barcode: the scanner stays, says what it read, and offers to scan again */
  function showOther(hit) {
    beep(false);
    camEl.classList.add('paused'); setStatus('');
    label(msgTxt, 'scan.other_h');
    fmtEl.textContent = fmtName(hit.format); fmtEl.hidden = !fmtEl.textContent;
    valEl.textContent = hit.value.length > 140 ? hit.value.slice(0, 140) + '…' : hit.value;
    label(hintEl, hit.why === 'check' ? 'scan.other_check' : 'scan.other_hint');
    readEl.hidden = false; hintEl.hidden = false;
    msgEl.classList.add('other');
    label(retryBtn, 'scan.again'); retryBtn.hidden = false;
    msgEl.hidden = false;
    shown = hit;
    try { msgEl.scrollIntoView({ block: 'nearest' }); } catch (e) { /* old browser */ }
  }
  function onRetry() {
    const other = shown;
    audioPrime();
    if (other && stream && dec && mode === 'camera') {
      // the camera is still on: scan again, and give the hand 2.5 s to take that code away
      hideMsg(); ignore = { value: other.value, until: Date.now() + 2500 };
      scan();
      return;
    }
    mode = 'camera'; startCamera();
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
    audioPrime();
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
    if (r && r.food) { success(r.code); return; }
    if (r) { camEl.classList.add('off'); showOther(r); camBtn.hidden = true; return; }
    camEl.classList.add('off'); setStatus('');
    showMsg(failed && !window.ZXing && !('BarcodeDetector' in window) ? 'scan.err_lib' : 'scan.photo_none', false);
    camBtn.hidden = false;
  }

  // ------------------------------------------------------------ open, close, success
  function open(m) {
    build();
    mode = m || 'camera';
    audioPrime();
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
  function found(code) {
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
    else if (mode === 'camera' && msgEl.hidden) startCamera();   // back from another app: the camera comes back, unless a message is shown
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

  window.SPScan = { open, close, gtinOk, upcE2A, classify, decodeImage, isOpen: () => isOpen };
})();
