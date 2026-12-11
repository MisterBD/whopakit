/* Whopakit graph explorer, #/explore/<plant|brand|product|recall>/<id>: walk the graph without reloading the page.
   - One persistent cytoscape graph (the copy index.html already loads), a short card for the selected node on the side
     (under the graph on phones), Back / Forward / Recentre, and the path walked so far.
   - Loaded on first use by sp.js (viewExplore), which hands over its helpers (api, i18n, logos, plant names, flags, photos).
   - Data: the GET routes the full pages already use (/api/recall, /api/plant, /api/brand, /api/product). No new route.
   - History: every step is a browser history entry (history.pushState: no hashchange, no reload). Back and Forward, in the
     browser or in the toolbar, replay the walk; history.state = {spx: step, sid: walk} so an entry from another walk
     (after a reload) simply starts a new walk there. Leaving for a full page and coming back keeps the walk.
   - Size: at most PER new neighbours of each type per step ("+12 more" adds the next ones), at most MAXN nodes in all:
     beyond that the nodes farthest from the selected one go first (never the path walked, never the selected node's ring). */
(function(){
'use strict';
const SPRITE = '/static/brand/icons.svg?v=1';
const KINDS = ['plant', 'brand', 'product', 'recall'];
const ICON = {plant: 'usine', brand: 'marque', product: 'carton', recall: 'rappel'};
const ORDER = {plant: 0, brand: 1, product: 2, recall: 3};
const PAGE = {plant: 'plant', brand: 'brand', product: 'product', recall: 'recall'};
/* the site palette (static/theme.css): sage plants, terracotta recalls, linen blue brands, ochre own labels, stone grey products */
const C = {plant: '#8FB08F', plantInk: '#3F5E45', plantSoft: '#E1EBDD', recall: '#C9654C', recallInk: '#8E3B28', recallSoft: '#F4E2DC',
  big: '#8FAAC8', bigInk: '#3E5F84', bigSoft: '#E4ECF4', retail: '#E3AE62', retailInk: '#8A5A16', retailSoft: '#F7E9D2',
  other: '#B3AEA4', otherInk: '#5F5A52', otherSoft: '#ECEEEA', line: '#CBD5C4', text: '#2F3A2F'};
const MAXN = 150;
const PER = () => (innerWidth < 600 ? 6 : 8);
const DUR = 720;

let H = null, I = null;           /* helpers from sp.js, the i18n runtime */
let S = null;                     /* the mounted walk: {root, cy, sid, stack, idx, pseq} */
const REG = new Map();            /* node id -> {id, type, key, label, sub, img, logo, ft, ...} */
const LINKS = new Map();          /* node id -> Set of linked node ids (every relation seen in the data) */
const GROUPS = new Map();         /* node id -> {plant: [ids], brand: [...], product: [...], recall: [...]}: its neighbours, in order */
const DATA = new Map();           /* node id -> Promise of the API answer */
const DONE = new Map();           /* node id -> API answer, once there */
let ORD = 0;

const t = (k, v) => I.t(k, v);
const T = (k, v) => I.h(k, v);
const nid = (type, key) => type + ':' + key;
const typeOf = id => String(id).slice(0, String(id).indexOf(':'));
const keyOf = id => String(id).slice(String(id).indexOf(':') + 1);
const hashOf = id => '#/explore/' + typeOf(id) + '/' + encodeURIComponent(keyOf(id));
const icon = (n, cls) => `<svg class="b1i ${cls || ''}" aria-hidden="true" focusable="false"><use href="${SPRITE}#b1-${n}"/></svg>`;
const cur = () => S.stack[S.idx];

/* ---------- drawn icons as images for the canvas: the symbols of the sprite, one standalone SVG each ---------- */
const IMG = {};
let iconsP = null;
const iconsReady = () => iconsP || (iconsP = fetch(SPRITE).then(r => r.ok ? r.text() : '').then(s => {
  Object.values(ICON).forEach(n => {
    const m = new RegExp(`<symbol id="b1-${n}" viewBox="([^"]+)">([\\s\\S]*?)</symbol>`).exec(s);
    if(m) IMG[n] = 'data:image/svg+xml;utf8,' + encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" viewBox="${m[1]}">${m[2]}</svg>`);
  });
}).catch(() => {}));

/* ---------- photos and logos: the drawn icon stays until the image has really loaded (Open Food Facts can take seconds),
   then the image takes its place; an image that fails is never drawn (no empty white disc) ---------- */
const PROBE = new Map();          /* url -> 'wait' | 'ok' | 'ko' */
const WAIT = new Map();           /* url -> Set of node ids waiting for it */
function imgReady(url, id){
  if(!url) return false;
  const st = PROBE.get(url);
  if(st === 'ok') return true;
  if(st === 'ko') return false;
  if(!WAIT.has(url)) WAIT.set(url, new Set());
  WAIT.get(url).add(id);
  if(!st){
    PROBE.set(url, 'wait');
    const im = new Image();
    im.onload = () => { PROBE.set(url, 'ok'); const ids = WAIT.get(url); WAIT.delete(url);
      if(S && ids) ids.forEach(i => { const n = S.cy.getElementById(i), d = REG.get(i); if(n.nonempty() && d) n.data(nodeData(d)); }); };
    im.onerror = () => { PROBE.set(url, 'ko'); WAIT.delete(url); };
    im.src = url;
  }
  return false;
}

/* ---------- the node registry ---------- */
function reg(type, key, o){
  key = String(key ?? '').trim();
  if(!key) return null;
  const id = nid(type, key);
  const d = REG.get(id) || {id, type, key, ord: ++ORD};
  Object.keys(o || {}).forEach(k => { const v = o[k]; if(v != null && v !== '' && (d[k] == null || d[k] === '')) d[k] = v; });
  REG.set(id, d);
  return id;
}
function link(a, b){
  if(!a || !b || a === b) return;
  if(!LINKS.has(a)) LINKS.set(a, new Set());
  if(!LINKS.has(b)) LINKS.set(b, new Set());
  LINKS.get(a).add(b); LINKS.get(b).add(a);
}
const uniq = a => [...new Set(a.filter(Boolean))];

/* plain-text label of a notice: the English title when the interface is not in the notice's language, else the title */
function noticeTitle(r){
  const l = H.noticeLang(r), o = String(r.title || ''), en = String(r.title_en || '');
  return H.cap(en && en.toLowerCase() !== o.toLowerCase() && l && l !== I.lang() ? en : o);
}
const plantNode = (code, name, town) => { if(!code) return null; const p = H.plantOf(code, name, town);
  return reg('plant', code, {label: p.name, town: p.town, code: H.codeTxt(code), cc: String(code).split('-')[0]}); };
const brandNode = (key, name) => { if(!key || !name || !H.brandKey(name)) return null;
  return reg('brand', key, {label: String(name).trim(), ft: H.famType(name), logo: H.logoSrc(name) || ''}); };
const brandOfName = name => { const k = H.brandKey(name); return k ? brandNode(k, name) : null; };
const brandIdOfName = name => { const k = H.brandKey(name); return k ? nid('brand', k) : null; };
const productNode = p => { if(!p || !p.code) return null;
  const nm = String(p.name || '').trim();
  return reg('product', String(p.code), {label: /^\d{6,}$/.test(nm) ? '' : H.cap(nm), img: p.image || '', brands: H.algList(p.brands).slice(0, 3).join(', ')}); };
/* notice photos in the graph: only those that may be cropped (no gov.pl or lebensmittelwarnung.de photo, no hidden one) */
const recallNode = r => { if(!r || r.id == null) return null;
  const im = H.imgShown(r.image) && !H.imgNd(r.image) ? r.image : '';
  return reg('recall', String(r.id), {rt: {title: r.title || '', title_en: r.title_en || '', lang: r.lang || '', country: r.country || ''}, img: im, date: r.date || '', cc: r.country || 'FR'}); };
function labelOf(d){
  if(!d) return '';
  if(d.type === 'recall') return d.rt ? noticeTitle(d.rt) || t('plant.recall_fallback') : t('ex.type.recall');
  if(d.type === 'plant') return d.label || d.code || d.key;
  if(d.type === 'product') return d.label || t('product.unnamed');
  return d.label || d.key;
}

/* ---------- neighbours of a node, from the answer of its own route ---------- */
const byDate = (a, b) => String(b.date || '').localeCompare(String(a.date || ''));
const photoFirst = list => list.filter(p => p && p.image).concat(list.filter(p => p && !p.image));
function neighbours(id, d){
  const type = typeOf(id), g = {plant: [], brand: [], product: [], recall: []};
  const add = (k, nb) => { if(!nb) return; link(id, nb); g[k].push(nb); };
  const prodLinks = p => { const pid = nid('product', String(p.code)); H.algList(p.brands).forEach(b => link(pid, brandIdOfName(b))); if(p.plant) link(pid, nid('plant', p.plant)); };
  if(type === 'recall'){
    const r = d.recall || {};
    recallNode(r);
    H.algList(d.plants).forEach(p => add('plant', plantNode(p.code, p.name, p.town)));
    H.algList(d.recalled).forEach(p => { add('product', productNode(p)); prodLinks(p); });
    H.algList(d.names_brands).filter(b => b.key).forEach(b => add('brand', brandNode(b.key, b.name)));
  }else if(type === 'plant'){
    const p = d.plant || {};
    plantNode(p.code, p.name, p.town);
    H.algList(d.families).filter(f => f.key).forEach(f => add('brand', brandNode(f.key, f.name)));
    photoFirst(H.algList(d.products)).forEach(pr => { add('product', productNode(pr)); prodLinks(pr); });
    H.algList(d.recalls).slice().sort(byDate).forEach(r => add('recall', recallNode(r)));
  }else if(type === 'brand'){
    const f = d.family || {};
    brandNode(keyOf(id), f.name);
    H.algList(d.plants).forEach(p => add('plant', plantNode(p.code, p.name, p.town)));
    photoFirst(H.algList(d.products)).forEach(pr => { add('product', productNode(pr)); prodLinks(pr); });
    H.algList(d.recalls).slice().sort(byDate).forEach(r => { const rid = recallNode(r); add('recall', rid); H.algList(r.plants).forEach(c => link(rid, nid('plant', c))); });
  }else if(type === 'product'){
    const p = d.product;
    if(p) productNode(p);
    else { const o = H.algList(d.own_recalls)[0]; if(o) reg('product', keyOf(id), {label: H.cap(o.title || '')}); }
    H.algList(d.plants).forEach(pl => add('plant', plantNode(pl.code, pl.name, pl.town)));
    H.algList(p && p.brands).forEach(b => add('brand', brandOfName(b)));
    H.algList(d.own_recalls).slice().sort(byDate).forEach(r => add('recall', recallNode(r)));
  }
  KINDS.forEach(k => { g[k] = uniq(g[k]).filter(x => x !== id); });
  return g;
}

/* ---------- data: the same GET routes (and caches) as the full pages ---------- */
function load(id){
  if(DATA.has(id)) return DATA.get(id);
  const type = typeOf(id), key = keyOf(id), L = encodeURIComponent(I.lang());
  let p;
  if(type === 'recall') p = H.recallBase(key);
  else if(type === 'product'){ const c = key.replace(/[\s.-]/g, ''); p = /^\d{6,14}$/.test(c) && !/^0+$/.test(c) ? H.api('/api/product/' + c + '?lang=' + L) : Promise.reject(new Error('barcode')); }
  else p = H.api('/api/' + type + '/' + encodeURIComponent(key) + '?lang=' + L);
  p = p.then(j => {
    if(!j || !j.data || typeof j.data !== 'object') throw new Error('empty');
    if(type === 'product' && !j.data.product && !H.algList(j.data.own_recalls).length) throw new Error('unknown');
    if(type === 'brand' && !j.data.family) throw new Error('unknown');
    DONE.set(id, j);
    const d = REG.get(id); if(d) delete d.missing;
    GROUPS.set(id, neighbours(id, j.data));
    return j;
  });
  p.catch(() => { DATA.delete(id); const d = REG.get(id); if(d) d.missing = true; });
  DATA.set(id, p);
  return p;
}

/* ---------- a step of the walk: which nodes are on the graph ---------- */
const clone = e => ({focus: e.focus, nodes: new Set(e.nodes), expanded: new Set(e.expanded), anchor: new Map(e.anchor)});
/* add the next n neighbours of each type (or of one type) that are not on the graph yet */
function grow(e, pid, only, n){
  const g = GROUPS.get(pid);
  if(!g) return 0;
  let added = 0;
  (only ? [only] : KINDS).forEach(k => {
    const list = g[k] || [], have = list.filter(x => e.nodes.has(x)).length;
    const want = only ? n : Math.max(0, n - have);
    list.filter(x => !e.nodes.has(x)).slice(0, want).forEach(x => { e.nodes.add(x); if(!e.anchor.has(x)) e.anchor.set(x, pid); added++; });
  });
  e.expanded.add(pid);
  return added;
}
/* breadth-first depths from the selected node, over the links between nodes on the graph */
function depths(e){
  const dep = new Map([[e.focus, 0]]), q = [e.focus];
  while(q.length){ const a = q.shift(); (LINKS.get(a) || []).forEach(b => { if(e.nodes.has(b) && !dep.has(b)){ dep.set(b, dep.get(a) + 1); q.push(b); } }); }
  return dep;
}
function trailIds(upto){ return S.stack.slice(0, (upto == null ? S.idx : upto) + 1).map(x => x.focus); }
function prune(e){
  if(e.nodes.size <= MAXN) return;
  const keep = new Set(trailIds().filter(x => e.nodes.has(x)).concat([e.focus]));
  (LINKS.get(e.focus) || []).forEach(b => { if(e.nodes.has(b)) keep.add(b); });
  const dep = depths(e);
  const out = [...e.nodes].filter(x => !keep.has(x))
    .sort((a, b) => (dep.has(b) ? dep.get(b) : 99) - (dep.has(a) ? dep.get(a) : 99) || (REG.get(a) || {}).ord - (REG.get(b) || {}).ord);
  for(const x of out){ if(e.nodes.size <= MAXN) break; e.nodes.delete(x); e.expanded.delete(x); e.anchor.delete(x); }
}
/* the selected node's neighbours: fetched once, then the first ones of each type join the graph */
function expand(e, id){
  return load(id).then(() => {
    if(!S) return;
    grow(e, id, null, PER());
    prune(e);
    if(S.stack[S.idx] === e) render({});
  }, () => { if(S && S.stack[S.idx] === e){ render({}); if(e.focus === id) panel(e, true); } });
}
function more(pid, kind){
  const e = cur();
  if(!grow(e, pid, kind, PER())) return;
  prune(e);
  render({});
}
function step(id){
  if(!S || id === cur().focus) return;
  const e = clone(cur());
  e.focus = id;
  S.stack.length = S.idx + 1;
  S.stack.push(e); S.idx++;
  try{ history.pushState({spx: S.idx, sid: S.sid}, '', location.pathname + location.search + hashOf(id)); }catch(err){ /* history full or blocked: the walk still works */ }
  hideHint();
  render({panel: true});
  expand(e, id);
}
function goTo(i, o){
  S.idx = i;
  render(Object.assign({panel: true}, o || {}));
  const e = cur();
  if(!e.expanded.has(e.focus)) expand(e, e.focus);
}

/* ---------- graph style ---------- */
function style(){
  const ic = n => IMG[n] ? {'background-image': IMG[n], 'background-fit': 'contain', 'background-width': '62%', 'background-height': '62%', 'background-image-crossorigin': 'null'} : {};
  const M = innerWidth < 600;   /* phones: the graph is drawn smaller, the words a little bigger */
  const lbl = {'label': 'data(label)', 'font-family': 'Nunito Sans, system-ui, sans-serif', 'font-size': M ? 15 : 12, 'font-weight': 700, 'color': C.text,
    'text-valign': 'bottom', 'text-halign': 'center', 'text-margin-y': 6, 'text-wrap': 'ellipsis', 'text-max-width': 118,
    'text-outline-color': '#FFFFFF', 'text-outline-width': 3, 'text-outline-opacity': .95, 'min-zoomed-font-size': 7};
  return [
    {selector: 'node', style: Object.assign({}, lbl, {'width': 46, 'height': 46, 'border-width': 3, 'background-color': '#FFFFFF'})},
    {selector: 'node[type="plant"]', style: Object.assign({'width': 58, 'height': 58, 'background-color': C.plantSoft, 'border-color': C.plant, 'color': C.plantInk, 'font-weight': 800}, ic('usine'))},
    {selector: 'node[type="brand"]', style: Object.assign({'background-color': C.otherSoft, 'border-color': C.other}, ic('marque'))},
    {selector: 'node[type="brand"][ft="big"]', style: {'background-color': C.bigSoft, 'border-color': C.big}},
    {selector: 'node[type="brand"][ft="retail"]', style: {'background-color': C.retailSoft, 'border-color': C.retail}},
    {selector: 'node[type="brand"][logo]', style: {'background-image': 'data(logo)', 'background-color': '#FFFFFF', 'background-fit': 'contain', 'background-width': '100%', 'background-height': '100%', 'padding': 8, 'background-width-relative-to': 'inner', 'background-height-relative-to': 'inner', 'background-clip': 'node', 'background-image-crossorigin': 'null'}},
    {selector: 'node[type="product"]', style: Object.assign({'width': 44, 'height': 44, 'background-color': C.otherSoft, 'border-color': C.other}, ic('carton'))},
    {selector: 'node[type="product"][img]', style: {'background-image': 'data(img)', 'background-fit': 'cover', 'background-width': '100%', 'background-height': '100%', 'background-color': '#FFFFFF', 'background-image-crossorigin': 'null'}},
    {selector: 'node[type="recall"]', style: Object.assign({'shape': 'round-rectangle', 'width': 46, 'height': 46, 'background-color': C.recallSoft, 'border-color': C.recall, 'color': C.recallInk, 'font-weight': 800}, ic('rappel'))},
    {selector: 'node[type="recall"][img]', style: {'background-image': 'data(img)', 'background-fit': 'cover', 'background-width': '100%', 'background-height': '100%', 'background-color': '#FFFFFF', 'border-width': 3.5, 'background-image-crossorigin': 'null'}},
    {selector: 'node[type="more"]', style: {'shape': 'round-rectangle', 'width': 'data(w)', 'height': 24, 'padding': 6, 'label': 'data(label)', 'text-valign': 'center', 'text-margin-y': 0, 'font-size': M ? 14 : 11.5, 'font-weight': 800, 'text-outline-width': 0, 'background-color': '#FFFFFF', 'border-width': 1.5, 'border-style': 'dashed', 'border-color': C.other, 'color': C.otherInk, 'text-max-width': 140}},
    {selector: 'node[type="more"][mk="plant"]', style: {'border-color': C.plant, 'color': C.plantInk}},
    {selector: 'node[type="more"][mk="recall"]', style: {'border-color': C.recall, 'color': C.recallInk}},
    {selector: 'node[type="more"][mk="brand"]', style: {'border-color': C.big, 'color': C.bigInk}},
    {selector: 'node.missing', style: {'border-style': 'dashed', 'background-color': '#FFFFFF', 'opacity': .7}},
    /* the walk */
    {selector: 'node.trail', style: {'border-width': 4, 'underlay-color': C.plant, 'underlay-padding': 5, 'underlay-opacity': .22, 'underlay-shape': 'ellipse'}},
    {selector: 'node.trail[type="recall"]', style: {'underlay-color': C.recall, 'underlay-shape': 'round-rectangle'}},
    {selector: 'node.focus', style: {'width': 72, 'height': 72, 'border-width': 5, 'font-size': M ? 17 : 14.5, 'font-weight': 800, 'text-wrap': 'wrap', 'text-max-width': 190, 'text-margin-y': 9, 'z-index': 40,
      'underlay-color': C.plant, 'underlay-padding': 12, 'underlay-opacity': .3, 'underlay-shape': 'ellipse'}},
    {selector: 'node.focus[type="plant"]', style: {'width': 84, 'height': 84}},
    {selector: 'node.focus[type="recall"]', style: {'underlay-color': C.recall, 'underlay-shape': 'round-rectangle'}},
    {selector: 'node.focus[type="brand"][ft="big"]', style: {'underlay-color': C.big}},
    {selector: 'node.focus[type="brand"][ft="retail"]', style: {'underlay-color': C.retail}},
    {selector: 'node.focus[type="product"]', style: {'underlay-color': C.other}},
    {selector: 'node.dense', style: {'font-size': M ? 12 : 10, 'text-max-width': 86, 'width': 38, 'height': 38}},
    {selector: 'node.far', style: {'opacity': .5, 'text-opacity': 0}},
    {selector: 'node.far.trail', style: {'opacity': .85, 'text-opacity': 1, 'font-size': 11}},
    {selector: 'node.hover', style: {'opacity': 1, 'text-opacity': 1, 'z-index': 50}},
    {selector: 'edge', style: {'width': 1.3, 'line-color': C.line, 'curve-style': 'haystack', 'haystack-radius': 0, 'opacity': .8}},
    {selector: 'edge.far', style: {'opacity': .22}},
    {selector: 'edge.hot', style: {'width': 2.2, 'line-color': C.plant, 'opacity': .9}},
    {selector: 'edge.hot.rec', style: {'line-color': C.recall, 'opacity': .75}},
    {selector: 'edge.trail', style: {'width': 3.6, 'line-color': C.plantInk, 'opacity': .75, 'z-index': 5}},
    {selector: 'edge.hl', style: {'width': 2.6, 'line-color': C.plantInk, 'opacity': 1, 'z-index': 6}},
    {selector: 'edge[more]', style: {'curve-style': 'straight', 'line-style': 'dashed', 'line-dash-pattern': [4, 4], 'width': 1.2, 'line-color': C.other, 'opacity': .7}}
  ];
}

/* ---------- radial layout around the selected node: rings by distance, a wedge per branch, sized so nothing overlaps;
   then the drawing is turned (or mirrored) to stay as close as possible to the previous one, around the selected node ---------- */
function layoutPositions(e, fresh){
  const cy = S.cy, focus = e.center && e.nodes.has(e.center) && cy.getElementById(e.center).nonempty() ? e.center : e.focus;
  const live = cy.nodes().filter(n => !n.hasClass('leaving'));
  const ids = live.map(n => n.id()), set = new Set(ids);
  const adj = new Map(ids.map(i => [i, []]));
  cy.edges().forEach(ed => { const a = ed.source().id(), b = ed.target().id(); if(set.has(a) && set.has(b)){ adj.get(a).push(b); adj.get(b).push(a); } });
  const rank = (p, x) => { const d = REG.get(x), g = GROUPS.get(p), ty = d ? d.type : 'more';
    if(!d){ const md = cy.getElementById(x).data(); return (ORDER[md.mk] || 0) * 1e6 + 5e5; }
    const i = g && g[ty] ? g[ty].indexOf(x) : -1;
    return (ORDER[ty] || 0) * 1e6 + (i >= 0 ? i : 1e5 + d.ord); };
  const dep = new Map([[focus, 0]]), kids = new Map(ids.map(i => [i, []])), q = [focus];
  while(q.length){
    const a = q.shift();
    adj.get(a).filter(b => !dep.has(b)).sort((x, y) => rank(a, x) - rank(a, y)).forEach(b => { dep.set(b, dep.get(a) + 1); kids.get(a).push(b); q.push(b); });
  }
  ids.forEach(i => { if(!dep.has(i)){ dep.set(i, 1); kids.get(focus).push(i); } });   /* not linked (yet): first ring */
  const c1 = kids.get(focus).length, L = c1 > 28 ? Math.min(4, Math.ceil(c1 / 28)) : 1;   /* lanes of a crowded first ring */
  const sp = i => { const n = cy.getElementById(i), d = dep.get(i); return (n.data('type') === 'more' ? 86 : d >= 2 ? 52 : 80) / (d === 1 ? L : 1); };
  const need = new Map();
  [...dep.keys()].sort((a, b) => dep.get(b) - dep.get(a)).forEach(i => {
    if(i === focus) return;
    const ch = kids.get(i).reduce((s, k) => s + need.get(k), 0);
    need.set(i, Math.max(sp(i) / dep.get(i), ch));
  });
  const tot = kids.get(focus).reduce((s, k) => s + need.get(k), 0);
  const U = Math.max(innerWidth < 600 ? 130 : 160, tot / (2 * Math.PI));
  const ang = new Map([[focus, 0]]);
  const place = (i, a0, a1, root) => {
    const ks = kids.get(i); if(!ks.length) return;
    const c = ks.reduce((s, k) => s + need.get(k), 0) / U, span = a1 - a0;
    const f = root ? span / c : Math.min(span / c, 1.5), w = c * f;
    let a = a0 + (span - w) / 2;
    ks.forEach(k => { const da = need.get(k) / U * f; ang.set(k, a + da / 2); place(k, a, a + da, false); a += da; });
  };
  const first = kids.get(focus)[0], a0 = -Math.PI / 2 - (first ? need.get(first) / U * (2 * Math.PI) / Math.max(1e-9, tot / U) / 2 : 0);
  place(focus, a0, a0 + 2 * Math.PI, true);
  const rel = {}, lane = new Map(kids.get(focus).map((k, j) => [k, j % L]));
  ids.forEach(i => { const r = dep.get(i) * U * (1 + .27 * (lane.get(i) || 0)), a = ang.get(i) || 0; rel[i] = i === focus ? {x: 0, y: 0} : {x: r * Math.cos(a), y: r * Math.sin(a)}; });
  /* turn (and mirror if it fits better) to match the previous drawing, the selected node staying where it is */
  const o = cy.getElementById(focus).position(), O = {x: o.x, y: o.y};
  const pairs = ids.filter(i => i !== focus && !fresh.has(i)).map(i => { const p = cy.getElementById(i).position(); return [rel[i], {x: p.x - O.x, y: p.y - O.y}]; });
  let best = {m: 1, c: 1, s: 0};
  if(pairs.length){
    let bestErr = Infinity;
    [1, -1].forEach(m => {
      let a = 0, b = 0;
      pairs.forEach(([p, q2]) => { const x = p.x, y = m * p.y; a += x * q2.x + y * q2.y; b += x * q2.y - y * q2.x; });
      const th = Math.atan2(b, a), c = Math.cos(th), s = Math.sin(th);
      let err = 0; pairs.forEach(([p, q2]) => { const x = p.x, y = m * p.y; err += (c * x - s * y - q2.x) ** 2 + (s * x + c * y - q2.y) ** 2; });
      if(err < bestErr - 1e-6){ bestErr = err; best = {m, c, s}; }
    });
  }
  const pos = {};
  ids.forEach(i => { const x = rel[i].x, y = best.m * rel[i].y; pos[i] = {x: O.x + best.c * x - best.s * y, y: O.y + best.s * x + best.c * y}; });
  return {pos, dep, dense: L > 1};
}

/* ---------- sync the graph with the current step ---------- */
function render(o){
  if(!S) return;
  const e = cur(), cy = S.cy, R = H.REDUCED || o.instant;
  const want = new Map();
  e.nodes.forEach(id => { const d = REG.get(id); if(d) want.set(id, d); });
  const wantM = new Map();
  e.expanded.forEach(pid => {
    if(!e.nodes.has(pid)) return;
    const g = GROUPS.get(pid); if(!g) return;
    KINDS.forEach(k => { const miss = (g[k] || []).filter(x => !e.nodes.has(x)).length;
      if(miss) wantM.set('more:' + k + ':' + pid, {id: 'more:' + k + ':' + pid, type: 'more', mk: k, pid, n: miss, label: t('ex.more', {n: H.fmt(miss)})}); });
  });
  const wantE = new Map();
  e.nodes.forEach(a => (LINKS.get(a) || []).forEach(b => { if(e.nodes.has(b) && a < b && want.has(a) && want.has(b)) wantE.set('e:' + a + '|' + b, {id: 'e:' + a + '|' + b, source: a, target: b}); }));
  wantM.forEach((m, id) => wantE.set('e:' + id, {id: 'e:' + id, source: m.pid, target: id, more: 1}));
  const fresh = new Set();
  const anchorPos = id => { const a = e.anchor.get(id) || e.focus, n = cy.getElementById(a); return n.nonempty() ? Object.assign({}, n.position()) : {x: 0, y: 0}; };
  cy.batch(() => {
    cy.edges().forEach(ed => { if(!wantE.has(ed.id())) ed.remove(); });
    cy.nodes().forEach(n => { const id = n.id();
      if(want.has(id) || wantM.has(id)) return;
      if(n.hasClass('leaving')) return;
      n.addClass('leaving'); n.unselectify(); n.ungrabify();
      if(R) n.remove();
      else n.stop(true).animate({style: {opacity: 0}}, {duration: 260, complete: () => { if(n.hasClass('leaving') && !n.removed()) n.remove(); }});
    });
    const put = (id, data) => {
      const n = cy.getElementById(id);
      if(n.nonempty()){
        if(n.hasClass('leaving')){ n.stop(true); n.removeClass('leaving'); n.selectify(); n.grabify(); fresh.add(id); }
        n.data(nodeData(data));
        return;
      }
      const p = data.type === 'more' ? (() => { const a = cy.getElementById(data.pid); return a.nonempty() ? Object.assign({}, a.position()) : {x: 0, y: 0}; })() : anchorPos(id);
      cy.add({group: 'nodes', data: nodeData(data), position: p});
      if(!R) cy.getElementById(id).style('opacity', 0);
      fresh.add(id);
    };
    want.forEach((d, id) => put(id, d));
    wantM.forEach((d, id) => put(id, d));
    wantE.forEach((d, id) => { if(cy.getElementById(id).empty()) cy.add({group: 'edges', data: d}); });
  });
  /* classes: selected, walked path, far nodes, edges of the selected node */
  const {pos, dep, dense} = layoutPositions(e, fresh);
  const trail = trailIds(), tset = new Set(trail);
  const tpairs = new Set(); for(let i = 1; i < trail.length; i++){ const a = trail[i - 1], b = trail[i]; tpairs.add(a < b ? a + '|' + b : b + '|' + a); }
  const nf = e.center ? (LINKS.get(e.focus) || new Set()) : null;   /* drawn around another node: the selected one's own links stay plain */
  cy.batch(() => {
    cy.nodes().forEach(n => { const id = n.id(), d = dep.get(id);
      n.toggleClass('focus', id === e.focus);
      n.toggleClass('trail', tset.has(id) && id !== e.focus);
      n.toggleClass('far', d != null && d >= 2 && !(nf && nf.has(id)));
      n.toggleClass('dense', dense && d === 1);
      n.toggleClass('missing', !!(REG.get(id) || {}).missing);
    });
    cy.edges().forEach(ed => { const a = ed.source().id(), b = ed.target().id(), k = a < b ? a + '|' + b : b + '|' + a;
      const hot = a === e.focus || b === e.focus;
      ed.toggleClass('hot', hot && !ed.data('more'));
      ed.toggleClass('rec', typeOf(a) === 'recall' || typeOf(b) === 'recall');
      ed.toggleClass('trail', tpairs.has(k));
      ed.toggleClass('far', !hot && ((dep.get(a) || 0) >= 2 || (dep.get(b) || 0) >= 2));
    });
  });
  /* move: every node to its place, the new ones grow out of the node they came from */
  cy.nodes().forEach(n => {
    if(n.hasClass('leaving')) return;
    const p = pos[n.id()]; if(!p) return;
    const op = n.hasClass('far') ? (n.hasClass('trail') ? .85 : .5) : (n.hasClass('missing') ? .7 : 1);
    if(R){ n.position(p); n.removeStyle('opacity'); return; }
    n.stop(true);
    const st = fresh.has(n.id()) ? {opacity: op} : null;
    if(!st) n.removeStyle('opacity');   /* a fade cut short by a quick click leaves no stray opacity */
    n.animate(Object.assign({position: p}, st ? {style: st} : {}), {duration: DUR, easing: 'ease-in-out-cubic', complete: () => { if(st) n.removeStyle('opacity'); }});
  });
  fitTo(e, pos, dep, R);
  if(o.panel) panel(e);
  else if(S.panelFor === e.focus && !S.panelFull && DONE.has(e.focus)) panel(e);
  toolbar();
  legendCount();
  if(!o.panel) refreshAround();
  S.lastHash = location.hash;
}
function nodeData(d){
  if(d.type === 'more') return {id: d.id, type: 'more', mk: d.mk, pid: d.pid, n: d.n, label: d.label, w: Math.round(String(d.label).length * (innerWidth < 600 ? 8.5 : 7) + 8)};
  const o = {id: d.id, type: d.type, label: labelOf(d)};
  if(d.img && imgReady(d.img, d.id)) o.img = d.img;
  if(d.logo && imgReady(d.logo, d.id)) o.logo = d.logo;
  if(d.ft) o.ft = d.ft;
  return o;
}
/* the camera: the selected node and its ring, or the whole graph when it still reads well */
function fitTo(e, pos, dep, instant){
  const cy = S.cy, W = cy.width(), Hh = cy.height();
  if(!W || !Hh) return;
  /* each node's extent around its centre, label included (model units: the same at any zoom) */
  const ext = new Map();
  Object.keys(pos).forEach(i => { const n = cy.getElementById(i); let r = {l: 40, r: 40, t: 40, b: 58};
    if(n.nonempty()){ try{ const bb = n.boundingBox({includeLabels: true, includeOverlays: false}), c = n.position();
      if(isFinite(bb.x1) && isFinite(bb.x2)) r = {l: Math.max(40, c.x - bb.x1 + 6), r: Math.max(40, bb.x2 - c.x + 6), t: Math.max(40, c.y - bb.y1 + 4), b: Math.max(58, bb.y2 - c.y + 6)}; }catch(err){ /* keep the defaults */ } }
    ext.set(i, r); });
  const box = ids => { let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    ids.forEach(i => { const p = pos[i], r = ext.get(i); if(!p || !r) return; x0 = Math.min(x0, p.x - r.l); x1 = Math.max(x1, p.x + r.r); y0 = Math.min(y0, p.y - r.t); y1 = Math.max(y1, p.y + r.b); });
    return {x0, y0, x1, y1}; };
  const zoomFor = b => Math.min((W - 40) / Math.max(1, b.x1 - b.x0), (Hh - (innerWidth < 860 ? 96 : 110)) / Math.max(1, b.y1 - b.y0));
  /* drawn around another node (first view of a recall): that node's ring and the selected node's own links */
  const nf = e.center ? (LINKS.get(e.focus) || new Set()) : null;
  const all = Object.keys(pos), near = all.filter(i => (dep.get(i) != null ? dep.get(i) : 9) <= 1 || i === e.focus || (nf && nf.has(i)));
  let b = box(all), z = zoomFor(b);
  if(z < .9){ b = box(near); z = zoomFor(b); }
  z = Math.max(.3, Math.min(1.3, z));
  const fp = pos[e.focus] || {x: 0, y: 0};
  /* centre on the box, but keep the selected node well inside the frame */
  let cx = (b.x0 + b.x1) / 2, cyy = (b.y0 + b.y1) / 2;
  if(!nf){ if(Math.abs(fp.x - cx) * z > W * .3) cx = fp.x; if(Math.abs(fp.y - cyy) * z > Hh * .3) cyy = fp.y; }
  const top = innerWidth < 860 ? 30 : 34;   /* the toolbar sits over the top of the graph */
  const pan = {x: W / 2 - cx * z, y: (Hh + top) / 2 - cyy * z};
  cy.stop(true);
  if(instant) cy.viewport({zoom: z, pan});
  else cy.animate({zoom: z, pan}, {duration: DUR, easing: 'ease-in-out-cubic'});
}

/* ---------- the side card ---------- */
const kpi = (n, k, cls) => n == null || !isFinite(Number(n)) ? '' : `<div class="ex-kpi ${cls || ''}"><b data-to="${Number(n)}">${H.fmt(Number(n))}</b><span>${H.esc(t('lbl.' + k, {n: Number(n) || 0}))}</span></div>`;
function countUp(root){
  root.querySelectorAll('[data-to]').forEach(el => {
    const to = +el.dataset.to || 0;
    if(H.REDUCED || to < 4){ el.textContent = H.fmt(to); return; }
    const t0 = performance.now(), dur = 900;
    const f = now => { const k = Math.min(1, (now - t0) / dur), q = 1 - Math.pow(1 - k, 4); el.textContent = H.fmt(Math.round(to * q)); if(k < 1 && el.isConnected) requestAnimationFrame(f); };
    el.textContent = H.fmt(0); requestAnimationFrame(f);
  });
}
const eyebrow = (type, extra) => `<div class="ex-eb">${icon(ICON[type], 'ex-ebi')}<span>${T('ex.type.' + type)}</span>${extra ? `<span class="ex-ebx">${extra}</span>` : ''}</div>`;
const openBtn = id => `<a class="btn sm primary ex-open" href="#/${PAGE[typeOf(id)]}/${encodeURIComponent(keyOf(id))}">${T('ex.open')} <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14m-6-6 6 6-6 6"/></svg></a>`;
/* the totals of a plant or a brand, as its card counts them: the lists of the API are capped (80 products, 30 recalls),
   and the brand families count "Sans marque", which is never a node */
function totalsOf(id){
  const j = DONE.get(id), x = j && j.data; if(!x) return {};
  const num = v => (v != null && isFinite(Number(v)) ? Number(v) : 0);
  if(typeOf(id) === 'plant'){ const p = x.plant || {}; return {brand: num(p.families), product: num(p.products), recall: num(p.recalls)}; }
  if(typeOf(id) === 'brand'){ const f = x.family || {}; return {plant: num(x.plants_total), product: num(f.products), recall: num(x.recalls_total)}; }
  return {};
}
/* what of its neighbourhood is on the graph: "8 of 142 on the graph" per type, the rest one tap away */
function aroundList(e, id){
  const g = GROUPS.get(id); if(!g) return '';
  const tot = totalsOf(id);
  const rows = KINDS.filter(k => (g[k] || []).length).map(k => { const len = g[k].length, n = Math.max(len, tot[k] || 0), on = g[k].filter(x => e.nodes.has(x)).length;
    const lk = k === 'brand' ? 'families' : k + 's';
    return `<li>${icon(ICON[k], 'ex-ali')}<span class="ex-aln"><b>${H.fmt(n)}</b> ${H.esc(t('lbl.' + lk, {n}))}</span><span class="ex-alo">${on < n ? T('ex.shown', {k: H.fmt(on), n: H.fmt(n)}) : ''}</span>${on < len ? `<button type="button" class="ex-alm" data-exmore="${k}">${T('ex.more', {n: H.fmt(Math.min(PER(), len - on))})}</button>` : ''}</li>`; }).join('');
  return rows ? `<div class="ex-around"><div class="ex-ah">${T('ex.around')}</div><ul>${rows}</ul></div>` : '';
}
function cardQuick(d){
  const vis = d.type === 'plant' ? `<div class="ex-vis ex-vplant">${icon('usine')}</div>` : (d.img || d.logo) ? `<div class="ex-vis ${d.type === 'brand' ? 'ex-vlogo' : ''}"><img src="${H.esc(d.logo || d.img)}" alt="" onerror="this.remove()"></div>` : `<div class="ex-vis ex-vicon">${icon(ICON[d.type])}</div>`;
  return `<div class="ex-card ex-c-${d.type}">${vis}${eyebrow(d.type)}<h2 class="ex-h">${H.esc(labelOf(d))}</h2><div class="ex-wait" role="status"><i></i>${T('ex.loading')}</div></div>`;
}
function cardFull(e, d, j){
  const x = j.data, id = d.id;
  let vis = '', eb = '', title = H.esc(labelOf(d)), sub = '', kpis = '', body = '', acts = openBtn(id);
  if(d.type === 'recall'){
    const r = x.recall || {}, pl = H.algList(x.plants)[0], tot = x.sibling_totals ? x.sibling_totals.total : H.algList(x.siblings).length;
    vis = `<div class="ex-vis ex-vphoto">${H.pimg(r.image)}${H.imgCredit(r.image, r.authority, r.url)}</div>`;
    sub = `<span class="ex-src">${H.noticeLine(r)}</span>`;
    title = H.ntitle(r, {fallback: t('plant.recall_fallback')});
    kpis = kpi(tot, 'sisters', 'red') + (pl ? kpi(pl.families, 'families') + kpi(pl.countries, 'countries') : '');
    body = `${r.reason ? `<p class="ex-why"><span>${T('recall.reason')}</span> <span class="ex-clamp" lang="${H.esc(H.noticeLang(r))}" title="${H.esc(H.cap(r.reason))}">${H.esc(H.cap(r.reason))}</span></p>` : ''}
      ${!pl ? `<p class="ex-why">${T('recall.no_plant_named')}</p>` : ''}
      ${tot ? `<p class="ex-note">${T('caution.recall_strong')}</p>` : ''}`;
    if(r.url) acts += `<a class="btn sm ex-ext" href="${H.esc(r.url)}" target="_blank" rel="noopener">${T('recall.notice')} ↗</a>`;
  }else if(d.type === 'plant'){
    const p = x.plant || {}, pp = H.plantOf(p.code, p.name, p.town);
    vis = `<div class="ex-vis ex-vplant">${icon('usine')}</div>`;
    eb = `${H.flag(p.country)}<span>${H.esc(H.country(p.country))}</span>`;
    title = H.esc(pp.name || H.codeTxt(p.code));
    sub = `${pp.town ? `<span>${H.esc(pp.town)}</span>` : ''}${H.oval(p.code, 'mini')}`;
    kpis = kpi(p.products, 'products') + kpi(p.families, 'families') + kpi(p.countries, 'countries') + kpi(p.recalls, 'recalls', p.recalls ? 'red' : '');
    body = p.recalls ? `<p class="ex-note">${T('caution.recall_strong')}</p>` : '';
  }else if(d.type === 'brand'){
    const f = x.family || {}, lg = H.logoUrl(f.name), ini = H.esc((String(f.name || '?').trim()[0] || '?').toUpperCase());
    vis = `<div class="ex-vis ex-vlogo ex-ft-${H.famType(f.name)}">${lg ? `<img src="${H.esc(lg)}" alt="" onerror="this.outerHTML='<b>${ini}</b>'">` : `<b>${ini}</b>`}</div>`;
    eb = H.famType(f.name) === 'retail' ? `<span>${T('bp.role_retail')}</span>` : '';
    title = H.esc(f.name || labelOf(d));
    kpis = kpi(f.products, 'products') + kpi(x.plants_total != null ? x.plants_total : H.algList(x.plants).length, 'plants') + kpi(x.recalls_total != null ? x.recalls_total : H.algList(x.recalls).length, 'recalls', 'red');
  }else if(d.type === 'product'){
    const p = x.product || {}, own = H.algList(x.own_recalls), pl = H.algList(x.plants)[0];
    vis = `<div class="ex-vis ex-vphoto ex-vprod">${H.pimg(p.image)}</div>`;
    eb = `<span class="ex-mono">${H.esc(keyOf(id))}</span>`;
    title = H.esc(H.cap(p.name || (own[0] && own[0].title) || '') || t('product.unnamed'));
    sub = H.algList(p.brands).length ? `<span>${H.algList(p.brands).slice(0, 3).map(H.esc).join(', ')}</span>` : '';
    kpis = kpi(own.length, 'recalls', own.length ? 'red' : '') + kpi(x.sister_total != null ? x.sister_total : H.algList(x.sisters).length, 'sisters');
    body = `${own.length ? `<p class="ex-flag">${T('leg.red')}</p>` : ''}${pl ? `<p class="ex-made">${icon('usine', 'ex-mi')}<span><b>${H.esc(H.plantOf(pl.code, pl.name, pl.town).name || H.codeTxt(pl.code))}</b>${pl.recalls ? ` · <span class="ex-mr">${H.esc(H.fmt(pl.recalls) + ' ' + t('lbl.recalls', {n: Number(pl.recalls) || 0}))}</span>` : ''}</span></p>` : ''}
      ${pl && pl.recalls ? `<p class="ex-note">${T('caution.recall_strong')}</p>` : ''}`;
  }
  const src = d.type === 'recall' && sub ? `<div class="ex-sub ex-subtop">${sub}</div>` : '';
  if(src) sub = '';
  return `<div class="ex-card ex-c-${d.type}">${vis}${eyebrow(d.type, eb)}${src}<h2 class="ex-h">${title}</h2>${sub ? `<div class="ex-sub">${sub}</div>` : ''}
    ${kpis ? `<div class="ex-kpis">${kpis}</div>` : ''}${body}<div class="ex-acts">${acts}</div>${aroundList(e, id)}</div>`;
}
function panel(e, failed){
  const box = S.root.querySelector('.ex-panel'), id = e.focus, d = REG.get(id);
  if(!box || !d) return;
  const seq = ++S.pseq;
  S.panelFor = id; S.panelFull = false;
  document.title = `${labelOf(d)} · ${t('ex.title')}`;
  const full = j => { if(seq !== S.pseq) return; box.innerHTML = cardFull(e, d, j); S.panelFull = true; countUp(box); document.title = `${labelOf(d)} · ${t('ex.title')}`; };
  if(DONE.has(id)){ full(DONE.get(id)); return; }
  if(failed || d.missing){
    box.innerHTML = `<div class="ex-card ex-c-${d.type}">${eyebrow(d.type)}<h2 class="ex-h">${H.esc(labelOf(d))}</h2><p class="ex-why">${T('ex.not_found')}</p><div class="ex-acts">${openBtn(id)}</div></div>`;
    return;
  }
  box.innerHTML = cardQuick(d);
  load(id).then(full, () => { if(seq === S.pseq) panel(e, true); });
}
/* the card follows the graph: a "more" in the card's list adds the next neighbours of that type */
function refreshAround(){ const e = cur(), box = S.root.querySelector('.ex-around'); if(!box || !DONE.has(e.focus)) return; box.outerHTML = aroundList(e, e.focus); }

/* ---------- toolbar: back, forward, recentre and the path walked ---------- */
const ARROW = d => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${d}"/></svg>`;
function toolbar(){
  const bar = S.root.querySelector('.ex-bar'); if(!bar) return;
  bar.querySelector('[data-ex="back"]').disabled = S.idx <= 0;
  bar.querySelector('[data-ex="fwd"]').disabled = S.idx >= S.stack.length - 1;
  const MAXC = innerWidth < 600 ? 3 : 6;
  const from = Math.max(0, S.idx - MAXC + 1), to = Math.min(S.stack.length - 1, S.idx + (innerWidth < 600 ? 0 : 2));
  const crumbs = [];
  if(from > 0) crumbs.push('<li class="ex-cm ex-cdots" aria-hidden="true">…</li>');
  for(let i = from; i <= to; i++){
    const id = S.stack[i].focus, d = REG.get(id) || {type: typeOf(id)}, lb = labelOf(d) || keyOf(id);
    crumbs.push(`<li class="ex-cm${i === S.idx ? ' on' : ''}${i > S.idx ? ' ahead' : ''}"><button type="button" data-exgo="${i}"${i === S.idx ? ' aria-current="step"' : ''} title="${H.esc(lb)}">${icon(ICON[d.type] || 'graphe', 'ex-ci')}<span>${H.esc(lb.length > 26 ? lb.slice(0, 25) + '…' : lb)}</span></button></li>`);
  }
  bar.querySelector('.ex-trail').innerHTML = crumbs.join('');
  const on = bar.querySelector('.ex-cm.on'); if(on && on.scrollIntoView) { const tr = bar.querySelector('.ex-trail'); tr.scrollLeft = Math.max(0, on.offsetLeft - tr.clientWidth + on.offsetWidth + 8); }
}
function legendCount(){ const el = S.root.querySelector('.ex-count'); if(el){ const n = S.cy.nodes().filter(x => !x.hasClass('leaving') && x.data('type') !== 'more').length; el.textContent = t('ex.nodes', {n}); } }
function hideHint(){ const h = S && S.root.querySelector('.ex-hint'); if(h) h.classList.add('gone'); }
function skeleton(){
  return `<div class="ex-stage">
      <div class="ex-graph" role="img" aria-label="${T('ex.graph_aria')}"></div>
      <div class="ex-bar">
        <div class="ex-nav">
          <button type="button" class="ex-b" data-ex="back" title="${T('ex.back')}" aria-label="${T('ex.back')}">${ARROW('M19 12H5m6-6-6 6 6 6')}</button>
          <button type="button" class="ex-b" data-ex="fwd" title="${T('ex.forward')}" aria-label="${T('ex.forward')}">${ARROW('M5 12h14m-6-6 6 6-6 6')}</button>
          <button type="button" class="ex-b ex-bt" data-ex="center" title="${T('ex.recenter')}">${ARROW('M12 3v3m0 12v3M3 12h3m12 0h3M12 8.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7z')}<span>${T('ex.recenter')}</span></button>
        </div>
        <ol class="ex-trail" aria-label="${T('ex.path')}"></ol>
      </div>
      <div class="ex-legend">${KINDS.map(k => `<span>${icon(ICON[k], 'ex-li')}${T('ex.type.' + k)}</span>`).join('')}<span class="ex-lt"><i></i>${T('ex.path')}</span><span class="ex-count"></span></div>
      <div class="ex-hint">${T('ex.hint')}</div>
      <div class="ex-tip" hidden></div>
    </div>
    <aside class="ex-panel" aria-live="polite"></aside>`;
}

/* ---------- events ---------- */
/* Back or Forward between two steps with the same address (A, B, A: jump to the first A) fires no hashchange, so
   sp.js does not route: move here. Steps with different addresses go through sp.js (hashchange, route, show). */
window.addEventListener('popstate', ev => {
  const hs = ev.state;
  if(!S || !S.root.isConnected || !hs || hs.sid !== S.sid || !S.stack[hs.spx] || hs.spx === S.idx) return;
  if(location.hash === S.lastHash) goTo(hs.spx);
});
let resizeT = 0;
window.addEventListener('resize', () => { clearTimeout(resizeT); resizeT = setTimeout(() => { if(S && S.root.isConnected){ setTop(); S.cy.resize(); render({instant: true}); toolbar(); } }, 180); });
/* the explorer fills the screen under the sticky header */
function setTop(){ const b = document.querySelector('header.bar'); if(S && b) S.root.style.setProperty('--ex-top', b.offsetHeight + 'px'); }

/* ---------- entry point, called by sp.js for #/explore/<type>/<id> ---------- */
function parse(rest){
  const m = /^(plant|brand|product|recall)\/(.+)$/.exec(String(rest || ''));
  if(!m) return null;
  let key = m[2].replace(/\/+$/, '').trim();
  if(m[1] === 'product') key = key.replace(/[\s.-]/g, '');
  return key ? {type: m[1], key} : null;
}
async function show(view, rest, helpers){
  H = helpers; I = window.SPI18n;
  const tg = parse(rest);
  if(!tg){ view.innerHTML = `<div class="wrap"><div class="empty">${T('ex.bad_link')}</div></div>`; return; }
  if(typeof window.cytoscape !== 'function'){ view.innerHTML = `<div class="wrap"><div class="empty">${T('app.error', {msg: 'cytoscape'})}</div></div>`; return; }
  await iconsReady();
  if(!H.alive()) return;
  const id = nid(tg.type, tg.key), hs = history.state;
  /* a step of this walk (browser back or forward, a language switch, or back from a full page): no new walk */
  if(S && hs && hs.sid === S.sid && S.stack[hs.spx] && S.stack[hs.spx].focus === id){
    if(!S.root.isConnected){ view.innerHTML = ''; view.appendChild(S.root); setTop(); S.cy.resize(); refreshTexts(); goTo(hs.spx, {instant: true}); return; }
    if(hs.spx !== S.idx){ goTo(hs.spx); return; }
    refreshTexts(); render({panel: true}); return;
  }
  mount(view, tg);
}
/* a language switch: the words of the toolbar, the legend, the labels and the card */
function refreshTexts(){
  const st = S.root.querySelector('.ex-stage'), keep = S.root.querySelector('.ex-graph');
  const tmp = document.createElement('div'); tmp.innerHTML = skeleton();
  const nst = tmp.querySelector('.ex-stage');
  nst.replaceChild(keep, nst.querySelector('.ex-graph'));
  if(S.root.querySelector('.ex-hint.gone')) nst.querySelector('.ex-hint').classList.add('gone');
  st.replaceWith(nst);
  S.cy.nodes().forEach(n => { const d = REG.get(n.id()); if(d) n.data('label', labelOf(d)); else if(n.data('type') === 'more'){ const l = t('ex.more', {n: H.fmt(n.data('n'))}); n.data({label: l, w: Math.round(l.length * (innerWidth < 600 ? 8.5 : 7) + 8)}); } });
}
function wireCy(){
  const cy = S.cy, root = S.root;
  const tipEl = () => root.querySelector('.ex-tip');
  cy.on('tap', 'node', ev => {
    const n = ev.target;
    if(n.hasClass('leaving')) return;
    if(n.data('type') === 'more'){ more(n.data('pid'), n.data('mk')); return; }
    if(n.id() === cur().focus){ const p = root.querySelector('.ex-panel'); if(p && innerWidth < 860) p.scrollIntoView({behavior: H.REDUCED ? 'auto' : 'smooth', block: 'start'}); return; }
    const tip = tipEl(); if(tip) tip.hidden = true;
    step(n.id());
  });
  cy.on('mouseover', 'node', ev => {
    const n = ev.target, tip = tipEl(); if(n.hasClass('leaving') || !tip) return;
    root.querySelector('.ex-graph').style.cursor = 'pointer';
    n.addClass('hover'); n.connectedEdges().addClass('hl');
    const d = REG.get(n.id());
    if(!d){ tip.hidden = true; return; }
    const sub = d.type === 'plant' ? [d.town, d.code].filter(Boolean).join(' · ') : d.type === 'recall' ? (d.date ? I.date(d.date) : '') : d.type === 'product' ? d.brands || '' : '';
    tip.innerHTML = `<span class="ex-tt">${icon(ICON[d.type], 'ex-ti')}${T('ex.type.' + d.type)}</span><b>${H.esc(labelOf(d))}</b>${sub ? `<span>${H.esc(sub)}</span>` : ''}`;
    const p = n.renderedPosition(), w = cy.width();
    tip.style.left = Math.min(Math.max(8, p.x + 18), w - 260) + 'px'; tip.style.top = Math.max(50, p.y - 18) + 'px';
    tip.hidden = false;
  });
  cy.on('mouseout', 'node', ev => { ev.target.removeClass('hover'); ev.target.connectedEdges().removeClass('hl'); const tip = tipEl(); if(tip) tip.hidden = true; root.querySelector('.ex-graph').style.cursor = ''; });
  cy.on('pan zoom', () => { const tip = tipEl(); if(tip) tip.hidden = true; });
}
function mount(view, tg){
  if(S && S.cy){ try{ S.cy.destroy(); }catch(err){ /* already gone */ } }
  const root = document.createElement('div');
  root.className = 'ex';
  root.innerHTML = skeleton();
  view.innerHTML = '';
  view.appendChild(root);
  const id = tg.type === 'plant' ? plantNode(tg.key) : tg.type === 'brand' ? reg('brand', tg.key, {}) : reg(tg.type, tg.key, {});
  const cy = window.cytoscape({container: root.querySelector('.ex-graph'), style: style(), minZoom: .2, maxZoom: 2.6, boxSelectionEnabled: false, autoungrabify: false, selectionType: 'single'});
  S = {root, cy, sid: Math.random().toString(36).slice(2, 10), stack: [{focus: id, nodes: new Set([id]), expanded: new Set(), anchor: new Map()}], idx: 0, pseq: 0, panelFor: null, panelFull: false};
  setTop();
  try{ history.replaceState({spx: 0, sid: S.sid}, '', location.pathname + location.search + hashOf(id)); }catch(err){ /* keep the URL as it is */ }
  wireCy();
  root.addEventListener('click', ev => {
    const lk = ev.target.closest('a[href^="#/"]');
    if(lk && S && S.root === root){ S.stack.length = S.idx + 1; return; }
    const b = ev.target.closest('[data-ex], [data-exgo], [data-exmore]');
    if(!b || !S || S.root !== root) return;
    if(b.dataset.exmore){ more(cur().focus, b.dataset.exmore); refreshAround(); return; }
    if(b.dataset.exgo != null){ const i = +b.dataset.exgo; if(i !== S.idx) history.go(i - S.idx); return; }
    const a = b.dataset.ex;
    if(a === 'back' && S.idx > 0) history.back();
    else if(a === 'fwd' && S.idx < S.stack.length - 1) history.forward();
    else if(a === 'center') render({});
  });
  render({panel: true, instant: true});
  const e0 = S.stack[0];
  expand(e0, id).then(() => {
    if(tg.type !== 'recall' || !S || S.stack[0] !== e0) return;
    const pl = ((GROUPS.get(id) || {}).plant || [])[0];
    if(!pl) return;
    return load(pl).then(() => {
      if(!S || S.stack[0] !== e0 || !e0.nodes.has(pl)) return;
      grow(e0, pl, null, PER());
      e0.center = pl;
      prune(e0);
      if(S.stack[S.idx] === e0) render({});
    }, () => {});
  });
}

window.SPExplore = {show};
})();
