// Build the Whopakit store image for the in-browser playground (static/play/), with the released engine itself.
//
// Usage: node scripts/make_wasm_image.mjs <export.json.gz> <out-dir> [--pkg <relate-wasm package dir>] [--batch 5000] [--work <tmp dir>]
//   <export.json.gz>  a file written by scripts/make_wasm_graph.py (format whopakit-wasm/2)
//   <out-dir>         receives image.json (the manifest the page reads) and the gzipped store files,
//                     and its parent folder gets images.json (the index of the images, one per scope)
// Example: node scripts/make_wasm_image.mjs static/play/data/whopakit-full.json.gz static/play/data/full
//
// How: @relate/relate-wasm 1.6.0 keeps a durable store in the browser's Origin Private File System (OPFS) as one
// catalog file plus 64 slot files (relate/<name>/catalog, slot-00 .. slot-63), written through the package's
// opfs.js snippet. This script runs the same wasm in Node with a stand-in for that snippet backed by real files,
// builds the graph with Cypher (indexes, then UNWIND ... CREATE batches), closes the store so the engine writes its
// checkpoint (graph.json snapshot, schema, manifest, an empty WAL), and keeps the files the catalog points at.
// The page copies these files into OPFS byte for byte and opens them with RelateDb.open('opfs://<name>'):
// the engine reads its own store, nothing is converted in the browser.
//
// Why not build in the tab: building the full graph with Cypher takes about 2 minutes in memory on our VPS, and
// much longer into OPFS (every commit grows the WAL and the engine re-checkpoints), while opening the finished
// store takes about 25 s. Nothing here needs a newer engine than the vendored 1.6.0.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import zlib from 'node:zlib';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const args = process.argv.slice(2);
const opt = (k, d) => { const i = args.indexOf(k); return i >= 0 ? args.splice(i, 2)[1] : d; };
const PKG = path.resolve(opt('--pkg', path.join(HERE, '..', 'static', 'play', 'vendor', 'relate-wasm-1.6.0')));
const BATCH = Number(opt('--batch', 5000));
const WORK = path.resolve(opt('--work', os.tmpdir()));
const [input, outDir] = args;
if (!input || !outDir) { console.error('usage: node make_wasm_image.mjs <export.json.gz> <out-dir> [--pkg dir] [--batch n] [--work dir]'); process.exit(2); }

// ---------------------------------------------------------------- the engine, with a file-backed OPFS snippet
// A private copy of the package: relate.js imports ./snippets/<hash>/js/opfs.js, which we replace by the Node version.
const work = fs.mkdtempSync(path.join(WORK, 'relate-image-'));
const pkgCopy = path.join(work, 'pkg');
fs.cpSync(PKG, pkgCopy, { recursive: true });
const snippetDirs = fs.readdirSync(path.join(pkgCopy, 'snippets'));
if (snippetDirs.length !== 1) throw new Error('expected one snippet folder in ' + PKG);
const OPFS_ROOT = path.join(work, 'opfs');
fs.writeFileSync(path.join(pkgCopy, 'snippets', snippetDirs[0], 'js', 'opfs.js'), `
import fs from 'node:fs';
import path from 'node:path';
export const OPFS_SLOT_COUNT = 64;
const fds = [];
export async function prepareOpfs(name) {
  const dir = path.join(${JSON.stringify(OPFS_ROOT)}, 'relate', name);
  fs.mkdirSync(dir, { recursive: true });
  const open = (f) => { const p = path.join(dir, f); fds.push(fs.openSync(p, fs.existsSync(p) ? 'r+' : 'w+')); return fds.length - 1; };
  const catalog = open('catalog');
  const slots = [];
  for (let i = 0; i < OPFS_SLOT_COUNT; i++) slots.push(open('slot-' + String(i).padStart(2, '0')));
  return { catalog, slots };
}
const fd = (id) => { const f = fds[id]; if (f === undefined) throw new Error('OPFS handle ' + id + ' is closed'); return f; };
export function slotSize(id) { return fs.fstatSync(fd(id)).size; }
export function slotTruncate(id, len) { fs.ftruncateSync(fd(id), len); }
export function slotFlush(id) { fs.fsyncSync(fd(id)); }
export function slotClose(id) { const f = fds[id]; fds[id] = undefined; if (f !== undefined) fs.closeSync(f); }
export function slotRead(id, memory, ptr, len, at) { return fs.readSync(fd(id), new Uint8Array(memory.buffer, ptr, len), 0, len, at); }
export function slotWrite(id, memory, ptr, len, at) { return fs.writeSync(fd(id), new Uint8Array(memory.buffer, ptr, len), 0, len, at); }
`);
const mod = await import(pathToFileURL(path.join(pkgCopy, 'relate.js')).href);
const W = await mod.default({ module_or_path: fs.readFileSync(path.join(pkgCopy, 'relate_bg.wasm')) });
const ENGINE = JSON.parse(fs.readFileSync(path.join(PKG, 'package.json'), 'utf8'));
const mb = (n) => (n / 1e6).toFixed(1) + ' MB';
const memo = () => `wasm memory ${mb(W.memory.buffer.byteLength)}`;
const t0 = performance.now();
const secs = () => ((performance.now() - t0) / 1000).toFixed(1) + ' s';

