/* Same Plant v2 front end: vanilla JS + cytoscape.js. Routes: #/recalls #/recall/<id>[?asof=YYYY-MM-DD&country=<name>] #/why/<recall>/<product> #/plants #/plant/<code> #/cascades #/cascade/<plant>/<start> #/search/<q> (and legacy #plant/<code>). */
(function(){
const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
const view = $('#view');
const I = window.SPI18n;
const t = (k, v) => I.t(k, v);   /* plain text */
const T = (k, v) => I.h(k, v);   /* HTML-safe: template escaped (except *_html keys), variables escaped */
const fmt = n => I.num(n ?? 0);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const cap = s => { s = String(s ?? '').trim(); return s ? s[0].toUpperCase() + s.slice(1) : s; };
const REDUCED = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
const fdate = s => esc(I.date(s));
const isoDay = d => d.toISOString().slice(0,10);
/* a count with its label in the active language ("24 brand families"), escaped */
const cnt = (n, k) => esc(`${fmt(n)} ${t('lbl.' + k, {n: Number(n) || 0})}`);
const lbl = (n, k) => esc(t('lbl.' + k, {n: Number(n) || 0}));
/* RappelConso texts stay in French: a small source badge when the interface is in another language */
const srcFr = () => I.lang() === 'fr' ? '' : `<span class="sp-src" title="${T('lang.src_fr')}">FR</span>`;
const country = cc => I.country(cc);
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

/* logo bubble in a list row (plant page, brand families made here): the brand logo, or its initial */
const NOBRAND = /^(sans marque|no brand|ohne marke|sin marca|senza marchio|unbranded|geen merk|bez marki|sem marca)$/i;
const flogo = name => { if(NOBRAND.test(String(name || '').trim())) return '<span class="flogo ini none" aria-hidden="true"></span>';
  const u = logoUrl(name); const ini = esc((String(name || '?').trim()[0] || '?').toUpperCase());
  return u ? `<img class="flogo" src="${esc(u)}" alt="" loading="lazy" onerror="this.outerHTML='<span class=&quot;flogo ini&quot;>${ini}</span>'">` : `<span class="flogo ini" aria-hidden="true">${ini}</span>`; };

/* ---------- the oval health mark ---------- */
const SUFFIX = {FR:'CE',IT:'CE',ES:'CE',PT:'CE',BE:'CE',LU:'CE',RO:'CE',GR:'EK',DE:'EG',AT:'EG',NL:'EG',DK:'EF',SE:'EG',PL:'WE',CZ:'ES',SK:'ES',GB:'EC',IE:'EC',CH:'EC'};
function ovalParts(code){
  const parts = String(code||'').split('-'); const cc = (parts[0]||'').toUpperCase();
  return {cc, n: parts.slice(1).join('.') || code, s: SUFFIX[cc] || 'EC'};
}
function oval(code, cls, href){
  const o = ovalParts(code); const tag = href ? 'a' : 'span';
  return `<${tag} class="oval ${cls||''}" ${href ? `href="${href}"` : ''} title="${T('mark.title', {code})}"><span class="o-cc">${esc(o.cc)}</span><span class="o-n">${esc(o.n)}</span><span class="o-s">${esc(o.s)}</span></${tag}>`;
}

/* ---------- plant (factory) icon, from assets/icon-plant.svg, inlined so it can take any colour ---------- */
const PLANT_PATHS = '<path d="M2 21h20"/><path d="M3 21V11l5 3.2V11l5 3.2V11l5 3.2V4.5a.5.5 0 0 1 .5-.5h2a.5.5 0 0 1 .5.5V21"/><path d="M7 17.5h1.5M11 17.5h1.5M15 17.5h1.5"/>';
const RECALL_PATHS = '<path d="M10.3 3.9L2.4 17.6a2 2 0 0 0 1.7 3h15.8a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/><path d="M12 9v4.5"/><path d="M12 17h.01"/>';
const svgIcon = (paths, sw) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${sw||1.75}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths}</svg>`;
const picon = cls => `<span class="picon ${cls||''}" title="${T('plant.word')}">${svgIcon(PLANT_PATHS, 1.9)}</span>`;
const dataSvg = (paths, color, sw) => 'data:image/svg+xml;utf8,' + encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" viewBox="0 0 24 24" fill="none" stroke="${color}" stroke-width="${sw}" stroke-linecap="round" stroke-linejoin="round">${paths}</svg>`);
const PLANT_IMG = dataSvg(PLANT_PATHS, '#2F4A35', 1.9);
const RECALL_IMG = dataSvg(RECALL_PATHS, '#FFFFFF', 2);

/* ---------- images with an elegant fallback ---------- */
const PH = '<div class="ph"><svg viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><path d="M14 15h20l2 6v19a3 3 0 0 1-3 3H15a3 3 0 0 1-3-3V21z"/><path d="M12 21h24"/><path d="M17 9h14v6H17z"/><ellipse cx="24" cy="31" rx="6.5" ry="4"/></svg></div>';
window.spFail = el => { el.outerHTML = PH; };
const pimg = src => src ? `<img src="${esc(src)}" loading="lazy" alt="" onerror="spFail(this)">` : PH;

/* ---------- food scores from Open Food Facts: our own compact pills (not the official logos). No data, no badge ---------- */
const NS_G = ['a','b','c','d','e'], NOVA_G = ['1','2','3','4'], GS_G = ['a+','a','b','c','d','e','f'];
const gsCls = g => g === 'a+' ? 'ap' : g;
const gradeOf = (v, list) => { const g = String(v ?? '').trim().toLowerCase(); return list.includes(g) ? g : ''; };
const LEAF = '<svg viewBox="0 0 16 16" aria-hidden="true"><path fill="currentColor" d="M14 2C7.4 2 2.8 4.9 2.8 10c0 1.2.3 2.2.9 3 1.1-3.5 3.7-5.6 6.4-6.9-2.3 1.8-4.2 4.1-5.2 7.3.7.4 1.6.6 2.5.6C12.6 14 14 9.3 14 2z"/></svg>';
function scoreBadges(p){
  if(!p) return '';
  const out = [], ns = gradeOf(p.nutriscore, NS_G), nv = gradeOf(p.nova, NOVA_G), gs = gradeOf(p.greenscore, GS_G);
  const pill = (cls, title, inner) => `<span class="sc ${cls}" role="img" title="${title}" aria-label="${title}">${inner}</span>`;
  if(ns) out.push(pill('ns', T('score.ns_title', {g: ns.toUpperCase()}), `<span class="k">${T('score.ns_short')}</span><b class="sq ns-${ns}">${ns.toUpperCase()}</b>`));
  if(nv) out.push(pill('nova', T('score.nova_title', {g: nv}), `<span class="k">${T('score.nova_name')}</span><b class="sq">${nv}</b><span class="mtr">${NOVA_G.map(i => `<i${i <= nv ? ' class="on"' : ''}></i>`).join('')}</span>`));
  if(gs) out.push(pill('gs', T('score.gs_title', {g: gs.toUpperCase()}), `<span class="lf">${LEAF}</span><b class="sq gs-${gsCls(gs)}">${gs.toUpperCase()}</b>`));
  return out.length ? `<div class="scores">${out.join('')}</div>` : '';
}
/* one stacked bar per score over ALL the products of a plant; unknown last, in light grey */
function scoreDist(kind, list, total){
  if(!Array.isArray(list)) return '';
  const name = t('score.' + kind + '_name'), up = k => kind === 'nova' ? String(k) : String(k).toUpperCase();
  const known = kind === 'ns' ? NS_G : kind === 'nova' ? NOVA_G : GS_G;
  const seg = list.filter(x => x && known.includes(String(x.k)) && Number(x.n) > 0).map(x => ({k: String(x.k), n: Number(x.n)}));
  const graded = seg.reduce((a, x) => a + x.n, 0);
  if(!graded) return '';
  const unk = Number((list.find(x => x && x.k === 'unknown') || {}).n) || 0;
  const tot = Math.max(Number(total) || 0, graded + unk);
  const top = seg.reduce((a, x) => x.n > a.n ? x : a, seg[0]);
  const line = top.n / graded >= 0.6 ? T('score.dominant', {k: top.n, n: graded, score: `${name} ${up(top.k)}`}) : T('score.known', {k: graded, n: tot});
  const cls = k => kind === 'ns' ? 'ns-' + k : kind === 'gs' ? 'gs-' + gsCls(k) : 'nv-' + k;
  const bars = seg.map(x => { const w = 100 * x.n / tot, tt = T('score.seg', {n: x.n, grade: `${name} ${up(x.k)}`});
      return `<i class="${cls(x.k)}" style="width:${w.toFixed(2)}%" title="${tt}">${w >= 6 ? esc(up(x.k)) : ''}</i>`; }).join('')
    + (unk ? `<i class="unk" style="width:${(100 * unk / tot).toFixed(2)}%" title="${T('score.seg_unknown', {n: unk})}"></i>` : '');
  const aria = seg.map(x => `${up(x.k)} ${x.n}`).join(', ') + (unk ? `, ? ${unk}` : '');
  return `<div class="dist"><div class="dh"><span class="dn">${esc(name)}</span><span class="dc">${line}</span></div><div class="dbar" role="img" aria-label="${esc(name)}: ${esc(aria)}">${bars}</div></div>`;
}

/* ---------- allergens (the 14 EU label allergens, as Open Food Facts tags them) ---------- */
const algName = k => { k = String(k ?? '').replace(/^en:/, ''); return I.has('alg.' + k) ? t('alg.' + k) : cap(k.replace(/-/g, ' ')); };
/* kind: c = contains (solid), t = may contain (dashed), u = undeclared in a recall (terracotta) */
const algChip = (k, kind) => `<span class="alg ${kind || ''}"${kind === 'c' || kind === 't' ? ` title="${T(kind === 'c' ? 'alg.contains' : 'alg.traces')}"` : ''}>${esc(algName(k))}</span>`;
const algLegend = () => `<div class="alg-leg"><span><i class="dc"></i>${T('alg.contains')}</span><span><i class="dt"></i>${T('alg.traces')}</span></div>`;
const algList = v => Array.isArray(v) ? v.filter(Boolean) : [];

