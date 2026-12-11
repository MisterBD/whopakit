/* Whopakit service worker, kept small on purpose so that an update is never stuck.
   - pages (navigations) and /api: network first, the last good answer is the offline fallback;
   - /static files WITH a version string (?v=...): cache first, a new version string is a new file;
   - the vendored Relate engine (/static/play/vendor/relate-wasm-<version>/): cache first too, its path carries the version;
   - everything else (no version string, other sites, POST, streams): untouched, the browser's own rules.
   Scope "/" needs the response header "Service-Worker-Allowed: /" on /static/sw.js (scan.js checks it before registering).
   Bump VERSION when this file changes: the old static cache is then dropped. */
const VERSION = '2026-12-11g';
const STATIC = 'sp-static-' + VERSION;
const PAGES = 'sp-pages-v1';
const API = 'sp-api-v1';
const LIMITS = { [PAGES]: 12, [API]: 60 };

self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const keep = new Set([STATIC, PAGES, API]);
    for (const k of await caches.keys()) if (k.startsWith('sp-') && !keep.has(k)) await caches.delete(k);
    await self.clients.claim();
  })());
});

async function trim(cache, max) {
  const keys = await cache.keys();
  for (let i = 0; i < keys.length - max; i++) await cache.delete(keys[i]);
}
async function networkFirst(event, name) {
  const req = event.request;
  const cache = await caches.open(name);
  try {
    const res = await fetch(req);
    const type = res.headers.get('content-type') || '';
    if (res.ok && res.type === 'basic' && (name === PAGES ? type.includes('text/html') : type.includes('application/json'))) {
      const copy = res.clone();
      event.waitUntil(cache.put(req, copy).then(() => trim(cache, LIMITS[name])).catch(() => {}));
    }
    return res;
  } catch (err) {
    const hit = await cache.match(req);
    if (hit) return hit;
    if (req.mode === 'navigate') { const shell = await cache.match('/'); if (shell) return shell; }
    throw err;
  }
}
async function cacheFirst(event) {
  const cache = await caches.open(STATIC);
  const hit = await cache.match(event.request);
  if (hit) return hit;
  const res = await fetch(event.request);
  if (res.ok && res.type === 'basic') { const copy = res.clone(); event.waitUntil(cache.put(event.request, copy).catch(() => {})); }
  return res;
}

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (req.mode === 'navigate') { event.respondWith(networkFirst(event, PAGES)); return; }
  if (url.pathname.startsWith('/api/')) { event.respondWith(networkFirst(event, API)); return; }
  if (url.pathname.startsWith('/static/') && url.searchParams.has('v') && !req.headers.has('range')) { event.respondWith(cacheFirst(event)); }
  else if (url.pathname.startsWith('/static/play/vendor/relate-wasm-') && !req.headers.has('range')) { event.respondWith(cacheFirst(event)); }
});
