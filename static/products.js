/* Whopakit: the Products page, #/products. The scan first (camera, typed barcode, photo of the barcode: scan.js),
   then a few charts on all the products of the graph, precomputed into /static/data/products-overview.json by
   scripts/products_overview.py (a read-only copy of the store; the API is not used).
   Every number shown comes from that file. Titles state what the chart shows; "How it is counted" holds the exact
   figures. sp.js calls window.SPProducts.view(viewElement, isCurrent) from its router. */
(function(){
'use strict';
const I = window.SPI18n;
const t = (k, v) => I.t(k, v);
const T = (k, v) => I.h(k, v);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const cap = s => { s = String(s ?? '').trim(); return s ? s[0].toUpperCase() + s.slice(1) : s; };
const fmt = n => I.num(n ?? 0);
const pct = (x, d) => I.num(Number(x) || 0, {style: 'percent', maximumFractionDigits: d == null ? 0 : d});
const REDUCED = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
const DATA_URL = '/static/data/products-overview.json?v=3';
const ICONS = '/static/brand/icons.svg?v=1';
const icon = (n, cls) => `<svg class="b1i ${cls || ''}" aria-hidden="true" focusable="false"><use href="${ICONS}#b1-${n}"/></svg>`;
const ARROW = '<svg class="prx-ar" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14m-6-6 6 6-6 6"/></svg>';
const CAM = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 8V5.5A2.5 2.5 0 0 1 5.5 3H8M16 3h2.5A2.5 2.5 0 0 1 21 5.5V8M21 16v2.5a2.5 2.5 0 0 1-2.5 2.5H16M8 21H5.5A2.5 2.5 0 0 1 3 18.5V16"/><path d="M7 8v8M10 8v8M13.5 8v8M17 8v8"/></svg>';
const PIC = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="5" width="18" height="14" rx="2.5"/><circle cx="9" cy="10" r="1.8"/><path d="m21 16-5-5-8 8"/></svg>';
const NS = ['a', 'b', 'c', 'd', 'e'], NOVA = ['1', '2', '3', '4'], GS = ['a+', 'a', 'b', 'c', 'd', 'e', 'f'];
const gsCls = g => g === 'a+' ? 'ap' : g;
/* "3 in 10": the rounded share, never 0 for a share above zero, never 10 below one */
const in10 = x => Math.min(9, Math.max(1, Math.round(10 * (Number(x) || 0))));
/* a share in tenths for a title: "7 in 10", or "more than 8 in 10" when it sits half way (0.85 is not 9 in 10) */
const tenth = x => { const v = 10 * (Number(x) || 0), f = Math.floor(v), r = v - f;
  return r >= 0.3 && r < 0.7 ? {n: Math.max(1, f), more: true} : {n: Math.min(9, Math.max(1, Math.round(v))), more: false}; };
const tkey = (k, tn) => k + (tn.more ? '_more' : '');
/* an additive name inside a sentence: lower case first letter (German nouns keep theirs) */
const inSentence = s => I.lang() === 'de' ? s : String(s || '').replace(/^\p{Lu}(?!\p{Lu})/u, c => c.toLowerCase());
/* "1 in 6" */
const oneIn = x => Math.max(2, Math.round(1 / Math.max(Number(x) || 0, 0.001)));
const roundDown = (n, step) => Math.floor((Number(n) || 0) / step) * step;
const algName = k => I.has('alg.' + k) ? t('alg.' + k) : cap(String(k).replace(/-/g, ' '));
const addName = a => (a.name && (a.name[I.lang()] || a.name.en)) || a.code;

let DATA = null, LOADING = null;
const load = () => DATA ? Promise.resolve(DATA) : (LOADING || (LOADING = fetch(DATA_URL).then(r => { if(!r.ok) throw new Error('products-overview ' + r.status); return r.json(); })
  .then(j => (DATA = j)).catch(e => { LOADING = null; throw e; })));

/* ---------- pieces ---------- */
const more = (body) => `<details class="prx-more"><summary><span class="prx-ast" aria-hidden="true">*</span>${T('prx.how')}<svg class="prx-chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 6 6 6-6 6"/></svg></summary><div class="prx-more-b">${body}</div></details>`;
const card = (id, ic, kicker, title, viz, detail, wide) => `<article class="prx-card${wide ? ' wide' : ''}" id="prx-${id}">
  <div class="prx-k">${icon(ic, 'prx-ki')}<span>${kicker}</span></div>
  <h2 class="prx-t">${title}</h2>
  <div class="prx-viz">${viz}</div>
  ${more(detail)}</article>`;
/* one 100% bar; segs: [{cls, n, label, tip}], letters written inside the segments wide enough */
function segBar(segs, total, o){
  o = o || {};
  const tot = Math.max(1, Number(total) || segs.reduce((a, s) => a + (Number(s.n) || 0), 0));
  const aria = segs.map(s => `${s.label}: ${pct(s.n / tot)}`).join(', ');
  return `<div class="prx-bar${o.tall ? ' tall' : ''}" role="img" aria-label="${esc((o.name ? o.name + ': ' : '') + aria)}">${segs.filter(s => s.n > 0).map(s => { const w = 100 * s.n / tot;
    return `<i class="${s.cls}" style="flex-grow:${w.toFixed(3)}" title="${esc(s.tip || `${s.label}: ${fmt(s.n)} (${pct(s.n / tot)})`)}">${w >= (o.min || 6) ? `<b>${esc(s.txt != null ? s.txt : s.label)}</b>` : ''}</i>`; }).join('')}</div>`;
}
const nsSq = g => g ? `<b class="prx-sq ns-${esc(g)}" title="${T('score.ns_title', {g: g.toUpperCase()})}">${esc(g.toUpperCase())}</b>` : '';
const img = src => src ? `<img src="${esc(src)}" alt="" loading="lazy" onerror="this.replaceWith(Object.assign(document.createElement('span'),{className:'prx-noimg'}))">` : '<span class="prx-noimg"></span>';

/* ---------- 1. the three scores ---------- */
function scoresCard(d){
  const s = d.scores, ns = s.nutriscore, nv = s.nova, gs = s.greenscore;
  const row = (name, expl, dd, keys, cls, up) => `<div class="prx-srow"><div class="prx-sl"><b>${esc(name)}</b><small>${T('prx.of_products', {n: fmt(dd.known)})}</small></div>
    <div>${segBar(keys.map(k => ({cls: cls(k), n: dd.counts[k] || 0, label: `${name} ${up(k)}`, txt: up(k)})), dd.known, {name, min: 4.5})}<small class="prx-sx">${esc(expl)}</small></div></div>`;
  const viz = `<div class="prx-scores">
    ${row(t('score.ns_name'), t('score.ns_expl'), ns, NS, k => 'ns-' + k, k => k.toUpperCase())}
    ${row(t('score.nova_name'), t('score.nova_expl'), nv, NOVA, k => 'nv-' + k, k => k)}
    ${row(t('score.gs_name'), t('score.gs_expl'), gs, GS, k => 'gs-' + gsCls(k), k => k.toUpperCase())}
    <div class="prx-scale"><span>${T('prx.better')}</span><span>${T('prx.worse')}</span></div></div>`;
  const tbl = (name, dd, keys, up) => `<tr><th scope="row">${esc(name)}</th>${keys.map(k => `<td><span class="prx-g">${esc(up(k))}</span> ${fmt(dd.counts[k] || 0)}</td>`).join('')}<td class="prx-unk">${T('prx.no_score_n', {n: fmt(dd.unknown)})}</td></tr>`;
  const detail = `<ul class="prx-dl"><li>${T('score.ns_name')}: ${T('score.ns_expl')}</li><li>${T('score.nova_name')}: ${T('score.nova_expl')}</li><li>${T('score.gs_name')}: ${T('score.gs_expl')}</li></ul>
    <div class="prx-tw"><table class="prx-tbl"><tbody>${tbl(t('score.ns_name'), ns, NS, k => k.toUpperCase())}${tbl(t('score.nova_name'), nv, NOVA, k => k)}${tbl(t('score.gs_name'), gs, GS, k => k.toUpperCase())}</tbody></table></div>
    <p>${T('prx.scores_how', {n: fmt(d.products), de: pct(ns.share_de), nova4: pct(nv.share_4)})}</p>`;
  const tde = tenth(ns.share_de);
  return card('scores', 'verifie', T('prx.scores_k'), T(tkey('prx.scores_t', tde), {de: tde.n, nova4: in10(nv.share_4)}), viz, detail);
}

/* ---------- 2. Nutri-Score by food family ---------- */
function familiesCard(d){
  const ff = d.food_families, fams = (ff.families || []).filter(f => f.graded > 0);
  if(fams.length < 3) return '';
  const best = fams[0], worst = fams.slice().sort((a, b) => b.share_de - a.share_de).slice(0, 2);
  const row = f => `<div class="prx-frow"><span class="prx-fn">${T('prx.fam.' + f.k)}</span>
    ${segBar(NS.map(k => ({cls: 'ns-' + k, n: f.counts[k] || 0, label: `${t('score.ns_name')} ${k.toUpperCase()}`, txt: k.toUpperCase()})), f.graded, {name: t('prx.fam.' + f.k), min: 7})}
    <span class="prx-fv"><b>${esc(pct(f.share_ab))}</b><small>A/B</small></span></div>`;
  const viz = `<div class="prx-fams">${fams.map(row).join('')}</div>`;
  const detail = `<p>${T('prx.fam_how', {n: fmt(ff.with_category), none: fmt(ff.no_category), other: fmt(ff.other.products)})}</p>
    <div class="prx-tw"><table class="prx-tbl"><thead><tr><th></th>${NS.map(k => `<th>${k.toUpperCase()}</th>`).join('')}<th>${T('prx.graded')}</th></tr></thead><tbody>
    ${fams.concat([ff.other]).map(f => `<tr><th scope="row">${T('prx.fam.' + f.k)}</th>${NS.map(k => `<td>${fmt(f.counts[k] || 0)}</td>`).join('')}<td>${fmt(f.graded)}</td></tr>`).join('')}</tbody></table></div>`;
  return card('families', 'carton', T('prx.fam_k'), T('prx.fam_t', {best: t('prx.famw.' + best.k), w1: t('prx.famw.' + worst[0].k), w2: t('prx.famw.' + worst[1].k)}), viz, detail);
}

/* ---------- 3. own labels and brands: same plants (our angle), with real pairs ---------- */
function pairCard(p){
  const side = (x, kind) => `<a class="prx-pp ${kind}" href="#/product/${encodeURIComponent(x.code)}">
      <span class="prx-pimg">${img(x.image)}</span>
      <span class="prx-pk">${T(kind === 'own' ? 'prx.own_label' : 'prx.brand')}</span>
      <span class="prx-pb">${esc(x.brand)}</span>
      <span class="prx-pn">${esc(cap(x.name))}</span>
      <span class="prx-ps">${nsSq(x.ns)}</span></a>`;
  return `<div class="prx-pair">
    <div class="prx-pair-h"><span>${esc(catName(p.category))}</span></div>
    <div class="prx-pair-b">${side(p.own, 'own')}${side(p.big, 'big')}</div>
    <a class="prx-pair-pl" href="#/plant/${encodeURIComponent(p.plant)}">${icon('usine', 'prx-pli')}<span>${T('prx.same_plant_in', {town: p.town || p.plant})}</span><span class="mono">${esc(p.plant)}</span></a></div>`;
}
/* group logos from the site's logo set (assets/logos/logos.js), the initial otherwise */
const logo = name => { let u = null; try{ u = window.SPLogos && window.SPLogos.loaded && typeof window.SPLogos.get === 'function' ? window.SPLogos.get(name) : null; }catch(e){ u = null; }
  const ini = esc((String(name || '?').trim()[0] || '?').toUpperCase());
  return u ? `<span class="prx-logo"><img src="${esc(u)}" alt="" loading="lazy" onerror="this.parentNode.textContent='${ini}'"></span>` : `<span class="prx-logo ini">${ini}</span>`; };
/* fix2 (11/12): pair categories in the page language (prx.cat.<slug>); otherwise the Open Food Facts name without its "fr:" prefix */
const catName = c => { const k = 'prx.cat.' + slugKey(c); return I.has(k) ? t(k) : cap(String(c ?? '').replace(/^[a-z]{2}:\s*/, '')); };
const slugKey = s => String(s ?? '').normalize('NFKD').replace(/[^\x00-\x7f]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '');
function ownCard(d){
  const pl = d.plants, tot = pl.own_label_products;
  if(!tot || !pl.own_with_big) return '';
  const pairs = (d.pairs || []).slice(0, 6), groups = (pl.by_group || []).slice(0, 8);
  const max = Math.max(1, ...groups.map(g => g.own_products));
  const grp = groups.length ? `<h3 class="prx-sub">${T('prx.grp_h')}</h3><div class="prx-grps">${groups.map(g => `<a class="prx-grow" href="#/brand/${encodeURIComponent(slugKey(g.name))}" title="${esc(t('prx.grp_tip', {with: fmt(g.plants_with_own), plants: fmt(g.plants)}))}">
      ${logo(g.name)}<span class="prx-gn">${esc(g.name)}</span>
      <span class="prx-gt"><i style="--w:${(100 * g.own_products / max).toFixed(2)}%"></i></span>
      <b class="prx-gv" data-count="${g.own_products}">${fmt(g.own_products)}</b></a>`).join('')}</div>` : '';
  const viz = `<div class="prx-own">
      <div class="prx-ownw"><div>${grp}</div>
      <div class="prx-facts">
        <div class="prx-fact"><b data-count="${pl.own_and_big_plants}">${fmt(pl.own_and_big_plants)}</b><span>${T('prx.fact_own_big')}</span></div>
        <div class="prx-fact"><b data-count="${pl.multi_brand}">${fmt(pl.multi_brand)}</b><span>${T('prx.fact_multi', {n: fmt(pl.approved_with_products)})}</span></div>
      </div></div>
      ${pairs.length ? `<h3 class="prx-sub">${T('prx.pairs_h')}</h3><div class="prx-pairs">${pairs.map(pairCard).join('')}</div>
      <p class="prx-note">${T('prx.pairs_note_html')}</p>` : ''}</div>`;
  const detail = `<p>${T('prx.own_how', {n: fmt(tot), big: fmt(pl.own_with_big)})}</p>
    <p>${T('prx.own_how2', {plants: fmt(pl.approved_with_products), multi: fmt(pl.multi_brand), five: fmt(pl.five_plus), big: fmt(pl.own_and_big_plants)})}</p>
    ${groups.length ? `<div class="prx-tw"><table class="prx-tbl"><tbody>${groups.map(g => `<tr><th scope="row">${esc(g.name)}</th><td>${fmt(g.own_products)}</td><td class="prx-unk">${esc(t('prx.grp_tip', {with: fmt(g.plants_with_own), plants: fmt(g.plants)}))}</td></tr>`).join('')}</tbody></table></div>` : ''}`;
  return card('own', 'usine', T('prx.own_k'), T('prx.own_t', {n: oneIn(pl.own_with_big_share)}), viz, detail, true);
}

/* ---------- 4. same plant, same Nutri-Score letter? ---------- */
function samenessCard(d){
  const s = d.sameness, rows = (s.pairs || []).filter(r => r.pairs > 0);
  if(rows.length < 4) return '';
  const top = rows.find(r => r.k === 'same_plant_category') || rows[rows.length - 1];
  const max = Math.max(...rows.map(r => r.rate));
  const viz = `<div class="prx-same">${rows.map(r => `<div class="prx-hrow${r.k === top.k ? ' hi' : ''}"><span class="prx-hl">${T('prx.same.' + r.k)}</span>
      <span class="prx-ht"><i style="--w:${(100 * r.rate / Math.max(max, 0.01)).toFixed(2)}%" title="${esc(t('prx.same_tip', {same: fmt(r.same), pairs: fmt(r.pairs)}))}"></i></span>
      <span class="prx-hv" data-pct="${r.rate}">${esc(pct(r.rate))}</span></div>`).join('')}</div>`;
  const ob = s.own_vs_brand || {}, a = ob.same_plant || {}, b = ob.other_plants || {};
  const obLine = a.pairs ? `<p class="prx-ob">${T('prx.ob_line', {same: pct(a.rate_same), other: pct(b.rate_same)})} ${a.own_better && a.own_worse && Math.abs(a.own_better - a.own_worse) / (a.own_better + a.own_worse) < 0.15 ? T('prx.ob_even') : ''}</p>` : '';
  const detail = `<p>${T('prx.same_how')} ${T('prx.same_how2')}</p>
    <div class="prx-tw"><table class="prx-tbl"><thead><tr><th></th><th>${T('prx.pairs')}</th><th>${T('prx.same_letter')}</th></tr></thead><tbody>
    ${rows.map(r => `<tr><th scope="row">${T('prx.same.' + r.k)}</th><td>${fmt(r.pairs)}</td><td>${fmt(r.same)} (${pct(r.rate)})</td></tr>`).join('')}</tbody></table></div>
    ${a.pairs ? `<p>${T('prx.ob_how', {pairs: fmt(a.pairs), same: fmt(a.same), better: fmt(a.own_better), worse: fmt(a.own_worse), opairs: fmt(b.pairs), osame: pct(b.rate_same)})}</p>` : ''}`;
  const tn = tenth(top.rate);
  return card('same', 'freres', T('prx.same_k'), T(tkey('prx.same_t', tn), {n: tn.n}), viz + obLine, detail);
}

/* ---------- 5. additives ---------- */
const RISK = ['high', 'moderate', 'limited', 'none'];
function additivesCard(d){
  const a = d.additives, sp = a.split, n = sp.with_ingredients;
  if(!n) return '';
  const mr = sp.max_risk;
  const bar = segBar([
    {cls: 'r-no', n: sp.no_additive, label: t('prx.risk_noadd'), txt: pct(sp.no_additive / n)},
    {cls: 'r-none', n: sp.max_risk_none_with_additive, label: t('prx.risk_none'), txt: pct(sp.max_risk_none_with_additive / n)},
    {cls: 'r-limited', n: mr.limited, label: t('prx.risk_limited'), txt: pct(mr.limited / n)},
    {cls: 'r-moderate', n: mr.moderate, label: t('prx.risk_moderate'), txt: pct(mr.moderate / n)},
    {cls: 'r-high', n: mr.high, label: t('prx.risk_high'), txt: pct(mr.high / n)}], n, {tall: true, min: 7});
  const leg = `<div class="prx-leg">${[['r-no', 'prx.risk_noadd'], ['r-none', 'prx.risk_none'], ['r-limited', 'prx.risk_limited'], ['r-moderate', 'prx.risk_moderate'], ['r-high', 'prx.risk_high']].map(([c, k]) => `<span><i class="${c}"></i>${T(k)}</span>`).join('')}</div>`;
  const top = (a.top || []).slice(0, 10), max = Math.max(...top.map(x => x.products), 1);
  const highs = (a.top_high || []).slice(0, 5);
  const hl = highs.length ? `<h3 class="prx-sub">${T('prx.add_high_h')}</h3><div class="prx-highs">${highs.map(x => `<a href="#/additive/${encodeURIComponent(x.code)}"><span class="mono">${esc(x.code)}</span><span class="prx-hn">${esc(cap(addName(x)))}</span><b>${esc(pct(x.products / n, x.products / n < 0.01 ? 1 : 0))}</b></a>`).join('')}</div>` : '';
  const list = `<h3 class="prx-sub">${T('prx.add_top_h')}</h3><div class="prx-adds">${top.map(x => { const r = RISK.includes(x.risk) ? x.risk : 'none';
    return `<a class="prx-arow" href="#/additive/${encodeURIComponent(x.code)}"><span class="prx-an"><span class="mono">${esc(x.code)}</span> ${esc(cap(addName(x)))}</span>
      <span class="prx-at"><i class="r-${r}" style="--w:${(100 * x.products / max).toFixed(2)}%"></i></span>
      <span class="prx-av">${esc(pct(x.share))}</span><span class="prx-ar-r r-${r}">${T('prx.risk_' + r)}</span></a>`; }).join('')}</div>`;
  const h = (a.top_high || [])[0];
  const title = h && mr.high && h.products / mr.high > 0.5 ? T('prx.add_t_mostly', {n: oneIn(sp.share_high), name: inSentence(addName(h)), code: h.code}) : T('prx.add_t', {n: oneIn(sp.share_high)});
  const detail = `<p>${T('prx.add_how', {n: fmt(n), no: fmt(sp.no_additive), high: fmt(mr.high), moderate: fmt(mr.moderate), limited: fmt(mr.limited), none: fmt(sp.max_risk_none_with_additive)})}</p>
    <ul class="prx-dl"><li>${T('prx.lvl_high')}</li><li>${T('prx.lvl_moderate')}</li><li>${T('prx.lvl_limited')}</li><li>${T('prx.lvl_none')}</li></ul>
    ${h ? `<p>${T('prx.add_high_list')} ${(a.top_high || []).map(x => `<a href="#/additive/${encodeURIComponent(x.code)}">${esc(x.code)} ${esc(addName(x))}</a> (${fmt(x.products)})`).join(', ')}.</p>` : ''}
    <p>${T('prx.add_note')}</p>`;
  return card('additives', 'ingredient', T('prx.add_k'), title, `<div class="prx-addw"><div>${bar}${leg}${hl}</div><div>${list}</div></div>`, detail, true);
}

/* ---------- 6. allergens: contains vs may contain ---------- */
function allergensCard(d){
  const al = d.allergens, n = al.with_info, list = (al.list || []).filter(x => x.contains + x.traces > 0);
  if(!n || !list.length) return '';
  const nMore = list.filter(x => x.traces > x.contains).length;
  const max = Math.max(...list.map(x => Math.max(x.contains, x.traces)), 1);
  const rows = list.slice(0, 10).map(x => `<div class="prx-alrow"><span class="prx-aln">${esc(algName(x.k))}</span>
      <span class="prx-alb"><i class="c" style="--w:${(100 * x.contains / max).toFixed(2)}%" title="${esc(`${t('alg.contains')}: ${fmt(x.contains)} (${pct(x.contains / n)})`)}"></i><i class="t" style="--w:${(100 * x.traces / max).toFixed(2)}%" title="${esc(`${t('prx.may_only')}: ${fmt(x.traces)} (${pct(x.traces / n)})`)}"></i></span>
      <span class="prx-alv"><b>${esc(pct(x.contains / n))}</b><small>${esc(pct(x.traces / n))}</small></span></div>`).join('');
  const viz = `<div class="prx-als"><div class="prx-alh"><span></span><span class="prx-leg"><span><i class="c"></i>${T('alg.contains')}</span><span><i class="t"></i>${T('prx.may_only')}</span></span><span></span></div>${rows}</div>
    <a class="prx-link" href="#/allergens">${T('prx.alg_link')}${ARROW}</a>`;
  const detail = `<p>${T('prx.alg_how', {n: fmt(n), none: fmt(al.none_declared)})}</p>
    <div class="prx-tw"><table class="prx-tbl"><thead><tr><th></th><th>${T('alg.contains')}</th><th>${T('prx.may_only')}</th></tr></thead><tbody>
    ${list.map(x => `<tr><th scope="row">${esc(algName(x.k))}</th><td>${fmt(x.contains)}</td><td>${fmt(x.traces)}</td></tr>`).join('')}</tbody></table></div>`;
  return card('allergens', 'allergene', T('prx.alg_k'), T('prx.alg_t', {n: nMore, total: (al.list || []).length}), viz, detail);
}

/* ---------- the scan box ---------- */
function scanBox(d){
  const demo = d && d.demo;
  return `<section class="prx-hero">
    <div class="prx-hero-txt">
      <img class="prx-mascot" src="/static/assets/whopakit-symbol.svg" alt="" width="132" height="163" decoding="async">
      <div class="prx-eb">${icon('scan', 'prx-ebi')}<span>${T('prx.eyebrow')}</span></div>
      <h1>${T('prx.title')}</h1>
      <p class="prx-lead">${T('prx.lead')}</p>
      ${d ? `<p class="prx-kpis"><span><b>${fmt(roundDown(d.products, 10000))}+</b> ${T('prx.kpi_products')}</span><span><b>${fmt(roundDown(d.plants.approved_with_products, 500))}+</b> ${T('prx.kpi_plants')}</span></p>` : ''}
    </div>
    <div class="prx-scan">
      <button type="button" class="prx-scanbtn" data-scan="camera">${CAM}<span>${T('scan.open')}</span></button>
      <form class="prx-code" novalidate><label class="prx-vh" for="prx-code-in">${T('prx.code_label')}</label>
        <input id="prx-code-in" inputmode="numeric" autocomplete="off" enterkeyhint="go" maxlength="20" placeholder="${T('prx.code_ph')}">
        <button type="submit">${T('prx.code_go')}${ARROW}</button></form>
      <p class="prx-err" hidden>${T('prx.code_err')}</p>
      <button type="button" class="prx-photo" data-scan="photo">${PIC}<span>${T('scan.photo')}</span></button>
      ${demo ? `<a class="prx-try" href="#/product/${encodeURIComponent(demo.code)}"><span class="prx-tryi">${img(demo.image)}</span><span><small>${T('prx.try')}</small><b>${esc(cap(demo.name))}</b>${demo.brand ? ` <span>${esc(demo.brand)}</span>` : ''}</span>${ARROW}</a>` : ''}
    </div></section>`;
}

/* ---------- motion: bars grow and numbers count when a card comes into view ---------- */
function animate(root){
  const cards = root.querySelectorAll('.prx-card');
  const show = el => { el.classList.add('in'); el.querySelectorAll('[data-count],[data-pct]').forEach(b => countUp(b)); };
  if(REDUCED || !('IntersectionObserver' in window)){ cards.forEach(c => c.classList.add('in', 'still')); return; }
  root.classList.add('prx-anim');
  const io = new IntersectionObserver(es => es.forEach(e => { if(e.isIntersecting){ show(e.target); io.unobserve(e.target); } }), {rootMargin: '0px 0px -12% 0px', threshold: 0.12});
  cards.forEach(c => io.observe(c));
}
function countUp(b){
  const isPct = b.dataset.pct != null, to = Number(isPct ? b.dataset.pct : b.dataset.count) || 0, t0 = performance.now(), dur = 900;
  const show = v => isPct ? pct(Math.round(v * 100) / 100) : fmt(Math.round(v));
  const step = now => { const k = Math.min(1, (now - t0) / dur), e = 1 - Math.pow(1 - k, 3); b.textContent = k < 1 ? show(to * e) : (isPct ? pct(to) : fmt(to)); if(k < 1) requestAnimationFrame(step); };
  requestAnimationFrame(step);
}

/* ---------- the view ---------- */
async function view(el, isCurrent){
  document.querySelectorAll('#tabs a').forEach(a => a.classList.toggle('on', a.dataset.tab === 'products'));
  el.innerHTML = `<div class="wrap"><div class="loading"><i></i>${esc(t('app.loading'))}</div></div>`;
  let d = null;
  try{ d = await load(); }catch(e){ console.warn(e); d = null; }
  if(isCurrent && !isCurrent()) return;
  document.title = t('prx.doc_title');
  const charts = d ? [scoresCard(d), familiesCard(d), ownCard(d), additivesCard(d), samenessCard(d), allergensCard(d)].filter(Boolean).join('') : '';
  el.innerHTML = `<div class="wrap fade"><div class="prx">${scanBox(d)}
    ${d ? `<div class="prx-intro"><h2>${T('prx.charts_h')}</h2><p>${T('prx.charts_sub')}</p></div>
    <div class="prx-grid">${charts}</div>
    <p class="prx-src">${T('prx.source', {date: I.date(d.generated)})}</p>` : `<p class="prx-src">${T('prx.no_data')}</p>`}</div></div>`;
  const f = el.querySelector('.prx-code'), err = el.querySelector('.prx-err');
  if(f) f.addEventListener('submit', e => {
    e.preventDefault();
    const code = String(f.querySelector('input').value || '').replace(/[\s.-]/g, '');
    if(!/^\d{8,14}$/.test(code)){ err.hidden = false; f.querySelector('input').focus(); return; }
    err.hidden = true;
    location.hash = '#/product/' + code;
  });
  animate(el);
}
window.SPProducts = {view, load};
})();
