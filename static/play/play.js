/* Whopakit playground: Relate (WebAssembly) in a Web Worker, the whole graph kept in the browser's private file
   system (OPFS), a Cypher editor, nine example questions, table / graph / PROFILE plan / envelope.
   Nothing here calls a server for a query: the page loads static files once (engine, store image), then every query
   runs in worker.js, on the store the engine opened from OPFS. */
(function () {
  'use strict';
  const $ = (s) => document.querySelector(s);
  const I = window.SPI18n;
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const num = (n, o) => I.num(n, o);
  const t = (k, v) => I.t(k, v);
  const T = (k, v) => I.h(k, v);
  const ms = (x) => num(x, { maximumFractionDigits: x < 10 ? 1 : 0 });
  const mbn = (bytes) => num(bytes / 1e6, { maximumFractionDigits: bytes < 1e6 ? 2 : bytes < 1e7 ? 1 : 0 });
  const mb = (bytes) => t('play.mb', { n: mbn(bytes) });
  const secs = (x) => num(x / 1000, { maximumFractionDigits: x < 10000 ? 1 : 0 });
  const HERE = new URL('.', document.currentScript.src);
  const IMAGES_URL = new URL('data/images.json', HERE).href;
  const QUICK_JSON = new URL('data/whopakit-quick.json.gz?v=3', HERE).href;   // the in-memory fallback (no OPFS)
  const WASM_URL = new URL('vendor/relate-wasm-1.6.0/relate_bg.wasm?v=1.6.0', HERE).href;
  const WORKER_URL = new URL('worker.js?v=8', HERE).href;
  const WASM_GZ_URL = new URL('vendor/relate-wasm-1.6.0/relate_bg.wasm.gz?v=1.6.0', HERE).href;
  const ENGINE_BYTES = 3436750;   // relate_bg.wasm.gz of 1.6.0 (the progress total until the server says)
  const CYTO = 'https://cdnjs.cloudflare.com/ajax/libs/cytoscape/3.30.2/cytoscape.min.js';
  const MAX_ROWS = 500, MAX_GRAPH = 250;
  const PICK_KEY = 'sp-play-graph';
  const lsGet = (k) => { try { return localStorage.getItem(k); } catch (e) { return null; } };
  const lsSet = (k, v) => { try { localStorage.setItem(k, v); } catch (e) { /* private mode */ } };

  /* ---------------------------------------------------------------- the nine questions (Cypher stays in English) */
  const EXAMPLES = [
    { id: 'sisters', cypher: `// Sister products: same plant as the recalled Morbier, not named in the notice
MATCH path = (r:Recall {id: '17265'})-[:AT_PLANT]->(:Plant)<-[:MADE_AT]-(sister:Product)
WHERE NOT EXISTS { MATCH (r)-[:RECALLS]->(sister) }
OPTIONAL MATCH (sister)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily)
WITH path, sister, collect(DISTINCT f.name) AS brands
RETURN sister.code AS barcode, sister.name AS product, brands, path
ORDER BY size(brands) DESC, product, barcode
LIMIT 25` },
    { id: 'barcode', cypher: `// The health mark printed on the pack leads to the plant and its official name
MATCH path = (p:Product {code: '3760074963249'})-[:MADE_AT]->(pl:Plant)
OPTIONAL MATCH (pl)<-[:AT_PLANT]-(r:Recall)
RETURN p.name AS product, pl.code AS plant, pl.name AS official_name,
       pl.town AS town, count(r) AS recalls_naming_it, path` },
    { id: 'plant_recalls', cypher: `// Every recall notice that names this plant, newest first
MATCH (pl:Plant {code: 'FR-25-155-001'})<-[:AT_PLANT]-(r:Recall)
RETURN r.date AS date, r.id AS recall, r.title AS title, r.reason AS reason
ORDER BY date DESC, recall DESC` },
    { id: 'germany', cypher: `// A French recall, German shelves: products of the same plant sold in Germany
MATCH (r:Recall {id: '17265'})-[:AT_PLANT]->(pl:Plant)<-[:MADE_AT]-(p:Product)
MATCH path = (p)-[:SOLD_IN]->(:Country {code: 'DE'})
OPTIONAL MATCH (p)-[:HAS_BRAND]->(b:Brand)
RETURN pl.code AS plant, p.code AS barcode, p.name AS product,
       collect(DISTINCT b.name) AS brands, path` },
    { id: 'additives', cypher: `// Additives rated high in one product, with the sources behind the rating
MATCH (p:Product {code: '3263859494117'})-[:CONTAINS]->(a:Additive {risk: 'high'})
OPTIONAL MATCH (a)-[e:EVIDENCE]->(s:Source)
RETURN p.name AS product, a.code AS additive, a.name AS name,
       collect(DISTINCT s.title) AS sources` },
    { id: 'bigown', cypher: `// Plants that pack for a big brand AND for a supermarket own label
WITH ['le-gaulois', 'yoplait', 'labeyrie', 'muller', 'zott', 'nestle', 'aoste', 'arla',
      'president', 'madrange', 'lactalis', 'danone', 'herta', 'dr-oetker'] AS big,
     ['carrefour', 'lidl', 'auchan', 'systeme-u', 'aldi', 'leclerc', 'leader-price', 'casino',
      'netto', 'penny', 'monoprix', 'cora', 'intermarche', 'franprix', 'rewe', 'edeka'] AS own
MATCH (pl:Plant)<-[:MADE_AT]-(:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily)
WITH pl, big, own, collect(DISTINCT f) AS fams
WITH pl, [f IN fams WHERE f.key IN big | f.name] AS big_brands,
         [f IN fams WHERE f.key IN own | f.name] AS own_labels
WHERE size(big_brands) > 0 AND size(own_labels) > 0
RETURN pl.code AS plant, pl.name AS official_name, big_brands, own_labels
ORDER BY size(own_labels) DESC, plant` },
    { id: 'europe', full: true, cypher: `// Every plant of the graph, ranked by the brand families it packs for
MATCH (pl:Plant)<-[:MADE_AT]-(p:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily)
WITH pl, count(DISTINCT f) AS families, count(DISTINCT p) AS products
ORDER BY families DESC, products DESC LIMIT 15
OPTIONAL MATCH (pl)<-[:MADE_AT]-(:Product)-[:SOLD_IN]->(c:Country)
RETURN pl.code AS plant, pl.name AS official_name, pl.country AS country,
       families, products, count(DISTINCT c) AS countries
ORDER BY families DESC, products DESC, plant` },
    { id: 'toprecall', full: true, cypher: `// Every recall of the graph, ranked by its sister products
MATCH (r:Recall)-[:AT_PLANT]->(pl:Plant)<-[:MADE_AT]-(s:Product)
WHERE NOT EXISTS { MATCH (r)-[:RECALLS]->(s) }
WITH r, collect(DISTINCT pl.code) AS plants, count(DISTINCT s) AS sisters
ORDER BY sisters DESC, r.id LIMIT 10
RETURN r.id AS recall, r.date AS date, r.title AS title, plants, sisters
ORDER BY sisters DESC, recall` },
    { id: 'bycountry', full: true, cypher: `// Recall notices by the country that issued them (EU = RASFF alerts, a source, not a country)
// linked = same barcode or same oval mark as a product or plant of the graph
MATCH (r:Recall)-[:ISSUED_IN]->(c:Country)
WHERE c.code <> 'EU'
RETURN c.code AS country, c.name AS name, count(r) AS notices,
       sum(CASE WHEN r.link IN ['brand_name', 'likely_product'] THEN 0 ELSE 1 END) AS linked
ORDER BY notices DESC, country` },
  ];

  /* ---------------------------------------------------------------- Cypher highlighting (editor overlay) */
  const KW = new Set(('MATCH OPTIONAL WHERE RETURN WITH ORDER BY LIMIT SKIP NOT EXISTS AND OR XOR IN AS DISTINCT CALL YIELD UNWIND CREATE MERGE SET '
    + 'DELETE DETACH REMOVE DESC ASC DESCENDING ASCENDING CASE WHEN THEN ELSE END IS NULL TRUE FALSE UNION ALL ANY NONE SINGLE SHORTEST ON '
    + 'INDEX CONSTRAINT FOR REQUIRE UNIQUE IF PROFILE EXPLAIN STARTS ENDS CONTAINS').split(' '));
  function highlight(src) {
    const re = /(\/\/[^\n]*)|('(?:[^'\\\n]|\\.)*'?|"(?:[^"\\\n]|\\.)*"?)|(:\s*`[^`]*`|:[A-Za-z_][A-Za-z0-9_]*)|(\$[A-Za-z_][A-Za-z0-9_]*)|(\b\d+(?:\.\d+)?\b)|([A-Za-z_][A-Za-z0-9_]*)(?=\s*\()|([A-Za-z_][A-Za-z0-9_]*)/g;
    let out = '', last = 0, m;
    while ((m = re.exec(src))) {
      out += esc(src.slice(last, m.index));
      const [tok, cm, str, lab, par, n, fn, word] = m;
      if (cm) out += `<span class="cm">${esc(tok)}</span>`;
      else if (str) out += `<span class="str">${esc(tok)}</span>`;
      else if (lab) {
        const name = tok.replace(/^:\s*/, '');
        // a map key ("code: 'x'") is followed by a space and a value: only ":Name" right after the colon is a label or type
        out += /^[A-Z][A-Z0-9_]*$/.test(name) && name.length > 1 ? `<span class="rel">${esc(tok)}</span>` : `<span class="lb">${esc(tok)}</span>`;
      } else if (par) out += `<span class="pa">${esc(tok)}</span>`;
      else if (n) out += `<span class="num">${esc(tok)}</span>`;
      else if (fn) out += KW.has(fn.toUpperCase()) ? `<span class="kw">${esc(tok)}</span>` : `<span class="fn">${esc(tok)}</span>`;
      else if (word) out += KW.has(word.toUpperCase()) ? `<span class="kw">${esc(tok)}</span>` : esc(tok);
      last = re.lastIndex;
    }
    return out + esc(src.slice(last)) + '\n';
  }

  /* ---------------------------------------------------------------- editor */
  const ta = $('#cypher'), hl = $('#hl'), runBtn = $('#run');
  function syncEditor() {
    hl.innerHTML = highlight(ta.value);
    ta.style.height = 'auto';
    ta.style.height = Math.max(ta.scrollHeight, window.innerWidth < 640 ? 190 : 210) + 'px';
  }
  ta.addEventListener('input', () => { syncEditor(); markExample(null); if (curFeat && ta.value !== curFeatText) curFeat = null; });
  ta.addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') { e.preventDefault(); run(); }
    if (e.key === 'Tab' && !e.shiftKey && !e.ctrlKey && !e.metaKey && !e.altKey) {
      e.preventDefault();
      const s = ta.selectionStart, end = ta.selectionEnd;
      ta.value = ta.value.slice(0, s) + '  ' + ta.value.slice(end);
      ta.selectionStart = ta.selectionEnd = s + 2;
      syncEditor();
    }
  });
  window.addEventListener('resize', () => syncEditor());

  /* ---------------------------------------------------------------- examples list */
  let current = null;
  function renderExamples() {
    $('#exlist').innerHTML = EXAMPLES.map((x) => `<li><button type="button" class="ex" data-ex="${x.id}" aria-pressed="${x.id === current}">
      <span class="ex-b"><span class="ex-t">${T('play.ex_' + x.id + '_t')}</span><span class="ex-n">${T('play.ex_' + x.id + '_n')}</span>${x.full ? `<span class="ex-k plant">${T('play.full_tag')}</span>` : ''}</span></button></li>`).join('');
  }
  function markExample(id) {
    current = id;
    document.querySelectorAll('.ex').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.ex === id)));
    $('#ed-title').textContent = id ? t('play.ex_' + id + '_t') : t('play.editor_h');
  }
  $('#exlist').addEventListener('click', (e) => {
    const b = e.target.closest('.ex');
    if (!b) return;
    loadExample(b.dataset.ex, true);
  });
  function loadExample(id, go) {
    const x = EXAMPLES.find((e) => e.id === id) || EXAMPLES[0];
    ta.value = x.cypher;
    syncEditor();
    markExample(x.id);
    try { history.replaceState(history.state, '', location.pathname + location.search + '#ex=' + x.id); } catch (e) { /* keep the URL */ }
    if (go) run();
  }

  /* ---------------------------------------------------------------- which graph: full or quick */
  let images = null;        // data/images.json (null offline: then the stored copies decide)
  let stored = {};          // what this browser already holds in OPFS, from the worker
  let opfsOk = true;
  let scope = null;         // 'full' | 'quick'
  const small = () => window.matchMedia('(max-width: 640px)').matches || (navigator.deviceMemory && navigator.deviceMemory < 4);
  const storeOf = (s) => (images && images.images[s] && images.images[s].store) || 'whopakit-' + s;
  const imgOf = (s) => (images && images.images[s]) || stored[storeOf(s)] || null;
  function chooseScope() {
    const q = new URLSearchParams(location.search).get('graph');
    if (q === 'full' || q === 'quick' || (q && images && images.images[q])) return q;
    const saved = lsGet(PICK_KEY);
    if (saved === 'full' || saved === 'quick') return saved;
    if (stored[storeOf('full')]) return 'full';
    return small() ? 'quick' : 'full';
  }
  function renderSizes() {
    const box = $('#sizes');
    box.setAttribute('aria-label', t('play.size_legend'));
    box.innerHTML = ['full', 'quick'].map((s) => {
      const im = imgOf(s);
      const have = stored[storeOf(s)];
      const plants = im ? ((im.counts && im.counts.nodes && im.counts.nodes.Plant) || 0) : 0;
      // the description, cut at its separators so that a segment never breaks inside
      const d = im ? t('play.size_d', { plants, nodes: im.nodes, rels: im.rels }).split(' · ').map((x, i, all) => `<span>${esc(x)}${i < all.length - 1 ? ' ·' : ''}</span>`).join(' ') : '';
      let cost = '';
      if (have && have.open_ms) cost = t('play.size_saved', { s: Math.max(1, Math.round(have.open_ms / 1000)) });
      else if (have) cost = t('play.size_saved', { s: Math.max(1, Math.round((im && im.est_open_s) || 2)) });
      else if (im) cost = t('play.size_cost', { mb: mbn(im.gz), s: Math.max(1, Math.round(im.est_open_s || 2)) });
      return `<button type="button" class="size${s === scope ? ' on' : ''}" data-scope="${s}" aria-pressed="${s === scope}">
        <span class="sz-t">${esc(t('play.size_' + s))}${have ? `<span class="sz-saved" title="${esc(t('play.badge_saved'))}"><i aria-hidden="true"></i>OPFS</span>` : ''}</span>
        <span class="sz-d">${d}</span><span class="sz-c">${esc(cost)}</span></button>`;
    }).join('');
    renderAbout();
  }
  $('#sizes').addEventListener('click', (e) => {
    const b = e.target.closest('.size');
    if (!b || b.dataset.scope === scope) return;
    bootT0 = performance.now();
    lsSet(PICK_KEY, b.dataset.scope);
    scope = b.dataset.scope;
    renderSizes();
    restart(false);
  });

  /* ---------------------------------------------------------------- worker */
  let worker = null, ready = false, seq = 0, info = null, notice = null, openTimer = null, booting = false;
  let phase = 'idle';    // engine | data | open | ready: where the current boot is
  let bootT0 = 0;        // when the wait the reader sees began: the page load, or the click that started a new boot
  const pending = new Map();
  const boot = $('#boot');
  const step = (id, cls, val) => { const li = $('#st-' + id); li.className = cls; if (val != null) $('#v-' + id).textContent = val; };
  const label = (id, key) => { const el = $('#st-' + id + ' .bl'); el.setAttribute('data-i18n', key); el.textContent = t(key); };
  const setBar = (p) => { $('#pbar').style.width = Math.max(0, Math.min(100, p)) + '%'; };

  function newWorker() {
    if (worker) worker.terminate();
    pending.forEach((p, id) => p({ type: 'result', id, error: 'engine restarted' }));
    pending.clear();
    worker = new Worker(WORKER_URL, { type: 'module' });
    worker.onmessage = (e) => onWorker(e.data || {});
    worker.onerror = (e) => { e.preventDefault(); fail(e.message || 'worker error'); };
  }
  async function fetchImages() {
    try {
      const r = await fetch(IMAGES_URL, { cache: 'no-cache' });
      if (r.ok) return await r.json();
    } catch (e) { /* offline: the stored copies are enough */ }
    return null;
  }
  async function init() {
    try { newWorker(); } catch (err) { fail(String(err && err.message || err)); return; }
    const [im, st] = await Promise.all([fetchImages(), new Promise((ok) => { statusWait = ok; worker.postMessage({ type: 'status' }); })]);
    images = im;
    stored = st.stores || {};
    opfsOk = !!st.opfs;
    scope = chooseScope();
    if (!opfsOk) scope = 'quick';
    if (small() && scope === 'quick' && !lsGet(PICK_KEY) && !new URLSearchParams(location.search).get('graph')) notice = 'phone';
    renderSizes();
    // ask the browser to keep the stored graph under storage pressure (Chrome decides on its own; harmless elsewhere)
    try { if (navigator.storage && navigator.storage.persist) navigator.storage.persist(); } catch (e) { /* */ }
    start(false);
  }
  let statusWait = null;
  function restart(force) {
    // "Download again" reuses the worker that holds the store: it closes the store itself before rewriting it.
    // A new worker would race the old one for the OPFS handles (a terminated worker releases them a little later).
    if (!(force && worker && info && info.where === 'opfs')) {
      try { newWorker(); } catch (err) { fail(String(err && err.message || err)); return; }
    }
    start(force);
  }
  function start(force) {
    ready = false; booting = true; info = null;
    Object.keys(featState).forEach((k) => delete featState[k]);
    curFeat = null;
    renderFeatures();
    if (notice !== 'phone') notice = null;
    runBtn.disabled = true;
    boot.classList.remove('ready', 'failed');
    $('#restart').hidden = true;
    $('#bnote').hidden = true;
    $('#bmeta').hidden = true;
    clearInterval(openTimer);
    const im = imgOf(scope);
    const have = !force && stored[storeOf(scope)] && (!images || !im || stored[storeOf(scope)].version === im.version);
    label('data', !opfsOk ? 'play.step_data_mem' : have ? 'play.step_data_opfs' : 'play.step_data');
    label('build', !opfsOk ? 'play.step_build_mem' : 'play.step_build');
    step('engine', 'run', ''); step('data', '', ''); step('build', '', '');
    if (!im && opfsOk) { fail(t('play.no_index')); return; }
    phase = 'engine';
    meterStart(opfsOk ? (have ? 0 : im.gz) : 0, !opfsOk ? QUICK_JSON_BYTES : 0);
    sayLoading(have);
    if (!have && opfsOk) $('#v-data').textContent = mb(im.gz);
    $('#cancel').hidden = !(opfsOk && scope !== 'quick');
    worker.postMessage(Object.assign({ type: 'boot', wasmUrl: WASM_URL, wasmGzUrl: WASM_GZ_URL, jsonUrl: QUICK_JSON, memory: !opfsOk }, target(scope, force)));
    preCheckSlow();
  }
  const target = (s, force) => ({ store: storeOf(s), version: imgOf(s) ? imgOf(s).version : '', imageBase: new URL('data/' + s + '/', HERE).href, force: !!force });
  function sayLoading(have) {
    const im = imgOf(scope);
    const name = scope === 'full' || scope === 'quick' ? t('play.size_' + scope) : scope;
    $('#bsum').textContent = !opfsOk ? t('play.loading_mem', { name, mb: mbn(QUICK_JSON_BYTES) })
      : have ? t('play.loading_open', { name }) : t('play.loading_dl', { name, mb: mbn(im ? im.gz : 0) });
  }

  /* ---------------------------------------------------------------- download meter: bytes, speed, time left */
  const QUICK_JSON_BYTES = 387818;
  let dl = null, slowOff = false;
  function meterStart(dataTotal, jsonTotal) {
    dl = { engineGot: 0, engineTotal: ENGINE_BYTES, dataGot: 0, dataTotal: dataTotal || jsonTotal || 0, samples: [], t0: performance.now(), speed: 0 };
    bar('det', 0);
    $('#pl-main').textContent = t('play.p_wait');
    $('#pl-eta').textContent = '';
    $('#pline').hidden = false;
    $('#slow').hidden = true;
  }
  function bar(kind, p) {
    const w = $('#pwrap');
    w.classList.toggle('ind', kind === 'ind');
    if (kind === 'det') setBar(p);
  }
  const dur = (sec) => {
    sec = Math.max(1, Math.round(sec));
    if (sec < 60) return t('play.p_sec', { s: sec });
    const m = Math.floor(sec / 60), r = Math.round((sec % 60) / 5) * 5;
    return r ? t('play.p_min', { m, s: r }) : t('play.p_min', { m, s: 0 }).replace(/\s*0\s*s$/, '');
  };
  const speedText = (bps) => bps >= 1e6 ? t('play.p_mbs', { v: num(bps / 1e6, { maximumFractionDigits: 1 }) })
    : t('play.p_kbs', { v: num(Math.max(1, bps / 1e3), { maximumFractionDigits: 0 }) });
  function meterTick() {
    if (!dl) return;
    const now = performance.now();
    const done = dl.engineGot + dl.dataGot, total = Math.max(done, dl.engineTotal + dl.dataTotal);
    dl.samples.push([now, done]);
    while (dl.samples.length > 2 && now - dl.samples[0][0] > 4000) dl.samples.shift();
    const [t0, b0] = dl.samples[0];
    const dt = (now - t0) / 1000;
    if (dt >= 0.8) dl.speed = (done - b0) / dt;
    bar('det', total ? 100 * done / total : 0);
    $('#pl-main').textContent = t('play.p_bytes', { done: mbn(done), total: mbn(total) }) + (dl.speed > 0 ? ' · ' + speedText(dl.speed) : '');
    $('#pl-eta').textContent = dl.speed > 0 && total > done ? t('play.p_left', { t: dur((total - done) / dl.speed) }) : '';
    checkSlow();
  }
  /* a very slow connection: offer the quick graph (the engine already downloaded is kept) */
  const fullLeft = () => dl && dl.speed > 0 ? (Math.max(0, dl.engineTotal - dl.engineGot) + Math.max(0, dl.dataTotal - dl.dataGot)) / dl.speed : 0;
  function quickLeft(speed) {
    const q = imgOf('quick');
    const rest = Math.max(0, dl.engineTotal - dl.engineGot) + (stored[storeOf('quick')] ? 0 : (q ? q.gz : 750e3));
    return rest / speed + ((q && q.est_open_s) || 1);
  }
  function showSlow(left, speed) {
    $('#slow-t').textContent = t('play.slow_t', { t: dur(left), qmb: mbn((imgOf('quick') || {}).gz || 750e3), qt: dur(quickLeft(speed)) });
    $('#slow').hidden = false;
    $('#cancel').hidden = true;     // the offer already holds that choice
  }
  function checkSlow() {
    if (slowOff || scope === 'quick' || !dl || !dl.dataTotal || phase === 'open' || phase === 'ready') { if (phase !== 'engine' && phase !== 'data') $('#slow').hidden = true; return; }
    if (performance.now() - dl.t0 < 2500 || !(dl.speed > 0)) return;
    const left = fullLeft();
    if (left > 60) showSlow(left, dl.speed);
    else if (!$('#slow').hidden) { $('#slow').hidden = true; $('#cancel').hidden = false; }
  }
  // before any byte: the browser's own guess of the bandwidth (Chromium only), so the offer can come at once
  function preCheckSlow() {
    const c = navigator.connection;
    if (slowOff || scope === 'quick' || !dl || !dl.dataTotal || !c || !(c.downlink > 0)) return;
    const speed = c.downlink * 1e6 / 8;
    const left = (dl.engineTotal + dl.dataTotal) / speed;
    if (left > 60) showSlow(left, speed);
  }
  function toQuick() {
    slowOff = true;
    $('#slow').hidden = true;
    lsSet(PICK_KEY, 'quick');
    scope = 'quick';
    renderSizes();
    $('#cancel').hidden = true;
    // still downloading the engine: keep it, only change what comes next; later: a fresh worker
    if (phase === 'engine' && worker && booting) worker.postMessage(Object.assign({ type: 'retarget' }, target('quick', false)));
    else restart(false);
  }
  $('#cancel').addEventListener('click', toQuick);
  $('#slow-quick').addEventListener('click', toQuick);
  $('#slow-keep').addEventListener('click', () => { slowOff = true; $('#slow').hidden = true; $('#cancel').hidden = !(booting && scope !== 'quick'); });
  function fail(message) {
    booting = false; phase = 'idle';
    clearInterval(openTimer);
    $('#pline').hidden = true; $('#slow').hidden = true; $('#cancel').hidden = true;
    bar('det', 0);
    boot.classList.add('failed');
    ['engine', 'data', 'build'].forEach((s) => { const li = $('#st-' + s); if (li.className === 'run') li.className = 'err'; });
    $('#bsum').textContent = t('play.failed', { msg: message });
    $('#restart').hidden = false;
    runBtn.disabled = true;
  }
  $('#restart').addEventListener('click', () => restart(false));
  $('#redo').addEventListener('click', (e) => { e.preventDefault(); if (!booting) { bootT0 = performance.now(); restart(true); } });

  function onWorker(m) {
    if (m.type === 'status') { if (statusWait) { statusWait(m); statusWait = null; } return; }
    if (m.type === 'progress') {
      if (m.step === 'engine') {
        if (dl) { dl.engineGot = m.got; if (m.total && m.total >= m.got) dl.engineTotal = m.total; }
        $('#v-engine').textContent = (m.total && m.got <= m.total) ? `${mbn(m.got)} / ${mb(m.total)}` : mb(m.got);
      } else {
        if (dl) { dl.dataGot = m.got; if (m.total && m.total >= m.got) dl.dataTotal = m.total; }
        $('#v-data').textContent = m.total ? `${mbn(m.got)} / ${mb(m.total)}` : mb(m.got);
      }
      meterTick();
    } else if (m.type === 'step') {
      if (m.step === 'engine') {
        phase = 'data';
        if (dl) { dl.engineGot = dl.engineTotal = m.bytes; meterTick(); }
        step('engine', 'ok', `${mb(m.bytes)} · ${ms(m.ms)} ms`); step('data', 'run', null);
      }
      if (m.step === 'data') {
        const v = m.from === 'opfs' ? t('play.v_found', { mb: mbn(m.written) })
          : m.written ? `${mb(m.bytes)} · ${t('play.v_saved', { mb: mbn(m.written) })}` : `${mb(m.bytes)} · ${ms(m.ms)} ms`;
        step('data', 'ok', v); step('build', 'run', '');
      }
    } else if (m.type === 'retargeted') {
      // the worker will load the quick graph after the engine: the meter and the labels follow
      const have = !!stored[storeOf('quick')];
      if (dl) dl.dataTotal = have ? 0 : (imgOf('quick') || {}).gz || 0;
      label('data', have ? 'play.step_data_opfs' : 'play.step_data');
      $('#v-data').textContent = have ? '' : mb(dl ? dl.dataTotal : 0);
      sayLoading(have);
      meterTick();
    } else if (m.type === 'retarget-late') {
      restart(false);
    } else if (m.type === 'phase') {
      if (m.phase === 'open') {
        // the engine reads its checkpoint in one go, with no byte progress: an indeterminate bar, the seconds, an estimate
        phase = 'open';
        $('#slow').hidden = true;
        const t0 = performance.now(), est = (imgOf(scope) && imgOf(scope).est_open_s) || Math.max(1, Math.round(m.bytes / 12e6));
        clearInterval(openTimer);
        bar('ind');
        const tick = () => {
          const el = performance.now() - t0;
          $('#v-build').textContent = t('play.v_opening', { mb: mbn(m.bytes), s: secs(el) });
          $('#pl-main').textContent = t('play.p_open', { s: num(Math.floor(el / 1000)) });
          $('#pl-eta').textContent = t('play.p_open_est', { s: est });
        };
        tick(); openTimer = setInterval(tick, 250);
      } else if (m.phase === 'build') {
        phase = 'open';
        $('#pl-eta').textContent = '';
      }
    } else if (m.type === 'notice') {
      notice = m.code;
    } else if (m.type === 'build') {
      bar('det', 100 * (m.total ? m.done / m.total : 0));
      $('#pl-main').textContent = `${num(m.done)} / ${num(m.total)}`;
      $('#v-build').textContent = m.what === 'commit' ? t('play.commit') : `${num(m.done)} / ${num(m.total)}`;
    } else if (m.type === 'ready') {
      clearInterval(openTimer);
      info = m; ready = true; booting = false; phase = 'ready';
      info.readyAt = performance.now();
      $('#pline').hidden = true; $('#slow').hidden = true; $('#cancel').hidden = true;
      window.__playInfo = m;   // read by the browser tests (tests/play_test.py)
      if (m.where === 'opfs') {
        const mark = Object.assign({}, m.mark, { open_ms: m.openMs });
        stored[m.store] = mark;
      }
      step('build', 'ok', `${ms(m.openMs)} ms`);
      bar('det', 100);
      boot.classList.add('ready');
      renderSizes();
      renderReady();
      runBtn.disabled = false;
      const h = /ex=([a-z_]+)/.exec(location.hash || ''), fh = /feat=([a-z_]+)/.exec(location.hash || '');
      if (fh && FEATURES.some((x) => x.id === fh[1])) {
        // a link to one of the "Relate features" cards (#feat=whatif): run that card first
        loadLayers().then(() => { renderFeatures(); return runFeature(fh[1]); }).then(loadSchema);
      } else {
        loadExample(h ? h[1] : EXAMPLES[0].id, false);
        run().then(loadLayers).then(() => { renderFeatures(); loadSchema(); });
      }
    } else if (m.type === 'fail') {
      fail(m.message);
    } else if (m.type === 'forgot') {
      delete stored[m.store];
    } else if (m.type === 'result' || m.type === 'dead') {
      const p = pending.get(m.id);
      if (p) { pending.delete(m.id); p(m); }
      if (m.type === 'dead') {
        ready = false; runBtn.disabled = true;
        boot.classList.remove('ready'); boot.classList.add('failed');
        $('#bsum').textContent = t('play.crashed');
        renderFeatures();
        $('#restart').hidden = false;
      }
    }
  }
  function renderReady() {
    if (!info) return;
    const scopeName = scope === 'full' || scope === 'quick' ? t('play.scope_' + scope) : scope;
    // a first load counts from the blank tab (a cancelled download included); opening a stored copy, from the worker's start
    const s = secs(info.where === 'opfs' && info.from === 'opfs' ? info.totalMs : Math.max(info.totalMs, (info.readyAt || performance.now()) - bootT0));
    const key = info.where !== 'opfs' ? 'play.ready_mem_html' : info.from === 'opfs' ? 'play.ready_opfs_html' : 'play.ready_first_html';
    $('#bsum').innerHTML = T(key, { s, nodes: info.nodes, rels: info.rels, scope: scopeName })
      + `<span class="sub">${esc(info.engine)} · Web Worker · ${esc(t('play.mem', { mb: mbn(info.memory) }))}</span>`;
    const meta = $('#bmeta');
    meta.hidden = false;
    $('#bbadge').className = 'bbadge ' + (info.where !== 'opfs' ? 'mem' : info.from === 'opfs' ? 'opfs' : 'saved');
    $('#bbadge-t').textContent = t(info.where !== 'opfs' ? 'play.badge_memory' : info.from === 'opfs' ? 'play.badge_opfs' : 'play.badge_saved');
    $('#redo').hidden = info.where !== 'opfs';
    const notes = [];
    if (notice === 'locked') notes.push(t('play.note_locked'));
    if (notice === 'quota') notes.push(t('play.note_quota'));
    if (!opfsOk) notes.push(t('play.note_noopfs'));
    if (notice === 'phone' && scope === 'quick') notes.push(t('play.note_phone'));
    if (info.modified) notes.push(t('play.note_modified'));
    $('#bnote').hidden = !notes.length;
    $('#bnote').textContent = notes.join(' ');
    renderAbout();
  }
  /* "What is in this tab": always filled with numbers (from the engine once ready, from the image manifest while
     the graph opens). The paragraph carries no data-i18n: the dictionary text is a template with {nodes}, {rels}... */
  function renderAbout() {
    const el = $('#about-sel');
    if (!el) return;
    let v = null;
    if (info) {
      const mk = info.mark || {};
      const c = (info.counts && info.counts.nodes) || (mk.counts && mk.counts.nodes) || {};
      v = { nodes: info.nodes, rels: info.rels, full: mk.full_store_nodes || 0, plants: c.Plant || 0, products: c.Product || 0, recalls: c.Recall || 0 };
    } else if (scope && imgOf(scope)) {
      const im = imgOf(scope), c = (im.counts && im.counts.nodes) || {};
      v = { nodes: im.nodes || 0, rels: im.rels || 0, full: im.full_store_nodes || 0, plants: c.Plant || 0, products: c.Product || 0, recalls: c.Recall || 0 };
    }
    if (v) el.innerHTML = T('play.about_sel_html', v);
  }
  function exec(cypher, write) {
    return new Promise((resolve) => {
      const id = ++seq;
      const t0 = performance.now();
      pending.set(id, (m) => { m.roundTrip = performance.now() - t0; resolve(m); });
      worker.postMessage({ type: 'run', id, cypher, write: !!write });
    });
  }

  function execTxn(steps, params, probe) {
    return new Promise((resolve) => {
      const id = ++seq;
      const t0 = performance.now();
      pending.set(id, (m) => { m.roundTrip = performance.now() - t0; resolve(m); });
      worker.postMessage({ type: 'txn', id, steps, params, probe });
    });
  }

  /* ---------------------------------------------------------------- "Relate features": six one-click proofs
     Definitions in features.js. Each card puts its Cypher in the editor, runs it in this tab, shows a headline
     read from its rows, the engine time and a PROFILE summary; the rows land in the Result panel below. */
  const FEATURES = (window.SPPlayFeatures && window.SPPlayFeatures.FEATURES) || [];
  const featState = {};       // id -> { status, headline, ms, profile, note, deep, txn, error }
  window.__playFeatures = featState;   // read by the browser tests
  let layers = new Set();     // labels of the opened store: a card's `deep` variant needs its labels
  let curFeat = null, curFeatText = '';
  let whatifPlant = (window.SPPlayFeatures && window.SPPlayFeatures.WHATIF_PLANT) || 'FR-25-155-001';
  const featDef = (id) => {
    const c0 = FEATURES.find((x) => x.id === id);
    if (!c0) return null;
    const deep = !!(c0.deep && c0.deep.needs.every((l) => layers.has(l)));
    const sc = (info && info.mark && info.mark.scope) || scope;   // the image actually opened
    const base = c0.byScope && c0.byScope[sc] ? Object.assign({}, c0, c0.byScope[sc]) : c0;
    const c = deep ? Object.assign({}, base, c0.deep, { isDeep: true }) : Object.assign({}, base, { isDeep: false });
    if (c.id === 'whatif') c.params = Object.assign({}, c0.params, { plant: whatifPlant });
    c.readMode = !!(c.readIfPresent && layers.has(c.readIfPresent.label));
    return c;
  };
  const stripLead = (q) => q.replace(/^\s*(?:\/\/[^\n]*\n\s*)*/, '').replace(/^(PROFILE|EXPLAIN)\s+/i, '');
  // the oval as printed ("FR 25.155.001 CE") or as stored ("FR-25-155-001")
  const normPlant = (s) => String(s || '').trim().toUpperCase().replace(/\s+(CE|EC|EG|EK|EY|EF|EB|EZ|ES)$/, '').replace(/[\s.]+/g, '-').replace(/-+/g, '-');
  function planSummary(env) {
    const root = env && env.plan && env.plan.root;
    if (!root) return null;
    let ops = 0, hits = 0, hot = null;
    const walk = (n) => {
      ops++;
      const a = n.actual || {};
      hits += a.db_hits || 0;
      if (!hot || (a.time_ms || 0) > ((hot.actual && hot.actual.time_ms) || 0)) hot = n;
      (n.children || []).forEach(walk);
    };
    walk(root);
    return { ops, hits, hot: hot ? hot.operator : '', hotMs: (hot && hot.actual && hot.actual.time_ms) || 0, ms: env.elapsed_ms || 0 };
  }
  async function loadLayers() {
    const m = await exec('CALL db.labels() YIELD label RETURN label');
    try { layers = new Set((JSON.parse(m.envelope).rows || []).map((r) => r.label)); } catch (e) { layers = new Set(); }
  }
  function renderFeatures() {
    const box = $('#feats');
    if (!box || !FEATURES.length) return;
    box.innerHTML = FEATURES.map((c0) => {
      const c = featDef(c0.id), s = featState[c.id] || {};
      const busy = s.status === 'run';
      let out = '';
      if (busy) out = `<p class="ft-h"><span class="pill">${esc(s.note || 'Running in this tab')}</span></p>`;
      else if (s.status === 'err') out = `<pre class="err-box ft-err">${esc(String(s.error || 'error').slice(0, 400))}</pre>`;
      else if (s.status === 'ok') {
        const bits = [`<span class="ft-ms"><b class="mono">${esc(ms(s.ms))} ms</b> in the engine</span>`];
        if (s.profile) bits.push(`<button type="button" class="ft-plan" data-plan="${c.id}"><span class="mono">PROFILE</span> ${esc(num(s.profile.ops))} operators · ${esc(num(s.profile.hits))} db hits · hottest ${esc(s.profile.hot)}</button>`);
        out = `<p class="ft-h">${esc(s.headline || '')}</p><p class="ft-m">${bits.join('')}</p>`
          + (s.txn ? txnBlock(s.txn) : '')
          + (s.indexNote ? `<p class="ft-note">${esc(s.indexNote)}</p>` : '')
          + `<a href="#result" class="ft-rows" data-rows="${c.id}">See the rows</a>`;
      }
      const input = c.id === 'whatif' ? `<label class="ft-in"><span>Plant code</span><input type="text" id="ft-plant" value="${esc(whatifPlant)}" spellcheck="false" autocapitalize="characters" autocomplete="off" inputmode="text" maxlength="24"></label>` : '';
      return `<li class="ft${s.status === 'ok' ? ' done' : ''}${busy ? ' busy' : ''}" data-feat="${c.id}">
        <div class="ft-top"><span class="ft-tag mono">${esc(c.tag)}</span>${c.isDeep ? '<span class="ft-deep">group layer</span>' : ''}${c.readMode ? '<span class="ft-deep">from this image</span>' : ''}</div>
        <h3 class="ft-t">${esc(c.title)}</h3>
        <p class="ft-p">${esc(c.proves)}</p>${input}
        <div class="ft-out" aria-live="polite">${out}</div>
        <button type="button" class="btn small ${s.status === 'ok' ? '' : 'primary '}ft-run" data-run="${c.id}"${ready && !busy ? '' : ' disabled'}>
          <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M7 4.5v15a1 1 0 0 0 1.5.86l12.5-7.5a1 1 0 0 0 0-1.72L8.5 3.64A1 1 0 0 0 7 4.5z"/></svg>
          <span>${s.status === 'ok' ? 'Run again' : 'Run in this tab'}</span></button>
      </li>`;
    }).join('');
  }
  function txnBlock(x) {
    const p = x.probe || {}, keys = p.before ? Object.keys(p.before).filter((k) => k !== 'ms' && k !== 'error') : [];
    const same = x.before && x.after && x.before.nodes === x.after.nodes && x.before.rels === x.after.rels
      && keys.every((k) => p.after && p.before[k] === p.after[k]);
    const pv = (o) => keys.map((k) => `${k.replace(/_/g, ' ')} ${num(o && o[k] != null ? o[k] : 0)}`).join(' · ');
    const tot = (o) => o ? `${num(o.nodes)} nodes · ${num(o.rels)} relationships` : '';
    return `<ol class="ft-tx">
      <li><span>Before</span><span class="mono">${esc(tot(x.before))}<br>${esc(pv(p.before))}</span></li>
      <li class="in"><span>Inside the transaction</span><span class="mono">${esc(pv(p.inside))}</span></li>
      <li class="${same ? 'same' : 'diff'}"><span>After ROLLBACK</span><span class="mono">${esc(tot(x.after))}<br>${esc(pv(p.after))}</span></li>
    </ol><p class="ft-same ${same ? 'ok' : 'bad'}">${same ? 'Identical before and after: nothing was kept.' : 'The counts differ: check the Envelope tab.'}</p>`;
  }
  function featToEditor(c) {
    ta.value = c.kind === 'txn' && !c.readMode ? c.script(c.params) : (c.readMode ? c.readIfPresent.cypher : c.cypher);
    syncEditor();
    markExample(null);
    curFeat = c.id; curFeatText = ta.value;
    $('#ed-title').textContent = c.title;
    try { history.replaceState(history.state, '', location.pathname + location.search + '#feat=' + c.id); } catch (e) { /* keep the URL */ }
  }
  async function runFeature(id) {
    if (!ready) return;
    const c = featDef(id);
    if (!c) return;
    const st = featState[id] = { status: 'run', deep: c.isDeep };
    featToEditor(c);
    renderFeatures();
    runBtn.disabled = true;
    $('#timing').innerHTML = `<span class="pill">${esc(t('play.running'))}</span>`;
    try {
      if (c.kind === 'txn' && !c.readMode) {
        const m = await execTxn(c.steps.map((s) => ({ cypher: s.cypher, write: !!s.write, profile: !!s.main })), c.params, c.probe);
        if (m.type === 'dead') throw new Error(t('play.crashed'));
        if (!m.txn) throw new Error(m.error || 'no transaction result');
        const steps = m.txn.steps.map((s) => JSON.parse(s.envelope));
        const bad = steps.find((e) => e.error);
        if (bad) throw new Error(bad.error);
        if (m.error) throw new Error(m.error);
        const mi = c.steps.findIndex((s) => s.main);
        const main = steps[mi], prof = steps[mi + 1];
        last = { env: main, raw: m.txn.steps[mi].envelope, ms: main.elapsed_ms, roundTrip: m.roundTrip, write: false, cypher: c.steps[mi].cypher, plan: prof, txn: true };
        Object.assign(st, { status: 'ok', ms: main.elapsed_ms, headline: c.headline(main.rows || [], { num }), profile: planSummary(prof), txn: m.txn, total: m.ms });
      } else {
        if (c.kind === 'fulltext') {
          st.note = 'Checking the full-text index'; renderFeatures();
          const have = await exec("SHOW INDEXES YIELD name, type WHERE type = 'FULLTEXT' RETURN name");
          const names = (JSON.parse(have.envelope || '{}').rows || []).map((r) => r.name);
          if (!names.includes(c.index.name)) {
            st.note = 'Building the full-text index in this tab, once'; renderFeatures();
            const mk = await exec(c.index.create, true);
            const e = JSON.parse(mk.envelope || '{"error":"' + (mk.error || 'no envelope') + '"}');
            if (e.error) throw new Error(e.error);
            st.indexMs = e.elapsed_ms;
            st.indexNote = `Index built in this tab in ${secs(e.elapsed_ms)} s (CREATE FULLTEXT INDEX), kept in this browser for the next runs.`;
          } else st.indexNote = 'Full-text index found in this browser\'s copy of the graph.';
          st.note = null;
        }
        const cypher = c.readMode ? c.readIfPresent.cypher : c.cypher;
        const m = await exec(cypher, false);
        if (!m.envelope) throw new Error(m.error || 'error');
        const env = JSON.parse(m.envelope);
        if (env.error) { last = { env, raw: m.envelope, ms: m.ms, roundTrip: m.roundTrip, write: false, cypher, plan: null }; throw new Error(env.error); }
        last = { env, raw: m.envelope, ms: m.ms, roundTrip: m.roundTrip, write: false, cypher, plan: null };
        const p = await exec('PROFILE ' + stripLead(cypher), false);
        let pe = null; try { pe = JSON.parse(p.envelope); } catch (e) { pe = { error: p.error || 'no envelope' }; }
        last.plan = pe;
        const head = c.readMode ? `${num((env.rows || []).length)} runs in the agent's memory` : c.headline(env.rows || [], { num });
        Object.assign(st, { status: 'ok', ms: env.elapsed_ms, headline: head, profile: planSummary(pe) });
      }
    } catch (err) {
      Object.assign(st, { status: 'err', error: String(err && err.message || err) });
    }
    runBtn.disabled = !ready;
    renderFeatures();
    renderTiming();
    renderView();
  }
  const feats = $('#feats');
  if (feats) {
    feats.addEventListener('click', (e) => {
      const r = e.target.closest('[data-run]');
      if (r) { runFeature(r.dataset.run); return; }
      const p = e.target.closest('[data-plan]');
      if (p) { setView('plan'); $('#result').scrollIntoView({ behavior: 'smooth', block: 'start' }); return; }
      const rows = e.target.closest('[data-rows]');
      if (rows) { e.preventDefault(); setView('table'); $('#result').scrollIntoView({ behavior: 'smooth', block: 'start' }); }
    });
    feats.addEventListener('change', (e) => {
      if (e.target.id !== 'ft-plant') return;
      const v = normPlant(e.target.value);
      if (/^[A-Z0-9][A-Z0-9-]{1,23}$/.test(v)) { whatifPlant = v; e.target.value = v; } else e.target.value = whatifPlant;
    });
    feats.addEventListener('keydown', (e) => {
      if (e.target.id === 'ft-plant' && e.key === 'Enter') { e.preventDefault(); e.target.dispatchEvent(new Event('change', { bubbles: true })); runFeature('whatif'); }
    });
  }

  /* ---------------------------------------------------------------- run and render */
  let last = null, view = 'table';
  async function run() {
    if (!ready) return;
    if (curFeat && ta.value === curFeatText) { runFeature(curFeat); return; }
    const cypher = ta.value.trim();
    if (!cypher) return;
    const write = $('#write').checked;
    runBtn.disabled = true;
    $('#timing').innerHTML = `<span class="pill">${esc(t('play.running'))}</span>`;
    const m = await exec(cypher, write);
    runBtn.disabled = !ready;
    let env = null;
    if (m.envelope) { try { env = JSON.parse(m.envelope); } catch (e) { env = { error: 'unreadable envelope: ' + e.message }; } }
    else env = { error: m.type === 'dead' ? t('play.crashed') : (m.error || 'error') };
    last = { env, raw: m.envelope || '', ms: m.ms, roundTrip: m.roundTrip, write, cypher, plan: null };
    if (write && info && info.where === 'opfs' && env.stats && Object.values(env.stats).some((v) => typeof v === 'number' && v > 0)) {
      info.modified = true; renderReady();
    }
    renderTiming();
    renderView();
  }
  runBtn.addEventListener('click', run);

  function renderTiming() {
    if (!last) return;
    const e = last.env;
    const bits = [];
    if (e.error) bits.push(`<span class="pill err">${esc(t('play.t_error'))}</span>`);
    else bits.push(`<span class="pill ok">${esc(t('play.rows', { n: (e.rows || []).length }))}</span>`);
    if (typeof e.elapsed_ms === 'number') bits.push(`<span class="pill"><span class="mono">${esc(ms(e.elapsed_ms))} ms</span>${esc(t('play.t_engine'))}</span>`);
    if (typeof last.roundTrip === 'number') bits.push(`<span class="pill"><span class="mono">${esc(ms(last.roundTrip))} ms</span>${esc(t('play.t_round'))}</span>`);
    if (typeof e.parse_ms === 'number' && typeof e.execute_ms === 'number')
      bits.push(`<span class="mono">${esc(t('play.t_split', { p: ms(e.parse_ms), q: ms(e.plan_ms || 0), e: ms(e.execute_ms) }))}</span>`);
    if (last.write) bits.push(`<span class="pill write">${esc(t('play.t_write'))}</span>`);
    if (!e.error && !last.write && view !== 'plan') bits.push(`<button type="button" class="planlink" id="planlink">${esc(t('play.plan_show'))}</button>`);
    $('#timing').innerHTML = bits.join('');
    markGraphTab();
  }
  $('#timing').addEventListener('click', (e) => { if (e.target.closest('#planlink')) setView('plan'); });

  document.querySelector('.rtabs').addEventListener('click', (e) => {
    const b = e.target.closest('button[data-view]');
    if (b) setView(b.dataset.view);
  });
  function setView(v) {
    view = v;
    document.querySelectorAll('.rtabs button').forEach((x) => x.setAttribute('aria-selected', String(x.dataset.view === v)));
    renderTiming();
    renderView();
  }
  function renderView() {
    ['table', 'graph', 'plan', 'json'].forEach((v) => { $('#v-' + v).hidden = v !== view; });
    if (!last) return;
    if (view === 'table') renderTable();
    else if (view === 'graph') renderGraph();
    else if (view === 'plan') renderPlan();
    else renderJson();
  }

  const isNode = (v) => v && typeof v === 'object' && v.kind === 'node';
  const isRel = (v) => v && typeof v === 'object' && v.kind === 'relationship';
  const isPath = (v) => Array.isArray(v) && v.length > 0 && v.every((x) => isNode(x) || isRel(x)) && v.some(isRel);
  const KNOWN = ['Plant', 'Recall', 'Brand', 'BrandFamily', 'Product', 'Country', 'Additive', 'Source'];
  function nodeName(n) {
    const p = n.properties || {}, l = (n.labels || [])[0];
    if (l === 'Plant' || l === 'Country' || l === 'Additive') return p.code || p.name || '#' + n.id;
    if (l === 'Recall') return p.id || p.title || '#' + n.id;
    if (l === 'Source') return p.id || p.title || '#' + n.id;
    return p.name || p.title || p.code || p.id || p.key || '#' + n.id;
  }
  function nodePill(n) {
    const l = (n.labels || [])[0] || '';
    const cls = KNOWN.includes(l) ? l : 'other';
    const tip = JSON.stringify(n.properties || {}).slice(0, 300);
    return `<span class="nd ${cls}" title="${esc(tip)}"><i>${esc(l || 'node')}</i>${esc(nodeName(n))}</span>`;
  }
  const relTag = (r) => `<span class="rl">-[:${esc(r.type)}]-</span>`;
  function cell(v) {
    if (v === null || v === undefined) return '<span class="v-null">null</span>';
    if (typeof v === 'boolean') return `<span class="v-bool">${v}</span>`;
    if (typeof v === 'number') return esc(String(v));
    if (typeof v === 'string') return /^https?:\/\/\S+$/.test(v) ? `<a href="${esc(v)}" target="_blank" rel="noopener">${esc(v.replace(/^https?:\/\//, '').slice(0, 48))}</a>` : esc(v);
    if (isNode(v)) return nodePill(v);
    if (isRel(v)) return relTag(v);
    if (isPath(v)) return `<span class="path">${v.map((x) => isNode(x) ? nodePill(x) : relTag(x)).join('')}</span>`;
    if (Array.isArray(v)) {
      if (!v.length) return '<span class="v-null">[]</span>';
      const objs = v.some((x) => x && typeof x === 'object');
      if (!objs && v.some((x) => typeof x === 'string' && x.length > 40)) {   // long texts (titles): one per line, the first 4
        return `<span class="v-lines">${v.slice(0, 4).map((x) => `<span class="v-line" title="${esc(x)}">${cell(x)}</span>`).join('')}${v.length > 4 ? `<span class="v-more">+${num(v.length - 4)}</span>` : ''}</span>`;
      }
      const shown = v.slice(0, 12).map((x) => cell(x)).join(objs ? '' : '<span class="sep">, </span>');
      return `<span class="v-list">${shown}${v.length > 12 ? `<span class="v-more">+${num(v.length - 12)}</span>` : ''}</span>`;
    }
    return `<span class="v-map">${esc(JSON.stringify(v, null, 1).slice(0, 600))}</span>`;
  }
  function renderTable() {
    const e = last.env, box = $('#v-table');
    if (e.error) { box.innerHTML = `<pre class="err-box">${esc(e.error)}</pre>`; return; }
    const cols = e.columns || [], rows = e.rows || [];
    if (!cols.length) { box.innerHTML = `<p class="placeholder">${esc(t('play.no_columns', { stats: statsLine(e.stats) }))}</p>`; return; }
    if (!rows.length) { box.innerHTML = `<p class="placeholder">${esc(t('play.no_rows'))}</p>`; return; }
    const numeric = cols.map((c) => rows.every((r) => r[c] === null || typeof r[c] === 'number'));
    const codey = cols.map((c) => rows.every((r) => r[c] === null || (typeof r[c] === 'string' && /^[\w.-]{2,24}$/.test(r[c]) && /\d/.test(r[c]))));
    const pathy = cols.map((c) => rows.some((r) => isPath(r[c])));
    const texty = cols.map((c) => rows.some((r) => typeof r[c] === 'string' && r[c].length > 40) || rows.some((r) => Array.isArray(r[c]) && r[c].length > 2));
    const shown = rows.slice(0, MAX_ROWS);
    box.innerHTML = `<div class="tablewrap"><table class="rt"><thead><tr>${cols.map((c) => `<th scope="col">${esc(c)}</th>`).join('')}</tr></thead><tbody>`
      + shown.map((r) => `<tr>${cols.map((c, i) => `<td data-col="${esc(c)}" class="${numeric[i] ? 'n' : codey[i] ? 'c' : pathy[i] ? 'p' : texty[i] ? 't' : ''}">${cell(r[c])}</td>`).join('')}</tr>`).join('')
      + '</tbody></table></div>'
      + (rows.length > MAX_ROWS ? `<p class="more-rows">${esc(t('play.more_rows', { shown: num(MAX_ROWS), n: num(rows.length) }))}</p>` : '');
  }
  function statsLine(s) {
    if (!s) return '';
    return Object.entries(s).filter(([, v]) => typeof v === 'number' && v > 0).map(([k, v]) => `${k}: ${v}`).join(', ') || '0';
  }
  function renderJson() {
    const raw = last.raw ? JSON.stringify(JSON.parse(last.raw), null, 2) : JSON.stringify(last.env, null, 2);
    $('#jsonout').textContent = raw.length > 200000 ? raw.slice(0, 200000) + '\n…' : raw;
  }

  /* PROFILE plan: the same statement run again with PROFILE, read-only, its operator tree drawn as an indented list */
  async function renderPlan() {
    const box = $('#v-plan');
    const mine = last;
    if (mine.env.error) { box.innerHTML = `<pre class="err-box">${esc(mine.env.error)}</pre>`; return; }
    if (!mine.plan) {
      box.innerHTML = `<p class="placeholder"><span class="pill">${esc(t('play.plan_running'))}</span></p>`;
      const stmt = mine.cypher.replace(/^\s*(?:\/\/[^\n]*\n\s*)*/, '').replace(/^(PROFILE|EXPLAIN)\s+/i, '');
      const m = await exec('PROFILE ' + stmt, false);
      let env = null;
      try { env = JSON.parse(m.envelope); } catch (e) { env = { error: m.error || 'no envelope' }; }
      mine.plan = env;
      if (last !== mine || view !== 'plan') return;
    }
    const env = mine.plan;
    if (env.error) { box.innerHTML = `<pre class="err-box">${esc(env.error)}</pre>`; return; }
    const root = env.plan && env.plan.root;
    if (!root) { box.innerHTML = `<p class="placeholder">${esc(t('play.plan_none'))}</p>`; return; }
    const rows = [];
    const walk = (n, depth) => { rows.push({ n, depth }); (n.children || []).forEach((c) => walk(c, depth + 1)); };
    walk(root, 0);
    const maxMs = Math.max(0.001, ...rows.map((r) => (r.n.actual && r.n.actual.time_ms) || 0));
    const li = rows.map(({ n, depth }) => {
      const a = n.actual || {};
      const share = Math.round(100 * ((a.time_ms || 0) / maxMs));
      return `<li style="--d:${Math.min(depth, 8)}"><div class="op-h"><span class="op-n">${esc(n.operator)}</span>`
        + `<span class="op-m mono"><span title="${esc(t('play.plan_rows'))}">${esc(num(a.rows || 0))} ${esc(t('play.plan_rows'))}</span>`
        + `<span title="${esc(t('play.plan_hits'))}">${esc(num(a.db_hits || 0))} ${esc(t('play.plan_hits'))}</span>`
        + `<span>${esc(ms(a.time_ms || 0))} ms</span></span></div>`
        + (share >= 1 ? `<i class="op-bar" style="width:${share}%"></i>` : '')
        + (n.details ? `<div class="op-d mono">${esc(String(n.details).slice(0, 220))}</div>` : '') + '</li>';
    }).join('');
    box.innerHTML = `<div class="plan-h"><h3>${esc(t('play.plan_h'))}</h3><p>${esc(t('play.plan_sub'))} <span class="mono">${esc(t('play.plan_total', { ms: ms(env.elapsed_ms || 0) }))}</span></p></div><ol class="plan">${li}</ol>`;
  }

  /* graph view: cytoscape (the app's own copy on cdnjs), loaded the first time the tab opens.
     Most results here are paths and stars (a recall, its plant, the products made there). A result whose graph is
     a forest is drawn as a tidy tree read from left to right: the centre of each tree in the middle, its branches
     split to the left and to the right, one leaf per row, a chain on one line with its labels above and below.
     A result with a cycle gets a force layout, a very large one rings, nodes alone a grid. The drawing is then
     fitted to the panel, never zoomed past FIT_MAX. */
  let cy = null, cyLoading = null;
  function loadCyto() {
    if (window.cytoscape) return Promise.resolve();
    if (!cyLoading) cyLoading = new Promise((ok, ko) => { const s = document.createElement('script'); s.src = CYTO; s.onload = ok; s.onerror = () => ko(new Error('cytoscape')); document.head.appendChild(s); });
    return cyLoading;
  }
  function collectGraph(env) {
    const nodes = new Map(), rels = new Map();
    const walk = (v) => {
      if (!v || typeof v !== 'object') return;
      if (isNode(v)) { if (!nodes.has(v.id) && nodes.size < MAX_GRAPH) nodes.set(v.id, v); return; }
      if (isRel(v)) { rels.set(v.id, v); return; }
      if (Array.isArray(v)) { v.forEach(walk); return; }
      Object.values(v).forEach(walk);
    };
    (env.rows || []).forEach(walk);
    return { nodes: [...nodes.values()], rels: [...rels.values()].filter((r) => nodes.has(r.start_node) && nodes.has(r.end_node)), capped: nodes.size >= MAX_GRAPH };
  }
  const FILL = { Plant: '#8FB08F', Recall: '#C9654C', Brand: '#8FAAC8', BrandFamily: '#BFD0E3', Product: '#B3AEA4', Country: '#EEF2EA', Additive: '#FFFFFF', Source: '#D8E0D2' };
  const SOFT = { Plant: '#E1EBDD', Recall: '#F4E2DC', Brand: '#E4ECF4', BrandFamily: '#E4ECF4', Product: '#ECEEEA', Country: '#FFFFFF', Additive: '#FFFFFF', Source: '#EEF2EA' };
  const INK = { Plant: '#3F5E45', Recall: '#8E3B28', Brand: '#3E5F84', BrandFamily: '#3E5F84', Product: '#5F5A52', Country: '#5F5A52', Additive: '#2F3A2F', Source: '#5F6B5F' };
  const FIT_PAD = 28, FIT_MAX = 1.15, GBOX_MIN = 260;
  function fitGraph() {
    if (!cy) return;
    cy.fit(undefined, FIT_PAD);
    if (cy.zoom() > FIT_MAX) { cy.zoom(FIT_MAX); cy.center(); }
  }
  // fitted, then the panel shrinks to the drawing when the drawing is much flatter (a chain, a few nodes)
  function fitAndShrink() {
    if (!cy) return;
    fitGraph();
    const box = cy.container(), need = Math.ceil(cy.elements().renderedBoundingBox().h + 2 * FIT_PAD);
    if (need < box.clientHeight - 60) { box.style.height = Math.max(GBOX_MIN, need) + 'px'; cy.resize(); fitGraph(); }
  }
  /* the tidy tree: positions and label sides of every node, or null when the result is not a forest that fits.
     W and H are the panel's size: the columns and rows are spaced to fill it at a zoom close to 1. */
  function treeLayout(g, W, H) {
    const narrow = W < 560;                     // a phone: one side only, a chain drawn top to bottom
    const ids = g.nodes.map((n) => n.id);
    const order = new Map(ids.map((id, i) => [id, i]));     // the order the result met the nodes
    const adj = new Map(ids.map((id) => [id, new Set()]));
    for (const r of g.rels) {
      if (r.start_node === r.end_node) return null;
      adj.get(r.start_node).add(r.end_node); adj.get(r.end_node).add(r.start_node);
    }
    const bfs = (src) => {
      const d = new Map([[src, 0]]), q = [src];
      for (let i = 0; i < q.length; i++) adj.get(q[i]).forEach((b) => { if (!d.has(b)) { d.set(b, d.get(q[i]) + 1); q.push(b); } });
      return d;
    };
    const seen = new Set(), trees = [];
    for (const id of ids) {
      if (seen.has(id)) continue;
      const comp = [...bfs(id).keys()];
      comp.forEach((a) => seen.add(a));
      if (comp.reduce((s, a) => s + adj.get(a).size, 0) / 2 !== comp.length - 1) return null;   // a cycle
      // the root: the centre of the tree (smallest eccentricity), on a tie the node the result met first
      let root = comp[0], best = Infinity;
      comp.forEach((a) => { const ecc = Math.max(...bfs(a).values()); if (ecc < best || (ecc === best && order.get(a) < order.get(root))) { best = ecc; root = a; } });
      const chain = comp.every((a) => adj.get(a).size <= 2);
      if (narrow && chain) root = comp.filter((a) => adj.get(a).size <= 1).reduce((x, y) => (order.get(x) <= order.get(y) ? x : y));
      const kids = new Map(), depth = new Map([[root, 0]]), q = [root];
      for (let i = 0; i < q.length; i++) {
        const k = [...adj.get(q[i])].filter((b) => !depth.has(b));
        k.forEach((b) => { depth.set(b, depth.get(q[i]) + 1); q.push(b); });
        kids.set(q[i], k);
      }
      // bottom-up: branches in the order the result met them, leaves counted per branch
      const first = new Map(), leaves = new Map();
      for (let i = q.length - 1; i >= 0; i--) {
        const a = q[i], k = kids.get(a);
        k.sort((x, y) => first.get(x) - first.get(y));
        first.set(a, Math.min(order.get(a), ...k.map((b) => first.get(b))));
        leaves.set(a, k.length ? k.reduce((s, b) => s + leaves.get(b), 0) : 1);
      }
      // the first branches go left until they hold half of the leaves, the others right (a lone branch goes right)
      const rk = kids.get(root), total = rk.reduce((s, b) => s + leaves.get(b), 0), sides = [[], []];
      let acc = 0;
      rk.forEach((b) => { if (!narrow && rk.length > 1 && !sides[1].length && acc * 2 < total) { sides[0].push(b); acc += leaves.get(b); } else sides[1].push(b); });
      trees.push({ root, kids, depth, sides, rows: [acc, total - acc], chain });
    }
    const rows = trees.reduce((s, tr) => s + Math.max(1, tr.rows[0], tr.rows[1]), 0) + (trees.length - 1) * 0.6;
    if (rows > 70) return null;                 // too many rows to read: rings instead
    let dl = 0, dr = 0;
    trees.forEach((tr) => tr.sides.forEach((list, si) => {
      const walk = (a) => { if (si) dr = Math.max(dr, tr.depth.get(a)); else dl = Math.max(dl, tr.depth.get(a)); tr.kids.get(a).forEach(walk); };
      list.forEach(walk);
    }));
    const star = trees.some((tr) => !tr.chain);
    const room = star ? Math.max(190, Math.min(250, W * 0.16)) : 80;   // beside the outer columns: the leaves of a star carry their labels there
    const cols = dl + dr;
    const colGap = cols ? Math.max(110, Math.min(260, (W - 2 * room - 2 * FIT_PAD) / cols)) : 0;
    const rowGap = Math.max(narrow ? 26 : 15, Math.min(44, (H - 2 * FIT_PAD) / rows));
    const alt = colGap < 200;                   // narrow columns: the labels of a chain alternate above and below
    const pos = {}, cls = {}, quiet = {};
    let top = 0;
    trees.forEach((tr) => {
      const h = Math.max(1, tr.rows[0], tr.rows[1]), mid = top + (h - 1) * rowGap / 2;
      tr.sides.forEach((list, si) => {
        const s = si ? 1 : -1, y0 = mid - (tr.rows[si] - 1) * rowGap / 2;
        let slot = 0;
        const place = (a) => {
          const k = tr.kids.get(a), x = s * tr.depth.get(a) * colGap;
          if (!k.length) {
            pos[a] = { x, y: y0 + rowGap * slot++ };
            cls[a] = tr.chain ? (alt && tr.depth.get(a) % 2 ? 'lt' : 'lb') : (s < 0 ? 'll' : 'lr');
            quiet[a] = rowGap < 16 && !tr.chain;
          } else {
            k.forEach(place);
            pos[a] = { x, y: (pos[k[0]].y + pos[k[k.length - 1]].y) / 2 };
            cls[a] = alt && tr.depth.get(a) % 2 ? 'lt' : 'lb';
          }
        };
        list.forEach(place);
      });
      pos[tr.root] = { x: 0, y: mid };
      cls[tr.root] = 'lb';
      top += (h + 0.6) * rowGap;
    });
    if (narrow && trees.length === 1 && trees[0].chain && cols) {
      // one chain on a phone: top to bottom, every label on the right
      Object.keys(pos).forEach((a) => { pos[a] = { x: 0, y: pos[a].x / colGap * 78 }; cls[a] = 'lr'; });
      return { pos, cls, quiet, inner: 200, outer: Math.max(150, W - 2 * FIT_PAD - 60), height: cols * 78 + 2 * FIT_PAD + 40 };
    }
    return { pos, cls, quiet, inner: Math.round(Math.min(230, alt ? 2 * colGap - 18 : colGap - 18)), outer: room - 18,
      height: narrow ? Math.ceil(rows * rowGap + 2 * FIT_PAD + 20) : 0 };
  }
  async function renderGraph() {
    const e = last.env, box = $('#gbox'), note = $('#gnote'), props = $('#gprops');
    props.hidden = true;
    if (cy) { cy.destroy(); cy = null; }
    box.style.height = '';
    const empty = (html) => { box.classList.add('is-empty'); box.innerHTML = `<div class="gempty">${html}</div>`; note.textContent = ''; };
    box.classList.remove('is-empty');
    if (e.error) { empty(esc(e.error)); return; }
    const g = collectGraph(e);
    if (!g.nodes.length) {
      // a result of values only (counts, names, lists): say so plainly and offer the table, where the answer is
      empty(`<div><p>${esc(t('play.no_graph'))}</p><button type="button" class="btn small" data-goview="table">${esc(t('play.no_graph_btn'))}</button></div>`);
      return;
    }
    box.innerHTML = '';
    note.textContent = t('play.graph_note', { nodes: num(g.nodes.length), rels: num(g.rels.length) }) + (g.capped ? ' ' + t('play.graph_cap', { n: num(MAX_GRAPH) }) : '');
    try { await loadCyto(); } catch (err) { empty(esc(t('play.graph_offline'))); return; }
    if (view !== 'graph' || last.env !== e) return;
    const W = box.clientWidth || 800, H = box.clientHeight || 440;
    drawnW = box.clientWidth;
    const tree = g.rels.length ? treeLayout(g, W, H) : null;
    if (tree && tree.height > H) box.style.height = Math.min(tree.height, 900) + 'px';   // a phone: the panel grows to the rows
    const mode = tree ? 'tree' : !g.rels.length ? 'grid' : g.nodes.length > 60 ? 'rings' : 'force';
    const crowded = mode === 'grid' ? g.nodes.length > 40 : g.nodes.length > (mode === 'force' ? 24 : 14);
    const els = g.nodes.map((n) => { const l = (n.labels || [])[0] || ''; const name = String(nodeName(n)); const big = (l === 'Plant' || l === 'Recall') ? 1 : 0;
      const quiet = tree ? (tree.quiet[n.id] && !big ? 1 : 0) : (crowded && !big ? 1 : 0);
      return { data: { id: 'n' + n.id, label: name.length > 32 ? name.slice(0, 31) + '…' : name, fill: FILL[l] || '#EEF2EA', ink: INK[l] || '#2F3A2F', big, quiet, raw: n },
        classes: tree ? tree.cls[n.id] : '', position: tree ? tree.pos[n.id] : undefined }; })
      .concat(g.rels.map((r) => ({ data: { id: 'r' + r.id, source: 'n' + r.start_node, target: 'n' + r.end_node, label: r.type, quiet: g.rels.length > (tree ? 16 : 10) ? 1 : 0, raw: r } })));
    const inner = tree ? tree.inner : 150, outer = tree ? tree.outer : 150;
    cy = window.cytoscape({
      container: box, elements: els, minZoom: 0.2, maxZoom: 1.6,
      style: [
        { selector: 'node', style: { 'background-color': 'data(fill)', 'border-color': 'data(ink)', 'border-width': 2, width: 22, height: 22,
          label: 'data(label)', color: '#2F3A2F', 'font-family': 'Nunito Sans, system-ui, sans-serif', 'font-size': 11, 'font-weight': 700,
          'text-valign': 'bottom', 'text-margin-y': 5, 'text-wrap': 'ellipsis', 'text-max-width': inner, 'text-background-color': '#F7F8F4', 'text-background-opacity': 0.85, 'text-background-padding': 2 } },
        { selector: 'node[big = 1]', style: { width: 34, height: 34, 'border-width': 3, 'font-size': 12.5, 'font-weight': 800 } },
        { selector: 'node.lt', style: { 'text-valign': 'top', 'text-margin-y': -5 } },
        { selector: 'node.ll', style: { 'text-valign': 'center', 'text-halign': 'left', 'text-margin-y': 0, 'text-margin-x': -7, 'text-max-width': outer } },
        { selector: 'node.lr', style: { 'text-valign': 'center', 'text-halign': 'right', 'text-margin-y': 0, 'text-margin-x': 7, 'text-max-width': outer } },
        { selector: 'node[quiet = 1]', style: { 'text-opacity': 0, 'text-background-opacity': 0 } },
        { selector: 'node:selected', style: { 'border-width': 4, 'border-color': '#2F3A2F' } },
        { selector: 'node.hov, node:selected', style: { 'text-opacity': 1, 'text-background-opacity': 0.85, 'z-index': 9 } },
        { selector: 'edge', style: { width: 1.6, 'line-color': '#C5D0BE', 'target-arrow-color': '#C5D0BE', 'target-arrow-shape': 'triangle', 'curve-style': 'bezier', 'arrow-scale': 0.8,
          label: 'data(label)', 'font-size': 8.5, 'font-family': 'JetBrains Mono, monospace', color: '#5F6B5F', 'text-rotation': 'autorotate', 'text-background-color': '#F7F8F4', 'text-background-opacity': 0.9, 'text-background-padding': 1 } },
        { selector: 'edge[quiet = 1]', style: { 'text-opacity': 0, 'text-background-opacity': 0 } },
        { selector: 'edge.hov', style: { 'text-opacity': 1, 'text-background-opacity': 0.9, 'line-color': '#8FB08F', 'target-arrow-color': '#8FB08F' } },
      ],
      layout: { name: 'preset', fit: false },
    });
    if (mode === 'tree') fitAndShrink();
    else {
      const opts = mode === 'grid'
        ? { name: 'grid', cols: Math.max(1, Math.min(g.nodes.length, Math.floor((W - 2 * FIT_PAD) / 170))), avoidOverlap: true, avoidOverlapPadding: 24 }
        : mode === 'rings'
          ? { name: 'concentric', minNodeSpacing: 26, concentric: (n) => n.degree(), levelWidth: () => 2 }
          // tried on cyclic results of 27 and 36 nodes: no node overlap, fitted at a zoom near 0.9
          : { name: 'cose', randomize: true, idealEdgeLength: () => 70, edgeElasticity: () => 60,
            nodeRepulsion: () => 12000, nodeOverlap: 10, gravity: 4, componentSpacing: 40, numIter: 1500 };
      const lay = cy.layout(Object.assign({ animate: false, fit: false, padding: FIT_PAD }, opts));
      lay.one('layoutstop', fitAndShrink);
      lay.run();
    }
    cy.on('mouseover', 'node, edge', (ev) => ev.target.addClass('hov'));
    cy.on('mouseout', 'node, edge', (ev) => ev.target.removeClass('hov'));
    cy.on('tap', 'node, edge', (ev) => {
      const raw = ev.target.data('raw');
      props.hidden = false;
      props.textContent = (raw.kind === 'node' ? `(:${(raw.labels || []).join(':')})` : `[:${raw.type}]`) + '\n' + JSON.stringify(raw.properties || {}, null, 2);
    });
  }
  $('#v-graph').addEventListener('click', (e) => { const b = e.target.closest('[data-goview]'); if (b) setView(b.dataset.goview); });
  // a new panel width: the drawing is laid out again for it (the columns and rows follow the panel size)
  let refit = 0, drawnW = 0;
  window.addEventListener('resize', () => { clearTimeout(refit); refit = setTimeout(() => { const w = $('#gbox').clientWidth; if (cy && view === 'graph' && last && w !== drawnW) renderGraph(); }, 200); });
  // the Graph tab, dimmed with a tooltip when the current result has nothing to draw (counts, names, lists)
  function markGraphTab() {
    const b = document.querySelector('.rtabs button[data-view="graph"]');
    const none = !!(last && last.env && !last.env.error && !collectGraph(last.env).nodes.length);
    b.classList.toggle('nograph', none);
    if (none) b.title = t('play.no_graph_tab'); else b.removeAttribute('title');
  }

  /* ---------------------------------------------------------------- schema, read from the engine */
  // Places of the diagram (viewBox 600 x 420): Recall and Product face each other with Plant and Country between
  // them (the walk recall, plant, sister products), brands on the right, the additive reference bottom left.
  const POS = { Recall: [255, 40], BrandFamily: [520, 40], Plant: [66, 165], Country: [400, 165], Product: [255, 290],
    Brand: [520, 290], Additive: [66, 290], Source: [66, 388] };
  async function loadSchema() {
    const [viz, labels, types] = await Promise.all([
      exec('CALL db.schema.visualization()'),
      exec('MATCH (n) RETURN labels(n)[0] AS label, count(*) AS n ORDER BY n DESC'),
      exec('MATCH ()-[r]->() RETURN type(r) AS type, count(*) AS n ORDER BY n DESC'),
    ]);
    const parse = (m) => { try { return JSON.parse(m.envelope); } catch (e) { return { rows: [] }; } };
    const V = parse(viz), L = parse(labels), R = parse(types);
    const engineMs = [V, L, R].reduce((s, e) => s + (e.elapsed_ms || 0), 0);
    $('#schema-ms').textContent = t('play.schema_ms', { q: 3, ms: ms(engineMs) });
    const lc = Object.fromEntries((L.rows || []).map((r) => [r.label, r.n]));
    $('#schema-lists').innerHTML = `<div><h3>${esc(t('play.labels_h'))}</h3><ul>${(L.rows || []).map((r) => `<li><span>${esc(r.label)}</span><span>${esc(num(r.n))}</span></li>`).join('')}</ul></div>`
      + `<div><h3>${esc(t('play.types_h'))}</h3><ul>${(R.rows || []).map((r) => `<li><span>${esc(r.type)}</span><span>${esc(num(r.n))}</span></li>`).join('')}</ul></div>`;
    // the diagram: nodes and relationship types exactly as db.schema.visualization() returns them;
    // the types between the same two labels share one arrow and stack their names on it
    const row = (V.rows || [])[0] || {};
    const byId = {};
    (row.nodes || []).forEach((n) => { byId[n.id] = (n.properties && n.properties.name) || (n.labels || [])[0]; });
    const pairs = new Map();
    (row.relationships || []).forEach((r) => {
      const a = byId[r.start_node], b = byId[r.end_node], k = a + '>' + b;
      if (!pairs.has(k)) pairs.set(k, { a, b, types: [] });
      if (!pairs.get(k).types.includes(r.type)) pairs.get(k).types.push(r.type);
    });
    const H = 54, BW = (n) => Math.max(80, Math.round(String(n).length * 10.6 + 26));
    // where the segment between two box centres crosses the box border (plus a gap)
    const cut = (dx, dy, w, gap) => Math.min((w / 2 + gap) / Math.abs(dx || 1e-9), (H / 2 + gap) / Math.abs(dy || 1e-9));
    const edgeSvg = [...pairs.values()].filter((x) => POS[x.a] && POS[x.b] && x.a !== x.b).map((x) => {
      const [x1, y1] = POS[x.a], [x2, y2] = POS[x.b];
      const dx = x2 - x1, dy = y2 - y1;
      const f1 = cut(dx, dy, BW(x.a), 3), f2 = cut(dx, dy, BW(x.b), 7);
      const ax = x1 + dx * f1, ay = y1 + dy * f1, bx = x2 - dx * f2, by = y2 - dy * f2;
      const mx = (ax + bx) / 2, my = (ay + by) / 2;
      const n = x.types.length, lw = Math.max(...x.types.map((t) => t.length)) * 7.9 + 8, lh = 18 * n;
      return `<line class="se" x1="${ax.toFixed(1)}" y1="${ay.toFixed(1)}" x2="${bx.toFixed(1)}" y2="${by.toFixed(1)}" marker-end="url(#arr)"/>`
        + `<rect class="stb" x="${(mx - lw / 2).toFixed(1)}" y="${(my - lh / 2).toFixed(1)}" width="${lw.toFixed(1)}" height="${lh}" rx="5"/>`
        + x.types.map((t, i) => `<text class="st" x="${mx.toFixed(1)}" y="${(my - lh / 2 + 18 * i + 13.5).toFixed(1)}" text-anchor="middle">${esc(t)}</text>`).join('');
    }).join('');
    const nodeSvg = Object.values(byId).filter((n) => POS[n]).map((n) => {
      const [x, y] = POS[n], W = BW(n);
      return `<g class="sn"><rect x="${x - W / 2}" y="${y - H / 2}" width="${W}" height="${H}" rx="${H / 2}" fill="${SOFT[n] || '#EEF2EA'}" stroke="${INK[n] || '#2F3A2F'}"/>`
        + `<text class="sl" x="${x}" y="${y - 1}" text-anchor="middle" fill="${INK[n] || '#2F3A2F'}">${esc(n)}</text><text class="sc" x="${x}" y="${y + 17}" text-anchor="middle">${esc(num(lc[n] || 0))}</text></g>`;
    }).join('');
    $('#schema-svg').innerHTML = `<svg viewBox="0 0 600 420" role="img"><defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="#C5D0BE"/></marker></defs>${edgeSvg}${nodeSvg}</svg>`;
  }

  /* ---------------------------------------------------------------- language */
  // narrow screens: the tab row scrolls, bring this page's tab into view
  const tabs = document.querySelector('.tabs'), onTab = tabs && tabs.querySelector('a.on');
  if (tabs && onTab && tabs.scrollWidth > tabs.clientWidth) tabs.scrollLeft = Math.max(0, onTab.offsetLeft - (tabs.clientWidth - onTab.offsetWidth) / 2);

  I.ready.then(() => {
    renderFeatures();
    renderExamples();
    markExample(current);
    syncEditor();
    init();
  });
  I.on(() => {
    renderFeatures();
    renderExamples();
    markExample(current);
    if (scope) renderSizes();
    renderReady();
    if (ready) { $('#schema-ms').textContent = ''; loadSchema(); }
    if (last) { renderTiming(); if (view === 'table') renderTable(); if (view === 'plan') renderPlan(); if (view === 'graph') renderGraph(); }
    if (!ready && !boot.classList.contains('failed') && scope) sayLoading(phase !== 'idle' && dl && !dl.dataTotal);
  });
})();