// ---------------------------------------------------------------- data
const doc = JSON.parse(zlib.gunzipSync(fs.readFileSync(input)).toString('utf8'));
if (doc.format !== 'whopakit-wasm/2') throw new Error('not a whopakit-wasm/2 export: ' + doc.format);
const ident = (s) => { if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(s)) throw new Error('bad identifier ' + s); return s; };
const NAME = 'whopakit-' + ident(doc.scope);

// ---------------------------------------------------------------- build (one transaction: the engine checkpoints once)
let db = await mod.RelateDb.open('opfs://' + NAME);
const ex = (q, p) => { const r = JSON.parse(db.execute(q, p ? JSON.stringify(p) : null)); if (r.error) throw new Error(r.error + ' in ' + q.slice(0, 120)); return r; };
if (ex('MATCH (n) RETURN count(n) AS n').rows[0].n !== 0) throw new Error('the scratch store is not empty');
for (const g of doc.nodes) ex(`CREATE INDEX ${ident(g.label).toLowerCase()}_${ident(g.key)} IF NOT EXISTS FOR (n:${ident(g.label)}) ON (n.${ident(g.key)})`);
const keyOf = {};
db.begin();
for (const g of doc.nodes) {
  keyOf[g.label] = g.rows.map((r) => r[0]);
  const q = `UNWIND $rows AS r CREATE (n:${ident(g.label)} {` + g.props.map((k, i) => `${ident(k)}: r[${i}]`).join(', ') + '})';
  for (let i = 0; i < g.rows.length; i += BATCH) ex(q, { rows: g.rows.slice(i, i + BATCH) });
  console.error(`  ${g.label}: ${g.rows.length} nodes, ${secs()}, ${memo()}`);
}
for (const g of doc.rels) {
  const [fl, fk] = g.from, [tl, tk] = g.to;
  const A = keyOf[fl], B = keyOf[tl];
  const set = g.props ? ' {' + g.props.map((k, i) => `${ident(k)}: r[2][${i}]`).join(', ') + '}' : '';
  const q = `UNWIND $rows AS r MATCH (a:${ident(fl)} {${ident(fk)}: r[0]}) MATCH (b:${ident(tl)} {${ident(tk)}: r[1]}) CREATE (a)-[:${ident(g.type)}${set}]->(b)`;
  let ai = 0;
  const rows = g.b.map((bj, k) => { ai += g.a[k]; return g.props ? [A[ai], B[bj], g.p[k]] : [A[ai], B[bj]]; });
  for (let i = 0; i < rows.length; i += BATCH) {
    const n = ex(q, { rows: rows.slice(i, i + BATCH) }).stats.relationships_created;
    if (n !== Math.min(BATCH, rows.length - i)) throw new Error(`${g.type}: ${n} relationships created for a batch of ${Math.min(BATCH, rows.length - i)}`);
  }
  console.error(`  ${g.type}: ${rows.length} relationships, ${secs()}, ${memo()}`);
}
const bookmark = db.commit();
console.error(`  commit ${bookmark}, ${secs()}`);
// counts, checked against the export
const counts = { nodes: {}, rels: {} };
for (const r of ex('MATCH (n) RETURN labels(n)[0] AS l, count(*) AS n').rows) counts.nodes[r.l] = r.n;
for (const r of ex('MATCH ()-[x]->() RETURN type(x) AS t, count(*) AS n').rows) counts.rels[r.t] = r.n;
for (const [k, v] of Object.entries(doc.counts.nodes)) if (counts.nodes[k] !== v) throw new Error(`${k}: ${counts.nodes[k]} in the store, ${v} in the export`);
for (const [k, v] of Object.entries(doc.counts.rels)) if (counts.rels[k] !== v) throw new Error(`${k}: ${counts.rels[k]} in the store, ${v} in the export`);
db.free();   // closes the store: the engine checkpoints and the WAL ends empty
console.error(`  closed, ${secs()}`);

