/* Whopakit playground worker: the Relate engine (@relate/relate-wasm 1.6.0, WebAssembly) runs here, off the page thread.

   The graph is kept in the browser's Origin Private File System (OPFS), the durable store relate-wasm opens with
   RelateDb.open('opfs://<name>') (sync access handles, so a dedicated worker is required):
   - first visit: download the store image, which is the engine's own OPFS files (catalog, graph.json checkpoint,
     schema, manifest, empty WAL) written offline by this same 1.6.0 engine (scripts/make_wasm_image.mjs), copy it
     into OPFS byte for byte, then open it with the engine;
   - next visits: open it from OPFS, nothing is downloaded (the page works offline).
   Without OPFS (old browser, some private windows) or when another tab holds the store, the quick graph is built in
   memory from JSON with UNWIND statements instead, as the first version of this page did.

   Messages in:  {type:'status'} {type:'boot', ...} {type:'retarget', store, version, imageBase} {type:'run', id, cypher, write}
                 {type:'forget', store} {type:'txn', id, steps:[{cypher, write, profile}], params, probe} (always rolled back)
   Messages out: hello, status, progress, step, phase, build, ready, fail, result, dead, forgot, retargeted, retarget-late */
import init, { RelateDb } from './vendor/relate-wasm-1.6.0/relate.js';

const ENGINE = '@relate/relate-wasm 1.6.0';
const CHUNK = 2500;          // rows per UNWIND statement for the in-memory fallback
const TIMEOUT_MS = 30000;    // a runaway query ends with a TimedOut envelope, the store stays usable
const MARKS = 'whopakit';    // our own OPFS folder: one small JSON per stored graph, written once the engine opened it
let db = null, W = null, where = null;
let target = null, phase = 'idle';   // what to load (a 'retarget' message may change it while the engine downloads)

const post = (type, data) => self.postMessage(Object.assign({ type }, data || {}));
const now = () => performance.now();
const mem = () => (W && W.memory ? W.memory.buffer.byteLength : 0);
const isTrap = (err) => err instanceof WebAssembly.RuntimeError
  || /unreachable|memory access out of bounds|call stack exhausted|Maximum call stack|too much recursion|recursive use of an object/i.test(String(err && err.message || err));
const ident = (s) => { if (!/^[A-Za-z_][A-Za-z0-9_-]*$/.test(s)) throw new Error('bad identifier ' + s); return s; };
const errName = (err) => (err && err.name) || '';
const errText = (err) => String(err && err.message || err);

/* ---------------------------------------------------------------- OPFS helpers */
async function opfsRoot() {
  if (typeof navigator === 'undefined' || !navigator.storage || !navigator.storage.getDirectory) return null;
  if (typeof FileSystemFileHandle === 'undefined' || !('createSyncAccessHandle' in FileSystemFileHandle.prototype)) return null;
  try { return await navigator.storage.getDirectory(); } catch (e) { return null; }
}
async function readMark(root, store) {
  try {
    const dir = await root.getDirectoryHandle(MARKS);
    const file = await (await dir.getFileHandle(store + '.json')).getFile();
    return JSON.parse(await file.text());
  } catch (e) { return null; }
}
async function writeFile(dir, name, bytes) {
  const h = await (await dir.getFileHandle(name, { create: true })).createSyncAccessHandle();
  try { h.truncate(0); let at = 0; while (at < bytes.length) at += h.write(bytes.subarray(at), { at }); h.flush(); }
  finally { h.close(); }
}
async function writeMark(root, store, mark) {
  const dir = await root.getDirectoryHandle(MARKS, { create: true });
  await writeFile(dir, store + '.json', new TextEncoder().encode(JSON.stringify(mark)));
}
async function dropStore(root, store) {
  try { await (await root.getDirectoryHandle(MARKS)).removeEntry(store + '.json'); } catch (e) { /* none */ }
  try { await (await root.getDirectoryHandle('relate')).removeEntry(store, { recursive: true }); }
  catch (e) { if (errName(e) !== 'NotFoundError') throw e; }
}
async function status() {
  const root = await opfsRoot();
  const out = { opfs: !!root, stores: {} };
  if (root) {
    try {
      const dir = await root.getDirectoryHandle(MARKS);
      for await (const [name] of dir.entries()) {
        if (!name.endsWith('.json')) continue;
        const m = await readMark(root, name.slice(0, -5));
        if (m && m.store) out.stores[m.store] = m;
      }
    } catch (e) { /* nothing stored yet */ }
  }
  try { if (navigator.storage && navigator.storage.estimate) { const e = await navigator.storage.estimate(); out.usage = e.usage; out.quota = e.quota; } } catch (e) { /* not exposed */ }
  return out;
}

