/* Same Plant v2 front end: vanilla JS + cytoscape.js. Routes: #/recalls #/recall/<id> #/plants #/plant/<code> #/cascades #/cascade/<plant>/<start> #/search/<q> (and legacy #plant/<code>). */
(function(){
const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
const view = $('#view');
const fmt = n => (n ?? 0).toLocaleString('en-US');
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const cap = s => { s = String(s ?? '').trim(); return s ? s[0].toUpperCase() + s.slice(1) : s; };
const REDUCED = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
const MONTHS = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
const fdate = s => { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(s||'')); return m ? `${+m[3]} ${MONTHS[+m[2]-1]} ${m[1]}` : esc(s); };
let regionNames = null; try{ regionNames = new Intl.DisplayNames(['en'], {type:'region'}); }catch(e){}
const country = cc => { try{ return (regionNames && /^[A-Z]{2}$/.test(cc||'')) ? regionNames.of(cc) : (cc || ''); }catch(e){ return cc || ''; } };
const store = { get(k){ try{ return localStorage.getItem(k); }catch(e){ return null; } }, set(k,v){ try{ localStorage.setItem(k,v); }catch(e){} } };

/* ---------- brand family types (same reference lists as the Galaxy view) ---------- */
const norm = s => String(s||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^a-z0-9+]+/g,' ').trim();
const RETAIL = ['albert heijn','aldi','asda','auchan','billa','biocoop','carrefour','casino','conad','continente','coop','cora','delhaize','dia','edeka','eroski','esselunga','eurospin','hofer','intermarche','jumbo','kaufland','e leclerc','leclerc','lidl','marks spencer','marks and spencer','mercadona','migros','monoprix','morrisons','netto','penny','picard','pingo doce','rewe','sainsbury s','sainsburys','by sainsbury s','spar','systeme u','u','tesco','waitrose','franprix','leader price','petit prix','paturages','reflets de france','nos regions ont du talent','marque repere','eco+','chene d argent','milbona','milsani','pilos','deluxe','k classic','ja','gut gunstig','hacendado','colruyt','boni','everyday','top budget','bien vu','u bio','carrefour bio','carrefour classic','casino delices','monoprix gourmet','auchan gourmet','match','simply','g20','super u','hyper u','lidl deluxe','envia','cien','solevita','dulano','pikok','chef select','tous les jours','a l oeil','grand jury','croc frais','la belle henriette','monique ranou','tradilege','fine france'];
const BIG = ['arla','bel','bigard','danone','ehrmann','ferrero','fleury michon','frieslandcampina','friesland campina','herta','kraft heinz','labeyrie','lactalis','ldc','mondelez','muller','mueller','nestle','savencia','sodiaal','president','galbani','lactel','societe','bridel','babybel','kiri','leerdammer','boursin','caprice des dieux','saint moret','elle vire','paysan breton','yoplait','candia','le gaulois','loue','maitre coq','charal','socopa','madrange','aoste','justin bridou','cochonou','philadelphia','milka','kinder','activia','alpro','gervais','danette','lactalis nestle','entremont','etorki','salakis','galbani','chavroux','soignon','rians','apericube','la vache qui rit','st moret','coeur de lion','carre frais','petit billy','cabrette'];
const RSET = new Set(RETAIL), BSET = new Set(BIG);
const famType = name => {
  const n = norm(name); if(!n) return 'other';
  if(RSET.has(n)) return 'retail';
  if(BSET.has(n)) return 'big';
  const first2 = n.split(' ').slice(0,2).join(' '), first = n.split(' ')[0];
  if(RSET.has(first2) || (first.length > 2 && RSET.has(first))) return 'retail';
  if(BSET.has(first2) || (first.length > 2 && BSET.has(first))) return 'big';
  return 'other';
};
const HAS_LOGOS = () => !!(window.SPLogos && window.SPLogos.loaded && typeof window.SPLogos.get === 'function');
const logoSrc = name => { try{ return HAS_LOGOS() ? (window.SPLogos.src ? window.SPLogos.src(name) : window.SPLogos.get(name)) || null : null; }catch(e){ return null; } };
const logoUrl = name => { try{ return HAS_LOGOS() ? (window.SPLogos.get(name) || null) : null; }catch(e){ return null; } };
const chip = (name, extra) => { const u = extra === 'red' ? null : logoUrl(name);
  return `<span class="chip ${extra || famType(name)}${u ? ' has-logo' : ''}">${u ? `<img class="clogo" src="${esc(u)}" alt="" loading="lazy" onerror="this.parentNode.classList.remove('has-logo');this.remove()">` : ''}${esc(name)}</span>`; };

/* ---------- the oval health mark ---------- */
const SUFFIX = {FR:'CE',IT:'CE',ES:'CE',PT:'CE',BE:'CE',LU:'CE',RO:'CE',GR:'EK',DE:'EG',AT:'EG',NL:'EG',DK:'EF',SE:'EG',PL:'WE',CZ:'ES',SK:'ES',GB:'EC',IE:'EC',CH:'EC'};
function ovalParts(code){
  const parts = String(code||'').split('-'); const cc = (parts[0]||'').toUpperCase();
  return {cc, n: parts.slice(1).join('.') || code, s: SUFFIX[cc] || 'EC'};
}
function oval(code, cls, href){
  const o = ovalParts(code); const tag = href ? 'a' : 'span';
  return `<${tag} class="oval ${cls||''}" ${href ? `href="${href}"` : ''} title="EU health mark ${esc(code)}"><span class="o-cc">${esc(o.cc)}</span><span class="o-n">${esc(o.n)}</span><span class="o-s">${esc(o.s)}</span></${tag}>`;
}

/* ---------- plant (factory) icon, from assets/icon-plant.svg, inlined so it can take any colour ---------- */
const PLANT_PATHS = '<path d="M2 21h20"/><path d="M3 21V11l5 3.2V11l5 3.2V11l5 3.2V4.5a.5.5 0 0 1 .5-.5h2a.5.5 0 0 1 .5.5V21"/><path d="M7 17.5h1.5M11 17.5h1.5M15 17.5h1.5"/>';
const RECALL_PATHS = '<path d="M10.3 3.9L2.4 17.6a2 2 0 0 0 1.7 3h15.8a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/><path d="M12 9v4.5"/><path d="M12 17h.01"/>';
const svgIcon = (paths, sw) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${sw||1.75}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths}</svg>`;
const picon = cls => `<span class="picon ${cls||''}" title="Plant">${svgIcon(PLANT_PATHS, 1.9)}</span>`;
const dataSvg = (paths, color, sw) => 'data:image/svg+xml;utf8,' + encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" viewBox="0 0 24 24" fill="none" stroke="${color}" stroke-width="${sw}" stroke-linecap="round" stroke-linejoin="round">${paths}</svg>`);
const PLANT_IMG = dataSvg(PLANT_PATHS, '#2F4A35', 1.9);
const RECALL_IMG = dataSvg(RECALL_PATHS, '#FFFFFF', 2);

/* ---------- images with an elegant fallback ---------- */
const PH = '<div class="ph"><svg viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><path d="M14 15h20l2 6v19a3 3 0 0 1-3 3H15a3 3 0 0 1-3-3V21z"/><path d="M12 21h24"/><path d="M17 9h14v6H17z"/><ellipse cx="24" cy="31" rx="6.5" ry="4"/></svg></div>';
window.spFail = el => { el.outerHTML = PH; };
const pimg = src => src ? `<img src="${esc(src)}" loading="lazy" alt="" onerror="spFail(this)">` : PH;