/* plant page: score bars + allergen chips with counts; each block hidden without data */
function plantScores(sc){
  if(!sc || typeof sc !== 'object') return '';
  const dists = [['ns', sc.nutriscore], ['nova', sc.nova], ['gs', sc.greenscore]].map(([k, l]) => scoreDist(k, l, sc.products)).join('');
  const al = sc.allergens || {}, withInfo = Number(al.with_info) || 0;
  const tot = a => (Number(a.contains) || 0) + (Number(a.traces) || 0);
  const list = algList(al.list).filter(a => a.k && tot(a) > 0).sort((a, b) => tot(b) - tot(a));
  const scores = dists ? `<section class="card psc">
      <h3 class="psc-h">${T('score.h')}</h3><p class="psc-s">${T('score.sub')}</p>
      ${dists}
      <div class="alg-leg dleg"><span><i class="unk"></i>${T('score.no_score')}</span></div></section>` : '';
  const chips = list.map(a => { const c = Number(a.contains) || 0, tr = Number(a.traces) || 0;
    return `<span class="alg cnt" title="${T('alg.count_title', {name: algName(a.k), c, t: tr})}"><span>${esc(algName(a.k))}</span>${c ? `<b class="ac">${fmt(c)}</b>` : ''}${tr ? `<b class="at">${fmt(tr)}</b>` : ''}</span>`; }).join('');
  const allergens = withInfo > 0 && list.length ? `<section class="card psc">
      <h3 class="psc-h">${T('alg.plant_h')}</h3><p class="psc-s">${T('alg.plant_sub')}</p>
      <div class="chips algs">${chips}</div>
      <div class="alg-leg"><span><i class="bc"></i>${T('alg.contains')}</span><span><i class="bt"></i>${T('alg.traces')}</span></div>
      <p class="psc-note">${T('alg.plant_from', {n: withInfo})}</p></section>` : '';
  if(!scores && !allergens) return '';
  return `<div class="pscores${scores && allergens ? '' : ' one'}">${scores}${allergens}</div>`;
}

/* recall page, undeclared-allergen notice: the sister products that already list that allergen */
function allergenCard(ax, rid){
  if(!ax || typeof ax !== 'object') return '';
  const found = algList(ax.allergens);
  if(!found.length) return '';
  const info = Number(ax.sisters_with_info) || 0, k = Number(ax.sisters_handling) || 0;
  const prods = algList(ax.products).filter(p => p.code);
  const line = !info ? T('alg.r_noinfo') : !k ? T('alg.r_none', {n: info}) : T(found.length > 1 ? 'alg.r_multi_html' : 'alg.r_one_html', {n: k, total: info});
  const row = p => { const nm = p.name && String(p.name) !== String(p.code) ? cap(p.name) : t('product.unnamed');
    return `<a class="alg-row" href="#/why/${encodeURIComponent(rid)}/${encodeURIComponent(p.code)}"><span class="th">${pimg(p.image)}</span>
      <span class="tx"><span class="nm">${esc(nm)}</span>${algList(p.brands).length ? `<span class="br">${algList(p.brands).slice(0, 2).map(esc).join(', ')}</span>` : ''}
      <span class="chips">${algList(p.contains).map(a => algChip(a, 'c')).join('')}${algList(p.traces).map(a => algChip(a, 't')).join('')}</span></span></a>`; };
  const FIRST = 6, id = 'al' + Math.random().toString(36).slice(2, 7);
  if(prods.length > FIRST) setTimeout(() => { const b = document.querySelector(`[data-almore="${id}"]`); if(b) b.addEventListener('click', () => { const g = document.getElementById(id); if(g) g.innerHTML = prods.map(row).join(''); b.parentNode.remove(); }); });
  return `<section class="card algcard">
    <div class="alg-head">${ICON_LIST}<div>
      <div class="alg-t"><span>${T('alg.r_title', {n: found.length})}</span><span class="chips">${found.map(a => algChip(a, 'u')).join('')}</span></div>
      <p class="alg-p">${line}</p>
      <p class="alg-note">${T('alg.r_note')}</p></div></div>
    ${prods.length ? `${algLegend()}<div class="alg-list" id="${id}">${prods.slice(0, FIRST).map(row).join('')}</div>
      ${prods.length > FIRST ? `<div class="more"><button class="btn sm" type="button" data-almore="${id}">${T('list.all_products', {n: prods.length})}</button></div>` : ''}` : ''}
  </section>`;
}

/* why page: what the other products of the plant list, and whether this pack mentions it */
function whyAllergens(pa, p){
  if(!pa || typeof pa !== 'object') return '';
  const list = algList(pa.list).filter(a => a.k).sort((a, b) => (Number(b.products) || 0) - (Number(a.products) || 0));
  const others = Number(pa.others_with_info) || 0, mine = !!pa.product_has_info;
  const named = x => String(x ?? '').trim() && !/^\d{6,}$/.test(String(x).trim());   /* Open Food Facts sometimes names a product by its barcode */
  if(!list.length && !others) return '';
  const contains = algList(p.allergens), traces = algList(p.traces);
  const pack = !mine ? `<p class="fnote">${T('alg.w_noinfo')}</p>`
    : `<div class="wpack"><span class="wpk">${T('alg.w_pack')}</span>${contains.length || traces.length ? `<span class="chips">${contains.map(a => algChip(a, 'c')).join('')}${traces.map(a => algChip(a, 't')).join('')}</span>` : `<span class="wpn">${T('alg.w_pack_none')}</span>`}</div>`;
  const rows = list.map(a => `<li class="pa">
      <div class="pa-top">${algChip(a.k)}<span class="pa-n">${T('alg.w_others', {n: Number(a.products) || 0})}</span>${mine && a.on_pack === false ? `<span class="pa-flag" title="${T('alg.w_not_on_pack_title')}">${T('alg.w_not_on_pack')}</span>` : ''}</div>
      ${algList(a.examples).filter(named).length ? `<div class="pa-ex">${algList(a.examples).filter(named).slice(0, 3).map(x => esc(cap(x))).join(' · ')}</div>` : ''}</li>`).join('');
  return `<section class="card walg">
    <h3 class="psc-h">${T('alg.w_h')}</h3>
    ${others ? `<p class="psc-s">${T('alg.w_sub', {n: others})}</p>` : ''}
    ${pack}
    ${list.length ? `<ul class="pa-list">${rows}</ul>` : `<p class="empty">${T('alg.w_none')}</p>`}
  </section>`;
}

/* home: the allergen backtest. Optional route: no data (older API, static copy) = no section */
let btP = null;
const backtest = () => btP || (btP = api('/api/allergens/backtest').then(j => j && j.data && Number(j.data.tested) > 0 ? j : null).catch(() => null));
function btSection(j){
  const d = j.data, tested = Number(d.tested), hits = Number(d.hits) || 0;
  const share = hits / tested, base = d.baseline != null ? Number(d.baseline) : null;   /* from the counts, so the bar says 79% like 58 of 73 */
  const pct = x => I.num(x, {style: 'percent', maximumFractionDigits: 0});
  const bar = (cls, label, v) => `<div class="bt-bar ${cls}"><span class="l">${label}</span><span class="tr"><i style="width:${Math.max(1, Math.min(100, 100 * v)).toFixed(1)}%"></i></span><b>${esc(pct(v))}</b></div>`;
  const ex = algList(d.examples).filter(e => e.id).slice(0, 3);
  return `<div class="shead"><div><div class="eyebrow"><i></i>${T('bt.eyebrow')}</div><h2>${T('bt.title')}</h2><p>${T('bt.intro')}</p></div></div>
    <section class="card btcard">
      <div class="bt-main">
        <p class="bt-lead">${T('bt.lead_html', {k: hits, n: tested, base: base != null ? pct(base) : '?'})}</p>
        <div class="bt-bars">${bar('same', T('bt.same'), share)}${base != null ? bar('rnd', T('bt.random'), base) : ''}</div>
        <p class="fnote">${T('bt.caveat')}</p>
      </div>
      ${ex.length ? `<div class="bt-ex"><div class="h3">${T('bt.examples_h')}${srcFr()}</div>${ex.map(e => `<a class="list-item" href="#/recall/${encodeURIComponent(e.id)}">
        <div class="d">${fdate(e.date)}${e.plant ? ` · ${esc(e.plant)}` : ''}</div>
        ${algList(e.allergens).length ? `<div class="chips">${algList(e.allergens).map(a => algChip(a, 'u')).join('')}</div>` : ''}
        ${e.reason ? `<div class="r" lang="fr">${esc(cap(e.reason))}${String(e.reason).length >= 160 ? '…' : ''}</div>` : ''}</a>`).join('')}</div>` : ''}
    </section>${terminal(j.queries)}`;
}

/* home: connect your own AI to the graph (public read-only MCP endpoint of the contest VM). Empty URL = no section. */
const MCP_URL = (window.SAME_PLANT_MCP_URL !== undefined) ? window.SAME_PLANT_MCP_URL : 'https://f932c460-880c-4579-b63a-57c8745766cf.pub.instances.scw.cloud/mcp';
function mcpSection(){
  if(!MCP_URL) return '';
  const u = esc(MCP_URL);
  const snip = (label, code) => `<div class="mcp-snip"><div class="mcp-l">${label}</div><pre><code>${code}</code></pre></div>`;
  return `<div class="shead"><div><div class="eyebrow"><i></i>${T('mcp.eyebrow')}</div><h2>${T('mcp.title')}</h2><p>${T('mcp.intro')}</p></div></div>
    <section class="card mcpcard">
      <div class="mcp-main">
        <div class="mcp-l">${T('mcp.url_label')}</div>
        <div class="mcp-url"><code id="mcpurl">${u}</code><button class="btn" type="button" id="mcpcopy">${T('mcp.copy')}</button></div>
        <ul class="mcp-rules"><li>${T('mcp.rule_tools_html')}</li><li>${T('mcp.rule_limits')}</li><li>${T('mcp.rule_until')}</li></ul>
        <p class="mcp-try"><b>${T('mcp.try')}</b> <span>${T('mcp.q1')}</span></p>
      </div>
      <div class="mcp-side">
        ${snip(T('mcp.claude_code'), `claude mcp add --transport http same-plant ${u}`)}
        ${snip(T('mcp.claude_app'), esc(t('mcp.claude_app_steps')))}
        ${snip(T('mcp.other'), esc(JSON.stringify({mcpServers: {'same-plant': {url: MCP_URL}}}, null, 2)))}
        ${snip(T('mcp.local'), 'relate serve --database examples/morbier.rl --read-only --mcp stdio')}
      </div>
    </section>`;
}
function wireMcp(){
  const b = document.getElementById('mcpcopy'); if(!b) return;
  b.addEventListener('click', () => {
    const done = () => { b.textContent = t('mcp.copied'); setTimeout(() => { b.textContent = t('mcp.copy'); }, 1800); };
    try{ navigator.clipboard.writeText(MCP_URL).then(done, () => {}); }catch(e){ /* no clipboard: the URL stays selectable */ }
  });
}