/* ---------------------------------------------------------------- network with byte progress */
async function fetchBytes(url, step) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${res.status} ${url}`);
  const total = Number(res.headers.get('content-length')) || 0;
  if (!res.body || !res.body.getReader) return new Uint8Array(await res.arrayBuffer());
  const reader = res.body.getReader();
  const parts = [];
  let got = 0, last = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    parts.push(value); got += value.length;
    const t = now();
    if (t - last > 120) { last = t; post('progress', { step, got, total }); }
  }
  const out = new Uint8Array(got);
  let o = 0;
  for (const p of parts) { out.set(p, o); o += p.length; }
  post('progress', { step, got, total: total || got });
  return out;
}
/* the body as a stream of plain bytes: gunzip it here unless the server already decoded it (Content-Encoding) */
async function plainStream(res, onBytes) {
  const reader = res.body.getReader();
  const head = await reader.read();
  const first = head.done ? new Uint8Array(0) : head.value;
  onBytes(first.length);
  const gz = first.length >= 2 && first[0] === 0x1f && first[1] === 0x8b;
  let sent = false;
  const raw = new ReadableStream({
    async pull(ctl) {
      if (!sent) { sent = true; if (first.length) { ctl.enqueue(first); return; } }
      if (head.done) { ctl.close(); return; }
      const { done, value } = await reader.read();
      if (done) { ctl.close(); return; }
      onBytes(value.length);
      ctl.enqueue(value);
    },
    cancel(reason) { return reader.cancel(reason); },
  });
  return gz ? raw.pipeThrough(new DecompressionStream('gzip')) : raw;
}

/* ---------------------------------------------------------------- engine */
async function engine(m) {
  if (W) return 0;
  const t = now();
  // the gzipped engine first (3.4 MB instead of 9.5 MB), gunzipped here; the plain .wasm if that fails
  let wasm = null, got = 0;
  if (m.wasmGzUrl) {
    try {
      const gz = await fetchBytes(m.wasmGzUrl, 'engine');
      got = gz.length;
      wasm = (gz[0] === 0x1f && gz[1] === 0x8b)
        ? new Uint8Array(await new Response(new Blob([gz]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer())
        : gz;
    } catch (e) { wasm = null; }
  }
  if (!wasm) { wasm = await fetchBytes(m.wasmUrl, 'engine'); got = wasm.length; }
  W = await init({ module_or_path: wasm });
  const ms = now() - t;
  post('step', { step: 'engine', ms, bytes: got, wasmBytes: wasm.length, engine: ENGINE });
  return ms;
}
function exec(cypher, params) {
  const env = JSON.parse(db.execute(cypher, params ? JSON.stringify(params) : null));
  if (env.error) throw new Error(env.error + '\n' + cypher.slice(0, 160));
  return env;
}

/* ---------------------------------------------------------------- the OPFS path */
async function bootOpfs(m0, root) {
  const T0 = now();
  const engineMs = await engine(m0);
  phase = 'data';
  const m = target;   // the page may have switched to another graph while the engine was downloading
  const store = ident(m.store);
  let mark = m.force ? null : await readMark(root, store);
  if (mark && mark.version !== m.version) mark = null;        // a newer image is published: fetch it
  let dataMs = 0, dataBytes = 0, fromOpfs = !!mark, image = null;
  if (!mark) {
    // 1. the manifest, then every file of the image straight into relate/<store>/ (streamed, gunzipped on the fly)
    const t = now();
    image = await (await fetch(m.imageBase + 'image.json?d=' + encodeURIComponent(m.version), { cache: 'no-cache' })).json();
    if (image.store !== store) throw new Error(`image ${image.store} is not ${store}`);
    if (db) { try { db.free(); } catch (e) { /* closed */ } db = null; }
    await dropStore(root, store);
    const dir = await (await root.getDirectoryHandle('relate', { create: true })).getDirectoryHandle(store, { create: true });
    let got = 0, wrote = 0, last = 0;
    const tick = (force) => { const x = now(); if (force || x - last > 120) { last = x; post('progress', { step: 'data', got, total: image.gz, wrote, wtotal: image.bytes }); } };
    for (const f of image.files) {
      const res = await fetch(m.imageBase + f.file + '.gz?d=' + encodeURIComponent(m.version));
      if (!res.ok) throw new Error(`${res.status} ${f.file}`);
      const stream = await plainStream(res, (n) => { got += n; tick(); });
      const h = await (await dir.getFileHandle(f.file, { create: true })).createSyncAccessHandle();
      let at = 0;
      try {
        h.truncate(0);
        const r = stream.getReader();
        for (;;) {
          const { done, value } = await r.read();
          if (done) break;
          let off = 0;
          while (off < value.length) off += h.write(value.subarray(off), { at: at + off });
          at += value.length; wrote += value.length; tick();
        }
        h.flush();
      } finally { h.close(); }
      if (at !== f.bytes) throw new Error(`${f.file}: ${at} bytes written, ${f.bytes} expected`);
    }
    tick(true);
    dataMs = now() - t; dataBytes = got;
    post('step', { step: 'data', ms: dataMs, bytes: got, written: wrote, from: 'network' });
  } else {
    post('step', { step: 'data', ms: 0, bytes: 0, written: mark.bytes, from: 'opfs', mark });
  }
  // 2. the engine opens its store from OPFS (it reads the checkpoint into memory: the long part)
  const bytes = image ? image.bytes : mark.bytes;
  post('phase', { phase: 'open', bytes, from: fromOpfs ? 'opfs' : 'network' });
  let t = now();
  db = await RelateDb.open('opfs://' + store);
  const openMs = now() - t;
  // a cheap check that the engine sees the whole store (the per-label counts come from the image manifest)
  t = now();
  const nodes = exec('MATCH (n) RETURN count(n) AS n').rows[0].n;
  const rels = exec('MATCH ()-[r]->() RETURN count(r) AS n').rows[0].n;
  const checkMs = now() - t;
  const want = image ? image : mark;
  const c = want.counts;
  const modified = nodes !== want.nodes || rels !== want.rels;
  if (!fromOpfs) {
    if (modified) throw new Error(`the stored copy holds ${nodes} nodes and ${rels} relationships, the image ${want.nodes} and ${want.rels}`);
    mark = { store, version: m.version, scope: image.scope, engine: image.engine, image_built: image.image_built,
      data_built: image.data_built, nodes: image.nodes, rels: image.rels, bytes: image.bytes, gz: image.gz,
      counts: image.counts, full_store_nodes: image.full_store_nodes, full_store_rels: image.full_store_rels,
      full_store_mb: image.full_store_mb, selection: image.selection, credits: image.credits, left_out: image.left_out,
      open_ms: Math.round(openMs), saved: new Date().toISOString() };
    await writeMark(root, store, mark);
  }
  else {
    // keep the last opening time: the size picker shows it ("opens in about N s")
    try { mark = Object.assign({}, mark, { open_ms: Math.round(openMs) }); await writeMark(root, store, mark); } catch (e) { /* not essential */ }
  }
  db.setStatementTimeout(TIMEOUT_MS);
  where = { kind: 'opfs', store };
  post('ready', {
    engine: ENGINE, where: 'opfs', from: fromOpfs ? 'opfs' : 'network', store, engineMs, dataMs, openMs, checkMs,
    totalMs: now() - T0, nodes, rels, counts: c, modified, dataBytes, storeBytes: bytes, memory: mem(), mark,
  });
}

/* ---------------------------------------------------------------- the in-memory path (no OPFS): build from JSON */
async function gunzipIfNeeded(bytes) {
  if (bytes[0] === 0x1f && bytes[1] === 0x8b) {
    const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'));
    return await new Response(stream).text();
  }
  return new TextDecoder().decode(bytes);
}
async function bootMemory(m, reason) {
  const T0 = now();
  const engineMs = await engine(m);
  phase = 'data';
  let t = now();
  const raw = await fetchBytes(m.jsonUrl, 'data');
  const doc = JSON.parse(await gunzipIfNeeded(raw));
  const dataMs = now() - t;
  post('step', { step: 'data', ms: dataMs, bytes: raw.length, from: 'network' });
  post('phase', { phase: 'build' });
  t = now();
  db = new RelateDb();
  const nodes = doc.nodes.reduce((s, g) => s + g.rows.length, 0);
  const rels = doc.rels.reduce((s, g) => s + g.b.length, 0);
  const total = nodes + rels;
  let done = 0;
  for (const g of doc.nodes) exec(`CREATE INDEX ${ident(g.label).toLowerCase()}_${ident(g.key)} IF NOT EXISTS FOR (n:${ident(g.label)}) ON (n.${ident(g.key)})`);
  const keyOf = {};
  db.begin();
  try {
    for (const g of doc.nodes) {
      keyOf[g.label] = g.rows.map((r) => r[0]);
      // CREATE with an inline map is about 3x faster than SET n = map on this engine; a null value sets nothing
      const q = `UNWIND $rows AS r CREATE (n:${ident(g.label)} {` + g.props.map((k, i) => `${ident(k)}: r[${i}]`).join(', ') + '})';
      for (let i = 0; i < g.rows.length; i += CHUNK) {
        exec(q, { rows: g.rows.slice(i, i + CHUNK) });
        done += Math.min(CHUNK, g.rows.length - i);
        post('build', { done, total, what: g.label });
      }
    }
    for (const g of doc.rels) {
      const [fl, fk] = g.from, [tl, tk] = g.to;
      const A = keyOf[fl], B = keyOf[tl];
      const set = g.props ? ' {' + g.props.map((k, i) => `${ident(k)}: r[2][${i}]`).join(', ') + '}' : '';
      const q = `UNWIND $rows AS r MATCH (a:${ident(fl)} {${ident(fk)}: r[0]}) MATCH (b:${ident(tl)} {${ident(tk)}: r[1]}) CREATE (a)-[:${ident(g.type)}${set}]->(b)`;
      let ai = 0;
      const rows = g.b.map((bj, k) => { ai += g.a[k]; return g.props ? [A[ai], B[bj], g.p[k]] : [A[ai], B[bj]]; });
      for (let i = 0; i < rows.length; i += CHUNK) {
        exec(q, { rows: rows.slice(i, i + CHUNK) });
        done += Math.min(CHUNK, rows.length - i);
        post('build', { done, total, what: g.type });
      }
    }
    post('build', { done: total, total, what: 'commit' });
    db.commit();
  } catch (err) {
    try { db.rollback(); } catch (e) { /* already closed */ }
    throw err;
  }
  const openMs = now() - t;
  db.setStatementTimeout(TIMEOUT_MS);
  where = { kind: 'memory' };
  post('ready', {
    engine: ENGINE, where: 'memory', reason, from: 'network', store: 'memory', engineMs, dataMs, openMs, totalMs: now() - T0,
    nodes, rels, counts: doc.counts, dataBytes: raw.length, memory: mem(),
    mark: { scope: doc.scope, full_store_nodes: doc.full_store_nodes, full_store_rels: doc.full_store_rels,
      full_store_mb: doc.full_store_mb, selection: doc.selection, credits: doc.credits, left_out: doc.left_out, data_built: doc.built },
  });
}

const isLocked = (err) => errName(err) === 'RelateLocked' || errName(err) === 'NoModificationAllowedError' || /storage locked/i.test(errText(err));
const sleep = (ms) => new Promise((ok) => setTimeout(ok, ms));
async function boot(m) {
  target = m; phase = 'engine';
  const root = m.memory ? null : await opfsRoot();
  if (!root) return bootMemory(m, m.memory ? 'asked' : 'no-opfs');
  // a worker this page just ended may still hold the OPFS handles for a moment: retry before giving up
  for (let attempt = 0; ; attempt++) {
    try {
      await bootOpfs(target, root);
      return;
    } catch (err) {
      if (db) { try { db.free(); } catch (e) { /* closed */ } db = null; }
      if (isLocked(err) && attempt < 4) { await sleep(400); continue; }
      if (isLocked(err)) { post('notice', { code: 'locked' }); return bootMemory(m, 'locked'); }
      if (errName(err) === 'QuotaExceededError') { try { await dropStore(root, m.store); } catch (e) { /* */ } post('notice', { code: 'quota' }); return bootMemory(m, 'quota'); }
      throw err;
    }
  }
}

self.onmessage = async (e) => {
  const m = e.data || {};
  if (m.type === 'status') { post('status', await status()); return; }
  if (m.type === 'boot') {
    try { await boot(m); }
    catch (err) { post('fail', { message: errText(err), trap: isTrap(err), memory: mem() }); }
    return;
  }
  if (m.type === 'retarget') {
    if (phase === 'engine' && target) {
      target = Object.assign({}, target, { store: m.store, version: m.version, imageBase: m.imageBase, force: !!m.force });
      post('retargeted', { store: target.store });
    } else post('retarget-late', { store: m.store });
    return;
  }
  if (m.type === 'forget') {
    try {
      if (db && where && where.kind === 'opfs' && where.store === m.store) { db.free(); db = null; }
      const root = await opfsRoot();
      if (root) await dropStore(root, ident(m.store));
      post('forgot', { store: m.store });
    } catch (err) { post('fail', { message: errText(err) }); }
    return;
  }
  if (m.type === 'txn') {
    // The "Relate features" cards that write: ONE explicit transaction (RelateDb.begin), ALWAYS ended with
    // RelateDb.rollback(), never committed, so the store in OPFS is left exactly as it was (nothing is appended
    // to its WAL). Whole-store counts are read before and after; m.probe (a cheap, label-scoped count) is read
    // before, inside and after: inside a transaction that wrote, count() scans the store instead of its counters.
    if (!db) { post('result', { id: m.id, error: 'engine not ready' }); return; }
    const T = now();
    const one = (cypher, params, write) => {
      const t = now();
      const envelope = db.execute(cypher, params ? JSON.stringify(params) : null, write ? null : { readOnly: true });
      return { envelope, ms: now() - t };
    };
    const totals = () => {
      const a = JSON.parse(one('MATCH (n) RETURN count(n) AS n').envelope), b = JSON.parse(one('MATCH ()-[r]->() RETURN count(r) AS n').envelope);
      return { nodes: a.rows ? a.rows[0].n : null, rels: b.rows ? b.rows[0].n : null, ms: (a.elapsed_ms || 0) + (b.elapsed_ms || 0) };
    };
    const probe = () => { if (!m.probe) return null; const r = one(m.probe); const e = JSON.parse(r.envelope); return e.rows ? Object.assign({ ms: r.ms }, e.rows[0]) : { error: e.error }; };
    const out = { before: null, after: null, probe: {}, steps: [], rolledBack: false };
    let began = false, error = null;
    try {
      out.before = totals(); out.probe.before = probe();
      db.begin(); began = true;
      for (const s of m.steps) {
        const r = one(s.cypher, m.params, s.write);
        out.steps.push(r);
        if (JSON.parse(r.envelope).error) break;
        if (s.profile) out.steps.push(Object.assign(one('PROFILE ' + s.cypher, m.params, false), { profileOf: out.steps.length - 1 }));
      }
      out.probe.inside = probe();
    } catch (err) {
      if (isTrap(err)) { db = null; post('dead', { id: m.id, message: errText(err) }); return; }
      error = errText(err);
    } finally {
      if (began && db) { try { db.rollback(); out.rolledBack = true; } catch (e) { error = error || errText(e); } }
    }
    try { out.after = totals(); out.probe.after = probe(); } catch (e) { error = error || errText(e); }
    post('result', { id: m.id, txn: out, error, ms: now() - T, memory: mem() });
    return;
  }
  if (m.type === 'run') {
    if (!db) { post('result', { id: m.id, error: 'engine not ready' }); return; }
    const cypher = String(m.cypher || '').trim().replace(/;+\s*$/, '');
    const t = now();
    try {
      const envelope = db.execute(cypher, m.params ? JSON.stringify(m.params) : null, m.write ? null : { readOnly: true });
      post('result', { id: m.id, envelope, ms: now() - t, memory: mem() });
    } catch (err) {
      if (isTrap(err)) { db = null; post('dead', { id: m.id, message: errText(err) }); }
      else post('result', { id: m.id, error: errText(err), ms: now() - t });
    }
  }
};
post('hello', { engine: ENGINE });