/* ---------- api ---------- */
async function api(path){
  const r = await fetch(path);
  if(!r.ok) throw new Error(r.status + ' ' + path);
  return r.json();
}
let statsP = null;
const stats = () => statsP || (statsP = api('/api/stats').then(j => j.data.counts).catch(e => { statsP = null; throw e; }));

/* ---------- animated counters ---------- */
function countUp(root){
  (root || document).querySelectorAll('[data-count]').forEach(el => {
    const to = +el.dataset.count || 0;
    if(REDUCED || to < 4){ el.textContent = fmt(to); return; }
    const t0 = performance.now(), dur = 1300;
    const step = t => { const k = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - k, 4); el.textContent = fmt(Math.round(to * e)); if(k < 1) requestAnimationFrame(step); };
    el.textContent = '0'; requestAnimationFrame(step);
  });
}

/* ---------- cypher terminal ---------- */
function terminal(queries){
  if(!queries || !queries.length) return '';
  const total = queries.reduce((a,q) => a + (q.ms||0), 0);
  const KW = /\b(OPTIONAL MATCH|ORDER BY|STARTS WITH|NOT EXISTS|MATCH|WHERE|WITH|RETURN|LIMIT|UNION|UNWIND|CALL|YIELD|EXISTS|DISTINCT|AS|DESC|ASC|CASE|WHEN|THEN|ELSE|END|CONTAINS|AND|OR|NOT|IN|IS|NULL|SKIP)\b/g;
  const FN = /\b(count|collect|size|toLower|toUpper|labels|coalesce|head|min|max|sum|any|all|substring|split|trim|type|keys|id|date|duration)\(/g;
  const hl = c => esc(c)
    .replace(/(&#39;[^\n]*?&#39;|&quot;[^\n]*?&quot;)/g, '\u0001str\u0002$1\u0003')
    .replace(KW, '\u0001kw\u0002$1\u0003')
    .replace(FN, '\u0001fn\u0002$1\u0003(')
    .replace(/\$(\w+)/g, '\u0001prm\u0002$$$1\u0003')
    .replace(/\u0001(\w+)\u0002/g, '<span class="$1">').replace(/\u0003/g, '</span>');
  const body = queries.map((q,i) => {
    const params = Object.keys(q.params||{}).length ? `<span class="cm">// params ${esc(JSON.stringify(q.params))}</span>\n` : '';
    return `<span class="cm">// query ${i+1} of ${queries.length}</span>\n` + params + hl(q.cypher) + `\n<span class="cm">// </span><span class="tm">${fmt(q.rows)} row${q.rows===1?'':'s'} in ${q.ms} ms</span>`;
  }).join('\n\n');
  return `<details class="term"><summary><span class="lights"><i></i><i></i><i></i></span><span class="chev">▸</span><span class="lbl">Cypher sent to Relate</span><span>${queries.length} quer${queries.length>1?'ies':'y'}</span><span class="ms">${total < 10 ? total.toFixed(1) : Math.round(total)} ms</span></summary><pre>${body}</pre></details>`;
}

/* ---------- the network (cytoscape) ---------- */
let cy = null;
const MODES = [['nodes','Nodes','<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="3"/><circle cx="5" cy="6" r="2"/><circle cx="19" cy="6" r="2"/><circle cx="6" cy="19" r="2"/><circle cx="18" cy="18" r="2"/><path d="m7 7 3 3m4 0 3-3m-3 7 3 3m-7-3-3 3"/></svg>'],
  ['photos','Photos','<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="16" rx="3"/><circle cx="9" cy="10" r="2"/><path d="m21 16-5-5-9 9"/></svg>'],
  ['brands','Brands','<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 12V4h8l10 10-8 8z"/><circle cx="7.5" cy="8.5" r="1.5"/></svg>']];
let netMode = store.get('sp-netmode'); if(!MODES.some(m => m[0] === netMode)) netMode = 'nodes';

function netCard(title, sub, legend, height){
  return `<section class="card net"><div class="net-head"><div class="t">${title}<small>${sub}</small></div>
    <div class="seg" role="group" aria-label="Network display">${MODES.map(m => `<button type="button" data-mode="${m[0]}" class="${m[0]===netMode?'on':''}" aria-pressed="${m[0]===netMode}">${m[2]}${m[0]==='brands' && HAS_LOGOS() ? 'Logos' : m[1]}</button>`).join('')}</div></div>
    <div class="graph" id="graph" ${height ? `style="height:${height}px"` : ''}></div>
    <div class="legend">${legend}</div></section>`;
}
const LEG = {
  plant: `<span>${picon('xs')}Plant (EU health mark)</span>`,
  retail: '<span><i class="dot" style="background:var(--sp-orange)"></i>Supermarket own label</span>',
  big: '<span><i class="dot" style="background:var(--sp-blue)"></i>Big brand</span>',
  other: '<span><i class="dot" style="background:var(--sp-slate)"></i>Other brand</span>',
  country: '<span><i class="dot" style="background:#fff;border:2px solid var(--sp-slate)"></i>Country where sold</span>',
  recall: '<span><i class="dot" style="background:var(--red);border-radius:3px"></i>This recall</span>',
  red: '<span><i class="dot" style="background:var(--red);box-shadow:0 0 0 3px var(--red-a)"></i>Recalled by its own notice</span>',
  check: '<span><i class="dot" style="background:var(--sp-slate-soft);border:2px solid var(--sp-slate)"></i>To check (ring: brand type)</span>',
  sofar: '<span><i class="dot" style="background:var(--red);box-shadow:0 0 0 3px var(--red-a)"></i>Brand recalled so far</span>'
};

const CY_STYLE = [
  {selector:'node', style:{'label':'data(label)','font-family':'Nunito Sans, sans-serif','font-size':13,'font-weight':700,'color':'#2F3A2F','text-valign':'bottom','text-margin-y':6,'text-wrap':'ellipsis','text-max-width':118,'text-outline-color':'#FFFFFF','text-outline-width':3,'min-zoomed-font-size':5,'transition-property':'background-color, border-color, border-width','transition-duration':'0.35s'}},
  {selector:'node[kind="plant"]', style:{'background-color':'#8FB08F','background-image':PLANT_IMG,'background-width':'58%','background-height':'58%','background-image-crossorigin':'null','width':84,'height':84,'border-width':9,'border-color':'#8FB08F','border-opacity':.22,'color':'#3F5E45','font-family':'JetBrains Mono, monospace','font-size':14,'font-weight':600,'text-margin-y':9,'z-index':30,'underlay-color':'#8FB08F','underlay-padding':20,'underlay-opacity':.08,'underlay-shape':'ellipse'}},
  {selector:'node[kind="recall"]', style:{'background-color':'#C9654C','background-image':RECALL_IMG,'background-width':'56%','background-height':'56%','background-image-crossorigin':'null','shape':'round-rectangle','width':54,'height':54,'border-width':3,'border-color':'#FFFFFF','color':'#8E3B28','font-weight':800,'font-size':13,'z-index':30,'underlay-color':'#C9654C','underlay-padding':9,'underlay-opacity':.16,'underlay-shape':'round-rectangle'}},
  {selector:'node[kind="family"]', style:{'width':'data(size)','height':'data(size)','background-color':'#B3AEA4','border-width':2,'border-color':'#FFFFFF'}},
  {selector:'node[kind="family"][ft="retail"]', style:{'background-color':'#E3AE62'}},
  {selector:'node[kind="family"][ft="big"]', style:{'background-color':'#8FAAC8'}},
  {selector:'node[kind="country"]', style:{'background-color':'#FFFFFF','border-width':2,'border-color':'#B3AEA4','width':12,'height':12,'font-size':11,'font-weight':600,'color':'#5F5A52','text-margin-y':4}},
  {selector:'edge', style:{'width':.9,'line-color':'#D8E0D2','curve-style':'haystack','opacity':.75}},
  {selector:'edge[kind="pf"]', style:{'width':1.6,'line-color':'#8FB08F','opacity':.55}},
  {selector:'edge[kind="rp"]', style:{'width':4,'line-color':'#C9654C','curve-style':'bezier','target-arrow-shape':'triangle','target-arrow-color':'#C9654C','opacity':1}},
  /* photos */
  {selector:'node.photo[img]', style:{'background-image':'data(img)','background-fit':'cover','background-color':'#FFFFFF','background-image-crossorigin':'null','border-width':3,'border-color':'#B3AEA4'}},
  {selector:'node.photo[img][kind="family"]', style:{'width':'mapData(size, 20, 60, 38, 66)','height':'mapData(size, 20, 60, 38, 66)'}},
  {selector:'node.photo[img][ft="retail"]', style:{'border-color':'#E3AE62'}},
  {selector:'node.photo[img][ft="big"]', style:{'border-color':'#8FAAC8'}},
  {selector:'node.photo[img][kind="recall"]', style:{'border-color':'#C9654C','border-width':4,'width':64,'height':64,'background-width':'100%','background-height':'100%'}},
  /* status */
  {selector:'node.tocheck', style:{'background-color':'#ECEEEA','border-width':3,'border-color':'#B3AEA4','color':'#5F6B5F'}},
  {selector:'node.tocheck[ft="retail"]', style:{'border-color':'#E3AE62'}},
  {selector:'node.tocheck[ft="big"]', style:{'border-color':'#8FAAC8'}},
  {selector:'node.hit', style:{'background-color':'#C9654C','border-width':3,'border-color':'#FFFFFF','color':'#8E3B28','font-weight':800,'z-index':20,'underlay-color':'#C9654C','underlay-padding':8,'underlay-opacity':.2,'underlay-shape':'ellipse'}},
  {selector:'node.photo.hit', style:{'border-color':'#C9654C','border-width':5}},
  {selector:'edge.hit', style:{'line-color':'#C9654C','width':2.4,'opacity':.9,'z-index':10}},
  /* brand tags */
  {selector:'node.tag[kind="family"]', style:{'shape':'round-rectangle','width':'data(tagw)','height':26,'text-valign':'center','text-margin-y':0,'font-size':12.5,'font-weight':800,'color':'#2F3A2F','text-outline-width':0,'text-max-width':'data(tagw)','border-width':0}},
  {selector:'node.tag[ft="retail"]', style:{'color':'#2F3A2F'}},
  {selector:'node.tag.tocheck', style:{'color':'#2F3A2F','border-width':2.5}},
  {selector:'node.tag.hit', style:{'color':'#FFFFFF','background-color':'#8E3B28','underlay-shape':'round-rectangle'}},
  {selector:'node.tag[logo]', style:{'shape':'ellipse','width':38,'height':38,'padding':9,'background-color':'#FFFFFF','background-image':'data(logo)','background-fit':'contain','background-width-relative-to':'inner','background-height-relative-to':'inner','background-clip':'node','background-image-crossorigin':'null','border-width':3,'border-color':'#B3AEA4','text-valign':'bottom','text-margin-y':6,'color':'#2F3A2F','text-outline-width':3,'text-outline-color':'#FFFFFF','text-max-width':110}},
  {selector:'node.tag[logo][ft="retail"]', style:{'border-color':'#E3AE62'}},
  {selector:'node.tag[logo][ft="big"]', style:{'border-color':'#8FAAC8'}},
  {selector:'node.tag[logo].hit', style:{'border-color':'#C9654C','border-width':5,'color':'#8E3B28','background-color':'#FFFFFF'}},
  {selector:'node.tag[logo].tocheck', style:{'background-color':'#FFFFFF'}},
  {selector:'.ghost', style:{'display':'none'}},
  {selector:'.faded', style:{'opacity':.12}}
];

/* elliptical rings: the canvas is wide, so the rings are too (labels stay readable after the fit) */
function ellipsePoints(rx, ry, n, offset){
  const N = 720, pts = [], cum = [0];
  for(let k = 0; k <= N; k++){ const t = -Math.PI/2 + 2*Math.PI*k/N; pts.push([rx*Math.cos(t), ry*Math.sin(t)]); if(k) cum.push(cum[k-1] + Math.hypot(pts[k][0]-pts[k-1][0], pts[k][1]-pts[k-1][1])); }
  const L = cum[N], out = []; let k = 0;
  for(let i = 0; i < n; i++){ const target = L*((i + (offset||0)) % n)/n; while(k < N && cum[k+1] < target) k++; out.push(pts[k]); }
  return out;
}
function computePositions(){
  const el = cy.container(); const W = el.clientWidth || 1000, H = el.clientHeight || 600;
  const asp = Math.max(0.72, Math.min(2.3, W/H));
  const pos = {};
  const lv = l => cy.nodes().filter(n => n.data('level') === l);
  const c4 = lv(4); c4.forEach((n,i) => { const a = 2*Math.PI*i/c4.length - Math.PI/2, r = c4.length > 1 ? 80 : 0; pos[n.id()] = {x: r*Math.cos(a), y: r*Math.sin(a)}; });
  const c3 = lv(3); c3.forEach((n,i) => { pos[n.id()] = {x: (i - (c3.length-1)/2)*90, y: -105}; });
  const fams = lv(2), brands = netMode === 'brands';
  const ry = brands ? 235 : 210, rx = ry*asp*0.95;
  const fp = ellipsePoints(rx, ry, fams.length, 0.5);
  fams.forEach((n,i) => { const s = i % 2 ? (brands ? 0.8 : 0.86) : 1; pos[n.id()] = {x: fp[i][0]*s, y: fp[i][1]*s}; });
  const cs = lv(1);
  if(cs.length){
    const cry = ry + 75, crx = cry*asp*0.95;
    const ang = n => { let x = 0, y = 0; n.neighborhood('node[kind="family"]').forEach(f => { const p = pos[f.id()]; if(p){ x += p.x/rx; y += p.y/ry; } }); let a = Math.atan2(y, x) + Math.PI/2; if(a < 0) a += 2*Math.PI; return a; };
    const sorted = cs.toArray().map(n => [n, ang(n)]).sort((a,b) => a[1]-b[1]);
    const cp = ellipsePoints(crx, cry, sorted.length);
    sorted.forEach(([n], i) => { pos[n.id()] = {x: cp[i][0], y: cp[i][1]}; });
  }
  return pos;
}
function runLayout(animate){
  if(!cy) return;
  const pos = computePositions();
  cy.layout({name:'preset', positions: n => pos[n.id()] || {x:0, y:0}, animate: animate && !REDUCED, animationDuration: 1000, animationEasing: 'ease-out-cubic', padding: 26, fit: true}).run();
}
function applyMode(animate){
  if(!cy) return;
  cy.batch(() => {
    cy.nodes().toggleClass('photo', netMode === 'photos');
    cy.nodes('[kind="family"]').toggleClass('tag', netMode === 'brands');
  });
  runLayout(animate);
}
function wireModes(){
  $$('.seg button').forEach(b => b.addEventListener('click', () => {
    netMode = b.dataset.mode; store.set('sp-netmode', netMode);
    $$('.seg button').forEach(x => { x.classList.toggle('on', x === b); x.setAttribute('aria-pressed', x === b); });
    applyMode(true);
  }));
}

/* centers: [{id,label,kind,level,img}], famCounts: {name:n}, links: [{family,country,products}] (+links.ownerOf), opts: {keep,ghosts,max,imgs,status} */
function buildGraph(el, centers, famCounts, links, extraEdges, opts){
  opts = opts || {};
  if(cy){ cy.destroy(); cy = null; }
  const keep = opts.keep || new Set();
  const sorted = Object.entries(famCounts).sort((a,b) => b[1]-a[1]);
  const fams = sorted.filter(f => keep.has(f[0])).concat(sorted.filter(f => !keep.has(f[0])).slice(0, Math.max(0, (opts.max||24) - keep.size)));
  const famSet = new Set(fams.map(f => f[0]));
  const cAgg = {};
  links.filter(l => famSet.has(l.family)).forEach(l => { cAgg[l.country] = (cAgg[l.country]||0) + l.products; });
  const countries = Object.entries(cAgg).sort((a,b) => b[1]-a[1]).slice(0, opts.maxCountries || 16);
  const cSet = new Set(countries.map(c => c[0]));
  const maxF = Math.max(1, ...fams.map(f => f[1]));
  const imgs = opts.imgs || {};
  const els = [];
  centers.forEach(c => els.push({data:{id:c.id, label:c.label, level:c.level||4, kind:c.kind, ...(c.img ? {img:c.img} : {})}}));
  fams.forEach(([name,n]) => {
    const d = {id:'f:'+name, label:name, level:2, kind:'family', ft:famType(name), size: 20 + 36*Math.sqrt(Math.max(n,0.3)/maxF), tagw: Math.min(150, 24 + String(name).length * 7.4)};
    if(imgs[name]) d.img = imgs[name];
    const lg = logoSrc(name); if(lg) d.logo = lg;
    const cls = [];
    if(opts.ghosts && opts.ghosts.has(name)) cls.push('ghost');
    if(opts.status){ const s = opts.status(name); if(s) cls.push(s); }
    els.push({data:d, classes: cls.join(' ')});
  });
  countries.forEach(([name]) => els.push({data:{id:'c:'+name, label:name, level:1, kind:'country'}}));
  const plantIds = centers.filter(c => c.kind === 'plant').map(c => c.id);
  fams.forEach(([name]) => {
    const owners = (links.ownerOf && links.ownerOf[name]) || plantIds;
    owners.forEach(pid => els.push({data:{id:pid+'>'+name, source:pid, target:'f:'+name, kind:'pf'}}));
  });
  const seen = new Set();
  links.forEach(l => {
    if(!famSet.has(l.family) || !cSet.has(l.country)) return;
    const id = l.family+'>'+l.country; if(seen.has(id)) return; seen.add(id);
    els.push({data:{id, source:'f:'+l.family, target:'c:'+l.country, kind:'fc'}});
  });
  (extraEdges||[]).forEach(e => els.push({data:e}));
  cy = cytoscape({container: el, elements: els, minZoom: .3, maxZoom: 3, style: CY_STYLE, layout: {name:'preset'}});
  cy.userZoomingEnabled(false);
  el.addEventListener('click', () => cy && cy.userZoomingEnabled(true), {once:true});
  cy.nodes().positions(() => ({x:0, y:0}));
  applyMode(true);
  cy.on('mouseover', 'node', e => { const nb = e.target.closedNeighborhood(); cy.batch(() => { cy.elements().addClass('faded'); nb.removeClass('faded'); nb.connectedNodes().removeClass('faded'); }); });
  cy.on('mouseout', 'node', () => cy.elements().removeClass('faded'));
  cy.on('tap', 'node[kind="plant"]', e => { const id = e.target.id().replace(/^p:/,''); const h = '#/plant/'+encodeURIComponent(id); if(location.hash !== h) location.hash = h; });
  wireModes();
  return cy;
}
function pulse(n){
  if(REDUCED || !n || n.removed()) return;
  n.animate({style:{'underlay-padding':24,'underlay-opacity':.55}}, {duration:260})
   .animate({style:{'underlay-padding':9,'underlay-opacity':.28}}, {duration:620, complete: () => n.removeStyle('underlay-padding underlay-opacity')});
}

/* ---------- shared bits ---------- */
const wrap = html => `<div class="wrap fade">${html}</div>`;
const loading = msg => { view.innerHTML = `<div class="wrap"><div class="loading"><i></i>${esc(msg)}</div></div>`; };
const caution = (strong, rest) => `<div class="caution"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="M12 8v5M12 16.5v.5"/></svg><div><b>${strong}</b> ${rest}</div></div>`;
function setTab(t){ $$('#tabs a').forEach(a => a.classList.toggle('on', a.dataset.tab === t)); }

function status(p, mode){
  if(mode === 'self') return '<span class="st self">This recall</span>';
  if(p.own_recalls && p.own_recalls.length) return '<span class="st red">Recalled by its own notice</span>';
  return '<span class="st grey">To check</span>';
}
function pcard(p, mode, showPlant){
  const red = mode === 'sib' && p.own_recalls && p.own_recalls.length;
  const brands = (p.brands||[]).slice(0,2);
  const where = (p.countries || p.sold_in || []);
  const url = (p.own_urls||[])[0];
  return `<article class="card pcard ${mode==='self'?'self':(red?'red':'')}">
    <div class="ph-wrap">${pimg(p.image)}${mode ? status(p, mode) : ''}</div>
    <div class="body"><div class="nm">${esc(cap(p.name) || 'Unnamed product')}</div>
      <div class="chips">${brands.length ? brands.map(b => chip(b)).join('') : '<span class="chip">no brand</span>'}</div>
      <div class="where">${where.slice(0,3).map(esc).join(', ')}${where.length > 3 ? ` +${where.length-3}` : ''}${showPlant && p.plant ? ` · <span class="mono">${esc(p.plant)}</span>` : ''}</div>
      ${red && url ? `<a class="lnk" href="${esc(url)}" target="_blank" rel="noopener">Read its notice ↗</a>` : ''}
    </div></article>`;
}
function prodGrid(list, mode, showPlant, first){
  first = first || 16;
  const id = 'pg' + Math.random().toString(36).slice(2,7);
  const html = `<div class="grid g4 prods" id="${id}">${list.slice(0, first).map(p => pcard(p, mode, showPlant)).join('')}</div>` +
    (list.length > first ? `<div class="more"><button class="btn" type="button" data-more="${id}">Show all ${fmt(list.length)} products</button></div>` : '');
  setTimeout(() => { const b = document.querySelector(`[data-more="${id}"]`); if(b) b.addEventListener('click', () => { $('#'+id).innerHTML = list.map(p => pcard(p, mode, showPlant)).join(''); b.parentNode.remove(); }); });
  return html;
}

/* ---------- hero + Recall check list ---------- */
function hero(){
  return `<section class="hero"><div class="hero-grid">
    <div>
      <div class="eyebrow"><i></i>EU health marks, in one graph</div>
      <h1>Every recall has <em>sister products.</em></h1>
      <p class="lead">The oval mark on a pack of cheese, ham or yogurt names the plant that made it. One plant often fills packs for many brands, in many countries. Same Plant follows that mark so that, when one product is recalled, you know <b>which sister products to check first</b>.</p>
      <div class="ctas"><a class="btn primary" href="#/recall/17265">Check the Morbier recall <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M5 12h14m-6-6 6 6-6 6"/></svg></a><a class="btn" href="#/plants">Who really makes it?</a></div>
    </div>
    <div class="hero-art">
      <img src="/static/assets/hero.webp" srcset="/static/assets/hero-800.webp 800w, /static/assets/hero.webp 1600w" sizes="(max-width: 860px) 100vw, 640px" alt="" onerror="this.remove()">
      <div class="caption">An EU health mark (illustration). One plant, many brands.</div>
    </div></div>
    <div class="counters" id="counters">
      <div class="counter"><b data-k="Product">160,710</b><span>products from Open Food Facts</span></div>
      <div class="counter"><b data-k="Plant">18,959</b><span>plants behind them</span></div>
      <div class="counter"><b data-k="BrandFamily">20,118</b><span>brand families</span></div>
      <div class="counter"><b data-k="Country">128</b><span>countries where they are sold</span></div>
    </div></section>`;
}
function fillCounters(){
  stats().then(c => { $$('#counters [data-k]').forEach(b => { b.dataset.count = c[b.dataset.k] || 0; }); countUp($('#counters')); }).catch(e => console.warn(e));
}
function rcard(r){
  return `<a class="card rcard" href="#/recall/${encodeURIComponent(r.id)}">
    <div class="ph-wrap">${pimg(r.image)}</div>
    <div class="body"><div class="meta"><span class="mono">${fdate(r.date)}</span><span class="mono pl">${(r.plants||[]).length ? picon('xs') : ''}${(r.plants||[]).slice(0,1).map(esc).join('')}</span></div>
      <div class="title">${esc(cap(r.title))}</div><div class="reason">${esc(cap(r.reason))}</div>
      <div class="stats3"><div class="mini pink"><b>${fmt(r.siblings)}</b><span>sister products</span></div><div class="mini"><b>${fmt(r.families)}</b><span>brand families</span></div><div class="mini"><b>${fmt(r.countries)}</b><span>countries</span></div></div>
    </div></a>`;
}
async function viewRecalls(){
  setTab('recalls');
  loading('Ranking recalls');
  const j = await api('/api/recalls/top?limit=40');
  const all = j.data.recalls, feat = all.find(r => r.featured), rest = all.filter(r => r !== feat);
  const featured = feat ? `<a class="card featured" href="#/recall/${encodeURIComponent(feat.id)}">
      <div class="ph-wrap">${pimg(feat.image)}<span class="tag">Demo case</span></div>
      <div class="body"><div class="eyebrow"><i style="background:var(--red);box-shadow:0 0 0 4px var(--red-a)"></i>RappelConso · ${fdate(feat.date)}</div>
        <div class="title">${esc(cap(feat.title))}</div><div class="reason" style="color:var(--text-2)">${esc(cap(feat.reason))}</div>
        <div class="ovrow">${(feat.plants||[]).length ? picon('sm') : ''}${(feat.plants||[]).map(p => oval(p)).join(' ')}</div>
        <div class="stats3"><div class="mini pink"><b>${fmt(feat.siblings)}</b><span>sister products</span></div><div class="mini"><b>${fmt(feat.families)}</b><span>brand families</span></div><div class="mini"><b>${fmt(feat.countries)}</b><span>countries</span></div></div>
      </div></a>` : '';
  const SHOW = 9;
  view.innerHTML = wrap(`${hero()}
    <div class="shead"><div><div class="eyebrow"><i></i>Recall check</div><h2>Start from a real recall.</h2>
      <p>French recalls from RappelConso that carry a health mark. Open one: the graph lists the products made in the same plant, under other brands and in other countries.</p></div></div>
    ${caution('Same plant does not mean affected:', 'these are the products to check first. A plant code can also be a repacking site, not the original maker. Check lot and dates on each notice.')}
    <div style="height:16px"></div>${featured}
    <div class="grid g3" id="rgrid">${rest.slice(0, SHOW).map(rcard).join('')}</div>
    ${rest.length > SHOW ? `<div class="more"><button class="btn" type="button" id="rmore">Show all ${fmt(all.length)} recalls</button></div>` : ''}
    ${terminal(j.queries)}`);
  fillCounters();
  const b = $('#rmore'); if(b) b.addEventListener('click', () => { $('#rgrid').innerHTML = rest.map(rcard).join(''); b.parentNode.remove(); });
}

/* ---------- Recall check: one recall ---------- */
async function viewRecall(id){
  setTab('recalls');
  loading('Tracing the sister products');
  let j;
  try{ j = await api('/api/recall/'+encodeURIComponent(id)); }catch(e){ view.innerHTML = wrap('<a class="back" href="#/recalls">← All recalls</a><div class="empty">This recall is not in the graph. Pick one from the Recall check list.</div>'); return; }
  const d = j.data, r = d.recall;
  const famCounts = {}, ownerOf = {}, links = [], imgs = {};
  d.siblings.forEach(s => {
    const fams = s.brands.length ? s.brands : ['no brand'];
    fams.forEach(f => {
      famCounts[f] = (famCounts[f]||0) + 1;
      (ownerOf[f] = ownerOf[f] || new Set()).add('p:'+s.plant);
      if(!imgs[f] && s.image) imgs[f] = s.image;
      s.sold_in.forEach(c => links.push({family:f, country:c, products:1}));
    });
  });
  links.ownerOf = Object.fromEntries(Object.entries(ownerOf).map(([k,v]) => [k,[...v]]));
  const redFams = new Set(); d.siblings.forEach(s => { if(s.own_recalls && s.own_recalls.length) (s.brands.length ? s.brands : ['no brand']).forEach(f => redFams.add(f)); });
  const nRed = d.siblings.filter(s => s.own_recalls && s.own_recalls.length).length;
  const nCheck = d.siblings.length - nRed;
  const centers = [{id:'r', label:'This recall', kind:'recall', level:3, img: r.image}, ...d.plants.map(p => ({id:'p:'+p.code, label:p.code, kind:'plant', level:4}))];
  const extra = d.plants.map(p => ({id:'r>'+p.code, source:'r', target:'p:'+p.code, kind:'rp'}));
  const sibs = [...d.siblings].sort((a,b) => ((b.own_recalls||[]).length ? 1 : 0) - ((a.own_recalls||[]).length ? 1 : 0));
  const others = d.other_notices || [];
  view.innerHTML = wrap(`<a class="back" href="#/recalls">← All recalls</a>
    <article class="card rhero">
      <div class="ph-wrap">${pimg(r.image)}<span class="tag">Recalled</span></div>
      <div class="body">
        <div class="eyebrow"><i></i>RappelConso · ${fdate(r.date)}</div>
        <h1>${esc(cap(r.title))}</h1>
        <dl class="facts">
          <dt>Reason</dt><dd>${esc(cap(r.reason))}</dd>
          ${r.risk && r.risk !== r.reason ? `<dt>Risk</dt><dd>${esc(cap(r.risk))}</dd>` : ''}
          ${r.distributors ? `<dt>Sold by</dt><dd>${esc(cap(r.distributors))}</dd>` : ''}
          <dt>Plant</dt><dd>${d.plants.length ? d.plants.map(p => `<span class="ovrow">${picon('sm')}${oval(p.code, 'blue', '#/plant/'+encodeURIComponent(p.code))}<span class="pmeta">${fmt(p.products)} products · ${fmt(p.families)} brand families · ${fmt(p.countries)} countries</span></span>`).join(' ') : `<span class="mono">${esc(r.health_mark)}</span>`}</dd>
        </dl>
        <div class="row-end">
          ${r.url ? `<a class="btn red sm" href="${esc(r.url)}" target="_blank" rel="noopener">Official recall notice ↗</a>` : ''}
          ${d.cascade ? `<a class="btn sm" href="#/cascade/${encodeURIComponent(d.cascade.plant)}/${d.cascade.start}">Replay this plant's cascade: ${d.cascade.notices} notices ▸</a>` : ''}
        </div>
      </div>
    </article>
    <div class="bigs">
      <div class="card big self"><b data-count="${d.recalled.length || 1}">${d.recalled.length || 1}</b><span>This recall</span><small>${d.recalled.length ? 'product found in Open Food Facts' : 'product named in the notice'}</small></div>
      <div class="card big red"><b data-count="${nRed}">${fmt(nRed)}</b><span>Already recalled by their own notice</span><small>sister products, matched by barcode</small></div>
      <div class="card big grey"><b data-count="${nCheck}">${fmt(nCheck)}</b><span>To check</span><small>same plant, no recall found</small></div>
    </div>
    ${caution('Same plant does not mean affected.', 'The recalled lot is described in the official notice. Sister products share the plant, not necessarily the line, the recipe or the batch. A plant code can also be a repacking site, not the original maker: check lot and dates on each notice.')}
    ${netCard('From the recall to its sister products', `${fmt(d.siblings.length)} products under ${fmt(Object.keys(famCounts).length)} brand families, made in the same plant`, LEG.recall + LEG.plant + LEG.red + LEG.check + LEG.retail + LEG.big + LEG.country)}
    <div class="shead" style="padding-top:34px"><div><div class="eyebrow"><i></i>Sister products</div><h2>Check these first.</h2></div></div>
    ${d.recalled.length ? `<div class="h3">The recalled product, found in Open Food Facts</div><div class="grid g4 prods" style="margin-bottom:28px">${d.recalled.map(p => pcard(p, 'self')).join('')}</div>` : ''}
    <div class="h3">Made in the same plant <span class="n">${fmt(d.siblings.length)}${d.siblings.length >= 200 ? '+' : ''}</span></div>
    ${prodGrid(sibs, 'sib', d.plants.length > 1)}
    ${others.length ? `<div style="height:40px"></div><div class="h3">Other RappelConso notices at this plant <span class="n">${others.length}</span></div>
      <div class="card" style="padding:4px 22px"><div class="grid g2" style="gap:0 40px">${others.map(o => `<a class="list-item" href="#/recall/${encodeURIComponent(o.id)}"><div class="d">${fdate(o.date)}</div><div class="t">${esc(o.title)}</div></a>`).join('')}</div></div>` : ''}
    ${terminal(j.queries)}`);
  countUp(view);
  buildGraph($('#graph'), centers, famCounts, links, extra, {imgs, keep: redFams, max: 26, status: n => redFams.has(n) ? 'hit' : 'tocheck'});
  cy.edges('[kind="pf"]').forEach(e => { if(e.target().hasClass('hit')) e.addClass('hit'); });
}

/* ---------- Who really makes it? ---------- */
async function viewPlants(){
  setTab('plants');
  loading('Ranking plants');
  const j = await api('/api/plants/top?limit=40');
  const cards = j.data.plants.map((p,i) => `
    <a class="card plcard" href="#/plant/${encodeURIComponent(p.plant)}">
      <div class="rank">${i+1}</div>
      <div class="ovwrap"><div class="ovrow">${picon()}${oval(p.plant)}</div><div class="ctry">${esc(country(p.country))}</div></div>
      <div class="info">
        <div class="nums"><div class="mini pink"><b>${fmt(p.families)}</b><span>brand families</span></div><div class="mini"><b>${fmt(p.countries)}</b><span>countries</span></div><div class="mini"><b>${fmt(p.products)}</b><span>products</span></div>${p.recalls ? `<div class="mini" style="color:var(--red)"><b>${fmt(p.recalls)}</b><span>recalls</span></div>` : ''}</div>
        <div class="chips">${(p.sample_families||[]).slice(0,7).map(f => chip(f)).join('')}</div>
      </div></a>`).join('');
  view.innerHTML = wrap(`<div class="shead"><div><div class="eyebrow"><i></i>Who really makes it?</div><h2>One plant, many labels.</h2>
      <p>EU approved plants ranked by how many brand families and countries they supply. Supermarket own labels and big brands often come out of the same plant.</p></div>
      <div class="legend" style="border:0;padding:0">${LEG.retail}${LEG.big}${LEG.other}</div></div>
    <div class="grid g2">${cards}</div>${terminal(j.queries)}`);
}

async function viewPlant(code){
  setTab('plants');
  loading('Walking the graph around ' + code);
  let j;
  try{ j = await api('/api/plant/'+encodeURIComponent(code)); }catch(e){ view.innerHTML = wrap('<a class="back" href="#/plants">← All plants</a><div class="empty">No plant with this code in the graph. Try the search, for example FR 25.155.001 CE.</div>'); return; }
  const d = j.data, p = d.plant;
  const famCounts = {}; d.families.forEach(f => famCounts[f.name] = f.products);
  const keyToName = {}; d.families.forEach(f => keyToName[f.key] = f.name);
  const links = d.links.filter(l => keyToName[l.family]).map(l => ({family:keyToName[l.family], country:l.country_name, products:l.products}));
  const imgs = {}; const byNorm = {}; d.families.forEach(f => byNorm[norm(f.name)] = f.name);
  d.products.forEach(pr => (pr.brands||[]).forEach(b => { const n = byNorm[norm(b)]; if(n && !imgs[n] && pr.image) imgs[n] = pr.image; }));
  const maxN = Math.max(1, ...d.families.map(f => f.products));
  const fbars = d.families.slice(0, 14).map(f => `<div class="fbar ${famType(f.name)}"><div class="nm"><span>${esc(f.name)}</span><div class="track"><i style="width:${Math.max(3, 100*f.products/maxN).toFixed(1)}%"></i></div></div><b>${fmt(f.products)}</b></div>`).join('');
  const recalls = d.recalls.length ? d.recalls.map(r => `<a class="list-item" href="#/recall/${encodeURIComponent(r.id)}"><div class="d">${fdate(r.date)}</div><div class="t">${esc(r.title || 'Recall')}</div><div class="r">${esc(cap(r.reason))}</div></a>`).join('') : '<div class="empty" style="padding:4px 0 0">No RappelConso recall is linked to this plant.</div>';
  const kind = p.kind === 'packager' ? 'French packager code (EMB)' : 'EU approved plant';
  view.innerHTML = wrap(`<a class="back" href="#/plants">← All plants</a>
    <div class="phead"><div class="ovrow">${picon('lg')}${oval(p.code, 'lg blue')}</div><div class="k"><div class="eyebrow"><i></i>${kind} · ${esc(country(p.country))}</div>
      <h1>One plant, ${fmt(p.families)} brand families, ${fmt(p.countries)} countries.</h1></div></div>
    <div class="card kpis">
      <div class="kpi pink"><b data-count="${p.families}">${fmt(p.families)}</b><span>brand families</span></div>
      <div class="kpi"><b data-count="${p.brands}">${fmt(p.brands)}</b><span>brands</span></div>
      <div class="kpi teal"><b data-count="${p.countries}">${fmt(p.countries)}</b><span>countries</span></div>
      <div class="kpi blue"><b data-count="${p.products}">${fmt(p.products)}</b><span>products</span></div>
      <div class="kpi ${p.recalls ? 'red' : ''}"><b data-count="${p.recalls}">${fmt(p.recalls)}</b><span>recalls</span></div>
    </div>
    <div class="split">
      ${netCard('Who this plant makes for', 'Top brand families by products, and the countries where they are sold', LEG.plant + LEG.retail + LEG.big + LEG.other + LEG.country)}
      <aside class="card side"><div class="h3">Brand families made here</div>${fbars}
        <div class="h3" style="margin-top:26px">Recalls linked to this plant ${d.recalls.length ? `<span class="n">${d.recalls.length}</span>` : ''}</div>${recalls}</aside>
    </div>
    <div class="shead" style="padding-top:40px"><div><div class="eyebrow"><i></i>Products made here</div><h2>${fmt(p.products)} products, one oval mark.</h2></div></div>
    ${prodGrid(d.products, '', false)}
    ${terminal(j.queries)}`);
  countUp(view);
  buildGraph($('#graph'), [{id:'p:'+p.code, label:p.code, kind:'plant', level:4}], famCounts, links, [], {imgs});
}

/* ---------- Cascades ---------- */
async function viewCascades(){
  setTab('cascades');
  loading('Looking for recall cascades');
  const j = await api('/api/cascades/top?limit=30');
  const cards = j.data.cascades.map(c => `
    <a class="card ccard" href="#/cascade/${encodeURIComponent(c.plant)}/${c.start}">
      <div class="top"><div class="ovrow">${picon('sm')}${oval(c.plant)}</div><div class="when">${fdate(c.start)}<br>to ${fdate(c.end)}</div></div>
      <div class="nums" style="display:flex;gap:22px"><div class="mini" style="color:var(--red)"><b>${fmt(c.brands)}</b><span>brands recalled</span></div><div class="mini"><b>${fmt(c.notices)}</b><span>notices</span></div><div class="mini"><b>${fmt(c.days)}</b><span>days</span></div></div>
      <div class="chips">${(c.sample_brands||[]).slice(0,6).map(b => chip(cap(b))).join('')}</div>
    </a>`).join('');
  view.innerHTML = wrap(`<div class="shead"><div><div class="eyebrow"><i style="background:var(--red);box-shadow:0 0 0 4px var(--red-a)"></i>Cascades</div><h2>Replay a real recall cascade.</h2>
      <p>When a plant has a problem, the notices come one brand at a time. These are RappelConso notices from the same plant, published at most 14 days apart, ranked by the number of brands recalled. Open one and press play.</p></div></div>
    <div class="grid g3">${cards}</div>${terminal(j.queries)}`);
}

let playTimer = null;
const stopPlay = () => { if(playTimer){ clearInterval(playTimer); playTimer = null; } };
const ICON_PLAY = '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M8 5.5v13a1 1 0 0 0 1.5.86l10.5-6.5a1 1 0 0 0 0-1.72L9.5 4.64A1 1 0 0 0 8 5.5z"/></svg>';
const ICON_PAUSE = '<svg viewBox="0 0 24 24" fill="currentColor"><rect x="6" y="5" width="4" height="14" rx="1"/><rect x="14" y="5" width="4" height="14" rx="1"/></svg>';
const ICON_REPLAY = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M4 12a8 8 0 1 0 2.5-5.8M4 4v5h5"/></svg>';

async function viewCascade(code, start){
  setTab('cascades');
  stopPlay();
  loading('Rebuilding day 0');
  let j;
  try{ j = await api('/api/cascade/'+encodeURIComponent(code)+(start ? '?start='+encodeURIComponent(start) : '')); }catch(e){ view.innerHTML = wrap('<a class="back" href="#/cascades">← All cascades</a><div class="empty">No cascade for this plant. Pick one from the Cascades list.</div>'); return; }
  const d = j.data, p = d.plant, tl = d.timeline;
  const keyToName = {}; d.families.forEach(f => keyToName[f.key] = f.name);
  const famCounts = {}; d.families.forEach(f => famCounts[f.name] = f.products);
  const recalledNames = new Set(), ghosts = new Set(), imgs = {};
  tl.forEach(t => t.families.forEach(f => {
    recalledNames.add(f.name);
    if(!f.in_graph){ ghosts.add(f.name); famCounts[f.name] = famCounts[f.name] || 0.5; }
    const pr = (t.products||[]).find(x => x.image); if(pr && !imgs[f.name]) imgs[f.name] = pr.image;
  }));
  const links = d.links.filter(l => keyToName[l.family]).map(l => ({family:keyToName[l.family], country:l.country, products:l.products}));
  const maxDay = tl.length ? tl[tl.length-1].day : 0;
  const knownRecalled = [...recalledNames].filter(n => !ghosts.has(n)).length;
  const d0 = tl.length ? new Date(String(tl[0].date).slice(0,10)+'T00:00:00Z') : new Date();
  const dayDate = k => { const x = new Date(d0.getTime() + k*86400000); return `${x.getUTCDate()} ${MONTHS[x.getUTCMonth()]} ${x.getUTCFullYear()}`; };
  const perDay = Array.from({length:maxDay+1}, (_,k) => tl.filter(t => t.day === k).length);
  const days = perDay.map((n,k) => { const x = new Date(d0.getTime() + k*86400000);
    return `<div class="fday ${n ? 'has' : ''}" data-d="${k}" title="Day ${k}: ${n} notice${n===1?'':'s'}">${n > 1 ? `<span class="cnt">${n}</span>` : ''}<div class="dots">${Array.from({length:Math.min(n,8)}, () => '<i></i>').join('')}</div><span class="dn">D${k}</span><span class="dd">${String(x.getUTCDate()).padStart(2,'0')}/${String(x.getUTCMonth()+1).padStart(2,'0')}</span></div>`; }).join('');
  view.innerHTML = wrap(`<a class="back" href="#/cascades">← All cascades</a>
    <div class="phead"><div class="ovrow">${picon('lg')}${oval(p.code, 'lg blue', '#/plant/'+encodeURIComponent(p.code))}</div><div class="k"><div class="eyebrow"><i style="background:var(--red);box-shadow:0 0 0 4px var(--red-a)"></i>Recall cascade · ${fmt(tl.length)} notices · ${fmt(recalledNames.size)} brands · ${fmt(maxDay)} days</div>
      <h1 class="dz">On day 0 the graph already pointed at <em>these brands.</em></h1>
      <p class="dzp"><b>${knownRecalled} of ${recalledNames.size}</b> brands recalled between ${fdate(tl[0] && tl[0].date)} and ${fdate(tl.length && tl[tl.length-1].date)} were already linked to ${esc(p.code)} in Open Food Facts before the first notice. Same plant does not mean affected; a plant code can also be a repacking site.</p></div></div>
    <div class="split" style="margin-top:18px">
      <div>
        ${netCard('The plant and its brand families', `${fmt(p.families)} brand families in Open Food Facts. Recalled brands turn red, day by day`, LEG.plant + LEG.sofar + LEG.retail + LEG.big + LEG.other, 430)}
        <section class="card frise">
          <div class="frise-head">
            <button class="play" id="play" type="button" aria-label="Play">${ICON_PLAY}</button>
            <div class="fdate"><b id="fdate">${dayDate(0)}</b><span id="fday">Day 0 · before the first notice</span></div>
            <div class="fred"><div class="mini red"><b id="fbrands">0</b><span>brands red</span></div><div class="mini"><b id="fnotices">0</b><span>of ${tl.length} notices</span></div></div>
          </div>
          <div class="track-days" style="grid-template-columns:repeat(${maxDay+1},minmax(0,1fr))">${days}</div>
          <div class="fprog"><i id="fprog"></i></div>
        </section>
      </div>
      <aside class="card side" id="notices"><div class="h3">RappelConso notices, in order <span class="n">${tl.length}</span></div>
        ${tl.map((t,i) => `<div class="notice" data-i="${i}"><div class="d"><b>Day ${t.day}</b> · ${fdate(t.date)}</div><a class="t" href="#/recall/${encodeURIComponent(t.id)}">${esc(t.title)}</a><div class="chips">${t.families.map(f => chip(f.name, 'red') + (f.in_graph ? '' : '<span class="chip plain">not in Open Food Facts</span>')).join('')}</div></div>`).join('')}
      </aside>
    </div>
    ${terminal(j.queries)}`);
  buildGraph($('#graph'), [{id:'p:'+p.code, label:p.code, kind:'plant', level:4}], famCounts, links, [], {keep: recalledNames, ghosts, max: 30, imgs});
  let cur = -1, prevHit = new Set();
  function show(s, animate){
    cur = s;
    const hit = new Set(); let nn = 0;
    tl.forEach(t => { if(t.day <= s){ nn++; t.families.forEach(f => hit.add(f.name)); } });
    const fresh = [];
    cy.batch(() => {
      cy.nodes('[kind="family"]').forEach(n => {
        const name = n.data('label'), on = hit.has(name);
        n.toggleClass('hit', on);
        if(ghosts.has(name)) n.toggleClass('ghost', !on);
        n.connectedEdges('[kind="pf"]').toggleClass('hit', on);
        if(on && !prevHit.has(name)) fresh.push(n);
      });
    });
    if(animate) fresh.forEach(pulse);
    prevHit = hit;
    $$('.notice').forEach((el,i) => { const on = tl[i].day <= s; if(animate && on && !el.classList.contains('on')) el.classList.add('flash'); el.classList.toggle('on', on); });
    $$('.fday').forEach(el => { const k = +el.dataset.d; el.classList.toggle('past', k <= s && perDay[k] > 0); el.classList.toggle('cur', k === s); });
    $('#fdate').textContent = dayDate(Math.max(0, s));
    $('#fday').textContent = s < 0 ? 'Day 0 · before the first notice' : `Day ${s}${perDay[s] ? ` · ${perDay[s]} new notice${perDay[s]>1?'s':''}` : ' · no new notice'}`;
    $('#fbrands').textContent = hit.size; $('#fnotices').textContent = nn;
    $('#fprog').style.width = (s < 0 ? 0 : 100 * (s + 1) / (maxDay + 1)) + '%';
    if(animate){
      const firstNew = $$('.notice').find((el,i) => tl[i].day === s), panel = $('#notices');
      if(firstNew && panel && getComputedStyle(panel).overflowY === 'auto') panel.scrollTo({top: Math.max(0, firstNew.offsetTop - panel.offsetTop - 50), behavior:'smooth'});
    }
  }
  const btn = $('#play');
  const setBtn = (icon, label) => { btn.innerHTML = icon; btn.setAttribute('aria-label', label); };
  const stepMs = Math.max(320, Math.min(900, Math.round(7000 / (maxDay + 2))));
  btn.addEventListener('click', () => {
    if(playTimer){ stopPlay(); setBtn(ICON_PLAY, 'Play'); return; }
    if(cur >= maxDay) show(-1, false);
    setBtn(ICON_PAUSE, 'Pause');
    const tick = () => {
      show(cur + 1, true);
      if(cur >= maxDay){ stopPlay(); setBtn(ICON_REPLAY, 'Replay'); }
    };
    tick();
    if(playTimer === null && cur < maxDay) playTimer = setInterval(tick, stepMs);
  });
  $$('.fday').forEach(el => el.addEventListener('click', () => { stopPlay(); setBtn(ICON_PLAY, 'Play'); show(+el.dataset.d, true); }));
  show(-1, false);
}

/* ---------- search ---------- */
async function viewSearch(q){
  setTab('');
  $('#q').value = q;
  loading('Searching the graph');
  const j = await api('/api/search?q='+encodeURIComponent(q));
  const d = j.data;
  const plants = d.plants.map(p => `<a class="card srow" href="#/plant/${encodeURIComponent(p.plant)}"><div class="ovrow">${picon('sm')}${oval(p.plant)}</div><div style="padding-left:70px"><div class="nm">${esc(cap(p.kind))} plant · ${esc(country(p.country))}</div><div class="sub">${fmt(p.families)} brand families · ${fmt(p.countries)} countries · ${fmt(p.products)} products</div></div><div></div></a>`).join('');
  const brands = d.brands.map(b => `<a class="card srow" href="#/plant/${encodeURIComponent(b.plant)}"><div class="ovrow">${picon('sm')}${oval(b.plant)}</div><div style="padding-left:70px"><div class="nm">${chip(b.family)} ${fmt(b.products)} products made here</div><div class="sub">${esc(country(b.country))} · ${fmt(b.plant_families)} brand families in this plant</div></div><div></div></a>`).join('');
  const prods = d.products.map(p => `<a class="card srow" href="#/plant/${encodeURIComponent(p.plant)}"><div class="thumb">${pimg(p.image)}</div><div><div class="nm">${esc(cap(p.name))}</div><div class="sub">${(p.brands||[]).map(esc).join(', ')}</div></div><div class="mono" style="font-size:12.5px;color:var(--muted)">${esc(p.plant)}</div></a>`).join('');
  const none = !plants && !brands && !prods;
  view.innerHTML = wrap(`<div class="shead"><div><div class="eyebrow"><i></i>Search</div><h2>Results for “${esc(q)}”</h2><p>Every result leads to the plant that made it.</p></div></div>
    ${plants ? `<div class="sgroup"><div class="h3">Plants</div><div class="grid" style="gap:10px">${plants}</div></div>` : ''}
    ${brands ? `<div class="sgroup"><div class="h3">Brands and the plants that make them</div><div class="grid" style="gap:10px">${brands}</div></div>` : ''}
    ${prods ? `<div class="sgroup"><div class="h3">Products</div><div class="grid g2" style="gap:10px">${prods}</div></div>` : ''}
    ${none ? '<div class="empty">Nothing found. Try a brand (aldi), a product (camembert) or a plant code (FR 56.081.001 CE).</div>' : ''}
    ${terminal(j.queries)}`);
}

/* ---------- router ---------- */
async function route(){
  const h = decodeURIComponent(location.hash.replace(/^#\/?/, ''));
  try{
    if(!h.startsWith('search/')) $('#q').value = '';
    if(h.startsWith('plant/')) return await viewPlant(h.slice(6));
    if(h.startsWith('recall/')) return await viewRecall(h.slice(7));
    if(h.startsWith('search/')) return await viewSearch(h.slice(7));
    if(h.startsWith('plants')) return await viewPlants();
    if(h.startsWith('cascades')) return await viewCascades();
    if(h.startsWith('cascade/')){ const [c, st] = h.slice(8).split('/'); return await viewCascade(c, st || ''); }
    return await viewRecalls();
  }catch(e){
    console.error(e);
    view.innerHTML = wrap(`<div class="empty">The graph did not answer (${esc(e.message)}). Reload the page to try again.</div>`);
  }
}
$('#searchform').addEventListener('submit', e => { e.preventDefault(); const q = $('#q').value.trim(); if(q.length > 1) location.hash = '#/search/'+encodeURIComponent(q); });
window.addEventListener('hashchange', () => { stopPlay(); window.scrollTo(0,0); route(); });
function showCredit(){ try{ const c = HAS_LOGOS() && window.SPLogos.credit; const el = document.getElementById('logo-credit'); if(c && el){ el.textContent = c; el.hidden = false; } }catch(e){} }
/* brand logos load their JSON asynchronously: wait a moment before the first render, re-render if they arrive later */
let firstDone = false;
const ready = (window.SPLogos && window.SPLogos.ready) ? window.SPLogos.ready : null;
if(ready){
  Promise.race([ready, new Promise(r => setTimeout(r, 1200))]).then(() => { firstDone = true; showCredit(); route(); });
  ready.then(() => { if(!firstDone || !HAS_LOGOS()) return; showCredit(); if(!playTimer) route(); });
}else{ firstDone = true; route(); }
})();