/* ---------- api ---------- */
async function api(path){
  const r = await fetch(path);
  if(!r.ok) throw new Error(r.status + ' ' + path);
  return r.json();
}
let statsP = null;
const stats = () => statsP || (statsP = api('/api/stats').then(j => j.data.counts).catch(e => { statsP = null; throw e; }));

/* ---------- animated counters ---------- */
/* data-from (optional): start from the previous value, e.g. when a filter changes the figures */
function countUp(root){
  (root || document).querySelectorAll('[data-count]').forEach(el => {
    const to = +el.dataset.count || 0, has = el.dataset.from != null, from = has ? (+el.dataset.from || 0) : 0;
    if(REDUCED || from === to || (!has && to < 4)){ el.textContent = fmt(to); return; }
    const t0 = performance.now(), dur = has ? 700 : 1300;
    const step = t => { const k = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - k, 4); el.textContent = fmt(Math.round(from + (to - from) * e)); if(k < 1) requestAnimationFrame(step); };
    el.textContent = fmt(from); requestAnimationFrame(step);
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
    return `<span class="cm">// ${T('term.query_of', {i: i+1, n: queries.length})}</span>\n` + params + hl(q.cypher) + `\n<span class="cm">// </span><span class="tm">${T('term.rows', {n: q.rows || 0, ms: I.num(q.ms || 0, {maximumFractionDigits: 2})})}</span>`;
  }).join('\n\n');
  return `<details class="term"><summary><span class="lights"><i></i><i></i><i></i></span><span class="chev">▸</span><span class="lbl">${T('term.title')}</span><span>${T('term.queries', {n: queries.length})}</span><span class="ms">${total < 10 ? I.num(total, {minimumFractionDigits: 1, maximumFractionDigits: 1}) : fmt(Math.round(total))} ms</span></summary><pre>${body}</pre></details>`;
}

/* ---------- the network (cytoscape) ---------- */
let cy = null;
const MODES = [['nodes','net.nodes','<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="3"/><circle cx="5" cy="6" r="2"/><circle cx="19" cy="6" r="2"/><circle cx="6" cy="19" r="2"/><circle cx="18" cy="18" r="2"/><path d="m7 7 3 3m4 0 3-3m-3 7 3 3m-7-3-3 3"/></svg>'],
  ['photos','net.photos','<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="16" rx="3"/><circle cx="9" cy="10" r="2"/><path d="m21 16-5-5-9 9"/></svg>'],
  ['brands','net.brands','<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 12V4h8l10 10-8 8z"/><circle cx="7.5" cy="8.5" r="1.5"/></svg>']];
let netMode = store.get('sp-netmode'); if(!MODES.some(m => m[0] === netMode)) netMode = 'nodes';

function netCard(title, sub, legend, height){
  return `<section class="card net"><div class="net-head"><div class="t">${title}<small>${sub}</small></div>
    <div class="seg" role="group" aria-label="${T('net.aria')}">${MODES.map(m => `<button type="button" data-mode="${m[0]}" class="${m[0]===netMode?'on':''}" aria-pressed="${m[0]===netMode}">${m[2]}${m[0]==='brands' && HAS_LOGOS() ? T('net.logos') : T(m[1])}</button>`).join('')}</div></div>
    <div class="graph" id="graph" ${height ? `style="height:${height}px"` : ''}></div>
    <div class="legend">${legend}</div></section>`;
}
const LEG = {   /* getters: the legend follows the active language */
  get plant(){ return `<span>${picon('xs')}${T('leg.plant')}</span>`; },
  get retail(){ return `<span><i class="dot" style="background:var(--sp-orange)"></i>${T('leg.retail')}</span>`; },
  get big(){ return `<span><i class="dot" style="background:var(--sp-blue)"></i>${T('leg.big')}</span>`; },
  get other(){ return `<span><i class="dot" style="background:var(--sp-slate)"></i>${T('leg.other')}</span>`; },
  get country(){ return `<span><i class="dot" style="background:#fff;border:2px solid var(--sp-slate)"></i>${T('leg.country')}</span>`; },
  get recall(){ return `<span><i class="dot" style="background:var(--red);border-radius:3px"></i>${T('leg.recall')}</span>`; },
  get red(){ return `<span><i class="dot" style="background:var(--red);box-shadow:0 0 0 3px var(--red-a)"></i>${T('leg.red')}</span>`; },
  get before(){ return `<span><i class="dot" style="background:var(--red);box-shadow:0 0 0 3px var(--red-a)"></i>${T('leg.before')}</span>`; },
  get later(){ return `<span><i class="dot" style="background:var(--sp-recall-soft);border:2px dashed var(--sp-recall)"></i>${T('leg.later')}</span>`; },
  get check(){ return `<span><i class="dot" style="background:var(--sp-slate-soft);border:2px solid var(--sp-slate)"></i>${T('leg.check')}</span>`; },
  get sofar(){ return `<span><i class="dot" style="background:var(--red);box-shadow:0 0 0 3px var(--red-a)"></i>${T('leg.sofar')}</span>`; }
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
  /* recalled later by their own notice: light terracotta, dashed outline (after the photo and tag rules, so it wins) */
  {selector:'node.later', style:{'background-color':'#F4E2DC','border-width':3,'border-style':'dashed','border-color':'#C9654C','color':'#8E3B28','font-weight':800,'z-index':15}},
  {selector:'node.photo.later', style:{'background-color':'#FFFFFF','border-width':4}},
  {selector:'node.tag.later', style:{'background-color':'#F4E2DC','color':'#8E3B28','border-width':2.5}},
  {selector:'node.tag[logo].later', style:{'background-color':'#FFFFFF','border-width':4}},
  {selector:'edge.later', style:{'line-color':'#C9654C','width':1.8,'opacity':.5,'z-index':9}},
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

/* sister-product status, set by markSiblings: before | later | check, or "own" for an older answer without dates */
const sibSt = p => p._st || ((p.own_recalls||[]).length ? 'own' : 'check');
function status(p, mode){
  if(mode === 'self') return `<span class="st self">${T('status.self')}</span>`;
  const st = sibSt(p), day = p._ref && p._ref.date ? `<span class="d">${fdate(p._ref.date)}</span>` : '';
  if(st === 'later' && p._days != null) return `<span class="st later"><span class="l">${T('status.later', {n: p._days})}</span> ${day}</span>`;
  if(st !== 'check') return `<span class="st red"><span class="l">${T('status.red')}</span> ${day}</span>`;
  return `<span class="st grey">${T('status.check')}</span>`;
}
const ICON_ARROW = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14m-6-6 6 6-6 6"/></svg>';
function pcard(p, mode, showPlant){
  const st = mode === 'sib' ? sibSt(p) : '';
  const red = st === 'before' || st === 'own', later = st === 'later';
  const brands = (p.brands||[]).slice(0,2);
  const where = (p.countries || p.sold_in || []);
  const url = (p._ref && p._ref.url) || (p.own_urls||[])[0];
  const read = (red || later) && url ? `<a class="lnk" href="${esc(url)}" target="_blank" rel="noopener">${T('product.read_notice')}&nbsp;↗</a>` : '';
  const why = mode === 'sib' && p._rid && p.code ? `<a class="why" href="#/why/${encodeURIComponent(p._rid)}/${encodeURIComponent(p.code)}">${T('product.why')}${ICON_ARROW}</a>` : '';
  return `<article class="card pcard ${mode==='self'?'self':(red?'red':later?'later':'')}">
    <div class="ph-wrap">${pimg(p.image)}${mode ? status(p, mode) : ''}</div>
    <div class="body"><div class="nm">${esc(cap(p.name) || t('product.unnamed'))}</div>
      <div class="chips">${brands.length ? brands.map(b => chip(b)).join('') : `<span class="chip">${T('brand.none')}</span>`}</div>
      ${scoreBadges(p)}
      <div class="where">${where.slice(0,3).map(c => esc(country(c))).join(', ')}${where.length > 3 ? ` +${where.length-3}` : ''}${showPlant && p.plant ? ` · <span class="mono">${esc(p.plant)}</span>` : ''}</div>
      ${read || why ? `<div class="acts">${read}${why}</div>` : ''}
    </div></article>`;
}
/* total: how many exist when the list itself is capped (the "show all" button then says "200 of 1,149") */
function prodGrid(list, mode, showPlant, first, total){
  first = first || 16;
  const id = 'pg' + Math.random().toString(36).slice(2,7);
  const html = `<div class="grid g4 prods" id="${id}">${list.slice(0, first).map(p => pcard(p, mode, showPlant)).join('')}</div>` +
    (list.length > first ? `<div class="more"><button class="btn" type="button" data-more="${id}">${total > list.length ? T('list.show_of', {n: list.length, total}) : T('list.all_products', {n: list.length})}</button></div>` : '');
  setTimeout(() => { const b = document.querySelector(`[data-more="${id}"]`); if(b) b.addEventListener('click', () => { $('#'+id).innerHTML = list.map(p => pcard(p, mode, showPlant)).join(''); b.parentNode.remove(); }); });
  return html;
}

/* ---------- hero + Recall check list ---------- */
/* the hero title is sized for the English line: longer translations step down a little */
const heroFit = () => { const n = t('hero.title_html').replace(/<[^>]*>|&shy;/g, '').length; return n > 41 ? 'long xlong' : n > 38 ? 'long' : ''; };
function hero(){
  return `<section class="hero"><div class="hero-grid">
    <div>
      <div class="eyebrow"><i></i>${T('hero.eyebrow')}</div>
      <h1 class="${heroFit()}">${T('hero.title_html')}</h1>
      <p class="lead">${T('hero.lead_html')}</p>
      <div class="ctas"><a class="btn primary" href="#/recall/17265">${T('hero.cta_recall')} <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M5 12h14m-6-6 6 6-6 6"/></svg></a><a class="btn" href="#/plants">${T('hero.cta_plants')}</a></div>
    </div>
    <div class="hero-art hero-video">
      <video controls playsinline preload="metadata" poster="/static/media/same-plant-demo-poster.jpg" aria-label="${T('hero.video')}"><source src="/static/media/same-plant-demo-web.mp4" type="video/mp4"></video>
    </div></div>
    <div class="counters" id="counters">
      <div class="counter"><b data-k="Product">${fmt(160710)}</b><span>${T('hero.c_products')}</span></div>
      <div class="counter"><b data-k="Plant">${fmt(18959)}</b><span>${T('hero.c_plants')}</span></div>
      <div class="counter"><b data-k="BrandFamily">${fmt(20118)}</b><span>${T('hero.c_families')}</span></div>
      <div class="counter"><b data-k="Country">${fmt(128)}</b><span>${T('hero.c_countries')}</span></div>
    </div></section>`;
}
function fillCounters(){
  stats().then(c => { $$('#counters [data-k]').forEach(b => { b.dataset.count = c[b.dataset.k] || 0; }); countUp($('#counters')); }).catch(e => console.warn(e));
}
function rcard(r){
  return `<a class="card rcard" href="#/recall/${encodeURIComponent(r.id)}">
    <div class="ph-wrap">${pimg(r.image)}</div>
    <div class="body"><div class="meta"><span class="mono">${fdate(r.date)}${srcFr()}</span><span class="mono pl">${(r.plants||[]).length ? picon('xs') : ''}${(r.plants||[]).slice(0,1).map(esc).join('')}</span></div>
      <div class="title" lang="fr">${esc(cap(r.title))}</div><div class="reason" lang="fr">${esc(cap(r.reason))}</div>
      <div class="stats3"><div class="mini pink"><b>${fmt(r.siblings)}</b><span>${lbl(r.siblings,'sisters')}</span></div><div class="mini"><b>${fmt(r.families)}</b><span>${lbl(r.families,'families')}</span></div><div class="mini"><b>${fmt(r.countries)}</b><span>${lbl(r.countries,'countries')}</span></div></div>
    </div></a>`;
}
async function viewRecalls(){
  setTab('recalls');
  loading(t('recalls.loading'));
  const j = await api('/api/recalls/top?limit=40');
  const all = j.data.recalls, feat = all.find(r => r.featured), rest = all.filter(r => r !== feat);
  const featured = feat ? `<a class="card featured" href="#/recall/${encodeURIComponent(feat.id)}">
      <div class="ph-wrap">${pimg(feat.image)}<span class="tag">${T('recalls.demo')}</span></div>
      <div class="body"><div class="eyebrow"><i style="background:var(--red);box-shadow:0 0 0 4px var(--red-a)"></i>RappelConso · ${fdate(feat.date)}${srcFr()}</div>
        <div class="title" lang="fr">${esc(cap(feat.title))}</div><div class="reason" lang="fr" style="color:var(--text-2)">${esc(cap(feat.reason))}</div>
        <div class="ovrow">${(feat.plants||[]).length ? picon('sm') : ''}${(feat.plants||[]).map(p => oval(p)).join(' ')}</div>
        <div class="stats3"><div class="mini pink"><b>${fmt(feat.siblings)}</b><span>${lbl(feat.siblings,'sisters')}</span></div><div class="mini"><b>${fmt(feat.families)}</b><span>${lbl(feat.families,'families')}</span></div><div class="mini"><b>${fmt(feat.countries)}</b><span>${lbl(feat.countries,'countries')}</span></div></div>
      </div></a>` : '';
  const SHOW = 9;
  view.innerHTML = wrap(`${hero()}
    <div class="shead"><div><div class="eyebrow"><i></i>${T('recalls.eyebrow')}</div><h2>${T('recalls.title')}</h2>
      <p>${T('recalls.intro')}</p></div></div>
    ${caution(T('caution.list_strong'), T('caution.list_rest'))}
    <div style="height:16px"></div>${featured}
    <div class="grid g3" id="rgrid">${rest.slice(0, SHOW).map(rcard).join('')}</div>
    ${rest.length > SHOW ? `<div class="more"><button class="btn" type="button" id="rmore">${T('list.all_recalls', {n: all.length})}</button></div>` : ''}
    ${terminal(j.queries)}
    <div id="bthome"></div>
    ${mcpSection()}`);
  fillCounters();
  wireMcp();
  backtest().then(bj => { const el = document.getElementById('bthome'); if(el && bj){ try{ el.innerHTML = btSection(bj); }catch(e){ console.warn(e); } } });
  const b = $('#rmore'); if(b) b.addEventListener('click', () => { $('#rgrid').innerHTML = rest.map(rcard).join(''); b.parentNode.remove(); });
}

/* ---------- Recall check: one recall ---------- */
/* Filters (no AI, plain Cypher parameters): #/recall/<id>?asof=YYYY-MM-DD&country=<name or code>.
   The unfiltered answer is kept per recall: it builds the hero, the country list and the fallback.
   An answer without "filters" (static copy, older API) cannot be filtered: the bar is disabled with a note, figures stay unfiltered. */
const recallBaseP = {};
const recallBase = id => recallBaseP[id] || (recallBaseP[id] = api('/api/recall/'+encodeURIComponent(id)).catch(e => { delete recallBaseP[id]; throw e; }));
const recallQs = {};      /* last filter query per recall, for the way back from a "why" page */
let recallBack = null;    /* {id, y, all}: where the reader was in the list before opening a "why" page */
let filtSeq = 0;
const NOFILT = {asof: '', country: ''};
const readFilters = qs => { const p = new URLSearchParams(qs || ''); const a = (p.get('asof') || '').trim(); return {asof: /^\d{4}-\d{2}-\d{2}$/.test(a) ? a : '', country: (p.get('country') || '').trim().slice(0, 60)}; };
const filtQs = f => { const p = new URLSearchParams(); if(f.asof) p.set('asof', f.asof); if(f.country) p.set('country', f.country); const s = p.toString(); return s ? '?' + s : ''; };
const filtOn = f => !!(f.asof || f.country);
const filtMatch = (d, f) => !!(d && d.filters && (d.filters.asof || '') === f.asof && (d.filters.country || '') === f.country);
const setRecallUrl = (id, f) => { try{ history.replaceState(history.state, '', location.pathname + location.search + '#/recall/' + encodeURIComponent(id) + filtQs(f)); }catch(e){ /* keep the URL */ } };
const dayNum = s => { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(s || '')); return m ? Date.UTC(+m[1], +m[2] - 1, +m[3]) / 864e5 : NaN; };
const dayDiff = (a, b) => Math.round(dayNum(b) - dayNum(a));
const addDays = (s, n) => isoDay(new Date((dayNum(s) + n) * 864e5));
const addMonth = s => { const [y, m, d] = String(s).slice(0, 10).split('-').map(Number); return isoDay(new Date(Date.UTC(y, m, Math.min(d, new Date(Date.UTC(y, m + 1, 0)).getUTCDate())))); };

