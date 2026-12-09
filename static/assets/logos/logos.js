/* Same Plant brand logos.
   Two kinds of entries in logos.json:
   - Wikidata P154 ("logo image") or Wikimedia Commons files, displayed live from Commons (source "wikidata" or "commons",
     and the original entries without a source field): logos.json only stores the Commons file name and its URLs.
   - Logos copied from the brands' official websites (source "site" or "kaito"), stored in files/ next to logos.json:
     "url" and "src" are relative paths ("files/<slug>.svg"), resolved here against logos.json, so they are served from
     the same origin (/static/assets/logos/files/...) and stay CORS-clean for canvas and WebGL.

   window.SPLogos = {
     ready: Promise (resolves to SPLogos once logos.json is loaded; never rejects),
     loaded: boolean,
     get(name)    -> display URL (Commons Special:FilePath at width 128, or the local file) or null
     src(name)    -> direct image URL usable in canvas or WebGL (Commons thumbnail with CORS, or the local file) or null
     entry(name)  -> { name, file, url, src, page, license, source?, qid?, origin?, role? } or null
     html(name, cls) -> '<img class="sp-logo ...">' string, or "" when there is no logo
     credit: "Logos: Wikimedia Commons via Wikidata, and brand websites. Trademarks belong to their owners."
   }
   Names are normalized (lower case, no accents, no punctuation, "f:" and "b:" prefixes dropped), so
   "E.Leclerc", "e-leclerc", "leclerc", "f:leclerc" all resolve to the same entry. */
(function () {
  "use strict";
  const CREDIT = "Logos: Wikimedia Commons via Wikidata, and brand websites. Trademarks belong to their owners.";
  const here = (document.currentScript && document.currentScript.src) || location.href;
  const JSON_URL = new URL("logos.json", here.indexOf("/assets/logos/") >= 0 ? here : new URL("/static/assets/logos/", location.href)).href;

  const norm = (s) => String(s == null ? "" : s).normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase()
    .replace(/^f:/, "").replace(/^b:/, "").replace(/&/g, "").replace(/[^a-z0-9]/g, "");
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  // local files are stored as paths relative to logos.json; Commons URLs are absolute and kept as they are
  const abs = (u) => { if (!u || /^(https?:|data:)/i.test(u)) return u; try { return new URL(u, JSON_URL).href; } catch (e) { return u; } };

  const index = new Map();
  const api = {
    loaded: false,
    credit: CREDIT,
    entry(name) { return index.get(norm(name)) || null; },
    get(name) { const e = api.entry(name); return e ? e.url : null; },
    src(name) { const e = api.entry(name); return e ? (e.src || e.url) : null; },
    html(name, cls) {
      const e = api.entry(name);
      if (!e) return "";
      return `<img class="sp-logo ${esc(cls || "")}" src="${esc(e.url)}" alt="${esc(e.name)} logo" loading="lazy" decoding="async" referrerpolicy="no-referrer" onerror="this.remove()">`;
    },
    ready: null,
  };

  api.ready = fetch(JSON_URL).then((r) => (r.ok ? r.json() : Promise.reject(new Error("HTTP " + r.status)))).then((d) => {
    const logos = d.logos || {};
    Object.keys(logos).forEach((k) => {
      const e = logos[k];
      e.url = abs(e.url);
      if (e.src) e.src = abs(e.src);
      [k, e.name].forEach((n) => { const nk = norm(n); if (nk && !index.has(nk)) index.set(nk, e); });
    });
    Object.entries(d.aliases || {}).forEach(([alias, k]) => { const e = logos[k]; const nk = norm(alias); if (e && nk && !index.has(nk)) index.set(nk, e); });
    if (d.credit) api.credit = d.credit;
    api.loaded = true;
    return api;
  }).catch((err) => { console.warn("SPLogos: logos.json not loaded, logos disabled.", err); return api; });

  window.SPLogos = api;
})();
