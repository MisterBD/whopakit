/* Whopakit playground worker: the Relate engine (@relate/relate-wasm 1.6.0, WebAssembly) runs here, off the page thread.
   Boot: download the engine, download the subset (columnar JSON, gzip), build an in-memory store with UNWIND statements
   inside one transaction, then answer {type:'run'} messages with the engine's wire envelope.
   relate-wasm cannot open the bytes of a .rl file, so the store is rebuilt at every page load (a few seconds). */
import init, { RelateDb } from './vendor/relate-wasm-1.6.0/relate.js';

const ENGINE = '@relate/relate-wasm 1.6.0';
const CHUNK = 2500;          // rows per UNWIND statement (progress between statements)
const TIMEOUT_MS = 20000;    // a runaway query ends with a TimedOut envelope, the store stays usable
let db = null;

const post = (type, data) => self.postMessage(Object.assign({ type }, data || {}));
const now = () => performance.now();
const isTrap = (err) => err instanceof WebAssembly.RuntimeError
  || /unreachable|Maximum call stack|too much recursion|recursive use of an object/i.test(String(err && err.message || err));

/* fetch with byte progress (the engine is about 9.5 MB before compression) */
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

async function gunzipIfNeeded(bytes) {
  if (bytes[0] === 0x1f && bytes[1] === 0x8b) {   // gzip magic: the server sent the file as is
    const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'));
    return await new Response(stream).text();
  }
  return new TextDecoder().decode(bytes);         // already decoded by the server (Content-Encoding)
}

function exec(cypher, params) {
  const env = JSON.parse(db.execute(cypher, params ? JSON.stringify(params) : null));
  if (env.error) throw new Error(env.error + '\n' + cypher.slice(0, 160));
  return env;
}

const ident = (s) => { if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(s)) throw new Error('bad identifier ' + s); return s; };

async function boot(msg) {
  const T0 = now();
  // 1. engine
  let t = now();
  const wasm = await fetchBytes(msg.wasmUrl, 'engine');
  await init({ module_or_path: wasm });
  const engineMs = now() - t;
  post('step', { step: 'engine', ms: engineMs, bytes: wasm.length, engine: ENGINE });

  // 2. data
  t = now();
  const raw = await fetchBytes(msg.dataUrl, 'data');
  const text = await gunzipIfNeeded(raw);
  const doc = JSON.parse(text);
  const dataMs = now() - t;
  post('step', { step: 'data', ms: dataMs, bytes: raw.length, jsonBytes: text.length });

  // 3. build: one index per key, then every node and relationship group, in one transaction
  t = now();
  db = new RelateDb();
  const nodes = doc.nodes.reduce((s, g) => s + g.rows.length, 0);
  const rels = doc.rels.reduce((s, g) => s + g.rows.length, 0);
  const total = nodes + rels;
  let done = 0, statements = 0;
  for (const g of doc.nodes) {
    exec(`CREATE INDEX ${ident(g.label).toLowerCase()}_${ident(g.key)} IF NOT EXISTS FOR (n:${g.label}) ON (n.${g.key})`);
    statements++;
  }
  db.begin();
  try {
    for (const g of doc.nodes) {
      // CREATE with an inline map is about 3x faster than SET n = map on this engine; a null value sets nothing
      const q = `UNWIND $rows AS r CREATE (n:${ident(g.label)} {` + g.props.map((k, i) => `${ident(k)}: r[${i}]`).join(', ') + '})';
      for (let i = 0; i < g.rows.length; i += CHUNK) {
        exec(q, { rows: g.rows.slice(i, i + CHUNK) });
        statements++;
        done += Math.min(CHUNK, g.rows.length - i);
        post('build', { done, total, what: g.label });
      }
    }
    for (const g of doc.rels) {
      const [fl, fk] = g.from, [tl, tk] = g.to;
      let set = '';
      if (g.props) {
        const keys = [...new Set(g.rows.flatMap((r) => Object.keys(r[2] || {})))];
        set = ' {' + keys.map((k) => `${ident(k)}: r[2].${k}`).join(', ') + '}';
      }
      const q = `UNWIND $rows AS r MATCH (a:${ident(fl)} {${ident(fk)}: r[0]}) MATCH (b:${ident(tl)} {${ident(tk)}: r[1]}) CREATE (a)-[:${ident(g.type)}${set}]->(b)`;
      for (let i = 0; i < g.rows.length; i += CHUNK) {
        exec(q, { rows: g.rows.slice(i, i + CHUNK) });
        statements++;
        done += Math.min(CHUNK, g.rows.length - i);
        post('build', { done, total, what: g.type });
      }
    }
    post('build', { done: total, total, what: 'commit' });
    db.commit();
  } catch (err) {
    try { db.rollback(); } catch (e) { /* already closed */ }
    throw err;
  }
  const buildMs = now() - t;
  db.setStatementTimeout(TIMEOUT_MS);
  post('ready', {
    engine: ENGINE, engineMs, dataMs, buildMs, totalMs: now() - T0, nodes, rels, statements,
    counts: doc.counts, meta: { built: doc.built, full_store_nodes: doc.full_store_nodes, full_store_mb: doc.full_store_mb, selection: doc.selection, credits: doc.credits },
    dataBytes: raw.length, jsonBytes: text.length, wasmBytes: wasm.length,
  });
}

self.onmessage = async (e) => {
  const m = e.data || {};
  if (m.type === 'boot') {
    try { await boot(m); } catch (err) { post('fail', { message: String(err && err.message || err) }); }
    return;
  }
  if (m.type === 'run') {
    if (!db) { post('result', { id: m.id, error: 'engine not ready' }); return; }
    const cypher = String(m.cypher || '').trim().replace(/;+\s*$/, '');
    const t = now();
    try {
      const envelope = db.execute(cypher, m.params ? JSON.stringify(m.params) : null, m.write ? null : { readOnly: true });
      post('result', { id: m.id, envelope, ms: now() - t });
    } catch (err) {
      if (isTrap(err)) { db = null; post('dead', { id: m.id, message: String(err && err.message || err) }); }
      else post('result', { id: m.id, error: String(err && err.message || err), ms: now() - t });
    }
  }
};
post('hello', { engine: ENGINE });