/* status of each sister product against the recall date, and the notice that decides it */
function markSiblings(d, rid){
  const rdate = String(d.recall.date || '').slice(0, 10);
  d.siblings.forEach(s => {
    s._rid = rid; s._ref = null; s._days = null;
    const own = (s.own || []).filter(o => o && o.date).map(o => Object.assign({}, o, {date: String(o.date).slice(0, 10)})).sort((a, b) => a.date < b.date ? -1 : a.date > b.date ? 1 : 0);
    if(s.status === 'before'){ const b = own.filter(o => o.date <= rdate); s._st = 'before'; s._ref = b[b.length - 1] || null; }
    else if(s.status === 'later'){ s._st = 'later'; s._ref = own.find(o => o.date > rdate) || null; s._days = s._ref ? dayDiff(rdate, s._ref.date) : null; }
    else if(s.status === 'check') s._st = 'check';
    else s._st = (s.own_recalls || []).length ? 'own' : 'check';
  });
}
/* the big figures: sibling_totals covers ALL sister products (the list is capped at 200); without it, the old count on the list */
function recallCounts(d){
  const sib = d.siblings, tot = d.sibling_totals, shown = sib.length;
  if(tot && typeof tot.total === 'number'){
    const later = sib.filter(s => s._st === 'later');
    /* "within N days" only when every later product is in the list, so N is exact */
    const within = later.length && later.length === tot.later && later.every(s => s._days != null) ? Math.max(...later.map(s => s._days)) : null;
    return {v2: true, total: tot.total, before: tot.before || 0, later: tot.later || 0, check: tot.to_check != null ? tot.to_check : tot.total - (tot.with_own || 0), shown, within};
  }
  const red = sib.filter(s => (s.own_recalls || []).length).length;
  return {v2: false, total: shown, red, check: shown - red, shown, within: null};
}
function recallBigs(d, c, f, prev){
  const self = d.recalled.length || 1;
  const box = (cls, k, n, label, sub) => `<div class="card big ${cls}"><b data-count="${n}"${prev && prev[k] != null ? ` data-from="${prev[k]}"` : ''}>${fmt(n)}</b><span>${label}</span><small>${sub}</small></div>`;
  const selfBox = box('self', 'self', self, T('recall.big_self'), d.recalled.length ? T('recall.big_self_found', {n: d.recalled.length}) : T('recall.big_self_named'));
  if(!c.v2) return `<div class="bigs">${selfBox}${box('red', 'red', c.red, T('recall.big_red'), T('recall.big_red_sub'))}${box('grey', 'check', c.check, T('recall.big_check'), T('recall.big_check_sub'))}</div>`;
  return `<div class="bigs four">${selfBox}
    ${box('red', 'before', c.before, T('recall.big_red'), T('recall.big_before_sub', {date: I.raw(fdate(d.recall.date))}))}
    ${box('later', 'later', c.later, T('recall.big_later'), c.within != null ? T('recall.big_later_sub', {n: c.within}) : T('recall.big_later_sub_nodays'))}
    ${box('grey', 'check', c.check, T('recall.big_check'), f.asof ? T('recall.big_check_sub_asof', {date: I.raw(fdate(f.asof))}) : T('recall.big_check_sub'))}</div>`;
}
const ICON_LIST = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="5" y="4" width="14" height="17" rx="2.5"/><path d="M9 4.5V3.5h6v1"/><path d="m8.5 11 1.6 1.6L13 9.7M8.5 16.5h7"/></svg>';
function filterBar(r){
  const rd = String(r.date || '').slice(0, 10), today = isoDay(new Date());
  const presets = [[rd, 'filt.recall_day'], [addDays(rd, 7), 'filt.week'], [addMonth(rd), 'filt.month'], ['', 'filt.today']];
  return `<section class="card filt" id="filt" aria-busy="false">
    <div class="fg fg-date"><label class="fl" for="f-asof">${T('filt.asof')}</label>
      <input type="date" id="f-asof" min="${esc(rd)}" max="${today}" title="${T('filt.asof_title')}">
      <div class="fchips" role="group" aria-label="${T('filt.asof')}">${presets.map(([v, k]) => `<button type="button" class="fchip" data-asof="${esc(v)}" aria-pressed="false"${v && v >= today ? ' disabled' : ''}>${T(k)}</button>`).join('')}</div></div>
    <div class="fg fg-country"><label class="fl" for="f-country">${T('filt.country')}</label><select id="f-country"></select></div>
    <p class="fhint">${T('filt.hint_html')}</p>
    <p class="fnote" id="f-note" role="status" hidden>${T('filt.note')}</p>
  </section>`;
}
/* everything the filters change: figures, story line, graph, list and Cypher. Returns the figures, for the next animation */
function renderRecallDyn(box, j, f, id, prev, actx){
  const d = j.data;
  markSiblings(d, id);
  const c = recallCounts(d);
  const famCounts = {}, ownerOf = {}, links = [], imgs = {}, famRank = {};
  const RK = {before: 2, own: 2, later: 1, check: 0};
  d.siblings.forEach(s => {
    const fams = s.brands.length ? s.brands : [t('brand.none')];
    fams.forEach(fm => {
      famCounts[fm] = (famCounts[fm]||0) + 1;
      (ownerOf[fm] = ownerOf[fm] || new Set()).add('p:'+s.plant);
      if(!imgs[fm] && s.image) imgs[fm] = s.image;
      s.sold_in.forEach(cn => links.push({family:fm, country:country(cn), products:1}));
      famRank[fm] = Math.max(famRank[fm] || 0, RK[s._st] || 0);
    });
  });
  links.ownerOf = Object.fromEntries(Object.entries(ownerOf).map(([k,v]) => [k,[...v]]));
  const keep = new Set(Object.keys(famRank).filter(k => famRank[k] > 0));
  const famStatus = n => famRank[n] === 2 ? 'hit' : famRank[n] === 1 ? 'later' : 'tocheck';
  const centers = [{id:'r', label:t('leg.recall'), kind:'recall', level:3, img: d.recall.image}, ...d.plants.map(p => ({id:'p:'+p.code, label:p.code, kind:'plant', level:4}))];
  const extra = d.plants.map(p => ({id:'r>'+p.code, source:'r', target:'p:'+p.code, kind:'rp'}));
  /* the demonstration first: recalled later, then already recalled, then to check; products with a photo first in each group */
  const ORD = {later: 0, before: 1, own: 1, check: 2};
  const sibs = d.siblings.map((s, i) => [s, i]).sort((a, b) => (ORD[a[0]._st] - ORD[b[0]._st]) || ((a[0].image ? 0 : 1) - (b[0].image ? 0 : 1)) || (a[1] - b[1])).map(x => x[0]);
  const capped = c.total > c.shown, nf = Object.keys(famCounts).length;
  const netSub = capped ? T('recall.net_sub_capped', {n: c.shown, products: I.raw(cnt(c.total,'products')), families: I.raw(cnt(nf,'families'))})
                        : T('recall.net_sub', {products: I.raw(cnt(c.shown,'products')), families: I.raw(cnt(nf,'families'))});
  const listN = !c.v2 ? `<span class="n">${fmt(c.shown)}${c.shown >= 200 ? '+' : ''}</span>`
    : capped ? `<span class="n cap">${T('recall.list_count', {sisters: I.raw(cnt(c.total,'sisters')), n: c.shown})}</span>` : `<span class="n">${fmt(c.total)}</span>`;
  const legend = LEG.recall + LEG.plant + (c.v2 ? LEG.before + LEG.later : LEG.red) + LEG.check + LEG.retail + LEG.big + LEG.country;
  const others = d.other_notices || [];
  const termOpen = !!box.querySelector('details.term[open]');
  box.innerHTML = `${recallBigs(d, c, f, prev)}
    ${c.v2 && c.later > 0 ? `<div class="story">${ICON_LIST}<p>${T('recall.story_html', {n: c.later})}</p></div>` : ''}
    ${allergenCard(actx !== undefined ? actx : d.allergen_context, id)}
    ${caution(T('caution.recall_strong'), T('caution.recall_rest'))}
    ${netCard(T('recall.net_title'), netSub, legend)}
    <div class="shead" style="padding-top:34px"><div><div class="eyebrow"><i></i>${T('recall.sisters_eyebrow')}</div><h2>${T('recall.sisters_title')}</h2></div></div>
    ${d.recalled.length ? `<div class="h3">${T('recall.found_h')}</div><div class="grid g4 prods" style="margin-bottom:28px">${d.recalled.map(p => pcard(p, 'self')).join('')}</div>` : ''}
    <div class="h3">${T('recall.same_plant_h')} ${listN}</div>
    ${sibs.length ? prodGrid(sibs, 'sib', d.plants.length > 1, 16, c.total) : `<div class="empty">${T('filt.none')}</div>`}
    ${others.length ? `<div style="height:40px"></div><div class="h3">${T('recall.others_h')}${srcFr()} <span class="n">${others.length}</span></div>
      <div class="card" style="padding:4px 22px"><div class="grid g2" style="gap:0 40px">${others.map(o => `<a class="list-item" href="#/recall/${encodeURIComponent(o.id)}"><div class="d">${fdate(o.date)}</div><div class="t" lang="fr">${esc(o.title)}</div></a>`).join('')}</div></div>` : ''}
    ${terminal(j.queries)}`;
  if(termOpen){ const tm = box.querySelector('details.term'); if(tm) tm.open = true; }
  countUp(box);
  buildGraph(box.querySelector('#graph'), centers, famCounts, links, extra, {imgs, keep, max: 26, status: famStatus});
  cy.edges('[kind="pf"]').forEach(e => { const tg = e.target(); if(tg.hasClass('hit')) e.addClass('hit'); else if(tg.hasClass('later')) e.addClass('later'); });
  return c.v2 ? {self: d.recalled.length || 1, before: c.before, later: c.later, check: c.check} : {self: d.recalled.length || 1, red: c.red, check: c.check};
}
async function viewRecall(id, qs){
  setTab('recalls');
  loading(t('recall.loading'));
  let base;
  try{ base = await recallBase(id); }catch(e){ view.innerHTML = wrap(`<a class="back" href="#/recalls">← ${T('recall.back')}</a><div class="empty">${T('recall.not_found')}</div>`); return; }
  const d = base.data, r = d.recall;
  const live = !!d.filters;
  let f = readFilters(qs), j = base, note = !live;
  if(filtOn(f)){
    let jf = null;
    if(live){ try{ jf = await api('/api/recall/'+encodeURIComponent(id)+filtQs(f)); }catch(e){ jf = null; } }
    if(jf && filtMatch(jf.data, f)) j = jf;
    else { f = NOFILT; note = true; setRecallUrl(id, f); }   /* never show figures the server did not filter */
  }
  recallQs[id] = filtQs(f);
  view.innerHTML = wrap(`<a class="back" href="#/recalls">← ${T('recall.back')}</a>
    <article class="card rhero">
      <div class="ph-wrap">${pimg(r.image)}<span class="tag">${T('recall.tag')}</span></div>
      <div class="body">
        <div class="eyebrow"><i></i>RappelConso · ${fdate(r.date)}</div>
        <h1><span lang="fr">${esc(cap(r.title))}</span>${srcFr()}</h1>
        <dl class="facts">
          <dt>${T('recall.reason')}</dt><dd lang="fr">${esc(cap(r.reason))}</dd>
          ${r.risk && r.risk !== r.reason ? `<dt>${T('recall.risk')}</dt><dd lang="fr">${esc(cap(r.risk))}</dd>` : ''}
          ${r.distributors ? `<dt>${T('recall.sold_by')}</dt><dd>${esc(cap(r.distributors))}</dd>` : ''}
          <dt>${T('recall.plant')}</dt><dd>${d.plants.length ? d.plants.map(p => `<span class="ovrow">${picon('sm')}${oval(p.code, 'blue', '#/plant/'+encodeURIComponent(p.code))}<span class="pmeta">${cnt(p.products,'products')} · ${cnt(p.families,'families')} · ${cnt(p.countries,'countries')}</span></span>`).join(' ') : `<span class="mono">${esc(r.health_mark)}</span>`}</dd>
        </dl>
        <div class="row-end">
          ${r.url ? `<a class="btn red sm" href="${esc(r.url)}" target="_blank" rel="noopener">${T('recall.notice')} ↗</a>` : ''}
          ${d.cascade ? `<a class="btn sm" href="#/cascade/${encodeURIComponent(d.cascade.plant)}/${d.cascade.start}">${T('recall.replay', {n: d.cascade.notices})} ▸</a>` : ''}
        </div>
      </div>
    </article>
    ${filterBar(r)}
    <div class="rdyn" id="rdyn"></div>`);
  const dyn = $('#rdyn');
  const actx = d.allergen_context || null;   /* from the unfiltered answer: the notice and the plant do not change with the filters */
  let prev = renderRecallDyn(dyn, j, f, id, null, actx);

  /* ---- filter controls ---- */
  const bar = $('#filt'), date = $('#f-asof'), sel = $('#f-country'), chips = $$('#filt .fchip'), noteEl = $('#f-note');
  const today = isoDay(new Date());
  /* countries from the unfiltered list, by frequency; counts only when the list holds every sister product */
  const freq = {}; d.siblings.forEach(s => (s.sold_in || []).forEach(cn => { freq[cn] = (freq[cn] || 0) + 1; }));
  const exact = d.sibling_totals ? d.sibling_totals.total <= d.siblings.length : d.siblings.length < 200;
  const opts = Object.entries(freq).sort((a, b) => b[1] - a[1] || country(a[0]).localeCompare(country(b[0]), I.locale()));
  const sync = g => {
    const list = g.country && !freq[g.country] ? opts.concat([[g.country, 0]]) : opts;
    sel.innerHTML = `<option value="">${T('filt.all_countries')}</option>` + list.map(([cn, n]) => `<option value="${esc(cn)}">${esc(country(cn))}${exact && n ? ` (${fmt(n)})` : ''}</option>`).join('');
    sel.value = g.country;
    date.value = g.asof || today;
    chips.forEach(b => { const on = b.dataset.asof ? b.dataset.asof === g.asof : !g.asof; b.classList.toggle('on', on); b.setAttribute('aria-pressed', String(on)); });
  };
  sync(f);
  noteEl.hidden = !note;
  if(!live){ bar.classList.add('off'); [date, sel, ...chips].forEach(x => { x.disabled = true; }); }
  let cur = f;
  async function apply(g){
    g = {asof: g.asof && g.asof < today ? g.asof : '', country: g.country || ''};   /* today or later = no date filter */
    if(g.asof === cur.asof && g.country === cur.country){ sync(cur); return; }
    const seq = ++filtSeq;
    cur = g; sync(g); setRecallUrl(id, g); recallQs[id] = filtQs(g);
    bar.setAttribute('aria-busy', 'true'); dyn.classList.add('busy');
    let jj = base, ok = true;
    if(filtOn(g)){ try{ jj = await api('/api/recall/'+encodeURIComponent(id)+filtQs(g)); }catch(e){ jj = null; } ok = !!jj && filtMatch(jj.data, g); }
    if(seq !== filtSeq || !document.body.contains(dyn)) return;
    if(!ok){ jj = base; cur = NOFILT; sync(cur); setRecallUrl(id, cur); recallQs[id] = ''; noteEl.hidden = false; }
    bar.setAttribute('aria-busy', 'false'); dyn.classList.remove('busy');
    prev = renderRecallDyn(dyn, jj, cur, id, prev, actx);
  }
  date.addEventListener('change', () => apply({asof: date.value, country: cur.country}));
  chips.forEach(b => b.addEventListener('click', () => apply({asof: b.dataset.asof, country: cur.country})));
  sel.addEventListener('change', () => apply({asof: cur.asof, country: sel.value}));

  /* back from a "why" page: same place in the list */
  if(recallBack && recallBack.id === String(id)){
    const rb = recallBack; recallBack = null;
    setTimeout(() => { if(rb.all){ const m = dyn.querySelector('[data-more]'); if(m) m.click(); } window.scrollTo({top: rb.y, behavior: 'instant'}); }, 0);
  }
}
view.addEventListener('click', e => {
  const a = e.target.closest && e.target.closest('a.why');
  if(!a) return;
  const m = /#\/why\/([^/]+)\//.exec(a.getAttribute('href') || '');
  if(m) recallBack = {id: decodeURIComponent(m[1]), y: window.scrollY, all: !document.querySelector('#rdyn [data-more]')};
});