// ---------------------------------------------------------------- read the catalog, keep the files it points at
// catalog = "MDBOPF01", u32 version, u32 entries, then per entry u32 slot, u32 name length, name; u32 checksum
const dir = path.join(OPFS_ROOT, 'relate', NAME);
const cat = fs.readFileSync(path.join(dir, 'catalog'));
if (cat.subarray(0, 8).toString('latin1') !== 'MDBOPF01') throw new Error('unknown OPFS catalog magic');
const version = cat.readUInt32LE(8), entries = cat.readUInt32LE(12);
if (version !== 1) throw new Error('unknown OPFS catalog version ' + version);
const files = [];
let at = 16;
for (let i = 0; i < entries; i++) {
  const slot = cat.readUInt32LE(at), len = cat.readUInt32LE(at + 4);
  files.push({ slot: 'slot-' + String(slot).padStart(2, '0'), name: cat.subarray(at + 8, at + 8 + len).toString('utf8') });
  at += 8 + len;
}
fs.mkdirSync(outDir, { recursive: true });
const out = [];
const put = (file, label) => {
  const raw = fs.readFileSync(path.join(dir, file));
  const gz = zlib.gzipSync(raw, { level: 9 });
  fs.writeFileSync(path.join(outDir, file + '.gz'), gz);
  out.push({ file, holds: label, bytes: raw.length, gz: gz.length });
};
put('catalog', 'catalog');
for (const f of files) put(f.slot, f.name);
const wal = out.find((f) => f.holds.startsWith('wal/'));
if (!wal || wal.bytes > 64) console.error('  warning: the WAL is not empty after the checkpoint (' + (wal ? wal.bytes : '?') + ' bytes)');
const image = {
  format: 'whopakit-opfs-image/1',
  engine: `${ENGINE.name} ${ENGINE.version}`,
  store: NAME,
  scope: doc.scope,
  data_built: doc.built,
  image_built: new Date().toISOString().replace(/\.\d+Z$/, 'Z'),
  source: doc.source,
  full_store_nodes: doc.full_store_nodes, full_store_rels: doc.full_store_rels, full_store_mb: doc.full_store_mb,
  left_out: doc.left_out, credits: doc.credits, selection: doc.selection,
  counts,
  nodes: Object.values(counts.nodes).reduce((s, n) => s + n, 0),
  rels: Object.values(counts.rels).reduce((s, n) => s + n, 0),
  bytes: out.reduce((s, f) => s + f.bytes, 0),
  gz: out.reduce((s, f) => s + f.gz, 0),
  files: out,
};
fs.writeFileSync(path.join(outDir, 'image.json'), JSON.stringify(image, null, 1) + '\n');
// the index the page reads first (data/images.json): one entry per scope; est_first_s and est_open_s are measured
// timings shown in the size picker, kept from the previous index (update them by hand after a browser test)
const indexPath = path.join(path.dirname(path.resolve(outDir)), 'images.json');
let index = { format: 'whopakit-images/1', images: {} };
try { index = JSON.parse(fs.readFileSync(indexPath, 'utf8')); } catch (e) { /* first image */ }
const prev = index.images[doc.scope] || {};
index.images[doc.scope] = {
  store: NAME, version: image.image_built, dir: path.basename(path.resolve(outDir)) + '/', engine: image.engine,
  nodes: image.nodes, rels: image.rels, bytes: image.bytes, gz: image.gz, counts: counts,
  full_store_nodes: image.full_store_nodes, full_store_rels: image.full_store_rels,
  est_first_s: prev.est_first_s || null, est_open_s: prev.est_open_s || null,
};
fs.writeFileSync(indexPath, JSON.stringify(index, null, 1) + '\n');
fs.rmSync(work, { recursive: true, force: true });
console.log(`${outDir}: ${image.nodes} nodes, ${image.rels} relationships, store ${mb(image.bytes)}, gzip ${mb(image.gz)}, ${secs()}`);
