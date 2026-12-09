/* Whopakit playground: Relate (WebAssembly) in a Web Worker, Cypher editor, six example questions, table/graph/envelope.
   Nothing here calls a server: the page loads static files (engine, subset), then every query runs in worker.js. */
(function () {
  'use strict';
  const $ = (s) => document.querySelector(s);
  const I = window.SPI18n;
  const t = (k, v) => I.t(k, v);
  const T = (k, v) => I.h(k, v);
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const num = (n, o) => I.num(n, o);
  const ms = (x) => num(x, { maximumFractionDigits: x < 10 ? 1 : 0 });
  const mb = (bytes) => t('play.mb', { n: num(bytes / 1e6, { maximumFractionDigits: bytes < 1e6 ? 2 : 1 }) });
  const HERE = new URL('.', document.currentScript.src);
  const DATA_URL = new URL('data/whopakit-subset.json.gz?v=1', HERE).href;
  const WASM_URL = new URL('vendor/relate-wasm-1.6.0/relate_bg.wasm?v=1.6.0', HERE).href;
  const WORKER_URL = new URL('worker.js?v=2', HERE).href;
  const CYTO = 'https://cdnjs.cloudflare.com/ajax/libs/cytoscape/3.30.2/cytoscape.min.js';
  const MAX_ROWS = 500, MAX_GRAPH = 250;

  /* ---------------------------------------------------------------- the six questions (Cypher stays in English) */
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
ORDER BY date DESC` },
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
  ta.addEventListener('input', () => { syncEditor(); markExample(null); });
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
      <span class="ex-b"><span class="ex-t">${T('play.ex_' + x.id + '_t')}</span><span class="ex-n">${T('play.ex_' + x.id + '_n')}</span></span></button></li>`).join('');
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

  /* ---------------------------------------------------------------- worker */
  let worker = null, ready = false, seq = 0;
  const pending = new Map();
  const boot = $('#boot');
  const step = (id, cls, val) => { const li = $('#st-' + id); li.className = cls; if (val != null) $('#v-' + id).textContent = val; };
  const setBar = (p) => { $('#pbar').style.width = Math.max(0, Math.min(100, p)) + '%'; };

  function start() {
    ready = false;
    runBtn.disabled = true;
    boot.classList.remove('ready', 'failed');
    $('#restart').hidden = true;
    step('engine', 'run', ''); step('data', '', ''); step('build', '', '');
    setBar(2);
    $('#bsum').textContent = t('play.loading');
    try {
      worker = new Worker(WORKER_URL, { type: 'module' });
    } catch (err) { fail(String(err && err.message || err)); return; }
    worker.onmessage = (e) => onWorker(e.data || {});
    worker.onerror = (e) => { e.preventDefault(); fail(e.message || 'worker error'); };
    worker.postMessage({ type: 'boot', wasmUrl: WASM_URL, dataUrl: DATA_URL });
  }
  function fail(message) {
    boot.classList.add('failed');
    ['engine', 'data', 'build'].forEach((s) => { const li = $('#st-' + s); if (li.className === 'run') li.className = 'err'; });
    $('#bsum').textContent = t('play.failed', { msg: message });
    $('#restart').hidden = false;
    runBtn.disabled = true;
  }
  $('#restart').addEventListener('click', () => { if (worker) worker.terminate(); start(); });

  let info = null;
  function onWorker(m) {
    if (m.type === 'progress') {
      const frac = m.total ? Math.min(1, m.got / m.total) : 0;
      if (m.step === 'engine') { setBar(2 + 38 * frac); $('#v-engine').textContent = (m.total && m.got <= m.total) ? `${num(m.got / 1e6, { maximumFractionDigits: 1 })} / ${mb(m.total)}` : mb(m.got); }
      else { setBar(40 + 8 * frac); $('#v-data').textContent = mb(m.got); }
    } else if (m.type === 'step') {
      if (m.step === 'engine') { step('engine', 'ok', `${mb(m.bytes)} · ${ms(m.engineMs || m.ms)} ms`); step('data', 'run', ''); setBar(40); }
      if (m.step === 'data') { step('data', 'ok', `${mb(m.bytes)} · ${ms(m.ms)} ms`); step('build', 'run', ''); setBar(48); }
    } else if (m.type === 'build') {
      setBar(48 + 52 * (m.total ? m.done / m.total : 0));
      $('#v-build').textContent = m.what === 'commit' ? t('play.commit') : `${num(m.done)} / ${num(m.total)}`;
    } else if (m.type === 'ready') {
      info = m; ready = true;
      step('build', 'ok', `${ms(m.buildMs)} ms`);
      setBar(100);
      boot.classList.add('ready');
      renderReady();
      runBtn.disabled = false;
      const h = /ex=([a-z_]+)/.exec(location.hash || '');
      loadExample(h ? h[1] : EXAMPLES[0].id, false);
      run().then(loadSchema);
    } else if (m.type === 'fail') {
      fail(m.message);
    } else if (m.type === 'result' || m.type === 'dead') {
      const p = pending.get(m.id);
      if (p) { pending.delete(m.id); p(m); }
      if (m.type === 'dead') {
        ready = false; runBtn.disabled = true;
        boot.classList.remove('ready'); boot.classList.add('failed');
        $('#bsum').textContent = t('play.crashed');
        $('#restart').hidden = false;
      }
    }
  }
  function renderReady() {
    if (!info) return;
    $('#bsum').innerHTML = T('play.ready_html', { s: num(info.totalMs / 1000, { maximumFractionDigits: 1 }), nodes: num(info.nodes), rels: num(info.rels) })
      + `<span class="sub">${esc(info.engine)} · Web Worker</span>`;
    const c = info.counts && info.counts.nodes || {};
    const full = info.meta && info.meta.full_store_nodes;
    $('#about-sel').innerHTML = T('play.about_sel_html', {
      full: num(full || 0), mb: num(info.meta && info.meta.full_store_mb || 0),
      plants: num(c.Plant || 0), products: num(c.Product || 0), recalls: num(c.Recall || 0) });
  }
  function exec(cypher, write) {
    return new Promise((resolve) => {
      const id = ++seq;
      const t0 = performance.now();
      pending.set(id, (m) => { m.roundTrip = performance.now() - t0; resolve(m); });
      worker.postMessage({ type: 'run', id, cypher, write: !!write });
    });
  }

  /* ---------------------------------------------------------------- run and render */
  let last = null, view = 'table';
  async function run() {
    if (!ready) return;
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
    last = { env, raw: m.envelope || '', ms: m.ms, roundTrip: m.roundTrip, write };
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
    $('#timing').innerHTML = bits.join('');
  }

  document.querySelector('.rtabs').addEventListener('click', (e) => {
    const b = e.target.closest('button[data-view]');
    if (!b) return;
    view = b.dataset.view;
    document.querySelectorAll('.rtabs button').forEach((x) => x.setAttribute('aria-selected', String(x === b)));
    renderView();
  });
  function renderView() {
    ['table', 'graph', 'json'].forEach((v) => { $('#v-' + v).hidden = v !== view; });
    if (!last) return;
    if (view === 'table') renderTable();
    else if (view === 'graph') renderGraph();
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

  /* graph view: cytoscape (the app's own copy on cdnjs), loaded the first time the tab opens */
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
  async function renderGraph() {
    const e = last.env, box = $('#gbox'), note = $('#gnote'), props = $('#gprops');
    props.hidden = true;
    if (cy) { cy.destroy(); cy = null; }
    if (e.error) { box.innerHTML = `<div class="gempty">${esc(e.error)}</div>`; note.textContent = ''; return; }
    const g = collectGraph(e);
    if (!g.nodes.length) { box.innerHTML = `<div class="gempty">${esc(t('play.no_graph'))}</div>`; note.textContent = ''; return; }
    box.innerHTML = '';
    note.textContent = t('play.graph_note', { nodes: num(g.nodes.length), rels: num(g.rels.length) }) + (g.capped ? ' ' + t('play.graph_cap', { n: num(MAX_GRAPH) }) : '');
    try { await loadCyto(); } catch (err) { box.innerHTML = `<div class="gempty">${esc(t('play.graph_offline'))}</div>`; return; }
    if (view !== 'graph' || last.env !== e) return;
    const crowded = g.nodes.length > 14;
    const els = g.nodes.map((n) => { const l = (n.labels || [])[0] || ''; const name = String(nodeName(n)); const big = (l === 'Plant' || l === 'Recall') ? 1 : 0;
      return { data: { id: 'n' + n.id, label: name.length > 28 ? name.slice(0, 27) + '…' : name, fill: FILL[l] || '#EEF2EA', ink: INK[l] || '#2F3A2F', big, quiet: crowded && !big ? 1 : 0, raw: n } }; })
      .concat(g.rels.map((r) => ({ data: { id: 'r' + r.id, source: 'n' + r.start_node, target: 'n' + r.end_node, label: r.type, quiet: g.rels.length > 10 ? 1 : 0, raw: r } })));
    cy = window.cytoscape({
      container: box, elements: els, minZoom: 0.2, maxZoom: 1.6,
      style: [
        { selector: 'node', style: { 'background-color': 'data(fill)', 'border-color': 'data(ink)', 'border-width': 2, width: 22, height: 22,
          label: 'data(label)', color: '#2F3A2F', 'font-family': 'Nunito Sans, system-ui, sans-serif', 'font-size': 10, 'font-weight': 700,
          'text-valign': 'bottom', 'text-margin-y': 4, 'text-wrap': 'ellipsis', 'text-max-width': 130, 'text-background-color': '#F7F8F4', 'text-background-opacity': 0.85, 'text-background-padding': 2 } },
        { selector: 'node[big = 1]', style: { width: 34, height: 34, 'border-width': 3, 'font-size': 11.5, 'font-weight': 800 } },
        { selector: 'node[quiet = 1]', style: { 'text-opacity': 0, 'text-background-opacity': 0 } },
        { selector: 'node:selected', style: { 'border-width': 4, 'border-color': '#2F3A2F' } },
        { selector: 'node.hov, node:selected', style: { 'text-opacity': 1, 'text-background-opacity': 0.85, 'z-index': 9 } },
        { selector: 'edge', style: { width: 1.6, 'line-color': '#C5D0BE', 'target-arrow-color': '#C5D0BE', 'target-arrow-shape': 'triangle', 'curve-style': 'bezier', 'arrow-scale': 0.8,
          label: 'data(label)', 'font-size': 8, 'font-family': 'JetBrains Mono, monospace', color: '#5F6B5F', 'text-rotation': 'autorotate', 'text-background-color': '#F7F8F4', 'text-background-opacity': 0.9, 'text-background-padding': 1 } },
        { selector: 'edge[quiet = 1]', style: { 'text-opacity': 0, 'text-background-opacity': 0 } },
        { selector: 'edge.hov', style: { 'text-opacity': 1, 'text-background-opacity': 0.9, 'line-color': '#8FB08F', 'target-arrow-color': '#8FB08F' } },
      ],
      layout: g.nodes.length > 8
        ? { name: 'concentric', animate: false, padding: 30, minNodeSpacing: 26, concentric: (n) => n.degree(), levelWidth: () => 2 }
        : { name: 'cose', animate: false, padding: 40, nodeRepulsion: 9000, idealEdgeLength: 90 },
    });
    cy.on('mouseover', 'node, edge', (ev) => ev.target.addClass('hov'));
    cy.on('mouseout', 'node, edge', (ev) => ev.target.removeClass('hov'));
    cy.on('tap', 'node, edge', (ev) => {
      const raw = ev.target.data('raw');
      props.hidden = false;
      props.textContent = (raw.kind === 'node' ? `(:${(raw.labels || []).join(':')})` : `[:${raw.type}]`) + '\n' + JSON.stringify(raw.properties || {}, null, 2);
    });
  }

  /* ---------------------------------------------------------------- schema, read from the engine */
  const POS = { Recall: [85, 40], Plant: [300, 40], Country: [515, 40], Additive: [85, 165], Product: [300, 165], Brand: [515, 165], Source: [85, 290], BrandFamily: [515, 290] };
  async function loadSchema() {
    const t0 = performance.now();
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
    const rc = Object.fromEntries((R.rows || []).map((r) => [r.type, r.n]));
    $('#schema-lists').innerHTML = `<div><h3>${esc(t('play.labels_h'))}</h3><ul>${(L.rows || []).map((r) => `<li><span>${esc(r.label)}</span><span>${esc(num(r.n))}</span></li>`).join('')}</ul></div>`
      + `<div><h3>${esc(t('play.types_h'))}</h3><ul>${(R.rows || []).map((r) => `<li><span>${esc(r.type)}</span><span>${esc(num(r.n))}</span></li>`).join('')}</ul></div>`;
    // the diagram: nodes and relationship types exactly as db.schema.visualization() returns them
    const row = (V.rows || [])[0] || {};
    const byId = {};
    (row.nodes || []).forEach((n) => { byId[n.id] = (n.properties && n.properties.name) || (n.labels || [])[0]; });
    const edges = (row.relationships || []).map((r) => ({ a: byId[r.start_node], b: byId[r.end_node], type: r.type }));
    const W = 126, H = 54;
    // where the segment between two box centres crosses the box border (plus a gap)
    const cut = (dx, dy, gap) => Math.min((W / 2 + gap) / Math.abs(dx || 1e-9), (H / 2 + gap) / Math.abs(dy || 1e-9));
    const edgeSvg = edges.filter((x) => POS[x.a] && POS[x.b]).map((x) => {
      const [x1, y1] = POS[x.a], [x2, y2] = POS[x.b];
      const dx = x2 - x1, dy = y2 - y1;
      const f1 = cut(dx, dy, 3), f2 = cut(dx, dy, 7);
      const ax = x1 + dx * f1, ay = y1 + dy * f1, bx = x2 - dx * f2, by = y2 - dy * f2;
      const mx = (ax + bx) / 2, my = (ay + by) / 2;
      const label = x.type;
      const lw = label.length * 7.9 + 8;
      return `<line class="se" x1="${ax.toFixed(1)}" y1="${ay.toFixed(1)}" x2="${bx.toFixed(1)}" y2="${by.toFixed(1)}" marker-end="url(#arr)"/>`
        + `<rect class="stb" x="${(mx - lw / 2).toFixed(1)}" y="${(my - 9).toFixed(1)}" width="${lw.toFixed(1)}" height="18" rx="5"/><text class="st" x="${mx.toFixed(1)}" y="${(my + 4.5).toFixed(1)}" text-anchor="middle">${esc(label)}</text>`;
    }).join('');
    const nodeSvg = Object.values(byId).filter((n) => POS[n]).map((n) => {
      const [x, y] = POS[n];
      return `<g class="sn"><rect x="${x - W / 2}" y="${y - H / 2}" width="${W}" height="${H}" rx="${H / 2}" fill="${SOFT[n] || '#EEF2EA'}" stroke="${INK[n] || '#2F3A2F'}"/>`
        + `<text class="sl" x="${x}" y="${y - 1}" text-anchor="middle" fill="${INK[n] || '#2F3A2F'}">${esc(n)}</text><text class="sc" x="${x}" y="${y + 17}" text-anchor="middle">${esc(num(lc[n] || 0))}</text></g>`;
    }).join('');
    $('#schema-svg').innerHTML = `<svg viewBox="0 0 600 330" role="img"><defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="#C5D0BE"/></marker></defs>${edgeSvg}${nodeSvg}</svg>`;
  }

  /* ---------------------------------------------------------------- language */
  // narrow screens: the tab row scrolls, bring this page's tab into view
  const tabs = document.querySelector('.tabs'), onTab = tabs && tabs.querySelector('a.on');
  if (tabs && onTab && tabs.scrollWidth > tabs.clientWidth) tabs.scrollLeft = Math.max(0, onTab.offsetLeft - (tabs.clientWidth - onTab.offsetWidth) / 2);

  I.ready.then(() => {
    renderExamples();
    markExample(current);
    syncEditor();
    start();
  });
  I.on(() => {
    renderExamples();
    markExample(current);
    renderReady();
    if (ready) { $('#schema-ms').textContent = ''; loadSchema(); }
    if (last) { renderTiming(); if (view === 'table') renderTable(); }
    if (!ready && !boot.classList.contains('failed')) $('#bsum').textContent = t('play.loading');
  });
})();