/* ---------- Why this product? The graph path (recall, plant, product) with the proof of each link, then its own notices, kept apart ---------- */
const ICON_CHECK = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m5 12.5 4.5 4.5L19 7.5"/></svg>';
/* static copy without the live API: the same path, rebuilt from the recall answer, without lots */
function whyFromRecall(rd, code){
  const s = (rd.siblings || []).find(x => String(x.code) === String(code));
  if(!s) return null;
  const r = rd.recall, pl = (rd.plants || []).find(p => p.code === s.plant) || {};
  const rdate = String(r.date || '').slice(0, 10);
  const own = (s.own && s.own.length ? s.own : (s.own_recalls || []).map((id, i) => ({id, url: (s.own_urls || [])[i] || ''})))
    .map(o => ({id: o.id, date: o.date || '', url: o.url || '', title: '', reason: '', lots: null, days_after: o.date ? dayDiff(rdate, o.date) : null}))
    .sort((a, b) => String(a.date).localeCompare(String(b.date)));
  return {path: {recall: r.id, date: r.date, title: r.title, printed_mark: r.health_mark, url: r.url, plant: s.plant, plant_country: pl.country || '', plant_products: pl.products,
    code: s.code, name: s.name, image: s.image, brands: s.brands || [], sold_in: s.sold_in || [], nutriscore: s.nutriscore, nova: s.nova, greenscore: s.greenscore}, own_notices: own, recall_notice: null};
}
function relBadge(days){
  if(days == null) return '';
  if(days > 0) return `<span class="st later">${T('why.days_after', {n: days})}</span>`;
  return `<span class="st red">${days < 0 ? T('why.days_before', {n: -days}) : T('why.same_day')}</span>`;
}
/* one of its own notices, as published: no interpretation of the lots */
function ownNotice(n){
  const sale = n.sale_from && n.sale_to ? T('why.sale_range', {from: I.raw(fdate(n.sale_from)), to: I.raw(fdate(n.sale_to))}) : '';
  const lots = Array.isArray(n.lots) ? (n.lots.length
    ? `<div class="lots-wrap"><table class="lots"><thead><tr><th>${T('why.lot')}</th><th>${T('why.date_type')}</th><th>${T('why.date')}</th></tr></thead><tbody>${n.lots.map(l => `<tr><td class="mono">${l.lot ? `<span lang="fr">${esc(l.lot)}</span>` : `<span class="blank">${T('why.lot_blank')}</span>`}</td><td lang="fr">${esc(l.date_type)}</td><td class="mono">${esc(l.date)}</td></tr>`).join('')}</tbody></table></div>`
    : `<p class="nolots">${T('why.no_lots')}</p>`) : '';
  return `<article class="card wnotice ${n.days_after > 0 ? 'later' : n.days_after != null ? 'before' : ''}">
    <div class="wn-top">${n.date ? `<span class="wdate">${fdate(n.date)}</span>` : ''}${relBadge(n.days_after)}</div>
    <h3>${n.title ? `<span lang="fr">${esc(cap(n.title))}</span>${srcFr()}` : `${T('plant.recall_fallback')} <span class="mono">${esc(n.id)}</span>`}</h3>
    ${n.fiche || sale || n.reason ? `<dl class="facts">
      ${n.fiche ? `<dt>${T('why.fiche')}</dt><dd class="mono">${esc(n.fiche)}</dd>` : ''}
      ${sale ? `<dt>${T('why.sale')}</dt><dd>${sale}</dd>` : ''}
      ${n.reason ? `<dt>${T('recall.reason')}</dt><dd lang="fr">${esc(cap(n.reason))}</dd>` : ''}
    </dl>` : ''}
    ${lots}
    ${n.url ? `<a class="btn red sm" href="${esc(n.url)}" target="_blank" rel="noopener">${T('recall.notice')} ↗</a>` : ''}
  </article>`;
}
async function viewWhy(rid, code){
  setTab('recalls');
  loading(t('why.loading'));
  const baseP = recallBase(rid).catch(() => null);
  let j = null, d = null;
  try{ j = await api('/api/why/'+encodeURIComponent(rid)+'/'+encodeURIComponent(code)); d = j && j.data && j.data.path ? j.data : null; }catch(e){ d = null; }
  const b = await baseP;
  const partial = !d;
  if(!d && b && b.data) d = whyFromRecall(b.data, code);
  const back = `<a class="back" href="#/recall/${encodeURIComponent(rid)}${recallQs[rid] || ''}">← ${T('why.back')}</a>`;
  if(!d){ view.innerHTML = wrap(`${back}<div class="empty">${T('why.not_found')}</div>`); return; }
  const p = d.path, rn = d.recall_notice || {};
  const rimg = b && b.data && b.data.recall && String(b.data.recall.id) === String(p.recall) ? b.data.recall.image : '';
  const mark = String(rn.health_mark || p.printed_mark || '').toUpperCase();
  const own = (d.own_notices || []).slice().sort((x, y) => String(x.date).localeCompare(String(y.date)));
  /* its status against this recall, as on the recall page */
  const first = own.find(n => n.days_after > 0);
  const badge = own.some(n => n.days_after != null && n.days_after <= 0) ? `<span class="st red">${T('status.red')}</span>`
    : first ? `<span class="st later">${T('status.later', {n: first.days_after})}</span>`
    : own.length ? `<span class="st red">${T('status.red')}</span>` : `<span class="st grey">${T('status.check')}</span>`;
  const sold = (p.sold_in || []).map(x => esc(country(x))).join(', ');
  view.innerHTML = wrap(`${back}
    <header class="whead"><div class="eyebrow"><i></i>${T('why.eyebrow')}</div>
      <h1>${esc(cap(p.name) || t('product.unnamed'))}</h1>
      <p class="lead">${T('why.lead')}</p></header>
    <section class="card whypath">
      <div class="wstep wrecall">
        <div class="wk"><span class="wn">1</span>${T('why.step_recall')}</div>
        <a class="wimg" href="#/recall/${encodeURIComponent(p.recall)}${recallQs[rid] || ''}">${pimg(rimg)}<span class="tag">${T('recall.tag')}</span></a>
        <div class="wt"><span lang="fr">${esc(cap(p.title))}</span>${srcFr()}</div>
        <div class="wsub">RappelConso · ${fdate(p.date)}${rn.fiche ? ` · <span class="mono">${esc(rn.fiche)}</span>` : ''}</div>
      </div>
      <div class="wlink wl-rp"><div class="warrow">${ICON_ARROW}</div>
        <p class="proof">${ICON_CHECK}<span>${T('why.proof_mark_html', {mark})}</span></p>
        ${p.url ? `<a class="plink" href="${esc(p.url)}" target="_blank" rel="noopener">${T('recall.notice')} ↗</a>` : ''}</div>
      <div class="wstep wplant">
        <div class="wk"><span class="wn">2</span>${T('why.step_plant')}</div>
        <div class="ovrow">${picon('sm')}${oval(p.plant, 'blue', '#/plant/'+encodeURIComponent(p.plant))}</div>
        <div class="wsub">${esc(country(p.plant_country))}${p.plant_products ? ` · ${T('why.plant_sub', {products: I.raw(cnt(p.plant_products,'products'))})}` : ''}</div>
        <p class="wnote">${T('why.plant_note')}</p>
        <a class="plink" href="#/plant/${encodeURIComponent(p.plant)}">${T('why.open_plant')} →</a>
      </div>
      <div class="wlink wl-pf"><div class="warrow">${ICON_ARROW}</div>
        <p class="proof">${ICON_CHECK}<span>${T('why.proof_off')}</span></p>
        <a class="plink" href="https://world.openfoodfacts.org/product/${encodeURIComponent(p.code)}" target="_blank" rel="noopener">${T('why.off_link')} ↗</a></div>
      <div class="wstep wproduct">
        <div class="wk"><span class="wn">3</span>${T('why.step_product')}</div>
        <div class="wimg">${pimg(p.image)}${badge}</div>
        <div class="wt">${esc(cap(p.name) || t('product.unnamed'))}</div>
        <div class="chips">${(p.brands || []).length ? p.brands.map(x => chip(x)).join('') : `<span class="chip">${T('brand.none')}</span>`}</div>
        ${scoreBadges(p)}
        <dl class="wfacts">${sold ? `<dt>${T('why.sold_in')}</dt><dd>${sold}</dd>` : ''}<dt>${T('why.barcode')}</dt><dd class="mono">${esc(p.code)}</dd></dl>
      </div>
    </section>
    ${whyAllergens(d.plant_allergens, p)}
    ${caution(T('caution.recall_strong'), T('caution.recall_rest'))}
    <div class="shead"><div><div class="eyebrow"><i class="rec"></i>${T('why.own_eyebrow')}</div><h2>${T('why.own_h')}${own.length ? ` <span class="n">${fmt(own.length)}</span>` : ''}</h2><p>${T('why.own_sub')}</p></div></div>
    ${partial ? `<p class="fnote">${T('why.partial')}</p>` : ''}
    ${own.length ? `<div class="wnotices">${own.map(ownNotice).join('')}</div>` : `<div class="empty">${T('why.no_own')}</div>`}
    ${j && !partial ? terminal(j.queries) : ''}`);
}

/* ---------- Who really makes it? ---------- */
async function viewPlants(){
  setTab('plants');
  loading(t('plants.loading'));
  const j = await api('/api/plants/top?limit=40');
  const cards = j.data.plants.map((p,i) => `
    <a class="card plcard" href="#/plant/${encodeURIComponent(p.plant)}">
      <div class="rank">${i+1}</div>
      <div class="ovwrap"><div class="ovrow">${picon()}${oval(p.plant)}</div><div class="ctry">${esc(country(p.country))}</div></div>
      <div class="info">
        <div class="nums"><div class="mini pink"><b>${fmt(p.families)}</b><span>${lbl(p.families,'families')}</span></div><div class="mini"><b>${fmt(p.countries)}</b><span>${lbl(p.countries,'countries')}</span></div><div class="mini"><b>${fmt(p.products)}</b><span>${lbl(p.products,'products')}</span></div>${p.recalls ? `<div class="mini" style="color:var(--red)"><b>${fmt(p.recalls)}</b><span>${lbl(p.recalls,'recalls')}</span></div>` : ''}</div>
        <div class="chips">${(p.sample_families||[]).slice(0,7).map(f => chip(f)).join('')}</div>
      </div></a>`).join('');
  view.innerHTML = wrap(`<div class="shead"><div><div class="eyebrow"><i></i>${T('plants.eyebrow')}</div><h2>${T('plants.title')}</h2>
      <p>${T('plants.intro')}</p></div>
      <div class="legend" style="border:0;padding:0">${LEG.retail}${LEG.big}${LEG.other}</div></div>
    <div class="grid g2">${cards}</div>${terminal(j.queries)}`);
}

async function viewPlant(code){
  setTab('plants');
  loading(t('plant.loading', {code}));
  let j;
  try{ j = await api('/api/plant/'+encodeURIComponent(code)); }catch(e){ view.innerHTML = wrap(`<a class="back" href="#/plants">← ${T('plant.back')}</a><div class="empty">${T('plant.not_found')}</div>`); return; }
  const d = j.data, p = d.plant;
  const famCounts = {}; d.families.forEach(f => famCounts[f.name] = f.products);
  const keyToName = {}; d.families.forEach(f => keyToName[f.key] = f.name);
  const links = d.links.filter(l => keyToName[l.family]).map(l => ({family:keyToName[l.family], country:country(l.country || l.country_name), products:l.products}));
  const imgs = {}; const byNorm = {}; d.families.forEach(f => byNorm[norm(f.name)] = f.name);
  d.products.forEach(pr => (pr.brands||[]).forEach(b => { const n = byNorm[norm(b)]; if(n && !imgs[n] && pr.image) imgs[n] = pr.image; }));
  const maxN = Math.max(1, ...d.families.map(f => f.products));
  const fbars = d.families.slice(0, 14).map(f => `<div class="fbar ${famType(f.name)}"><div class="nm"><span class="fn">${flogo(f.name)}<span class="t">${esc(f.name)}</span></span><div class="track"><i style="width:${Math.max(3, 100*f.products/maxN).toFixed(1)}%"></i></div></div><b>${fmt(f.products)}</b></div>`).join('');
  const recalls = d.recalls.length ? d.recalls.map(r => `<a class="list-item" href="#/recall/${encodeURIComponent(r.id)}"><div class="d">${fdate(r.date)}</div><div class="t" lang="fr">${esc(r.title || t('plant.recall_fallback'))}</div><div class="r" lang="fr">${esc(cap(r.reason))}</div></a>`).join('') : `<div class="empty" style="padding:4px 0 0">${T('plant.no_recall')}</div>`;
  const kind = T(p.kind === 'packager' ? 'plant.kind_packager' : 'plant.kind_approved');
  view.innerHTML = wrap(`<a class="back" href="#/plants">← ${T('plant.back')}</a>
    <div class="phead"><div class="ovrow">${picon('lg')}${oval(p.code, 'lg blue')}</div><div class="k"><div class="eyebrow"><i></i>${kind} · ${esc(country(p.country))} · <a href="/static/map/index.html#${encodeURIComponent(p.code)}">${T('plant.see_map')}</a></div>
      <h1>${T('plant.title', {families: I.raw(cnt(p.families,'families')), countries: I.raw(cnt(p.countries,'countries'))})}</h1></div></div>
    <div class="card kpis">
      <div class="kpi pink"><b data-count="${p.families}">${fmt(p.families)}</b><span>${lbl(p.families,'families')}</span></div>
      <div class="kpi"><b data-count="${p.brands}">${fmt(p.brands)}</b><span>${lbl(p.brands,'brands')}</span></div>
      <div class="kpi teal"><b data-count="${p.countries}">${fmt(p.countries)}</b><span>${lbl(p.countries,'countries')}</span></div>
      <div class="kpi blue"><b data-count="${p.products}">${fmt(p.products)}</b><span>${lbl(p.products,'products')}</span></div>
      <div class="kpi ${p.recalls ? 'red' : ''}"><b data-count="${p.recalls}">${fmt(p.recalls)}</b><span>${lbl(p.recalls,'recalls')}</span></div>
    </div>
    <div class="split">
      ${netCard(T('plant.net_title'), T('plant.net_sub'), LEG.plant + LEG.retail + LEG.big + LEG.other + LEG.country)}
      <aside class="card side"><div class="h3">${T('plant.families_h')}</div>${fbars}
        <div class="h3" style="margin-top:26px">${T('plant.recalls_h')}${d.recalls.length ? srcFr() : ''} ${d.recalls.length ? `<span class="n">${d.recalls.length}</span>` : ''}</div>${recalls}</aside>
    </div>
    ${plantScores(d.scores)}
    <div class="shead" style="padding-top:40px"><div><div class="eyebrow"><i></i>${T('plant.products_eyebrow')}</div><h2>${T('plant.products_title', {products: I.raw(cnt(p.products,'products'))})}</h2></div></div>
    ${prodGrid(d.products, '', false)}
    ${terminal(j.queries)}`);
  countUp(view);
  buildGraph($('#graph'), [{id:'p:'+p.code, label:p.code, kind:'plant', level:4}], famCounts, links, [], {imgs});
}

/* ---------- Cascades ---------- */
async function viewCascades(){
  setTab('cascades');
  loading(t('cascades.loading'));
  const j = await api('/api/cascades/top?limit=30');
  const cards = j.data.cascades.map(c => `
    <a class="card ccard" href="#/cascade/${encodeURIComponent(c.plant)}/${c.start}">
      <div class="top"><div class="ovrow">${picon('sm')}${oval(c.plant)}</div><div class="when">${T('cascades.from_to_html', {start: I.raw(fdate(c.start)), end: I.raw(fdate(c.end))})}</div></div>
      <div class="nums" style="display:flex;gap:22px"><div class="mini" style="color:var(--red)"><b>${fmt(c.brands)}</b><span>${lbl(c.brands,'brands_recalled')}</span></div><div class="mini"><b>${fmt(c.notices)}</b><span>${lbl(c.notices,'notices')}</span></div><div class="mini"><b>${fmt(c.days)}</b><span>${lbl(c.days,'days')}</span></div></div>
      <div class="chips">${(c.sample_brands||[]).slice(0,6).map(b => chip(cap(b))).join('')}</div>
    </a>`).join('');
  view.innerHTML = wrap(`<div class="shead"><div><div class="eyebrow"><i style="background:var(--red);box-shadow:0 0 0 4px var(--red-a)"></i>${T('cascades.eyebrow')}</div><h2>${T('cascades.title')}</h2>
      <p>${T('cascades.intro')}</p></div></div>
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
  loading(t('cascade.loading'));
  let j;
  try{ j = await api('/api/cascade/'+encodeURIComponent(code)+(start ? '?start='+encodeURIComponent(start) : '')); }catch(e){ view.innerHTML = wrap(`<a class="back" href="#/cascades">← ${T('cascade.back')}</a><div class="empty">${T('cascade.not_found')}</div>`); return; }
  const d = j.data, p = d.plant, tl = d.timeline;
  const keyToName = {}; d.families.forEach(f => keyToName[f.key] = f.name);
  const famCounts = {}; d.families.forEach(f => famCounts[f.name] = f.products);
  const recalledNames = new Set(), ghosts = new Set(), imgs = {};
  tl.forEach(t => t.families.forEach(f => {
    recalledNames.add(f.name);
    if(!f.in_graph){ ghosts.add(f.name); famCounts[f.name] = famCounts[f.name] || 0.5; }
    const pr = (t.products||[]).find(x => x.image); if(pr && !imgs[f.name]) imgs[f.name] = pr.image;
  }));
  const links = d.links.filter(l => keyToName[l.family]).map(l => ({family:keyToName[l.family], country:country(l.country), products:l.products}));
  const maxDay = tl.length ? tl[tl.length-1].day : 0;
  const knownRecalled = [...recalledNames].filter(n => !ghosts.has(n)).length;
  const d0 = tl.length ? new Date(String(tl[0].date).slice(0,10)+'T00:00:00Z') : new Date();
  const dayDate = k => I.date(isoDay(new Date(d0.getTime() + k*86400000)));
  const perDay = Array.from({length:maxDay+1}, (_,k) => tl.filter(t => t.day === k).length);
  const days = perDay.map((n,k) => { const x = new Date(d0.getTime() + k*86400000);
    return `<div class="fday ${n ? 'has' : ''}" data-d="${k}" title="${T('cascade.day', {d: k})}: ${cnt(n,'notices')}">${n > 1 ? `<span class="cnt">${n}</span>` : ''}<div class="dots">${Array.from({length:Math.min(n,8)}, () => '<i></i>').join('')}</div><span class="dn">${T('cascade.day_short', {d: k})}</span><span class="dd">${esc(I.date(isoDay(x), {day:'2-digit', month:'2-digit', year: undefined}))}</span></div>`; }).join('');
  view.innerHTML = wrap(`<a class="back" href="#/cascades">← ${T('cascade.back')}</a>
    <div class="phead"><div class="ovrow">${picon('lg')}${oval(p.code, 'lg blue', '#/plant/'+encodeURIComponent(p.code))}</div><div class="k"><div class="eyebrow"><i style="background:var(--red);box-shadow:0 0 0 4px var(--red-a)"></i>${T('cascade.eyebrow')} · ${cnt(tl.length,'notices')} · ${cnt(recalledNames.size,'brands')} · ${cnt(maxDay,'days')}</div>
      <h1 class="dz">${T('cascade.title_html')}</h1>
      <p class="dzp">${T('cascade.lead_html', {k: knownRecalled, n: recalledNames.size, d1: I.raw(fdate(tl[0] && tl[0].date)), d2: I.raw(fdate(tl.length && tl[tl.length-1].date)), code: I.raw(`<span style="white-space:nowrap">${esc(p.code)}</span>`)})}</p></div></div>
    <div class="split" style="margin-top:18px">
      <div>
        ${netCard(T('cascade.net_title'), T('cascade.net_sub', {families: I.raw(cnt(p.families,'families'))}), LEG.plant + LEG.sofar + LEG.retail + LEG.big + LEG.other, 430)}
        <section class="card frise">
          <div class="frise-head">
            <button class="play" id="play" type="button" aria-label="${T('cascade.play')}">${ICON_PLAY}</button>
            <div class="fdate"><b id="fdate">${dayDate(0)}</b><span id="fday">${T('cascade.day0')}</span></div>
            <div class="fred"><div class="mini red"><b id="fbrands">0</b><span id="fbrandsl">${lbl(0,'brands_red')}</span></div><div class="mini"><b id="fnotices">0</b><span>${T('cascade.of_notices', {n: tl.length})}</span></div></div>
          </div>
          <div class="track-days" style="grid-template-columns:repeat(${maxDay+1},minmax(0,1fr))">${days}</div>
          <div class="fprog"><i id="fprog"></i></div>
        </section>
      </div>
      <aside class="card side" id="notices"><div class="h3">${T('cascade.notices_h')}${srcFr()} <span class="n">${tl.length}</span></div>
        ${tl.map((t,i) => `<div class="notice" data-i="${i}"><div class="d"><b>${T('cascade.day', {d: t.day})}</b> · ${fdate(t.date)}</div><a class="t" lang="fr" href="#/recall/${encodeURIComponent(t.id)}">${esc(t.title)}</a><div class="chips">${t.families.map(f => chip(f.name, 'red') + (f.in_graph ? '' : `<span class="chip plain">${T('cascade.not_in_off')}</span>`)).join('')}</div></div>`).join('')}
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
    $('#fday').textContent = s < 0 ? t('cascade.day0') : (perDay[s] ? t('cascade.day_new', {d: s, n: perDay[s]}) : t('cascade.day_none', {d: s}));
    $('#fbrands').textContent = fmt(hit.size); $('#fbrandsl').textContent = t('lbl.brands_red', {n: hit.size}); $('#fnotices').textContent = fmt(nn);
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
    if(playTimer){ stopPlay(); setBtn(ICON_PLAY, t('cascade.play')); return; }
    if(cur >= maxDay) show(-1, false);
    setBtn(ICON_PAUSE, t('cascade.pause'));
    const tick = () => {
      show(cur + 1, true);
      if(cur >= maxDay){ stopPlay(); setBtn(ICON_REPLAY, t('cascade.replay')); }
    };
    tick();
    if(playTimer === null && cur < maxDay) playTimer = setInterval(tick, stepMs);
  });
  $$('.fday').forEach(el => el.addEventListener('click', () => { stopPlay(); setBtn(ICON_PLAY, t('cascade.play')); show(+el.dataset.d, true); }));
  show(-1, false);
}

/* ---------- search ---------- */
async function viewSearch(q){
  setTab('');
  $('#q').value = q;
  loading(t('search.loading'));
  const j = await api('/api/search?q='+encodeURIComponent(q));
  const d = j.data;
  const plants = d.plants.map(p => `<a class="card srow" href="#/plant/${encodeURIComponent(p.plant)}"><div class="ovrow">${picon('sm')}${oval(p.plant)}</div><div style="padding-left:70px"><div class="nm">${T(p.kind === 'approved' ? 'search.kind_approved' : p.kind === 'packager' ? 'search.kind_packager' : 'search.kind_other')} · ${esc(country(p.country))}</div><div class="sub">${cnt(p.families,'families')} · ${cnt(p.countries,'countries')} · ${cnt(p.products,'products')}</div></div><div></div></a>`).join('');
  const brands = d.brands.map(b => `<a class="card srow" href="#/plant/${encodeURIComponent(b.plant)}"><div class="ovrow">${picon('sm')}${oval(b.plant)}</div><div style="padding-left:70px"><div class="nm">${chip(b.family)} ${T('search.made_here', {n: b.products})}</div><div class="sub">${esc(country(b.country))} · ${T('search.in_plant', {families: I.raw(cnt(b.plant_families,'families'))})}</div></div><div></div></a>`).join('');
  const prods = d.products.map(p => `<a class="card srow" href="#/plant/${encodeURIComponent(p.plant)}"><div class="thumb">${pimg(p.image)}</div><div><div class="nm">${esc(cap(p.name))}</div><div class="sub">${(p.brands||[]).map(esc).join(', ')}</div>${scoreBadges(p)}</div><div class="mono" style="font-size:12.5px;color:var(--muted)">${esc(p.plant)}</div></a>`).join('');
  const none = !plants && !brands && !prods;
  view.innerHTML = wrap(`<div class="shead"><div><div class="eyebrow"><i></i>${T('search.eyebrow')}</div><h2>${T('search.title', {q})}</h2><p>${T('search.intro')}</p></div></div>
    ${plants ? `<div class="sgroup"><div class="h3">${T('search.plants_h')}</div><div class="grid" style="gap:10px">${plants}</div></div>` : ''}
    ${brands ? `<div class="sgroup"><div class="h3">${T('search.brands_h')}</div><div class="grid" style="gap:10px">${brands}</div></div>` : ''}
    ${prods ? `<div class="sgroup"><div class="h3">${T('search.products_h')}</div><div class="grid g2" style="gap:10px">${prods}</div></div>` : ''}
    ${none ? `<div class="empty">${T('search.none')}</div>` : ''}
    ${terminal(j.queries)}`);
}

/* ---------- router ---------- */
async function route(){
  /* the recall filters ride after a "?" in the hash (#/recall/17265?asof=2025-01-29&country=Germany): split before decoding */
  const rawH = location.hash.replace(/^#\/?/, ''), qi = rawH.indexOf('?');
  const qs = qi >= 0 ? rawH.slice(qi + 1) : '';
  try{
    const h = decodeURIComponent(qi >= 0 ? rawH.slice(0, qi) : rawH);
    if(!h.startsWith('search/')) $('#q').value = '';
    if(h.startsWith('plant/')) return await viewPlant(h.slice(6));
    if(h.startsWith('recall/')) return await viewRecall(h.slice(7), qs);
    if(h.startsWith('why/')){ const [rid, code] = h.slice(4).split('/'); return await viewWhy(rid, code || ''); }
    if(h.startsWith('search/')) return await viewSearch(h.slice(7));
    if(h.startsWith('plants')) return await viewPlants();
    if(h.startsWith('cascades')) return await viewCascades();
    if(h.startsWith('cascade/')){ const [c, st] = h.slice(8).split('/'); return await viewCascade(c, st || ''); }
    return await viewRecalls();
  }catch(e){
    console.error(e);
    view.innerHTML = wrap(`<div class="empty">${T('app.error', {msg: e.message})}</div>`);
  }
}
$('#searchform').addEventListener('submit', e => { e.preventDefault(); const q = $('#q').value.trim(); if(q.length > 1) location.hash = '#/search/'+encodeURIComponent(q); });
window.addEventListener('hashchange', () => { stopPlay(); window.scrollTo(0,0); route(); });
/* the logo credit comes from logos.js in English: known wordings are shown in the active language */
const CREDIT_KEYS = {'Logos: Wikimedia Commons via Wikidata. Trademarks belong to their owners.': 'footer.logos_credit',
  'Logos: Wikimedia Commons via Wikidata, and brand websites. Trademarks belong to their owners.': 'footer.logos_credit_sites'};
function showCredit(){ try{ const c = HAS_LOGOS() && window.SPLogos.credit; const el = document.getElementById('logo-credit'); if(c && el){ el.textContent = CREDIT_KEYS[c] ? t(CREDIT_KEYS[c]) : c; el.hidden = false; } }catch(e){} }
/* brand logos load their JSON asynchronously: wait a moment before the first render, re-render if they arrive later */
/* the dictionaries (static/i18n) are needed before the first render too */
let firstDone = false;
const ready = (window.SPLogos && window.SPLogos.ready) ? window.SPLogos.ready : null;
const langReady = I.ready.catch(e => console.warn(e));
if(ready){
  Promise.all([langReady, Promise.race([ready, new Promise(r => setTimeout(r, 1200))])]).then(() => { firstDone = true; showCredit(); route(); });
  ready.then(() => langReady).then(() => { if(!firstDone || !HAS_LOGOS()) return; showCredit(); if(!playTimer) route(); });
}else{ langReady.then(() => { firstDone = true; route(); }); }
/* language switch: re-render the current view where it was */
I.on(() => { if(!firstDone) return; stopPlay(); showCredit(); const y = window.scrollY; route().then(() => { if(y) window.scrollTo(0, y); }); });
})();
